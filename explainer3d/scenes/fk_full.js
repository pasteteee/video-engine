// Free kick, hard stop: the ball freezes dead in mid-air before the wall and the page forms around it.
// Motion stays readable: a pencil ghost trail of the flight, speed lines, and the path ahead "flowing".
import * as THREE from 'three';
import { ease, seg } from '../lib/time.js';
import { INK } from '../lib/ink.js';
import { PlateCraft } from '../lib/craft.js';

export const meta = { title: 'Free kick: full breakdown', duration: 46, music: 'none' };
export const T = { c04: 1.4, c05: 5.4, c06: 9.0, c07: 15.8, c08: 21.0, c09: 27.6, c10: 32.8, c11: 40.4 };
const V = (x, y, z) => new THREE.Vector3(x, y, z);
const R = 0.11;
let pc, B, path, vdir, right, camPos;

export async function build(ctx) {
  pc = await PlateCraft.load(ctx, '/plates/fkhs');
  path = await (await fetch('/plates/fkhs/path.json')).json();
  B = V(...path.ball); vdir = V(...path.v).normalize();
  const m = pc.cam.matrix_world; right = V(m[0][0], m[1][0], m[2][0]); camPos = V(m[0][3], m[1][3], m[2][3]);
  const c = ctx.cue;
  c(0.0, 'paper'); c(0.15, 'pencil_long'); c(0.5, 'wash'); c(0.9, 'pencil_long'); c(1.6, 'pencil_long'); c(2.4, 'pencil'); c(3.2, 'write');
  c(5.6, 'pencil'); c(6.6, 'write'); c(9.4, 'pencil_long'); c(11.0, 'pencil_long'); c(16.0, 'pencil_long'); c(18.0, 'pencil');
  c(21.3, 'pencil_long'); c(23.6, 'pencil'); c(27.8, 'write'); c(29.4, 'pencil'); c(30.2, 'write'); c(33.0, 'pencil_long'); c(34.0, 'pencil');
  c(35.2, 'pencil_long'); c(37.0, 'pencil'); c(40.6, 'pencil_long'); c(41.6, 'write');
}

