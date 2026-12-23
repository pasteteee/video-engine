// Video 2: why a spinning top doesn't fall (gyroscopic precession).
import * as THREE from 'three';
import { keyframes, seg, ease, win, beats, loadDurations, clamp01 } from '../lib/time.js';
import { INK } from '../lib/ink.js';
import { skyDome, canvasTex, rng, sun } from '../lib/props.js';

export const meta = { title: 'Why a spinning top does not fall', duration: 70, music: 'wonder', vo: 'top' };
const V3 = a => new THREE.Vector3(...a);
const H_CM = 0.03, TH0 = 18 * Math.PI / 180, TH_REST = 43 * Math.PI / 180;
const OMEGA0 = 2 * Math.PI * 0.32;      // precession rad/s at full spin
const SPINV = 2 * Math.PI * 2.1;        // visual spin rad/s (kept below strobing)
let B, top, tbl, tab, pivotG, TF, TN0, TN1, TD, TFALL, phi0;

export async function build(ctx) {
  const { scene, camera, cue, stage } = ctx;
  camera.near = 0.01; camera.far = 30;
  const dur = await loadDurations('/vo/top/durations.json');
  B = beats(dur, [['t01', 0.8], ['t02', '+0.6'], ['t03', '+1.6'], ['t04', '+0.4'], ['t05', '+0.5'], ['t06', '+0.6'], ['t07', '+0.5'],
    ['t08', '+0.4'], ['t09', '+0.5'], ['t10', '+0.8']]);
  meta.beats = B;
  TF = B.t02.a + 0.35;                 // freeze lands
  TN0 = B.t08.a + 1.2; TN1 = B.t08.b + 0.2;   // precession runs again (slowly) inside the notebook
  TD = B.t10.a + 0.4;                  // real again, decay begins
  TFALL = B.t10.b - 1.2;               // hits the table
  meta.duration = Math.ceil(TFALL + 6.5);
  // integrate phi, psi, theta on a 1 ms grid of real time
  const dt = 0.001, n = Math.ceil((meta.duration + 1) / dt);
  tab = { phi: new Float32Array(n), psi: new Float32Array(n), th: new Float32Array(n), dt };
  let phi = 0, psi = 0;
  const rate = t => keyframes(t, [[0, 1], [TF - 0.6, 1], [TF, 0], [TN0, 0], [TN0 + 0.6, 0.45], [TN1 - 0.4, 0.45], [TN1, 0], [TD, 0], [TD + 0.5, 1]], 'sine');
  for (let i = 0; i < n; i++) {
    const t = i * dt;
    const d = clamp01((t - TD) / (TFALL - TD));               // 0..1 spin drained
    const spinF = 1 - 0.78 * Math.pow(d, 1.3);
    let th = TH0 + (TH_REST - TH0) * Math.pow(d, 3.2);
    const nut = (0.012 + 0.09 * Math.pow(d, 2.5)) * Math.sin(phi * 3.0);
    th += nut * (t < TFALL ? 1 : 0);
    if (t >= TFALL) {   // lying on its rim, rolling around the tip and slowing
      const u = t - TFALL;
      th = TH_REST + 0.07 * Math.exp(-u * 5) * Math.cos(u * 22);
    }
    const r = rate(t);
    let Om = OMEGA0 / spinF, sp = SPINV * spinF;
    if (t >= TFALL) { const u = t - TFALL; Om = OMEGA0 / 0.22 * Math.exp(-u * 0.55); sp = -Om * 0.032 / 0.024 * 0.0 + SPINV * 0.22 * Math.exp(-u * 1.2); }
    phi += Om * r * dt; psi += sp * r * dt;
    tab.phi[i] = phi; tab.psi[i] = psi; tab.th[i] = Math.min(th, TH_REST + 0.08);
  }
  phi0 = tab.phi[Math.round(TF / dt)];

  // ---- world ----
  skyDome(scene, { top: '#5a4c3e', horizon: '#9a8268', bottom: '#5a4836', radius: 12 });
  scene.fog = new THREE.Fog(0x4a3c2e, 0.9, 5);
  const keyL = new THREE.SpotLight(0xfff0dc, 18, 6, 0.55, 0.6, 1.2);
  keyL.position.set(-0.9, 1.4, 0.7); keyL.target.position.set(0, 0.02, 0); scene.add(keyL.target);
  keyL.castShadow = true; keyL.shadow.mapSize.set(2048, 2048); keyL.shadow.radius = 5; keyL.shadow.blurSamples = 12;
  keyL.shadow.camera.near = 0.5; keyL.shadow.camera.far = 4; keyL.shadow.bias = -0.0002; keyL.shadow.normalBias = 0.002;
  scene.add(keyL);
  const rim = new THREE.DirectionalLight(0xbcd4ff, 1.4); rim.position.set(1, 0.8, -1.2); scene.add(rim);
  scene.add(new THREE.HemisphereLight(0xffeedd, 0x2a1e14, 0.35));
  ctx.stage.renderer.shadowMap.type = THREE.VSMShadowMap;
  scene.environmentIntensity = 0.45;
  // table: oiled oak
  const r = rng(11);
  const wood = canvasTex(1024, 1024, (g, w, h) => {
    g.fillStyle = '#7a4f2c'; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 260; i++) {
      const y0 = r() * h, a = 2 + r() * 10, f = 0.002 + r() * 0.006, ph = r() * 6;
      g.strokeStyle = `rgba(${r() < 0.5 ? '60,34,16' : '150,104,62'},${0.08 + r() * 0.22})`; g.lineWidth = 1 + r() * 3;
      g.beginPath(); for (let x = 0; x <= w; x += 8) g.lineTo(x, y0 + Math.sin(x * f + ph) * a + Math.sin(x * f * 3.1) * a * 0.3); g.stroke();
    }
    for (let i = 0; i < 6000; i++) { g.fillStyle = `rgba(40,22,10,${r() * 0.12})`; g.fillRect(r() * w, r() * h, 1 + r() * 6, 1); }
  }, { repeat: 1 });
  wood.repeat.set(9, 9);
  tbl = new THREE.Mesh(new THREE.PlaneGeometry(14, 14), new THREE.MeshPhysicalMaterial({ map: wood, roughness: 0.42, clearcoat: 0.35, clearcoatRoughness: 0.35 }));
  tbl.rotation.x = -Math.PI / 2; tbl.receiveShadow = true; scene.add(tbl);
  // the top: turned maple with painted bands and a segmented crown so the spin reads
  const prof = [[0, 0], [0.0035, 0.0015], [0.006, 0.004], [0.013, 0.009], [0.022, 0.016], [0.029, 0.024], [0.032, 0.03], [0.0315, 0.034],
    [0.028, 0.038], [0.02, 0.0405], [0.008, 0.0415], [0.0052, 0.0425], [0.0048, 0.06], [0.0052, 0.068], [0.0045, 0.0715], [0, 0.0725]].map(([x, y]) => new THREE.Vector2(x, y));
  const geo = new THREE.LatheGeometry(prof, 96);
  const paint = canvasTex(1024, 512, (g, w, h) => {
    // v (y in canvas, flipped) follows the profile from tip (v=0) to stem end (v=1)
    const band = (v0, v1, c) => { g.fillStyle = c; g.fillRect(0, h * (1 - v1), w, h * (v1 - v0)); };
    band(0, 1, '#e8c99a');
    band(0, 0.1, '#9aa0a6');                  // steel tip
    band(0.26, 0.31, '#b3262a'); band(0.36, 0.4, '#1f5f6b'); band(0.44, 0.47, '#e9b23a');
    band(0.5, 0.56, '#b3262a');
    for (let k = 0; k < 8; k++) { g.fillStyle = k % 2 ? '#1f5f6b' : '#f3e3c2'; g.fillRect(k * w / 8, h * (1 - 0.66), w / 8, h * (0.66 - 0.58)); }
    band(0.72, 1, '#6b3d22');
    for (let i = 0; i < 1500; i++) { g.fillStyle = `rgba(90,50,20,${Math.random() * 0.05})`; g.fillRect(Math.random() * w, Math.random() * h, 30, 1); }
  });
  paint.wrapS = THREE.RepeatWrapping;
  top = new THREE.Mesh(geo, new THREE.MeshPhysicalMaterial({ map: paint, roughness: 0.3, clearcoat: 0.8, clearcoatRoughness: 0.12 }));
  top.castShadow = true;
  const pivot = new THREE.Group(); pivot.add(top); scene.add(pivot); pivotG = pivot;

  cue(0, 'amb_room', { len: meta.duration });
  cue(0, 'spin', { len: TF + 0.2 });
  cue(TF, 'freeze'); cue(TF + 0.4, 'paper');
  for (const k of ['t03', 't04', 't05', 't06', 't07', 't08']) cue(B[k].a + 0.25, 'pencil', { len: 1.6 });
  cue(B.t09.a + 0.2, 'chalk', { len: 2 });
  cue(TD - 0.4, 'paper'); cue(TD, 'spin', { len: TFALL - TD + 0.1 }); cue(TD, 'resume');
  cue(TFALL, 'thud'); cue(TFALL + 0.18, 'tick'); cue(TFALL + 0.4, 'tick', { gain: 0.6 });
  cue(TFALL + 2.0, 'paper'); cue(TFALL + 2.6, 'pencil', { len: 1.6 });
}

