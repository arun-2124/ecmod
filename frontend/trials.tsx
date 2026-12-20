import React, { useState, useEffect } from "react";
import type { Gate } from "./gate";
import {
  type Trial,
  loadTrials,
  storeTrial,
  clearTrials,
  csv,
  validTrial,
} from "./trial-store";
const browserOnly = import.meta.env.PROD;
function median(values: number[]) {
  if (!values.length) return "—";
  values.sort((a, b) => a - b);
  const middle = Math.floor(values.length / 2);
  return (
    (
      (values[middle] + values[Math.floor((values.length - 1) / 2)]) /
      2000
    ).toFixed(1) + "s"
  );
}
export function Trials({
  gate,
  live,
  available,
}: {
  gate: Gate;
  live: boolean;
  available: boolean;
}) {
  const [rows, setRows] = useState<Trial[]>([]);
  const [note, setNote] = useState("");
  const [run, start] = useState<{
    time: number;
    index: number;
    id: string;
    source: string;
  }>();
  const [pending, finish] = useState<Trial>();
  const [busy, setBusy] = useState(false);
  const source = live ? "Camera" : "Demo";
  async function refresh() {
    try {
      if (browserOnly) {
        setRows(loadTrials());
        return;
      }
      const res = await fetch("/api/trials");
      if (!res.ok) throw Error();
      setRows(await res.json());
    } catch {
      setNote(
        browserOnly
          ? "Browser storage unavailable. Allow site storage to save trials."
          : "Local server unavailable. Retry to reconnect.",
      );
    }
  }
  useEffect(() => {
    void refresh();
  }, []);
  useEffect(() => {
    if (run && (run.source !== source || !available)) {
      start(undefined);
      setNote("Input changed. Trial stopped.");
    }
  }, [source, available, run]);
  function stop() {
    if (!run) return;
    const events = gate.events.slice(run.index);
    const valid = events.filter((e) => e.event === "valid");
    finish({
      id: run.id,
      source: run.source,
      mode: gate.mode,
      duration: Math.round(performance.now() - run.time),
      valid: valid.length,
      delay: Math.round(
        valid.reduce((sum, e) => sum + e.delay, 0) / (valid.length || 1),
      ),
      rejected: events.filter((e) => e.event === "rejected").length,
      blocks: events.filter((e) => e.event === "blocked").length,
      attempts: valid.length,
      missed: 0,
      accidental: 0,
      success: 0,
    });
    start(undefined);
  }
  async function save() {
    if (!pending) return;
    setBusy(true);
    try {
      if (!validTrial(pending)) {
        setNote("Check trial counts and retry.");
        return;
      }
      if (browserOnly) storeTrial(pending);
      else {
        const res = await fetch("/api/trials", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(pending),
        });
        if (!res.ok) {
          setNote("Check trial counts and retry.");
          return;
        }
      }
      finish(undefined);
      setNote("Saved on this device.");
      await refresh();
    } catch {
      setNote(
        browserOnly
          ? "Unable to save. Check browser storage."
          : "Unable to save. Retry when connected.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="trials">
      <h3>Volunteer trials</h3>
      <p>
        Compare long blinks on the same task. Only counts, timing and mode are
        saved locally.
      </p>
      <select
        aria-label="Detector"
        value={gate.mode}
        disabled={!!run || !!pending || !available}
        onChange={(e) => {
          gate.mode = e.target.value;
          gate.reset();
          setNote("Recalibrating");
        }}
      >
        {["Fixed", "Calibrated", "Recovery"].map((m) => (
          <option key={m}>{m}</option>
        ))}
      </select>
      {!available ? (
        " Choose Long Blink in settings."
      ) : run ? (
        <button onClick={stop}>Finish trial</button>
      ) : (
        !pending && (
          <button
            disabled={!gate.ready || !!gate.start}
            onClick={() => {
              start({
                time: performance.now(),
                index: gate.events.length,
                id: crypto.randomUUID(),
                source,
              });
              setNote("Recording trial. Close diagnostics to use the board.");
            }}
          >
            Start trial
          </button>
        )
      )}
      {pending && (
        <div>
          <p>
            {pending.valid} accepted · {(pending.duration / 1000).toFixed(1)}s
          </p>
          {(["attempts", "missed", "accidental"] as const).map((key) => (
            <label key={key}>
              {key}{" "}
              <input
                type="number"
                min="0"
                value={pending[key]}
                onChange={(e) =>
                  finish({ ...pending, [key]: Number(e.target.value) })
                }
              />
            </label>
          ))}
          <label>
            Task completed{" "}
            <input
              type="checkbox"
              checked={!!pending.success}
              onChange={(e) =>
                finish({ ...pending, success: Number(e.target.checked) })
              }
            />
          </label>
          <button disabled={busy} onClick={save}>
            Save trial
          </button>
          <button
            disabled={busy}
            onClick={() => {
              finish(undefined);
              setNote("Discarded");
            }}
          >
            Discard
          </button>
        </div>
      )}
      <p role="status">{note}</p>
      <h3>{source} results</h3>
      {["Fixed", "Calibrated", "Recovery"].map((mode) => {
        const list = rows.filter((t) => t.mode === mode && t.source === source);
        if (!list.length) return null;
        const sum = (key: "missed" | "duration" | "attempts" | "accidental") =>
          list.reduce((n, t) => n + t[key], 0);
        const completed = list.filter((t) => t.success);
        return (
          <p key={mode}>
            {mode} · {completed.length}/{list.length} completed ·{" "}
            {((sum("accidental") * 60000) / sum("duration")).toFixed(2)}{" "}
            accidental/min · {sum("missed")}/{sum("attempts")} missed · median{" "}
            {median(completed.map((t) => t.duration))}
          </p>
        );
      })}
      <button
        onClick={() => {
          setNote("");
          void refresh();
        }}
      >
        Refresh
      </button>{" "}
      {browserOnly ? (
        <>
          <a
            download="blinkbridge-trials.csv"
            href={
              "data:text/csv;charset=utf-8," + encodeURIComponent(csv(rows))
            }
          >
            Download CSV ↓
          </a>
          <button
            disabled={!rows.length}
            onClick={() => {
              if (
                !window.confirm(
                  "Delete all trial results saved in this browser?",
                )
              )
                return;
              try {
                clearTrials();
                setRows([]);
                setNote("Saved trials cleared.");
              } catch {
                setNote("Could not clear trial results.");
              }
            }}
          >
            Clear saved trials
          </button>
        </>
      ) : (
        <a href="/api/trials.csv">Download CSV ↓</a>
      )}
    </div>
  );
}
