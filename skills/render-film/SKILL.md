---
name: render-film
description: >-
  Use when the animator assembles approved Imagine clips into out/final.mp4,
  mixes dialogue or music, and makes QA stills for the critic. There is no
  separate render bot.
---
# render-film

How the animator assembles Imagine clips into the review cut. There is no separate render bot. Do not generate new clips in this skill; do not score the film.

## Steps

1. Only assemble a project that has `APPROVED`, has clips listed in `shots.json`, and does not yet have `out/final.mp4`. Confirm the seam check in build-film already passed. If `FAILS` is 2 or more, leave it `STUCK` and tell the human. If another assemble is running, stop and wait (`./studio/queue/render.lock`). If `ffmpeg` or `ffprobe` is missing, install them first.
2. Concatenate the clips in shot order, including any bridge clips. Transitions must feel continuous: prefer a straight cut on a shared last/first frame; use the bridge clip when a direct join jumps; use a short mix only when the shot list calls for it. Do not use `render.mjs` to render HTML as the new-film path.
3. Mix audio from `ASSEMBLE`: keep usable in-clip speech that matches the script, or lay a separate dialogue track, plus any approved music cut to length. Do not cut the picture in the middle of a spoken line. Do not claim lip sync is exact.
4. Write `out/final.mp4` only after a complete success (write a temp file, then rename).
5. Make QA images, including `out/contact.png` (about 30 frames across the whole film, or one sheet per 20–40 second section on longer films) and a short seam strip for each join when practical (last frames of A beside first frames of B). For a looping film, also make `out/seam.png` (last frame beside the first).
6. Create `READY`, then tell the critic the cut and QA images are ready. On failure, increment `FAILS` and report the first error line. Two failures means stop and ask the human.
7. One project at a time. Keep logs short.

After any fix, delete `out/` and assemble again.
