"""Planificador del servicio: replica el timer del StopServer.

* Dentro del horario (HORA_INICIO a HORA_FIN) corre un ciclo cada INTERVALO_MINUTOS,
  contados desde el comienzo del ciclo anterior.
* Fuera del horario espera hasta la próxima HORA_INICIO.
* La hora del último ciclo se guarda en ``data/estado.json`` (antes: [Live] LastUpdate del
  .ini), así un reinicio no adelanta ni atrasa el próximo ciclo.
"""

import json
import logging
import os
import threading
from collections.abc import Callable
from datetime import datetime, time, timedelta
from pathlib import Path

logger = logging.getLogger("stop_sync.planificador")


def proxima_ejecucion(
    ahora: datetime, ultima: datetime | None, inicio: time, fin: time, intervalo: timedelta
) -> datetime:
    if inicio <= ahora.time() <= fin:
        return (ultima or datetime.min) + intervalo
    if inicio > ahora.time():
        return datetime.combine(ahora.date(), inicio)
    return datetime.combine(ahora.date() + timedelta(days=1), inicio)


class Estado:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def ultima(self) -> datetime | None:
        try:
            datos = json.loads(self._ruta.read_text(encoding="utf-8"))
            return datetime.fromisoformat(datos["ultima_actualizacion"])
        except (OSError, ValueError, KeyError):
            return None

    def guardar(self, cuando: datetime) -> None:
        self._ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = self._ruta.with_suffix(".tmp")
        temporal.write_text(
            json.dumps({"ultima_actualizacion": cuando.isoformat(timespec="seconds")}),
            encoding="utf-8",
        )
        os.replace(temporal, self._ruta)


class Planificador:
    def __init__(
        self,
        ciclo: Callable[[], object],
        estado: Estado,
        inicio: time,
        fin: time,
        intervalo_minutos: int,
        reloj: Callable[[], datetime] = datetime.now,
        antes_de_cada_vuelta: Callable[[], None] | None = None,
    ) -> None:
        self._ciclo = ciclo
        self._estado = estado
        self._reloj = reloj
        self._antes = antes_de_cada_vuelta
        self.activo = True
        self.configurar(inicio, fin, intervalo_minutos)
        self.detener = threading.Event()

    def configurar(
        self, inicio: time, fin: time, intervalo_minutos: int, activo: bool = True
    ) -> None:
        """Cambia horario, intervalo y si corre (desde Parámetros, sin reiniciar)."""
        self._inicio = inicio
        self._fin = fin
        self._intervalo = timedelta(minutes=intervalo_minutos)
        if activo != self.activo:
            logger.info("actualización automática %s", "activada" if activo else "en pausa")
        self.activo = activo

    def proxima(self) -> datetime:
        return proxima_ejecucion(
            self._reloj(), self._estado.ultima(), self._inicio, self._fin, self._intervalo
        )

    def paso(self) -> bool:
        """Corre un ciclo si corresponde. Devuelve True si corrió."""
        if not self.activo or self._reloj() < self.proxima():
            return False
        comienzo = self._reloj()
        # Como el anterior: la marca se toma al empezar, así un ciclo que falla no se
        # reintenta enseguida sino al cumplirse el intervalo.
        self._estado.guardar(comienzo)
        logger.info("comienza el ciclo de actualización")
        try:
            resultado = self._ciclo()
            logger.info("ciclo terminado en %s: %s", self._reloj() - comienzo, resultado)
        except Exception:
            logger.exception("el ciclo terminó con error")
        return True

    def correr(self) -> None:
        logger.info(
            "servicio iniciado: %s a %s cada %s; próximo ciclo %s",
            self._inicio,
            self._fin,
            self._intervalo,
            self.proxima().isoformat(sep=" ", timespec="seconds"),
        )
        while not self.detener.is_set():
            if self._antes is not None:
                try:
                    self._antes()
                except Exception:
                    logger.exception("no se pudo releer la configuración")
            if not self.paso():
                espera = (self.proxima() - self._reloj()).total_seconds()
                self.detener.wait(timeout=max(1.0, min(espera, 30.0)))
        logger.info("servicio detenido")
