// Free kick, hard stop: the ball freezes dead in mid-air before the wall and the page forms around it.
// Motion stays readable: a pencil ghost trail of the flight, speed lines, and the path ahead "flowing".
import * as THREE from 'three';
import { ease, seg } from '../lib/time.js';
import { INK } from '../lib/ink.js';
import { PlateCraft } from '../lib/craft.js';

export const meta = { title: 'Free kick: hard stop and breakdown', duration: 14, music: 'none' };
const V = (x, y, z) => new THREE.Vector3(x, y, z);
const R = 0.11;
let pc, B, path, vdir, right, camPos;

export async function build(ctx) {
  pc = await PlateCraft.load(ctx, '/plates/fkhs');
  path = await (await fetch('/plates/fkhs/path.json')).json();
  B = V(...path.ball); vdir = V(...path.v).normalize();
  const m = pc.cam.matrix_world; right = V(m[0][0], m[1][0], m[2][0]); camPos = V(m[0][3], m[1][3], m[2][3]);
  const c = ctx.cue;
  c(0.0, 'paper'); c(0.15, 'pencil_long'); c(0.5, 'wash'); c(0.9, 'pencil_long'); c(2.4, 'pencil'); c(3.3, 'pencil');
  c(4.2, 'pencil'); c(5.0, 'pencil'); c(5.9, 'pencil_long'); c(7.0, 'pencil'); c(7.6, 'pencil_long'); c(9.2, 'write'); c(10.0, 'write'); c(10.7, 'write');
}

// the shot was 28 mm, the plate 22 mm: start on the matching crop, then a slow drift toward ball and goal
const C0 = 22 / 28;
function view(t) {
  const punch = 0.018 * Math.exp(-t * 9) * Math.sin(t * 30);      // tiny jolt when time stops
  const f = ease.inOut(seg(t, 0.3, 14));
  const z = C0 - 0.1 * f - punch;
  const cx = 0.5 - 0.04 * f, cy = 0.5 - 0.02 * f;
  return [cx - z / 2, cy - z / 2, z, z];
}

export async function draw(t, ctx) {
  pc.draw({
    view: view(t),
    paper: ease.inOut(seg(t, 0.0, 0.8)),
    line: ease.inOut(seg(t, 0.1, 1.4)),
    wash: ease.out(seg(t, 0.4, 1.9)),
    settle: ease.inOut(seg(t, 1.2, 2.6)),
    hatch: ease.inOut(seg(t, 1.6, 2.8)),
    boil: Math.floor(t * 8) % 16,
  });
}

// pixel radius of a sphere of radius r at world point c
function circ(ink, c, r) {
  const a = ink.P(c), b = ink.P(c.clone().addScaledVector(right, r));
  return [a, Math.hypot(b[0] - a[0], b[1] - a[1])];
}
const BOX = { x: 1300, y: 60, w: 560, h: 400, x0: -4.5, x1: 6.5, y0: -1, y1: 27 };
const top = (x, y) => [BOX.x + (x - BOX.x0) / (BOX.x1 - BOX.x0) * BOX.w, BOX.y + BOX.h - (y - BOX.y0) / (BOX.y1 - BOX.y0) * BOX.h];

