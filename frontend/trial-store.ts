export type Trial = {
  id: string;
  mode: string;
  source: string;
  duration: number;
  valid: number;
  rejected: number;
  blocks: number;
  accidental: number;
  attempts: number;
  missed: number;
  success: number;
  delay: number;
};

const storageKey = "blinkbridge.trials.v1";
const metrics = [
  "duration",
  "valid",
  "rejected",
  "blocks",
  "accidental",
  "attempts",
  "missed",
  "success",
  "delay",
] as const;
const columns = ["id", "mode", "source", ...metrics] as const;

export function validTrial(t: Trial) {
  return (
    !!t &&
    typeof t.id === "string" &&
    /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(
      t.id,
    ) &&
    ["Fixed", "Calibrated", "Recovery"].includes(t.mode) &&
    ["Camera", "Demo"].includes(t.source) &&
    Object.keys(t).length === columns.length &&
    metrics.every(
      (k) => Number.isSafeInteger(t[k]) && t[k] >= 0 && t[k] <= 86400000,
    ) &&
    t.duration > 0 &&
    t.accidental <= t.valid &&
    t.missed <= t.attempts &&
    t.success <= 1 &&
    t.delay <= 4000
  );
}
export function loadTrials(): Trial[] {
  const records = JSON.parse(localStorage.getItem(storageKey) || "[]");
  if (!Array.isArray(records)) throw Error("Invalid storage");
  return records.filter(validTrial).slice(0, 500);
}
export function storeTrial(t: Trial) {
  if (!validTrial(t)) throw Error("Invalid counts");
  const records = loadTrials();
  if (!records.some((item) => item.id === t.id))
    localStorage.setItem(
      storageKey,
      JSON.stringify([t, ...records].slice(0, 500)),
    );
}
export function clearTrials() {
  localStorage.removeItem(storageKey);
}
export function csv(rows: Trial[]) {
  return [
    columns.join(","),
    ...rows.filter(validTrial).map((t) => columns.map((k) => t[k]).join(",")),
  ].join("\r\n");
}
