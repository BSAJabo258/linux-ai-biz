# Instagram Reels and Facebook Page Reels

`bau meta login|page|status` · code: `src/bau/meta.py`, the hub's `InstagramAdapter` and
`FacebookAdapter` in `src/bau/publishing.py` · tests: `tests/test_meta.py` · policy records:
`examples/platform-instagram.yaml`, `examples/platform-facebook.yaml`

Session clips go up as Reels on your Facebook Page and on the Instagram professional account
connected to that Page. Nothing posts without your Accept on the session card (or a reel's own
card). Facts come from Meta's developer pages, read on 2026-12-30 (Graph API v27.0); the module
docstring lists them.

## Set it up once

1. At developers.facebook.com, make an app and add **Facebook Login for Business**.
2. Under Valid OAuth redirect URIs, add `http://127.0.0.1:3458/`. Meta's pages do not say
   whether every app accepts a local address; if Meta refuses it, the sign-in says so.
3. The app needs these permissions: `pages_show_list`, `pages_read_engagement`,
   `pages_manage_posts`, `instagram_basic`, `instagram_content_publish`. While the app is in
   development mode, only people with a role on the app can sign in.
4. Your Instagram account must be a professional (Business or Creator) account connected to the
   Page. A Page that needs Page Publishing Authorization cannot post until that is done.
5. On this computer:

```bash
sudo bau keys set META_APP_ID META_APP_SECRET
bau meta login            # your browser signs in; the Page token is kept, not shown
bau meta page 1234567890  # only when the login manages more than one Page
bau meta status
bau platform status       # Instagram and Facebook rows, read live (--check asks Meta)
```

The Page token has no expiry date, but Meta can still end it (a password change, a removed
role). `bau platform status --check` shows it blocked with Meta's reason.

## What happens on Accept

- **Instagram**: a Reels container from the local file, the bytes uploaded to Meta, its status
  checked once a minute for at most five minutes (Meta's advice), then published. Not finished
  in five minutes: not published, and the card says so.
- **Facebook**: an upload session on your Page, the bytes, the status, then published. Reels on
  a Page are public; the card says so. Facebook takes 3 to 90 seconds, so a longer clip is
  refused before anything is sent.
- **AI label**: an AI-made session's reels are sent with Meta's `is_ai_generated` flag, its
  caption or description ends with "AI-generated", and the picture has it burned in. Meta's
  answer is not documented to echo the flag, so BAU says it was sent, not confirmed.
- Limits: Instagram takes 100 API posts a day, Facebook 30 reels a day.

## Not done yet

- Reading views back from Instagram and Facebook.
