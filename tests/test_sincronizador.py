from datetime import date, datetime

import pytest

from stop_sync.afip.wsaa import WsaaError
from stop_sync.sincronizador import Sincronizador
from stop_sync.stop.modelos import Especie, Turno, TurnoSimple
from stop_sync.valores import FECHA_DELPHI
from tests.conftest import FakeBase, FakeCpe, FakeStop, reloj_fijo

AHORA = datetime(2026, 12, 2, 10, 0, 0)


def turno(id_: str, ctg: int = 0) -> Turno:
    return Turno.desde_json({"idCupoTerminal": id_, "ctg": ctg, "fecha": "2026-12-01T00:00:00"})


def egreso(point: int, number: int, turn: str = "", ctg: int = 0) -> dict:
    return {
        "point": point, "number": number, "turn": turn, "type": "CAMION", "species": "SOJA",
        "season": "2526", "transporter": None, "transport": None, "domain": "AA123BB",
        "trailerdomain": "N/D", "plant": 1, "client": "100", "origin": "X", "destination": "Y",
        "distance": 320, "tare": 15000, "grossweight": 45000, "netweight": 30000, "field": 3,
        "receiver": "1", "runner": "2", "deliverer": "3", "contract": 0, "ctg": ctg,
    }  # fmt: skip


def crear(settings, logistica=None, algoritmo=None, stop=None, cpe=None) -> Sincronizador:
    return Sincronizador(
        settings,
        logistica or FakeBase(),
        algoritmo or FakeBase(),
        stop or FakeStop(),
        cpe or FakeCpe(),
        reloj=reloj_fijo(AHORA),
    )


def test_actualizar_turnos_flujo_completo(settings):
    logistica = FakeBase(
        {
            "SelectPendingTurns.sql": [{"id": "pend1"}],
            "SelectDischargedTurns.sql": [{"id": "VIEJO", "ctg": 10100000009}],
            "IsCpeNeeded.sql": [{"cantidad": 0}],
        }
    )
    algoritmo = FakeBase({"SelectEgresosAlg.sql": [egreso(1, 10, "PS1")]})
    stop = FakeStop(turnos=[turno("ps1", 10100000001), turno("PS2")])
    cpe = FakeCpe()
    s = crear(settings, logistica, algoritmo, stop, cpe)

    assert s.actualizar_turnos(con_cpes_pendientes=False) == 2

    assert stop.ventanas == [(date(2026, 11, 30), date(2026, 12, 7))]
    borrado = next(x for x in logistica.ejecutados if x[0] == "DeleteMissingTurn.sql")
    assert borrado[2] == {"ids": ["ps1", "PS2"]}
    turnos = logistica.binds("InsertTurn.sql")
    assert [t["id"] for t in turnos] == ["ps1", "PS2"]
    # fechas faltantes con la fecha 0 de Delphi, como el sistema anterior
    assert turnos[0]["rejectedDate"] == FECHA_DELPHI
    assert turnos[0]["date"] == datetime(2026, 12, 1)
    assert turnos[0]["updated"] == AHORA

    # Egresos: cupos de STOP + pendientes en mayúsculas, CTG como texto; y los descargados.
    consultas = [c[2] for c in algoritmo.consultados if c[0] == "SelectEgresosAlg.sql"]
    assert {"turnos": ["PS1", "PS2", "PEND1"], "ctgs": []} in consultas
    assert {"turnos": [], "ctgs": ["10100000001"]} in consultas
    assert {"turnos": ["VIEJO"], "ctgs": []} in consultas
    assert {"turnos": [], "ctgs": ["10100000009"]} in consultas
    # el mismo egreso devuelto por varias consultas se guarda una vez por pasada
    egresos = logistica.binds("InsertDischarge.sql")
    assert len(egresos) == 2
    assert egresos[0]["type"] == "C"
    assert egresos[0]["transporter"] == ""

    # CPE solo de turnos con CTG
    assert cpe.consultados == [10100000001]
    assert logistica.binds("InsertCPE.sql")[0]["fechaEmision"] == FECHA_DELPHI


def test_sin_turnos_no_borra_nada(settings):
    logistica = FakeBase()
    crear(settings, logistica).actualizar_turnos()
    assert logistica.ejecutados == []


def test_fecha_vacia_null(settings):
    settings.fecha_vacia = "null"
    logistica = FakeBase()
    crear(settings, logistica, stop=FakeStop(turnos=[turno("A")])).actualizar_turnos(False)
    assert logistica.binds("InsertTurn.sql")[0]["rejectedDate"] is None


def test_egresos_en_tandas_de_900(settings):
    algoritmo = FakeBase()
    s = crear(settings, algoritmo=algoritmo)
    s.actualizar_egresos([f"T{i}" for i in range(1801)], [])
    tandas = [c[2]["turnos"] for c in algoritmo.consultados]
    assert [len(t) for t in tandas] == [900, 900, 1]


