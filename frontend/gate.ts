export const defaults = {
  mode: 'Long Blink',
  hold: 650,
  speed: 2,
  language: 'English + Tamil',
  motion: 'Full',
  suggestions: 'Off',
  voice: 'Automatic',
}
export type Settings = typeof defaults
export type Sample = {
  ear: number
  brow: number
  quality: number
  light: number
  issue: string
}
export class Gate {
  mode = 'Recovery'
  interrupted = false
  state = 'CALIBRATING'
  reason = ''
  original = 0
  baseline = 0
  brow = 0
  start = 0
  last = 0
  stable = 0
  ready = false
  samples: number[] = []
  brows: number[] = []
  events: { time: number; event: string; delay: number }[] = []
  record(event: string, delay = 0) {
    this.events.push({ time: Date.now(), event, delay })
  }
  reset() {
    this.interrupted = false
    this.reason = ''
    this.last = 0
    this.original = this.baseline = this.start = this.stable = 0
    this.ready = false
    this.samples = []
    this.brows = []
    this.state = 'CALIBRATING'
  }
  block(reason: string) {
    if (this.original && this.mode === 'Recovery') this.interrupted = true
    if (!this.reason || this.start) this.record('blocked')
    this.reason = reason
    this.state = /light|glare|covered/i.test(reason)
      ? 'PAUSED_ENVIRONMENT'
      : 'TRACKING_LOST'
    this.ready = false
    this.stable = this.start = 0
    this.samples = []
    this.brows = []
  }
  feed(t: number, f: Sample, p: Settings) {
    const gap = t - this.last
    this.last = t
    if (f.issue || f.quality < 0.75 || (gap > 300 && gap < t)) {
      this.block(f.issue || 'Tracking interrupted')
      return false
    }
    this.reason = ''
    if (!this.original) {
      this.state = 'CALIBRATING'
      if (f.ear < 0.14 || f.quality < 0.85) {
        this.stable = 0
        this.samples = []
        this.brows = []
        return false
      }
      this.stable ||= t
      this.samples.push(f.ear)
      this.brows.push(f.brow)
      if (t - this.stable >= 3000) {
        const median = (a: number[]) =>
          a.sort((x, y) => x - y)[Math.floor(a.length / 2)]
        this.original = this.baseline = median(this.samples)
        this.brow = median(this.brows)
        this.stable = 0
      }
      return false
    }
    const ratio = f.ear / (this.mode === 'Fixed' ? 0.3 : this.baseline)
    const eyebrow = p.mode === 'Eyebrow Raise'
    const closed = eyebrow ? f.brow > this.brow + 0.38 : ratio < 0.52
    const open = ratio > 0.8 && (!eyebrow || f.brow < this.brow + 0.17)
    if (!this.ready) {
      this.state = 'RECOVERING'
      this.stable = open ? this.stable || t : 0
      if (this.stable && t - this.stable >= 450) {
        this.ready = true
        this.state = 'READY_SCANNING'
      }
      return false
    }
    if (closed && !this.start) this.start = t
    if (this.start) {
      this.state = 'HOLD_DETECTING'
      const duration = t - this.start
      if (!open && duration < 4000) return false
      this.start = this.stable = 0
      this.ready = false
      const valid =
        open &&
        duration >= (this.mode === 'Fixed' ? 650 : p.hold) &&
        duration < 4000
      if (valid && this.interrupted) {
        this.interrupted = false
        this.record('resumed', duration)
        this.state = 'RESUMED'
        return false
      }
      this.state = valid ? 'EVENT_CONFIRMED' : 'REJECTED'
      this.record(valid ? 'valid' : 'rejected', duration)
      return valid
    }
    if (
      open &&
      f.quality > 0.9 &&
      ratio > 0.94 &&
      ratio < 1.06 &&
      f.brow < this.brow + 0.15
    ) {
      const delta = Math.max(
        -0.00005,
        Math.min(0.00005, (f.ear - this.baseline) * 0.008),
      )
      this.baseline = Math.max(
        this.original * 0.95,
        Math.min(this.original * 1.05, this.baseline + delta),
      )
    }
    return false
  }
}
