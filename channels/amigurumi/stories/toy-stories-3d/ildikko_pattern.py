"""Toys described the way a crochet designer's pattern describes them, compiled to an amikit style spec.

Why: the first ildikko generator placed ready-made blobs by hand, so a toy that is built differently (a tall wired
doll with a hat, boots and fingers) came out as a lump. Here a toy is a PATTERN SHEET: every piece is given by its
stitch counts per round (the "(nr)" column of a written pattern), the sheet says where each piece is sewn, and a
POSE says how the wire skeleton inside the limbs is bent. The same sheet in another pose is the same toy acting.

Construction grammar taken from the designer's free patterns and product photos (summarised, no pattern text):
- small toys: "body and head" in one piece, 6 sc ring, +6 per round to 36-42, straight, -6 per round; the nose can
  be crocheted into a round of the head; eyeballs are 8-9 st cups with a 6 mm safety eye, sewn on unstuffed or
  closed, sometimes in a 15-st socket cup; snouts and feet start from a chain oval; flat bits are rows.
- large figures (22-45 cm): head, body, thin limb tubes of 6-9 st over a 2.5-3 mm wire frame (so they hold a
  pose), hands with fingers, big shoes, clothes worked as rings or in the piece's own rounds, hdc/dc for texture,
  9-12 mm eyes on white domes with an embroidered lid line.

    sheet = {...}                      # see ELF below
    spec = figure(sheet, pose='lying')  # an amikit style spec; export_ami.py builds it

Shorthand for rounds: "6 12 18 24x3 18" = ring of 6, then one round per number, "24x3" = three rounds of 24;
"ch6 14 20x2" starts from a chain oval; "ring30 30x3 36" starts from a joined chain (collars, skirts, cuffs);
"blo12" = that round in back loops only; "shells_5_every_4" passes an amikit step through.
"""
import copy
import math

import numpy as np

YARN = {"weight": "sport cotton", "hook_mm": 3.0, "stitch_mm": 3.6, "round_mm": 3.2, "thickness_mm": 1.7}


# ---------------------------------------------------------------------------------------------------------------
# rounds shorthand
# ---------------------------------------------------------------------------------------------------------------
def rounds(counts):
    """'6 12 18x3 12' -> amikit round steps."""
    if isinstance(counts, (list, tuple)):
        return list(counts)
    out, prev = [], None
    for k, tok in enumerate(counts.split()):
        if '_' in tok:
            out.append(tok.replace('_', ' '))
            continue
        rep = 1
        if 'x' in tok:
            tok, rep = tok.split('x')
            rep = int(rep)
        blo = tok.startswith('blo')
        tok = tok[3:] if blo else tok
        if k == 0:
            if tok.startswith('ch'):
                out.append(f'ch {int(tok[2:])}')
                prev = None
            elif tok.startswith('ring'):
                prev = int(tok[4:])
                out.append(f'ring {prev}')
            else:
                prev = int(tok)
                out.append(f'mr {prev}')
            rep -= 1
        else:
            n = int(tok)
            if n == prev and not blo:
                out.append(f'even {rep}')
                rep = 0
            else:
                out.append(('blo ' if blo else '') + str(n))
                prev = n
                rep -= 1
        if rep > 0:
            out.append(f'even {rep}')
    return out


def n_rounds(steps):
    k = 0
    for s in steps:
        w = s.split()
        k += int(w[1]) if w[0] == 'even' else 1
    return k


def last_count(steps):
    n = 0
    for s in steps:
        w = s.split()
        if w[0] in ('mr', 'ring', 'blo'):
            n = int(w[1])
        elif w[0].isdigit():
            n = int(w[0])
    return n


# ---------------------------------------------------------------------------------------------------------------
# wire skeleton: segment directions -> a chain of bends
# ---------------------------------------------------------------------------------------------------------------
def _unit(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-9)


def _rot(axis, ang):
    a = _unit(axis)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * K @ K


def wire(n, d0, joints, over=3.0):
    """The bends of a limb of n rounds sewn by its last round, leaving the body along d0, then turning to each
    joint's direction: joints = [(share of the length from the seam, world direction), ...].
    Returns (bend dict or None, direction of the free tip)."""
    ez = _unit(d0)
    ex = ey = None
    bends = []
    for frac, d in joints:
        d = _unit(d)
        cosang = float(np.clip(ez @ d, -1, 1))
        ang = math.degrees(math.acos(cosang))
        if ang < 4:
            continue
        t = d - (d @ ez) * ez
        if np.linalg.norm(t) < 1e-6:          # straight back: any side will do
            t = np.cross(ez, [0.0, 1.0, 0.0])
        t = _unit(t)
        at = round(n * (1 - frac) + 0.5, 2)
        if ex is None:
            ex, ey = t, np.cross(ez, t)
            bends.append({"deg": round(ang, 1), "at": at, "over": over, "toward": [round(float(x), 4) for x in t]})
        else:
            # the piece's own axis runs from the tip to the seam, so a turn about it is the opposite of a turn
            # about the direction the limb leaves the body
            tw = -math.degrees(math.atan2(float(t @ ey), float(t @ ex)))
            bends.append({"deg": round(ang, 1), "at": at, "over": over, "twist": round(tw, 1)})
        Rm = _rot(np.cross(ez, d), math.radians(ang))
        ex, ey, ez = Rm @ ex, Rm @ ey, d
    if not bends:
        return None, ez
    b = bends[0]
    if len(bends) > 1:
        b["then"] = bends[1:]
    return b, ez


def _mx(v):
    return [-v[0], v[1], v[2]]


# ---------------------------------------------------------------------------------------------------------------
# poses: where the body lies and how the wires are bent. Directions are world vectors for the toy's LEFT side
# (+x; y is up, +z is toward the camera); 'R' overrides are given as they are, otherwise the left is mirrored.
# A limb is [dir at the seam, (share, dir), (share, dir), ...].
# ---------------------------------------------------------------------------------------------------------------
POSES = {
    'stand': dict(
        axis=[0, 1, 0], front=None, head=[0.06, 1, 0.08],
        arm=[[0.9, -0.5, 0.1], (0.12, [0.35, -1, 0.1]), (0.55, [0.2, -1, 0.35])],
        leg=[[0.15, -1, 0], (0.5, [0.08, -1, 0.05])],
        foot=[0.25, 0, 1],
    ),
    'wave': dict(
        axis=[0, 1, 0], front=None, head=[-0.12, 1, 0.1],
        arm=[[0.9, -0.3, 0.1], (0.12, [0.45, -1, 0.15]), (0.55, [-0.1, -0.9, 0.6])],
        arm_R=[[-0.9, 0.3, 0.1], (0.12, [-0.9, 0.55, 0.1]), (0.5, [-0.25, 1, 0.25]), (0.86, [-0.7, 0.7, 0.2])],
        leg=[[0.15, -1, 0], (0.5, [0.1, -1, 0.05])],
        leg_R=[[-0.15, -1, 0], (0.45, [-0.35, -0.9, 0.35]), (0.75, [-0.2, -1, -0.2])],
        foot=[0.3, 0, 1],
    ),
    'sit': dict(
        axis=[0, 1, -0.12], front=None, head=[0.1, 1, 0.12],
        arm=[[0.9, -0.4, 0.1], (0.12, [0.4, -1, 0.2]), (0.55, [-0.35, -0.5, 0.9])],
        leg=[[0.25, -0.2, 1], (0.5, [0.2, -0.9, 0.6])],
        foot=[0.2, 0.3, 1],
    ),
    # on four legs: the body lies along the picture toward the camera's left, 'arm' = front legs, 'leg' = hind legs
    'four': dict(
        axis=[0.5, 0.12, 0.86], front=[0, -1, 0], head=[0.25, 0.75, 0.6], head_front=[0.3, -0.2, 1],
        arm=[[0.25, -1, 0.1], (0.5, [0.1, -1, 0.0])],
        leg=[[0.25, -1, -0.1], (0.5, [0.1, -1, 0.1])],
        foot=[0.5, 0, 0.86],
    ),
    # sitting, one hand at the chin, thinking
    'think': dict(
        axis=[0, 1, -0.1], front=None, head=[0.12, 1, 0.1],
        arm=[[0.9, -0.4, 0.1], (0.12, [0.45, -1, 0.35]), (0.48, [-0.4, 0.9, 0.3])],
        arm_R=[[-0.9, -0.4, 0.1], (0.12, [-0.3, -1, 0.3]), (0.5, [0.9, -0.1, 0.5])],
        leg=[[0.3, -0.15, 1], (0.5, [0.15, -1, 0.3])],
        foot=[0.2, 0.2, 1],
    ),
    # arms thrown up, a monster's "boo"
    'boo': dict(
        axis=[0, 1, 0], front=None, head=[0, 1, 0.05],
        arm=[[1, 0.1, 0.1], (0.15, [0.9, 0.5, 0.2]), (0.55, [0.35, 1, 0.3])],
        arm_R=[[-1, 0.1, 0.1], (0.15, [-0.9, 0.3, 0.3]), (0.55, [-0.7, 0.9, 0.2])],
        leg=[[0.45, -0.35, 1], (0.5, [0.5, -0.8, 0.5])],
        foot=[0.3, 0.4, 1],
    ),
    # on the tummy across the picture, head up and turned to the camera, chin in the left hand, the right forearm on
    # the floor, knees bent with the boots in the air
    'lying': dict(
        axis=[0.86, 0.2, 0.42], front=[0, -1, 0.15], head=[0.1, 1, 0.12], head_front=[0.25, -0.1, 1],
        arm=[[0.6, -0.73, 0.4], (0.52, [-0.5, 0.72, 0.42])],
        arm_R=[[-0.2, -0.7, 0.7], (0.1, [0.1, -0.8, 0.8]), (0.5, [0.95, -0.02, 0.3])],
        leg=[[-0.8, -0.25, -0.2], (0.12, [-1, -0.12, -0.25]), (0.5, [-0.25, 1, -0.1])],
        leg_R=[[-0.8, -0.25, -0.55], (0.12, [-1, -0.12, -0.6]), (0.5, [0.35, 0.9, -0.6])],
        foot=[-1, 0.25, 0],
        foot_R=[-1, 0.5, 0.7],
    ),
}


