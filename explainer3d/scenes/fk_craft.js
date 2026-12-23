// Free kick, V2: the frozen Blender frame turns into a sketchbook page and the physics is written on it.
// Plays straight after the realistic shot (its last frame is this plate).
import * as THREE from 'three';
import { ease, seg } from '../lib/time.js';
import { INK } from '../lib/ink.js';
import { PlateCraft } from '../lib/craft.js';

export const meta = { title: 'Free kick: craft transition', duration: 15, music: 'none' };
const V = (x, y, z) => new THREE.Vector3(x, y, z);
let pc, B, path, vdir;
const R = 0.11;

export async function build(ctx) {
  pc = await PlateCraft.load(ctx, '/plates/fk240w');
  path = await (await fetch('/plates/fk240w/path.json')).json();
  B = V(...pc.cam.ball);
  vdir = V(...path.v).normalize();
  const c = ctx.cue;
  c(0.25, 'paper'); c(0.7, 'pencil_long'); c(1.5, 'wash'); c(4.8, 'pencil'); c(5.8, 'pencil'); c(6.8, 'pencil');
  c(7.6, 'pencil'); c(8.4, 'pencil_long'); c(9.6, 'pencil'); c(10.3, 'pencil_long'); c(11.8, 'write'); c(12.6, 'write'); c(13.2, 'write');
}

// The plate is a 26 mm render from the shot's last camera position. The shot itself was 45 mm,
// so the page starts on the matching centre crop and pulls back to show the wall, the goal and room to write.
const C0 = 26 / 45;
function view(t) {
  const f = ease.inOut(seg(t, 0.5, 4.8));
  const z = C0 + (0.98 - C0) * f;
  const cx = 0.5, cy = 0.5 - 0.04 * f;
  return [cx - z / 2, cy - z / 2, z, z];
}

export async function draw(t, ctx) {
  pc.draw({
    view: view(t),
    paper: ease.inOut(seg(t, 0.2, 1.6)),
    line: ease.inOut(seg(t, 0.6, 3.0)),
    wash: ease.out(seg(t, 1.4, 3.8)),
    settle: ease.inOut(seg(t, 3.0, 4.6)),
    hatch: ease.inOut(seg(t, 3.2, 4.6)),
    boil: Math.floor(t * 8) % 16,
  });
}

// hand-drawn "view from above" box: world x/y (Blender, metres) -> box px
const BOX = { x: 1250, y: 70, w: 600, h: 430, x0: -4.5, x1: 6.5, y0: -1, y1: 27 };
const top = (x, y) => [BOX.x + (x - BOX.x0) / (BOX.x1 - BOX.x0) * BOX.w, BOX.y + BOX.h - (y - BOX.y0) / (BOX.y1 - BOX.y0) * BOX.h];

