import json
import os
import tempfile
from pathlib import Path
from typing import Any
from fastapi import Response

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.fit_pipeline import estimate_user_profile
from backend.stylist_agent import GroundedStylistAgent

app = FastAPI(title="AI Fashion Fit & Stylist API", version="1.0.0")

app.mount("/data", StaticFiles(directory="data"), name="data")
app.mount("/frontend", StaticFiles(directory="frontend"), name="frontend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

stylist_agent: GroundedStylistAgent | None = None
CATALOG_PATH = Path("data/catalog.json")


def get_stylist_agent() -> GroundedStylistAgent:
    global stylist_agent
    if stylist_agent is None:
        stylist_agent = GroundedStylistAgent()
    return stylist_agent


def _load_catalog_items() -> list[dict[str, Any]]:
    if CATALOG_PATH.exists():
        raw = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return raw
        if isinstance(raw, dict) and isinstance(raw.get("items"), list):
            return raw["items"]

    agent = get_stylist_agent()
    catalog_attr = getattr(agent, "catalog", None)
    if isinstance(catalog_attr, list):
        return catalog_attr
    if isinstance(catalog_attr, dict) and isinstance(catalog_attr.get("items"), list):
        return catalog_attr["items"]

    return []


@app.get("/")
def serve_frontend() -> FileResponse:
    return FileResponse("frontend/stylist_form.html")


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/catalog")
def get_catalog(
    category: str | None = Query(default=None),
    max_price: int | None = Query(default=None, ge=1),
    search: str | None = Query(default=None),
) -> dict[str, Any]:
    items = _load_catalog_items()

    if category and category.lower() != "all":
        cat_norm = category.strip().lower()
        items = [
            item for item in items
            if str(item.get("category", "")).strip().lower() == cat_norm
        ]

    if max_price is not None:
        items = [
            item for item in items
            if int(item.get("price", 0)) <= max_price
        ]

    if search and search.strip():
        q = search.strip().lower()
        items = [
            item for item in items
            if q in str(item.get("name", "")).lower()
            or q in str(item.get("fabric", "")).lower()
            or q in str(item.get("category", "")).lower()
            or q in str(item.get("description", "")).lower()
        ]

    return {
        "count": len(items),
        "currency": "NGN",
        "items": items,
    }

@app.post("/api/outfit-recommendation")
async def outfit_recommendation(
    user_request: str = Form(...),
    total_budget: int = Form(...),
    height_cm: float | None = Form(default=None),
    image: UploadFile | None = File(default=None),
) -> dict[str, Any]:
    if total_budget <= 0:
        raise HTTPException(status_code=400, detail="total_budget must be greater than 0.")

    has_image = image is not None and bool(image.filename)
    if has_image != (height_cm is not None):
        raise HTTPException(
            status_code=400,
            detail="Provide both image and height_cm together, or neither.",
        )

    agent = get_stylist_agent()
    temp_path: str | None = None

    try:
        profile: dict[str, Any] | None = None
        if has_image and height_cm is not None:
            suffix = os.path.splitext(image.filename or "upload.jpg")[1] or ".jpg"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                content = await image.read()
                tmp.write(content)
                temp_path = tmp.name

            profile = estimate_user_profile(temp_path, height_cm)

        result = agent.build_outfit(
            user_request=user_request,
            total_budget=total_budget,
            image_path=temp_path,
            height_cm=height_cm,
            existing_profile=profile,
        )
        return {
            "fit_profile": profile,
            **result,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)

@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)