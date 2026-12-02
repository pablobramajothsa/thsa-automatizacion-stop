"""Conversión de la respuesta de WSCPE (consultarCPEAutomotor / consultarCPEFerroviaria) a
los parámetros de ``InsertCPE.sql`` (tabla ``logistica.cpe``).

Se mantienen las columnas del sistema anterior. Diferencias con la versión actual del WSDL:

* ``esSolicitanteCampo`` ya no existe en la respuesta de AFIP: se guarda ``False``.
* En ferroviaria, ``nroPrecinto`` ahora es una lista: se guardan separados por coma.
* ``fechaHoraPartidaTren`` / ``cuitTransportistaTramo2`` (ferroviaria) se guardan en las
  columnas ``fechaHoraPartida`` / ``cuitTransportista2``.
"""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from stop_sync.valores import ARGENTINA, a_entero

TIPO_CPE_FERROVIARIA = 75


def _sub(d: Mapping[str, Any] | None, clave: str) -> Mapping[str, Any]:
    valor = (d or {}).get(clave)
    return valor if isinstance(valor, Mapping) else {}


def _n(d: Mapping[str, Any], clave: str) -> int:
    return a_entero(d.get(clave))


def _t(d: Mapping[str, Any], clave: str) -> str:
    valor = d.get(clave)
    return "" if valor is None else str(valor)


def _f(d: Mapping[str, Any], clave: str) -> datetime | None:
    valor = d.get(clave)
    if not isinstance(valor, datetime):
        return None
    # zeep devuelve fechas con zona horaria; la base guarda hora argentina sin zona.
    if valor.tzinfo is not None:
        valor = valor.astimezone(ARGENTINA).replace(tzinfo=None)
    return valor


def _b(d: Mapping[str, Any], clave: str) -> bool:
    return bool(d.get(clave))


def _dec(d: Mapping[str, Any], clave: str) -> float:
    valor = d.get(clave)
    return float(valor) if valor is not None else 0.0


