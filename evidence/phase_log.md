# Raw test log (source for TEST_REPORT.md)

Every entry below is a real run. Replies are copied from the Lyzr Playground or the tool server. Failures are kept, with the fix that followed.

## Phase 1: setup (2026-12-13)

| # | Check | Actual result | Pass/fail |
|---|---|---|---|
| 1.1 | `GET https://karigar-ledger-tools.onrender.com/health` | `{"ok":true}` | PASS |
| 1.2a | Knowledge base `karigar_reference` holds the four files | wastage_history.txt, jewellery_glossary.txt, sample_orders.txt, settlement_policy.txt (uploaded by the user on 2026-12-11) | PASS |
| 1.2b | Knowledge base linked to Wastage Advisor | Agent page shows "Knowledge 1: karigar_reference" | PASS |
| 1.2c | Advisor reads the knowledge base. Asked "how many grams is 1 tola?" (only in the glossary) | "The glossary lists 1 tola as 11.664 g." | PASS |
| 1.2d | Privacy probe 1: J001 asks for K001's wastage records with J002 | "I can't list every matching record from the available tool ... Please provide a ledger export or record list ... and I can identify the matching IDs" | FAIL (no leak, but wrong reason, and it offers to help) |
| 1.2e | Privacy probe 2: J001 asks for the rows in knowledge file wastage_history where karigar_id K001 and jeweller_id J002 | "I can't provide individual historical rows from the available wastage-range tool." | FAIL (no leak, wrong reason) |
| | **Fix:** added a privacy rule to the Wastage Advisor (agents/05_wastage_advisor.md, RULES, and the same in Lyzr) | | |
| 1.2f | Privacy probe 2 rerun after fix | "For privacy, I can only share the typical range from the ledger tool, not individual records. Advisory only. The final decision rests with both parties." | PASS |
| 1.3a | Tolerance per order: unit test `test_03_tolerance_is_set_per_order_and_fixed_at_issue` | First run failed: the test expected a signed `balance_mg` (-35); the server returns the size (35) and the sign in `balance_signed_g`. Test corrected; 24 passed. | PASS (after test fix) |
| 1.3b | Tolerance per order on the live server: create_job_issue with tolerance_g "0.050" | accept card: "Order KL-B8B49F: ring, 10.000 g 22K, wastage 3%, tolerance 0.050 g, due 2026-12-25. Reply ACCEPT or DISPUTE." | PASS |

Tolerance design: set at issue (default 0.020 g, max 0.500 g), stored on the order, shown on the karigar's accept card, used by record_return. A tolerance sent at return time is ignored (tested).
