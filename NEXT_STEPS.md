# Karigar Ledger: what to do next

Your 10 agents are live in Lyzr and their tools work. Follow these steps in order.

## Step 1. Keep your computer running

Lyzr's agents call the tool server on **your computer** through a Cloudflare tunnel.

- Keep the computer **on, plugged in, and awake** (Settings > System > Power > Screen and sleep > "Never" while plugged in).
- Don't restart or shut down the computer, and don't close the Claude app, until your demo is over.
- To check it's working, open `https://loop-christine-iii-outlets.trycloudflare.com/health` in any browser. You should see `{"ok":true}`.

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

A test order already exists: **KL-5D5BEB** (J001 gave K001 30.000 g of 22K gold for a chain, 4% wastage, due 2026-12-18).

| # | Type this | What should happen |
|---|---|---|
| 1 | `I am karigar K001. ACCEPT order KL-5D5BEB.` | The order becomes ISSUED. |
| 2 | `I am karigar K001. I returned 28.765 g for order KL-5D5BEB.` then `YES` | Read-back, then the order is RETURNED with a **35 mg deficit** and the formula shown. |
| 3 | `I am jeweller J001. Is 4% wastage normal for a chain?` | A typical range, ending with "Advisory only…". |
| 4 | `I am jeweller J001. Which of my orders are due soon?` | A list of open orders with days left. |
| 5 | `I am jeweller J001. Settle order KL-5D5BEB with majdoori 2500 rupees.` | Settlement summary version 1, asking both sides for YES. |
| 6 | `I am jeweller J001. YES to summary 1 for KL-5D5BEB.` | J001's vote is recorded. |
| 7 | `I am karigar K001. YES to summary 1 for KL-5D5BEB.` | The order is SETTLED, a UPI link is given to J001, and the trust score is updated. |
| 8 | `I am karigar K001. Log 0.120 g dust today.` then `YES` | The dhul entry is logged (kept apart from orders). |
| 9 | `I am jeweller J001. Give me my weekly digest.` | A summary of the week's numbers. |

**Photos:** click the paperclip in the Playground and attach a photo of a scale display or a handwritten slip to try Scale Reader and Bill Reader.

**Voice notes:** these need an OpenAI API key on the tool server. Ask Claude if you want this.

If an answer looks wrong, note the message number and what it said, and ask Claude.

## Step 4. Prepare your hackathon demo

- The Playground is the easiest place to demo live. Run the steps 1–9 above once beforehand.
- Each agent has a **Deploy** tab with options to share or embed it. Look there if the hackathon wants a link or an API.
- The demo users are fictional: J001 (jeweller), K001 and K002 (karigars).

## If something stops working

Symptoms: agents say a tool failed, or the `/health` link doesn't open.

1. Open PowerShell in the project folder and run:

   ```
   powershell -ExecutionPolicy Bypass -File scripts\start_demo.ps1
   ```

   It opens two windows (server and tunnel) and prints a **new** public URL.
2. Lyzr still points at the old URL, so ask Claude to "re-add the Lyzr tools with the new URL". The tool set has to be replaced and attached to the agents again.

For a link that never changes, the server can be hosted on Render instead. Ask Claude to set that up.