function pose(t) {
  const i = Math.max(0, Math.min(tab.phi.length - 1, Math.round(t / tab.dt)));
  return { phi: tab.phi[i], psi: tab.psi[i], th: tab.th[i] };
}
function axisOf(p) { return V3([Math.sin(p.th) * Math.sin(p.phi), Math.cos(p.th), Math.sin(p.th) * Math.cos(p.phi)]); }

export async function renderAt(t, ctx) {
  const { camera: cam, ink } = ctx;
  const p = pose(t);
  const piv = pivotG;
  piv.quaternion.setFromEuler(new THREE.Euler(0, p.phi, 0, 'XYZ'));
  piv.quaternion.multiply(new THREE.Quaternion().setFromAxisAngle(V3([1, 0, 0]), p.th));
  top.rotation.set(0, p.psi, 0);
  // when lying down, the tip slides a little away from the origin
  piv.position.set(0, 0, 0);

  // ---- camera: orbit around the top, angles relative to the frozen precession angle ----
  const az0 = phi0 + Math.PI / 2 + 0.55;            // looks at the tilt plane from a 3/4 angle
  const az = keyframes(t, [[0, az0 - 0.9], [TF, az0 - 0.05, 'out'], [B.t05.b, az0 + 0.1], [B.t08.a, az0 + 0.15], [B.t08.a + 2.5, az0 + 0.35], [B.t09.b, az0 + 0.5],
    [TD + 0.5, az0 + 0.6], [TFALL, az0 + 1.1, 'linear'], [meta.duration, az0 + 1.4]]);
  const el = keyframes(t, [[0, 0.16], [TF, 0.3], [B.t06.a, 0.32], [B.t08.a + 0.5, 0.32], [B.t08.a + 3, 0.85], [B.t09.b, 0.82], [TD + 1.2, 0.32], [meta.duration, 0.5]]);
  const dist = keyframes(t, [[0, 0.36], [TF, 0.3, 'out'], [B.t03.a + 0.5, 0.34], [B.t05.b, 0.36], [B.t06.a + 1, 0.42], [B.t08.a + 3, 0.48], [B.t09.b, 0.48], [TD + 1.2, 0.34], [meta.duration, 0.38]]);
  const look = V3([0, keyframes(t, [[0, 0.03], [TF, 0.03], [B.t03.a + 0.5, 0.012], [B.t06.a, 0.015], [B.t06.a + 1.5, 0.05], [B.t09.b, 0.05], [TD + 1, 0.03]]), 0]);
  cam.position.set(Math.sin(az) * Math.cos(el) * dist, Math.sin(el) * dist + 0.01, Math.cos(az) * Math.cos(el) * dist);
  cam.fov = 32; cam.up.set(0, 1, 0); cam.lookAt(look); cam.updateMatrixWorld();

  // ---- looks ----
  const lk = {};
  lk.freeze = win(t, TF - 0.3, TD, 0.3, 0.5) * (1 - 0.7 * ease.inOut(seg(t, TF + 0.3, TF + 1.4)));
  lk.pulse = t > TF - 0.05 && t < TF + 1.2 ? seg(t, TF - 0.05, TF + 1.2) : 0;
  const cm = axisOf(p).multiplyScalar(H_CM);
  const sp = ctx.stage.project(cm);
  lk.wipeAt = [sp[0] / ctx.W, sp[1] / ctx.H];
  const endT = TFALL + 2.0;
  lk.nb = Math.max(ease.inOut(seg(t, TF + 0.35, TF + 1.8)) * (1 - ease.inOut(seg(t, TD - 0.4, TD + 0.9))), ease.inOut(seg(t, endT, endT + 1.4)));
  if (t > TD - 0.5) lk.wipeAt = [0.5, 0.55];
  lk.farFade = 0.9; lk.wash = 0.75; lk.hue = 0.25;
  drawInk(t, ink, ctx, p);
  return lk;
}

