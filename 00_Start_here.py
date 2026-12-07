# Databricks notebook source
# MAGIC %md
# MAGIC # 🕵️ The Lakebase Files · Start here
# MAGIC
# MAGIC Welcome, detective! This one notebook sets up **everything** for **Case 001: The Prompt Injection**, and opens your case.
# MAGIC
# MAGIC ### What to do
# MAGIC 1. Click **Run all** at the top of this page.
# MAGIC 2. The first time, it stops and shows a box called **Your Community username** at the top of the notebook. Type your username there, then click **Run all** again.
# MAGIC 3. Wait about **10 minutes** (grab a coffee ☕). Every step prints ✅ when it's done. At the end, click the **link to Detective HQ**.
# MAGIC
# MAGIC That's it. You don't need to install anything, find any IDs or edit any files.
# MAGIC
# MAGIC > 🧱 **What gets created?** A Lakebase database project (if you don't have one), an MLflow experiment, a Databricks App called **detective-hq** and a job called **The Lakebase Files · Start my case**. Each step below explains what it does and why, so you learn a little about Databricks on the way.

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 0 · Make sure the Databricks SDK is recent enough
# MAGIC The **Databricks SDK for Python** lets code talk to your workspace. Lakebase needs version 0.81 or newer. If yours is older, this cell upgrades it and restarts Python (that's normal), then the notebook carries on by itself.

# COMMAND ----------

