"""Acceso de solo lectura al Oracle de Algoritmo con python-oracledb.

Oracle 11g no está soportado por el modo thin (requiere 12.1+), así que se usa el modo thick
con un Oracle Instant Client (ORACLE_CLIENT_LIB_DIR, o el que esté en el PATH).
"""

import contextlib
import logging
import threading
from collections.abc import Mapping, Sequence
from typing import Any

import oracledb

from stop_sync.config import Settings
from stop_sync.db import sql as sqlmod

logger = logging.getLogger("stop_sync.db.oracle")

Fila = dict[str, Any]

_lock = threading.Lock()
_modo_thick = False


def _iniciar_modo_thick(lib_dir: str | None) -> None:
    global _modo_thick
    with _lock:
        if not _modo_thick:
            oracledb.init_oracle_client(lib_dir=lib_dir or None)
            _modo_thick = True


class Oracle:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._conexion: oracledb.Connection | None = None

    def _conectar(self) -> oracledb.Connection:
        if self._conexion is None:
            s = self._settings
            _iniciar_modo_thick(s.oracle_client_lib_dir)
            self._conexion = oracledb.connect(
                user=s.oracle_user,
                password=s.oracle_password.get_secret_value(),
                dsn=s.oracle_dsn,
            )
        return self._conexion

    def consultar(
        self,
        archivo: str,
        binds: Mapping[str, Any] | None = None,
        listas: Mapping[str, Sequence[Any]] | None = None,
    ) -> list[Fila]:
        texto, extra = sqlmod.expandir_listas(sqlmod.cargar("oracle", archivo), listas)
        with self._conectar().cursor() as cursor:
            cursor.execute(texto, {**(binds or {}), **extra})
            columnas = [d[0].lower() for d in cursor.description]
            return [dict(zip(columnas, fila, strict=True)) for fila in cursor.fetchall()]

    def ping(self) -> str:
        return str(self._conectar().version)

    def cerrar(self) -> None:
        if self._conexion is not None:
            with contextlib.suppress(oracledb.Error):
                self._conexion.close()
            self._conexion = None
