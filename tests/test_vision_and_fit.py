import os
import pytest
from backend.vision_measure import (
    BodyMeasurementEstimator,
    ellipse_circumference_cm,
    DEFAULT_MODEL_PATH,
)
from backend.fit_matcher import FabricAwareFitMatcher


def test_ellipse_circumference_circle():
    assert ellipse_circumference_cm(30.0, 30.0) == 94.2


def test_ellipse_circumference_oval():
    circ = ellipse_circumference_cm(32.0, 24.0)
    assert 88.0 <= circ <= 89.0


@pytest.mark.skipif(
    not os.path.exists(DEFAULT_MODEL_PATH),
    reason="pose_landmarker_heavy.task not downloaded",
)
def test_estimator_rejects_invalid_height():
    with BodyMeasurementEstimator() as est:
        with pytest.raises(ValueError, match="between 100 and 250"):
            est.estimate_fit_profile("data/images/image4.jpeg", 80.0)


@pytest.mark.skipif(
    not os.path.exists(DEFAULT_MODEL_PATH),
    reason="pose_landmarker_heavy.task not downloaded",
)
def test_estimator_rejects_missing_image():
    with BodyMeasurementEstimator() as est:
        with pytest.raises(ValueError, match="Could not read image"):
            est.estimate_fit_profile("data/images/does_not_exist.jpg", 168.0)


@pytest.mark.skipif(
    not os.path.exists(DEFAULT_MODEL_PATH) or not os.path.exists("data/images/image4.jpeg"),
    reason="Model or sample image missing",
)
def test_estimator_runs_on_sample_image():
    with BodyMeasurementEstimator() as est:
        profile = est.estimate_fit_profile("data/images/image4.jpeg", 168.0)
    assert profile["height_cm"] == 168.0
    for key in ("chest", "waist", "hip", "shoulder_width"):
        assert profile["measurements_cm"][key] > 30.0


def test_fit_matcher_rigid_optimal():
    matcher = FabricAwareFitMatcher()
    profile = {"measurements_cm": {"chest": 91.0, "waist": 74.0, "hip": 98.0}}
    item = {
        "id": "CF-TEST-1",
        "name": "Structured Ankara Dress",
        "category": "dress",
        "stretch": "none",
        "size_chart_cm": {
            "S": {"chest": 88, "waist": 72, "hip": 96},
            "M": {"chest": 96, "waist": 78, "hip": 104},
        },
    }
    res = matcher.evaluate_fit(item, profile)
    assert res["recommended_size"] == "M"
    assert res["fit_status"] == "optimal_fit"


def test_fit_matcher_picks_largest_chart_size_when_above_chart():
    matcher = FabricAwareFitMatcher()
    profile = {"measurements_cm": {"chest": 107.3, "waist": 86.9, "hip": 92.9}}
    item = {
        "id": "CF-005",
        "name": "Adire & Asoke Two-Piece Co-ord Set",
        "category": "set",
        "stretch": "none",
        "custom_tailoring_available": True,
        "size_chart_cm": {
            "S": {"chest": 86, "waist": 69, "hip": 96},
            "M": {"chest": 92, "waist": 75, "hip": 102},
            "L": {"chest": 98, "waist": 81, "hip": 108},
            "XL": {"chest": 105, "waist": 88, "hip": 115},
        },
    }
    res = matcher.evaluate_fit(item, profile)
    assert res["recommended_size"] == "XL"


def test_fit_matcher_high_stretch_negative_ease():
    matcher = FabricAwareFitMatcher()
    profile = {"measurements_cm": {"chest": 92.0, "waist": 75.0, "hip": 100.0}}
    item = {
        "id": "CF-TEST-2",
        "name": "Ribbed Knit Set",
        "category": "set",
        "stretch": "high",
        "size_chart_cm": {
            "M": {"chest": 89.0, "waist": 72.5, "hip": 97.0},
        },
    }
    res = matcher.evaluate_fit(item, profile)
    assert res["recommended_size"] == "M"
    assert res["fit_status"] == "optimal_fit"


def test_fit_matcher_one_size_accessory():
    matcher = FabricAwareFitMatcher()
    profile = {"measurements_cm": {"chest": 90.0, "waist": 72.0, "hip": 96.0}}
    item = {"id": "CF-BAG", "name": "Woven Tote", "category": "bag"}
    res = matcher.evaluate_fit(item, profile)
    assert res["recommended_size"] == "OS"
    assert res["fit_status"] == "fit_verified"

def test_fit_pipeline_enrichment_and_formatting():
    from backend.fit_pipeline import attach_fit_evaluations, format_fit_context_for_stylist

    profile = {
        "height_cm": 168.0,
        "mode": "front_only_estimated",
        "measurements_cm": {"chest": 92.0, "waist": 75.0, "hip": 100.0, "shoulder_width": 39.5},
    }
    items = [
        {
            "id": "CF-007",
            "name": "Ribbed Knit Crop & Midi Skirt Set",
            "category": "set",
            "stretch": "high",
            "custom_tailoring_available": False,
            "size_chart_cm": {"M": {"chest": 90, "waist": 72, "hip": 98}},
        }
    ]
    evaluated = attach_fit_evaluations(items, profile)
    assert evaluated[0]["fit_evaluation"]["recommended_size"] == "M"

    text = format_fit_context_for_stylist(profile, evaluated)
    assert "CF-007" in text
    assert "Stretch: high" in text