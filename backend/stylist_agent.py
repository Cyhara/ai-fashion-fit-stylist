import json
import logging
import os
import re
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

from backend.catalog_indexer import FashionCatalogIndex
from backend.fit_pipeline import build_stylist_prompt

load_dotenv()

logger = logging.getLogger(__name__)


def _build_provider_chain() -> list[dict[str, str]]:
    """Ordered list of free OpenAI-compatible LLM providers configured via .env."""
    providers = [
        {
            "name": "Groq",
            "base_url": "https://api.groq.com/openai/v1",
            "api_key": os.getenv("GROQ_API_KEY", "").strip(),
            "model": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
        },
        {
            "name": "Google Gemini",
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
            "api_key": os.getenv("GEMINI_API_KEY", "").strip(),
            "model": os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        },
        {
            "name": "OpenRouter",
            "base_url": os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
            "api_key": os.getenv("OPENROUTER_API_KEY", "").strip(),
            "model": os.getenv("LLM_MODEL", "openrouter/free"),
        },
    ]
    return [p for p in providers if p["api_key"]]


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
    return json.loads(cleaned)


def _fallback_selection(evaluated_candidates: list[dict[str, Any]], total_budget: int) -> dict[str, Any]:
    """Deterministic budget-safe outfit fallback if all remote LLM providers fail or hit rate limits."""
    selected: list[dict[str, Any]] = []
    used_categories: set[str] = set()
    running_total = 0

    for item in sorted(evaluated_candidates, key=lambda x: x.get("price", 0)):
        price = int(item.get("price", 0))
        cat = str(item.get("category", "")).lower()
        if price <= 0 or running_total + price > total_budget:
            continue
        if cat in used_categories and len(selected) < 2:
            continue
        selected.append(item)
        used_categories.add(cat)
        running_total += price

    if not selected:
        for item in sorted(evaluated_candidates, key=lambda x: x.get("price", 0), reverse=True):
            price = int(item.get("price", 0))
            if 0 < price <= total_budget:
                selected.append(item)
                running_total = price
                break

    fit_notes = []
    for item in selected:
        fe = item.get("fit_evaluation") or {}
        size = fe.get("recommended_size")
        status = fe.get("fit_status")
        tailor = " (custom tailoring available)" if item.get("custom_tailoring_available") else ""
        if size or status:
            fit_notes.append(f"{item['name']}: size {size or 'standard'} ({status or 'check chart'}){tailor}")
        else:
            fit_notes.append(f"{item['name']}: standard sizing{tailor}")

    return {
        "styling_advice": (
            "Curated from in-stock catalog pieces within your Naira budget, balancing texture, "
            "occasion appropriateness, and easy mix-and-match versatility."
            if selected
            else "No catalog pieces fit within the requested budget."
        ),
        "custom_fit_note": "; ".join(fit_notes) if fit_notes else "Standard catalog sizing applies.",
        "selected_ids": [item["id"] for item in selected],
    }


def _call_llm_with_failover(system_prompt: str, user_prompt: str) -> tuple[dict[str, Any] | None, str]:
    """Tries each configured free provider in order until one returns valid JSON."""
    for provider in _build_provider_chain():
        try:
            client = OpenAI(
                base_url=provider["base_url"],
                api_key=provider["api_key"],
                timeout=12.0,
            )
            response = client.chat.completions.create(
                model=provider["model"],
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.2,
            )
            content = response.choices[0].message.content or "{}"
            parsed = _extract_json_object(content)
            logger.info("Outfit styled via %s (%s)", provider["name"], provider["model"])
            return parsed, provider["name"]
        except Exception as exc:
            logger.warning("%s failed (%s); trying next provider...", provider["name"], exc)

    return None, "Local Catalog Fallback"


class GroundedStylistAgent:
    def __init__(self):
        self.index = FashionCatalogIndex()
        self.index.index_catalog()

    def build_outfit(
        self,
        user_request: str,
        total_budget: int,
        image_path: str | None = None,
        height_cm: float | None = None,
        existing_profile: dict[str, Any] | None = None,
    ) -> dict:
        dresses = self.index.search_items(user_request, max_price=total_budget, category="dress", top_k=2)
        sets_items = self.index.search_items(user_request, max_price=total_budget, category="set", top_k=2)
        outerwear = self.index.search_items(user_request, max_price=total_budget, category="outerwear", top_k=2)
        bags = self.index.search_items(user_request, max_price=total_budget, category="bag", top_k=2)
        shoes = self.index.search_items(user_request, max_price=total_budget, category="footwear", top_k=2)

        candidates = dresses + sets_items + outerwear + bags + shoes
        if not candidates:
            return {
                "reply": "No in-stock items matched that budget and request. Try increasing your budget slightly.",
                "selected_items": [],
                "total_price": 0,
                "currency": "NGN",
            }

        enriched_request, evaluated_candidates = build_stylist_prompt(
            user_query=user_request,
            candidate_items=candidates,
            image_path=image_path,
            height_cm=height_cm,
            existing_profile=existing_profile,
        )

        catalog_context = json.dumps(
            [
                {
                    "id": item["id"],
                    "name": item["name"],
                    "category": item["category"],
                    "price": item["price"],
                    "fabric": item["fabric"],
                    "colors": item["color_palette"],
                    "custom_tailoring_available": item["custom_tailoring_available"],
                    "fit_evaluation": item.get("fit_evaluation"),
                }
                for item in evaluated_candidates
            ],
            indent=2,
        )

        system_prompt = (
            "You are an AI Fashion Stylist. Assemble a cohesive outfit using ONLY the JSON catalog items provided. "
            "RULES:\n"
            "1. Never invent items, product IDs, or prices.\n"
            "2. Ensure the combined price of selected items is less than or equal to the user's budget.\n"
            "3. Factor in each item's fit_evaluation (recommended_size, fit_status, dimension_deltas) when giving advice.\n"
            "4. Return valid JSON ONLY (no markdown) with keys: 'selected_ids' (list of strings), 'styling_advice' "
            "(concise explanation of why the fabrics, colors, and silhouette work together), and 'custom_fit_note' "
            "(note recommended sizes and if custom tailoring is needed)."
        )

        user_prompt = (
            f"Customer Request: {enriched_request}\n"
            f"Maximum Total Budget: {total_budget} NGN\n\n"
            f"Available In-Stock Catalog Items:\n{catalog_context}"
        )

        raw_output, provider_used = _call_llm_with_failover(system_prompt, user_prompt)
        if raw_output is None:
            raw_output = _fallback_selection(evaluated_candidates, total_budget)

        # Deterministic Guardrail: verify IDs & calculate exact sum from catalog
        catalog_map = {item["id"]: item for item in evaluated_candidates}
        verified_items = []
        running_total = 0

        for item_id in raw_output.get("selected_ids", []):
            item = catalog_map.get(item_id)
            if item and (running_total + item["price"] <= total_budget):
                verified_items.append(item)
                running_total += item["price"]

        return {
            "provider_used": provider_used,
            "styling_advice": raw_output.get("styling_advice", ""),
            "custom_fit_note": raw_output.get("custom_fit_note", ""),
            "selected_items": verified_items,
            "total_price": running_total,
            "currency": "NGN",
        }