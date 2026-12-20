import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Camera, MousePointer2, ShieldCheck } from "lucide-react";
import { useCalibration, useFaceTracking } from "./tracking";
import { defaults } from "./gate";
import { dots, fitScreen } from "./screen-fit";
import { median, eyeOffset } from "./stable-gaze";
import "./quick-training.css";
import { talk } from "./bot";
import { complete, suggestions } from "./quick-words";

const choices = ["Yes", "I need water", "Undo", "Confirm"];
const sequence = [0, 2, 1, 3];
const speeds = [800, 1200, 1800];
const key = "blinkbridge.quickPractice.dwell";
type Mode = "camera" | "demo";
type Phase = "setup" | "practice" | "retry" | "done";

export function QuickBoard() {
  const [mode, open] = useState<Mode | null>(null);
  const [delay, change] = useState(() => {
    try {
      const saved = Number(localStorage.getItem(key));
      if (speeds.includes(saved)) return saved;
    } catch {}
    return 1200;
  });
  return (
    <>
      <section
        id="guide"
        className="quickBoardSection"
        aria-label="How it works"
      >
        <div className="qbHead">
          <div>
            <div className="meta">GAZE SETUP / GUIDED PRACTICE</div>
            <h2>
              HOW IT <span>WORKS.</span>
            </h2>
            <p>
              Learn to choose a message with your eyes. Practice is silent and
              stays on this device.
            </p>
          </div>
        </div>
        <div
          className="qbGridWrap qtSteps"
          style={
            {
              "--pip-desktop": "50%",
              "--pip-tablet": "50%",
            } as React.CSSProperties
          }
        >
          <div className="qbPeekPip" aria-hidden="true">
            <img src="/pip-wave.png" alt="" />
          </div>
          <div className="qbPeekPaws" aria-hidden="true">
            <span className="qbPaw" />
            <span className="qbPaw" />
          </div>
          <div className="qbGrid">
            <article>
              <small>01 / POSITION</small>
              <h3>Face the camera</h3>Rest your head comfortably. Light your
              face evenly and keep both eyes in view.
            </article>
            <article>
              <small>02 / CALIBRATE</small>
              <h3>Follow the dot</h3>Look at nine dots, one at a time. Four more
              dots check where your gaze lands.
            </article>
            <article>
              <small>03 / PRACTICE</small>
              <h3>Choose a message</h3>Rest your gaze on the requested card
              until it fills. Try Undo, then confirm a new phrase.
            </article>
          </div>
        </div>
        <div className="qtConfig">
          <fieldset>
            <legend>How long should you look to select?</legend>
            {speeds.map((ms) => (
              <button
                key={ms}
                className="qbBtn"
                aria-pressed={delay === ms}
                onClick={() => {
                  change(ms);
                  try {
                    localStorage.setItem(key, String(ms));
                  } catch {}
                }}
              >
                {ms / 1000} s
              </button>
            ))}
          </fieldset>
          <div className="qbTopActions">
            <button className="qbBtn qbConfirm" onClick={() => open("camera")}>
              <Camera size={18} />
              Start calibration
            </button>
            <button className="qbBtn" onClick={() => open("demo")}>
              <MousePointer2 size={18} />
              Practice without camera
            </button>
          </div>
        </div>
        <p className="qtPrivacy">
          <ShieldCheck size={18} />
          Only the selection time is remembered here. Gaze calibration ends when
          you close training.
        </p>
        {mode &&
          createPortal(
            <Session mode={mode} delay={delay} exit={() => open(null)} />,
            document.body,
          )}
      </section>
      <PhraseShelf />
    </>
  );
}

