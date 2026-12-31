"""MCP / tool router (spec §50-51): MCP servers are capabilities, not administrators.

A minimal Model Context Protocol client over the stdio transport (newline-delimited
JSON-RPC 2.0), and over Streamable HTTP for a server that runs on its own on this computer
(``HttpMcpClient``, a record with ``url`` instead of ``command``: WanGP, the owner's ask
2026-12-30). Only servers whose registry record is APPROVED/ACTIVE are started.
Each tool a server exposes is registered on the Universal Gateway as its own
capability (``run.mcp__<server>__<tool>``), so permission levels, revocation,
budgets, network trust and audit all apply per tool. Tools default to
APPROVAL_REQUIRED unless the registry record explicitly marks them read-only.

The connector manager (Phase 2, 2026-11-11): ``check`` starts an approved server, lists its
tools within a time limit and records the result in ``BAU_HOME/mcp/health.json``; the owner
pins that tool list (``bau mcp pin``, its SHA-256 in the record as ``schema_sha256``). From
then on ``attach`` refuses the server whenever its tools, descriptions or input schemas
differ from the pinned list, until the owner checks and pins again. A server never pinned does
not start at all (an approval alone goes stale as soon as the server changes), and a server
revoked while an agent is using it stops answering at that agent's next call (``live``).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import subprocess
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import __version__
from .gateway import Gateway, Handler
from .models.providers import ToolSpec

PROTOCOL_VERSION = "2025-06-18"


class McpError(RuntimeError):
    pass


class McpClient:
    def __init__(self, command: list[str], env: dict[str, str] | None = None,
                 timeout: float = 60.0):
        if any(k.upper().endswith(("KEY", "TOKEN", "SECRET", "PASSWORD")) for k in env or {}):
            # Credentials reach MCP servers through the secret store, never via BAU config.
            raise PermissionError("pass MCP credentials through the secret store, not config")
        # Minimal environment: a third-party server never inherits BAU's own variables
        # (API keys, BAU_HOME, approval paths). It gets only what its record declares.
        base = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "LC_ALL", "TZ")
                if k in os.environ}
        self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, bufsize=1,
                                     env={**base, **(env or {})})
        self.timeout = timeout
        self._id = 0
        self._lock = threading.Lock()

    def _request(self, method: str, params: dict[str, Any] | None = None) -> Any:
        with self._lock:
            self._id += 1
            rid = self._id
            msg = {"jsonrpc": "2.0", "id": rid, "method": method}
            if params is not None:
                msg["params"] = params
            assert self.proc.stdin and self.proc.stdout
            self.proc.stdin.write(json.dumps(msg) + "\n")
            self.proc.stdin.flush()
            while True:
                line = self.proc.stdout.readline()
                if not line:
                    raise McpError(f"MCP server exited during {method}")
                resp = json.loads(line)
                if resp.get("id") != rid:
                    continue            # notification or unrelated message
                if "error" in resp:
                    raise McpError(f"{method}: {resp['error'].get('message')}")
                return resp.get("result")

    def _notify(self, method: str) -> None:
        assert self.proc.stdin
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method}) + "\n")
        self.proc.stdin.flush()

    def initialize(self) -> dict[str, Any]:
        res = self._request("initialize", {"protocolVersion": PROTOCOL_VERSION,
                                           "capabilities": {},
                                           "clientInfo": {"name": "bau", "version": __version__}})
        self._notify("notifications/initialized")
        return res

    def list_tools(self) -> list[dict[str, Any]]:
        tools, cursor = [], None
        while True:
            res = self._request("tools/list", {"cursor": cursor} if cursor else {})
            tools += res.get("tools", [])
            cursor = res.get("nextCursor")
            if not cursor:
                return tools

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        res = self._request("tools/call", {"name": name, "arguments": arguments})
        return _result(res)

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()


# Streamable HTTP (modelcontextprotocol.io/specification/2025-06-18/basic/transports, read
# 2026-12-30): every message is its own POST to the one MCP address, with Accept listing both
# application/json and text/event-stream; a request is answered as one JSON object or as an
# event stream carrying the response; a notification is answered 202 with no body. A session
# id sent back in Mcp-Session-Id on the initialize answer goes on every later request, and so
# does MCP-Protocol-Version with the version agreed at initialize. 404 on a request carrying
# the session id means the server ended the session. DELETE with the id ends it.
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def loopback_http(url: str) -> urllib.parse.SplitResult:
    """Only a server on this computer: a server elsewhere (a rented GPU) comes through an SSH
    tunnel to 127.0.0.1, as ComfyUI does (media/comfy.py), so nothing goes out unchecked."""
    u = urllib.parse.urlsplit(url)
    if (u.scheme != "http" or (u.hostname or "") not in LOOPBACK or u.username or u.password
            or not u.port):
        raise PermissionError(f"an HTTP MCP server must be on this computer, like "
                              f"http://127.0.0.1:7866/mcp (got {url!r}); a server on another "
                              "machine comes through an SSH tunnel to 127.0.0.1")
    return u


class HttpMcpClient:
    """The same four calls as ``McpClient`` over Streamable HTTP. Never through a proxy: the
    address is this computer's own."""

    def __init__(self, url: str, timeout: float = 60.0, opener: Any = None):
        loopback_http(url)
        self.url = url
        self.timeout = timeout
        self._open = opener or urllib.request.build_opener(urllib.request.ProxyHandler({})).open
        self.session: str | None = None
        self.version: str | None = None
        self._id = 0
        self._lock = threading.Lock()

    def _post(self, msg: dict[str, Any], timeout: float | None = None) -> list[dict[str, Any]]:
        headers = {"Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream"}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        if self.version:
            headers["MCP-Protocol-Version"] = self.version
        req = urllib.request.Request(self.url, data=json.dumps(msg).encode(), headers=headers,
                                     method="POST")
        try:
            with self._open(req, timeout=timeout or self.timeout) as r:
                sid = r.headers.get("Mcp-Session-Id")
                ctype = r.headers.get("Content-Type") or ""
                body = r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404 and self.session:
                raise McpError("the MCP server ended this session (404): connect again") from e
            raise McpError(f"{msg.get('method')}: HTTP {e.code}") from e
        except OSError as e:
            raise McpError(f"{msg.get('method')}: cannot reach {self.url}: {e}") from e
        if sid:
            self.session = sid
        text = body.decode("utf-8", "replace").strip()
        if not text:
            return []
        if "text/event-stream" in ctype:
            out = []
            for event in text.replace("\r\n", "\n").split("\n\n"):
                data = "\n".join(line[5:].lstrip() for line in event.split("\n")
                                 if line.startswith("data:"))
                if data:
                    out.append(json.loads(data))
            return out
        doc = json.loads(text)
        return doc if isinstance(doc, list) else [doc]

    def _request(self, method: str, params: dict[str, Any] | None = None,
                 timeout: float | None = None) -> Any:
        with self._lock:
            self._id += 1
            rid = self._id
        msg: dict[str, Any] = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            msg["params"] = params
        for resp in self._post(msg, timeout):
            if resp.get("id") != rid:
                continue                # a notification or a request from the server
            if "error" in resp:
                raise McpError(f"{method}: {resp['error'].get('message')}")
            return resp.get("result")
        raise McpError(f"{method}: the MCP server sent no answer")

    def initialize(self) -> dict[str, Any]:
        res = self._request("initialize", {"protocolVersion": PROTOCOL_VERSION,
                                           "capabilities": {},
                                           "clientInfo": {"name": "bau", "version": __version__}})
        self.version = (res or {}).get("protocolVersion") or PROTOCOL_VERSION
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return res

    def list_tools(self) -> list[dict[str, Any]]:
        tools, cursor = [], None
        while True:
            res = self._request("tools/list", {"cursor": cursor} if cursor else {})
            tools += res.get("tools", [])
            cursor = res.get("nextCursor")
            if not cursor:
                return tools

    def call(self, name: str, arguments: dict[str, Any],
             timeout: float | None = None) -> dict[str, Any]:
        res = self._request("tools/call", {"name": name, "arguments": arguments}, timeout)
        return _result(res)

    def close(self) -> None:
        if not self.session:
            return
        req = urllib.request.Request(self.url, method="DELETE",
                                     headers={"Mcp-Session-Id": self.session})
        try:
            with self._open(req, timeout=5):
                pass
        except OSError:                 # 405 (the server keeps sessions) or already gone
            pass
        self.session = None


