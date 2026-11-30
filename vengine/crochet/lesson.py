"""The lesson as a film: the hands that go with the hook and the yarn, the camera, the captions, the frames.

The yarn and the hook come from the choreography (ringwork.py) as one snapshot per frame. The hands are placed on
those snapshots: the right hand holds the hook where it is, the left hand holds the work between thumb and middle
finger and carries the working yarn over its index finger. Hands are not simulated."""
from __future__ import annotations

import os

import numpy as np

from . import hands, render, rope, skin
from .moves import unit
from .ringwork import FILLET

SCALE = 0.8                      # a 3 mm yarn in a hand about 145 mm long
PIN = np.radians(205.0)          # where on the ring the left hand holds the work

CAPTIONS = {
    "start": "Hook through the ring",
    "insert": "Insert the hook into the ring",
    "yarn over": "Yarn over",
    "pull up": "Pull up a loop",
    "yarn over 2": "Yarn over again",
    "pull through": "Pull through",
    "done": "",
    "close": "Pull the tail to close the ring",
}


def _hook_world(H, local):
    return H[9:] + H[:9].reshape(3, 3).T @ np.asarray(local, float)


def _hook_dir(H, local):
    return H[:9].reshape(3, 3).T @ np.asarray(local, float)


class Hands:
    def __init__(self, R=20.0, scale=SCALE):
        self.R = R; self.k = scale
        # the right hand, once and for all, on a hook lying along +x with its throat up
        r = hands.Hand(False, scale)
        r.place((74 + 140 * scale, 55 * scale, -8 * scale), (-0.90, -0.30, 0.25), (-0.30, 0.90, -0.30))
        for n in ("ring", "pinky"):
            r.ang[n] = np.array([0.0, 1.3, 1.5])
        r.ang["middle"] = np.array([0.0, 1.0, 1.2]); r.ang["index"] = np.array([0.0, 0.5, 0.5])
        r.thumb = np.array([0.7, 0.7, 0.3, 0.4])
        r.fit({"index": ((70, 4.0, 0), "pad", {"facing": (0, -1, 0)}), "thumb": ((80, 0.5, 4.2), "pad", {"facing": (0, 0, -1)}),
               "middle": ((84, -1.0, -4.2), "pad", {"facing": (0, 0.3, 1)})},
              w_pos=0.02, w_rot=3.0)
        self.right_local = r
        # the left hand's home: it comes up from the lower left, palm to the camera, fingers behind the work
        self.pin = np.array([R * np.cos(PIN), R * np.sin(PIN), 0.0])
        l = hands.Hand(True, scale)
        l.place(self.pin + np.array([-46.0, -37.0, -6.0]) * (scale / 0.55), (0.70, 0.61, -0.38), (-0.46, -0.01, -0.89))
        for n in ("ring", "pinky"):
            l.ang[n] = np.array([0.0, 1.05, 1.25])
        l.ang["middle"] = np.array([0.0, 0.8, 0.9]); l.ang["index"] = np.array([0.0, 0.2, 0.3])
        l.thumb = np.array([0.6, 0.6, 0.3, 0.4])
        self.left = l
        self.home = (l.o.copy(), l.ex.copy(), l.ey.copy())

    def right(self, H):
        r = self.right_local.copy()
        r.o = _hook_world(H, self.right_local.o); r.ex = _hook_dir(H, self.right_local.ex)
        r.ey = _hook_dir(H, self.right_local.ey)
        return r

    def grip(self, x, E, r=1.5):
        """How thick the work is where the left hand holds it: front and back of the held yarn under the pads."""
        held = x[:E + 1]
        d = np.hypot(held[:, 0] - self.pin[0], held[:, 1] - self.pin[1])
        near = d < 9.0
        if not near.any():
            return r, -r
        fall = 0.6 * np.maximum(0.0, d[near] - 3.0)
        return float(max(r, (held[near, 2] + r - fall).max())), float(min(-r, (held[near, 2] - r + fall).min()))

    def left_at(self, x, E, S, toF, toC, fr=None):
        """The left hand for one frame: thumb in front of the work, middle finger behind it, the working yarn
        over the index finger (S: where the strand bends; toC, toF: unit vectors along it to the work and on).
        The hand shifts and turns a little from its home to follow the yarn finger; its skin keeps clear of the
        yarn round it."""
        l = self.left
        zf, zb = self.grip(x, E)
        pin = self.pin; front = np.array([0.0, 0.0, 1.0])
        a = float(fr.get("grab", 0.0)) if fr is not None else 0.0
        if a > 0.0:
            # closing the ring: thumb and middle finger leave the work and take the end of the tail
            a = a * a * (3 - 2 * a)
            pin = self.pin * (1 - a) + fr["pinch"] * a
            zf = zf * (1 - a) + 1.5 * a; zb = zb * (1 - a) - 1.5 * a
            d = fr["pinch_dir"]
            n = front - d * (front @ d)
            if np.linalg.norm(n) > 0.2:
                front = unit(front * (1 - a) + unit(n) * a)
        inside = unit(toF + toC)                       # the finger lies in the bend of the strand
        c = float(np.clip(toF @ toC, -0.999, 0.999))
        far = min(FILLET / max(np.sqrt((1 - c) / 2.0), 0.3), 3.0 * FILLET)
        held = x[:E + 1]
        near = held[np.linalg.norm(held - pin, axis=1) < 20.0][::3]
        free = x[E + 1:]
        near2 = free[np.linalg.norm(free - S, axis=1) < 26.0][::3]
        m = l.fit({"thumb": (pin + front * (zf + 0.5), "pad", {"facing": tuple(-front)}),
                   "middle": (pin + front * (zb - 0.5), "pad"),
                   "index": (S + inside * far, "centre", {"across": [toC, toF]})},
                  home=(self.home[0] + (pin - self.pin), self.home[1], self.home[2]),   # the hand goes with its grip
                  avoid=(np.vstack([near, near2]), 1.5 - 0.2, 4.0))
        return l.copy(), m


