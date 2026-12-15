import json
import os
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

from backend.catalog_indexer import FashionCatalogIndex
from backend.fit_pipeline import build_stylist_prompt

load_dotenv()

client = OpenAI(
    base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
    api_key=os.getenv("OPENROUTER_API_KEY"),
)
MODEL = os.getenv("LLM_MODEL", "openrouter/free")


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
        # Retrieve candidate pieces across outfit categories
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

        # Enrich user request with estimated body measurements and per-item fit evaluations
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
            "4. Return valid JSON with keys: 'selected_ids' (list of strings), 'styling_advice' (concise explanation "
            "of why the fabrics, colors, and silhouette work together), and 'custom_fit_note' (note recommended sizes and if custom tailoring is needed)."
        )

        user_prompt = (
            f"Customer Request: {enriched_request}\n"
            f"Maximum Total Budget: {total_budget} NGN\n\n"
            f"Available In-Stock Catalog Items:\n{catalog_context}"
        )

        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.2,
        )

        raw_output = json.loads(response.choices[0].message.content)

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
            "styling_advice": raw_output.get("styling_advice", ""),
            "custom_fit_note": raw_output.get("custom_fit_note", ""),
            "selected_items": verified_items,
            "total_price": running_total,
            "currency": "NGN",
        }


if __name__ == "__main__":
    agent = GroundedStylistAgent()
    result = agent.build_outfit(
        "I need an outfit for an outdoor wedding guest under 60,000 Naira",
        total_budget=60000,
        image_path="data/images/image7.jpeg",
        height_cm=168.0,
    )
    print(json.dumps(result, indent=2))