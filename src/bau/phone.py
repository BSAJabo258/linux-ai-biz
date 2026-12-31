"""The workstation on the owner's iPhone (the owner's ask 2026-12-14; docs/IPHONE.md).

Jarvis stays on 127.0.0.1. Tailscale's own ``tailscale serve`` (installed on the laptop,
read 2026-12-14 from ``tailscale serve --help``, version 1.106.4) proxies HTTPS from the
owner's private tailnet to it, so the phone reaches it from any network: home Wi-Fi, or a
tablet's hotspot that keeps its devices apart. Nothing is opened to the internet (that is
``tailscale funnel``, never used here). Jarvis answers the tailnet name only when the owner
put it in ``BAU_UI_ALLOWED_HOSTS``; the page and every API call still need Jarvis's key.

``bau jarvis phone`` prints the link and checks it for real: a request without the key must
reach Jarvis and be refused for the missing key (403), which proves the proxy and the name
both work and the key is still required.
"""

from __future__ import annotations

import json
import ssl
import subprocess
import urllib.error
import urllib.request

PORT = 8766


def tailnet_name(status_json: str) -> str | None:
    """This computer's MagicDNS name from ``tailscale status --json``, without the end dot."""
    try:
        name = (json.loads(status_json).get("Self") or {}).get("DNSName") or ""
    except (ValueError, AttributeError):
        return None
    name = name.rstrip(".").lower()
    return name or None


def serves_jarvis(serve_json: str, port: int = PORT) -> bool:
    """True when ``tailscale serve status --json`` sends some HTTPS name to Jarvis's port."""
    try:
        web = (json.loads(serve_json) or {}).get("Web") or {}
    except (ValueError, AttributeError):
        return False
    return any(f"127.0.0.1:{port}" in (h.get("Proxy") or "") or f"localhost:{port}" in
               (h.get("Proxy") or "")
               for site in web.values() for h in (site.get("Handlers") or {}).values())


def probe(name: str, opener=urllib.request.urlopen) -> str:
    """Ask https://NAME/world without the key. 'ok' only when Jarvis answers and refuses
    for the missing key; else what is in the way."""
    try:
        opener(urllib.request.Request(f"https://{name}/world"), timeout=8,
               context=ssl.create_default_context())
        return "open"                     # answered without the key: must never happen
    except urllib.error.HTTPError as e:
        if e.code == 403:
            return "ok"
        if e.code == 421:
            return "name"                 # Jarvis does not answer this name yet
        return f"http {e.code}"
    except (urllib.error.URLError, OSError) as e:
        return f"unreachable ({getattr(e, 'reason', e)})"


def steps(name: str | None, served: bool, result: str | None) -> list[str]:
    """What the owner still has to do, in order, as exact lines."""
    if name is None:
        return ["Tailscale is not signed in on this laptop: sudo tailscale up"]
    out = []
    if not served:
        out.append(f"sudo tailscale serve --bg {PORT}")
    if result in (None, "name"):
        out += ["sudo mkdir -p /etc/systemd/system/bau-jarvis.service.d",
                "printf '[Service]\\nEnvironment=BAU_UI_ALLOWED_HOSTS=%s\\n' "
                f"{name} | sudo tee /etc/systemd/system/bau-jarvis.service.d/phone.conf",
                "sudo systemctl daemon-reload && sudo systemctl restart bau-jarvis"]
    return out


def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def report(key: str) -> dict:
    name = tailnet_name(_run(["tailscale", "status", "--json"]))
    served = bool(name) and serves_jarvis(_run(["tailscale", "serve", "status", "--json"]))
    result = probe(name) if served else None
    return {"name": name, "served": served, "check": result,
            "link": f"https://{name}/world?k={key}" if name else None,
            "tech": f"https://{name}/tech?k={key}" if name else None,
            "todo": steps(name, served, result)}
