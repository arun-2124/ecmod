import React, { useEffect, useRef, useState } from "react";
import { BothEyes } from "./both-eyes";
import type { useFaceTracking } from "./tracking";

const letters = [..."AGMS"].map((start) =>
  Array.from({ length: 6 }, (_, i) =>
    String.fromCharCode(start.charCodeAt(0) + i),
  ),
);
letters.push(["Y", "Z", "SPACE", "BACK", ".", "?"]);
const names: Record<string, string> = {
  UNDO: "Undo",
  SPACE: "Space",
  BACK: "Delete",
  SPEAK: "Speak",
  CANCEL: "Rows",
};

export function ScanKeys({
  quick,
  cam,
  paused,
  apply,
  confirm,
}: {
  quick: string[];
  cam: ReturnType<typeof useFaceTracking>;
  paused: boolean;
  apply: (key: string) => void;
  confirm: boolean;
}) {
  const rows = [
    [...quick.map((w) => "WORD:" + w), "UNDO", "SPEAK"],
    ...letters,
  ];
  const { live, d, loading } = cam;
  const panel = useRef<HTMLDivElement>(null);
  const [speed, speedSet] = useState(1250);
  const [selection, render] = useState([-1, 0]);
  const [row, index] = selection;
  const [status, say] = useState("");
  const [held, setHeld] = useState(false);
  const current = useRef(apply);
  current.current = apply;
  const state = useRef({
    row: -1,
    index: 0,
    next: 0,
    visible: false,
    blink: new BothEyes(),
    stamp: 0,
  }).current;
  function update(r: number, i: number) {
    state.row = r;
    state.index = i;
    state.next = performance.now() + speed + (r >= 0 && i === 0 ? 400 : 0);
    render([r, i]);
  }
  function select(r = state.row, i = state.index) {
    if (paused || loading) return;
    if (r === -1) {
      update(i, 0);
      return;
    }
    const key = rows[r][i];
    if (key && key !== "CANCEL") current.current(key);
    update(-1, 0);
  }
  useEffect(() => {
    state.blink.reset();
    update(-1, 0);
    const timer = setInterval(() => {
      const box = panel.current!.getBoundingClientRect();
      state.visible =
        box.height > 0 &&
        Math.min(innerHeight, box.bottom) - Math.max(0, box.top) >=
          box.height * 0.8;
      const now = performance.now(),
        b = state.blink;
      const issue = paused
        ? "Paused"
        : loading
          ? "Connecting…"
          : document.hidden || !state.visible
            ? "Bring the keyboard into view"
            : live && (!d.points[477] || now - d.stamp > 260 || d.sample.issue)
              ? d.sample.issue || "Tracking paused · face the camera"
              : "";
      if (issue) {
        b.reset();
        setHeld(false);
        say(issue);
        state.next = now + speed;
        return;
      }
      if (live) {
        if (state.stamp === d.stamp) return;
        state.stamp = d.stamp;
        const hit = b.feed(d.stamp, d.left, d.right);
        setHeld(b.start >= 0);
        if (hit) {
          select();
          return;
        }
        if (!b.ready) {
          say("Keep both eyes open");
          state.next = now + speed;
          return;
        }
        if (b.start >= 0 || Math.max(d.left, d.right) > 0.4) {
          if (b.start >= 0)
            say(d.stamp - b.start >= 550 ? "Reopen to select" : "Holding…");
          state.next = Math.max(state.next, now + 200);
          return;
        }
      }
      say(
        live
          ? "Close both eyes for 0.7 s, then reopen"
          : "Practice · tap a row, then a key",
      );
      if (now >= state.next) {
        const r = state.row;
        update(
          r,
          (state.index + 1) % (r < 0 ? rows.length : rows[r].length + 1),
        );
      }
    }, 35);
    return () => {
      clearInterval(timer);
    };
  }, [paused, live, loading, speed, quick, confirm]);
  const label = (k: string) =>
    k.startsWith("WORD:")
      ? k.slice(5)
      : k === "SPEAK" && confirm
        ? "Confirm"
        : names[k] || k;
  return (
    <div className="scanPanel" ref={panel}>
      <div className="scanTools">
        <strong>{row < 0 ? "1 / Choose a row" : "2 / Choose a key"}</strong>
        <span>{status}</span>
        <select
          className="ecSelect"
          aria-label="Scan speed"
          value={speed}
          onChange={(e) => speedSet(+e.target.value)}
        >
          <option value={850}>Fast · 0.85s</option>
          <option value={1250}>Normal · 1.25s</option>
          <option value={2000}>Slow · 2s</option>
          <option value={3000}>Extra slow · 3s</option>
        </select>
      </div>
      <div className={"scanGrid " + (held ? "holding" : "")}>
        {rows.map((keys, r) => (
          <div
            key={r}
            className={
              "scanLine " +
              (r === 0 ? "quickLine " : "") +
              (row === r ? "chosen" : "") +
              (row < 0 && index === r ? " lit" : "")
            }
          >
            {row === r ? (
              [...keys, "CANCEL"].map((key, i) => (
                <button
                  type="button"
                  disabled={paused || loading}
                  key={key}
                  className={index === i ? "lit" : ""}
                  onClick={() => select(r, i)}
                >
                  {label(key)}
                </button>
              ))
            ) : (
              <button
                type="button"
                disabled={paused || loading}
                className="scanGroup"
                aria-label={"Choose row " + keys.map(label).join(" ")}
                onClick={() => select(-1, r)}
              >
                {keys.map((k) => (
                  <span key={k}>{label(k)}</span>
                ))}
              </button>
            )}
          </div>
        ))}
      </div>
      <button
        type="button"
        className="ecBtn ecPrimary"
        disabled={paused || loading || live}
        onClick={() => select()}
      >
        {live
          ? "Selecting by blink"
          : "Select highlighted " + (row < 0 ? "row" : "key")}
      </button>
    </div>
  );
}