# ---------------------------------------------------------------------------------------------------------------
# the figure builder
# ---------------------------------------------------------------------------------------------------------------
def figure(sheet, pose='stand'):
    """A pattern sheet + a pose -> an amikit style spec (plain parts, assembly and face)."""
    sh = copy.deepcopy(sheet)
    P = POSES[pose] if isinstance(pose, str) else pose
    col = dict(sh['colours'])
    col.setdefault('eyewhite', '#ffffff')
    col.setdefault('dark', '#1c1718')
    parts, asm, face = [], [], []

    def part(pid, counts, colour, end='open', stuff='medium', **kw):
        p = {"id": pid, "rounds": rounds(counts), "colour": colour, "end": end, "stuff": stuff}
        p.update({k: v for k, v in kw.items() if v is not None})
        parts.append(p)
        return p

    def zones(spec_zones):
        return [{"rounds": list(z[0]), "colour": z[1]} for z in spec_zones or []]

    # ---- body and head -------------------------------------------------------------------------------------
    b = sh['body']
    bp = part('body', b['counts'], b['colour'], 'open', 'firm')
    if b.get('zones'):
        bp['colours'] = zones(b['zones'])
    root = {"part": "body", "axis": P['axis']}
    if P.get('front'):
        root['front'] = P['front']
    asm.append(root)
    nb = n_rounds(bp['rounds'])

    h = sh.get('head')
    if h:
        hp0 = part('head', h['counts'], h['colour'], 'closed', 'firm')
        if h.get('zones'):
            hp0['colours'] = zones(h['zones'])
        nh = n_rounds(parts[-1]['rounds'])
        he = {"part": "head", "on": "body", "at": {"round": "end"}, "attach": "end", "dir": P['head'],
              "sink": h.get('sink', 10), "sink_dir": "axis"}
        if P.get('head_front'):
            he['front'] = P['head_front']
        asm.append(he)
        FP = 'head'
    else:                 # a one-piece monster: the face sits on the body, counted from the top
        bp['end'] = 'closed'
        h, nh, FP = dict(b), nb, 'body'
    fr = (lambda r: r) if FP == 'head' else (lambda r: nb + 1 - r)     # rounds counted from the top of the face piece

    # ---- face: dome eyes with an embroidered lid line, ball nose, mouth ------------------------------------------
    e = sh.get('eyes')
    if e:
        dome = part('eyeball', e.get('counts', '6 12 12x2'), 'eyewhite', 'open', 'firm')
        ne = n_rounds(dome['rounds'])
        gaze = e.get('gaze', [0.25, 0.15])          # toward the nose, down (shares of the dome)
        for sd, sgn in (('L', 1), ('R', -1)):
            o = dict(e, **e.get(sd, {}))
            asm.append({"part": "eyeball", "name": f"eyeball_{sd}", "on": FP,
                        "at": {"round": fr(o.get('round', nh * 0.42)), "az": sgn * o.get('az', 14)},
                        "attach": "end", "dir": [sgn * o.get('splay', 0.22), o.get('up', 0.05), 1],
                        "sink": o.get('sink', 1.5)})
            g = o.get('gaze', gaze)
            rr = min(0.85, math.hypot(g[0], g[1]))
            az = math.degrees(math.atan2(-sgn * g[0], -g[1])) if rr > 1e-3 else 0.0
            face.append({"type": "safety_eye", "on": f"eyeball_{sd}", "at": {"round": 1 + rr * (ne - 1.2), "az": az},
                         "size_mm": o.get('pupil_mm', 9), "sink": 0.5, "highlight": o.get('highlight', 0.0),
                         "id": f"pupil_{sd}"})
            lash = o.get('lash', 0.55)               # how high on the dome the lid line runs (0 = none)
            if lash and o.get('ticks'):
                rl = 1 + (1 - lash) * (ne - 1) + 0.3
                for a0 in (58, 80):
                    face.append({"type": "stitch", "on": f"eyeball_{sd}", "colour": "dark", "thickness_mm": 1.6,
                                 "points": [[rl + 0.5, a0], [rl + 2.4, a0 + 14]]})
            if lash:
                rl = 1 + (1 - lash) * (ne - 1) + 0.3
                tilt = sgn * o.get('lash_tilt', 0)
                face.append({"type": "stitch", "on": f"eyeball_{sd}", "id": f"lash_{sd}", "colour": "dark",
                             "thickness_mm": o.get('lash_mm', 2.2),
                             "points": [[rl + 0.9, -78 + tilt], [rl + 0.25, -45 + tilt], [rl, tilt],
                                        [rl + 0.25, 45 + tilt], [rl + 0.9, 78 + tilt]]})
    mz = sh.get('muzzle')
    if mz:
        mp = part('muzzle', mz['counts'], mz.get('colour', h['colour']), 'open', 'medium')
        if mz.get('bend'):
            mp['bend'] = mz['bend']
        asm.append({"part": "muzzle", "on": FP, "at": {"round": fr(mz.get('round', nh * 0.6)), "az": 0},
                    "dir": [0, mz.get('up', -0.25), 1], "conform_span": mz.get('span', 2.5)})
    n = sh.get('nose')
    if n:
        part('nose', n.get('counts', '6 12 15x2 12 6'), n.get('colour', h['colour']), 'closed', 'firm')
        asm.append({"part": "nose", "on": n.get('on', FP), "at": {"round": n['round'] if n.get('on') else fr(n.get('round', nh * 0.56)), "az": 0},
                    "dir": [0, n.get('up', -0.1), 1], "sink": n.get('sink', 3)})
    m = sh.get('mouth')
    if m:
        r0, w, dip = m.get('round', nh * 0.72), m.get('width', 46), m.get('smile', 1.6)
        mo = m.get('on', FP)
        sg_ = 1 if (mo != FP or FP == 'head') else -1
        if mo == FP:
            r0 = fr(r0)
        a0 = m.get('az0', 0)
        pts = [[r0 - sg_ * dip * (abs(t) ** 1.6), a0 + w * t] for t in (-1, -0.72, -0.4, 0, 0.4, 0.72, 1)]
        face.append({"type": "stitch", "on": mo, "id": "mouth", "colour": "dark",
                     "thickness_mm": m.get('mm', 2.0), "points": [[round(a, 2), round(z, 1)] for a, z in pts]})
        if m.get('open'):          # an open mouth: a dark oval with a tongue, teeth if asked
            op = m['open']
            face.append({"type": "satin", "on": mo, "at": {"round": r0 - sg_ * 0.4, "az": 0}, "width_mm": op.get('w', 22),
                         "height_mm": op.get('h', 10), "shape": "oval", "colour": "dark", "id": "mouthhole"})
            if op.get('tongue'):
                face.append({"type": "satin", "on": mo, "at": {"round": r0 + sg_ * 0.6, "az": 0},
                             "width_mm": op.get('w', 22) * 0.45, "height_mm": op.get('h', 10) * 0.45, "shape": "oval",
                             "colour": op['tongue'], "lift_mm": 0.5})
            for tz in op.get('teeth', []):
                face.append({"type": "satin", "on": mo, "at": {"round": r0 - sg_ * (0.4 + op.get('h', 10) / 7.5), "az": tz},
                             "width_mm": 4.5, "height_mm": 5, "shape": "oval", "colour": "eyewhite", "lift_mm": 0.6})
        if m.get('corners', True):
            for sgn in (1, -1):
                face.append({"type": "stitch", "on": mo, "colour": "dark", "thickness_mm": m.get('mm', 2.0),
                             "points": [[r0 - sg_ * (dip + 0.8), sgn * (w + 2.5)], [r0 - sg_ * (dip - 0.6), sgn * (w - 1.5)]]})
    if sh.get('blush'):
        face.append({"type": "blush", "on": FP, "at": {"round": fr(nh * 0.62), "az": 42}, "size_mm": 10,
                     "colour": sh['blush'], "mirror": True})

    # ---- ears: a flattened cone sewn to the side of the head -------------------------------------------------
    ea = sh.get('ears')
    if ea:
        ep = part('ear', ea.get('counts', '4 6 8 10 12 14 14x2 12'), ea.get('colour', h['colour']), 'open', 'none',
                  flatten=ea.get('flatten', 0.75))
        if ea.get('bend'):
            ep['bend'] = ea['bend']
        if ea.get('zones'):
            ep['colours'] = zones(ea['zones'])
        asm.append({"part": "ear", "on": FP, "at": {"round": fr(ea.get('round', nh * 0.5)), "az": ea.get('az', 88)},
                    "dir": ea.get('dir', [1, 0.35, -0.15]), "mirror": True, "seam": "flat"})

    for key in ('horn', 'tail', 'crest'):
        t = sh.get(key)
        if t:
            tp = part(key, t['counts'], t['colour'], t.get('end', 'open'), t.get('stuff', 'medium'),
                      flatten=t.get('flatten'))
            if t.get('bend'):
                tp['bend'] = t['bend']
            if t.get('zones'):
                tp['colours'] = zones(t['zones'])
            on = t.get('on', 'body' if key == 'tail' else FP)
            for at in (t['at'] if isinstance(t['at'], list) else [t['at']]):
                ent = {"part": key, "on": on, "at": {"round": fr(at[0]) if on == FP else at[0], "az": at[1]},
                       "dir": at[2] if len(at) > 2 else t['dir']}
                if at[1] not in (0, 180) and t.get('mirror', True):
                    ent['mirror'] = True
                elif len(t['at']) > 1 and isinstance(t['at'], list):
                    ent['name'] = f"{key}{t['at'].index(at)}"
                asm.append(ent)

    # ---- hat: a cone worked from the tip, bent over, with a brim ring and a pompom -----------------------------
    ht = sh.get('hat')
    if ht:
        hp = part('hat', ht['counts'], ht['colour'], 'open', 'light')
        nt = n_rounds(hp['rounds'])
        if ht.get('zones'):
            hp['colours'] = zones(ht['zones'])
        flop = ht.get('flop')
        hd = _unit(P['head'])
        hat_dir = _unit(hd + np.array(ht.get('lean', [0, 0, -0.18])))
        if flop:
            bend, tip = wire(nt, hat_dir, [(f, d) for f, d in flop], over=ht.get('over', 5))
            hp['bend'] = bend
        else:
            tip = hat_dir
        if 'sink' in ht:        # sewn on at a set depth
            asm.append({"part": "hat", "on": FP, "at": {"round": ht.get('round', 1.5), "az": 180},
                        "attach": "end", "dir": [float(x) for x in hat_dir], "sink": ht['sink'],
                        "sink_dir": "axis"})
        else:                   # put on like a hat: it slides down its own axis until it rests on the head
            asm.append({"part": "hat", "on": FP, "at": {"round": ht.get('round', 1.5), "az": 180},
                        "wear": True, "dir": [float(-x) for x in hat_dir], "pad": ht.get('pad', 1.5)})
        if ht.get('brim'):
            br = ht['brim']
            part('brim', br['counts'], br['colour'], 'open', 'none')
            asm.append({"part": "brim", "on": "hat", "at": {"round": nt - br.get('up', 1.0)}, "around": True,
                        "dir": [float(x) for x in hat_dir]})
        if ht.get('pompom'):
            part('pompom', ht.get('pompom_counts', '6 12 12x2 6'), ht['pompom'], 'closed', 'firm')
            asm.append({"part": "pompom", "on": "hat", "at": {"round": 1}, "attach": "end",
                        "dir": [float(-x) for x in tip], "sink": 2})

    # ---- hair: fringe under the hat, braids hanging from the sides -------------------------------------------
    hr = sh.get('hair')
    if hr:
        r1 = fr(hr.get('round', nh * 0.3))
        face.append({"type": "fringe", "on": FP, "colour": hr['colour'], "count": hr.get('count', 60),
                     "length_mm": hr.get('length_mm', 26), "thickness_mm": hr.get('mm', 1.8),
                     "droop": hr.get('droop', 0.85), "curl": hr.get('curl', 40), "spread": hr.get('spread', 0.35),
                     "seed": 4,
                     "points": [[r1, a] for a in hr.get('az', (55, 80, 110, 140, 170, -170, -140, -110, -80, -55))]})
        for ex in hr.get('more', []):
            face.append({"type": "fringe", "on": FP, "colour": hr['colour'], "count": ex.get('count', 20),
                         "length_mm": ex.get('length_mm', 18), "thickness_mm": hr.get('mm', 1.8),
                         "droop": ex.get('droop', hr.get('droop', 0.85)), "curl": hr.get('curl', 40),
                         "spread": hr.get('spread', 0.35), "seed": ex.get('seed', 12),
                         "points": [[fr(p[0]), p[1]] for p in ex['points']]})
        if hr.get('bangs', True):
            face.append({"type": "fringe", "on": FP, "colour": hr['colour'], "count": hr.get('bangs_count', 18),
                         "length_mm": hr.get('bangs_mm', 12), "thickness_mm": hr.get('mm', 1.8), "droop": 0.8,
                         "curl": 30, "spread": 0.3, "seed": 9,
                         "points": [[r1 - 0.5, a] for a in (-50, -25, 0, 25, 50)]})
    bd = sh.get('braids')
    if bd:
        bp2 = part('braid', bd.get('counts', '5 8 8x2 6 6x16'), bd['colour'], 'open', 'light',
                   bend={"deg": 40, "at": 14, "over": 8, "toward": [0, -1, 0.3], "drape": True})
        if bd.get('tie'):
            pass
        if bd.get('tie'):
            bp2['colours'] = zones([((5, 5), bd['tie'])])
        asm.append({"part": "braid", "on": FP, "at": {"round": fr(bd.get('round', nh * 0.5)), "az": bd.get('az', 112)},
                    "dir": bd.get('dir', [0.9, -0.5, 0.1]), "mirror": True, "seam": "flat"})

    # ---- clothes worked as rings round the body --------------------------------------------------------------
    for key in ('skirt', 'collar'):
        c = sh.get(key)
        if c:
            part(key, c['counts'], c['colour'], 'open', 'none')
            ent = {"part": key, "on": "body", "at": {"round": c.get('round', nb - 1 if key == 'collar' else nb * 0.45)},
                   "around": True}
            if c.get('fall', key == 'collar'):
                ent['fall'] = True
            asm.append(ent)

    # zigzag trims (collars, hems): a row of embroidered points round a piece
    for z in sh.get('zigzag', []):
        k = z.get('n', 8)
        for i in range(k):
            face.append({"type": "satin", "on": z['on'], "at": {"round": z['round'], "az": -180 + 360 * (i + 0.5) / k},
                         "width_mm": z.get('w', 8), "height_mm": z.get('h', 7), "shape": "triangle",
                         "colour": z['colour'], "rotate": z.get('rotate', 0), "lift_mm": 0.6})

    # ---- limbs: thin tubes on a wire, hands with fingers, shoes ----------------------------------------------
    def limb(kind, sd, sgn):
        L = sh[kind]
        pose = P.get(f'{kind}_{sd}') if sd == 'R' else None
        if pose is None:
            pose = P[kind]
            if sd == 'R':
                pose = [_mx(pose[0])] + [(f, _mx(d)) for f, d in pose[1:]]
        pid = f'{kind}_{sd}'
        lp = part(pid, L['counts'], L['colour'], 'open', L.get('stuff', 'light'))
        if L.get('zones'):
            lp['colours'] = zones(L['zones'])
        n = n_rounds(lp['rounds'])
        bend, tip = wire(n, pose[0], pose[1:], over=L.get('over', 3))
        if bend:
            lp['bend'] = bend
        at = L.get('at', {})
        asm.append({"part": pid, "on": "body",
                    "at": {"round": at.get('round', nb - 2 if kind == 'arm' else 2.5),
                           "az": sgn * at.get('az', 85 if kind == 'arm' else 35)},
                    "dir": [float(x) for x in _unit(pose[0])], "seam": "flat"})
        if L.get('toes'):
            tz = L['toes']
            k_, a0, sp_ = int(tz.get('n', 3)), tz.get('az', 0), tz.get('spread', 30)
            for i in range(k_ - 1):
                az = sgn * (a0 + (i - (k_ - 2) / 2) * sp_)
                face.append({"type": "stitch", "on": pid, "colour": tz.get('colour', 'dark'),
                             "thickness_mm": tz.get('mm', 1.8),
                             "points": [[tz.get('to', 4.2), az], [2.5, az], [1.0, az], [tz.get('under', 2.5), az + 180]]})
        cf = L.get('cuff')
        if cf:
            cid = f'{kind}cuff'
            if not any(p['id'] == cid for p in parts):
                part(cid, cf['counts'], cf['colour'], 'open', 'none')
            asm.append({"part": cid, "name": f'{cid}_{sd}', "on": pid, "at": {"round": cf.get('round', 6)},
                        "around": True, "dir": [float(-x) for x in tip]})
        return pid, tip, n

    for sd, sgn in (('L', 1), ('R', -1)):
        if sh.get('arm'):
            pid, tip, n = limb('arm', sd, sgn)
            fg = sh['arm'].get('fingers')
            if fg:
                if not any(p['id'] == 'finger' for p in parts):
                    part('finger', fg.get('counts', '4 5 5x3'), sh['arm'].get('hand_colour', sh['arm']['colour']),
                         'open', 'light')
                # a row of fingers across the tip and a thumb lower on the side; the row is square to a side vector
                side = _unit(np.cross(tip, [0.0, 0.0, 1.0]) if abs(tip[2]) < 0.9 else np.cross(tip, [0.0, 1.0, 0.0]))
                k = int(fg.get('n', 3))
                for i in range(k):
                    u = (i - (k - 1) / 2)
                    asm.append({"part": "finger", "name": f"finger{i}_{sd}", "on": pid,
                                "at": {"round": 1.6 if u else 1.0, "az": 0 if u >= 0 else 180} if False else
                                {"round": 1.0 + abs(u) * 1.1, "az": 90 if u >= 0 else -90},
                                "dir": [float(x) for x in _unit(tip + side * 0.0)], "sink": 1.0})
                asm.append({"part": "finger", "name": f"thumb_{sd}", "on": pid, "at": {"round": 3.6, "az": 0},
                            "dir": [float(x) for x in _unit(tip * 0.5 + np.cross(side, tip))], "sink": 1.0})
        if sh.get('leg'):
            pid, tip, n = limb('leg', sd, sgn)
            bt = sh['leg'].get('boot')
            if bt:
                bid = f'boot_{sd}'
                bp3 = part(bid, bt['counts'], bt['colour'], 'open', 'firm')
                if bt.get('zones'):
                    bp3['colours'] = zones(bt['zones'])
                nbt = n_rounds(bp3['rounds'])
                fd = P.get(f'foot_{sd}') if sd == 'R' and P.get('foot_R') else (P['foot'] if sd == 'L' else
                                                                               _mx(P['foot']))
                fd = _unit(fd)
                fd = _unit(fd - (fd @ tip) * tip * 0.6)
                curl = _unit(-tip * 0.9 + fd * 0.45)          # the toe turns back up toward the shin
                jn = [(bt.get('heel', 0.26), fd)] + ([(bt.get('toe', 0.8), curl)] if bt.get('curl', True) else [])
                bend, toe = wire(nbt, tip, jn, over=bt.get('over', 3))
                bp3['bend'] = bend
                asm.append({"part": bid, "on": pid, "at": {"round": 1}, "attach": "end",
                            "dir": [float(x) for x in tip], "sink": bt.get('sink', 5), "sink_dir": "axis"})
                if bt.get('pompom'):
                    if not any(p['id'] == 'bootpom' for p in parts):
                        part('bootpom', '6 10 10x2 6', bt['pompom'], 'closed', 'firm')
                    asm.append({"part": "bootpom", "name": f"bootpom_{sd}", "on": bid, "at": {"round": 1},
                                "attach": "end", "dir": [float(-x) for x in toe], "sink": 1.5})
                if bt.get('cuff'):
                    cf = bt['cuff']
                    if not any(p['id'] == 'bootcuff' for p in parts):
                        part('bootcuff', cf['counts'], cf['colour'], 'open', 'none')
                    asm.append({"part": "bootcuff", "name": f"bootcuff_{sd}", "on": bid,
                                "at": {"round": nbt - cf.get('up', 1)}, "around": True,
                                "dir": [float(x) for x in tip]})

    # flat motifs (wings, back spikes, scales, leaves, petals): {"id", "motif": {...amikit motif...}, "colour",
    # "sew": [{"on", "at": [round, az], "dir", "face", "mirror"}, ...]}; rounds on the face piece count from the top
    for mt in sh.get('motifs', []):
        parts.append({"id": mt['id'], "motif": mt['motif'], "colour": mt['colour']})
        for i_, sw in enumerate(mt['sew']):
            on = sw.get('on', 'body')
            ent = {"part": mt['id'], "on": on, "attach": sw.get('attach', 'edge'),
                   "at": {"round": fr(sw['at'][0]) if on == FP and FP == 'body' else sw['at'][0], "az": sw['at'][1]},
                   "dir": sw.get('dir', [0, 1, 0])}
            for k_ in ('face', 'mirror', 'sink', 'roll', 'lift'):
                if k_ in sw:
                    ent[k_] = sw[k_]
            if len(mt['sew']) > 1 and not sw.get('mirror'):
                ent['name'] = f"{mt['id']}{i_}"
            asm.append(ent)

    # props: small pieces of their own, held in a hand, in the mouth or sewn anywhere
    #   {"id", "counts", "colour", "on": "arm_L" (default: the left hand), "at": [round, az], "dir", ...}
    for pr in sh.get('props', []):
        pp = part(pr['id'], pr['counts'], pr['colour'], pr.get('end', 'closed'), pr.get('stuff', 'firm'),
                  flatten=pr.get('flatten'))
        if pr.get('zones'):
            pp['colours'] = zones(pr['zones'])
        if pr.get('bend'):
            pp['bend'] = pr['bend']
        at = pr.get('at', [1.5, 0])
        ent = {"part": pr['id'], "on": pr.get('on', 'arm_L'), "at": {"round": at[0], "az": at[1]},
               "dir": pr.get('dir', [0, 1, 0]), "sink": pr.get('sink', 1.5)}
        for k_ in ('attach', 'mirror', 'seam', 'name'):
            if k_ in pr:
                ent[k_] = pr[k_]
        asm.append(ent)

    parts += sh.get('extra_parts', [])
    asm += sh.get('extra_assembly', [])
    face += sh.get('extra_face', [])
    out = {"name": sh['name'], "title": sh['title'], "style": "ildikko", "description": sh.get('description', ''),
           "yarn": sh.get('yarn', YARN), "colours": col, "parts": parts, "assembly": asm, "face": face}
    if sh.get('fuzz'):                 # fuzzy yarn per part id: {"body": {"length_mm": 7, "density": 60, "curl": 0.5}}
        out['_fuzz'] = copy.deepcopy(sh['fuzz'])
    if sh.get('check_ok'):             # contacts that are meant (a hand closed round a ball) for selfcheck.py
        out['_check_ok'] = list(sh['check_ok'])
    if sh.get('googly_eyes'):          # eyeballs with their own crocheted lids (ildikko.expand builds them)
        ge = copy.deepcopy(sh['googly_eyes'])
        for g in ge:
            g.setdefault('on', FP)
            g['at'] = dict(g['at'], round=fr(g['at']['round']))
        out['googly_eyes'] = ge
    return out


