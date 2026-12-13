# Slides outline (8 slides)

## 1. Karigar Ledger
- A trusted gold job-work ledger for jewellers and karigars
- Multi-agent on Lyzr. Kannada, Hindi and Tamil. Photos of scales and slips.

## 2. The problem
- A jeweller gives gold by weight. The karigar returns jewellery, minus agreed wastage.
- A few hundred milligrams go missing. Each side has its own notebook.
- Disputes, delayed labour payments, broken trust.
- Most karigars prefer their own language, and photos or voice over typing.

## 3. What it does
- Issue → accept → return → settle, in plain language or a photo
- Every number read back and confirmed before it is saved
- Settlement only when **both** sides say YES to the same numbers
- Wastage advice from data, a trust score, a UPI link, a weekly digest

## 4. How it works
- Architecture diagram from [ARCHITECTURE.md](ARCHITECTURE.md)
- "The language models talk; the tool server decides."
- A Manager plus 8 specialist agents; 23 tools; Decimal maths; a state machine; an audit trail

## 5. Guardrails that cannot be talked around
- No write without a confirmed YES from a party to the order
- No settlement on one side's YES. Shown live: the server refuses even a direct call.
- Repeated returns and duplicate slips caught
- Nobody sees another person's orders, scores or rates
- Source: [GUARDRAILS.md](GUARDRAILS.md)

## 6. Tested, failures included
- 28 unit tests pass
- Full flow through the chat: 14 of 14 steps
- 8 of 8 negative tests (one-sided settlement, arithmetic, pressure to blame, edits, privacy, blurry photo, duplicate, overwritten digit)
- Kannada, Hindi, Tamil
- Photos: 6/6 clear scales exact, 3/3 poor photos sent back, 18/18 slip fields exact
- 14 failures found and fixed on the way. They are all in the report.
- Source: [TEST_REPORT.md](TEST_REPORT.md)

## 7. Demo
- Live or recorded, following [DEMO_SCRIPT.md](DEMO_SCRIPT.md)

## 8. Honest limits and what's next
- **Limits:**
  - identity is typed, not verified;
  - test photos were generated;
  - Lyzr replies take 10–60 s;
  - the free server resets when idle.
- **Next:**
  - a WhatsApp channel: verified sender, voice notes, photos kept as evidence;
  - persistent database;
  - native-speaker review of Kannada wording;
  - pilot with one jeweller and their karigars.
