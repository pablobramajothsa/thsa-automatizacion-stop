from datetime import UTC, datetime
from decimal import Decimal

from stop_sync.afip.cpe import parametros_cpe


def respuesta_automotor():
    return {
        "cabecera": {
            "tipoCartaPorte": 74,
            "sucursal": 1,
            "nroOrden": 123,
            "nroCTG": 10100000001,
            "fechaEmision": datetime(2026, 11, 28, 13, 0, tzinfo=UTC),
            "estado": "CN",
            "fechaInicioEstado": None,
            "fechaVencimiento": datetime(2026, 12, 1, 3, 0, tzinfo=UTC),
            "observaciones": None,
        },
        "origen": {"cuit": 30000000007, "codProvincia": 12, "codLocalidad": 5, "planta": 9},
        "correspondeRetiroProductor": True,
        "retiroProductor": {"cuitRemitenteComercialProductor": 20000000001},
        "intervinientes": {"cuitCorredorVentaPrimaria": 30000000008},
        "datosCarga": {"codGrano": 23, "cosecha": 2526, "pesoBruto": 45000, "pesoTara": 15000},
        "destino": {"cuit": 30000000009, "planta": 20574},
        "destinatario": {"cuit": 30000000010},
        "transporte": {
            "cuitTransportista": 30000000011,
            "dominio": ["AA123BB", "AC456DD"],
            "fechaHoraPartida": datetime(2026, 11, 28, 15, 0, tzinfo=UTC),
            "kmRecorrer": 320,
            "codigoTurno": "PS1",
            "cuitChofer": 20000000002,
            "tarifaReferencia": Decimal("1234.50"),
            "tarifa": None,
            "mercaderiaFumigada": False,
        },
    }


def test_automotor():
    p = parametros_cpe(respuesta_automotor())
    assert p["ctg"] == 10100000001
    assert p["estado"] == "CN"
    # 13:00 UTC = 10:00 hora argentina, sin zona
    assert p["fechaEmision"] == datetime(2026, 11, 28, 10, 0)
    assert p["fechaInicioEstado"] is None
    assert p["observaciones"] == ""
    assert p["cuitRemitenteComercialProductor"] == 20000000001
    assert p["cuitCorredorVentaPrimaria"] == 30000000008
    assert p["cuitMercadoATermino"] == 0
    assert p["dominio1"] == "AA123BB"
    assert p["dominio2"] == "AC456DD"
    assert p["tarifaReferencia"] == 1234.5
    assert p["tarifa"] == 0.0
    assert p["destinatarioCuit"] == 30000000010
    assert p["esSolicitanteCampo"] is False
    assert p["nroVagon"] == 0


def test_ferroviaria():
    r = respuesta_automotor()
    r["cabecera"]["tipoCartaPorte"] = 75
    r["transporte"] = {
        "cuitTransportista": 30000000011,
        "cuitTransportistaTramo2": 30000000012,
        "nroVagon": 555,
        "nroPrecinto": ["P1", "P2"],
        "nroOperativo": 77,
        "ramal": {"codigo": "12", "descripcion": "Ramal X"},
        "fechaHoraPartidaTren": datetime(2026, 11, 28, 18, 0, tzinfo=UTC),
        "kmRecorrer": 400,
    }
    p = parametros_cpe(r)
    assert p["cuitTransportista2"] == 30000000012
    assert p["nroPrecinto"] == "P1,P2"
    assert p["codigoRamal"] == 12
    assert p["descripcionRamal"] == "Ramal X"
    assert p["fechaHoraPartida"] == datetime(2026, 11, 28, 15, 0)
    assert p["dominio1"] == ""
    assert p["cuitChofer"] == 0


def test_ramal_no_numerico_queda_vacio():
    r = respuesta_automotor()
    r["cabecera"]["tipoCartaPorte"] = 75
    r["transporte"] = {"ramal": {"codigo": "A1", "descripcion": "Otro"}}
    p = parametros_cpe(r)
    assert p["codigoRamal"] == 0
    assert p["descripcionRamal"] == ""


def test_respuesta_casi_vacia_no_falla():
    p = parametros_cpe({"cabecera": {"nroCTG": 1}})
    assert p["ctg"] == 1
    assert p["origenCuit"] == 0
    assert p["dominio1"] == ""
