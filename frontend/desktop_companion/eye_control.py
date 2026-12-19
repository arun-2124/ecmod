"""BlinkBridge Windows OS-Wide Eye Control Companion.

Controls the Windows mouse cursor using iris (pupil) tracking, left/right eye
winks for left/right clicks, and a head shake for closing the active tab (Ctrl+W).

Default mode is --dry-run (safe preview only). Pass --live for real OS actions.
Press Esc in the preview window or slam the mouse to a corner to stop immediately.
"""

from __future__ import annotations

import argparse
import ctypes
import os
import sys
import time
from collections import deque
from pathlib import Path

import cv2
from keyboard_test import KeyboardTest
from screen_map import ScreenMap, eye_features
import numpy as np
import pyautogui
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0

MODEL_PATH = Path(__file__).resolve().parent.parent / "public" / "face.task"

# MediaPipe 478-landmark indices
LEFT_IRIS = 468
RIGHT_IRIS = 473
NOSE_TIP = 1


def _eye_aspect(pts, upper, lower, left, right) -> float:
    h = np.hypot(pts[right].x - pts[left].x, pts[right].y - pts[left].y)
    if h < 1e-6:
        return 0.35
    v = np.hypot(pts[lower].x - pts[upper].x, pts[lower].y - pts[upper].y)
    return float(v / h)


def _iris_ratio(pts, iris, a, b, axis: str) -> float:
    pa, pb, pi = pts[a], pts[b], pts[iris]
    denom = getattr(pb, axis) - getattr(pa, axis)
    if abs(denom) < 1e-6:
        return 0.5
    return float((getattr(pi, axis) - getattr(pa, axis)) / denom)



