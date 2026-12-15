import os
import tempfile
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.fit_pipeline import estimate_user_profile
from backend.stylist_agent import GroundedStylistAgent

app = FastAPI(title="AI Fashion Fit & Stylist API", version="1.0.0")

app.mount("/data", StaticFiles(directory="data"), name="data")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

stylist_agent: GroundedStylistAgent | None = None


def get_stylist_agent() -> GroundedStylistAgent:
    global stylist_agent
    if stylist_agent is None:
        stylist_agent = GroundedStylistAgent()
    return stylist_agent


@app.get("/")
def serve_frontend() -> FileResponse:
    return FileResponse("frontend/stylist_form.html")


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/outfit-recommendation")
async def outfit_recommendation(
    user_request: str = Form(...),
    total_budget: int = Form(...),
    height_cm: float | None = Form(default=None),
    image: UploadFile | None = File(default=None),
) -> dict[str, Any]:
    if total_budget <= 0:
        raise HTTPException(status_code=400, detail="total_budget must be greater than 0.")

    if (image is not None and height_cm is None) or (image is None and height_cm is not None):
        raise HTTPException(
            status_code=400,
            detail="Provide both image and height_cm together, or neither.",
        )

    agent = get_stylist_agent()
    temp_path: str | None = None

    try:
        profile: dict[str, Any] | None = None
        if image is not None and height_cm is not None:
            suffix = os.path.splitext(image.filename or "upload.jpg")[1] or ".jpg"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                content = await image.read()
                tmp.write(content)
                temp_path = tmp.name

            profile = estimate_user_profile(temp_path, height_cm)

        result = agent.build_outfit(
            user_request=user_request,
            total_budget=total_budget,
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