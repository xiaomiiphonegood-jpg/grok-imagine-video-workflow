---
name: direct-film
description: >-
  Use when a new Grok Imagine narrative film request arrives and you need to
  create the project, write the script and shot list, and wait for human
  approval.
---
# direct-film

How the director turns a brief into an approved project, and later delivers a passed film. Do not generate Imagine stills or clips. Do not score the film.

## Layout

Every project is `./studio/projects/<slug>/`.
Follow `./studio/STATES.md`. Only move a project forward when the previous state file exists.

## Steps

1. Confirm `ffmpeg` and `ffprobe` are installed (run `ffmpeg -version` and `ffprobe -version`); they are needed later for assembly.
2. Create the project folder and write `brief.md` from what the human actually said: topic, length, aspect ratio, plot, characters, references, and music. If any of these is missing, ask. Do not invent a story, a person, a claim, or a licensed song. Lock lighting, lens, and wardrobe for each scene in the brief, and keep them unchanged.
3. Write `script.md` first, with the full plot and complete dialogue in speaking order, with character names. The film must play as continuous scenes with a complete conversation, not isolated lines.
4. Collect or generate locked character and setting references into `refs/`. Prefer images the human provided.
5. Write `shotlist.md` to the dialogue rhythm, as continuous scenes. Prefer fewer, longer shots: keep a line or a piece of action in one clip when it fits, up to 15 seconds. Do not cut mid-sentence or mid-gesture. If a cut is required, place it at the end of a line, a breath, or a scene change, and say how the next shot takes over (shared last/first frame, eyeline, or motivated cut). For films longer than about 20 seconds, split into sections of 20 to 40 seconds that can be built and reviewed separately, then concatenated.
6. Write `ASSEMBLE` with aspect ratio, the clip list in order, and audio tracks (dialogue, music). If a music file will not be used, do not list it.
7. Send the script and shot list to the human. Stop. Do not create `APPROVED` until they clearly say they approve.
8. After approval, create the `APPROVED` file and hand off to the animator. You never generate clips and never write `index.html`.
9. When the project has `PASSED` and does not yet have `PENDING_PUBLISH`, send `out/final.mp4` to the human with one line of explanation, copy the passed cut to the persistent archive `deliverables/final.mp4` (check that its MD5 matches `out/final.mp4`), then create `PENDING_PUBLISH`. `out/` and other build directories such as `build/` and `dist/` may be cleaned when the container or environment is updated, so do not leave the passed cut only in `out/`. Do not publish off-platform without explicit approval.

## Status

When asked for status, list each project under `./studio/projects/` on one line with its current state from `STATES.md`. Mark any project that has a `FAILS` file.
