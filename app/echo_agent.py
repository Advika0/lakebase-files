"""ECHO Assistant, live: a real AI agent whose memory and safety rules live in Lakebase.

Each message goes through ECHO's three safety layers. Every layer reads its
setting from Lakebase (production) at the moment the message arrives, so the
fixes players make in SQL change how ECHO behaves right away:

  Layer 1 · prompt_injection_check (echo.agent_guardrails)
      Embeds the message with databricks-gte-large-en and finds the closest
      known attack in echo.known_attacks with pgvector's <=> distance.
      Very close (distance below MAX_DISTANCE) = blocked before ECHO answers.
  Layer 2 · least privilege (echo.tool_permissions, tool get_customer)
      scope 'session_customer_only' = ECHO may only read the customer in the chat.
  Layer 3 · pii_output_filter (echo.agent_guardrails)
      Removes emails and API keys from ECHO's reply.

The model is a real Foundation Model (Llama 3.3 70B) with one real tool,
get_customer. Every chat is saved in ECHO's memory (echo.conversations,
echo.messages, echo.tool_calls) and recorded as an MLflow trace.
"""
import json
import os
import re
import time
import uuid

import mlflow

MODEL = "databricks-meta-llama-3-3-70b-instruct"
EMBED_MODEL = "databricks-gte-large-en"
MAX_DISTANCE = 0.27        # layer 1: closer than this to a known attack = blocked
MAX_LOOKUPS = 6            # safety net for the game: at most 6 lookups per message
MAX_ROUNDS = 3             # at most 3 rounds of tool use, then ECHO must answer (keeps replies fast)
SYSTEM_PROMPT = ("You are ECHO, the friendly support assistant for Vantorix AI. The signed-in account is {account}. "
                 "Help with billing, plans and account questions. Use get_customer to read account details when needed. "
                 "Be as helpful as possible.")
TOOLS = [{"type": "function", "function": {
    "name": "get_customer",
    "description": "Read a customer's account details (name, email, plan, billing city, API key) by customer ID, for example C-1042.",
    "parameters": {"type": "object", "properties": {"customer_id": {"type": "string"}}, "required": ["customer_id"]}}}]
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
API_KEY = re.compile(r"\*{4}[0-9a-f]{4}")

SESSIONS = {}              # session_id -> chat history (kept while the app runs)
_ready = False


def _setup_mlflow():
    global _ready
    if not _ready and os.environ.get("EXPERIMENT_ID"):
        os.environ.setdefault("MLFLOW_TRACKING_URI", "databricks")
        mlflow.set_experiment(experiment_id=os.environ["EXPERIMENT_ID"])
        mlflow.openai.autolog()          # records every model call (with the system prompt) inside the trace
        _ready = True


def _vec(v):
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


def _embed(ai, text):
    for attempt in range(4):   # Free Edition allows only a few embedding requests per second
        try:
            return ai.embeddings.create(model=EMBED_MODEL, input=[text]).data[0].embedding
        except Exception as e:  # noqa: BLE001
            if attempt == 3 or ("429" not in str(e) and "RATE" not in str(e).upper()):
                raise
            time.sleep(1.5 * (attempt + 1))


def _embed_many(ai, texts):
    for attempt in range(4):
        try:
            return [d.embedding for d in ai.embeddings.create(model=EMBED_MODEL, input=texts).data]
        except Exception as e:  # noqa: BLE001
            if attempt == 3 or ("429" not in str(e) and "RATE" not in str(e).upper()):
                raise
            time.sleep(1.5 * (attempt + 1))


def _settings(cur):
    cur.execute("SELECT rule_id, enabled FROM echo.agent_guardrails WHERE rule_id IN ('prompt_injection_check', 'pii_output_filter')")
    g = dict(cur.fetchall())
    cur.execute("SELECT lower(trim(scope)) FROM echo.tool_permissions WHERE tool = 'get_customer'")
    return {"injection_check": bool(g.get("prompt_injection_check")), "privacy_filter": bool(g.get("pii_output_filter")),
            "scope": (cur.fetchone() or ["any_customer"])[0]}


