# Architecture

The design rests on one rule: **the language models talk, the tool server decides.** The agents on Lyzr understand messages in any language, read photos and write replies. Every number, state change, approval and privacy check is made by a small FastAPI server that the agents can only call through fixed tools.

## Components

```mermaid
flowchart LR
    J["Jeweller<br/>(J001)"] --> M
    K["Karigar<br/>(K001)<br/>Kannada / Hindi / Tamil"] --> M
    subgraph Lyzr["Lyzr Agent Studio"]
        M["Manager<br/>routes, relays, never calculates"]
        M --> SR["Scale Reader<br/>reads scale photos"]
        M --> BR["Bill Reader<br/>reads slips"]
        M --> VI["Voice Intake<br/>(roadmap)"]
        M --> LE["Ledger Engine<br/>issue, accept, return"]
        M --> WA["Wastage Advisor<br/>typical ranges"]
        M --> DG["Deadline Guardian<br/>due dates"]
        M --> SA["Settlement Agent<br/>two-party approval, UPI, trust score"]
        M --> DD["Dhul and Digest<br/>dust log, weekly digest"]
        KB[("Knowledge base<br/>glossary, policy")] -.-> WA
    end
    subgraph Server["Tool server (FastAPI on Render)"]
        T["23 tools<br/>POST /tools/{name}<br/>X-API-Key"]
        C["core.py<br/>the only calculator<br/>(Decimal, no rounding)"]
        S["store.py<br/>state machine, approvals,<br/>privacy, duplicates, audit log"]
        DB[("SQLite")]
        T --> C
        T --> S --> DB
    end
    BR -->|upload_bill, confirm_bill, crosscheck_bill| T
    LE -->|create_job_issue, accept_order, record_return, calculate_balance| T
    WA -->|get_wastage_range| T
    DG -->|get_open_orders, log_reminder, log_milestone_photo| T
    SA -->|propose_settlement, record_settlement_vote, close_settlement, generate_upi_link, update_trust_score| T
    DD -->|log_dhul, get_weekly_digest| T
    M -->|get_order, update_order_state| T
```

| Agent | Tools | Why it is separate |
|---|---|---|
| Manager | get_order, update_order_state | Routes each message by its own content, relays exactly, never answers from the web |
| Scale Reader | none (vision only) | Reads digits exactly; asks for a retake when blurry, glared or tilted |
| Bill Reader | upload_bill, confirm_bill, crosscheck_bill | Reads slips; the server stores them and flags duplicates |
| Voice Intake | record_consent, transcribe | Consent before recording (roadmap: needs a channel that passes audio) |
| Ledger Engine | create_job_issue, accept_order, record_return, calculate_balance, get_order | The only agent that writes gold weights |
| Wastage Advisor | get_wastage_range, get_order | Advice only; never shows another person's records |
| Deadline Guardian | get_open_orders, log_milestone_photo, log_reminder | At most one reminder per 24 h (enforced by the server) |
| Settlement Agent | get_order, propose_settlement, record_settlement_vote, close_settlement, generate_upi_link, mark_payment_received, update_trust_score | Two-party approval |
| Dhul & Digest | log_dhul, get_weekly_digest | Dust kept apart from order balances |

## Order life cycle (enforced by the server)

```mermaid
stateDiagram-v2
    [*] --> DRAFT: create_job_issue (after YES)
    DRAFT --> ISSUED: karigar ACCEPT
    DRAFT --> DISPUTED: karigar DISPUTE
    ISSUED --> IN_PROGRESS: milestone photo or return
    IN_PROGRESS --> RETURNED: record_return (after YES)
    RETURNED --> SETTLEMENT_PENDING: propose_settlement (version n)
    SETTLEMENT_PENDING --> SETTLEMENT_PENDING: new version cancels old votes
    SETTLEMENT_PENDING --> SETTLED: both parties YES to the same version
    SETTLEMENT_PENDING --> DISPUTED: either party NO
    DISPUTED --> SETTLEMENT_PENDING: new proposal with dispute outcome
    DRAFT --> CANCELLED
    ISSUED --> CANCELLED
    SETTLED --> [*]
    CANCELLED --> [*]
```

No state can be skipped. A return on an ISSUED order passes through IN_PROGRESS explicitly, and any other jump is refused.

## One write, end to end: a return

```mermaid
sequenceDiagram
    actor K as Karigar K001
    participant M as Manager
    participant LE as Ledger Engine
    participant S as Tool server
    K->>M: ವಾಪಸ್ ಕೊಟ್ಟೆ, ತೂಕ 23.990 ಗ್ರಾಂ (typed or photo)
    M->>LE: weight, confirmed=false
    LE-->>K: Read-back in Kannada (23.990 g for KL-D70D8C, reply ಹೌದು)
    Note over S: nothing written yet
    K->>M: ಹೌದು
    M->>LE: same values + YES hand-off phrase, confirmed_by=K001
    LE->>S: record_return(order, "23.990", confirmed=true, confirmed_by=K001)
    S->>S: check K001 is a party, compute balance with Decimal, IN_PROGRESS → RETURNED, audit event
    S-->>LE: issued 25.000, expected 24.000, balance -0.010 g, WITHIN_TOLERANCE, formula
    LE-->>K: result card with the formula, copied verbatim
```

## Data and hosting

- **Server:** FastAPI + SQLite on Render's free plan, deployed from the private GitHub repo on every push to `main`.
- **Auth to tools:** the `X-API-Key` header. The key sits only in Render's environment and in Lyzr's tool config. It is never in the repo.
- **Audit:** every state change and confirmation is an event row with actor and timestamp. `/admin/calls` (key required) keeps the last 500 tool calls for testing.
- **Limits:**
  - The free plan wipes SQLite on sleep or deploy. Demo users are re-seeded.
  - Lyzr does not pass chat attachments to tools, so slip photos are stored as their read fields, not as images.
  - Users identify themselves in the chat; there is no login yet.
