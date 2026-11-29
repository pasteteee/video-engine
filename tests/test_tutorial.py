"""vengine.yarn.tutorial: crochet lessons (lesson clock, captions, tools plug-in).  Needs numba, scipy and amikit."""
import os

import numpy as np
import pytest

pytest.importorskip("numba")
pytest.importorskip("scipy")

AMIKIT = os.environ.get("AMIKIT", "/home/user")
pytestmark = pytest.mark.skipif(not os.path.isdir(os.path.join(AMIKIT, "amikit")),
                                reason="amikit not found (set AMIKIT)")


def test_shapes_have_the_circle_calculator_counts():
    from vengine.yarn.tutorial import round_ops, shape_spec
    c = lambda shape: [r["n"] for r in round_ops(shape_spec(shape)["parts"][0]["rounds"])]
    # amigurumi.ai circle calculator, DK: ball 4 cm, tube 1.5 x 4 cm, circle 3 cm
    assert c("ball") == [6, 12, 18, 24, 30, 36, 36, 36, 36, 36, 36, 30, 24, 18, 12, 6]
    assert c("tube") == [6, 12] + [12] * 10
    assert c("circle") == [6, 12, 18, 24]
    assert c("ear")[:3] == [6, 12, 18]


def test_round_text_reads_like_a_pattern():
    from vengine.yarn.tutorial import round_ops, round_text
    rd = round_ops(["mr 6", "inc 6 to 18", "even 1", "dec 6 to 6"])
    assert round_text(1, rd[0]) == "6 sc in a magic ring"
    assert round_text(2, rd[1]) == "inc x6 = 12"
    assert round_text(3, rd[2]) == "(1 sc, inc) x6 = 18"
    assert round_text(4, rd[3]) == "18 sc = 18"
    assert round_text(5, rd[4]).startswith("(") and round_text(5, rd[4]).endswith("= 12")


def test_every_lesson_has_a_clock_that_only_goes_forward():
    from vengine.yarn.tutorial import LESSONS, round_ops, shape_spec, timeline
    for name, L in LESSONS.items():
        rounds = round_ops(shape_spec(L["shape"])["parts"][0]["rounds"])
        segs, total, cum = timeline(L, rounds)
        assert segs[0]["t0"] == 0 and 10 < segs[-1]["t1"] < 60, name
        for a, b in zip(segs[:-1], segs[1:]):
            assert a["t1"] == b["t0"] and a["s1"] == b["s0"] and b["s1"] >= b["s0"], name
        for sg in segs:
            if sg["hook"] and sg["kind"] == "work":
                assert not sg["fast"], f"{name}: the hook works only in real-time steps"
        assert segs[-1]["s1"] <= total


@pytest.fixture(scope="module")
def lesson():
    from vengine.yarn.tutorial import Lesson
    return Lesson("decrease", (90, 160), ss=1, mblur=1)


def test_lesson_stitches_map_to_the_yarn(lesson):
    g = lesson
    st = g._node_starts()
    assert st[0] == 0 and st[-1] == g.NY and np.all(np.diff(st) >= 0)
    n = [f["n"] for f in g.plan]
    assert np.all(np.diff(n) >= 0)                                    # yarn is only ever added
    # the decrease step is worked on round 12, on a dec stitch, at a crocheter's speed
    sg = next(s for s in g.segs if s.get("moves") == "dec")
    assert sg["rate"] < 0.5
    k = int((sg["t0"] + sg["t1"]) / 2 * 30)
    c = g.caption(k)
    assert c["round"] == 12 and c["op"] == "dec" and c["moves"][0] == "Front loops"
    assert "{" not in c["text"] and "dec" in g.caption(int(g.segs[2]["t0"] * 30 + 3))["text"]


def test_hook_only_in_hook_steps_and_tools_plug_in(lesson):
    g = lesson
    ff = int(g.segs[0]["t1"] * 15)                                     # middle of the time-lapse
    assert g.tool_capsules(ff / 30) is None
    k = int((g.segs[2]["t0"] + g.segs[2]["t1"]) / 2 * 30)
    rows = g.tool_capsules(k / 30)
    assert rows is not None and rows.shape[1] == 9

    class Dummy:                                                       # e.g. a HandsRig: capsules(t) -> rows
        def capsules(self, t):
            return np.array([[0, 0, 0, 1, 1, 1, 2.0, g.tool_pal - 1, 6]], float)
    g.tools.append(Dummy())
    try:
        assert len(g.tool_capsules(k / 30)) == len(rows) + 1
        assert len(g.tool_capsules(ff / 30)) == 1
    finally:
        g.tools.pop()


def test_magic_ring_loop_closes(tmp_path):
    from vengine.yarn.tutorial import Lesson, RingLoop
    g = Lesson("magic-ring", (90, 160), ss=1, mblur=1)
    ring = next(t for t in g.tools if isinstance(t, RingLoop))
    assert ring.r[0] > 4.0 and ring.r[-1] < 1.0
    im = g.frame(int(g.segs[3]["t0"] * 30) + 20)
    assert im.shape == (160, 90, 3)


def test_cli_still_writes_lesson_json(tmp_path):
    import json
    from vengine.yarn.tutorial import main
    assert main(["list"]) == 0
    assert main(["flat-circle", str(tmp_path), "--size", "90x160", "--ss", "1", "--mblur", "1", "--still", "1,20"]) == 0
    meta = json.loads((tmp_path / "lesson.json").read_text())
    assert meta["frames"] == len(meta["captions"]) and (tmp_path / "still.jpg").exists()
    assert meta["rounds"][2] == "(1 sc, inc) x6 = 18"
