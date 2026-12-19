export class BothEyes {
  start = -1;
  last = -1;
  neutral = -1;
  ready = false;
  reset() {
    this.start = this.last = this.neutral = -1;
    this.ready = false;
  }
  feed(t: number, left: number, right: number) {
    if (this.last >= 0 && t - this.last > 260) this.reset();
    this.last = t;
    const open = Math.max(left, right) < 0.34;
    if (!this.ready) {
      if (!open) this.neutral = -1;
      else if (this.neutral < 0) this.neutral = t;
      else if (t - this.neutral >= 400) this.ready = true;
      return false;
    }
    if (this.start < 0) {
      if (Math.min(left, right) > 0.58) this.start = t;
      return false;
    }
    const duration = t - this.start;
    if (duration > 1600) {
      this.reset();
      return false;
    }
    if (!open) return false;
    this.start = -1;
    if (duration < 550) return false;
    this.reset();
    return true;
  }
}
