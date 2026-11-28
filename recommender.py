"""Motor simples e determinístico do mockup de recomendações.

Todo o catálogo e histórico são sintéticos. O estado de dispensas existe
apenas em memória e é indexado por identificador anonimizado de sessão.
"""
from __future__ import annotations

from pathlib import Path
from threading import RLock
from typing import Any

from data_access import DATA_PATH, CatalogRepository, ProductNotFoundError


class RecommendationEngine:
    def __init__(self, catalog_path: Path | None = None, log_path: Path | None = None) -> None:
        self.repository = CatalogRepository(catalog_path, log_path)
        self._dismissed: dict[str, set[str]] = {}
        self._lock = RLock()

    def reset_sessions(self) -> None:
        """Limpa estado transitório; usado nos testes e em reinicializações."""
        with self._lock:
            self._dismissed.clear()

    def dismiss(self, user_id: str, product_id: str, *, caller: str = "RecommendationEngine.dismiss") -> dict[str, str]:
        self.repository.buscar_produto(product_id, chamador=caller)
        with self._lock:
            self._dismissed.setdefault(user_id, set()).add(product_id)
        return {"usuarioId": user_id, "produtoId": product_id, "estado": "dispensado"}

    def recommend(self, product_id: str, user_id: str | None = None, quantity: int = 5,
                  *, caller: str = "RecommendationEngine.recommend") -> dict[str, Any]:
        if type(quantity) is not int or not 1 <= quantity <= 5:
            raise ValueError("A quantidade deve ser um inteiro de 1 a 5.")
        current = self.repository.buscar_produto(product_id, chamador=caller)
        with self._lock:
            excluded = set(self._dismissed.get(user_id, set())) if user_id else set()

        # O produto aberto nunca deve aparecer na própria lista.
        excluded.add(product_id)
        candidates = self.repository.buscar_candidatos(
            current["categoria"], current["categoriaPai"], current["complementares"],
            excluded, chamador=caller,
        )
        available = {p["produtoId"]: p for p in candidates}
        # Normalização local, calculada apenas com os registros obtidos pelas funções.
        max_sales = max([current["vendas"], *(p["vendas"] for p in candidates), 1])
        popularity = {pid: p["vendas"] / max_sales for pid, p in available.items()}
        same_category = [
            pid for pid, p in available.items()
            if p["categoria"] == current["categoria"]
        ]
        parent_category = [
            pid for pid, p in available.items()
            if p["categoriaPai"] == current["categoriaPai"]
            and p["categoria"] != current["categoria"]
        ]
        complements = set(current.get("complementares", [])) & set(available)

        if user_id:
            strategy = "categoria_complementar"
            # O sinal de coocorrência eleva os complementares, mantendo score
            # decrescente. A reserva garante ao menos um complementar quando
            # existe algum complementar disponível no catálogo.
            def score(pid: str) -> float:
                item_popularity = popularity[pid]
                cooccurrence = 1.0 if pid in complements else 0.0
                if available[pid]["categoria"] == current["categoria"]:
                    return round(0.60 * item_popularity + 0.40 * cooccurrence, 4)
                return round(0.40 * item_popularity + 0.20 * cooccurrence, 4)

            ranked_same = sorted(same_category, key=lambda pid: (score(pid), available[pid]["vendas"], pid), reverse=True)
            ranked_parent = sorted(parent_category, key=lambda pid: (score(pid), available[pid]["vendas"], pid), reverse=True)
            pool = ranked_same + ranked_parent
            selected = pool[:quantity]
            if complements and not (set(selected) & complements):
                forced = max(complements, key=lambda pid: (score(pid), available[pid]["vendas"], pid))
                if len(selected) < quantity:
                    selected.append(forced)
                elif selected:
                    selected[-1] = forced
            selected = sorted(set(selected), key=lambda pid: (score(pid), available[pid]["vendas"], pid), reverse=True)[:quantity]
        else:
            # Cold start: mais vendidos da categoria; usa a categoria pai
            # apenas para completar o limite solicitado.
            strategy = "cold_start"
            ranked_same = sorted(same_category, key=lambda pid: (available[pid]["vendas"], pid), reverse=True)
            ranked_parent = sorted(parent_category, key=lambda pid: (available[pid]["vendas"], pid), reverse=True)
            selected = (ranked_same + ranked_parent)[:quantity]

        recommendations = []
        for pid in selected:
            product = available[pid]
            if not user_id:
                item_score = round(popularity[pid], 4)
            else:
                item_score = score(pid)
            if pid in complements:
                reason = "complementar"
            elif product["categoria"] == current["categoria"]:
                reason = "mesma_categoria" if strategy != "cold_start" else "mais_vendido_categoria"
            else:
                reason = "categoria_pai" if strategy != "cold_start" else "mais_vendido_categoria_pai"
            recommendations.append({
                "produtoId": pid,
                "nome": product["nome"],
                "categoria": product["categoria"],
                "preco": product["preco"],
                "score": item_score,
                "motivo": reason,
            })

        return {
            "produtoId": product_id,
            "estrategia": strategy,
            "recomendacoes": recommendations,
        }
