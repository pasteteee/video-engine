"""Sport format (sportlab): scene mirror, presets, tier and number rules, structure comparison, preflight."""
import copy
import json
from pathlib import Path

import pytest

from vengine import contracts, presets, scenes, variety
from vengine.cli import main
from vengine.episode import ROOT, Episode, load_channel

CH = load_channel("sportlab")
FX = Path(__file__).resolve().parent / "fixtures" / "sport"
SENGINE_VOCAB = ROOT.parent / "sport-video-engine" / "sengine" / "vocab.json"
SPORT_TYPES = ["sport.board2d", "sport.compare", "sport.footage", "sport.pitch3d", "sport.race", "sport.stat",
               "sport.timeline", "sport.xray"]


def load(ep, rel):
    return json.loads((FX / ep / rel).read_text(encoding="utf-8"))


def docs(ep):
    return {"findings": load(ep, "02_research/findings.json"), "media": load(ep, "02_research/media.json"),
            "script": load(ep, "03_script/script.json"), "shotlist": load(ep, "04_shots/shotlist.json")}


def errors(probs):
    return [p["msg"] for p in probs if p["level"] == "error"]


# ---------------------------------------------------------------- scenes, profile, presets

def test_sport_scene_types_mirror_sengine():
    assert sorted(n for n in scenes.LIBRARY if scenes.is_sport(n)) == SPORT_TYPES
    if SENGINE_VOCAB.exists():
        assert sorted(json.loads(SENGINE_VOCAB.read_text())["scene_types"]) == SPORT_TYPES
    for n in SPORT_TYPES:
        st = scenes.get(n)
        assert st.needs_media and len(st.variants) >= 2


def test_sportlab_profile_and_its_presets_are_valid():
    assert not contracts.validate_obj("channel", CH)
    assert CH["format"] == "sport" and CH["script"]["numbers_need_facts"]
    for name in CH["presets"]:
        assert not presets.validate_preset(presets.load(name)), name


def test_preset_check_passes_the_drafts():
    for ep in ("decoy_run", "the_finish", "top_speed_short"):
        sl = load(ep, "04_shots/shotlist.json")
        res = presets.check(sl, sl["preset"], CH)
        assert res["ok"], (ep, res["problems"])


def _t1():
    return load("decoy_run", "04_shots/shotlist.json")


@pytest.mark.parametrize("mutate, expect", [
    (lambda sl: sl["shots"].pop(1), "block question appears 0"),
    (lambda sl: sl["shots"].insert(0, sl["shots"].pop(1)), "must open with cold_open"),
    (lambda sl: next(s for s in sl["shots"] if s["params"]["beat"] == "slow")["params"]["playback"][0].update(speed=1.0),
     "speed must stay in 0.2-0.6x"),
    (lambda sl: next(s for s in sl["shots"] if s["params"]["beat"] == "slow").update(transition_in="cut"),
     "transition_in must be rewind"),
    (lambda sl: next(s for s in sl["shots"] if s["params"]["beat"] == "freeze" and s["block"] == "chapter")["params"]
     ["overlays"][0]["params"].update(items=[{"text": t, "entity": "home_2"} for t in "abcd"]), "4 callouts, need 1-3"),
    (lambda sl: [s.update(chapter=1) for s in sl["shots"] if s.get("chapter")], "block chapter appears 1 chapters"),
])
def test_preset_check_catches_broken_skeletons(mutate, expect):
    sl = _t1()
    mutate(sl)
    res = presets.check(sl, "sport_T1", CH)
    assert not res["ok"]
    assert any(expect in p["msg"] for p in res["problems"]), res["problems"]


def test_preset_check_needs_a_number_per_chapter_and_by_20_s():
    sl = _t1()
    for s in sl["shots"]:
        s["params"]["overlays"] = [o for o in s["params"].get("overlays", []) if not o.get("measure")]
    msgs = " | ".join(p["msg"] for p in presets.check(sl, "sport_T1", CH)["problems"])
    assert "chapter 1: no number on screen" in msgs and "main number shows at never" in msgs


def test_t8_loop_must_close_on_the_first_frame():
    sl = load("top_speed_short", "04_shots/shotlist.json")
    assert presets.check(sl, "sport_T8", CH)["ok"]
    sl["shots"][-1]["params"]["playback"][0]["src"] = [6.0, 7.5]
    msgs = " ".join(p["msg"] for p in presets.check(sl, "sport_T8", CH)["problems"])
    assert "loop:" in msgs and "must meet" in msgs


# ---------------------------------------------------------------- tiers and numbers

def test_draft_episodes_validate_with_only_expected_warnings():
    for ep in ("decoy_run", "the_finish", "top_speed_short"):
        probs = contracts.cross_check(docs(ep), None, CH)
        assert not errors(probs), (ep, errors(probs))
        warns = " ".join(p["msg"] for p in probs)
        assert "tool draft" in warns and "synthetic test data" in warns


