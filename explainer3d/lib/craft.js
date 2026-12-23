// Craft transition over a frozen Blender plate: the photo turns into a hand-made sketchbook page.
// A plate folder (from blend/prep_plate.py) holds beauty.png, lines.png (R silhouettes, G inner detail,
// B background mask), wash.png (watercolour version), reveal.png (0 = drawn first) and camera.json.
//
//   const pc = await PlateCraft.load(ctx, '/plates/fk240');
//   pc.draw({ paper, line, wash, settle, hatch, view: [x, y, w, h], boil });   // in mod.draw()
//   pc.project(new THREE.Vector3(x, y, z))  // Blender world coords -> output px [x, y, z]
//
// All progress values are 0..1. view is the visible part of the plate in normalised plate coords
// (x, y from the top-left), for slow pans and zooms; ink is projected through the same crop.
import * as THREE from 'three';
import { FullScreenQuad } from 'three/addons/postprocessing/Pass.js';

const FRAG = /* glsl */`
precision highp float;
uniform sampler2D tBeauty, tLines, tWash, tReveal;
uniform vec2 res; uniform vec4 view;
uniform float paperP, lineP, washP, settleP, hatchP, boil;
uniform vec3 paper, graphite;
varying vec2 vUv;
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vnoise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);
  return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y); }
float fbm(vec2 p){ float a = 0.5, s = 0.0; for (int i = 0; i < 5; i++){ s += a*vnoise(p); p *= 2.03; a *= 0.5; } return s; }
float luma(vec3 c){ return dot(c, vec3(0.299, 0.587, 0.114)); }
void main(){
  // plate uv through the view rect (view.y measured from the top)
  vec2 sc = vec2(vUv.x, 1.0 - vUv.y);
  vec2 pu = view.xy + sc * view.zw;
  vec2 uv = vec2(pu.x, 1.0 - pu.y);
  vec2 p = pu * res;                       // plate pixel position (paper grain is fixed to the plate)
  float rv = texture2D(tReveal, uv).r;
  float nz = fbm(p / 26.0);
  // --- paper: fibres, tooth, warm tone ---
  float fib = fbm(p / 2.5) * 0.5 + fbm(p / 11.0) * 0.3 + fbm(vec2(p.x / 1.5, p.y / 18.0)) * 0.2;
  vec3 page = paper * (0.93 + 0.09 * fib);
  float tooth = smoothstep(0.55, 0.8, fbm(p / 1.7));
  // --- the photo, slowly taking on the paper ---
  vec3 photo = texture2D(tBeauty, uv).rgb;
  vec3 photoP = mix(photo, photo * (0.86 + 0.16 * fib) + vec3(0.03, 0.02, 0.0), paperP);
  photoP = mix(photoP, mix(vec3(luma(photoP)), photoP, 0.8), paperP * 0.6);
  // --- watercolour: blooms open where reveal < washP, wet edge at the front ---
  vec2 wob = (vec2(fbm(p / 40.0 + 3.0), fbm(p / 40.0 + 9.0)) - 0.5) * 6.0 / res;
  vec3 wc = texture2D(tWash, uv + wob * (1.0 - settleP * 0.5)).rgb;
  float gran = fbm(p / 3.0 + 17.0);                          // pigment granulation
  wc *= 0.9 + 0.16 * gran;
  wc = mix(wc, wc * page / paper, 0.6);                      // paper shows through
  float bg = texture2D(tLines, uv).b;
  // settle: the paint gets transparent like real watercolour, the background thins to bare paper
  vec3 tinted = page * mix(vec3(1.0), clamp(wc / paper, 0.0, 1.2), 0.8);
  float lift = 0.14 + 0.12 * gran;
  tinted = mix(tinted, page, lift);
  vec3 thin = mix(page, tinted, 0.25 + 0.3 * smoothstep(0.35, 0.7, nz));
  wc = mix(wc, mix(tinted, thin, bg), settleP);
  float wf = washP * 1.25 - rv - 0.08 * (nz - 0.5);
  float wm = smoothstep(0.0, 0.05, wf) * step(0.001, washP);
  float rim = exp(-pow(wf / 0.025 - 0.6, 2.0)) * step(washP, 0.999) * step(0.001, washP);
  vec3 col = mix(photoP, wc, wm);
  col *= 1.0 - rim * 0.22;                                   // pigment collects at the drying edge
  // --- hatching in shadows (pencil), after the wash ---
  float L = luma(texture2D(tWash, uv).rgb);
  float h1 = abs(fract((p.x + p.y) / 11.0 + vnoise(p / 50.0) * 0.7) - 0.5);
  float h2 = abs(fract((p.x - p.y) / 11.0 + vnoise(p / 50.0 + 5.0) * 0.7) - 0.5);
  float dark = 1.0 - smoothstep(0.12, 0.42, L);
  float hatch = (1.0 - smoothstep(0.05, 0.14, h1)) * smoothstep(0.2, 0.55, dark)
              + (1.0 - smoothstep(0.05, 0.14, h2)) * smoothstep(0.55, 0.85, dark);
  hatch *= (1.0 - bg) * smoothstep(0.0, 0.08, hatchP * 1.2 - rv) * (0.5 + 0.5 * vnoise(p / 7.0)) * (1.0 - tooth * 0.6);
  col = mix(col, graphite, clamp(hatch, 0.0, 1.0) * 0.5);
  // --- pencil lines: drawn on along the reveal order, with a little hand jitter that boils ---
  vec2 jit = (vec2(vnoise(p / 30.0 + boil * 7.1), vnoise(p / 30.0 + 31.0 + boil * 3.7)) - 0.5) * 2.0 / res;
  vec3 ln = texture2D(tLines, uv + jit).rgb;
  float lf = lineP * 1.2 - rv;
  float lm = smoothstep(0.0, 0.04, lf) * step(0.001, lineP);
  float fresh = exp(-pow(lf / 0.03 - 0.5, 2.0)) * step(lineP, 0.999) * step(0.001, lineP);
  float pencil = max(ln.r, ln.g * 0.75) * lm;
  pencil *= 0.7 + 0.45 * vnoise(p / 5.0 + boil * 11.0);      // pressure
  pencil *= 1.0 - tooth * 0.35;                              // graphite skips over the paper tooth
  col = mix(col, graphite, clamp(pencil, 0.0, 1.0) * 0.9);
  col += fresh * max(ln.r, ln.g) * 0.12;                     // a little sheen on the freshest stroke
  // outside the plate (when the view zooms out past it): bare page
  vec2 ins = smoothstep(vec2(-0.0015), vec2(0.0015), pu) * smoothstep(vec2(-0.0015), vec2(0.0015), 1.0 - pu);
  col = mix(page, col, ins.x * ins.y);
  // vignette of the page
  vec2 d = sc - 0.5; col *= 1.0 - paperP * 0.12 * dot(d, d) * 2.5;
  gl_FragColor = vec4(col, 1.0);
}`;

