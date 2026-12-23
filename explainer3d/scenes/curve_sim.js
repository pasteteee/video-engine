// Free kick flight: gravity + quadratic drag + Magnus (sidespin). Tabulated at 1 ms.
export const BALL = { m: 0.43, r: 0.11, rho: 1.2, Cd: 0.25, CL: 0.24 };
export function simulate({ speed = 26, elev = 15.5, yaw = 8.2, spin = 10, tMax = 1.6 } = {}) {
  const { m, r, rho, Cd, CL } = BALL, A = Math.PI * r * r, dt = 0.001;
  const e = elev * Math.PI / 180, y = yaw * Math.PI / 180;
  let p = [0, r, 0], v = [speed * Math.cos(e) * Math.sin(y), speed * Math.sin(e), -speed * Math.cos(e) * Math.cos(y)];
  const w = [0, 1, 0];  // spin axis (+y = counter-clockwise from above -> curves left)
  const P = [], Vv = [], F = [];
  for (let i = 0; i * dt <= tMax; i++) {
    P.push(p.slice()); Vv.push(v.slice());
    const s = Math.hypot(...v), q = 0.5 * rho * A * s * s;
    const vh = v.map(c => c / s);
    const cr = [w[1] * vh[2] - w[2] * vh[1], w[2] * vh[0] - w[0] * vh[2], w[0] * vh[1] - w[1] * vh[0]];
    const crn = Math.hypot(...cr) || 1;
    const fm = cr.map(c => c / crn * q * CL), fd = vh.map(c => -c * q * Cd);
    F.push({ magnus: fm, drag: fd });
    const a = [(fm[0] + fd[0]) / m, (fm[1] + fd[1]) / m - 9.81, (fm[2] + fd[2]) / m];
    v = v.map((c, k) => c + a[k] * dt); p = p.map((c, k) => c + v[k] * dt);
  }
  return { dt, P, V: Vv, F, spin,
    at(s) { const i = Math.max(0, Math.min(P.length - 2, Math.floor(s / dt))), f = Math.max(0, Math.min(1, s / dt - i));
      return P[i].map((c, k) => c + (P[i + 1][k] - c) * f); },
    vel(s) { const i = Math.max(0, Math.min(Vv.length - 1, Math.round(s / dt))); return Vv[i]; },
    force(s) { const i = Math.max(0, Math.min(F.length - 1, Math.round(s / dt))); return F[i]; } };
}
