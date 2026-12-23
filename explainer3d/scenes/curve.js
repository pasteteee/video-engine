// Video 1: why a free kick bends (Magnus effect).
import * as THREE from 'three';
import { keyframes, timewarp, seg, ease, win, beats, loadDurations } from '../lib/time.js';
import { INK } from '../lib/ink.js';
import { skyDome, footballMaterial, grassField, groundLine, sun, canvasTex, rng } from '../lib/props.js';
import { simulate } from './curve_sim.js';

export const meta = { title: 'Why a free kick bends', duration: 60, music: 'curious', vo: 'curve' };

const V3 = (a) => new THREE.Vector3(...a);
const GOAL_X = 1.8, GOAL_Z = -25, WALL_Z = -9.15;
let S, B, W, ball, net, netBase, dummies = [], TK, TG, TF, TR, sFreeze, sGoal, P0, Pf, fwd, side, up;

export async function build(ctx) {
  const { scene, stage, cue } = ctx;
  const dur = await loadDurations('/vo/curve/durations.json');
  B = beats(dur, [['c01', 0.7], ['c02', '+0.5'], ['c03', '+0.5'], ['c04', '+1.6'], ['c05', '+0.5'], ['c06', '+0.6'],
    ['c07', '+0.4'], ['c08', '+0.5'], ['c09', '+0.5'], ['c10', '+0.7'], ['c11', '+0.6']]);
  meta.beats = B;
  S = simulate({ speed: 26, elev: 18, yaw: 7, spin: 10 });
  sGoal = S.P.findIndex(p => p[2] < GOAL_Z) * S.dt;
  sFreeze = 0.3;
  TK = B.c01.b + 0.25;                       // kick
  const slow = 0.55;
  TG = TK + sGoal / slow;                    // ball crosses the goal line
  TR = TG + 0.9;                             // rewind starts
  TF = B.c03.b + 0.15;                       // freeze lands
  const resume = B.c11.a + 0.3;
  meta.duration = Math.ceil(B.c11.b + 5.2);
  // rate keys: slow-mo flight, hold, fast rewind easing into a freeze, then resume at the end
  const rewindLen = TF - TR;
  const back = sGoal + 0.25 - sFreeze;       // sim seconds to rewind (ball goes past line a bit)
  const rr = -back / (rewindLen * 0.62);
  W = timewarp([[0, 0], [TK - 0.001, 0], [TK, slow], [TG + 0.35, slow], [TG + 0.5, 0.12], [TR, 0.12], [TR + 0.25, rr], [TF - rewindLen * 0.42, rr], [TF, 0],
    [resume, 0], [resume + 0.4, slow], [meta.duration, slow]], meta.duration + 1);
  // sim time s(t) = warp - offset so the kick is s = 0
  const off = W(TK);
  meta.s = t => Math.max(0, W(t) - off);
  // check where the rewind actually lands and nudge sFreeze to it
  sFreeze = meta.s(TF + 0.2);

  P0 = V3(S.at(0)); Pf = V3(S.at(sFreeze));
  const vf = V3(S.vel(sFreeze)); fwd = vf.clone().setY(0).normalize(); up = V3([0, 1, 0]);
  side = new THREE.Vector3().crossVectors(up, fwd).normalize(); // cling side (left of travel)

  // ---- world ----
  scene.fog = new THREE.Fog(0xcfdde6, 70, 230);
  skyDome(scene, { top: '#5a8fc8', horizon: '#dfe9ee', bottom: '#7d9a78' });
  scene.add(new THREE.HemisphereLight(0xcfe3ff, 0x3a5a2a, 0.55));
  sun(scene, { dir: [-0.55, 1.0, 0.45], intensity: 2.8, box: 24, center: [0, 0, -12] });
  grassField(scene, { stripe: 5.5 });
  // markings: goal line, penalty box, six-yard box, penalty arc
  const gl = GOAL_Z, gx = GOAL_X;
  groundLine(scene, [[gx - 34, gl], [gx + 34, gl]]);
  groundLine(scene, [[gx - 20.15, gl], [gx - 20.15, gl + 16.5], [gx + 20.15, gl + 16.5], [gx + 20.15, gl]]);
  groundLine(scene, [[gx - 9.16, gl], [gx - 9.16, gl + 5.5], [gx + 9.16, gl + 5.5], [gx + 9.16, gl]]);
  const arc = []; for (let a = -0.93; a <= 0.93; a += 0.06) arc.push([gx + Math.sin(a) * 9.15, gl + 11 + Math.cos(a) * 9.15]);
  groundLine(scene, arc.filter(p => p[1] > gl + 16.5));

  // goal: posts, bar, net
  const white = new THREE.MeshStandardMaterial({ color: 0xf5f5f2, roughness: 0.35, metalness: 0.1 });
  const post = (x, y, z, h, rx = 0, rz = 0) => { const m = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, h, 20), white); m.position.set(x, y, z); m.rotation.set(rx, 0, rz); m.castShadow = true; scene.add(m); };
  post(gx - 3.66, 1.22, gl, 2.44); post(gx + 3.66, 1.22, gl, 2.44); post(gx, 2.44, gl, 7.44, 0, Math.PI / 2);
  const netMat = new THREE.LineBasicMaterial({ color: 0xe8e8e8, transparent: true, opacity: 0.55 });
  const ng = []; const D = 2.0, step = 0.14;
  for (let x = -3.66; x <= 3.67; x += step) { ng.push(gx + x, 2.44, gl, gx + x, 2.3, gl - D, gx + x, 2.3, gl - D, gx + x, 0, gl - D); }
  for (let y = 0; y <= 2.31; y += step) { ng.push(gx - 3.66, y, gl - D, gx + 3.66, y, gl - D); }
  for (let z = 0; z <= D; z += step) { ng.push(gx - 3.66, 2.44 - 0.14 * z / D, gl - z, gx + 3.66, 2.44 - 0.14 * z / D, gl - z); }
  for (const sx of [-3.66, 3.66]) {
    for (let z = 0; z <= D; z += step) ng.push(gx + sx, 0, gl - z, gx + sx, 2.44 - 0.14 * z / D, gl - z);
    for (let y = 0; y <= 2.44; y += step) ng.push(gx + sx, y, gl, gx + sx, Math.min(y, 2.3), gl - D);
  }
  const netGeo = new THREE.BufferGeometry(); netGeo.setAttribute('position', new THREE.Float32BufferAttribute(ng, 3));
  net = new THREE.LineSegments(netGeo, netMat); scene.add(net); netBase = Float32Array.from(ng);

  // defensive wall: four faceless training mannequins
  const shirt = new THREE.MeshStandardMaterial({ color: 0xb02a2a, roughness: 0.7 });
  const shorts = new THREE.MeshStandardMaterial({ color: 0x1b1b22, roughness: 0.8 });
  const skin = new THREE.MeshStandardMaterial({ color: 0xd8d2c8, roughness: 0.55 });
  for (const x of [-1.25, -0.75, -0.25, 0.25]) {
    const g = new THREE.Group();
    const leg = new THREE.CapsuleGeometry(0.075, 0.75, 6, 12);
    for (const lx of [-0.1, 0.1]) { const l = new THREE.Mesh(leg, skin); l.position.set(lx, 0.45, 0); g.add(l); }
    const sh = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.18, 0.25, 20), shorts); sh.position.y = 0.92; g.add(sh);
    const torso = new THREE.Mesh(new THREE.CapsuleGeometry(0.2, 0.45, 8, 20), shirt); torso.position.y = 1.32; torso.scale.set(1, 1, 0.7); g.add(torso);
    for (const ax of [-0.27, 0.27]) { const a = new THREE.Mesh(new THREE.CapsuleGeometry(0.06, 0.5, 6, 10), shirt); a.position.set(ax, 1.25, 0.05); a.rotation.z = ax > 0 ? 0.12 : -0.12; g.add(a); }
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.115, 24, 16), skin); head.position.y = 1.78; head.scale.set(1, 1.12, 1); g.add(head);
    g.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    g.position.set(x, 0, WALL_Z); g.rotation.y = Math.atan2(-x, -WALL_Z) + Math.PI * 0; scene.add(g); dummies.push(g);
  }
  // distant stands
  const r = rng(3);
  const crowd = canvasTex(1024, 256, (g, w, h) => {
    g.fillStyle = '#2a2f38'; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 9000; i++) { const c = ['#c94a3a', '#e8e2d0', '#3b5fa0', '#d9b44a', '#55606e'][Math.floor(r() * 5)]; g.fillStyle = c; g.globalAlpha = 0.5 + r() * 0.5; g.fillRect(r() * w, r() * h, 2, 3); }
    g.globalAlpha = 1; g.fillStyle = '#1d222a'; for (let y = 0; y < h; y += 32) g.fillRect(0, y, w, 3);
  }, { repeat: 1 }); crowd.repeat.set(6, 1);
  const standMat = new THREE.MeshStandardMaterial({ map: crowd, roughness: 1 });
  const stand = new THREE.Mesh(new THREE.CylinderGeometry(95, 115, 22, 64, 1, true, 0, Math.PI * 2), standMat);
  stand.material.side = THREE.BackSide; stand.position.set(0, 9, -15); scene.add(stand);
  // ball
  ball = new THREE.Mesh(new THREE.SphereGeometry(0.11, 96, 64), footballMaterial());
  ball.castShadow = true; scene.add(ball);

  // ---- sound cues ----
  cue(0, 'amb_stadium', { len: meta.duration });
  cue(TK, 'kick'); cue(TK + 0.05, 'whoosh', { len: 1.6 });
  cue(TG, 'net');
  cue(TR, 'rewind', { len: TF - TR }); cue(TF, 'freeze');
  cue(TF + 0.35, 'paper');
  for (const k of ['c04', 'c05', 'c06', 'c07', 'c08', 'c10']) cue(B[k].a + 0.2, 'pencil', { len: 1.4 });
  cue(B.c09.a + 0.2, 'chalk', { len: 2 });
  cue(B.c11.a, 'paper'); cue(resume + 0.2, 'whoosh', { len: 1.5 });
  meta.TGoal2 = resume + (sGoal - sFreeze) / slow; cue(meta.TGoal2, 'net');
  cue(meta.TGoal2 + 1.2, 'paper'); cue(meta.TGoal2 + 1.6, 'pencil', { len: 1.5 });
}

