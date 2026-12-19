import React, { useEffect, useRef, useState } from 'react'
import {
  MessageCircle,
  BookOpen,
  Home,
  ArrowUpRight,
  Camera,
  RotateCcw,
  Volume2,
  Eye,
  Sparkles,
} from 'lucide-react'
import { useFaceTracking, useCalibration } from './tracking'
import { defaults } from './gate'
import { Gesture } from './gaze'
import { talk } from './bot'
import './pilot.css'

const apps = [
  [
    'Phrase Board',
    '?mode=demo',
    'Build a message in English or Tamil.',
    MessageCircle,
  ],
  ['How it works', '/#guide', 'Learn to select and speak a phrase.', BookOpen],
  ['Home', '/', 'Return to the introduction.', Home],
] as const

const marks = [
  [50, 50],
  [10, 50],
  [90, 50],
  [50, 10],
  [50, 90],
]

const clamp = (v: number) => Math.min(99, Math.max(1, v))

export function Pilot({ embedded = false }: { embedded?: boolean }) {
  const cam = useFaceTracking(useCalibration(), defaults, () => {})
  const { d, live } = cam
  const [pos, set] = useState([50, 50])
  const [chosen, pick] = useState(0)
  const [detail, show] = useState(false)
  const [step, next] = useState(0)
  const [status, say] = useState('')
  const gesture = useRef(new Gesture()).current
  const saved = useRef<number[][]>([])
  const samples = useRef<number[][]>([])

  function reset() {
    saved.current = []
    samples.current = []
    gesture.reset()
    next(0)
    set([50, 50])
    say('')
  }

  function act(type: string, i = chosen) {
    if (type === 'double') location.assign(apps[i][1])
    else {
      pick(i)
      show(type === 'right')
      say(type === 'right' ? 'Options opened' : apps[i][0] + ' selected')
    }
  }

  useEffect(() => {
    if (!live) return
    const f = d.points
    const t = d.stamp
    if (
      document.hidden ||
      performance.now() - t > 260 ||
      !f[477] ||
      d.sample.light < 45 ||
      d.sample.quality < 0.75
    ) {
      gesture.reset()
      samples.current = []
      say('Tracking paused · face the camera in good light')
      return
    }
    const event = gesture.update(t, d.left, d.right)
    if (event && step === 5) {
      act(event, Math.floor(pos[0] * 0.03))
      return
    }
    if (Math.max(d.left, d.right) > 0.3 || gesture.start >= 0) return
    function ratio(i: number, a: number, b: number, axis: 'x' | 'y') {
      return (f[i][axis] - f[a][axis]) / (f[b][axis] - f[a][axis])
    }
    const x = (ratio(468, 33, 133, 'x') + ratio(473, 362, 263, 'x')) / 2
    const y = (ratio(468, 159, 145, 'y') + ratio(473, 386, 374, 'y')) / 2
    if (!Number.isFinite(x + y)) return
    if (step < 5) {
      const a = samples.current
      a.push([x, y])
      say('Look at the dot · ' + (step + 1) + '/5')
      if (a.length >= 34) {
        saved.current.push(
          [0, 1].map((i) => a.slice(13).reduce((v, p) => v + p[i], 0) / 21),
        )
        samples.current = []
        if (step === 4) {
          const [, l, r, u, b] = saved.current
          if (Math.abs(r[0] - l[0]) < 0.015 || Math.abs(b[1] - u[1]) < 0.015) {
            reset()
            say('Look farther toward each dot')
            return
          }
          gesture.reset()
          say('Eye control active')
        }
        next(step + 1)
      }
      return
    }
    const [c, l, r, u, b] = saved.current
    set((old) => [
      old[0] * 0.78 + 0.22 * clamp(50 + (80 * (x - c[0])) / (r[0] - l[0])),
      old[1] * 0.78 + 0.22 * clamp(50 + (80 * (y - c[1])) / (b[1] - u[1])),
    ])
    if (status.startsWith('Tracking')) say('Eye control active')
  }, [live, d.stamp, Math.floor(performance.now() / 300)])

  const tip =
    live && step < 5
      ? 'Keep your head still. Follow each dot with your eyes.'
      : 'Left wink selects. Right wink shows options. Blink twice to open the tile under the cursor.'

  const activePhoto =
    live && step < 5 ? '/pip-look.jpg' : detail ? '/pip-speak.jpg' : '/pip-pilot.jpg'

  return (
    <main className={'pilot' + (embedded ? ' pilotEmbedded' : '')}>
      {!embedded && (
        <nav className="pilotNav">
          <a className="wordmark" href="/">
            <i className="stripes" />
            BlinkBridge
          </a>
          <div className="pilotNavLinks">
            <a href="/">Home</a>
            <a href="?mode=demo">Phrase Board</a>
            <a className="activeLink" href="?mode=pilot">
              Eye Pilot
            </a>
          </div>
        </nav>
      )}

      <header className="pilotHero">
        <div className="pilotCopy">
          <div className="pilotMeta">
            <Sparkles size={13} />
            EXPERIMENTAL / IN-PAGE GAZE LAUNCHER
          </div>
          <h1>
            EYE PILOT<span>.</span>
          </h1>
          <p>{tip}</p>

          <div className="pilotActions">
            <button
              className="primaryBtn"
              disabled={cam.loading}
              onClick={() => {
                reset()
                live ? cam.stop() : cam.camera()
              }}
            >
              <Camera size={16} />
              {live
                ? 'Stop camera'
                : cam.loading
                  ? 'Connecting…'
                  : 'Start camera'}
              <ArrowUpRight size={16} />
            </button>
            {live && (
              <button onClick={reset}>
                <RotateCcw size={15} /> Recalibrate
              </button>
            )}
            <button onClick={() => talk(tip)}>
              <Volume2 size={15} /> Hear guide
            </button>
          </div>

          <div className="pilotLegend">
            <span>
              <b>Left Wink</b> Select
            </span>
            <span>
              <b>Right Wink</b> Options
            </span>
            <span>
              <b>Double Blink</b> Open
            </span>
          </div>
        </div>

        <div className="pilotVisual">
          <img
            src={activePhoto}
            alt="Handmade cotton-plush Pip guiding Eye Pilot"
          />
          <div className="pilotBadge">
            <Eye size={14} />
            <span>
              {live
                ? step < 5
                  ? `CALIBRATING ${step + 1}/5`
                  : 'EYE TRACKING LIVE'
                : 'MOUSE PRACTICE MODE'}
            </span>
          </div>
        </div>
      </header>

      <div className="pilotStatusBar">
        <strong className={cam.error ? 'err' : ''}>
          {cam.error ||
            status ||
            'Move your mouse across the launcher dock or start your camera to calibrate.'}
        </strong>
        <div className="calTrack">
          <div
            className="calFill"
            style={{ width: `${live ? Math.min(100, step * 20) : 100}%` }}
          />
        </div>
      </div>

      <section
        className="pilotDock"
        onPointerMove={(e) => {
          if (!live) {
            const r = e.currentTarget.getBoundingClientRect()
            set([
              clamp(((e.clientX - r.left) * 100) / r.width),
              clamp(((e.clientY - r.top) * 100) / r.height),
            ])
          }
        }}
      >
        {live && step < 5 ? (
          <i
            className="calDot"
            style={{ left: marks[step][0] + '%', top: marks[step][1] + '%' }}
          />
        ) : (
          <>
            {apps.map(([title, , desc, Icon], i) => (
              <button
                key={title}
                data-focus={Math.floor(pos[0] * 0.03) === i}
                aria-pressed={chosen === i}
                onClick={() => act('left', i)}
                onContextMenu={(e) => {
                  e.preventDefault()
                  act('right', i)
                }}
                onDoubleClick={() => act('double', i)}
              >
                <span className="tileIndex">0{i + 1}</span>
                <Icon className="tileIcon" />
                <b>{title}</b>
                <small>{detail && chosen === i ? desc : desc}</small>
              </button>
            ))}
            <i
              className="gazeCursor"
              style={{ left: pos[0] + '%', top: pos[1] + '%' }}
            />
          </>
        )}
      </section>

      <footer className="pilotFooter">
        <button onClick={() => act('right')}>Toggle options</button>
        <a className="primaryBtn" href={apps[chosen][1]}>
          Open {apps[chosen][0]} <ArrowUpRight size={18} />
        </a>
      </footer>
    </main>
  )
}
