"""
QBR Market Updates Agent — FastAPI application.

Web UI for generating Quarterly Business Review "Market Updates" slide decks.
"""

import os
import json
from datetime import datetime

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import OUTPUT_DIR
from app.services.data_collector import collect_all
from app.services.data_extractor import extract_all
from app.services.ai_content import generate_slide_content
from app.services.slide_generator import generate_pptx


app = FastAPI(title="QBR Market Updates Agent", version="1.0.0")

templates = Jinja2Templates(
    directory=os.path.join(os.path.dirname(__file__), "templates")
)

# In-memory generation history
generation_history: list[dict] = []


# ---------------------------------------------------------------------------
# HTML Pages
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {
        "request": request,
        "history": generation_history,
    })


# ---------------------------------------------------------------------------
# API Endpoints
# ---------------------------------------------------------------------------

@app.post("/api/generate")
async def api_generate(request: Request):
    """Generate QBR Market Updates slides.

    Accepts JSON body:
        client_name: str
        quarter: str (e.g., "Q1 2026")
        trade_lanes: str (e.g., "Asia to US West Coast")
    """
    body = await request.json()
    client_name = body.get("client_name", "").strip()
    quarter = body.get("quarter", "").strip()
    trade_lanes = body.get("trade_lanes", "").strip()

    if not quarter:
        now = datetime.now()
        q = (now.month - 1) // 3 + 1
        quarter = f"Q{q} {now.year}"

    # Step 1: Collect market data
    collected_data = collect_all(client_name=client_name, trade_lanes=trade_lanes)

    # Step 2: Extract structured data from raw scraped content
    extracted_data = extract_all(collected_data, client_name=client_name)

    # Step 3: Generate slide content (Claude or fallback with extracted data)
    content = generate_slide_content(
        collected_data,
        client_name=client_name,
        quarter=quarter,
        trade_lanes=trade_lanes,
        extracted_data=extracted_data,
    )

    # Step 4: Generate PPTX (pass extracted data for charts)
    filepath = generate_pptx(
        content,
        client_name=client_name,
        quarter=quarter,
        extracted_data=extracted_data,
    )

    filename = os.path.basename(filepath)

    # Record in history
    record = {
        "id": len(generation_history) + 1,
        "timestamp": datetime.now().isoformat(),
        "client_name": client_name or "(not specified)",
        "quarter": quarter,
        "trade_lanes": trade_lanes or "Asia to US/Europe",
        "filename": filename,
        "sources_ok": collected_data["summary"]["ok"],
        "sources_failed": collected_data["summary"]["failed"],
        "used_claude": "ai" if collected_data["summary"]["ok"] > 0 else "fallback",
    }
    generation_history.insert(0, record)

    # Build per-source status for the UI
    source_details = []
    for key, src in collected_data["sources"].items():
        source_details.append({
            "key": key,
            "name": src["source"],
            "status": src["status"],
            "category": src.get("category", "other"),
            "data_length": len(src["data"]) if src.get("data") else 0,
        })

    return {
        "status": "ok",
        "filename": filename,
        "download_url": f"/api/download/{filename}",
        "sources": collected_data["summary"],
        "source_details": source_details,
        "slides_generated": 8,
    }


@app.get("/api/download/{filename}")
async def api_download(filename: str):
    """Download a generated PPTX file."""
    filepath = os.path.join(OUTPUT_DIR, filename)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(
        filepath,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename=filename,
    )


@app.get("/api/history")
async def api_history():
    """Return generation history."""
    return generation_history


@app.get("/api/collect-preview")
async def api_collect_preview(client_name: str = "", trade_lanes: str = ""):
    """Preview what data sources can be collected (dry run)."""
    collected = collect_all(client_name=client_name, trade_lanes=trade_lanes)
    # Return summary without full data blobs
    sources_summary = {}
    for key, src in collected["sources"].items():
        sources_summary[key] = {
            "source": src["source"],
            "status": src["status"],
            "data_length": len(src["data"]) if src.get("data") else 0,
        }

    return {
        "collected_at": collected["collected_at"],
        "summary": collected["summary"],
        "sources": sources_summary,
    }
