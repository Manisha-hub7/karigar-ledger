# Setup: tool server and Lyzr agents

A Manager plus 9 agents on Lyzr, backed by a small FastAPI tool server. The server does all the math and holds all the rules that must never depend on an LLM.

```
agents/          source prompts (front matter = name, description, model, temp, tools, knowledge)
app/core.py      the only calculator: balance, trust score, UPI link (Decimal, never rounds silently)
app/store.py     SQLite ledger: state machine, confirmations, two-party settlement, privacy, audit log
app/api.py       every tool as POST /tools/<name>
knowledge/       files to upload to Lyzr knowledge bases (wastage data is synthetic demo data)
scripts/build.py builds dist/lyzr (paste-ready agent cards) and dist/openapi (one tool spec per agent)
tests/           acceptance tests from the pack
docs/TESTING.md  chat scripts for the tests that need the live agents
```

## 1. Run the tool server

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
$env:KL_API_KEY = "pick-a-long-random-string"
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Lyzr runs in the cloud, so it needs a public HTTPS URL. **Set `KL_API_KEY` before you expose it.** Without it, anyone with the URL can call the tools.

- **Render (current):** `render.yaml` is a Blueprint for one free web service. In Render, choose New > Blueprint, pick this repo, and enter `KL_API_KEY` when prompted. Free instances sleep after 15 idle minutes (the first call takes about a minute), and the SQLite ledger is lost on sleep, restart or deploy. Demo users are re-seeded.
- **Tunnel (backup):** `scripts\start_demo.ps1` runs uvicorn plus a Cloudflare quick tunnel. Its URL changes on every restart.

| Env var | Default | Purpose |
|---|---|---|
| `KL_API_KEY` | unset (open) | Required `X-API-Key` header on every tool call |
| `KL_DATA_DIR` | `./data` | SQLite DB plus stored audio and bill images |
| `KL_SEED_DEMO` | `1` | Seed demo users J001, J002 (jewellers) and K001, K002 (karigars) |
| `OPENAI_API_KEY` | unset | Speech-to-text for `transcribe` |
| `KL_STT_MODEL` | `gpt-4o-transcribe` | STT model (`whisper-1` also works) |
| `KL_ALLOW_TEST_TRANSCRIPT` | unset | `1` lets `transcribe` accept `test_transcript`. Demo only; leave it off in real use |

Register real users with `POST /admin/users` (`user_id, role, name, language, upi_id`).

## 2. Build the Lyzr pack

```powershell
.\.venv\Scripts\python scripts\build.py --base-url https://YOUR-PUBLIC-URL
.\.venv\Scripts\python scripts\compact_spec.py
```

- `dist/lyzr/ALL_AGENTS.md` has one card per agent with name, description, model, temperature, tools, knowledge, and the full instructions (global rules already prepended).
- `dist/openapi/all_tools.lyzr.json` is the one to import: all 23 tools, OpenAPI 3.0, minified, with no API-key parameter shown to the model. `dist/openapi/<agent>.json` lists each agent's tools for reference.

## 3. Set up in Lyzr Agent Studio

1. Create agents 01 to 09 from their cards. Use the Description field exactly as written; the Manager routes on it.
2. Add the tools once: Connections > Tools > New > Custom Tool (OpenAPI). Paste `all_tools.lyzr.json`, set **Default Headers** to `{"Content-Type": "application/json", "X-API-Key": "<your key>"}`, untick **Enhance Descriptions**, then Add Tool. Lyzr creates one tool per operation (`openapi-<tool set name>-<tool>`).
3. In each agent's Tools section, add only the tools listed on its card (each needs a one-line instruction). Upload knowledge: `jewellery_glossary.md` and `settlement_policy.md` to Wastage Advisor (keep `wastage_history.csv` and `sample_orders.json` off Lyzr: the server reads the history itself, and records in a knowledge base can be quoted), `jewellery_glossary.md` to Voice Intake, `settlement_policy.md` to Settlement Agent.
4. If the public URL changes, open each tool on Connections > Tools ("..." > Edit). In its OpenAPI Config, change only `base_url`, then click Update. The key in `default_headers` stays as it is.
5. Create the Manager (00), add 01 to 09 as managed agents, and turn on Memory. Turn on Human-in-the-loop for settlement and disputes if your version has it.
6. Test each agent alone (docs/TESTING.md), then through the Manager.

## Changes from the original pack, and why

The pack's flows are kept. Several rules moved from prompts into code so an LLM slip can't break them:

| Pack | Here | Why |
|---|---|---|
| `close_settlement(order_id, jeweller_yes, karigar_yes)` | `propose_settlement` → `record_settlement_vote` → `close_settlement(order_id, summary_version)` | With booleans, the LLM could just pass `true, true`. Now the server stores each YES against a summary version and refuses to close without both. A new version cancels old votes. |
| `generate_upi_link(upi_id, name, amount_inr, …)` | `generate_upi_link(order_id)` | The amount and payee come from the settled record, not the LLM. Only works after SETTLED. |
| `calculate_balance` for returns | `record_return` (records and calculates) and `calculate_balance` (what-if, records nothing) | Returns are stored and the state machine advances in one step. |
| Manager tracks state in memory | `get_order`, `update_order_state`, `accept_order` | The database is the source of truth, and illegal transitions are refused. ISSUED → RETURNED passes through IN_PROGRESS explicitly, so no state is skipped. |
| "confirmed=true" in the prompt | Every write that comes from voice or an image requires `confirmed: true` and a `confirmed_by` who is a party to the order | Pack rule 1 and Verifier check V3, enforced in code. |
| Prompts ask for privacy | `get_order` and `get_open_orders` return only the caller's own orders; a karigar's average wastage is shown only to them, or to a jeweller for their shared history | Pack rule 4 and Verifier check V6. |
| Reminder at most once per 24 h | `log_reminder` refuses a second one | Pack Deadline Guardian rule 5. |
| Voice Intake resolves "Friday" to a date | Keeps the spoken phrase and asks the user to confirm the date | Date arithmetic is math (G1). |
| Scale Reader converts units | Asks the user to switch the scale to grams | Unit conversion is math (G1). |
| Verifier V1 rejects any untraced number | Allows read-backs that are clearly questions awaiting YES | Otherwise every read-back gets rejected. |
| (none) | `mark_payment_received`, `dispute_outcome` on a re-proposal | The weekly digest needs pending payments, and the trust score needs "disputes lost". Both come only from what the two parties agree. |

Every tool returns HTTP 200 with `{"ok": true, "result": …}` or `{"ok": false, "error_code", "message"}`, so the agent always gets a readable reason.

## Not included

- WhatsApp channel wiring (Lyzr's or your own webhook), which needs your WhatsApp Business account.
- Text-to-speech for the digest.
- SQLite is single-instance. Use Postgres for anything beyond a demo.

## Tests

```powershell
.\.venv\Scripts\python -m pytest -q
```
