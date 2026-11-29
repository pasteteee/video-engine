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

import numpy as np
import math

STYLE = {
    'ildikko': dict(
        # cotton: tight, crisp V stitches with a slight sheen, colours clean and bright
        yarn=dict(YARN_BUMP=1.1, YARN_DIST=0.0026, YARN_AO=0.9, YARN_SHEEN=0.22, YARN_SAT=1.08),
        rough=0.72, subsurface=0.04,
        # black safety eyes read black in a white studio: less mirror, one soft catchlight
        eye_rough=0.22, eye_coat=0.35, eye_spec=0.2,
        tile='_cotton',            # stitch_tile.py cotton: tight sc with the round bar
        studio='white',
        # AgX turns saturated cotton reds coral; the plain display transform keeps them deep, as on her photos
        view='Standard', look='None', exposure=-0.62,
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


# Expression presets for googly eyes (merged into every googly_eyes entry) and the mouth line:
# lid = share of the eye the upper lid covers, tilt = slant (+ outer corner down: sad/sleepy, - inner corner down:
# angry), lower = lower lid, gaze = [toward the nose, down] in eye radii, L/R = per-eye overrides, mouth = curve of the
# embroidered 'mouth' line (+1 as drawn, 0 flat, -1 upside down).
EMOTIONS = {
    'sly':       dict(lid=0.42, tilt=10, lower=0.0, gaze=[0.22, 0.0], mouth=1.0),
    'happy':     dict(lid=0.18, tilt=8, lower=0.12, gaze=[0.15, 0.05], mouth=1.4),
    'angry':     dict(lid=0.5, tilt=-26, lower=0.1, gaze=[0.28, 0.08], mouth=-0.8),
    'surprised': dict(lid=0.02, tilt=0, lower=0.0, gaze=[0.0, -0.1], mouth=0.2, pupil_scale=0.75),
    'sad':       dict(lid=0.38, tilt=24, lower=0.0, gaze=[0.1, 0.25], mouth=-1.0),
    'sleepy':    dict(lid=0.66, tilt=12, lower=0.14, gaze=[0.1, 0.1], mouth=0.3),
    'asleep':    dict(lid=0.97, tilt=6, lower=0.1, mouth=0.2),
    'crazy':     dict(lid=0.1, tilt=0, lower=0.0, L=dict(gaze=[0.42, -0.25], lid=0.05),
                      R=dict(gaze=[-0.2, 0.25], lid=0.3, tilt=-10), mouth=1.2),
    'in_love':   dict(lid=0.3, tilt=18, lower=0.0, L=dict(gaze=[0.2, -0.3]), R=dict(gaze=[0.3, -0.35]), mouth=1.2),
}


def emote(spec, name, eyes=None):
    """A copy of a style spec wearing an EMOTIONS preset: on all googly_eyes (or the ids in `eyes`) and the 'mouth'."""
    sp = copy.deepcopy(spec)
    em = dict(EMOTIONS[name])
    mc = em.pop('mouth', None)
    ps = em.pop('pupil_scale', None)
    for g in sp.get('googly_eyes', []):
        if eyes and g.get('id', 'eyeball') not in eyes:
            continue
        for k in ('L', 'R', 'gaze', 'lower'):
            g.pop(k, None)
        g.update(copy.deepcopy(em))
        if ps:
            g['pupil_mm'] = g.get('size', 18) * 0.36 * ps
    if mc is not None:
        for f in sp.get('face', []):
            if f.get('id') == 'mouth' and f.get('type') == 'stitch':
                rm = sum(p[0] for p in f['points']) / len(f['points'])
                f['points'] = [[rm + mc * (p[0] - rm), p[1]] for p in f['points']]
    return sp


def _counts(rounds):
    counts = []
    for s in rounds:
        w = s.split()
        if w[0] == 'mr':
            counts.append(int(w[1]))
        elif w[0] == 'even':
            counts += [counts[-1]] * int(w[1])
        else:
            counts.append(int(w[0]))
    return counts


def _sides(e):
    """One mirrored entry, or (with per-eye 'L' / 'R' overrides: each eye its own lid, gaze, size) two entries."""
    if e.get('single'):                       # one eye on its own (a cyclops, a monster's third eye)
        d = dict(e, mirror=False)
        return [dict(d, _inst=e.get('id', 'eyeball'), _sgn=1.0 if d['at'].get('az', 0) >= 0 else -1.0)]
    if 'L' not in e and 'R' not in e:
        return [dict(e, _inst=None, _sgn=1.0)]
    out = []
    for sd, sgn in (('L', 1.0), ('R', -1.0)):
        d = {k: v for k, v in e.items() if k not in ('L', 'R')}
        d.update(e.get(sd, {}))
        d['mirror'] = False
        d['at'] = dict(d['at'], az=sgn * abs(d['at'].get('az', 0)))
        dv = list(d.get('dir', [0.3, 0.3, 1])); dv[0] = sgn * abs(dv[0]); d['dir'] = dv
        d['_inst'], d['_sgn'] = f"{d.get('id', 'eyeball')}_{sd}", sgn
        out.append(d)
    return out


def expand(spec):
    """googly_eyes -> eyeball parts + pupils (+ zone lids for lid_style 'zone'); '_lids' tells export_ami which
    crocheted eyelid pieces to add (add_lids)."""
    sp = copy.deepcopy(spec)
    ge = sp.pop('googly_eyes', None)
    if not ge:
        return sp
    y = sp.get('yarn', {})
    st, rd = y.get('stitch_mm', 4.0), y.get('round_mm', 3.6)
    sp.setdefault('colours', {}).setdefault('eyewhite', '#ffffff')
    lids = sp.setdefault('_lids', [])
    have = set()
    for k, e0 in enumerate(ge if isinstance(ge, list) else [ge]):
        pid = e0.get('id', 'eyeball' if k == 0 else f'eyeball{k}')
        e0 = dict(e0, id=pid)
        for e in _sides(e0):
            size = float(e.get('size', 18))
            rounds = e.get('rounds') or _ball_rounds(size, st, rd)
            nr = len(_counts(rounds))
            lid = float(e.get('lid', 0.38))
            tilt = float(e.get('tilt', 0.0))
            c0 = 1 - 2 * lid
            zone_lid = e.get('lid_style', 'piece') == 'zone'
            if pid not in have:
                part = dict(id=pid, name_en='eyeball', name_ru='глазное яблоко', rounds=rounds, colour='eyewhite',
                            end='closed', stuff='firm')
                sp['parts'].append(part)
                have.add(pid)
            else:
                part = next(p for p in sp['parts'] if p['id'] == pid)
            inst = e['_inst']
            mir = inst is None
            if zone_lid and lid > 0.02:
                th = [math.pi * (r - 0.5) / nr for r in range(1, nr + 1)]
                arm = [(r, math.degrees(math.acos(max(-1.0, min(1.0, c0 / math.sin(th[r - 1]))))))
                       for r in range(1, nr + 1) if math.sin(th[r - 1]) > c0 + 1e-3]
                if arm:
                    r0 = arm[0][0] - 0.5
                    poly = [[r0, tilt]] + [[r, tilt + w] for r, w in arm] + [[nr + 0.5, tilt]] + \
                           [[r, tilt - w] for r, w in reversed(arm)]
                    part['colours'] = [{'shape': poly, 'colour': e['skin']}]
            else:
                lids.append(dict(inst=inst or pid, mirror=mir, dir=e.get('dir', [0.3, 0.3, 1]), sgn=e['_sgn'],
                                 egg=float(e.get('egg', 1.15)), dome=float(e.get('pupil_dome', 0.45)),
                                 lid=lid, tilt=tilt, lower=float(e.get('lower', 0.0)),
                                 lower_tilt=float(e.get('lower_tilt', 0.0)),
                                 colour=e.get('lid_colour', e['skin']), thick=float(e.get('lid_mm', y.get('thickness_mm', 1.7) * 1.1)),
                                 hood=float(e.get('hood', 35)),
                                 socket=float(e.get('socket', 0.0)),
                                 socket_colour=e.get('socket_colour', e.get('lid_colour', e['skin'])),
                                 socket_thick=float(e.get('socket_mm', y.get('thickness_mm', 1.7) * 1.1))))
            ent = {'part': pid, 'on': e['on'], 'at': e['at'], 'attach': 'end', 'dir': e.get('dir', [0.3, 0.3, 1]),
                   'mirror': mir, 'sink': e.get('sink', round(0.22 * size, 1))}   # domes seated about a third in (sink is from the ball's edge)
            if inst:
                ent['name'] = inst
            idx = max(i for i, a in enumerate(sp['assembly']) if a['part'] == e['on'] or a.get('name') == e['on'])
            sp['assembly'].insert(idx + 1, ent)
            # pupil: just under the lid edge, toward the nose by gaze[0] (share of the radius; negative = outward),
            # lower by gaze[1]; it touches the lid as on the photos
            R = size / 2
            pm = float(e.get('pupil_mm', size * 0.36))
            g = e.get('gaze', [0.25, 0.0])
            # at rest a little under the centre; the lid hides at most about a third of the pupil
            yv = min(-0.05, c0 - 0.35 * pm / (2 * R)) - float(g[1])
            xv = float(g[0])                      # toward the nose
            rr = min(0.92, math.hypot(xv, yv))
            left = -xv if mir or e['_sgn'] > 0 else xv      # toward the nose: -X on the left eye, +X on the right
            az = math.degrees(math.atan2(left, yv))
            rnd = math.asin(rr) / math.pi * nr + 0.5
            if lid >= 0.9:                         # shut: no pupil under the lid
                continue
            sp.setdefault('face', []).append(
                {'type': 'safety_eye', 'on': inst or pid, 'at': {'round': rnd, 'az': az},
                 'size_mm': pm, 'mirror': mir, 'sink': e.get('pupil_sink', 0.5), 'highlight': e.get('highlight', 0.0),
                 'id': f'{inst or pid}_pupil'})
    return sp


def _hex(c, colours):
    h = colours.get(c, c)
    h = h.lstrip('#')
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def lid_mesh(c, R, n, up, side, lid, tilt, thick, st, rd, lower=False, hood=0.0, nu=48, nv=14, nb=10):
    """A crocheted eyelid over a ball (c, R): a shell cap of thickness `thick` covering the part of the ball above
    (or, lower=True, below) the plane at 1-2*lid of its height seen along n, slanted by tilt degrees about n, ending in
    a rolled edge. Returns V, F, UV, N."""
    t = math.radians(tilt)
    a = math.cos(t) * up + math.sin(t) * side          # cap axis: 'up' turned about n
    if lower:
        a = -a
    # a hood: the cap leans back so its front edge stays put while the back of it runs into the head
    h = math.radians(hood)
    a = math.cos(h) * a - math.sin(h) * n
    a /= np.linalg.norm(a)
    b1 = np.cross(a, n); b1 /= np.linalg.norm(b1)
    b2 = np.cross(a, b1)
    c0 = 1 - 2 * lid
    alpha = min(math.pi * 0.97, math.acos(max(-0.95, min(0.97, c0))) + h)
    Ro = R + thick
    V, UV, NN = [], [], []
    phis = np.linspace(0, 2 * np.pi, nu + 1)
    ths = np.linspace(0, alpha, nv)
    rows = []
    for th in ths:
        rows.append([(Ro, th, 0.0)])
    # rolled edge: from the outer surface over the edge back to the ball (a half turn of the roll)
    for k, be in enumerate(np.linspace(0, np.pi, nb)[1:]):
        rows.append([(None, alpha, be)])
    ring_v = 0.0
    for j, row in enumerate(rows):
        r_, th, be = row[0]
        for i, ph in enumerate(phis):
            d = math.cos(th) * a + math.sin(th) * (math.cos(ph) * b1 + math.sin(ph) * b2)
            if r_ is not None:
                p = c + Ro * d
                nrm = d
            else:
                et = -math.sin(th) * a + math.cos(th) * (math.cos(ph) * b1 + math.sin(ph) * b2)
                rc = R + thick / 2
                nrm = math.cos(be) * d + math.sin(be) * et
                p = c + rc * d + (thick / 2) * nrm
            V.append(p); NN.append(nrm)
            UV.append([ph * max(Ro * math.sin(th), st * 0.5) / st, 0.0])
        rows[j] = None
    V = np.array(V)
    # v: arc length along the cap / rolled edge, in rounds
    nrow = len(V) // (nu + 1)
    P = V.reshape(nrow, nu + 1, 3)
    seg = np.linalg.norm(np.diff(P, axis=0), axis=2).mean(1)
    vv = np.concatenate([[0], np.cumsum(seg)]) / rd
    UVa = np.array(UV).reshape(nrow, nu + 1, 2)
    UVa[:, :, 1] = vv[:, None]
    F = []
    for j in range(nrow - 1):
        for i in range(nu):
            q0 = j * (nu + 1) + i
            F.append([q0, q0 + 1, q0 + nu + 2])
            F.append([q0, q0 + nu + 2, q0 + nu + 1])
    return V, np.array(F, np.int32), UVa.reshape(-1, 2), np.array(NN)


def add_lids(out, sp):
    """Crocheted eyelids (separate pieces sewn onto the eyeballs, in their own colour) for export_ami's parts."""
    import numpy as _np
    y = sp.get('yarn', {})
    st, rd = y.get('stitch_mm', 4.0), y.get('round_mm', 3.6)
    # every eyeball's fitted sphere, so a lid can stop at the plane between two touching eyes
    balls = {}
    for L in sp.get('_lids', []):
        for inst in ([L['inst'] + '_L', L['inst'] + '_R'] if L['mirror'] else [L['inst']]):
            b = next((o for o in out if o['name'] == inst), None)
            if b is not None:
                Vb = b['V'].astype(float)
                A = _np.hstack([2 * Vb, _np.ones((len(Vb), 1))])
                sol = _np.linalg.lstsq(A, (Vb ** 2).sum(1), rcond=None)[0]
                balls[inst] = (sol[:3], math.sqrt(max(sol[3] + sol[:3] @ sol[:3], 1e-6)))

    def clip(V, inst):
        c, R = balls[inst]
        for o, (c2, R2) in balls.items():
            dd = _np.linalg.norm(c2 - c)
            if o == inst or dd > (R + R2) * 1.15:
                continue
            m = (c2 - c) / dd
            mid = c + m * dd * R / (R + R2)
            over = (V - mid) @ m
            V = V - _np.outer(_np.maximum(over, 0.0), m)
        return V

    for L in sp.get('_lids', []):
        insts = [L['inst'] + '_L', L['inst'] + '_R'] if L['mirror'] else [L['inst']]
        for inst in insts:
            ball = next((o for o in out if o['name'] == inst), None)
            if ball is None:
                print('lid: no part', inst)
                continue
            Vb = ball['V'].astype(float)
            A = _np.hstack([2 * Vb, _np.ones((len(Vb), 1))])
            sol = _np.linalg.lstsq(A, (Vb ** 2).sum(1), rcond=None)[0]
            c = sol[:3]; R = math.sqrt(max(sol[3] + sol[:3] @ sol[:3], 1e-6))
            sgn = -1.0 if inst.endswith('_R') and L['mirror'] else L['sgn']
            dv = _np.array(L['dir'], float)
            if L['mirror'] and inst.endswith('_R'):
                dv[0] = -dv[0]
            n = dv / _np.linalg.norm(dv)
            up = _np.array([0, 1.0, 0]) - n * n[1]; up /= _np.linalg.norm(up)
            side = _np.cross(up, n)                     # toward -X for a forward n ... sign fixed below
            if side[0] * sgn < 0:
                side = -side                            # 'side' points outward (away from the nose)
            # egg-shaped eyeball (taller than wide, as hers): stretch it along 'up' about its centre; the lid and the
            # pupil follow the same stretch. The pupil is a low dome (a safety eye seen from the front), not a bead.
            k = L.get('egg', 1.0)
            S = _np.eye(3) + (k - 1.0) * _np.outer(up, up)
            ball['V'] = (c + (Vb - c) @ S.T).astype(_np.float32)
            pup = next((o for o in out if o['name'] == f'eye@{inst}'), None)
            if pup is not None:
                Vp = pup['V'].astype(float)
                pc = Vp[:len(Vp)].mean(0)
                npup = pc - c; npup /= _np.linalg.norm(npup)
                pc2 = c + (pc - c) @ S.T
                d = Vp - pc
                along = d @ npup
                d = d - _np.outer(along * (1 - L.get('dome', 0.45)), npup)
                pup['V'] = (pc2 + d - npup * R * 0.04).astype(_np.float32)
            col = _hex(L['colour'], sp.get('colours', {}))
            parts = []
            if L['lid'] > 0.02:
                parts.append(lid_mesh(c, R, n, up, side, L['lid'], L['tilt'], L['thick'], st, rd, hood=L.get('hood', 35)))
            if L['lower'] > 0.02:
                parts.append(lid_mesh(c, R, n, up, side, L['lower'], -L['lower_tilt'], L['thick'] * 0.8, st, rd,
                                      lower=True, hood=L.get('hood', 35) * 0.5))
            cols = [col] * len(parts)
            if L.get('socket', 0) > 0.02:
                # eye socket (her Frank): an open cup in the lid colour wrapping the back of the ball, its rolled rim
                # a thin ring around the white seen from the front
                parts.append(lid_mesh(c, R, up, -n, side, L['socket'], 0.0, L['socket_thick'], st, rd))
                cols.append(_hex(L['socket_colour'], sp.get('colours', {})))
            parts = [(c + (clip(V, inst) - c) @ S.T, F, UV, N) for V, F, UV, N in parts]
            for q, (V, F, UV, N) in enumerate(parts):
                col = cols[q]
                out.append(dict(name=f'lid{q}@{inst}', piece=ball['piece'], mat=0, V=V.astype(_np.float32), F=F,
                                C=_np.tile(_np.array(col, _np.float32), (len(V), 1)), N=N.astype(_np.float32),
                                UV=UV.astype(_np.float32), H=_np.ones(len(V), _np.float32), fid=None))


def add_fuzz(out, sp, seed=7):
    """Fuzzy yarn (mohair, brushed or eyelash yarn): `_fuzz` = {part id: {length_mm, density (fibres per cm2),
    curl 0..1, droop 0..1, fibre_mm, colour}}. Every fibre is a thin tapered ribbon of three segments growing from
    a random point of the piece along its normal, bent a little; they go into the model as plain-fibre meshes
    (named like fringe), so every renderer of the toy shows them."""
    from amikit.toy import hex_rgb
    rng = np.random.default_rng(seed)
    fz = sp['_fuzz']
    new = []
    for o in out:
        piece = o['piece']
        if o['mat'] != 0 or '@' in o['name'] or '#' in o['name']:
            continue
        base = piece[:-2] if piece[-2:] in ('_L', '_R') else piece
        f = fz.get(piece) or fz.get(base) or next(
            (v for k_, v in fz.items() if piece.startswith(k_) and piece[len(k_):].strip('_LR0123456789') == ''), None)
        if not f:
            continue
        V, F, N = o['V'].astype(float), o['F'], o['N'].astype(float)
        e1, e2 = V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]
        ar = np.linalg.norm(np.cross(e1, e2), axis=1) / 2
        n = int(ar.sum() / 100.0 * float(f.get('density', 60)))
        if n < 1:
            continue
        fi = rng.choice(len(F), n, p=ar / ar.sum())
        u, v = rng.random(n), rng.random(n)
        sw = u + v > 1
        u[sw], v[sw] = 1 - u[sw], 1 - v[sw]
        w0 = 1 - u - v
        tri = F[fi]
        root = w0[:, None] * V[tri[:, 0]] + u[:, None] * V[tri[:, 1]] + v[:, None] * V[tri[:, 2]]
        nr = w0[:, None] * N[tri[:, 0]] + u[:, None] * N[tri[:, 1]] + v[:, None] * N[tri[:, 2]]
        nr /= np.maximum(np.linalg.norm(nr, axis=1, keepdims=True), 1e-9)
        # keep the face readable: no fibres right next to eyes, embroidery and felt on this piece
        clear = float(f.get('clear_mm', 2.5))
        near = [q_['V'] for q_ in out if q_['piece'] == piece and (q_['mat'] != 0 or q_['name'].startswith('thread@'))]
        if clear > 0 and near:
            from scipy.spatial import cKDTree
            keep = cKDTree(np.concatenate(near).astype(float)).query(root)[0] > clear
            root, nr, n = root[keep], nr[keep], int(keep.sum())
            if n < 1:
                continue
        L = float(f.get('length_mm', 6.0)) * (0.55 + 0.9 * rng.random(n))
        curl, droop = float(f.get('curl', 0.5)), float(f.get('droop', 0.15))
        r1 = rng.normal(size=(n, 3)); r1 -= (r1 * nr).sum(1, keepdims=True) * nr
        r1 /= np.maximum(np.linalg.norm(r1, axis=1, keepdims=True), 1e-9)
        r2 = rng.normal(size=(n, 3))
        d = nr + float(f.get('splay', 0.5)) * r1 * rng.random((n, 1))
        wd = np.cross(d, r2); wd /= np.maximum(np.linalg.norm(wd, axis=1, keepdims=True), 1e-9)
        hw = float(f.get('fibre_mm', 0.5)) / 2
        K = int(f.get("segments", 4))
        P = [root - nr * 0.3]
        for i in range(1, K):
            d = d + curl * 0.55 * r2 * (i / K) + droop * np.array([0.0, -1.0, 0.0]) * i
            d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
            P.append(P[-1] + d * (L / (K - 1))[:, None])
        Vn = np.zeros((n, K, 2, 3))
        for i in range(K):
            tw = hw * (1.0 - 0.75 * i / (K - 1))
            Vn[:, i, 0] = P[i] - wd * tw
            Vn[:, i, 1] = P[i] + wd * tw
        Vn = Vn.reshape(-1, 3)
        base_i = (np.arange(n) * K * 2)[:, None]
        q = []
        for i in range(K - 1):
            a, b, c, e = 2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 3
            q += [base_i + [a, b, e], base_i + [a, e, c]]
        Fn = np.concatenate(q).astype(np.int32)
        col = np.array(hex_rgb(sp['colours'].get(f.get('colour'), f.get('colour', '#ffffff'))), float) if f.get('colour') \
            else o['C'].astype(float).mean(0)
        col = np.clip(col * (0.92 + 0.16 * rng.random((n, 1))) + float(f.get('pale', 0.06)), 0, 1)
        Cn = np.repeat(col, K * 2, axis=0)
        Nn = np.repeat(0.6 * nr + 0.4 * np.array([0.0, 0.3, 1.0]), K * 2, axis=0)
        Nn /= np.maximum(np.linalg.norm(Nn, axis=1, keepdims=True), 1e-9)
        new.append(dict(name=f'fringe@{piece}#fuzz', piece=piece, mat=0, V=Vn.astype(np.float32), F=Fn,
                        C=Cn.astype(np.float32), N=Nn.astype(np.float32), UV=np.zeros((len(Vn), 2), np.float32),
                        H=np.ones(len(Vn), np.float32), fid=None))
    out.extend(new)
