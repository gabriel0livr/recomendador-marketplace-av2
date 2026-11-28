"""Única camada pela qual o recomendador lê o catálogo versionado."""
from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path
from typing import Any

from audit import DataAudit

ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "data" / "catalogo.json"
LOG_PATH = ROOT / "logs" / "data_usage.jsonl"


class ProductNotFoundError(LookupError):
    """O identificador consultado não existe no catálogo."""


class CatalogDataError(ValueError):
    """O catálogo está vazio, corrompido ou não respeita o dicionário."""


def safe_product_id(value: str) -> str:
    """Registra apenas IDs do domínio, mesmo se a entrada HTTP for texto livre."""
    return value if re.fullmatch(r"p[0-9]{3}", value) else "[id_invalido]"


class CatalogRepository:
    def __init__(self, catalog_path=None, log_path=None):
        self.path = Path(catalog_path or os.environ.get("CATALOG_PATH", DATA_PATH))
        self.audit = DataAudit(Path(log_path or os.environ.get("DATA_USAGE_LOG", LOG_PATH)))

    def _read(self) -> list[dict[str, Any]]:
        """Detalhe privado: só é chamado dentro das duas funções auditadas."""
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeError) as exc:
            raise CatalogDataError("Catálogo não contém JSON UTF-8 válido.") from exc
        products = raw.get("produtos") if isinstance(raw, dict) else None
        if not isinstance(products, list) or not products:
            raise CatalogDataError("O catálogo precisa conter uma lista não vazia de produtos.")
        ids = set()
        for product in products:
            if not isinstance(product, dict):
                raise CatalogDataError("Cada produto precisa ser um objeto.")
            for field in ("produtoId", "nome", "categoria", "categoriaPai"):
                if not isinstance(product.get(field), str) or not product[field].strip():
                    raise CatalogDataError("Campo textual ausente ou inválido.")
            pid = product["produtoId"]
            if not re.fullmatch(r"p[0-9]{3}", pid) or pid in ids:
                raise CatalogDataError("ID inválido ou duplicado.")
            ids.add(pid)
            for field in ("estoque", "vendas"):
                if type(product.get(field)) is not int or product[field] < 0:
                    raise CatalogDataError("Estoque e vendas devem ser inteiros não negativos.")
            price = product.get("preco")
            if type(price) not in (int, float) or not math.isfinite(price) or price < 0:
                raise CatalogDataError("Preço deve ser um número finito não negativo.")
            complements = product.get("complementares")
            if not isinstance(complements, list) or any(
                not isinstance(pid, str) or not re.fullmatch(r"p[0-9]{3}", pid)
                for pid in complements
            ):
                raise CatalogDataError("Complementares deve ser uma lista de IDs.")
        if any(set(product["complementares"]) - ids for product in products):
            raise CatalogDataError("Há um complementar que não existe no catálogo.")
        return products

    def buscar_produto(self, produto_id: str, *, chamador: str) -> dict[str, Any]:
        """Obtém o produto aberto; ausência gera erro claro e uma linha no log."""
        with self.audit.call("buscar_produto", chamador, {"produtoId": safe_product_id(produto_id)}) as event:
            for product in self._read():
                if product["produtoId"] == produto_id:
                    event.update(returned_count=1, record_ids=[produto_id])
                    return product
            raise ProductNotFoundError(produto_id)

    def buscar_candidatos(
        self, categoria: str, categoria_pai: str, complementares: list[str],
        excluidos: set[str], *, chamador: str,
    ) -> list[dict[str, Any]]:
        """Retorna relacionados em estoque; nenhuma correspondência resulta em []."""
        parameters = {
            "categoria": categoria,
            "categoriaPai": categoria_pai,
            "complementares": sorted(safe_product_id(pid) for pid in complementares),
            "excluidos": sorted(safe_product_id(pid) for pid in excluidos),
        }
        with self.audit.call("buscar_candidatos", chamador, parameters) as event:
            candidates = [
                product for product in self._read()
                if product["estoque"] > 0 and product["produtoId"] not in excluidos
                and (product["categoria"] == categoria
                     or product["categoriaPai"] == categoria_pai
                     or product["produtoId"] in complementares)
            ]
            event.update(returned_count=len(candidates), record_ids=[p["produtoId"] for p in candidates])
            return candidates
