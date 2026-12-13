"""Ledger service: SQLite storage plus every rule that must not depend on an LLM.

Rules enforced here (not only in prompts):
- order state machine, including "never skip a state"
- confirmed=true + confirmed_by on every write that comes from voice/image
- append-only event log; corrections are new events, nothing is overwritten
- two-party YES on the SAME settlement summary version before SETTLED
- a re-proposed settlement invalidates earlier votes
- privacy: a user can only read orders they are a party to
- duplicate bill detection by SHA-256 of the image bytes
"""
from __future__ import annotations

import base64
import csv
import hashlib
import json
import sqlite3
import statistics
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from . import core
from .core import LedgerInputError, g3, parse_inr, parse_pct, parse_weight

IST = timezone(timedelta(hours=5, minutes=30))

STATES = ["DRAFT", "ISSUED", "IN_PROGRESS", "RETURNED", "SETTLEMENT_PENDING", "SETTLED", "DISPUTED", "CANCELLED"]
TERMINAL = {"SETTLED", "CANCELLED"}
# Transitions allowed through the generic update_order_state tool. All others
# happen only through their dedicated tool (accept_order, record_return, ...).
GENERIC_TRANSITIONS = {
    ("ISSUED", "IN_PROGRESS"),
    ("DRAFT", "CANCELLED"),
    ("ISSUED", "CANCELLED"),
    ("DRAFT", "DISPUTED"),
    ("ISSUED", "DISPUTED"),
    ("IN_PROGRESS", "DISPUTED"),
    ("RETURNED", "DISPUTED"),
    ("SETTLEMENT_PENDING", "DISPUTED"),
}
PURITIES = {"18K", "22K", "24K"}
YES_WORDS = {"YES", "Y", "OK", "OKAY", "FINE", "ಸರಿ", "ಹೌದು", "हाँ", "हां", "ஆம்", "হ্যাঁ"}
NO_WORDS = {"NO", "N", "DISPUTE", "ಇಲ್ಲ", "नहीं", "இல்லை", "না"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  user_id TEXT PRIMARY KEY, role TEXT NOT NULL CHECK (role IN ('jeweller','karigar')),
  name TEXT NOT NULL, language TEXT NOT NULL DEFAULT 'en', upi_id TEXT);
CREATE TABLE IF NOT EXISTS consents (
  user_id TEXT NOT NULL, granted INTEGER NOT NULL, at TEXT NOT NULL, PRIMARY KEY (user_id));
