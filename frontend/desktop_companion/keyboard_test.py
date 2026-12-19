"""Local-only gaze keyboard exercise. No system input or disk storage."""
import cv2
import numpy as np


class KeyboardTest:
    tasks = ("HI", "HELLO", "I NEED WATER", "")
    keys = tuple("ABCDEFGHIJKLMNOPQRSTUVWXYZ") + ("Space", "Delete", ".", "?")

    def __init__(self, width, height):
        self.w, self.h = width, height
        self.dx, self.dy = width*.94/6, height*.65/5
        self.task = 0
        self.reset()

    def reset(self):
        self.text = ""
        self.correct = self.attempts = self.deletes = 0
        self.interrupt()

    def interrupt(self):
        self.focus = self.locked = None
        self.since = 0
        self.ready = False

    @property
    def target(self):
        return self.tasks[self.task]

    @property
    def done(self):
        return bool(self.target and self.text == self.target)

    def center(self, i):
        return (round(.03*self.w+(i%6+.5)*self.dx),
                round(.26*self.h+(i//6+.5)*self.dy))

    def track(self, now, x, y):
        if self.done:
            return
        if self.focus is not None:
            cx,cy = self.center(self.focus)
            if abs(x-cx)<.55*self.dx and abs(y-cy)<.55*self.dy:
                self.ready = now-self.since >= .25
                return
        col = int((x-.03*self.w)//self.dx)
        row = int((y-.26*self.h)//self.dy)
        self.focus = row*6+col if 0<=col<6 and 0<=row<5 else None
        self.ready = False
        self.since = now

    def close(self):
        self.locked = self.focus if self.ready else None

    def release(self, valid):
        key = self.locked
        self.interrupt()
        if not valid or key is None or self.done:
            return
        value = self.keys[key]
        if value == "Delete":
            self.text = self.text[:-1]
            self.deletes += 1
            return
        char = " " if value == "Space" else value
        self.attempts += 1
        if self.target and self.target.startswith(self.text+char):
            self.correct += 1
        self.text += char

    def draw(self, pointer, status, active):
        w,h = self.w,self.h
        canvas = np.full((h,w,3),(26,32,22),np.uint8)
        pale,orange,ink = (211,229,226),(5,125,255),(19,24,15)
        unit = min(w/1280,h/720)
        def label(msg,x,y,size,color=pale,middle=False):
            scale = size*unit
            thick = max(1,round(scale*1.6))
            (tw,th),_ = cv2.getTextSize(msg,0,scale,thick)
            cv2.putText(canvas,msg,(int(x-tw/2 if middle else x),int(y+th/2)),0,scale,color,thick,cv2.LINE_AA)
        label("BLINKBRIDGE   /   KEYBOARD TEST",.03*w,.045*h,.65,orange)
        score = f"{self.correct}/{self.attempts} correct" if self.target else f"{self.attempts} entries"
        label(f"{score}    {self.deletes} deletes",.61*w,.045*h,.65)
        label("Type: "+self.target if self.target else "Free typing",.03*w,.115*h,1)
        label((self.text[-20:] or "_")+"|",.03*w,.20*h,.98,orange)
        hint = "Hold both eyes closed for 0.7 s" if self.ready else "Look at a key until it turns orange"
        if self.locked is not None:
            hint = "Key locked. Reopen after 0.7 s"
        if self.done:
            hint = "Complete! Press N for next task"
        label(hint if active else status,.53*w,.17*h,.7)
        for i,key in enumerate(self.keys):
            cx,cy = self.center(i)
            a,b = round(self.dx*.477),round(self.dy*.45)
            selected = active and i==self.focus
            color = orange if selected and self.ready else (108,176,205) if selected else pale
            cv2.rectangle(canvas,(cx-a,cy-b),(cx+a,cy+b),color,-1)
            label(key,cx,cy,1.4 if len(key)==1 else 1,ink,True)
        if active and not self.done:
            cv2.circle(canvas,tuple(map(int,pointer)),max(5,round(11*unit)),(165,55,40),3,cv2.LINE_AA)
        label("N  Next exercise     T  Try again     R  Recalibrate     F9  Pause     Esc  Exit",.03*w,.955*h,.68)
        return canvas
