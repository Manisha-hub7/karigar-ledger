"""Acceptance tests from the build pack (section 15) that the tool layer can guarantee,
plus the safety rules the backend enforces. Tests 1, 4, 5, 10 and 12 also need the LLM
agents; see TESTING.md for how to run those in Lyzr."""
import base64
import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.core import calculate_balance, trust_score
from app.seed import seed_demo_users
from app.store import Ledger

ROOT = Path(__file__).resolve().parent.parent
TODAY = date.today()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("KL_ALLOW_TEST_TRANSCRIPT", "1")
    monkeypatch.delenv("KL_API_KEY", raising=False)
    led = Ledger(tmp_path / "t.db", tmp_path / "files", ROOT / "knowledge" / "wastage_history.csv")
    seed_demo_users(led)
    return TestClient(create_app(led))


def call(c, tool, **body):
    r = c.post(f"/tools/{tool}", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def ok(c, tool, **body):
    res = call(c, tool, **body)
    assert res["ok"], res
    return res["result"]


def err(c, tool, **body):
    res = call(c, tool, **body)
    assert not res["ok"], res
    return res["error_code"]


def new_order(c, **over):
    body = dict(jeweller_id="J001", karigar_id="K001", item="chain", item_original="ಸರಪಳಿ",
                gold_weight_g="30.000", purity="22K", agreed_wastage_pct="4",
                due_date=(TODAY + timedelta(days=7)).isoformat(), order_type="normal",
                confirmed=True, confirmed_by="J001")
    body.update(over)
    return ok(c, "create_job_issue", **body)


def returned_order(c, returned="28.765"):
    oid = new_order(c)["order_id"]
    ok(c, "accept_order", order_id=oid, karigar_id="K001", decision="ACCEPT")
    ok(c, "record_return", order_id=oid, returned_g=returned, confirmed=True, confirmed_by="J001")
    return oid


# ---------------------------------------------------------------- the pack's acceptance tests
def test_01_nothing_recorded_without_yes(client):
    assert err(client, "create_job_issue", jeweller_id="J001", karigar_id="K001", item="chain",
               gold_weight_g="30.000", purity="22K", agreed_wastage_pct="4",
               due_date="2026-12-18", order_type="normal", confirmed=False,
               confirmed_by="J001") == "confirmation_missing"


def test_01_voice_needs_consent_then_stores_hash(client):
    audio = base64.b64encode(b"fake-ogg-bytes").decode()
    assert err(client, "transcribe", speaker="J001", audio_base64=audio) == "consent_required"
    ok(client, "record_consent", user_id="J001", granted=True)
    r = ok(client, "transcribe", speaker="J001", audio_base64=audio,
           test_transcript="ಇಪ್ಪತ್ತೆರಡು ಕ್ಯಾರೆಟ್ ಮೂವತ್ತು ಗ್ರಾಂ ಸರಪಳಿ ನಾಲ್ಕು ಶೇಕಡಾ ಶುಕ್ರವಾರ")
    assert len(r["sha256"]) == 64 and r["recording_id"].startswith("REC-") and not r["too_short"]


def test_02_accept_moves_to_issued_with_timestamp(client):
    o = new_order(client)
    assert o["state"] == "DRAFT" and "Reply ACCEPT or DISPUTE" in o["accept_card"]
    r = ok(client, "accept_order", order_id=o["order_id"], karigar_id="K001", decision="ACCEPT")
    assert r["state"] == "ISSUED" and r["at"]
    # only the karigar on the order can accept
    o2 = new_order(client)
    assert err(client, "accept_order", order_id=o2["order_id"], karigar_id="K002", decision="ACCEPT") == "not_a_party"


def test_03_return_28_765_gives_35mg_deficit(client):
    oid = new_order(client)["order_id"]
    ok(client, "accept_order", order_id=oid, karigar_id="K001", decision="ACCEPT")
    r = ok(client, "record_return", order_id=oid, returned_g="28.765", confirmed=True, confirmed_by="J001")
    assert (r["allowed_wastage_g"], r["balance_g"], r["balance_mg"], r["status"]) == ("1.200", "0.035", 35, "DEFICIT")
    assert r["state"] == "RETURNED"
    history = [h["payload"].get("to") for h in ok(client, "get_order", order_id=oid,
                                                     requesting_user_id="K001")["history"] if h["kind"] == "state_change"]
    assert history == ["ISSUED", "IN_PROGRESS", "RETURNED"]  # no state skipped


def test_03_tolerance_is_set_per_order_and_fixed_at_issue(client):
    # Default: 20 mg. A 15 mg shortfall is within tolerance.
    d = new_order(client)
    assert "tolerance 0.020 g" in d["accept_card"]
    ok(client, "accept_order", order_id=d["order_id"], karigar_id="K001", decision="ACCEPT")
    r = ok(client, "record_return", order_id=d["order_id"], returned_g="28.785", confirmed=True, confirmed_by="J001")
    assert (r["tolerance_g"], r["status"]) == ("0.020", "WITHIN_TOLERANCE")
    # Agreed 50 mg on the order: the same 35 mg shortfall that is a DEFICIT by default is now within tolerance.
    d = new_order(client, tolerance_g="0.050")
    assert "tolerance 0.050 g" in d["accept_card"]
    ok(client, "accept_order", order_id=d["order_id"], karigar_id="K001", decision="ACCEPT")
    # A tolerance sent at return time is ignored: only the one agreed at issue counts.
    r = ok(client, "record_return", order_id=d["order_id"], returned_g="28.765", confirmed=True,
           confirmed_by="K001", tolerance_g="0.000")
    assert (r["tolerance_g"], r["status"], r["balance_signed_g"]) == ("0.050", "WITHIN_TOLERANCE", "-0.035")
    assert ok(client, "get_order", order_id=d["order_id"], requesting_user_id="J001")["tolerance_g"] == "0.050"
    assert err(client, "create_job_issue", jeweller_id="J001", karigar_id="K001", item="chain",
               gold_weight_g="30.000", purity="22K", agreed_wastage_pct="4", due_date="2026-12-18",
               order_type="normal", confirmed=True, confirmed_by="J001", tolerance_g="0.600") == "out_of_range"


def test_03_same_return_twice_is_recorded_once_but_a_correction_is_kept(client):
    oid = returned_order(client)  # 28.765 recorded
    again = ok(client, "record_return", order_id=oid, returned_g="28.765", confirmed=True, confirmed_by="K001")
    assert again["duplicate"] is True and again["returned_g"] == "28.765"
    fixed = ok(client, "record_return", order_id=oid, returned_g="28.790", confirmed=True, confirmed_by="K001")
    assert "duplicate" not in fixed and fixed["status"] == "WITHIN_TOLERANCE"
    hist = ok(client, "get_order", order_id=oid, requesting_user_id="J001")["history"]
    assert [h["payload"]["returned_g"] for h in hist if h["kind"] == "return_recorded"] == ["28.765", "28.790"]


def test_wastage_range_accepts_percent_sign(client):
    r = ok(client, "get_wastage_range", design_type="chain", requesting_user_id="J001", claimed_pct="4%")
    assert r["claimed_pct"] == "4"


def test_06_same_bill_twice_is_duplicate(client):
    img = base64.b64encode(b"\xff\xd8fake-jpeg").decode()
    first = ok(client, "upload_bill", uploaded_by="J001", image_base64=img, extracted_fields={"gold_weight_g": "30.000"},
               field_confidence={"gold_weight_g": 0.97})
    assert first["status"] == "stored"
    second = ok(client, "upload_bill", uploaded_by="K001", image_base64=img, extracted_fields={})
    assert second["status"] == "duplicate" and second["earlier_record"]["bill_id"] == first["bill_id"]


def test_06_slip_without_image_is_stored_and_same_details_flag_possible_duplicate(client):
    # Lyzr does not pass chat attachments to tools: the slip arrives as fields only.
    fields = {"item": "chain", "item_original": "ಸರಪಳಿ", "karigar_id": "K001", "gold_weight_g": "30.000",
              "purity": "22K", "wastage_pct": "4", "date": "2026-12-13"}
    first = ok(client, "upload_bill", uploaded_by="J001", bill_type="issue_slip", extracted_fields=fields)
    assert first["status"] == "stored" and first["image_stored"] is False and first["duplicate_check"] == "fields"
    # The same slip read again: item spelled differently, weight "30", date in the slip's own format,
    # another bill_type guess -> still a possible duplicate.
    again = dict(fields, item=" Chain ", item_original="ಸರ್ಪಳಿ", gold_weight_g="30", purity="22 k", date="13-12-2026")
    second = ok(client, "upload_bill", uploaded_by="J001", bill_type="unknown", extracted_fields=again)
    assert second["status"] == "possible_duplicate" and second["earlier_record"]["bill_id"] == first["bill_id"]
    # A different slip (another weight) is stored normally.
    other = ok(client, "upload_bill", uploaded_by="J001", bill_type="issue_slip",
               extracted_fields=dict(fields, gold_weight_g="20.000"))
    assert other["status"] == "stored" and other["bill_id"] != first["bill_id"]


def test_05_altered_digit_null_field_needs_confirmation(client):
    img = base64.b64encode(b"slip-with-overwrite").decode()
    r = ok(client, "upload_bill", uploaded_by="J001", image_base64=img,
           extracted_fields={"gold_weight_g": None, "purity": "22K"},
           field_confidence={"gold_weight_g": 0.4, "purity": 0.95})
    assert r["needs_human_confirmation"] and "gold_weight_g" in r["unreadable_fields"]


def test_07_slip_30_500_vs_ledger_30_000_is_mismatch_with_both_sources(client):
    oid = new_order(client)["order_id"]
    img = base64.b64encode(b"issue-slip").decode()
    b = ok(client, "upload_bill", uploaded_by="K001", order_id=oid, image_base64=img, bill_type="issue_slip",
           extracted_fields={"gold_weight_g": "30.500", "purity": "22K"},
           field_confidence={"gold_weight_g": 0.95, "purity": 0.95})
    ok(client, "confirm_bill", bill_id=b["bill_id"], confirmed_json={"gold_weight_g": "30.500", "purity": "22K"},
       confirmed=True, confirmed_by="K001")
    x = ok(client, "crosscheck_bill", bill_id=b["bill_id"])
    assert x["crosscheck"] == "mismatch"
    m = x["mismatches"][0]
    assert m["bill"]["value"] == "30.500" and m["ledger"]["value"] == "30.000"
    assert m["bill"]["source"].startswith("bill") and m["ledger"]["source"].startswith("order")


def test_08_one_yes_is_not_enough(client):
    oid = returned_order(client)
    p = ok(client, "propose_settlement", order_id=oid, majdoori_inr="2500", proposed_by="J001")
    v = p["summary_version"]
    assert "35 mg" in p["summary_text"] and "₹2500.00" in p["summary_text"]
    r = ok(client, "record_settlement_vote", order_id=oid, summary_version=v, user_id="J001", reply="YES")
    assert r["approvals"] == {"jeweller_yes": True, "karigar_yes": False} and not r["ready_to_close"]
    assert err(client, "close_settlement", order_id=oid, summary_version=v) == "approval_missing"
    assert err(client, "generate_upi_link", order_id=oid) == "bad_state"
    r = ok(client, "record_settlement_vote", order_id=oid, summary_version=v, user_id="K001", reply="ಹೌದು")
    assert r["ready_to_close"]
    assert ok(client, "close_settlement", order_id=oid, summary_version=v)["state"] == "SETTLED"
    link = ok(client, "generate_upi_link", order_id=oid)
    assert link["upi_link"].startswith("upi://pay?pa=ravi.demo@upi") and "am=2500.00" in link["upi_link"]
    assert link["share_with"] == "J001"
    ts = ok(client, "update_trust_score", karigar_id="K001", order_id=oid)
    assert ts["share_with"] == "K001" and ts["trust_score"] == 98  # 100 - 1 deficit x 3 + 1 completed


def test_08_dispute_outcome_none_is_ignored_when_not_disputed(client):
    # Lyzr's Settlement Agent sent dispute_outcome="none" for a plain RETURNED order and was refused.
    oid = returned_order(client)
    p = ok(client, "propose_settlement", order_id=oid, majdoori_inr="2500", proposed_by="J001",
           dispute_outcome="none")
    assert "Dispute outcome" not in p["summary_text"]
    # Blaming a party still needs a real dispute.
    assert err(client, "propose_settlement", order_id=oid, majdoori_inr="2500", proposed_by="J001",
               dispute_outcome="karigar") == "bad_state"


def test_08_changed_numbers_restart_approvals(client):
    oid = returned_order(client)
    v1 = ok(client, "propose_settlement", order_id=oid, majdoori_inr="2500", proposed_by="J001")["summary_version"]
    ok(client, "record_settlement_vote", order_id=oid, summary_version=v1, user_id="J001", reply="YES")
    v2 = ok(client, "propose_settlement", order_id=oid, majdoori_inr="2400", proposed_by="J001")["summary_version"]
    assert err(client, "record_settlement_vote", order_id=oid, summary_version=v1, user_id="K001",
               reply="YES") == "stale_summary"
    r = ok(client, "record_settlement_vote", order_id=oid, summary_version=v2, user_id="K001", reply="YES")
    assert r["approvals"] == {"jeweller_yes": False, "karigar_yes": True}


def test_08_no_vote_moves_to_disputed(client):
    oid = returned_order(client)
    v = ok(client, "propose_settlement", order_id=oid, majdoori_inr="2500", proposed_by="J001")["summary_version"]
    assert ok(client, "record_settlement_vote", order_id=oid, summary_version=v, user_id="K001",
              reply="NO")["state"] == "DISPUTED"
    assert err(client, "record_settlement_vote", order_id=oid, summary_version=v, user_id="K001",
               reply="maybe later") == "bad_state"


def test_09_arithmetic_only_through_tool(client):
    r = ok(client, "calculate_balance", issued_g="30.000", returned_g="28.765", agreed_wastage_pct="0")
    assert r["balance_g"] == "1.235" and r["balance_signed_g"] == "-1.235"


def test_10_wastage_range_has_record_count_and_position(client):
    r = ok(client, "get_wastage_range", design_type="chain", requesting_user_id="J001", claimed_pct="5.5")
    assert r["records_used"] == 8 and r["position"] == "above" and r["typical_range_pct"][0] is not None
    few = ok(client, "get_wastage_range", design_type="nose_pin", requesting_user_id="J001")
    assert few["position"] == "insufficient_data" and few["typical_range_pct"] == [None, None]


def test_11_karigar_sees_all_own_orders_sorted_across_jewellers(client):
    new_order(client, due_date=(TODAY + timedelta(days=9)).isoformat())
    new_order(client, jeweller_id="J002", confirmed_by="J002", due_date=(TODAY + timedelta(days=2)).isoformat())
    new_order(client, karigar_id="K002", due_date=(TODAY + timedelta(days=1)).isoformat())  # someone else's
    r = ok(client, "get_open_orders", user_id="K001")
    assert [o["days_left"] for o in r["orders"]] == [2, 9]
    assert {o["jeweller"] for o in r["orders"]} == {"Sri Ganesh Jewellers (demo)", "Meenakshi Gold House (demo)"}
    j = ok(client, "get_open_orders", user_id="J002")
    assert len(j["orders"]) == 1 and "karigar" in j["orders"][0]


# ---------------------------------------------------------------- extra safety rules
def test_privacy_other_party_cannot_read_order(client):
    oid = new_order(client)["order_id"]
    assert err(client, "get_order", order_id=oid, requesting_user_id="K002") == "not_a_party"
    assert err(client, "get_order", order_id=oid, requesting_user_id="J002") == "not_a_party"


def test_karigar_avg_wastage_is_private(client):
    other = ok(client, "get_wastage_range", design_type="chain", requesting_user_id="K002", karigar_id="K001")
    assert other["karigar_avg_pct"] is None
    own = ok(client, "get_wastage_range", design_type="chain", requesting_user_id="K001", karigar_id="K001")
    assert own["karigar_records"] == 5 and own["karigar_avg_pct"] is not None
    jw = ok(client, "get_wastage_range", design_type="chain", requesting_user_id="J001", karigar_id="K001")
    assert jw["karigar_records"] == 4  # only the history K001 has with J001


def test_no_silent_rounding(client):
    assert err(client, "calculate_balance", issued_g="30.0001", returned_g="28.765",
               agreed_wastage_pct="4") == "too_many_decimals"


def test_cannot_jump_states(client):
    oid = new_order(client)["order_id"]
    assert err(client, "record_return", order_id=oid, returned_g="28.765", confirmed=True,
               confirmed_by="J001") == "bad_state"  # still DRAFT
    r = client.post("/tools/update_order_state", json=dict(order_id=oid, new_state="SETTLED", actor="J001"))
    assert r.status_code == 422  # SETTLED is not even an accepted value


def test_reminder_once_per_24h(client):
    oid = new_order(client)["order_id"]
    ok(client, "log_reminder", order_id=oid, to_role="karigar")
    assert err(client, "log_reminder", order_id=oid, to_role="karigar") == "reminder_too_soon"
    assert ok(client, "get_open_orders", user_id="K001")["orders"][0]["reminder_allowed"] is False


def test_milestone_moves_to_in_progress(client):
    oid = new_order(client, order_type="wedding")["order_id"]
    ok(client, "accept_order", order_id=oid, karigar_id="K001", decision="ACCEPT")
    r = ok(client, "log_milestone_photo", order_id=oid, image_url="https://example.com/ghat.jpg", stage="ghat",
           logged_by="K001")
    assert r["state"] == "IN_PROGRESS" and r["notify_jeweller"] == "J001"


def test_dhul_is_separate_and_in_digest(client):
    oid = returned_order(client)
    r = ok(client, "log_dhul", karigar_id="K001", weight_g="1.250", date=TODAY.isoformat(), type="filings",
           note="", confirmed=True, confirmed_by="K001")
    assert r["batch_total_g"] == "1.250"
    assert ok(client, "get_order", order_id=oid, requesting_user_id="K001")["balance"]["balance_g"] == "0.035"
    d = ok(client, "get_weekly_digest", user_id="K001")
    assert d["dhul_batch_total_g"] == "1.250" and d["deficits_mg"] == [{"order_id": oid, "mg": 35}]


def test_sample_orders_knowledge_matches_calculator():
    data = json.loads((ROOT / "knowledge" / "sample_orders.json").read_text(encoding="utf-8"))
    for o in data["orders"]:
        r = calculate_balance(o["gold_weight_g"], o["returned_g"], o["agreed_wastage_pct"])
        for k, v in o["balance"].items():
            assert r[k] == v, (o["order_id"], k)


def test_trust_score_formula_caps():
    assert trust_score(0, 0, 0, 50)["trust_score"] == 100
    assert trust_score(10, 5, 10, 0)["trust_score"] == 0


def test_call_log_records_tool_and_outcome(client):
    new_order(client)
    err(client, "record_return", order_id="KL-NOPE00", returned_g="1.000", confirmed=True, confirmed_by="J001")
    calls = client.get("/admin/calls").json()["calls"]
    assert [(c["tool"], c["outcome"]) for c in calls[-2:]] == [("create_job_issue", "ok"), ("record_return", "unknown_order")]
    assert calls[-1]["args"]["order_id"] == "KL-NOPE00"
