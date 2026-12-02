"""Acceso a la base MySQL "logistica" con PyMySQL.

La conexión se abre en el primer uso y se reutiliza. Las escrituras se confirman con
:meth:`MySQL.commit` al terminar cada tarea (el sistema anterior hacía commit cada segundo).
"""

import contextlib
import logging
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

import pymysql
import pymysql.cursors

from stop_sync.config import Settings
from stop_sync.db import sql as sqlmod

logger = logging.getLogger("stop_sync.db.mysql")

Fila = dict[str, Any]


class MySQL:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._conexion: pymysql.connections.Connection | None = None

    def _conectar(self) -> pymysql.connections.Connection:
        if self._conexion is None:
            s = self._settings
            self._conexion = pymysql.connect(
                host=s.mysql_host,
                port=s.mysql_port,
                user=s.mysql_user,
                password=s.mysql_password.get_secret_value(),
                database=s.mysql_database,
                charset="utf8mb4",
                autocommit=False,
                connect_timeout=30,
                cursorclass=pymysql.cursors.DictCursor,
            )
        else:
            self._conexion.ping(reconnect=True)
        return self._conexion

    def _preparar(
        self, archivo: str, listas: Mapping[str, Sequence[Any]] | None
    ) -> tuple[list[str], dict[str, Any]]:
        texto, binds = sqlmod.expandir_listas(sqlmod.cargar("mysql", archivo), listas)
        return [sqlmod.a_pyformat(s) for s in sqlmod.sentencias(texto)], binds

    def ejecutar(
        self,
        archivo: str,
        binds: Mapping[str, Any] | None = None,
        listas: Mapping[str, Sequence[Any]] | None = None,
    ) -> int:
        """Ejecuta todas las sentencias del archivo. Devuelve el total de filas afectadas."""
        sentencias, extra = self._preparar(archivo, listas)
        parametros = {**(binds or {}), **extra}
        total = 0
        with self._conectar().cursor() as cursor:
            for sentencia in sentencias:
                total += cursor.execute(sentencia, parametros)
        return total

    def insertar(self, archivo: str, binds: Mapping[str, Any]) -> int:
        """Ejecuta un INSERT y devuelve el id autoincremental generado."""
        sentencias, _ = self._preparar(archivo, None)
        with self._conectar().cursor() as cursor:
            for sentencia in sentencias:
                cursor.execute(sentencia, dict(binds))
            return int(cursor.lastrowid)

    def consultar(
        self,
        archivo: str,
        binds: Mapping[str, Any] | None = None,
        listas: Mapping[str, Sequence[Any]] | None = None,
    ) -> list[Fila]:
        sentencias, extra = self._preparar(archivo, listas)
        with self._conectar().cursor() as cursor:
            cursor.execute(sentencias[-1], {**(binds or {}), **extra})
            return list(cursor.fetchall())

    def commit(self) -> None:
        if self._conexion is not None:
            self._conexion.commit()

    def rollback(self) -> None:
        if self._conexion is not None:
            try:
                self._conexion.rollback()
            except pymysql.MySQLError:
                logger.warning("no se pudo hacer rollback en MySQL", exc_info=True)

    def ping(self) -> str:
        with self._conectar().cursor() as cursor:
            cursor.execute("SELECT VERSION() AS v")
            fila = cursor.fetchone()
            return str(fila["v"]) if fila else ""

    def cerrar(self) -> None:
        if self._conexion is not None:
            with contextlib.suppress(pymysql.MySQLError):
                self._conexion.close()
            self._conexion = None


class RegistroStopMySQL:
    """Guarda pedidos y respuestas de STOP en stopRequest / stopResponse.

    Se confirma enseguida para que el registro quede aunque la tarea falle después.
    """

    def __init__(self, base: MySQL, pedidos: bool, respuestas: bool) -> None:
        self._base = base
        self._pedidos = pedidos
        self._respuestas = respuestas

    def guardar_pedido(
        self, metodo: str, recurso: str, clave: str, token: str, desde: datetime, hasta: datetime
    ) -> int | None:
        if not self._pedidos:
            return None
        try:
            id_ = self._base.insertar(
                "InsertRequest.sql",
                {
                    "method": metodo,
                    "resource": recurso,
                    "key": clave,
                    "token": token,
                    "fromDate": desde,
                    "toDate": hasta,
                },
            )
            self._base.commit()
            return id_
        except pymysql.MySQLError:
            logger.warning("no se pudo guardar el pedido a STOP", exc_info=True)
            return None

    def guardar_respuesta(
        self, pedido: int | None, codigo: int, datos: str, es_error: bool
    ) -> None:
        if not self._respuestas or pedido is None:
            return
        try:
            self._base.ejecutar(
                "InsertResponse.sql",
                {
                    "request": pedido,
                    "responseCode": codigo,
                    "data": datos,
                    "isError": es_error,
                    "ticks": "N/A",
                },
            )
            self._base.commit()
        except pymysql.MySQLError:
            logger.warning("no se pudo guardar la respuesta de STOP", exc_info=True)
