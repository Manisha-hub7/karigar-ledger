# Submission text (copy and paste)

Use whichever pieces the submission form asks for. Fill in the two links marked ⟨…⟩ once you have them.

## Project name
Karigar Ledger

## Track
JewelTech

## One-line description
One shared gold job-work ledger that jewellers and karigars both confirm, in their own language, by text or a photo of the scale.

## Short description (about 50 words)
Jewellers give gold to karigars by weight, and both sides keep their own notebooks, so a few milligrams turn into disputes and delayed payments. Karigar Ledger is a multi-agent system on Lyzr that records every issue, return and settlement once, confirmed by both sides, with all the maths done in code.

## Full description (about 200 words)
**Problem.** In gold job-work, a jeweller issues gold by weight and the karigar returns jewellery minus an agreed wastage. Each side keeps its own record, often from memory, so small differences become arguments, and the karigar's labour payment waits until they are settled.

**Solution.** Karigar Ledger keeps one shared record. A Manager agent on Lyzr routes each message to eight specialist agents. They read Kannada, Hindi, Tamil or English, read scale displays and handwritten slips from photos, and read every value back before anything is saved. Every calculation, state change, approval and privacy check happens in a FastAPI tool server that the agents reach only through 23 fixed tools. An order is settled only when both the jeweller and the karigar say YES to the same summary. Only then does the system produce a UPI link for the agreed labour charge and update the karigar's trust score.

**Evidence.**
- 28 unit tests pass.
- The full flow, from issue to weekly digest, passed through the live chat (14 of 14 steps).
- 8 of 8 negative tests pass, including a one-sided settlement attempt that the server refused.
- Tested live in Kannada, Hindi and Tamil.
- On generated test photos: 6/6 clear scale displays read exactly, and 18/18 slip fields read correctly.
- We found 14 failures during testing and documented each one with its fix.

## How to try it
- Open ⟨Lyzr agent link⟩ and send: `I am jeweller J001. Issue 30 grams of 22K gold to karigar K001 for a chain, agreed wastage 4%, due 2026-12-20, normal order.` Then reply `YES`.
- The first reply can take up to a minute while the free server wakes.
- Demo users are fictional: jewellers J001 and J002, karigars K001 and K002.

## Links
| Item | Link |
|---|---|
| Code | https://github.com/Manisha-hub7/karigar-ledger (make the repo public first, or add the judges as collaborators) |
| Live agent | ⟨Lyzr agent link, from Deploy → Publish⟩ |
| Demo video | ⟨YouTube unlisted or Google Drive link⟩ |
| Slides | `docs/Karigar_Ledger_Pitch.pptx` |
| Test report | `docs/TEST_REPORT.md` |

## Tech stack
Lyzr Agent Studio (Manager plus 8 agents), Python, FastAPI, SQLite, Render, OpenAPI tools, UPI deep links.

## Challenges (if the form asks)
- **Making a language model reliable with gold weights.** We moved every rule that protects gold or money out of the prompts and into the server. Agents can phrase things badly, but they cannot change a record without a confirmed YES from a party to the order.
- **Photos.** Lyzr does not pass chat images to tools, so slips are stored from the fields read from them, and duplicate slips are matched on their key facts.

## What's next
- A WhatsApp channel, for verified sender identity, Kannada voice notes and slip photos kept as evidence.
- A persistent database.
- Native-speaker review of the Kannada wording.
- A pilot with one jeweller and their karigars.
