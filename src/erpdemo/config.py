"""Configuración por variables de entorno.

Las contraseñas se leen de archivos (<PREFIJO>_PASSWORD_FILE), que es como las
entrega Docker con `secrets`. Para desarrollo local se acepta <PREFIJO>_PASSWORD.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ConfigError(RuntimeError):
    pass


def read_secret(name: str) -> str:
    path = os.environ.get(f"{name}_FILE")
    if path:
        try:
            value = Path(path).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise ConfigError(f"No se pudo leer {name}_FILE") from exc
    else:
        value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"Falta {name}_FILE (o {name})")
    return value


@dataclass(frozen=True)
class DbConfig:
    host: str
    port: int
    dbname: str
    user: str
    password: str = field(repr=False)
    sslmode: str = "prefer"

    def connect_kwargs(self, application_name: str) -> dict[str, Any]:
        return {
            "host": self.host,
            "port": self.port,
            "dbname": self.dbname,
            "user": self.user,
            "password": self.password,
            "sslmode": self.sslmode,
            "connect_timeout": 10,
            "application_name": application_name,
        }


def db_from_env(prefix: str, *, default_db: str, default_user: str) -> DbConfig:
    env = os.environ
    try:
        port = int(env.get(f"{prefix}_PORT", "5432"))
    except ValueError as exc:
        raise ConfigError(f"{prefix}_PORT no es un número") from exc
    return DbConfig(
        host=env.get(f"{prefix}_HOST", "localhost"),
        port=port,
        dbname=env.get(f"{prefix}_DB", default_db),
        user=env.get(f"{prefix}_USER", default_user),
        password=read_secret(f"{prefix}_PASSWORD"),
        sslmode=env.get(f"{prefix}_SSLMODE", "prefer"),
    )