# ---------------------------------------------------------------------------------------------------------------
# sheets
# ---------------------------------------------------------------------------------------------------------------
# Fritzi: our own Christmas elf in this construction (a tall wired doll): round head a fifth of the height, ball
# nose, dome eyes with a lid line, pointed ears, a long bent hat, braids, a small pear body in a dress with a
# scalloped skirt, very long thin limbs, fingers, striped stockings, big curled boots.
_STRIPES = [((r, r + 1), 'red') for r in range(3, 40, 4)]
ELF = {
    "name": "elf_fritzi", "title": "Fritzi the Elf",
    "description": "Fritzi the Elf, a tall wired Christmas elf doll in the ildikko style: dome eyes with an "
                   "embroidered lid line, a ball nose, a long bent hat, braids, striped stockings and curled boots.",
    "colours": {"skin": "#efc19b", "green": "#1f7a2c", "red": "#b3121a", "white": "#f6f3ec", "black": "#19171a",
                "hair": "#b8160f", "pink": "#e8807c", "nose": "#e9b08a"},
    "body": {"counts": "6 12 18 24 30 30x7 26 22 18 16 14 14", "colour": "green",
             "zones": [((1, 3), 'white'), ((9, 9), 'black'), ((15, 17), 'red')]},
    "head": {"counts": "6 12 18 24 30 36 42 48 54 60 60x8 54 48 42 36 30 24 18 12 6", "colour": "skin", "sink": 8},
    "eyes": {"counts": "6 12 15 15x2", "az": 13.5, "round": 12.8, "pupil_mm": 7.5, "sink": 2.0, "lash": 0.62,
             "ticks": True, "gaze": [0.2, 0.22], "L": {"gaze": [0.16, 0.25]}, "R": {"gaze": [0.26, 0.2]}},
    "nose": {"counts": "6 12 18 18x3 12 6", "round": 16.6, "sink": 3.5, "colour": "nose"},
    "mouth": {"round": 22.2, "width": 62, "smile": 5.0, "mm": 2.4},
    "blush": "pink",
    "ears": {"counts": "4 6 8 10 12 14 16 16x2 14", "round": 14, "az": 92, "dir": [1, 0.3, -0.12]},
    "hat": {"counts": "4 5 6 6 7 8 8 9 10 10 12 12 14 14 16 18 20 22 24 26 28 30 32 34 36 38 40 42 44 46 48 50 52 52x2", "colour": "red",
            "flop": [(0.45, [0.75, 0.55, 0.0]), (0.75, [0.8, -0.6, 0.1])], "sink": 12, "pompom": "white",
            "brim": {"counts": "ring52 54 58 62 64 64 60", "colour": "white"}},
    "fuzz": {"brim": {"length_mm": 5, "density": 90, "curl": 0.8}, "pompom": {"length_mm": 5, "density": 110, "curl": 0.8},
             "bootpom": {"length_mm": 3.5, "density": 110, "curl": 0.8}},
    "braids": {"colour": "hair", "tie": "green", "counts": "6 10 10x2 6 8 10 8 10 8 10 8 10 8 10 8 10 8 10 8 10 8 10 8 8"},
    "zigzag": [{"on": "body", "round": 14.2, "n": 9, "colour": "red", "w": 9, "h": 8}],
    "skirt": {"counts": "ring32 32 36 40 44 48 52 56 60 shells_5_every_4", "colour": "green", "round": 8.5},
    "arm": {"counts": "6 12 12x3 9 9x30", "colour": "green", "hand_colour": "skin",
            "zones": [((1, 5), 'skin')], "fingers": {"n": 3},
            "cuff": {"counts": "ring11 11 13 15", "colour": "red", "round": 7},
            "at": {"round": 14.5, "az": 85}},
    "leg": {"counts": "8 10 10x30", "colour": "white", "zones": _STRIPES, "at": {"round": 2.6, "az": 38},
            "boot": {"counts": "4 6 8 10 12 14 16 18 20 22 22x8 18 18x3 16 16x3", "colour": "black",
                     "pompom": "red", "cuff": {"counts": "ring18 18 20 22", "colour": "red"}}},
}

