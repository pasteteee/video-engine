"""The edited lesson: the simulated work of `ringwork`, cut the way a crochet teacher films a tutorial.

A real tutorial is one pair of hands seen from above a table, and its teaching is in the pacing: say what is about
to happen, do it slowly once, hold on the result, then repeat faster and count. `plan` turns the simulation into
such shots (which frames, how fast, which camera, how long to hold while the voice finishes), `render` draws them,
`sound` lays voice, music and small cues under them.

The voice and the music come from Gemini (GEMINI_API_KEY); without a key the film is made silent with captions.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import pickle
import subprocess
import urllib.request
import wave

import numpy as np

from . import lesson
from .moves import unit

FPS = 30
VIEW = unit(np.array([-0.045, 0.58, 0.81]))      # from above and in front: how a crocheter sees her own hands
SIDE = unit(np.array([-0.34, 0.56, 0.76]))       # a step to the left: the hook hand is out of the way of the loops
WORK = np.array([1.0, 15.0, 0.0])                # where the stitches are made: the top of the ring

LINES = {
    "intro": "Every amigurumi starts the same way: a magic ring, and six single crochets. Let's make one together, slowly.",
    "start": "Pinch the ring between your thumb and middle finger, with the working yarn over your index finger. "
             "Slide the hook into the ring, catch the yarn, and pull up a loop.",
    "chain": "Catch the yarn again, and pull it through. That's a chain. It locks the ring.",
    "insert": "Now the first single crochet. Hook into the ring.",
    "pull": "Yarn over, and pull up a loop. You have two loops on the hook.",
    "through": "Yarn over once more, and pull through both loops. One stitch done.",
    "again": "Again. Into the ring, yarn over, pull up. Yarn over, pull through two.",
    "three": "Three.", "four": "Four.", "five": "Five.", "six": "And six.",
    "close": "Now pull the tail. The ring closes, and the stitches come round into a circle.",
    "outro": "Six stitches in a magic ring. Every round after this just builds on it.",
}
DIRECTION = ("Warm, friendly crochet teacher talking to a beginner sitting next to her: relaxed, clear, unhurried, "
             "a smile in the voice. Plain American English.")
MUSIC = ("Instrumental only, no vocals. Cozy, warm background music for a calm crochet tutorial: soft felt piano and "
         "gentle fingerpicked acoustic guitar, light brushed percussion, slow steady tempo around 80 bpm, major key, "
         "uncluttered so a voice can sit on top, gently loopable, about 75 seconds.")
NAVY, CREAM, YELLOW = (27, 36, 84), (255, 251, 244), (255, 210, 63)
FONTS = os.path.join(os.path.dirname(__file__), "..", "..", "channels", "amigurumi", "brand", "fonts")


# ------------------------------------------------------------------------------------------------- the cut
def spans(frames):
    """First and last frame of every (stitch, step) of the simulation."""
    out = {}
    for i, fr in enumerate(frames):
        k = (fr["g"], fr["label"])
        a, _ = out.get(k, (i, i))
        out[k] = (a, i)
    return out


def camera(target, dist, view=VIEW, fov=26.0):
    target = np.asarray(target, float)
    return dict(eye=tuple(target + view * dist), target=tuple(target), fov=fov)


def plan(frames, dur, stitches=6, fps=FPS):
    """The film as a list of output frames: dict(i: simulation frame, cam, zoom, caption, done, shot, card).
    Also returns where each line of the voice starts (seconds) and where the cuts are."""
    sp = spans(frames)
    n = len(frames)
    tip = np.array([np.asarray(fr["H"], float)[9:12] for fr in frames])
    k = 45
    wts = np.exp(-0.5 * (np.arange(-3 * k, 3 * k + 1) / k) ** 2); wts /= wts.sum()
    pad = np.concatenate([np.repeat(tip[:1], 3 * k, 0), tip, np.repeat(tip[-1:], 3 * k, 0)])
    follow = np.stack([np.convolve(pad[:, c], wts, mode="valid") for c in range(3)], 1)
    track = 0.75 * WORK + 0.25 * follow                 # the camera leans a little after the hook, never chases it

    def span(g, *labels):
        ks = [(g, l) for l in labels if (g, l) in sp]
        return min(sp[q][0] for q in ks), max(sp[q][1] for q in ks)

    ALL = ("done", "insert", "start", "yarn over", "pull up", "yarn over 2", "pull through")
    out = []; voice = {}; cuts = []; ends = {}

    def shot(name, a, b, step=1, line=None, lead=0.0, tail=0.0, view=VIEW, dist=(400.0, 380.0), target=None,
             caption="", card=None):
        cuts.append(len(out))
        if line:
            voice[line] = len(out) / fps + 0.25
        idx = list(range(a, b + 1, step))
        if idx[-1] != b:
            idx.append(b)

        def cam_at(i, t):
            tg = track[i] if target is None else np.asarray(target, float)
            return camera(tg, dist[0] * (1 - t) + dist[1] * t, view)

        c0 = cam_at(idx[0], 0.0)
        m = int(round(lead * fps))
        still = 0.05 if a == b else 0.0                 # a shot of one picture pushes in slowly, so it is not dead
        for j in range(m):
            out.append(dict(i=idx[0], cam=c0, zoom=1.0 + still * j / max(m, 1), caption=caption, shot=name, card=card))
        for j, i in enumerate(idx):
            t = j / max(1, len(idx) - 1)
            out.append(dict(i=i, cam=cam_at(i, t * t * (3 - 2 * t)), zoom=1.0 + still, caption=caption, shot=name,
                            card=card))
        ends[name] = (len(out), cam_at(idx[-1], 1.0), idx[-1], caption, card, tail)

    def hold(name, seconds):
        """Stay on the last picture of a shot (pushing in a little) for so long."""
        at, c, i, caption, card, _ = ends[name]
        m = int(round(seconds * fps))
        add = [dict(i=i, cam=c, zoom=1.0 + 0.045 * (j + 1) / max(m, 30), caption=caption, shot=name, card=card)
               for j in range(m)]
        out[at:at] = add
        return m

    order = []          # (shot name, line) in film order, to stretch the holds to the voice afterwards

    def S(name, *a, **kw):
        shot(name, *a, **kw); order.append((name, kw.get("line")))
        if ends[name][5] > 0:
            hold(name, ends[name][5])

    S("intro", 0, 0, line="intro", lead=dur.get("intro", 8.0) + 0.7, dist=(600.0, 600.0), target=(-8.0, 2.0, 0.0),
      card="title")
    S("hold", 0, 0, line="start", lead=6.2, view=SIDE, dist=(470.0, 470.0), target=(-10.0, 4.0, 0.0),
      caption="Hold the ring")
    a, b = span(0, "start", "yarn over", "pull up")
    S("start", a, b, dist=(420.0, 370.0), caption="Into the ring, pull up a loop", tail=0.5)
    a, b = span(0, "yarn over 2", "pull through")
    S("chain", a, b, line="chain", view=SIDE, dist=(350.0, 340.0), caption="Chain 1", tail=0.4)
    a, b = span(1, "done", "insert")
    S("insert", a, b, line="insert", dist=(400.0, 360.0), caption="1. Insert the hook", tail=0.3)
    a, b = span(1, "yarn over", "pull up")
    S("pull", a, b, line="pull", view=SIDE, dist=(340.0, 325.0), caption="2. Yarn over, pull up: 2 loops", tail=0.8)
    a, b = span(1, "yarn over 2", "pull through")
    S("through", a, b, line="through", dist=(350.0, 335.0), caption="3. Yarn over, pull through both", tail=0.6)
    a, b = span(2, *ALL)
    S("again", a, b, step=2, line="again", view=SIDE, dist=(420.0, 400.0), caption="Repeat")
    words = ["three", "four", "five", "six", "seven", "eight", "nine", "ten"]
    for g in range(3, stitches + 1):
        a, b = span(g, *ALL)
        S("sc%d" % g, a, b, step=4, line=words[g - 3] if g <= 6 or g == stitches else None,
          view=VIEW if g % 2 else SIDE, dist=(450.0, 440.0), caption="%d of %d" % (g, stitches))
    a = sp[(stitches + 1, "done")][0] if (stitches + 1, "done") in sp else sp[(stitches + 1, "close")][0]
    last = n - 1
    S("close", a, last, line="close", dist=(500.0, 470.0), target=(-14.0, 2.0, 0.0), caption="Pull the tail", tail=0.3)
    E = frames[last]["E"]
    centre = frames[last]["x"][:E + 1][len(frames[last]["x"][:E + 1]) // 3:].mean(0)
    S("outro", last, last, line="outro", lead=dur.get("outro", 6.0) + 1.6, dist=(330.0, 330.0), target=centre,
      caption="", card="end")

    # a shot lasts at least as long as what is said over it: the picture waits for the voice, never the reverse
    lines = [(nm, ln) for nm, ln in order if ln]
    for q, (nm, ln) in enumerate(lines):
        nxt = lines[q + 1][1] if q + 1 < len(lines) else None
        if nxt is None or ln not in dur:
            continue
        # recompute the starts: earlier holds have moved everything after them
        start = {}
        for f, o in enumerate(out):
            start.setdefault(o["shot"], f)
        need = dur[ln] + 0.55 - (start[lines[q + 1][0]] - start[nm]) / fps
        if need > 0:
            before = order[[o[0] for o in order].index(lines[q + 1][0]) - 1][0]      # the shot the next line cuts from
            at = max(f for f, o in enumerate(out) if o["shot"] == before) + 1
            c = out[at - 1]
            m = int(round(need * fps))
            z0 = c["zoom"]
            out[at:at] = [dict(c, zoom=z0 + 0.045 * (j + 1) / max(m, 30)) for j in range(m)]
    start = {}
    for f, o in enumerate(out):
        start.setdefault(o["shot"], f)
    voice = {ln: start[nm] / fps + 0.25 for nm, ln in lines}
    cuts = sorted(start.values())
    for o in out:
        o["done"] = int(np.clip(frames[o["i"]]["g"] - 1, 0, stitches))
    return out, voice, cuts


# -------------------------------------------------------------------------------------------- the pictures
def _font(name, px):
    from PIL import ImageFont
    for f in (os.path.join(FONTS, name), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(f, px)
        except OSError:
            pass
    return ImageFont.load_default()


def overlay(img, o, t_in, stitches=6, fade=1.0):
    """Captions and the stitch counter on one picture. t_in: seconds since the caption appeared."""
    from PIL import Image, ImageDraw
    W, H = img.size
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(lay)
    pop = min(1.0, t_in / 0.18); pop = 1.0 - (1.0 - pop) ** 3
    if o["card"] == "title":
        f1 = _font("Unbounded-Bold.ttf", int(W * 0.098)); f2 = _font("Onest-SemiBold.ttf", int(W * 0.046))
        for k, (txt, col) in enumerate((("MAGIC RING", CREAM), ("+ 6 SINGLE CROCHET", YELLOW))):
            f = f1 if k == 0 else _font("Unbounded-Bold.ttf", int(W * 0.060))
            tw = dr.textlength(txt, font=f)
            y = int(H * (0.10 + 0.075 * k)) + int((1 - pop) * 40)
            dr.text(((W - tw) / 2, y), txt, font=f, fill=col + (int(255 * pop),), stroke_width=int(W * 0.008),
                    stroke_fill=NAVY + (int(255 * pop),))
        txt = "crochet basics for amigurumi"
        tw = dr.textlength(txt, font=f2); pad = int(W * 0.028); y = int(H * 0.255)
        dr.rounded_rectangle([(W - tw) / 2 - pad, y - pad * 0.5, (W + tw) / 2 + pad, y + f2.size + pad * 0.7], radius=pad,
                             fill=CREAM + (int(235 * pop),))
        dr.text(((W - tw) / 2, y), txt, font=f2, fill=NAVY + (int(255 * pop),))
    else:
        # the counter: one dot for every stitch, filled when it is made
        r = int(W * 0.017); gap = int(W * 0.052); x0 = W / 2 - gap * (stitches - 1) / 2; y = int(H * 0.075)
        pad = int(W * 0.03)
        dr.rounded_rectangle([x0 - r - pad, y - r - pad * 0.7, x0 + gap * (stitches - 1) + r + pad, y + r + pad * 0.7],
                             radius=r + pad, fill=CREAM + (235,))
        for k in range(stitches):
            cx = x0 + gap * k
            if k < o["done"]:
                dr.ellipse([cx - r, y - r, cx + r, y + r], fill=NAVY + (255,))
            else:
                dr.ellipse([cx - r, y - r, cx + r, y + r], outline=NAVY + (255,), width=max(2, r // 4))
    cap = o["caption"]
    if o["card"] == "end":
        cap = "%d sc in a magic ring" % stitches
    if cap:
        f = _font("Unbounded-Bold.ttf", int(W * 0.054))
        while dr.textlength(cap, font=f) > W * 0.92 and f.size > 20:
            f = _font("Unbounded-Bold.ttf", f.size - 2)
        tw = dr.textlength(cap, font=f)
        y = int(H * 0.84) + int((1 - pop) * 30)
        col = YELLOW if o["card"] == "end" else CREAM
        dr.text(((W - tw) / 2 + 3, y + 5), cap, font=f, fill=NAVY + (int(110 * pop),), stroke_width=int(W * 0.007),
                stroke_fill=NAVY + (int(110 * pop),))
        dr.text(((W - tw) / 2, y), cap, font=f, fill=col + (int(255 * pop),), stroke_width=int(W * 0.007),
                stroke_fill=NAVY + (int(255 * pop),))
    img = Image.alpha_composite(img.convert("RGBA"), lay).convert("RGB")
    if fade < 1.0:
        img = Image.blend(Image.new("RGB", img.size, CREAM), img, max(0.0, fade))
    return img


def _key(o):
    c = o["cam"]
    s = "%d|%s|%s|%.2f" % (o["i"], ",".join("%.3f" % v for v in c["eye"]), ",".join("%.3f" % v for v in c["target"]),
                           c["fov"])
    return hashlib.md5(s.encode()).hexdigest()[:16]


_JOB = {}


def _raw(job):
    from PIL import Image
    key, i, cam = job
    j = _JOB
    path = os.path.join(j["dir"], key + ".png")
    if not os.path.exists(path):
        sc = lesson.scene(j["frames"][i], j["pairs"][i], j["yarn"][i])
        img = Image.fromarray(lesson.picture(sc, j["size"], j["aa"], cam))
        img.save(path + ".tmp.png"); os.replace(path + ".tmp.png", path)
    return key


def _compose(f):
    from PIL import Image
    j = _JOB
    o = j["film"][f]
    dst = os.path.join(j["out"], "%05d.jpg" % f)
    if os.path.exists(dst):
        return f
    img = Image.open(os.path.join(j["dir"], _key(o) + ".png")).convert("RGB")
    W, H = img.size
    if o["zoom"] > 1.0005:
        w, h = W / o["zoom"], H / o["zoom"]
        img = img.resize((W, H), Image.LANCZOS, box=((W - w) / 2, (H - h) / 2, (W + w) / 2, (H + h) / 2))
    n = len(j["film"])
    fade = min(1.0, (f + 1) / 12.0, (n - f) / 18.0)
    img = overlay(img, o, (f - j["since"][f]) / FPS, j["stitches"], fade)
    img.save(dst + ".tmp.jpg", quality=95); os.replace(dst + ".tmp.jpg", dst)
    return f


def render(frames, pairs, film, work, size=(1080, 1920), aa=1, stitches=6, workers=None, say=print):
    """Draw every picture of the film (each simulation frame and camera once) and write the numbered frames."""
    from multiprocessing import get_context
    raw = os.path.join(work, "raw_%dx%d_aa%d" % (size[0], size[1], aa)); out = os.path.join(work, "film")
    os.makedirs(raw, exist_ok=True); os.makedirs(out, exist_ok=True)
    jobs = {}
    for o in film:
        jobs.setdefault(_key(o), (_key(o), o["i"], o["cam"]))
    todo = [j for j in jobs.values() if not os.path.exists(os.path.join(raw, j[0] + ".png"))]
    yarn = lesson.yarns(frames, {j[1] for j in todo}) if todo else {}
    since = []; last = None
    for f, o in enumerate(film):
        k = (o["shot"], o["caption"], o["card"])
        if k != last:
            start = f; last = k
        since.append(start)
    _JOB.update(frames=frames, pairs=pairs, yarn=yarn, dir=raw, out=out, size=size, aa=aa, film=film, since=since,
                stitches=stitches)
    say("%d pictures to draw for %d frames" % (len(todo), len(film)))
    with get_context("fork").Pool(workers or os.cpu_count()) as pool:
        for k, _ in enumerate(pool.imap_unordered(_raw, todo, chunksize=2)):
            if k % 200 == 0:
                say("drawn %d of %d" % (k, len(todo)))
        pool.map(_compose, range(len(film)), chunksize=8)
    return [os.path.join(out, "%05d.jpg" % f) for f in range(len(film))]


# ------------------------------------------------------------------------------------------------ the sound
def _gemini(model, body, timeout=600):
    req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % model,
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def speak(work, lines=LINES, voice="Sulafat", model="gemini-2.5-pro-preview-tts", say=print):
    """One wav for every line (kept: a line is only spoken once). Returns the length of each in seconds."""
    d = os.path.join(work, "voice"); os.makedirs(d, exist_ok=True)
    dur = {}
    for k, text in lines.items():
        path = os.path.join(d, k + ".wav")
        if not os.path.exists(path):
            if not os.environ.get("GEMINI_API_KEY"):
                continue
            r = _gemini(model, {"contents": [{"parts": [{"text": DIRECTION + "\n\nSay: " + text}]}],
                                "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                                    "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}, 300)
            p = r["candidates"][0]["content"]["parts"][0]["inlineData"]
            rate = int(p["mimeType"].split("rate=")[1].split(";")[0]) if "rate=" in p["mimeType"] else 24000
            with wave.open(path, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(base64.b64decode(p["data"]))
            say("spoken: " + k)
        with wave.open(path, "rb") as w:
            dur[k] = w.getnframes() / w.getframerate()
    return dur


def music(work, prompt=MUSIC, model="lyria-3.5", say=print):
    d = os.path.join(work, "music"); os.makedirs(d, exist_ok=True)
    for f in sorted(os.listdir(d)):
        if f.startswith("bed."):
            return os.path.join(d, f)
    if not os.environ.get("GEMINI_API_KEY"):
        return None
    r = _gemini(model, {"contents": [{"parts": [{"text": prompt}]}]})
    for c in r.get("candidates", []):
        for p in c.get("content", {}).get("parts", []):
            if "inlineData" in p:
                ext = p["inlineData"]["mimeType"].split("/")[-1].replace("mpeg", "mp3").split(";")[0]
                path = os.path.join(d, "bed." + ext)
                open(path, "wb").write(base64.b64decode(p["inlineData"]["data"]))
                say("music: " + path)
                return path
    return None


def _cue(kind, sr):
    """Small synthetic cues: a soft tick where a step begins, a two-note chime where something is finished."""
    if kind == "tick":
        t = np.arange(int(0.09 * sr)) / sr
        return 0.22 * np.sin(2 * np.pi * (1250 - 2500 * t) * t) * np.exp(-t / 0.018)
    if kind == "swish":
        t = np.arange(int(0.35 * sr)) / sr
        rng = np.random.default_rng(3)
        x = rng.standard_normal(len(t))
        x = np.convolve(x, np.ones(24) / 24, mode="same") - np.convolve(x, np.ones(240) / 240, mode="same")
        return 0.5 * x * np.sin(np.pi * t / 0.35) ** 2
    t = np.arange(int(1.4 * sr)) / sr
    out = np.zeros(len(t))
    for k, (f, at) in enumerate(((1046.5, 0.0), (1568.0, 0.14))):
        tt = np.maximum(t - at, 0.0)
        out += (t >= at) * 0.20 * (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * 2.01 * f * tt)) * np.exp(-tt / 0.32)
    return out


def sound(work, film, voice, cuts, bed, out, fps=FPS, sr=48000):
    """Voice at its places, cues at the cuts, the music under them (ducked while the voice speaks). Returns a wav."""
    total = len(film) / fps
    x = np.zeros(int(total * sr) + sr)

    def put(y, at, gain=1.0):
        a = int(at * sr); b = min(len(x), a + len(y))
        if b > a:
            x[a:b] += gain * y[:b - a]

    for k, at in voice.items():
        path = os.path.join(work, "voice", k + ".wav")
        if not os.path.exists(path):
            continue
        with wave.open(path, "rb") as w:
            y = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(float) / 32768.0; r0 = w.getframerate()
        y = np.interp(np.arange(int(len(y) * sr / r0)) * r0 / sr, np.arange(len(y)), y)
        pk = np.sqrt(np.mean(y ** 2)) + 1e-9
        put(y * (0.085 / pk), at)                     # every line at the same level
    cues = np.zeros(len(x))
    shots = [film[c]["shot"] for c in cuts]
    for c, name in zip(cuts[1:], shots[1:]):
        y = _cue("swish" if name.startswith("sc") or name == "again" else "tick", sr)
        a = int(c / fps * sr); cues[a:a + len(y)] += y[:len(cues) - a]
    for name in ("through", "outro"):
        fs = [f for f, o in enumerate(film) if o["shot"] == name]
        if fs:
            at = (fs[-1] / fps - 1.3) if name == "through" else fs[0] / fps + 0.1
            y = _cue("chime", sr); a = int(at * sr); cues[a:a + len(y)] += y[:len(cues) - a]
    vo = os.path.join(work, "voice.wav"); cu = os.path.join(work, "cues.wav")
    for path, y in ((vo, x), (cu, cues)):
        with wave.open(path, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes((np.clip(y, -1, 1) * 32767).astype(np.int16).tobytes())
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", vo, "-i", cu]
    if bed:
        cmd += ["-stream_loop", "-1", "-i", bed]
        fc = ("[0:a]asplit=2[v1][v2];"
              "[2:a]atrim=0:%.2f,volume=0.30,afade=t=in:d=1.5,afade=t=out:st=%.2f:d=2.5[m];"
              "[m][v1]sidechaincompress=threshold=0.02:ratio=6:attack=40:release=600[md];"
              "[v2][1:a][md]amix=inputs=3:normalize=0,loudnorm=I=-15:TP=-1.5:LRA=11[a]" % (total, total - 2.5))
    else:
        fc = "[0:a][1:a]amix=inputs=2:normalize=0,loudnorm=I=-15:TP=-1.5:LRA=11[a]"
    subprocess.run(cmd + ["-filter_complex", fc, "-map", "[a]", "-t", "%.3f" % total, "-ar", "48000", "-ac", "2", out],
                   check=True)
    return out


# ------------------------------------------------------------------------------------------------- the film
def simulate(work, stitches=6, tempo=2.0, say=print):
    """The work and the hands for every frame, kept in the work folder: the cut can change without a new run."""
    from .ringwork import RingWork
    path = os.path.join(work, "sim_%d_%g.pkl" % (stitches, tempo))
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    st = RingWork(tempo=tempo)
    for k in range(stitches + 1):
        st.stitch()
        say("stitch %d of %d worked" % (k, stitches))
    st.close(); st.rest(15)
    pairs, _ = lesson.pose_hands(st.frames, st.F, st.frames[0]["R"], sigma=1.5 * tempo)
    say("hands posed for %d frames" % len(st.frames))
    pickle.dump((st.frames, pairs), open(path, "wb"))
    return st.frames, pairs


def make(out, work=None, stitches=6, size=(1080, 1920), aa=1, say=print):
    """The whole tutorial as an mp4 with voice, music and captions."""
    if not 1 <= stitches <= 10:
        raise ValueError("a magic ring takes 1 to 10 single crochets, not %d" % stitches)
    work = work or (os.path.splitext(out)[0] + "_work")
    os.makedirs(work, exist_ok=True)
    frames, pairs = simulate(work, stitches, say=say)
    dur = speak(work, say=say)
    film, voice, cuts = plan(frames, dur, stitches)
    say("film: %.1f s, %d shots" % (len(film) / FPS, len(cuts)))
    pics = render(frames, pairs, film, work, size, aa, stitches, say=say)
    audio = sound(work, film, voice if dur else {}, cuts, music(work, say=say), os.path.join(work, "mix.wav"))
    lst = os.path.join(work, "film.txt")
    with open(lst, "w") as f:
        for p in pics:
            f.write("file '%s'\nduration %.6f\n" % (os.path.abspath(p), 1.0 / FPS))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-i", audio, "-r", str(FPS),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-c:a", "aac", "-b:a", "192k", "-shortest",
                    "-movflags", "+faststart", out], check=True)
    return out