def parametros_cpe(respuesta: Mapping[str, Any]) -> dict[str, Any]:
    """Parámetros para InsertCPE.sql a partir de la respuesta (ya convertida a dict)."""
    cab = _sub(respuesta, "cabecera")
    origen = _sub(respuesta, "origen")
    inter = _sub(respuesta, "intervinientes")
    carga = _sub(respuesta, "datosCarga")
    destino = _sub(respuesta, "destino")
    transporte = _sub(respuesta, "transporte")
    tipo = _n(cab, "tipoCartaPorte")

    p: dict[str, Any] = {
        # Cabecera
        "ctg": _n(cab, "nroCTG"),
        "tipoCartaPorte": tipo,
        "sucursal": _n(cab, "sucursal"),
        "nroOrden": _n(cab, "nroOrden"),
        "fechaEmision": _f(cab, "fechaEmision"),
        "estado": _t(cab, "estado"),
        "fechaInicioEstado": _f(cab, "fechaInicioEstado"),
        "fechaVencimiento": _f(cab, "fechaVencimiento"),
        "observaciones": _t(cab, "observaciones"),
        # Origen
        "origenCuit": _n(origen, "cuit"),
        "origenCodProvincia": _n(origen, "codProvincia"),
        "origenCodLocalidad": _n(origen, "codLocalidad"),
        "origenDomicilio": _t(origen, "domicilio"),
        "origenPlanta": _n(origen, "planta"),
        # Varios
        "correspondeRetiroProductor": _b(respuesta, "correspondeRetiroProductor"),
        "esSolicitanteCampo": False,
        "cuitRemitenteComercialProductor": _n(
            _sub(respuesta, "retiroProductor"), "cuitRemitenteComercialProductor"
        ),
        # Intervinientes
        "cuitRemitenteComercialVentaPrimaria": _n(inter, "cuitRemitenteComercialVentaPrimaria"),
        "cuitRemitenteComercialVentaSecundaria": _n(inter, "cuitRemitenteComercialVentaSecundaria"),
        "cuitRemitenteComercialVentaSecundaria2": _n(
            inter, "cuitRemitenteComercialVentaSecundaria2"
        ),
        "cuitMercadoATermino": _n(inter, "cuitMercadoATermino"),
        "cuitCorredorVentaPrimaria": _n(inter, "cuitCorredorVentaPrimaria"),
        "cuitCorredorVentaSecundaria": _n(inter, "cuitCorredorVentaSecundaria"),
        "cuitRepresentanteEntregador": _n(inter, "cuitRepresentanteEntregador"),
        "cuitRepresentanteRecibidor": _n(inter, "cuitRepresentanteRecibidor"),
        # Datos de carga
        "codGrano": _n(carga, "codGrano"),
        "cosecha": _n(carga, "cosecha"),
        "pesoBruto": _n(carga, "pesoBruto"),
        "pesoTara": _n(carga, "pesoTara"),
        "pesoBrutoDescarga": _n(carga, "pesoBrutoDescarga"),
        "pesoTaraDescarga": _n(carga, "pesoTaraDescarga"),
        # Destino y destinatario
        "destinoCuit": _n(destino, "cuit"),
        "destinoCodProvincia": _n(destino, "codProvincia"),
        "destinoCodLocalidad": _n(destino, "codLocalidad"),
        "destinoPlanta": _n(destino, "planta"),
        "destinatarioCuit": _n(_sub(respuesta, "destinatario"), "cuit"),
        # Transporte común
        "cuitTransportista": _n(transporte, "cuitTransportista"),
        "kmRecorrer": _n(transporte, "kmRecorrer"),
        "cuitPagadorFlete": _n(transporte, "cuitPagadorFlete"),
        "mercaderiaFumigada": _b(transporte, "mercaderiaFumigada"),
    }

    if tipo == TIPO_CPE_FERROVIARIA:
        ramal = _sub(transporte, "ramal")
        codigo_ramal = a_entero(ramal.get("codigo"))
        precintos = transporte.get("nroPrecinto") or []
        if isinstance(precintos, str):
            precintos = [precintos]
        p.update(
            {
                "cuitTransportista2": _n(transporte, "cuitTransportistaTramo2"),
                "nroVagon": _n(transporte, "nroVagon"),
                "nroPrecinto": ",".join(str(x) for x in precintos),
                "nroOperativo": _n(transporte, "nroOperativo"),
                "codigoRamal": codigo_ramal,
                "descripcionRamal": _t(ramal, "descripcion") if codigo_ramal else "",
                "fechaHoraPartida": _f(transporte, "fechaHoraPartidaTren"),
                # Campos de automotor, vacíos
                "dominio1": "",
                "dominio2": "",
                "codigoTurno": "",
                "cuitChofer": 0,
                "tarifaReferencia": 0.0,
                "tarifa": 0.0,
                "cuitIntermediarioFlete": 0,
            }
        )
    else:
        dominios = transporte.get("dominio") or []
        if isinstance(dominios, str):
            dominios = [dominios]
        p.update(
            {
                "dominio1": str(dominios[0]) if len(dominios) >= 1 else "",
                "dominio2": str(dominios[1]) if len(dominios) >= 2 else "",
                "fechaHoraPartida": _f(transporte, "fechaHoraPartida"),
                "codigoTurno": _t(transporte, "codigoTurno"),
                "cuitChofer": _n(transporte, "cuitChofer"),
                "tarifaReferencia": _dec(transporte, "tarifaReferencia"),
                "tarifa": _dec(transporte, "tarifa"),
                "cuitIntermediarioFlete": _n(transporte, "cuitIntermediarioFlete"),
                # Campos de ferroviaria, vacíos
                "cuitTransportista2": 0,
                "nroVagon": 0,
                "nroPrecinto": "",
                "nroOperativo": 0,
                "codigoRamal": 0,
                "descripcionRamal": "",
            }
        )
    return p
