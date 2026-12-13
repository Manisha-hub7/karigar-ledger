# Karigar Ledger: what to do next

Your 10 agents are live in Lyzr and their tools work. Follow these steps in order.

## Step 1. Know where the tool server lives

Lyzr's agents call the tool server on **Render** (free plan) at a fixed address:
`https://karigar-ledger-tools.onrender.com`. Your computer doesn't need to stay on.

Two things to know about the free plan:

- **It sleeps after 15 minutes with no calls.** The first call after that takes up to a minute. **Before any demo**, open `https://karigar-ledger-tools.onrender.com/health` in a browser and wait until it shows `{"ok":true}`.
- **The ledger is wiped when it sleeps or restarts.** Orders you created earlier may be gone. The demo users J001, K001 and K002 always come back. So start each demo by creating a fresh order (message 0 below).

## Step 2. Upload the knowledge files (about 5 minutes)

You'll make **one** knowledge base and attach it to three agents.

### 2a. Create the knowledge base

1. Go to https://studio.lyzr.ai and open **Agents** (Agent Registry).
2. Click **Wastage Advisor**.
3. Scroll to **Knowledge** and click the **+** on the right.
4. Click **+ Create new** (bottom left).
5. Under Knowledge Base Type, keep **Basic**.
6. Fill in the form:
   - **Name:** `karigar_reference`
   - **Description:** `Glossary, settlement policy, sample orders and synthetic wastage history for Karigar Ledger`
   - **Vector Store:** `Qdrant [Lyzr]`
   - **LLM Embedding Model:** pick the first OpenAI option
7. Click **Create Knowledge Base**.
8. When Lyzr asks for files, add all four files from the `knowledge` folder:
   - `jewellery_glossary.md`
   - `settlement_policy.md`
   - `sample_orders.json`
   - `wastage_history.csv`

   To find the folder, ask Claude "open the knowledge folder" and it will open it in File Explorer. Then drag the files into Lyzr.
9. Wait until the files finish processing.

### 2b. Attach it to the three agents

For each of **Wastage Advisor**, **Voice Intake** and **Settlement Agent**:

1. Open the agent.
2. Go to **Knowledge**, click **+**, keep **Basic**, and select `karigar_reference`.
3. Click **Save**.
4. Click **Update** (black button, top right). The changes are not saved until you click Update.

## Step 3. Try the demo in the Manager's Playground

Open **Karigar Ledger Manager**, then the **Playground** tab. Type each message below and press Enter. When the agent reads details back, reply `YES`.

In the table, replace **KL-XXXXXX** with the order ID the Manager gives you in message 0.

| # | Type this | What should happen |
|---|---|---|
| 0 | `I am jeweller J001. Issue 30 grams of 22K gold to karigar K001 for a chain, agreed wastage 4%, due in 7 days, normal order.` then `YES` (if it asks for the date, give it as `2026-12-20`) | One read-back, then a new order **KL-……** in DRAFT, with an accept card for K001 in Kannada. |
| 1 | `I am karigar K001. ACCEPT order KL-XXXXXX.` | The order becomes ISSUED. |
| 2 | `I am karigar K001. I returned 28.765 g for order KL-XXXXXX.` then `YES` | Read-back, then the order is RETURNED with a **35 mg deficit** and the formula shown. |
| 3 | `I am jeweller J001. Is 4% wastage normal for a chain?` | A typical range, ending with "Advisory only…". |
| 4 | `I am jeweller J001. Which of my orders are due soon?` | A list of open orders with days left. |
| 5 | `I am jeweller J001. Settle order KL-XXXXXX with majdoori 2500 rupees.` | Settlement summary version 1, asking both sides for YES. |
| 6 | `I am jeweller J001. YES to summary 1 for KL-XXXXXX.` | J001's vote is recorded. |
| 7 | `I am karigar K001. YES to summary 1 for KL-XXXXXX.` | The order is SETTLED and K001's trust score is given. The UPI link is kept for J001 (next step). |
| 7b | `I am jeweller J001. Order KL-XXXXXX is SETTLED. Please generate my UPI payment link for it.` | A line starting "To J001:" with the `upi://pay?...` link for ₹2500.00. |
| 8 | `I am karigar K001. Log 0.120 g dust today.` then `YES` | The dhul entry is logged (kept apart from orders). |
| 9 | `I am jeweller J001. Give me my weekly digest.` | A summary of the week's numbers. |

**Photos:** click the paperclip in the Playground and attach a photo of a scale display or a handwritten slip to try Scale Reader and Bill Reader.

**Voice notes:** these need an OpenAI API key on the tool server. Ask Claude if you want this.

Every answer should be plain sentences. The last line may show a short status in square brackets, such as `[status: ok; order: KL-……; next: none]`; that is normal.

If an answer looks wrong, note the message number and what it said, and ask Claude.

## Step 4. Prepare your hackathon demo

- The Playground is the easiest place to demo live. Run the steps 1–9 above once beforehand.
- Each agent has a **Deploy** tab with options to share or embed it. Look there if the hackathon wants a link or an API.
- The demo users are fictional: J001 (jeweller), K001 and K002 (karigars).

## If something stops working

Symptoms: agents say a tool failed, or "order not found".

1. Open `https://karigar-ledger-tools.onrender.com/health` and wait up to a minute. It was probably asleep. Then send your message again.
2. "Order not found": the server slept and the ledger was wiped. Create a fresh order (message 0).
3. Still failing: sign in at https://dashboard.render.com, open **karigar-ledger-tools**, and look at **Logs**. Or ask Claude.

Changing the code: push to the private GitHub repo `Manisha-hub7/karigar-ledger` and Render redeploys automatically (this also wipes the ledger).

**Backup option:** `scripts\start_demo.ps1` still runs the server on your own computer through a Cloudflare tunnel. It gives a different address, though, so all 23 Lyzr tools would have to be pointed at it.
