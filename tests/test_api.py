from fastapi.testclient import TestClient
import pytest

from api import app, engine

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_session_state():
    engine.reset_sessions()
    yield
    engine.reset_sessions()


def test_recommendations_use_category_and_complementary_signal():
    response = client.get(
        "/api/v1/recomendacoes",
        params={"produtoId": "p001", "usuarioId": "sessao-teste-01", "quantidade": 5},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["estrategia"] == "categoria_complementar"
    ids = [item["produtoId"] for item in body["recomendacoes"]]
    assert "p001" not in ids
    assert {"p002", "p003"} & set(ids)  # coocorrência/complemento
    assert all(item["score"] >= body["recomendacoes"][i + 1]["score"] for i, item in enumerate(body["recomendacoes"][:-1]))
    assert all(item["produtoId"] != "p006" for item in body["recomendacoes"])  # sem estoque


def test_cold_start_returns_best_sellers_and_filters_out_of_estoque():
    response = client.get("/api/v1/recomendacoes", params={"produtoId": "p001", "quantidade": 5})
    assert response.status_code == 200
    body = response.json()
    assert body["estrategia"] == "cold_start"
    ids = [item["produtoId"] for item in body["recomendacoes"]]
    assert ids[:2] == ["p004", "p007"]  # notebooks disponíveis ordenados por vendas
    assert "p006" not in ids  # auscultadores sem estoque nunca aparecem
    assert len(ids) == 5


def test_dismissed_product_is_removed_from_following_session_responses():
    session = "sessao-teste-03"
    dismissed = client.post(
        "/api/v1/recomendacoes/dispensar",
        json={"produtoId": "p002", "usuarioId": session},
    )
    assert dismissed.status_code == 200
    assert dismissed.json()["estado"] == "dispensado"

    response = client.get(
        "/api/v1/recomendacoes",
        params={"produtoId": "p001", "usuarioId": session, "quantidade": 5},
    )
    assert response.status_code == 200
    assert "p002" not in [item["produtoId"] for item in response.json()["recomendacoes"]]


def test_invalid_or_unknown_product_has_documented_http_error():
    invalid = client.get("/api/v1/recomendacoes", params={"produtoId": "inexistente"})
    assert invalid.status_code == 404
    bad_quantity = client.get("/api/v1/recomendacoes", params={"produtoId": "p001", "quantidade": 6})
    assert bad_quantity.status_code == 400
    missing_product = client.get("/api/v1/recomendacoes")
    assert missing_product.status_code == 400