function placeBall(s) {
  ball.position.copy(V3(S.at(s)));
  ball.rotation.set(0.35, s * S.spin * Math.PI * 2, 0.15);
}

export async function renderAt(t, ctx) {
  const { camera: cam, ink } = ctx;
  const s = meta.s(t);
  placeBall(s);
  // wall jumps as the ball is struck
  const jump = Math.sin(Math.PI * Math.min(1, Math.max(0, (s - 0.12) / 0.55))) * 0.32;
  dummies.forEach((d, i) => d.position.y = jump * (0.9 + 0.1 * i));
  // net bulge after the ball arrives
  const pos = net.geometry.attributes.position, hit = V3(S.at(sGoal));
  const ds = s - sGoal;
  for (let i = 0; i < pos.count; i++) {
    const x = netBase[i * 3], y = netBase[i * 3 + 1], z = netBase[i * 3 + 2];
    const dd = Math.hypot(x - hit.x, y - hit.y);
    const amp = ds > 0 ? 0.55 * Math.exp(-dd * dd / 1.2) * Math.sin(Math.min(Math.PI, ds * 7)) * Math.exp(-ds * 1.2) : 0;
    pos.setZ(i, z - amp * Math.min(1, (GOAL_Z - z) / 2 + 0.1));
  }
  pos.needsUpdate = true;
  // after crossing the line the ball is caught by the net
  if (s > sGoal) { const k = Math.min(1, ds * 3); ball.position.z = Math.max(ball.position.z, GOAL_Z - 1.2 - 0.3 * k); ball.position.y = Math.max(0.11, ball.position.y); }

  // ---- camera ----
  const look = { nb: 0, freeze: 0, pulse: 0 };
  const tvPos = [-0.6, 2.0, 4.8];
  const bp = ball.position;
  let cp, ct, fov = 38;
  const sideCam = Pf.clone().addScaledVector(side, 1.45).addScaledVector(fwd, -0.25).add(V3([0, 0.22, 0]));
  const sideCam2 = Pf.clone().addScaledVector(side, 0.95).addScaledVector(fwd, -0.5).add(V3([0, 0.32, 0]));
  const topCam = Pf.clone().add(V3([0, 1.75, 0])).addScaledVector(fwd, -0.12);
  const highCam = V3([0.9, 23, -12.3]);
  if (t < TK) {
    const f = ease.inOut(seg(t, 0, TK));
    cp = V3([1.6 - 0.9 * f, 0.55 + 0.6 * f, 2.4 + 1.6 * f]); ct = V3([0.6 + 0.4 * f, 0.6 + 0.4 * f, -20]);
    fov = 34 + 4 * f;
  } else if (t < TR) {
    cp = V3(tvPos); const f = ease.inOut(seg(t, TK, TK + 0.7));
    ct = V3([1, 1, -20]).lerp(bp.clone().add(V3([0, 0.2, 0])).lerp(V3([GOAL_X, 1.2, GOAL_Z]), 0.35), f);
  } else if (t < B.c06.a) {
    const f = ease.inOut(seg(t, TR, TF + 0.4));
    const g = ease.inOut(seg(t, B.c05.a - 0.2, B.c05.b));
    const startT = V3([1, 1, -20]).lerp(V3(S.at(sGoal)).lerp(V3([GOAL_X, 1.2, GOAL_Z]), 0.35), 1);
    cp = V3(tvPos).lerp(sideCam, f).lerp(sideCam2, g);
    ct = startT.lerp(Pf, ease.out(seg(t, TR, TF)));
    // gentle drift during the hold
    cp.addScaledVector(fwd, 0.12 * Math.sin((t - TF) * 0.25));
    fov = 38 - 10 * f;
  } else if (t < B.c10.a) {
    const f = ease.inOut(seg(t, B.c06.a - 0.2, B.c06.a + 1.6));
    cp = sideCam2.clone().lerp(topCam, f); ct = Pf.clone();
    cam.up.copy(up.clone().lerp(fwd, f).normalize());
    fov = 28 + 6 * f;
  } else if (t < B.c11.a) {
    const f = ease.inOut(seg(t, B.c10.a - 0.3, B.c10.a + 2.2));
    cp = topCam.clone().lerp(highCam, f); ct = Pf.clone().lerp(V3([0.9, 0, -12.3]), f);
    cam.up.copy(fwd.clone().lerp(side, f).normalize()); fov = 34 + 6 * f;
  } else {
    const f = ease.inOut(seg(t, B.c11.a, B.c11.a + 1.8));
    const endPos = V3([-1.2, 2.3, 5.2]);
    cp = highCam.clone().lerp(endPos, f);
    const goalT = V3([GOAL_X - 1, 1.3, GOAL_Z]);
    ct = V3([0.9, 0, -12.3]).lerp(bp.clone().lerp(goalT, 0.5), f);
    cam.up.copy(side.clone().lerp(up, ease.inOut(seg(t, B.c11.a, B.c11.a + 1.2))).normalize());
    if (t > meta.TGoal2 + 0.6) { const g = ease.inOut(seg(t, meta.TGoal2 + 0.6, meta.duration)); cp.lerp(V3([GOAL_X - 2.5, 1.6, GOAL_Z + 6]), g * 0.35); }
  }
  if (t < B.c06.a - 0.2) cam.up.set(0, 1, 0);
  cam.position.copy(cp); cam.fov = fov; cam.lookAt(ct);
  cam.updateMatrixWorld();

  // ---- looks ----
  const frozen = win(t, TF - 0.25, B.c11.a + 0.4, 0.3, 0.5);
  look.freeze = frozen * (1 - ease.inOut(seg(t, TF + 0.3, TF + 1.5)) * 0.7);
  look.pulse = seg(t, TF - 0.05, TF + 1.2) * (t < TF + 1.2 ? 1 : 0);
  const bs = ctx.stage.project(Pf);
  look.wipeAt = [bs[0] / ctx.W, bs[1] / ctx.H];
  const wipeIn = ease.inOut(seg(t, TF + 0.3, TF + 1.7));
  const wipeOut = ease.inOut(seg(t, B.c11.a, B.c11.a + 1.3));
  const endT = meta.TGoal2 + 1.2;
  const wipeEnd = ease.inOut(seg(t, endT, endT + 1.4));
  look.nb = Math.max(wipeIn * (1 - wipeOut), wipeEnd);
  if (t >= B.c11.a) look.wipeAt = [0.5, 0.5];
  if (t >= endT) look.wipeAt = [0.62, 0.55];

  // ---- ink ----
  drawInk(t, ink, ctx);
  return look;
}

