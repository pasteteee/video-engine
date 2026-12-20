---
name: video-engine
description: Orchestrates a channel's video pipeline end to end (analytics → topic → research → script → shots → voice → render → QA → publish) through the rs-* agents and file contracts. Use for "что сегодня", "сделай серию", "где мы по серии X", "продолжи серию", "опубликуй", for any channel profile in channels/.
---

# Video engine orchestrator

The engine is shared; everything channel-specific lives in `channels/<id>/channel.json` (style, rules, voice, YouTube secrets folder, planner, variety limits). A new channel = a new profile, no engine code changes.

Talk to the owner in the profile's `work_language` (Russian for realstory). First line of every reply: which skills/agents you take.

## The chain

| # | Agent | Writes | Owner stop |
|---|---|---|---|
| 1 | rs-analyst | `channels/<id>/analytics/<date>.md` | no |
| 2 | rs-topics | `01_topic/topic_card.json` | **topic** |
| 3 | rs-researcher | `02_research/findings.json`, `media.json` | no |
| 4 | rs-writer | `03_script/script.json` | **script** |
| 5 | rs-director | `04_shots/shotlist.json` | no |
| 6 | rs-voice | `05_voice/words.json` + audio | no |
| 7 | rs-render | `06_render/main.mp4`, thumb | no |
| 7b | rs-shorts | `06_render/shorts/shorts.json`, `<id>.mp4` (vertical-native, 1080x1920) | no |
| 8 | rs-qa | `07_qa/qa_report.json` (loops back to 7) | **final** |
| 9 | rs-publisher | `08_publish/publish.json` | no |

## How to run
1. Find the episode: `python -m vengine status <episode_dir>` tells the next stage or the gate waiting for the owner. New episode: `python -m vengine init <channel> <slug>`.
2. Run the next agent (subagent if available, else follow its card in `.claude/agents/<agent>.md` yourself). Give it only the paths of its inputs and the channel profile.
3. After it finishes: `python -m vengine validate <episode_dir>`. Errors → back to the same agent with the error list. Never hand over a file with errors.
4. At a gate: show the owner the result (topic options / script / final video + QA report) and wait. Record the answer with `python -m vengine approve <episode_dir> <gate> --note "..."`. "Делай всё сразу" from the owner skips the topic and script stops, never the final one.
5. Update the Planner (`planner-sync`) when the stage changes.
6. Long session or switching agents → `handoff`.

## Build shorts (channels with `"format": "build_short"`, e.g. amigurumi)
No narration: the toy is crocheted stitch by stitch on screen, then the real toy and the free pattern.
`vengine status` shows this chain:

| # | Agent | Writes | Owner stop |
|---|---|---|---|
| 1 | rs-topics | `01_topic/topic_card.json` (which toy, why now) | **topic** |
| 2 | rs-build | `04_shots/storyboard.json` (hook, captions, photos, CTA) | **script** (the storyboard) |
| 3 | rs-build | `06_render/knit/` (`vengine build knit`) | no |
| 4 | rs-build | `06_render/main.mp4` + `06_render/upload/` (`vengine build all`) | no |
| 5 | rs-qa | `07_qa/qa_report.json` from the frame sheet | **final** |
| 6 | rs-publisher | `08_publish/publish.json` | no |

The knit renderer is pluggable (`build.knit.renderer` in channel.json): the compositor only reads the frames and
`plan.json` (schema `knit_plan`), so a better yarn look lands without touching the rest.

## Sport breakdowns (channels with `"format": "sport"`, e.g. sportlab)
Data first: plays and techniques re-created from sport-video-engine bundles (`pasteteee/sport-video-engine`), every
number with its confidence tier. `vengine status` shows this chain:

| # | Agent | Writes | Owner stop |
|---|---|---|---|
| 1 | rs-topics | `01_topic/topic_card.json` | **topic** |
| 2 | rs-sport-analyst | `02_research/findings.json` (facts with tiers, beats), `media.json`, `bundles/` | no |
| 3 | rs-writer | `03_script/script.json` (two-track beat cards, numbers only from facts) | **script** |
| 4 | rs-director | `04_shots/shotlist.json` (a preset: `python -m vengine presets`) | no |
| 5 | rs-director | `04_shots/overlay_plan.json` (`python -m sengine story plan`, must pass `sengine validate`) | no |
| 6-9 | rs-voice, rs-render, rs-qa, rs-publisher | as above; the publisher runs `python -m vengine preflight` first | **final** |

`python -m sengine story draft <bundle> --preset sport_T1 --out <episode>` builds a whole draft folder (findings,
script, shot list, overlay plan) for tests and as a first cut. Two episodes of one preset must cut differently:
`python -m vengine variety A/04_shots/shotlist.json --channel sportlab --against B/04_shots/shotlist.json`.

## Morning flow ("что сегодня")
rs-analyst → one-paragraph answer: what took off and why (evidence), then rs-topics → 3 topics with a recommendation. Wait for the pick.

## Where things run
Cloud container: research, writing, planning, validation, stills. Owner's PC (Remote Control): OAuth and YouTube API calls, word alignment, heavy renders, uploads. Secrets never enter the repo, the chat or the shared project folder.
