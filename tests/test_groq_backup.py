"""GPT-OSS 120B on Groq as a free backup brain (the owner's ask 2026-12-20): the record, the
call, and the chain behind Z.ai that Jarvis and the workstation's agents share."""

import json

import yaml

from bau.assistant import build_assistant
from bau.models.providers import FallbackProvider, OpenAICompatProvider, build
from bau.registry import validate
from bau.runtime import seed_registry, shipped_data


def defaults():
    return yaml.safe_load((shipped_data() / "registry_defaults.yaml").read_text())


def approve(home, *mids):
    seed_registry(home)
    path = home / "registry" / "capabilities.yaml"
    data = yaml.safe_load(path.read_text())
    for mid in mids:
        data["model"][mid]["status"] = "APPROVED"
    path.write_text(yaml.safe_dump(data))


def test_record_is_a_free_business_cloud_model_that_waits_for_the_owner():
    d = defaults()
    m, p = d["model"]["gpt-oss-120b-groq"], d["provider"]["groq"]
    assert validate("model", m) == [] and validate("provider", p) == []
    assert m["status"] == "REGISTERED" and p["status"] == "REGISTERED"   # the owner approves
    assert m["commercial_use"] is True and m["tools"] is True and m["cost_out_per_mtok"] == 0
    assert m["endpoint"] == "https://api.groq.com/openai/v1" and m["api_key_env"] == "GROQ_API_KEY"
    assert validate("model", {**m, "status": "APPROVED"}) == []           # routable once approved
    assert p["training_on_customer_data"].startswith("no")
    assert "key" not in json.dumps(m).replace("api_key_env", "").replace("GROQ_API_KEY", "")


def test_it_calls_groqs_endpoint_with_the_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gq-test")
    prov = build(defaults()["model"]["gpt-oss-120b-groq"])
    sent = []

    class R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"model": "openai/gpt-oss-120b",
                               "choices": [{"message": {"content": "Hi."}}]}).encode()

    prov._open = lambda req, timeout=0: sent.append(req) or R()
    assert isinstance(prov, OpenAICompatProvider) and prov.complete("s", []).text == "Hi."
    assert sent[0].full_url == "https://api.groq.com/openai/v1/chat/completions"
    assert sent[0].get_header("Authorization") == "Bearer gq-test"
    # Groq's firewall answers 403 to urllib's own "Python-urllib/3.x" (2026-12-20)
    assert sent[0].get_header("User-agent").startswith("bau/")
    assert json.loads(sent[0].data)["model"] == "openai/gpt-oss-120b"


def test_groq_backs_up_zai_once_approved_and_keyed(tmp_path, monkeypatch):
    monkeypatch.setenv("BAU_HOME", str(tmp_path))
    monkeypatch.setenv("ZAI_API_KEY", "z")
    monkeypatch.setenv("GROQ_API_KEY", "g")
    approve(tmp_path, "glm-4.7-flash-zai")
    assert isinstance(build_assistant(tmp_path).provider, OpenAICompatProvider)  # not yet
    approve(tmp_path, "glm-4.7-flash-zai", "gpt-oss-120b-groq")
    a = build_assistant(tmp_path)
    assert isinstance(a.provider, FallbackProvider)
    assert a.model["id"] == "glm-4.7-flash-zai" and a.model["fallbacks"] == ["gpt-oss-120b-groq"]
    assert [p.model for p in a.provider.providers] == ["glm-4.7-flash", "openai/gpt-oss-120b"]
    monkeypatch.delenv("GROQ_API_KEY")                   # no key: no backup, nothing faked
    assert isinstance(build_assistant(tmp_path).provider, OpenAICompatProvider)
