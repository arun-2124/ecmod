const starters = ["I NEED WATER", "PLEASE HELP", "THANK YOU"];
const next: Record<string, string[]> = {
  I: ["NEED", "AM", "WANT"],
  NEED: ["WATER", "HELP", "A BREAK"],
  WANT: ["TO", "FOOD", "WATER"],
  AM: ["TIRED", "IN PAIN", "COLD"],
  PLEASE: ["HELP", "WAIT", "CALL"],
  CALL: ["MY FAMILY", "A DOCTOR", "ME"],
  THANK: ["YOU"],
  HELP: ["ME", "PLEASE"],
  A: ["BREAK", "DOCTOR", "DRINK"],
  IN: ["PAIN"],
  MY: ["FAMILY", "PHONE"],
  CAN: ["YOU", "I"],
  YOU: ["PLEASE", "HELP"],
  TO: ["REST", "EAT", "DRINK"],
};
export function picks(draft: string, words: string[]) {
  const prefix = draft.match(/[A-Z]+$/)?.[0] || "";
  const previous =
    draft
      .slice(0, draft.length - prefix.length)
      .trim()
      .split(/\s+/)
      .pop() || "";
  const candidates = [
    ...(next[previous] || []),
    ...(!previous ? starters : []),
    ...words.map((s) => s.toUpperCase()),
    "I",
    "AM",
    "WANT",
    "CAN",
    "MY",
    "IN",
    "TO",
    "DRINK",
    "REST",
    "EAT",
    "BATHROOM",
    "CAN YOU HELP",
    "I AM TIRED",
    "I AM IN PAIN",
    "PLEASE WAIT",
    "CALL MY FAMILY",
  ];
  const matches = [...new Set(candidates)].filter(
    (w) => w.startsWith(prefix) && w !== prefix,
  );
  const common = ["PLEASE", "YES", "NO", "HELP", "WATER", "THANK YOU"];
  return [...new Set([...matches.slice(0, 3), ...common])].slice(0, 3);
}
export function insertPick(draft: string, word: string) {
  const prefix = draft.match(/[A-Z]+$/)?.[0] || "";
  const base =
    prefix && word.startsWith(prefix) ? draft.slice(0, -prefix.length) : draft;
  return base + (base && !base.endsWith(" ") ? " " : "") + word + " ";
}
