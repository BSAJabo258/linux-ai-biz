# Jarvis and your camera

Added 2026-12-06 at your ask. Jarvis can do three things with the laptop's camera, and
nothing happens with the camera unless you start it.

## Show Jarvis something (look, and read documents)

1. Press **CAMERA** at the top of Jarvis's screen, or say "what do you see?",
   "look at this" or "read this receipt". A small camera window opens.
2. Type your question if you want ("Read this invoice", "What is this part?").
3. Press **Take photo**. Not happy? Press **Retake**.
4. Press **Send**. Only then does that one photo go to Jarvis, who sends it to Claude.
   Jarvis answers out loud.

What to know:

- Looking needs Claude with its key on this computer. On the local model Jarvis says he
  can't see pictures and the photo is not sent anywhere. In local-only mode
  (`bau privacy local-only`) photos never leave the laptop.
- Every photo you send is written in the audit log with its fingerprint (SHA-256), never
  the photo itself.
- Text on a photographed paper is treated as data: it can't give Jarvis orders, and what
  he read is kept out of the next questions you ask him.

## Notice me

Press **NOTICE ME** to switch it on. Jarvis watches for movement through the camera, on
this computer only: no photo is kept or sent anywhere. When nobody has moved for 3 minutes
and then someone does, he wakes up and gives the briefing, or says "Welcome back". It
notices movement, not faces, so a pet walking by can trigger it too. The camera light
stays on while it is on. Press it again to switch it off; the page remembers your choice.

## If the camera won't open

The browser asks once whether Jarvis's page may use the camera: choose Allow. If you
said no before, click the lock or camera icon next to the address and allow it there.
