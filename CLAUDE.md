# video-engine

Multi-channel YouTube production engine: 9 agents (`.claude/agents/rs-*.md`) passing JSON contracts (`vengine/schemas/`) inside an episode folder, orchestrated by the `video-engine` skill (`.claude/skills/realstory-engine/SKILL.md`).

- Channel-specific things only in `channels/<id>/channel.json`. Do not hard-code a channel in `vengine/`.
- Two formats: `documentary` (realstory) and `build_short` (amigurumi: toy crocheted on screen, `vengine/build/`, agent `rs-build`). The knit renderer plugs in through the `knit_plan` contract only.
- `vengine/stitches/` is a crochet lesson: one stitch, step by step, with a hook. Only the hook may move the yarn; every change there must pass `python -m vengine stitches check` (nothing passes through anything, on every picture).
- `vengine/toy/` crochets a whole toy in the same way: the hook makes every stitch. A toy is one JSON file (`vengine/toy/toys/`); every change there must pass `python -m vengine toy check` (nothing passes through anything, on every picture).
- Every handoff file must pass `python -m vengine validate <episode>`; shot lists must pass `python -m vengine variety`.
- Scene types are defined once in `vengine/scenes.py`; the renderer kit implements one component per type.
- Tests: `python -m pytest -q`.
- Secrets (OAuth client, tokens, API keys) live on the owner's PC in the profile's `youtube.secrets_dir` or env vars; never commit them.
- Owner talks Russian; code, comments and video text are English.
