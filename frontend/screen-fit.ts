export const dots = [0.1, 0.5, 0.9]
  .flatMap((y) => [0.1, 0.5, 0.9].map((x) => [x, y]))
  .concat([
    [0.3, 0.3],
    [0.7, 0.7],
    [0.7, 0.3],
    [0.3, 0.7],
  ]);
export function fitScreen(points: number[][], width: number, height: number) {
  const train = points.slice(0, 9);
  const mean = [0, 1].map((j) => train.reduce((sum, p) => sum + p[j], 0) / 9);
  const offsets = train.map(([x, y]) => [x - mean[0], y - mean[1]]);
  const sum = (i: number, j: number) =>
    offsets.reduce((s, q) => s + q[i] * q[j], 0);
  const a = sum(0, 0),
    b = sum(0, 1),
    c = sum(1, 1),
    det = a * c - b * b;
  if (det < 1e-9) return null;
  const weights = [0, 1].map((j) => {
    const cross = (i: number) =>
      offsets.reduce((s, q, k) => s + q[i] * (dots[k][j] - 0.5), 0);
    return [
      (c * cross(0) - b * cross(1)) / det,
      (a * cross(1) - b * cross(0)) / det,
    ];
  });
  const project = ([x, y]: number[]) =>
    weights.map(([u, v]) => 0.5 + u * (x - mean[0]) + v * (y - mean[1]));
  const errors = points
    .slice(9)
    .map((p, i) => {
      const [x, y] = project(p);
      return Math.hypot(
        (x - dots[9 + i][0]) * width,
        (y - dots[9 + i][1]) * height,
      );
    })
    .sort((a, b) => a - b);
  const median = (errors[1] + errors[2]) / 2;
  return {
    project,
    median,
    ok:
      median <= Math.min(width, height) * 0.08 &&
      errors[3] <= Math.min(width, height) * 0.16,
  };
}
