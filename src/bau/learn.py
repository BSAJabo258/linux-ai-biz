"""Jarvis helps the owner learn (`bau learn`, the owner's ask 2026-12-23: "I need Jarvis to be
able to help me learn").

  topics   the study path in ``data/learning.yaml`` (skills applied-AI and software roles ask
           for), each taught from real BAU code the owner already runs;
  goals    his own targets with dates (an application deadline, a course start), kept in
           ``BAU_HOME/learning/goals.json`` on this computer only;
  lesson   the model writes a short plain-words lesson from the topic and its code excerpt;
  quiz     the model writes questions, he answers, the model grades each 0-2 with feedback;
  done     he marks a topic finished.

Every lesson, quiz answer and finished topic adds one row to ``learning/progress.jsonl``.
Lessons are saved under ``learning/lessons``. Nothing here applies anywhere, sends anything or
spends money: applying is his step.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

import yaml

from .home import atomic_write_json, shipped_data

PKG = Path(__file__).resolve().parent
EXCERPT_LINES = 60
MAX_ANSWER = 4000
TUTOR = ("You are Jarvis, the owner's patient tutor. He is smart and learns by doing; he is "
         "self-taught, so explain every term the first time, in plain words, with no fluff. "
         "Teach from the real code you are given (it runs on his own computer). Keep it short: "
         "what it is, why it matters at work, the code walked through, one thing to try.")


class LearnError(ValueError):
    pass


def _dir(home: Path) -> Path:
    return home / "learning"


def topics(home: Path) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for src in (shipped_data() / "learning.yaml", home / "config" / "learning.yaml"):
        if src.is_file():
            for t in (yaml.safe_load(src.read_text(encoding="utf-8")) or {}).get("topics", []):
                by_id[t["id"]] = t
    return list(by_id.values())


def topic(home: Path, tid: str) -> dict[str, Any]:
    for t in topics(home):
        if t["id"] == tid:
            return t
    raise LearnError(f"no topic {tid!r}; `bau learn topics` lists them")


def progress(home: Path) -> list[dict[str, Any]]:
    p = _dir(home) / "progress.jsonl"
    if not p.is_file():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def _record(home: Path, tid: str, kind: str, **extra: Any) -> dict[str, Any]:
    row = {"ts": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
           "topic": tid, "kind": kind, **extra}
    _dir(home).mkdir(parents=True, exist_ok=True)
    with (_dir(home) / "progress.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    return row


def done_ids(home: Path) -> set[str]:
    return {r["topic"] for r in progress(home) if r["kind"] == "done"}


def next_topic(home: Path) -> dict[str, Any] | None:
    done = done_ids(home)
    return next((t for t in topics(home) if t["id"] not in done), None)


def mark_done(home: Path, tid: str) -> dict[str, Any]:
    topic(home, tid)
    return _record(home, tid, "done")


# ------------------------------------------------------------------ goals

def goals(home: Path) -> list[dict[str, Any]]:
    p = _dir(home) / "goals.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else []


def add_goal(home: Path, title: str, by: str = "", link: str = "", note: str = ""
             ) -> dict[str, Any]:
    title = " ".join(title.split())[:200]
    if not title:
        raise LearnError("a goal needs a title")
    if by:
        try:
            dt.date.fromisoformat(by)
        except ValueError:
            raise LearnError(f"date {by!r} is not YYYY-MM-DD") from None
    if link and not link.startswith("https://"):
        raise LearnError("a link must start with https://")
    g = {"title": title, "by": by, "link": link, "note": note[:500]}
    rest = [x for x in goals(home) if x["title"] != title]
    atomic_write_json(_dir(home) / "goals.json", [*rest, g])
    return g


def status(home: Path, today: dt.date | None = None) -> dict[str, Any]:
    today = today or dt.date.today()
    gs = []
    for g in goals(home):
        left = (dt.date.fromisoformat(g["by"]) - today).days if g.get("by") else None
        gs.append({**g, "days_left": left})
    gs.sort(key=lambda g: (g["days_left"] is None, g["days_left"] or 0))
    all_t, done, nxt = topics(home), done_ids(home), next_topic(home)
    scores = [r["score"] for r in progress(home) if r["kind"] == "quiz"]
    return {"goals": gs, "topics_done": len(done & {t["id"] for t in all_t}),
            "topics_total": len(all_t),
            "next": {"id": nxt["id"], "title": nxt["title"], "goal": nxt["goal"]} if nxt else None,
            "opportunities": board(home, today)[:5],
            "quiz_answers": len(scores),
            "quiz_average": round(sum(scores) / len(scores), 2) if scores else None}


# ------------------------------------------------------------------ teaching

def excerpt(spec: dict[str, Any], lines: int = EXCERPT_LINES) -> str:
    """The lines of a BAU source file starting at ``look`` (the file's top if not found)."""
    p = (PKG / spec["path"]).resolve()
    if PKG not in p.parents or not p.is_file():
        return ""
    src = p.read_text(encoding="utf-8").splitlines()
    start = next((i for i, x in enumerate(src) if spec.get("look") and spec["look"] in x), 0)
    return f"# src/bau/{spec['path']}, from line {start + 1}\n" + "\n".join(
        src[start:start + lines])


def card(home: Path, tid: str = "") -> dict[str, Any]:
    """One topic's material for Jarvis to teach from in chat, with where the owner stands."""
    t = topic(home, tid) if tid else next_topic(home)
    if t is None:
        return {"done": True, "status": status(home)}
    return {"topic": t["id"], "title": t["title"], "goal": t["goal"],
            "practice": t["practice"], "finished": t["id"] in done_ids(home),
            "code": [excerpt(f) for f in t.get("files", [])], "status": status(home)}


def _ask(provider: Any, prompt: str, max_tokens: int = 1800) -> str:
    r = provider.complete(TUTOR, [{"role": "user", "content": prompt}], max_tokens=max_tokens)
    if getattr(r, "refused", False) or not (r.text or "").strip():
        raise LearnError("the model gave no answer; try again")
    return r.text.strip()


def lesson(home: Path, tid: str, provider: Any) -> dict[str, Any]:
    c = card(home, tid)
    if c.get("done"):
        raise LearnError("every topic is finished; name one to review it")
    code = "\n\n".join(x for x in c["code"] if x) or "(no code for this topic)"
    text = _ask(provider, f"Topic: {c['title']}\nBy the end he should be able to: {c['goal']}"
                f"\nEnd with this practice task for him to do himself; do not answer it or "
                f"show the solution: {c['practice']}\n\nCode:\n{code}")
    out = _dir(home) / "lessons" / f"{c['topic']}-{dt.date.today().isoformat()}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"# {c['title']}\n\n{text}\n", encoding="utf-8")
    _record(home, c["topic"], "lesson", file=str(out))
    return {"topic": c["topic"], "title": c["title"], "text": text, "saved": str(out)}


def questions(home: Path, tid: str, provider: Any, n: int = 3) -> list[str]:
    c = card(home, tid)
    code = "\n\n".join(x for x in c.get("code", []) if x)
    raw = _ask(provider, f"Write {n} short questions that check he can: {c['goal']}. Mix one "
               "'explain in your own words' with ones about the code. Answer with a JSON list "
               f"of strings and nothing else.\n\nCode:\n{code}", 800)
    m = re.search(r"\[.*\]", raw, re.S)
    try:
        qs = json.loads(m.group(0)) if m else []
    except json.JSONDecodeError:
        qs = []
    if not qs:          # a small local model may answer with a numbered list instead
        qs = [re.sub(r"^\s*(\d+[.)]|[-*])\s*", "", x).strip() for x in raw.splitlines()]
    qs = [str(q).strip() for q in qs if str(q).strip().endswith("?")]
    if not qs:
        raise LearnError("the model did not write usable questions; try again")
    return qs[:n]


def grade(home: Path, tid: str, question: str, answer: str, provider: Any) -> dict[str, Any]:
    answer = answer.strip()[:MAX_ANSWER]
    if not answer:
        return {"score": 0, "feedback": "No answer given.", **_record(
            home, tid, "quiz", score=0, question=question[:300])}
    raw = _ask(provider, f"Question: {question}\nHis answer: {answer}\n\nGrade it. First line "
               "exactly 'SCORE: 0', 'SCORE: 1' or 'SCORE: 2' (2 = right, 1 = partly, 0 = "
               "wrong). Then two or three sentences: what was right, what to fix, the right "
               "answer in plain words.", 600)
    m = re.search(r"SCORE:\s*([012])", raw)
    score = int(m.group(1)) if m else 0
    feedback = re.sub(r"^.*?SCORE:\s*[012]\s*", "", raw, count=1, flags=re.S).strip() or raw
    _record(home, tid, "quiz", score=score, question=question[:300])
    return {"score": score, "feedback": feedback}


def show(st: dict[str, Any]) -> str:
    out = []
    for g in st["goals"]:
        when = "" if g["days_left"] is None else (
            f" - {g['days_left']} days left ({g['by']})" if g["days_left"] >= 0
            else f" - date passed ({g['by']})")
        out.append(f"GOAL  {g['title']}{when}" + (f"\n      {g['link']}" if g.get("link") else ""))
    if st.get("opportunities"):
        out.append(show_board(st["opportunities"]))
    out.append(f"Topics finished: {st['topics_done']} of {st['topics_total']}"
               + (f"; quiz average {st['quiz_average']} of 2 over {st['quiz_answers']} answers"
                  if st["quiz_answers"] else ""))
    if st["next"]:
        out.append(f"Next: {st['next']['title']} (bau learn lesson {st['next']['id']})\n"
                   f"      {st['next']['goal']}")
    return "\n".join(out)


# ------------------------------------------------------------------ opportunities
# One record per opportunity (the owner's mission brief, 2026-12-23, part 3). A course is not a
# job, a cloud credit is not cash: the category keeps them apart. Nothing is ACTIVE until its
# official page was read; "verified" is the date it was.

CATEGORIES = ("job", "paid-pathway", "free-training", "business-resource")
STATUSES = ("UNVERIFIED", "NEW", "VERIFYING", "QUALIFICATION REVIEW", "PREPARING",
            "READY TO APPLY", "APPLICATION SUBMITTED", "ASSESSMENT", "INTERVIEW", "WAITING",
            "ACCEPTED", "REJECTED", "CLOSED", "NOT A FIT", "MONITOR FOR NEXT COHORT")
FIELDS = ("org", "title", "link", "category", "location", "work_mode", "pay", "pay_kind",
          "deadline", "start", "length", "experience", "education", "required", "preferred",
          "documents", "assessments", "eligibility", "work_authorization", "relocation",
          "i_have", "to_learn", "evidence", "next_action", "verified", "status", "conflicts")
OPP_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")


def opportunities(home: Path) -> dict[str, dict[str, Any]]:
    p = _dir(home) / "opportunities.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def set_opportunity(home: Path, oid: str, **values: Any) -> dict[str, Any]:
    """Add or change one record. Unknown fields, a bad category, status or date are refused."""
    if not OPP_ID.match(oid):
        raise LearnError(f"id {oid!r}: lowercase letters, digits and dashes")
    bad = set(values) - set(FIELDS)
    if bad:
        raise LearnError(f"unknown fields {sorted(bad)}; known: {', '.join(FIELDS)}")
    allx = opportunities(home)
    rec = {**allx.get(oid, {"status": "UNVERIFIED"}), **values}
    if rec.get("category") and rec["category"] not in CATEGORIES:
        raise LearnError(f"category must be one of {', '.join(CATEGORIES)}")
    if rec["status"] not in STATUSES:
        raise LearnError(f"status must be one of {', '.join(STATUSES)}")
    for k in ("deadline", "verified"):
        if rec.get(k):
            try:
                dt.date.fromisoformat(rec[k])
            except ValueError:
                raise LearnError(f"{k} {rec[k]!r} is not YYYY-MM-DD") from None
    if rec.get("link") and not str(rec["link"]).startswith("https://"):
        raise LearnError("a link must start with https://")
    if rec["status"] not in ("UNVERIFIED", "CLOSED", "NOT A FIT") and not rec.get("verified"):
        raise LearnError("not verified yet: read the official page, then give --verified DATE")
    allx[oid] = rec
    atomic_write_json(_dir(home) / "opportunities.json", allx)
    return rec


def board(home: Path, today: dt.date | None = None) -> list[dict[str, Any]]:
    """Open opportunities, the nearest deadline first."""
    today = today or dt.date.today()
    out = []
    for oid, r in opportunities(home).items():
        if r["status"] in ("CLOSED", "NOT A FIT", "REJECTED"):
            continue
        left = (dt.date.fromisoformat(r["deadline"]) - today).days if r.get("deadline") else None
        out.append({"id": oid, **r, "days_left": left})
    return sorted(out, key=lambda r: (r["days_left"] is None, r["days_left"] or 0))


def show_board(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No open opportunities. Add one: bau learn opp set <id> --field title=..."
    return "\n".join(
        f"{r['status']:<22} {r['id']:<28} "
        + ("" if r["days_left"] is None else f"{r['days_left']}d left  ")
        + f"{r.get('org', '')}: {r.get('title', '')}"
        + (f"\n{'':23}next: {r['next_action']}" if r.get("next_action") else "") for r in rows)


# ------------------------------------------------------------------ the iPhone app
# ios/Career reads GET /api/learn and may change one record's status or next action
# (POST /api/learn/opp); everything else about a record is changed on the laptop.

PHONE_FIELDS = ("status", "next_action")


def phone_view(home: Path, today: dt.date | None = None) -> dict[str, Any]:
    today = today or dt.date.today()
    opps = []
    for oid, r in opportunities(home).items():
        left = (dt.date.fromisoformat(r["deadline"]) - today).days if r.get("deadline") else None
        opps.append({"id": oid, **{k: str(r.get(k, "")) for k in FIELDS}, "days_left": left})
    lessons: dict[str, str] = {}
    for f in sorted((_dir(home) / "lessons").glob("*.md")) if (_dir(home) / "lessons").is_dir() \
            else []:
        lessons[f.stem.rsplit("-", 3)[0]] = f.read_text(encoding="utf-8")[:20_000]
    done = done_ids(home)
    st = status(home, today)
    st.pop("opportunities", None)
    return {"today": today.isoformat(), "status": st, "opportunities": opps,
            "statuses": list(STATUSES),
            "topics": [{"id": t["id"], "title": t["title"], "goal": t["goal"],
                        "practice": t["practice"], "done": t["id"] in done,
                        "lesson": lessons.get(t["id"], "")} for t in topics(home)]}


def phone_update(home: Path, data: dict[str, Any]) -> dict[str, Any]:
    oid = str(data.get("id", ""))
    if oid not in opportunities(home):
        return {"error": f"no opportunity {oid!r}"}
    vals = {k: str(data[k])[:500] for k in PHONE_FIELDS if k in data}
    if not vals:
        return {"error": "nothing to change (status or next_action)"}
    try:
        return {"id": oid, "record": set_opportunity(home, oid, **vals)}
    except LearnError as e:
        return {"error": str(e)}
