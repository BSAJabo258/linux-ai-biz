"""Instagram Reels and Facebook Page Reels (Meta), for session clips: the owner's Facebook Page
and the Instagram professional account connected to it sign in once (Facebook Login for
Business); a reel goes up only on the owner's Accept, labeled AI-made when it is.
See docs/META.md.

API facts read 2026-12-30 on developers.facebook.com (Graph API v27.0, the latest version the
pages named):
  Facebook Login, manual flow (facebook-login/guides/advanced/manual-flow): dialog
    https://www.facebook.com/v27.0/dialog/oauth?client_id&redirect_uri&state; code exchanged
    with GET https://graph.facebook.com/v27.0/oauth/access_token?client_id&redirect_uri
    &client_secret&code, redirect_uri exactly as in the dialog. Whether Meta accepts an
    http://127.0.0.1 redirect for a given app: unknown (not said on the page); the app's
    "Valid OAuth redirect URIs" must list it and Meta's own answer says if it refuses.
  Long-lived tokens (facebook-login/guides/access-tokens/get-long-lived): GET oauth/access_token
    with grant_type=fb_exchange_token, client_id, client_secret, fb_exchange_token gives a user
    token of about 60 days; GET /{user-id}/accounts with it gives each Page's long-lived Page
    token, which has no expiry date (it can still be invalidated).
  Instagram with Facebook Login, get started: GET /me/accounts lists the Pages; GET
    /{page-id}?fields=instagram_business_account gives the connected Instagram account's id.
  Instagram content publishing (instagram-platform/content-publishing, updated 2026-10-20):
    permissions instagram_basic, instagram_content_publish, pages_read_engagement; POST
    /{ig-id}/media with media_type=REELS, upload_type=resumable (a local file; Facebook Login
    only), caption, and is_ai_generated=true ("self-disclosure of AI usage in the media");
    upload POST https://rupload.facebook.com/ig-api-upload/v27.0/{container-id} with headers
    Authorization: OAuth <token>, offset: 0, file_size: <bytes>, the bytes as the body; GET
    /{container-id}?fields=status_code: EXPIRED, ERROR, FINISHED, IN_PROGRESS, PUBLISHED, to be
    asked "once per minute, for no more than 5 minutes"; POST /{ig-id}/media_publish
    creation_id=<container-id> gives the media id. 100 API-published posts per 24 hours.
    An account whose Page needs Page Publishing Authorization cannot publish until it is done.
  Facebook Reels publishing (video-api/guides/reels-publishing, updated 2026-07-30, and the
    Graph reference page/video_reels): permissions pages_show_list, pages_read_engagement,
    pages_manage_posts and a Page token from someone with the CREATE_CONTENT task; POST
    /{page-id}/video_reels upload_phase=start gives video_id and upload_url; POST
    https://rupload.facebook.com/video-upload/v27.0/{video-id} with the same three headers
    and the bytes; GET /{video-id}?fields=status; POST /{page-id}/video_reels
    upload_phase=finish, video_id, video_state=PUBLISHED, description, title, and
    is_ai_generated ("a boolean flag for developers to self-claim whether the video was
    created with AI"). Reels on a Page are public (the app offers only "Public"); 3 to 90
    seconds, 9:16, at least 540x960, 24-60 fps, AAC stereo 48 kHz; 30 API-published reels
    per 24 hours.
  Neither page says that Meta's answer echoes the AI flag, so BAU reports it as sent, not as
  confirmed.
"""

from __future__ import annotations

import json
import secrets
import time
import urllib.parse
from pathlib import Path
from typing import Any

from .credentials import CredentialError, Store
from .tiktok import _env_file, oauth_callback
from .youtube import Http

VERSION = "v27.0"
GRAPH = f"https://graph.facebook.com/{VERSION}"
DIALOG = f"https://www.facebook.com/{VERSION}/dialog/oauth"
RUPLOAD = "https://rupload.facebook.com"
SCOPES = ("pages_show_list", "pages_read_engagement", "pages_manage_posts", "instagram_basic",
          "instagram_content_publish")
PORT = 3458
FB_MIN_S, FB_MAX_S = 3, 90
IG_CHECK_EVERY_S, IG_CHECKS = 60, 5
FB_CHECK_EVERY_S, FB_CHECKS = 10, 30


class MetaError(RuntimeError):
    pass


