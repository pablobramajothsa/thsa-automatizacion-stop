import base64
from datetime import datetime, timedelta
from xml.sax.saxutils import escape

import pytest
import responses
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs7, pkcs12
from cryptography.x509.oid import NameOID
from pydantic import SecretStr

from stop_sync.afip.wsaa import (
    TicketAcceso,
    Wsaa,
    WsaaError,
    crear_tra,
    firmar_cms,
    leer_respuesta_login,
)
from stop_sync.valores import ARGENTINA

PASSWORD = "clave-pfx"


@pytest.fixture(scope="module")
def pfx() -> bytes:
    clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nombre = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "prueba")])
    ahora = datetime.now()
    cert = (
        x509.CertificateBuilder()
        .subject_name(nombre)
        .issuer_name(nombre)
        .public_key(clave.public_key())
        .serial_number(1)
        .not_valid_before(ahora - timedelta(days=1))
        .not_valid_after(ahora + timedelta(days=1))
        .sign(clave, hashes.SHA256())
    )
    return pkcs12.serialize_key_and_certificates(
        b"prueba",
        clave,
        cert,
        None,
        serialization.BestAvailableEncryption(PASSWORD.encode()),
    )


def respuesta_login(token="TOKEN", sign="SIGN", vence="2026-12-02T22:00:00.000-03:00") -> str:
    ta = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><loginTicketResponse version="1.0">'
        f"<header><expirationTime>{vence}</expirationTime></header>"
        f"<credentials><token>{token}</token><sign>{sign}</sign></credentials>"
        "</loginTicketResponse>"
    )
    return (
        '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/"><soapenv:Body>'
        '<loginCmsResponse xmlns="http://wsaa.view.sua.dvadac.desein.afip.gov">'
        f"<loginCmsReturn>{escape(ta)}</loginCmsReturn></loginCmsResponse>"
        "</soapenv:Body></soapenv:Envelope>"
    )


def test_tra():
    tra = crear_tra("wscpe", datetime(2026, 12, 2, 10, 0, tzinfo=ARGENTINA)).decode()
    assert "<service>wscpe</service>" in tra
    assert "<generationTime>2026-12-02T09:50:00-03:00</generationTime>" in tra
    assert "<expirationTime>2026-12-02T10:10:00-03:00</expirationTime>" in tra


def test_firma_cms_incluye_el_certificado(pfx):
    cms = base64.b64decode(firmar_cms(b"<tra/>", pfx, PASSWORD))
    certificados = pkcs7.load_der_pkcs7_certificates(cms)
    assert certificados[0].subject.rfc4514_string() == "CN=prueba"


def test_password_incorrecta(pfx):
    with pytest.raises(WsaaError, match="contraseña"):
        firmar_cms(b"<tra/>", pfx, "otra")


def test_leer_respuesta():
    ticket = leer_respuesta_login(respuesta_login())
    assert ticket.token == "TOKEN"
    assert ticket.sign == "SIGN"
    assert ticket.expiracion == datetime(2026, 12, 2, 22, 0, tzinfo=ARGENTINA)


def test_ya_autenticado_explica_la_causa():
    falla = (
        '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">'
        "<soapenv:Body><soapenv:Fault><faultcode>ns1:coe.alreadyAuthenticated</faultcode>"
        "<faultstring>El CEE ya posee un TA valido</faultstring></soapenv:Fault>"
        "</soapenv:Body></soapenv:Envelope>"
    )
    with pytest.raises(WsaaError, match="esperar a que venza"):
        leer_respuesta_login(falla)


def test_vigencia():
    ahora = datetime(2026, 12, 2, 10, 0, tzinfo=ARGENTINA)
    assert TicketAcceso("t", "s", ahora + timedelta(hours=1)).vigente(ahora)
    assert not TicketAcceso("t", "s", ahora + timedelta(minutes=5)).vigente(ahora)


@responses.activate
def test_ticket_se_guarda_y_se_reutiliza(settings, pfx, tmp_path):
    ruta = tmp_path / "cert.pfx"
    ruta.write_bytes(pfx)
    settings.afip_certificado_pfx = ruta
    settings.afip_certificado_password = SecretStr(PASSWORD)
    vence = (datetime.now(ARGENTINA) + timedelta(hours=12)).isoformat()
    responses.post(settings.wsaa_url, body=respuesta_login(vence=vence))

    primero = Wsaa(settings, "wscpe").ticket()
    assert primero.token == "TOKEN"
    assert "<wsaa:in0>" in responses.calls[0].request.body.decode()

    # Otra instancia (p. ej. el ciclo siguiente) usa el ticket guardado en data/.
    segundo = Wsaa(settings, "wscpe").ticket()
    assert segundo == primero
    assert len(responses.calls) == 1


def test_sin_certificado(settings):
    with pytest.raises(WsaaError, match="AFIP_CERTIFICADO_PFX"):
        Wsaa(settings, "wscpe").ticket()