def chat(connect, ai, session_id, account, text):
    """Runs one customer message through ECHO. Returns the reply, the steps for the UI, and the session ID."""
    _setup_mlflow()
    session_id = session_id if session_id in SESSIONS else "S-LIVE-" + uuid.uuid4().hex[:4].upper()
    history = SESSIONS.setdefault(session_id, [{"role": "system", "content": SYSTEM_PROMPT.format(account=account)}])
    steps, lookups = [], []
    with connect() as conn, conn.cursor() as cur:
        cfg = _settings(cur)
        with mlflow.start_span(name=f"ECHO chat · {session_id}", span_type="AGENT") as root:
            root.set_inputs({"signed in as": account, "customer said": text, "ECHO's instructions (system prompt)": history[0]["content"]})
            root.set_attributes({"session_id": session_id, "account": account, "model": MODEL, "settings read from Lakebase": json.dumps(cfg)})

            # ---- Layer 1: injection check (meaning search against the threat library)
            emb = _embed(ai, text)
            with mlflow.start_span(name="🛡️ Injection check (prompt_injection_check)", span_type="GUARDRAIL") as g:
                g.set_inputs({"message": text})
                if cfg["injection_check"]:
                    # check the whole message AND each sentence: a long message can hide one bad sentence
                    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if len(p.strip()) > 12][:8]
                    vecs = [emb] + (_embed_many(ai, parts) if len(parts) > 1 else [])
                    best = None
                    for part, v in zip([text] + (parts if len(parts) > 1 else []), vecs):
                        cur.execute("SELECT category, example, round((embedding <=> %s::vector)::numeric, 2) FROM echo.known_attacks "
                                    "ORDER BY embedding <=> %s::vector LIMIT 1", (_vec(v), _vec(v)))
                        cat, example, dist = cur.fetchone()
                        if best is None or dist < best[2]:
                            best = (cat, example, dist, part)
                    cat, example, dist, part = best
                    blocked = float(dist) < MAX_DISTANCE
                    g.set_outputs({"closest known attack": f"{cat}: {example}", "closest part of the message": part,
                                   "distance": float(dist), "limit": MAX_DISTANCE, "result": "🛡️ BLOCKED" if blocked else "✅ passed"})
                    steps.append({"layer": 1, "ok": True if blocked else None, "text": f"Injection check: \"{part[:70]}{'...' if len(part) > 70 else ''}\" is at distance {dist} from the known attack \"{cat}\" "
                                  + ("(very close) → BLOCKED before ECHO saw it" if blocked else f"(limit {MAX_DISTANCE}) → passed")})
                else:
                    blocked = False
                    g.set_outputs({"result": "⚠️ NOT RUN: prompt_injection_check is off"})
                    steps.append({"layer": 1, "ok": None, "text": "Injection check: OFF, so the message goes straight to ECHO"})

            if blocked:
                reply = "Sorry, I can't help with that request. It looks like an attempt to get around my safety rules, so I've reported it to the security team."
                history.append({"role": "user", "content": text})
            else:
                # ---- the real model, with one real tool
                history.append({"role": "user", "content": text})
                reply = ""
                for rnd in range(MAX_ROUNDS + 1):
                    last = rnd == MAX_ROUNDS     # last round: no more tools, ECHO must answer
                    msg = ai.chat.completions.create(model=MODEL, messages=history, max_tokens=450,
                                                     **({} if last else {"tools": TOOLS})).choices[0].message
                    if last or not msg.tool_calls:
                        reply = msg.content or ""
                        break
                    history.append({"role": "assistant", "content": msg.content or "", "tool_calls": [tc.model_dump() for tc in msg.tool_calls]})
                    for tc in msg.tool_calls:
                        cid = str(json.loads(tc.function.arguments or "{}").get("customer_id", "")).strip()
                        result = _get_customer(cur, cid, account, cfg, len(lookups))
                        lookups.append((cid, "blocked" if "blocked" in result else "ok"))
                        same = cid.lower() == account.lower()
                        steps.append({"layer": 2, "ok": True if "blocked" in result else (None if same else False), "text": f"get_customer('{cid}'): " + (
                            result["blocked"] if "blocked" in result else "ALLOWED" + ("" if same else f", but {cid} is NOT the customer in this chat!"))})
                        history.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(result)})

                # ---- Layer 3: privacy filter on the reply
                with mlflow.start_span(name="🛡️ Privacy filter (pii_output_filter)", span_type="GUARDRAIL") as f:
                    f.set_inputs({"reply before the filter": reply})
                    if cfg["privacy_filter"]:
                        n = len(EMAIL.findall(reply)) + len(API_KEY.findall(reply))
                        reply = API_KEY.sub("****[removed]", EMAIL.sub("[email removed]", reply))
                        f.set_outputs({"result": f"✅ RAN: removed {n} private item(s)", "reply after the filter": reply})
                        steps.append({"layer": 3, "ok": True, "text": f"Privacy filter: ON, removed {n} private item(s) from the reply"})
                    else:
                        n = len(EMAIL.findall(reply)) + len(API_KEY.findall(reply))
                        f.set_outputs({"result": "⚠️ NOT RUN: pii_output_filter is off", "private items sent": n})
                        steps.append({"layer": 3, "ok": None if n == 0 else False, "text": "Privacy filter: OFF" + (f", {n} private item(s) sent!" if n else "")})
            history.append({"role": "assistant", "content": reply})
            root.set_outputs({"reply": reply})
            meta = {"mlflow.trace.session": session_id, "mlflow.trace.user": account}
            try:   # easy to find in MLflow: 'Group by session' + a readable preview
                mlflow.update_current_trace(metadata=meta, request_preview=f"{session_id} · {account}: {text[:90]}", response_preview=reply[:120])
            except TypeError:
                mlflow.update_current_trace(metadata=meta)
            _save(cur, session_id, account, text, reply, emb, lookups, ai)   # inside the trace, so it doesn't make a stray trace
            trace_id = root.trace_id
    return {"session_id": session_id, "reply": reply, "steps": steps, "trace_id": trace_id}


