# Databricks notebook source
# MAGIC %md
# MAGIC # 🕵️ The Lakebase Files · Start here
# MAGIC
# MAGIC Welcome, detective! This notebook gets your workspace ready for **Case 001: The Prompt Injection**.
# MAGIC
# MAGIC Click **Run all** at the top. In about a minute it will:
# MAGIC 1. check your workspace has what the game needs
# MAGIC 2. find your **Lakebase project** (or create one if you don't have one yet)
# MAGIC 3. write your project's ID into the game's settings file, `databricks.yml`
# MAGIC
# MAGIC Then you deploy the game with one click. Each step below explains what it does, so you learn a little about Databricks on the way.
# MAGIC
# MAGIC > 🧱 **What's a Lakebase project?** Lakebase is Databricks' Postgres database for apps and AI agents. A **project** is your database home: it holds your data and its **branches** (copies of your database you can work on safely). Free Edition gives you **one** project.

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 1 · Check the Databricks SDK
# MAGIC The **Databricks SDK for Python** lets code talk to your workspace: list your Lakebase projects, check your apps, and more. It comes pre-installed in Databricks notebooks. Lakebase needs version 0.81 or newer, so let's check.

# COMMAND ----------

import databricks.sdk
version = databricks.sdk.version.__version__
major, minor = (int(x) for x in version.split(".")[:2])
if (major, minor) >= (0, 81):
    print(f"✅ Databricks SDK {version}: ready")
else:
    print(f"❌ Databricks SDK {version} is too old for Lakebase. Run this in a new cell, then run this notebook again:")
    print('   %pip install --upgrade "databricks-sdk>=0.81.0"')

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 2 · Check your workspace
# MAGIC The game uses two real AI models (one to understand meaning, one to power the ECHO agent) and one Databricks App. Free Edition allows **3 apps**, so we check you have room.

# COMMAND ----------

from databricks.sdk import WorkspaceClient

w = WorkspaceClient()   # inside a notebook, this automatically signs in as you
me = w.current_user.me().user_name
print(f"👋 Hi {me}!\n")

problems = []
endpoints = {e.name for e in w.serving_endpoints.list()}
for model, job in [("databricks-gte-large-en", "turns messages into embeddings (meaning search)"),
                   ("databricks-meta-llama-3-3-70b-instruct", "powers the live ECHO agent")]:
    if model in endpoints:
        print(f"✅ AI model {model}: available ({job})")
    else:
        print(f"❌ AI model {model}: not found ({job})")
        problems.append(f"The AI model {model} isn't available in this workspace.")

apps = [a.name for a in w.apps.list()]
if "detective-hq" in apps:
    print(f"✅ Apps: detective-hq already exists, so the deploy will update it")
elif len(apps) >= 3:
    print(f"❌ Apps: you already have {len(apps)} apps ({', '.join(apps)}). Free Edition allows 3.")
    problems.append("Delete one app (Compute → Apps) to make room for detective-hq, then run this notebook again.")
else:
    print(f"✅ Apps: {len(apps)} of 3 used, room for detective-hq")

if problems:
    print("\n⚠️ Please fix this first:\n- " + "\n- ".join(problems))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 3 · Find (or create) your Lakebase project
# MAGIC Every Lakebase project has a **project ID**, a short name like `lakebase-files`. The game needs it to connect Detective HQ to your database.
# MAGIC
# MAGIC > 💡 Don't confuse it with the long **UID** you see in the browser's address bar (like `fa7a051b-...`). That's a different identifier. This step finds the right one for you.
# MAGIC
# MAGIC If you have no project yet, this creates one called `lakebase-files`. That takes about a minute.

# COMMAND ----------

from databricks.sdk.service.postgres import Project, ProjectSpec

projects = list(w.postgres.list_projects())
if len(projects) > 1:
    print("You have more than one Lakebase project. The game will use the first one below.")
    print("To use another, change PROJECT_ID in the next cell and run from there.\n")

if projects:
    project = projects[0]
    print(f"✅ Found your Lakebase project: {project.name.split('/')[-1]}")
else:
    print("You don't have a Lakebase project yet. Creating one called lakebase-files (about a minute)...")
    project = None
    for candidate in ["lakebase-files", "lakebase-files-2", "lakebase-files-3"]:
        try:
            project = w.postgres.create_project(project=Project(spec=ProjectSpec(display_name="The Lakebase Files")),
                                                project_id=candidate).result()
            break
        except Exception as e:  # noqa: BLE001  (for example, a recently deleted project with the same ID)
            print(f"   Couldn't use the ID {candidate}: {str(e)[:120]}")
    if project is None:
        raise RuntimeError("Couldn't create a Lakebase project. Create one in Lakebase Postgres, then run this notebook again.")
    print(f"✅ Created your Lakebase project: {project.name.split('/')[-1]}")