def usable(frame):
    if frame is None or frame.ndim != 3:
        return False
    image = frame[len(frame)//3::5, ::5]
    return image.mean() > 5 and image.std() > 2


def connect(index):
    blank = False
    for backend in (cv2.CAP_DSHOW, cv2.CAP_MSMF):
        name = cv2.videoio_registry.getBackendName(backend)
        cap = cv2.VideoCapture(index, backend)
        if not cap.isOpened():
            print(f"{name}: could not open camera {index}.")
            cap.release()
            continue
        good = 0
        reads = 0
        for _ in range(14):
            ok, frame = cap.read()
            if not ok:
                break
            reads += 1
            good = good+1 if usable(frame) else 0
            if good >= 3:
                return cap
        cap.release()
        if reads:
            blank = True
            print(f"{name}: received {reads} frames but no stable, usable image.")
        else:
            print(f"{name}: opened camera {index} but received no frames.")
    if blank:
        print("Check the lens cover, camera privacy key and lighting. Test in Windows Camera, then close it before retrying.")
    else:
        print("Close other camera apps and check Windows Settings > Privacy & security > Camera > desktop app access.")
        if index != 0:
            print("Try --camera 0 for the built-in webcam.")
    return None


def foreground_browser():
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = ctypes.c_void_p
    hwnd = user.GetForegroundWindow()
    if not hwnd:
        return None
    title = ctypes.create_unicode_buffer(1024)
    user.GetWindowTextW(ctypes.c_void_p(hwnd), title, len(title))
    if not title.value.endswith(("Google Chrome","Microsoft Edge","Mozilla Firefox","Brave")):
        return None
    return hwnd, title.value


def shake(history):
    values = [x for _,x in history]
    return (len(values)>8 and abs(values[-1])<.06 and
            min(values)<-.12 and max(values)>.12 and abs(values[0])<.07)


def reserve_camera(index):
    """Keep the named mutex handle until this companion process exits."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateMutexW
    create.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)
    create.restype = ctypes.c_void_p
    handle = create(None, False, f"Local\\BlinkBridgeCamera{index}")
    error = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(error)
    if error == 183:  # ERROR_ALREADY_EXISTS
        kernel.CloseHandle(ctypes.c_void_p(handle))
        return False
    return True


def open_keyboard():
    """Let the Windows shell start the accessibility keyboard."""
    try:
        os.startfile(os.path.join(os.environ["SystemRoot"], "System32", "osk.exe"))
    except OSError as exc:
        print(f"Keyboard launch failed ({exc}). Eye control will continue.")
        print("Press Windows + Ctrl + O to open the on-screen keyboard.")


class BlinkSelect:
    def __init__(self):
        self.start = None
        self.cool = 0
        self.last = 0

    def feed(self, now, closed, opened):
        if now-self.last > .25:
            self.start = None
            self.cool = now+.35
        self.last = now
        if now < self.cool:
            return False
        if self.start is None:
            if closed:
                self.start = now
            return False
        duration = now-self.start
        if opened:
            self.start = None
            self.cool = now+.4
            return .55 <= duration <= 1.6
        return False


ROWS = [list('ABCDEF'),list('GHIJKL'),list('MNOPQR'),list('STUVWX'),
        ['Y','Z','SPACE','DELETE','.','?']]


class Scan:
    def __init__(self):
        self.row = None
        self.index = 0
        self.next = 0

    def tick(self, now, select, freeze):
        if select:
            key = None
            if self.row is None:
                self.row = self.index
            else:
                if self.index < len(ROWS[self.row]):
                    key = ROWS[self.row][self.index]
                self.row = None
            self.index = 0
            self.next = now+1.65
            return key
        if freeze:
            self.next = max(self.next,now+.22)
        elif now >= self.next:
            count = len(ROWS) if self.row is None else len(ROWS[self.row])+1
            self.index = (self.index+1)%count if self.next else 0
            self.next = now+1.25

    def draw(self, frame):
        for i,row in enumerate(ROWS):
            for j,key in enumerate(row+['BACK']):
                if j==len(row) and self.row!=i:
                    continue
                active = (self.row is None and i==self.index) or (self.row==i and j==self.index)
                x,y = 6+j*89,100+i*62
                cv2.rectangle(frame,(x,y),(x+85,y+56),(0,140,255) if active else (45,54,38),-1)
                cv2.putText(frame,key,(x+6,y+36),0,.59,(0,0,0) if active else (245,245,235),2)


def steering_delta(offset, deadzone, dt):
    # Velocity control: center stops the pointer, larger deviations accelerate.
    strength = min(1., max(0., (abs(offset)-deadzone)/(deadzone*3)))
    return float(np.sign(offset))*strength**1.6*850*min(.07,max(0.,dt))


def main() -> int:
    parser = argparse.ArgumentParser(description="BlinkBridge Desktop Eye Control")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--dry-run", action="store_true", help="Preview only (default)")
    mode_group.add_argument("--live", action="store_true", help="Enable real Windows mouse/key actions")
    parser.add_argument("--camera", type=int, default=0, help="Webcam index (default: 0)")
    parser.add_argument("--keyboard", action="store_true", help="Open Windows on-screen keyboard in live mode")
    parser.add_argument("--probe", action="store_true", help="Test for usable camera frames and exit")
    parser.add_argument("--scan", action="store_true", help="Select rows and letters with both eyes. No mouse movement.")
    parser.add_argument("--winks", action="store_true", help="Use separate left and right winks instead of both eyes")
    parser.add_argument("--steer", action="store_true", help="Relative cursor steering. Look back to center to stop.")
    parser.add_argument("--screen", action="store_true", help="Calibrate absolute screen coordinates with 9 targets and 4 checks")
    parser.add_argument("--keyboard-test", action="store_true", help="Full-screen gaze typing exercises with no OS input")
    args = parser.parse_args()
    if args.keyboard_test:
        if args.live or args.keyboard or args.winks or args.probe:
            parser.error("--keyboard-test is a standalone dry run. Do not combine with --live, --keyboard, --winks or --probe.")
        args.screen = True
    if args.screen and (args.steer or args.scan):
        parser.error("--screen is separate from --steer and --scan")
    if args.scan and args.steer:
        parser.error("Choose --scan or --steer")

    if args.scan and (args.winks or args.keyboard):
        parser.error("Use --scan alone without --keyboard or --winks")
    blink = BlinkSelect()
    scan = Scan()
    history = deque(maxlen=7)
    target_window = None
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = ctypes.c_void_p
    notice = ""
    notice_end = 0
    live_mode = bool(args.live)
    if not reserve_camera(args.camera):
        print(f"BlinkBridge is already using camera {args.camera}. Press Esc in the existing Desktop Companion window, wait for it to exit, then retry.")
        return 1

    if not MODEL_PATH.exists():
        print(f"Missing MediaPipe model at: {MODEL_PATH}")
        return 1

    base_options = mp_python.BaseOptions(model_asset_path=str(MODEL_PATH))
    options = mp_vision.FaceLandmarkerOptions(
        base_options=base_options,
        output_face_blendshapes=False,
        running_mode=mp_vision.RunningMode.VIDEO,
        num_faces=1,
    )

    screen_w, screen_h = pyautogui.size()
    practice = KeyboardTest(screen_w,screen_h) if args.keyboard_test else None
    cap = connect(args.camera)
    if cap is None:
        return 1
    if args.probe:
        print("Usable video received. Face detection not tested.")
        cap.release()
        return 0
    if live_mode and args.keyboard and not args.screen:
        open_keyboard()
    paused = down = False
    armed = None
    until = last_frame = neutral = 0.

    actual_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    actual_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"Opened webcam {args.camera} ({actual_w}x{actual_h}).")

    # Smoothing & gesture state
    cur_x, cur_y = screen_w / 2, screen_h / 2
    if args.steer:
        cur_x,cur_y=pyautogui.position()
    wink_threshold = 0.19
    open_threshold = 0.25
    left_wink_start = None
    right_wink_start = None
    last_click_time = 0.0
    last_shake_time = 0.0
    nose_history: deque[tuple[float, float]] = deque()
    center_rx, center_ry = 0.5, 0.5
    calibrated = False
    cal_samples: list[tuple[float, float]] = []
    status_text = "Look at screen center for 2s to calibrate..."

    print(f"BlinkBridge Desktop Companion started ({'LIVE' if live_mode else 'DRY-RUN'}). Press Esc to quit.")

    with mp_vision.FaceLandmarker.create_from_options(options) as landmarker:
        if args.scan:
            cv2.namedWindow("BlinkBridge Desktop Companion")
            cv2.setWindowProperty("BlinkBridge Desktop Companion",cv2.WND_PROP_TOPMOST,1)
        window = "BlinkBridge Desktop Companion"
        mapping = ScreenMap(screen_w,screen_h)
        def fullscreen():
            cv2.namedWindow(window,cv2.WINDOW_NORMAL)
            cv2.moveWindow(window,0,0)
            cv2.setWindowProperty(window,cv2.WND_PROP_FULLSCREEN,cv2.WINDOW_FULLSCREEN)
        if args.screen:
            fullscreen()
        start_wall = time.monotonic()
        failed_reads = 0
        while True:
            keydown = lambda k: bool(ctypes.windll.user32.GetAsyncKeyState(k) & 0x8000)
            if keydown(27) or (live_mode and tuple(pyautogui.position()) in pyautogui.FAILSAFE_POINTS):
                break
            pressed = keydown(120)
            if pressed and not down:
                paused = not paused
            down = pressed
            ok, frame = cap.read()
            if not ok or not usable(frame):
                left_wink_start = right_wink_start = armed = None
                nose_history.clear()
                neutral = 0
                blink = BlinkSelect()
                history.clear()
                mapping.interrupt()
                if practice:
                    practice.interrupt()
                scan = Scan()
                failed_reads += 1
                if failed_reads >= 25:
                    print("Camera stopped returning frames (make sure no browser tab is holding the webcam).")
                    break
                time.sleep(0.05)
                continue
            failed_reads = 0
            frame = cv2.flip(frame, 1)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            ts_ms = int((time.monotonic() - start_wall) * 1000)
            now = time.monotonic()

            result = landmarker.detect_for_video(mp_image, ts_ms)
            if paused or now-last_frame > .3 or time.monotonic()-now>.25 or not result.face_landmarks or len(result.face_landmarks[0])<478:
                armed = None
                neutral = 0
                blink = BlinkSelect()
                history.clear()
                mapping.interrupt()
                if practice:
                    practice.interrupt()
                scan = Scan()
                cal_samples.clear()
                left_wink_start = None
                right_wink_start = None
                nose_history.clear()
                status_text = "PAUSED: F9 to resume" if paused else "PAUSED: No reliable tracking"
            else:
                pts = result.face_landmarks[0]
                if len(pts) < 478:
                    status_text = "PAUSED: Iris landmarks unavailable"
                else:
                    left_ear = _eye_aspect(pts, 159, 145, 33, 133)
                    right_ear = _eye_aspect(pts, 386, 374, 362, 263)

                    rx = (_iris_ratio(pts, LEFT_IRIS, 33, 133, "x") + _iris_ratio(pts, RIGHT_IRIS, 362, 263, "x")) / 2.0
                    ry = (_iris_ratio(pts, LEFT_IRIS, 159, 145, "y") + _iris_ratio(pts, RIGHT_IRIS, 386, 374, "y")) / 2.0

                    if args.steer:
                        def vertical(i,a,b):
                            return (pts[i].y-(pts[a].y+pts[b].y)/2)/max(.01,pts[b].x-pts[a].x)
                        ry = (vertical(468,33,133)+vertical(473,362,263))/2
                    eyes_open = min(left_ear,right_ear)>open_threshold
                    if args.screen:
                        rx,ry=eye_features(pts,frame.shape[1],frame.shape[0])
                    if args.screen and not calibrated:
                        if min(left_ear,right_ear)>.16:
                            mapping.feed(now,(rx,ry,left_ear,right_ear))
                        else:
                            mapping.interrupt()
                        if mapping.ready:
                            calibrated=True
                            baseline=np.median(mapping.points,axis=0)
                            open_threshold=min(baseline[2:])*.81
                            wink_threshold=min(baseline[2:])*.59
                            if live_mode:
                                cv2.setWindowProperty(window,cv2.WND_PROP_FULLSCREEN,cv2.WINDOW_NORMAL)
                                cv2.resizeWindow(window,480,360)
                                if args.keyboard:
                                    open_keyboard()
                    elif not calibrated and not eyes_open:
                        cal_samples.clear()
                        status_text = "Open both eyes to calibrate"
                    elif not calibrated:
                        cal_samples.append((rx, ry, left_ear, right_ear))
                        status_text = f"Calibrating center... {len(cal_samples)}/45"
                        if len(cal_samples) >= 45:
                            center_rx = float(np.median([s[0] for s in cal_samples]))
                            center_ry = float(np.median([s[1] for s in cal_samples]))
                            baseline = np.median(cal_samples,axis=0)
                            open_threshold = min(baseline[2:])*.81
                            wink_threshold = min(baseline[2:])*.59
                            calibrated = True
                            status_text = f"{'LIVE' if live_mode else 'DRY-RUN'} ACTIVE"
                    elif neutral < 8:
                        neutral = neutral+1 if eyes_open else 0
                        status_text = "Hold steady with eyes open"
                    else:
                        if armed and (now>until or foreground_browser()!=armed):
                            armed = None
                        status_text = "Shake again to close browser tab" if armed else "Tracking"
                        if max(left_ear,right_ear)<=open_threshold:
                            left_wink_start = right_wink_start = None
                        if not args.winks:
                            before = blink.start
                            hit = blink.feed(now,max(left_ear,right_ear)<wink_threshold,eyes_open)
                            if before is None and blink.start is not None:
                                target_window = user.GetForegroundWindow()
                            if hit and target_window != user.GetForegroundWindow():
                                hit = False
                            if practice:
                                if before is None and blink.start is not None:
                                    practice.close()
                                if before is not None and blink.start is None:
                                    practice.release(hit)
                            elif args.scan:
                                status_text = "Select row" if scan.row is None else "Select key"
                                key_name = scan.tick(now,hit,not eyes_open or blink.start is not None)
                                if key_name:
                                    notice = "Selected "+key_name
                                    notice_end = now+.8
                                    if live_mode and target_window == user.GetForegroundWindow():
                                        if key_name in ("SPACE","DELETE"):
                                            pyautogui.press("space" if key_name=="SPACE" else "backspace")
                                        else:
                                            pyautogui.write(key_name.lower())
                            elif hit and not armed:
                                notice = "Left click"
                                notice_end = now+.8
                                if live_mode:
                                    pyautogui.click(button="left")
                            if blink.start is not None:
                                status_text = "Hold both eyes closed" if now-blink.start<.55 else "Reopen to select"
                            if now < notice_end:
                                status_text = notice
                        if not eyes_open:
                            history.clear()
                        if not args.scan and eyes_open and not armed and blink.start is None and now>=blink.cool and left_wink_start is None and right_wink_start is None:
                            history.append((rx,ry))
                            if len(history)>=5:
                                mx,my=np.median(history,axis=0)
                                if args.steer:
                                    dx=steering_delta(mx-center_rx,.025,now-last_frame)
                                    dy=steering_delta(my-center_ry,.014,now-last_frame)
                                    if abs(rx-center_rx)<.025 and abs(ry-center_ry)<.014:
                                        dx=dy=0
                                    cur_x=float(np.clip(cur_x+dx,1,screen_w-2))
                                    cur_y=float(np.clip(cur_y+dy,1,screen_h-2))
                                    if live_mode and (dx or dy):
                                        pyautogui.moveTo(round(cur_x),round(cur_y))
                                    if not live_mode:
                                        status_text=f"Preview pointer {int(cur_x)}, {int(cur_y)}"
                                else:
                                    if args.screen:
                                        tx,ty=np.clip(mapping.predict((mx,my)),1,mapping.size-2)
                                    else:
                                        tx = np.clip((mx-center_rx)*4.5+.5,.005,.995)*screen_w
                                        ty = np.clip((my-center_ry)*4.5+.5,.005,.995)*screen_h
                                    distance = np.hypot(tx-cur_x,ty-cur_y)
                                    if distance>18:
                                        alpha = min(.16,32/distance)
                                        cur_x += (tx-cur_x)*alpha
                                        cur_y += (ty-cur_y)*alpha
                                        if live_mode:
                                            pyautogui.moveTo(cur_x,cur_y)

                        if practice and eyes_open and len(history)>=5 and blink.start is None:
                            practice.track(now,cur_x,cur_y)
                        if args.winks:
                            # Left eye single wink -> Left Click
                            if left_ear < wink_threshold and right_ear > open_threshold:
                                right_wink_start = None
                                if left_wink_start is None:
                                    left_wink_start = now
                            else:
                                if left_wink_start is not None and eyes_open:
                                    held = now - left_wink_start
                                    left_wink_start = None
                                    if eyes_open and not armed and 0.20 <= held <= 0.80 and now - last_click_time > 0.65:
                                        last_click_time = now
                                        status_text = "LEFT WINK -> LEFT CLICK"
                                        print(status_text)
                                        if live_mode:
                                            pyautogui.click(button="left")

                            # Right eye single wink -> Right Click
                            if right_ear < wink_threshold and left_ear > open_threshold:
                                left_wink_start = None
                                if right_wink_start is None:
                                    right_wink_start = now
                            else:
                                if right_wink_start is not None and eyes_open:
                                    held = now - right_wink_start
                                    right_wink_start = None
                                    if eyes_open and not armed and 0.20 <= held <= 0.80 and now - last_click_time > 0.65:
                                        last_click_time = now
                                        status_text = "RIGHT WINK -> RIGHT CLICK"
                                        print(status_text)
                                        if live_mode:
                                            pyautogui.click(button="right")

                        if not args.scan and not practice:
                            # Head shake -> Close active tab (Ctrl+W)
                            span = max(.01,pts[263].x-pts[33].x)
                            yaw = (pts[1].x-(pts[33].x+pts[263].x)/2)/span
                            nose_history.append((now,yaw))
                            while nose_history and now-nose_history[0][0]>1.5:
                                nose_history.popleft()
                            if now-last_shake_time>.65 and shake(nose_history):
                                nose_history.clear()
                                last_shake_time=now
                                target=foreground_browser() if live_mode else "simulation"
                                if target and target==armed and now<until:
                                    armed=None
                                    print("Confirmed shake -> Ctrl+W")
                                    if live_mode and foreground_browser()==target:
                                        pyautogui.hotkey("ctrl","w")
                                    neutral=0
                                elif target:
                                    armed=target
                                    until=now+4
                                    print("Shake again within four seconds to confirm")
                                else:
                                    print("No recognized browser in foreground. Ignored.")

                    # Draw live iris tracking dots on preview
                    fh, fw = frame.shape[:2]
                    for idx in (LEFT_IRIS, RIGHT_IRIS):
                        ix, iy = int(pts[idx].x * fw), int(pts[idx].y * fh)
                        cv2.circle(frame, (ix, iy), 4, (0, 220, 120), -1)

            if args.scan:
                frame=cv2.resize(frame,(640,480))
                if calibrated and neutral>=8 and not paused:
                    scan.draw(frame)
                cv2.putText(frame,"Focus text field | Hold both eyes closed 0.7s | BACK cancels",(8,74),0,.52,(255,255,255),1)
            last_frame=now
            cv2.putText(frame, ("LIVE " if live_mode else "TEST ")+status_text, (18, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.72, (0, 118, 255), 2)
            cv2.putText(frame, "F9: Pause | Esc: Quit | R: Reset | Corner: Stop", (18, frame.shape[0] - 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (230, 230, 210), 1)
            if practice and calibrated:
                frame=practice.draw((cur_x,cur_y),status_text,neutral>=8 and not paused)
            elif args.screen and (not calibrated or not live_mode):
                frame=mapping.draw(paused,(cur_x,cur_y),status_text)
            cv2.imshow(window, frame)
            key = cv2.waitKey(1) & 0xFF
            if key == 27 or cv2.getWindowProperty("BlinkBridge Desktop Companion",cv2.WND_PROP_VISIBLE)<1:
                break
            if practice and calibrated and key in (ord("t"),ord("T"),ord("n"),ord("N")):
                if key in (ord("n"),ord("N")):
                    practice.task=(practice.task+1)%len(practice.tasks)
                practice.reset()
                blink=BlinkSelect()
                history.clear()
                neutral=0
            if key in (ord("r"), ord("R")):
                armed = left_wink_start = right_wink_start = None
                neutral = 0
                blink = BlinkSelect()
                history.clear()
                mapping.interrupt()
                if practice:
                    practice.interrupt()
                scan = Scan()
                nose_history.clear()
                calibrated = False
                if args.screen:
                    mapping=ScreenMap(screen_w,screen_h)
                    fullscreen()
                cal_samples.clear()
                status_text = "Look at screen center for 2s to calibrate..."

    cap.release()
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