def toy(sheet):
    """A small toy written piece by piece, as the free patterns are: each piece has its stitch counts and a `sew`
    line (an amikit assembly entry without the part name). `eyes` adds crocheted eyeballs: a white cup or ball with
    a safety eye, optionally seated in a socket cup of the skin colour."""
    sh = copy.deepcopy(sheet)
    col = dict(sh['colours'])
    col.setdefault('eyewhite', '#ffffff')
    col.setdefault('dark', '#1c1718')
    parts, asm, face = [], [], list(sh.get('face', []))
    for p in sh['pieces']:
        d = {"id": p['id'], "colour": p['colour'], "end": p.get('end', 'open'), "stuff": p.get('stuff', 'medium')}
        if 'counts' in p:
            d['rounds'] = rounds(p['counts'])
        for k in ('flatten', 'bend', 'cord', 'flat', 'motif', 'dish', 'spoon', 'oval_axis', 'squash'):
            if k in p:
                d[k] = p[k]
        if p.get('zones'):
            d['colours'] = [{"rounds": list(z[0]), "colour": z[1]} for z in p['zones']]
        parts.append(d)
        for sw in (p['sew'] if isinstance(p.get('sew'), list) else [p.get('sew', {})]):
            asm.append(dict(sw, part=p['id']))
    for k, e in enumerate(sh.get('eyes', [])):
        eid = e.get('id', f'eyeball{k or ""}')
        ball = rounds(e.get('counts', '6 9 9x2 6'))
        ne = n_rounds(ball)
        closed = last_count(ball) <= 6
        on = e['on']
        for sd, sgn in (('L', 1), ('R', -1)):
            dirv = [sgn * e.get('splay', 0.3), e.get('up', 0.3), 1]
            host = on
            if e.get('socket'):
                so = e['socket']
                if sd == 'L':
                    parts.append({"id": eid + '_socket', "rounds": rounds(so.get('counts', '6 12 15 15x2')),
                                  "colour": so['colour'], "end": "open", "stuff": "medium"})
                host = f'{eid}_socket_{sd}'
                asm.append({"part": eid + '_socket', "name": host, "on": on,
                            "at": {"round": e['round'], "az": sgn * e['az']}, "attach": "end", "dir": dirv,
                            "sink": so.get('sink', 1.0)})
            if sd == 'L':
                parts.append({"id": eid, "rounds": ball, "colour": "eyewhite", "end": "closed" if closed else "open",
                              "stuff": "firm"})
            ent = {"part": eid, "name": f'{eid}_{sd}', "on": host, "attach": "end", "dir": dirv,
                   "sink": e.get('sink', 2.0)}
            ent['at'] = {"round": 1} if e.get('socket') else {"round": e['round'], "az": sgn * e['az']}
            if e.get('socket'):
                ent['sink'] = e.get('sink', n_rounds(rounds(e['socket'].get('counts', '6 12 15 15x2'))) * 2.2)
                ent['sink_dir'] = 'axis'
            asm.append(ent)
            g = e.get('gaze', [0.2, 0.1])
            rr = min(0.85, math.hypot(g[0], g[1]))
            az = math.degrees(math.atan2(-sgn * g[0], -g[1])) if rr > 1e-3 else 0.0
            face.append({"type": "safety_eye", "on": f'{eid}_{sd}', "at": {"round": 1 + rr * (ne * 0.5), "az": az},
                         "size_mm": e.get('pupil_mm', 6), "sink": 0.5, "id": f'{eid}_pupil_{sd}'})
    root = dict(sh.get('root', {}), part=sh['pieces'][0]['id'])
    asm = [root] + [a for a in asm if a.get('on')]
    out = {"name": sh['name'], "title": sh['title'], "style": "ildikko", "description": sh.get('description', ''),
           "yarn": sh.get('yarn', YARN), "colours": col, "parts": parts, "assembly": asm, "face": face}
    if sh.get('fuzz'):
        out['_fuzz'] = copy.deepcopy(sh['fuzz'])
    if sh.get('check_ok'):
        out['_check_ok'] = list(sh['check_ok'])
    return out


