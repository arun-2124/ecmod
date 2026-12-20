import test from "node:test";
import assert from "node:assert/strict";
import { complete, suggestions, picks } from "./quick-words.ts";

test("waits for two letters and never fills gaps with unrelated words", () => {
  for (const value of ["", "I need ", "I need w", "zzzz"])
    assert.deepEqual(suggestions(value), []);
  assert.deepEqual(suggestions("he"), ["help", "hello", "head"]);
  assert.deepEqual(suggestions("தண்"), ["தண்ணீர்"]);
  assert.deepEqual(picks("HE"), ["HELP", "HELLO", "HEAD"]);
});
test("ranks by previous word and saved phrases", () => {
  assert.deepEqual(suggestions("wa"), ["water", "wait", "want"]);
  assert.equal(suggestions("I wa")[0], "want");
  assert.equal(suggestions("Please wa")[0], "wait");
  assert.equal(suggestions("wa", 2, ["My wallet"])[0], "wallet");
});
test("replaces only the current word and keeps the cursor in place", () => {
  assert.deepEqual(complete("I need wa", "water"), {
    text: "I need water ",
    caret: 13,
  });
  assert.deepEqual(complete("I need wate now", "water", 9), {
    text: "I need water now",
    caret: 13,
  });
  assert.equal(complete("Hi, he!", "hello", 6).text, "Hi, hello!");
});
