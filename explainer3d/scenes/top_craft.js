// Spinning top, V2: frozen Blender plate -> sketchbook breakdown of precession -> back to the photo.
import * as THREE from 'three';
import { ease, seg } from '../lib/time.js';
import { INK } from '../lib/ink.js';
import { PlateCraft } from '../lib/craft.js';

// narration starts (seconds from the freeze); the voice files are vo/top/tNN.wav
export const B = { t02: 0.1, t03: 2.6, t04: 7.2, t05: 14.0, t06: 18.8, t07: 27.6, t08: 33.8, t09: 42.2, t10: 46.0 };
export const meta = { title: 'Spinning top: craft breakdown', duration: 47.5, music: 'none', beats: B };
const V = (x, y, z) => new THREE.Vector3(x, y, z);
let pc, A, ax, com, tip, tq, horiz;

export async function build(ctx) {
  pc = await PlateCraft.load(ctx, '/plates/topp');
  A = await (await fetch('/plates/topp/anchors.json')).json();
  ax = V(...A.axis).normalize(); com = V(...A.com); tip = V(0, 0, 0);
  tq = V(-com.y, com.x, 0).normalize();                  // r x (-z): horizontal, at right angles to the lean
  horiz = V(ax.x, ax.y, 0).normalize();
  const c = ctx.cue;
  c(0.0, 'paper'); c(0.15, 'pencil_long'); c(0.5, 'wash');
  [[B.t03, 'pencil'], [B.t03 + 1.6, 'pencil'], [B.t04 + 0.5, 'pencil'], [B.t04 + 2.6, 'pencil_long'], [B.t05 + 0.4, 'pencil'],
   [B.t06 + 0.4, 'pencil_long'], [B.t06 + 4.5, 'write'], [B.t07 + 0.6, 'pencil'], [B.t07 + 2.8, 'write'], [B.t08 + 0.5, 'pencil_long'],
   [B.t09 + 0.3, 'write'], [B.t09 + 1.4, 'write'], [45.9, 'paper']].forEach(([t, k]) => c(t, k));
}

const C0 = 40 / 58;   // shot lens / plate lens: the page starts on the matching crop
function view(t) {
  const out = ease.inOut(seg(t, 0.3, 3.0)), back = ease.inOut(seg(t, 45.8, 47.3));
  const zoom8 = 0.0 * ease.inOut(seg(t, B.t08, B.t08 + 2)) * (1 - ease.inOut(seg(t, B.t09 + 1, B.t09 + 3)));
  let z = C0 + (0.93 - C0) * out - zoom8; z = z + (C0 - z) * back;
  const up8 = 0.07 * ease.inOut(seg(t, B.t06, B.t06 + 2)) * (1 - back);
  const cx = 0.5, cy = 0.5 - 0.03 * out * (1 - back) - up8;
  return [cx - z / 2, cy - z / 2, z, z];
}
export async function draw(t) {
  const back = ease.inOut(seg(t, 45.8, 47.3));
  pc.draw({
    view: view(t),
    paper: ease.inOut(seg(t, 0.0, 0.8)) * (1 - back), line: ease.inOut(seg(t, 0.1, 1.4)) * (1 - back),
    wash: ease.out(seg(t, 0.4, 1.9)) * (1 - back), settle: ease.inOut(seg(t, 1.2, 2.6)) * (1 - back),
    hatch: ease.inOut(seg(t, 1.6, 2.8)) * (1 - back), boil: Math.floor(t * 8) % 16,
  });
}

