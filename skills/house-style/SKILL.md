---
name: house-style
description: >-
  Use when directing, generating, assembling, or reviewing a Grok Imagine
  narrative short film in the ./studio pipeline.
---
# house-style

Rules for every new film under `./studio`. All studio bots follow this and `./studio/STATES.md`.

New films are continuous narrative scenes with complete dialogue, made with Grok Imagine. Do not make new films as HTML / `window.seek(t)` typography or card-by-card motion graphics.

## Picture and motion

- The film must feel like one continuous scene (or a few continuous scenes), not a stack of cards.
- Prefer fewer, longer clips. A clip can run up to 15 seconds. Do not cut in the middle of a spoken line or a gesture. Cut only at the end of a line, a breath, or a scene change.
- Characters keep a locked look: same face, wardrobe, lighting, and lens language across clips. Write those once in the brief and reuse them. Always pass locked reference images.
- Adjacent clips join by last frame to first frame. Cuts should feel motivated, not like a hard card change.
- If a join still jumps, insert a short bridge clip that starts on the last frame of A and ends on the first frame of B, before regenerating a whole shot.
- Give characters micro-motion and physical weight: balance, breath, eyeline, cloth or hair. Motion should follow through.
- Default canvas is 16:9. Use 9:16 only when the brief asks for vertical or phone.
- When a clip uses a last frame, keyframes, or character/scene references, generate at 720p (1080p is not available in those modes).
- Do not promise perfect lip sync.

## Ban list

Do not use these. When a finished film slips into a new cliché, add that cliché here.

- Card-by-card or slideshow pacing
- Cutting mid-sentence or mid-gesture just to keep clips short
- Centered title on a gradient as the whole film
- Everything fading in at once
- Sudden costume, face, or lighting changes between clips
- Stiff puppet motion or pose-to-pose cuts with no in-between
- Empty pauses with no performance or dialogue
- Downloading copyrighted music

## Audio and dialogue

- Write the full dialogue first, then plan shots to that rhythm.
- The script is the source of truth for dialogue.
- If an Imagine clip includes usable speech that matches the script, keep it. Otherwise mix a separate voice track when assembling. Never claim the mouth shapes already match.
- Only use music the human provided or that was generated for the project.
- Cut music to the film length before assembling.
