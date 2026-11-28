"""Demonstra que alterar um dado altera a resposta; usa cópia temporária."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from data_access import DATA_PATH, ROOT
from recommender import RecommendationEngine


def run_experiment(log_path):
    original = DATA_PATH.read_bytes()
    with TemporaryDirectory(prefix="marketplace-av2-") as directory:
        copy_path = Path(directory) / "catalogo.json"
        copy_path.write_bytes(original)
        # O mesmo motor lê o arquivo novamente a cada chamada, sem reiniciar.
        engine = RecommendationEngine(copy_path, log_path)
        before = engine.recommend("p001", caller="CLI experimento")
        catalog = json.loads(copy_path.read_text(encoding="utf-8"))
        for product in catalog["produtos"]:
            if product["produtoId"] == "p004":
                product["estoque"] = 0
        copy_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
        after = engine.recommend("p001", caller="CLI experimento")
    before_ids = [p["produtoId"] for p in before["recomendacoes"]]
    after_ids = [p["produtoId"] for p in after["recomendacoes"]]
    if "p004" not in before_ids or "p004" in after_ids or DATA_PATH.read_bytes() != original:
        raise AssertionError("A experiência não apresentou o comportamento esperado.")
    return {
        "alteracao": "estoque de p004: 5 -> 0 (em cópia temporária)",
        "antes": before_ids,
        "depois": after_ids,
        "catalogo_original_preservado": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", default=ROOT / "logs" / "experimento.jsonl")
    args = parser.parse_args()
    print(json.dumps(run_experiment(args.log), ensure_ascii=False, indent=2))
