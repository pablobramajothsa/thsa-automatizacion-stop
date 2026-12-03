"""Acceso de solo lectura al Oracle de Algoritmo con python-oracledb.

Oracle 11g no está soportado por el modo thin (requiere 12.1+), así que se usa el modo thick
con un Oracle Instant Client (ORACLE_CLIENT_LIB_DIR, o el que esté en el PATH).
"""

import contextlib
import logging
import re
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

# host:puerto/servicio (Easy Connect) y host:puerto:SID (como las URL JDBC).
_EZ_SERVICIO = re.compile(r"^(?://)?([A-Za-z0-9_.-]+)(?::(\d+))?/([A-Za-z0-9_.$#-]+)$")
_EZ_SID = re.compile(r"^([A-Za-z0-9_.-]+):(\d+):([A-Za-z0-9_$#]+)$")


def armar_dsn(texto: str) -> str:
    """Convierte host:puerto/servicio o host:puerto:SID en un descriptor completo.

    Un descriptor no depende de tnsnames.ora ni de sqlnet.ora: en servidores con clientes
    Oracle viejos instalados, un sqlnet.ora con NAMES.DIRECTORY_PATH=(TNSNAMES) hace que
    Easy Connect falle con ORA-12154. Los alias (p. ej. BASE) y los descriptores quedan igual.
    """
    texto = texto.strip()
    if m := _EZ_SERVICIO.match(texto):
        host, puerto, servicio = m.group(1), m.group(2) or "1521", m.group(3)
        datos = f"(SERVICE_NAME={servicio})"
    elif m := _EZ_SID.match(texto):
        host, puerto, servicio = m.groups()
        datos = f"(SID={servicio})"
    else:
        return texto
    return (
        f"(DESCRIPTION=(ADDRESS=(PROTOCOL=TCP)(HOST={host})(PORT={puerto}))(CONNECT_DATA={datos}))"
    )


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
                dsn=armar_dsn(s.oracle_dsn),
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
