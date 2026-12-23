// Video 3: Newton's cannonball. Why an orbit is falling and missing.
import * as THREE from 'three';
import { keyframes, seg, ease, win, beats, loadDurations, clamp01 } from '../lib/time.js';
import { INK } from '../lib/ink.js';
import { rng } from '../lib/props.js';

export const meta = { title: 'Why the Moon does not fall', duration: 60, music: 'space', vo: 'orbit' };
const V3 = a => new THREE.Vector3(...a);
const RP = 10, R0 = 10.6, GM = R0;      // scaled planet; circular speed at the summit = 1
const SUN = V3([0.8, 0.45, 0.55]).normalize();
let B, shots = [], balls = [], trails = [], flashes = [], TF, TFIRE, moon, TR, TU0, TU1, TEND, tauO;

const NOISE = /* glsl */`
vec3 h3(vec3 p){ p = vec3(dot(p,vec3(127.1,311.7,74.7)), dot(p,vec3(269.5,183.3,246.1)), dot(p,vec3(113.5,271.9,124.6))); return fract(sin(p)*43758.5453)*2.0-1.0; }
float gn(vec3 p){ vec3 i = floor(p), f = fract(p); vec3 u = f*f*(3.0-2.0*f);
  return mix(mix(mix(dot(h3(i),f), dot(h3(i+vec3(1,0,0)),f-vec3(1,0,0)),u.x), mix(dot(h3(i+vec3(0,1,0)),f-vec3(0,1,0)), dot(h3(i+vec3(1,1,0)),f-vec3(1,1,0)),u.x),u.y),
             mix(mix(dot(h3(i+vec3(0,0,1)),f-vec3(0,0,1)), dot(h3(i+vec3(1,0,1)),f-vec3(1,0,1)),u.x), mix(dot(h3(i+vec3(0,1,1)),f-vec3(0,1,1)), dot(h3(i+vec3(1,1,1)),f-vec3(1,1,1)),u.x),u.y), u.z); }
float fb(vec3 p){ float s = 0.0, a = 0.5; for (int i = 0; i < 6; i++){ s += a*gn(p); p *= 2.02; a *= 0.5; } return s; }`;

function fly(v, tmax = 120) {
  // planar trajectory in the x-y plane, launched horizontally (+x) from the summit
  let x = 0, y = R0, vx = v, vy = 0; const dt = 0.004, P = []; let land = null;
  for (let t = 0; t < tmax; t += dt) {
    P.push([x, y]);
    const r = Math.hypot(x, y);
    if (r < RP + 0.03 && t > 0.2) { land = t; break; }
    const a = GM / (r * r * r); vx -= a * x * dt; vy -= a * y * dt; x += vx * dt; y += vy * dt;
  }
  return { v, P, dt, land, at(tau) { const i = Math.max(0, Math.min(P.length - 1, tau / dt)); const k = Math.floor(i), f = i - k, a = P[k], b = P[Math.min(P.length - 1, k + 1)]; return V3([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, 0]); } };
}

