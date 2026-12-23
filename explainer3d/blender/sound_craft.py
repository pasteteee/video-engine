# Sound for the craft transition: paper, pencil strokes, a wet wash, handwriting, over a calm pad.
#   python3 sound_craft.py <cues.json> <duration> <out.wav>
import sys, json, wave, numpy as np
SR = 48000
cues_p, D, outp = sys.argv[1], float(sys.argv[2]), sys.argv[3]
cues = json.load(open(cues_p)); cues = cues.get('cues', cues) if isinstance(cues, dict) else cues
N = int(SR * D); t = np.arange(N) / SR; rng = np.random.default_rng(5)
def bp(x, lo, hi):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR); X[(f < lo) | (f > hi)] = 0; return np.fft.irfft(X, len(x))
def place(buf, t0, x, g=1.0):
    i = int(t0 * SR); j = min(len(buf), i + len(x)); buf[i:j] += g * x[:j - i]
def pencil(d, rate=9.0, g=1.0):
    n = int(d * SR); u = np.arange(n) / SR
    x = bp(rng.standard_normal(n), 1800, 7500)
    # strokes: back-and-forth pressure with a little randomness
    ph = np.cumsum(rate * (1 + 0.3 * np.sin(2 * np.pi * 0.7 * u + rng.random() * 6))) / SR
    stroke = (0.35 + 0.65 * np.abs(np.sin(np.pi * ph))) ** 1.5
    grit = 1 + 0.6 * bp(rng.standard_normal(n), 20, 120) / 3
    env = np.minimum(1, u / 0.04) * np.minimum(1, (d - u) / 0.12)
    return x * stroke * grit * env * 0.08 * g
def write(d):
    n = int(d * SR); out = np.zeros(n); tt = 0.0
    while tt < d - 0.1:
        L = rng.uniform(0.05, 0.13); seg = pencil(L, rate=rng.uniform(10, 16), g=rng.uniform(0.7, 1.1)); place(out, tt, seg); tt += L + rng.uniform(0.01, 0.06)
    return out
def paper(d):
    n = int(d * SR); u = np.arange(n) / SR
    x = bp(rng.standard_normal(n), 300, 6000) * (bp(rng.standard_normal(n), 2, 25) > 0.4) * 0.05
    return x * np.sin(np.pi * np.clip(u / d, 0, 1)) ** 0.5
def washs(d):
    n = int(d * SR); u = np.arange(n) / SR
    x = bp(rng.standard_normal(n), 250, 1800) * np.sin(np.pi * u / d) ** 2 * 0.05
    for k in range(5):   # drips
        i = int(rng.uniform(0.2, d - 0.2) * SR); m = int(0.06 * SR); v = np.arange(m) / SR
        x[i:i + m] += np.sin(2 * np.pi * (900 + 1800 * v / 0.06) * v) * np.exp(-v * 60) * 0.04
    return x
fx = np.zeros(N)
for c in cues:
    k, t0 = c['type'], c['t']
    if k == 'pencil': place(fx, t0, pencil(0.8))
    elif k == 'pencil_long': place(fx, t0, pencil(1.4))
    elif k == 'write': place(fx, t0, write(0.9))
    elif k == 'paper': place(fx, t0, paper(1.0))
    elif k == 'wash': place(fx, t0, washs(1.8))
# calm pad: Fmaj7 -> Am7 -> Dm9 -> Cmaj7 , soft sines with slow attack
chords = [[174.6, 220, 261.6, 329.6], [220, 261.6, 329.6, 392], [146.8, 220, 261.6, 349.2], [130.8, 196, 246.9, 329.6]]
pad = np.zeros(N); cl = 3.6
for i in range(int(np.ceil(D / cl))):
    a = i * cl; n = int(min(cl + 1.2, D - a) * SR)
    if n <= 0: break
    u = np.arange(n) / SR; env = np.minimum(1, u / 1.0) * np.exp(-np.maximum(0, u - cl) * 3)
    s = sum(np.sin(2 * np.pi * f * u) + 0.3 * np.sin(2 * np.pi * 2 * f * u + 0.5) for f in chords[i % 4])
    place(pad, a, s * env * 0.012)
pad *= np.minimum(1, t / 1.5) * np.minimum(1, (D - t) / 1.0)
mono = fx + pad
L = mono + np.roll(fx, 300) * 0.2; R = mono + np.roll(fx, -300) * 0.2
st = np.stack([L, R], 1); st /= np.abs(st).max() / 0.6
with wave.open(outp, 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype(np.int16).tobytes())
print('wrote', outp)
