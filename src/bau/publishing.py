"""Publishing hub: one place every platform plugs into.

Platforms: TikTok, Fanvue, YouTube Shorts, Instagram Reels and Facebook Page Reels. Each
platform is an ``Adapter`` with the same four abilities: list what is waiting,
build the card the owner confirms (summary, owner-only choices, preview), post after
the owner confirms. Jarvis, the CLI
and Mission Control talk to the hub, so adding a platform (Snapchat,
X...) means writing one adapter and registering it in ``ADAPTERS``.

Nothing here posts on its own: ``post`` requires a human approver, and owner-only
choices (privacy, audience, commercial disclosure) come only from the confirmation.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .audit import AuditLog
from .home import bau_home


class Adapter:
    name = "base"
    label = "Platform"

    def __init__(self, home: Path, audit: AuditLog, client: Any = None):
        self.home, self.audit, self._client = home, audit, client

    def pending(self) -> list[dict[str, Any]]:
        raise NotImplementedError

    def card(self, item_id: str) -> dict[str, Any]:
        """{"summary", "form"?, "preview"?}. Raises ValueError when nothing can be posted."""
        raise NotImplementedError

    def post(self, item_id: str, choices: dict[str, Any], approver: str) -> dict[str, Any]:
        raise NotImplementedError


class TikTokAdapter(Adapter):
    name, label = "tiktok", "TikTok"

    @property
    def queue(self):
        from .tiktok import TikTokQueue
        return TikTokQueue(self.home, self.audit)

    @property
    def client(self):
        from .tiktok import TikTokClient
        return self._client or TikTokClient(self.home)

    def _item(self, item_id: str):
        return next((i for i in self.queue.pending() if i.item_id == item_id), None)

    def pending(self) -> list[dict[str, Any]]:
        return [{"platform": self.name, "item_id": i.item_id, "video": i.video,
                 "title": i.caption, "ai_label": i.is_aigc,
                 "checks_ok": i.checks.get("ok"), "problems": i.checks.get("problems", [])}
                for i in self.queue.pending()]

    def card(self, item_id: str) -> dict[str, Any]:
        """TikTok's sharing rules: account, preview, caption, AI label; privacy and
        commercial disclosure picked by the owner with no defaults."""
        from .tiktok import (
            BRANDED_CONFIRMATION,
            MUSIC_CONFIRMATION,
            PRIVACY_LABELS,
            TikTokError,
            duration_sec,
        )
        item = self._item(item_id)
        if item is None:
            raise ValueError(f"{item_id} is not waiting in the TikTok queue")
        if not item.checks.get("ok"):
            why = item.checks.get("problems") or [f"compliance gate {item.checks.get('gate')}"]
            raise ValueError("blocked by checks: " + "; ".join(why))
        try:
            creator = self.client.creator_info()
        except (TikTokError, OSError) as e:
            raise ValueError(f"TikTok is not connected ({e}); run: bau tiktok login") from e
        video = self.queue.path(item)
        secs, max_s = duration_sec(video), creator.get("max_video_post_duration_sec")
        if secs is not None and max_s and secs > float(max_s):
            raise ValueError(f"video is longer than this account allows ({max_s}s)")
        acct = f"{creator.get('creator_nickname', '?')} (@{creator.get('creator_username', '?')})"
        summary = (f"Post to TikTok now?\nAccount: {acct}\nCaption: {item.caption}\n"
                   + (f"Length: {secs:.1f}s\n" if secs is not None else "")
                   + f"AI-generated label: {'ON' if item.is_aigc else 'off'}\n"
                   "It can take a few minutes for TikTok to process the video after posting.")
        form = {"fields": [
            {"name": "privacy", "label": "Who can view this video?",
             "options": [[o, PRIVACY_LABELS.get(o, o)]
                         for o in creator.get("privacy_level_options") or []]},
            {"name": "promotes", "label": "Does it promote something?",
             "options": [["none", "No"], ["own_brand", "Yes - your own brand"],
                         ["branded_content", "Yes - branded content for someone else"]]}],
            "notes": {"default": MUSIC_CONFIRMATION, "branded_content": BRANDED_CONFIRMATION}}
        return {"summary": summary, "form": form, "preview": str(video)}

    def post(self, item_id: str, choices: dict[str, Any], approver: str) -> dict[str, Any]:
        privacy, promotes = choices.get("privacy", ""), choices.get("promotes", "")
        if not privacy or promotes not in ("none", "own_brand", "branded_content"):
            return {"error": "the owner must choose who can view it and whether it promotes "
                             "anything"}
        if promotes == "branded_content" and privacy == "SELF_ONLY":
            return {"error": "branded content cannot be 'Only me'"}
        item = self._item(item_id)
        if item is None:
            return {"error": f"{item_id} is not waiting in the queue"}
        creator = self.client.creator_info()
        options = {"brand_organic_toggle": promotes == "own_brand",
                   "brand_content_toggle": promotes == "branded_content"}
        done = self.queue.post(item, self.client, approver, privacy, options, creator)
        return {"platform": self.name, "item_id": done.item_id, "status": done.status,
                "result": done.result, "account": creator.get("creator_username")}


class FanvueAdapter(Adapter):
    """Fanvue (src/bau/fanvue.py): a queued picture and caption; the owner picks the
    audience with no default and Accept uploads and posts it."""
    name, label = "fanvue", "Fanvue"

    @property
    def queue(self):
        from .fanvue import Queue
        return Queue(self.home, self.audit)

    @property
    def client(self):
        from .fanvue import FanvueClient
        return self._client or FanvueClient(self.home)

    def pending(self) -> list[dict[str, Any]]:
        return [{"platform": self.name, "item_id": i["item_id"], "picture": i["picture"],
                 "title": i["caption"][:120], "level": i["level"], "ai_label": True}
                for i in self.queue.pending()]

    def card(self, item_id: str) -> dict[str, Any]:
        from .fanvue import AUDIENCES, LEVELS, FanvueError
        q = self.queue
        item = q.get(item_id)
        if item is None or item["status"] != "QUEUED":
            raise ValueError(f"{item_id} is not waiting in the Fanvue queue")
        if problems := q.check(item["picture"], item["caption"], item["level"]):
            raise ValueError("blocked by checks: " + "; ".join(problems))
        try:
            me = self.client.me()
        except (FanvueError, OSError) as e:
            raise ValueError(f"Fanvue is not connected ({e}); run: bau fanvue login") from e
        summary = (f"Post to Fanvue now?\nAccount: {me.get('displayName', '?')} "
                   f"(@{me.get('handle', '?')})\nLevel {item['level']}: "
                   f"{LEVELS[item['level']]}\nCaption:\n{item['caption']}")
        form = {"fields": [{"name": "audience", "label": "Who sees this post?",
                            "options": [[k, v] for k, v in AUDIENCES.items()]}]}
        return {"summary": summary, "form": form, "preview": str(q.picture(item))}

    def post(self, item_id: str, choices: dict[str, Any], approver: str) -> dict[str, Any]:
        q = self.queue
        item = q.get(item_id)
        if item is None:
            return {"error": f"{item_id} is not in the Fanvue queue"}
        done = q.post(item, self.client, approver, choices.get("audience", ""))
        return {"platform": self.name, "item_id": item_id, "status": done["status"],
                "result": done["result"]}


class YouTubeQueue:
    """Videos waiting for the owner's Accept to go up as YouTube Shorts (outside campaign clips,
    which keep their own queue in clips.py). One JSON file per item in BAU_HOME/youtube/queue;
    the video must be inside BAU_HOME/artifacts; posted at most once."""

    def __init__(self, home: Path, audit: AuditLog):
        self.home, self.audit = home, audit
        self.dir = home / "youtube" / "queue"

    def add(self, video: Path, title: str, description: str, by: str,
            synthetic: bool) -> dict[str, Any]:
        import datetime as dt
        import hashlib
        import secrets

        from .home import atomic_write_json
        from .youtube import YouTubeError
        arts = (self.home / "artifacts").resolve()
        video = video.resolve()
        if not video.is_file() or not video.is_relative_to(arts):
            raise YouTubeError("video must be a file inside BAU_HOME/artifacts")
        if video.suffix.lower() != ".mp4":
            raise YouTubeError("YouTube Shorts from BAU are .mp4 files")
        if not title.strip():
            raise YouTubeError("a YouTube video needs a title")
        item = {"item_id": "yt_" + secrets.token_hex(5), "video": str(video.relative_to(arts)),
                "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                "title": title.strip()[:100], "description": description[:5000],
                "synthetic": bool(synthetic), "status": "QUEUED", "added_by": by,
                "added_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "result": {}}
        atomic_write_json(self.dir / f"{item['item_id']}.json", item)
        self.audit.append("youtube.queued", by, {"item": item["item_id"],
                                                 "synthetic": item["synthetic"]})
        return item

    def get(self, item_id: str) -> dict[str, Any] | None:
        import json
        p = self.dir / f"{item_id}.json"
        if "/" in item_id or not p.is_file():
            return None
        return json.loads(p.read_text())

    def save(self, item: dict[str, Any]) -> None:
        from .home import atomic_write_json
        atomic_write_json(self.dir / f"{item['item_id']}.json", item)

    def pending(self) -> list[dict[str, Any]]:
        import json
        out = []
        for p in sorted(self.dir.glob("yt_*.json")):
            it = json.loads(p.read_text())
            if it.get("status") == "QUEUED":
                out.append(it)
        return out

    def path(self, item: dict[str, Any]) -> Path:
        return self.home / "artifacts" / item["video"]


class YouTubeAdapter(Adapter):
    """YouTube Shorts (src/bau/youtube.py): the owner picks who can see it (no default), the
    video is not made for kids, an AI-made video is declared as altered or synthetic content
    and YouTube's answer must echo that; Accept uploads it once."""
    name, label = "youtube", "YouTube Shorts"

    @property
    def queue(self) -> YouTubeQueue:
        return YouTubeQueue(self.home, self.audit)

    @property
    def client(self):
        from .youtube import YouTubeClient
        return self._client or YouTubeClient(self.home)

    def pending(self) -> list[dict[str, Any]]:
        return [{"platform": self.name, "item_id": i["item_id"], "video": i["video"],
                 "title": i["title"], "ai_label": i["synthetic"]}
                for i in self.queue.pending()]

    def _ready(self, item_id: str) -> dict[str, Any]:
        import hashlib
        item = self.queue.get(item_id)
        if item is None or item["status"] != "QUEUED":
            raise ValueError(f"{item_id} is not waiting in the YouTube queue")
        video = self.queue.path(item)
        if not video.is_file() or hashlib.sha256(video.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError("the video changed or is gone since it was queued: queue it again")
        return item

    def card(self, item_id: str) -> dict[str, Any]:
        from .youtube import PRIVACY
        item = self._ready(item_id)
        if not self.client.connected():
            raise ValueError("YouTube is not connected; run: bau youtube login")
        summary = (f"Post to YouTube Shorts now?\nTitle: {item['title']}\n"
                   f"Description:\n{item['description'] or '(none)'}\n"
                   f"AI-made label (altered or synthetic content): "
                   f"{'ON' if item['synthetic'] else 'off'}\nMade for kids: no")
        form = {"fields": [{"name": "privacy", "label": "Who can see this video?",
                            "options": [[k, v] for k, v in PRIVACY.items()]}]}
        return {"summary": summary, "form": form, "preview": str(self.queue.path(item))}

    def post(self, item_id: str, choices: dict[str, Any], approver: str) -> dict[str, Any]:
        from .governor import hold_reason
        from .youtube import PRIVACY
        if not approver.startswith("human:"):
            return {"error": "only the owner posts to YouTube"}
        if (why := hold_reason(self.home)) is not None:
            return {"error": f"BAU is on HOLD ({why}): nothing is posted until it is released"}
        privacy = choices.get("privacy", "")
        if privacy not in PRIVACY:
            return {"error": "the owner must choose who can see it"}
        try:
            item = self._ready(item_id)
        except ValueError as e:
            return {"error": str(e)}
        q = self.queue
        item["status"] = "POSTING"                       # never twice
        q.save(item)
        try:
            out = self.client.upload_short(q.path(item), item["title"], item["description"],
                                           [], privacy, made_for_kids=False,
                                           synthetic=item["synthetic"])
        except Exception as e:  # noqa: BLE001  said on the item and to the owner
            item["status"], item["result"] = "FAILED", {"error": str(e)[:300]}
            q.save(item)
            self.audit.append("youtube.failed", approver, {"item": item_id})
            return {"platform": self.name, "item_id": item_id, "status": "FAILED",
                    "error": item["result"]["error"]}
        item["status"], item["result"] = "POSTED", out
        if item["synthetic"] and not out.get("ai_label"):
            item["result"]["warning"] = ("YouTube's answer did not confirm the AI label: set "
                                         "'Altered content' to Yes on the video in YouTube Studio")
        q.save(item)
        self.audit.append("youtube.posted", approver, {"item": item_id, "url": out.get("url"),
                                                       "privacy": privacy})
        return {"platform": self.name, "item_id": item_id, "status": "POSTED", "result":
                item["result"]}


class MetaQueue(YouTubeQueue):
    """Reels waiting for the owner's Accept on Instagram or on his Facebook Page: one JSON file
    per item in BAU_HOME/<platform>/queue, the video inside BAU_HOME/artifacts, posted once."""

    PREFIX = {"instagram": "ig_", "facebook": "fb_"}

    def __init__(self, home: Path, audit: AuditLog, platform: str):
        super().__init__(home, audit)
        self.platform = platform
        self.dir = home / platform / "queue"

    def add(self, video: Path, title: str, description: str, by: str,
            synthetic: bool) -> dict[str, Any]:
        import datetime as dt
        import hashlib
        import secrets

        from .home import atomic_write_json
        from .meta import MetaError
        arts = (self.home / "artifacts").resolve()
        video = video.resolve()
        if not video.is_file() or not video.is_relative_to(arts):
            raise MetaError("video must be a file inside BAU_HOME/artifacts")
        if video.suffix.lower() != ".mp4":
            raise MetaError("reels from BAU are .mp4 files")
        if not title.strip():
            raise MetaError("a reel needs a title")
        item = {"item_id": self.PREFIX[self.platform] + secrets.token_hex(5),
                "video": str(video.relative_to(arts)),
                "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                "title": title.strip()[:255], "description": description[:2000],
                "synthetic": bool(synthetic), "status": "QUEUED", "added_by": by,
                "added_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "result": {}}
        atomic_write_json(self.dir / f"{item['item_id']}.json", item)
        self.audit.append(f"{self.platform}.queued", by, {"item": item["item_id"],
                                                          "synthetic": item["synthetic"]})
        return item

    def pending(self) -> list[dict[str, Any]]:
        import json
        out = []
        for p in sorted(self.dir.glob(f"{self.PREFIX[self.platform]}*.json")):
            it = json.loads(p.read_text())
            if it.get("status") == "QUEUED":
                out.append(it)
        return out


class _MetaAdapter(YouTubeAdapter):
    """Instagram Reels and Facebook Page Reels (src/bau/meta.py). The owner's Accept posts it
    once; an AI-made video carries Meta's is_ai_generated flag (and the caption says so)."""
    name, label = "meta", "Meta"

    @property
    def queue(self) -> MetaQueue:                        # type: ignore[override]
        return MetaQueue(self.home, self.audit, self.name)

    @property
    def client(self):
        from .meta import MetaClient
        return self._client or MetaClient(self.home)

    def _text(self, item: dict[str, Any]) -> str:
        from .session_media import AI_TEXT
        words = item["title"] + (f"\n\n{item['description']}" if item["description"] else "")
        return words + (f"\n\n{AI_TEXT}" if item["synthetic"] and AI_TEXT not in words else "")

    def card(self, item_id: str) -> dict[str, Any]:
        item = self._ready(item_id)
        if not self.client.connected(self.name):
            raise ValueError(f"{self.label} is not connected; run: bau meta login")
        summary = (f"Post to {self.label} now?\n{self._text(item)}\n"
                   f"AI info label (is_ai_generated): {'ON' if item['synthetic'] else 'off'}"
                   + ("\nOn your Facebook Page a reel is public." if self.name == "facebook"
                      else ""))
        return {"summary": summary, "preview": str(self.queue.path(item))}

    def _send(self, video: Path, item: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    def post(self, item_id: str, choices: dict[str, Any], approver: str) -> dict[str, Any]:
        from .governor import hold_reason
        if not approver.startswith("human:"):
            return {"error": f"only the owner posts to {self.label}"}
        if (why := hold_reason(self.home)) is not None:
            return {"error": f"BAU is on HOLD ({why}): nothing is posted until it is released"}
        try:
            item = self._ready(item_id)
        except ValueError as e:
            return {"error": str(e)}
        q = self.queue
        item["status"] = "POSTING"                       # never twice
        q.save(item)
        try:
            out = self._send(q.path(item), item)
        except Exception as e:  # noqa: BLE001  said on the item and to the owner
            item["status"], item["result"] = "FAILED", {"error": str(e)[:300]}
            q.save(item)
            self.audit.append(f"{self.name}.failed", approver, {"item": item_id})
            return {"platform": self.name, "item_id": item_id, "status": "FAILED",
                    "error": item["result"]["error"]}
        item["status"], item["result"] = "POSTED", out
        q.save(item)
        self.audit.append(f"{self.name}.posted", approver, {"item": item_id, **{
            k: v for k, v in out.items() if k in ("media_id", "video_id", "post_id")}})
        return {"platform": self.name, "item_id": item_id, "status": "POSTED", "result": out}


class InstagramAdapter(_MetaAdapter):
    name, label = "instagram", "Instagram Reels"

    def _send(self, video: Path, item: dict[str, Any]) -> dict[str, Any]:
        return self.client.post_instagram_reel(video, self._text(item), item["synthetic"])


class FacebookAdapter(_MetaAdapter):
    name, label = "facebook", "Facebook Page Reels"

    def _send(self, video: Path, item: dict[str, Any]) -> dict[str, Any]:
        from .session_media import AI_TEXT
        desc = item["description"]
        if item["synthetic"] and AI_TEXT not in desc:
            desc = (desc + "\n\n" + AI_TEXT).strip()
        return self.client.post_facebook_reel(video, desc, item["title"], item["synthetic"])


ADAPTERS: dict[str, type[Adapter]] = {"tiktok": TikTokAdapter, "fanvue": FanvueAdapter,
                                      "youtube": YouTubeAdapter,
                                      "instagram": InstagramAdapter,
                                      "facebook": FacebookAdapter}


def _synthetic(video: Path, is_aigc: bool | None) -> bool:
    """Label it AI-made unless the owner said it is human-made (--not-ai) or its provenance
    record says it was not generated: when in doubt, the label stays on."""
    if is_aigc is not None:
        return bool(is_aigc)
    import json
    side = video.with_suffix(video.suffix + ".provenance.json")
    try:
        prov = json.loads(side.read_text())
    except (OSError, ValueError):
        return True
    return bool(prov.get("ai_generated") or prov.get("synthetic_media"))


class Hub:
    def __init__(self, home: Path | None = None, audit: AuditLog | None = None,
                 clients: dict[str, Any] | None = None):
        self.home = home or bau_home()
        self.audit = audit or AuditLog(self.home / "audit" / "chain.jsonl")
        self.clients = clients or {}

    def adapter(self, platform: str) -> Adapter:
        cls = ADAPTERS.get(platform)
        if cls is None:
            raise ValueError(f"unknown platform {platform!r}; known: {sorted(ADAPTERS)}")
        return cls(self.home, self.audit, self.clients.get(platform))

    def pending(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for name in ADAPTERS:
            try:
                out += self.adapter(name).pending()
            except Exception as e:  # one broken queue must not hide the others
                out.append({"platform": name, "error": f"{type(e).__name__}: {e}"[:200]})
        return out

    def queue(self, video: Path, platforms: list[str], by: str, *, title: str,
              description: str = "", is_aigc: bool | None = None,
              engine: Any = None) -> list[dict[str, Any]]:
        """Fan one finished video out to several platform queues."""
        out: list[dict[str, Any]] = []
        for name in platforms:
            self.adapter(name)                       # unknown platform: a plain error
            if name == "tiktok":
                from .tiktok import TikTokQueue
                caption = title + (f"\n{description}" if description else "")
                it = TikTokQueue(self.home, self.audit).add(video, caption[:2200], by,
                                                            is_aigc=is_aigc, engine=engine)
            elif name in ("youtube", "instagram", "facebook"):
                q = (YouTubeQueue(self.home, self.audit) if name == "youtube"
                     else MetaQueue(self.home, self.audit, name))
                yt = q.add(video, title, description, by, synthetic=_synthetic(video, is_aigc))
                out.append({"platform": name, "item_id": yt["item_id"], "ok": True,
                            "problems": [], "warnings": [],
                            "ai_label": yt["synthetic"]})
                continue
            else:
                raise ValueError(f"{name}: no queue wiring yet")
            out.append({"platform": name, "item_id": it.item_id, "ok": it.checks.get("ok"),
                        "problems": it.checks.get("problems", []),
                        "warnings": it.checks.get("warnings", [])})
        return out
