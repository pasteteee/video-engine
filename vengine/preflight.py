"""Publish preconditions: what must hold before rs-publisher uploads an episode.

Built-in checks for every channel: `validate` has no errors, the script is not a tool draft, and the script cites
no synthetic test data. Then the channel's own `publish.preconditions` run as commands (no shell); `{episode}` is
replaced by the episode folder and `{engine}` by the channel's `sport.engine` path. For sportlab that is the
sport-video-engine license gate, `python -m sengine validate <overlay plan> --target monetized`, which also refuses
synthetic numbers. Any failure blocks the upload.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from . import contracts
from .episode import ROOT, Episode


def _engine(channel: dict) -> str:
    eng = (channel.get("sport") or {}).get("engine") or ""
    if not eng:
        return ""
    p = Path(eng)
    return str(p if p.is_absolute() else (ROOT / p).resolve())


def run(ep: Episode, timeout_s: float = 600) -> list[dict]:
    ch = ep.channel or {}
    probs: list[dict] = []

    def add(level, file, msg):
        probs.append({"level": level, "file": file, "msg": msg})

    errs = [p for p in contracts.validate_episode(ep, ch) if p["level"] == "error"]
    if errs:
        add("error", "validate", f"{len(errs)} validation errors, first: {errs[0]['file']}: {errs[0]['msg']}")
    script_p = ep.path("03_script/script.json")
    if script_p.exists():
        script = json.loads(script_p.read_text(encoding="utf-8"))
        if (script.get("meta") or {}).get("draft"):
            add("error", "script", "the script is a tool draft (meta.draft): it was never rewritten and approved")
        findings_p = ep.path("02_research/findings.json")
        facts = {}
        if findings_p.exists():
            facts = {x["id"]: x for x in json.loads(findings_p.read_text(encoding="utf-8")).get("facts", [])}
        synth = sorted({i for l in script.get("lines", []) for i in l.get("fact_ids", [])
                        if facts.get(i, {}).get("origin") == "synthetic"})
        if synth:
            add("error", "script", f"the script cites synthetic test data ({', '.join(synth[:3])}): never publish it")

    engine = _engine(ch)
    for pc in (ch.get("publish") or {}).get("preconditions", []):
        cmd = [c.replace("{episode}", str(ep.folder.resolve())).replace("{engine}", engine) for c in pc["cmd"]]
        if cmd[0] == "python":
            cmd[0] = sys.executable
        cwd = (pc.get("cwd") or "").replace("{engine}", engine) or None
        try:
            r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout_s)
        except (OSError, subprocess.TimeoutExpired) as e:
            add("error", pc["id"], f"could not run {' '.join(cmd)}: {e}")
            continue
        if r.returncode != 0:
            tail = [x for x in (r.stdout + r.stderr).strip().splitlines() if x.strip()][-3:]
            add("error", pc["id"], f"failed ({pc.get('why', 'precondition')}): {' | '.join(tail)}")
    return probs
