# BlinkBridge desktop companion

Use the existing activated virtual environment in D:\CODE-7\desktop_companion. Run only one session at a time. Esc exits. F9 toggles pause while camera frames are arriving.

## Scan typing without aiming or winking

Run python eye_control.py --dry-run --scan first. Look at the center with eyes open for calibration. Watch the orange highlight. Close both eyes for about 0.7 seconds and reopen to choose a row. Repeat for a letter. BACK returns to row selection. DELETE is Backspace. Short blinks and holds longer than 1.6 seconds are ignored.

After practice, exit and run python eye_control.py --live --scan. Focus an empty Notepad document. The scan panel stays on top and sends keys to the focused application. Pause before switching applications. Use an empty test document first. No pointer movement or tab closing in this mode.

## Windows pointer

Run python eye_control.py --dry-run or python eye_control.py --live --keyboard. Use a deliberate both-eye closure for a left click. Optional --winks replaces that gesture with individual left and right winks. The pointer uses median filtering and speed limiting. Two head shakes within four seconds can send Ctrl+W to a recognized foreground browser. Avoid testing on unsaved work.

## Optional steering on the primary monitor

Run python eye_control.py --dry-run --steer and calibrate looking straight ahead. Look toward an edge to move the preview coordinates. Return your gaze to center to stop. After testing, exit and run python eye_control.py --live --steer --keyboard. The pointer remains where it stops. Close both eyes for about 0.7 seconds and reopen for a left click. Optional --winks replaces this with individual wink clicks. Keep a helper available for initial testing. This mode does not implement drag, scrolling or multiple monitors.

## Screen-point calibration

Run python eye_control.py --dry-run --screen. Follow the orange dots on the primary display without moving your head. Nine dots train an affine mapping from normalized eye position to monitor pixels. Four more dots independently check it. The preview crosshair only simulates the cursor. The reported pixel error measures calibration under these conditions and does not guarantee precise clicks.

Press R to repeat calibration or Esc to exit. If tracking is stable, run python eye_control.py --live --screen --keyboard to calibrate again and enable Windows input. No calibration images or profiles are saved. Recalibrate after moving your head, laptop or camera. If the webcam cannot distinguish small targets, use --scan instead.

## Full-screen typing test

Run python eye_control.py --keyboard-test in the activated environment. Close any other camera session first. Look at the nine training targets and four verification dots. If calibration fails, press R to retry. After validation, watch the blue ring and wait for the desired key to turn orange. Hold both eyes closed for about 0.7 seconds, then reopen. The selected key is locked at blink onset.

Practise HI, HELLO and I NEED WATER, followed by free typing. N advances, T starts the exercise over, R recalibrates, F9 pauses and Esc exits. Correct counts measure character entries matching the requested prefix. Wrong characters count as attempts even after correction. Delete is counted separately. No external clicks or keyboard output are generated. Run python -m unittest test_practice for synthetic checks.