def _line(text, fact_ids):
    d = docs("the_finish")
    d["script"]["lines"][0].update(text=text, fact_ids=fact_ids)
    return contracts.cross_check(d, None, CH)


def test_tier_c_lines_must_hedge():
    assert any("does not hedge" in m for m in errors(_line("Shot speed: 87 km/h.", ["f_m_shot_speed"])))
    assert not errors(_line("Shot speed: about 87 km/h.", ["f_m_shot_speed"]))
    assert not errors(_line("Somewhere between 79 and 95 km/h.", ["f_m_shot_speed"]))


def test_numbers_must_come_from_cited_facts():
    assert any("number 33" in m for m in errors(_line("He hit 33 km/h.", ["f_m_peak_speed_rb"])))
    assert any("number 32" in m for m in errors(_line("He hit 32 km/h.", [])))
    assert not errors(_line("#2 hit 32 km/h.", ["f_m_peak_speed_rb"]))        # shirt numbers are labels
    assert not errors(_line("About 90 km/h.", ["f_m_shot_speed"]))           # rounding inside the C range
    assert errors(_line("About 87.4 km/h.", ["f_m_shot_speed"]))             # more decimals than measured
    rs = load_channel("realstory")                                          # the rule is per channel
    d = docs("the_finish")
    d["script"]["lines"][0].update(text="He hit 33 km/h.", fact_ids=["f_m_peak_speed_rb"])
    assert not [m for m in errors(contracts.cross_check(d, None, rs)) if "number 33" in m]


def test_on_screen_numbers_need_facts_and_sport_shots_need_a_bundle():
    d = docs("decoy_run")
    q = next(s for s in d["shotlist"]["shots"] if s["block"] == "question")
    q["on_screen_text"] = ["6 passes"]
    sport = next(s for s in d["shotlist"]["shots"] if scenes.is_sport(s["scene_type"]))
    d["media"]["items"].append({"id": "p1", "path": "media/x.jpg", "kind": "photo", "license": "own", "shows": "x"})
    sport["media_ids"] = ["p1"]
    msgs = errors(contracts.cross_check(d, None, CH))
    assert any("on-screen number 6" in m for m in msgs)
    assert any("needs a data bundle" in m for m in msgs)


def test_tier_c_fact_cannot_be_verified():
    d = docs("the_finish")
    next(x for x in d["findings"]["facts"] if x.get("tier") == "C")["status"] = "verified"
    assert any("cannot be 'verified'" in m for m in errors(contracts.cross_check(d, None, CH)))


# ---------------------------------------------------------------- two episodes against each other

def test_two_episodes_from_one_preset_differ_in_structure():
    a, b = load("decoy_run", "04_shots/shotlist.json"), load("the_finish", "04_shots/shotlist.json")
    res = variety.compare(a, b, CH)
    assert res["ok"], res
    st = res["stats"]
    assert st["chapters"] == [3, 2] and st["order_distance"] >= 0.25 and st["mix_distance"] >= 0.2
    same = variety.compare(a, copy.deepcopy(a), CH)
    assert not same["ok"] and same["stats"]["order_distance"] == 0


def test_variety_runs_the_preset_and_cli_compares(capsys):
    for ep in ("decoy_run", "the_finish", "top_speed_short"):
        sl = load(ep, "04_shots/shotlist.json")
        res = variety.check(sl, CH)
        assert res["ok"], (ep, res["problems"])
        assert res["stats"]["preset"]["preset"] == sl["preset"]
    a, b = FX / "decoy_run/04_shots/shotlist.json", FX / "the_finish/04_shots/shotlist.json"
    assert main(["variety", str(a), "--channel", "sportlab", "--against", str(b)]) == 0
    assert '"chapters": [3, 2]' in capsys.readouterr().out
    assert main(["variety", str(a), "--channel", "sportlab", "--against", str(a)]) == 1


# ---------------------------------------------------------------- format and preflight

def test_sport_format_stages(tmp_path):
    ep = Episode.init(tmp_path / "ep", "sportlab", "ep", "sport")
    assert (ep.folder / "02_research/bundles").is_dir()
    st = ep.status()
    assert [r["stage"] for r in st["stages"]][:5] == ["topic", "analysis", "script", "shots", "overlay"]
    assert st["stages"][1]["agent"] == "rs-sport-analyst"


def test_preflight_blocks_drafts_synthetic_data_and_failed_gates(tmp_path, monkeypatch):
    import shutil

    from vengine import preflight
    shutil.copytree(FX / "top_speed_short", tmp_path / "ep")
    ch = copy.deepcopy(CH)
    ch["publish"]["preconditions"] = [{"id": "gate", "cmd": ["python", "-c", "import sys; sys.exit(3)"], "why": "test"}]
    monkeypatch.setattr(Episode, "channel", property(lambda self: ch))
    probs = preflight.run(Episode(tmp_path / "ep"))
    msgs = " | ".join(p["msg"] for p in probs)
    assert "tool draft" in msgs and "synthetic test data" in msgs
    assert any(p["file"] == "gate" and "failed (test)" in p["msg"] for p in probs)
