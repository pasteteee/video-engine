"""Cartoon-character crochet style ("ildikko" look), as a style next to the site's cute one.

What makes the look (studied from free patterns and photos of that designer's toys):
- Eyes are crocheted white eyeballs (a small stuffed ball, ~8-9 sc around) standing out of the head, the two
  touching, each with a small black safety eye (6 mm) low and toward the nose, and a skin-coloured eyelid (the eye
  socket worked over the ball) covering the top third: a sleepy, sly, very expressive look.
- Oversized heads, big snouts (chain-oval muzzles), long bendy limbs (thin tubes, often wired), big feet.
- Mercerised cotton, 3 mm hook: small tight sc with crisp V stitches and a slight sheen, saturated colours.
- A clean white studio photo with soft shadows.

`expand(spec)` turns a style spec's `googly_eyes` entries into plain amikit parts (eyeball, lid colour zone,
lid rim, pupil), so any toy can get these eyes; `STYLE` holds the material and studio settings used by ami3d and
lookdev when STYLE=ildikko.

A googly_eyes entry:
  {"on": "head", "at": {"round": 7, "az": 22}, "dir": [0.35, 0.35, 1], "size": 18, "lid": 0.38, "tilt": 0,
   "pupil_mm": 6, "gaze": [25, -0.5], "skin": "tan", "rim": true, "sink": 5}
size = eyeball height in mm (the ball's rounds follow it), lid = share of the eye's height the lid covers
(0 open .. 0.9 nearly shut), tilt = lid slant in degrees (+: lower toward the outside, a sad/sly look;
-: lower toward the nose, angry), gaze = [az degrees toward the nose, rounds down] of the pupil.
"""
import copy
import math

STYLE = {
    'ildikko': dict(
        # cotton: tight, crisp V stitches with a slight sheen, colours clean and bright
        yarn=dict(YARN_BUMP=1.1, YARN_DIST=0.0026, YARN_AO=0.9, YARN_SHEEN=0.22, YARN_SAT=1.3),
        rough=0.72, subsurface=0.04,
        # black safety eyes read black in a white studio: less mirror, one soft catchlight
        eye_rough=0.22, eye_coat=0.35, eye_spec=0.2,
        studio='white',
        look='AgX - Medium High Contrast',
    ),
}


def _ball_rounds(size_mm, stitch_mm, round_mm):
    """Rounds of a slightly tall crocheted ball whose height is about size_mm."""
    circ = math.pi * size_mm * 0.92
    mx = max(9, int(round(circ / stitch_mm / 3.0)) * 3)
    steps, n = ['mr 6'], 6
    while n < mx:
        n = min(mx, n + 6 if n + 6 <= mx else mx)
        steps.append(str(n))
    even = max(1, int(round(size_mm * 0.38 / round_mm)))
    steps.append(f'even {even}')
    down = []
    m = mx
    while m > 6:
        m = max(6, m - 6)
        down.append(str(m))
    return steps + down


def expand(spec):
    sp = copy.deepcopy(spec)
    ge = sp.pop('googly_eyes', None)
    if not ge:
        return sp
    y = sp.get('yarn', {})
    st, rd = y.get('stitch_mm', 4.0), y.get('round_mm', 3.6)
    sp.setdefault('colours', {}).setdefault('eyewhite', '#f7f5ef')
    for k, e in enumerate(ge if isinstance(ge, list) else [ge]):
        pid = e.get('id', 'eyeball' if k == 0 else f'eyeball{k}')
        rounds = e.get('rounds') or _ball_rounds(e.get('size', 18), st, rd)
        # expand to know the polar angle of every round
        counts = []
        for s in rounds:
            w = s.split()
            if w[0] == 'mr':
                counts.append(int(w[1]))
            elif w[0] == 'even':
                counts += [counts[-1]] * int(w[1])
            else:
                counts.append(int(w[0]))
        nr = len(counts)
        # polar angle of round r from the front pole, by arc length (round heights are equal)
        th = [math.pi * (r - 0.5) / nr for r in range(1, nr + 1)]
        lid = float(e.get('lid', 0.38))
        tilt = float(e.get('tilt', 0.0))
        c = 1 - 2 * lid                       # lid edge height in units of the ball radius (front view)
        part = dict(id=pid, name_en='eyeball', name_ru='глазное яблоко', rounds=rounds, colour='eyewhite',
                    end='closed', stuff='firm')
        zones = []
        if lid > 0.02:
            arm = []
            for r in range(1, nr + 1):
                sn = math.sin(th[r - 1])
                if sn > c + 1e-3:
                    arm.append((r, math.degrees(math.acos(max(-1.0, min(1.0, c / sn))))))
            if arm:
                r0 = arm[0][0] - 0.5
                # az stays contiguous around the top (no wrap through the back: polygon edges are straight in az)
                poly = [[r0, tilt]] + [[r, tilt + w] for r, w in arm] + [[nr + 0.5, tilt]] + \
                       [[r, tilt - w] for r, w in reversed(arm)]
                # a lid at az 0 = the top of a forward-pointing piece
                zones.append({'shape': poly, 'colour': e['skin']})
                if e.get('rim', True):
                    eq = [p for p in arm if th[p[0] - 1] <= math.pi * 0.62]
                    pts = [[r, tilt - w] for r, w in reversed(eq)] + [[r0 + 0.2, tilt]] + [[r, tilt + w] for r, w in eq]
                    sp.setdefault('face', []).append(
                        {'type': 'strap', 'on': pid, 'points': pts, 'colour': e['skin'],
                         'thickness_mm': e.get('rim_mm', st * 0.75), 'mirror': e.get('mirror', True),
                         'id': f'{pid}_lid'})
        if zones:
            part['colours'] = zones
        sp['parts'].append(part)
        ent = {'part': pid, 'on': e['on'], 'at': e['at'], 'attach': 'end', 'dir': e.get('dir', [0.3, 0.3, 1]),
               'mirror': e.get('mirror', True), 'sink': e.get('sink', 4)}
        if 'roll' in e:
            ent['roll'] = e['roll']
        # after the host part's entry
        idx = max(i for i, a in enumerate(sp['assembly']) if a['part'] == e['on'] or a.get('name') == e['on'])
        sp['assembly'].insert(idx + 1, ent)
        g = e.get('gaze', [20, -0.4])
        pr = max(1.2, 1.0 + (1 - lid) * 1.6 + g[1])
        sp.setdefault('face', []).append(
            {'type': 'safety_eye', 'on': pid, 'at': {'round': pr, 'az': 180 + g[0]},
             'size_mm': e.get('pupil_mm', 6), 'mirror': e.get('mirror', True), 'sink': 0.35,
             'highlight': e.get('highlight', 0.7), 'id': f'{pid}_pupil'})
    return sp
