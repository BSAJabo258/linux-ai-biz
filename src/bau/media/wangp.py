"""WanGP (Wan2GP) videos and pictures through WanGP's own MCP server (the owner's ask
2026-12-30: "the BAU adapter still needed to be implemented"). The safe-for-work lane only:
nothing here is used by the explicit lane, and a prompt that refers to minors is refused
before anything is sent.

BAU never starts WanGP and never imports its code: the owner runs it on the desktop's graphics
card, and BAU reaches it as an approved, pinned MCP server at a 127.0.0.1 address (mcp.py,
``HttpMcpClient``). A WanGP on another machine comes through an SSH tunnel, as ComfyUI does.

Facts read 2026-12-30 in WanGP's docs/API.md (github.com/deepbeepmeep/WanGP, main branch):
  MCP is off by default. ``python wgp.py --mcp-webui`` (or Configuration > Agents > Enable MCP
    with Web UI) serves it over Streamable HTTP; ``--mcp-port 7866`` picks the port; the
    address printed at startup is http://127.0.0.1:8000/mcp by default. "Keep the MCP address
    on localhost or a trusted network, or enable MCP OAuth."
  API v2.1 is the default (``--mcp-api-version 1`` or ``2`` for an older contract):
    wangp_generate(settings={...}, wait=false, request_id=...) returns a ``job_id`` at once
    (always available with --mcp-webui; a standalone --mcp server needs --mcp-async);
    settings is one flat object with ``model_type`` and a non-empty ``prompt`` (the web UI's
    Export Settings button gives one); reusing a request_id with the same settings returns the
    original job (``reused=true``), so a lost answer is never a second job.
    wangp_session(action="get_job", arguments={"job_id", "wait_s"}) waits up to wait_s
    (at most 600) seconds; a finished snapshot has ``status`` done, error or interrupted and
    names its outputs in the result's ``gallery_items`` (media ids; ``role`` "final" or
    "intermediate").
    wangp_session(action="create_file_download", arguments={"source": media_id}) returns a
    ``download_url``; a relative one is resolved against the MCP server's origin; it lasts
    24 hours.
  API v1: wangp_generate(source, wait=False, timeout_s=None, event_limit=20), "Terminal
    results include matching compact gallery_items records"; wangp_get_job(job_id) "Polls
    progress/events/result"; wangp_create_gallery_download(media_id) "Creates a short-lived
    HTTP GET URL". The docs do not name v1's result fields beyond these, so a v1 answer is
    read the same way as v2.1's: confirm on the first real run (docs/WANGP.md).
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .. import mcp
from ..virtual_creator import MINOR_REFERENCE

VERBS = ("generate_video", "generate_image")
DONE = {"done", "completed", "complete", "finished", "success"}
FAILED = {"error", "failed", "interrupted", "cancelled", "canceled", "unknown_after_restart"}
WAIT_S = 120                   # one get_job wait (v2.1 allows up to 600)
MAX_WAIT = 3 * 3600.0          # a long video on a small card can take hours


class WanGPError(RuntimeError):
    pass


def _data(res: dict[str, Any], what: str) -> dict[str, Any]:
    """A tool answer as a dict: its structured content, else its text as JSON."""
    if res.get("is_error"):
        raise WanGPError(f"WanGP refused {what}: {res.get('text', '')[:300]}")
    if isinstance(res.get("structured"), dict):
        return res["structured"]
    try:
        doc = json.loads(res.get("text") or "{}")
    except ValueError as e:
        raise WanGPError(f"WanGP's answer to {what} is not JSON: "
                         f"{(res.get('text') or '')[:200]}") from e
    return doc if isinstance(doc, dict) else {"result": doc}


def _status(snap: dict[str, Any]) -> str:
    inner = snap.get("result") if isinstance(snap.get("result"), dict) else {}
    return str(snap.get("status") or snap.get("state") or inner.get("status") or "").lower()


def outputs(snap: dict[str, Any]) -> list[str]:
    """The media ids a finished job made, final outputs first."""
    inner = snap.get("result") if isinstance(snap.get("result"), dict) else {}
    items = inner.get("gallery_items") or snap.get("gallery_items") or []
    items = [i for i in items if isinstance(i, dict) and i.get("media_id")]
    items.sort(key=lambda i: 0 if i.get("role") in (None, "final") else 1)
    return [str(i["media_id"]) for i in items]


class WanGPAdapter:
    """A media gateway adapter (media/gateway.py): ``run`` makes one picture or video and writes
    it to ``out``. Only an APPROVED or ACTIVE registry record whose tool list the owner pinned
    is used, and the server's tools must still match that pin."""

    name = "wangp"
    generative = True

    def __init__(self, record: dict[str, Any], client: Any = None, fetch: Any = None,
                 sleep: Callable[[float], None] = time.sleep, max_wait: float = MAX_WAIT):
        if record.get("status") not in ("APPROVED", "ACTIVE"):
            raise PermissionError(f"WanGP's record is {record.get('status')}: approve it first "
                                  "(docs/WANGP.md)")
        if not record.get("schema_sha256"):
            raise PermissionError("WanGP is approved but its tool list is not pinned: run "
                                  f"`bau mcp check {record.get('mcp_id')}`, then "
                                  f"`bau mcp pin {record.get('mcp_id')}`")
        if not record.get("url"):
            raise PermissionError("WanGP's record needs its MCP address in url")
        self.record = record
        self.origin = mcp.loopback_http(str(record["url"]))
        self.client = client or mcp.client_for(record)
        self._fetch = fetch or urllib.request.build_opener(urllib.request.ProxyHandler({})).open
        self.sleep = sleep
        self.max_wait = max_wait
        self.api: str | None = None

    def connect(self) -> str:
        self.client.initialize()
        tools = self.client.list_tools()
        if mcp.fingerprint(tools) != self.record["schema_sha256"]:
            raise PermissionError("WanGP's tools changed since the owner pinned them: run "
                                  f"`bau mcp check {self.record['mcp_id']}`, then "
                                  f"`bau mcp pin {self.record['mcp_id']}` if it is wanted")
        names = {t.get("name") for t in tools}
        if "wangp_generate" not in names:
            raise WanGPError("this server has no wangp_generate tool: is it WanGP?")
        self.api = ("v1" if "wangp_get_job" in names else
                    "v2" if "wangp_session" in names else None)
        if self.api is None:
            raise WanGPError("WanGP has neither wangp_get_job (API v1) nor wangp_session "
                             "(API v2/v2.1): cannot follow a job")
        return self.api

    def submit(self, settings: dict[str, Any], request_id: str) -> str:
        if self.api == "v1":
            args: dict[str, Any] = {"source": settings, "wait": False}
        else:
            args = {"settings": settings, "wait": False, "request_id": request_id}
        d = _data(self.client.call("wangp_generate", args), "the job")
        job = d.get("job_id") or (d.get("result") or {}).get("job_id")
        if not job:
            raise WanGPError(f"WanGP accepted nothing: no job_id in {json.dumps(d)[:200]}")
        return str(job)

    def wait(self, job: str) -> dict[str, Any]:
        """Follow the job to its end. Running out of time leaves it running in WanGP."""
        deadline = time.monotonic() + self.max_wait
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise WanGPError(f"job {job} is still running after {self.max_wait:.0f} s; it "
                                 "keeps going in WanGP (nothing was cancelled)")
            if self.api == "v1":
                snap = _data(self.client.call("wangp_get_job", {"job_id": job}), "the job")
            else:
                w = int(min(WAIT_S, max(1, left)))
                snap = _data(self.client.call(
                    "wangp_session", {"action": "get_job",
                                      "arguments": {"job_id": job, "wait_s": w}},
                    timeout=w + 30), "the job")
            st = _status(snap)
            if st in DONE or (not st and outputs(snap)):
                return snap
            if st in FAILED:
                why = snap.get("error") or (snap.get("result") or {}).get("error") or st
                raise WanGPError(f"WanGP job {job} ended: {str(why)[:300]}")
            if self.api == "v1":
                self.sleep(5)

    def download(self, media_id: str, out: Path) -> Path:
        if self.api == "v1":
            d = _data(self.client.call("wangp_create_gallery_download", {"media_id": media_id}),
                      "the download")
        else:
            d = _data(self.client.call("wangp_session", {
                "action": "create_file_download", "arguments": {"source": media_id}}),
                "the download")
        link = d.get("download_url") or d.get("url") or (d.get("result") or {}).get("download_url")
        if not link:
            raise WanGPError(f"no download link for {media_id}")
        url = urllib.parse.urljoin(str(self.record["url"]), str(link))
        u = urllib.parse.urlsplit(url)
        if (u.scheme, u.hostname, u.port) != (self.origin.scheme, self.origin.hostname,
                                               self.origin.port):
            raise WanGPError(f"WanGP's download link points somewhere else ({u.hostname}): "
                             "refused")
        with self._fetch(urllib.request.Request(url), timeout=600) as r:
            data = r.read()
        if not data:
            raise WanGPError(f"WanGP's download of {media_id} was empty")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        return out

    def run(self, verb: str, out: Path, label: str = "", **kw: Any) -> Path:
        if verb not in VERBS:
            raise WanGPError(f"the WanGP adapter makes {', '.join(VERBS)}, not {verb}")
        settings = kw.get("settings")
        if not isinstance(settings, dict) or not settings.get("model_type") \
                or not str(settings.get("prompt") or "").strip():
            raise WanGPError("settings must have model_type and a prompt (WanGP's Export "
                             "Settings button gives the rest)")
        if MINOR_REFERENCE.search(json.dumps(settings)):
            raise WanGPError("refused: the settings refer to a minor")
        if self.api is None:
            self.connect()
        job = self.submit(settings, str(kw.get("request_id") or out.stem))
        snap = self.wait(job)
        ids = outputs(snap)
        if not ids:
            raise WanGPError(f"WanGP job {job} finished without naming an output")
        return self.download(ids[0], out)

    def close(self) -> None:
        self.client.close()
