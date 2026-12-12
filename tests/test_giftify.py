import json

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.llm.client import Grok
from backend.llm.prompts import Intent
from backend.main import app
from backend.recommendation.engine import Recommender
from backend.recommendation.preferences import Preferences
from backend.recommendation.semantic_search import SemanticIndex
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
    # The discovery shelf includes one representative per category before repeats.
    assert len({p["category"] for p in items[:20]}) == 20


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
        ("BIRTHDAY", {"Luxury Chocolates", "Flower", "Teddy bears"}),
        ("Wedding", {"Couple Mugs", "Couple Perfumes", "Engagement Gift"}),
        ("Diwali", {"Diwali Luxury Gift Hampers"}),
        ("Deepavali", {"Diwali Dry fruits hampers"}),
        ("Valentine’s Day", {"Forever Rose", "Couple Perfumes", "Luxury Chocolates"}),
        ("Office Party", {"Executive pens", "Self-Care Kits", "Digital Gift Cards"}),
        ("Our wedding anniversary", {"Custom star map", "Couple Mugs", "Couple Perfumes"}),
        ("A new home", {"Housewarming Gifts"}),
        ("baby shower", {"Baby Shower & Newborn Gifts"}),
        ("kids birthday", {"Arts & craft kits", "Teddy bears", "Painting & coloring kits"}),
        ("lavender", {"Lavender Candle"}),
        ("a keepsake for stargazers", {"Custom star map"}),
        ("botanical greenery for an apartment", {"Indoor plants & planters"}),
    ],
)
def test_relevance(client, occasion, expected):
    params = {"occasion": occasion, "limit": 4}
    response = client.get("/api/recommendations", params=params)
    assert response.status_code == 200
    result = response.json()
    assert len(result["products"]) == min(result["total"], 4)
    assert expected.intersection(p["title"] for p in result["products"])
    assert client.get("/api/recommendations", params=params).json() == result


def test_empty_and_validation(client):
    endpoint = "/api/recommendations"
    for q in ["", "   ", "x" * 101]:
        assert client.get(endpoint, params={"occasion": q}).status_code == 422
    for q in ["unicorn moonwalk", "!!!", "gift ideas", "z" * 100]:
        assert client.get(endpoint, params={"occasion": q}).json()["products"] == []
    assert Recommender([]).search("wedding") == []


def test_status_and_semantic_search(client):
    status = client.get("/api/status")
    assert status.status_code == 200
    payload = status.json()
    assert payload["products"] == 104
    assert payload["semantic"] is True
    assert payload["reranker"] is True
    assert payload["catalog_vocabulary"] is True

    response = client.post(
        "/api/recommendations",
        json={"occasion": "eco friendly gift", "limit": 5, "use_llm": False},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["semantic"] is True
    assert data["llm_status"] == "off"
    assert any("Recycled" in p["title"] for p in data["products"])


def test_faiss_index_persistence_and_empty_guards(tmp_path):
    empty_index = SemanticIndex([], index_dir=tmp_path)
    assert empty_index.index.ntotal == 0
    assert empty_index.scores("birthday").size == 0

    sample = [
        normalize({
            "id": "p1",
            "title": "Ceramic Tea Set",
            "vendor_category_desc": "Kitchen & Dining",
            "description": "Handcrafted stoneware teapot and cups for cozy evenings.",
            "price": 1200,
            "files": ["https://example.org/tea.png"],
        }),
        normalize({
            "id": "p2",
            "title": "Leather Journal",
            "vendor_category_desc": "Stationery",
            "description": "Refillable travel notebook for writers.",
            "price": 800,
            "files": ["https://example.org/journal.png"],
        }),
    ]
    first = SemanticIndex(sample, index_dir=tmp_path)
    assert (tmp_path / "catalog.faiss").is_file()
    assert (tmp_path / "catalog.sha256").is_file()
    assert first.encoder.encode([]).shape == (0, 384)

    vectors = first.encoder.encode(["cozy tea gift"])
    assert vectors.shape == (1, 384)
    assert np.isclose(np.linalg.norm(vectors[0]), 1.0, atol=1e-4)

    reloaded = SemanticIndex(sample, index_dir=tmp_path)
    scores = reloaded.scores("teapot for cozy evenings")
    assert scores.shape == (2,)
    assert scores[0] > scores[1]


def test_preferences_parsing_and_filtering():
    prefs = Preferences.parse("Birthday gift under Rs 1.5k, no flowers")
    assert prefs.ceiling == 1499.99
    assert prefs.excluded == ("flowers",)
    assert prefs.permits(900, "luxury chocolates chocolates")
    assert not prefs.permits(1500, "luxury chocolates chocolates")
    assert not prefs.permits(500, "tulips flowers")


def test_grok_client_states_and_mocked_post(client, monkeypatch):
    assert Grok("", "grok-4.7").status == "missing_key"
    assert Grok("xai-test", "grok-4.7", enabled=False).status == "disabled"
    assert Grok("grok_123", "grok-4.7").status == "cursor_key"

    def ok_handler(request):
        body = json.dumps({
            "occasion": "Promotion",
            "keywords": ["indoor plants"],
            "exclude": ["flowers"],
            "max_price": 1000,
        })
        return httpx.Response(200, json={"choices": [{"message": {"content": f"```json\n{body}\n```"}}]})

    grok = Grok("xai-valid", "grok-4.7", transport=httpx.MockTransport(ok_handler))
    intent, state = grok.interpret("My sister got a promotion, loves gardening, no flowers, under Rs 1000")
    assert state == "used"
    assert isinstance(intent, Intent)
    assert intent.occasion == "Promotion"
    assert intent.max_price == 1000

    monkeypatch.setitem(app.state._state, "grok", grok)
    res = client.post(
        "/api/recommendations",
        json={"occasion": "My sister got a promotion, loves gardening, no flowers, under Rs 1000", "limit": 10},
    )
    assert res.status_code == 200
    payload = res.json()
    assert payload["llm_status"] == "used"
    assert payload["max_price"] == 999.99
    assert payload["excluded"] == ["flowers"]
    assert payload["keywords"] == ["indoor plants"]
    assert payload["products"][0]["title"] == "Indoor plants & planters"
    assert payload["total"] >= 1
    assert all(p["price"] <= 1000 for p in payload["products"])
    assert all("flower" not in p["category"].lower() for p in payload["products"])

    rate_limited = Grok(
        "xai-valid",
        "grok-4.7",
        transport=httpx.MockTransport(lambda req: httpx.Response(429)),
    )
    assert rate_limited.interpret("Birthday") == (None, "rate_limited")
    assert rate_limited.status == "cooldown"
    grok.close()
    rate_limited.close()