function drawInk(t, ink, ctx, p) {
  if (t > TFALL + 2.4) {
    const a = TFALL + 2.6;
    ink.label([ctx.W * 0.5, ctx.H * 0.16], 'Gyroscopic precession', { p: seg(t, a, a + 1.4), size: 112, color: INK.blue, align: 'center', underline: true });
    ink.label([ctx.W * 0.5, ctx.H * 0.27], 'torque turns the spin, it doesn’t topple it', { p: seg(t, a + 1.2, a + 2.8), size: 58, color: INK.red, align: 'center' });
    return;
  }
  if (t < B.t03.a || t > TD + 0.3) return;
  const fo = 1 - seg(t, TD - 0.5, TD);
  const a = axisOf(p), cm = a.clone().multiplyScalar(H_CM), O = V3([0, 0, 0]);
  const ah = V3([a.x, 0, a.z]).normalize();
  const tau = V3([a.z, 0, -a.x]).normalize();            // gravity torque direction about the tip
  // gravity and the floor
  const p3 = seg(t, B.t03.a + 0.2, B.t03.a + 1.4), p3b = seg(t, B.t03.a + 2.3, B.t03.a + 3.4);
  ink.dot(cm, { r: 7, color: INK.red, p: p3 * 3, alpha: fo });
  ink.arrow(cm, cm.clone().add(V3([0, -0.048, 0])), { p: p3, color: INK.red, width: 6, label: 'mg', labelOff: [40 * ink.u, 0], alpha: fo });
  ink.arrow(V3([0, -0.06, 0]), V3([0, -0.004, 0]), { p: p3b, color: INK.green, width: 6, label: 'N', labelOff: [-44 * ink.u, 0], labelAt: 'mid', alpha: fo });
  // lever arm + twist
  const p4 = seg(t, B.t04.a + 0.3, B.t04.a + 1.4), p4b = seg(t, B.t04.a + 2.6, B.t04.a + 4.2);
  ink.line(O, cm, { p: p4, color: INK.graphite, width: 3, dash: [10, 8], alpha: fo });
  ink.label(cm.clone().multiplyScalar(0.5).addScaledVector(tau, 0.008), 'r', { p: p4, color: INK.graphite, size: 50, offset: [14, 0], alpha: fo });
  const th = p.th, arcPts = [];
  for (let i = 0; i <= 30; i++) { const ang = th + 0.15 + i / 30 * 0.9; arcPts.push(V3([0, Math.cos(ang) * 0.055, 0]).addScaledVector(ah, Math.sin(ang) * 0.055)); }
  ink.path(arcPts, { p: p4b, color: INK.purple, width: 5, alpha: fo * (1 - seg(t, B.t06.a, B.t06.a + 0.6)) });
  if (p4b > 0.95) ink.arrow(arcPts[27], arcPts[30], { color: INK.purple, width: 5, head: 18, alpha: fo * (1 - seg(t, B.t06.a, B.t06.a + 0.6)) });
  ink.label(arcPts[30], 'tips over?', { p: seg(t, B.t04.a + 3.6, B.t04.a + 4.6), color: INK.purple, size: 48, offset: [20, 10], alpha: fo * (1 - seg(t, B.t06.a, B.t06.a + 0.6)) });
  // torque vector
  const p5 = seg(t, B.t05.a + 0.3, B.t05.a + 1.6);
  const tauLen = 0.075;
  ink.arrow(O, tau.clone().multiplyScalar(tauLen), { p: p5, color: INK.purple, width: 6, label: 'τ = r × mg', labelOff: [0, 40 * ink.u], alpha: fo });
  // angular momentum
  const p6 = seg(t, B.t06.a + 2.0, B.t06.a + 3.4);
  const Lend = a.clone().multiplyScalar(0.125);
  ink.arrow(O, Lend, { p: p6, color: INK.blue, width: 8, head: 30, label: 'L', labelOff: [-30 * ink.u, -10 * ink.u], alpha: fo });
  ink.label(Lend, 'faster spin, longer arrow', { p: seg(t, B.t06.a + 5.0, B.t06.a + 6.6), color: INK.blue, size: 46, offset: [30, -40], alpha: fo * (1 - seg(t, B.t08.a, B.t08.a + 0.5)) });
  // dL = tau dt
  const p7 = seg(t, B.t07.a + 2.6, B.t07.a + 3.8);
  const dL = tau.clone().multiplyScalar(0.035);
  ink.arrow(Lend, Lend.clone().add(dL), { p: p7, color: INK.purple, width: 6, label: 'dL = τ dt', labelOff: [10 * ink.u, -40 * ink.u], alpha: fo });
  ink.arrow(O, Lend.clone().add(dL), { p: seg(t, B.t07.a + 3.8, B.t07.a + 4.8), color: INK.blue, width: 3, dash: [10, 8], alpha: fo * 0.8 });
  // the circle traced by the tip of L
  const p8 = seg(t, B.t08.a + 2.4, B.t08.b);
  const ly = Lend.y, lr = Math.hypot(Lend.x, Lend.z), circ = [];
  const phNow = Math.atan2(Lend.x, Lend.z);
  for (let i = 0; i <= 72; i++) { const ang = phNow + i / 72 * Math.PI * 2; circ.push(V3([Math.sin(ang) * lr, ly, Math.cos(ang) * lr])); }
  ink.path(circ, { p: p8, color: INK.blue, width: 3, dash: [12, 9], alpha: fo });
  ink.line(O, V3([0, ly * 1.15, 0]), { p: p8, color: INK.graphite, width: 2.5, dash: [6, 8], alpha: fo });
  if (t > B.t08.a + 1.2) for (let k = 1; k <= 4; k++) {   // ghost arrows left behind
    const pp = pose(t - k * 0.55); const ag = axisOf(pp).multiplyScalar(0.125);
    if (t - k * 0.55 > TN0) ink.line(O, ag, { color: INK.blue, width: 3, alpha: fo * 0.45 / k, single: true });
  }
  if (t > B.t09.a) {
    ink.note([110 * ink.u, 130 * ink.u], [
      { text: 'Precession', underline: true, size: 72 },
      'Ω = m g r / (I ω)',
      { text: 'fast spin  →  slow turn', color: INK.red },
    ], { p: seg(t, B.t09.a + 0.1, B.t09.a + 3.0), alpha: fo, size: 60 });
    ink.arc(V3([0, ly, 0]), V3([0, 0, 1]), V3([1, 0, 0]), lr * 1.25, phNow + 0.3, phNow + 1.3, { p: seg(t, B.t09.a + 1.2, B.t09.a + 2.2), color: INK.red, width: 4, alpha: fo });
    ink.label(V3([Math.sin(phNow + 1.3) * lr * 1.3, ly, Math.cos(phNow + 1.3) * lr * 1.3]), 'Ω', { p: seg(t, B.t09.a + 2, B.t09.a + 2.6), color: INK.red, size: 60, offset: [16, 0], alpha: fo });
  }
}
