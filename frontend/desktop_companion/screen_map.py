"""Calibrate iris measurements against physical primary-screen pixels."""
import numpy as np
import cv2


def eye_features(pts, width, height):
    """Measure each iris relative to the eye corners in camera pixels."""
    def point(i):
        return np.array([pts[i].x * width, pts[i].y * height])

    def eye(a, b, iris):
        left, right = point(a), point(b)
        axis = right - left
        delta = point(iris) - (left + right) / 2
        return np.array([delta @ axis, delta @ [-axis[1], axis[0]]]) / max(1., axis @ axis)

    return (eye(33, 133, 468) + eye(362, 263, 473)) / 2


class ScreenMap:
    train = [(x,y) for y in (.1,.5,.9) for x in (.1,.5,.9)]
    check = [(.3,.3),(.7,.7),(.7,.3),(.3,.7)]

    def __init__(self, width, height):
        self.size = np.array([width,height])
        self.points = []
        self.samples = []
        self.start = None
        self.ready = False
        self.error = None
        self.message = "Look at each orange dot. Keep your head still."
        self.progress = 0.

    def interrupt(self):
        self.start = None
        self.samples.clear()
        self.progress = 0.

    def predict(self, observation):
        return (np.append(observation,1.) @ self.coef) * self.size

    def finish(self):
        data = np.array(self.points)
        design = np.column_stack((data[:9,:2], np.ones(9)))
        self.coef = np.linalg.lstsq(design, self.train, rcond=None)[0]
        residual = np.array([self.predict(p[:2]) for p in data[9:]]) - self.size*np.array(self.check)
        errors = np.linalg.norm(residual,axis=1)
        self.error = float(np.median(errors))
        print(f"Validation error: median {self.error:.0f} px, worst {max(errors):.0f} px")
        self.ready = (np.linalg.matrix_rank(design)==3 and
                      self.error <= .08*min(self.size) and max(errors)<=.16*min(self.size))
        if not self.ready:
            self.message = f"Calibration missed targets ({self.error:.0f} px median). R: retry   Esc: exit"

    def feed(self, now, obs):
        if self.error is not None:
            return
        if self.start is None:
            self.start = now
        if now-self.start < .65:
            return
        self.samples.append(obs)
        self.progress = min(len(self.samples)/18,1.)
        if len(self.samples)<18:
            return
        center = np.median(self.samples,axis=0)
        spread = np.linalg.norm(np.array(self.samples)[:,:2]-center[:2],axis=1)
        if np.count_nonzero(spread<.025)>=14:
            self.points.append(center)
            self.message = "Look at the next dot"
        else:
            self.message = "Hold steady. Repeat this dot."
        self.interrupt()
        if len(self.points)==13:
            self.finish()

    def draw(self, paused, pointer, status):
        w,h = self.size
        canvas = np.full((h,w,3),(28,35,25),np.uint8)
        if self.ready:
            x,y=map(int,pointer)
            cv2.circle(canvas,(x,y),14,(0,150,255),3)
            cv2.drawMarker(canvas,(x,y),(255,255,255),cv2.MARKER_CROSS,18,2)
            title=f"TEST ONLY   {x}, {y} px   Median error {self.error:.0f} px   {status}"
        elif self.error is None:
            i=len(self.points)
            pos=tuple((self.size*(self.train+self.check)[i]).astype(int))
            cv2.circle(canvas,pos,13,(0,128,255),-1)
            cv2.circle(canvas,pos,3,(255,255,255),-1)
            cv2.ellipse(canvas,pos,(23,23),-90,0,360*self.progress,(255,240,220),4)
            title=f"{'Learn' if i<9 else 'Verify'} {i+1}/13   {self.message}"
        else:
            title=self.message
        if paused:
            title="Paused: press F9 to resume"
        scale=min(.75,w/1450)
        cv2.putText(canvas,title,(15,32),0,scale,(240,245,245),2,cv2.LINE_AA)
        cv2.putText(canvas,"Esc: exit    R: recalibrate    F9: pause",(15,h-15),0,scale,(200,220,200),1)
        return canvas