# Two small toys of our own on the constructions of the free patterns:
# a gnome (body and head in one, the nose worked into the head, a striped hat in taller stitches pulled over the
# eyes, a felted beard) and a frog (a lens body made of two bowls, eyeballs in socket cups, chain legs with toes).
GNOME = {
    "name": "gnome_moss", "title": "Moss the Gnome",
    "description": "Moss the Gnome, a small one-piece gnome in the ildikko style: nose worked into the head, a "
                   "striped hat pulled over the eyes, a wool beard.",
    "colours": {"coat": "#4d5a66", "skin": "#eac3a0", "hat": "#3f6f4f", "stripe": "#d9d2c3", "feet": "#b6332b",
                "sleeve": "#8f9aa3", "beard": "#f4f1ea"},
    "pieces": [
        {"id": "body", "counts": "6 12 18 24 30 36 36x8 36x6 30 24 18 12 6", "colour": "coat", "end": "closed",
         "stuff": "firm"},
        {"id": "nose", "counts": "6 12 12x2 8", "colour": "skin", "stuff": "firm",
         "sew": {"on": "body", "at": {"round": 15.5, "az": 0}, "dir": [0, 0.1, 1], "sink": 1.5}},
        {"id": "beard", "counts": "6 12 18 22 22x4 16 10", "colour": "beard", "flatten": 0.75, "stuff": "none",
         "sew": {"on": "body", "at": {"round": 14.2, "az": 0}, "attach": "end", "dir": [0, -1, 0.75], "seam": "flat"}},
        {"id": "hat", "colour": "hat", "stuff": "light",
         "counts": "3 4 5 6 9 9 12 12 15 18 24 30 36 40 44 44 rib_44_x2",
         "zones": [((4, 5), 'stripe'), ((8, 9), 'stripe'), ((12, 13), 'stripe'), ((16, 17), 'stripe'),
                   ((20, 20), 'stripe')],
         "sew": {"on": "body", "at": {"round": "end"}, "wear": True, "dir": [-0.08, -1, 0.1], "pad": 0.5}},
        {"id": "foot", "counts": "6 12 18 18 15 15 12 12 9 9x3 6", "colour": "feet", "end": "closed",
         "sew": {"on": "body", "at": {"round": 3, "az": 32}, "dir": [0.35, -0.25, 1], "mirror": True, "sink": 3}},
        {"id": "arm", "counts": "6 12 12 8 8x6", "colour": "coat", "stuff": "light",
         "zones": [((1, 4), 'sleeve')],
         "sew": {"on": "body", "at": {"round": 12, "az": 80}, "dir": [0.8, -0.8, 0.5], "mirror": True,
                 "seam": "flat"}},
    ],
    "fuzz": {"beard": {"length_mm": 16, "density": 150, "curl": 1.0, "droop": 0.22, "splay": 0.5, "fibre_mm": 0.45,
                       "segments": 6, "pale": 0.02}},
}

