"""Self-check of a built toy before anyone sees it: finds pieces that float off the piece they are sewn to, pieces
buried in it, and pieces that cut deep into something they are not sewn to; then renders close-ups of every prop,
the face and every flagged piece into one sheet.

    python3 selfcheck.py ildikko/cast/dog-biscuit.json [--out DIR] [--no-render]

Exit code 1 when a geometric problem is found. Limits (mm / shares) are at the top; a spec can silence a known,
intended contact with "_check_ok": ["pieceA~pieceB", ...]."""
import json, os, pickle, subprocess, sys
import numpy as np
from scipy.spatial import cKDTree

GAP_MM = 2.0          # a sewn piece's nearest point may be this far from its parent
BURIED = 0.7          # share of a child's surface inside its parent
CUT_SHARE, CUT_MM = 0.12, 2.5     # share of a piece deeper than CUT_MM inside a piece it is not sewn to


def base(n):
    n = n.split('#')[0]
    for suf in ('_L', '_R'):
        if n.endswith(suf):
            n = n[:-2]
    return n.rstrip('0123456789')


def inside(A, B, depth):
    """Share of A's vertices deeper than `depth` mm inside B (nearest vertex of B, along its normal)."""
    d, j = B['tree'].query(A['V'])
    sd = ((A['V'] - B['V'][j]) * B['N'][j]).sum(1)
    # only points right under B's surface count: near it and roughly along its normal (a far point's sign means
    # nothing, and a point past an open rim projects onto the rim sideways)
    return float(((sd < -depth) & (d < 14.0) & (-sd > 0.8 * d)).mean())


def pierces(A, B):
    """For a thin cover B (a worn hat, a shell, a skirt): the share of A that pokes through B's fabric away from
    its rim. Lying under the cover or coming out below its rim is fine; going through the fabric is not."""
    d, j = B['tree'].query(A['V'])
    sd = ((A['V'] - B['V'][j]) * B['N'][j]).sum(1)
    m = (d < 6.0) & (np.abs(sd) > 0.8 * d)
    if B.get('rim') is not None:
        m &= B['rim'].query(B['V'][j])[0] > 7.0
    return float(min((m & (sd > 1.0)).sum(), (m & (sd < -1.0)).sum())) / max(1, len(A['V']))


def check(spec_path):
    from ildikko import expand
    sp = expand(json.load(open(spec_path)))
    pkl = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.path.basename(spec_path)[:-5] + '.ami.pkl')
    if not os.path.exists(pkl) or os.path.getmtime(pkl) < os.path.getmtime(spec_path):
        # never judge a stale model: rebuild it when the spec is newer
        import subprocess, sys
        subprocess.run([sys.executable, 'export_ami.py', spec_path], check=True, stdout=subprocess.DEVNULL,
                       cwd=os.path.dirname(os.path.abspath(__file__)))
    d = pickle.load(open(pkl, 'rb'))
    P = {}
    for o in d['parts']:
        if o['mat'] == 0 and '@' not in o['name'] and '#' not in o['name']:
            V = o['V'].astype(float)
            P[o['name']] = dict(V=V, N=o['N'].astype(float), tree=cKDTree(V), c=V.mean(0))
            # the free edge of an open piece: its last round (UV v counts rounds)
            rv = np.asarray(o['UV'])[:, 1]
            P[o['name']]['rim'] = cKDTree(V[rv >= rv.max() - 0.6])
    on = {}
    for a in sp['assembly']:
        if a.get('on'):
            on[a.get('name', a['part'])] = a['on']
            on[a['part']] = a['on']
    flat = {p['id'] for p in sp['parts'] if p.get('motif') or p.get('flat') or p.get('cord') or
            float(p.get('flatten', 0) or 0) >= 0.6 or str(p.get('rounds', [''])[0]).startswith('ring')}
    covers = {a.get('name', a['part']) for a in sp['assembly'] if a.get('wear') or a.get('around')}
    ok = set(sp.get('_check_ok', []))
    probs = []

    def parent_of(n):
        par = on.get(n) or on.get(n[:-2] if n[-2:] in ('_L', '_R') else n) or on.get(base(n))
        if not par:
            return None
        side = n[-2:] if n[-2:] in ('_L', '_R') else ''
        for cand in (par, par + side, par + '_L'):
            if cand in P:
                return cand
        return next((k for k in P if base(k) == base(par)), None)

    names = list(P)
    par = {n: parent_of(n) for n in names}
    for n in names:
        p = par[n]
        if p is None or p == n:
            continue
        gap = float(P[p]['tree'].query(P[n]['V'])[0].min())
        if gap > GAP_MM:
            probs.append(('floating', n, p, f'{gap:.1f} mm off the piece it is sewn to'))
        bur = inside(P[n], P[p], 0.5)
        if bur > BURIED and base(n) not in flat and not sp.get('_fuzz', {}).get(base(n)):
            probs.append(('buried', n, p, f'{bur:.0%} of it is inside its parent'))
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if par[a] == b or par[b] == a or f'{a}~{b}' in ok or f'{b}~{a}' in ok or f'{base(a)}~{base(b)}' in ok \
                    or f'{base(b)}~{base(a)}' in ok:
                continue
            if base(a) in flat or base(b) in flat or base(a) == base(b):      # a mirrored pair may meet
                continue
            if np.linalg.norm(P[a]['c'] - P[b]['c']) > 120:
                continue
            small, big = (a, b) if len(P[a]['V']) <= len(P[b]['V']) else (b, a)
            cov = next((x for x in (a, b) if x in covers or base(x) in covers), None)
            if cov:
                other = b if cov == a else a
                sh = pierces(P[other], P[cov])
                if sh > 0.03:
                    probs.append(('pierces', other, cov, f'{sh:.0%} of it pokes through the fabric'))
                continue
            sh = inside(P[small], P[big], CUT_MM)
            if sh > CUT_SHARE:
                probs.append(('cuts', small, big, f'{sh:.0%} of it is more than {CUT_MM} mm inside'))
    return sp, d, probs


