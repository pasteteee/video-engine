# video-engine

Multi-channel YouTube production engine: 9 agents (`.claude/agents/rs-*.md`) passing JSON contracts (`vengine/schemas/`) inside an episode folder, orchestrated by the `video-engine` skill (`.claude/skills/realstory-engine/SKILL.md`).

- Channel-specific things only in `channels/<id>/channel.json`. Do not hard-code a channel in `vengine/`.
- Two formats: `documentary` (realstory) and `crochet_lesson` (amigurumi: a hook and two hands crochet on screen, `vengine/crochet/`). Yarn toys for the story shorts live in `vengine/toys/`.
- `vengine crochet show` is the edited tutorial (shots, captions, voice, music) cut from the same simulation; the picture waits for the voice.
- In `vengine/crochet` the yarn is links with contacts; the hook and the hands have no physics and lead it. Nothing may move by itself: `tests/test_crochet.py` guards that. `vengine/crochet/scripted.py` is the version with no simulation at all (every strand follows a script; `tests/test_crochet_scripted.py`).
- Every handoff file must pass `python -m vengine validate <episode>`; shot lists must pass `python -m vengine variety`.
- Scene types are defined once in `vengine/scenes.py`; the renderer kit implements one component per type.
- Tests: `python -m pytest -q`.
- Secrets (OAuth client, tokens, API keys) live on the owner's PC in the profile's `youtube.secrets_dir` or env vars; never commit them.
- Owner talks Russian; code, comments and video text are English.
