import { suggestions, insertPick } from './quick-words'
import {KeyboardPractice} from './keyboard-practice'
import {Pilot} from './pilot'
import {Bot} from './bot'
import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { motion, useReducedMotion } from 'framer-motion'
import { defaults, type Settings, type Gate } from './gate'
import { useCalibration, useFaceTracking } from './tracking'
import { EyeStage } from './eye'
import { Helper } from './helper'
import { Trials } from './trials'
import { Video, Volume2, Activity } from 'lucide-react'
import '@fontsource/inter/400.css'
import '@fontsource/noto-sans-tamil/400.css'
import './style.css'
import { Introduction } from './intro'

const phrases = [
  ['Please open the window', 'தயவுசெய்து சாளரத்தை திறக்கவும்'],
  ['I need water', 'எனக்குத் தண்ணீர் தேவை'],
  ['Please call someone to help', 'தயவுசெய்து யாரையாவது உதவிக்கு அழைக்கவும்'],
  ['I need a short break', 'எனக்கு ஒரு சிறிய ஓய்வு தேவை'],
]
const rows = ['ABCDEF', 'GHIJKL', 'MNOPQR', 'STUVWX', 'YZ ']
type Item = { label: string; sub?: string; run: () => void }
function useScanner(items: Item[], enabled: boolean, speed: number) {
  const [index, set] = useState(0)
  const [epoch, restart] = useState(0)
  function reset() {
    set(0)
    restart((n) => n + 1)
  }
  useEffect(() => {
    if (!enabled) return
    const id = setInterval(
      () => set((i) => (i + 1) % items.length),
      speed * 1000,
    )
    return () => clearInterval(id)
  }, [enabled, speed, items.length, epoch])
  return { index, reset, select: () => items[index]?.run() }
}
function useSpeech() {
  const [voices, set] = useState<SpeechSynthesisVoice[]>([])
  const [status, report] = useState('')
  useEffect(() => {
    const update = () =>
      set(
        window.speechSynthesis
          ?.getVoices()
          .filter((v) => /^(en|ta)/.test(v.lang)) || [],
      )
    update()
    window.speechSynthesis?.addEventListener('voiceschanged', update)
    return () =>
      window.speechSynthesis?.removeEventListener('voiceschanged', update)
  }, [])
  function speak(text: string, p: Settings) {
    const lang = /[\u0B80-\u0BFF]/.test(text) ? 'ta' : 'en'
    const voice =
      voices.find((v) => v.localService && v.name === p.voice) ||
      voices.find((v) => v.localService && v.lang.startsWith(lang))
    if (!voice) {
      report('Voice unavailable · text only')
      return
    }
    const u = new SpeechSynthesisUtterance(text)
    u.voice = voice
    u.lang = voice.lang
    u.onstart = () => report('Speaking')
    u.onend = () => report('')
    u.onerror = () => report('Speech unavailable')
    window.speechSynthesis.cancel()
    window.speechSynthesis.speak(u)
  }
  return { voices, status, speak }
}
function QuickPhrasesView({ items, index }: { items: Item[]; index: number }) {
  return (
    <div className="choices">
      {items.map((a, i) => (
        <button
          key={i}
          className={i === index ? 'selected' : ''}
          onClick={a.run}
        >
          {a.label}
          <span lang="ta">{a.sub}</span>
        </button>
      ))}
    </div>
  )
}
const RowColumnBoard = QuickPhrasesView
const SettingsDrawer = QuickPhrasesView
const SuggestionsPanel = QuickPhrasesView
function DraftBar({
  draft,
  confirm,
  active,
}: {
  draft: string
  confirm: () => void
  active: boolean
}) {
  return (
    <footer>
      <div>
        <small>Draft preview</small>
        <div>{draft || 'Choose a phrase or spell a message'}</div>
      </div>
      <button
        className={active ? 'on' : ''}
        disabled={!draft}
        onClick={confirm}
      >
        <Volume2 />
        Confirm to Speak
      </button>
    </footer>
  )
}
function SafetyBanner({ g }: { g: Gate }) {
  return (
    <div role="status" className={g.reason ? 'warn' : ''}>
      {g.reason ||
        (g.interrupted && g.ready
          ? 'Gesture once to resume'
          : (
              {
                CALIBRATING:
                  'Keep eyes open · ' +
                  Math.ceil(
                    Math.max(
                      0,
                      3000 - (g.stable ? performance.now() - g.stable : 0),
                    ) / 1000,
                  ) +
                  's',
                RECOVERING: 'Return to neutral',
                READY_SCANNING: 'Scanning',
                HOLD_DETECTING: 'Holding gesture',
                EVENT_CONFIRMED: 'Selected',
                REJECTED: 'Ignored',
              } as Record<string, string>
            )[g.state] || 'Resuming')}
    </div>
  )
}
function HudFrame({ children }: { children: React.ReactNode }) {
  return (
    <div className="board-space">
      <main>{children}</main>
    </div>
  )
}
function CommunicationStage({
  view,
  items,
  index,
  preview,
}: {
  view: string
  items: Item[]
  index: number
  preview: string | null
}) {
  const View =
    view === 'Settings'
      ? SettingsDrawer
      : view === 'Suggestions'
        ? SuggestionsPanel
        : view === 'Quick phrases'
          ? QuickPhrasesView
          : RowColumnBoard
  return (
    <section>
      <h1>{view}</h1>
      {view === 'Letters' && preview !== null ? (
        <>
          <div className="wordPreview" aria-live="polite">
            <strong>{preview || 'Type two letters'}</strong>
            <span>{items.length > rows.length ? 'Word suggestions' : 'Type or choose letters'}</span>
          </div>
          {items.length > rows.length && (
            <div className="wordStrip" role="group" aria-label="Word suggestions">
              <QuickPhrasesView items={items.slice(rows.length)} index={index - rows.length} />
            </div>
          )}
          <View items={items.slice(0, rows.length)} index={index} />
        </>
      ) : <View items={items} index={index} />}
    </section>
  )
}
function DiagnosticsDrawer({
  g,
  cam,
  p,
  open,
}: {
  g: Gate
  cam: ReturnType<typeof useFaceTracking>
  p: Settings
  open: boolean
}) {
  const { d } = cam
  const valid = g.events.filter((e) => e.event === 'valid')
  function exportLog() {
    const link = document.createElement('a')
    link.href = URL.createObjectURL(
      new Blob([JSON.stringify(g.events, null, 2)]),
    )
    link.download = 'blinkbridge-session.json'
    link.click()
    URL.revokeObjectURL(link.href)
  }
  return (
    <aside hidden={!open}>
      <h2>Diagnostics</h2>
      <Helper
        place="diagnostics"
        tip="Cover the camera during a blink. In Recovery, the first fresh gesture only resumes scanning."
      />
      <Trials gate={g} live={cam.live} available={p.mode === 'Long Blink'} />
      <p>{g.state}</p>
      <p>
        Tracking estimate {Math.round(d.sample.quality * 100)}% · Light{' '}
        {Math.round(d.sample.light)}/255
      </p>
      <p>
        EAR {d.sample.ear.toFixed(2)} · Close {(g.baseline * 0.52).toFixed(2)} ·
        Open {(g.baseline * 0.8).toFixed(2)}
      </p>
      <progress value={d.sample.ear} max=".5" />
      <p>
        Baseline drift{' '}
        {g.original ? ((g.baseline / g.original - 1) * 100).toFixed(2) : 0}%
      </p>
      <p>
        Valid {valid.length} · Rejected{' '}
        {g.events.filter((e) => e.event === 'rejected').length} · Blocks{' '}
        {g.events.filter((e) => e.event === 'blocked').length}
      </p>
      <p>
        Mean onset to selection{' '}
        {Math.round(
          valid.reduce((n, e) => n + e.delay, 0) / (valid.length || 1),
        )}{' '}
        ms
      </p>
      {!cam.live && (
        <button
          onClick={() => {
            d.held = true
            setTimeout(() => {
              d.cover = true
              d.held = false
            }, p.hold / 2)
            setTimeout(() => (d.cover = false), p.hold / 2 + 2000)
          }}
        >
          Simulate cover mid-gesture
        </button>
      )}
      <button onClick={() => (d.dim = !d.dim)}>Toggle dim light</button>
      <button disabled={p.mode === 'Single Switch'} onClick={() => g.reset()}>
        Reset calibration
      </button>
      <button onClick={exportLog}>Export session log JSON</button>
    </aside>
  )
}
function Board({ startCamera }: { startCamera: boolean }) {
  const [p, save] = useState<Settings>(() => ({
    ...defaults,
    suggestions: "Manual Open",
    ...JSON.parse(localStorage.getItem('blink') || '{}'),
  }))
  const example = !startCamera && new URLSearchParams(location.search).get('example') === 'he'
  const [view, setView] = useState(example ? 'Letters' : 'Quick phrases')
  const [history, edit] = useState<string[]>(example ? ['H','HE'] : [])
  const [recent, remember] = useState<string[][]>([])
  const [diag, toggle] = useState(false)
  const [pulse, flash] = useState(0)
  const g = useCalibration()
  const speech = useSpeech()
  const osReduced = useReducedMotion()
  const reduced = osReduced || p.motion === 'Reduced'
  const draft = history.at(-1) || ''
  const words = suggestions(draft, draft.length, recent.map(pair => pair[0]))
  const cam = useFaceTracking(g, p, () => activate())
  const { d, live } = cam
  const single = p.mode === 'Single Switch'
  useEffect(() => {
    if (startCamera && !single) void cam.camera()
  }, [])
  const home = 'Quick phrases'
  const paused = view === 'Break'
  const options: Record<keyof Settings, (number | string)[]> = {
    mode: ['Long Blink', 'Eyebrow Raise', 'Single Switch'],
    speed: [3, 2, 1.2, 1.5, 2.5, 3.5, 4, 5],
    hold: [450, 650, 850, 1000, 1200, 1500],
    language: ['English + Tamil', 'English only', 'Tamil only'],
    motion: ['Full', 'Reduced'],
    suggestions: ['Off', 'Collapsed', 'Manual Open'],
    voice: [
      'Automatic',
      ...speech.voices.filter((v) => v.localService).map((v) => v.name),
    ],
  }
  function update(key: keyof Settings) {
    const values = options[key]
    const next = {
      ...p,
      [key]: values[(values.indexOf(p[key]) + 1) % values.length],
    }
    save(next)
    localStorage.setItem('blink', JSON.stringify(next))
  }
  function go(name: string) {
    setView(name)
    scanner.reset()
  }
  function action(label: string, fn: () => void, sub?: string): Item {
    return {
      label,
      sub,
      run: () => {
        if (g.reason || g.start || cam.loading || diag || g.interrupted) return
        scanner.reset()
        fn()
      },
    }
  }
  const nav = (name: string) => action(name, () => go(name))
  function add(text: string) {
    edit([...history, text])
  }
  const choices = (list: string[][]) =>
    list.map((pair) =>
      action(
        p.language === 'Tamil only' ? pair[1] : pair[0],
        () => {
          add((draft + ' ' + pair[p.language === 'Tamil only' ? 1 : 0]).trim())
          remember([pair, ...recent.filter((a) => a !== pair)].slice(0, 4))
        },
        p.language === 'English + Tamil' ? pair[1] : undefined,
      ),
    )
  let items = choices(phrases)
  if (view === 'Recent')
    items = recent.length
      ? choices(recent)
      : [action('No recent phrases · Back', () => go(home))]
  if (view === 'Letters')
    items = rows.map((row) =>
      action(row === 'YZ ' ? 'Y Z + Space' : row.split('').join('  '), () =>
        go(row),
      ),
    )
  if (rows.includes(view))
    items = Array.from(view).map((c) =>
      action(c === ' ' ? 'Space' : c, () => {
        const next = draft + c
        add(next)
        go('Letters')
      }),
    )
  if (view === 'Settings') {
    const labels = {
      mode: 'Input',
      speed: 'Scan speed',
      hold: 'Hold (ms)',
      language: 'Language',
      motion: 'Motion',
      suggestions: 'Suggestions',
      voice: 'Voice',
    }
    items = (Object.keys(options) as (keyof Settings)[]).map((k) =>
      action(
        labels[k] +
          ' · ' +
          (k === 'speed'
            ? ((
                { 3: 'Slow', 2: 'Medium', 1.2: 'Fast' } as Record<
                  number,
                  string
                >
              )[p.speed] || 'Custom') +
              ' ' +
              p.speed +
              's'
            : p[k]),
        () => update(k),
      ),
    )
  }
  if (view === 'Suggestions')
    items = words.length
      ? words.map((w) =>
          action(w, () => {
            add(insertPick(draft, w))
            go('Letters')
          }),
        )
      : [action('No matches · Back to letters', () => go('Letters'))]
  if (paused) items = [action('Resume scanning', () => go(home), 'தொடரவும்')]
  const controls = paused
    ? []
    : [
        view === home ? nav('Recent') : nav(home),
        nav('Letters'),
        action('Backspace', () => {
          const parts = Array.from(new Intl.Segmenter().segment(draft))
          add(draft.slice(0, parts.at(-1)?.index ?? 0))
        }),
        action('Undo', () => {
          edit(history.slice(0, -1))
        }),
        nav('Break'),
        nav('Settings'),
      ]
  if (draft && !paused)
    controls.push(
      action('Clear', () => {
        add('')
      }),
    )
  if (p.suggestions !== 'Off' && view === 'Letters')
    controls.push(nav('Suggestions'))
  const inlineWords = example || p.suggestions === 'Manual Open'
  if (inlineWords && view === 'Letters')
    items.push(
      ...words.map((w) =>
        action(w, () => {
          add(insertPick(draft, w))
        }),
      ),
    )
  const confirm = () => {
    if (
      draft &&
      !g.reason &&
      !g.start &&
      !cam.loading &&
      !g.interrupted &&
      !diag
    )
      speech.speak(draft, p)
  }
  const all = [...items, ...controls]
  if (draft && !paused) all.push(action('Confirm to Speak', confirm))
  if (!paused)
    all.push(
      action('Guide', () =>
        document
          .querySelector<HTMLButtonElement>('.right .buddy button')
          ?.click(),
      ),
    )
  const scanner = useScanner(
    all,
    g.state === 'READY_SCANNING' &&
      !paused &&
      !cam.loading &&
      !diag &&
      !g.interrupted,
    p.speed,
  )
  useEffect(() => {
    if (diag) return
    const target = document.querySelector('.hud .selected,.hud .on')
    if (!target) return
    const box = target.getBoundingClientRect()
    if (box.bottom > innerHeight || box.top < 0)
      target.scrollIntoView({ block: 'nearest' })
  }, [scanner.index, view, diag])
  function activate() {
    if (diag) return
    flash(performance.now())
    scanner.select()
  }
  const current = useRef(activate)
  current.current = activate
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.ctrlKey || e.altKey || e.metaKey || e.isComposing) return
      if (view === 'Letters' && !live && !single && !diag && !cam.loading &&
          (/^[a-z]$/i.test(e.key) || e.key === 'Backspace')) {
        e.preventDefault()
        if (e.repeat) return
        edit(prev => {
          const text = prev.at(-1) || ''
          return [...prev, e.key === 'Backspace' ? text.slice(0,-1) : text + e.key.toUpperCase()]
        })
        scanner.reset()
        return
      }
      if (!['Space', 'Enter', 'KeyL', 'KeyC', 'KeyH'].includes(e.code)) return
      if (e.code === 'Enter' && !single) return
      e.preventDefault()
      if (e.repeat) return
      if (single) {
        if (['Space', 'Enter'].includes(e.code)) {
          g.record('valid')
          current.current()
        }
        return
      }
      if (live) return
      if (e.code === 'Space') d.held = true
      if (e.code === 'KeyC') d.cover = !d.cover
      if (e.code === 'KeyL') d.dim = !d.dim
      if (e.code === 'KeyH') d.drift = !d.drift
    }
    function release(e: KeyboardEvent) {
      if (e.code === 'Space') d.held = false
    }
    function blur() {
      d.held = false
      if (!single) g.block('Tracking interrupted')
    }
    window.addEventListener('keydown', key)
    window.addEventListener('keyup', release)
    window.addEventListener('blur', blur)
    return () => {
      window.removeEventListener('keydown', key)
      window.removeEventListener('keyup', release)
      window.removeEventListener('blur', blur)
    }
  }, [live, single, view, diag, cam.loading])
  const help: Record<string, string> = {
    Settings:
      'Choose a setting to cycle through its options. Changes save on this device.',
    Recent: 'Select a recent phrase to add it to your draft.',
    Letters: 'Pick a row first. Then select a letter or space.',
    Suggestions: 'Pick a completion or return to Letters to keep typing.',
    Break: 'Scanning is paused. Select Resume when you’re ready.',
  }
  const instruction = cam.loading
    ? 'Waiting for camera access.'
    : g.reason
      ? 'Tracking paused. Center your face in even light.'
      : g.interrupted
        ? 'Make one fresh gesture to resume. Your message stays as it is.'
        : help[view] ||
          (rows.includes(view)
            ? 'Choose one letter to add to your message.'
            : draft
              ? 'Review your draft and choose Confirm to Speak when ready.'
              : 'Choose the highlighted phrase to add it to your draft.')
  return (
    <HudFrame>
      <div
        className={
          'hud ' +
          (reduced ? 'still ' : '') +
          (speech.status === 'Speaking' ? 'speaking' : '')
        }
      >
        <header>
          <a href="/" className="brandLink">
            <i className="stripes" />
            BlinkBridge
          </a>
          <a href="/#guide">How it works</a>
          <a href="?mode=pilot">Eye Pilot</a>
          <button onClick={() => toggle(!diag)}>
            <Activity />
            {diag ? 'Close ×' : 'Diagnostics'}
          </button>
          <button
            disabled={cam.loading || single}
            onClick={live ? cam.stop : cam.camera}
          >
            <Video />
            {single
              ? 'Single switch'
              : cam.loading
                ? 'Connecting…'
                : live
                  ? 'Stop camera'
                  : 'Start camera'}
          </button>
        </header>
        <div className="layout">
          <CommunicationStage view={view} items={items} index={scanner.index} preview={inlineWords ? draft : null} />
          <div
            className={
              'right ' +
              (!paused && scanner.index === all.length - 1 ? 'guideFocus' : '')
            }
          >
            <Helper tip={instruction} place={view} />
            {live ? (
              <EyeStage cam={cam} g={g} hold={p.hold} reduced={true} />
            ) : (
              <div className="boardPipCard">
                <img
                  className="boardArt"
                  src={
                    g.state === 'HOLDING'
                      ? '/pip-blink.jpg'
                      : view === 'Confirm speech'
                        ? '/pip-speak.jpg'
                        : '/pip-look.jpg'
                  }
                  alt="Handmade cotton-plush Pip companion"
                />
                <span className="boardPipStatus">
                  {paused
                    ? 'PAUSED'
                    : g.state === 'HOLDING'
                      ? 'BLINK HOLD DETECTED'
                      : g.state === 'RECOVERY'
                        ? 'RECOVERY · RESUME ONLY'
                        : view === 'Confirm speech'
                          ? 'READY TO SPEAK'
                          : 'DEMO · WATCHING SCANNER'}
                </span>
              </div>
            )}
            <div className="info">
              {paused ? 'On break' : <SafetyBanner g={g} />}
              <p>{cam.error}</p>
              <p>
                {speech.status ||
                  (single
                    ? 'Enter / Space to select'
                    : live
                      ? p.mode + ' · ' + p.hold + ' ms'
                      : 'Demo · Hold Space ' + p.hold + ' ms, then release')}
              </p>
              {!live && !single && <p>{view === 'Letters' ? 'Type A–Z · Backspace to delete' : 'L　Light　　 C　Cover　　 H　Drift'}</p>}
            </div>
          </div>
        </div>
        <nav>
          {controls.map((a, i) => (
            <button
              key={i}
              className={scanner.index === items.length + i ? 'on' : ''}
              onClick={a.run}
            >
              {a.label}
            </button>
          ))}
        </nav>
        <DraftBar
          draft={draft}
          confirm={paused ? () => {} : confirm}
          active={!!draft && !paused && scanner.index === all.length - 1}
        />
        <DiagnosticsDrawer g={g} cam={cam} p={p} open={diag} />
        {!!pulse && !reduced && (
          <motion.div
            key={pulse}
            className="spark"
            animate={{
              x: [0, -window.innerWidth * 0.24, -window.innerWidth * 0.47],
              y: [0, -90, 0],
              opacity: [1, 1, 0],
            }}
            transition={{ duration: 0.65 }}
          />
        )}
      </div>
    </HudFrame>
  )
}
function App() {
  const mode = new URLSearchParams(location.search).get('mode')
  const reduced = useReducedMotion()
  if(mode==='keyboard-test')return <KeyboardPractice/>
  if(mode==='pilot'||mode==='dashboard')return <Pilot/>
  if (mode === 'demo' || mode === 'camera')
    return <Board startCamera={mode === 'camera'} />
  const settings = JSON.parse(localStorage.getItem('blink') || '{}')
  return (
    <Introduction
      reduced={!!reduced || settings.motion === 'Reduced'}
      camera={
        settings.mode === 'Single Switch'
          ? undefined
          : () => location.assign('?mode=camera')
      }
    />
  )
}
createRoot(document.getElementById('root')!).render(<App />)