def test_cpe_necesaria_y_errores_por_ctg(settings):
    necesarias = {10100000001: 0, 10100000002: 1, 10100000003: 0}
    logistica = FakeBase({"IsCpeNeeded.sql": lambda b, _: [{"cantidad": necesarias[b["ctg"]]}]})
    cpe = FakeCpe(fallan={10100000003})
    s = crear(settings, logistica, cpe=cpe)
    n = s.actualizar_cpes([10100000001, 10100000002, 10100000003, 10100000001, 0, None])
    assert n == 1
    assert cpe.consultados == [10100000001, 10100000003]
    assert logistica.rollbacks == 1


def test_error_de_wsaa_corta_la_tarea(settings):
    class CpeSinCertificado(FakeCpe):
        def consultar(self, ctg):
            raise WsaaError("sin certificado")

    s = crear(settings, cpe=CpeSinCertificado())
    with pytest.raises(WsaaError):
        s.actualizar_cpes([10100000001], solo_necesarias=False)


def test_cpes_pendientes_no_repite_ctg(settings):
    logistica = FakeBase(
        {
            "IsCpeNeeded.sql": [{"cantidad": 0}],
            "SelectMissingCTG.sql": [{"ctg": 10100000002, "tbl": "STOP"}, {"ctg": 10100000001}],
        }
    )
    algoritmo = FakeBase(
        {
            "SelectCartasPortePendientesAlg.sql": [{"ctg": "10100000001"}],
            "SelectMissingCTG_Egresos.sql": [{"ctg": "10100000002"}, {"ctg": "10100000003"}],
        }
    )
    cpe = FakeCpe()
    s = crear(settings, logistica, algoritmo, cpe=cpe)
    assert s.actualizar_cpes_pendientes() == 3
    assert cpe.consultados == [10100000001, 10100000002, 10100000003]
    assert algoritmo.consultados[0][1] == {"dias": 60}


def test_entidades_y_contratos(settings):
    algoritmo = FakeBase(
        {
            "SelectEntitiesAlg.sql": [
                {
                    "codigo": "100",
                    "nombre": "THSA",
                    "cuit": "30-12345678-9",
                    "nombre_fantasia": None,
                    "inactiva": 0,
                }
            ],
            "SelectContractsAlg.sql": [
                {
                    "id": "5", "cnt_fecha": "2026-01-01", "cnt_comprador": "1",
                    "cnt_corredor": "2", "cnt_entregador": "3", "cnt_vendedor": "4",
                    "cnt_especie": "SOJA", "cnt_cosecha": "2526", "cnt_procedencia": "6",
                    "cnt_prcnombre": "A", "cnt_destino": "7", "cnt_dstnombre": "B",
                },
                {"id": "X9", "cnt_comprador": "1"},
            ],
        }
    )  # fmt: skip
    logistica = FakeBase()
    s = crear(settings, logistica, algoritmo)
    assert s.actualizar_entidades() == 1
    entidad = logistica.binds("InsertEntity.sql")[0]
    assert entidad["processedCuit"] == 30123456789
    assert entidad["nombre_fantasia"] == ""
    assert entidad["inactive"] is False
    assert s.actualizar_contratos() == 1
    assert logistica.binds("InsertContract.sql")[0]["id"] == 5


def test_ciclo_sigue_si_una_tarea_falla(settings):
    class StopCaido(FakeStop):
        def turnos(self, desde, hasta):
            raise RuntimeError("STOP no responde")

    logistica = FakeBase()
    s = crear(settings, logistica, stop=StopCaido())
    assert s.ciclo() == {
        "turnos": "error",
        "entidades": "ok",
        "contratos": "ok",
        "cpe_pendientes": "ok",
    }
    assert logistica.rollbacks == 1


def test_listas_maestras_y_turnos_simples(settings):
    logistica = FakeBase({"IsCpeNeeded.sql": [{"cantidad": 1}]})
    simples = [TurnoSimple.desde_json({"idCupoTerminal": "S1", "ctg": "10100000001"})]
    stop = FakeStop(simples=simples, especies=[Especie(23, "Soja")])
    s = crear(settings, logistica, stop=stop)
    assert s.actualizar_especies() == 1
    assert logistica.binds("InsertSpecies.sql") == [{"id": 23, "name": "Soja"}]
    assert s.actualizar_turnos_simples() == 1
    assert ("DeleteMissingSimpleTurn.sql", {}, {"ids": ["S1"]}) in logistica.ejecutados


def test_cpes_desde_archivo(settings, tmp_path):
    archivo = tmp_path / "ctgs.txt"
    archivo.write_text("10100000001\n\nbasura\n10100000002\n", encoding="utf-8")
    cpe = FakeCpe()
    assert crear(settings, cpe=cpe).actualizar_cpes_desde_archivo(archivo) == 2
    assert cpe.consultados == [10100000001, 10100000002]
