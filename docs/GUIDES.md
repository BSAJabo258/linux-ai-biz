# How-to guides and their videos

Your ask (2026-12-21): sell products we create. The ways to make money you have written down
become how-to guides we sell, and each guide's chapters become short videos that bring
people to it.

The loop: your notes → Nova writes the guide a chapter at a time → you build a PDF and an
EPUB → you list it on Gumroad → each chapter becomes a short video → you post the videos
with the guide's link.

## 1. Start a guide from your notes

Save your notes as text files (`.md` or `.txt`): the money ideas you wrote, the plans you
pasted, anything of your own. Then:

```bash
bau guides new idea-to-income --title "Turn Ideas Into Products" \
  --chapter "What you already own" --chapter "Pick one thing people ask for" \
  --chapter "Package it" --chapter "Put it in front of buyers" \
  --notes ~/Documents/notes/ideas.md
bau guides list
```

The autopilot gives Nova one chapter at a time, written from your notes only. Each chapter
ends with the lines for its video.

## 2. Gumroad's rules are checked for you

Gumroad bans "get rich quick", "passive income", "make $N", "guaranteed" and selling AI
access. Every chapter is checked when Nova hands it in. A chapter that breaks a rule is held
back with the reason. Edit the file it names, then run:

```bash
bau guides fix idea-to-income 2
```

The guides teach steps and never promise earnings. The first page says so.

## 3. Build it and sell it

```bash
bau guides build idea-to-income --author "BAUBSA"
```

This makes a PDF and an EPUB. The command prints the `bau gumroad add` line. The guide goes
up only when you press Accept in Jarvis (`docs/GUMROAD.md`).

## 4. Make the videos

```bash
bau guides videos idea-to-income --background ~/Pictures/geometry.png \
  --music ~/Music/Beats/loop1.wav --own-music
```

Each chapter becomes a 1080x1920 video, about 20 seconds: your picture behind big captions,
your own beat underneath, and "Made with AI assistance, checked by a person." at the bottom.
`--own-music` is your word that the beat is yours. Someone else's track gets a video blocked.

## 5. Post a video

```bash
bau guides post idea-to-income 1 --privacy public --made-for-kids no \
  --link https://YOURNAME.gumroad.com/l/YOURGUIDE
```

This sends the video to YouTube Shorts once, in the "Howto & Style" category, with the
guide's link in the description. YouTube must be connected first (`docs/CLIPS.md`). Nothing
is posted while BAU is on HOLD.
