import React, { useEffect, useRef, useState } from "react";
import {
  Camera,
  Maximize,
  Minimize,
  RotateCcw,
  ArrowRight,
} from "lucide-react";
import { useCalibration, useFaceTracking } from "./tracking";
import { defaults } from "./gate";
import { BothEyes } from "./both-eyes";
import { FocusFilter, eyeOffset, median } from "./stable-gaze";
import { dots, fitScreen } from "./screen-fit";
import "./keyboard-practice.css";

const tasks = ["HI", "HELLO", "I NEED WATER", ""];
const keys = [..."ABCDEFGHIJKLMNOPQRSTUVWXYZ", "Space", "Delete", ".", "?"];
export function KeyboardPractice() {
  const cam = useFaceTracking(useCalibration(), defaults, () => {});
  const { d, live, loading } = cam;
  const [task, setTask] = useState(0),
    [draft, type] = useState(""),
    [score, count] = useState([0, 0, 0]);
  const goal = tasks[task],
    done = !!goal && goal === draft;
  const [paused, pause] = useState(false),
    [full, expand] = useState(false);
  const [step, setStep] = useState(0),
    [message, say] = useState(""),
    [focus, light] = useState(""),
    [pointer, move] = useState<number[] | null>(null);
  const s = useRef({
    points: [] as number[][],
    batch: [] as number[][],
    start: 0,
    last: 0,
    blink: new BothEyes(),
    filter: new FocusFilter(),
    locked: "",
    fit: null as ReturnType<typeof fitScreen>,
  }).current;
  function interrupt() {
    s.start = 0;
    s.batch = [];
    s.blink.reset();
    s.filter.reset();
    s.locked = "";
    light("");
    move(null);
  }
  function reset(n = task) {
    interrupt();
    setTask(n);
    type("");
    count([0, 0, 0]);
    say("");
  }
  function calibrate() {
    interrupt();
    s.points = [];
    s.fit = null;
    setStep(0);
    pause(false);
    say("");
  }
  function enter(k: string) {
    if (!k || paused || done || loading) return;
    if (k === "Delete") {
      if (draft) {
        type(draft.slice(0, -1));
        count([score[0], score[1], score[2] + 1]);
      }
      return;
    }
    const next = draft + (k === "Space" ? " " : k);
    count([score[0] + Number(goal.startsWith(next)), score[1] + 1, score[2]]);
    type(next);
  }
  useEffect(() => {
    const resize = () => {
      expand(!!document.fullscreenElement);
      if (live) calibrate();
    };
    const key = (e: KeyboardEvent) => {
      if (e.repeat || e.ctrlKey || e.altKey || e.metaKey) return;
      switch (e.key.toLowerCase()) {
        case "f9":
          interrupt();
          pause(!paused);
          break;
        case "r":
          if (live) calibrate();
          break;
        case "t":
          reset();
          break;
        case "n":
          reset((task + 1) % tasks.length);
          break;
        case "escape":
          if (live) {
            cam.stop();
            calibrate();
          }
          break;
      }
    };
    const hide = () => {
      if (document.hidden) interrupt();
    };
    window.addEventListener("keydown", key);
    window.addEventListener("resize", resize);
    document.addEventListener("fullscreenchange", resize);
    document.addEventListener("visibilitychange", hide);
    return () => {
      window.removeEventListener("keydown", key);
      window.removeEventListener("resize", resize);
      document.removeEventListener("fullscreenchange", resize);
      document.removeEventListener("visibilitychange", hide);
    };
  }, [live, paused, task]);
  useEffect(() => {
    if (!live || paused || document.hidden || step === -1 || done) return;
    const t = d.stamp;
    if (performance.now() - t > 260 || !d.points[477] || d.sample.issue) {
      interrupt();
      say(d.sample.issue || "Tracking paused. Face the camera.");
      return;
    }
    if (s.last === t) return;
    if (t - s.last > 260) interrupt();
    s.last = t;
    const p = eyeOffset(d.points, d.video.videoWidth / d.video.videoHeight);
    if (!Number.isFinite(p[0] + p[1])) {
      interrupt();
      return;
    }
    if (!s.fit) {
      if (Math.max(d.left, d.right) > 0.35) {
        s.batch = [];
        return;
      }
      if (!s.start) s.start = t;
      say("Keep your head still and look at the dot");
      if (t - s.start < 650) return;
      s.batch.push(p);
      if (s.batch.length < 18) return;
      const center = median(s.batch);
      if (
        s.batch.filter(
          (q) => Math.hypot(q[0] - center[0], q[1] - center[1]) < 0.025,
        ).length >= 14
      )
        s.points.push(center);
      s.batch = [];
      s.start = 0;
      if (s.points.length === dots.length) {
        s.fit = fitScreen(s.points, innerWidth, innerHeight);
        if (!s.fit?.ok) {
          setStep(-1);
          say(
            s.fit
              ? "Median error " +
                  Math.round(s.fit.median) +
                  " px. Try again with your head still."
              : "Insufficient eye movement. Follow each dot.",
          );
          return;
        }
        say("");
      }
      setStep(s.points.length);
      return;
    }
    const before = s.blink.start;
    const hit = s.blink.feed(t, d.left, d.right);
    if (before < 0 && s.blink.start >= 0) s.locked = focus;
    if (before >= 0 && s.blink.start < 0) {
      if (hit) enter(s.locked);
      interrupt();
      say("");
      return;
    }
    if (s.blink.start >= 0) {
      say(
        t - s.blink.start >= 550 ? "Reopen to select" : "Keep both eyes closed",
      );
      return;
    }
    if (!s.blink.ready || Math.max(d.left, d.right) > 0.34) {
      say("Open both eyes");
      return;
    }
    const pos = s.filter.move(
      s.fit.project(p).map((v) => Math.min(100, Math.max(0, v * 100))),
      t,
    );
    if (!pos) return;
    const x = (innerWidth * pos[0]) / 100,
      y = (innerHeight * pos[1]) / 100;
    move([x, y]);
    const candidate =
      document.elementFromPoint(x, y)?.closest<HTMLElement>("[data-practice]")
        ?.dataset.practice || "";
    const stable = s.filter.focus(candidate, t);
    light(stable && t - s.filter.since >= 250 ? stable : "");
    say("");
  }, [live, paused, d.stamp, Math.floor(performance.now() / 300), done]);
  const calibrating = live && step < 13;
  return (
    <main className="practicePage">
      <nav>
        <a href="/#control">↙ BlinkBridge</a>
        <button
          disabled={loading}
          className="startPractice"
          onClick={() => {
            calibrate();
            if (live) cam.stop();
            else {
              reset();
              cam.camera();
            }
          }}
        >
          <Camera size={17} />
          {live ? "Stop camera" : loading ? "Connecting…" : "Start eye test"}
        </button>
        {live && <button onClick={calibrate}>Recalibrate</button>}
        <button
          onClick={() => {
            interrupt();
            pause(!paused);
          }}
        >
          {paused ? "Resume" : "Pause"}
        </button>
        <button
          aria-label="Toggle fullscreen"
          onClick={async () => {
            try {
              if (document.fullscreenElement) await document.exitFullscreen();
              else await document.documentElement.requestFullscreen();
            } catch {
              say("Fullscreen unavailable. Use the current window.");
            }
          }}
        >
          {full ? <Minimize size={18} /> : <Maximize size={18} />}
        </button>
      </nav>
      {calibrating ? (
        <section className="practiceCal">
          {step < 0 ? (
            <h1>Try calibration again</h1>
          ) : (
            <>
              <b>
                {step < 9 ? "Calibrate" : "Check accuracy"} · {step + 1} / 13
              </b>
              <i
                style={{
                  left: dots[step][0] * 100 + "%",
                  top: dots[step][1] * 100 + "%",
                }}
              />
            </>
          )}
          <p>{paused ? "Paused" : message}</p>
        </section>
      ) : (
        <>
          <header>
            <div>
              <small>KEYBOARD TEST　/　{task + 1} OF 4</small>
              <h1>{goal ? "Type " + goal : "Free typing"}</h1>
            </div>
            <div className="practiceScore">
              {goal
                ? score[0] + " / " + score[1] + " correct"
                : score[1] + " entries"}
              　·　{score[2]} deletes
              {live && s.fit && (
                <small>Median error {Math.round(s.fit.median)} px</small>
              )}
            </div>
          </header>
          <div className="practiceOutput" aria-live="polite">
            {draft.slice(-35) || "Your text appears here"}
            <i />
          </div>
          <div className="practiceHint">
            {paused
              ? "Paused · Press F9 to resume"
              : done
                ? "Complete! Choose Next to continue."
                : cam.error ||
                  message ||
                  (live
                    ? "Look at a key until it turns orange. Close both eyes for 0.7 seconds and reopen."
                    : "Click keys to practise, or start the eye test and follow 13 dots.")}
          </div>
          <section className="practiceKeys">
            {keys.map((k) => (
              <button
                key={k}
                data-practice={k}
                className={focus === k ? "focused" : ""}
                disabled={done || paused || loading}
                onClick={() => enter(k)}
              >
                {k}
              </button>
            ))}
          </section>
          {pointer && live && !paused && !done && (
            <i
              className="practicePointer"
              style={{ left: pointer[0], top: pointer[1] }}
            />
          )}
          <footer>
            <button onClick={() => reset()}>
              <RotateCcw size={16} /> Try again
            </button>
            <span>Practice only · Typing stays on this page</span>
            <button
              className="startPractice"
              onClick={() => reset((task + 1) % 4)}
            >
              Next <ArrowRight size={17} />
            </button>
          </footer>
        </>
      )}
    </main>
  );
}