function Session({
  mode,
  delay,
  exit,
}: {
  mode: Mode;
  delay: number;
  exit: () => void;
}) {
  const cam = useFaceTracking(useCalibration(), defaults, () => {});
  const { d, live, loading, error } = cam;
  const [demo, setDemo] = useState(mode === "demo");
  const [phase, setPhase] = useState<Phase>(demo ? "practice" : "setup");
  const [paused, pause] = useState(false);
  const [step, setStep] = useState(0);
  const [point, setPoint] = useState(0);
  const [hint, say] = useState("");
  const [focus, highlight] = useState(-1);
  const [progress, fill] = useState(0);
  const [misses, count] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);
  const s = useRef({
    points: [] as number[][],
    batch: [] as number[][],
    history: [] as number[][],
    fit: null as ReturnType<typeof fitScreen>,
    last: 0,
    since: 0,
    target: -1,
    locked: -1,
  }).current;

  function clearHold() {
    s.batch = [];
    s.history = [];
    s.since = 0;
    s.target = -1;
    fill(0);
    highlight(-1);
  }
  function reset(camera: boolean) {
    clearHold();
    s.points = [];
    s.fit = null;
    s.locked = -1;
    s.last = 0;
    setPoint(0);
    setStep(0);
    count(0);
    say("");
    pause(false);
    setPhase(camera ? "setup" : "practice");
  }
  async function start() {
    const el = dialog.current;
    await cam.camera();
    if (!el?.open) cam.stop();
  }
  useEffect(() => {
    const el = dialog.current!;
    el.showModal();
    if (!demo) void start();
    const hide = () => {
      if (document.hidden) {
        clearHold();
        pause(true);
      }
    };
    const resize = () => {
      if (d.video.srcObject) reset(true);
    };
    document.addEventListener("visibilitychange", hide);
    window.addEventListener("resize", resize);
    return () => {
      window.removeEventListener("resize", resize);
      document.removeEventListener("visibilitychange", hide);
      el.close();
      cam.stop();
    };
  }, []);

  function pick(i: number) {
    if (phase !== "practice" || paused || document.hidden) return;
    clearHold();
    s.locked = i;
    if (i !== sequence[step]) {
      count((v) => v + 1);
      say("Try again. Your draft is unchanged.");
      return;
    }
    say("");
    if (step === sequence.length - 1) {
      setPhase("done");
      cam.stop();
    } else setStep(step + 1);
  }

  useEffect(() => {
    if (
      !live ||
      demo ||
      paused ||
      document.hidden ||
      phase === "done" ||
      phase === "retry"
    )
      return;
    const t = d.stamp;
    const issue = d.sample.issue;
    if (
      performance.now() - t > 260 ||
      !d.points[477] ||
      issue ||
      Math.max(d.left, d.right) > 0.35
    ) {
      clearHold();
      say(issue || "Tracking paused. Face the camera with both eyes open.");
      return;
    }
    if (t === s.last) return;
    if (
      hint &&
      !hint.startsWith("Try again") &&
      !hint.startsWith("Keep looking")
    )
      say("");
    if (t - s.last > 260) clearHold();
    s.last = t;
    const p = eyeOffset(d.points, d.video.videoWidth / d.video.videoHeight);
    if (!Number.isFinite(p[0] + p[1])) {
      clearHold();
      return;
    }
    if (!s.fit) {
      if (!s.since) s.since = t;
      if (t - s.since < 600) return;
      s.batch.push(p);
      fill(s.batch.length / 18);
      if (s.batch.length < 18) return;
      const center = median(s.batch);
      const stable = s.batch.filter(
        (q) => Math.hypot(q[0] - center[0], q[1] - center[1]) < 0.025,
      );
      clearHold();
      if (stable.length < 14) {
        say("Keep looking at this dot. Hold your head steady.");
        return;
      }
      say("");
      s.points.push(center);
      if (s.points.length < dots.length) {
        setPoint(s.points.length);
        return;
      }
      const fit = fitScreen(s.points, innerWidth, innerHeight);
      if (!fit?.ok) {
        setPhase("retry");
        cam.stop();
        return;
      }
      s.fit = fit;
      setPhase("practice");
      return;
    }
    s.history.push(p);
    if (s.history.length > 5) s.history.shift();
    if (s.history.length < 5) return;
    const [x, y] = s.fit.project(median(s.history));
    const i = choices.findIndex((_, idx) => {
      const rect = dialog
        .current!.querySelectorAll(".qtTarget")
        [idx]?.getBoundingClientRect();
      return (
        rect &&
        x * innerWidth >= rect.left &&
        x * innerWidth <= rect.right &&
        y * innerHeight >= rect.top &&
        y * innerHeight <= rect.bottom
      );
    });
    if (i < 0 || i === s.locked) {
      if (i < 0) s.locked = -1;
      s.since = 0;
      s.target = -1;
      highlight(-1);
      fill(0);
      return;
    }
    s.locked = -1;
    if (s.target !== i) {
      s.target = i;
      s.since = t;
      highlight(i);
      fill(0);
      say("");
      return;
    }
    fill(Math.min(1, (t - s.since) / delay));
    if (t - s.since >= delay) pick(i);
  });

  useEffect(() => {
    if (!demo || paused || focus < 0 || phase !== "practice") return;
    const start = performance.now();
    const id = setInterval(() => {
      const elapsed = performance.now() - start;
      fill(Math.min(1, elapsed / delay));
      if (elapsed >= delay) pick(focus);
    }, 40);
    return () => clearInterval(id);
  }, [demo, paused, focus, phase, delay, step]);

  const draft = ["Empty", "Yes", "Empty", "I need water"][step];
  return (
    <dialog
      ref={dialog}
      className="qtSession"
      aria-label="Gaze training"
      onCancel={exit}
    >
      <header>
        <strong>
          {demo
            ? "Camera-free practice"
            : live
              ? "Camera on"
              : loading
                ? "Starting camera…"
                : "Camera off"}
        </strong>
        {(live || demo) && phase !== "done" && (
          <button
            onClick={() => {
              clearHold();
              pause(!paused);
            }}
          >
            {paused ? "Resume" : "Pause"}
          </button>
        )}
        <button onClick={exit}>Exit</button>
      </header>
      {paused ? (
        <div className="qtCenter">
          <h2>Practice paused</h2>
          <p>Resume when you’re comfortable.</p>
        </div>
      ) : phase === "done" ? (
        <div className="qtCenter">
          <h2>Training complete</h2>
          <p>4 steps completed · {misses} retries</p>
          <p>You confirmed “I need water” silently. No message was sent.</p>
          <button
            onClick={() => {
              reset(!demo);
              if (!demo) void start();
            }}
          >
            Train again
          </button>{" "}
          <button onClick={exit}>Finish</button>
        </div>
      ) : phase === "retry" || (error && !demo && !loading) ? (
        <div className="qtCenter" role="alert">
          <h2>{error ? "Camera unavailable" : "Let’s try again"}</h2>
          <p>
            {error ||
              "The gaze check missed its targets. Adjust your lighting and sit comfortably before retrying."}
          </p>
          <button
            onClick={() => {
              reset(true);
              void start();
            }}
          >
            Retry camera
          </button>{" "}
          <button
            onClick={() => {
              cam.stop();
              setDemo(true);
              reset(false);
            }}
          >
            Practice without camera
          </button>
        </div>
      ) : phase === "setup" ? (
        <>
          {live && (
            <div
              className="qtDot"
              style={{
                left: dots[point][0] * 100 + "%",
                top: dots[point][1] * 100 + "%",
                background: `conic-gradient(#ff7100 ${progress * 360}deg, white 0)`,
              }}
            />
          )}
          <div
            className="qtInstructions"
            role="status"
            style={{ top: dots[point][1] === 0.5 ? "72%" : "50%" }}
          >
            <strong>
              {!live
                ? "Allow camera access to begin"
                : point < 9
                  ? `Calibration · ${point + 1} / 9`
                  : `Accuracy check · ${point - 8} / 4`}
            </strong>
            <div>{hint || "Look at the orange dot until it moves."}</div>
          </div>
        </>
      ) : (
        <>
          <div className="qtInstructions" role="status">
            <strong>
              {step + 1} / 4 · {demo ? "Choose" : "Look at"} “
              {choices[sequence[step]]}”
            </strong>
            <div>
              {hint ||
                (demo
                  ? "Hover, tap or use Tab and Enter."
                  : `Hold your gaze for ${delay / 1000} s.`)}{" "}
              Draft: {draft}
            </div>
          </div>
          {choices.map((label, i) => (
            <button
              key={label}
              className="qtTarget"
              style={{
                left: i % 2 ? "75%" : "25%",
                top: i < 2 ? "25%" : "75%",
              }}
              data-goal={i === sequence[step]}
              data-focus={focus === i}
              onPointerEnter={(e) => {
                if (demo && e.pointerType === "mouse") {
                  highlight(i);
                  fill(0);
                }
              }}
              onPointerLeave={() => {
                if (demo) clearHold();
              }}
              onClick={() => {
                if (demo) pick(i);
              }}
              aria-disabled={!demo}
            >
              {label}
              <span
                style={{ width: (focus === i ? progress * 100 : 0) + "%" }}
              />
            </button>
          ))}
          {!demo && (
            <button className="qtReset" onClick={() => reset(true)}>
              Recalibrate
            </button>
          )}
        </>
      )}
    </dialog>
  );
}

