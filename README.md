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

## Set up (about 10 minutes, all in your browser)

### 1. Add the game to your workspace
In your Free Edition workspace: **Workspace** → **Create** → **Git folder** → paste this repository's URL (`https://github.com/Advika0/lakebase-files`) → **Create Git folder**.

### 2. Run the "Start here" notebook
Open **`00_Start_here`** in the Git folder and click **Run all**. It:
- checks your workspace has what the game needs (the AI models, and room for one app)
- finds your **Lakebase project**, or creates one if you don't have one yet
- writes your project's ID into the game's settings file (`databricks.yml`)

Every step explains what it does. You don't need to find any IDs or edit any files.

### 3. Deploy the game
1. Click **`databricks.yml`** → **Open in bundle editor** → the **Deployments** icon (🚀) → target **free** → **Deploy** → **Deploy**. This creates the app, the job and the MLflow experiment.
2. In the **Bundle resources** pane, click **Run** (▶) next to **detective_hq**. This loads the app's code and starts it (about 2 minutes). When it's running, the button changes to **Stop**.
3. Open the app from **Compute** → **Apps** → **detective-hq**.

| When | What to do |
|---|---|
| First time | Run all in `00_Start_here` → Deploy → Run the app |
| While playing | Nothing |
| The app stopped (Free Edition stops apps after 24 hours) | Click Run (or Start in Compute → Apps). Your case is saved in Lakebase. |
| The game was updated on GitHub | Pull in the Git folder → Deploy → Stop and Run the app |

<details><summary>Prefer the command line? (Databricks CLI)</summary>

```bash
databricks auth login --host <your-workspace-url>
databricks bundle deploy --var lakebase_project=<your-project-id>
databricks bundle run detective_hq
```
Your project ID is the short name (like `lakebase-files`), not the long UID in the browser's address bar. To see it: Lakebase Postgres → your project → **Settings** → **Resource name** shows `projects/<your-project-id>`.
</details>

### 4. Start your case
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

In the bundle editor's Deployments pane, choose destroy (or run `databricks bundle destroy`). This removes the app, the job and the experiment. It doesn't delete your Lakebase project. To remove the case data, run `DROP SCHEMA echo CASCADE; DROP SCHEMA echo_engine CASCADE;` in the Lakebase SQL Editor.

## Built with
Databricks Lakebase (Postgres, branching, Lakebase Search), Foundation Model APIs (`databricks-gte-large-en`, `databricks-meta-llama-3-3-70b-instruct`), MLflow 3 tracing, Databricks Apps and Declarative Automation Bundles.
