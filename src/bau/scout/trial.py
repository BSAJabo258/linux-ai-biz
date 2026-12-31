"""Run a scouted project's own tests, for real (`bau scout test OWNER/NAME`).

Until 2026-12-31 Scout could only write a test plan: nothing ever ran one or recorded a
result, so no project could get past "inspected", and the ones worth using were skipped.

The owner's step: this runs somebody else's code, so it needs the owner's signed approval
(the ssh key, like every other signed approval) of exactly that project at that commit; no
signature, no run. How the code is kept away:

1. The parts the project asks for are read from its files as text. Only built wheels are
   downloaded (``pip download --only-binary=:all:``, pip's own documentation), so no
   project's set-up code runs on this computer.
2. Everything else runs in the sandbox (sandbox.py): rootless Podman, no network, read-only
   system, no capabilities, memory and process limits, the project mounted read-only.
3. The result is recorded with the commit, the counts and the log. A pass goes on to the
   autopilot's vote and then the owner's Upgrade Center card. Nothing is installed in BAU.

"passed" needs exit code 0 and at least one passed test. Tests that fail because the sandbox
has no internet prove nothing about the project, so they count as "incomplete", not failed.
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .. import sandbox
from ..home import atomic_write_json

PYTHON = "3.13"                          # the sandbox image's Python (sandbox.SandboxProfile)
MAX_REQS = 200
CAPABILITY = "test.untrusted_code"      # what the owner's approval is signed for
TEST_GROUPS = ("test", "tests", "testing", "dev")
# A name, optional extras, versions and a marker. Never a link, a path, "-e" or an option:
# those would make pip fetch or build something else.
REQ = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*(\[[A-Za-z0-9._,\s-]+\])?"
                 r"\s*(\(?\s*[<>=!~][^@/\\]*)?(;[^@/\\]*)?$")
OFFLINE = re.compile(r"Name or service not known|name resolution|Network is unreachable|"
                     r"getaddrinfo failed|No address associated|ConnectionError|URLError")
SCRIPT = """set -e
cp -r /src /work/src
python3 -m venv /work/venv
. /work/venv/bin/activate
export HOME=/work TMPDIR=/work/tmp SETUPTOOLS_SCM_PRETEND_VERSION=0.0.0
mkdir -p /work/tmp
pip install -q --no-index --find-links /work/wheels -r /work/requirements.txt
pip install -q --no-index --find-links /work/wheels --no-deps /work/src || \
  export PYTHONPATH=/work/src:/work/src/src
echo BAU-TESTS-START
cd /work/src
exec python3 -m pytest -q -p no:cacheprovider
"""


def _reqs(items: Any, out: list[str], skipped: list[str]) -> None:
    for raw in items if isinstance(items, list) else []:
        r = str(raw).split(" #")[0].strip() if isinstance(raw, str) else ""
        if not r or r.startswith("#"):
            continue
        (out if REQ.match(r) and len(r) < 200 else skipped).append(r)


def requirements(repo: Path) -> dict[str, list[str]]:
    """What the project says it needs, read as text; nothing of it is run."""
    out: list[str] = []
    skipped: list[str] = []
    try:
        py = tomllib.loads((repo / "pyproject.toml").read_text())
    except (OSError, ValueError):
        py = {}
    proj = py.get("project") if isinstance(py.get("project"), dict) else {}
    _reqs((py.get("build-system") or {}).get("requires"), out, skipped)
    _reqs(proj.get("dependencies"), out, skipped)
    for table in (proj.get("optional-dependencies") or {}, py.get("dependency-groups") or {}):
        for g in TEST_GROUPS:
            _reqs(table.get(g), out, skipped)
    names = ["requirements-test.txt", "requirements-tests.txt", "requirements-dev.txt",
             "test-requirements.txt", "dev-requirements.txt"]
    if not proj.get("dependencies"):
        names.append("requirements.txt")
    for n in names:
        p = repo / n
        if p.is_file() and not p.is_symlink():
            _reqs(p.read_text(errors="replace").splitlines(), out, skipped)
    out = list(dict.fromkeys([*out, "setuptools", "wheel", "pytest"]))
    return {"needs": out[:MAX_REQS], "skipped": skipped[:20]}


def why_not(c: dict[str, Any] | None, repo: Path) -> str | None:
    """Why this candidate can't be tested yet, or None. One rule for the plan and the run."""
    if c is None or not (c.get("inspected") or {}).get("commit"):
        return "inspect it first: bau scout inspect OWNER/NAME"
    state = c["security"]["status"]
    if state != "ELIGIBLE_FOR_SANDBOX":
        return f"Sentinel: {state}"
    if c["license"]["status"] != "COMMERCIAL_OK":
        return f"licence: {c['license']['status']}"
    if not repo.is_dir():
        return "the quarantine copy is missing; inspect again"
    if not any((repo / f).exists() for f in ("pyproject.toml", "setup.py", "setup.cfg",
                                             "requirements.txt")):
        return "only Python projects can be tested here so far"
    if not any((repo / d).is_dir() for d in ("tests", "test")) and not any(
            repo.glob("test_*.py")):
        return "it has no tests of its own to run"
    return None


def quarantine(home: Path, repo: str) -> Path:
    return home / "scout" / "quarantine" / repo.replace("/", "__")


def _plan_file(home: Path, repo: str) -> Path:
    return home / "scout" / "test_plans" / (repo.replace("/", "__") + ".json")


def waiting(home: Path) -> list[dict[str, Any]]:
    """Planned tests the owner has not run yet, oldest first."""
    out = []
    for p in (home / "scout" / "test_plans").glob("*.json"):
        try:
            plan = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        if plan.get("runnable") and not plan.get("result"):
            out.append(plan)
    return sorted(out, key=lambda x: str(x.get("created", "")))