export class PlateCraft {
  static async load(ctx, dir) {
    const pc = new PlateCraft(); pc.ctx = ctx; pc.dir = dir;
    const L = new THREE.TextureLoader();
    const tex = n => new Promise(r => L.load(`${dir}/${n}`, t => { t.colorSpace = THREE.NoColorSpace; t.minFilter = THREE.LinearFilter; t.generateMipmaps = false; r(t); }));
    const [b, l, w, rv] = await Promise.all(['beauty.png', 'lines.png', 'wash.png', 'reveal.png'].map(tex));
    pc.cam = await (await fetch(`${dir}/camera.json`)).json();
    const C = pc.cam, m = C.matrix_world;
    pc.W = C.W; pc.H = C.H;
    const cam = pc.camera = new THREE.PerspectiveCamera(C.fov_v_deg, C.W / C.H, C.clip[0], C.clip[1]);
    cam.matrixAutoUpdate = false;
    cam.matrixWorld.set(...m[0], ...m[1], ...m[2], ...m[3]);
    cam.matrixWorldInverse.copy(cam.matrixWorld).invert();
    cam.updateProjectionMatrix();
    pc.mat = new THREE.ShaderMaterial({
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
      fragmentShader: FRAG,
      uniforms: {
        tBeauty: { value: b }, tLines: { value: l }, tWash: { value: w }, tReveal: { value: rv },
        res: { value: new THREE.Vector2(C.W, C.H) }, view: { value: new THREE.Vector4(0, 0, 1, 1) },
        paperP: { value: 0 }, lineP: { value: 0 }, washP: { value: 0 }, settleP: { value: 0 }, hatchP: { value: 0 }, boil: { value: 0 },
        paper: { value: new THREE.Vector3(0.965, 0.945, 0.9) }, graphite: { value: new THREE.Vector3(0.16, 0.16, 0.19) },
      },
      depthTest: false, depthWrite: false,
    });
    pc.quad = new FullScreenQuad(pc.mat);
    pc.view = [0, 0, 1, 1];
    // ink goes through this plate's camera and crop
    ctx.stage.project = v => pc.project(v);
    return pc;
  }
  draw(o = {}) {
    const U = this.mat.uniforms, R = this.ctx.R;
    this.view = o.view || [0, 0, 1, 1];
    U.view.value.set(...this.view);
    U.paperP.value = o.paper ?? 0; U.lineP.value = o.line ?? 0; U.washP.value = o.wash ?? 0;
    U.settleP.value = o.settle ?? 0; U.hatchP.value = o.hatch ?? 0; U.boil.value = o.boil ?? 0;
    R.setRenderTarget(null); R.setClearColor(0x000000, 1); R.clear();
    this.quad.render(R);
  }
  // Blender world point -> output px through the plate camera and the current view rect
  project(v) {
    const p = v.clone().project(this.camera);
    const px = (p.x + 1) / 2, py = (1 - p.y) / 2;
    const [x, y, w, h] = this.view, { W, H } = this.ctx;
    return [(px - x) / w * W, (py - y) / h * H, p.z];
  }
}
