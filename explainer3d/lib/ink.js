// Ink: hand-drawn annotations on a 2D canvas over the frame.
// Points are THREE.Vector3 (world, projected through the stage camera at flush time)
// or [x, y] arrays (screen px). Every call takes p = 0..1 draw-on progress.
import * as THREE from 'three';

export const INK = {
  blue: '#1d3f8f', red: '#c8322a', green: '#1f7a44', orange: '#d9781c',
  graphite: '#2b2b30', purple: '#6a3ea1', white: '#ffffff',
};

function h(n) { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); }
function sn(x) { const i = Math.floor(x), f = x - i, u = f * f * (3 - 2 * f); return (h(i) * (1 - u) + h(i + 1) * u) * 2 - 1; }
const clamp01 = v => Math.max(0, Math.min(1, v));

export class Ink {
  constructor(g, stage, W, H) {
    this.g = g; this.stage = stage; this.W = W; this.H = H; this.ops = []; this.t = 0;
    this.u = H / 1080;  // unit: 1 px at 1080p
  }
  begin(t) { this.ops = []; this.t = t; this.boil = Math.floor(t * 8); }
  flush() { for (const op of this.ops) op(); }

  P(p) {
    if (Array.isArray(p)) return [p[0], p[1], 0];
    return this.stage.project(p);
  }

  // ---- primitives (queued) ----
  path(pts, o = {}) { this.ops.push(() => this._path(pts.map(p => this.P(p)), o)); return this; }
  line(a, b, o = {}) { return this.path([a, b], o); }
  arrow(a, b, o = {}) { this.ops.push(() => this._arrow(this.P(a), this.P(b), o)); return this; }
  label(at, text, o = {}) { this.ops.push(() => this._label(this.P(at), text, o)); return this; }
  dot(at, o = {}) { this.ops.push(() => this._dot(this.P(at), o)); return this; }
  // arc in 3D: center, unit vectors u, v spanning the plane, radius, angles (rad)
  arc(c, u, v, r, a0, a1, o = {}) {
    const n = 40, pts = [];
    for (let i = 0; i <= n; i++) {
      const a = a0 + (a1 - a0) * i / n;
      pts.push(c.clone().addScaledVector(u, Math.cos(a) * r).addScaledVector(v, Math.sin(a) * r));
    }
    return this.path(pts, o);
  }
  // screen-space note card with lines of text (formulas), top-left at [x, y]
  note(xy, lines, o = {}) { this.ops.push(() => this._note(xy, lines, o)); return this; }
  // run any custom 2D drawing after the frame
  raw(fn) { this.ops.push(() => fn(this.g, this)); return this; }

