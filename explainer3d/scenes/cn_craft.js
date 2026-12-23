// Cannonball, hard stop: the ball hangs past the cliff edge and the page forms around it.
// Then the view pulls back off the picture onto the page: the Earth is drawn round it, the ball goes into orbit,
// and the Moon does the same thing.
import * as THREE from 'three';
import { ease, seg } from '../lib/time.js';
import { INK } from '../lib/ink.js';
import { PlateCraft } from '../lib/craft.js';

export const meta = { title: 'Cannonball: hard stop, falling and missing', duration: 46, music: 'none' };
const V = (x, y, z) => new THREE.Vector3(x, y, z);
const SW = 1920, SH = 1080;
let pc, B, BU, BV, arcs = [], orbit = [];
// beats (seconds into this clip), matched to the voice lines
export const T = { o02: 1.2, o03: 4.9, o04: 7.0, o05: 10.9, o06: 18.6, o07: 25.2, o08: 33.5, o09: 37.8 };

// planar orbit sim in Earth units (R = 1, GM = 1, circular speed at the surface = 1), start at the top moving right
function fly(v, tmax = 7.0) {
  let x = 0, y = 1.04, vx = v, vy = 0; const dt = 0.002, P = [[x, y]]; let k = 0;
  for (let t = 0; t < tmax; t += dt, k++) {
    const r = Math.hypot(x, y), a = 1 / (r * r * r);
    vx -= a * x * dt; vy -= a * y * dt; x += vx * dt; y += vy * dt;
    if (Math.hypot(x, y) < 1.0 && t > 0.05) { P.push([x, y]); break; }
    if (k % 5 === 0) P.push([x, y]);
    if (t > 0.5 && x < 0 && Math.abs(y - 1) < 0.01 && x > -0.05) break;
  }
  return P;
}

export async function build(ctx) {
  pc = await PlateCraft.load(ctx, '/plates/cnp');
  B = V(...pc.cam.ball);
  const q = pc.projectPlate ? pc.projectPlate(B) : null;
  BU = q ? q[0] : 1212.1 / 3840; BV = q ? q[1] : 1003.1 / 2160;
  arcs = [fly(0.76), fly(0.9), fly(0.97)];
  orbit = []; for (let i = 0; i <= 160; i++) { const a = Math.PI / 2 - 2 * Math.PI * i / 160; orbit.push([Math.cos(a) * 1.002, Math.sin(a) * 1.002]); }
  const c = ctx.cue;
  c(0.0, 'paper'); c(0.15, 'pencil_long'); c(0.5, 'wash'); c(0.9, 'pencil_long');
  c(7.3, 'pencil'); c(8.3, 'pencil_long'); c(9.2, 'write'); c(11.1, 'pencil'); c(12.4, 'pencil_long'); c(13.4, 'pencil_long');
  c(14.8, 'write'); c(16.0, 'pencil'); c(16.6, 'write'); c(18.8, 'paper');
  c(20.0, 'pencil_long'); c(22.2, 'pencil'); c(23.0, 'write'); c(25.5, 'pencil'); c(26.8, 'pencil_long'); c(28.3, 'pencil_long');
  c(29.2, 'write'); c(30.5, 'pencil'); c(34.2, 'write'); c(38.0, 'paper'); c(40.0, 'pencil_long'); c(40.8, 'pencil'); c(42.0, 'pencil'); c(42.8, 'write');
}

