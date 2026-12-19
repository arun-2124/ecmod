import React, { useEffect, useState } from "react";
import {
  ArrowUpRight,
  Delete,
  RotateCcw,
  Volume2,
  X,
  Check,
  Play,
  Pause,
} from "lucide-react";
import { talk } from "./bot";

const PHRASES: [string, string][] = [
  ["Yes", "ஆம்"],
  ["No", "இல்லை"],
  ["Thank you", "நன்றி"],
  ["I need water", "எனக்கு தண்ணீர் வேண்டும்"],
  ["Please open the window", "தயவுசெய்து ஜன்னலைத் திறக்கவும்"],
  ["I need a break", "எனக்கு ஓய்வு வேண்டும்"],
];

export function QuickBoard() {
  const [catalog, setCatalog] = useState(PHRASES);
  useEffect(() => {
    if (!import.meta.env.PROD) return;
    const controller = new AbortController();
    fetch("/api/phrases", { signal: controller.signal })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!Array.isArray(data?.phrases)) return;
        const presets = PHRASES.map(([en, ta]) => {
          const item = data.phrases.find(
            (p: { en_text: string }) => p?.en_text === en,
          );
          return [
            en,
            typeof item?.ta_text === "string" && item.ta_text.trim()
              ? item.ta_text
              : ta,
          ] as [string, string];
        });
        setCatalog(presets);
      })
      .catch(() => {
        /* Static or offline preview keeps the bundled presets. */
      });
    return () => controller.abort();
  }, []);
  const [scanIndex, setScanIndex] = useState(0);
  const [scanning, setScanning] = useState(true);
  const [draft, setDraft] = useState<string[]>([]);
  const [confirming, setConfirming] = useState(false);
  const [status, setStatus] = useState("");

  useEffect(() => {
    if (!scanning || confirming) return;
    const timer = window.setInterval(() => {
      setScanIndex((i) => (i + 1) % PHRASES.length);
    }, 1500);
    return () => window.clearInterval(timer);
  }, [scanning, confirming]);

  function pick(en: string) {
    setDraft((prev) => [...prev, en]);
    setStatus(`Added "${en}" to draft`);
    setConfirming(false);
  }

  function speakDraft() {
    const text = draft.join(". ");
    if (!text) return;
    const ok = talk(text);
    setStatus(
      ok
        ? `Speaking: "${text}"`
        : "Local English voice unavailable — draft shown below.",
    );
    setConfirming(false);
  }

  return (
    <section
      id="board"
      className="quickBoardSection"
      aria-label="Quick Phrases"
    >
      <div className="qbHead">
        <div>
          <div className="meta">INTERACTIVE / BILINGUAL AAC</div>
          <h2>
            QUICK <span>PHRASES.</span>
          </h2>
          <p>
            Click any phrase or let the orange highlight scan automatically.
            Nothing is spoken until you confirm.
          </p>
        </div>
        <div className="qbTopActions">
          <button
            type="button"
            className="qbBtn"
            onClick={() => setScanning((s) => !s)}
          >
            {scanning ? <Pause size={15} /> : <Play size={15} />}
            {scanning ? "Pause scan" : "Resume scan"}
          </button>
          <a className="orange qbFullLink" href="?mode=demo">
            Full Camera &amp; Diagnostics <ArrowUpRight size={16} />
          </a>
        </div>
      </div>

      <div className="qbGrid">
        {catalog.map(([en, ta], i) => {
          const active = scanning && !confirming && scanIndex === i;
          return (
            <button
              key={en}
              type="button"
              className={"qbCard " + (active ? "isScanning" : "")}
              onClick={() => pick(en)}
              onMouseEnter={() => setScanIndex(i)}
            >
              <span className="qbNum">0{i + 1}</span>
              <b>{en}</b>
              <small>{ta}</small>
            </button>
          );
        })}
      </div>

      <div className="qbDraftBar">
        <div className="qbDraftText">
          <small>DRAFT PREVIEW</small>
          <div>
            {draft.length
              ? draft.join(" · ")
              : "Select a phrase above to build your message…"}
          </div>
          {status && <span className="qbStatus">{status}</span>}
        </div>
        <div className="qbDraftBtns">
          <button
            type="button"
            className="qbBtn"
            disabled={!draft.length}
            onClick={() => setDraft((d) => d.slice(0, -1))}
          >
            <Delete size={15} /> Undo
          </button>
          <button
            type="button"
            className="qbBtn"
            disabled={!draft.length}
            onClick={() => {
              setDraft([]);
              setConfirming(false);
              setStatus("Draft cleared");
            }}
          >
            <RotateCcw size={15} /> Clear
          </button>
          {confirming ? (
            <>
              <button
                type="button"
                className="qbBtn qbConfirm"
                onClick={speakDraft}
              >
                <Check size={15} /> Confirm Speech
              </button>
              <button
                type="button"
                className="qbBtn"
                onClick={() => setConfirming(false)}
              >
                <X size={15} /> Cancel
              </button>
            </>
          ) : (
            <button
              type="button"
              className="qbBtn qbConfirm"
              disabled={!draft.length}
              onClick={() => setConfirming(true)}
            >
              <Volume2 size={15} /> Speak
            </button>
          )}
        </div>
      </div>
    </section>
  );
}