export async function renderAt(t, ctx) {
  const ink = ctx.ink, p = (a, d = 0.8) => ease.out(seg(t, a, a + d));
  // speed lines behind the ball
  [-0.6, 0, 0.6].forEach((k, i) => {
    const off = right.clone().multiplyScalar(k * R).add(V(0, 0, k * 0.4 * R));
    const a = B.clone().add(off).addScaledVector(vdir, -R * 1.4), b = a.clone().addScaledVector(vdir, -0.9);
    ink.line(a, b, { color: INK.graphite, width: 4, p: p(0.3 + i * 0.08, 0.5), alpha: 0.7, seed: 11 + i });
  });
  // 2) where it is going: dashes that keep flowing forward
  const flow = -t * 60;
  const cv = path.curve.map(q => V(...q));
  ink.path(cv.slice(0, 13), { color: INK.orange, width: 6, dash: [22, 16], dashOffset: flow, p: p(1.6, 1.2), seed: 6, alpha: 0.9 });
  ink.arrow(B, B.clone().addScaledVector(vdir, 1.6), { color: INK.blue, width: 7, head: 34, p: p(2.4), label: 'v ≈ 23 m/s', labelSize: 58, labelAt: 'mid', labelOff: [120, 30] });
  // 3) forces on the frozen ball
  const fm = V(0, 0, 1).cross(vdir).normalize();
  ink.arrow(B, B.clone().addScaledVector(fm, 0.42), { color: INK.red, width: 8, head: 36, p: p(3.3), label: 'F_M', labelSize: 70, labelOff: [0, -50] });
  ink.arrow(B, B.clone().add(V(0, 0, -0.18)), { color: INK.graphite, width: 7, head: 30, p: p(4.2, 0.6), label: 'mg', labelSize: 58, labelOff: [60, 10] });
  // spin
  const sp = p(5.0, 0.9);
  if (sp > 0) {
    const n = 48, pts = [];
    for (let i = 0; i <= n; i++) { const a = -2.6 + 4.4 * i / n; pts.push(B.clone().add(V(Math.cos(a) * R * 1.6, Math.sin(a) * R * 1.6, 0))); }
    ink.path(pts, { color: INK.purple, width: 5, p: sp, seed: 4 });
    if (sp > 0.95) {
      const a = 1.8, tip = B.clone().add(V(Math.cos(a) * R * 1.6, Math.sin(a) * R * 1.6, 0)), back = B.clone().add(V(Math.cos(a - 0.3) * R * 1.6, Math.sin(a - 0.3) * R * 1.6, 0));
      ink.arrow(back, tip, { color: INK.purple, width: 5, head: 24, p: 1 });
    }
    ink.label(B.clone().add(V(-R * 2.3, 0, R * 0.7)), 'ω', { color: INK.purple, size: 70, p: p(5.5, 0.4) });
  }
  // 4) the bend seen from above
  const bp = p(5.9, 0.8);
  if (bp > 0) {
    const { x, y, w, h } = BOX;
    ink.raw(g => { g.save(); g.globalAlpha = 0.85 * bp; g.fillStyle = '#f6f1e4'; g.fillRect(x, y, w, h); g.restore(); });
    ink.path([[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]], { color: INK.graphite, width: 3, p: bp, seed: 9, alpha: 0.8 });
    ink.label([x + 18, y + h - 30], 'view from above', { color: INK.graphite, size: 44, p: p(6.2, 0.5) });
    ink.path([top(-1.86, 25), top(5.46, 25)], { color: INK.graphite, width: 4, p: p(6.3, 0.5) });
    ink.path([top(-1.55, 9.15), top(0.55, 9.15)], { color: '#b08a1a', width: 9, p: p(6.4, 0.4) });
    ink.label(top(-4.3, 8.0), 'wall', { color: '#8a6a10', size: 42, p: p(6.6, 0.4) });
    const pastT = [[0, 0], ...path.past].map(q => top(q[0], q[1]));
    ink.path(pastT, { color: INK.graphite, width: 5, p: p(6.6, 0.4) });
    ink.dot(top(path.ball[0], path.ball[1]), { color: INK.red, r: 9, p: p(6.9, 0.3) });
    const st = path.straight.map(q => top(q[0], q[1]));
    ink.path(st, { color: INK.graphite, width: 4, dash: [12, 10], p: p(7.0, 0.7), alpha: 0.8 });
    ink.label([st[st.length - 1][0] + 6, st[st.length - 1][1] + 50], 'no spin', { color: INK.graphite, size: 40, p: p(7.4, 0.4) });
    const cvT = path.curve.map(q => top(q[0], q[1]));
    ink.path(cvT, { color: INK.orange, width: 6, dash: [16, 10], dashOffset: flow, p: ease.inOut(seg(t, 7.6, 8.8)) });
    ink.label(top(-4.3, 18.5), 'spin', { color: INK.orange, size: 46, p: p(8.4, 0.4) });
    // the ball keeps flying in the little map: a dot running along the bend, again and again
    if (t > 8.8) {
      const u = ((t - 8.8) % 1.6) / 1.6, k = u * (path.curve.length - 1), i0 = Math.floor(k), fr = k - i0;
      const q0 = path.curve[i0], q1 = path.curve[Math.min(i0 + 1, path.curve.length - 1)];
      ink.dot(top(q0[0] + (q1[0] - q0[0]) * fr, q0[1] + (q1[1] - q0[1]) * fr), { color: INK.orange, r: 8, alpha: Math.min(1, (t - 8.8) * 3) });
    }
    [0.25, 0.5, 0.75].forEach((f, i) => {
      const q = path.curve[Math.floor(f * (path.curve.length - 1))], a = top(q[0], q[1]);
      ink.arrow(a, [a[0] - 40, a[1]], { color: INK.red, width: 4, head: 14, p: p(8.7 + i * 0.15, 0.4) });
    });
  }
  // 5) the law
  ink.note([70, 110], [
    { text: 'F_M = ½ ρ C_L A v²', color: INK.red, size: 76 },
    { text: '≈ 3 N, always sideways', color: INK.graphite, size: 56 },
    { text: 'F_M ⟂ v  and  ⟂ ω', color: INK.blue, size: 56 },
  ], { p: seg(t, 9.2, 11.4) });
  return {};
}
