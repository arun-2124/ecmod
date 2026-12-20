import seed from "../backend/data/seed_lexicon.json" with { type: "json" };

const vocabulary = new Map<string, number>();
const transitions = new Map<string, number>();
const token = /[\p{L}\p{M}]+/gu;
const tail = /[\p{L}\p{M}]+$/u;
function index(text: string, priority: number) {
  for (const word of text.normalize().toLowerCase().match(token) ?? []) {
    vocabulary.set(word, Math.max(priority, vocabulary.get(word) ?? 0));
  }
}
for (const entry of seed.words) {
  index(entry.text, entry.base_priority);
  index(entry.ta_text, entry.base_priority);
}
for (const entry of seed.phrases) {
  index(entry.text, entry.base_priority * 0.5);
  index(entry.ta_text, entry.base_priority * 0.5);
}
for (const pair of seed.bigrams) {
  transitions.set(
    pair.prev_word + " " + pair.next_word,
    pair.base_weight * 0.35,
  );
}

// The active token may be in the middle of a sentence being edited.
function fragment(text: string, caret: number) {
  return text.slice(0, caret).match(tail)?.[0] ?? "";
}
export function suggestions(
  text: string,
  caret = text.length,
  personal: string[] = [],
) {
  const raw = fragment(text, caret);
  const prefix = raw.normalize().toLowerCase();
  if ((prefix.match(/\p{L}/gu)?.length ?? 0) < 2) return [];
  const previous = text
    .slice(0, caret - raw.length)
    .trimEnd()
    .match(tail)?.[0]
    .toLowerCase();
  const scores = new Map<string, number>();
  function add(word: string, priority: number) {
    if (!word.startsWith(prefix) || word === prefix) return;
    const context = transitions.get(previous + " " + word) ?? 0;
    scores.set(word, Math.max(priority + context, scores.get(word) ?? 0));
  }
  vocabulary.forEach((score, word) => add(word, score));
  for (const phrase of personal) {
    for (const word of phrase.normalize().toLowerCase().match(token) ?? [])
      add(word, 100);
  }
  return [...scores]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "en"))
    .slice(0, 3)
    .map(([word]) =>
      raw === raw.toUpperCase()
        ? word.toUpperCase()
        : /^[A-Z]/.test(raw)
          ? word[0].toUpperCase() + word.slice(1)
          : word,
    );
}

export function complete(text: string, word: string, caret = text.length) {
  const prefix = fragment(text, caret);
  const before = text.slice(0, caret - prefix.length);
  const after = text.slice(caret).replace(/^[\p{L}\p{M}]+/u, "");
  const start = before + word + (after ? "" : " ");
  return {
    text: start + after,
    caret: start.length + (/^\s/u.test(after) ? 1 : 0),
  };
}
export function insertPick(text: string, word: string) {
  return complete(text, word).text;
}
export function picks(draft: string) {
  if (fragment(draft, draft.length)) return suggestions(draft);
  return ["I NEED WATER", "PLEASE HELP", "THANK YOU"];
}
