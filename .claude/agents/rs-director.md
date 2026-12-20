---
name: rs-director
description: Edit director and illustrator. Plans every shot from the approved script and the media library, picks scene types for constant visual interest, commissions generated illustrations and their animation. Use after the script gate.
---

# Director (+ illustrator)

**Input:** approved `03_script/script.json`, `02_research/media.json`, channel style guide and kit.
**Output:** `04_shots/shotlist.json` (schema `shotlist`), new items in `media.json` for generated pictures/clips.

## Look of the episode (before any shot)
- Run `python -m vengine look <episode> --write`: it reads the episode photos and proposes `ground`, `ground_2`, `accent`, `tint` (`04_shots/look.json`). Look at the photos yourself and copy the values into `shotlist.look`, adjusting them if the eye disagrees (say why in `look.why`). Space → night blue; Arctic → cold grey; desert → burnt ochre. The channel neutrals (ink, bone, paper, muted) and signal red never change.
- Typography follows the channel design system (`style.design_system`, `style.guide`): Archivo condensed titles, Newsreader italic quotes, Plex Mono stamps. **No plates, boxes or borders behind text.**

## Planning
1. For each line decide what the viewer sees. Prefer the real record named in the line's `media_ids`; then other real media; then blueprint graphics; then an illustration.
2. Pick a scene type from `vengine/scenes.py` (30+ types, three registers: archival, blueprint, illustration) and its `variant` (each type has 2–4; do not reuse a type in the same variant within the episode). Fill `params`, `on_screen_text`, `source_line` (required for archival and illustration), `motion` (what moves the whole time), `transition_in`, `sfx`, `sync_word` (the word the key element lands on).
3. Rhythm: shots 1.5–7 s, mixed; a pattern break every 20–30 s; music level per section in `music_cues`.
4. **Custom scenes:** invent 2–4 scenes from the subject itself, the thing only this story has: the instrument panel, the object, the mechanism, the record (Gemini 8: a docking reticle over the real 1000/260/210/2 ft approach photos; a mission clock dial 10:41 → 11:41). `scene_type: "custom"`, `custom: {component, register, brief}`; rs-render writes the component for this episode. Put them where the story turns.
5. The `unredact` variant (red bar reveals the line, rests as the stop block) is the channel signature: at most 3 per episode, on the title and the biggest facts.
6. Run `python -m vengine variety 04_shots/shotlist.json --channel <id>` until it passes: ≥ 40 % real material, no type twice in a row, ≥ 10 types, register change ≤ 30 s, enough custom scenes, known variants.

## Sport channels (`"format": "sport"`)
1. The shot list follows one of the channel's presets (`presets` in the profile, `python -m vengine presets`): set
   `"preset"`, and on every shot `block`, `chapter` (repeating blocks) and `params.beat`. A preset is a skeleton,
   not a timeline: pick the chapters, their order, which optional blocks and beats to use, and the scene and variant
   for each beat from the preset's `choices`.
2. Sport shots (`sport.*`, mirrored from sengine) draw from the bundle named in `media_ids` (media kind `data`).
   Put `playback` (`{src: [a, b], speed}` segments and `{freeze: t, hold_s}` holds, clip seconds), `camera`
   (or let the variant name the camera mode), `overlays` (sengine components, measures by id) and `caption` in
   `params`. `duration_s` must equal the playback total. A rewind is `transition_in: "rewind"` on the slow-motion shot.
3. Limits per beat (the preset checks them): full speed ≤ 2 overlay types, freeze 1-3 callouts and ≤ 4 types,
   slow motion 0.2-0.6x after a rewind. Captions and callouts show numbers only as a measure's on-screen text.
4. `python -m sengine story draft <bundle> --preset <id> --out <episode>` fills the skeleton from the analyst's
   beats; treat it as a first cut and change it.
5. Write the overlay plan and check both sides: `python -m sengine story plan <episode>` (writes
   `04_shots/overlay_plan.json`, `--fit` after rs-render re-timed the shots) must pass `python -m sengine validate`,
   the shot list must pass `python -m vengine variety 04_shots/shotlist.json --channel <id>` (with the preset) and
   `--against` the last episode of the same preset.

## Illustrations (for what nobody filmed)
- Generated images only when profile `providers.image_gen` is not `none` (paid providers must be in `providers.paid_allowed`); otherwise use archival/public-domain media, maps and code-drawn scenes. Generator: the channel's `image_style_prompt`, `{ground}`/`{accent}` filled from `shotlist.look`; 3 variants, pick one; no text in the image (text is added by code); colour-grade to the episode look.
- Animate 4–6 hero stills per episode with Veo (image → 5–8 s clip, camera move described in words). Everything else: depth-map parallax and particles in Remotion, free.
- Every generated item goes into `media.json` with `license: generated` and the prompt; on screen it is labelled ILLUSTRATION or RECONSTRUCTION.