CREATE TABLE IF NOT EXISTS orders (
  order_id TEXT PRIMARY KEY, jeweller_id TEXT NOT NULL, karigar_id TEXT NOT NULL,
  item TEXT NOT NULL, item_original TEXT, gold_weight_g TEXT NOT NULL, purity TEXT NOT NULL,
  agreed_wastage_pct TEXT NOT NULL, due_date TEXT NOT NULL, order_type TEXT NOT NULL,
  state TEXT NOT NULL, created_at TEXT NOT NULL, created_by TEXT NOT NULL,
  accepted_at TEXT, returned_g TEXT, returned_at TEXT, balance_json TEXT,
  dispute_lost_by TEXT, settled_at TEXT, paid_at TEXT, corrects_order_id TEXT,
  tolerance_g TEXT NOT NULL DEFAULT '0.020');
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, at TEXT NOT NULL, actor TEXT,
  kind TEXT NOT NULL, payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS recordings (
  recording_id TEXT PRIMARY KEY, order_id TEXT, speaker TEXT NOT NULL, sha256 TEXT NOT NULL,
  path TEXT NOT NULL, transcript TEXT, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bills (
  bill_id TEXT PRIMARY KEY, order_id TEXT, uploaded_by TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE,
  path TEXT NOT NULL, bill_type TEXT, extracted_json TEXT, validation_json TEXT,
  confirmed_json TEXT, confirmed_by TEXT, confirmed_at TEXT, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS milestones (
  id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT NOT NULL, image_url TEXT NOT NULL,
  stage TEXT NOT NULL, logged_by TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reminders (
  id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT NOT NULL, to_role TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS dhul (
  id INTEGER PRIMARY KEY AUTOINCREMENT, karigar_id TEXT NOT NULL, weight_g TEXT NOT NULL,
  date TEXT NOT NULL, dhul_type TEXT NOT NULL, note TEXT, confirmed_by TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settlement_proposals (
  order_id TEXT NOT NULL, version INTEGER NOT NULL, majdoori_inr TEXT NOT NULL,
  summary_text TEXT NOT NULL, balance_json TEXT NOT NULL, proposed_by TEXT NOT NULL,
  dispute_outcome TEXT, at TEXT NOT NULL, PRIMARY KEY (order_id, version));
CREATE TABLE IF NOT EXISTS settlement_votes (
  order_id TEXT NOT NULL, version INTEGER NOT NULL, user_id TEXT NOT NULL, role TEXT NOT NULL,
  vote TEXT NOT NULL, raw_reply TEXT, at TEXT NOT NULL, PRIMARY KEY (order_id, version, user_id));
CREATE TABLE IF NOT EXISTS trust_scores (
  id INTEGER PRIMARY KEY AUTOINCREMENT, karigar_id TEXT NOT NULL, order_id TEXT NOT NULL,
  score INTEGER NOT NULL, detail_json TEXT NOT NULL, at TEXT NOT NULL);
"""


def now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def today_ist() -> date:
    return datetime.now(IST).date()


def parse_date(name: str, value) -> date:
    if value is None or value == "":
        raise LedgerInputError("missing_value", f"{name} is missing.")
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise LedgerInputError("bad_date", f"{name} must be a date like 2026-12-18.") from None


class Ledger:
    def __init__(self, db_path: str | Path, files_dir: str | Path, wastage_csv: str | Path | None = None):
        self.files_dir = Path(files_dir)
        self.files_dir.mkdir(parents=True, exist_ok=True)
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(db_path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        cols = {r["name"] for r in self.db.execute("PRAGMA table_info(orders)")}
        if "tolerance_g" not in cols:  # databases made before tolerance was stored per order
            self.db.execute("ALTER TABLE orders ADD COLUMN tolerance_g TEXT NOT NULL DEFAULT '0.020'")
            self.db.commit()
        self.wastage_csv = Path(wastage_csv) if wastage_csv else None

    # ------------------------------------------------------------------ helpers
    def _event(self, order_id, actor, kind, payload):
        self.db.execute(
            "INSERT INTO events (order_id, at, actor, kind, payload_json) VALUES (?,?,?,?,?)",
            (order_id, now_iso(), actor, kind, json.dumps(payload, ensure_ascii=False)),
        )

    def _user(self, user_id: str, role: str | None = None) -> sqlite3.Row:
        row = self.db.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
        if row is None:
            raise LedgerInputError("unknown_user", f"Unknown user {user_id!r}.")
        if role and row["role"] != role:
            raise LedgerInputError("wrong_role", f"{user_id} is not a {role}.")
        return row

    def _order(self, order_id: str) -> sqlite3.Row:
        row = self.db.execute("SELECT * FROM orders WHERE order_id=?", (order_id,)).fetchone()
        if row is None:
            raise LedgerInputError("unknown_order", f"Order {order_id!r} not found.")
        return row

    def _party_role(self, order: sqlite3.Row, user_id: str) -> str:
        if user_id == order["jeweller_id"]:
            return "jeweller"
        if user_id == order["karigar_id"]:
            return "karigar"
        raise LedgerInputError("not_a_party", "This user is not a party to this order.")

    def _set_state(self, order_id, old, new, actor, reason):
        self.db.execute("UPDATE orders SET state=? WHERE order_id=?", (new, order_id))
        self._event(order_id, actor, "state_change", {"from": old, "to": new, "reason": reason})

    @staticmethod
    def _require_confirmed(confirmed, confirmed_by):
        if confirmed is not True or not confirmed_by:
            raise LedgerInputError(
                "confirmation_missing",
                "Confirmation missing. Read the values back to the user and get YES before recording.",
            )

    def _store_blob(self, data: bytes, kind: str, ext: str) -> tuple[str, str]:
        sha = hashlib.sha256(data).hexdigest()
        path = self.files_dir / kind / f"{sha}{ext}"
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(data)
        return sha, str(path)

    @staticmethod
    def decode_b64(name: str, value: str) -> bytes:
        try:
            if "," in value and value.strip().startswith("data:"):
                value = value.split(",", 1)[1]
            return base64.b64decode(value, validate=True)
        except Exception:
            raise LedgerInputError("bad_file", f"{name} is not valid base64.") from None

    def public_order(self, o: sqlite3.Row) -> dict:
        d = dict(o)
        d["balance"] = json.loads(d.pop("balance_json")) if o["balance_json"] else None
        return d

    # ------------------------------------------------------------------ users / consent
    def upsert_user(self, user_id, role, name, language="en", upi_id=None):
        self.db.execute(
            "INSERT INTO users (user_id, role, name, language, upi_id) VALUES (?,?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET role=excluded.role, name=excluded.name, "
            "language=excluded.language, upi_id=excluded.upi_id",
            (user_id, role, name, language, upi_id),
        )
        self.db.commit()

    def record_consent(self, user_id: str, granted: bool) -> dict:
        self._user(user_id)
        at = now_iso()
        self.db.execute(
            "INSERT INTO consents (user_id, granted, at) VALUES (?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET granted=excluded.granted, at=excluded.at",
            (user_id, 1 if granted else 0, at),
        )
        self._event(None, user_id, "consent", {"granted": bool(granted)})
        self.db.commit()
        return {"user_id": user_id, "audio_consent": bool(granted), "at": at,
                "mode": "voice" if granted else "text_only"}

    def has_consent(self, user_id: str) -> bool:
        row = self.db.execute("SELECT granted FROM consents WHERE user_id=?", (user_id,)).fetchone()
        return bool(row and row["granted"])

    # ------------------------------------------------------------------ voice
    def store_recording(self, audio: bytes, ext: str, order_id, speaker: str) -> dict:
        self._user(speaker)
        if not self.has_consent(speaker):
            raise LedgerInputError("consent_required",
                                   "Audio consent has not been recorded for this user. Use text, or record consent first.")
        sha, path = self._store_blob(audio, "audio", ext)
        rid = "REC-" + uuid.uuid4().hex[:10].upper()
        self.db.execute(
            "INSERT INTO recordings (recording_id, order_id, speaker, sha256, path, at) VALUES (?,?,?,?,?,?)",
            (rid, order_id, speaker, sha, path, now_iso()),
        )
        self.db.commit()
        return {"recording_id": rid, "sha256": sha}

    def save_transcript(self, recording_id: str, transcript: str):
        self.db.execute("UPDATE recordings SET transcript=? WHERE recording_id=?", (transcript, recording_id))
        self._event(None, None, "transcript", {"recording_id": recording_id})
        self.db.commit()

    # ------------------------------------------------------------------ orders
    def create_job_issue(self, *, jeweller_id, karigar_id, item, gold_weight_g, purity, agreed_wastage_pct,
                         due_date, order_type, confirmed, confirmed_by, item_original=None,
                         corrects_order_id=None, tolerance_g=None) -> dict:
        self._require_confirmed(confirmed, confirmed_by)
        j = self._user(jeweller_id, "jeweller")
        k = self._user(karigar_id, "karigar")
        if confirmed_by not in (jeweller_id, karigar_id):
            raise LedgerInputError("not_a_party", "confirmed_by must be the jeweller or the karigar on this order.")
        missing = [n for n, v in (("item", item), ("gold_weight_g", gold_weight_g), ("purity", purity),
                                  ("agreed_wastage_pct", agreed_wastage_pct), ("due_date", due_date),
                                  ("order_type", order_type)) if v in (None, "")]
        if missing:
            raise LedgerInputError("missing_fields", "Missing: " + ", ".join(missing) + ".")
        w = parse_weight("gold_weight_g", gold_weight_g)
        if w <= 0:
            raise LedgerInputError("out_of_range", "gold_weight_g must be greater than 0.")
        pct = parse_pct("agreed_wastage_pct", agreed_wastage_pct)
        if purity not in PURITIES:
            raise LedgerInputError("bad_purity", "purity must be 18K, 22K or 24K.")
        if order_type not in ("normal", "wedding"):
            raise LedgerInputError("bad_order_type", "order_type must be normal or wedding.")
        due = parse_date("due_date", due_date)
        tol = parse_weight("tolerance_g", tolerance_g if tolerance_g not in (None, "") else core.DEFAULT_TOLERANCE_G)
        if tol > core.MAX_TOLERANCE_G:
            raise LedgerInputError("out_of_range", f"tolerance_g must be between 0.000 and {g3(core.MAX_TOLERANCE_G)} g.")
        if corrects_order_id:
            self._order(corrects_order_id)
        oid = "KL-" + uuid.uuid4().hex[:6].upper()
        at = now_iso()
        self.db.execute(
            "INSERT INTO orders (order_id, jeweller_id, karigar_id, item, item_original, gold_weight_g, purity, "
            "agreed_wastage_pct, due_date, order_type, state, created_at, created_by, corrects_order_id, tolerance_g) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (oid, jeweller_id, karigar_id, item, item_original, g3(w), purity, str(pct), due.isoformat(),
             order_type, "DRAFT", at, confirmed_by, corrects_order_id, g3(tol)),
        )
        self._event(oid, confirmed_by, "issue_created",
                    {"gold_weight_g": g3(w), "purity": purity, "agreed_wastage_pct": str(pct),
                     "due_date": due.isoformat(), "tolerance_g": g3(tol), "corrects_order_id": corrects_order_id})
        self.db.commit()
        accept_card = (f"Order {oid}: {item}, {g3(w)} g {purity}, wastage {pct}%, tolerance {g3(tol)} g, due {due.isoformat()}. "
                       f"Reply ACCEPT or DISPUTE.")
        return {"order_id": oid, "state": "DRAFT", "created_at": at, "accept_card": accept_card,
                "send_accept_card_to": karigar_id, "karigar_language": k["language"], "jeweller_name": j["name"]}

    def accept_order(self, order_id, karigar_id, decision) -> dict:
        o = self._order(order_id)
        if karigar_id != o["karigar_id"]:
            raise LedgerInputError("not_a_party", "Only the karigar on this order can accept it.")
        if o["state"] != "DRAFT":
            raise LedgerInputError("bad_state", f"Order is {o['state']}, not DRAFT.")
        decision = str(decision).strip().upper()
        at = now_iso()
        if decision == "ACCEPT":
            self.db.execute("UPDATE orders SET accepted_at=? WHERE order_id=?", (at, order_id))
            self._set_state(order_id, "DRAFT", "ISSUED", karigar_id, "karigar accepted")
            new = "ISSUED"
        elif decision == "DISPUTE":
            self._set_state(order_id, "DRAFT", "DISPUTED", karigar_id, "karigar disputed the issue")
            new = "DISPUTED"
        else:
            raise LedgerInputError("bad_decision", "decision must be ACCEPT or DISPUTE.")
        self.db.commit()
        return {"order_id": order_id, "state": new, "at": at}

    def get_order(self, order_id, requesting_user_id) -> dict:
        o = self._order(order_id)
        self._party_role(o, requesting_user_id)
        d = self.public_order(o)
        d["milestones"] = [dict(r) for r in self.db.execute(
            "SELECT stage, image_url, at FROM milestones WHERE order_id=? ORDER BY id", (order_id,))]
        d["history"] = [dict(r, payload=json.loads(r["payload_json"])) for r in self.db.execute(
            "SELECT at, actor, kind, payload_json FROM events WHERE order_id=? ORDER BY id", (order_id,))]
        for h in d["history"]:
            h.pop("payload_json")
        return d

    def update_order_state(self, order_id, new_state, actor, reason) -> dict:
        o = self._order(order_id)
        self._party_role(o, actor)
        if new_state not in STATES:
            raise LedgerInputError("bad_state", f"Unknown state {new_state}.")
        if (o["state"], new_state) not in GENERIC_TRANSITIONS:
            raise LedgerInputError(
                "transition_not_allowed",
                f"{o['state']} -> {new_state} is not allowed here. ISSUED/RETURNED/SETTLEMENT_PENDING/SETTLED "
                f"are reached only through accept_order, record_return, propose_settlement and close_settlement.",
            )
        self._set_state(order_id, o["state"], new_state, actor, reason or "")
        self.db.commit()
        return {"order_id": order_id, "from": o["state"], "state": new_state}

    # ------------------------------------------------------------------ returns
    def record_return(self, order_id, returned_g, confirmed, confirmed_by) -> dict:
        self._require_confirmed(confirmed, confirmed_by)
        o = self._order(order_id)
        self._party_role(o, confirmed_by)
        if o["state"] not in ("ISSUED", "IN_PROGRESS", "RETURNED", "DISPUTED"):
            raise LedgerInputError("bad_state", f"Cannot record a return while the order is {o['state']}.")
        # The tolerance was fixed when the order was issued and accepted; nobody can change it at return time.
        result = core.calculate_balance(o["gold_weight_g"], returned_g, o["agreed_wastage_pct"], o["tolerance_g"])
        if o["state"] == "RETURNED" and o["returned_g"] == result["returned_g"]:
            # The same weight again (an agent retrying): nothing changes and no second entry is added.
            return {"order_id": order_id, "item": o["item"], "state": "RETURNED", "recorded_at": o["returned_at"],
                    "duplicate": True, "message": "This return weight is already recorded; nothing changed.",
                    **result}
        at = now_iso()
        if o["state"] == "ISSUED":  # never skip a state: pass through IN_PROGRESS explicitly
            self._set_state(order_id, "ISSUED", "IN_PROGRESS", confirmed_by, "return received without milestone")
        prev = o["state"] if o["state"] != "ISSUED" else "IN_PROGRESS"
        self.db.execute("UPDATE orders SET returned_g=?, returned_at=?, balance_json=? WHERE order_id=?",
                        (result["returned_g"], at, json.dumps(result), order_id))
        self._event(order_id, confirmed_by, "return_recorded", result)  # earlier returns stay in history
        if prev != "RETURNED":
            self._set_state(order_id, prev, "RETURNED", confirmed_by, "return weighed and confirmed")
        self.db.commit()
        return {"order_id": order_id, "item": o["item"], "state": "RETURNED", "recorded_at": at, **result}

    # ------------------------------------------------------------------ bills
    def upload_bill(self, image: bytes | None, ext: str, order_id, uploaded_by, bill_type, extracted_fields: dict,
                    field_confidence: dict, image_issues: list) -> dict:
        """Store a slip with the fields read from it.

        With the image bytes, duplicates are found by the image's SHA-256. Chat platforms such as Lyzr do not pass
        attachments to tools, so the image may be missing: then the slip is stored from its read fields alone and a
        slip with exactly the same fields is reported as a possible duplicate (a human decides).
        """
        self._user(uploaded_by)
        if order_id:
            self._party_role(self._order(order_id), uploaded_by)
        fields = extracted_fields or {}
        if image:
            sha = hashlib.sha256(image).hexdigest()
            basis = "image"
        else:
            sha = "fields:" + self._fields_fingerprint(bill_type, fields)
            basis = "fields"
        dup = self.db.execute("SELECT bill_id, order_id, uploaded_by, at FROM bills WHERE sha256=?", (sha,)).fetchone()
        if dup:
            status = "duplicate" if basis == "image" else "possible_duplicate"
            msg = ("This exact image was already submitted." if basis == "image" else
                   "A slip with exactly the same details was already submitted. Ask the user whether this is the same "
                   "slip again; record nothing new unless they say it is a different slip.")
            return {"status": status, "match_basis": basis, "message": msg, "earlier_record": dict(dup)}
        path = self._store_blob(image, "bills", ext)[1] if image else ""
        problems = self._validate_bill(fields)
        low = sorted(k for k, c in (field_confidence or {}).items() if c is None or float(c) < 0.90)
        unreadable = sorted(k for k, v in fields.items() if v is None)
        bid = "BILL-" + uuid.uuid4().hex[:8].upper()
        validation = {"validation_problems": problems, "low_confidence_fields": low,
                      "unreadable_fields": unreadable, "image_issues": image_issues or []}
        self.db.execute(
            "INSERT INTO bills (bill_id, order_id, uploaded_by, sha256, path, bill_type, extracted_json, "
            "validation_json, at) VALUES (?,?,?,?,?,?,?,?,?)",
            (bid, order_id, uploaded_by, sha, path, bill_type, json.dumps(fields, ensure_ascii=False),
             json.dumps(validation), now_iso()),
        )
        self._event(order_id, uploaded_by, "bill_uploaded", {"bill_id": bid, "sha256": sha, "image_stored": bool(image)})
        self.db.commit()
        needs = bool(problems or low or unreadable or image_issues)
        return {"status": "stored", "bill_id": bid, "sha256": sha, "image_stored": bool(image),
                "duplicate_check": basis, "needs_human_confirmation": needs, **validation}

    BILL_KEY_FIELDS = ("karigar_id", "order_ref", "gold_weight_g", "issued_g", "returned_g", "purity",
                       "wastage_pct", "total_inr", "date")

    @staticmethod
    def _fields_fingerprint(bill_type, fields: dict) -> str:
        """Same slip read twice -> same fingerprint.

        Only the key facts count (weights, purity, wastage, amount, date, karigar, order reference), normalised so
        that two readings of one slip match even if the item name is spelled differently or "30" is read as "30.000".
        If none of them is present, the whole set of fields is used.
        """
        def norm_text(v):
            return None if v in (None, "") else " ".join(str(v).split()).casefold()

        def norm_date(v):
            raw = norm_text(v)
            if raw is None:
                return None
            for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y"):
                try:
                    return datetime.strptime(raw, fmt).date().isoformat()
                except ValueError:
                    pass
            return raw

        def norm_num(v, parser, fmt):
            if v in (None, ""):
                return None
            try:
                return fmt(parser("value", str(v).replace("g", "").replace("₹", "").replace(",", "").strip()))
            except (LedgerInputError, ValueError):
                return norm_text(v)

        f = fields or {}
        key = {
            "karigar_id": norm_text(f.get("karigar_id")), "order_ref": norm_text(f.get("order_ref")),
            "gold_weight_g": norm_num(f.get("gold_weight_g"), parse_weight, g3),
            "issued_g": norm_num(f.get("issued_g"), parse_weight, g3),
            "returned_g": norm_num(f.get("returned_g"), parse_weight, g3),
            "purity": None if f.get("purity") in (None, "") else str(f["purity"]).replace(" ", "").upper(),
            "wastage_pct": norm_num(f.get("wastage_pct"), parse_pct, lambda d: str(d.normalize())),
            "total_inr": norm_num(f.get("total_inr"), parse_inr, lambda d: str(d.normalize())),
            "date": norm_date(f.get("date")),
        }
        if all(v is None for v in key.values()):
            def norm(v):
                if isinstance(v, dict):
                    return {k: norm(v[k]) for k in sorted(v)}
                if isinstance(v, list):
                    return [norm(x) for x in v]
                return norm_text(v)
            key = {"all_fields": norm(f), "bill_type": norm_text(bill_type)}
        blob = json.dumps(key, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    @staticmethod
    def _validate_bill(f: dict) -> list[str]:
        problems = []
        for key in ("gold_weight_g", "returned_g", "issued_g"):
            if f.get(key) not in (None, ""):
                try:
                    parse_weight(key, f[key])
                except LedgerInputError as e:
                    problems.append(e.message)
        if f.get("purity") not in (None, "") and f["purity"] not in PURITIES:
            problems.append(f"purity {f['purity']!r} is not 18K/22K/24K.")
        if f.get("wastage_pct") not in (None, ""):
            try:
                p = parse_pct("wastage_pct", f["wastage_pct"])
                if p > 25:
                    problems.append(f"wastage_pct {p}% is unusually high; please confirm.")
            except LedgerInputError as e:
                problems.append(e.message)
        items = f.get("line_items")
        if isinstance(items, list) and items and f.get("total_inr") not in (None, ""):
            try:
                total = sum((parse_inr("line amount", li.get("amount_inr")) for li in items), Decimal(0))
                written = parse_inr("total_inr", f["total_inr"])
                if total != written:
                    problems.append(f"Line items add up to Rs {total} but the written total is Rs {written}.")
            except (LedgerInputError, AttributeError):
                problems.append("Could not check the total against the line items.")
        if f.get("date") not in (None, ""):
            try:
                parse_date("date", f["date"])
            except LedgerInputError as e:
                problems.append(e.message)
        return problems

    def confirm_bill(self, bill_id, confirmed_json: dict, confirmed_by, confirmed) -> dict:
        self._require_confirmed(confirmed, confirmed_by)
        b = self.db.execute("SELECT * FROM bills WHERE bill_id=?", (bill_id,)).fetchone()
        if b is None:
            raise LedgerInputError("unknown_bill", f"Bill {bill_id} not found.")
        if b["order_id"]:
            self._party_role(self._order(b["order_id"]), confirmed_by)
        problems = self._validate_bill(confirmed_json)
        if problems:
            raise LedgerInputError("invalid_bill", "Confirmed values still have problems: " + " ".join(problems))
        at = now_iso()
        self.db.execute("UPDATE bills SET confirmed_json=?, confirmed_by=?, confirmed_at=? WHERE bill_id=?",
                        (json.dumps(confirmed_json, ensure_ascii=False), confirmed_by, at, bill_id))
        self._event(b["order_id"], confirmed_by, "bill_confirmed", {"bill_id": bill_id, "fields": confirmed_json})
        self.db.commit()
        return {"bill_id": bill_id, "confirmed_by": confirmed_by, "confirmed_at": at}

    def crosscheck_bill(self, bill_id) -> dict:
        b = self.db.execute("SELECT * FROM bills WHERE bill_id=?", (bill_id,)).fetchone()
        if b is None:
            raise LedgerInputError("unknown_bill", f"Bill {bill_id} not found.")
        if not b["confirmed_json"]:
            return {"bill_id": bill_id, "crosscheck": "not_checked", "reason": "Bill not confirmed yet."}
        if not b["order_id"]:
            return {"bill_id": bill_id, "crosscheck": "not_checked", "reason": "Bill is not linked to an order."}
        o = self._order(b["order_id"])
        f = json.loads(b["confirmed_json"])
        pairs = [("gold_weight_g", "gold_weight_g", "weight"), ("issued_g", "gold_weight_g", "weight"),
                 ("returned_g", "returned_g", "weight"), ("purity", "purity", "text"),
                 ("wastage_pct", "agreed_wastage_pct", "pct")]
        mismatches, compared = [], []
        for bill_key, order_key, kind in pairs:
            bv, ov = f.get(bill_key), o[order_key]
            if bv in (None, "") or ov in (None, ""):
                continue
            if kind == "weight":
                same = parse_weight(bill_key, bv) == parse_weight(order_key, ov)
                bv_s, ov_s = g3(parse_weight(bill_key, bv)), ov
            elif kind == "pct":
                same = parse_pct(bill_key, bv) == parse_pct(order_key, ov)
                bv_s, ov_s = str(bv), ov
            else:
                same = str(bv).upper() == str(ov).upper()
                bv_s, ov_s = str(bv), ov
            entry = {"field": order_key,
                     "bill": {"value": bv_s, "source": f"bill {bill_id}", "confirmed_by": b["confirmed_by"],
                              "at": b["confirmed_at"]},
                     "ledger": {"value": ov_s, "source": f"order {o['order_id']}", "at": o["created_at"]
                                if order_key != "returned_g" else o["returned_at"]}}
            compared.append(order_key)
            if not same:
                mismatches.append(entry)
        result = "mismatch" if mismatches else ("match" if compared else "not_checked")
        self._event(o["order_id"], None, "bill_crosscheck", {"bill_id": bill_id, "result": result})
        self.db.commit()
        return {"bill_id": bill_id, "order_id": o["order_id"], "crosscheck": result,
                "fields_compared": compared, "mismatches": mismatches}

    # ------------------------------------------------------------------ wastage advisory
    def _wastage_rows(self) -> list[dict]:
        if not self.wastage_csv or not self.wastage_csv.exists():
            return []
        with self.wastage_csv.open(encoding="utf-8") as fh:
            return list(csv.DictReader(fh))

    def get_wastage_range(self, design_type, requesting_user_id, karigar_id=None, claimed_pct=None) -> dict:
        req = self._user(requesting_user_id)
        rows = [r for r in self._wastage_rows() if r["design_type"].strip().lower() == str(design_type).strip().lower()]
        vals = sorted(Decimal(r["wastage_pct"]) for r in rows)
        out = {"design_type": design_type, "records_used": len(vals), "typical_range_pct": [None, None],
               "median_pct": None, "karigar_avg_pct": None, "karigar_records": 0, "claimed_pct": None,
               "position": "insufficient_data"}
        if claimed_pct not in (None, ""):
            out["claimed_pct"] = str(parse_pct("claimed_pct", claimed_pct))
        if len(vals) < 3:
            out["message"] = "Insufficient data for a reliable range"
            return out
        q1, _, q3 = statistics.quantiles(vals, n=4, method="inclusive")
        lo, hi = q1.quantize(Decimal("0.01")), q3.quantize(Decimal("0.01"))
        out["typical_range_pct"] = [str(lo), str(hi)]
        out["median_pct"] = str(Decimal(statistics.median(vals)).quantize(Decimal("0.01")))
        out["range_method"] = "25th to 75th percentile of matching records"
        if out["claimed_pct"] is not None:
            c = Decimal(out["claimed_pct"])
            out["position"] = "below" if c < lo else "above" if c > hi else "within"
        else:
            out["position"] = "not_classified"
        if karigar_id:
            # privacy: the karigar sees their whole history; a jeweller sees only the history
            # this karigar has with that same jeweller.
            if req["role"] == "karigar" and requesting_user_id != karigar_id:
                out["karigar_avg_note"] = "Not shown: another karigar's history is private."
            else:
                mine = [Decimal(r["wastage_pct"]) for r in rows if r["karigar_id"] == karigar_id and
                        (req["role"] == "karigar" or r["jeweller_id"] == requesting_user_id)]
                out["karigar_records"] = len(mine)
                if len(mine) >= 3:
                    out["karigar_avg_pct"] = str((sum(mine) / len(mine)).quantize(Decimal("0.01")))
                else:
                    out["karigar_avg_note"] = "Fewer than 3 shared records for this karigar."
        return out

    # ------------------------------------------------------------------ deadlines
    def get_open_orders(self, user_id, as_of=None) -> dict:
        u = self._user(user_id)
        today = parse_date("as_of", as_of) if as_of else today_ist()
        col = "karigar_id" if u["role"] == "karigar" else "jeweller_id"
        rows = self.db.execute(
            f"SELECT o.*, j.name AS jeweller_name, k.name AS karigar_name FROM orders o "
            f"JOIN users j ON j.user_id=o.jeweller_id JOIN users k ON k.user_id=o.karigar_id "
            f"WHERE o.{col}=? AND o.state NOT IN ('SETTLED','CANCELLED') ORDER BY o.due_date, o.order_id",
            (user_id,),
        ).fetchall()
        orders = []
        for o in rows:
            due = date.fromisoformat(o["due_date"])
            created = datetime.fromisoformat(o["created_at"]).date()
            days_left = (due - today).days
            has_photo = self.db.execute("SELECT 1 FROM milestones WHERE order_id=?", (o["order_id"],)).fetchone() is not None
            last = self.db.execute("SELECT MAX(at) AS at FROM reminders WHERE order_id=?", (o["order_id"],)).fetchone()["at"]
            reminder_allowed = last is None or datetime.now(IST) - datetime.fromisoformat(last) >= timedelta(hours=24)
            window = max((due - created).days, 1)
            midpoint_reached = (today - created).days * 2 >= window
            active = o["state"] in ("ISSUED", "IN_PROGRESS")
            actions = []
            if active and days_left < 0:
                actions.append("overdue_ask_new_date")
            elif active and not has_photo and days_left <= 3:
                actions.append("due_within_72h_no_photo")
            if active and o["order_type"] == "wedding" and midpoint_reached and not has_photo:
                actions.append("wedding_midpoint_ask_ghat_photo")
            item = {"order_id": o["order_id"], "item": o["item"], "due_date": o["due_date"],
                    "days_left": days_left, "state": o["state"], "order_type": o["order_type"],
                    "has_milestone_photo": has_photo, "last_reminder_at": last,
                    "reminder_allowed": reminder_allowed, "suggested_actions": actions}
            if u["role"] == "karigar":
                item["jeweller"] = o["jeweller_name"]
            else:
                item["karigar"] = o["karigar_name"]
            orders.append(item)
        return {"user_id": user_id, "role": u["role"], "as_of": today.isoformat(), "orders": orders}

    def log_reminder(self, order_id, to_role) -> dict:
        self._order(order_id)
        last = self.db.execute("SELECT MAX(at) AS at FROM reminders WHERE order_id=?", (order_id,)).fetchone()["at"]
        if last and datetime.now(IST) - datetime.fromisoformat(last) < timedelta(hours=24):
            raise LedgerInputError("reminder_too_soon", f"A reminder was already sent at {last}. Max one per 24 hours.")
        at = now_iso()
        self.db.execute("INSERT INTO reminders (order_id, to_role, at) VALUES (?,?,?)", (order_id, to_role, at))
        self._event(order_id, None, "reminder", {"to": to_role})
        self.db.commit()
        return {"order_id": order_id, "logged_at": at}

    def log_milestone_photo(self, order_id, image_url, stage, logged_by) -> dict:
        o = self._order(order_id)
        if logged_by != o["karigar_id"]:
            raise LedgerInputError("not_a_party", "Milestone photos come from the karigar on this order.")
        if o["state"] not in ("ISSUED", "IN_PROGRESS"):
            raise LedgerInputError("bad_state", f"Order is {o['state']}; milestones are for ISSUED or IN_PROGRESS orders.")
        at = now_iso()
        self.db.execute("INSERT INTO milestones (order_id, image_url, stage, logged_by, at) VALUES (?,?,?,?,?)",
                        (order_id, image_url, stage, logged_by, at))
        self._event(order_id, logged_by, "milestone", {"stage": stage, "image_url": image_url})
        if o["state"] == "ISSUED":
            self._set_state(order_id, "ISSUED", "IN_PROGRESS", logged_by, f"milestone photo: {stage}")
        self.db.commit()
        return {"order_id": order_id, "state": "IN_PROGRESS", "stage": stage, "logged_at": at,
                "notify_jeweller": o["jeweller_id"]}

    # ------------------------------------------------------------------ settlement
    def propose_settlement(self, order_id, majdoori_inr, proposed_by, dispute_outcome=None) -> dict:
        """dispute_outcome ('karigar' | 'jeweller' | 'none') is only for an order coming out of DISPUTED,
        written exactly as the two parties agreed it. It goes into the summary both must say YES to,
        and is stored (for the trust score) only when the settlement closes."""
        o = self._order(order_id)
        if dispute_outcome not in (None, "", "karigar", "jeweller", "none"):
            raise LedgerInputError("bad_value", "dispute_outcome must be karigar, jeweller or none.")
        if o["state"] != "DISPUTED" and dispute_outcome in ("", "none"):
            # Agents often fill the optional field with "none". With no dispute, "no fault" is already
            # the default, so treat it as absent. Naming a party is still refused below.
            dispute_outcome = None
        if dispute_outcome and o["state"] != "DISPUTED":
            raise LedgerInputError("bad_state", "dispute_outcome is only for an order that is DISPUTED.")
        if proposed_by != o["jeweller_id"]:
            raise LedgerInputError("not_a_party", "The majdoori amount must be confirmed by the jeweller on this order.")
        if o["state"] not in ("RETURNED", "SETTLEMENT_PENDING", "DISPUTED"):
            raise LedgerInputError("bad_state", f"Order is {o['state']}; settlement needs a recorded return.")
        if not o["returned_g"]:
            raise LedgerInputError("bad_state", "No return has been recorded for this order.")
        amt = parse_inr("majdoori_inr", majdoori_inr).quantize(Decimal("0.01"))
        bal = core.calculate_balance(o["gold_weight_g"], o["returned_g"], o["agreed_wastage_pct"],
                                     json.loads(o["balance_json"])["tolerance_g"])
        word = {"WITHIN_TOLERANCE": "within tolerance", "DEFICIT": "DEFICIT", "SURPLUS": "SURPLUS"}[bal["status"]]
        summary = (f"Order #{order_id}: gold {word} {bal['balance_g']} g ({bal['balance_mg']} mg). "
                   f"Majdoori ₹{amt}.")
        if dispute_outcome:
            agreed = {"karigar": "the karigar's position was not upheld",
                      "jeweller": "the jeweller's position was not upheld",
                      "none": "settled by mutual agreement, no fault recorded"}[dispute_outcome]
            summary += f" Dispute outcome agreed: {agreed}."
        summary += " Reply YES to approve or NO to dispute."
        version = (self.db.execute("SELECT COALESCE(MAX(version),0) AS v FROM settlement_proposals WHERE order_id=?",
                                   (order_id,)).fetchone()["v"]) + 1
        at = now_iso()
        self.db.execute(
            "INSERT INTO settlement_proposals (order_id, version, majdoori_inr, summary_text, balance_json, proposed_by, "
            "dispute_outcome, at) VALUES (?,?,?,?,?,?,?,?)",
            (order_id, version, str(amt), summary, json.dumps(bal), proposed_by, dispute_outcome or None, at))
        self._event(order_id, proposed_by, "settlement_proposed", {"version": version, "majdoori_inr": str(amt)})
        if o["state"] != "SETTLEMENT_PENDING":
            self._set_state(order_id, o["state"], "SETTLEMENT_PENDING", proposed_by, f"settlement v{version} proposed")
        self.db.commit()
        return {"order_id": order_id, "summary_version": version, "summary_text": summary,
                "send_to": [o["jeweller_id"], o["karigar_id"]], "balance": bal, "majdoori_inr": str(amt),
                "approvals": {"jeweller_yes": False, "karigar_yes": False},
                "note": "Earlier versions' votes no longer count." if version > 1 else ""}

    def _latest_proposal(self, order_id):
        return self.db.execute("SELECT * FROM settlement_proposals WHERE order_id=? ORDER BY version DESC LIMIT 1",
                               (order_id,)).fetchone()

    def _approvals(self, order_id, version) -> dict:
        votes = {r["role"]: r for r in self.db.execute(
            "SELECT * FROM settlement_votes WHERE order_id=? AND version=?", (order_id, version))}
        return {"jeweller_yes": "jeweller" in votes and votes["jeweller"]["vote"] == "YES",
                "karigar_yes": "karigar" in votes and votes["karigar"]["vote"] == "YES",
                "votes": [{"role": r["role"], "user_id": r["user_id"], "vote": r["vote"], "at": r["at"]}
                          for r in votes.values()]}

    def record_settlement_vote(self, order_id, summary_version, user_id, reply) -> dict:
        o = self._order(order_id)
        role = self._party_role(o, user_id)
        if o["state"] != "SETTLEMENT_PENDING":
            raise LedgerInputError("bad_state", f"Order is {o['state']}, not SETTLEMENT_PENDING.")
        p = self._latest_proposal(order_id)
        if p is None or int(summary_version) != p["version"]:
            raise LedgerInputError("stale_summary",
                                   f"That reply is for summary v{summary_version}; the current summary is "
                                   f"v{p['version'] if p else '?'}. Send the current summary and ask again.")
        word = str(reply).strip().upper().rstrip(".!")
        vote = "YES" if word in YES_WORDS else "NO" if word in NO_WORDS else None
        if vote is None:
            raise LedgerInputError("unclear_reply", "Reply was not a clear YES or NO. Ask again.")
        at = now_iso()
        self.db.execute(
            "INSERT INTO settlement_votes (order_id, version, user_id, role, vote, raw_reply, at) VALUES (?,?,?,?,?,?,?) "
            "ON CONFLICT(order_id, version, user_id) DO UPDATE SET vote=excluded.vote, raw_reply=excluded.raw_reply, at=excluded.at",
            (order_id, p["version"], user_id, role, vote, str(reply), at))
        self._event(order_id, user_id, "settlement_vote", {"version": p["version"], "vote": vote})
        state = "SETTLEMENT_PENDING"
        if vote == "NO":
            self._set_state(order_id, "SETTLEMENT_PENDING", "DISPUTED", user_id, f"{role} replied NO to v{p['version']}")
            state = "DISPUTED"
        self.db.commit()
        appr = self._approvals(order_id, p["version"])
        return {"order_id": order_id, "summary_version": p["version"], "state": state,
                "approvals": {"jeweller_yes": appr["jeweller_yes"], "karigar_yes": appr["karigar_yes"]},
                "votes": appr["votes"], "ready_to_close": appr["jeweller_yes"] and appr["karigar_yes"]}

    def close_settlement(self, order_id, summary_version) -> dict:
        o = self._order(order_id)
        if o["state"] != "SETTLEMENT_PENDING":
            raise LedgerInputError("bad_state", f"Order is {o['state']}, not SETTLEMENT_PENDING.")
        p = self._latest_proposal(order_id)
        if p is None or int(summary_version) != p["version"]:
            raise LedgerInputError("stale_summary", "Approvals must be for the current summary version.")
        appr = self._approvals(order_id, p["version"])
        if not (appr["jeweller_yes"] and appr["karigar_yes"]):
            waiting = [r for r, ok in (("jeweller", appr["jeweller_yes"]), ("karigar", appr["karigar_yes"])) if not ok]
            raise LedgerInputError("approval_missing", "Cannot settle: waiting for YES from " + " and ".join(waiting) + ".")
        at = now_iso()
        self.db.execute("UPDATE orders SET settled_at=?, dispute_lost_by=COALESCE(?, dispute_lost_by) WHERE order_id=?",
                        (at, p["dispute_outcome"] if p["dispute_outcome"] in ("karigar", "jeweller") else None, order_id))
        self._set_state(order_id, "SETTLEMENT_PENDING", "SETTLED", None, f"both parties approved v{p['version']}")
        self.db.commit()
        return {"order_id": order_id, "state": "SETTLED", "settled_at": at, "summary_version": p["version"],
                "majdoori_inr": p["majdoori_inr"], "approvals": appr["votes"]}

    def generate_upi_link(self, order_id) -> dict:
        o = self._order(order_id)
        if o["state"] != "SETTLED":
            raise LedgerInputError("bad_state", "A payment link is generated only after settlement.")
        p = self._latest_proposal(order_id)
        k = self._user(o["karigar_id"])
        link = core.upi_link(k["upi_id"], k["name"], p["majdoori_inr"], order_id)
        return {"order_id": order_id, "share_with": o["jeweller_id"], **link,
                "note": "Link generated only. This does not mean payment was made."}

    def mark_payment_received(self, order_id, confirmed_by) -> dict:
        o = self._order(order_id)
        if confirmed_by != o["karigar_id"]:
            raise LedgerInputError("not_a_party", "Only the karigar (payee) can confirm the payment was received.")
        if o["state"] != "SETTLED":
            raise LedgerInputError("bad_state", "Order is not settled.")
        at = now_iso()
        self.db.execute("UPDATE orders SET paid_at=? WHERE order_id=?", (at, order_id))
        self._event(order_id, confirmed_by, "payment_received", {})
        self.db.commit()
        return {"order_id": order_id, "paid_at": at}

    def update_trust_score(self, karigar_id, order_id) -> dict:
        self._user(karigar_id, "karigar")
        o = self._order(order_id)
        if o["karigar_id"] != karigar_id or o["state"] != "SETTLED":
            raise LedgerInputError("bad_state", "Trust score updates only after this karigar's order is SETTLED.")
        done = self.db.execute("SELECT * FROM orders WHERE karigar_id=? AND state='SETTLED'", (karigar_id,)).fetchall()
        late = sum(1 for r in done if r["returned_at"] and
                   datetime.fromisoformat(r["returned_at"]).date() > date.fromisoformat(r["due_date"]))
        deficits = sum(1 for r in done if r["balance_json"] and json.loads(r["balance_json"])["status"] == "DEFICIT")
        lost = self.db.execute("SELECT COUNT(*) AS n FROM orders WHERE karigar_id=? AND dispute_lost_by='karigar'",
                               (karigar_id,)).fetchone()["n"]
        result = core.trust_score(late, lost, deficits, len(done))
        self.db.execute("INSERT INTO trust_scores (karigar_id, order_id, score, detail_json, at) VALUES (?,?,?,?,?)",
                        (karigar_id, order_id, result["trust_score"], json.dumps(result), now_iso()))
        self.db.commit()
        return {"karigar_id": karigar_id, "share_with": karigar_id, **result}

    # ------------------------------------------------------------------ dhul + digest
    def log_dhul(self, karigar_id, weight_g, date_str, dhul_type, note, confirmed, confirmed_by) -> dict:
        self._require_confirmed(confirmed, confirmed_by)
        self._user(karigar_id, "karigar")
        if confirmed_by != karigar_id:
            raise LedgerInputError("not_a_party", "Dhul is confirmed by the karigar who collected it.")
        w = parse_weight("weight_g", weight_g)
        if w <= 0:
            raise LedgerInputError("out_of_range", "weight_g must be greater than 0.")
        d = parse_date("date", date_str)
        if dhul_type not in ("dust", "filings", "acid_wash"):
            raise LedgerInputError("bad_type", "type must be dust, filings or acid_wash.")
        at = now_iso()
        self.db.execute("INSERT INTO dhul (karigar_id, weight_g, date, dhul_type, note, confirmed_by, at) VALUES (?,?,?,?,?,?,?)",
                        (karigar_id, g3(w), d.isoformat(), dhul_type, note, confirmed_by, at))
        self._event(None, karigar_id, "dhul_logged", {"weight_g": g3(w), "type": dhul_type})
        self.db.commit()
        total = self._dhul_total(karigar_id)
        return {"karigar_id": karigar_id, "logged_weight_g": g3(w), "batch_total_g": total["total_g"],
                "batch_entries": total["entries"], "logged_at": at,
                "note": "Dhul is tracked separately and is never added to any order's balance."}

    def _dhul_total(self, karigar_id) -> dict:
        rows = self.db.execute("SELECT weight_g FROM dhul WHERE karigar_id=?", (karigar_id,)).fetchall()
        return {"total_g": g3(sum((Decimal(r["weight_g"]) for r in rows), Decimal(0))), "entries": len(rows)}

    def get_weekly_digest(self, user_id, week_ending=None) -> dict:
        u = self._user(user_id)
        end = parse_date("week_ending", week_ending) if week_ending else today_ist()
        start = end - timedelta(days=6)
        col = "karigar_id" if u["role"] == "karigar" else "jeweller_id"
        orders = [dict(r) for r in self.db.execute(f"SELECT * FROM orders WHERE {col}=?", (user_id,))]

        def in_week(ts):
            return ts and start <= datetime.fromisoformat(ts).date() <= end

        delivered = [o for o in orders if in_week(o["returned_at"])]
        settled = [o for o in orders if in_week(o["settled_at"])]
        deficits = [{"order_id": o["order_id"], "mg": json.loads(o["balance_json"])["balance_mg"]}
                    for o in delivered if o["balance_json"] and json.loads(o["balance_json"])["status"] == "DEFICIT"]
        surpluses = [{"order_id": o["order_id"], "mg": json.loads(o["balance_json"])["balance_mg"]}
                     for o in delivered if o["balance_json"] and json.loads(o["balance_json"])["status"] == "SURPLUS"]
        pending = Decimal(0)
        pending_orders = []
        for o in orders:
            if o["state"] == "SETTLED" and not o["paid_at"]:
                amt = Decimal(self._latest_proposal(o["order_id"])["majdoori_inr"])
                pending += amt
                pending_orders.append(o["order_id"])
        due_soon = sorted((o["order_id"], o["due_date"]) for o in orders
                          if o["state"] in ("ISSUED", "IN_PROGRESS", "DRAFT") and
                          end <= date.fromisoformat(o["due_date"]) <= end + timedelta(days=7))
        out = {"user_id": user_id, "language": u["language"], "week": [start.isoformat(), end.isoformat()],
               "deliveries_returned": len(delivered), "orders_settled": len(settled),
               "deficits_mg": deficits, "surpluses_mg": surpluses,
               "pending_payments_inr": str(pending.quantize(Decimal("0.01"))), "pending_payment_orders": pending_orders,
               "orders_due_next_7_days": [{"order_id": a, "due_date": b} for a, b in due_soon]}
        if u["role"] == "karigar":
            t = self._dhul_total(user_id)
            out["dhul_batch_total_g"], out["dhul_batch_entries"] = t["total_g"], t["entries"]
        else:
            out["dhul_batch_total_g"] = None
        return out
