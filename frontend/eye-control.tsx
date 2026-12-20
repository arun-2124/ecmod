import { FocusFilter, eyeOffset, median, project } from "./stable-gaze";
import { BothEyes } from "./both-eyes";
import { picks, insertPick } from "./quick-words";
import { ScanKeys } from "./scan-keys";
import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Camera,
  Pause,
  Play,
  Volume2,
  Delete,
  RotateCcw,
  Copy,
  Check,
  ShieldAlert,
  MousePointerClick,
  Keyboard,
  Monitor,
  Sparkles,
} from "lucide-react";
import { useFaceTracking, useCalibration } from "./tracking";
import { defaults } from "./gate";
import { Gesture } from "./gaze";
import { talk } from "./bot";
import "./eye-control.css";

const ROWS = [
  ["Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P"],
  ["A", "S", "D", "F", "G", "H", "J", "K", "L"],
  ["Z", "X", "C", "V", "B", "N", "M"],
];

const DICTIONARY = [
  "hello",
  "help",
  "water",
  "please",
  "thank",
  "you",
  "need",
  "break",
  "yes",
  "no",
  "food",
  "doctor",
  "medicine",
  "pain",
  "cold",
  "warm",
  "family",
  "call",
  "good",
  "morning",
  "night",
  "okay",
  "stop",
  "wait",
  "sorry",
  "love",
  "home",
  "window",
  "light",
  "music",
  "read",
  "sleep",
  "tired",
  "happy",
  "comfortable",
];

