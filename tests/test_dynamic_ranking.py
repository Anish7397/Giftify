"""Regressions for model-driven search when inventory or Grok availability changes."""

import json

import httpx
from fastapi.testclient import TestClient

from backend.llm.client import Grok
from backend.main import app
from backend.recommendation.engine import Recommender
from backend.recommendation.semantic_search import SemanticIndex
from backend.utils.data_loader import normalize


def test_new_inventory_changes_results_without_an_event_mapping():
    def catalog(title, description):
        return normalize(
            {"id": title, "title": title, "description": description, "price": 450}
        )

    compass = catalog("Pocket compass", "Navigate trails and find north while hiking.")
    bell = catalog("Brass bicycle bell", "A handlebar bell to signal when cycling.")
    drum = catalog("Steel tongue drum", "Play melodies at a percussion workshop.")
    for products in ([compass, bell, drum], [bell, drum]):
        engine = Recommender(products, SemanticIndex(products, index_dir=None))
        trail = engine.search("navigation for a mountain hiker")
        if compass in products:
            assert trail and trail[0] == compass
        else:
            assert compass not in trail
        assert engine.search("percussion workshop")[0] == drum


def test_provider_response_changes_the_same_search(monkeypatch):
    def provider(request):
        assert request.url.host == "api.x.ai"
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer xai-test"
        assert (
            json.loads(request.content)["messages"][-1]["content"]
            == "a little surprise"
        )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "occasion": None,
                                    "keywords": [concept[0]],
                                    "exclude": [],
                                    "max_price": None,
                                }
                            )
                        }
                    }
                ]
            },
        )

    concept = ["indoor plants"]
    with TestClient(app) as client:
        grok = Grok("xai-test", "example", transport=httpx.MockTransport(provider))
        monkeypatch.setattr(app.state, "grok", grok)
        try:

            def top():
                response = client.post(
                    "/api/recommendations", json={"occasion": "a little surprise"}
                )
                assert response.status_code == 200
                data = response.json()
                assert data["llm_status"] == "used"
                return data["products"][0]["title"]

            assert "plant" in top().lower()
            concept[0] = "fountain pens"
            assert "pen" in top().lower()
        finally:
            grok.close()


def test_invalid_provider_output_and_cursor_key_fall_back():
    def should_never_send(request):
        raise AssertionError("Cursor key was sent to an inference endpoint")

    cases = [
        ("grok_example", should_never_send, "cursor_key"),
        (
            "xai-test",
            lambda _: httpx.Response(
                200, json={"choices": [{"message": {"content": None}}]}
            ),
            "invalid_response",
        ),
        ("xai-test", lambda _: httpx.Response(401), "unauthorized"),
    ]
    with TestClient(app) as client:
        local = client.post(
            "/api/recommendations", json={"occasion": "Diwali", "use_llm": False}
        ).json()
        configured = app.state.grok
        try:
            for key, handler, status in cases:
                app.state.grok = Grok(
                    key, "example", transport=httpx.MockTransport(handler)
                )
                try:
                    data = client.post(
                        "/api/recommendations", json={"occasion": "Diwali"}
                    ).json()
                    assert data["llm_status"] == status
                    assert data["products"] == local["products"]
                finally:
                    app.state.grok.close()
        finally:
            app.state.grok = configured
