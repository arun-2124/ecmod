# BlinkBridge public preview

[Deployment guide](DEPLOYMENT.md) | [Security and privacy](SECURITY.md)

The Vercel version uses browser-local trial storage and a read-only public API. The evaluation server described below runs separately on localhost.

# Oculatch — Interruption-Safe Single-Gesture AAC

**Oculatch** is a browser-local augmentative and alternative communication (AAC) prototype with an interruption-aware gesture safety state machine, onset-locked scanning, bilingual English/Tamil support (including a 2-step frequency-ordered Tamil *Uyir-Mei* matrix), and a reproducible 3-detector evaluation backend (`FIXED` vs. `CALIBRATED` vs. `CALIBRATED_RECOVERY`).

> **Status:** Hackathon engineering prototype and evaluation framework. Not clinically validated and not an emergency communication or medical device.

---

## Repository Structure
```text
ESCMOD/
├── backend/              # FastAPI + Pydantic v2 + SQLite backend (Sudeshna)
│   ├── app/              # Modular API, services, detectors, privacy firewall
│   ├── data/             # Seeded bilingual EN/TA phrases + SQLite DB runtime path
│   ├── tests/            # Automated Pytest suite (hand-calculated metrics & replay invariants)
│   └── requirements.txt
├── docs/
│   ├── API_CONTRACT.md   # Shared REST API contract & offline sync guide
│   └── DETECTOR_SPEC.md  # Shared mathematical spec for frontend/backend detector parity
└── frontend/             # React + TypeScript + MediaPipe frontend (Arun)
```

---

## Backend Quick Start (Windows PowerShell)

```powershell
# 1. Navigate to backend
cd backend

# 2. Create & activate virtual environment (if not already created)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the API server (http://127.0.0.1:8000)
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

* **Interactive Swagger Docs:** `http://127.0.0.1:8000/docs`
* **Health Check:** `http://127.0.0.1:8000/api/health`

## Running the Test Suite

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```

## Privacy Guarantee
All webcam processing, facial landmark extraction, scanning, and text-to-speech run **100% locally in the browser**. The Oculatch backend enforces an active **Privacy-by-Construction Firewall** rejecting raw video/images, facial landmark vectors, PII, and personal message drafts (`HTTP 422 PRIVACY_VIOLATION`).