def main():
    out = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else '/tmp/selfcheck'
    args = [a for a in sys.argv[1:] if a.endswith('.json')]
    os.makedirs(out, exist_ok=True)
    bad = 0
    for spec_path in args:
        slug = os.path.basename(spec_path)[:-5]
        sp, d, probs = check(spec_path)
        print(f'== {slug}: {len(probs)} problem(s)')
        for k, a, b, msg in probs:
            print(f'   {k:9s} {a} / {b}: {msg}')
        bad += len(probs)
        json.dump([dict(kind=k, piece=a, other=b, note=m) for k, a, b, m in probs],
                  open(os.path.join(out, slug + '.json'), 'w'), indent=1)
        if '--no-render' in sys.argv:
            continue
        # close-ups: the face, every prop, every flagged piece
        props = [a['part'] for a in sp['assembly'] if a.get('on') and a['part'] not in
                 ('head', 'eyeball', 'nose', 'ear', 'hat', 'brim', 'pompom', 'braid', 'skirt', 'muzzle', 'tail', 'horn',
                  'crest', 'finger', 'boot_L', 'boot_R', 'bootpom', 'bootcuff', 'armcuff', 'wing', 'spike')
                 and not a['part'].startswith(('arm', 'leg', 'eyeball'))]
        keys = ['eyeball@10', 'eyeball@-40'] + [f'{p}@{az}' for p in dict.fromkeys(props) for az in (15, -60)] + \
               [f'{a}@30' for k, a, b, m in probs]
        keys = list(dict.fromkeys(keys))[:10]
        views = ','.join('focus:' + k for k in keys)
        pkl = os.path.join(os.path.dirname(os.path.abspath(__file__)), slug + '.ami.pkl')
        subprocess.run([sys.executable, 'lookdev.py', pkl, os.path.join(out, slug), '--views', views, '--px', '420',
                        '--samples', '12'], env=dict(os.environ, STYLE='ildikko'), stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, cwd=os.path.dirname(os.path.abspath(__file__)))
        from PIL import Image, ImageDraw
        ims = []
        for k in keys:
            key, _, az = k.partition('@')
            f = os.path.join(out, f'{slug}_focus_{key}_{az}.png')
            if os.path.exists(f):
                im = Image.open(f).convert('RGB')
                ImageDraw.Draw(im).text((8, 6), k, fill=(200, 30, 30))
                ims.append(im)
        if ims:
            w = Image.new('RGB', (420 * min(5, len(ims)), 420 * ((len(ims) + 4) // 5)), 'white')
            for i, im in enumerate(ims):
                w.paste(im, ((i % 5) * 420, (i // 5) * 420))
            w.save(os.path.join(out, slug + '_check.jpg'), quality=85)
            print('   close-ups:', os.path.join(out, slug + '_check.jpg'))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
