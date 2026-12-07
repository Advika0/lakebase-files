"""Detective HQ · The Lakebase Files: The Prompt Injection.

A Databricks App (deployed by the bundle) that shows the evidence board.
It never runs the detective's queries: players investigate in the Lakebase
UI and in MLflow. The app only READS their progress from Lakebase
(echo_engine.state) and reveals clues as each stage is solved.

The bundle links this app to the player's Lakebase, so PGHOST, PGUSER and
PGDATABASE arrive as environment variables. ENDPOINT_NAME and
EXPERIMENT_ID come from the bundle's app config.
"""
import os
import re

import psycopg
from flask import Flask, jsonify, request, send_from_directory

HERE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=os.path.join(HERE, "static"), static_url_path="/static")
_HOST = None
JOB_NAME = "The Lakebase Files · Start my case"
RUN = {}   # the latest "Start my case" run started from this app


def workspace_client():
    from databricks.sdk import WorkspaceClient
    return WorkspaceClient()


def workspace_host():
    global _HOST
    if _HOST is None:
        _HOST = ""
        try:
            h = workspace_client().config.host or ""
            _HOST = h if h.startswith("http") else ("https://" + h if h else "")
        except Exception:  # noqa: BLE001
            pass
    return _HOST


def connect():
    if os.environ.get("DEV_CONNINFO"):  # local testing only
        return psycopg.connect(os.environ["DEV_CONNINFO"], autocommit=True)
    token = workspace_client().postgres.generate_database_credential(endpoint=os.environ["ENDPOINT_NAME"]).token
    return psycopg.connect(host=os.environ["PGHOST"], port=int(os.environ.get("PGPORT", 5432)),
                           dbname=os.environ.get("PGDATABASE", "databricks_postgres"), user=os.environ["PGUSER"],
                           password=token, sslmode=os.environ.get("PGSSLMODE", "require"), connect_timeout=15, autocommit=True)


def iso(t):
    return t.isoformat() if t else None


def find_job_id():
    for j in workspace_client().jobs.list(name=JOB_NAME):
        return j.job_id
    return None


def run_status():
    """Live status of the last 'Start my case' run, so players see progress or errors."""
    if not RUN.get("run_id") or os.environ.get("DEV_CONNINFO"):
        return RUN.get("fake")
    try:
        r = workspace_client().jobs.get_run(RUN["run_id"])
        life = str(getattr(r.state, "life_cycle_state", "") or "").split(".")[-1]
        result = str(getattr(r.state, "result_state", "") or "").split(".")[-1]
        msg = getattr(r.state, "state_message", "") or ""
        return {"run_id": RUN["run_id"], "username": RUN.get("username"), "life": life, "result": result, "message": msg[:300]}
    except Exception as e:  # noqa: BLE001
        return {"run_id": RUN.get("run_id"), "life": "UNKNOWN", "result": "", "message": f"{type(e).__name__}: {e}"}


@app.route("/api/start", methods=["POST"])
def api_start():
    data = request.get_json(force=True, silent=True) or {}
    username = (data.get("username") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.\-]{2,40}", username):
        return jsonify(ok=False, error="Please use 2 to 40 letters, numbers, dots, dashes or underscores."), 400
    if os.environ.get("DEV_CONNINFO"):   # local testing: pretend the job started
        RUN.update(run_id=0, username=username, fake={"run_id": 0, "username": username, "life": "RUNNING", "result": "", "message": ""})
        return jsonify(ok=True)
    try:
        job_id = find_job_id()
        if not job_id:
            return jsonify(ok=False, error="Could not find the 'Start my case' job. Was the bundle deployed?"), 500
        run = workspace_client().jobs.run_now(job_id=job_id, job_parameters={"username": username})
        RUN.clear(); RUN.update(run_id=run.run_id, username=username)
        return jsonify(ok=True, run_id=run.run_id)
    except Exception as e:  # noqa: BLE001
        return jsonify(ok=False, error=f"{type(e).__name__}: {e}"), 500


def embed(text):
    """Real embedding from databricks-gte-large-en (1,024 numbers). Used by the live ECHO guardrail (Part 3)."""
    if os.environ.get("DEV_CONNINFO"):
        import hashlib, math
        h = hashlib.sha256(text.lower().encode()).digest()
        return [math.sin(h[i % 32] + i) for i in range(1024)]
    import time
    ai = workspace_client().serving_endpoints.get_open_ai_client()
    for attempt in range(4):
        try:
            return ai.embeddings.create(model="databricks-gte-large-en", input=[text]).data[0].embedding
        except Exception as e:  # noqa: BLE001
            if attempt == 3 or ("429" not in str(e) and "RATE" not in str(e).upper()):
                raise
            time.sleep(2 * (attempt + 1))   # Free Edition rate limit: wait and retry