FROG = {
    "name": "frog_pip", "title": "Pip the Frog",
    "description": "Pip the Frog, a small lens-bodied frog in the ildikko style: eyeballs in socket cups, a wide "
                   "mouth, chain legs with toes, freckles.",
    "colours": {"green": "#57a639", "light": "#b9d86a", "red": "#d3262c"},
    "pieces": [
        {"id": "body", "counts": "6 12 18 24 30 36 42 42x7 36 30 24 18 12 6", "colour": "green", "end": "closed",
         "stuff": "medium"},
        {"id": "leg", "colour": "green", "cord": {"length_mm": 46, "thickness_mm": 3.4, "curl_deg": 95,
                                                   "toward": [0, -1, 0.4]},
         "sew": [{"on": "body", "at": {"round": 7, "az": 55}, "dir": [0.8, -0.2, 0.8], "mirror": True},
                 {"on": "body", "at": {"round": 7, "az": 125}, "dir": [1, -0.1, -0.5], "mirror": True,
                  "name": "hindleg"}]},
        {"id": "heart", "counts": "6 12 16 16x2 12 8 6", "colour": "red", "end": "closed", "flatten": 0.35,
         "sew": {"on": "body", "at": {"round": 6.5, "az": 28}, "dir": [0.3, -0.1, 1], "sink": 2}},
    ],
    "eyes": [{"on": "body", "round": 15.5, "az": 27, "counts": "6 9 9x2 6", "pupil_mm": 6, "splay": 0.35, "up": 0.9,
              "gaze": [0.25, 0.0], "socket": {"colour": "green", "counts": "6 12 15 15x2", "sink": 1.0}}],
    "face": [
        {"type": "stitch", "on": "body", "id": "mouth", "colour": "dark", "thickness_mm": 2.0,
         "points": [[13.2, -62], [11.6, -40], [10.8, -15], [10.8, 15], [11.6, 40], [13.2, 62]]},
        {"type": "felt", "on": "body", "at": {"round": 14, "az": 70}, "size_mm": [4, 4], "colour": "light",
         "mirror": True},
        {"type": "felt", "on": "body", "at": {"round": 17.5, "az": 0}, "size_mm": [3.4, 3.4], "colour": "light"},
        {"type": "felt", "on": "body", "at": {"round": 12.5, "az": -95}, "size_mm": [3, 3], "colour": "light"},
    ],
}

# a turtle: a low body, a head on a neck sticking forward, four flippers, and a shell worked as a separate cap
# with popcorn bobbles and a scalloped rim, put on the body like a hat
TURTLE = {
    "name": "turtle_tilda", "title": "Tilda the Turtle",
    "description": "Tilda the Turtle, a small toy in the ildikko style who is never late because she leaves a day "
                   "early: a bobbled shell with a scalloped rim worn like a hat, eyeballs on top of the head.",
    "colours": {"skin": "#8fb04a", "shell": "#7a5a3c", "rim": "#d9b36a", "belly": "#e6d79a", "pink": "#e8807c"},
    "pieces": [
        {"id": "body", "counts": "6 12 18 24 30 36 42 48 48x3 42 36 30 24 18 12 6", "colour": "belly",
         "end": "closed", "stuff": "medium"},
        {"id": "shell", "colour": "shell", "stuff": "light",
         "counts": "6 12 18 24 popcorns_every_4 30 36 popcorns_every_4_from_2 42 48 popcorns_every_4 54 56 "
                   "popcorns_every_4_from_2 56 shells_5_every_4",
         "zones": [((15, 16), 'rim')],
         "sew": {"on": "body", "at": {"round": "end"}, "wear": True, "dir": [0, -1, 0], "pad": 1.0}},
        {"id": "head", "counts": "6 12 18 24 28 28x5 24 18 14 14x7", "colour": "skin", "stuff": "firm",
         "sew": {"on": "body", "at": {"round": 4.6, "az": 0}, "dir": [0, 0.08, 1], "sink": 1}},
        {"id": "flipper", "counts": "6 10 14 14x4 12 10 10x2", "colour": "skin", "stuff": "light", "flatten": 0.55,
         "sew": [{"on": "body", "at": {"round": 6, "az": 48}, "dir": [0.75, -0.35, 0.8], "mirror": True,
                  "seam": "flat"},
                 {"on": "body", "at": {"round": 4.5, "az": 135}, "dir": [0.8, -0.5, -0.7], "mirror": True,
                  "seam": "flat", "name": "hindflipper"}]},
        {"id": "tail", "counts": "4 6 8 8x5", "colour": "skin", "stuff": "light",
         "sew": {"on": "body", "at": {"round": 4.2, "az": 180}, "dir": [0, -0.45, -1], "sink": 1}},
    ],
    "eyes": [{"on": "head", "round": 6.5, "az": 30, "counts": "6 9 9x2 6", "pupil_mm": 6, "splay": 0.4, "up": 1.0,
              "gaze": [0.2, -0.1], "sink": 2.5}],
    "face": [
        {"type": "stitch", "on": "head", "id": "mouth", "colour": "dark", "thickness_mm": 1.8,
         "points": [[6.0, 100], [4.6, 135], [4.0, 180], [4.6, -135], [6.0, -100]]},
        {"type": "felt", "on": "head", "at": {"round": 7.5, "az": 80}, "size_mm": [5, 4], "colour": "pink",
         "mirror": True},
    ],
}

SMALL = {'gnome-moss': GNOME, 'frog-pip': FROG, 'turtle-tilda': TURTLE}


# ---- more characters of our own on the constructions seen across the designer's catalogue ----------------------
def _lids(skin, lidc, rnd, az, size=17, **kw):
    return [dict({"at": {"round": rnd, "az": az}, "dir": [0.22, 0.3, 1], "size": size, "lid": 0.3, "tilt": 8,
                  "skin": skin, "lid_colour": lidc}, **kw)]


# a one-piece monster: the face on the body, horns, long wired arms with three fingers, an open mouth with teeth
MONSTER = {
    "name": "monster_grumble", "title": "Grumble the Monster",
    "description": "Grumble the Monster, a one-piece monster in the ildikko style who practises his 'boo' and "
                   "scares nobody: eyeballs with green lids, horns, long wired arms with three fingers.",
    "colours": {"fur": "#6a3d86", "lid": "#2f9a52", "horn": "#efe9da", "claw": "#2f9a52", "pink": "#f08aa0",
                "belly": "#8a5aa8"},
    "body": {"counts": "6 12 18 24 30 36 42 48 54 60 60x10 54 54x2 48 48x4 42 36 30 24 18 12 6", "colour": "fur"},
    "googly_eyes": _lids('fur', 'lid', 6.6, 16, size=21, lid=0.34, tilt=-6,
                         L={"gaze": [0.3, 0.05]}, R={"gaze": [0.12, 0.2], "lid": 0.22}),
    "mouth": {"round": 17.5, "width": 44, "smile": 2.4, "mm": 2.2,
              "open": {"w": 30, "h": 13, "tongue": "pink", "teeth": [-13, 9]}},
    "horn": {"counts": "4 6 8 9 9x3", "colour": "horn", "at": [[3.4, 62]], "dir": [0.7, 1, 0],
             "bend": {"deg": 50, "at": 3, "over": 3, "toward": [-1, 0.6, 0]}},
    "arm": {"counts": "6 10 10x2 8 8x30", "colour": "fur", "hand_colour": "claw", "fingers": {"n": 3, "counts": "4 6 6x4"},
            "at": {"round": 17, "az": 88}},
    "leg": {"counts": "6 12 18 18x3 14 12 12x9", "colour": "fur", "zones": [((1, 2), 'claw')], "stuff": "medium",
            "at": {"round": 4, "az": 42}, "toes": {"n": 3, "spread": 40}},
    "tail": {"counts": "4 6 8 8x8", "colour": "fur", "at": [[5, 180]], "dir": [0, 0.2, -1],
             "bend": {"deg": 70, "at": 5, "over": 4, "toward": [0, 1, 0]}},
    "fuzz": {"body": {"length_mm": 5.5, "density": 60, "curl": 0.6, "clear_mm": 4}, "arm": {"length_mm": 3.5, "density": 60},
             "leg": {"length_mm": 4.5, "density": 60}, "tail": {"length_mm": 6, "density": 60}},
    "extra_face": [{"type": "satin", "on": "body", "at": {"round": 9.5, "az": 26}, "width_mm": 13, "height_mm": 12,
                    "shape": "heart", "colour": "pink"}],
}

