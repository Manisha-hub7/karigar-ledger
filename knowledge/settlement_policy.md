# Settlement policy (Karigar Ledger)

This ledger is neutral. It records what both parties confirm and never decides who is right.

## Gold balance
1. allowed wastage = gold issued x agreed wastage % (rounded to 1 mg)
2. expected return = gold issued - allowed wastage
3. balance = gold returned - expected return
   - within plus or minus the order's tolerance (default 0.020 g = 20 mg): WITHIN_TOLERANCE
   - below that: DEFICIT (less gold came back than expected)
   - above that: SURPLUS (more gold came back than expected)
Only the calculate_balance tool computes these. The tolerance covers normal differences between scales. It is 20 mg unless the order states another value (up to 500 mg). It is fixed when the order is issued and shown on the karigar's accept card, so it cannot be changed at return time.

## Majdoori
- Agreed in rupees by the jeweller and confirmed by the karigar in the settlement summary.
- Gold balance and rupee majdoori are settled separately. They are never netted against each other unless both parties state a conversion rate in writing and agree to it.

## Approval
- The same settlement summary (same version number) goes to both parties.
- An order is SETTLED only when both the jeweller and the karigar reply YES to that version.
- If any number changes, a new version is issued and earlier YES replies no longer count.
- Silence is not a YES. A NO moves the order to DISPUTED.

## Disputes
- The ledger shows both sides, the ledger numbers and the typical wastage range for the design.
- Suggested next steps: re-weigh together on the same scale, check the issue and return slips, agree a split.
- The parties decide. When they agree, a new settlement summary is issued, which may state the agreed outcome.

## Dhul
- Dust, filings and acid-wash residue are logged in a separate batch per karigar.
- Dhul is never added to an order balance.
- Refining usually happens quarterly. Any allocation of recovered gold to orders must be agreed by both parties.

## Trust Score (shown only to the karigar, who may choose to share it)
100 - (late deliveries x 5) - (disputes lost x 10) - (deficits over tolerance x 3) + min(completed orders, 20), capped between 0 and 100.

## Payments
- The system generates a UPI link for the jeweller to pay the karigar. It never states that a payment was made until the karigar confirms receipt.
