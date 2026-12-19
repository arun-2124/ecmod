import React, { useEffect, useLayoutEffect, useRef, useState } from 'react'
import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import {
  ArrowUpRight,
  Contrast,
  Eye,
  Languages,
  Accessibility,
  Play,
  X,
  Menu,
  Volume2,
} from 'lucide-react'
import clip from './blinkbridge.mp4?url'
import '@fontsource/anton/latin-400.css'
import '@fontsource/inter-tight/latin-500.css'
import '@fontsource/inter-tight/latin-700.css'
import '@fontsource/inter-tight/latin-900-italic.css'
import './intro.css'
import { Helper } from './helper'
import { talk } from './bot'
import { JumpingPip } from './jumping-pip'
import { QuickBoard } from './quick-board'
import { Pilot } from './pilot'
import { EyeControl } from './eye-control'

gsap.registerPlugin(ScrollTrigger)

const PHASES = [
  {
    code: '01',
    label: 'LOOK',
    badge: 'CALIBRATION · 3s',
    title: 'LOOK.',
    text: 'Look at the camera with your eyes open for three seconds so BlinkBridge learns your natural baseline.',
    img: '/pip-look.jpg',
  },
  {
    code: '02',
    label: 'BLINK',
    badge: 'LONG BLINK · 650ms',
    title: 'BLINK.',
    text: 'When the phrase lights up, close both eyes for 650 ms. Short ordinary blinks and interrupted holds are safely ignored.',
    img: '/pip-blink.jpg',
  },
  {
    code: '03',
    label: 'SPEAK',
    badge: 'EXPLICIT CONFIRM',
    title: 'SPEAK.',
    text: 'Review your draft in English or Tamil. Select Confirm to Speak to voice your message only when you are ready.',
    img: '/pip-speak.jpg',
  },
]

const FEATURES = [
  {
    icon: Eye,
    title: 'Eye Controlled',
    sub: 'Choose with a 650 ms long blink',
    href: '#story',
  },
  {
    icon: Languages,
    title: 'Bilingual',
    sub: 'English and Tamil phrase boards',
    href: '#board',
  },
  {
    icon: Accessibility,
    title: 'Hands-Free',
    sub: '100% local laptop webcam processing',
    href: '#pilot',
  },
]

const SECTIONS = [
  ['home', 'Home'],
  ['story', 'Blink'],
  ['board', 'Phrases'],
  ['pilot', 'Eye Pilot'],
  ['control', 'Eye Control'],
  ['guide', 'Guide'],
] as const

