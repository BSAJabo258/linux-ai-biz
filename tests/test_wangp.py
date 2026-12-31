"""WanGP through its MCP server over Streamable HTTP (mcp.HttpMcpClient, media/wangp.py),
against a fake server on 127.0.0.1 that answers the way WanGP's docs/API.md says (2026-12-30)."""

from __future__ import annotations

import http.server
import json
import threading
from pathlib import Path

import pytest

from bau import mcp
from bau.media import wangp
from bau.media.gateway import MediaGateway

VIDEO = b"\x00\x00\x00\x18ftypmp42fake-video-bytes"


def _tools(api: str) -> list[dict]:
    gen = {"name": "wangp_generate", "description": "queue a generation",
           "inputSchema": {"type": "object"}}
    if api == "v1":
        return [gen, {"name": "wangp_get_job", "description": "poll",
                      "inputSchema": {"type": "object"}},
                {"name": "wangp_create_gallery_download", "description": "download link",
                 "inputSchema": {"type": "object"}}]
    return [gen, {"name": "wangp_session", "description": "jobs and files",
                  "inputSchema": {"type": "object"}}]


class Fake:
    """State shared with the handler: what was asked, what to answer."""

    def __init__(self, api: str = "v2", sse: bool = False, status: str = "done",
                 link: str = "/files/abc/clip.mp4"):
        self.api, self.sse, self.status, self.link = api, sse, status, link
        self.calls: list[tuple[str, dict]] = []
        self.polls = 0
        self.sessions_seen: list[str | None] = []
        self.versions_seen: list[str | None] = []
        self.deleted = False


