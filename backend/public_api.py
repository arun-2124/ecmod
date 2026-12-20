"""Vercel public routes. Never mount the local evaluation application here."""
import json
import sys
from pathlib import Path

from fastapi import FastAPI

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from app.services.tamil_matrix import build_tamil_uyir_mei_matrix

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
catalog = json.loads((ROOT / "data" / "seed_phrases.json").read_text(encoding="utf-8-sig"))
phrases = [{k: row[k] for k in ("phrase_id", "en_text", "ta_text", "category", "sort_order")}
           for row in sorted(catalog, key=lambda row: row["sort_order"])]
matrix = build_tamil_uyir_mei_matrix()


@app.get("/api/health")
def health():
    return {"ready": True, "active_phrases": len(phrases), "storage": "browser"}


@app.get("/api/phrases")
def list_presets():
    return {"phrases": phrases}


@app.get("/api/tamil-matrix")
def tamil():
    return matrix