  // ---- drawing ----
  _wob(pts, seed, amp) {
    // resample + perpendicular wobble, deterministic per seed and boil step
    const out = [];
    for (let i = 0; i < pts.length - 1; i++) {
      const [x0, y0] = pts[i], [x1, y1] = pts[i + 1];
      const L = Math.hypot(x1 - x0, y1 - y0), n = Math.max(1, Math.ceil(L / (14 * this.u)));
      const nx = -(y1 - y0) / (L || 1), ny = (x1 - x0) / (L || 1);
      for (let k = 0; k < n; k++) {
        const f = k / n, s = (out.length) * 0.21 + seed * 7.3 + this.boil * 3.1;
        const w = sn(s) * amp;
        out.push([x0 + (x1 - x0) * f + nx * w, y0 + (y1 - y0) * f + ny * w]);
      }
    }
    out.push(pts[pts.length - 1].slice(0, 2));
    return out;
  }
  _cut(pts, p) {
    if (p >= 1) return pts;
    let tot = 0; const seg = [];
    for (let i = 0; i < pts.length - 1; i++) { const l = Math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]); seg.push(l); tot += l; }
    let want = tot * p; const out = [pts[0]];
    for (let i = 0; i < seg.length; i++) {
      if (want >= seg[i]) { out.push(pts[i + 1]); want -= seg[i]; continue; }
      const f = seg[i] ? want / seg[i] : 0;
      out.push([pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f]);
      break;
    }
    return out;
  }
  _stroke(pts, o) {
    const g = this.g, u = this.u;
    if (pts.length < 2) return;
    g.save();
    g.lineCap = 'round'; g.lineJoin = 'round';
    g.strokeStyle = o.color || INK.blue; g.globalAlpha = (o.alpha ?? 1) * 0.92;
    g.lineWidth = (o.width || 4) * u;
    if (o.dash) { g.setLineDash(o.dash.map(d => d * u)); g.lineDashOffset = (o.dashOffset || 0) * u; }
    if (o.glow) { g.shadowColor = o.glow; g.shadowBlur = 10 * u; }
    g.beginPath(); g.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < pts.length; i++) g.lineTo(pts[i][0], pts[i][1]);
    g.stroke();
    if (!o.dash && !o.single) {  // second, lighter pencil pass
      g.globalAlpha *= 0.35; g.lineWidth *= 0.6; g.translate(0.8 * u, 0.6 * u); g.stroke();
    }
    g.restore();
  }
  _path(P, o) {
    const p = clamp01(o.p ?? 1); if (p <= 0) return;
    if (P.some(q => q[2] > 1)) return;
    const pts = this._cut(this._wob(P, o.seed ?? P.length, (o.wobble ?? 1.3) * this.u), p);
    this._stroke(pts, o);
  }
  _arrow(A, B, o) {
    const p = clamp01(o.p ?? 1); if (p <= 0 || A[2] > 1 || B[2] > 1) return;
    const u = this.u;
    const pts = this._cut(this._wob([A, B], o.seed ?? 3, (o.wobble ?? 1.2) * u), p);
    this._stroke(pts, o);
    const tip = pts[pts.length - 1], L = Math.hypot(B[0] - A[0], B[1] - A[1]);
    if (L < 2) return;
    const dx = (B[0] - A[0]) / L, dy = (B[1] - A[1]) / L;
    const hp = clamp01((p - 0.7) / 0.3), hs = (o.head || 22) * u * Math.min(1, L / (60 * u)) * hp;
    if (hs > 0.5) {
      const l = [tip[0] - dx * hs - dy * hs * 0.55, tip[1] - dy * hs + dx * hs * 0.55];
      const r = [tip[0] - dx * hs + dy * hs * 0.55, tip[1] - dy * hs - dx * hs * 0.55];
      this._stroke([l, tip, r], { ...o, dash: null, single: false });
    }
    if (o.label) {
      const lp = clamp01((p - 0.6) / 0.4);
      const off = o.labelOff || [dy * 34 * u, -dx * 34 * u];
      const at = o.labelAt === 'mid' ? [(A[0] + B[0]) / 2, (A[1] + B[1]) / 2] : [B[0] + dx * 30 * u, B[1] + dy * 30 * u];
      this._label([at[0] + off[0], at[1] + off[1]], o.label, { color: o.color, size: o.labelSize, p: lp, align: 'center', alpha: o.alpha });
    }
  }
  _label(A, text, o) {
    const p = clamp01(o.p ?? 1); if (p <= 0 || A[2] > 1) return;
    const g = this.g, u = this.u, size = (o.size || 54) * u;
    g.save();
    g.globalAlpha = o.alpha ?? 1; if (g.globalAlpha <= 0.002) { g.restore(); return; }
    g.font = `${o.weight || 600} ${size}px Hand`;
    g.textBaseline = 'middle';
    // "_X" writes X as a subscript (F_M, C_L)
    const parts = []; String(text).split(/(_\w)/).forEach(sg => { if (!sg) return; if (/^_\w$/.test(sg)) parts.push([sg[1], 1]); else parts.push([sg, 0]); });
    const sub = `${o.weight || 600} ${size * 0.62}px Hand`;
    const wOf = ([s2, k]) => { g.font = k ? sub : `${o.weight || 600} ${size}px Hand`; return g.measureText(s2).width + (k ? size * 0.04 : 0); };
    const w = parts.reduce((a, q) => a + wOf(q), 0);
    let x = A[0] + (o.offset ? o.offset[0] * u : 0), y = A[1] + (o.offset ? o.offset[1] * u : 0);
    if (o.align === 'center') x -= w / 2; else if (o.align === 'right') x -= w;
    if (o.bg) { const ga = g.globalAlpha; g.fillStyle = o.bg; g.globalAlpha = 0.85 * p * ga; g.fillRect(x - 10 * u, y - size * 0.55, w + 20 * u, size * 1.1); g.globalAlpha = ga; }
    g.beginPath(); g.rect(x - 4 * u, y - size, (w + 8 * u + size * 0.3) * p, size * 2); g.clip();
    g.fillStyle = o.color || INK.blue;
    g.translate(x, y); g.rotate((o.tilt ?? sn(String(text).length * 1.7) * 0.025));
    let cx = 0;
    for (const q of parts) { const ww = wOf(q); g.fillText(q[0], cx + (q[1] ? size * 0.02 : 0), q[1] ? size * 0.28 : 0); cx += ww; }
    g.font = `${o.weight || 600} ${size}px Hand`;
    if (o.underline) { g.strokeStyle = g.fillStyle; g.lineWidth = 3 * u; g.beginPath(); g.moveTo(0, size * 0.5); g.lineTo(w, size * 0.45); g.stroke(); }
    g.restore();
  }
  _dot(A, o) {
    const p = clamp01(o.p ?? 1); if (p <= 0 || A[2] > 1) return;
    const g = this.g; g.save(); g.fillStyle = o.color || INK.blue; g.globalAlpha = 0.92 * (o.alpha ?? 1);
    g.beginPath(); g.arc(A[0], A[1], (o.r || 7) * this.u * p, 0, Math.PI * 2); g.fill(); g.restore();
  }
  _note(xy, lines, o) {
    const p = clamp01(o.p ?? 1); if (p <= 0) return;
    const u = this.u, size = (o.size || 58) * u, lh = size * 1.15;
    const n = lines.length;
    lines.forEach((ln, i) => {
      const lp = clamp01(p * n - i);
      const txt = typeof ln === 'string' ? ln : ln.text;
      const col = (typeof ln === 'object' && ln.color) || o.color || INK.blue;
      this._label([xy[0], xy[1] + i * lh, 0], txt, { size: (typeof ln === 'object' && ln.size) || o.size || 58, color: col, p: lp, align: o.align, bg: o.bg, underline: ln.underline, alpha: o.alpha });
    });
  }
}

// helper: smooth 0..1 window: rises over [a, a+d]
export const rise = (t, a, d = 0.6) => clamp01((t - a) / d);
