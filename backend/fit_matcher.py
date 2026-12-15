import json


class FabricAwareFitMatcher:
    # Ease allowances in cm (garment measurement minus body measurement)
    # Different garment types and fabric stretches require different safety margins
    STRETCH_EASE_BUFFERS = {
        # none: rigid wovens (Ankara, Asoke, Poplin, Boucle) -> needs positive ease
        "none": {"chest": 4.5, "waist": 3.5, "hip": 5.0},
        # low: minimal stretch / bias drape (Silk, Linen-blend, Satin) -> slight positive ease
        "low": {"chest": 2.5, "waist": 2.0, "hip": 3.0},
        # medium: interlock, blended knits -> form-fitting or neutral ease
        "medium": {"chest": 0.0, "waist": 0.0, "hip": 0.5},
        # high: ribbed spandex/knits -> negative ease (garment can be smaller than body)
        "high": {"chest": -3.5, "waist": -3.0, "hip": -3.5},
    }

    def __init__(self):
        pass

    def evaluate_fit(self, item: dict, fit_profile: dict) -> dict:
        """
        Evaluates fit for an item against a user's body measurements.
        """
        item_id = item.get("id")
        item_name = item.get("name")
        size_chart = item.get("size_chart_cm", {})
        stretch = item.get("stretch", "none")

        # Accessories, footwear, bags do not require torso sizing
        if not size_chart or item.get("category") in ["bag", "footwear"]:
            return {
                "item_id": item_id,
                "item_name": item_name,
                "recommended_size": "OS",  # One Size
                "fit_status": "fit_verified",
                "confidence_score": 0.95,
                "reasoning": "One-size accessory or standard item; no sizing required.",
                "dimension_deltas": {},
            }

        body = fit_profile.get("measurements_cm", {})
        b_chest = body.get("chest")
        b_waist = body.get("waist")
        b_hip = body.get("hip")

        if not (b_chest and b_waist and b_hip):
            raise ValueError("Missing essential chest, waist, or hip measurements in fit_profile.")

        buffers = self.STRETCH_EASE_BUFFERS.get(stretch, self.STRETCH_EASE_BUFFERS["none"])

        size_matches = []

        for size_label, garment_dims in size_chart.items():
            g_chest = garment_dims.get("chest")
            g_waist = garment_dims.get("waist")
            g_hip = garment_dims.get("hip")

            # Delta: garment dimension minus user body dimension
            d_chest = g_chest - b_chest
            d_waist = g_waist - b_waist
            d_hip = g_hip - b_hip

            # Check if this size satisfies minimum recommended ease
            passes_chest = d_chest >= buffers["chest"]
            passes_waist = d_waist >= buffers["waist"]
            passes_hip = d_hip >= buffers["hip"]

            # Calculate total excess ease across all 3 key zones
            total_excess = (
                max(0, d_chest - buffers["chest"])
                + max(0, d_waist - buffers["waist"])
                + max(0, d_hip - buffers["hip"])
            )

            # Sizing score: lower total excess is a closer, more tailored fit
            # Penalize heavily if any zone is too tight (fails minimum ease)
            critical_deficit = 0
            if not passes_chest: critical_deficit += abs(d_chest - buffers["chest"]) * 2.5
            if not passes_waist: critical_deficit += abs(d_waist - buffers["waist"]) * 2.5
            if not passes_hip: critical_deficit += abs(d_hip - buffers["hip"]) * 2.5

            raw_score = 100.0 - (total_excess * 1.5) - (critical_deficit * 5.0)
            score = max(0, min(100, round(raw_score)))

            size_matches.append({
                "size": size_label,
                "score": score,
                "raw_score": raw_score,
                "deficit": critical_deficit,
                "deltas": {
                    "chest": round(d_chest, 1),
                    "waist": round(d_waist, 1),
                    "hip": round(d_hip, 1),
                },
                "critical_tightness": critical_deficit > 0,
            })

        # Prefer lowest tightness deficit first, then highest raw_score
        size_matches.sort(
            key=lambda x: (x["deficit"], -x["raw_score"]),
        )
        best_match = size_matches[0] if size_matches else None

        if not best_match:
            return {
                "item_id": item_id,
                "item_name": item_name,
                "recommended_size": None,
                "fit_status": "out_of_range",
                "confidence_score": 0.0,
                "reasoning": "Garment size chart does not accommodate user dimensions.",
                "dimension_deltas": {},
            }

        # Determine fit status and text explanation
        deltas = best_match["deltas"]
        is_tight = best_match["critical_tightness"]

        if is_tight:
            if item.get("custom_tailoring_available", False):
                status = "custom_recommended"
                reasoning = (
                    f"Ready-to-wear sizes may feel snug (chest delta: {deltas['chest']}cm, waist: {deltas['waist']}cm). "
                    "Custom tailoring recommended for optimal comfort."
                )
            else:
                status = "tight_fit"
                reasoning = (
                    f"Size {best_match['size']} is the closest available, but may feel snug "
                    f"in {stretch}-stretch fabric. Tightest area: chest delta {deltas['chest']}cm."
                )
        elif best_match["score"] > 85:
            status = "optimal_fit"
            reasoning = f"Size {best_match['size']} is recommended. Offers natural ease in {stretch}-stretch fabric."
        else:
            status = "relaxed_fit"
            reasoning = f"Size {best_match['size']} fits with generous ease across all zones."

        return {
            "item_id": item_id,
            "item_name": item_name,
            "recommended_size": best_match["size"],
            "fit_status": status,
            "confidence_score": round(best_match["score"] / 100.0, 2),
            "reasoning": reasoning,
            "dimension_deltas": deltas,
            "stretch_type": stretch,
        }


if __name__ == "__main__":
    matcher = FabricAwareFitMatcher()

    # Sample user measurements (FitProfile)
    test_profile = {
        "height_cm": 168.0,
        "measurements_cm": {
            "chest": 91.0,
            "waist": 74.0,
            "hip": 100.0,
            "shoulder_width": 39.0
        }
    }

    # Sample item: CF-001 Ankara Midi Dress (Rigid woven, "none" stretch)
    test_item = {
        "id": "CF-001",
        "name": "Ankara Midi Dress",
        "category": "dress",
        "stretch": "none",
        "custom_tailoring_available": True,
        "size_chart_cm": {
            "S": {"chest": 86, "waist": 70, "hip": 94},
            "M": {"chest": 92, "waist": 76, "hip": 100},
            "L": {"chest": 98, "waist": 82, "hip": 106}
        }
    }

    result = matcher.evaluate_fit(test_item, test_profile)
    print("Match Evaluation for CF-001:")
    print(json.dumps(result, indent=2))