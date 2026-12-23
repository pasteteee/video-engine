# Realistic sound for the spinning top: hum + tip scrape while it spins, a dead cut at the freeze,
# and for the ending: the hum drains, the wobble rattles, the rim knocks the table and rolls to a stop.
#   python3 sound_top.py main <dur> <freeze_t> <out.wav>
#   python3 sound_top.py end  <dur> <out.wav>
import sys, wave, math, numpy as np
SR = 48000; rng = np.random.default_rng(11)
def bp(x, lo, hi):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR); X[(f < lo) | (f > hi)] = 0; return np.fft.irfft(X, len(x))
def sm(x): x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)
def hum(spin_hz, t, wob):
    """spin_hz: per-sample spin rate (rev/s). 8 crown wedges and the lathe ridges give a hollow tone."""
    ph = 2 * np.pi * np.cumsum(spin_hz) / SR
    tone = sum(a * np.sin(k * 8 * ph) for k, a in ((1, 1.0), (2, 0.45), (3, 0.2), (5, 0.08)))
    body = sum(a * np.sin(k * ph) for k, a in ((1, 0.3), (2, 0.2)))           # slightly unbalanced body
    scrape = bp(rng.standard_normal(len(t)), 1800, 7000) * (0.6 + 0.4 * np.sin(ph) ** 2)
    level = np.clip(spin_hz / 18.0, 0, 1)
    return (tone * 0.09 * level ** 1.2 + body * 0.05 * level + scrape * 0.02 * level ** 0.7) * (1 + 0.25 * wob * np.sin(ph * 0.5))
def room(n): return bp(rng.standard_normal(n), 60, 900) * 0.006
def knock(n0, n, g=1.0, f0=190):
    m = int(0.25 * SR); v = np.arange(m) / SR
    x = (np.sin(2 * np.pi * f0 * v) * 0.6 + np.sin(2 * np.pi * f0 * 2.7 * v) * 0.3) * np.exp(-v * 28)
    x += bp(rng.standard_normal(m), 900, 6000) * np.exp(-v * 90) * 0.5
    out = np.zeros(n); j = min(n, n0 + m); out[n0:j] = g * x[:j - n0] * 0.5; return out
def write(path, x):
    x = x / max(1e-6, np.abs(x).max()) * 0.7
    st = np.stack([x, x], 1); st = (st * 32767).astype(np.int16)
    with wave.open(path, 'wb') as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(st.tobytes())
    print('wrote', path)
mode = sys.argv[1]
if mode == 'main':
    D, TFz, out = float(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
    n = int(D * SR); t = np.arange(n) / SR
    x = hum(np.full(n, 18.0), t, 0.3) * np.minimum(1, t / 0.4) + room(n)
    x[int(TFz * SR):] = 0                       # time stops: sound stops dead
    x[int(TFz * SR):] += room(n - int(TFz * SR)) * 0.4
    write(out, x)
else:
    D, out = float(sys.argv[2]), sys.argv[3]
    n = int(D * SR); t = np.arange(n) / SR
    spin = 18.0 * np.exp(-t / 2.6) * (1 - sm((t - 6.0) / 2.0))
    fall = sm((t - 3.2) / 2.2); wob = sm((t - 1.0) / 3.5)
    x = hum(spin, t, wob) * np.minimum(1, t / 0.08) * (1 - 0.7 * sm((t - 5.3) / 0.3))
    # wobble rattle: the tip skips as the tilt grows
    tt = 1.2
    while tt < 5.3:
        rate = 6.5 - 2.5 * sm(tt / 4); g = 0.15 + 0.6 * wob[int(tt * SR)]
        x += knock(int(tt * SR), n, g * 0.25, f0=420); tt += 1 / rate * rng.uniform(0.85, 1.15)
    # rim hits the table, then rolls round on its edge faster and faster, then stops
    x += knock(int(5.4 * SR), n, 1.0, f0=170)
    tt = 5.55; per = 0.16
    while tt < 7.9:
        g = 0.5 * (1 - sm((tt - 7.2) / 0.7)) + 0.05
        x += knock(int(tt * SR), n, g * 0.35, f0=230); per *= 0.9; tt += max(per, 0.025)
    roll = bp(rng.standard_normal(n), 200, 1500) * 0.03 * sm((t - 5.4) / 0.1) * (1 - sm((t - 7.6) / 0.4))
    x += roll + room(n)
    write(out, x)