def fetch(reqs: list[str], dest: Path, call: Callable[..., Any] = subprocess.run) -> None:
    """Built wheels only, for the sandbox's Python. Raises ValueError saying what is missing."""
    dest.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items()
           if k in ("PATH", "HOME", "HTTPS_PROXY", "https_proxy", "SSL_CERT_FILE", "PIP_CERT",
                    "LANG")}
    arch = platform.machine()
    argv = [sys.executable, "-m", "pip", "download", "-q", "--disable-pip-version-check",
            "--only-binary=:all:", "--python-version", PYTHON, "--implementation", "cp",
            "--dest", str(dest)]
    for tag in ("manylinux_2_34", "manylinux_2_28", "manylinux_2_17", "manylinux2014"):
        argv += ["--platform", f"{tag}_{arch}"]
    r = call([*argv, "--", *reqs], capture_output=True, text=True, timeout=900, check=False,
             env=env, cwd=str(dest))
    if r.returncode != 0:
        lines = [x for x in (r.stderr or "").splitlines() if x.startswith("ERROR")]
        raise ValueError("its parts could not be fetched as ready-made packages: "
                         + (lines[-1] if lines else "pip failed")[:300])


def read_result(r: dict[str, Any]) -> dict[str, Any]:
    """pytest's own summary line to a status; the exit code always has the last word."""
    text = str(r.get("stdout", "")) + "\n" + str(r.get("stderr", ""))
    last = next((x for x in reversed(str(r.get("stdout", "")).splitlines())
                 if re.search(r"\d+ (passed|failed|error)", x)), "")

    def count(word: str) -> int:
        m = re.search(rf"(\d+) {word}", last)
        return int(m.group(1)) if m else 0
    ok, bad = count("passed"), count("failed") + count("error")
    if r["returncode"] == 0 and ok:
        status, why = "passed", f"{ok} of its own tests passed"
    elif r["returncode"] == 1 and bad and not OFFLINE.search(text):
        status, why = "failed", f"{bad} of its own tests failed, {ok} passed"
    elif bad and OFFLINE.search(text):
        status, why = "incomplete", (f"{ok} passed, {bad} did not, and some of its tests need "
                                     "the internet, which the sandbox does not have")
    else:
        tail = [x for x in text.strip().splitlines() if x.strip()]
        status, why = "incomplete", "its tests could not run: " + (tail[-1] if tail else
                                                                   "no output")[:200]
    return {"status": status, "passed": ok, "failed": bad, "why": why}


def request_id(c: dict[str, Any]) -> str:
    """What the owner signs: this project at this commit and nothing else."""
    return f"{c['full_name']}@{c['inspected']['commit']}"


def run(sc: Any, repo: str, approval: Any, authority: Any,
        get: Callable[..., None] = fetch,
        box: Callable[..., dict[str, Any]] = sandbox.run) -> dict[str, Any]:
    """Test one inspected candidate and record the result, on the owner's signature."""
    from .. import autopilot as A
    from ..governor import hold_reason
    from .evaluate import evaluate
    held = hold_reason(sc.home)
    if held:
        raise PermissionError(f"BAU is on HOLD ({held})")
    store = sc.candidates()
    c = store.get(repo.lower())
    src = quarantine(sc.home, c["full_name"] if c else repo)
    problem = why_not(c, src)
    if problem:
        raise ValueError(f"{repo}: {problem}")
    assert c is not None
    if (approval is None or approval.request_id != request_id(c)
            or not authority.verify(approval, CAPABILITY)):
        raise PermissionError(f"running {c['full_name']} needs the owner's signed approval "
                              "of this version")
    by, commit = approval.approver, c["inspected"]["commit"]
    work = sc.dir / "trials" / src.name
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    need = requirements(src)
    (work / "requirements.txt").write_text("\n".join(need["needs"]) + "\n")
    try:
        get(need["needs"], work / "wheels")
        r = box(src, ["bash", "-c", SCRIPT], "QUARANTINED", approved=True, workspace=work)
        out = read_result(r)
        log = r["stdout"] + "\n--- errors ---\n" + r["stderr"]
    except (ValueError, OSError, subprocess.TimeoutExpired) as e:
        out = {"status": "incomplete", "passed": 0, "failed": 0,
               "why": f"{type(e).__name__}: {e}"[:300]}
        log = out["why"]
    logfile = sc.dir / "trials" / (src.name + ".log")
    logfile.write_text(log)
    shutil.rmtree(work, ignore_errors=True)          # wheels and copies: not kept
    out |= {"commit": commit, "at": A._now(), "by": by, "log": str(logfile),
            "left_out": need["skipped"]}
    c["validation"] = out
    evaluate(c, c.get("keywords", []), sc.cfg)
    store[c["id"]] = c
    sc._save(store)
    sc._record("scout.tested", {"repo": c["full_name"], "commit": commit,
                                "status": out["status"], "passed": out["passed"],
                                "failed": out["failed"]})
    plan = _plan_file(sc.home, c["full_name"])
    if plan.is_file():
        atomic_write_json(plan, {**json.loads(plan.read_text()), "result": out["status"]})
    if out["status"] == "passed":
        what = str((c.get("claimed") or {}).get("description") or "")[:120]
        A.add(sc.home, "add_tool", f"{c['full_name']}: {what}".rstrip(": "), {
            "repo": c["full_name"], "commit": commit, "tested": True, "security": "clean",
            "licence": c["license"].get("detected"), "tests": out["why"]}, source=by)
    return {"repo": c["full_name"], **out}

