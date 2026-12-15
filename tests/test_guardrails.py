import json
import os
import sys
import pytest

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from catalog_indexer import FashionCatalogIndex
from stylist_agent import GroundedStylistAgent


@pytest.fixture(scope="module")
def catalog_data():
    catalog_path = os.path.join(ROOT_DIR, "data", "catalog.json")
    with open(catalog_path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def indexer(catalog_data):
    idx = FashionCatalogIndex()
    idx.index_catalog(os.path.join(ROOT_DIR, "data", "catalog.json"))
    return idx


@pytest.fixture(scope="module")
def stylist():
    return GroundedStylistAgent()


def test_out_of_stock_items_excluded_from_search(indexer):
    results = indexer.search_items(
        query="evening slingback heels black shoes",
        category="footwear",
        top_k=10,
    )
    returned_ids = [item["id"] for item in results]
    assert "CF-012" not in returned_ids, "Out-of-stock item CF-012 should not be returned"


def test_search_respects_max_price(indexer):
    budget = 20000
    results = indexer.search_items(query="fashion accessories and shoes", max_price=budget, top_k=10)
    assert len(results) > 0
    for item in results:
        assert item["price"] <= budget, f"{item['id']} exceeds max_price {budget}"
        assert item["in_stock"] is True


def test_catalog_schema_and_stretch_values(catalog_data):
    valid_stretch = {"none", "low", "medium", "high"}
    seen_ids = set()

    for item in catalog_data:
        assert item["id"] not in seen_ids, f"Duplicate ID: {item['id']}"
        seen_ids.add(item["id"])
        assert item["price"] > 0
        assert item["stretch"] in valid_stretch, f"Invalid stretch value on {item['id']}: {item['stretch']}"

        if item["size_chart_cm"]:
            for size_label, dims in item["size_chart_cm"].items():
                for key in ("chest", "waist", "hip"):
                    assert key in dims, f"Missing {key} in {item['id']} size {size_label}"
                    assert dims[key] > 0


def test_stylist_enforces_budget_and_grounds_items(stylist, catalog_data):
    budget = 60000
    result = stylist.build_outfit(
        user_request="outdoor wedding guest outfit",
        total_budget=budget,
    )

    catalog_by_id = {item["id"]: item for item in catalog_data}
    assert result["total_price"] <= budget
    assert isinstance(result["selected_items"], list)

    calculated_sum = 0
    for item in result["selected_items"]:
        assert item["id"] in catalog_by_id, f"Hallucinated item ID: {item['id']}"
        source = catalog_by_id[item["id"]]
        assert source["in_stock"] is True
        assert item["price"] == source["price"], f"Price mismatch for {item['id']}"
        calculated_sum += item["price"]

    assert result["total_price"] == calculated_sum


def test_stylist_handles_impossible_budget_gracefully(stylist):
    result = stylist.build_outfit(
        user_request="full wedding guest outfit",
        total_budget=5000,
    )
    assert result["total_price"] <= 5000
    assert result["selected_items"] == []