export async function build(ctx) {
  const { scene, camera, cue } = ctx;
  camera.near = 0.02; camera.far = 4000;
  const dur = await loadDurations('/vo/orbit/durations.json');
  B = beats(dur, [['o01', 0.6], ['o02', '+0.6'], ['o03', '+0.6'], ['o04', '+1.5'], ['o05', '+0.5'], ['o06', '+0.6'], ['o07', '+0.6'], ['o08', '+0.6'], ['o09', '+0.8']]);
  meta.beats = B;
  TFIRE = B.o03.a - 1.3;           // the orbital shot
  TF = B.o03.a + 0.5;              // freeze
  TU0 = B.o07.a + 1.8; TU1 = B.o07.b + 0.2;   // notebook: the ball moves on (slowly)
  TR = B.o08.a - 0.2;              // real again, the full orbit
  TEND = B.o09.b + 1.0;
  meta.duration = Math.ceil(TEND + 4.5);
  // story time for the orbital ball: rate keys (story s per real s)
  const keys = [[0, 2.2], [TF - 0.6, 2.2], [TF, 0], [TU0, 0], [TU0 + 0.6, 1.2], [TU1 - 0.5, 1.2], [TU1, 0], [TR, 0], [TR + 0.8, 14], [B.o09.a + 1, 14], [meta.duration, 14]];
  const dt = 0.002, n = Math.ceil((meta.duration + 1) / dt), tab = new Float32Array(n); let s = 0;
  for (let i = 0; i < n; i++) { const t = i * dt; if (t > TFIRE) s += keyframes(t, keys, 'sine') * dt; tab[i] = s; }
  tauO = t => tab[Math.max(0, Math.min(n - 1, Math.round(t / dt)))];
  const fires = [[0.9, 0.3], [2.6, 0.6], [4.6, 0.85], [B.o02.a + 0.7, 0.95]];
  shots = fires.map(([t0, v]) => ({ t0, rate: 2.4, f: fly(v) }));
  shots.push({ t0: TFIRE, orbital: true, f: fly(1.0, 80) });
  meta.sFreeze = tauO(TF + 0.1);

  // ---- space ----
  const r = rng(4), sp = [], sc = [];
  for (let i = 0; i < 6000; i++) {
    const u = r() * 2 - 1, a = r() * Math.PI * 2, q = Math.sqrt(1 - u * u);
    sp.push(q * Math.cos(a) * 2500, u * 2500, q * Math.sin(a) * 2500);
    const b = 0.3 + Math.pow(r(), 4) * 1.6; sc.push(b, b * (0.9 + r() * 0.1), b * (0.85 + r() * 0.2));
  }
  const sg = new THREE.BufferGeometry(); sg.setAttribute('position', new THREE.Float32BufferAttribute(sp, 3)); sg.setAttribute('color', new THREE.Float32BufferAttribute(sc, 3));
  const stars = new THREE.Points(sg, new THREE.PointsMaterial({ size: 2.2, sizeAttenuation: false, vertexColors: true, fog: false }));
  stars.userData.inkHide = true; scene.add(stars);
  scene.environmentIntensity = 0.05;
  const L = new THREE.DirectionalLight(0xfff4e6, 3.2); L.position.copy(SUN).multiplyScalar(100); scene.add(L);
  L.castShadow = true; L.shadow.mapSize.set(1024, 1024); const c = L.shadow.camera; c.left = c.bottom = -3; c.right = c.top = 3; c.near = 80; c.far = 120;
  L.target.position.set(0, RP, 0); scene.add(L.target);
  L.shadow.camera.position.copy(SUN).multiplyScalar(100).add(V3([0, RP, 0])); L.position.copy(L.shadow.camera.position);
  scene.add(new THREE.AmbientLight(0x223355, 0.12));

  // planet: continents from 3D noise
  const pm = new THREE.MeshStandardMaterial({ roughness: 0.85, metalness: 0 });
  pm.onBeforeCompile = sh => {
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vOP;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvOP = position;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vOP;' + NOISE)
      .replace('#include <color_fragment>', `#include <color_fragment>
        { vec3 p = normalize(vOP); float e = fb(p * 2.3 + 1.7) + 0.12 * fb(p * 9.0);
          float lat = abs(p.x);
          vec3 deep = vec3(0.02, 0.07, 0.2), shallow = vec3(0.05, 0.22, 0.38);
          vec3 green = vec3(0.12, 0.28, 0.08), dry = vec3(0.42, 0.34, 0.2), snow = vec3(0.92);
          vec3 col = mix(deep, shallow, smoothstep(-0.25, 0.02, e));
          if (e > 0.03) { col = mix(green, dry, smoothstep(0.08, 0.3, e + 0.25 * fb(p * 5.0))); }
          col = mix(col, snow, smoothstep(0.78, 0.9, lat + 0.06 * fb(p * 6.0)));
          diffuseColor.rgb = col; }`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\n{ vec3 p = normalize(vOP); float e = fb(p * 2.3 + 1.7); roughnessFactor = e > 0.03 ? 0.9 : 0.35; }');
  };
  const planet = new THREE.Mesh(new THREE.SphereGeometry(RP, 192, 128), pm); planet.receiveShadow = true; scene.add(planet);
  // clouds
  const cm = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false,
    uniforms: { sun: { value: SUN } },
    vertexShader: 'varying vec3 vP; varying vec3 vN; void main(){ vP = position; vN = normalize(mat3(modelMatrix) * normal); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
    fragmentShader: NOISE + `uniform vec3 sun; varying vec3 vP; varying vec3 vN;
      void main(){ vec3 p = normalize(vP); float c = smoothstep(0.05, 0.45, fb(p * 3.4 + 7.0) + 0.3 * fb(p * 11.0)) * smoothstep(0.985, 0.94, p.y);
        float l = clamp(dot(vN, sun) * 1.1 + 0.1, 0.0, 1.0); gl_FragColor = vec4(vec3(2.2 * l + 0.03), c * 0.85); }`,
  });
  const clouds = new THREE.Mesh(new THREE.SphereGeometry(RP * 1.012, 160, 100), cm); clouds.userData.inkHide = true; scene.add(clouds);
  // atmosphere rim
  const am = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.BackSide, blending: THREE.AdditiveBlending,
    uniforms: { sun: { value: SUN } },
    vertexShader: 'varying vec3 vN; varying vec3 vV; void main(){ vN = normalize(mat3(modelMatrix)*normal); vec4 w = modelMatrix*vec4(position,1.0); vV = normalize(cameraPosition - w.xyz); gl_Position = projectionMatrix*viewMatrix*w; }',
    fragmentShader: 'uniform vec3 sun; varying vec3 vN; varying vec3 vV; void main(){ float f = pow(1.0 - abs(dot(vN, vV)), 0.0) ; float rim = pow(clamp(1.0 - abs(dot(-vN, vV)), 0.0, 1.0), 3.0); float l = clamp(dot(-vN, sun) + 0.35, 0.0, 1.0); gl_FragColor = vec4(vec3(0.3, 0.6, 1.4) * rim * l * 1.6, rim * l); }',
  });
  const atm = new THREE.Mesh(new THREE.SphereGeometry(RP * 1.06, 128, 64), am); atm.userData.inkHide = true; scene.add(atm);
  // the mountain (exaggerated) + cannon
  const mg = new THREE.ConeGeometry(1.1, 0.75, 160, 40, true);
  const pos = mg.attributes.position, q = rng(9);
  const nz = (x, z) => Math.sin(x * 7.1 + 1.3) * Math.cos(z * 6.3) * 0.5 + Math.sin(x * 17 + z * 13) * 0.25 + Math.sin(x * 37 - z * 29) * 0.12;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i), h = (y + 0.375) / 0.75;
    const rr = Math.hypot(x, z), k = 1 + 0.18 * nz(x, z) * (1 - h * 0.6);
    pos.setXYZ(i, x * k, y + 0.04 * nz(z * 2, x * 2) * (1 - h), z * k);
    if (h > 0.985) pos.setY(i, 0.375 - 0.006);
  }
  mg.computeVertexNormals();
  const mm = new THREE.MeshStandardMaterial({ roughness: 0.95, vertexColors: true });
  const col = []; for (let i = 0; i < pos.count; i++) { const h = (pos.getY(i) + 0.375) / 0.75; const sn = h > 0.84; const s = sn ? 0.92 : (h < 0.25 ? 0.22 : 0.3) + 0.05 * Math.sin(i * 1.7); col.push(sn ? s : s * 1.0, sn ? s : s * (h < 0.25 ? 1.15 : 0.92), sn ? s * 1.03 : s * (h < 0.25 ? 0.7 : 0.8)); }
  mg.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  const mtn = new THREE.Mesh(mg, mm); mtn.position.set(0, RP + 0.375 - 0.15, 0); mtn.castShadow = mtn.receiveShadow = true; scene.add(mtn);
  const iron = new THREE.MeshStandardMaterial({ color: 0x2b2b2e, roughness: 0.35, metalness: 0.9 });
  const woodM = new THREE.MeshStandardMaterial({ color: 0x5a3a20, roughness: 0.8 });
  const cannon = new THREE.Group();
  const barrel = new THREE.Mesh(new THREE.CylinderGeometry(0.009, 0.013, 0.085, 24), iron); barrel.rotation.z = -Math.PI / 2 + 0.05; barrel.position.set(0.012, 0.022, 0); cannon.add(barrel);
  const carriage = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.014, 0.03), woodM); carriage.position.y = 0.01; cannon.add(carriage);
  for (const zz of [-0.018, 0.018]) { const w = new THREE.Mesh(new THREE.CylinderGeometry(0.011, 0.011, 0.005, 20), woodM); w.rotation.x = Math.PI / 2; w.position.set(-0.008, 0.011, zz); cannon.add(w); }
  cannon.traverse(o => { if (o.isMesh) o.castShadow = true; });
  cannon.position.set(-0.04, R0 - 0.03 - 0.02 + 0.0, 0); scene.add(cannon);
  // balls + trails
  const ballM = new THREE.MeshStandardMaterial({ color: 0x1a1a1c, roughness: 0.3, metalness: 0.8, emissive: 0x000000 });
  const trailM = new THREE.MeshBasicMaterial({ color: 0xffa040, transparent: true, opacity: 0.85, blending: THREE.AdditiveBlending, depthWrite: false });
  shots.forEach((s, i) => {
    const b = new THREE.Mesh(new THREE.SphereGeometry(0.011, 20, 14), ballM); b.castShadow = true; scene.add(b); balls.push(b);
    const tr = new THREE.Mesh(new THREE.BufferGeometry(), trailM); tr.userData.inkHide = true; scene.add(tr); trails.push(tr);
    const fl = new THREE.Mesh(new THREE.SphereGeometry(1, 16, 10), new THREE.MeshBasicMaterial({ color: 0xffd28a, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
    fl.userData.inkHide = true; scene.add(fl); flashes.push(fl);
    cue(s.t0, 'thud', { gain: 1.2 }); cue(s.t0, 'boom', { gain: 0.6 });
    if (s.f.land && !s.orbital) cue(s.t0 + s.f.land / 2.4, 'thud', { gain: 0.5 });
  });
  // moon, far away (not to scale)
  const mmat = new THREE.MeshStandardMaterial({ roughness: 0.95 });
  mmat.onBeforeCompile = sh => {
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vOP;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvOP = position;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vOP;' + NOISE)
      .replace('#include <color_fragment>', `#include <color_fragment>
      { vec3 p = normalize(vOP); float m = smoothstep(0.0, 0.25, fb(p * 1.6 + 3.0)); float d = fb(p * 12.0) * 0.2;
        diffuseColor.rgb = mix(vec3(0.33, 0.33, 0.34), vec3(0.62, 0.61, 0.6), m) + d; }`);
  };
  moon = new THREE.Mesh(new THREE.SphereGeometry(4.5, 96, 64), mmat); moon.position.set(-115, 22, -55); scene.add(moon);
  meta.moonDir = moon.position.clone().normalize();

  cue(0, 'amb_wind', { len: meta.duration, gain: 0.6 });
  cue(TF, 'freeze'); cue(TF + 0.4, 'paper');
  for (const k of ['o04', 'o05', 'o06', 'o07']) cue(B[k].a + 0.3, 'pencil', { len: 1.8 });
  cue(TR - 0.3, 'paper'); cue(TR + 0.4, 'whoosh', { len: 2.2 }); cue(TR + 0.4, 'resume');
  cue(TEND, 'paper'); cue(TEND + 0.6, 'pencil', { len: 2 });
}

let trailR = 0.0045;
function trailGeo(pts) {
  if (pts.length < 2) return new THREE.BufferGeometry();
  const curve = new THREE.CatmullRomCurve3(pts);
  return new THREE.TubeGeometry(curve, Math.min(400, pts.length * 2), trailR, 6, false);
}

export async function renderAt(t, ctx) {
  const { camera: cam, ink } = ctx;
  const orb = shots[shots.length - 1];
  const Pf = orb.f.at(meta.sFreeze);

  // ---- camera ----
  const camKeys = [
    [0, [-0.16, R0 + 0.035, 0.2], [0.4, R0 - 0.08, 0]],
    [2.4, [-0.25, R0 + 0.08, 0.42], [0.8, R0 - 0.2, 0]],
    [B.o01.b, [-0.8, R0 + 0.6, 2.6], [1.6, RP + 0.1, 0]],
    [B.o02.a + 1.5, [-2, R0 + 2, 9], [2.5, RP - 1, 0]],
    [TFIRE + 0.3, [-1.5, R0 + 1.5, 8], [2, RP - 0.5, 0]],
    [TF + 0.3, [Pf.x - 0.05, Pf.y + 0.06, 0.32], [Pf.x + 0.05, Pf.y - 0.01, 0]],
    [B.o05.a, [Pf.x + 0.02, Pf.y + 0.05, 0.42], [Pf.x + 0.12, Pf.y - 0.03, 0]],
    [B.o05.b - 0.5, [Pf.x + 0.1, Pf.y + 0.1, 0.9], [Pf.x + 0.3, Pf.y - 0.1, 0]],
    [B.o06.a + 2, [Pf.x + 0.1, Pf.y - 0.0, 2.3], [Pf.x + 0.5, Pf.y - 0.45, 0]],
    [B.o06.b, [Pf.x + 0.1, Pf.y - 0.0, 2.4], [Pf.x + 0.5, Pf.y - 0.45, 0]],
    [B.o07.a + 2.5, [0, 2, 33], [0, 0.5, 0]],
    [B.o07.b, [0, 2, 33], [0, 0.5, 0]],
    [TR + 1.2, [6, 9, 36], [0, 0, 0]],
    [B.o09.a + 0.5, [10, 12, 42], [0, 0, 0]],
    [B.o09.a + 4.5, [70, 45, 160], [-45, 8, -20]],
    [meta.duration, [74, 47, 168], [-48, 8, -22]],
  ];
  const at = keyframes(t, camKeys.map(([k, p, l]) => [k, [...p, ...l]]));
  cam.position.set(at[0], at[1], at[2]); cam.up.set(0, 1, 0); cam.fov = 38; cam.lookAt(at[3], at[4], at[5]); cam.updateMatrixWorld();
  moon.rotation.y = t * 0.02;
  trailR = Math.max(0.0045, cam.position.distanceTo(V3([0, R0, 0])) * 0.0011);
  // ---- shots ----
  shots.forEach((s, i) => {
    const b = balls[i], tr = trails[i], fl = flashes[i];
    const tau = s.orbital ? tauO(t) : Math.max(0, (t - s.t0) * s.rate);
    const live = t >= s.t0;
    b.visible = live; tr.visible = live; tr.geometry.dispose();
    if (!live) { fl.visible = false; return; }
    const end = s.f.land ?? 1e9, tt = Math.min(tau, end);
    b.position.copy(s.f.at(tt));
    // trail: last stretch of path, fades out after landing
    const pts = []; const span = s.orbital ? 6.0 : end; const step = s.orbital ? 0.12 : 0.04;
    for (let k = Math.max(0, tt - span); k <= tt; k += step) pts.push(s.f.at(k));
    pts.push(s.f.at(tt));
    tr.geometry = trailGeo(pts);
    const landed = tau >= end;
    tr.material.opacity = 0.8;
    tr.visible = !(landed && tau > end + 6);
    // muzzle flash
    const fa = (t - s.t0);
    fl.visible = fa < 0.5; fl.position.set(0.06, R0 - 0.025, 0); fl.scale.setScalar(0.03 * (1 + fa * 6)); fl.material.opacity = Math.max(0, 1 - fa * 2.2);
    if (landed && !s.orbital) { const la = tau - end; if (la < 2.5) { fl.visible = true; fl.position.copy(b.position); fl.scale.setScalar(0.03 + la * 0.06); fl.material.opacity = Math.max(0, 0.8 - la * 0.4); } }
  });
  const Pnow = balls[balls.length - 1].position.clone();

  // ---- looks ----
  const lk = { farFade: 1e6, wash: 0.75, hue: 0.4 };
  lk.freeze = win(t, TF - 0.25, TR, 0.3, 0.5) * (1 - 0.7 * ease.inOut(seg(t, TF + 0.3, TF + 1.4)));
  lk.pulse = t > TF - 0.05 && t < TF + 1.2 ? seg(t, TF - 0.05, TF + 1.2) : 0;
  const bs = ctx.stage.project(Pf);
  lk.wipeAt = [bs[0] / ctx.W, bs[1] / ctx.H];
  lk.nb = Math.max(ease.inOut(seg(t, TF + 0.35, TF + 1.8)) * (1 - ease.inOut(seg(t, TR - 0.3, TR + 1.0))), ease.inOut(seg(t, TEND, TEND + 1.4)));
  if (t > TR - 0.5) lk.wipeAt = [0.5, 0.5];
  drawInk(t, ink, ctx, Pf, Pnow);
  return lk;
}

function drawInk(t, ink, ctx, Pf, Pnow) {
  if (t > TEND + 0.4) {
    const m = moon.position, a = TEND + 0.6;
    const toE = m.clone().negate().normalize(), tang = V3([-toE.z, 0, toE.x]).normalize().multiplyScalar(-1);
    ink.arrow(m.clone().addScaledVector(tang, 5.5), m.clone().addScaledVector(tang, 30), { p: seg(t, a, a + 1), color: INK.red, width: 6, label: 'v ≈ 1 km/s', labelOff: [0, -40 * ink.u] });
    ink.arrow(m.clone().addScaledVector(toE, 5.5), m.clone().addScaledVector(toE, 26), { p: seg(t, a + 0.6, a + 1.6), color: INK.green, width: 6, label: 'falls 1.4 mm / s', labelOff: [0, 40 * ink.u] });
    ink.label([ctx.W * 0.5, ctx.H * 0.13], 'An orbit is falling, and missing', { p: seg(t, a + 1.2, a + 2.8), size: 100, color: INK.blue, align: 'center', underline: true });
    return;
  }
  if (t < B.o04.a || t > TR + 0.4) return;
  const fo = 1 - seg(t, TR - 0.4, TR + 0.2);
  const fc = fo * (1 - seg(t, B.o07.a, B.o07.a + 1.2));
  const c0 = V3([0, 0, 0]);
  const rhat = Pf.clone().normalize(), that = V3([rhat.y, -rhat.x, 0]);   // tangent along the motion (+x at the top)
  // o04: sideways velocity
  const p4 = seg(t, B.o04.a + 0.3, B.o04.a + 1.3);
  ink.arrow(Pf.clone().addScaledVector(that, 0.016), Pf.clone().addScaledVector(that, 0.12), { p: p4, color: INK.red, width: 6, label: 'v', labelOff: [0, -36 * ink.u], alpha: fc * (1 - seg(t, B.o06.a + 1, B.o06.a + 2)) });
  ink.label(Pf.clone().addScaledVector(that, 0.07).addScaledVector(rhat, 0.035), 'no push sideways', { p: seg(t, B.o04.a + 1.4, B.o04.a + 2.6), color: INK.red, size: 44, align: 'center', alpha: fo * (1 - seg(t, B.o05.a + 0.5, B.o05.a + 1.2)) });
  // o05: gravity + the one-second construction (exaggerated drop)
  const p5 = seg(t, B.o05.a + 0.3, B.o05.a + 1.3);
  ink.arrow(Pf.clone().addScaledVector(rhat, -0.016), Pf.clone().addScaledVector(rhat, -0.09), { p: p5, color: INK.green, width: 6, label: 'g', labelOff: [-36 * ink.u, 0], labelAt: 'mid', alpha: fc * (1 - seg(t, B.o06.a + 1, B.o06.a + 2)) });
  const L1 = 0.5, Q = Pf.clone().addScaledVector(that, L1), drop = Pf.length() - Math.sqrt(Pf.length() ** 2 - 0) ;
  const EX = 0.11; const Qr = Q.clone().addScaledVector(rhat, -EX);   // drop drawn exaggerated
  const p5b = seg(t, B.o05.a + 2.0, B.o05.a + 3.4), p5c = seg(t, B.o05.a + 3.6, B.o05.a + 4.6);
  ink.line(Pf, Q, { p: p5b, color: INK.graphite, width: 3, dash: [12, 9], alpha: fc });
  ink.label(Pf.clone().lerp(Q, 0.55).addScaledVector(rhat, 0.035), '8 km in 1 s', { p: p5b, color: INK.graphite, size: 46, align: 'center', alpha: fc });
  ink.arrow(Q, Qr, { p: p5c, color: INK.green, width: 4, head: 14, alpha: fc });
  ink.label(Q.clone().lerp(Qr, 0.5).addScaledVector(that, 0.025), '≈ 5 m down', { p: p5c, color: INK.green, size: 46, alpha: fc });
  const arcB = []; for (let k = 0; k <= 30; k++) { const f = k / 30; arcB.push(Pf.clone().addScaledVector(that, L1 * f).addScaledVector(rhat, -EX * f * f)); }
  ink.path(arcB, { p: seg(t, B.o05.a + 4.4, B.o05.a + 5.6), color: INK.red, width: 4, alpha: fc });
  ink.label([ctx.W - 330 * ink.u, ctx.H - 70 * ink.u], '(not to scale)', { p: seg(t, B.o05.a + 4, B.o05.a + 5), color: INK.graphite, size: 40, alpha: fc * (1 - seg(t, B.o07.a + 1, B.o07.a + 2)) });
  // o06: the ground curves away by the same amount
  const G = rhat.clone().multiplyScalar(RP + 0.01), Gq = G.clone().addScaledVector(that, L1), Gr = Gq.clone().addScaledVector(rhat, -EX);
  const p6 = seg(t, B.o06.a + 1.8, B.o06.a + 3.2), p6b = seg(t, B.o06.a + 3.6, B.o06.a + 4.8);
  ink.line(G, Gq, { p: p6, color: INK.blue, width: 3, dash: [12, 9], alpha: fc });
  ink.arrow(Gq, Gr, { p: p6b, color: INK.blue, width: 4, head: 14, alpha: fc });
  ink.label(Gq.clone().lerp(Gr, 0.5).addScaledVector(that, 0.03), 'ground drops ≈ 5 m', { p: p6b, color: INK.blue, size: 46, alpha: fc });
  ink.label(G.clone().addScaledVector(that, -0.06).addScaledVector(rhat, -0.06), 'over 8 km', { p: p6, color: INK.blue, size: 44, align: 'center', alpha: fc });
  // o07: Newton's polygon, step after step around the planet
  if (t > B.o07.a + 1.0) {
    const nSteps = 28, ang = (Math.PI * 2) / nSteps * 0.999, rr = Pf.length();
    const prog = seg(t, B.o07.a + 1.6, B.o07.b + 0.3) * nSteps;
    const a0 = Math.atan2(Pf.x, Pf.y);
    for (let k = 0; k < Math.min(nSteps, Math.ceil(prog)); k++) {
      const pk = clamp01(prog - k);
      const A = V3([Math.sin(a0 + k * ang) * rr, Math.cos(a0 + k * ang) * rr, 0]);
      const tk = V3([Math.cos(a0 + k * ang), -Math.sin(a0 + k * ang), 0]);
      const Qk = A.clone().addScaledVector(tk, rr * Math.tan(ang)), Rk = Qk.clone().setLength(rr);
      ink.line(A, Qk, { p: pk * 1.6, color: INK.graphite, width: 2.5, alpha: fo, single: true });
      ink.line(Qk, Rk, { p: pk * 1.6 - 0.6, color: INK.green, width: 3, alpha: fo, single: true });
    }
    ink.label(V3([0, R0 + 2.3, 0]), 'fall, miss, fall, miss…', { p: seg(t, B.o07.a + 3.5, B.o07.a + 5), color: INK.blue, size: 60, align: 'center', alpha: fo });
  }
}