const presets = [
  ["Yes", "ஆம்"],
  ["No", "இல்லை"],
  ["Thank you", "நன்றி"],
  ["I need water", "எனக்கு தண்ணீர் வேண்டும்"],
  ["Please help me", "தயவுசெய்து எனக்கு உதவுங்கள்"],
  ["I need a break", "எனக்கு ஓய்வு வேண்டும்"],
];
const phraseKey = "blinkbridge.personalPhrases.v1";
function PhraseShelf() {
  const [custom, save] = useState<string[]>(() => {
    try {
      const list = JSON.parse(localStorage.getItem(phraseKey) || "[]");
      return Array.isArray(list)
        ? list.filter(
            (v) => typeof v === "string" && v.trim() && v.length <= 160,
          )
        : [];
    } catch {
      return [];
    }
  });
  const [text, edit] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const [caret, setCaret] = useState(0);
  const words = suggestions(text, caret, custom).filter(
    (word) => complete(text, word, caret).text.length <= 160,
  );
  const [draft, compose] = useState<string[]>([]);
  const [review, confirm] = useState(false);
  const [note, status] = useState("");
  const [active, point] = useState(0);
  const [scanning, scan] = useState(true);
  const [translations, translate] = useState(presets);
  const phrases = [...translations, ...custom.map((v) => [v, "Personal"])];
  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/phrases", { signal: controller.signal })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (Array.isArray(data?.phrases))
          translate(
            presets.map(([en, ta]) => {
              const match = data.phrases.find(
                (v: { en_text: string }) => v?.en_text === en,
              );
              return [
                en,
                typeof match?.ta_text === "string" && match.ta_text.trim()
                  ? match.ta_text
                  : ta,
              ];
            }),
          );
      })
      .catch(() => {});
    return () => controller.abort();
  }, []);
  useEffect(() => {
    if (!scanning || review) return;
    const timer = setInterval(
      () => point((i) => (i + 1) % phrases.length),
      1800,
    );
    return () => clearInterval(timer);
  }, [scanning, review, phrases.length]);
  function update(list: string[], message: string) {
    save(list);
    point(0);
    try {
      localStorage.setItem(phraseKey, JSON.stringify(list));
      status(message);
    } catch {
      status("Storage unavailable. Changes apply only until reload.");
    }
  }
  function add() {
    const value = text.trim().replace(/\s+/g, " ");
    if (
      !value ||
      phrases.some(([label]) => label.toLowerCase() === value.toLowerCase())
    ) {
      status("Enter a new phrase that is not already listed.");
      return;
    }
    update([...custom, value], "Added to your phrases.");
    edit("");
  }
  function pick(value: string) {
    compose([...draft, value]);
    confirm(false);
    status("Added to draft.");
  }
  return (
    <section
      id="board"
      className="quickBoardSection"
      aria-label="Quick Phrases"
    >
      <div className="qbHead">
        <div>
          <div className="meta">ENGLISH / தமிழ்</div>
          <h2>
            QUICK <span>PHRASES.</span>
          </h2>
          <p>
            Choose a card or select the highlighted phrase. Review your message
            before speaking.
          </p>
        </div>
        <div className="qbTopActions">
          <button
            className="qbBtn"
            onClick={() => scan(!scanning)}
            disabled={review}
          >
            {scanning ? "Pause scan" : "Resume scan"}
          </button>
          <button
            className="qbBtn"
            disabled={review}
            onClick={() => pick(phrases[active][0])}
          >
            Select highlighted
          </button>
          <a className="orange qbFullLink" href="?mode=demo">
            Full Camera &amp; Diagnostics ↗
          </a>
        </div>
      </div>
      <form
        className="qtAdd"
        onSubmit={(e) => {
          e.preventDefault();
          add();
        }}
      >
        <label>
          My phrases · saved in this browser
          <input
            ref={input}
            autoComplete="off"
            type="text"
            maxLength={160}
            value={text}
            placeholder="Write a phrase you use often"
            onChange={(e) => {
              edit(e.target.value);
              setCaret(e.target.selectionStart ?? e.target.value.length);
            }}
            onSelect={(e) => setCaret(e.currentTarget.selectionStart ?? 0)}
          />
        </label>
        <button className="qbBtn qbConfirm" disabled={!text.trim()}>
          Add phrase
        </button>
        {words.length > 0 && (
          <div className="qtWords" role="group" aria-label="Word suggestions">
            {words.map((word) => (
              <button
                type="button"
                key={word}
                className="qbBtn"
                onClick={() => {
                  const next = complete(text, word, caret);
                  edit(next.text);
                  setCaret(next.caret);
                  requestAnimationFrame(() => {
                    input.current?.focus();
                    input.current?.setSelectionRange(next.caret, next.caret);
                  });
                }}
              >
                {word}
              </button>
            ))}
          </div>
        )}
      </form>
      <div
        className="qbGridWrap"
        style={
          {
            "--pip-desktop": (((active % 3) + 0.5) * 100) / 3 + "%",
            "--pip-tablet": ((active % 2) + 0.5) * 50 + "%",
          } as React.CSSProperties
        }
      >
        <div className="qbPeekPip" aria-hidden="true">
          <img src="/pip-wave.png" alt="" />
        </div>
        <div className="qbPeekPaws" aria-hidden="true">
          <span className="qbPaw" />
          <span className="qbPaw" />
        </div>
        <div className="qbGrid">
          {phrases.map(([label, sub], i) => (
            <div key={label} className="qtItem">
              <button
                className={
                  "qbCard " + (!review && i === active ? "isScanning" : "")
                }
                disabled={review}
                onClick={() => pick(label)}
              >
                <span className="qbNum">{String(i + 1).padStart(2, "0")}</span>
                <b>{label}</b>
                <small>{sub}</small>
              </button>
              {i >= presets.length && (
                <button
                  className="qtRemove"
                  aria-label={"Remove " + label}
                  onClick={() => {
                    if (
                      window.confirm(
                        "Remove this personal phrase from this browser?",
                      )
                    )
                      update(
                        custom.filter((v) => v !== label),
                        "Personal phrase removed.",
                      );
                  }}
                >
                  Remove
                </button>
              )}
            </div>
          ))}
        </div>
      </div>
      <div className="qbDraftBar">
        <div className="qbDraftText">
          <small>{review ? "REVIEW BEFORE SPEAKING" : "DRAFT PREVIEW"}</small>
          <div>{draft.join(" · ") || "Choose a phrase to start."}</div>
          <span role="status" className="qbStatus">
            {note}
          </span>
        </div>
        <div className="qbDraftBtns">
          {review ? (
            <>
              <button className="qbBtn" onClick={() => confirm(false)}>
                Cancel
              </button>
              <button
                className="qbBtn qbConfirm"
                onClick={() => {
                  status(
                    talk(draft.join(". "))
                      ? "Speech requested."
                      : "English voice unavailable. Your message stays on screen.",
                  );
                  confirm(false);
                }}
              >
                Confirm Speech
              </button>
            </>
          ) : (
            <>
              <button
                className="qbBtn"
                disabled={!draft.length}
                onClick={() => {
                  compose(draft.slice(0, -1));
                  status("");
                }}
              >
                Undo
              </button>
              <button
                className="qbBtn"
                disabled={!draft.length}
                onClick={() => {
                  compose([]);
                  status("");
                }}
              >
                Clear
              </button>
              <button
                className="qbBtn qbConfirm"
                disabled={!draft.length}
                onClick={() => {
                  confirm(true);
                  status("");
                }}
              >
                Speak
              </button>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