// ---------- the view: plate crop first, then off the picture onto the page ----------
const C0 = 22 / 32;                       // shot 32 mm, plate 22 mm
function plateView(t) {
  const punch = 0.016 * Math.exp(-t * 9) * Math.sin(t * 30);
  const f = ease.inOut(seg(t, 0.3, 18));
  const z = C0 - 0.06 * f - punch;
  const cx = 0.5 - 0.03 * f, cy = 0.5 + 0.01 * f;
  return [cx - z / 2, cy - z / 2, z, z];
}
// Earth diagram on the page: centre and radius in screen px
function earth(t) {
  const u = ease.inOut(seg(t, T.o09, T.o09 + 2.2));
  return { cx: 960 + (700 - 960) * u, cy: 600 + (560 - 600) * u, R: 400 + (118 - 400) * u };
}
function pageWp(t) { const E = earth(t); return 150 * E.R / 400; }  // plate width on the page, px
function view(t) {
  const v0 = plateView(t);
  const u = ease.inOut(seg(t, T.o06, T.o06 + 2.9));
  if (u <= 0) return v0;
  // ball screen position and plate width, interpolated in log scale
  const s0 = [(BU - v0[0]) / v0[2] * SW, (BV - v0[1]) / v0[3] * SH], w0 = SW / v0[2];
  const E = earth(t), s1 = [E.cx, E.cy - E.R], w1 = pageWp(t);
  const s = [s0[0] + (s1[0] - s0[0]) * u, s0[1] + (s1[1] - s0[1]) * u];
  const Wp = Math.exp(Math.log(w0) + (Math.log(w1) - Math.log(w0)) * u);
  const w = SW / Wp, h = w;
  return [BU - s[0] / SW * w, BV - s[1] / SH * h, w, h];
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

const BOX = { x: 1150, y: 430, w: 700, h: 400 };
export async function renderAt(t, ctx) {
  const ink = ctx.ink, p = (a, d = 0.8) => ease.out(seg(t, a, a + d));
  const fadeA = 1 - seg(t, T.o06 - 0.1, T.o06 + 0.7);        // plate-scale notes leave as we pull back
  const fwd = V(0, 1, 0);
  if (fadeA > 0) {
    const A = { alpha: fadeA };
    // motion still readable: speed lines behind the frozen ball
    [-0.5, 0, 0.5].forEach((k, i) => {
      const a = B.clone().add(V(0, -0.11, k * 0.07)), b = a.clone().add(V(0, -0.9 + Math.abs(k) * 0.3, 0));
      ink.line(a, b, { color: INK.graphite, width: 4, p: p(0.4 + i * 0.08, 0.5), alpha: 0.7 * fadeA, seed: 11 + i });
    });
    // sideways: nothing pushes it, it keeps its speed
    ink.arrow(B, B.clone().addScaledVector(fwd, 1.05), { color: INK.blue, width: 7, head: 34, p: p(T.o04 + 0.3), label: 'v', labelSize: 70, labelAt: 'end', labelOff: [10, -50], ...A });
    const flow = -t * 50;
    ink.path([B.clone().addScaledVector(fwd, 1.15), B.clone().addScaledVector(fwd, 6)], { color: INK.blue, width: 4, dash: [18, 14], dashOffset: flow, p: p(T.o04 + 1.3, 0.9), alpha: 0.75 * fadeA });
    ink.label(B.clone().add(V(0, 0.55, 0.32)), 'sideways: no force, same speed', { color: INK.blue, size: 46, p: p(T.o04 + 2.0, 0.6), ...A });
    // downward: gravity
    ink.arrow(B, B.clone().add(V(0, 0, -0.75)), { color: INK.red, width: 8, head: 34, p: p(T.o05 + 0.2), label: 'mg', labelSize: 66, labelOff: [-80, 10], ...A });
    // the first second, drawn to an exaggerated height
    const bp = p(T.o05 + 1.5, 0.8) * fadeA;
    if (bp > 0) {
      const { x, y, w, h } = BOX, X = m => x + 40 + m / 130 * (w - 80), Y = d => y + 70 + d / 6 * (h - 130);
      ink.raw(g => { g.save(); g.globalAlpha = 0.85 * bp; g.fillStyle = '#f6f1e4'; g.fillRect(x, y, w, h); g.restore(); });
      ink.path([[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]], { color: INK.graphite, width: 3, p: bp, seed: 9, alpha: 0.8 * fadeA });
      ink.label([x + 20, y + 44], 'the first second', { color: INK.graphite, size: 44, p: p(T.o05 + 1.7, 0.5), alpha: fadeA });
      ink.dot([X(0), Y(0)], { color: INK.graphite, r: 10, p: p(T.o05 + 1.9, 0.3), alpha: fadeA });
      ink.path([[X(0), Y(0)], [X(126), Y(0)]], { color: INK.blue, width: 4, dash: [14, 10], p: p(T.o05 + 2.3, 0.8), alpha: 0.8 * fadeA });
      const curve = (v) => { const P = []; for (let i = 0; i <= 24; i++) { const s = i / 24; P.push([X(v * s), Y(4.9 * s * s)]); } return P; };
      ink.path(curve(120), { color: INK.orange, width: 6, p: ease.inOut(seg(t, T.o05 + 2.6, T.o05 + 3.8)), alpha: fadeA });
      ink.dot([X(120), Y(4.9)], { color: INK.orange, r: 10, p: p(T.o05 + 3.8, 0.3), alpha: fadeA });
      ink.arrow([X(124), Y(0.15)], [X(124), Y(4.75)], { color: INK.red, width: 4, head: 16, p: p(T.o05 + 3.9, 0.5), alpha: fadeA });
      ink.label([X(98), Y(2.6)], '≈ 5 m', { color: INK.red, size: 56, p: p(T.o05 + 4.1, 0.5), alpha: fadeA });
      ink.label([X(84), Y(0) - 18], '120 m', { color: INK.blue, size: 40, p: p(T.o05 + 2.9, 0.5), alpha: fadeA });
      // a slower ball: shorter, but the same 5 m down
      ink.path(curve(60), { color: INK.graphite, width: 4, dash: [10, 8], p: ease.inOut(seg(t, T.o05 + 5.0, T.o05 + 5.9)), alpha: 0.8 * fadeA });
      ink.dot([X(60), Y(4.9)], { color: INK.graphite, r: 8, p: p(T.o05 + 5.9, 0.3), alpha: fadeA });
      ink.label([X(14), Y(5.6)], 'slower ball: same 5 m', { color: INK.graphite, size: 40, p: p(T.o05 + 6.0, 0.5), alpha: fadeA });
    }
  }
  // ---------- on the page: the Earth ----------
  if (t > T.o06 + 0.8) {
    const E = earth(t), S = (q) => [E.cx + q[0] * E.R, E.cy - q[1] * E.R];
    const fadeC = 1 - seg(t, T.o09 - 0.2, T.o09 + 0.8);       // the close-up notes give way to the Moon
    // the picture is a little photo stuck on the page: pencil frame round it
    const v = view(t), Wp = SW / v[2], Hp = SH / v[3], px = -v[0] / v[2] * SW, py = -v[1] / v[3] * SH;
    ink.path([[px, py], [px + Wp, py], [px + Wp, py + Hp], [px, py + Hp], [px, py]], { color: INK.graphite, width: 3, p: p(T.o06 + 1.6, 0.8), alpha: 0.7 });
    // Earth
    const circ = []; for (let i = 0; i <= 120; i++) { const a = Math.PI / 2 + 2 * Math.PI * i / 120; circ.push(S([Math.cos(a), Math.sin(a)])); }
    ink.path(circ, { color: INK.green || '#3d7a3a', width: 6, p: ease.inOut(seg(t, T.o06 + 1.4, T.o06 + 3.2)), seed: 21 });
    ink.label(S([0.0, -0.15]), 'Earth', { color: INK.graphite, size: 60 * Math.max(0.5, E.R / 400), p: p(T.o06 + 3.0, 0.5) });
    if (fadeC > 0) {
      // over 8 km the ground curves away by about 5 m (drawn hugely exaggerated)
      const tan0 = S([0.2, 1]), tan1 = S([0.66, 1]);
      ink.path([tan0, tan1], { color: INK.blue, width: 4, dash: [14, 10], p: p(T.o06 + 3.6, 0.7), alpha: 0.8 * fadeC });
      const g1 = S([0.66 / Math.hypot(0.66, 1) * 1.0, 1 / Math.hypot(0.66, 1)]);
      ink.arrow([tan1[0], tan1[1] + 6], [g1[0], g1[1] - 6], { color: INK.red, width: 4, head: 16, p: p(T.o06 + 4.2, 0.5), alpha: fadeC });
      ink.label([tan1[0] + 18, (tan1[1] + g1[1]) / 2 + 14], '5 m', { color: INK.red, size: 50, p: p(T.o06 + 4.4, 0.4), alpha: fadeC });
      ink.label([(tan0[0] + tan1[0]) / 2 - 20, tan0[1] - 26], '8 km', { color: INK.blue, size: 46, p: p(T.o06 + 4.0, 0.4), alpha: fadeC });
      // faster and faster: it lands farther, then never
      arcs.forEach((P, i) => ink.path(P.map(S), { color: INK.graphite, width: 4, dash: [10, 8], p: ease.inOut(seg(t, T.o07 + 0.3 + i * 1.2, T.o07 + 1.3 + i * 1.2)), alpha: 0.75 * fadeC, seed: 30 + i }));
    }
    const op = ease.inOut(seg(t, T.o07 + 3.1, T.o07 + 5.2));
    ink.path(orbit.map(q => S([q[0] * 1.04, q[1] * 1.04])), { color: INK.orange, width: 6, dash: [18, 12], dashOffset: t > T.o08 ? t * 40 : 0, p: op, seed: 40 });
    ink.label(S([1.0, 0.5]), '8 km/s', { color: INK.orange, size: 54 * Math.max(0.6, E.R / 400), p: p(T.o07 + 4.0, 0.5), alpha: fadeC });
    // every second: forward 8 km, down 5 m, and the ground has dropped 5 m too
    if (fadeC > 0) [0.18, 0.36, 0.54].forEach((a, i) => {
      const r = 1.04, q = [Math.sin(a) * r, Math.cos(a) * r], o = S(q), d = S([q[0] * 0.93, q[1] * 0.93]);
      ink.arrow(o, d, { color: INK.red, width: 4, head: 14, p: p(T.o07 + 5.3 + i * 0.4, 0.4), alpha: fadeC });
    });
    ink.label(S([-1.78, 0.38]), 'falling… and missing', { color: INK.orange, size: 58 * Math.max(0.6, E.R / 400), p: p(T.o08 + 0.7, 0.6), alpha: fadeC });
    ink.label(S([-0.98, 0.98]), 'orbit', { color: INK.orange, size: 64 * Math.max(0.6, E.R / 400), p: p(T.o08 + 1.4, 0.5), alpha: fadeC });
    // the ball keeps going round
    if (t > T.o08 + 0.4) {
      const a = Math.PI / 2 - (t - T.o08 - 0.4) * 0.9, r = 1.04;
      ink.dot(S([Math.cos(a) * r, Math.sin(a) * r]), { color: INK.graphite, r: 9 * Math.max(0.6, E.R / 400), alpha: Math.min(1, (t - T.o08 - 0.4) * 3) });
    }
    // ---------- the Moon ----------
    if (t > T.o09 + 1.8) {
      const RM = 3.6, mo = []; for (let i = 0; i <= 140; i++) { const a = 2 * Math.PI * i / 140; mo.push(S([Math.cos(a) * RM, Math.sin(a) * RM])); }
      ink.path(mo, { color: INK.purple, width: 4, dash: [16, 12], p: ease.inOut(seg(t, T.o09 + 2.2, T.o09 + 3.7)), alpha: 0.85, seed: 50 });
      const am = 0.5 - (t - T.o09 - 3.0) * 0.12, M = [Math.cos(am) * RM, Math.sin(am) * RM];
      const mp = p(T.o09 + 3.0, 0.5);
      if (mp > 0) {
        const c = S(M), rr = 0.27 * E.R; const disk = []; for (let i = 0; i <= 40; i++) { const a = 2 * Math.PI * i / 40; disk.push([c[0] + Math.cos(a) * rr, c[1] + Math.sin(a) * rr]); }
        ink.raw(g => { g.save(); g.globalAlpha = 0.8 * mp; g.fillStyle = '#d9d4c7'; g.beginPath(); disk.forEach((q, i) => i ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1])); g.fill(); g.restore(); });
        ink.path(disk, { color: INK.graphite, width: 4, p: mp, seed: 51 });
        ink.label([c[0] + rr + 14, c[1] - rr - 6], 'Moon', { color: INK.purple, size: 56, p: p(T.o09 + 3.2, 0.4) });
        const tg = [Math.sin(am), -Math.cos(am)], vtip = S([M[0] + tg[0] * 1.4, M[1] + tg[1] * 1.4]), inw = S([M[0] * 0.72, M[1] * 0.72]);
        ink.arrow(c, vtip, { color: INK.blue, width: 5, head: 20, p: p(T.o09 + 4.0, 0.5) });
        ink.arrow(c, inw, { color: INK.red, width: 5, head: 20, p: p(T.o09 + 4.4, 0.5) });
        ink.note([1240, 160], [
          { text: 'falling toward us', color: INK.red, size: 56 },
          { text: 'for 4.5 billion years', color: INK.graphite, size: 48 },
          { text: 'and missing', color: INK.orange, size: 56 },
        ], { p: seg(t, T.o09 + 4.8, T.o09 + 6.4) });
      }
    }
  }
  return {};
}
