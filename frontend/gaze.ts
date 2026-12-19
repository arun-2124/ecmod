export class Gesture {
  last = -1;
  start = -1;
  blink = -1000;
  l = 0;
  r = 0;
  cool = 0;
  reset() {
    this.last = this.start = -1;
    this.blink = -1000;
    this.l = this.r = this.cool = 0;
  }
  update(
    t: number,
    left: number,
    right: number,
  ): "left" | "right" | "double" | null {
    if (t - this.last > 260) this.reset();
    this.last = t;
    if (t < this.cool) return null;
    if (this.start < 0 && Math.max(left, right) > 0.62) this.start = t;
    if (this.start < 0) return null;
    this.l = Math.max(left, this.l);
    this.r = Math.max(right, this.r);
    if (Math.max(left, right) > 0.31) return null;
    const dt = t - this.start,
      l = this.l,
      r = this.r;
    this.l = this.r = 0;
    this.start = -1;
    if (dt >= 60 && dt <= 380 && Math.min(l, r) > 0.56) {
      if (t - this.blink < 650 && t - this.blink > 145) {
        this.blink = -1000;
        this.cool = t + 650;
        return "double";
      }
      this.blink = t;
    } else {
      this.blink = -1000;
      if (dt >= 180 && dt <= 850 && Math.min(l, r) < 0.45) {
        this.cool = t + 450;
        return l > r ? "left" : "right";
      }
    }
    return null;
  }
}
