// Timing helpers. Everything is a pure function of t (seconds).
export const clamp01 = v => Math.max(0, Math.min(1, v));
export const ease = {
  linear: x => x,
  inOut: x => x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2,
  out: x => 1 - Math.pow(1 - x, 3),
  in: x => x * x * x,
  sine: x => -(Math.cos(Math.PI * x) - 1) / 2,
  expoOut: x => x === 1 ? 1 : 1 - Math.pow(2, -10 * x),
};
export const seg = (t, a, b) => clamp01((t - a) / (b - a));
const lerp = (a, b, f) => Array.isArray(a) ? a.map((v, i) => v + (b[i] - v) * f) : a + (b - a) * f;

// keys: [[t, value(number|array), easeName?], ...]; ease of key i shapes the move from i-1 to i
export function keyframes(t, keys, def = 'inOut') {
  if (t <= keys[0][0]) return keys[0][1];
  for (let i = 1; i < keys.length; i++) {
    const [t1, v1, e] = keys[i];
    if (t <= t1) {
      const [t0, v0] = keys[i - 1];
      return lerp(v0, v1, ease[e || def](seg(t, t0, t1)));
    }
  }
  return keys[keys.length - 1][1];
}

// Timewarp: rate keys [[t, rate], ...] (1 = real time, 0 = frozen), smoothly interpolated.
// Returns s(t) = simulated time, the integral of rate. Tabulated at 1 ms for purity and speed.
export function timewarp(rateKeys, tMax) {
  const dt = 0.001, n = Math.ceil(tMax / dt) + 2, S = new Float64Array(n);
  let s = 0;
  for (let i = 1; i < n; i++) { s += keyframes((i - 0.5) * dt, rateKeys, 'sine') * dt; S[i] = s; }
  const fn = t => {
    if (t <= 0) return t * rateKeys[0][1];
    const x = t / dt, i = Math.floor(x);
    if (i >= n - 1) return S[n - 1] + (t - (n - 1) * dt) * rateKeys[rateKeys.length - 1][1];
    return S[i] + (S[i + 1] - S[i]) * (x - i);
  };
  fn.rate = t => keyframes(t, rateKeys, 'sine');
  return fn;
}

// pulse that rises at a, holds, falls at b
export const win = (t, a, b, fi = 0.5, fo = 0.5) => Math.min(ease.inOut(seg(t, a, a + fi)), 1 - ease.inOut(seg(t, b - fo, b)));

// Lay out narration beats. plan: [[key, at], ...] where at is a number (absolute s)
// or '+g' (start g seconds after the previous line ends). dur: {key: seconds}.
// Returns {key: {a: start, b: end, d: duration}}.
export function beats(dur, plan) {
  const B = {}; let end = 0;
  for (const [k, at] of plan) {
    const a = typeof at === 'string' ? end + parseFloat(at.slice(1)) : at;
    const d = dur[k] ?? 3; B[k] = { a, b: a + d, d }; end = a + d;
  }
  return B;
}
export async function loadDurations(url) {
  try { const r = await fetch(url); if (r.ok) return await r.json(); } catch (e) {}
  return {};
}