import databricks.sdk, subprocess, sys
_v = databricks.sdk.version.__version__
if tuple(int(x) for x in _v.split(".")[:2]) < (0, 81):
    print(f"Databricks SDK {_v} is too old for Lakebase. Upgrading it (about 30 seconds)...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "--upgrade", "databricks-sdk>=0.81.0"])
    dbutils.library.restartPython()   # Python restarts; Run all then continues with the next step
else:
    print(f"✅ Databricks SDK {_v}: ready")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 1 · Your username
# MAGIC Your **Databricks Community username** decides your culprit, your clues and your numbers, so every detective gets a different case.

# COMMAND ----------

dbutils.widgets.text("username", "", "Your Community username")
dbutils.widgets.dropdown("new_case", "Yes", ["Yes", "No"], "Start a new case?")
USERNAME = dbutils.widgets.get("username").strip()
NEW_CASE = dbutils.widgets.get("new_case") == "Yes"

import re
if not re.fullmatch(r"[A-Za-z0-9_.\-]{2,40}", USERNAME):
    dbutils.notebook.exit("👆 Type your Community username in the box 'Your Community username' at the top of this notebook "
                          "(2 to 40 letters, numbers, dots, dashes or underscores), then click Run all again.")
print(f"✅ Detective: {USERNAME}")
print("   Start a new case: " + ("yes" if NEW_CASE else "no, keep my current case"))
if NEW_CASE:
    print("   (Running this notebook again later? Set 'Start a new case?' to No, or it replaces your case and your progress.)")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 2 · Check your workspace
# MAGIC We use the SDK to check that you have the two AI models the game uses, and room for one more app (Free Edition allows **3 apps**).

# COMMAND ----------

import databricks.sdk
from databricks.sdk import WorkspaceClient

if tuple(int(x) for x in databricks.sdk.version.__version__.split(".")[:2]) < (0, 81):
    raise RuntimeError("The Databricks SDK is still too old. Run the Step 0 cell again, then Run all.")

w = WorkspaceClient()   # inside a notebook, this signs in as you automatically
ME = w.current_user.me().user_name
LLM, EMBEDDER = "databricks-meta-llama-3-3-70b-instruct", "databricks-gte-large-en"
APP_NAME, JOB_NAME = "detective-hq", "The Lakebase Files · Start my case"

endpoints = {e.name for e in w.serving_endpoints.list()}
for model, use in [(EMBEDDER, "turns messages into embeddings (meaning search)"), (LLM, "powers the live ECHO agent")]:
    if model not in endpoints:
        raise RuntimeError(f"The AI model {model} isn't available in this workspace ({use}).")
    print(f"✅ AI model {model}: available ({use})")

apps_now = [a.name for a in w.apps.list()]
if APP_NAME in apps_now:
    print(f"✅ Apps: {APP_NAME} already exists, so we'll update it")
elif len(apps_now) >= 3:
    raise RuntimeError(f"You already have {len(apps_now)} apps ({', '.join(apps_now)}). Free Edition allows 3. "
                       "Delete one (Compute → Apps → ⋮ → Delete), then Run all again.")
else:
    print(f"✅ Apps: {len(apps_now)} of 3 used, room for {APP_NAME}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 3 · Find (or create) your Lakebase project
# MAGIC **Lakebase** is Databricks' Postgres database for apps and AI agents. A **project** is your database home. Free Edition gives you **one**. If you already have one, the game uses it and adds its data in two new schemas (folders), `echo` and `echo_engine`, without touching anything else.
# MAGIC
# MAGIC > 💡 A project has a short **project ID** (like `lakebase-files`). It's different from the long **UID** in your browser's address bar.

# COMMAND ----------

from databricks.sdk.service.postgres import Project, ProjectSpec

projects = list(w.postgres.list_projects())
if projects:
    project = projects[0]
    if len(projects) > 1:
        print("You have more than one Lakebase project; the game uses the first one.")
    print("✅ Found your Lakebase project")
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
        raise RuntimeError("Couldn't create a Lakebase project. Create one in Lakebase Postgres → New project, then Run all again.")
    print("✅ Created your Lakebase project")
PROJECT_ID = project.name.split("/")[-1]
print(f"   Project ID: {PROJECT_ID}   (UID: {project.uid})")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 4 · Find your project's main branch
# MAGIC A **branch** is a full copy of your database that you can work on safely. Your case lives on the project's **main branch** (in new projects it's called **production**). The game connects to that branch's **read-write compute**, the engine that runs your queries.

# COMMAND ----------

branches = list(w.postgres.list_branches(parent=f"projects/{PROJECT_ID}"))
main = next((b for b in branches if b.status and b.status.default), None) or next((b for b in branches if b.name.endswith("/production")), None)
if main is None:
    raise RuntimeError("Couldn't find your project's main branch. Open your project in Lakebase and check it has a default branch.")
BRANCH = main.name.split("/")[-1]
rw = [e for e in w.postgres.list_endpoints(parent=main.name) if e.status and str(e.status.endpoint_type).endswith("READ_WRITE")]
if not rw:
    raise RuntimeError(f"The branch {BRANCH} has no read-write compute. Add one in Lakebase (your branch → Computes), then Run all again.")
ENDPOINT = rw[0].name.split("/")[-1]
BRANCH_PATH = f"projects/{PROJECT_ID}/branches/{BRANCH}"
print(f"✅ Main branch: {BRANCH}   (read-write compute: {ENDPOINT})")
others = sorted(b.name.split("/")[-1] for b in branches if b.name != main.name)
if others:
    print(f"   Your other branches stay untouched: {', '.join(others)}")
if BRANCH != "production":
    print(f"💡 Your main branch is called '{BRANCH}'. Whenever the game says 'production', use '{BRANCH}'.")
print("\n⚠️ Heads-up for Stage 2: the game asks you to switch on Lakebase Search in your project's Settings. "
      "It can't be switched off again, and it restarts your project's database for a few seconds.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 5 · Create the MLflow experiment
# MAGIC **MLflow** records what an AI agent does, step by step, as **traces**. The game's AI agent, ECHO, writes its traces into this experiment. You'll investigate them in Stage 4.

# COMMAND ----------

import os

EXPERIMENT_PATH = f"/Users/{ME}/lakebase-files-echo-traces"
try:
    EXPERIMENT_ID = w.experiments.get_by_name(experiment_name=EXPERIMENT_PATH).experiment.experiment_id
    print(f"✅ Experiment already exists: {EXPERIMENT_PATH}")
except Exception:  # noqa: BLE001  (not found yet)
    EXPERIMENT_ID = w.experiments.create_experiment(name=EXPERIMENT_PATH).experiment_id
    print(f"✅ Created experiment: {EXPERIMENT_PATH}")

# where this Git folder lives in your workspace (the game's files are next to this notebook)
NOTEBOOK_PATH = dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
REPO = "/Workspace" + os.path.dirname(NOTEBOOK_PATH)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 6 · Create Detective HQ (a Databricks App)
# MAGIC **Databricks Apps** run web apps inside your workspace. Detective HQ is the game's evidence board. We give it exactly four permissions, and nothing more (**least privilege**, a lesson you'll meet again in the game):
# MAGIC - **use the two AI models** (for meaning search and for ECHO)
# MAGIC - **write ECHO's traces** to the MLflow experiment
# MAGIC - **connect to your Lakebase branch** (it can only read your case, plus add ECHO's chats)
# MAGIC
# MAGIC Creating an app for the first time takes about **3 minutes**.

# COMMAND ----------

import shutil
from databricks.sdk.service.apps import (App, AppDeployment, AppResource, AppResourceExperiment, AppResourceExperimentExperimentPermission,
                                         AppResourcePostgres, AppResourcePostgresPostgresPermission, AppResourceServingEndpoint,
                                         AppResourceServingEndpointServingEndpointPermission)

RESOURCES = [
    AppResource(name="echo-llm", serving_endpoint=AppResourceServingEndpoint(name=LLM, permission=AppResourceServingEndpointServingEndpointPermission.CAN_QUERY)),
    AppResource(name="echo-embeddings", serving_endpoint=AppResourceServingEndpoint(name=EMBEDDER, permission=AppResourceServingEndpointServingEndpointPermission.CAN_QUERY)),
    AppResource(name="echo-traces", experiment=AppResourceExperiment(experiment_id=EXPERIMENT_ID, permission=AppResourceExperimentExperimentPermission.CAN_EDIT)),
    AppResource(name="lakebase", postgres=AppResourcePostgres(branch=BRANCH_PATH, database=f"{BRANCH_PATH}/databases/databricks-postgres",
                                                              permission=AppResourcePostgresPostgresPermission.CAN_CONNECT_AND_CREATE)),
]
spec = App(name=APP_NAME, description="The Lakebase Files · Detective HQ", resources=RESOURCES)
if APP_NAME in apps_now:
    w.apps.update(name=APP_NAME, app=spec)
    print(f"✅ Updated the app {APP_NAME}")
else:
    print(f"Creating the app {APP_NAME} (about 3 minutes)...")
    w.apps.create(app=spec).result()
    print(f"✅ Created the app {APP_NAME}")

app = w.apps.get(name=APP_NAME)
if not (app.compute_status and str(app.compute_status.state).endswith("ACTIVE")):
    print("   Starting the app's compute (about 2 minutes)...")
    w.apps.start(name=APP_NAME).result()

# the app's code, plus its settings file (app.yaml): how to start it, and which Lakebase compute and experiment to use
DEPLOY_DIR = f"/Workspace/Users/{ME}/.lakebase-files/detective-hq"
shutil.rmtree(DEPLOY_DIR, ignore_errors=True)
shutil.copytree(f"{REPO}/app", DEPLOY_DIR, ignore=shutil.ignore_patterns("__pycache__"))
with open(f"{DEPLOY_DIR}/app.yaml", "w") as f:
    f.write(f"command: ['python', 'app.py']\nenv:\n"
            f"  - name: ENDPOINT_NAME\n    value: '{BRANCH_PATH}/endpoints/{ENDPOINT}'\n"
            f"  - name: EXPERIMENT_ID\n    value: '{EXPERIMENT_ID}'\n")
print("   Deploying Detective HQ's code (about 1 minute)...")
w.apps.deploy(app_name=APP_NAME, app_deployment=AppDeployment(source_code_path=DEPLOY_DIR)).result()
app = w.apps.get(name=APP_NAME)
APP_SP = app.service_principal_client_id
print(f"✅ Detective HQ is running: {app.url}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 7 · Create the "Start my case" job
# MAGIC A **job** runs code on demand, on serverless compute. This one builds your case:
# MAGIC 1. loads ECHO Assistant's database into your Lakebase project (from `setup/01_setup_case.sql`)
# MAGIC 2. creates **your** unique case from your username
# MAGIC 3. turns every message into an **embedding** with a real AI model (for meaning search)
# MAGIC 4. writes ECHO's chat **traces** to MLflow
# MAGIC
# MAGIC Detective HQ is allowed to **run** this job (so its *Start my case* button works), but not to change it.

# COMMAND ----------

from databricks.sdk.service import compute, jobs

settings = jobs.JobSettings(
    name=JOB_NAME,
    parameters=[jobs.JobParameterDefinition(name="username", default="")],
    tasks=[jobs.Task(task_key="start_case", environment_key="default",
                     spark_python_task=jobs.SparkPythonTask(
                         python_file=f"{REPO}/src/start_case.py", source=jobs.Source.WORKSPACE,
                         parameters=[PROJECT_ID, APP_SP, EXPERIMENT_ID, "{{job.parameters.username}}",
                                     f"{REPO}/setup/01_setup_case.sql", f"{BRANCH_PATH}/endpoints/{ENDPOINT}"]))],
    environments=[jobs.JobEnvironment(environment_key="default", spec=compute.Environment(
        client="2", dependencies=["psycopg[binary]", "databricks-sdk>=0.81.0", "mlflow[databricks]>=3.1", "openai", "httpx"]))],
)
existing = next(iter(w.jobs.list(name=JOB_NAME)), None)
if existing:
    JOB_ID = existing.job_id
    w.jobs.reset(job_id=JOB_ID, new_settings=settings)
    print(f"✅ Updated the job: {JOB_NAME}")
else:
    JOB_ID = w.jobs.create(**settings.as_shallow_dict()).job_id
    print(f"✅ Created the job: {JOB_NAME}")
w.jobs.update_permissions(job_id=str(JOB_ID), access_control_list=[
    jobs.JobAccessControlRequest(service_principal_name=APP_SP, permission_level=jobs.JobPermissionLevel.CAN_MANAGE_RUN)])
print("✅ Detective HQ may run the job")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 8 · Build your case
# MAGIC Now the job runs and builds your unique case. It takes about **6 minutes**: part of the story happens in real time (a "cleanup" deletes evidence a few minutes after your case is created, and in Stage 3 you'll go back in time to recover it).

# COMMAND ----------

import time

if NEW_CASE:
    run = w.jobs.run_now(job_id=JOB_ID, job_parameters={"username": USERNAME})
    print(f"Building your case, detective {USERNAME}... (about 6 minutes)")
    started, last = time.time(), ""
    while True:
        r = w.jobs.get_run(run_id=run.run_id)
        life = str(r.state.life_cycle_state).split(".")[-1]
        if life != last:
            print(f"   {int(time.time() - started)}s · {life.lower().replace('_', ' ')}")
            last = life
        if life in ("TERMINATED", "SKIPPED", "INTERNAL_ERROR"):
            break
        time.sleep(15)
    result = str(r.state.result_state).split(".")[-1]
    if result != "SUCCESS":
        raise RuntimeError(f"Building the case failed ({result}). Open Jobs & Pipelines → '{JOB_NAME}' → the latest run to see why, "
                           "or click Start my case in Detective HQ to try again.")
    print("✅ Your case is ready!")
else:
    print("✅ Keeping your current case.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 9 · Open Detective HQ 🕵️
# MAGIC Click the link below. Keep **two browser tabs** open while you play: Detective HQ (the story and your missions) and **Lakebase** (where you do the detective work).
# MAGIC
# MAGIC Free Edition stops apps after 24 hours. If Detective HQ doesn't open another day, go to **Compute → Apps → detective-hq** and click **Start**. Your progress is saved in Lakebase.

# COMMAND ----------

displayHTML(f"""<div style="font-family:sans-serif;font-size:16px;padding:16px;border:2px solid #1D4ED8;border-radius:10px;background:#EEF4FF">
  🕵️ <b>Everything is ready, detective {USERNAME}.</b><br><br>
  <a href="{app.url}" target="_blank" style="font-size:18px;font-weight:700;color:#1D4ED8">👉 Open Detective HQ</a><br><br>
  <span style="font-size:13px;color:#475569">{app.url}</span></div>""")
