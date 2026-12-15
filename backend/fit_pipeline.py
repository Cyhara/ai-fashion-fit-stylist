import json
from typing import Any

from backend.fit_matcher import FabricAwareFitMatcher
from backend.vision_measure import BodyMeasurementEstimator


def load_catalog(catalog_path: str = "data/catalog.json") -> list[dict[str, Any]]:
    with open(catalog_path, "r", encoding="utf-8") as f:
        return json.load(f)


def estimate_user_profile(
    image_path: str,
    height_cm: float,
    side_image_path: str | None = None,
    model_path: str | None = None,
) -> dict[str, Any]:
    kwargs = {"model_path": model_path} if model_path else {}
    with BodyMeasurementEstimator(**kwargs) as estimator:
        return estimator.estimate_fit_profile(
            front_image_path=image_path,
            actual_height_cm=height_cm,
            side_image_path=side_image_path,
        )


def attach_fit_evaluations(
    items: list[dict[str, Any]],
    fit_profile: dict[str, Any],
) -> list[dict[str, Any]]:
    matcher = FabricAwareFitMatcher()
    enriched: list[dict[str, Any]] = []
    for item in items:
        fit_result = matcher.evaluate_fit(item, fit_profile)
        enriched.append({
            **item,
            "fit_evaluation": fit_result,
        })
    return enriched


def format_fit_context_for_stylist(
    fit_profile: dict[str, Any],
    evaluated_items: list[dict[str, Any]],
) -> str:
    """Formats estimated measurements and per-item fit evaluations into concise text for an LLM stylist."""
    meas = fit_profile.get("measurements_cm", {})
    lines = [
        f"User Height: {fit_profile.get('height_cm')} cm (mode: {fit_profile.get('mode', 'unknown')})",
        (
            "Estimated Measurements (cm): "
            f"chest={meas.get('chest')}, waist={meas.get('waist')}, "
            f"hip={meas.get('hip')}, shoulder_width={meas.get('shoulder_width')}"
        ),
        "Item Fit Evaluations:",
    ]

    for item in evaluated_items:
        fe = item.get("fit_evaluation", {})
        lines.append(
            f"- [{item.get('id')}] {item.get('name')} | "
            f"Size: {fe.get('recommended_size')} | "
            f"Status: {fe.get('fit_status')} | "
            f"Stretch: {fe.get('stretch_type', item.get('stretch', 'n/a'))} | "
            f"Deltas: {fe.get('dimension_deltas')} | "
            f"Note: {fe.get('reasoning')}"
        )

    return "\n".join(lines)

def build_stylist_prompt(
    user_query: str,
    candidate_items: list[dict[str, Any]],
    image_path: str | None = None,
    height_cm: float | None = None,
    existing_profile: dict[str, Any] | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    """
    Returns (enriched_prompt, evaluated_items) so the stylist LLM can ground
    recommendations in both catalog retrieval and fabric-aware fit evaluations.
    """
    profile = existing_profile
    if profile is None and image_path is not None and height_cm is not None:
        profile = estimate_user_profile(image_path, height_cm)

    if profile is None:
        return user_query, candidate_items

    evaluated_items = attach_fit_evaluations(candidate_items, profile)
    fit_block = format_fit_context_for_stylist(profile, evaluated_items)

    prompt = (
        f"{user_query}\n\n"
        "--- FIT & SIZING CONTEXT (GROUNDED) ---\n"
        f"{fit_block}\n"
        "Instructions: Recommend sizes using the fit_status, dimension_deltas, and "
        "custom_tailoring_available flags above. Never invent dimensions or prices."
    )
    return prompt, evaluated_items

if __name__ == "__main__":
    import sys

    img_path = sys.argv[1] if len(sys.argv) > 1 else "data/images/image4.jpeg"
    height_val = float(sys.argv[2]) if len(sys.argv) > 2 else 168.0

    profile = estimate_user_profile(img_path, height_val)
    catalog = load_catalog()
    evaluated = attach_fit_evaluations(catalog, profile)

    print(format_fit_context_for_stylist(profile, evaluated))
