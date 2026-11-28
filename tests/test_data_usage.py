import json
from datetime import datetime

import pytest

from data_access import DATA_PATH, CatalogDataError, CatalogRepository, ProductNotFoundError
from demo import run_demo
from experiment import run_experiment
from recommender import RecommendationEngine
from usage_summary import summarize


def read_log(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_three_calls_generate_five_events_and_correct_summary(tmp_path):
    log = tmp_path / "demo.jsonl"
    responses = run_demo(log)
    assert responses[0]["estrategia"] == "categoria_complementar"
    assert responses[1]["estrategia"] == "cold_start"
    assert responses[2]["erro"] == "produto_nao_encontrado"
    events = read_log(log)
    assert len(events) == 5
    for event in events:
        assert datetime.fromisoformat(event["timestamp"]).tzinfo is not None
        assert event["caller"] == "CLI demo"
        assert event["returned_count"] == len(event["record_ids"])
    result = summarize(log)
    assert result["chamadas_por_funcao"] == {"buscar_candidatos": 2, "buscar_produto": 3}
    assert result["total_erros"] == 1
    assert result["erros_por_tipo"] == {"ProductNotFoundError": 1}
    assert result["produtos_solicitados"] == {"p001": 2, "p999": 1}
    assert {item["produtoId"]: item["retornos"] for item in result["registros_mais_consultados"]} == {
        pid: 2 for pid in ["p001", "p002", "p003", "p004", "p005", "p007"]
    }
    assert result["nunca_retornados"] == ["p006", "p008", "p009", "p010", "p011", "p012", "p013"]


def test_log_is_appended_and_never_erases_previous_events(tmp_path):
    log = tmp_path / "demo.jsonl"
    run_demo(log)
    original_bytes = log.read_bytes()
    run_demo(log)
    assert log.read_bytes().startswith(original_bytes)
    assert len(read_log(log)) == 10
    assert summarize(log)["total_erros"] == 2


def test_product_without_similar_items_returns_empty_and_logs_success(tmp_path):
    log = tmp_path / "empty.jsonl"
    engine = RecommendationEngine(log_path=log)
    response = engine.recommend("p013", caller="teste sem semelhantes")
    assert response["recomendacoes"] == []
    event = read_log(log)[-1]
    assert event["function"] == "buscar_candidatos"
    assert event["status"] == "success"
    assert event["returned_count"] == 0
    assert event["record_ids"] == []


def test_access_functions_handle_not_found_and_empty_queries(tmp_path):
    log = tmp_path / "access.jsonl"
    repository = CatalogRepository(log_path=log)
    with pytest.raises(ProductNotFoundError):
        repository.buscar_produto("p999", chamador="teste")
    assert repository.buscar_candidatos("inexistente", "inexistente", [], set(), chamador="teste") == []
    assert [event["status"] for event in read_log(log)] == ["error", "success"]


def test_session_and_arbitrary_input_are_not_copied_to_data_log(tmp_path):
    log = tmp_path / "privacy.jsonl"
    engine = RecommendationEngine(log_path=log)
    engine.recommend("p001", "sessao-ficticia-nao-logar")
    with pytest.raises(ProductNotFoundError):
        engine.recommend("texto-livre-nao-logar")
    text = log.read_text(encoding="utf-8")
    assert "sessao-ficticia-nao-logar" not in text
    assert "texto-livre-nao-logar" not in text
    assert read_log(log)[-1]["parameters"] == {"produtoId": "[id_invalido]"}


def test_stock_change_changes_response_without_modifying_original(tmp_path):
    original = DATA_PATH.read_bytes()
    result = run_experiment(tmp_path / "experiment.jsonl")
    assert result["antes"] == ["p004", "p007", "p002", "p003", "p005"]
    assert result["depois"] == ["p007", "p002", "p003", "p005"]
    assert DATA_PATH.read_bytes() == original


@pytest.mark.parametrize("content", ["{", '{"produtos": []}'])
def test_broken_or_empty_catalog_is_logged_as_error(tmp_path, content):
    catalog, log = tmp_path / "catalog.json", tmp_path / "error.jsonl"
    catalog.write_text(content, encoding="utf-8")
    engine = RecommendationEngine(catalog, log)
    with pytest.raises(CatalogDataError):
        engine.recommend("p001")
    assert read_log(log)[0]["error"] == "CatalogDataError"


def test_missing_catalog_is_logged_as_error(tmp_path):
    log = tmp_path / "error.jsonl"
    engine = RecommendationEngine(tmp_path / "missing.json", log)
    with pytest.raises(FileNotFoundError):
        engine.recommend("p001")
    assert read_log(log)[0]["error"] == "FileNotFoundError"


def test_zero_sales_does_not_cause_division_by_zero(tmp_path):
    catalog, log = tmp_path / "catalog.json", tmp_path / "usage.jsonl"
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    for product in data["produtos"]:
        product["vendas"] = 0
    catalog.write_text(json.dumps(data), encoding="utf-8")
    result = RecommendationEngine(catalog, log).recommend("p001")
    assert result["recomendacoes"]
    assert all(product["score"] == 0 for product in result["recomendacoes"])


def test_summary_with_no_log_reports_zero_and_all_products_unused(tmp_path):
    summary = summarize(tmp_path / "not-created.jsonl")
    assert summary["total_chamadas"] == 0
    assert summary["total_erros"] == 0
    assert len(summary["nunca_retornados"]) == 13


@pytest.mark.parametrize("content", ["{\n", '{}\n', '{"function": []}\n'])
def test_summary_identifies_malformed_line_instead_of_silently_ignoring_it(tmp_path, content):
    log = tmp_path / "broken.jsonl"
    log.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match="Linha 1 inválida"):
        summarize(log)