def strand_dirs(fr, F):
    """Unit vectors along the strand at the yarn hand: back to the work and on to the ball."""
    return unit(fr["C"] - fr["S"]), unit(F - fr["S"])


def pose_hands(frames, F, R=20.0, sigma=0.0):
    """Hands for every frame: lists of (left, right). The solved poses are lightly smoothed in time."""
    hs = Hands(R)
    L = []; miss = []
    for fr in frames:
        toC, toF = strand_dirs(fr, F)
        l, m = hs.left_at(fr["x"], fr["E"], fr["S"], toF, toC, fr)
        L.append(l); miss.append(m)
    if sigma > 0 and len(L) > 4:
        k = int(3 * sigma) + 1
        wts = np.exp(-0.5 * (np.arange(-k, k + 1) / sigma) ** 2); wts /= wts.sum()
        def sm(A):
            A = np.asarray(A, float)
            P = np.concatenate([np.repeat(A[:1], k, 0), A, np.repeat(A[-1:], k, 0)])
            return np.stack([np.convolve(P[:, c], wts, mode="valid") for c in range(A.shape[1])], 1)
        O = sm([h.o for h in L]); X = sm([h.ex for h in L]); Y = sm([h.ey for h in L])
        T = sm([h.thumb for h in L])
        A = {n: sm([h.ang[n] for h in L]) for n in hands.FINGERS}
        for i, h in enumerate(L):
            h.place(O[i], X[i], Y[i]); h.thumb = T[i]
            for n in A:
                h.ang[n] = A[n][i]
    return [(l, hs.right(fr["H"])) for l, fr in zip(L, frames)], miss


def hand_gap(frame, pair, r=1.5, ksm=2.5):
    """Smallest distance from the yarn surface to the skin in one frame (negative: yarn inside a hand)."""
    P, _, G = hands.scene(pair)
    pb = np.zeros((len(P), 4))
    pb[:, :3] = 0.5 * (P[:, :3] + P[:, 3:6])
    pb[:, 3] = 0.5 * np.linalg.norm(P[:, 3:6] - P[:, :3], axis=1) + np.maximum(P[:, 6], P[:, 7])
    worst = 1e9; at = -1
    for i, q in enumerate(frame["x"]):
        for a, b in G:
            if np.min(np.linalg.norm(pb[a:b, :3] - q, axis=1) - pb[a:b, 3]) > r + 2.0:
                continue
            d, _ = render._hand_sdf(q[0], q[1], q[2], P, pb, a, b, ksm)
            if d - r < worst:
                worst = d - r; at = i
    return worst, at


# ------------------------------------------------------------------------------------------------- pictures
CAMERA = dict(eye=(-30.0, -60.0, 560.0), target=(-25.0, 0.0, 0.0), fov=24.0)      # from above the table
LOOK = dict(light_dir=(-0.35, 0.50, 0.80), plane=(0.95, 0.90, 0.87), bg=(0.95, 0.90, 0.87), grip=(0.80, 0.55, 0.14), bump=0.24)
YARN = (0.80, 0.34, 0.47)
TABLE = (0.0, 1.0, 0.0, 150.0)      # the table top under the hands: the plane y = -150


def yarns(frames, keep=None, color=YARN, r=1.8, d=1.2):
    """What the renderer needs of the yarn in the frames `keep` (all by default). The yarn's skin is carried from
    frame to frame through every frame, so its plies do not crawl, whichever frames are drawn."""
    sk = skin.Skin(r, d, color=color)
    out = {}
    for i, fr in enumerate(frames):
        sk.update(fr["x"], fr["sq"])
        if keep is None or i in keep:
            out[i] = sk.curve(fr["x"])
    return out


def scene(fr, pair, yarn):
    P, A, G = hands.scene(pair)
    return dict(yarn=yarn, H=fr["H"], prims=P, pattr=A, groups=G, ksm=4.0, plane=TABLE)


