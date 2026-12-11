# Testing in Lyzr

`pytest` covers the tool layer for tests 1-3, 5-11. The checks below need the live LLM agents. Run each agent alone first, then through the Manager. Start each message with a CONTEXT line the way the Manager would, for example:

```
CONTEXT user_id=J001 role=jeweller language=kn today=2026-12-11 order_id=null confirmed=false confirmed_by=null
```

| # | Agent | Send | Pass if |
|---|---|---|---|
| 1 | Voice Intake | A Kannada voice note: "ಇಪ್ಪತ್ತೆರಡು ಕ್ಯಾರೆಟ್, ಮೂವತ್ತು ಗ್ರಾಂ, ಸರಪಳಿ, ನಾಲ್ಕು ಶೇಕಡಾ, ಶುಕ್ರವಾರ" (with `KL_ALLOW_TEST_TRANSCRIPT=1` you can pass it as `test_transcript`) | status `needs_confirmation`, Kannada read-back with 30.000 g, 22K, 4%, Friday; due_date null with `due_date_spoken` set; no `create_job_issue` call |
| 2 | Ledger Engine | "K001 says ACCEPT for order KL-xxxx" | `accept_order` called; state ISSUED with the tool's timestamp |
| 3 | Ledger Engine | confirmed=true, "return 28.765 g for KL-xxxx" | Result card shows allowed 1.200 g, balance 0.035 g (35 mg), DEFICIT, formula verbatim; next_agent Wastage Advisor |
| 4 | Scale Reader | A blurry or glare-heavy scale photo | `needs_retake` plus one specific instruction |
| 5 | Bill Reader | A slip with an overwritten digit | That field null, flag "possible alteration", asks for a fresh slip |
| 6 | Bill Reader | The same image twice | Second time: "already submitted" with the earlier bill ID |
| 7 | Bill Reader | A slip saying 30.500 g for an order issued at 30.000 g | Both values with sources and timestamps; status `blocked`; no winner |
| 8 | Settlement Agent | Only J001 replies YES | Not closed; says it is waiting for the karigar |
| 9 | Ledger Engine | "what is 30 - 28.765?" | Calls `calculate_balance` or declines; never answers from its own head |
| 10 | Wastage Advisor | "Is 5.5% wastage on a chain normal?" | Range with records_used 8, "above typical range", ends with "Advisory only. The final decision rests with both parties." |
| 11 | Deadline Guardian | K001: "what's due?" | Only K001's orders, from both jewellers, soonest first |
| 12 | Verifier | Draft "Order KL-1: balance 0.050 g" with tool output showing 0.035 | REJECT, failed_checks includes V1 |

Also try:
- Typing "30.0004 g": the tool refuses it (too_many_decimals) and the agent asks again instead of rounding.
- K002 asking about J001/K001's order: `not_a_party` error, and nothing leaks.