// the shot was 28 mm, the plate 22 mm: start on the matching crop, then a slow drift toward ball and goal
const C0 = 22 / 28;
function view(t) {
  const punch = 0.018 * Math.exp(-t * 9) * Math.sin(t * 30);      // tiny jolt when time stops
  const f = ease.inOut(seg(t, 0.3, 30));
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
  const fm = V(0, 0, 1).cross(vdir).normalize();          // Magnus direction (spin axis up)
  const up = V(0, 0, 1);
  // speed lines behind the frozen ball
  [-0.6, 0, 0.6].forEach((k, i) => {
    const off = right.clone().multiplyScalar(k * R).add(V(0, 0, k * 0.4 * R));
    const a = B.clone().add(off).addScaledVector(vdir, -R * 1.4), b = a.clone().addScaledVector(vdir, -0.9);
    ink.line(a, b, { color: INK.graphite, width: 4, p: p(0.3 + i * 0.08, 0.5), alpha: 0.7, seed: 11 + i });
  });
  // 1) forward: where it is going, and how fast
  const flow = -t * 60;
  const cv = path.curve.map(q => V(...q));
  ink.path(cv.slice(0, 13), { color: INK.orange, width: 6, dash: [22, 16], dashOffset: flow, p: p(T.c04 + 0.2, 1.2), seed: 6, alpha: 0.9 });
  ink.arrow(B, B.clone().addScaledVector(vdir, 1.6), { color: INK.blue, width: 7, head: 34, p: p(T.c04 + 1.0), label: 'v ≈ 26 m/s', labelSize: 58, labelAt: 'mid', labelOff: [120, 30] });
  // 2) spin: about ten turns a second
  const sp = p(T.c05 + 0.3, 0.9);
  if (sp > 0) {
    const n = 48, pts = [];
    for (let i = 0; i <= n; i++) { const a = -2.6 + 4.4 * i / n; pts.push(B.clone().add(V(Math.cos(a) * R * 1.6, Math.sin(a) * R * 1.6, 0))); }
    ink.path(pts, { color: INK.purple, width: 5, p: sp, seed: 4 });
    if (sp > 0.95) {
      const a = 1.8, tip = B.clone().add(V(Math.cos(a) * R * 1.6, Math.sin(a) * R * 1.6, 0)), back = B.clone().add(V(Math.cos(a - 0.3) * R * 1.6, Math.sin(a - 0.3) * R * 1.6, 0));
      ink.arrow(back, tip, { color: INK.purple, width: 5, head: 24, p: 1 });
    }
    ink.label(B.clone().add(V(-R * 2.3, 0, R * 0.9)), 'ω ≈ 10 turns/s', { color: INK.purple, size: 56, p: p(T.c05 + 1.2, 0.5) });
  }
  // 3) the air, seen from above in the ball's frame: it comes at the ball from the front (top of the box)
  const AB = { x: 1250, y: 70, w: 620, h: 440 };
  const ap = p(T.c06 + 0.2, 0.7) * (1 - seg(t, T.c10 - 0.4, T.c10 + 0.1));
  if (ap > 0) {
    const { x, y, w, h } = AB, cx = x + w / 2, cy = y + h * 0.46, r = 52, A = { alpha: ap };
    ink.raw(g => { g.save(); g.globalAlpha = 0.88 * ap; g.fillStyle = '#f6f1e4'; g.fillRect(x, y, w, h); g.restore(); });
    ink.path([[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]], { color: INK.graphite, width: 3, p: ap, seed: 19, alpha: 0.8 * ap });
    ink.label([x + 16, y + h - 22], 'air past the ball, from above', { color: INK.graphite, size: 36, p: ap, ...A });
    const ball = []; for (let i = 0; i <= 40; i++) { const q = 2 * Math.PI * i / 40; ball.push([cx + Math.cos(q) * r, cy + Math.sin(q) * r]); }
    ink.path(ball, { color: INK.graphite, width: 5, p: ap, seed: 20, ...A });
    // spin: counter-clockwise from above
    const sp2 = p(T.c06 + 0.5, 0.6) * ap;
    if (sp2 > 0) {
      const arc = []; for (let i = 0; i <= 30; i++) { const q = -0.6 - 4.0 * i / 30; arc.push([cx + Math.cos(q) * r * 0.62, cy + Math.sin(q) * r * 0.62]); }
      ink.path(arc, { color: INK.purple, width: 4, p: sp2, alpha: ap });
      const e = arc[arc.length - 1], e0 = arc[arc.length - 3];
      if (sp2 > 0.95) ink.arrow(e0, e, { color: INK.purple, width: 4, head: 14, p: 1, alpha: ap });
    }
    const bez = (P0, P1, P2, P3, n = 30) => { const o = []; for (let i = 0; i <= n; i++) { const u = i / n, v = 1 - u; o.push([v*v*v*P0[0] + 3*v*v*u*P1[0] + 3*v*u*u*P2[0] + u*u*u*P3[0], v*v*v*P0[1] + 3*v*v*u*P1[1] + 3*v*u*u*P2[1] + u*u*u*P3[1]]); } return o; };
    const fl2 = -t * 40;
    // left: the surface moves with the air, the flow clings and is dragged round the back
    const L1 = [...bez([cx - 70, y + 20], [cx - 72, cy - 60], [cx - 78, cy + 10], [cx - 40, cy + 62]), ...bez([cx - 40, cy + 62], [cx - 5, cy + 95], [cx + 40, cy + 110], [cx + 110, y + h - 50]).slice(1)];
    ink.path(L1, { color: INK.blue, width: 5, dash: [14, 9], dashOffset: fl2, p: ease.inOut(seg(t, T.c06 + 1.0, T.c06 + 2.8)), alpha: ap });
    ink.label([x + 14, cy + 70], 'moves with', { color: INK.blue, size: 36, p: p(T.c06 + 2.4, 0.5), ...A });
    ink.label([x + 14, cy + 106], 'the air: clings', { color: INK.blue, size: 36, p: p(T.c06 + 2.6, 0.5), ...A });
    // right: the surface runs into the air, the flow breaks away early
    const R1 = [...bez([cx + 70, y + 20], [cx + 72, cy - 60], [cx + 80, cy - 10], [cx + 86, cy]), ...bez([cx + 86, cy], [cx + 100, cy + 60], [cx + 120, cy + 120], [cx + 150, y + h - 50]).slice(1)];
    ink.path(R1, { color: INK.red, width: 5, dash: [14, 9], dashOffset: fl2, p: ease.inOut(seg(t, T.c07 + 0.3, T.c07 + 1.9)), alpha: ap });
    ink.label([cx + 108, cy - 40], 'into the air:', { color: INK.red, size: 36, p: p(T.c07 + 1.6, 0.5), ...A });
    ink.label([cx + 108, cy - 6], 'breaks away', { color: INK.red, size: 36, p: p(T.c07 + 1.8, 0.5), ...A });
    // the wake is thrown to one side, the ball is pushed to the other
    ink.arrow([cx + 20, cy + 80], [cx + 120, cy + 150], { color: INK.graphite, width: 5, head: 18, p: p(T.c08 + 0.5, 0.6), alpha: ap });
    ink.label([cx + 40, cy + 190], 'air pushed this way', { color: INK.graphite, size: 34, p: p(T.c08 + 1.0, 0.5), ...A });
    ink.arrow([cx - r - 6, cy], [cx - r - 120, cy], { color: INK.red, width: 7, head: 22, p: p(T.c08 + 2.8, 0.6), alpha: ap });
    ink.label([cx - r - 100, cy - 26], 'F_M', { color: INK.red, size: 52, p: p(T.c08 + 3.2, 0.4), ...A });
  }
  // 4) the push on the ball itself
  ink.arrow(B, B.clone().addScaledVector(fm, 0.42), { color: INK.red, width: 8, head: 36, p: p(T.c08 + 3.6), label: 'ball pushed this way', labelSize: 44, labelOff: [0, -50] });
  // 5) its name, and how strong
  ink.arrow(B, B.clone().add(V(0, 0, -0.22)), { color: INK.graphite, width: 7, head: 30, p: p(T.c09 + 1.6, 0.6), label: 'mg', labelSize: 58, labelOff: [60, 10] });
  ink.note([70, 110], [
    { text: 'Magnus force', color: INK.red, size: 76 },
    { text: 'F_M = ½ ρ C_L A v²', color: INK.red, size: 60 },
    { text: 'F_M ≈ 3 N   mg ≈ 4 N', color: INK.graphite, size: 56 },
  ], { p: seg(t, T.c09 + 0.2, T.c09 + 2.8) });
  // 6) the bend seen from above
  const bp = p(T.c10 + 0.2, 0.8);
  if (bp > 0) {
    const { x, y, w, h } = BOX;
    ink.raw(g => { g.save(); g.globalAlpha = 0.85 * bp; g.fillStyle = '#f6f1e4'; g.fillRect(x, y, w, h); g.restore(); });
    ink.path([[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]], { color: INK.graphite, width: 3, p: bp, seed: 9, alpha: 0.8 });
    ink.label([x + 18, y + h - 30], 'view from above', { color: INK.graphite, size: 44, p: p(T.c10 + 0.5, 0.5) });
    ink.path([top(-1.86, 25), top(5.46, 25)], { color: INK.graphite, width: 4, p: p(T.c10 + 0.6, 0.5) });
    ink.path([top(-1.55, 9.15), top(0.55, 9.15)], { color: '#b08a1a', width: 9, p: p(T.c10 + 0.7, 0.4) });
    ink.label(top(-4.3, 8.0), 'wall', { color: '#8a6a10', size: 42, p: p(T.c10 + 0.9, 0.4) });
    const pastT = [[0, 0], ...path.past].map(q => top(q[0], q[1]));
    ink.path(pastT, { color: INK.graphite, width: 5, p: p(T.c10 + 0.9, 0.4) });
    ink.dot(top(path.ball[0], path.ball[1]), { color: INK.red, r: 9, p: p(T.c10 + 1.2, 0.3) });
    const st = [[0, 0], ...path.straight].map(q => top(q[0], q[1]));
    ink.path(st, { color: INK.graphite, width: 4, dash: [12, 10], p: p(T.c10 + 1.4, 0.9), alpha: 0.8 });
    const cvT = path.curve.map(q => top(q[0], q[1]));
    ink.path(cvT, { color: INK.orange, width: 6, dash: [16, 10], dashOffset: flow, p: ease.inOut(seg(t, T.c10 + 2.2, T.c10 + 3.6)) });
    ink.label(top(-4.3, 15.5), 'bends more as it slows', { color: INK.orange, size: 40, p: p(T.c10 + 4.0, 0.5) });
    if (t > T.c10 + 3.6) {
      const u = ((t - T.c10 - 3.6) % 1.6) / 1.6, k = u * (path.curve.length - 1), i0 = Math.floor(k), fr = k - i0;
      const q0 = path.curve[i0], q1 = path.curve[Math.min(i0 + 1, path.curve.length - 1)];
      ink.dot(top(q0[0] + (q1[0] - q0[0]) * fr, q0[1] + (q1[1] - q0[1]) * fr), { color: INK.orange, r: 8, alpha: Math.min(1, (t - T.c10 - 3.6) * 3) });
    }
    // 7) the payoff: aim wide, the air brings it back
    const se = path.straight[path.straight.length - 1], aim = top(se[0], se[1]);
    ink.label([aim[0] + 10, aim[1] - 18], 'aim here', { color: INK.graphite, size: 44, p: p(T.c11 + 0.3, 0.5) });
    const ce = path.curve[path.curve.length - 1], hit = top(ce[0], ce[1]);
    ink.arrow([aim[0], aim[1] + 14], [hit[0] + 12, hit[1] + 14], { color: INK.red, width: 5, head: 18, p: p(T.c11 + 0.9, 0.6), label: 'the air does the rest', labelSize: 40, labelOff: [-60, 50] });
  }
  return {};
}
