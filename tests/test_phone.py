"""The iPhone link (docs/IPHONE.md): the tailnet name, the serve check, and the real probe
that must find Jarvis refusing a request without the key."""
import io
import json
import urllib.error

from bau import phone


def test_the_tailnet_name_comes_from_tailscale_without_the_end_dot():
    assert phone.tailnet_name(json.dumps({"Self": {"DNSName": "BAU.tail1.ts.net."}})) \
        == "bau.tail1.ts.net"
    assert phone.tailnet_name("") is None
    assert phone.tailnet_name(json.dumps({"Self": {"DNSName": ""}})) is None


def test_serve_counts_only_a_proxy_to_jarvis():
    def conf(proxy):
        return json.dumps({"Web": {"bau.tail1.ts.net:443": {"Handlers": {"/": {"Proxy": proxy}}}}})
    assert phone.serves_jarvis(conf("http://127.0.0.1:8766"))
    assert not phone.serves_jarvis(conf("http://127.0.0.1:8765"))
    assert not phone.serves_jarvis("{}") and not phone.serves_jarvis("")


def _refuse(code):
    def opener(req, timeout=0, context=None):
        raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO())
    return opener


def test_the_probe_is_ok_only_when_jarvis_refuses_for_the_missing_key():
    assert phone.probe("n", _refuse(403)) == "ok"
    assert phone.probe("n", _refuse(421)) == "name"
    assert phone.probe("n", lambda req, timeout=0, context=None: io.BytesIO(b"page")) == "open"

    def down(req, timeout=0, context=None):
        raise urllib.error.URLError("no route")
    assert phone.probe("n", down).startswith("unreachable")


def test_the_steps_name_only_what_is_missing():
    assert phone.steps(None, False, None) == ["Tailscale is not signed in on this laptop: "
                                              "sudo tailscale up"]
    todo = phone.steps("bau.tail1.ts.net", False, None)
    assert todo[0] == "sudo tailscale serve --bg 8766"
    assert any("BAU_UI_ALLOWED_HOSTS=%s" in t and "bau.tail1.ts.net" in t for t in todo)
    assert not any("funnel" in t for t in todo)                    # never the open internet
    assert phone.steps("bau.tail1.ts.net", True, "ok") == []
    assert phone.steps("bau.tail1.ts.net", True, "name")[0].startswith("sudo mkdir")
