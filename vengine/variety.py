"""Variety rules for a shot list: the fix for 'every video looks the same'.

Defaults come from the channel profile (`variety`), these are fallbacks.
"""
from __future__ import annotations

from statistics import pstdev

from . import scenes

DEFAULTS = {
    "archival_min_share": 0.40,   # real photos/film/documents share of screen time
    "min_distinct_types": 10,     # for a full episode; scaled down for short pieces
    "max_register_run_s": 30.0,   # change archival/blueprint/illustration at least this often
    "shot_min_s": 1.5,
    "shot_max_s": 7.0,
    "max_static_s": 4.0,          # a static-risk shot longer than this needs motion
    "custom_min": 2,              # scenes built for this episode's subject
    "unredact_max": 3,            # the channel signature, used sparingly
    "min_order_distance": 0.25,   # `--against`: two episodes must not cut in the same scene order
    "min_mix_distance": 0.20,     # `--against`: ... nor with the same mix when the chapter counts match
}


def check(shotlist: dict, channel: dict | None = None) -> dict:
    cfg = {**DEFAULTS, **((channel or {}).get("variety") or {})}
    shots = shotlist.get("shots", [])
    probs, stats = [], {}
    if not shots:
        return {"ok": False, "problems": [{"level": "error", "msg": "empty shot list"}], "stats": {}}

    total = sum(s["duration_s"] for s in shots)
    by_reg = {r: 0.0 for r in scenes.REGISTERS}
    for s in shots:
        reg = scenes.register_of(s)
        if reg:
            by_reg[reg] += s["duration_s"]
    share = {r: round(v / total, 3) for r, v in by_reg.items()}
    stats.update(total_s=round(total, 1), shots=len(shots), share=share)

    def add(level, msg):
        probs.append({"level": level, "msg": msg})

    if share[scenes.ARCHIVAL] < cfg["archival_min_share"]:
        add("error", f"real material is {share[scenes.ARCHIVAL]:.0%} of screen time, need at least "
                     f"{cfg['archival_min_share']:.0%}: find more photos, film, documents")

    # same type twice in a row (two different custom scenes may follow each other)
    for a, b in zip(shots, shots[1:]):
        if a["scene_type"] == b["scene_type"] and not (
                a["scene_type"] == "custom"
                and (a.get("custom") or {}).get("component") != (b.get("custom") or {}).get("component")):
            add("error", f"{a['id']} and {b['id']} are both {a['scene_type']}: break the repeat")

    distinct = {s["scene_type"] for s in shots}
    need = min(cfg["min_distinct_types"], max(3, len(shots) // 3))
    stats["distinct_types"] = len(distinct)
    if len(distinct) < need:
        add("error", f"only {len(distinct)} scene types, need at least {need}")

    # variants: a library scene must name one the kit has; the same type must not
    # come back in the same variant (the eye notices the second identical globe)
    seen: dict[str, str] = {}
    for s in shots:
        t, v = s["scene_type"], s.get("variant")
        st = scenes.LIBRARY.get(t)
        if t == "custom":
            c = s.get("custom") or {}
            if not c.get("component") or not c.get("brief"):
                add("error", f"{s['id']} is custom but has no custom.component / custom.brief")
            continue
        if not st or not st.variants:
            continue
        if v is None:
            add("warn", f"{s['id']} ({t}) has no variant: the kit falls back to {st.variants[0]}")
            v = st.variants[0]
        elif v not in st.variants:
            add("error", f"{s['id']}: {t} has no variant '{v}' (kit has: {', '.join(st.variants)})")
        if seen.get(t) == v and len(st.variants) > 1 and s.get("block") != "loop":  # a loop repeats the opening on purpose
            add("warn", f"{s['id']}: {t} again in variant '{v}': pick another one")
        seen[t] = v

    customs = {(s.get("custom") or {}).get("component") for s in shots if s["scene_type"] == "custom"}
    customs.discard(None)
    stats["custom_scenes"] = len(customs)
    need_c = cfg["custom_min"] if total >= 90 else min(1, cfg["custom_min"])
    if len(customs) < need_c:
        add("error", f"{len(customs)} scenes made for this episode, need at least {need_c}: "
                     "invent a scene from the subject itself (its instrument, object, mechanism)")

    unredacts = sum(1 for s in shots if s.get("variant") == "unredact")
    if unredacts > cfg["unredact_max"]:
        add("warn", f"unredact used {unredacts} times, keep the signature to {cfg['unredact_max']}")

    # register runs
    run_reg, run_len, run_start = None, 0.0, None
    for s in shots:
        reg = scenes.register_of(s)
        if reg == run_reg:
            run_len += s["duration_s"]
        else:
            run_reg, run_len, run_start = reg, s["duration_s"], s["id"]
        if run_len > cfg["max_register_run_s"]:
            add("warn", f"{run_reg} runs {run_len:.0f}s from {run_start}: switch register")
            run_len = -1e9  # report a run once

    # shot lengths
    durs = [s["duration_s"] for s in shots]
    for s in shots:
        d = s["duration_s"]
        if d < cfg["shot_min_s"]:
            add("warn", f"{s['id']} is {d}s, shorter than {cfg['shot_min_s']}s")
        if d > cfg["shot_max_s"]:
            add("warn", f"{s['id']} is {d}s, longer than {cfg['shot_max_s']}s: split it or add a beat")
        st = scenes.LIBRARY.get(s["scene_type"])
        if st and st.static_risk and d > cfg["max_static_s"] and not s.get("motion"):
            add("error", f"{s['id']} ({s['scene_type']}) holds {d}s without motion")
    spread = pstdev(durs) if len(durs) > 1 else 0.0
    stats["duration_spread_s"] = round(spread, 2)
    if len(durs) >= 8 and spread < 0.8:
        add("warn", f"shot lengths barely vary (spread {spread:.1f}s): mix quick cuts and long holds")

    if shotlist.get("preset"):
        from . import presets
        try:
            res = presets.check(shotlist, presets.load(shotlist["preset"]), channel)
        except FileNotFoundError as e:
            res = {"problems": [{"level": "error", "msg": str(e)}], "stats": {}}
        probs += [{"level": p["level"], "msg": f"preset {shotlist['preset']}: {p['msg']}"} for p in res["problems"]]
        stats["preset"] = res["stats"]

    return {"ok": not any(p["level"] == "error" for p in probs), "problems": probs, "stats": stats}


# ---------------------------------------------------------------- two episodes against each other

def _order(shotlist: dict) -> list[str]:
    return [s["scene_type"] for s in shotlist.get("shots", [])]


def _levenshtein(a: list[str], b: list[str]) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def chapter_count(shotlist: dict) -> int:
    """Chapters: distinct `chapter` values of the shots, else the chapter cards."""
    marked = {s.get("chapter") for s in shotlist.get("shots", []) if s.get("chapter") is not None}
    return len(marked) if marked else sum(s["scene_type"] == "chapter_card" for s in shotlist.get("shots", []))


def mix(shotlist: dict) -> dict[str, float]:
    """Screen seconds per scene type, scene variant, overlay component and beat."""
    out: dict[str, float] = {}
    for s in shotlist.get("shots", []):
        d = float(s["duration_s"])
        params = s.get("params") or {}
        keys = [f"type:{s['scene_type']}", f"variant:{s['scene_type']}/{s.get('variant')}"]
        keys += [f"overlay:{o.get('component')}" for o in params.get("overlays") or [] if o.get("component")]
        if params.get("beat"):
            keys.append(f"beat:{params['beat']}")
        for k in dict.fromkeys(keys):
            out[k] = out.get(k, 0.0) + d
    return out


def compare(a: dict, b: dict, channel: dict | None = None) -> dict:
    """How differently two episodes cut: scene order, chapter count, overlay mix.

    order_distance  edit distance of the scene-type sequences / the longer length (0 same order, 1 nothing shared)
    mix_distance    1 - weighted Jaccard of the screen-time mix (scene types, variants, overlays, beats)
    Two episodes from one preset pass when the order distance reaches min_order_distance and either the chapter
    counts differ or the mix distance reaches min_mix_distance.
    """
    cfg = {**DEFAULTS, **((channel or {}).get("variety") or {})}
    oa, ob = _order(a), _order(b)
    order_d = _levenshtein(oa, ob) / max(len(oa), len(ob), 1)
    ma, mb = mix(a), mix(b)
    keys = set(ma) | set(mb)
    inter = sum(min(ma.get(k, 0.0), mb.get(k, 0.0)) for k in keys)
    union = sum(max(ma.get(k, 0.0), mb.get(k, 0.0)) for k in keys)
    mix_d = 1 - inter / union if union else 0.0
    ca, cb = chapter_count(a), chapter_count(b)
    probs = []
    if order_d < cfg["min_order_distance"]:
        probs.append({"level": "error", "msg": f"scene order is {order_d:.0%} different, need at least "
                                               f"{cfg['min_order_distance']:.0%}: reorder chapters or change scenes"})
    if ca == cb and mix_d < cfg["min_mix_distance"]:
        probs.append({"level": "error", "msg": f"same chapter count ({ca}) and the scene/overlay mix is only "
                                               f"{mix_d:.0%} different, need {cfg['min_mix_distance']:.0%}"})
    stats = {"order_distance": round(order_d, 3), "mix_distance": round(mix_d, 3), "chapters": [ca, cb],
             "shots": [len(oa), len(ob)],
             "overlay_types": [len({k for k in ma if k.startswith("overlay:")}),
                               len({k for k in mb if k.startswith("overlay:")})]}
    return {"ok": not any(p["level"] == "error" for p in probs), "problems": probs, "stats": stats}
