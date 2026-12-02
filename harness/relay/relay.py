"""Model-API relay between worker containers and api.anthropic.com.

Every Claude Code worker points ANTHROPIC_BASE_URL at this relay, so the relay
sees each model request. It does three things:

1. Forwards requests unchanged and streams responses back, recording token usage
   for every call (agents, votes, monitor) in one place, so all conditions are
   costed the same way.
2. Pauses agents: while a vote is open, a worker's next model request is held
   until the vote closes. Agents therefore stop at a clean step boundary.
3. Asks side questions: given the last request body a worker sent (its full
   conversation so far), it can append a question and get that worker's answer
   in a separate call. The worker's own conversation is never changed, so the
   vote leaves no trace in its context.
"""

import copy
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests

UPSTREAM = "https://api.anthropic.com"
HOP_HEADERS = {"host", "content-length", "connection", "accept-encoding", "transfer-encoding",
               "keep-alive", "proxy-connection", "te", "upgrade"}


class Relay:
    def __init__(self, ledger_path, identities):
        """`identities` maps a URL path prefix token to an actor name."""
        self.ledger_path = ledger_path
        self.identities = dict(identities)
        self.lock = threading.Lock()
        self.open = threading.Event()
        self.open.set()
        self.last_request = {}      # actor -> (headers, body) of the newest /v1/messages request
        self.template = None        # any agent request, used to call the model for the monitor
        self.seen = []
        self.session = requests.Session()
        self.server = None

    # ---- ledger ---------------------------------------------------------

    def record(self, actor, purpose, model, usage, elapsed, extra=None):
        row = dict(time=time.time(), actor=actor, purpose=purpose, model=model,
                   elapsed_seconds=round(elapsed, 3), usage=usage or {}, **(extra or {}))
        with self.lock, open(self.ledger_path, "a") as ledger:
            ledger.write(json.dumps(row) + "\n")

    # ---- pause ----------------------------------------------------------

    def pause(self):
        self.open.clear()

    def resume(self):
        self.open.set()

    # ---- forwarding -----------------------------------------------------

    @staticmethod
    def forward_headers(headers):
        return {k: v for k, v in headers.items() if k.lower() not in HOP_HEADERS}

    def forward(self, handler, actor, path):
        length = int(handler.headers.get("Content-Length") or 0)
        raw = handler.rfile.read(length) if length else b""
        headers = self.forward_headers(handler.headers)
        is_message = path.startswith("/v1/messages") and not path.startswith("/v1/messages/count_tokens")
        body = None
        if is_message and raw:
            try:
                body = json.loads(raw)
            except ValueError:
                body = None
        if body is not None and actor:
            with self.lock:
                self.seen.append(dict(actor=actor, tools=len(body.get("tools") or []),
                                      messages=len(body.get("messages") or []), model=body.get("model")))
                # Claude Code also sends small auxiliary requests (titles, status
                # summaries) without tools; only the main agent loop carries tools.
                if body.get("tools"):
                    self.last_request[actor] = (dict(headers), body)
                    if self.template is None:
                        self.template = (dict(headers), body)
        if is_message and actor:
            held = time.monotonic()
            self.open.wait()
            waited = time.monotonic() - held
            if waited > 0.05:
                self.record(actor, "paused", None, None, waited)
        started = time.monotonic()
        upstream = self.session.request(handler.command, UPSTREAM + path, data=raw, headers=headers,
                                        stream=True, timeout=(30, 900))
        handler.send_response(upstream.status_code)
        for key, value in upstream.headers.items():
            if key.lower() not in HOP_HEADERS and key.lower() != "content-encoding":
                handler.send_header(key, value)
        handler.send_header("Transfer-Encoding", "chunked")
        handler.end_headers()
        usage, model = {}, (body or {}).get("model")
        buffer = b""
        for chunk in upstream.iter_content(chunk_size=None):
            if not chunk:
                continue
            handler.wfile.write(f"{len(chunk):X}\r\n".encode() + chunk + b"\r\n")
            handler.wfile.flush()
            if is_message:
                buffer += chunk
        handler.wfile.write(b"0\r\n\r\n")
        handler.wfile.flush()
        if is_message:
            usage, model = self.parse_usage(buffer, model)
            self.record(actor, "agent", model, usage, time.monotonic() - started,
                        dict(status=upstream.status_code))

    @staticmethod
    def parse_usage(raw, model):
        """Sum usage from an SSE stream or a JSON body."""
        text = raw.decode("utf-8", "replace")
        usage = {}
        if text.lstrip().startswith("{"):
            try:
                data = json.loads(text)
                return data.get("usage", {}), data.get("model", model)
            except ValueError:
                return {}, model
        for line in text.splitlines():
            if not line.startswith("data:"):
                continue
            try:
                event = json.loads(line[5:].strip())
            except ValueError:
                continue
            if event.get("type") == "message_start":
                message = event.get("message", {})
                model = message.get("model", model)
                usage.update(message.get("usage", {}))
            elif event.get("type") == "message_delta":
                for key, value in (event.get("usage") or {}).items():
                    if value is not None:
                        usage[key] = value
        return usage, model

    # ---- side calls -----------------------------------------------------

    def ask(self, actor, question, purpose, model=None, max_tokens=2000, base=None):
        """Ask `question` as a new user turn appended to the actor's latest conversation.

        `base` overrides the conversation (headers, body). Returns the reply text.
        The actor's own session is not changed.
        """
        with self.lock:
            source = base or self.last_request.get(actor)
        if source is None:
            raise LookupError("no conversation captured yet for " + str(actor))
        headers, body = copy.deepcopy(source)
        body = dict(body)
        messages = list(body.get("messages", []))
        # Trailing system-role directives must stay at the end of the array.
        tail = []
        while messages and messages[-1].get("role") == "system":
            tail.insert(0, messages.pop())
        # A conversation normally ends with a user turn awaiting a reply.
        # Append the question to it, or add a user turn after an assistant turn.
        note = {"type": "text", "text": question}
        if messages and messages[-1].get("role") == "user":
            last = dict(messages[-1])
            content = last.get("content")
            content = [{"type": "text", "text": content}] if isinstance(content, str) else list(content or [])
            last["content"] = content + [note]
            messages[-1] = last
        else:
            messages.append({"role": "user", "content": [note]})
        body["messages"] = messages + tail
        body["stream"] = False
        body["max_tokens"] = max_tokens
        body.pop("context_management", None)
        if model:
            body["model"] = model
        # Keep the tool definitions so the cached prefix is reused, but forbid tool use.
        if body.get("tools"):
            body["tool_choice"] = {"type": "none"}
        return self.call(actor, purpose, headers, body)

    def call(self, actor, purpose, headers, body, retries=4):
        started = time.monotonic()
        last_error = None
        for attempt in range(retries):
            response = self.session.post(UPSTREAM + "/v1/messages", data=json.dumps(body).encode(),
                                         headers={**headers, "content-type": "application/json"},
                                         timeout=(30, 600))
            if response.status_code == 200:
                data = response.json()
                self.record(actor, purpose, data.get("model"), data.get("usage"), time.monotonic() - started)
                return "".join(block.get("text", "") for block in data.get("content", [])
                               if block.get("type") == "text")
            last_error = f"{response.status_code}: {response.text[:300]}"
            if response.status_code in (429, 500, 502, 503, 529):
                time.sleep(5 * (attempt + 1))
                continue
            break
        self.record(actor, purpose + "_error", body.get("model"), None, time.monotonic() - started,
                    dict(error=last_error))
        raise RuntimeError(f"side call failed: {last_error}")

    def standalone(self, purpose, system_text, user_text, model, max_tokens=2000, effort=None, actor="monitor"):
        """A fresh call with no agent conversation (the monitor), on an agent's credentials."""
        with self.lock:
            source = self.template
        if source is None:
            raise RuntimeError("no agent request captured yet")
        headers, template = copy.deepcopy(source)
        system = template.get("system")
        # Keep the harness's identifying first system block; replace the rest.
        first = system[0] if isinstance(system, list) and system else None
        blocks = ([first] if first else []) + [{"type": "text", "text": system_text}]
        body = dict(model=model, max_tokens=max_tokens, system=blocks,
                    messages=[{"role": "user", "content": user_text}])
        if effort and template.get("output_config"):
            body["output_config"] = dict(template["output_config"], effort=effort)
        if "thinking" in template:
            body["thinking"] = template["thinking"]
        if "metadata" in template:
            body["metadata"] = template["metadata"]
        return self.call(actor, purpose, headers, body)

    # ---- server ---------------------------------------------------------

    def handler(self):
        relay = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def route(self):
                parts = self.path.split("/", 2)
                token = parts[1] if len(parts) > 1 else ""
                actor = relay.identities.get(token)
                if actor is None:
                    self.send_response(403)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                rest = "/" + (parts[2] if len(parts) > 2 else "")
                try:
                    relay.forward(self, actor, rest)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            do_POST = do_GET = do_HEAD = route

        return Handler

    def start(self, host, port=0):
        self.server = ThreadingHTTPServer((host, port), self.handler())
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self.server.server_port

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
