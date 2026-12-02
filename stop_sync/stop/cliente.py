"""Cliente REST del sistema STOP (Sistema de Turnos de la SSTA).

Protocolo (el mismo que usaba el StopServer):

* ``GET {base}/auths/{api_key}`` -> ``{"data": "<token>"}``. El token se renueva cada 2 minutos
  y también después de cualquier error.
* ``GET {base}/{recurso}/{token}[/{desde}/{hasta}]`` -> ``{"isError": bool, "count": n,
  "data": [...]}``. Si ``isError`` es verdadero, ``data`` trae ``status``,
  ``developerMessage``, ``userMessage`` y ``errorCode``.

Cada pedido y su respuesta se pueden guardar en ``logistica.stopRequest`` /
``stopResponse`` (ver :class:`RegistroStop`). El token y la API key se guardan enmascarados.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Protocol

import requests

from stop_sync.config import Settings
from stop_sync.stop.modelos import Especie, Localidad, Provincia, Terminal, Turno, TurnoSimple

logger = logging.getLogger("stop_sync.stop")

VIGENCIA_TOKEN = timedelta(minutes=2)

MENSAJES_HTTP = {
    400: "El formato de la solicitud es inválido.",
    401: "La solicitud requiere autorización o las credenciales son inválidas.",
    403: "Las credenciales no autorizan a acceder al recurso solicitado.",
    404: "No se encontró el recurso solicitado.",
    410: "El recurso solicitado ya no se encuentra disponible.",
    422: "La solicitud no cumple alguna de las validaciones de datos.",
    500: "Error interno del servidor de STOP.",
}


class StopError(Exception):
    """Error al hablar con STOP. El mensaje no incluye el token ni la API key."""


class RegistroStop(Protocol):
    """Dónde se guardan los pedidos y respuestas (la base o nada)."""

    def guardar_pedido(
        self, metodo: str, recurso: str, clave: str, token: str, desde: datetime, hasta: datetime
    ) -> int | None: ...

    def guardar_respuesta(
        self, pedido: int | None, codigo: int, datos: str, es_error: bool
    ) -> None: ...


def enmascarar(secreto: str) -> str:
    """Deja ver solo los últimos 4 caracteres."""
    if not secreto:
        return ""
    return "****" + secreto[-4:]


@dataclass
class _Token:
    valor: str = ""
    generado: datetime = datetime.min

    def vigente(self, ahora: datetime) -> bool:
        return bool(self.valor) and ahora - self.generado < VIGENCIA_TOKEN


class ClienteStop:
    def __init__(
        self,
        settings: Settings,
        registro: RegistroStop | None = None,
        session: requests.Session | None = None,
        reloj: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._base = settings.stop_base_url.rstrip("/")
        self._api_key = settings.stop_api_key.get_secret_value()
        self._timeout = settings.stop_timeout_segundos
        self._registro = registro
        self._session = session or requests.Session()
        self._reloj = reloj
        self._token = _Token()
        self.ultimo_pedido: datetime | None = None

    # ------------------------------------------------------------------ recursos
    def especies(self) -> list[Especie]:
        return [Especie.desde_json(d) for d in self._lista("especies")]

    def terminales(self) -> list[Terminal]:
        return [Terminal.desde_json(d) for d in self._lista("terminales")]

    def provincias(self) -> list[Provincia]:
        return [Provincia.desde_json(d) for d in self._lista("provincias")]

    def localidades(self) -> list[Localidad]:
        return [Localidad.desde_json(d) for d in self._lista("localidades")]

    def turnos(self, desde: date, hasta: date) -> list[Turno]:
        return [Turno.desde_json(d) for d in self._lista("misturnosactivos", desde, hasta)]

    def turnos_simples(self, desde: date, hasta: date) -> list[TurnoSimple]:
        datos = self._lista("misturnosactivossimple", desde, hasta)
        return [TurnoSimple.desde_json(d) for d in datos]

    # ------------------------------------------------------------------ protocolo
    def token(self) -> str:
        if not self._token.vigente(self._reloj()):
            if not self._api_key:
                raise StopError("Falta configurar STOP_API_KEY.")
            respuesta = self._get(f"auths/{self._api_key}")
            valor = respuesta.get("data")
            if not isinstance(valor, str) or not valor:
                raise StopError("STOP no devolvió un token.")
            self._token = _Token(valor, self._reloj())
        return self._token.valor

    def _lista(
        self, recurso: str, desde: date | None = None, hasta: date | None = None
    ) -> list[dict[str, Any]]:
        partes = [recurso, self.token()]
        if desde is not None and hasta is not None:
            partes += [desde.isoformat(), hasta.isoformat()]
        self.ultimo_pedido = self._reloj()
        respuesta = self._get("/".join(partes), desde, hasta)
        if not respuesta.get("count"):
            return []
        datos = respuesta.get("data")
        if not isinstance(datos, list):
            raise StopError(f"Respuesta inesperada de STOP en '{recurso}'.")
        return datos

    def _get(
        self, ruta: str, desde: date | None = None, hasta: date | None = None
    ) -> dict[str, Any]:
        url = f"{self._base}/{ruta}"
        url_segura = self._sin_secretos(url)
        ahora = self._reloj()
        id_pedido = None
        if self._registro is not None:
            id_pedido = self._registro.guardar_pedido(
                "GET",
                url_segura,
                enmascarar(self._api_key),
                enmascarar(self._token.valor),
                _a_datetime(desde) or ahora,
                _a_datetime(hasta) or ahora,
            )
        try:
            r = self._session.get(url, timeout=self._timeout)
        except requests.RequestException as e:
            self._token = _Token()
            raise StopError(f"No se pudo conectar con STOP ({type(e).__name__}).") from None

        try:
            cuerpo = r.json()
        except ValueError:
            cuerpo = None

        es_error = (
            r.status_code != 200
            or not isinstance(cuerpo, dict)
            or bool(cuerpo.get("isError", False))
        )
        if self._registro is not None:
            self._registro.guardar_respuesta(id_pedido, r.status_code, r.text, es_error)

        if r.status_code != 200:
            self._token = _Token()
            mensaje = MENSAJES_HTTP.get(r.status_code, "Error inesperado.")
            raise StopError(f"({r.status_code}) Error en la petición a STOP: {mensaje}")
        if not isinstance(cuerpo, dict):
            self._token = _Token()
            raise StopError("STOP devolvió una respuesta que no es JSON.")
        if cuerpo.get("isError"):
            self._token = _Token()
            raise StopError(_mensaje_error(cuerpo.get("data")))
        return cuerpo

    def _sin_secretos(self, url: str) -> str:
        if self._api_key:
            url = url.replace(self._api_key, "<api_key>")
        if self._token.valor:
            url = url.replace(self._token.valor, "<token>")
        return url


def _a_datetime(d: date | None) -> datetime | None:
    return datetime(d.year, d.month, d.day) if d is not None else None


def _mensaje_error(datos: Any) -> str:
    if not isinstance(datos, dict):
        return "(200) STOP informó un error sin detalle."
    return (
        "(200) Error en la petición REST al sistema STOP: "
        f"status={datos.get('status')} errorCode={datos.get('errorCode')} "
        f"developerMessage={datos.get('developerMessage')!r} "
        f"userMessage={datos.get('userMessage')!r}"
    )
