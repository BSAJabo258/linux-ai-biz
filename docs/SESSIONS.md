# Session to clips

`bau session add|run|show|list|watch` · code: `src/bau/sessions.py`, `src/bau/session_watch.py` · tests: `tests/test_sessions.py`, `tests/test_session_watch.py`

A recorded creator session is a source of future content. One recording becomes a production
job that makes short vertical clips of its best moments and one stitched highlight reel, then
waits for you. Nothing here posts anything.

## Use it

```bash
bau session add ~/Videos/liv-2026-12-30.mp4 --creator Liv --consent --seconds 30 --count 5
bau session run ss_0123456789            # the job id the add printed
bau session show ss_0123456789           # the clips, the highlight, what each clip says
bau session list
```

`--consent` is you saying that everyone in the recording agreed to it being recorded and
clipped. A job is refused without it. Add `--ai-made` when the creator or the footage is
AI-generated (a virtual creator): every clip from that job then carries the AI label.

## What a job does

The recording is copied once into `BAU_HOME/sessions/<job>/source.<ext>` with its SHA-256.
It is never edited, and its SHA-256 is checked before every step. The same recording added
twice is the same job. Each step is saved when it finishes:

| Step | What it does |
|---|---|
| analyze | the loudness of every second, from ffmpeg's own meter (the same as `bau clips`) |
| moments | the loudest moments, each far from the others, every clip starting a little before its peak |
| clips | one vertical 1080x1920 clip per moment, `clips/clip_01.mp4` and on |
| highlight | the clips joined in order into `highlight.mp4` |
| words | what is said in each clip, from the local Whisper on 127.0.0.1:8767; when it does not answer, the clip says why instead of words |
| versions | each clip again in 9:16 (1080x1920), 16:9 (1920x1080) and 1:1 (1080x1080) with captions, the creator's branding and, for an `--ai-made` session, "AI-generated" burned in: `versions/clip_01_9x16.mp4` and on |

A failure is written on the job with its step and time, and the recording is untouched.
`bau session run` again carries on from that step; finished steps are not done twice.
When every step is done the job's status is REVIEW.

## One card per session

When a job reaches REVIEW, Jarvis shows one card for the whole session: every clip with its
length, where it starts and what is said in it, the highlight reel, the AI label, and the
first clip's captioned vertical version to play. You fill in:

- the title (each clip gets "Title (1/3)" and on),
- yes or no for each place: YouTube Shorts, TikTok, Instagram Reels, your Facebook Page,
- who sees them on YouTube (no default), and that they are not made for kids.

Accept puts the captioned, branded vertical clips up at once wherever you said yes on YouTube
Shorts, Instagram and Facebook (public on your Page; Facebook takes 3 to 90 seconds), stopping
at the first failure (what is left stays in the queue), and puts them in TikTok's queue. TikTok's
rules want its own screen for its choices, so ask Jarvis to post them and TikTok's card asks.
Not now keeps them waiting and asks again later. A posted session is never sent twice.

## Send the clips on from the terminal

After you have watched them:

```bash
bau session queue ss_0123456789 --platform youtube --platform tiktok --title "Liv live"
```

Each clip is copied once into `BAU_HOME/artifacts/media` and put in each platform's queue,
titled "Liv live (1/3)" and on, with what is said in it as the description unless you give
`--description`. A job added with `--ai-made` is labeled AI-made on every platform (on YouTube
as altered or synthetic content). Nothing posts here: each item waits on its platform's card
(`bau publish queue`, or Jarvis), and only your Accept posts it, once. Running the command again
does not queue a clip twice.

## Captions, branding and shapes

Each version is cut from the untouched recording at the clip's moment, so nothing is scaled
twice. The picture fills the shape over a blurred copy of itself; nothing is stretched.

Captions are what is said in the clip, five words to a line. The local Whisper gives text
without times, so each line is placed on the seconds of the clip that have sound in them, in
order (the job says `captions_timing: sound`). That is close, not exact to the word. A clip
with no words heard gets no captions. Set a creator's branding once:

```bash
bau session brand Liv --handle @liv --logo ~/Pictures/liv-logo.png --color "#ff3399"
```

The handle sits top left, the AI label top right, the logo bottom right, and the colour is the
captions' outline. `bau session queue` sends the captioned, branded 9:16 version; the 16:9 and
1:1 files are in the job's `versions/` folder for other places. A job made before this step
existed gets it on its next `bau session run`.

## Notice sessions on their own

Point Jarvis at the folder your recorder writes to (OBS, Streamlabs, a capture card's
program), once per creator:

```bash
bau session watch add ~/Videos/OBS --creator Liv --consent --ai-made --seconds 30 --count 5
bau session watch list          # watched folders, what is live now, recent sessions
bau session watch remove sw_1a2b3c
```

While Jarvis runs he looks every 30 seconds. A new video file in the folder means a session
started (live). When the file has not grown for 90 seconds (`--settle` to change it), the
session ended: the recording becomes a job, the job runs to REVIEW, and it waits for you.
Files already in the folder when you add it are left alone. When the recorder leaves two
files of one session (OBS's MKV, then the MP4 it remuxes), only the MP4 becomes a job.

`--consent` here is you saying once that everyone recorded into this folder for this creator
agreed to being recorded and clipped. Each job made from the folder carries your word, your
name and the time. Jarvis runs as your login, so he can read your recordings folder; the
night jobs (autopilot) do not watch it.

## Views back

Once clips are up, the autopilot reads their YouTube views, likes and comments every 6 hours
and writes them on each clip with the time read; `bau session results` reads them now
(`--now` to read again sooner). `bau money` shows the sessions channel: clips posted per
platform and the views last read. Instagram and Facebook views are not read yet, and each such
clip says so instead of showing a number.

Reading views needs one more permission than uploading. A YouTube sign-in made before
2026-12-31 can upload but not read: run `bau youtube login` once more, and `bau money` shows
"YouTube views readable" until you do.

## The session workers

Watching, cutting, captions, branding and sending are BAU's own code. Two agent folders add the
judgment a person would, once you approve each folder on its Jarvis card:

- **session-editor** (every 6 hours): for each session waiting for review, a draft title,
  caption and the best places for each clip, from what is said in it, for you to use on the
  session card.
- **session-analyst** (every day): what the clips did on each platform, by length, words and
  place, and three changes for the next session; or that there is too little to tell yet.

Both read through `data.sessions` (read only) and write drafts; neither puts anything anywhere.

## Not done yet

- Instagram and Facebook views (YouTube's come back).
