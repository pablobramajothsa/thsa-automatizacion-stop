from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime
from typing import Any

import pytest
from pydantic import SecretStr

from stop_sync.config import Settings


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        stop_base_url="https://stop.test/turnos/v1.1.0",
        stop_api_key=SecretStr("CLAVE-DE-PRUEBA-1234"),
        afip_entorno="homologacion",
        afip_cuit_representada=30000000007,
        data_dir=tmp_path / "data",
        log_dir=tmp_path / "logs",
    )


Respuesta = list[dict[str, Any]] | Callable[[Mapping[str, Any], Mapping[str, Any]], list]


class FakeBase:
    """Registra cada sentencia y devuelve respuestas predefinidas por archivo SQL."""

    def __init__(self, respuestas: dict[str, Respuesta] | None = None) -> None:
        self.respuestas = respuestas or {}
        self.ejecutados: list[tuple[str, dict[str, Any], dict[str, list[Any]]]] = []
        self.consultados: list[tuple[str, dict[str, Any], dict[str, list[Any]]]] = []
        self.commits = 0
        self.rollbacks = 0

    def ejecutar(
        self,
        archivo: str,
        binds: Mapping[str, Any] | None = None,
        listas: Mapping[str, Sequence[Any]] | None = None,
    ) -> int:
        self.ejecutados.append((archivo, dict(binds or {}), _listas(listas)))
        return 1

    def consultar(
        self,
        archivo: str,
        binds: Mapping[str, Any] | None = None,
        listas: Mapping[str, Sequence[Any]] | None = None,
    ) -> list[dict[str, Any]]:
        self.consultados.append((archivo, dict(binds or {}), _listas(listas)))
        r = self.respuestas.get(archivo, [])
        return list(r(binds or {}, listas or {}) if callable(r) else r)

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def archivos(self) -> list[str]:
        return [a for a, _, _ in self.ejecutados]

    def binds(self, archivo: str) -> list[dict[str, Any]]:
        return [b for a, b, _ in self.ejecutados if a == archivo]


def _listas(listas: Mapping[str, Sequence[Any]] | None) -> dict[str, list[Any]]:
    return {k: list(v) for k, v in (listas or {}).items()}


class FakeStop:
    def __init__(self, turnos=None, simples=None, especies=None) -> None:
        self._turnos = turnos or []
        self._simples = simples or []
        self._especies = especies or []
        self.ventanas: list[tuple[date, date]] = []

    def especies(self):
        return self._especies

    def terminales(self):
        return []

    def provincias(self):
        return []

    def localidades(self):
        return []

    def turnos(self, desde: date, hasta: date):
        self.ventanas.append((desde, hasta))
        return self._turnos

    def turnos_simples(self, desde: date, hasta: date):
        self.ventanas.append((desde, hasta))
        return self._simples


class FakeCpe:
    def __init__(self, fallan: set[int] | None = None) -> None:
        self.fallan = fallan or set()
        self.consultados: list[int] = []

    def consultar(self, ctg: int) -> dict[str, Any]:
        self.consultados.append(ctg)
        if ctg in self.fallan:
            raise RuntimeError(f"AFIP no encuentra {ctg}")
        return {"ctg": ctg, "estado": "AC", "fechaEmision": None}


def reloj_fijo(cuando: datetime) -> Callable[[], datetime]:
    return lambda: cuando
