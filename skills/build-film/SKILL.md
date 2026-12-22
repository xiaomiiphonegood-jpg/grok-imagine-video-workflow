---
name: build-film
description: >-
  Use when an approved studio project needs Grok Imagine stills and continuous
  clips, with first-to-last-frame joins and a seam check before assembly.
---
# build-film

How the animator turns an approved script and shot list into Imagine clips. Only work in a project that already has an `APPROVED` file. Do not create `APPROVED` or `PASSED`. Do not write HTML or `window.seek(t)`.

## Steps

1. Read `brief.md`, `script.md`, `shotlist.md`, `ASSEMBLE`, `refs/`, and house-style. Stay inside `./studio/projects/<slug>/`.
2. Lock character and setting reference images. Reuse the same files, and the same lighting/lens/wardrobe wording, for every clip in a scene.
3. Generate key stills with GenerateImage first. Check that faces, wardrobe, and lighting match across the stills before making any video.
4. For each shot, generate GenerateVideo (Grok Imagine) as image-to-video. Keep the clip as long as the line or action needs, at most 15 seconds. Do not split a line to make a shorter clip. In the prompt, specify continuous action, micro-motion, physical weight, camera move, and the performance for that line of dialogue.
5. Continuity: the last frame of clip N is the first frame of clip N+1 (`image_path` and `last_frame_path`). Pass locked refs as `reference_image_paths`. When a clip uses a last frame, keyframes, or refs, generate at 720p.
6. Before assembling, inspect one second on each side of every join (last second of A against first second of B): face, wardrobe, lighting, and motion must connect. If a join jumps, first generate a short bridge clip that starts on A's last frame and ends on B's first frame. Regenerate a whole shot only if the bridge still fails.
7. Save stills under `stills/`, clips under `clips/`, bridges under `clips/` too, and write `shots.json` with the shot order, file paths, durations, and dialogue lines.
8. When the clips cover the shot list and joins pass the seam check, follow render-film to assemble `out/final.mp4`, make QA stills, create `READY`, and tell the critic. After any fix, delete `out/` and assemble again. If the human requested a change after a review, also delete `PASSED` and `PENDING_PUBLISH` when those files exist. A passed cut is archived to the persistent `deliverables/final.mp4`; if a later change invalidates the pass, that archive is no longer current and must be replaced only after the new cut passes review.

## Constraints

- Work only under `./studio`. Do not touch other repositories or the human's personal projects.
- This is not a git-repo task. Do not launch a cloud coding agent to make the film.
- Do not promise perfect lip sync. Keep usable in-clip speech if it matches the script; otherwise mix a separate voice track when assembling.