function drawInk(t, ink, ctx) {
  const vis = (a, b) => t > a && t < b;
  const fadeOut = 1 - seg(t, B.c11.a, B.c11.a + 0.6);
  if (t < B.c04.a || t > B.c11.a + 0.6) { if (t > meta.TGoal2 + 1.2) drawTitle(t, ink, ctx); return; }
  const R = 0.11, c = Pf;
  const al = { alpha: fadeOut };
  const P = (a, b, h = 0) => c.clone().addScaledVector(fwd, a).addScaledVector(side, b).add(V3([0, h, 0]));
  // v arrow
  const closeUp = t < B.c10.a;
  if (closeUp) {
    const pv = seg(t, B.c04.a + 0.2, B.c04.a + 1.3);
    ink.arrow(P(0.14, 0), P(0.5, 0), { p: pv, color: INK.red, width: 6, label: 'v ≈ 26 m/s', labelOff: [0, -46 * ink.u], ...al });
    // spin: ring arrow + axis
    const ps = seg(t, B.c05.a + 0.1, B.c05.a + 1.6);
    const a0 = Math.atan2(0, 1);
    const ringPts = [];
    for (let i = 0; i <= 50; i++) { const a = a0 + 0.6 + i / 50 * 5.0; ringPts.push(c.clone().addScaledVector(fwd, Math.cos(a) * 0.19).addScaledVector(side, Math.sin(a) * 0.19)); }
    ink.path(ringPts, { p: ps, color: INK.blue, width: 5, ...al });
    if (ps > 0.95) ink.arrow(ringPts[47], ringPts[50], { color: INK.blue, width: 5, head: 20, ...al });
    const pa = seg(t, B.c05.a + 0.9, B.c05.a + 1.9), ax = 1 - seg(t, B.c06.a - 0.3, B.c06.a + 0.3);
    ink.arrow(P(0, 0, -0.16), P(0, 0, 0.36), { p: pa, color: INK.blue, width: 4, alpha: ax * fadeOut });
    ink.label(P(0, 0, 0.42), 'ω ≈ 10 turns/s', { p: seg(t, B.c05.a + 1.5, B.c05.a + 2.4), color: INK.blue, size: 50, align: 'center', offset: [0, -20], alpha: ax * fadeOut });
    ink.label(P(-0.2, 0.2), 'ω', { p: seg(t, B.c06.a + 0.2, B.c06.a + 0.8), color: INK.blue, size: 60, align: 'center', alpha: fadeOut });
  }
  // streamlines (in ball frame air moves backwards: from +fwd to -fwd)
  const flow = (b0, cling) => {
    const pts = [];
    for (let i = 0; i <= 60; i++) {
      const a = 0.85 - i / 60 * 1.75;
      const sgn = Math.sign(b0), ab = Math.abs(b0);
      let b = ab + 0.75 * R * R * ab / (a * a + ab * ab) * (a > 0 || cling ? 1 : Math.exp(-(-a) * 9));
      let dfl = 0;
      if (cling) dfl = (0.5 - ab * 0.6) * ease.inOut(Math.min(1, Math.max(0, -a / 0.85))) * 2 * (ab < 0.3 ? 1 : 0.4);
      else dfl = -0.18 * Math.min(1, Math.max(0, -a / 0.8)) * (ab < 0.3 ? 1 : 0.3);
      b = sgn * b - dfl * (cling ? 1 : -1) * 1;
      if (!cling && a < 0.0 && ab < 0.3) b += Math.sin(a * 38 + ab * 20) * 0.025 * Math.min(1, -a * 4);
      pts.push(P(a, b, 0));
    }
    return pts;
  };
  if (t > B.c06.a && t < B.c10.a + 0.5) {
    const fo = 1 - seg(t, B.c10.a - 0.2, B.c10.a + 0.4);
    const p6 = seg(t, B.c06.a + 1.4, B.c06.a + 4.2);
    [0.135, 0.17, 0.215, 0.28].forEach((b0, i) => ink.path(flow(b0, true), { p: p6 - i * 0.08, color: INK.blue, width: 3.5, alpha: fo * fadeOut, seed: i + 10 }));
    ink.label(P(0.3, 0.42), 'flow clings', { p: seg(t, B.c06.a + 3, B.c06.a + 4.2), color: INK.blue, size: 52, align: 'center', alpha: fo });
    const p7 = seg(t, B.c07.a + 0.3, B.c07.a + 3.2);
    [-0.135, -0.17, -0.215, -0.28].forEach((b0, i) => ink.path(flow(b0, false), { p: p7 - i * 0.08, color: INK.graphite, width: 3.5, alpha: fo * fadeOut, seed: i + 20 }));
    ink.label(P(0.3, -0.42), 'breaks away', { p: seg(t, B.c07.a + 2.4, B.c07.a + 3.6), color: INK.graphite, size: 52, align: 'center', alpha: fo });
    // wake + reaction
    const p8a = seg(t, B.c08.a + 0.3, B.c08.a + 1.6), p8b = seg(t, B.c08.a + 3.2, B.c08.a + 4.6);
    ink.arrow(P(-0.3, -0.02), P(-0.62, -0.36), { p: p8a, color: INK.graphite, width: 5, alpha: fo, label: 'air thrown', labelOff: [-30 * ink.u, 40 * ink.u] });
    ink.arrow(P(0, 0.12), P(0, 0.6), { p: p8b, color: INK.red, width: 8, head: 30, alpha: fo, label: 'ball pushed', labelOff: [0, -44 * ink.u] });
    if (t > B.c09.a) {
      ink.note([90 * ink.u, 150 * ink.u], [
        { text: 'Magnus force', underline: true, size: 70 },
        'F ∝ ω × v',
        { text: 'F ≈ 3.7 N', color: INK.red },
        { text: 'weight ≈ 4.2 N', color: INK.graphite },
      ], { p: seg(t, B.c09.a + 0.2, B.c09.a + 3.4), alpha: fo, size: 60 });
    }
  }
  // top view: whole path, straight line, strobe
  if (t > B.c10.a + 1.4) {
    const pT = seg(t, B.c10.a + 1.6, B.c10.a + 4.0);
    const n = Math.round(sGoal / 0.01), path = [], ground = [];
    for (let i = 0; i <= n; i++) { const q = S.at(i * 0.01); path.push(V3(q)); ground.push(V3([q[0], 0.02, q[2]])); }
    const v0 = V3(S.vel(0)).setY(0).normalize();
    const kEnd = (GOAL_Z - P0.z) / v0.z;
    ink.line(V3([P0.x, 0.02, P0.z]), V3([P0.x + v0.x * kEnd, 0.02, GOAL_Z]), { p: pT, color: INK.graphite, width: 3.5, dash: [16, 12], alpha: fadeOut });
    ink.path(ground, { p: pT, color: INK.red, width: 6, alpha: fadeOut });
    for (let i = 0; i <= n; i += 10) if (i / n <= pT) ink.dot(ground[i], { r: 6, color: INK.red, alpha: fadeOut });
    const endStraight = V3([P0.x + v0.x * kEnd, 0.02, GOAL_Z]), endReal = ground[n];
    const p2 = seg(t, B.c10.a + 3.8, B.c10.a + 5.0);
    ink.line(endStraight.clone().add(V3([0, 0, 0.9])), endReal.clone().add(V3([0, 0, 0.9])), { p: p2, color: INK.blue, width: 4, alpha: fadeOut });
    ink.label(endStraight.clone().lerp(endReal, 0.5).add(V3([0, 0, 2.4])), `≈ ${endStraight.distanceTo(endReal).toFixed(1)} m`, { p: p2, color: INK.blue, size: 54, align: 'center', alpha: fadeOut });
    ink.label(ground[Math.round(n * 0.25)].clone().add(V3([3.2, 0, 0])), 'straight line', { p: seg(t, B.c10.a + 2.4, B.c10.a + 3.4), color: INK.graphite, size: 48, align: 'center', alpha: fadeOut });
    ink.label(ground[Math.round(n * 0.7)].clone().add(V3([-3.6, 0, 0])), 'real path', { p: seg(t, B.c10.a + 3.0, B.c10.a + 4.0), color: INK.red, size: 52, align: 'center', alpha: fadeOut });
  }
}

function drawTitle(t, ink, ctx) {
  const a = meta.TGoal2 + 1.8;
  ink.label([ctx.W * 0.5, ctx.H * 0.2], 'The Magnus effect', { p: seg(t, a, a + 1.4), size: 120, color: INK.blue, align: 'center', underline: true, tilt: -0.02 });
  ink.label([ctx.W * 0.5, ctx.H * 0.32], 'spin + speed = a sideways push', { p: seg(t, a + 1.2, a + 2.6), size: 62, color: INK.red, align: 'center' });
}