def _result(res: dict[str, Any]) -> dict[str, Any]:
    text = "\n".join(c.get("text", "") for c in res.get("content", [])
                     if c.get("type") == "text")
    out = {"text": text, "is_error": bool(res.get("isError"))}
    if res.get("structuredContent") is not None:        # MCP 2025-06-18 structured results
        out["structured"] = res["structuredContent"]
    return out


def client_for(record: dict[str, Any]) -> McpClient | HttpMcpClient:
    """The record's own transport: ``command`` (stdio, BAU starts it) or ``url`` (Streamable
    HTTP, a server already running on this computer)."""
    if record.get("url") and record.get("command"):
        raise ValueError(f"MCP server {record.get('mcp_id')}: give command or url, not both")
    if record.get("url"):
        return HttpMcpClient(str(record["url"]))
    return McpClient(list(record["command"]), env=record.get("env"))


def _bound_call(client: McpClient | HttpMcpClient, tool: str, server: str = "", pinned: str = "",
                live: Callable[[], dict[str, Any] | None] | None = None):
    """Bind the tool name in a closure: arguments from the model can never redirect an
    approved capability to a different (unreviewed) tool. With ``live``, the server's registry
    record is read again before every call: revoked, removed or re-pinned since the agent
    started, and the call is refused."""
    def call(**kwargs: Any) -> dict[str, Any]:
        if live is not None:
            now = live()
            if now is None:
                raise PermissionError(f"MCP server {server} is no longer registered")
            if now.get("status") not in ("APPROVED", "ACTIVE"):
                raise PermissionError(f"MCP server {server} is {now.get('status')}")
            if now.get("schema_sha256") != pinned:
                raise PermissionError(f"MCP server {server}'s pinned tool list changed")
        return client.call(tool, kwargs)
    return call