# a wired dog sitting: a big chain-oval muzzle with a ball nose, long ears hanging from flat seams, tongue
DOG = {
    "name": "dog_biscuit", "title": "Biscuit the Dog",
    "description": "Biscuit the Dog, a wired sitting dog in the ildikko style: a big muzzle with a ball nose, long "
                   "hanging ears, eyeballs with lids, a tongue out.",
    "colours": {"coat": "#b5652a", "muz": "#d99a5b", "ear": "#8a4519", "nose": "#2a1c16", "pink": "#ee8fa0",
                "lid": "#a4571f", "paw": "#d99a5b", "bone": "#f1ead8"},
    "body": {"counts": "6 12 18 24 30 36 36x6 32 28 28x3 24 24x2 20", "colour": "coat"},
    "head": {"counts": "6 12 18 24 30 36 42 48 48x7 42 36 30 24 18 12 6", "colour": "coat", "sink": 7},
    "googly_eyes": _lids('coat', 'lid', 8.6, 15, size=19, lid=0.26, tilt=12,
                         L={"gaze": [0.25, -0.1]}, R={"gaze": [0.3, -0.05], "lid": 0.36}),
    "muzzle": {"counts": "ch9 22 28 34 34x6", "colour": "muz", "round": 15.5, "up": -0.3},
    "nose": {"counts": "6 12 15 15x2 10", "colour": "nose", "on": "muzzle", "round": 1.6, "up": 0.5, "sink": 2.5},
    "mouth": {"on": "muzzle", "round": 5.2, "az0": 180, "width": 62, "smile": 1.4, "mm": 2.0, "corners": False},
    "ears": {"counts": "6 12 18 22 22x12 18 14", "colour": "ear", "flatten": 0.85, "round": 6.5, "az": 78,
             "dir": [1, 0.1, -0.1], "bend": {"deg": 100, "at": 16, "over": 6, "toward": [0, -1, 0.15], "drape": True}},
    "arm": {"counts": "6 12 14 14x2 10 10x24", "colour": "coat", "zones": [((1, 4), 'paw')], "at": {"round": 16, "az": 70},
            "toes": {"n": 4, "spread": 32}},
    "leg": {"counts": "6 12 16 16x3 12 11 11x20", "colour": "coat", "zones": [((1, 5), 'paw')], "stuff": "medium",
            "at": {"round": 4, "az": 48}, "toes": {"n": 4, "spread": 32}},
    # a bone carried across the mouth: one half comes out of each corner of the mouth, the wide two-knob end out
    "props": [{"id": "bone", "counts": "ch4 12 16 16x2 12 8 7 7x7", "colour": "bone", "end": "open",
               "on": "muzzle", "at": [5.4, 112], "dir": [1, -0.05, 0.12], "sink": 3, "mirror": True}],
    "tail": {"counts": "4 6 7 7x14", "colour": "coat", "at": [[4, 180]], "dir": [0.3, 0.3, -1],
             "bend": {"deg": 80, "at": 8, "over": 6, "toward": [0.3, 1, 0]}},
    "fuzz": {"ear": {"length_mm": 5, "density": 55, "curl": 0.7, "droop": 0.3}, "tail": {"length_mm": 5, "density": 55}},
    "extra_face": [{"type": "satin", "on": "muzzle", "at": {"round": 6.6, "az": 180}, "width_mm": 9, "height_mm": 12,
                    "shape": "oval", "colour": "pink", "lift_mm": 0.8}],
}

# a human doll: wild wool hair and a moustache, a jumper, trousers, plain shoes, thinking with a hand at the chin
PROF = {
    "name": "professor_ludo", "title": "Professor Ludo",
    "description": "Professor Ludo, a wired human doll in the ildikko style who has just had an idea: wild white "
                   "wool hair, a moustache, a ball nose, a red jumper.",
    "colours": {"skin": "#efc4a2", "red": "#b3121a", "navy": "#27344e", "white": "#f5f2ea", "shoe": "#5b3a22",
                "nose": "#e8ae8a", "pink": "#e8807c", "glow": "#f6d23c", "metal": "#8d9399"},
    "body": {"counts": "6 12 18 24 30 34 34x8 30 26 22 18 16 16", "colour": "red",
             "zones": [((1, 5), 'navy'), ((17, 18), 'white')]},
    "head": {"counts": "6 12 18 24 30 36 42 48 54 54x8 48 42 36 30 24 18 12 6", "colour": "skin", "sink": 7},
    "eyes": {"counts": "6 12 15 15x2", "az": 14, "round": 11.6, "pupil_mm": 7, "sink": 2.2, "lash": 0.0,
             "gaze": [0.15, -0.3], "L": {"gaze": [0.1, -0.35]}, "R": {"gaze": [0.2, -0.28]}},
    "nose": {"counts": "6 12 18 18x4 12 6", "round": 15.4, "sink": 3.5, "colour": "nose"},
    "mouth": {"round": 21.2, "width": 26, "smile": 1.0, "mm": 2.0, "corners": False},
    "blush": "pink",
    "ears": {"counts": "6 10 12 12x2 10", "round": 14, "az": 92, "dir": [1, 0.1, -0.1], "flatten": 0.7},
    "hat": {"counts": "6 12 18 24 30 36 42 48 54 56 56x5", "colour": "white", "lean": [0, 0, -0.55], "pad": 1.0},
    "crest": {"counts": "4 7 8 8x3 6", "colour": "white", "at": [[18.3, 13]], "dir": [1, -0.45, 0.55]},
    "fuzz": {"hat": {"length_mm": 21, "density": 170, "curl": 1.7, "splay": 1.3, "droop": 0.1, "fibre_mm": 0.42,
                     "segments": 7, "pale": 0.02},
             "crest": {"length_mm": 7, "density": 60, "curl": 0.5, "droop": 0.5, "fibre_mm": 0.7}},
    "props": [{"id": "bulb", "counts": "6 12 18 22 22x4 18 12 9 9x3", "colour": "glow", "on": "arm_R", "at": [1.5, 0],
               "dir": [0.4, 1, 0.3], "sink": 0.5, "attach": "end", "zones": [((11, 14), 'metal')]}],
    "arm": {"counts": "6 12 12x3 9 9x26", "colour": "red", "hand_colour": "skin", "zones": [((1, 5), 'skin'), ((6, 7), 'white')],
            "fingers": {"n": 3}, "at": {"round": 15.5, "az": 85}},
    "leg": {"counts": "8 10 10x24", "colour": "navy", "at": {"round": 2.6, "az": 38},
            "boot": {"counts": "6 12 16 18 18x6 14 12 12x2", "colour": "shoe", "curl": False, "heel": 0.3}},
}

# a rabbit: tall flattened ears standing up, a small white muzzle, pink lids, short arms
RABBIT = {
    "name": "rabbit_clover", "title": "Clover the Rabbit",
    "description": "Clover the Rabbit, a small standing rabbit in the ildikko style: very tall ears, eyeballs with "
                   "pink lids, a white muzzle, big feet.",
    "colours": {"fur": "#9aa0a8", "white": "#f4f1ea", "pink": "#ee9db0", "lid": "#eeb5c2", "in": "#e9c9cf", "orange": "#e8731c", "leaf": "#3f9a3a"},
    "body": {"counts": "6 12 18 24 30 30x6 26 22 22x2 18 16", "colour": "fur",
             "zones": []},
    "head": {"counts": "6 12 18 24 30 36 42 42x6 36 30 24 18 12 6", "colour": "fur", "sink": 6},
    "googly_eyes": _lids('fur', 'lid', 7.6, 15, size=16, lid=0.32, tilt=14,
                         L={"gaze": [0.3, 0.1]}, R={"gaze": [0.3, 0.1], "lid": 0.4}),
    "muzzle": {"counts": "ch5 14 20 20x2", "colour": "white", "round": 13.6, "up": -0.2},
    "mouth": {"on": "muzzle", "round": 3.2, "az0": 180, "width": 55, "smile": 0.9, "mm": 1.6, "corners": False},
    "ears": {"counts": "4 6 8 10 12 12x18 10 8", "colour": "fur", "flatten": 0.7, "round": 3.2, "az": 30,
             "dir": [0.22, 1, -0.05], "bend": {"deg": 25, "at": 12, "over": 8, "toward": [1, 0, 0.2]}},
    "arm": {"counts": "6 10 10x2 8 8x10", "colour": "fur", "at": {"round": 12.5, "az": 80}},
    "leg": {"counts": "ch5 14 18 18x4 12 9 9x6", "colour": "fur", "zones": [((1, 2), 'white')], "stuff": "medium",
            "at": {"round": 3, "az": 40}, "toes": {"n": 3, "spread": 34}},
    "tail": {"counts": "6 12 12x2 8", "colour": "white", "end": "closed", "at": [[4, 180]], "dir": [0, 0.1, -1]},
    "props": [{"id": "carrot", "counts": "4 6 8 10 12 14 14x4 10 6", "colour": "orange", "on": "arm_L", "at": [2, 0],
               "dir": [-0.5, -0.4, 0.8], "sink": 3, "attach": "end"},
              {"id": "leaf", "counts": "4 6 6x6", "colour": "leaf", "flatten": 0.6, "end": "open", "stuff": "none",
               "on": "carrot", "at": [14, 0], "dir": [0.5, 0.8, -0.3], "attach": "end"},
              {"id": "leaf2", "counts": "4 6 6x5", "colour": "leaf", "flatten": 0.6, "end": "open", "stuff": "none",
               "on": "carrot", "at": [14, 180], "dir": [0.9, 0.2, -0.5], "attach": "end"}],
    "fuzz": {k_: {"length_mm": 3.2, "density": 70, "curl": 0.5, "fibre_mm": 0.4, "clear_mm": 3} for k_ in
             ("body", "head", "ear", "arm", "leg")} | {"tail": {"length_mm": 8, "density": 90, "curl": 0.8}},
    "extra_face": [{"type": "satin", "on": "muzzle", "at": {"round": 1.4, "az": 0}, "width_mm": 7, "height_mm": 5,
                    "shape": "triangle", "colour": "pink", "lift_mm": 0.5}],
}

