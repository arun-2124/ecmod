# BlinkBridge desktop companion

Use the existing activated virtual environment in D:\CODE-7\desktop_companion. Run only one session at a time. Esc exits. F9 toggles pause while camera frames are arriving.

## Scan typing without aiming or winking

Run python eye_control.py --dry-run --scan first. Look at the center with eyes open for calibration. Watch the orange highlight. Close both eyes for about 0.7 seconds and reopen to choose a row. Repeat for a letter. BACK returns to row selection. DELETE is Backspace. Short blinks and holds longer than 1.6 seconds are ignored.

After practice, exit and run python eye_control.py --live --scan. Focus an empty Notepad document. The scan panel stays on top and sends keys to the focused application. Pause before switching applications. Use an empty test document first. No pointer movement or tab closing in this mode.

## Windows pointer

Run python eye_control.py --dry-run or python eye_control.py --live --keyboard. Use a deliberate both-eye closure for a left click. Optional --winks replaces that gesture with individual left and right winks. The pointer uses median filtering and speed limiting. Two head shakes within four seconds can send Ctrl+W to a recognized foreground browser. Avoid testing on unsaved work.

## Optional steering on the primary monitor

Run python eye_control.py --dry-run --steer and calibrate looking straight ahead. Look toward an edge to move the preview coordinates. Return your gaze to center to stop. After testing, exit and run python eye_control.py --live --steer --keyboard. The pointer remains where it stops. Close both eyes for about 0.7 seconds and reopen for a left click. Optional --winks replaces this with individual wink clicks. Keep a helper available for initial testing. This mode does not implement drag, scrolling or multiple monitors.
