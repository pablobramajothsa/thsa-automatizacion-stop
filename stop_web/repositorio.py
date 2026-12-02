"""Consultas de la app web sobre la base "logistica" (SQL en stop_sync/sql/mysql/Web*.sql)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol

from stop_sync.valores import FECHA_DELPHI
from stop_web.cifrado import cifrar

Fila = dict[str, Any]


class Base(Protocol):
    def consultar(
        self,
        archivo: str,
        binds: Mapping[str, Any] | None = None,
        listas: Mapping[str, Sequence[Any]] | None = None,
    ) -> list[Fila]: ...

    def ejecutar(
        self,
        archivo: str,
        binds: Mapping[str, Any] | None = None,
        listas: Mapping[str, Sequence[Any]] | None = None,
    ) -> int: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...


@dataclass(frozen=True)
class Usuario:
    id: int
    usuario: str
    nombre: str


@dataclass(frozen=True)
class NuevosPendientes:
    turnos: list[str]
    especie: int
    fecha: date
    comprador: int
    corredor: int
    entregador: int
    vendedor: int


def _limpio(valor: Any) -> Any:
    """Valores listos para JSON: la fecha 0 de Delphi es "sin fecha"; Decimal a número."""
    if isinstance(valor, datetime):
        return None if valor.date() == FECHA_DELPHI.date() else valor
    if isinstance(valor, date):
        return None if valor == FECHA_DELPHI.date() else valor
    if isinstance(valor, Decimal):
        return int(valor) if valor == valor.to_integral_value() else float(valor)
    if isinstance(valor, bytes | bytearray):
        return valor.decode("utf-8", errors="replace")
    return valor


def _limpiar(filas: list[Fila]) -> list[Fila]:
    return [{k: _limpio(v) for k, v in fila.items()} for fila in filas]


class Repositorio:
    def __init__(self, base: Base, clave_cifrado: int) -> None:
        self._base = base
        self._clave = clave_cifrado

    # --- Usuarios ---------------------------------------------------------------------------

    def login(self, usuario: str, contrasena: str) -> Usuario | None:
        filas = self._base.consultar(
            "WebLogin.sql",
            {"username": usuario.strip().upper(), "password": cifrar(contrasena, self._clave)},
        )
        if not filas:
            return None
        f = filas[0]
        return Usuario(int(f["id"]), str(f["username"]), str(f["nombre"] or f["username"]))

    def cambiar_contrasena(self, id_usuario: int, actual: str, nueva: str) -> bool:
        try:
            n = self._base.ejecutar(
                "WebChangePassword.sql",
                {
                    "id": id_usuario,
                    "actual": cifrar(actual, self._clave),
                    "nueva": cifrar(nueva, self._clave),
                },
            )
            self._base.commit()
        except Exception:
            self._base.rollback()
            raise
        return n == 1

    # --- Visor de cupos ---------------------------------------------------------------------

    def cupos(self) -> list[Fila]:
        return _limpiar(self._base.consultar("WebSelectLines.sql"))

    def estados(self) -> list[Fila]:
        return _limpiar(self._base.consultar("WebSelectStatus.sql"))

    # --- Turnos sin CTG ---------------------------------------------------------------------

    def especies(self) -> list[Fila]:
        return _limpiar(self._base.consultar("WebSelectSpeciesPending.sql"))

    def buscar_entidades(self, texto: str) -> list[Fila]:
        texto = texto.strip()
        if not texto:
            return []
        digitos = "".join(c for c in texto if c.isdigit())
        return _limpiar(
            self._base.consultar(
                "WebSearchEntities.sql",
                {
                    "texto": texto,
                    "patron": f"%{texto}%",
                    "patronDigitos": f"%{digitos}%" if len(digitos) >= 3 else None,
                },
            )
        )

    def entidades(self, codigos: Sequence[int]) -> list[Fila]:
        codigos = sorted({int(c) for c in codigos if int(c) > 0})
        if not codigos:
            return []
        return _limpiar(self._base.consultar("WebSelectEntities.sql", listas={"codigos": codigos}))

    def pendientes(self) -> list[Fila]:
        return _limpiar(self._base.consultar("WebSelectPending.sql"))

    def agregar_pendientes(self, datos: NuevosPendientes, usuario: Usuario) -> int:
        """Devuelve cuántos turnos se agregaron (los que ya estaban pendientes se ignoran)."""
        agregados = 0
        try:
            for turno in datos.turnos:
                agregados += self._base.ejecutar(
                    "WebInsertPending.sql",
                    {
                        "id": turno,
                        "user": usuario.nombre,
                        "date": datos.fecha,
                        "species": datos.especie,
                        "addresee": datos.comprador,
                        "runnerV": datos.corredor,
                        "commercialRepresentative": datos.entregador,
                        "commercialSender": datos.vendedor,
                    },
                )
            self._base.commit()
        except Exception:
            self._base.rollback()
            raise
        return agregados

    def eliminar_pendientes(self, turnos: Sequence[str]) -> int:
        if not turnos:
            return 0
        try:
            n = self._base.ejecutar("WebDeletePending.sql", listas={"ids": list(turnos)})
            self._base.commit()
        except Exception:
            self._base.rollback()
            raise
        return n