# a quadruped: the body lies along, four straight legs with hooves, a long muzzle, tall ears, a mane and a tail
DONKEY = {
    "name": "donkey_olive", "title": "Olive the Donkey",
    "description": "Olive the Donkey, a four-legged toy in the ildikko style who refuses to move until asked "
                   "nicely: a long pale muzzle, tall ears, a wool mane, hooves.",
    "colours": {"coat": "#8d8274", "muz": "#e9dfcd", "hoof": "#3a2f2a", "mane": "#3a2f2a", "lid": "#7a6f62",
                "in": "#e2c2b6"},
    "body": {"counts": "6 12 18 24 30 36 36x16 30 24 20", "colour": "coat"},
    "head": {"counts": "6 12 18 24 30 36 40 40x6 36 30 24 18 12 6", "colour": "coat", "sink": 8},
    "googly_eyes": _lids('coat', 'lid', 7.0, 20, size=16, lid=0.45, tilt=14,
                         L={"gaze": [0.2, 0.0]}, R={"gaze": [0.25, 0.05]}),
    "muzzle": {"counts": "ch7 18 24 28 28x7", "colour": "muz", "round": 13.2, "up": -0.45},
    "mouth": {"on": "muzzle", "round": 6.2, "az0": 180, "width": 60, "smile": 1.0, "mm": 1.8, "corners": False},
    "ears": {"counts": "4 6 8 10 12 14 14x9 12 10", "colour": "coat", "flatten": 0.7, "round": 3.4, "az": 34,
             "dir": [0.35, 1, -0.1]},
    "arm": {"counts": "8 14 14x3 11 11x12", "colour": "coat", "zones": [((1, 4), 'hoof')], "stuff": "medium",
            "at": {"round": 20, "az": 28}},
    "leg": {"counts": "8 14 14x3 11 11x12", "colour": "coat", "zones": [((1, 4), 'hoof')], "stuff": "medium",
            "at": {"round": 6, "az": 28}},
    "tail": {"counts": "4 6 6x12", "colour": "coat", "zones": [((1, 4), 'mane')], "at": [[2, 180]],
             "dir": [-0.4, 0.3, -0.8], "bend": {"deg": 80, "at": 9, "over": 5, "toward": [0, -1, 0]}},
    "crest": {"counts": "6 10 12 12x3 10", "colour": "mane", "flatten": 0.75,
              "at": [[1.2, 180, [0, 1, 0.45]], [4.5, 180, [0, 1, -0.2]], [8.5, 180, [0, 0.8, -0.6]],
                     [12.5, 180, [0, 0.45, -0.9]]], "dir": [0, 1, 0]},
    "fuzz": {"crest": {"length_mm": 13, "density": 150, "curl": 1.2, "fibre_mm": 0.5, "segments": 6, "droop": 0.12},
             "tail": {"length_mm": 5, "density": 50, "colour": "mane"}},
    "extra_face": [{"type": "stitch", "on": "muzzle", "points": [[1.8, 28], [2.8, 42]], "colour": "dark",
                    "thickness_mm": 2.2, "mirror": True}],
}


# a dragon: a long muzzle with nostrils, horns, flat motifs for the wings and the row of back spikes, a long
# tail on a wire, a pale belly
DRAGON = {
    "name": "dragon_ember", "title": "Ember the Dragon",
    "description": "Ember the Dragon, a wired sitting dragon in the ildikko style who is afraid of his own sneeze: "
                   "a long muzzle, horns, crocheted wings, a row of back spikes, a long curled tail.",
    "colours": {"skin": "#3f9a6a", "belly": "#e7d58a", "spike": "#e8862a", "horn": "#efe6cf", "lid": "#2f7d55",
                "wing": "#e8862a", "pink": "#ee8fa0"},
    "body": {"counts": "6 12 18 24 30 36 40 40x6 36 32 32x3 28 24 24x2 20", "colour": "skin"},
    "head": {"counts": "6 12 18 24 30 36 42 46 46x6 42 36 30 24 18 12 6", "colour": "skin", "sink": 7},
    "googly_eyes": _lids('skin', 'lid', 7.4, 17, size=19, lid=0.3, tilt=-4,
                         L={"gaze": [0.3, 0.1]}, R={"gaze": [0.3, 0.1], "lid": 0.2}),
    "muzzle": {"counts": "ch9 22 28 32 32x8", "colour": "skin", "round": 14.6, "up": -0.25},
    "mouth": {"on": "muzzle", "round": 6.0, "az0": 180, "width": 70, "smile": 1.6, "mm": 2.0, "corners": False},
    "horn": {"counts": "4 6 8 9 9x4", "colour": "horn", "at": [[3.4, 48]], "dir": [0.55, 1, -0.2],
             "bend": {"deg": 40, "at": 4, "over": 4, "toward": [0, 0.3, -1]}},
    "ears": {"counts": "4 6 8 10 12 12x3 10", "colour": "skin", "flatten": 0.75, "round": 8.5, "az": 96,
             "dir": [1, 0.35, -0.2]},
    "arm": {"counts": "6 10 12 12x2 9 9x18", "colour": "skin", "at": {"round": 17, "az": 72},
            "toes": {"n": 4, "spread": 32}},
    "leg": {"counts": "6 12 16 18 18x3 13 11 11x16", "colour": "skin", "stuff": "medium", "at": {"round": 4, "az": 50},
            "toes": {"n": 4, "spread": 32}},
    "tail": {"counts": "4 5 6 7 8 9 10 11 12 12x4 14 14x4 16 16x4 18 18x3", "colour": "skin", "at": [[3.2, 180]],
             "dir": [0.1, -0.1, -1],
             "bend": {"deg": 70, "at": 18, "over": 6, "toward": [1, 0.1, 0.2],
                      "then": [{"deg": 100, "at": 8, "over": 6, "twist": 0}]}},
    "motifs": [
        {"id": "wing", "motif": {"kind": "triangle", "width": 16, "ends": "one", "sew": "side"}, "colour": "wing",
         "sew": [{"on": "body", "at": [15, 150], "dir": [1, 0.9, -0.6], "face": [0.2, 0.1, 1], "mirror": True}]},
        {"id": "spike", "motif": {"kind": "leaf", "chain": 6, "tall": "dc", "tip": "picot"}, "colour": "spike",
         "sew": [{"on": "head", "at": [3, 180], "dir": [0, 1, -0.4], "face": [1, 0, 0]},
                 {"on": "head", "at": [8, 180], "dir": [0, 0.6, -1], "face": [1, 0, 0]},
                 {"on": "head", "at": [13, 180], "dir": [0, 0.1, -1], "face": [1, 0, 0]},
                 {"on": "body", "at": [17, 180], "dir": [0, 0.5, -1], "face": [1, 0, 0]},
                 {"on": "body", "at": [12, 180], "dir": [0, 0.2, -1], "face": [1, 0, 0]},
                 {"on": "body", "at": [7, 180], "dir": [0, -0.1, -1], "face": [1, 0, 0]}]},
    ],
    "extra_face": [{"type": "stitch", "on": "muzzle", "points": [[1.6, 24], [2.6, 40]], "colour": "dark",
                    "thickness_mm": 2.2, "mirror": True},
                   {"type": "satin", "on": "body", "at": {"round": 9, "az": 0}, "width_mm": 30, "height_mm": 36,
                    "shape": "oval", "colour": "belly"}],
}

SHEETS = {'elf-fritzi': (ELF, 'lying'), 'elf-fritzi-stand': (ELF, 'stand'), 'elf-fritzi-wave': (ELF, 'wave'),
          'monster-grumble': (MONSTER, 'boo'), 'dog-biscuit': (DOG, 'sit'), 'professor-ludo': (PROF, 'think'),
          'rabbit-clover': (RABBIT, 'stand'), 'donkey-olive': (DONKEY, 'four'), 'dragon-ember': (DRAGON, 'sit')}


def _save(sp, path):
    """Write a spec only when it changed, so an unchanged toy keeps its built model."""
    import json, os
    txt = json.dumps(sp, indent=1)
    if not os.path.exists(path) or open(path).read() != txt:
        open(path, 'w').write(txt)


def main():
    import json, os
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ildikko', 'cast')
    for slug, (sheet, pose) in SHEETS.items():
        sp = figure(sheet, pose)
        _save(sp, os.path.join(out, slug + '.json'))
        print(slug, len(sp['parts']), 'parts')
    from ildikko_more import MORE_SHEETS, MORE_SMALL
    for slug, (sheet, pose) in MORE_SHEETS.items():
        sp = figure(sheet, pose)
        _save(sp, os.path.join(out, slug + '.json'))
        print(slug, len(sp['parts']), 'parts')
    for slug, sheet in list(SMALL.items()) + list(MORE_SMALL.items()):
        sp = toy(sheet)
        _save(sp, os.path.join(out, slug + '.json'))
        print(slug, len(sp['parts']), 'parts')


if __name__ == '__main__':
    main()
