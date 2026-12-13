"""FastAPI app exposing every ledger tool as POST /tools/<name>.

Lyzr imports these as custom tools from the OpenAPI spec (see scripts/export_openapi.py,
which writes one spec per agent so each agent only gets its own tools).

Every response is HTTP 200 with either
  {"ok": true,  "result": {...}}
  {"ok": false, "error_code": "...", "message": "..."}
so the agent always sees a readable reason instead of a bare HTTP error.
"""
from __future__ import annotations

import json
import os
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from . import core
from .core import LedgerInputError
from .seed import seed_demo_users
from .store import Ledger

ROOT = Path(__file__).resolve().parent.parent
MAX_FILE_BYTES = 25 * 1024 * 1024
STT_LANG = {"kannada": "kn", "hindi": "hi", "tamil": "ta", "bengali": "bn", "english": "en",
            "kn": "kn", "hi": "hi", "ta": "ta", "bn": "bn", "en": "en"}

# ---------------------------------------------------------------------- request models
UserId = Field(description="User ID of a registered jeweller or karigar, e.g. J001 or K001.")


class TranscribeIn(BaseModel):
    speaker: str = UserId
    order_id: Optional[str] = Field(None, description="Order ID if the note is about an existing order.")
    audio_url: Optional[str] = Field(None, description="HTTPS URL of the voice note. Give this or audio_base64.")
    audio_base64: Optional[str] = Field(None, description="Base64 audio bytes. Give this or audio_url.")
    audio_format: str = Field("ogg", description="File extension: ogg, opus, mp3, m4a, wav or webm.")
    language_hint: Optional[str] = Field(None, description="kannada, hindi, tamil, bengali or english.")
    test_transcript: Optional[str] = Field(None, description="Demo only. Ignored unless the server sets KL_ALLOW_TEST_TRANSCRIPT=1.")


class ConsentIn(BaseModel):
    user_id: str = UserId
    granted: bool = Field(description="true if the user agreed to voice recording; false = text only, no audio stored.")


class CreateIssueIn(BaseModel):
    jeweller_id: str = UserId
    karigar_id: str = UserId
    item: str = Field(description="Item name in English, e.g. chain.")
    item_original: Optional[str] = Field(None, description="Item name as the user said/wrote it, e.g. ಸರಪಳಿ.")
    gold_weight_g: str = Field(description="Gold issued in grams as a string with up to 3 decimals, e.g. '30.000'.")
    purity: Literal["18K", "22K", "24K"]
    agreed_wastage_pct: str = Field(description="Agreed wastage percent as a string, e.g. '4'.")
    due_date: str = Field(description="ISO date, e.g. 2026-12-18.")
    order_type: Literal["normal", "wedding"]
    confirmed: bool = Field(description="Must be true: the user replied YES to the read-back.")
    confirmed_by: str = Field(description="User ID of the person who replied YES.")
    corrects_order_id: Optional[str] = Field(None, description="If this entry corrects an earlier order, its ID.")
    tolerance_g: Optional[str] = Field(None, description=(
        "Scale tolerance for this order in grams, e.g. '0.050'. Leave out unless the user gave one; "
        "the default is '0.020'. Fixed for the life of the order."))


class AcceptIn(BaseModel):
    order_id: str
    karigar_id: str = UserId
    decision: Literal["ACCEPT", "DISPUTE"]


class GetOrderIn(BaseModel):
    order_id: str
    requesting_user_id: str = Field(description="Who is asking. Must be the order's jeweller or karigar.")


class StateIn(BaseModel):
    order_id: str
    new_state: Literal["IN_PROGRESS", "DISPUTED", "CANCELLED"]
    actor: str = Field(description="User ID asking for the change; must be a party to the order.")
    reason: str = ""


class BalanceIn(BaseModel):
    issued_g: str = Field(description="Issued gold in grams, string, up to 3 decimals, e.g. '30.000'.")
    returned_g: str = Field(description="Returned gold in grams, string, up to 3 decimals, e.g. '28.765'.")
    agreed_wastage_pct: str = Field(description="Agreed wastage percent, e.g. '4'.")
    tolerance_g: str = Field(core.DEFAULT_TOLERANCE_G, description="Tolerance in grams, default '0.020'.")