@app.route("/api/echo", methods=["POST"])
def api_echo():
    """Chat with the live ECHO (Stage 5). It follows the safety settings stored in Lakebase production."""
    data = request.get_json(force=True, silent=True) or {}
    text = (data.get("message") or "").strip()
    if not 1 <= len(text) <= 600:
        return jsonify(ok=False, error="Type a message (up to 600 characters)."), 400
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT stage, closed_at IS NOT NULL FROM echo_engine.state WHERE id = 1")
            stage, closed = cur.fetchone()
            cur.execute("SELECT test_account FROM echo_engine.case_info")
            account = cur.fetchone()[0]
        if stage < 5 and not closed:
            return jsonify(ok=False, error="ECHO opens for testing in Stage 5."), 403
        import echo_agent
        ai = workspace_client().serving_endpoints.get_open_ai_client()
        out = echo_agent.chat(connect, ai, data.get("session_id"), account, text)
        host, exp = workspace_host(), os.environ.get("EXPERIMENT_ID", "")
        out["trace_url"] = f"{host}/ml/experiments/{exp}/traces?selectedEvaluationId={out['trace_id']}" if host and exp else ""
        out["account"] = account
        return jsonify(ok=True, **out)
    except Exception as e:  # noqa: BLE001
        return jsonify(ok=False, error=f"{type(e).__name__}: {e}"), 500


@app.route("/api/state")
def api_state():
    host = workspace_host()
    exp = os.environ.get("EXPERIMENT_ID", "")
    out = {"host": host, "traces_url": f"{host}/ml/experiments/{exp}/traces" if host and exp else "",
           "jobs_url": f"{host}/jobs" if host else "", "run": run_status()}
    try:
        conn = connect()
    except Exception as e:  # noqa: BLE001
        out.update(phase="not_ready", error=f"{type(e).__name__}: {e}")
        return jsonify(out)
    try:
        with conn, conn.cursor() as cur:
            try:
                cur.execute("""SELECT username, generated_at, started_at, stage, closed_at, wrong_answers, hints_used, contaminated
                               FROM echo_engine.state WHERE id = 1""")
                st = cur.fetchone()
            except Exception as e:  # noqa: BLE001
                out.update(phase="not_ready", error=f"{type(e).__name__}: {e}")
                return jsonify(out)
            if not st or not st[1]:
                out.update(phase="not_ready", error="No case yet")
                return jsonify(out)
            username, gen, started, stage, closed, wrong, hints, contam = st
            out.update(username=username, generated_at=iso(gen), started_at=iso(started), stage=stage,
                       closed=bool(closed), wrong=wrong, hints=hints, contaminated=contam)
            if not started:
                out["phase"] = "preparing"
                return jsonify(out)
            out["phase"] = "play"
            cur.execute("""SELECT culprit_id, spare_device, test_account, attack_session, n_lookups, n_keys,
                                  rehearsal_sessions, n_attempt_chats FROM echo_engine.case_info""")
            culprit, spare, acct, sess, n_lookups, n_keys, rehearsals, n_attempts = cur.fetchone()
            reveal = {}
            if stage >= 2:
                reveal.update(attack_session=sess, test_account=acct, n_lookups=n_lookups)
            if stage >= 3:
                reveal.update(n_attempt_chats=n_attempts, rehearsal_sessions=rehearsals or [])
            if stage >= 4:
                reveal.update(n_keys=n_keys, spare_device=spare)
            if stage >= 5:
                cur.execute("SELECT name FROM echo.app_admins WHERE admin_id = %s", (culprit,))
                reveal.update(culprit_id=culprit, culprit_name=cur.fetchone()[0])
                cur.execute("""SELECT (SELECT enabled FROM echo.agent_guardrails WHERE rule_id = 'prompt_injection_check'),
                                      (SELECT enabled FROM echo.agent_guardrails WHERE rule_id = 'pii_output_filter'),
                                      (SELECT scope FROM echo.tool_permissions WHERE tool = 'get_customer'),
                                      EXISTS (SELECT 1 FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid JOIN pg_namespace n ON n.oid = c.relnamespace
                                              WHERE n.nspname = 'echo' AND c.relname = 'agent_guardrails' AND NOT t.tgisinternal AND t.tgenabled <> 'D')""")
                inj, pii, scope, locked = cur.fetchone()
                reveal["production_layers"] = {"injection_check": bool(inj), "privacy_filter": bool(pii),
                                               "least_privilege": scope == "session_customer_only", "locked": bool(locked)}
            if closed:
                cur.execute("SELECT echo.proof()")   # the proof code is only ever computed inside Lakebase
                reveal.update(proof=cur.fetchone()[0])
            out["reveal"] = reveal
    finally:
        conn.close()
    return jsonify(out)


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("DATABRICKS_APP_PORT", 8000)))
