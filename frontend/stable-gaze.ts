type Point = { x: number; y: number };
export function eyeOffset(f: Point[], aspect: number) {
  function eye(a: number, b: number, i: number) {
    const dx = (f[b].x - f[a].x) * aspect,
      dy = f[b].y - f[a].y;
    const x = (f[i].x - (f[a].x + f[b].x) / 2) * aspect,
      y = f[i].y - (f[a].y + f[b].y) / 2;
    const norm = dx * dx + dy * dy;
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
    if (t - this.last > 250) this.reset();
    this.last = t;
    this.history.push(point);
    if (this.history.length > 7) this.history.shift();
    if (this.history.length < 5) return null;
    const p = median(this.history);
    const distance = Math.hypot(
      p[0] - this.position[0],
      p[1] - this.position[1],
    );
    const gain = distance < 1.5 ? 0 : distance > 10 ? 0.43 : 0.18;
    this.position = p.map(
      (x, i) => this.position[i] + gain * (x - this.position[i]),
    );
    return [...this.position];
  }
  focus(id: string, t: number) {
    if (id !== this.candidate) {
      this.candidate = id;
      this.since = t;
    }
    return t - this.since >= 180 ? id : "";
  }
}