def _serve(fake: Fake):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):           # keep test output quiet
            pass

        def _send(self, code: int, doc=None, headers=None):
            body = b""
            ctype = "application/json"
            if doc is not None:
                if fake.sse:
                    ctype = "text/event-stream"
                    body = (b"event: message\ndata: " + json.dumps(
                        {"jsonrpc": "2.0", "method": "notifications/progress"}).encode()
                        + b"\n\nevent: message\ndata: " + json.dumps(doc).encode() + b"\n\n")
                else:
                    body = json.dumps(doc).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/files/abc/clip.mp4":
                self.send_response(200)
                self.send_header("Content-Length", str(len(VIDEO)))
                self.end_headers()
                self.wfile.write(VIDEO)
            else:
                self._send(404)

        def do_DELETE(self):
            fake.deleted = True
            self._send(200)

        def do_POST(self):
            msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert "text/event-stream" in self.headers["Accept"]
            fake.sessions_seen.append(self.headers.get("Mcp-Session-Id"))
            fake.versions_seen.append(self.headers.get("MCP-Protocol-Version"))
            m, rid = msg.get("method"), msg.get("id")
            if rid is None:                  # a notification
                self._send(202)
                return
            if m == "initialize":
                self._send(200, {"jsonrpc": "2.0", "id": rid, "result": {
                    "protocolVersion": "2025-06-18", "serverInfo": {"name": "WanGP"},
                    "capabilities": {"tools": {}}}}, {"Mcp-Session-Id": "s-123"})
                return
            if m == "tools/list":
                self._send(200, {"jsonrpc": "2.0", "id": rid,
                                 "result": {"tools": _tools(fake.api)}})
                return
            name, args = msg["params"]["name"], msg["params"]["arguments"]
            fake.calls.append((name, args))
            if name == "wangp_generate":
                out = {"job_id": "job-7", "status": "queued"}
            elif name in ("wangp_get_job",) or (name == "wangp_session"
                                                 and args["action"] == "get_job"):
                fake.polls += 1
                out = ({"job_id": "job-7", "status": "running", "progress": {"phase": "denoise"}}
                       if fake.polls < 2 else
                       {"job_id": "job-7", "status": fake.status, "error": "out of memory",
                        "result": {"gallery_items": [
                            {"media_id": "m-int", "role": "intermediate"},
                            {"media_id": "m-final", "role": "final"}]}})
            else:                            # a download link
                media = (args.get("arguments") or {}).get("source") or args.get("media_id")
                assert media == "m-final"
                out = {"download_url": fake.link}
            self._send(200, {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": json.dumps(out)}]}})

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture
def server():
    started = []

    def start(**kw):
        fake = Fake(**kw)
        srv = _serve(fake)
        started.append(srv)
        return fake, f"http://127.0.0.1:{srv.server_address[1]}/mcp"
    yield start
    for s in started:
        s.shutdown()


def _record(url: str, tmp_path: Path) -> dict:
    rec = {"mcp_id": "wangp", "status": "APPROVED", "url": url}
    mcp.check(rec, tmp_path)
    return mcp.pin(rec, tmp_path, "human:owner")


SETTINGS = {"model_type": "t2v_2_2", "prompt": "a lighthouse at dusk, slow pan"}


@pytest.mark.parametrize("sse", [False, True])
def test_v21_job_end_to_end(server, tmp_path, sse):
    fake, url = server(sse=sse)
    rec = _record(url, tmp_path)
    fake.sessions_seen, fake.versions_seen = [], []      # the pin check was its own session
    a = wangp.WanGPAdapter(rec)
    out = tmp_path / "media" / "lighthouse.mp4"
    prov = MediaGateway({"wangp": a}, c2pa_tool="").produce(
        "generate_video", "wangp", out, job_id="j1", model_id="t2v_2_2", settings=SETTINGS)
    assert out.read_bytes() == VIDEO
    assert prov.ai_generated and prov.provider == "wangp"
    side = json.loads((out.parent / "lighthouse.mp4.provenance.json").read_text())
    assert side["model_id"] == "t2v_2_2" and side["artifact_sha256"]
    gen = fake.calls[0]
    assert gen == ("wangp_generate", {"settings": SETTINGS, "wait": False,
                                      "request_id": "lighthouse"})
    assert fake.calls[1][1] == {"action": "get_job",
                                "arguments": {"job_id": "job-7", "wait_s": 120}}
    assert fake.calls[-1] == ("wangp_session", {"action": "create_file_download",
                                                "arguments": {"source": "m-final"}})
    # the session id and the agreed version went on every request after initialize
    assert fake.sessions_seen[0] is None and set(fake.sessions_seen[1:]) == {"s-123"}
    assert set(fake.versions_seen[1:]) == {"2025-06-18"}
    a.close()
    assert fake.deleted


def test_v1_job_end_to_end(server, tmp_path):
    fake, url = server(api="v1")
    a = wangp.WanGPAdapter(_record(url, tmp_path), sleep=lambda s: None)
    out = a.run("generate_video", tmp_path / "v1.mp4", settings=SETTINGS)
    assert out.read_bytes() == VIDEO
    names = [c[0] for c in fake.calls]
    assert names == ["wangp_generate", "wangp_get_job", "wangp_get_job",
                     "wangp_create_gallery_download"]
    assert fake.calls[0][1] == {"source": SETTINGS, "wait": False}


def test_failed_job_is_said(server, tmp_path):
    fake, url = server(status="error")
    a = wangp.WanGPAdapter(_record(url, tmp_path))
    with pytest.raises(wangp.WanGPError, match="out of memory"):
        a.run("generate_video", tmp_path / "x.mp4", settings=SETTINGS)
    assert not (tmp_path / "x.mp4").exists()


def test_download_link_elsewhere_refused(server, tmp_path):
    fake, url = server(link="http://203.0.113.9/steal.mp4")
    a = wangp.WanGPAdapter(_record(url, tmp_path))
    with pytest.raises(wangp.WanGPError, match="somewhere else"):
        a.run("generate_video", tmp_path / "x.mp4", settings=SETTINGS)


def test_unapproved_unpinned_and_changed_tools_refused(server, tmp_path):
    fake, url = server()
    with pytest.raises(PermissionError, match="REGISTERED"):
        wangp.WanGPAdapter({"mcp_id": "wangp", "status": "REGISTERED", "url": url})
    with pytest.raises(PermissionError, match="not pinned"):
        wangp.WanGPAdapter({"mcp_id": "wangp", "status": "APPROVED", "url": url})
    rec = dict(_record(url, tmp_path), schema_sha256="0" * 64)
    with pytest.raises(PermissionError, match="changed"):
        wangp.WanGPAdapter(rec).run("generate_video", tmp_path / "x.mp4", settings=SETTINGS)
    assert fake.calls == []                  # nothing was sent to a server not as pinned


def test_settings_checked_before_sending(server, tmp_path):
    fake, url = server()
    a = wangp.WanGPAdapter(_record(url, tmp_path))
    with pytest.raises(wangp.WanGPError, match="model_type"):
        a.run("generate_video", tmp_path / "x.mp4", settings={"prompt": "x"})
    with pytest.raises(wangp.WanGPError, match="minor"):
        a.run("generate_video", tmp_path / "x.mp4",
              settings={"model_type": "t2v", "prompt": "a 15-year-old girl dancing"})
    with pytest.raises(wangp.WanGPError, match="not lip_sync"):
        a.run("lip_sync", tmp_path / "x.mp4", settings=SETTINGS)
    assert fake.calls == []


@pytest.mark.parametrize("url", ["http://192.168.1.20:7866/mcp", "https://example.com/mcp",
                                 "http://127.0.0.1/mcp", "http://user:pw@127.0.0.1:7866/mcp"])
def test_only_this_computer(url):
    with pytest.raises(PermissionError, match="this computer"):
        mcp.HttpMcpClient(url)


def test_http_record_tools_become_gated_capabilities(server, tmp_path):
    from bau import network
    from bau.audit import AuditLog
    from bau.economics import Budgets, Ledger
    from bau.gateway import Gateway
    from bau.security.permissions import CapabilityTable
    fake, url = server()
    rec = _record(url, tmp_path)
    assert mcp.health(tmp_path)["wangp"]["tools"] == ["wangp_generate", "wangp_session"]
    g = Gateway(table=CapabilityTable(), audit=AuditLog(tmp_path / "a.jsonl", key=b""),
                ledger=Ledger(tmp_path), budgets=Budgets(), trust=lambda: network.Trust.TRUSTED)
    client, specs = mcp.attach(g, rec)
    assert set(specs) == {"run.mcp__wangp__wangp_generate", "run.mcp__wangp__wangp_session"}
    client.close()


def test_command_or_url_not_both():
    with pytest.raises(ValueError, match="not both"):
        mcp.client_for({"mcp_id": "x", "url": "http://127.0.0.1:1/mcp", "command": ["x"]})
