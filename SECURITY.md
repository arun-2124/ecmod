# BlinkBridge security policy

## Reporting a problem

Use GitHub's private vulnerability reporting option under Security if enabled.
Otherwise contact a project maintainer privately. If you cannot reach one, open
a public issue requesting a private contact channel without technical details.
Include the affected commit, browser, expected behavior and a minimal reproduction
using synthetic inputs. Never send personal messages, webcam images, credentials,
participant identifiers or real trial exports.

## Public deployment boundary

- Only the GET routes for health, phrase presets and Tamil character data belong
  on Vercel. The public service has no database connection or admin credential.
  Keep the evaluation server, development middleware and desktop mouse companion
  off the public network. Never point a deployment at backend/app/main.py.
- Camera frames are processed in the browser. Only allow camera access on the
  intended HTTPS origin. Revoke access in site settings after shared-device use.
  Device speech synthesis may use a network voice. Avoid sensitive phrases
  unless you have confirmed the selected voice works offline.
- Production trial metrics stay in localStorage under blinkbridge.trials.v1
  for up to 500 records per origin and browser profile. They persist across
  visits, are readable by same-origin scripts and can be modified locally.
  Do not rely on them for verified research results. Use Clear saved trials
  after a shared session. Clear site data to remove preferences as well.
  Downloaded CSV files must be handled and deleted separately.
- Never commit secrets or put them in VITE_ variables. Revoke exposed keys,
  rotate them at the provider and review logs before restoring service.
  Restrict preview access and project membership to the intended reviewers.
- Local development may write trial results to ~/.blinkbridge/trials.sqlite.
  The separate evaluation backend stores data in backend/data by default.
  Protect these files with OS access controls. Keep both servers on loopback.
  Public collection would require authenticated, authorized access, durable
  storage, retention rules and a separate privacy review.

## Release checks

Run the checks in [DEPLOYMENT.md](DEPLOYMENT.md) after dependency or routing
changes. Review all frontend/public files as publicly downloadable. The CSP
permits WebAssembly for tracking and inline styles for animated components.
Keep script sources restricted and avoid third-party analytics on camera pages.
If a release exposes data, restrict access immediately, roll back, preserve
redacted evidence and privately notify the maintainers.

This prototype is not clinically validated. Keep another communication method
available for urgent needs.