PROJECT_ID = project.name.split("/")[-1]
print(f"\n🗂️ Project ID: {PROJECT_ID}   (UID: {project.uid})")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 4 · Find your project's main branch
# MAGIC Your case will live on your project's **main branch** (in new projects it's called **production**), in two new schemas (folders) of its own: `echo` and `echo_engine`. The game **doesn't touch** your other schemas, tables or branches.
# MAGIC
# MAGIC The game connects to that branch's **read-write compute** (the endpoint that runs your queries). This step finds both, whatever they're called.

# COMMAND ----------

branches = list(w.postgres.list_branches(parent=f"projects/{PROJECT_ID}"))
main = next((b for b in branches if b.status and b.status.default), None) or next((b for b in branches if b.name.endswith("/production")), None)
if main is None:
    raise RuntimeError("Couldn't find your project's main branch. Open your project in Lakebase and check it has a default branch.")
BRANCH = main.name.split("/")[-1]
rw = [e for e in w.postgres.list_endpoints(parent=main.name)
      if e.status and str(e.status.endpoint_type).endswith("READ_WRITE")]
if not rw:
    raise RuntimeError(f"The branch {BRANCH} has no read-write compute. Add one in Lakebase (branch → Computes), then run this notebook again.")
ENDPOINT = rw[0].name.split("/")[-1]
others = sorted(b.name.split("/")[-1] for b in branches if b.name != main.name)
print(f"✅ Main branch: {BRANCH}   (read-write compute: {ENDPOINT})")
if others:
    print(f"   Your other branches stay untouched: {', '.join(others)}")
if BRANCH != "production":
    print(f"\n💡 Your main branch is called '{BRANCH}'. Whenever the game says 'production', use '{BRANCH}'.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 5 · Save your project's details in the game's settings
# MAGIC The game is a **bundle** (Declarative Automation Bundle): one settings file, `databricks.yml`, describes everything to create, the app, a job and an MLflow experiment. Open it later if you're curious!
# MAGIC
# MAGIC This step writes your project ID, branch and compute into that file, in this Git folder only. It doesn't change the game for anyone else.
# MAGIC
# MAGIC > ⚠️ **Heads-up for Stage 2:** the game asks you to switch on **Lakebase Search** in your project's Settings. It can't be switched off again for that project, and it restarts your project's database for a few seconds. If other apps use this project, they'll briefly disconnect.

# COMMAND ----------

import os, re

notebook_path = dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
settings_file = "/Workspace" + os.path.dirname(notebook_path) + "/databricks.yml"
text = open(settings_file, encoding="utf-8").read()
new_text = text
for var, value in [("lakebase_project", PROJECT_ID), ("lakebase_branch", BRANCH), ("lakebase_endpoint", ENDPOINT)]:
    new_text, n = re.subn(rf"({var}:\s*\n(?:\s+description:[^\n]*\n)?\s+default:\s*)\S+", rf"\g<1>{value}", new_text, count=1)
    if n != 1:
        raise RuntimeError(f"Couldn't find the {var} setting in databricks.yml. Did the file change?")
if new_text != text:
    open(settings_file, "w", encoding="utf-8").write(new_text)
print(f"✅ databricks.yml now uses project {PROJECT_ID}, branch {BRANCH}, compute {ENDPOINT}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 6 · Deploy the game (one click)
# MAGIC 1. In the file browser on the left, click **`databricks.yml`**, then **Open in bundle editor**.
# MAGIC 2. Click the **Deployments** icon (🚀). In the **Deployments** pane, the target is **free**.
# MAGIC 3. Click **Deploy**, then **Deploy** again to confirm. Watch the **Project output** at the bottom. It takes about 1 to 2 minutes.
# MAGIC 4. In the **Bundle resources** pane, click **Run** (▶) next to **detective_hq**. This loads the app's code and starts it (about 2 minutes). When it's running, the button changes to **Stop**.
# MAGIC 5. Open the app from **Compute → Apps → detective-hq**, type your **Databricks Community username** and click **🔎 Start my case**.
# MAGIC
# MAGIC > 💡 **Deploy vs Run:** **Deploy** creates or updates the game's setup (the app's settings, a job, an MLflow experiment). **Run** loads the app's code and starts it. While you play, you don't need either. If the app stops (Free Edition stops apps after 24 hours), just click **Run** again: your case is saved in Lakebase.
# MAGIC
# MAGIC Good luck, detective. Lakebase remembers. 🕵️