export async function renderAt(t, ctx) {
  const ink = ctx.ink, p = (a, d = 0.8) => ease.out(seg(t, a, a + d));
  // spin: an ellipse round the ball's equator, drawn with an arrow head
  const sp = p(4.8, 1.0);
  if (sp > 0) {
    const n = 48, pts = [];
    for (let i = 0; i <= n; i++) { const a = -2.6 + 4.4 * i / n; pts.push(B.clone().add(V(Math.cos(a) * R * 1.45, Math.sin(a) * R * 1.45, 0.0))); }
    ink.path(pts, { color: INK.purple, width: 6, p: sp, seed: 4 });
    if (sp > 0.95) {
      const a = 1.8, tip = B.clone().add(V(Math.cos(a) * R * 1.45, Math.sin(a) * R * 1.45, 0));
      const back = B.clone().add(V(Math.cos(a - 0.25) * R * 1.45, Math.sin(a - 0.25) * R * 1.45, 0));
      ink.arrow(back, tip, { color: INK.purple, width: 6, head: 30, p: 1 });
    }
    ink.label(B.clone().add(V(R * 1.6, 0, -0.03)), 'ω spin', { color: INK.purple, size: 62, p: p(5.3, 0.6) });
  }
  ink.arrow(B, B.clone().addScaledVector(vdir, 1.4), { color: INK.blue, width: 7, head: 34, p: p(5.8), label: 'v ≈ 25 m/s', labelSize: 58, labelAt: 'mid', labelOff: [150, 0] });
  const fm = V(0, 0, 1).cross(vdir).normalize();
  ink.arrow(B, B.clone().addScaledVector(fm, 0.21), { color: INK.red, width: 8, head: 36, p: p(6.8), label: 'F_M', labelSize: 70, labelOff: [0, -50] });
  ink.arrow(B, B.clone().add(V(0, 0, -0.075)), { color: INK.graphite, width: 7, head: 30, p: p(7.6, 0.6), label: 'mg', labelSize: 58, labelOff: [70, 0] });

  // projection from above: the wall, the goal, the straight line and the bend
  const bp = p(8.4, 0.9);
  if (bp > 0) {
    const { x, y, w, h } = BOX;
    ink.raw(g => { g.save(); g.globalAlpha = 0.82 * bp; g.fillStyle = '#f6f1e4'; g.fillRect(x, y, w, h); g.restore(); });
    ink.path([[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]], { color: INK.graphite, width: 3, p: bp, seed: 9, alpha: 0.8 });
    ink.label([x + 18, y + h - 30], 'view from above', { color: INK.graphite, size: 46, p: p(8.8, 0.5) });
    ink.path([top(-1.86, 25), top(5.46, 25)], { color: INK.graphite, width: 4, p: p(8.9, 0.5) });               // goal line between the posts
    ink.path([top(-1.86, 25), top(-1.86, 26.2), top(5.46, 26.2), top(5.46, 25)], { color: INK.graphite, width: 3, p: p(9.1, 0.5), alpha: 0.7 });
    ink.path([top(-1.55, 9.15), top(0.55, 9.15)], { color: '#b08a1a', width: 9, p: p(9.0, 0.4) });           // the wall
    ink.label(top(-4.3, 8.0), 'wall', { color: '#8a6a10', size: 44, p: p(9.2, 0.4) });
    ink.dot(top(0, 0), { color: INK.graphite, r: 8, p: p(8.9, 0.3) });
    const st = path.straight.map(q => top(q[0], q[1]));
    const cv = [[0, 0], ...path.curve].map(q => top(q[0], q[1]));
    ink.path([top(0, 0), ...st], { color: INK.graphite, width: 4, dash: [12, 10], p: p(9.6, 0.8), seed: 2, alpha: 0.8 });
    ink.label([st[st.length - 1][0] - 20, st[st.length - 1][1] + 60], 'no spin', { color: INK.graphite, size: 42, p: p(10.1, 0.4) });
    ink.path(cv, { color: INK.orange, width: 7, p: ease.inOut(seg(t, 10.3, 11.5)), seed: 6 });
    ink.label(top(-4.3, 18.5), 'spin', { color: INK.orange, size: 48, p: p(11.2, 0.4) });
    // little sideways pushes along the bend
    [0.3, 0.55, 0.8].forEach((f, i) => {
      const q = path.curve[Math.floor(f * (path.curve.length - 1))];
      const a = top(q[0], q[1]); ink.arrow(a, [a[0] - 42, a[1]], { color: INK.red, width: 4, head: 14, p: p(11.6 + i * 0.2, 0.4) });
    });
  }
  // the law, written by hand in the empty sky
  ink.note([80, 120], [
    { text: 'F_M = ½ ρ C_L A v²', color: INK.red, size: 76 },
    { text: '≈ 3.7 N, always sideways', color: INK.graphite, size: 56 },
    { text: 'F_M ⟂ v  and  ⟂ ω', color: INK.blue, size: 56 },
  ], { p: seg(t, 11.8, 13.8) });
  return {};
}