def attach(gateway: Gateway, record: dict[str, Any],
           client: McpClient | HttpMcpClient | None = None,
           live: Callable[[], dict[str, Any] | None] | None = None
           ) -> tuple[McpClient | HttpMcpClient, dict[str, ToolSpec]]:
    """Start an approved, pinned MCP server and register its tools on the gateway. ``live``
    returns the server's current registry record; every call checks it again."""
    if record.get("status") not in ("APPROVED", "ACTIVE"):
        raise PermissionError(f"MCP server {record.get('mcp_id')} is {record.get('status')}")
    server = record["mcp_id"]
    if not record.get("schema_sha256"):
        raise PermissionError(f"MCP server {server} is approved but its tool list is not pinned: "
                              f"run `bau mcp check {server}`, then `bau mcp pin {server}`")
    client = client or client_for(record)
    client.initialize()
    tools = client.list_tools()
    pinned = record.get("schema_sha256")
    if pinned and fingerprint(tools) != pinned:
        client.close()
        raise PermissionError(f"MCP server {server}'s tools changed since the owner pinned "
                              f"them: run `bau mcp check {server}`, then `bau mcp pin "
                              f"{server}` if the change is wanted")
    read_only = set(record.get("read_only_tools", []))
    allowed = record.get("tools")            # explicit allow-list from the registry
    specs: dict[str, ToolSpec] = {}
    for t in tools:
        name = t["name"]
        if isinstance(allowed, list) and allowed and name not in allowed:
            continue                         # tool not reviewed: not exposed
        cap = f"run.mcp__{server}__{name}"

        fn = _bound_call(client, name, server, pinned, live)

        gateway.register(cap, Handler(fn, "READ_ONLY" if name in read_only
                                      else "APPROVAL_REQUIRED",
                                      needs_network=bool(record.get("network")),
                                      description=(t.get("description") or "")[:500]))
        specs[cap] = ToolSpec(cap, t.get("description") or name,
                              t.get("inputSchema") or {"type": "object"})
    return client, specs


