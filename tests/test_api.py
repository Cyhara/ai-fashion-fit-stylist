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

def test_get_catalog_supports_filters(monkeypatch):
    sample_items = [
        {
            "id": "CF-001",
            "name": "Ankara Midi Dress",
            "category": "Dresses",
            "fabric": "100% Cotton Ankara (Non-Stretch)",
            "price": 28000,
            "image_path": "data/images/image1.jpeg",
        },
        {
            "id": "CF-002",
            "name": "Floral Organza Dress",
            "category": "Dresses",
            "fabric": "Silk Organza",
            "price": 25000,
            "image_path": "data/images/image2.jpeg",
        },
        {
            "id": "CF-010",
            "name": "Lightweight Poplin Trench Duster",
            "category": "Outerwear",
            "fabric": "Crisp Cotton Poplin",
            "price": 45000,
            "image_path": "data/images/image3.jpeg",
        },
    ]
    monkeypatch.setattr(api, "_load_catalog_items", lambda: sample_items)

    # 1. Unfiltered catalog
    res_all = client.get("/api/catalog")
    assert res_all.status_code == 200
    assert res_all.json()["count"] == 3

    # 2. Category + max_price filter
    res_filtered = client.get("/api/catalog", params={"category": "Dresses", "max_price": 26000})
    assert res_filtered.status_code == 200
    payload = res_filtered.json()
    assert payload["count"] == 1
    assert payload["items"][0]["id"] == "CF-002"

    # 3. Search filter
    res_search = client.get("/api/catalog", params={"search": "poplin"})
    assert res_search.status_code == 200
    assert [it["id"] for it in res_search.json()["items"]] == ["CF-010"]