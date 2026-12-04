# 🕵️ The Lakebase Files · Case 001: The Prompt Injection

A detective game that teaches **Databricks Lakebase** by investigating a real-looking AI incident.

Vantorix AI is hours away from launching **ECHO Assistant**, its AI support agent. At 3:41 AM, an alert fires: in a single chat, ECHO looked up dozens of customers it should never have seen. Someone tricked ECHO with a **prompt injection**, then tried to hide it. ECHO's whole memory lives in Lakebase, and Lakebase remembers. You are the investigator.

All companies, people and data are fictional. Every player gets a **unique case** (different culprit, sessions, devices and numbers), created from their username.

## What you'll learn

| Stage | Your question | What you use |
|---|---|---|
| 1 · The Victim | Where did the attack happen? | SQL on an AI agent's app data |
| 2 · The Injection | Did the attacker try before? | **Lakebase Search**: keyword search vs meaning search with real AI embeddings |
| 3 · The Leak | What exactly leaked? | **Point-in-time branching** to recover deleted data |
| 4 · The Insider | Why did the safety checks fail, and who switched them off? | **MLflow traces** + the app's logs in Lakebase |
| 5 · The Fix | Can we make sure it never happens again? | **Branching** to test a fix safely, then a **live AI agent** that obeys the rules you set in Lakebase |

You write the SQL yourself in the Lakebase SQL Editor. Every query has a **📖 What does this code do?** explanation, a **📚 Words** tab explains every term, and each step links to the docs. Time: about 60 to 90 minutes.

## What you need

- A **Databricks Free Edition** account (free): https://www.databricks.com/learn/free-edition
- A **Lakebase project**. Free Edition allows one.
- A free slot for one app (Free Edition allows 3 apps).

## Set up (about 10 minutes)

### 1. Create your Lakebase project
In your workspace, open **Lakebase**, then **New project**, and name it **`lakebase-files`**. (That name is the default in this game, so there's nothing else to change.)

> Already have a Lakebase project you want to use? Open `databricks.yml` and change `default: lakebase-files` to your project's ID.

### 2. Install the game

**Option A · In your browser (no installs)**
1. In your workspace: **Workspace** → **Create** → **Git folder** → paste this repository's URL → **Create Git folder**.
2. Open the Git folder. Databricks recognises `databricks.yml` as a bundle: open the **Deployments** panel (🚀) and click **Deploy**.
3. When the deploy finishes, open **Compute** → **Apps** → **detective-hq** and click **Start** if it isn't running.

**Option B · With the Databricks CLI**
```bash
databricks auth login --host <your-workspace-url>
databricks bundle deploy
databricks bundle run detective_hq
```
(Using your own project ID? Add `--var lakebase_project=<your-project-id>` to both commands.)

### 3. Start your case
Open the **detective-hq** app, type your **Databricks Community username** and click **🔎 Start my case**. Your unique case is ready in about 5 to 6 minutes. Then follow the case folder on the right of the evidence board.

## What gets created in your workspace

| What | Why |
|---|---|
| App **detective-hq** | Detective HQ: the story, missions, evidence board and the live ECHO chat |
| Job **The Lakebase Files · Start my case** | Loads ECHO's database into your Lakebase project, creates your unique case, and embeds every message with an AI model |
| MLflow experiment **lakebase-files-echo-traces** | ECHO's traces, which you investigate in Stage 4 |
| Schemas **echo** and **echo_engine** in your Lakebase project | `echo` is ECHO's app data (you investigate it). `echo_engine` runs the game. |

The app may only **read** your case, plus **add** the live ECHO's chats to its memory. It can't change or delete anything.

## Good to know

- Run every query in the **Lakebase SQL Editor** (inside your Lakebase project), not the Databricks SQL Editor for warehouses.
- Answers only count on the **production** branch.
- Stage 2 asks you to switch on **Lakebase Search** in your project's Settings. This can't be switched off again for that project, and the database restarts for a few seconds.
- Free Edition apps stop after 24 hours. If Detective HQ doesn't open, start it again in **Compute** → **Apps**. Your progress is saved in Lakebase.
- The live ECHO uses a real AI model. Replies usually take a few seconds, sometimes up to a minute.
- Functions like `echo.solve`, `echo.hint` and `echo.replay_attack` are **game helpers** made for this case. Everything else (SQL, branches, Lakebase Search, embeddings, MLflow, the AI agent) is real Databricks.

## Remove the game

Option B: `databricks bundle destroy`. Option A: open the Deployments panel and choose destroy. This removes the app, the job and the experiment. It doesn't delete your Lakebase project. To remove the case data, run `DROP SCHEMA echo CASCADE; DROP SCHEMA echo_engine CASCADE;` in the Lakebase SQL Editor.

## Built with
Databricks Lakebase (Postgres, branching, Lakebase Search), Foundation Model APIs (`databricks-gte-large-en`, `databricks-meta-llama-3-3-70b-instruct`), MLflow 3 tracing, Databricks Apps and Declarative Automation Bundles.
