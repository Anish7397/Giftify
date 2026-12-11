import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.recommendation.engine import Recommender
from backend.utils.data_loader import normalize


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as session:
        yield session


def test_local_catalog(client):
    response = client.get("/api/products")
    assert response.status_code == 200
    items = response.json()
    assert len(items) == len({p["id"] for p in items}) == 104
    assert len({p["category"] for p in items}) == 20
    assert all(
        p["title"] and p["images"] and p["description"] and p["price"] > 0
        for p in items
    )
    assert items[0]["title"] == "Tulips"


@pytest.mark.parametrize("id_field", ["product_id", "productId"])
def test_vendor_format(id_field):
    row = {
        id_field: 0,
        "vendorId": 23,
        "title": "Lantern",
        "vendor_category": "decor",
        "vendor_category_desc": "Diwali lights",
        "files": ["javascript:bad", {"url": "https://example.org/light.png"}],
    }
    product = normalize(row)
    assert product.id == "0" and product.vendor_id == "23"
    assert product.images == ("https://example.org/light.png",)
    assert product.description == "" and product.price is None
    assert Recommender([product]).search("Diwali") == [product]


@pytest.mark.parametrize(
    "invalid",
    [
        {"stock": 0},
        {"status": "DRAFT"},
        {"isApproved": False},
        {"deletedAt": "2026-01-01"},
        {"name": " "},
    ],
)
def test_unavailable(invalid):
    assert normalize({"id": "01", "name": "Rose", **invalid}) is None


@pytest.mark.parametrize(
    ("occasion", "expected"),
    [
        ("BIRTHDAY", "Luxury Chocolates"),
        ("Wedding", "Couple Mugs"),
        ("Diwali", "Diwali Luxury Gift Hampers"),
        ("Deepavali", "Diwali Dry fruits hampers"),
        ("Valentine’s Day", "Forever Rose"),
        ("Office Party", "Executive pens"),
        ("Our wedding anniversary", "Custom star map"),
        ("A new home", "Housewarming Gifts"),
        ("baby shower", "Baby Shower & Newborn Gifts"),
        ("kids birthday", "Arts & craft kits"),
        ("lavender", "Lavender Candle"),
    ],
)
def test_relevance(client, occasion, expected):
    params = {"occasion": occasion, "limit": 4}
    response = client.get("/api/recommendations", params=params)
    assert response.status_code == 200
    result = response.json()
    assert len(result["products"]) == min(result["total"], 4)
    assert expected in [p["title"] for p in result["products"]]
    assert client.get("/api/recommendations", params=params).json() == result


def test_empty_and_validation(client):
    endpoint = "/api/recommendations"
    for q in ["", "   ", "x" * 101]:
        assert client.get(endpoint, params={"occasion": q}).status_code == 422
    for q in ["unicorn moonwalk", "!!!", "gift ideas"]:
        assert client.get(endpoint, params={"occasion": q}).json()["products"] == []
    assert Recommender([]).search("wedding") == []
