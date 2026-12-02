from datetime import date, datetime, timedelta

import pytest
import responses

from stop_sync.stop.cliente import ClienteStop, StopError, enmascarar

BASE = "https://stop.test/turnos/v1.1.0"
CLAVE = "CLAVE-DE-PRUEBA-1234"
TOKEN = "token.jwt.de.prueba"

TURNO = {
    "idCupoTerminal": "PS06656468",
    "esAnulado": "N",
    "esRechazado": "N",
    "idCupo": 9134135,
    "idCupoEstado": 3,
    "idTerminal": 17,
    "idCuitOrigen": 30000000007,
    "idCuitIntermediario": None,
    "cuitOrigenAfip": "S",
    "fecha": "2026-11-28T00:00:00",
    "ctg": "10100000001",
    "cartaPorte": "579842757",
    "pesoNetoEstimado": 31560.00,
    "kmRecorrer": 320.00,
    "cantHorasSalidaCamion": 36,
    "dominio": "AD049ZO",
    "desvio": "N",
    "fechaDescargado": "2026-11-28T19:47:16",
    "fechaRechazado": None,
}


class Reloj:
    def __init__(self) -> None:
        self.ahora = datetime(2026, 12, 2, 10, 0)

    def __call__(self) -> datetime:
        return self.ahora


class RegistroEnMemoria:
    def __init__(self) -> None:
        self.pedidos: list[tuple] = []
        self.respuestas: list[tuple] = []

    def guardar_pedido(self, metodo, recurso, clave, token, desde, hasta):
        self.pedidos.append((metodo, recurso, clave, token, desde, hasta))
        return len(self.pedidos)

    def guardar_respuesta(self, pedido, codigo, datos, es_error):
        self.respuestas.append((pedido, codigo, datos, es_error))


def agregar_token(rsps):
    rsps.get(f"{BASE}/auths/{CLAVE}", json={"isError": False, "data": TOKEN})


@responses.activate
def test_turnos_pide_token_y_convierte(settings):
    agregar_token(responses)
    responses.get(
        f"{BASE}/misturnosactivos/{TOKEN}/2026-11-30/2026-12-07",
        json={"isError": False, "count": 1, "data": [TURNO]},
    )
    cliente = ClienteStop(settings, reloj=Reloj())
    turnos = cliente.turnos(date(2026, 11, 30), date(2026, 12, 7))
    assert [t.id for t in turnos] == ["PS06656468"]
    p = turnos[0].parametros(datetime(2026, 12, 2))
    assert p["ctg"] == 10100000001
    assert p["cp"] == 579842757
    assert p["netWeight"] == 31560
    assert p["distance"] == 320
    assert p["originCuit"] == 30000000007
    assert p["intermediaryCuit"] == 0
    assert p["cancelled"] is False
    assert p["unloadedDate"] == datetime(2026, 11, 28, 19, 47, 16)
    assert p["rejectedDate"] is None


@responses.activate
def test_reusa_el_token_dos_minutos(settings):
    agregar_token(responses)
    responses.get(f"{BASE}/especies/{TOKEN}", json={"count": 1, "data": [{"codGrano": 23}]})
    reloj = Reloj()
    cliente = ClienteStop(settings, reloj=reloj)
    cliente.especies()
    reloj.ahora += timedelta(seconds=90)
    cliente.especies()
    assert len([c for c in responses.calls if "/auths/" in c.request.url]) == 1
    reloj.ahora += timedelta(seconds=40)
    cliente.especies()
    assert len([c for c in responses.calls if "/auths/" in c.request.url]) == 2


@responses.activate
def test_is_error_levanta_excepcion_y_resetea_token(settings):
    agregar_token(responses)
    responses.get(
        f"{BASE}/especies/{TOKEN}",
        json={"isError": True, "data": {"status": 401, "userMessage": "Token vencido"}},
    )
    cliente = ClienteStop(settings, reloj=Reloj())
    with pytest.raises(StopError, match="Token vencido"):
        cliente.especies()
    with pytest.raises(StopError):
        cliente.especies()
    assert len([c for c in responses.calls if "/auths/" in c.request.url]) == 2


@responses.activate
def test_error_http_no_expone_la_clave(settings):
    responses.get(f"{BASE}/auths/{CLAVE}", status=401, body="no")
    with pytest.raises(StopError) as e:
        ClienteStop(settings, reloj=Reloj()).token()
    assert "(401)" in str(e.value)
    assert CLAVE not in str(e.value)


@responses.activate
def test_count_cero_devuelve_lista_vacia(settings):
    agregar_token(responses)
    responses.get(f"{BASE}/terminales/{TOKEN}", json={"isError": False, "count": 0})
    assert ClienteStop(settings, reloj=Reloj()).terminales() == []


@responses.activate
def test_registro_guarda_pedidos_sin_secretos(settings):
    agregar_token(responses)
    responses.get(
        f"{BASE}/misturnosactivossimple/{TOKEN}/2026-11-30/2026-12-07",
        json={"count": 1, "data": [{"idCupoTerminal": "X1", "cartaPorte": "12"}]},
    )
    registro = RegistroEnMemoria()
    cliente = ClienteStop(settings, registro=registro, reloj=Reloj())
    simples = cliente.turnos_simples(date(2026, 11, 30), date(2026, 12, 7))
    assert simples[0].carta_porte == 12
    assert len(registro.pedidos) == 2
    for _, recurso, clave, token, _, _ in registro.pedidos:
        assert CLAVE not in recurso
        assert TOKEN not in recurso
        assert clave == enmascarar(CLAVE) == "****1234"
        assert TOKEN not in token
    assert registro.pedidos[1][4] == datetime(2026, 11, 30)
    assert registro.pedidos[1][5] == datetime(2026, 12, 7)
    assert [r[1] for r in registro.respuestas] == [200, 200]
    assert not any(r[3] for r in registro.respuestas)


def test_sin_api_key(settings):
    settings.stop_api_key = settings.stop_api_key.__class__("")
    with pytest.raises(StopError, match="STOP_API_KEY"):
        ClienteStop(settings).token()
