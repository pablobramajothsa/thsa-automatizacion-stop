"""Autenticación con el WSAA de AFIP (LoginCms).

Reemplaza a ``ClienteLoginCms_CS.exe`` + ``Conseguir.bat`` del sistema anterior:

1. Arma el TRA (ticket de requerimiento de acceso) para el servicio pedido.
2. Lo firma en CMS (PKCS#7) con el certificado y la clave privada del ``.pfx``.
3. Lo envía a ``LoginCms`` y obtiene el TA (token + sign, válido ~12 h).

El TA se guarda en ``data/`` y se reutiliza mientras esté vigente: AFIP rechaza pedir un TA
nuevo si todavía hay uno válido para el mismo certificado ("coe.alreadyAuthenticated").
"""

import base64
import json
import logging
import os
import random
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta
from xml.etree import ElementTree as ET

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.serialization import pkcs7, pkcs12

from stop_sync.config import Settings
from stop_sync.valores import ARGENTINA

logger = logging.getLogger("stop_sync.afip.wsaa")

MARGEN_RENOVACION = timedelta(minutes=10)


class WsaaError(Exception):
    """Error al obtener el ticket de acceso. No incluye token, sign ni contraseñas."""


@dataclass(frozen=True)
class TicketAcceso:
    token: str
    sign: str
    expiracion: datetime

    def vigente(self, ahora: datetime) -> bool:
        return ahora + MARGEN_RENOVACION < self.expiracion


def crear_tra(servicio: str, ahora: datetime) -> bytes:
    """Ticket de requerimiento de acceso, válido de 10 minutos antes a 10 minutos después."""
    desde = (ahora - timedelta(minutes=10)).isoformat(timespec="seconds")
    hasta = (ahora + timedelta(minutes=10)).isoformat(timespec="seconds")
    unico = random.randint(1, 2**31 - 1)  # noqa: S311 - identificador, no criptográfico
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<loginTicketRequest version="1.0"><header>'
        f"<uniqueId>{unico}</uniqueId>"
        f"<generationTime>{desde}</generationTime>"
        f"<expirationTime>{hasta}</expirationTime>"
        f"</header><service>{servicio}</service></loginTicketRequest>"
    ).encode()


def firmar_cms(tra: bytes, pfx: bytes, password: str) -> str:
    """Firma el TRA en CMS (DER) y lo devuelve en base64."""
    try:
        clave, certificado, _ = pkcs12.load_key_and_certificates(pfx, password.encode() or None)
    except ValueError:
        raise WsaaError("No se pudo abrir el certificado .pfx (¿contraseña incorrecta?).") from None
    if clave is None or certificado is None:
        raise WsaaError("El .pfx no contiene el certificado y la clave privada.")
    firmado = (
        pkcs7.PKCS7SignatureBuilder()
        .set_data(tra)
        .add_signer(certificado, clave, hashes.SHA256())  # type: ignore[arg-type]
        .sign(serialization.Encoding.DER, [])
    )
    return base64.b64encode(firmado).decode()


def sobre_login_cms(cms: str) -> str:
    return (
        '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
        'xmlns:wsaa="http://wsaa.view.sua.dvadac.desein.afip.gov">'
        "<soapenv:Header/><soapenv:Body><wsaa:loginCms>"
        f"<wsaa:in0>{cms}</wsaa:in0>"
        "</wsaa:loginCms></soapenv:Body></soapenv:Envelope>"
    )


def leer_respuesta_login(xml_soap: str) -> TicketAcceso:
    """Extrae token, sign y expiración de la respuesta SOAP de loginCms (o su fault)."""
    try:
        raiz = ET.fromstring(xml_soap)  # noqa: S314 - respuesta del WSAA por HTTPS
    except ET.ParseError:
        raise WsaaError("El WSAA devolvió una respuesta que no es XML.") from None

    falla = raiz.find(".//{*}Fault")
    if falla is not None:
        codigo = (falla.findtext("faultcode") or "").strip()
        texto = (falla.findtext("faultstring") or "").strip()
        if "alreadyAuthenticated" in codigo:
            texto += (
                " (AFIP ya entregó un ticket vigente para este certificado; si lo está usando"
                " el sistema anterior, esperar a que venza)"
            )
        raise WsaaError(f"WSAA rechazó el pedido: {codigo} {texto}".strip())

    retorno = raiz.findtext(".//{*}loginCmsReturn")
    if not retorno:
        raise WsaaError("La respuesta del WSAA no trae loginCmsReturn.")
    ta = ET.fromstring(retorno)  # noqa: S314
    token = ta.findtext(".//token")
    sign = ta.findtext(".//sign")
    expiracion = ta.findtext(".//expirationTime")
    if not (token and sign and expiracion):
        raise WsaaError("El ticket de acceso del WSAA está incompleto.")
    return TicketAcceso(token, sign, datetime.fromisoformat(expiracion))


class Wsaa:
    def __init__(
        self, settings: Settings, servicio: str, session: requests.Session | None = None
    ) -> None:
        self._settings = settings
        self._servicio = servicio
        self._session = session or requests.Session()
        self._lock = threading.Lock()
        self._ticket: TicketAcceso | None = None
        self._cache = settings.data_path / f"ta_{servicio}_{settings.afip_entorno}.json"

    def ticket(self) -> TicketAcceso:
        with self._lock:
            ahora = datetime.now(ARGENTINA)
            if self._ticket is None:
                self._ticket = self._leer_cache()
            if self._ticket is None or not self._ticket.vigente(ahora):
                logger.info("pidiendo ticket de acceso al WSAA (%s)", self._servicio)
                self._ticket = self._login(ahora)
                self._guardar_cache(self._ticket)
            return self._ticket

    def _login(self, ahora: datetime) -> TicketAcceso:
        s = self._settings
        if s.afip_certificado_pfx is None:
            raise WsaaError("Falta configurar AFIP_CERTIFICADO_PFX.")
        ruta = s.ruta(s.afip_certificado_pfx)
        try:
            pfx = ruta.read_bytes()
        except OSError:
            raise WsaaError(f"No se puede leer el certificado {ruta}.") from None
        cms = firmar_cms(
            crear_tra(self._servicio, ahora), pfx, s.afip_certificado_password.get_secret_value()
        )
        try:
            r = self._session.post(
                s.wsaa_url,
                data=sobre_login_cms(cms).encode(),
                headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": '""'},
                timeout=s.afip_timeout_segundos,
            )
        except requests.RequestException as e:
            raise WsaaError(f"No se pudo conectar con el WSAA ({type(e).__name__}).") from None
        return leer_respuesta_login(r.text)

    def _leer_cache(self) -> TicketAcceso | None:
        try:
            d = json.loads(self._cache.read_text(encoding="utf-8"))
            return TicketAcceso(d["token"], d["sign"], datetime.fromisoformat(d["expiracion"]))
        except (OSError, ValueError, KeyError):
            return None

    def _guardar_cache(self, ticket: TicketAcceso) -> None:
        self._cache.parent.mkdir(parents=True, exist_ok=True)
        temporal = self._cache.with_suffix(".tmp")
        temporal.write_text(
            json.dumps(
                {
                    "token": ticket.token,
                    "sign": ticket.sign,
                    "expiracion": ticket.expiracion.isoformat(),
                }
            ),
            encoding="utf-8",
        )
        os.replace(temporal, self._cache)
