"""Consulta de Cartas de Porte Electrónicas en el WSCPE de AFIP.

Por cada CTG se consulta primero como automotor y, si AFIP no la encuentra, como
ferroviaria. La respuesta se convierte con :func:`stop_sync.afip.cpe.parametros_cpe`.
"""

import logging
from collections.abc import Mapping
from typing import Any, Protocol

from stop_sync.afip.cpe import parametros_cpe
from stop_sync.afip.wsaa import Wsaa
from stop_sync.config import Settings

logger = logging.getLogger("stop_sync.afip.wscpe")

SERVICIO = "wscpe"


class WscpeError(Exception):
    """AFIP no devolvió la CPE (con los errores que informó)."""


class ConsultorCpe(Protocol):
    def consultar(self, ctg: int) -> dict[str, Any]:
        """Parámetros de InsertCPE.sql para el CTG, o WscpeError."""
        ...


def _errores(respuesta: Mapping[str, Any]) -> list[str]:
    errores = (respuesta.get("errores") or {}).get("error") or []
    return [f"{e.get('codigo')}: {e.get('descripcion')}" for e in errores if e]


class Wscpe:
    def __init__(self, settings: Settings, wsaa: Wsaa | None = None) -> None:
        self._settings = settings
        self.wsaa = wsaa or Wsaa(settings, SERVICIO)
        self._cliente: Any = None

    def _servicio(self) -> Any:
        if self._cliente is None:
            from zeep import Client
            from zeep import Settings as ZeepSettings
            from zeep.cache import SqliteCache
            from zeep.transports import Transport

            s = self._settings
            s.data_path.mkdir(parents=True, exist_ok=True)
            transporte = Transport(
                timeout=s.afip_timeout_segundos,
                operation_timeout=s.afip_timeout_segundos,
                cache=SqliteCache(path=str(s.data_path / "zeep_cache.db"), timeout=7 * 86400),
            )
            self._cliente = Client(
                s.wscpe_wsdl_url,
                transport=transporte,
                settings=ZeepSettings(strict=False, xml_huge_tree=True),
            )
        return self._cliente.service

    def _auth(self) -> dict[str, Any]:
        ticket = self.wsaa.ticket()
        return {
            "token": ticket.token,
            "sign": ticket.sign,
            "cuitRepresentada": self._settings.afip_cuit_representada,
        }

    def dummy(self) -> dict[str, Any]:
        from zeep.helpers import serialize_object

        return serialize_object(self._servicio().dummy(), dict)

    def consultar(self, ctg: int) -> dict[str, Any]:
        from zeep.helpers import serialize_object

        servicio = self._servicio()
        auth = self._auth()
        errores: list[str] = []
        for operacion in ("consultarCPEAutomotor", "consultarCPEFerroviaria"):
            respuesta = getattr(servicio, operacion)(auth=auth, solicitud={"nroCTG": ctg})
            datos = serialize_object(respuesta, dict) or {}
            datos.pop("pdf", None)
            if datos.get("cabecera"):
                return parametros_cpe(datos)
            errores += _errores(datos)
        raise WscpeError(f"AFIP no devolvió la CPE del CTG {ctg}: {'; '.join(errores)}")
