# BlinkBridge Vercel release

Deploy the repository root containing vercel.json, api/, backend/ and frontend/.
This build serves the React application and a read-only FastAPI service.
The public version saves trial metrics in the current browser. It does not
synchronize results across devices or import existing SQLite records.
See [SECURITY.md](SECURITY.md) before using shared devices.

## Preview

1. After approval, push the reviewed branch and connect the repository to Vercel.
   Keep main as the production branch. Use the project root (.) and the Other
   preset. Leave build, installation and output overrides disabled so vercel.json
   controls the build. No environment variables, database or API keys are needed.
2. Create a protected preview for the reviewed branch. Alternatively, from an
   extracted release folder use the Vercel CLI with the command vercel and
   select the intended account and project. Do not use --prod for the preview.
3. In the HTTPS preview check /api/health for ready=true and storage=browser.
   Check /api/phrases and /api/tamil-matrix for readable English and Tamil.
   Verify /api/trials, /api/sessions and /docs return 404. Inspect response
   headers for Content-Security-Policy and Permissions-Policy.
4. Open / and /#control directly. Check the mascot and fonts. Deny camera
   permission and test demo mode. Then grant permission on a test device,
   check tracking and stop the camera. Inspect the console for CSP errors.
   Check the network panel for unexpected outbound requests.
5. Save a synthetic trial, reload, export CSV and clear the trial. Confirm
   no trial POST was sent. Preview and production use separate browser storage.
6. After approval promote the tested deployment. If checks regress, restore
   the last known-good deployment from Vercel Deployments and retest. Rolling
   back application code does not remove browser records or downloaded files.

## Local verification on Windows PowerShell

Run from the repository root with a current Node release supporting native
TypeScript stripping (tested with Node 26) and Python 3.14.

    npm --prefix frontend ci --legacy-peer-deps
    npm --prefix frontend audit
    npm --prefix frontend run build
    node --test frontend/trial-store.test.mjs
    python -m venv backend/.venv
    backend/.venv/Scripts/python -m pip install --upgrade pip
    backend/.venv/Scripts/python -m pip install -r backend/requirements.txt
    Push-Location backend
    ./.venv/Scripts/python -m pytest -q
    Pop-Location

Root requirements.txt pins the public Python runtime dependencies. The separate
backend/requirements.txt includes local evaluation and testing dependencies.
Vite preview alone serves static files and cannot validate Vercel functions
or response headers. The frontend uses built-in phrases if the API is offline.
