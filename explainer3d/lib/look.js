// Stage: one Three.js scene, two looks.
//   "real": PBR materials, environment light, soft shadows, ACES.
//   "notebook": post shader over the same frame -> pencil edges, graph paper, hatching.
// look = { nb: 0..1 wipe progress, wipeAt: [u,v] screen origin of the wipe,
//          freeze: 0..1 "time stopped" tint, pulse: 0..1 freeze shock ring, grain }
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { FullScreenQuad } from 'three/addons/postprocessing/Pass.js';

const POST_FRAG = /* glsl */`
precision highp float;
uniform sampler2D tColor; uniform sampler2D tDepth; uniform sampler2D tNormal;
uniform vec2 res; uniform float cNear, cFar;
uniform float nb, freeze, pulse, boil, hasNormal, gridPx, lineW, washAmt;
uniform vec2 wipeAt; uniform float farFade, hueAmt; uniform vec3 paper, inkCol, gridCol;
varying vec2 vUv;

float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vnoise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);
  return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y); }
float fbm(vec2 p){ float a = 0.5, s = 0.0; for (int i = 0; i < 5; i++){ s += a*vnoise(p); p *= 2.03; a *= 0.5; } return s; }
float linD(vec2 uv){ float z = texture2D(tDepth, uv).x * 2.0 - 1.0;
  return (2.0*cNear*cFar) / (cFar + cNear - z*(cFar - cNear)); }
vec3 nrm(vec2 uv){ return texture2D(tNormal, uv).xyz * 2.0 - 1.0; }
uniform float expo;
vec3 RRTAndODTFit(vec3 v){ vec3 a = v*(v+0.0245786)-0.000090537; vec3 b = v*(0.983729*v+0.4329510)+0.238081; return a/b; }
vec3 tm(vec3 c){
  const mat3 IN = mat3(vec3(0.59719,0.07600,0.02840), vec3(0.35458,0.90834,0.13383), vec3(0.04823,0.01566,0.83777));
  const mat3 OUT = mat3(vec3(1.60475,-0.10208,-0.00327), vec3(-0.53108,1.10813,-0.07276), vec3(-0.07367,-0.00605,1.07602));
  c *= expo / 0.6; c = OUT * RRTAndODTFit(IN * c); c = clamp(c, 0.0, 1.0);
  return mix(c*12.92, 1.055*pow(c, vec3(1.0/2.4)) - 0.055, step(0.0031308, c)); }
vec3 tex(vec2 uv){ return tm(texture2D(tColor, uv).rgb); }
float luma(vec3 c){ return dot(c, vec3(0.299, 0.587, 0.114)); }

void main(){
  vec2 px = 1.0 / res;
  vec2 uv = vUv;
  // --- realistic layer (with freeze grade + shock ring) ---
  vec2 d = uv - wipeAt; d.x *= res.x/res.y;
  float r = length(d);
  float ring = pulse * exp(-pow((r - pulse*1.4) * 9.0, 2.0));
  vec2 uvR = uv - normalize(d + 1e-5) * ring * 0.012;
  vec3 real = tex(uvR);
  float L = luma(real);
  vec3 cold = mix(vec3(L), real, 0.35) * vec3(0.92, 0.98, 1.08);
  real = mix(real, cold, freeze * 0.75);
  real += ring * 0.25;
  real *= 1.0 - 0.25 * freeze * smoothstep(0.4, 1.2, r);

  if (nb <= 0.0) { gl_FragColor = vec4(real, 1.0); return; }

  // --- notebook layer ---
  vec2 jit = (vec2(vnoise(uv*res/38.0 + boil*7.1), vnoise(uv*res/38.0 + 31.0 + boil*3.7)) - 0.5) * 2.2 * px;
  vec2 u2 = uv + jit;
  float w = lineW;
  float dc = linD(u2);
  float edge = 0.0;
  // depth silhouette: relative depth jump
  float dl = linD(u2 - vec2(w,0)*px), dr = linD(u2 + vec2(w,0)*px);
  float du = linD(u2 - vec2(0,w)*px), dd = linD(u2 + vec2(0,w)*px);
  float gx = abs(dr - dl), gy = abs(dd - du);
  float lap = abs(dl + dr + du + dd - 4.0*dc);
  edge = max(edge, smoothstep(0.018, 0.05, (gx + gy) / dc * 0.5));
  edge = max(edge, smoothstep(0.012, 0.035, lap / dc));
  if (hasNormal > 0.5){
    vec3 nl = nrm(u2 - vec2(w,0)*px), nr = nrm(u2 + vec2(w,0)*px), nu = nrm(u2 - vec2(0,w)*px), nd = nrm(u2 + vec2(0,w)*px);
    float ng = length(nr - nl) + length(nd - nu);
    edge = max(edge, smoothstep(0.35, 0.8, ng));
  }
  edge *= 0.75 + 0.5 * vnoise(uv*res/6.0 + boil*13.0);   // pencil pressure
  edge = clamp(edge, 0.0, 1.0);

  float bg = max(step(cFar * 0.98, dc), smoothstep(farFade * 0.6, farFade, dc));
  edge *= 1.0 - bg;
  vec3 col = tex(uv);
  float lum = luma(col);
  vec2 p = uv * res;
  // graph paper
  float gxL = abs(fract(p.x / gridPx + 0.5) - 0.5) * gridPx;
  float gyL = abs(fract(p.y / gridPx + 0.5) - 0.5) * gridPx;
  float grid = max(1.0 - smoothstep(0.4, 1.4, gxL), 1.0 - smoothstep(0.4, 1.4, gyL));
  float fiber = fbm(p / 3.0) * 0.06 + fbm(p / 90.0) * 0.05;
  vec3 page = paper - fiber;
  page = mix(page, gridCol, grid * mix(0.55, 0.18, 1.0 - bg));
  // colored-pencil wash keeps a hint of the object's hue
  vec3 hue = col / max(1e-3, max(col.r, max(col.g, col.b)));
  vec3 wash = mix(vec3(1.0), hue, hueAmt);
  float washN = smoothstep(0.25, 0.75, fbm(p / 14.0 + boil)) * 0.35 + 0.65;
  page = mix(page, page * wash, (1.0 - bg) * washAmt * washN);
  // hatching from luminance
  float h1 = abs(fract((p.x + p.y) / 7.0 + vnoise(p/40.0)*0.6) - 0.5);
  float h2 = abs(fract((p.x - p.y) / 7.0 + vnoise(p/40.0+9.0)*0.6) - 0.5);
  float dark = 1.0 - smoothstep(0.08, 0.55, lum);
  float hatch = (1.0 - smoothstep(0.06, 0.16, h1)) * smoothstep(0.25, 0.6, dark)
              + (1.0 - smoothstep(0.06, 0.16, h2)) * smoothstep(0.6, 0.9, dark);
  hatch *= (1.0 - bg) * (0.55 + 0.45 * vnoise(p / 9.0));
  vec3 note = page;
  note = mix(note, inkCol * 1.15, clamp(hatch, 0.0, 1.0) * 0.55);
  note = mix(note, inkCol, edge);

  // --- ink wipe from wipeAt ---
  float n = fbm(uv * 5.0 + 3.0) * 0.35 + fbm(uv * 22.0) * 0.08;
  float front = nb * 2.2 - 0.2;
  float m = smoothstep(front, front - 0.06, r + n - 0.2);
  float rim = smoothstep(0.05, 0.0, abs(r + n - 0.2 - front + 0.03)) * (1.0 - step(0.999, nb));
  vec3 outc = mix(real, note, m);
  outc = mix(outc, inkCol, rim * 0.6);
  gl_FragColor = vec4(outc, 1.0);
}`;

