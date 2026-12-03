"""Conexión a Oracle: el DSN de Parámetros se convierte en un descriptor completo."""

import pytest

from stop_sync.db.oracle import armar_dsn

DESCRIPTOR = "(DESCRIPTION=(ADDRESS=(PROTOCOL=TCP)(HOST={h})(PORT={p}))(CONNECT_DATA=({k}={s})))"


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        (
            "192.168.16.4:1521/BASE",
            DESCRIPTOR.format(h="192.168.16.4", p=1521, k="SERVICE_NAME", s="BASE"),
        ),
        (" dbserver/base ", DESCRIPTOR.format(h="dbserver", p=1521, k="SERVICE_NAME", s="base")),
        (
            "//db.thsa.local:1522/base.thsa",
            DESCRIPTOR.format(h="db.thsa.local", p=1522, k="SERVICE_NAME", s="base.thsa"),
        ),
        (
            "192.168.16.248:1521:BASE",
            DESCRIPTOR.format(h="192.168.16.248", p=1521, k="SID", s="BASE"),
        ),
    ],
)
def test_easy_connect_y_sid_pasan_a_descriptor(texto, esperado):
    assert armar_dsn(texto) == esperado


@pytest.mark.parametrize(
    "texto",
    ["BASE", "(DESCRIPTION=(ADDRESS=(PROTOCOL=TCP)(HOST=x)(PORT=1521))(CONNECT_DATA=(SID=B)))"],
)
def test_alias_y_descriptores_quedan_igual(texto):
    assert armar_dsn(texto) == texto


def test_usa_la_carpeta_de_red_del_instant_client(tmp_path, monkeypatch):
    from stop_sync.db import oracle

    llamadas = []
    monkeypatch.setattr(oracle.oracledb, "init_oracle_client", lambda **kw: llamadas.append(kw))
    monkeypatch.setattr(oracle, "_modo_thick", False)
    monkeypatch.setattr(oracle, "_carpeta_red", None)
    monkeypatch.setenv("TNS_ADMIN", r"C:\oracle\product\11.2.0\client_1\network\admin")
    red = tmp_path / "network" / "admin"
    red.mkdir(parents=True)

    oracle._iniciar_modo_thick(str(tmp_path))
    assert llamadas == [{"lib_dir": str(tmp_path), "config_dir": str(red)}]
    assert oracle.carpeta_configuracion() == str(red)  # no la del TNS_ADMIN del servidor


def test_sin_carpeta_de_red_informa_la_del_entorno(tmp_path, monkeypatch):
    from stop_sync.db import oracle

    monkeypatch.setattr(oracle, "_carpeta_red", None)
    monkeypatch.delenv("TNS_ADMIN", raising=False)
    monkeypatch.setenv("ORACLE_HOME", str(tmp_path))
    assert oracle.carpeta_red_propia(str(tmp_path / "sin_red")) is None
    assert oracle.carpeta_configuracion() == str(tmp_path / "network" / "admin")


def test_ora_12154_dice_donde_busco(settings, tmp_path, monkeypatch):
    from stop_sync import parametros
    from stop_sync.db import oracle

    def falla(self):
        raise RuntimeError("ORA-12154: TNS:could not resolve the connect identifier specified")

    monkeypatch.setattr(oracle.Oracle, "ping", falla)
    monkeypatch.setattr(oracle, "_carpeta_red", str(tmp_path))
    r = parametros.probar(settings, "oracle")
    assert r.ok is False
    assert str(tmp_path / "tnsnames.ora") in r.pasos[0]
    assert "BASE" in r.pasos[0] and "1521/BASE" in r.pasos[0]
