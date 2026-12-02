"""Coherencia entre los archivos SQL y los parámetros que arma el código."""

import re
from datetime import datetime

import pytest

from stop_sync.afip.cpe import parametros_cpe
from stop_sync.db import sql as sqlmod
from stop_sync.sincronizador import _contrato, _egreso
from stop_sync.stop.modelos import Especie, Localidad, Provincia, Terminal, Turno, TurnoSimple

AHORA = datetime(2026, 12, 2, 10, 0)


def parametros_del_sql(motor: str, archivo: str) -> set[str]:
    texto = sqlmod.cargar(motor, archivo)
    return set(re.findall(r"(?<![:\w]):([A-Za-z_]\w*)", texto))


def test_expandir_listas_usa_binds():
    sql, binds = sqlmod.expandir_listas("x IN ( {ids} )", {"ids": ["A'1", "B"]})
    assert sql == "x IN ( :ids_0, :ids_1 )"
    assert binds == {"ids_0": "A'1", "ids_1": "B"}


def test_expandir_listas_vacia_usa_null():
    sql, binds = sqlmod.expandir_listas("x IN ( {ids} ) OR y IN ( {ids} )", {"ids": []})
    assert sql == "x IN ( NULL ) OR y IN ( NULL )"
    assert binds == {}


def test_expandir_listas_rechaza_nombres_raros_y_marcadores_faltantes():
    with pytest.raises(ValueError):
        sqlmod.expandir_listas("x IN ( {ids} )", {"ids) OR 1=1 --": [1]})
    with pytest.raises(ValueError):
        sqlmod.expandir_listas("x IN ( :a )", {"ids": [1]})


def test_a_pyformat_y_sentencias():
    assert sqlmod.a_pyformat("a = :x AND b LIKE '5%'") == "a = %(x)s AND b LIKE '5%%'"
    assert sqlmod.sentencias("SELECT 1;\n\nSELECT 2;\n") == ["SELECT 1", "SELECT 2"]


def test_los_comentarios_no_llegan_a_la_base():
    texto = sqlmod.cargar("mysql", "IsCpeNeeded.sql")
    assert "--" not in texto
    assert "'AN', 'RE'" in texto


def test_todos_los_sql_cargan_sin_punto_y_coma_en_oracle():
    for archivo in (sqlmod.SQL_DIR / "oracle").glob("*.sql"):
        assert not sqlmod.cargar("oracle", archivo.name).rstrip().endswith(";"), archivo.name
    for archivo in (sqlmod.SQL_DIR / "mysql").glob("*.sql"):
        assert sqlmod.sentencias(sqlmod.cargar("mysql", archivo.name)), archivo.name


def test_insert_turn_recibe_todos_sus_parametros():
    turno = Turno.desde_json({"idCupoTerminal": "PS1", "ctg": "10100000001"})
    assert parametros_del_sql("mysql", "InsertTurn.sql") == set(turno.parametros(AHORA))


def test_insert_simple_turn_recibe_todos_sus_parametros():
    turno = TurnoSimple.desde_json({"idCupoTerminal": "PS1"})
    assert parametros_del_sql("mysql", "InsertSimpleTurn.sql") == set(turno.parametros(AHORA))


@pytest.mark.parametrize(
    ("archivo", "parametros"),
    [
        ("InsertSpecies.sql", Especie(1, "Soja").parametros()),
        ("InsertState.sql", Provincia(1, "Santa Fe").parametros()),
        ("InsertCounty.sql", Localidad(1, "Rosario", -33.0, -60.0, 12).parametros()),
        ("InsertTerminal.sql", Terminal(1, "", "", "", "", 0, 0, 0, "").parametros()),
    ],
)
def test_inserts_de_listas_maestras(archivo, parametros):
    assert parametros_del_sql("mysql", archivo) == set(parametros)


def test_insert_cpe_recibe_todos_sus_parametros():
    automotor = parametros_cpe({"cabecera": {"nroCTG": 1, "tipoCartaPorte": 74}})
    ferroviaria = parametros_cpe({"cabecera": {"nroCTG": 1, "tipoCartaPorte": 75}})
    esperados = parametros_del_sql("mysql", "InsertCPE.sql")
    assert set(automotor) == esperados
    assert set(ferroviaria) == esperados


def test_insert_discharge_y_columnas_de_oracle():
    columnas_oracle = {
        "point", "number", "turn", "type", "species", "season", "transporter", "transport",
        "domain", "trailerdomain", "plant", "client", "origin", "destination", "distance",
        "tare", "grossweight", "netweight", "field", "receiver", "runner", "deliverer",
        "contract", "ctg",
    }  # fmt: skip
    texto = sqlmod.cargar("oracle", "SelectEgresosAlg.sql").lower()
    for columna in columnas_oracle:
        assert re.search(rf'as "?{columna}"?\s*[,\n]', texto + "\n"), columna
    egreso = _egreso(dict.fromkeys(columnas_oracle))
    assert parametros_del_sql("mysql", "InsertDischarge.sql") == set(egreso)


def test_insert_contract_y_entity():
    fila = {
        "id": "1",
        "cnt_fecha": "2026-01-01",
        "cnt_comprador": "2",
        "cnt_corredor": "3",
        "cnt_entregador": "4",
        "cnt_vendedor": "5",
        "cnt_especie": "SOJA",
        "cnt_cosecha": "2526",
        "cnt_procedencia": "6",
        "cnt_prcnombre": "A",
        "cnt_destino": "7",
        "cnt_dstnombre": "B",
    }
    assert parametros_del_sql("mysql", "InsertContract.sql") == set(_contrato(fila))
    assert parametros_del_sql("mysql", "InsertEntity.sql") == {
        "codigo",
        "nombre",
        "cuit",
        "nombre_fantasia",
        "processedCuit",
        "inactive",
    }