class ReturnIn(BaseModel):
    order_id: str
    returned_g: str = Field(description="Returned weight exactly as confirmed, e.g. '28.765'.")
    confirmed: bool = Field(description="Must be true: the user replied YES to the read-back.")
    confirmed_by: str = Field(description="User ID of the person who replied YES.")


class UploadBillIn(BaseModel):
    uploaded_by: str = UserId
    order_id: Optional[str] = None
    image_url: Optional[str] = Field(None, description=(
        "HTTPS URL of the bill photo, if you have one. Leave out when the photo was only attached in chat: "
        "the slip is then stored from extracted_fields and checked for duplicates by its details."))
    image_base64: Optional[str] = None
    image_format: str = Field("jpg", description="jpg, png or webp.")
    bill_type: Literal["issue_slip", "return_slip", "majdoori_bill", "invoice", "unknown"] = "unknown"
    extracted_fields: dict = Field(default_factory=dict, description=(
        "Fields you read from the image, exactly as written. Use null for unreadable or altered fields. "
        "Keys: item, item_original, karigar_id, order_ref, gold_weight_g, issued_g, returned_g, purity, wastage_pct, total_inr, "
        "line_items [{description, amount_inr}], date (ISO)."))
    field_confidence: dict = Field(default_factory=dict, description="Confidence 0-1 per field key.")
    image_issues: list[str] = Field(default_factory=list)


class ConfirmBillIn(BaseModel):
    bill_id: str
    confirmed_json: dict = Field(description="The field values the user confirmed with YES.")
    confirmed: bool
    confirmed_by: str = UserId


class BillIdIn(BaseModel):
    bill_id: str


class WastageIn(BaseModel):
    design_type: str = Field(description="e.g. chain, bangle, ring, haaram, kundan_necklace, jhumka, kasu_mala.")
    requesting_user_id: str = UserId
    karigar_id: Optional[str] = None
    claimed_pct: Optional[str] = Field(None, description="The wastage % to classify against the range, as a string.")


class OpenOrdersIn(BaseModel):
    user_id: str = UserId
    as_of: Optional[str] = Field(None, description="ISO date; defaults to today in India.")


class MilestoneIn(BaseModel):
    order_id: str
    image_url: str
    stage: str = Field(description="e.g. ghat (raw frame), stone_setting, polishing, finished.")
    logged_by: str = Field(description="The karigar's user ID.")


class ReminderIn(BaseModel):
    order_id: str
    to_role: Literal["karigar", "jeweller", "both"]


class ProposeIn(BaseModel):
    order_id: str
    majdoori_inr: str = Field(description="Final majdoori in rupees as confirmed by the jeweller, e.g. '2500'.")
    proposed_by: str = Field(description="The jeweller's user ID.")
    dispute_outcome: Optional[Literal["karigar", "jeweller", "none"]] = Field(
        None, description="Leave out unless the order is DISPUTED. Then give exactly what both parties agreed: "
                          "whose position was not upheld, or 'none'.")


class VoteIn(BaseModel):
    order_id: str
    summary_version: int
    user_id: str = UserId
    reply: str = Field(description="The user's reply text exactly, e.g. YES, NO, ಹೌದು, हाँ.")


class CloseIn(BaseModel):
    order_id: str
    summary_version: int


class OrderIdIn(BaseModel):
    order_id: str


class PaymentIn(BaseModel):
    order_id: str
    confirmed_by: str = Field(description="The karigar's user ID (the payee).")


class TrustIn(BaseModel):
    karigar_id: str
    order_id: str


class DhulIn(BaseModel):
    karigar_id: str
    weight_g: str = Field(description="Weight in grams as a string, up to 3 decimals.")
    date: str = Field(description="ISO date.")
    type: Literal["dust", "filings", "acid_wash"]
    note: str = ""
    confirmed: bool
    confirmed_by: str


class DigestIn(BaseModel):
    user_id: str = UserId
    week_ending: Optional[str] = None