export function Introduction({
  reduced,
  camera,
}: {
  reduced: boolean
  camera?: () => void
}) {
  const root = useRef<HTMLDivElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const benefitsRef = useRef<HTMLDivElement>(null)
  const benefitBtns = useRef<(HTMLElement | null)[]>([])
  const phaseRailRef = useRef<HTMLDivElement>(null)
  const phaseBtns = useRef<(HTMLElement | null)[]>([])

  const [dark, setDark] = useState(false)
  const [menu, setMenu] = useState(false)
  const [activeNav, setActiveNav] = useState('home')
  const [step, setStep] = useState(0)
  const [progress, setProgress] = useState(0)
  const [hopIndex, setHopIndex] = useState(0)
  const [userHovering, setUserHovering] = useState(false)

  const start = camera || (() => jumpTo('board'))

  // Auto-hop the real cutout cotton Pip across the 3 feature buttons when idle
  useEffect(() => {
    if (reduced || userHovering) return
    const timer = window.setInterval(() => {
      setHopIndex((prev) => (prev + 1) % FEATURES.length)
    }, 2800)
    return () => window.clearInterval(timer)
  }, [reduced, userHovering])

  // Track active section in the floating nav rail
  useEffect(() => {
    const els = SECTIONS.map(([id]) => document.getElementById(id)).filter(
      Boolean,
    ) as HTMLElement[]
    if (!els.length) return
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) setActiveNav(e.target.id)
        }
      },
      { threshold: 0.25 },
    )
    els.forEach((el) => io.observe(el))
    return () => io.disconnect()
  }, [])

  useLayoutEffect(() => {
    if (reduced) return
    const ctx = gsap.context(() => {
      gsap.from('.headline span', {
        opacity: 0,
        yPercent: 45,
        stagger: 0.09,
        duration: 0.8,
        ease: 'power3.out',
      })
      gsap.from('.heroPhoto', {
        scale: 1.07,
        duration: 1.25,
        ease: 'power2.out',
      })

      // Seamless pinned eye-blink morph: Pip stays in place & closes eyes as you scroll!
      const tl = gsap.timeline({
        scrollTrigger: {
          trigger: '#story',
          start: 'top top',
          end: 'bottom bottom',
          scrub: 0.4,
          onUpdate: (self) => {
            setProgress(self.progress)
            setStep(Math.min(2, Math.floor(self.progress * 2.999)))
          },
        },
      })
      tl.fromTo(
        '.phaseStack',
        { scale: 1.0, rotateY: -1.5 },
        { scale: 1.05, rotateY: 1.5, ease: 'none', duration: 1 },
        0,
      )
        .to('.phaseImg-1', { opacity: 1, duration: 0.14, ease: 'power1.inOut' }, 0.28)
        .to('.phaseImg-2', { opacity: 1, duration: 0.14, ease: 'power1.inOut' }, 0.62)
    }, root)
    return () => ctx.revert()
  }, [reduced])

  function handleParallax(e: React.PointerEvent) {
    if (reduced || e.pointerType !== 'mouse') return
    const x = e.clientX / window.innerWidth - 0.5
    const y = e.clientY / window.innerHeight - 0.5
    gsap.to('.heroPhoto', {
      x: -x * 16,
      y: -y * 10,
      rotateY: x * 3.5,
      rotateX: -y * 2.5,
      duration: 0.7,
      overwrite: 'auto',
    })
  }

  useEffect(() => {
    if(location.hash !== '#control') return
    let mounted=true
    document.fonts.ready.then(()=>requestAnimationFrame(()=>{
      if(!mounted)return
      ScrollTrigger.refresh()
      document.getElementById('control')?.scrollIntoView({behavior:'instant'})
    }))
    return ()=>{mounted=false}
  }, [])

  function jumpTo(id: string) {
    setActiveNav(id)
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  function jumpToPhase(index: number) {
    setStep(index)
    const el = document.getElementById('story')
    if (!el) return
    const maxScroll = el.offsetHeight - window.innerHeight
    const targetY = el.offsetTop + maxScroll * (index === 0 ? 0.04 : index === 1 ? 0.5 : 0.96)
    window.scrollTo({ top: targetY, behavior: 'smooth' })
  }

  const active = PHASES[step]

  return (
    <div className={'bb singleScroll ' + (dark ? 'night' : '')} ref={root}>
      {/* FLOATING RIGHT-EDGE SECTION RAIL */}
      <nav className="slideDots" aria-label="Page sections">
        {SECTIONS.map(([id, label], i) => (
          <button
            key={id}
            type="button"
            aria-label={label}
            aria-current={activeNav === id ? 'step' : undefined}
            onClick={() => jumpTo(id)}
          >
            <small>0{i + 1}</small>
            <span className="dotLabel">{label}</span>
          </button>
        ))}
      </nav>

      {/* 01 — HERO */}
      <section className="cover" id="home" onPointerMove={handleParallax}>
        <div className="topline">
          <a
            className="wordmark"
            href="#home"
            onClick={(e) => {
              e.preventDefault()
              jumpTo('home')
            }}
          >
            <i className="stripes" />
            BlinkBridge
          </a>
          <div
            className={'links ' + (menu ? 'expanded' : '')}
            onClick={() => setMenu(false)}
          >
            {SECTIONS.map(([id, label]) => (
              <a
                key={id}
                href={`#${id}`}
                className={activeNav === id ? 'navPillActive' : ''}
                onClick={(e) => {
                  e.preventDefault()
                  jumpTo(id)
                }}
              >
                {label}
              </a>
            ))}
          </div>
          <button
            className="contrast"
            aria-label="Toggle contrast"
            aria-pressed={dark}
            onClick={() => setDark(!dark)}
          >
            <Contrast />
          </button>
          <button className="orange" onClick={start}>
            Try Phrases <ArrowUpRight />
          </button>
          <button
            className="hamburger"
            aria-label="Menu"
            aria-expanded={menu}
            onClick={() => setMenu(!menu)}
          >
            {menu ? <X /> : <Menu />}
          </button>
        </div>

        <div className="hero">
          <div className="heroMedia" aria-hidden="true">
            <img
              className="heroPhoto"
              src="/pip-hero.jpg"
              alt=""
              draggable={false}
            />
            <div className="heroScrim" />
          </div>

          <div className="copy">
            <div className="meta">EYE CONTROL × COMMUNICATION</div>
            <h1 className="headline">
              <span>SPEAK</span> <span>WITH A</span> <span>BLINK.</span>
            </h1>
            <p>
              Use a deliberate blink to choose a phrase and speak it aloud in
              English or Tamil — paused safely whenever tracking drops.
            </p>
            <div className="ctas">
              <button className="orange" onClick={start}>
                Get Started <ArrowUpRight />
              </button>
              <button
                onClick={() => {
                  dialog.current?.showModal()
                  dialog.current?.querySelector('video')?.play()
                }}
              >
                <Play fill="currentColor" />
                Watch Demo
              </button>
            </div>
          </div>

          <button
            type="button"
            className="heroVoicePill"
            onClick={() =>
              talk(
                'Hi, I am Pip! Scroll down to watch me blink and speak, try the quick phrases, or practice Eye Pilot right on this page.',
              )
            }
          >
            <Volume2 size={15} />
            <span>Tap to hear Pip · Scroll down</span>
          </button>
        </div>

        {/* FEATURE BUTTONS WITH REAL CUTOUT JUMPING PIP */}
        <div
          className="benefits hoppingZone"
          ref={benefitsRef}
          onMouseEnter={() => setUserHovering(true)}
          onMouseLeave={() => setUserHovering(false)}
        >
          <JumpingPip
            targets={benefitBtns}
            activeIndex={hopIndex}
            containerRef={benefitsRef}
          />
          {FEATURES.map(({ icon: Icon, title, sub, href }, i) => (
            <button
              key={title}
              type="button"
              ref={(el) => {
                benefitBtns.current[i] = el
              }}
              className={'benefitBtn ' + (hopIndex === i ? 'isHopTarget' : '')}
              onMouseEnter={() => setHopIndex(i)}
              onFocus={() => setHopIndex(i)}
              onClick={() => {
                setHopIndex(i)
                jumpTo(href.slice(1))
              }}
            >
              <Icon />
              <span>
                {title}
                <small>{sub}</small>
              </span>
            </button>
          ))}
          <i className="stripes" />
        </div>
      </section>

      {/* 02 — PINNED SEAMLESS EYE-BLINK MORPH (STAYS ON ONE PAGE!) */}
      <section
        id="story"
        className="story"
        aria-label="How BlinkBridge works in three phases"
      >
        <div className="stage">
          <div className="phaseViewport" aria-hidden="true">
            <div className="phaseStack">
              {PHASES.map((phase, i) => (
                <img
                  key={phase.code}
                  src={phase.img}
                  alt=""
                  className={`phaseImg phaseImg-${i}`}
                  style={reduced ? { opacity: i === step ? 1 : 0 } : undefined}
                  draggable={false}
                />
              ))}
            </div>
            <div className="storyScrim" />
          </div>

          <div className="storyText">
            <div className="storyBadge">
              <span>{active.code} / 03</span>
              <i />
              <span>{active.badge}</span>
            </div>
            <h2 key={active.title}>{active.title}</h2>
            <p key={active.text}>{active.text}</p>

            <div
              className="phaseRail hoppingZone"
              ref={phaseRailRef}
              role="tablist"
              aria-label="Blink phases"
            >
              <JumpingPip
                targets={phaseBtns}
                activeIndex={step}
                containerRef={phaseRailRef}
              />
              {PHASES.map((item, i) => (
                <button
                  key={item.code}
                  type="button"
                  role="tab"
                  ref={(el) => {
                    phaseBtns.current[i] = el
                  }}
                  aria-selected={step === i}
                  onClick={() => jumpToPhase(i)}
                >
                  <small>{item.code}</small>
                  <span>{item.label}</span>
                </button>
              ))}
            </div>

            <div className="scrollBar">
              <div
                className="scrollFill"
                style={{ width: `${Math.max(8, Math.round(progress * 100))}%` }}
              />
            </div>

            <button className="orange" onClick={() => jumpTo('board')}>
              Try Quick Phrases <ArrowUpRight />
            </button>
          </div>
        </div>
      </section>

      {/* 03 — INLINE QUICK PHRASES (SINGLE SCROLL!) */}
      <QuickBoard />

      {/* 04 — INLINE EYE PILOT (SINGLE SCROLL!) */}
      <section id="pilot" className="embeddedPilotWrap" aria-label="Eye Pilot">
        <Pilot embedded />
      </section>

      {/* 05 — EYE CONTROL & EYE-TYPING KEYBOARD */}
      <EyeControl />

      {/* 05 — WALKTHROUGH */}
      <section id="guide" className="walkthrough">
        <div>
          <div className="meta">HOW IT WORKS</div>
          <h2>
            YOUR EYES.
            <br />
            YOUR VOICE.
          </h2>
          <a className="orange" href="?mode=demo">
            Open Full Camera Board <ArrowUpRight />
          </a>
        </div>
        <div>
          <Helper
            place={active.label}
            tip={active.text}
            img={active.img}
          />
          <div className="steps">
            {PHASES.map((phase, i) => (
              <button
                key={phase.code}
                aria-pressed={step === i}
                onClick={() => setStep(i)}
              >
                {phase.label.charAt(0) + phase.label.slice(1).toLowerCase()}
                <span>{step === i ? '✓' : '+'}</span>
                {step === i && <p>{phase.text}</p>}
              </button>
            ))}
          </div>
        </div>
      </section>

      <dialog
        ref={dialog}
        onClose={() => dialog.current?.querySelector('video')?.pause()}
      >
        <button
          aria-label="Close video"
          onClick={() => dialog.current?.close()}
        >
          <X />
        </button>
        <video controls playsInline preload="none" src={clip} />
      </dialog>
    </div>
  )
}
