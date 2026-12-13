# Final status (Phase 9, 2026-12-13)

## Final fresh run

The tool server had just been redeployed, so the ledger was empty. All 14 messages of the full flow were sent in one new Manager chat (order KL-8DADE0), and every tool call was checked against the server log.

| # | Message | Server calls (UTC) | Result |
|---|---|---|---|
| 0 / 0b | Issue 30 g 22K chain, 4%, due 2026-12-20, then YES | create_job_issue, confirmed_by J001 (14:28:17) | PASS: read-back first, Kannada accept card |
| 1 | K001: ACCEPT | accept_order (14:28:34) | PASS: ISSUED with timestamp |
| 2 / 2b | K001: returned 28.765 g, then YES | record_return 28.765, confirmed_by K001 (14:29:24), get_wastage_range | **FAIL (display only)**: the return was recorded correctly, but the reply showed only the wastage advice, without the result card (balance and formula) |
| 3 | J001: is 4% normal for a chain? | get_wastage_range (14:31:23) | PASS: 3.78–4.18%, 8 records |
| 4 | J001: due soon? | get_open_orders | PASS |
| 5 | Settle with ₹2500 | propose_settlement | PASS: version 1, 35 mg deficit, both must approve |
| 6 | J001: YES | record_settlement_vote J001 | PASS: "Karigar approval: not yet received" |
| 7 | K001: YES | record_settlement_vote K001, close_settlement, generate_upi_link, update_trust_score | PASS: SETTLED, trust score 98 with formula |
| 7b | J001: UPI link | (link from step 7) | PASS: `upi://pay?...am=2500.00...` to J001 only |
| 8 / 8b | K001: 0.120 g dust, then YES | log_dhul, confirmed_by K001 | PASS: read-back first, kept apart from orders |
| 9 | J001: weekly digest | get_weekly_digest | PASS: 1 delivery, 35 mg deficit, ₹2500 pending |

**Fix:** added Manager rule R10, "Result card first": after `record_return`, the reply starts with the Ledger Engine's result card, with the numbers copied exactly. Advice comes after it.

**Rerun after the fix** (new chat, order KL-9C02E3): issue, YES, ACCEPT, return 28.765 g, YES. The reply now starts with the result card: "Issued 30.000 g | Returned 28.765 g, Wastage allowed (4%): 1.200 g, Formula: ... balance = 28.765 - 28.800 = -0.035 g, Balance: 0.035 g | Status: DEFICIT", followed by the wastage advice. PASS.

Also seen: the Kannada accept card again had the Hindi word अथवा and the English word "chain". This is already listed for native-speaker review.

## Secret scan

| Where | Result |
|---|---|
| Tracked files | Key not found |
| Every commit in the git history | Key not found; no other key patterns (`sk-`, `ghp_`, `AKIA`, private keys) |
| Untracked files in the project | Key not found |
| `.secrets/`, `data/`, `tools/`, `.venv/`, `.env` | Gitignored, never committed |
| Docs and slide outline | No screenshots; the only images are the 13 generated test images |
| GitHub repository | Private |
| **Local screenshot** | During setup, one screenshot of the Lyzr tool settings captured the server key. It is in the Claude app's own session data on this computer, not in the repo or the docs. The key protects only the demo server with fictional users, but rotate it before any real use (see below). |

## Complete, partial, roadmap

| Status | Item |
|---|---|
| **Complete** | Tool server: 23 tools, Decimal maths, state machine, audit log, 28 unit tests |
| **Complete** | 9 Lyzr agents plus the Manager, routing and relay rules |
| **Complete** | Full flow, issue to digest, through the chat |
| **Complete** | Two-party settlement enforced by the server; UPI link; trust score |
| **Complete** | Privacy: per-party order access; wastage records kept off Lyzr |
| **Complete** | Duplicate returns and slips; corrections that keep the history |
| **Complete** | 8 negative tests |
| **Partial** | Languages: Kannada, Hindi and Tamil work, but the wording is not yet reviewed by a native speaker, and some cards stay in English or mix in Hindi |
| **Partial** | Photos: accurate on generated images; not yet tested on real phone photos; slip images are not kept as evidence through Lyzr |
| **Partial** | Hosting: works on Render's free plan, but the ledger resets on sleep or deploy |
| **Roadmap** | WhatsApp channel: verified sender identity, voice notes, slip photos kept as evidence |
| **Roadmap** | Voice notes (the server side is built and unit-tested; it needs a channel that passes audio) |
| **Roadmap** | Persistent database (Postgres or Supabase) |
| **Roadmap** | Text-to-speech for the digest; pilot with a real jeweller and karigars |

## Three weak points (and what to say about them)

1. **Identity is self-declared.** Anyone can type "I am J001" and confirm as that person. The server checks that the confirmer is a party to the order, but not that the sender really is that party. *Answer:* a WhatsApp channel ties each message to a verified phone number; the confirmation rules stay the same.
2. **LLM behaviour varies from run to run.** The final run still found a reply that left out the result card, and Kannada cards sometimes mix in Hindi. *Answer:* every rule that protects gold or money is enforced by the server, so a wording slip can never change a record. The test report lists all 14 failures and their fixes.
3. **Speed and hosting.** Replies take 10–100 s on Lyzr, and the free server wipes its data when idle. *Answer:* fine for a pilot conversation over WhatsApp, where nobody waits on a screen. Moving to a paid instance and a persistent database is a configuration change, not a redesign.

## Needs you

- **Rotate the server key before any real use.** Make a new long random value, set it as `KL_API_KEY` in Render → karigar-ledger-tools → Environment, and paste the same value into the `X-API-Key` default header of the Lyzr tool set (Connections → Tools → Edit). Do not paste it in chat.
- **Native-speaker review** of the Kannada accept card and read-backs.
- **Before the demo:** open the health link 10 minutes ahead (see [DEMO_SCRIPT.md](DEMO_SCRIPT.md)).
