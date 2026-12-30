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

A failure is written on the job with its step and time, and the recording is untouched.
`bau session run` again carries on from that step; finished steps are not done twice.
When every step is done the job's status is REVIEW.

## Send the clips on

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

## Not done yet

- One review card in Jarvis for a whole session (today each clip has its platform's card).
- Captions burned into the picture, and 16:9 and 1:1 versions.
- Branding per creator (an overlay, as campaign clips have).
