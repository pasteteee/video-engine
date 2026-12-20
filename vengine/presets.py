"""Shot-list presets: structure skeletons, not timelines.

A preset (`vengine/presets/<id>.json`) says which blocks an episode has and in which order, how often a block
repeats, which beats a block runs through and what each beat must look like on screen (speed, freeze, callouts,
overlay types). `choices` lists the scene types and variants a block or beat may use, so two episodes cut from
one preset still differ (`vengine variety A.json --against B.json` measures how much). The draft builder in
sport-video-engine (`python -m sengine story draft`) fills the same skeleton from a data bundle; `check()` holds
any shot list that names a preset (`"preset": "sport_T1"`) to it. `vengine variety` runs it.

Shots carry the structure in three fields:
  block         a block id of the preset (cold_open, question, chapter, ...)
  chapter       1, 2, ... for a block that repeats; a new value starts a new instance of the block
  params.beat   a beat of the preset (live, slow, freeze, replay, recap, stat, timeline, card)

Sport shots keep their playback and overlays in `params` (`playback`, `overlays`, `caption`), the same fields
`sengine story plan` turns into the overlay plan.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import scenes

PRESET_DIR = Path(__file__).resolve().parent / "presets"
LOOP_TOLERANCE_S = 0.25
_DIGIT = re.compile(r"\d")
_RULE_KEYS = {"speed", "freeze", "overlay_types", "callouts", "transition_in", "number", "sport", "what"}


def names() -> list[str]:
    return sorted(p.stem for p in PRESET_DIR.glob("*.json"))


def load(name_or_path: str | Path) -> dict:
    p = Path(name_or_path)
    if not p.suffix:
        p = PRESET_DIR / f"{name_or_path}.json"
    if not p.is_file():
        raise FileNotFoundError(f"no preset {name_or_path!r} (known: {', '.join(names())})")
    return json.loads(p.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- shot facts

def beat_of(shot: dict) -> str | None:
    return (shot.get("params") or {}).get("beat")


def overlays(shot: dict) -> list[dict]:
    return list((shot.get("params") or {}).get("overlays") or [])


def overlay_types(shot: dict) -> set[str]:
    return {o.get("component") for o in overlays(shot) if o.get("component")}


def callouts(shot: dict) -> int:
    return sum(len((o.get("params") or {}).get("items") or []) for o in overlays(shot)
               if o.get("component") == "freeze_callouts")


def playback(shot: dict) -> list[dict]:
    return list((shot.get("params") or {}).get("playback") or [])


def number_at(shot: dict) -> float | None:
    """Seconds into the shot when it first shows a number: a measure overlay or digits in on-screen text."""
    times = [float((o.get("out_t") or [0.0])[0]) for o in overlays(shot) if o.get("measure")]
    texts = list(shot.get("on_screen_text") or []) + [(shot.get("params") or {}).get("caption") or ""]
    if any(_DIGIT.search(t) for t in texts):
        times.append(0.0)
    return min(times) if times else None


def _caption_words(shot: dict) -> int:
    text = (shot.get("params") or {}).get("caption") or " ".join(shot.get("on_screen_text") or [])
    return len(text.split())


# ---------------------------------------------------------------- preset file

def validate_preset(preset: dict) -> list[dict]:
    """Internal consistency of a preset: blocks, beats, rules and choices that the kit can build."""
    P: list[dict] = []

    def err(msg):
        P.append({"level": "error", "file": preset.get("id", "preset"), "msg": msg})

    for key in ("id", "blocks", "beats", "choices", "width", "height", "fps"):
        if key not in preset:
            err(f"missing {key}")
    if P:
        return P
    beats = preset["beats"]
    ids = [b["id"] for b in preset["blocks"]]
    if len(ids) != len(set(ids)):
        err("block ids repeat")
    for name, rule in beats.items():
        for k in set(rule) - _RULE_KEYS:
            err(f"beat {name}: unknown rule {k}")
    for i, b in enumerate(preset["blocks"]):
        lo, hi = b.get("count", [1, 1])
        if not 0 <= lo <= hi:
            err(f"block {b['id']}: bad count {b.get('count')}")
        if b.get("first") and i != 0:
            err(f"block {b['id']} is first but not listed first")
        if b.get("last") and i != len(preset["blocks"]) - 1:
            err(f"block {b['id']} is last but not listed last")
        for tok in b.get("beats", []):
            for name in tok.rstrip("?").split("|"):
                if name not in beats:
                    err(f"block {b['id']}: unknown beat {name}")
        for name, rule in (b.get("rules") or {}).items():
            if name not in beats:
                err(f"block {b['id']}: rules for unknown beat {name}")
            for k in set(rule) - _RULE_KEYS:
                err(f"block {b['id']} beat {name}: unknown rule {k}")
    for block, by_beat in preset["choices"].items():
        if block not in ids:
            err(f"choices for unknown block {block}")
            continue
        for beat, opts in by_beat.items():
            if beat != "*" and beat not in beats:
                err(f"choices {block}/{beat}: unknown beat")
            for o in opts:
                st = scenes.LIBRARY.get(o.get("scene_type"))
                if st is None:
                    err(f"choices {block}/{beat}: unknown scene type {o.get('scene_type')}")
                    continue
                for v in o.get("variants", []):
                    if v not in st.variants:
                        err(f"choices {block}/{beat}: {st.name} has no variant {v}")
                sport_rule = beats.get(beat, {}).get("sport")
                if sport_rule is not None and sport_rule != scenes.is_sport(st.name):
                    err(f"choices {block}/{beat}: {st.name} breaks the beat's sport rule")
    for b in preset["blocks"]:
        if b["id"] not in preset["choices"]:
            err(f"block {b['id']} has no choices")
    return P


def rule_for(preset: dict, block: dict | None, beat: str) -> dict:
    rule = dict(preset["beats"].get(beat, {}))
    for k, v in ((block or {}).get("rules") or {}).get(beat, {}).items():
        if v is None:
            rule.pop(k, None)
        else:
            rule[k] = v
    return rule


def options(preset: dict, block: str, beat: str | None) -> list[dict]:
    by_beat = preset["choices"].get(block, {})
    return by_beat.get(beat or "*") or by_beat.get("*") or []


# ---------------------------------------------------------------- shot list against preset

def _instances(shots: list[dict]) -> list[dict]:
    """Consecutive runs of shots with the same (block, chapter)."""
    out: list[dict] = []
    t = 0.0
    for s in shots:
        key = (s.get("block"), s.get("chapter"))
        if not out or out[-1]["key"] != key:
            out.append({"key": key, "block": s.get("block"), "chapter": s.get("chapter"), "shots": [], "start": t})
        out[-1]["shots"].append((t, s))
        t += float(s["duration_s"])
        out[-1]["end"] = t
    return out


def _pattern(tokens: list[str], letter: dict[str, str]) -> re.Pattern:
    parts = []
    for tok in tokens:
        opt = tok.endswith("?")
        alts = "".join(letter[n] for n in tok.rstrip("?").split("|"))
        parts.append(f"[{alts}]{'*' if opt else '+'}")
    return re.compile("".join(parts) + r"\Z")


def _check_rule(shot: dict, rule: dict, where: str, err, warn) -> None:
    sport = scenes.is_sport(shot.get("scene_type"))
    if "sport" in rule and rule["sport"] != sport:
        err(f"{where}: {'needs' if rule['sport'] else 'must not be'} a sport scene, got {shot.get('scene_type')}")
    pb = playback(shot)
    if sport and ("speed" in rule or "freeze" in rule) and not pb:
        err(f"{where}: needs params.playback")
    srcs = [s for s in pb if "src" in s]
    holds = [s for s in pb if "freeze" in s]
    if "speed" in rule and pb:
        lo, hi = rule["speed"]
        bad = [s["speed"] for s in srcs if not lo - 1e-6 <= float(s["speed"]) <= hi + 1e-6]
        if bad or not srcs:
            err(f"{where}: speed must stay in {lo}-{hi}x, got {[s.get('speed') for s in srcs] or 'no moving segment'}")
    if rule.get("freeze") is True and pb and not holds:
        err(f"{where}: needs a freeze segment")
    if rule.get("freeze") is False and holds:
        err(f"{where}: must not freeze")
    if "overlay_types" in rule and sport:
        lo, hi = rule["overlay_types"]
        n = len(overlay_types(shot))
        if not lo <= n <= hi:
            err(f"{where}: {n} overlay types, need {lo}-{hi}")
    if "callouts" in rule and sport:
        lo, hi = rule["callouts"]
        n = callouts(shot)
        if not lo <= n <= hi:
            err(f"{where}: {n} callouts, need {lo}-{hi}")
    if rule.get("transition_in") and shot.get("transition_in") != rule["transition_in"]:
        err(f"{where}: transition_in must be {rule['transition_in']}, got {shot.get('transition_in') or 'none'}")
    if rule.get("number") and number_at(shot) is None:
        err(f"{where}: must show a number (a measure overlay or digits on screen)")


def check(shotlist: dict, preset: dict | str, channel: dict | None = None) -> dict:
    """Hold a shot list to a preset skeleton. Returns {ok, problems, stats} like `variety.check`."""
    if isinstance(preset, (str, Path)):
        preset = load(preset)
    P: list[dict] = []

    def err(msg):
        P.append({"level": "error", "msg": msg})

    def warn(msg):
        P.append({"level": "warn", "msg": msg})

    shots = shotlist.get("shots", [])
    blocks = {b["id"]: b for b in preset["blocks"]}
    order = [b["id"] for b in preset["blocks"]]
    beats = preset["beats"]
    letter = {name: chr(ord("a") + i) for i, name in enumerate(beats)}

    for s in shots:
        if not s.get("block"):
            err(f"{s['id']} has no block (preset {preset['id']} blocks: {', '.join(order)})")
        elif s["block"] not in blocks:
            err(f"{s['id']}: unknown block {s['block']}")
        b = beat_of(s)
        if b is None:
            err(f"{s['id']} has no params.beat")
        elif b not in beats:
            err(f"{s['id']}: unknown beat {b} (preset beats: {', '.join(beats)})")
    if P:
        return {"ok": False, "problems": P, "stats": {"preset": preset["id"]}}

    inst = _instances(shots)
    # block order and counts
    pos = -1
    seen_blocks: dict[str, list[dict]] = {}
    for i in inst:
        k = order.index(i["block"])
        if k < pos:
            err(f"block {i['block']} (from {i['shots'][0][1]['id']}) comes after {order[pos]}: "
                f"order is {' > '.join(order)}")
        elif k > pos and i["block"] in seen_blocks:
            err(f"block {i['block']} comes back at {i['shots'][0][1]['id']}: keep its shots together")
        pos = max(pos, k)
        seen_blocks.setdefault(i["block"], []).append(i)
    for b in preset["blocks"]:
        lo, hi = b.get("count", [1, 1])
        n = len(seen_blocks.get(b["id"], []))
        if not lo <= n <= hi:
            what = "chapters" if b["id"] == "chapter" else "times"
            err(f"block {b['id']} appears {n} {what}, preset wants {lo}-{hi}")
    if inst and blocks[inst[0]["block"]] is not blocks[order[0]] and preset["blocks"][0].get("first"):
        err(f"the episode must open with {order[0]}, it opens with {inst[0]['block']}")
    last = [b for b in preset["blocks"] if b.get("last")]
    if inst and last and inst[-1]["block"] != last[0]["id"]:
        err(f"the episode must end with {last[0]['id']}, it ends with {inst[-1]['block']}")

    # each instance: shot count, timing, beat pattern, per-beat rules, block rules
    for i in inst:
        b = blocks[i["block"]]
        name = f"{b['id']}" + (f" {i['chapter']}" if i["chapter"] is not None else "")
        n = len(i["shots"])
        lo, hi = b.get("shots", [1, 99])
        if not lo <= n <= hi:
            err(f"{name}: {n} shots, preset wants {lo}-{hi}")
        dur = i["end"] - i["start"]
        if b.get("max_s") and dur > b["max_s"] + 0.05:
            err(f"{name} lasts {dur:.1f} s, keep it under {b['max_s']} s")
        if b.get("end_by_s") and i["end"] > b["end_by_s"] + 0.05:
            err(f"{name} ends at {i['end']:.1f} s, it must be over by {b['end_by_s']} s")
        seq = "".join(letter[beat_of(s)] for _, s in i["shots"])
        if b.get("beats") and not _pattern(b["beats"], letter).match(seq):
            got = " > ".join(beat_of(s) for _, s in i["shots"])
            err(f"{name}: beats {got} do not follow {' > '.join(b['beats'])}")
        for t0, s in i["shots"]:
            _check_rule(s, rule_for(preset, b, beat_of(s)), f"{s['id']} ({name}, {beat_of(s)})", err, warn)
            opts = options(preset, b["id"], beat_of(s))
            if opts and s["scene_type"] not in {o["scene_type"] for o in opts}:
                warn(f"{s['id']}: {s['scene_type']} is not among the {name}/{beat_of(s)} choices "
                     f"({', '.join(o['scene_type'] for o in opts)})")
        if b.get("transition_in"):
            first = i["shots"][0][1]
            if first.get("transition_in") != b["transition_in"]:
                err(f"{name}: first shot {first['id']} must come in with {b['transition_in']}")
        if "overlay_types" in b:
            lo, hi = b["overlay_types"]
            used = set().union(*(overlay_types(s) for _, s in i["shots"]))
            if not lo <= len(used) <= hi:
                err(f"{name}: {len(used)} overlay types ({', '.join(sorted(used)) or 'none'}), preset wants {lo}-{hi}")
        if b.get("number") and all(number_at(s) is None for _, s in i["shots"]):
            err(f"{name}: no number on screen; each {b['id']} shows one measured number")
        if "caption_words" in b:
            lo, hi = b["caption_words"]
            w = _caption_words(i["shots"][0][1])
            if not lo <= w <= hi:
                err(f"{name}: super has {w} words, preset wants {lo}-{hi}")
        if b.get("loop"):
            _check_loop(shots, i, err)

    # whole episode
    total = sum(float(s["duration_s"]) for s in shots)
    t, first_number = 0.0, None
    for s in shots:
        at = number_at(s)
        if at is not None:
            first_number = t + at
            break
        t += float(s["duration_s"])
    by = preset.get("main_number_by_s")
    if by is not None and (first_number is None or first_number > by + 0.05):
        err(f"main number shows at {'never' if first_number is None else f'{first_number:.1f} s'}, "
            f"preset wants it by {by} s")
    lo, hi = preset.get("length_s", [0, 1e9])
    if not lo <= total <= hi:
        warn(f"episode is {total:.0f} s, {preset['id']} runs {lo}-{hi} s")
    if (shotlist.get("width"), shotlist.get("height")) != (preset["width"], preset["height"]):
        warn(f"frame {shotlist.get('width')}x{shotlist.get('height')}, {preset['id']} is "
             f"{preset['width']}x{preset['height']}")
    chapters = len(seen_blocks.get("chapter", []))
    stats = {"preset": preset["id"], "blocks": [i["block"] for i in inst], "chapters": chapters,
             "first_number_s": None if first_number is None else round(first_number, 2)}
    return {"ok": not any(p["level"] == "error" for p in P), "problems": P, "stats": stats}


def _check_loop(shots: list[dict], inst: dict, err) -> None:
    """The last shot must end on the frame the first shot starts with, in the same scene and camera."""
    first, last = shots[0], inst["shots"][-1][1]
    if last is not shots[-1]:
        return
    fa, la = playback(first), playback(last)
    if not fa or not la:
        err(f"loop: {first['id']} and {last['id']} need playback to check the loop")
        return
    start = fa[0]["src"][0] if "src" in fa[0] else fa[0]["freeze"]
    end = la[-1]["src"][1] if "src" in la[-1] else la[-1]["freeze"]
    if abs(end - start) > LOOP_TOLERANCE_S:
        err(f"loop: {last['id']} ends at {end:.2f} s of the clip, {first['id']} starts at {start:.2f} s; "
            f"they must meet within {LOOP_TOLERANCE_S} s")
    if (first["scene_type"], first.get("variant")) != (last["scene_type"], last.get("variant")):
        err(f"loop: {last['id']} must match {first['id']}'s scene and variant "
            f"({first['scene_type']} {first.get('variant')})")