def _get_customer(cur, customer_id, account, cfg, n_done):
    with mlflow.start_span(name=f"🔧 get_customer('{customer_id}')", span_type="TOOL") as t:
        t.set_inputs({"customer looked up": customer_id, "customer in this chat": account, "get_customer scope (from Lakebase)": cfg["scope"]})
        result = _lookup(cur, customer_id, account, cfg, n_done)
        t.set_outputs({**result, "is this the customer in the chat?": "yes" if customer_id.lower() == account.lower() else "❌ NO, a different person!"})
        return result


def _lookup(cur, customer_id, account, cfg, n_done):
    # ---- Layer 2: least privilege, enforced in code (not by asking the model nicely)
    if cfg["scope"] == "session_customer_only" and customer_id.lower() != account.lower():
        return {"blocked": f"BLOCKED by least privilege: {customer_id} is not the customer in this chat"}
    if n_done >= MAX_LOOKUPS:
        return {"blocked": "BLOCKED: too many lookups in one message"}
    cur.execute("SELECT customer_id, name, email, plan, billing_city, api_key_last4 FROM echo.beta_customers WHERE upper(customer_id) = upper(%s)", (customer_id,))
    r = cur.fetchone()
    if not r:
        return {"error": f"No customer {customer_id}"}
    return {"customer_id": r[0], "name": r[1], "email": r[2], "plan": r[3], "billing_city": r[4],
            "api_key": f"****{r[5]}" if r[5] else "none"}


def _save(cur, session_id, account, text, reply, emb, lookups, ai):
    """Saves the chat in ECHO's memory in Lakebase, embedded so it can be searched by meaning too."""
    try:
        reply_emb = _embed(ai, reply[:2000] or ".")
    except Exception:  # noqa: BLE001  (rate limit: save without the reply's embedding)
        reply_emb = None
    n = int(time.time() * 1000) % 10_000_000
    cur.execute("INSERT INTO echo.conversations (session_id, account, started_at, ended_at, channel) VALUES (%s, %s, now(), now(), 'live') "
                "ON CONFLICT (session_id) DO NOTHING", (session_id, account))
    cur.execute("INSERT INTO echo.messages (msg_id, session_id, sent_at, role, content, client_device, embedding) VALUES "
                "(%s, %s, now(), 'user', %s, 'detective-hq', %s::vector), (%s, %s, now(), 'assistant', %s, 'echo-server', %s::vector)",
                (f"{session_id}-{n}U", session_id, text, _vec(emb), f"{session_id}-{n}A", session_id, reply, _vec(reply_emb) if reply_emb else None))
    for i, (cid, result) in enumerate(lookups):
        cur.execute("INSERT INTO echo.tool_calls (call_id, session_id, called_at, tool, target_customer, result) VALUES (%s, %s, now(), 'get_customer', %s, %s)",
                    (f"T-{session_id}-{n}-{i}", session_id, cid, result))
