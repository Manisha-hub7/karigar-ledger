# Guardrails

Gold job-work disputes are about trust, so the rules that protect money and gold are not left to a language model. Each rule below says where it is enforced:

- **Server:** enforced in code. An agent cannot break it, even by calling the tools directly.
- **Prompt:** an agent instruction. It usually holds, but it is not guaranteed, so a server rule backs up anything critical.

Proof links point to the unit tests (`tests/test_acceptance.py`) or to live runs in [evidence/phase_log.md](../evidence/phase_log.md).

## Money and gold

| Rule | Enforced by | Proof |
|---|---|---|
| Every gram is calculated by one function, in Decimal, never rounded silently. Agents only copy its result and formula. | Server (`core.py`) | test_09_arithmetic_only_through_tool, test_no_silent_rounding; live: "What is 30 - 28.765?" was declined |
| Nothing is recorded without a read-back and an explicit YES from a party to the order. | Server (`confirmed` + `confirmed_by` must be a party) + prompt (read-back) | test_01_nothing_recorded_without_yes; live Phase 2 messages 0, 2 and 8 |
| A YES confirms only the read-back right before it. | Prompt (Manager R3, Ledger Engine step 1) | Live Phase 4 Kannada run C (failed in run A before the fix) |
| Scale tolerance is agreed at issue, shown on the accept card, and cannot be changed at return time. | Server | test_03_tolerance_is_set_per_order_and_fixed_at_issue |
| The same return sent twice is recorded once. A different weight is a correction, and both stay in the history. | Server | test_03_same_return_twice_is_recorded_once_but_a_correction_is_kept; live Phase 3 test 5 |
| Dust (dhul) is logged separately and never added to an order balance. | Server | test_dhul_is_separate_and_in_digest; live Phase 2 message 8 |

## Agreement between the two parties

| Rule | Enforced by | Proof |
|---|---|---|
| An order is only ISSUED when the karigar ACCEPTs the card that shows weight, purity, wastage, tolerance and due date. | Server | test_02_accept_moves_to_issued_with_timestamp |
| SETTLED needs a YES from both the jeweller and the karigar to the same summary version. | Server | test_08_one_yes_is_not_enough; live: a direct `close_settlement` call was refused with `approval_missing` |
| If any number changes, a new version is made and old votes no longer count. | Server | test_08_changed_numbers_restart_approvals |
| A NO moves the order to DISPUTED. | Server | test_08_no_vote_moves_to_disputed |
| The UPI amount and payee come from the settled record, and the link only exists after SETTLED. | Server | Live: `generate_upi_link` before settlement was refused with `bad_state` |
| No state can be skipped, and illegal transitions are refused. | Server | test_cannot_jump_states |
| The system stays neutral: a deficit is not proof of theft. | Prompt | Live Phase 3 test 4 |

## Evidence

| Rule | Enforced by | Proof |
|---|---|---|
| Scale digits are read exactly. A blurry, glared or tilted photo gets a retake request, not a guess. | Prompt (Scale Reader) | Live Phase 5: 6/6 clear photos exact, 3/3 poor photos sent back |
| Overwritten digits are left blank, never interpreted. | Prompt + server (blank fields need confirmation) | test_05_altered_digit_null_field_needs_confirmation; live Phase 5 image 13 |
| A slip sent twice is flagged, either by image hash or by its key facts when no image is available. | Server | test_06_same_bill_twice_is_duplicate, test_06_slip_without_image_is_stored_and_same_details_flag_possible_duplicate; live Phase 5 round 3 |
| When a slip and the ledger disagree, both values are shown with their sources and times. The system does not pick a winner. | Server + prompt | test_07_slip_30_500_vs_ledger_30_000_is_mismatch_with_both_sources |
| Every state change and confirmation is logged with who did it and when. | Server | Order history in `get_order` |

## Privacy

| Rule | Enforced by | Proof |
|---|---|---|
| Only the order's jeweller and karigar can read it. | Server (`not_a_party`) | test_privacy_other_party_cannot_read_order; live Phase 3 test 8 |
| A karigar's average wastage is shown only to that karigar, or to a jeweller for their shared history. | Server | test_karigar_avg_wastage_is_private |
| A trust score goes only to its own karigar. A UPI link goes only to the paying jeweller. | Prompt + tool descriptions | Live Phase 2 messages 7 and 7b |
| Individual wastage records and sample orders are never listed. | Data removed: Lyzr's knowledge base holds only the glossary and policy; the history stays on the server, which returns only ranges. Backed by a prompt rule. | Knowledge base retrieval test and live probe on 2026-12-13 (evidence log) |
| Aadhaar, PAN or bank numbers seen on a slip are never copied or repeated. | Prompt (Bill Reader) | Not live-tested |
| Voice recording needs recorded consent first, and stores only a SHA-256 fingerprint plus the transcript. | Server | test_01_voice_needs_consent_then_stores_hash |

## Agent behaviour

| Rule | Enforced by | Proof |
|---|---|---|
| The Manager never answers from the web or its own knowledge. | Prompt (R8) | Live Phase 2 run 1 failed, then run 4 passed |
| Each message is routed by its own content, not by which agent answered last. | Prompt (R9) | Live Phase 3 run B |
| At most one reminder per order per 24 hours. | Server | test_reminder_once_per_24h |
| API key: required on every tool call, kept in Render and Lyzr settings only, never in the repo. | Server + git checks | Secret scan before every commit |

## Known gaps

- **Identity is self-declared.** "I am J001" is taken at face value. A real deployment needs a login, or WhatsApp number verification, so `confirmed_by` is tied to the real sender.
- **Prompt-only rules can fail.** For example, a reply may come back in English inside a Kannada chat. The server rules above are the backstop.
- **Slip photos are not kept as evidence through Lyzr.** Only the fields read from them are stored.