export async function renderAt(t, ctx) {
  const ink = ctx.ink, p = (a, d = 0.8) => ease.out(seg(t, a, a + d));
  const fade = 1 - ease.inOut(seg(t, 45.6, 46.6));       // all the ink lifts off before the photo comes back
  if (fade <= 0) return {};
  const o = (x) => ({ alpha: fade, ...x });
  // spin: a curl round the axis near the crown, dashes flowing the way it turns
  const u1 = V(1, 0, 0).sub(ax.clone().multiplyScalar(ax.x)).normalize(), u2 = ax.clone().cross(u1);
  const cc = ax.clone().multiplyScalar(0.058), cr = 0.016, pts = [];
  for (let i = 0; i <= 40; i++) { const a = 0.3 + 5.2 * i / 40; pts.push(cc.clone().addScaledVector(u1, Math.cos(a) * cr).addScaledVector(u2, Math.sin(a) * cr)); }
  ink.path(pts, o({ color: INK.purple, width: 4, dash: [10, 8], dashOffset: -t * 50, p: p(0.9, 0.8), seed: 3 }));
  // forces
  ink.arrow(com, com.clone().add(V(0, 0, -0.03)), o({ color: INK.graphite, width: 7, head: 28, p: p(B.t03), label: 'mg', labelSize: 60, labelOff: [-80, -20] }));
  ink.dot(com, o({ color: INK.graphite, r: 8, p: p(B.t03, 0.3) }));
  ink.arrow(tip, V(0, 0, 0.04), o({ color: INK.green, width: 7, head: 28, p: p(B.t03 + 1.6), label: 'N', labelSize: 60, labelOff: [60, 30] }));
  // lever arm: the two lines of action do not meet
  ink.line(V(com.x, com.y, -0.004), V(com.x, com.y, 0.06), o({ color: INK.graphite, width: 3, dash: [8, 8], p: p(B.t04 + 0.5, 0.6), alpha: 0.6 * fade }));
  ink.line(V(0, 0, -0.004), V(0, 0, 0.06), o({ color: INK.green, width: 3, dash: [8, 8], p: p(B.t04 + 0.7, 0.6), alpha: 0.6 * fade }));
  ink.line(V(0, 0, -0.002), V(com.x, com.y, -0.002), o({ color: INK.red, width: 5, p: p(B.t04 + 1.6, 0.5) }));
  ink.label(V(com.x * 0.5, com.y * 0.5, -0.006), 'r', o({ color: INK.red, size: 56, p: p(B.t04 + 2.0, 0.4), offset: [0, 36] }));
  // the twist that tries to tip it over (a curl in the lean plane)
  const tw = [];
  for (let i = 0; i <= 30; i++) { const a = -0.4 + 1.3 * i / 30; tw.push(V(0, 0, 0).addScaledVector(horiz, Math.sin(a) * 0.05).add(V(0, 0, Math.cos(a) * 0.05))); }
  ink.path(tw, o({ color: INK.red, width: 4, p: p(B.t04 + 2.6, 0.8), seed: 5 }));
  if (t > B.t04 + 3.4) ink.arrow(tw[26], tw[30], o({ color: INK.red, width: 4, head: 20, p: 1 }));
  // torque vector: sideways
  ink.arrow(tip, tq.clone().multiplyScalar(0.032), o({ color: INK.red, width: 8, head: 32, p: p(B.t05 + 0.4), label: 'τ', labelSize: 70, labelOff: [30, -30] }));
  // angular momentum along the axis
  const Lt = ax.clone().multiplyScalar(0.088);
  ink.arrow(tip, Lt, o({ color: INK.purple, width: 9, head: 36, p: p(B.t06 + 0.4, 1.0), label: 'L', labelSize: 74, labelOff: [-50, -20] }));
  // ΔL = τ Δt at the tip of L
  const dL = Lt.clone().addScaledVector(tq, 0.022);
  ink.arrow(Lt, dL, o({ color: INK.red, width: 6, head: 24, p: p(B.t07 + 0.6, 0.6), label: 'ΔL', labelSize: 56, labelOff: [-20, -55] }));
  // the tip of L walks round a circle; a ghost arrow keeps going round it
  const zc = Lt.z, rr = Math.hypot(Lt.x, Lt.y), ph0 = Math.atan2(Lt.y, Lt.x);
  const circ = []; for (let i = 0; i <= 64; i++) { const a = ph0 + 2 * Math.PI * i / 64; circ.push(V(Math.cos(a) * rr, Math.sin(a) * rr, zc)); }
  ink.path(circ, o({ color: INK.orange, width: 4, dash: [14, 10], dashOffset: -t * 40, p: ease.inOut(seg(t, B.t08 + 0.5, B.t08 + 2.3)), seed: 8 }));
  if (t > B.t08 + 2.3) {
    const a = ph0 + (t - B.t08 - 2.3) * 1.3, g = V(Math.cos(a) * rr, Math.sin(a) * rr, zc);
    ink.arrow(tip, g, o({ color: INK.purple, width: 5, head: 24, alpha: 0.4 * fade }));
    ink.dot(g, o({ color: INK.orange, r: 9 }));
    ink.arrow(g, g.clone().add(V(-Math.sin(a), Math.cos(a), 0).multiplyScalar(0.022)), o({ color: INK.red, width: 4, head: 18 }));
  }
  ink.label(V(-Lt.x, -Lt.y, zc + 0.012), 'precession', o({ color: INK.orange, size: 64, p: p(B.t09, 0.6) }));
  // the formulas, written as they are said
  ink.note([1300, 330], [
    { text: 'τ = r × mg', color: INK.red, size: 66 },
  ], o({ p: seg(t, B.t05 + 1.4, B.t05 + 2.4) }));
  ink.note([1300, 410], [{ text: 'L = I ω', color: INK.purple, size: 66 }], o({ p: seg(t, B.t06 + 4.5, B.t06 + 5.3) }));
  ink.note([1300, 490], [{ text: 'ΔL = τ Δt', color: INK.red, size: 66 }], o({ p: seg(t, B.t07 + 2.8, B.t07 + 3.6) }));
  ink.note([1300, 590], [
    { text: 'Ω = m g r / (I ω)', color: INK.orange, size: 72 },
    { text: 'faster spin → slower turn', color: INK.graphite, size: 52 },
  ], o({ p: seg(t, B.t09 + 0.3, B.t09 + 2.6) }));
  return {};
}