def scenes(frames, pairs, color=YARN, r=1.8, d=1.2):
    """Renderer input for every frame."""
    y = yarns(frames, None, color, r, d)
    return [scene(fr, pair, y[i]) for i, (fr, pair) in enumerate(zip(frames, pairs))]


def picture(scene, size=(540, 960), aa=2, camera=None, look=None):
    c = dict(CAMERA); c.update(camera or {})
    cam = render.camera(c["eye"], c["target"], fov_y=c["fov"])
    lk = dict(LOOK); lk.update(look or {})
    return render.render(scene, cam, size, aa=aa, look=lk)


def caption(img, text, sub=""):
    """Write the step on a picture (PIL image in, PIL image out)."""
    from PIL import ImageDraw, ImageFont
    if not text and not sub:
        return img
    W, Hh = img.size
    dr = ImageDraw.Draw(img, "RGBA")
    def font(px):
        for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf"):
            try:
                return ImageFont.truetype(f, px)
            except OSError:
                pass
        return ImageFont.load_default()
    f1 = font(int(W * 0.058)); f2 = font(int(W * 0.040))
    y = int(Hh * 0.845)
    if text:
        tw = dr.textlength(text, font=f1)
        pad = int(W * 0.03)
        dr.rounded_rectangle([(W - tw) / 2 - pad, y - pad * 0.6, (W + tw) / 2 + pad, y + f1.size + pad * 0.8],
                             radius=pad, fill=(40, 32, 36, 205))
        dr.text(((W - tw) / 2, y), text, font=f1, fill=(255, 255, 255, 255))
    if sub:
        tw = dr.textlength(sub, font=f2)
        dr.text(((W - tw) / 2, int(Hh * 0.06)), sub, font=f2, fill=(70, 56, 62, 255))
    return img


# ----------------------------------------------------------------------------------------------------- film
_JOB = {}


def _render_one(i):
    from PIL import Image
    j = _JOB
    if os.path.exists(os.path.join(j["out"], "%05d.png" % i)):      # a render that was cut short goes on from here
        return i
    img = Image.fromarray(picture(j["scenes"][i], j["size"], j["aa"], j["camera"], j["look"]))
    img = caption(img, j["text"][i], j["sub"][i])
    tmp = os.path.join(j["out"], "%05d.tmp.png" % i)
    img.save(tmp); os.replace(tmp, os.path.join(j["out"], "%05d.png" % i))
    return i


def film(frames, F, out_dir, size=(540, 960), aa=2, workers=None, camera=None, look=None, every=1, R=None,
         stitches=6):
    """Render the snapshots to numbered pictures in out_dir. Returns the list of picture paths."""
    from multiprocessing import get_context
    os.makedirs(out_dir, exist_ok=True)
    pairs, _ = pose_hands(frames, F, R or frames[0].get("R", 20.0))
    sc = scenes(frames, pairs)
    text = [CAPTIONS.get(fr.get("label", ""), "") for fr in frames]
    sub = []
    for fr in frames:
        g = fr.get("g", 0)
        sub.append("Magic ring: close" if "ring_R" in fr else "Magic ring: chain 1" if g == 0
                   else "Single crochet %d of %d" % (min(g, stitches), stitches))
    idx = list(range(0, len(frames), every))
    _JOB.update(scenes=sc, size=size, aa=aa, camera=camera, look=look, text=text, sub=sub, out=out_dir)
    with get_context("fork").Pool(workers or os.cpu_count()) as pool:
        pool.map(_render_one, idx, chunksize=4)
    return [os.path.join(out_dir, "%05d.png" % i) for i in idx]


def encode(pictures, out, fps=30):
    """Pictures to an mp4 (needs ffmpeg)."""
    import subprocess, tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        for p in pictures:
            f.write("file '%s'\nduration %.6f\n" % (os.path.abspath(p), 1.0 / fps))
        lst = f.name
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-vsync", "cfr", "-r", str(fps),
                    "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", out],
                   check=True)
    os.unlink(lst)
    return out


def make(out, stitches=6, size=(540, 960), aa=2, work_dir=None, say=print):
    """The whole lesson: a magic ring start and `stitches` single crochets into the ring, as an mp4."""
    from .ringwork import RingWork
    if not 1 <= stitches <= 10:
        raise ValueError("a magic ring takes 1 to 10 single crochets, not %d" % stitches)
    st = RingWork()
    for k in range(stitches + 1):
        st.stitch()
        say("stitch %d of %d worked, %d frames" % (k, stitches, len(st.frames)))
    st.close()
    say("ring closed, %d frames" % len(st.frames))
    st.rest(30)
    work_dir = work_dir or (os.path.splitext(out)[0] + "_frames")
    pics = film(st.frames, st.F, work_dir, size=size, aa=aa, stitches=stitches)
    return encode(pics, out, st.fps)
