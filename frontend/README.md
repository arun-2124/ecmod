# BlinkBridge

Use Node.js 26 and run `npm ci --legacy-peer-deps` then `npm run dev`. Open the localhost URL printed by Vite in Chrome with WebGL 2 enabled. Run `npm run build` then `npm run preview` to test the compiled app with the local SQLite API. Choose Phrase Board for simulation, Get Started for camera input, or 3D Dashboard for model inspection.

## Face dashboard

Drag to orbit, pinch or scroll to zoom, and use the upper-right viewport button to reset the camera. The dock captures the rendered model as a PNG. The four-second scan visualizes a sweep across the existing model. The point cloud samples mesh vertices, and the graph shows recent measured frame rates.

The built-in Atlas head uses the [Three.js Face Cap example asset](https://github.com/mrdoob/three.js/blob/dev/examples/models/gltf/facecap.glb). KTX2 decoding files come from the Three.js basis library. Upload self-contained GLB files up to 80 MB. Expressions depend on compatible Face Cap morph names on the largest mesh, and eye movement depends on the named eye groups. Restore Atlas returns to the included head.

Open Settings and choose the communication site or visit `/?mode=gallery` to access the original BlinkBridge demo.

## Camera
Choose Start camera and allow video. Center your face in even light and keep your eyes open for three seconds. Wait for Scanning. Close both eyes for at least 650 ms and reopen to choose the highlighted item. Scanning freezes during the hold. Settings cycles input, timing, language, suggestions, motion and voice. In Single Switch mode use Enter or Space. Choose Break and activate Resume scanning to return.

Select phrases or letter rows and characters to build a draft. Select Confirm to Speak separately. Speech depends on installed or browser-provided voices. Camera inference runs locally. Tracking quality is a motion and geometry estimate.

## Demo
Demo runs on launch and after camera access fails. Wait for Scanning. Hold Space for about one second and release to select. L toggles dim lighting, C toggles camera cover and H toggles head motion. These are engineering controls.

For the interruption test hold Space, press C, release Space and press C again. In Recovery mode wait for neutral, then hold and release once to resume. Verify the draft stays unchanged. The next complete gesture selects once. Alternatively use Diagnostics → Simulate cover mid-gesture. Close Diagnostics to operate the board.

## Local evaluation

With Long Blink selected, open Diagnostics and choose Fixed (EAR reference 0.30 and 650 ms), Calibrated (personal baseline), or Recovery (personal baseline and resume-only gesture). Wait for calibration, start a trial, close the drawer and perform the same task in each condition. Reopen Diagnostics to finish. Enter observed attempts, misses, accidental actions and completion before saving. Timing includes opening and closing the drawer. Results separate simulation and camera input. The CSV contains the most recent 500 trials.

The Vite service accepts loopback requests at GET /api/health, GET and POST /api/trials, and GET /api/trials.csv. SQLite stores aggregate trials under ~/.blinkbridge/trials.sqlite. Access is local to the computer and shared by its browser sessions. Use a separate authenticated service before hosting publicly. No API key is required. Drafts, frames and speech are handled locally. Local voices depend on the operating system.
