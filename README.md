# Karigar Ledger

**A trusted gold job-work ledger for jewellers and karigars, built as a multi-agent system on Lyzr.**

Team **Spectra** · Tech4Bharat GAVS Hackathon · Jeweltech theme

A jeweller gives a karigar gold by weight. The karigar returns jewellery, keeping an agreed wastage. When a few hundred milligrams go missing, each side has only its own notebook. Karigar Ledger keeps one shared record that both sides confirm, in their own language, from typed messages or photos of the scale and slips.

## What it does

- **Issue, accept, return, settle** in plain Kannada, Hindi, Tamil or English
- **Reads photos** of scale displays and handwritten job-work slips, and asks for a retake instead of guessing
- **Reads every number back** and saves nothing until a party to the order says YES (or ಹೌದು, हाँ, ஆம்)
- **Calculates in code, never in the AI:** allowed wastage, expected return and balance, with the formula shown
- **Settles only when both sides say YES** to the same summary, then produces a UPI link for the agreed labour charge
- **Gives wastage advice from data** and a trust score, sends due-date reminders, keeps a dust (dhul) log, and writes a weekly digest
- **Keeps data private:** nobody sees another person's orders, rates or scores

## How it works

A Manager agent routes each message to one of 8 specialist agents on Lyzr. The agents understand language and images. Every number, state change, approval and privacy check happens in a FastAPI tool server (23 tools, Decimal arithmetic, a state machine and an audit log) that the agents can only reach through fixed tools. **The language models talk; the tool server decides.**

## Proof

| | |
|---|---|
| Unit tests | 28 pass (`pytest -q`) |
| Full flow through the chat | 14 of 14 steps, from issue to digest |
| Negative tests | 8 of 8: one-sided settlement, arithmetic, pressure to blame, edits, privacy, blurry photo, duplicate slip, overwritten digit |
| Languages | Kannada, Hindi, Tamil |
| Photos (generated test images) | 6/6 clear scales exact, 3/3 poor photos sent back, 18/18 slip fields exact |

14 failures were found during testing and fixed. Each one is recorded in the test report.

## Documents

| Document | Contents |
|---|---|
| [docs/FINAL_STATUS.md](docs/FINAL_STATUS.md) | Final run, secret scan, what is complete, partial or roadmap, weak points |
| [docs/TEST_REPORT.md](docs/TEST_REPORT.md) | Every test, result, failure and fix |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Diagrams: agents and tools, order life cycle, one write end to end |
| [docs/GUARDRAILS.md](docs/GUARDRAILS.md) | Each safety rule, where it is enforced, and its proof |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | The 5-minute demo, with narration |
| [docs/Karigar_Ledger_Pitch.pptx](docs/Karigar_Ledger_Pitch.pptx) | 11-slide pitch deck, with speaker notes |
| [docs/SUBMISSION.md](docs/SUBMISSION.md) | Ready-to-paste submission text |
| [docs/SETUP.md](docs/SETUP.md) | Run the server and set up the Lyzr agents |
| [evidence/](evidence/) | Raw test log and the test images |

## Limits and roadmap

- **Identity is typed** ("I am J001"), not verified. Next: a WhatsApp channel that ties each message to a verified number.
- **Voice:** works today through phone keyboard dictation, with the read-back catching misheard digits. Full voice notes need a channel that passes audio (WhatsApp). The server side (consent, audio fingerprint, transcription) is built and unit-tested.
- **Slip photos** are stored as the fields read from them, not as images, because Lyzr does not pass attachments to tools.
- **Hosting:** the free server resets when idle. Next: a persistent database.
- **Kannada wording** needs review by a native speaker. Test photos were generated, so real-world accuracy still needs to be measured.

The demo users J001, J002, K001 and K002 are fictional, and the wastage history is synthetic.