export function EyeControl() {
  const [scan, changeMode] = useState(true);
  const cam = useFaceTracking(useCalibration(), defaults, () => {});
  const { d, live } = cam;
  const gesture = useRef(new Gesture()).current;
  const yawHistory = useRef<{ t: number; x: number }[]>([]);
  const lastShake = useRef(0);

  const [paused, setPaused] = useState(false);
  const [dwellMs, setDwellMs] = useState(1100);
  const [dwellEnabled, setDwellEnabled] = useState(true);
  const [hoverKey, setHoverKey] = useState<string | null>(null);
  const [dwellProgress, setDwellProgress] = useState(0);
  const [draft, setDraft] = useState("");
  const [lastAction, setLastAction] = useState(
    "Hover any key or start your camera to type with your eyes.",
  );
  const [confirmSpeak, setConfirmSpeak] = useState(false);
  const [copied, setCopied] = useState(false);
  const [cursor, setCursor] = useState([50, 50]);
  const [step, setStep] = useState(0);
  const samples = useRef<number[][]>([]);
  const saved = useRef<number[][]>([]);
  const stageRef = useRef<HTMLDivElement>(null);

  const targets = [
    [50, 50],
    [10, 50],
    [90, 50],
    [50, 10],
    [50, 90],
  ];
  const lock = useRef("");
  const filter = useRef(new FocusFilter()).current;
  const blink = useRef(new BothEyes()).current;
  const focused = useRef("");
  const [winks, enableWinks] = useState(false);
  function resetFocus() {
    filter.reset();
    blink.reset();
    focused.current = "";
    setHoverKey(null);
    gesture.reset();
    yawHistory.current = [];
  }
  function recalibrate() {
    resetFocus();
    saved.current = [];
    samples.current = [];
    setStep(0);
    setCursor([50, 50]);
    lock.current = "";
    setLastAction("Follow each dot while keeping your head still");
    stageRef.current?.scrollIntoView({ block: "center" });
  }
  const mouseLock = useRef("");
  const scrollTime = useRef(-1000);
  useEffect(() => {
    const cancel = () => {
      scrollTime.current = performance.now();
      resetFocus();
      setHoverKey(null);
    };
    window.addEventListener("scroll", cancel, true);
    return () => window.removeEventListener("scroll", cancel, true);
  }, []);
  function practice(key: string) {
    if (
      !live &&
      key !== "SPEAK" &&
      mouseLock.current !== key &&
      performance.now() - scrollTime.current > 180
    )
      setHoverKey(key);
  }
  const [closed, shut] = useState(false);
  const visible = useRef(false);
  useEffect(() => {
    resetFocus();
    lock.current = "";
    gesture.reset();
    yawHistory.current = [];
    setHoverKey(null);
    setConfirmSpeak(false);
    shut(false);
    if (live && !paused) stageRef.current?.scrollIntoView({ block: "center" });
  }, [live, paused, scan, winks]);
  const currentWord = useMemo(() => {
    const parts = draft.split(/\s+/);
    return (parts[parts.length - 1] || "").toLowerCase();
  }, [draft]);

  const suggestions = useMemo(() => {
    if (!currentWord) return ["HELLO", "HELP", "WATER"];
    const matches = DICTIONARY.filter(
      (w) => w.startsWith(currentWord) && w !== currentWord,
    ).slice(0, 3);
    return matches.length
      ? matches.map((w) => w.toUpperCase())
      : ["PLEASE", "THANK", "YES"];
  }, [currentWord]);

  const undo = useRef<string[]>([]);
  const quick = useMemo(() => picks(draft, DICTIONARY), [draft]);
  function applyKey(key: string) {
    if (paused) return;
    if (key !== "SPEAK") setConfirmSpeak(false);
    if (live) lock.current = key;
    else mouseLock.current = key;
    setHoverKey(null);
    if (key === "UNDO") {
      const before = undo.current.pop();
      if (before !== undefined) setDraft(before);
      setLastAction(
        before === undefined ? "Nothing to undo" : "Last change undone",
      );
      return;
    }
    if (key !== "SPEAK" && !(!draft && (key === "BACK" || key === "CLEAR"))) {
      undo.current.push(draft);
      if (undo.current.length > 30) undo.current.shift();
    }
    if (key === "SPACE") {
      setDraft((v) => v + " ");
      setLastAction("Space added");
    } else if (key === "BACK") {
      setDraft((v) => v.slice(0, -1));
      setLastAction("Deleted last character");
    } else if (key === "CLEAR") {
      setDraft("");
      setConfirmSpeak(false);
      setLastAction("Draft cleared");
    } else if (key === "SPEAK") {
      if (!draft.trim()) return;
      if (confirmSpeak) {
        const ok = talk(draft.trim());
        setLastAction(
          ok
            ? `Speaking: "${draft.trim()}"`
            : "Voice unavailable — text ready to read.",
        );
        setConfirmSpeak(false);
      } else {
        setConfirmSpeak(true);
        setLastAction("Confirm Speak again to voice your message aloud.");
      }
    } else if (key.startsWith("WORD:")) {
      const word = key.slice(5);
      setDraft((v) => insertPick(v, word));
      setLastAction(`Inserted "${word}"`);
    } else {
      setDraft((v) => (key === "." || key === "?" ? v.trimEnd() : v) + key);
      setLastAction(`Typed "${key}"`);
    }
    setDwellProgress(0);
  }

  // Dwell-to-type timer (hands-free automatic click after hovering a key)
  useEffect(() => {
    if (scan || !dwellEnabled || !hoverKey || paused || closed) {
      setDwellProgress(0);
      return;
    }
    const start = performance.now();
    let raf = 0;
    const tick = () => {
      if (
        document.hidden ||
        (live &&
          (!visible.current ||
            performance.now() - d.stamp > 260 ||
            Math.max(d.left, d.right) > 0.3))
      ) {
        setHoverKey(null);
        setDwellProgress(0);
        return;
      }
      const pct = Math.min(1, (performance.now() - start) / dwellMs);
      setDwellProgress(pct);
      if (pct >= 1) {
        applyKey(hoverKey);
        setHoverKey(null);
        return;
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [
    hoverKey,
    scan,
    dwellEnabled,
    dwellMs,
    paused,
    closed,
    live,
    draft,
    confirmSpeak,
  ]);

  // Emergency F9 pause/resume hotkey
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "F9") {
        e.preventDefault();
        setPaused((p) => {
          const next = !p;
          setLastAction(next ? "Paused via F9" : "Resumed via F9");
          return next;
        });
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Live webcam gaze cursor + left/right wink + head-shake detection
  useEffect(() => {
    if (scan || !live || paused) return;
    const stage = stageRef.current!;
    const box = stage.getBoundingClientRect();
    visible.current =
      box.height > 0 &&
      Math.min(innerHeight, box.bottom) - Math.max(0, box.top) >
        box.height * 0.85;
    if (!visible.current || performance.now() - scrollTime.current < 220) {
      resetFocus();
      return;
    }
    const f = d.points;
    const t = d.stamp;
    if (
      document.hidden ||
      performance.now() - t > 400 ||
      !f[477] ||
      d.sample.light < 45 ||
      (d.sample.quality < 0.7 && blink.start < 0) ||
      (d.sample.issue && Math.max(d.left, d.right) < 0.3 && blink.start < 0)
    ) {
      resetFocus();
      setHoverKey(null);
      shut(true);
      samples.current = [];
      setLastAction("Tracking paused · center your face in even light");
      return;
    }

    // Head-shake detector (nose tip X relative to face center)
    const nose = f[1];
    shut(Math.max(d.left, d.right) > 0.3);
    if (winks && nose && step === 5) {
      const hist = yawHistory.current;
      hist.push({
        t,
        x:
          (nose.x - (f[33].x + f[263].x) / 2) /
          Math.max(0.01, f[263].x - f[33].x),
      });
      while (hist.length && t - hist[0].t > 1200) hist.shift();
      if (hist.length > 8 && t - lastShake.current > 2200) {
        const xs = hist.map((p) => p.x);
        const span = Math.max(...xs) - Math.min(...xs);
        if (
          span > 0.24 &&
          Math.min(...xs) < -0.1 &&
          Math.max(...xs) > 0.1 &&
          Math.abs(xs.at(-1)!) < 0.06
        ) {
          lastShake.current = t;
          hist.length = 0;
          setConfirmSpeak(false);
          setDraft((v) => {
            const next = v.trim().split(/\s+/).slice(0, -1).join(" ");
            return next ? next + " " : "";
          });
          setLastAction(
            "Head shake detected · undid last word (safe tab/undo action)",
          );
        }
      }
    }

    if (step === 5 && !winks && blink.feed(t, d.left, d.right)) {
      if (focused.current && !lock.current) applyKey(focused.current);
      resetFocus();
      return;
    }
    const event =
      winks && step === 5 ? gesture.update(t, d.left, d.right) : null;
    if (event === "left") {
      if (focused.current && !lock.current) applyKey(focused.current);
      else setLastAction("Left eye wink · Left Click");
      return;
    }
    if (event === "right") {
      applyKey("BACK");
      setLastAction("Right eye wink · Right Click / Backspace");
      return;
    }
    if (event === "double") {
      setConfirmSpeak((c) => !c);
      setLastAction("Double blink · Toggled Speak confirm");
      return;
    }

    if (Math.max(d.left, d.right) > 0.3) return;
    const [x, y] = eyeOffset(f, d.video.videoWidth / d.video.videoHeight);
    if (!Number.isFinite(x + y)) {
      resetFocus();
      return;
    }
    if (step < 5) {
      samples.current.push([x, y]);
      setLastAction(`Calibrating gaze · hold point ${step + 1}/5`);
      if (samples.current.length >= 28) {
        const recent = samples.current.slice(10);
        const center = median(recent);
        samples.current = [];
        if (
          recent.filter(
            ([x, y]) => Math.hypot(x - center[0], y - center[1]) < 0.022,
          ).length < 13
        ) {
          setLastAction("Hold still and keep looking at this dot");
          return;
        }
        saved.current.push(center);
        if (step === 4) {
          if (!project(saved.current, center)) {
            saved.current = [];
            setStep(0);
            setLastAction("Try again · look directly at each dot");
            return;
          }
          setLastAction("Ready · look away between repeated letters");
        }
        setStep((s) => s + 1);
      }
      return;
    }
    const mapped = project(saved.current, [x, y]);
    if (!mapped) return;
    const pos = filter.move(mapped, t);
    if (!pos) {
      setHoverKey(null);
      return;
    }
    setCursor(pos);
    const px = box.left + (box.width * pos[0]) / 100,
      py = box.top + (box.height * pos[1]) / 100;
    let id =
      document.elementFromPoint(px, py)?.closest<HTMLElement>("[data-eye]")
        ?.dataset.eye || "";
    const old = Array.from(
      stage.querySelectorAll<HTMLElement>("[data-eye]"),
    ).find((el) => el.dataset.eye === focused.current);
    if (old) {
      const rect = old.getBoundingClientRect();
      if (
        px >= rect.left - 5 &&
        px <= rect.right + 5 &&
        py >= rect.top - 5 &&
        py <= rect.bottom + 5
      )
        id = focused.current;
    }
    const stable = filter.focus(id, t);
    if (lock.current && stable && stable !== lock.current) lock.current = "";
    focused.current = stable;
    setHoverKey(stable && !lock.current ? stable : null);
  }, [live, d.stamp, paused, Math.floor(performance.now() / 300)]);

  async function copyDraft() {
    if (!draft.trim()) return;
    try {
      await navigator.clipboard.writeText(draft.trim());
    } catch {
      setLastAction("Clipboard unavailable");
      return;
    }
    setCopied(true);
    setLastAction("Copied draft to clipboard");
    window.setTimeout(() => setCopied(false), 1600);
  }

  return (
    <section
      id="control"
      className="eyeCtrlSection"
      aria-label="Eye Control and Eye-Typing Keyboard"
    >
      <div className="ecHeader">
        <div>
          <div className="meta">
            <Sparkles size={13} />
            HANDS-FREE ASSISTIVE ACCESSIBILITY
          </div>
          <h2>
            EYE <span>CONTROL.</span>
          </h2>
          <p>
            {scan ? (
              "Pick a whole phrase from the top row or start spelling for suggestions. Close both eyes for 0.7 seconds and reopen to choose the orange row, then the orange key."
            ) : (
              <>
                Designed for users who cannot use a keyboard or mouse. Move with
                your eyes. Follow five dots, then hold your gaze on a key or
                close both eyes for 0.7 seconds to select. Look at another key
                before repeating.
              </>
            )}
          </p>
        </div>

        <div className="ecControls">
          <a className="ecBtn" href="?mode=keyboard-test">Keyboard test &nearr;</a>
          <div className="scanModes">
            {[true, false].map((v) => (
              <button
                type="button"
                key={String(v)}
                aria-pressed={v === scan}
                onClick={() => {
                  if (v === scan) return;
                  setHoverKey(null);
                  saved.current = [];
                  samples.current = [];
                  setStep(0);
                  setLastAction(
                    v
                      ? "Select a row, then a letter."
                      : "Follow the dots with your eyes.",
                  );
                  changeMode(v);
                }}
              >
                {v ? "Two-eye scan" : "Gaze typing"}
              </button>
            ))}
          </div>
          <button
            type="button"
            className="ecBtn ecPrimary"
            disabled={cam.loading}
            onClick={() => {
              saved.current = [];
              samples.current = [];
              setStep(0);
              live ? cam.stop() : cam.camera();
            }}
          >
            <Camera size={16} />
            {live
              ? "Stop camera"
              : cam.loading
                ? "Connecting…"
                : "Start eye camera"}
          </button>
          <button
            type="button"
            className="ecBtn"
            onClick={() => {
              setPaused((p) => !p);
              setLastAction(
                !paused ? "Input paused (F9 to resume)" : "Input resumed",
              );
            }}
          >
            {paused ? <Play size={15} /> : <Pause size={15} />}
            {paused ? "Resume (F9)" : "Pause (F9)"}
          </button>
          {!scan && (
            <>
              {live && (
                <button className="ecBtn" onClick={recalibrate}>
                  Recalibrate
                </button>
              )}
              <button
                className="ecBtn"
                aria-pressed={winks}
                onClick={() => enableWinks(!winks)}
              >
                Winks: {winks ? "On" : "Off"}
              </button>
              <button
                type="button"
                className={"ecBtn " + (dwellEnabled ? "ecToggleOn" : "")}
                onClick={() => setDwellEnabled((v) => !v)}
              >
                <MousePointerClick size={15} />
                Dwell:{" "}
                {dwellEnabled ? `${(dwellMs / 1000).toFixed(1)}s` : "Off"}
              </button>
              <select
                aria-label="Dwell speed"
                className="ecSelect"
                value={dwellMs}
                onChange={(e) => setDwellMs(Number(e.target.value))}
              >
                <option value={800}>Fast (0.8s)</option>
                <option value={1100}>Normal (1.1s)</option>
                <option value={1700}>Calm (1.7s)</option>
              </select>
            </>
          )}
        </div>
      </div>

      {/* GESTURE MAP STRIP */}
      {!scan && (
        <div className="ecGestureStrip">
          <span>
            <b>Pupil / Gaze</b> Move pointer
          </span>
          <span>
            <b>Focus</b> Hold steady to select
          </span>
          <span>
            <b>Delete</b> Removes one letter
          </span>
          <span>
            {winks
              ? "Left wink selects � Right wink deletes � Shake to undo"
              : "Both eyes � Hold 0.7s to select"}
          </span>
          <span>
            <b>F9</b> Emergency pause
          </span>
        </div>
      )}
      {/* LIVE EYE-TYPING DRAFT BAR */}
      <div className="ecDraftCard">
        <div className="ecDraftLeft">
          <small>
            <Keyboard size={12} /> EYE-TYPING OUTPUT
          </small>
          <div className="ecDraftValue">
            {draft || (
              <span className="ecPlaceholder">
                {scan
                  ? "Your message appears here..."
                  : "Look or dwell on letters below to type a sentence..."}
              </span>
            )}
            {!paused && <i className="ecCaret" />}
          </div>
          <span className="ecStatus">
            {cam.error ||
              (scan && lastAction.startsWith("Hover")
                ? "Try a row below or start your camera."
                : lastAction)}
          </span>
        </div>
        <div className="ecDraftActions">
          <button
            type="button"
            className="ecBtn"
            onClick={copyDraft}
            disabled={!draft.trim()}
          >
            {copied ? <Check size={15} /> : <Copy size={15} />}
            {copied ? "Copied" : "Copy"}
          </button>
          <button
            type="button"
            className="ecBtn"
            onClick={() => applyKey("BACK")}
            disabled={!draft}
          >
            <Delete size={15} /> Backspace
          </button>
          <button
            type="button"
            className="ecBtn"
            onClick={() => applyKey("CLEAR")}
            disabled={!draft}
          >
            <RotateCcw size={15} /> Clear
          </button>
          <button
            type="button"
            className="ecBtn ecPrimary"
            disabled={!draft.trim()}
            onClick={() => applyKey("SPEAK")}
          >
            <Volume2 size={15} /> {confirmSpeak ? "Confirm Speak" : "Speak"}
          </button>
        </div>
      </div>

      {/* WORD SUGGESTIONS */}
      <div ref={stageRef} style={{ position: "relative" }}>
        {scan ? (
          <ScanKeys
            quick={quick}
            cam={cam}
            paused={paused}
            apply={applyKey}
            confirm={confirmSpeak}
          />
        ) : (
          <>
            <div className="ecSuggestions">
              <small>SUGGESTIONS</small>
              {suggestions.map((word) => {
                const keyId = `WORD:${word}`;
                return (
                  <button
                    key={word}
                    type="button"
                    className={
                      "ecSugBtn " + (hoverKey === keyId ? "isDwell" : "")
                    }
                    data-eye={keyId}
                    onPointerMove={() => practice(keyId)}
                    onPointerLeave={() => {
                      if (!live) {
                        mouseLock.current = "";
                        setHoverKey(null);
                      }
                    }}
                    onClick={() => applyKey(keyId)}
                  >
                    {word}
                    {hoverKey === keyId && dwellEnabled && (
                      <span
                        className="ecDwellBar"
                        style={{ width: `${dwellProgress * 100}%` }}
                      />
                    )}
                  </button>
                );
              })}
            </div>

            {/* DWELL & WINK ON-SCREEN KEYBOARD */}
            <div
              className={"ecKeyboard " + (paused ? "isPaused" : "")}

              onPointerMove={(e) => {
                if (!live && stageRef.current) {
                  const r = stageRef.current.getBoundingClientRect();
                  setCursor([
                    ((e.clientX - r.left) * 100) / r.width,
                    ((e.clientY - r.top) * 100) / r.height,
                  ]);
                }
              }}
            >
              {ROWS.map((row, ri) => (
                <div className="ecKeyRow" key={ri}>
                  {row.map((letter) => (
                    <button
                      key={letter}
                      type="button"
                      className={
                        "ecKey " + (hoverKey === letter ? "isDwell" : "")
                      }
                      data-eye={letter}
                      onPointerMove={() => practice(letter)}
                      onPointerLeave={() => {
                        if (!live) {
                          mouseLock.current = "";
                          setHoverKey(null);
                        }
                      }}
                      onClick={() => applyKey(letter)}
                    >
                      {letter}
                      {hoverKey === letter && dwellEnabled && (
                        <span
                          className="ecDwellBar"
                          style={{ width: `${dwellProgress * 100}%` }}
                        />
                      )}
                    </button>
                  ))}
                </div>
              ))}
              <div className="ecKeyRow ecBottomRow">
                <button
                  type="button"
                  className={
                    "ecKey ecWide " + (hoverKey === "SPACE" ? "isDwell" : "")
                  }
                  data-eye={"SPACE"}
                  onPointerMove={() => practice("SPACE")}
                  onPointerLeave={() => {
                    if (!live) {
                      mouseLock.current = "";
                      setHoverKey(null);
                    }
                  }}
                  onClick={() => applyKey("SPACE")}
                >
                  SPACE
                  {hoverKey === "SPACE" && dwellEnabled && (
                    <span
                      className="ecDwellBar"
                      style={{ width: `${dwellProgress * 100}%` }}
                    />
                  )}
                </button>
                <button
                  type="button"
                  className={
                    "ecKey ecMed " + (hoverKey === "BACK" ? "isDwell" : "")
                  }
                  data-eye={"BACK"}
                  onPointerMove={() => practice("BACK")}
                  onPointerLeave={() => {
                    if (!live) {
                      mouseLock.current = "";
                      setHoverKey(null);
                    }
                  }}
                  onClick={() => applyKey("BACK")}
                >
                  DELETE
                  {hoverKey === "BACK" && dwellEnabled && (
                    <span
                      className="ecDwellBar"
                      style={{ width: `${dwellProgress * 100}%` }}
                    />
                  )}
                </button>
                <button
                  type="button"
                  className={
                    "ecKey ecMed ecSpeakKey " +
                    (hoverKey === "SPEAK" ? "isDwell" : "")
                  }
                  data-eye={"SPEAK"}
                  onPointerMove={() => practice("SPEAK")}
                  onPointerLeave={() => {
                    if (!live) {
                      mouseLock.current = "";
                      setHoverKey(null);
                    }
                  }}
                  onClick={() => applyKey("SPEAK")}
                >
                  {confirmSpeak ? "CONFIRM" : "SPEAK"}
                  {hoverKey === "SPEAK" && dwellEnabled && (
                    <span
                      className="ecDwellBar"
                      style={{ width: `${dwellProgress * 100}%` }}
                    />
                  )}
                </button>
              </div>
            </div>

            {/* FULL WINDOWS OS CONTROL COMPANION CARD */}
            {live && !paused && (
              <i
                className="ecGazeDot"
                style={{
                  pointerEvents: "none",
                  zIndex: 9,
                  left: (targets[step] || cursor)[0] + "%",
                  top: (targets[step] || cursor)[1] + "%",
                }}
              />
            )}
          </>
        )}{" "}
      </div>
      <div className="ecDesktopCard">
        <div className="ecDesktopIcon">
          <Monitor size={24} />
        </div>
        <div className="ecDesktopCopy">
          <b>Windows desktop companion</b>
          <p>
            Browsers sandbox OS mouse control for security. Run the included
            Python companion in <code>desktop_companion/eye_control.py</code>{" "}
            for Windows cursor movement, two-eye clicks, optional winks and two
            confirmed head shakes for browser <code>Ctrl+W</code> tab close
            (defaults to safe <code>--dry-run</code>).
          </p>
        </div>
        <div className="ecDesktopCmd">
          <ShieldAlert size={14} />
          <code>python desktop_companion/eye_control.py --dry-run</code>
        </div>
      </div>
    </section>
  );
}