def fingerprint(tools: list[dict[str, Any]]) -> str:
    """SHA-256 of a server's tool list: names, descriptions and input schemas. A changed
    description matters too: it is text a model reads."""
    rows = sorted([str(t.get("name", "")), str(t.get("description") or ""),
                   t.get("inputSchema") or {}] for t in tools)
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def health_path(home: Path) -> Path:
    return home / "mcp" / "health.json"


def health(home: Path) -> dict[str, Any]:
    try:
        return json.loads(health_path(home).read_text())
    except (OSError, ValueError):
        return {}


def check(record: dict[str, Any], home: Path, client: McpClient | HttpMcpClient | None = None,
          timeout: float = 30.0, audit: Any = None, actor: str = "human:owner"
          ) -> dict[str, Any]:
    """Health check of one approved server: start it, list its tools, stop it. A server that
    does not answer within ``timeout`` seconds is stopped and reported. Only approved servers
    run here; anything else is untested code and belongs in the sandbox."""
    server = record["mcp_id"]
    if record.get("status") not in ("APPROVED", "ACTIVE"):
        raise PermissionError(f"MCP server {server} is {record.get('status')}: only approved "
                              "servers are started (test others in the sandbox)")
    box: dict[str, Any] = {}

    def talk() -> None:
        try:
            c = client or client_for(record)
            box["client"] = c
            box["info"] = c.initialize()
            box["tools"] = c.list_tools()
        except Exception as e:                     # the result says what went wrong
            box["error"] = f"{type(e).__name__}: {e}"

    t = threading.Thread(target=talk, daemon=True)
    t.start()
    t.join(timeout)
    hung = t.is_alive()
    if box.get("client"):
        box["client"].close()
    t.join(5)
    if hung:                                       # stopping it made the worker fail too
        box["error"] = f"no answer within {timeout:g} s"
    tools = box.get("tools") if "error" not in box else None
    fp = fingerprint(tools) if tools is not None else None
    pinned = record.get("schema_sha256")
    res = {"at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
           "ok": tools is not None, "error": box.get("error"),
           "server": (box.get("info") or {}).get("serverInfo"),
           "tools": sorted(str(x.get("name")) for x in tools) if tools is not None else None,
           "schema_sha256": fp, "pinned": pinned,
           "changed": bool(pinned and fp and fp != pinned)}
    if tools is not None:                          # what pinning now would change
        was = set(record.get("schema_tools") or []) if pinned else set()
        res["added"] = sorted(set(res["tools"]) - was) if pinned else []
        res["removed"] = sorted(was - set(res["tools"]))
    if tools is not None and not pinned:
        res["next"] = f"bau mcp pin {server}  (you: keep this tool list as the approved one)"
    elif res["changed"]:
        res["next"] = (f"its tools changed: BAU will not start it until you run "
                       f"`bau mcp pin {server}` (or revoke it: `bau mcp revoke {server}`)")
    allh = health(home)
    allh[server] = res
    p = health_path(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(allh, indent=1, sort_keys=True))
    tmp.replace(p)
    if audit is not None:
        audit.append("mcp.checked", actor, {"mcp_id": server, "ok": res["ok"],
                                            "changed": res["changed"], "error": res["error"]})
    return res


def pin(record: dict[str, Any], home: Path, who: str) -> dict[str, Any]:
    """The owner keeps the tool list of the last good check as the approved one."""
    server = record["mcp_id"]
    h = health(home).get(server)
    if not h or not h.get("ok") or not h.get("schema_sha256"):
        raise ValueError(f"no good check of {server} yet: run `bau mcp check {server}` first")
    return dict(record, schema_sha256=h["schema_sha256"], schema_tools=h["tools"],
                schema_pinned_by=who, schema_pinned_at=h["at"])
