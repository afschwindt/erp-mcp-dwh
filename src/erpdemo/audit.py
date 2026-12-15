"""Registro de auditoría: una línea JSON por llamada a una herramienta.

Va a stderr (stdout es el canal del protocolo MCP) y, si se define
AUDIT_LOG_FILE, también a ese archivo.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import UTC, datetime
from typing import Any

_log = logging.getLogger("erp-mcp.audit")
_MAX_TEXTO = 2000


def configurar() -> None:
    _log.setLevel(logging.INFO)
    _log.propagate = False
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if path := os.environ.get("AUDIT_LOG_FILE"):
        handlers.append(logging.FileHandler(path, encoding="utf-8"))
    for h in handlers:
        h.setFormatter(logging.Formatter("%(message)s"))
        _log.addHandler(h)


def _recortar(valor: Any) -> Any:
    if isinstance(valor, str) and len(valor) > _MAX_TEXTO:
        return valor[:_MAX_TEXTO] + "…"
    return valor


def registrar(
    herramienta: str, args: dict[str, Any], resultado: str, ms: float, **extra: Any
) -> None:
    evento = {
        "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
        "herramienta": herramienta,
        "args": {k: _recortar(v) for k, v in args.items()},
        "resultado": resultado,
        "ms": round(ms, 1),
        **extra,
    }
    _log.info(json.dumps(evento, ensure_ascii=False, default=str))
