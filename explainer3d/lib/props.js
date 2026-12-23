// Reusable realistic props and environments.
import * as THREE from 'three';

export function canvasTex(w, h, draw, { repeat = 1, srgb = true } = {}) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(repeat, repeat);
  t.anisotropy = 4; if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
export function rng(seed = 1) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }

// Gradient sky dome; hidden from the notebook edge pass.
export function skyDome(scene, { top = '#4f86c0', horizon = '#d6e6f0', bottom = '#9fb3a0', radius = 300 } = {}) {
  const m = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: { top: { value: new THREE.Color(top) }, hor: { value: new THREE.Color(horizon) }, bot: { value: new THREE.Color(bottom) } },
    vertexShader: 'varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
    fragmentShader: `uniform vec3 top, hor, bot; varying vec3 vP;
      void main(){ float y = vP.y; vec3 c = y > 0.0 ? mix(hor, top, pow(clamp(y,0.0,1.0), 0.6)) : mix(hor, bot, clamp(-y*6.0,0.0,1.0));
      gl_FragColor = vec4(pow(c, vec3(2.2)) * 1.0, 1.0); }`,
  });
  const s = new THREE.Mesh(new THREE.SphereGeometry(radius, 48, 24), m);
  s.userData.inkHide = true; s.renderOrder = -1; scene.add(s);
  return s;
}

// Classic 32-panel football (generic, unbranded): pentagons black, hexagons white, seams.
export function footballMaterial() {
  const phi = (1 + Math.sqrt(5)) / 2;
  const V = [[-1, phi, 0], [1, phi, 0], [-1, -phi, 0], [1, -phi, 0], [0, -1, phi], [0, 1, phi], [0, -1, -phi], [0, 1, -phi], [phi, 0, -1], [phi, 0, 1], [-phi, 0, -1], [-phi, 0, 1]]
    .map(v => new THREE.Vector3(...v).normalize());
  const F = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]];
  const C = V.concat(F.map(f => V[f[0]].clone().add(V[f[1]]).add(V[f[2]]).normalize()));
  const mat = new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: 0.42, clearcoat: 0.6, clearcoatRoughness: 0.25 });
  mat.onBeforeCompile = sh => {
    sh.uniforms.uC = { value: C };
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vObjN;')
      .replace('#include <beginnormal_vertex>', '#include <beginnormal_vertex>\nvObjN = normal;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vObjN; uniform vec3 uC[32];')
      .replace('#include <color_fragment>', `#include <color_fragment>
        { vec3 n = normalize(vObjN); float s1 = 9.0, s2 = 9.0; int k1 = 0;
          for (int i = 0; i < 32; i++){ float a = acos(clamp(dot(n, uC[i]), -1.0, 1.0)) * (i < 12 ? 1.2 : 1.0);
            if (a < s1){ s2 = s1; s1 = a; k1 = i; } else if (a < s2) s2 = a; }
          vec3 c = k1 < 12 ? vec3(0.025) : vec3(0.92);
          c = mix(vec3(0.18), c, smoothstep(0.006, 0.02, s2 - s1));
          diffuseColor.rgb *= c; }`);
  };
  return mat;
}

// Grass field with mowing stripes along z.
export function grassField(scene, { size = 260, stripe = 5.5, color = '#3f7d34' } = {}) {
  const r = rng(7);
  const tex = canvasTex(512, 512, (g, w, h) => {
    g.fillStyle = color; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 26000; i++) {
      const x = r() * w, y = r() * h, l = 2 + r() * 5;
      const k = r(); g.strokeStyle = `rgba(${k < 0.5 ? '20,50,15' : '140,190,90'},${0.08 + r() * 0.18})`;
      g.lineWidth = 1; g.beginPath(); g.moveTo(x, y); g.lineTo(x + (r() - 0.5) * 2, y - l); g.stroke();
    }
  }, { repeat: size / 3 });
  const mat = new THREE.MeshStandardMaterial({ map: tex, roughness: 0.95, metalness: 0 });
  mat.onBeforeCompile = sh => {
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vW;')
      .replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\nvW = (modelMatrix * vec4(transformed,1.0)).xyz;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vW;`)
      .replace('#include <map_fragment>', `#include <map_fragment>
        float st = step(0.5, fract(vW.z / ${(stripe * 2).toFixed(2)}));
        diffuseColor.rgb *= mix(0.82, 1.06, st);`);
  };
  const m = new THREE.Mesh(new THREE.PlaneGeometry(size, size), mat);
  m.rotation.x = -Math.PI / 2; m.receiveShadow = true; scene.add(m);
  return m;
}

// White painted line strip on the ground (list of [x, z] points)
export function groundLine(scene, pts, { width = 0.12, y = 0.004 } = {}) {
  const mat = new THREE.MeshStandardMaterial({ color: 0xf2f2ee, roughness: 0.8 });
  const g = new THREE.Group();
  for (let i = 0; i < pts.length - 1; i++) {
    const [x0, z0] = pts[i], [x1, z1] = pts[i + 1], L = Math.hypot(x1 - x0, z1 - z0);
    const m = new THREE.Mesh(new THREE.PlaneGeometry(L + width * 0.5, width), mat);
    m.rotation.x = -Math.PI / 2; m.rotation.z = -Math.atan2(z1 - z0, x1 - x0);
    m.position.set((x0 + x1) / 2, y, (z0 + z1) / 2); m.receiveShadow = true; g.add(m);
  }
  scene.add(g); return g;
}

export function sun(scene, { dir = [-0.5, 1, 0.35], intensity = 2.6, color = 0xfff1dc, box = 22, center = [0, 0, -10], map = 2048 } = {}) {
  const L = new THREE.DirectionalLight(color, intensity);
  const d = new THREE.Vector3(...dir).normalize();
  L.position.set(center[0] + d.x * 60, center[1] + d.y * 60, center[2] + d.z * 60);
  L.target.position.set(...center); scene.add(L.target);
  L.castShadow = true; L.shadow.mapSize.set(map, map);
  const c = L.shadow.camera; c.left = -box; c.right = box; c.top = box; c.bottom = -box; c.near = 1; c.far = 160;
  L.shadow.radius = 6; L.shadow.blurSamples = 12; L.shadow.bias = -0.0004; L.shadow.normalBias = 0.02;
  scene.add(L); return L;
}
