"""Schema validation of every handoff file plus cross-file reference checks.

Problems come back as a list of dicts: {"level": "error"|"warn", "file", "msg"}.
An agent may hand over only when there are no errors for its files.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

from . import scenes
from .episode import EXTRA, Episode

SCHEMA_DIR = Path(__file__).resolve().parent / "schemas"

# Words that mark a number as an estimate; a line citing a tier C fact needs one.
HEDGES = ("about", "around", "roughly", "approximately", "estimated", "estimate", "nearly", "close to", "almost",
          "between", "up to", "or so", "likely", "probably", "model")
_HEDGE = re.compile(r"≈|~|\b(" + "|".join(re.escape(h) for h in HEDGES) + r")\b", re.IGNORECASE)
_JERSEY = re.compile(r"#\d+")  # shirt numbers label people, they are not claims
_NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?")


@lru_cache(maxsize=None)
def validator(name: str) -> Draft202012Validator:
    schema = json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator(schema)


def validate_obj(name: str, obj: dict, file: str = "") -> list[dict]:
    out = []
    for e in sorted(validator(name).iter_errors(obj), key=lambda e: list(e.absolute_path)):
        where = "/".join(str(p) for p in e.absolute_path) or "(root)"
        out.append({"level": "error", "file": file or name, "msg": f"{where}: {e.message}"})
    return out


def _load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8")), None
    except json.JSONDecodeError as e:
        return None, f"invalid JSON: {e}"


def validate_episode(ep: Episode, channel: dict | None = None) -> list[dict]:
    probs: list[dict] = []
    docs: dict[str, dict] = {}
    files = [(s.output, s.schema) for s in ep.stages if s.schema] + list(EXTRA.items())
    for rel, schema in files:
        p = ep.path(rel)
        if not p.exists():
            continue
        obj, err = _load(p)
        if err:
            probs.append({"level": "error", "file": rel, "msg": err})
            continue
        docs[schema] = obj
        probs += validate_obj(schema, obj, rel)
    probs += cross_check(docs, ep, channel)
    if "storyboard" in docs:
        from .build.storyboard import check as check_storyboard
        probs += check_storyboard(docs["storyboard"], ep, docs.get("knit_plan"))
    return probs


def cross_check(docs: dict[str, dict], ep: Episode | None = None, channel: dict | None = None) -> list[dict]:
    P = []

    def err(file, msg):
        P.append({"level": "error", "file": file, "msg": msg})

    def warn(file, msg):
        P.append({"level": "warn", "file": file, "msg": msg})

    f, media, script, shots = (docs.get(k) for k in ("findings", "media", "script", "shotlist"))
    facts = {x["id"]: x for x in (f or {}).get("facts", [])}
    media_ids = {m["id"] for m in (media or {}).get("items", [])}

    if f:
        src = {s["id"] for s in f.get("sources", [])}
        calcs = {c["id"] for c in f.get("calculations", [])}
        for x in f.get("facts", []):
            for sid in x.get("source_ids", []):
                if sid not in src:
                    err("findings", f"fact {x['id']} cites unknown source {sid}")
        for c in f.get("conclusions", []):
            for b in c.get("based_on", []):
                if b not in facts and b not in calcs:
                    err("findings", f"conclusion {c['id']} is based on unknown {b}")
        if not any(s.get("kind") in ("primary", "data") for s in f.get("sources", [])):
            warn("findings", "no primary or data source: the episode would only retell others")
        if not f.get("calculations"):
            warn("findings", "no own calculation: add at least one 'our measurement'")

    if media and ep:
        for m in media.get("items", []):
            if not (ep.folder / "02_research" / m["path"]).exists() and not (ep.folder / m["path"]).exists():
                warn("media", f"{m['id']}: file {m['path']} not found")

    if f:
        for x in f.get("facts", []):
            if x.get("tier") == "C" and x["status"] == "verified":
                err("findings", f"fact {x['id']} is tier C (an estimate) and cannot be 'verified'")

    numbers_rule = bool(((channel or {}).get("script") or {}).get("numbers_need_facts"))
    if script:
        if (script.get("meta") or {}).get("draft"):
            warn("script", "script is a tool draft (meta.draft): rewrite every line before the script gate")
        synthetic = sorted({fid for l in script.get("lines", []) for fid in l.get("fact_ids", [])
                            if facts.get(fid, {}).get("origin") == "synthetic"})
        if synthetic:
            warn("script", f"script cites synthetic test data ({', '.join(synthetic[:3])}"
                           f"{'...' if len(synthetic) > 3 else ''}): internal only, never publish")
        for l in script.get("lines", []):
            cited = [facts[i] for i in l.get("fact_ids", []) if i in facts]
            c_facts = [x["id"] for x in cited if x.get("tier") == "C"]
            if c_facts and not _HEDGE.search(l["text"]):
                err("script", f"line {l['id']} cites tier C fact {', '.join(c_facts)} (an estimate) but does not "
                              "hedge: say 'about', 'roughly', 'between ... and ...'")
            if numbers_rule:
                for tok in untraced_numbers(l["text"], cited):
                    err("script", f"line {l['id']}: number {tok} is not in the facts it cites "
                                  f"({', '.join(l.get('fact_ids', [])) or 'none'}): cite the fact or drop the number")
    if script:
        ids = [l["id"] for l in script.get("lines", [])]
        if len(ids) != len(set(ids)):
            err("script", "duplicate line ids")
        loops = {l["id"] for l in script["lines"] if l.get("hook") == "open_loop"}
        closed = {l.get("closes_loop") for l in script["lines"] if l.get("closes_loop")}
        for lid in sorted(loops - closed):
            warn("script", f"open loop {lid} is never paid off")
        for l in script["lines"]:
            for fid in l.get("fact_ids", []):
                if f is not None and fid not in facts:
                    err("script", f"line {l['id']} uses unknown fact {fid}")
                elif fid in facts and facts[fid]["status"] in ("disputed", "rejected"):
                    err("script", f"line {l['id']} states fact {fid} which is {facts[fid]['status']}")
                elif fid in facts and facts[fid]["status"] == "likely" and facts[fid].get("tier") != "C":
                    warn("script", f"line {l['id']} uses 'likely' fact {fid}: wording must hedge")
            for mid in l.get("media_ids", []):
                if media is not None and mid not in media_ids:
                    err("script", f"line {l['id']} wants unknown media {mid}")
        if not script["lines"] or script["lines"][0].get("hook") != "cold_open":
            warn("script", "first line is not marked as cold_open")

    if shots:
        allowed = scenes.allowed_for(channel or {})
        line_ids = {l["id"] for l in (script or {}).get("lines", [])}
        lines_by_id = {l["id"]: l for l in (script or {}).get("lines", [])}
        measured = {x["measure"]["id"] for x in (f or {}).get("facts", []) if isinstance(x.get("measure"), dict)}
        covered = set()
        for s in shots.get("shots", []):
            st = s["scene_type"]
            if st not in scenes.LIBRARY:
                err("shotlist", f"shot {s['id']}: unknown scene type {st}")
            elif st not in allowed:
                err("shotlist", f"shot {s['id']}: scene type {st} not allowed for this channel")
            elif scenes.LIBRARY[st].needs_media and not s.get("media_ids"):
                err("shotlist", f"shot {s['id']}: {st} needs media_ids")
            elif scenes.LIBRARY[st].static_risk and not s.get("motion"):
                warn("shotlist", f"shot {s['id']}: {st} tends to look frozen, describe its motion")
            for mid in s.get("media_ids", []):
                if media is not None and mid not in media_ids:
                    err("shotlist", f"shot {s['id']}: unknown media {mid}")
            for lid in s.get("line_ids", []):
                if script is not None and lid not in line_ids:
                    err("shotlist", f"shot {s['id']}: unknown line {lid}")
                covered.add(lid)
            if st in scenes.LIBRARY and scenes.LIBRARY[st].register != scenes.BLUEPRINT and not s.get("source_line"):
                err("shotlist", f"shot {s['id']}: archival or illustration shot without source_line")
            if scenes.is_sport(st):
                _check_sport_shot(s, media, f, measured, err, warn)
            if numbers_rule:
                cited = [facts[i] for l in s.get("line_ids", []) for i in lines_by_id.get(l, {}).get("fact_ids", [])
                         if i in facts]
                texts = list(s.get("on_screen_text") or []) + [(s.get("params") or {}).get("caption") or ""]
                for tok in untraced_numbers(" / ".join(texts), cited):
                    err("shotlist", f"shot {s['id']}: on-screen number {tok} is not in the facts its lines cite")
        for lid in sorted(line_ids - covered):
            err("shotlist", f"line {lid} has no shot")
    return P


def _numbers(text: str) -> list[str]:
    return _NUMBER.findall(_JERSEY.sub(" ", text))


def _as_float(tok: str) -> float:
    return float(tok.replace(",", "."))


def untraced_numbers(text: str, cited: list[dict]) -> list[str]:
    """Numbers in `text` that no cited fact backs: not written in its display, spoken form or text, and not inside
    its interval with at most its decimals. Shirt numbers (#9) are labels and are skipped."""
    known: set[float] = set()
    ranges = []
    for x in cited:
        for field in ("display", "say", "text"):
            known.update(_as_float(t) for t in _numbers(str(x.get(field) or "")))
        if x.get("value") is not None and isinstance(x["value"], (int, float)):
            known.add(float(x["value"]))
        iv = x.get("interval")
        if iv:
            ranges.append((float(iv["lo"]), float(iv["hi"]), int(iv.get("decimals", 0))))
    out = []
    for tok in _numbers(text):
        v = _as_float(tok)
        dec = len(tok.replace(",", ".").partition(".")[2])
        if v in known or any(lo - 1e-9 <= v <= hi + 1e-9 and dec <= d for lo, hi, d in ranges):
            continue
        out.append(tok)
    return out


def _check_sport_shot(s: dict, media: dict | None, findings: dict | None, measured: set[str], err, warn) -> None:
    """A sport shot draws from a data bundle (a media item of kind data); its overlays name measures the findings hold."""
    items = {m["id"]: m for m in (media or {}).get("items", [])}
    if media is not None and not any(items.get(mid, {}).get("kind") == "data" for mid in s.get("media_ids", [])):
        err("shotlist", f"shot {s['id']}: {s['scene_type']} needs a data bundle in media_ids (media kind 'data')")
    if findings is not None and measured:
        for ov in (s.get("params") or {}).get("overlays") or []:
            if ov.get("measure") and ov["measure"] not in measured:
                warn("shotlist", f"shot {s['id']}: overlay measure {ov['measure']} is not in the findings, "
                                 "so no tier or source was checked for it")
