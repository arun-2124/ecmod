type Point = { x: number; y: number };

export function eyeOffset(f: Point[], aspect: number) {
  function eye(a: number, b: number, i: number) {
    const dx = (f[b].x - f[a].x) * aspect,
      dy = f[b].y - f[a].y;
    const x = (f[i].x - (f[a].x + f[b].x) / 2) * aspect,
      y = f[i].y - (f[a].y + f[b].y) / 2;
    const norm = dx * dx + dy * dy;
    if (norm < 1e-6) return [0, 0];
    return [(x * dx + y * dy) / norm, (y * dx - x * dy) / norm];
  }
  const l = eye(33, 133, 468),
    r = eye(362, 263, 473);
  return [(l[0] + r[0]) / 2, (l[1] + r[1]) / 2];
}

export function median(points: number[][]) {
  return [0, 1].map(
    (i) =>
      points.map((p) => p[i]).sort((a, b) => a - b)[
        Math.floor(points.length / 2)
      ],
  );
}

export function project([c, l, r, u, b]: number[][], p: number[]) {
  const a = r[0] - l[0],
    h = r[1] - l[1],
    k = b[0] - u[0],
    v = b[1] - u[1],
    det = a * v - k * h;
  if (Math.abs(a) < 0.018 || Math.abs(v) < 0.009 || Math.abs(det) < 0.00025)
    return null;
  const x = p[0] - c[0],
    y = p[1] - c[1];
  return [(v * x - k * y) / det, (a * y - h * x) / det].map((z) =>
    Math.min(98, Math.max(2, 50 + 80 * z)),
  );
}

/**
 * Anti-shake gaze filter combining median-of-9 outlier rejection,
 * axis-weighted adaptive smoothing (stronger on vertical eyelid jitter),
 * deadzone locking, and per-frame step clamping.
 */
export class FocusFilter {
  history: number[][] = [];
  position = [50, 50];
  candidate = "";
  since = 0;
  last = 0;
  reset() {
    this.history = [];
    this.since = this.last = 0;
    this.candidate = "";
  }
  move(point: number[], t: number) {
    if (this.last && t - this.last > 500) this.reset();
    this.last = t;
    this.history.push(point);
    if (this.history.length > 9) this.history.shift();
    if (this.history.length < 4) return null;
    const p = median(this.history);
    const dx = p[0] - this.position[0];
    const dy = p[1] - this.position[1];
    const distance = Math.hypot(dx, dy);
    // Deadzone suppresses micro-tremor completely while resting on a key
    if (distance < 2.0) return [...this.position];
    // Smooth adaptive gain (stronger damping on vertical Y axis where eyelids jitter more)
    const baseGain = distance > 14 ? 0.22 : distance > 6 ? 0.14 : 0.08;
    const stepX = Math.max(-7.5, Math.min(7.5, dx * baseGain));
    const stepY = Math.max(-6.0, Math.min(6.0, dy * (baseGain * 0.78)));
    this.position = [
      Math.min(98, Math.max(2, this.position[0] + stepX)),
      Math.min(98, Math.max(2, this.position[1] + stepY)),
    ];
    return [...this.position];
  }
  focus(id: string, t: number) {
    if (id !== this.candidate) {
      this.candidate = id;
      this.since = t;
    }
    return t - this.since >= 220 ? id : "";
  }
}
