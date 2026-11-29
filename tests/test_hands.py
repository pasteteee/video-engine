"""Hands rig: a hand reaches its fingertip targets, the rows are valid skin capsules, and the rig plugs into Grow."""
import json
import os

import numpy as np
import pytest

from vengine.yarn import hands as H


def test_chain_reaches_target_and_poses_by_angle():
    tgt = np.array([-22.0, 128.0, -36.0])
    pts = H._chain(H.MCP['middle'], tgt, H.SEG['middle'], (0.0, 1.0, 0.0))
    assert np.linalg.norm(pts[-1] - tgt) < 0.5
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    assert np.allclose(seg, H.SEG['middle'], atol=1e-6)          # bones keep their length
    fist = H._chain(H.MCP['ring'], {'a': 1.0, 'c': 1.3}, H.SEG['ring'], (0.0, 1.0, 0.0))
    assert fist[-1][2] < -20.0                                   # a curled finger ends under the palm


def test_hand_rows_mirror_and_groups():
    rig = H.HandsRig.__new__(H.HandsRig)
    rig.grip = 'knife'
    rig._pose_hands()
    r_rows, l_rows = rig.R_hook.local_rows(), rig.L_yarn.local_rows()
    assert len(r_rows) == len(l_rows) > 40
    groups = {gp for *_, gp in r_rows}
    assert groups == {0, 1, 2, 3, 4, 5, 6, 7}                    # 7: the skin creases over the joints
    # the yarn hand is a left hand: the thumb on the other side
    assert rig.R_hook.point('thumb', 3)[0] < 0 < rig.L_yarn.point('thumb', 3)[0]
    out = H._place(r_rows, np.eye(3), np.zeros(3), 10)
    assert all(7.0 <= row[8] < 8.0 and row[6] > 0 for row in out)


def test_sag_is_zero_when_taut_and_shallow_with_slack():
    p0, p1 = np.zeros(3), np.array([30.0, 0.0, 0.0])
    down = np.array([0.0, -1.0, 0.0])
    taut = np.array(H._sag_path(p0, p1, 30.0, down))
    assert np.abs(taut[:, 1]).max() < 1e-9
    slack = np.array(H._sag_path(p0, p1, 31.0, down))
    assert 2.0 < -slack[:, 1].min() < 4.0                        # sqrt(3*30*1/8) = 3.35 mm


@pytest.mark.skipif(not os.path.isdir(os.path.join(os.environ.get('AMIKIT', '/home/user'), 'amikit')),
                    reason='needs amikit')
def test_grow_with_hands_draws_skin(tmp_path):
    from vengine.yarn.grow import Grow
    from vengine.yarn.tutorial import shape_spec
    spec = shape_spec('circle')
    g = Grow(spec, (90, 160), dur=4, reveal=0.5, ss=1, hook=True, per_stitch=True, hands='knife')
    rows = g.tool_capsules(2.0)
    assert rows is not None and (np.floor(rows[:, 8]) == 7).sum() > 60
    assert (rows[:, 8] == 5).any()                               # the hook is still drawn
    img = g._draw(2.0)
    assert img.shape == (160, 90, 3)


def test_stitch_cycle_moves_the_hook_and_the_loops():
    """One sc on the hook: in, yarn over, pull up (2 loops), yarn over, pull through (the old loops slide off)."""
    from vengine.yarn.hook import STITCH_MOVES, stitch_move
    from vengine.yarn.tutorial import Lesson
    assert [m for _, m in STITCH_MOVES][:5] == ['insert', 'yarn over', 'pull up', 'yarn over', 'pull through']
    assert stitch_move(0.0) == (0, 0.0) and stitch_move(0.999)[0] == len(STITCH_MOVES) - 1
    g = Lesson('first-sc', (90, 160), ss=1, mblur=1)
    sg = next(s for s in g.segs if s.get('moves') and not s['fast'])
    per = 1.0 / sg['rate']
    t0 = sg['t0'] + 0.001

    def pose(u):
        S = g.rig.state(t0 + u * per)
        return dict(tip=S['P']['tip'], roll=S['P']['roll'], loops=sum(1 for l in S['loops'] if l['w'] > 0.5))
    rest, inside, pulled, thru = pose(0.0), pose(0.17), pose(0.49), pose(0.85)
    assert np.linalg.norm(inside['tip'] - rest['tip']) > 2.0          # the hook really goes into the stitch
    assert np.linalg.norm(thru['tip'] - pulled['tip']) > 5.0          # and is drawn back through the loops
    assert pose(0.28)['roll'] > pose(0.17)['roll'] + 0.8                # the throat turns up to the yarn
    assert rest['loops'] == 1 and pulled['loops'] == 2


def test_beginner_lesson_captions_follow_the_hook():
    from vengine.yarn.hook import stitch_move
    from vengine.yarn.tutorial import Lesson
    g = Lesson('first-sc', (90, 160), ss=1, mblur=1)
    assert g.hands is not None and g.spec['yarn']['hook_mm'] == 5.0
    seen = set()
    for k in range(g.NF):
        c = g.caption(k)
        if c.get('moves'):
            ph, _ = stitch_move(g.plan[k]['st'] % 1.0)
            assert c['move'] == min(ph, 4)                         # caption = the hook's own move
            seen.add(c['move'])
    assert seen == {0, 1, 2, 3, 4}