export class Stage {
  constructor(canvas, W, H) {
    this.W = W; this.H = H;
    const R = this.renderer = new THREE.WebGLRenderer({ canvas, antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
    R.setPixelRatio(1); R.setSize(W, H, false);
    R.toneMapping = THREE.NoToneMapping;
    R.outputColorSpace = THREE.SRGBColorSpace;
    R.shadowMap.enabled = true; R.shadowMap.type = THREE.VSMShadowMap;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(40, W / H, 0.1, 400);
    const pm = new THREE.PMREMGenerator(R);
    this.envTex = pm.fromScene(new RoomEnvironment(), 0.04).texture;
    this.scene.environment = this.envTex;
    this.scene.environmentIntensity = 0.6;

    const samples = 4;
    this.rt = new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, samples });
    this.rt.depthTexture = new THREE.DepthTexture(W, H);
    this.rt.depthTexture.type = THREE.UnsignedIntType;
    this.rtN = new THREE.WebGLRenderTarget(W, H, { type: THREE.UnsignedByteType });
    this.rtN.depthTexture = new THREE.DepthTexture(W, H);
    this.normalMat = new THREE.MeshNormalMaterial();

    this.post = new THREE.ShaderMaterial({
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
      fragmentShader: POST_FRAG,
      uniforms: {
        tColor: { value: null }, tDepth: { value: null }, tNormal: { value: null },
        res: { value: new THREE.Vector2(W, H) }, cNear: { value: 0.1 }, cFar: { value: 400 },
        nb: { value: 0 }, freeze: { value: 0 }, pulse: { value: 0 }, boil: { value: 0 }, hasNormal: { value: 0 },
        gridPx: { value: Math.round(H / 24) }, lineW: { value: Math.max(1, H / 900) }, washAmt: { value: 0.8 }, expo: { value: 1.0 }, farFade: { value: 60 }, hueAmt: { value: 0.45 },
        wipeAt: { value: new THREE.Vector2(0.5, 0.5) },
        paper: { value: new THREE.Color(0.975, 0.965, 0.93) },
        inkCol: { value: new THREE.Color(0.11, 0.17, 0.32) },
        gridCol: { value: new THREE.Color(0.62, 0.76, 0.9) },
      },
      depthTest: false, depthWrite: false,
    });
    this.quad = new FullScreenQuad(this.post);
    // a "notebook" flag scenes can read to swap props (e.g. hide sky dome)
    this.nb = 0; this.exposure = 1.0; this.clearColor = new THREE.Color(0x000000);
  }