class UserIn(BaseModel):
    user_id: str
    role: Literal["jeweller", "karigar"]
    name: str
    language: str = "en"
    upi_id: Optional[str] = None


# ---------------------------------------------------------------------- helpers
def ok(result):
    return {"ok": True, "result": result}


def fail(code, message, **extra):
    return {"ok": False, "error_code": code, "message": message, **extra}


def fetch_bytes(url: str) -> bytes:
    if not url.lower().startswith(("https://", "http://")):
        raise LedgerInputError("bad_url", "Only http(s) URLs are supported.")
    try:
        with httpx.Client(timeout=20, follow_redirects=True) as c:
            r = c.get(url)
            r.raise_for_status()
    except httpx.HTTPError as e:
        raise LedgerInputError("download_failed", f"Could not download the file: {e.__class__.__name__}.") from None
    if len(r.content) > MAX_FILE_BYTES:
        raise LedgerInputError("file_too_large", "File is larger than 25 MB.")
    return r.content


def get_file(url, b64, name) -> bytes:
    if b64:
        data = Ledger.decode_b64(name, b64)
    elif url:
        data = fetch_bytes(url)
    else:
        raise LedgerInputError("missing_value", f"Give {name}_url or {name}_base64.")
    if not data:
        raise LedgerInputError("bad_file", f"The {name} file is empty.")
    return data


def speech_to_text(audio: bytes, fmt: str, language_hint: str | None) -> str:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise LedgerInputError("stt_not_configured", "Speech-to-text is not configured on the server (OPENAI_API_KEY).")
    data = {"model": os.environ.get("KL_STT_MODEL", "gpt-4o-transcribe")}
    lang = STT_LANG.get((language_hint or "").strip().lower())
    if lang:
        data["language"] = lang
    try:
        r = httpx.post("https://api.openai.com/v1/audio/transcriptions",
                       headers={"Authorization": f"Bearer {key}"}, data=data,
                       files={"file": (f"note.{fmt}", audio)}, timeout=60)
        r.raise_for_status()
    except httpx.HTTPError as e:
        raise LedgerInputError("stt_failed", f"Transcription failed: {e.__class__.__name__}. Please try again.") from None
    return r.json().get("text", "")


