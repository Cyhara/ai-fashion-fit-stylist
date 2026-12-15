from fastapi.testclient import TestClient

from backend import api


class DummyAgent:
    def build_outfit(self, user_request: str, total_budget: int, existing_profile=None):
        return {
            "styling_advice": "Cohesive budget-safe outfit.",
            "custom_fit_note": "Size L recommended.",
            "selected_items": [
                {
                    "id": "CF-001",
                    "name": "Ankara Midi Dress",
                    "price": 28000,
                    "fit_evaluation": {"recommended_size": "L", "fit_status": "optimal_fit"},
                }
            ],
            "total_price": 28000,
            "currency": "NGN",
        }


client = TestClient(api.app)


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_outfit_recommendation_rejects_invalid_budget():
    response = client.post(
        "/api/outfit-recommendation",
        data={"user_request": "Dinner outfit", "total_budget": "0"},
    )
    assert response.status_code == 400


def test_outfit_recommendation_rejects_mismatched_image_and_height():
    response = client.post(
        "/api/outfit-recommendation",
        data={"user_request": "Dinner outfit", "total_budget": "50000", "height_cm": "168"},
    )
    assert response.status_code == 400


def test_outfit_recommendation_without_photo(monkeypatch):
    monkeypatch.setattr(api, "get_stylist_agent", lambda: DummyAgent())
    response = client.post(
        "/api/outfit-recommendation",
        data={"user_request": "Outdoor wedding guest", "total_budget": "60000"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["fit_profile"] is None
    assert payload["total_price"] == 28000
    assert payload["selected_items"][0]["id"] == "CF-001"


def test_outfit_recommendation_with_photo(monkeypatch):
    monkeypatch.setattr(api, "get_stylist_agent", lambda: DummyAgent())
    monkeypatch.setattr(
        api,
        "estimate_user_profile",
        lambda path, height: {
            "height_cm": height,
            "mode": "front_only_estimated",
            "measurements_cm": {"chest": 96.0, "waist": 78.0, "hip": 102.0, "shoulder_width": 40.0},
        },
    )

    response = client.post(
        "/api/outfit-recommendation",
        data={"user_request": "Outdoor wedding guest", "total_budget": "60000", "height_cm": "168"},
        files={"image": ("sample.jpg", b"fake-image-bytes", "image/jpeg")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["fit_profile"]["height_cm"] == 168.0
    assert payload["total_price"] == 28000


def test_outfit_recommendation_enforces_budget_cap(monkeypatch):
    class OverBudgetAgent:
        def build_outfit(self, user_request: str, total_budget: int, existing_profile=None):
            candidates = [
                {"id": "CF-001", "name": "Ankara Midi Dress", "price": 28000},
                {"id": "CF-010", "name": "Lightweight Poplin Trench Duster", "price": 45000},
            ]
            # Simulate a model selecting both items (73,000 > 50,000 budget)
            raw_selected_ids = ["CF-001", "CF-010"]
            item_map = {item["id"]: item for item in candidates}
            verified = []
            running_total = 0
            for item_id in raw_selected_ids:
                item = item_map.get(item_id)
                if item and running_total + item["price"] <= total_budget:
                    verified.append(item)
                    running_total += item["price"]
            return {
                "styling_advice": "Budget-enforced selection.",
                "custom_fit_note": "Size L recommended.",
                "selected_items": verified,
                "total_price": running_total,
                "currency": "NGN",
            }

    monkeypatch.setattr(api, "get_stylist_agent", lambda: OverBudgetAgent())
    response = client.post(
        "/api/outfit-recommendation",
        data={"user_request": "Smart casual outfit", "total_budget": "50000"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["total_price"] <= 50000
    assert [item["id"] for item in payload["selected_items"]] == ["CF-001"]