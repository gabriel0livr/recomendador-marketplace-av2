"""Entrada pelo terminal para o mesmo motor utilizado pela API."""
from __future__ import annotations

import argparse
import json

from data_access import CatalogDataError, ProductNotFoundError
from recommender import RecommendationEngine


def main():
    parser = argparse.ArgumentParser(description="Recomenda produtos do marketplace fictício.")
    parser.add_argument("produtoId")
    parser.add_argument("--usuario", help="Identificador fictício da sessão; nunca é gravado no log.")
    parser.add_argument("--quantidade", type=int, choices=range(1, 6), default=5)
    parser.add_argument("--catalogo")
    parser.add_argument("--log")
    args = parser.parse_args()
    engine = RecommendationEngine(args.catalogo, args.log)
    try:
        result = engine.recommend(args.produtoId, args.usuario, args.quantidade, caller="CLI recomendar")
    except ProductNotFoundError:
        print(json.dumps({"erro": "produto_nao_encontrado"}, ensure_ascii=False))
        return 1
    except (CatalogDataError, OSError):
        print(json.dumps({"erro": "falha_ao_acessar_dados_ou_log"}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
