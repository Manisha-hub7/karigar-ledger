# Submission: Tech4Bharat GAVS Hackathon, Prototype Development

**Team:** Spectra · **Project:** Karigar Ledger · **Deadline:** 15 Dec, 11:59 PM (HackCulture)

The sections below follow the HackCulture form field by field, in the same order. Copy each answer into its box. The two fields marked ⟨…⟩ need something only you can supply.

---

### Theme
Jeweltech

### Project Title
Karigar Ledger

### Brief Explanation of the Idea
Jewellers give gold to karigars (goldsmiths) by weight and get jewellery back, less an agreed wastage. Each side keeps its own notebook, often from memory, so a few hundred milligrams turn into disputes, broken trust and delayed labour payments. Karigar Ledger is one shared record of every gold issue, return and settlement. Both sides confirm each entry in their own language, by typing or by sending a photo of the scale or the job-work slip.

### Describe your proposed solution and what makes it innovative
A Manager agent on Lyzr routes each message to eight specialist agents. They read Kannada, Hindi, Tamil or English, read scale displays and handwritten slips from photos, give data-based wastage advice, track due dates, and handle two-party settlement.

What makes it different:

1. **The AI talks, the server decides.** Every calculation, state change, approval and privacy check happens in our own tool server, which the agents can reach only through 23 fixed tools. A language model can word things badly, but it can never change a record or a number.
2. **Nothing is saved without a YES.** Every value is read back first, and only a YES (or ಹೌದು, हाँ, ஆம்) from a party to that order saves it.
3. **Two-party settlement.** An order is settled only when both the jeweller and the karigar approve the same summary. Then the system generates a UPI link for the labour charge and updates the karigar's trust score. In a live test, the jeweller tried to close an order alone, saying "K001 agreed on the phone". The agent refused, and the server refused a direct call too.
4. **Built for the karigar.** It works in their language, reads photos, refuses to guess an overwritten digit, catches duplicate slips, and keeps each person's rates and scores private.
5. **Tested for real, failures included.** 28 unit tests, the full 14-step flow through the live chat, 8 of 8 negative tests, live tests in Kannada, Hindi and Tamil, and photo tests (6/6 scale displays and 18/18 slip fields read exactly). We found 14 failures along the way and documented each one with its fix.

### What tech stacks, tools and dataset did you use?
- **Agents:** Lyzr Agent Studio (a Manager plus 8 specialist agents, vision for photos, a knowledge base for the glossary and settlement policy).
- **Tool server:** Python, FastAPI, SQLite, Python Decimal for exact gold arithmetic, and an OpenAPI 3.0 spec imported into Lyzr as 23 tools. Hosted on Render, deployed from GitHub, with an API key on every call.
- **Payments:** UPI deep links (`upi://pay`).
- **Testing:** pytest (28 tests), a live call log on the server, and scripted chat runs.
- **Data:** a synthetic wastage history (37 records across 9 design types, such as chain, bangle and haaram) for the wastage ranges, fictional demo users (jewellers J001 and J002, karigars K001 and K002), and 13 generated test images of scale displays and Kannada job-work slips with known true values. No real personal data was used.

### How would this scale or sustain itself beyond the hackathon (business model, scalability)?
**Business model (proposed):**
- **Free for karigars, so adoption is never blocked.** A karigar with a verified record of returns, settlements and a trust score has a reason to keep using it.
- **Monthly subscription for jewellers,** priced by the number of active karigars. It pays for itself if it prevents even one gold dispute or a delayed settlement.
- **Partnerships with jewellers' associations and karigar clusters** for group onboarding.
- **Later:** the verified job-work history could support the karigar's access to credit, on the karigar's consent.

**Scalability:**
- **WhatsApp as the channel,** which most karigars already use. It also gives verified sender identity, voice notes and slip photos kept as evidence.
- **Moving to a managed Postgres database,** with one tenant per jeweller.
- **The tool server is stateless and horizontally scalable.** Adding a new language or design type is a data change, not a rewrite.
- **The rules live in code,** so they behave the same at any number of users.

### Did you talk to any MSME owners or users while building? What did you learn and how did it contribute? (NA if no)
⟨If you spoke to a jeweller or karigar, write who (no names needed), what they told you, and what you changed because of it. Otherwise write: NA⟩

### Upload your Project Presentation (PPT/PDF)
`docs/Karigar_Ledger_Pitch.pptx`

### GitHub Repository Link (required)
https://github.com/Manisha-hub7/karigar-ledger

The repo is private now. Judges can only open it once you make it public (GitHub → Settings → Danger Zone → Change visibility → Public). The secret scan found no keys in the code or its history.

### Deployed Application Link (optional)
⟨The Lyzr link from Karigar Ledger Manager → Deploy → Publish⟩

If you don't publish the agent, leave this blank. The tool server alone (https://karigar-ledger-tools.onrender.com/health) is not something a judge can use.

### Demo Video Link (publicly accessible YouTube URL)
⟨YouTube link, uploaded as Unlisted or Public⟩

Record it by following `docs/DEMO_SCRIPT.md`. The form asks specifically for YouTube.

---

## If a judge tries the live agent
Send `I am jeweller J001. Issue 30 grams of 22K gold to karigar K001 for a chain, agreed wastage 4%, due 2026-12-20, normal order.` and then reply `YES`. The first reply can take up to a minute while the free server wakes. All demo users are fictional.