  // Attach to the mesh userData.inkHide = true to hide it from the normal pass (sky domes etc.)
  render(look = {}, t = 0) {
    const R = this.renderer, S = look.scene || this.scene, C = look.camera || this.camera, U = this.post.uniforms;
    this.activeCamera = C;
    const nb = look.nb ?? 0;
    this.nb = nb;
    C.aspect = this.W / this.H; C.updateProjectionMatrix(); C.updateMatrixWorld();
    R.setClearColor(this.clearColor, 1);
    R.setRenderTarget(this.rt); R.clear(); R.render(S, C);
    if (nb > 0) {
      const hidden = [];
      S.traverse(o => { if (o.userData.inkHide && o.visible) { o.visible = false; hidden.push(o); } });
      const bgc = S.background; S.background = null; S.overrideMaterial = this.normalMat;
      const sm = R.shadowMap.autoUpdate; R.shadowMap.autoUpdate = false;
      R.setRenderTarget(this.rtN); R.setClearColor(0x7f7fff, 1); R.clear(); R.render(S, C);
      R.shadowMap.autoUpdate = sm;
      S.overrideMaterial = null; S.background = bgc; hidden.forEach(o => (o.visible = true));
    }
    R.setRenderTarget(null);
    U.tColor.value = this.rt.texture; U.tDepth.value = nb > 0 ? this.rtN.depthTexture : this.rt.depthTexture;
    U.tNormal.value = this.rtN.texture; U.hasNormal.value = nb > 0 ? 1 : 0;
    U.cNear.value = C.near; U.cFar.value = C.far;
    U.nb.value = nb; U.freeze.value = look.freeze ?? 0; U.pulse.value = look.pulse ?? 0;
    U.boil.value = Math.floor(t * 8) / 8 % 16;
    U.washAmt.value = look.wash ?? 0.7; U.farFade.value = look.farFade ?? 60; U.hueAmt.value = look.hue ?? 0.3; U.expo.value = look.exposure ?? this.exposure;
    if (look.wipeAt) U.wipeAt.value.set(look.wipeAt[0], 1 - look.wipeAt[1]);
    this.quad.render(R);
  }

  // world point -> screen px
  project(v) {
    const p = v.clone().project(this.activeCamera || this.camera);
    return [(p.x + 1) / 2 * this.W, (1 - p.y) / 2 * this.H, p.z];
  }
}
