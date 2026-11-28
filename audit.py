"""Auditoria local: uma linha JSON por chamada às funções de acesso."""
from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

_WRITE_LOCK = Lock()


class DataAudit:
    def __init__(self, path: Path):
        self.path = Path(path)

    @contextmanager
    def call(self, function: str, caller: str, parameters: dict):
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "function": function,
            "caller": caller,
            "parameters": parameters,
            "returned_count": 0,
            "record_ids": [],
            "status": "success",
            "error": None,
        }
        try:
            yield event
        except Exception as exc:
            event.update(status="error", error=type(exc).__name__, returned_count=0, record_ids=[])
            raise
        finally:
            # Sem nomes, sessões ou mensagens de exceções que possam conter PII.
            line = json.dumps(event, ensure_ascii=False) + "\n"
            with _WRITE_LOCK:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as stream:
                    stream.write(line)