def app_credentials(env_file: Path = Path("/etc/bau/platforms.env")) -> tuple[str, str]:
    import os
    env = {**_env_file(env_file), **os.environ}
    aid, secret = env.get("META_APP_ID"), env.get("META_APP_SECRET")
    if not aid or not secret:
        raise MetaError("Meta's app keys are not on this computer: make an app at "
                        "developers.facebook.com with Facebook Login for Business (docs/META.md),"
                        " then sudo bau keys set META_APP_ID META_APP_SECRET")
    return aid, secret


class MetaClient:
    def __init__(self, home: Path | None = None, http: Http | None = None,
                 creds: tuple[str, str] | None = None, sleep: Any = time.sleep):
        self.store = Store("meta", home)
        self.http = http or Http()
        self._creds = creds
        self.sleep = sleep

    @property
    def creds(self) -> tuple[str, str]:
        if self._creds is None:
            self._creds = app_credentials()
        return self._creds

    # -------------------------------------------------------- calls
    def _call(self, method: str, path: str, params: dict[str, Any]) -> dict[str, Any]:
        url = path if path.startswith("https://") else f"{GRAPH}/{path.lstrip('/')}"
        form = urllib.parse.urlencode({k: (json.dumps(v) if isinstance(v, bool) else v)
                                       for k, v in params.items()})
        if method == "GET":
            code, _, raw = self.http.request("GET", f"{url}?{form}", {}, None)
        else:
            code, _, raw = self.http.request(
                "POST", url, {"Content-Type": "application/x-www-form-urlencoded"},
                form.encode())
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            data = {}
        if code != 200 or "error" in data:
            err = data.get("error") or {}
            raise MetaError(f"Meta said no (HTTP {code}): "
                            f"{err.get('message') or raw[:300].decode(errors='replace')}")
        return data

    def _upload(self, url: str, token: str, body: bytes) -> None:
        code, _, raw = self.http.request("POST", url, {
            "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(body)),
            "Content-Type": "application/octet-stream"}, body)
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            data = {}
        if code != 200 or not data.get("success"):
            why = (data.get("debug_info") or {}).get("message") or raw[:300].decode(
                errors="replace")
            raise MetaError(f"Meta did not take the video (HTTP {code}): {why}")

    # -------------------------------------------------------- sign-in
    def authorize_url(self, redirect: str, state: str) -> str:
        return DIALOG + "?" + urllib.parse.urlencode({
            "client_id": self.creds[0], "redirect_uri": redirect, "state": state,
            "response_type": "code", "scope": ",".join(SCOPES)})

    def exchange(self, code: str, redirect: str) -> dict[str, Any]:
        aid, secret = self.creds
        short = self._call("GET", "oauth/access_token", {
            "client_id": aid, "redirect_uri": redirect, "client_secret": secret, "code": code})
        long = self._call("GET", "oauth/access_token", {
            "grant_type": "fb_exchange_token", "client_id": aid, "client_secret": secret,
            "fb_exchange_token": short["access_token"]})
        pages = []
        for p in self._call("GET", "me/accounts", {"access_token": long["access_token"]})[
                "data"]:
            ig = self._call("GET", p["id"], {"fields": "instagram_business_account",
                                             "access_token": p["access_token"]})
            pages.append({"id": p["id"], "name": p.get("name", ""),
                          "token": p["access_token"], "tasks": p.get("tasks", []),
                          "instagram": (ig.get("instagram_business_account") or {}).get("id")})
        if not pages:
            raise MetaError("this Facebook login manages no Page: reels go on a Page, and "
                            "Instagram through the Page it is connected to")
        rec = {"pages": pages, "page": pages[0]["id"] if len(pages) == 1 else None,
               "user_expires_at": time.time() + int(long.get("expires_in", 0))}
        self.store.save(rec)
        return {"pages": [{k: p[k] for k in ("id", "name", "instagram")} for p in pages],
                "picked": rec["page"]}

    def _rec(self) -> dict[str, Any]:
        try:
            rec = self.store.load()
        except CredentialError as e:
            raise MetaError(str(e)) from None
        if rec is None:
            raise MetaError("Meta is not connected: run bau meta login")
        return rec

    def page(self) -> dict[str, Any]:
        rec = self._rec()
        p = next((p for p in rec["pages"] if p["id"] == rec.get("page")), None)
        if p is None:
            raise MetaError("pick the Page reels go to: bau meta page PAGE_ID ("
                            + ", ".join(f"{x['id']} {x['name']}" for x in rec["pages"]) + ")")
        return p

    def pick_page(self, page_id: str) -> dict[str, Any]:
        rec = self._rec()
        if not any(p["id"] == page_id for p in rec["pages"]):
            raise MetaError(f"{page_id} is not one of this login's Pages")
        rec["page"] = page_id
        self.store.save(rec)
        return {k: v for k, v in self.page().items() if k != "token"}

    def connected(self, platform: str = "facebook") -> bool:
        try:
            p = self.page()
        except MetaError:
            return False
        return bool(p.get("instagram")) if platform == "instagram" else True

    # -------------------------------------------------------- posting
    def post_facebook_reel(self, video: Path, description: str, title: str,
                           synthetic: bool) -> dict[str, Any]:
        p = self.page()
        body = video.read_bytes()
        start = self._call("POST", f"{p['id']}/video_reels", {"upload_phase": "start",
                                                               "access_token": p["token"]})
        vid = start["video_id"]
        self._upload(f"{RUPLOAD}/video-upload/{VERSION}/{vid}", p["token"], body)
        for _ in range(FB_CHECKS):              # the bytes are in before it is published
            st = (self._call("GET", vid, {"fields": "status", "access_token": p["token"]})
                  .get("status") or {})
            err = (st.get("processing_phase") or {}).get("error")
            if err:
                raise MetaError(f"Facebook could not process the video: {err.get('message')}")
            if (st.get("uploading_phase") or {}).get("status") == "complete":
                break
            self.sleep(FB_CHECK_EVERY_S)
        else:
            raise MetaError("Facebook did not finish receiving the video; try again")
        params = {"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                  "description": description[:5000], "title": title[:255],
                  "access_token": p["token"]}
        if synthetic:
            params["is_ai_generated"] = True
        done = self._call("POST", f"{p['id']}/video_reels", params)
        if not done.get("success"):
            raise MetaError(f"Facebook did not publish the reel: {done.get('message') or done}")
        return {"video_id": vid, "post_id": done.get("post_id"), "page": p["name"],
                "ai_label_sent": bool(synthetic)}

    def post_instagram_reel(self, video: Path, caption: str, synthetic: bool) -> dict[str, Any]:
        p = self.page()
        ig = p.get("instagram")
        if not ig:
            raise MetaError(f"the Page {p['name']} has no Instagram professional account "
                            "connected to it")
        body = video.read_bytes()
        params = {"media_type": "REELS", "upload_type": "resumable", "caption": caption[:2200],
                  "access_token": p["token"]}
        if synthetic:
            params["is_ai_generated"] = True
        container = self._call("POST", f"{ig}/media", params)["id"]
        self._upload(f"{RUPLOAD}/ig-api-upload/{VERSION}/{container}", p["token"], body)
        for _ in range(IG_CHECKS):              # Meta: once a minute, five minutes at most
            code = self._call("GET", container, {"fields": "status_code",
                                                 "access_token": p["token"]}).get("status_code")
            if code == "FINISHED":
                break
            if code in ("ERROR", "EXPIRED"):
                raise MetaError(f"Instagram could not take the reel ({code})")
            self.sleep(IG_CHECK_EVERY_S)
        else:
            raise MetaError("Instagram was still processing the reel after five minutes; "
                            "it was not published")
        media = self._call("POST", f"{ig}/media_publish", {"creation_id": container,
                                                           "access_token": p["token"]})["id"]
        return {"media_id": media, "container": container, "page": p["name"],
                "ai_label_sent": bool(synthetic)}


def login(client: MetaClient, port: int = PORT, open_browser: Any = None,
          timeout: int = 300) -> dict[str, Any]:
    """The owner's browser signs in to Facebook and comes back to 127.0.0.1:<port>."""
    redirect = f"http://127.0.0.1:{port}/"
    state = secrets.token_urlsafe(24)

    def finish(got: dict[str, str]) -> dict[str, Any]:
        if not secrets.compare_digest(got.get("state", ""), state):
            raise MetaError("state mismatch - sign-in stopped")
        if "code" not in got:
            raise MetaError(f"Facebook said no: {got.get('error_description') or got.get('error')}")
        return client.exchange(got["code"], redirect)
    return oauth_callback("Meta", port, "/", client.authorize_url(redirect, state),
                          open_browser or (lambda u: print(f"Open this link to connect your "
                                                           f"Facebook Page and Instagram:\n{u}")),
                          timeout, finish)