# ---------------------------------------------------------------------- app
def create_app(ledger: Ledger | None = None) -> FastAPI:
    if ledger is None:
        data_dir = Path(os.environ.get("KL_DATA_DIR", ROOT / "data"))
        ledger = Ledger(data_dir / "ledger.db", data_dir / "files",
                        os.environ.get("KL_WASTAGE_CSV", ROOT / "knowledge" / "wastage_history.csv"))
        if os.environ.get("KL_SEED_DEMO", "1") == "1":
            seed_demo_users(ledger)

    app = FastAPI(title="Karigar Ledger Tools", version="1.0.0",
                  description="Deterministic tools for the Karigar Ledger multi-agent system. "
                              "All weights are strings in grams with up to 3 decimals.")
    app.state.ledger = ledger

    def check_key(x_api_key: str | None = Header(None)):
        expected = os.environ.get("KL_API_KEY")
        if expected and x_api_key != expected:
            raise HTTPException(status_code=401, detail="Invalid API key")

    # Call log for test evidence: which tool ran, when, for which IDs, and what it answered.
    # Keeps IDs, flags and result codes only (no weights, files or headers), and only the last 500 calls.
    calls: deque = deque(maxlen=500)
    LOGGED_FIELDS = ("order_id", "jeweller_id", "karigar_id", "user_id", "requesting_user_id", "confirmed",
                     "confirmed_by", "actor", "voter_id", "decision", "vote", "version", "tolerance_g",
                     "returned_g", "design_type", "claimed_pct", "majdoori_inr", "dispute_outcome")

    @app.middleware("http")
    async def log_tool_calls(request: Request, call_next):
        if request.method != "POST" or not request.url.path.startswith("/tools/"):
            return await call_next(request)
        raw = await request.body()
        response = await call_next(request)
        body = b"".join([chunk async for chunk in response.body_iterator])
        try:
            args = json.loads(raw or b"{}")
            args = {k: args[k] for k in LOGGED_FIELDS if isinstance(args, dict) and k in args}
        except ValueError:
            args = {}
        try:
            res = json.loads(body)
            outcome = "ok" if res.get("ok") else res.get("error_code", "error")
        except ValueError:
            outcome = f"http_{response.status_code}"
        calls.append({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                      "tool": request.url.path.removeprefix("/tools/"), "args": args, "outcome": outcome})
        return Response(content=body, status_code=response.status_code, headers=dict(response.headers),
                        media_type=response.media_type)

    @app.get("/admin/calls", dependencies=[Depends(check_key)], include_in_schema=False)
    def recent_calls(since: str = ""):
        return {"ok": True, "calls": [c for c in calls if c["at"] > since]}

    def tool(name: str, summary: str):
        return app.post(f"/tools/{name}", operation_id=name, summary=summary, description=summary,
                        dependencies=[Depends(check_key)], tags=["tools"])

    def run(fn, *a, **kw):
        try:
            return ok(fn(*a, **kw))
        except LedgerInputError as e:
            return fail(e.code, e.message)

    L = ledger

    @tool("record_consent", "Record whether a user agrees to voice recording. Required before transcribe.")
    def record_consent(body: ConsentIn):
        return run(L.record_consent, body.user_id, body.granted)

    @tool("transcribe", "Store a voice note as evidence (SHA-256) and return its transcript.")
    def transcribe(body: TranscribeIn):
        try:
            audio = get_file(body.audio_url, body.audio_base64, "audio")
            fmt = body.audio_format.lower().lstrip(".")
            rec = L.store_recording(audio, "." + fmt, body.order_id, body.speaker)
            if body.test_transcript and os.environ.get("KL_ALLOW_TEST_TRANSCRIPT") == "1":
                text = body.test_transcript
            else:
                try:
                    text = speech_to_text(audio, fmt, body.language_hint)
                except LedgerInputError as e:
                    return fail(e.code, e.message, recording_id=rec["recording_id"], sha256=rec["sha256"])
            L.save_transcript(rec["recording_id"], text)
            return ok({**rec, "transcript": text, "too_short": len(text.strip()) < 4})
        except LedgerInputError as e:
            return fail(e.code, e.message)

    @tool("upload_bill", "Store a bill/slip with the fields read from it (image optional). Flags duplicates; returns validation problems.")
    def upload_bill(body: UploadBillIn):
        try:
            img = get_file(body.image_url, body.image_base64, "image") if (body.image_url or body.image_base64) else None
            return ok(L.upload_bill(img, "." + body.image_format.lower().lstrip("."), body.order_id, body.uploaded_by,
                                    body.bill_type, body.extracted_fields, body.field_confidence, body.image_issues))
        except LedgerInputError as e:
            return fail(e.code, e.message)

    @tool("confirm_bill", "Save the bill values the user confirmed with YES.")
    def confirm_bill(body: ConfirmBillIn):
        return run(L.confirm_bill, body.bill_id, body.confirmed_json, body.confirmed_by, body.confirmed)

    @tool("crosscheck_bill", "Compare a confirmed bill with the ledger; lists mismatches with both sources.")
    def crosscheck_bill(body: BillIdIn):
        return run(L.crosscheck_bill, body.bill_id)

    @tool("create_job_issue", "Record a confirmed gold issue to a karigar. Order starts as DRAFT until the karigar accepts.")
    def create_job_issue(body: CreateIssueIn):
        return run(L.create_job_issue, **body.model_dump())

    @tool("accept_order", "Record the karigar's ACCEPT (order becomes ISSUED) or DISPUTE.")
    def accept_order(body: AcceptIn):
        return run(L.accept_order, body.order_id, body.karigar_id, body.decision)

    @tool("get_order", "Read one order with its history. Only the order's jeweller or karigar may read it.")
    def get_order(body: GetOrderIn):
        return run(L.get_order, body.order_id, body.requesting_user_id)

    @tool("update_order_state", "Move an order to IN_PROGRESS, DISPUTED or CANCELLED where the state machine allows.")
    def update_order_state(body: StateIn):
        return run(L.update_order_state, body.order_id, body.new_state, body.actor, body.reason)

    @tool("calculate_balance", "The only gold calculator: allowed wastage, expected return, balance (g and mg), status and formula.")
    def calculate_balance(body: BalanceIn):
        return run(core.calculate_balance, body.issued_g, body.returned_g, body.agreed_wastage_pct, body.tolerance_g)

    @tool("record_return", "Record a confirmed return weight for an order, compute the balance and set the order to RETURNED.")
    def record_return(body: ReturnIn):
        return run(L.record_return, body.order_id, body.returned_g, body.confirmed, body.confirmed_by)

    @tool("get_wastage_range", "Typical wastage range for a design type from history, with record count; optional classification of a claimed %.")
    def get_wastage_range(body: WastageIn):
        return run(L.get_wastage_range, body.design_type, body.requesting_user_id, body.karigar_id, body.claimed_pct)

    @tool("get_open_orders", "Open orders for one user, sorted by due date, with days left and suggested reminder actions.")
    def get_open_orders(body: OpenOrdersIn):
        return run(L.get_open_orders, body.user_id, body.as_of)

    @tool("log_milestone_photo", "Log a karigar's progress photo; moves an ISSUED order to IN_PROGRESS.")
    def log_milestone_photo(body: MilestoneIn):
        return run(L.log_milestone_photo, body.order_id, body.image_url, body.stage, body.logged_by)

    @tool("log_reminder", "Log that a reminder was sent. Refuses if one was sent in the last 24 hours.")
    def log_reminder(body: ReminderIn):
        return run(L.log_reminder, body.order_id, body.to_role)

    @tool("propose_settlement", "Create the settlement summary (new version) that both parties must approve.")
    def propose_settlement(body: ProposeIn):
        return run(L.propose_settlement, body.order_id, body.majdoori_inr, body.proposed_by, body.dispute_outcome)

    @tool("record_settlement_vote", "Record a YES/NO reply from the jeweller or karigar to a specific summary version.")
    def record_settlement_vote(body: VoteIn):
        return run(L.record_settlement_vote, body.order_id, body.summary_version, body.user_id, body.reply)

    @tool("close_settlement", "Close the order as SETTLED. Refuses unless both parties said YES to this summary version.")
    def close_settlement(body: CloseIn):
        return run(L.close_settlement, body.order_id, body.summary_version)

    @tool("generate_upi_link", "UPI payment link for the agreed majdoori to the karigar. Only after SETTLED. Share with the jeweller only.")
    def generate_upi_link(body: OrderIdIn):
        return run(L.generate_upi_link, body.order_id)

    @tool("mark_payment_received", "The karigar confirms the majdoori payment was received.")
    def mark_payment_received(body: PaymentIn):
        return run(L.mark_payment_received, body.order_id, body.confirmed_by)

    @tool("update_trust_score", "Recompute a karigar's Trust Score after a settlement. Share with that karigar only.")
    def update_trust_score(body: TrustIn):
        return run(L.update_trust_score, body.karigar_id, body.order_id)

    @tool("log_dhul", "Log a confirmed dhul (dust/filings/acid wash) batch entry. Never added to an order balance.")
    def log_dhul(body: DhulIn):
        return run(L.log_dhul, body.karigar_id, body.weight_g, body.date, body.type, body.note,
                   body.confirmed, body.confirmed_by)

    @tool("get_weekly_digest", "Numbers for one user's weekly digest: deliveries, deficits/surpluses in mg, pending ₹, due soon, dhul.")
    def get_weekly_digest(body: DigestIn):
        return run(L.get_weekly_digest, body.user_id, body.week_ending)

    @app.post("/admin/users", dependencies=[Depends(check_key)], tags=["admin"], include_in_schema=False)
    def upsert_user(body: UserIn):
        L.upsert_user(body.user_id, body.role, body.name, body.language, body.upi_id)
        return ok(body.model_dump())

    @app.get("/health", include_in_schema=False)
    def health():
        return {"ok": True}

    return app
