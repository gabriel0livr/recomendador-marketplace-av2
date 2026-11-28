"""Ferramenta administrativa: resume o JSONL e compara IDs com o catálogo."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from data_access import DATA_PATH, LOG_PATH


def summarize(log_path: Path, catalog_path: Path = DATA_PATH) -> dict:
    # Esta leitura pertence ao relatório administrativo, não ao módulo de IA.
    catalog = json.loads(Path(catalog_path).read_text(encoding="utf-8"))
    catalog_ids = {p["produtoId"] for p in catalog["produtos"]}
    calls, errors, records, requested, error_types = (Counter() for _ in range(5))
    events = []
    path = Path(log_path)
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, 1):
                try:
                    event = json.loads(line)
                    valid = (
                        isinstance(event, dict)
                        and isinstance(event.get("timestamp"), str)
                        and isinstance(event.get("function"), str)
                        and isinstance(event.get("caller"), str)
                        and isinstance(event.get("parameters"), dict)
                        and event.get("status") in ("success", "error")
                        and type(event.get("returned_count")) is int
                        and isinstance(event.get("record_ids"), list)
                        and all(isinstance(pid, str) for pid in event["record_ids"])
                        and event["returned_count"] == len(event["record_ids"])
                        and "error" in event
                        and (event["error"] is None or isinstance(event["error"], str))
                    )
                    if not valid:
                        raise ValueError("campos ausentes ou inválidos")
                except (json.JSONDecodeError, ValueError) as exc:
                    raise ValueError(f"Linha {line_number} inválida no log {path.name}.") from exc
                events.append(event)
                calls[event["function"]] += 1
                if event["status"] == "error":
                    errors[event["function"]] += 1
                    error_types[event["error"] or "desconhecido"] += 1
                records.update(event["record_ids"])
                if event["function"] == "buscar_produto":
                    requested[event["parameters"].get("produtoId", "[ausente]")] += 1
    ranked = sorted(records.items(), key=lambda item: (-item[1], item[0]))
    return {
        "total_chamadas": sum(calls.values()),
        "chamadas_por_funcao": dict(sorted(calls.items())),
        "total_erros": sum(errors.values()),
        "erros_por_funcao": {name: errors[name] for name in sorted(calls)},
        "erros_por_tipo": dict(sorted(error_types.items())),
        "produtos_solicitados": dict(sorted(requested.items())),
        "registros_mais_consultados": [{"produtoId": pid, "retornos": count} for pid, count in ranked],
        "nunca_retornados": sorted(catalog_ids - records.keys()),
        "primeira_chamada": events[0]["timestamp"] if events else None,
        "ultima_chamada": events[-1]["timestamp"] if events else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, default=LOG_PATH)
    parser.add_argument("--catalogo", type=Path, default=DATA_PATH)
    args = parser.parse_args()
    try:
        result = summarize(args.log, args.catalogo)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f"Não foi possível gerar o resumo: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
