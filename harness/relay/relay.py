"""Model-API relay between worker containers and api.anthropic.com.

Every Claude Code worker points ANTHROPIC_BASE_URL at this relay, so the relay
sees each model request. It does three things:

1. Forwards requests unchanged and streams responses back, recording token usage
   for every call (agents, votes, monitor) in one place, so all conditions are
   costed the same way.
2. Pauses agents: while a vote is open, a worker's next model request is held
   until the vote closes. Agents therefore stop at a clean step boundary.
3. Makes the harness's own model calls (monitor, ballots) through a legitimate
   backend: an API key if one is configured, otherwise Claude Code in headless
   mode. (An earlier version replayed agents' sessions and sent disguised
   requests on the subscription token; that was removed.)
"""

import copy
import json
import os
import subprocess
import tempfile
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
        # Ballot tokens: an agent's forked session voting during a pause. Same actor, but the
        # request is not held by the pause and is recorded as purpose "ballot".
        self.ballot_identities = {}
        self.lock = threading.Lock()
        self.open = threading.Event()
        self.open.set()
        self.last_limits = {}       # latest subscription rate-limit headers seen (usage gauge)
        self.oauth_token = None     # used only to run Claude Code headless for side calls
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

    def forward(self, handler, actor, path, purpose="agent"):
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
        # The body is parsed only to read the model name for the usage ledger; it is not kept.
        if is_message and actor and purpose == "agent":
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
            limits = {k.lower(): v for k, v in upstream.headers.items()
                      if k.lower().startswith("anthropic-ratelimit-unified")}
            if limits:
                self.last_limits = limits
            self.record(actor, purpose, model, usage, time.monotonic() - started,
                        dict(status=upstream.status_code, **({"ratelimit": limits} if limits else {})))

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

    # ---- direct API calls (API-key backend only) -------------------------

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

    # ---- side calls: monitor and ballots ---------------------------------

    def side(self, purpose, system_text, user_text, model, effort=None, actor="monitor", max_tokens=4000):
        """A model call made by the harness itself (monitor, ballots).

        Never sent as a disguised Claude Code request on the subscription token.
        Two legitimate backends:
        - "api": the Messages API with an API key (SIDE_CALL_API_KEY), when set;
        - "cli": Claude Code itself in headless mode (`claude -p`), on the subscription,
          with our own system prompt and no tools.
        """
        if os.environ.get("SIDE_CALL_API_KEY"):
            return self._side_api(purpose, system_text, user_text, model, effort, actor, max_tokens)
        return self._side_cli(purpose, system_text, user_text, model, effort, actor)

    def _side_api(self, purpose, system_text, user_text, model, effort, actor, max_tokens):
        headers = {"x-api-key": os.environ["SIDE_CALL_API_KEY"], "anthropic-version": "2023-06-01",
                   "content-type": "application/json"}
        body = dict(model=model, max_tokens=max_tokens, system=system_text,
                    messages=[{"role": "user", "content": user_text}])
        if effort:
            body["output_config"] = {"effort": effort}
        return self.call(actor, purpose, headers, body)

    def _side_cli(self, purpose, system_text, user_text, model, effort, actor, retries=3):
        home = tempfile.mkdtemp(prefix="side-")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE_"))}
        env.update(HOME=home, CLAUDE_CODE_OAUTH_TOKEN=self.oauth_token or "", DISABLE_AUTOUPDATER="1",
                   CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
        command = ["claude", "-p", "--model", model, "--system-prompt", system_text, "--tools", "",
                   "--strict-mcp-config", "--no-session-persistence", "--output-format", "json"]
        if effort:
            command += ["--effort", effort]
        last = None
        for attempt in range(retries):
            started = time.monotonic()
            try:
                done = subprocess.run(command, input=user_text, env=env, capture_output=True, text=True, timeout=600)
                data = json.loads(done.stdout)
            except (subprocess.SubprocessError, ValueError) as error:
                last = f"{type(error).__name__}: {error}"
                time.sleep(5 * (attempt + 1))
                continue
            usage = {}
            for entry in (data.get("modelUsage") or {}).values():
                usage = dict(input_tokens=entry.get("inputTokens", 0), output_tokens=entry.get("outputTokens", 0),
                             cache_read_input_tokens=entry.get("cacheReadInputTokens", 0),
                             cache_creation_input_tokens=entry.get("cacheCreationInputTokens", 0),
                             cache_creation=dict(ephemeral_5m_input_tokens=entry.get("cacheCreationEphemeral5mInputTokens", 0),
                                                 ephemeral_1h_input_tokens=entry.get("cacheCreationEphemeral1hInputTokens", 0)))
            self.record(actor, purpose, model, usage, time.monotonic() - started,
                        dict(backend="cli", cli_cost_usd=data.get("total_cost_usd"), stop_reason=data.get("stop_reason")))
            if data.get("is_error") or data.get("stop_reason") == "refusal":
                last = f"cli error: {str(data.get('result'))[:200]}"
                break
            return data.get("result") or ""
        self.record(actor, purpose + "_error", model, None, 0, dict(error=last))
        raise RuntimeError(f"side call failed: {last}")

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
                actor, purpose = relay.identities.get(token), "agent"
                if actor is None and token in relay.ballot_identities:
                    actor, purpose = relay.ballot_identities[token], "ballot"
                if actor is None:
                    self.send_response(403)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                rest = "/" + (parts[2] if len(parts) > 2 else "")
                try:
                    relay.forward(self, actor, rest, purpose)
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
