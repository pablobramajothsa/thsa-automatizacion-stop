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
