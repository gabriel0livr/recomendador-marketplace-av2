"""Três chamadas repetíveis, sem servidor e sem apagar o histórico anterior."""
from __future__ import annotations

import argparse
import json

from data_access import ROOT, ProductNotFoundError
from recommender import RecommendationEngine


def run_demo(log_path, catalog_path=None):
    engine = RecommendationEngine(catalog_path, log_path)
    results = []
    for product_id, session in [("p001", "sessao-demo-01"), ("p001", None), ("p999", None)]:
        try:
            result = engine.recommend(product_id, session, caller="CLI demo")
        except ProductNotFoundError:
            result = {"produtoId": product_id, "erro": "produto_nao_encontrado"}
        results.append(result)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", default=ROOT / "logs" / "demo.jsonl")
    args = parser.parse_args()
    print(json.dumps(run_demo(args.log), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
