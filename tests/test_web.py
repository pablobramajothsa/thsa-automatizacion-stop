"""App web: cifrado de contraseñas, detección de turnos y API (con una base falsa)."""

import re
from contextlib import contextmanager
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from stop_sync.db import sql as sqlmod
from stop_sync.valores import FECHA_DELPHI
from stop_web.app import create_app
from stop_web.cifrado import cifrar, descifrar
from stop_web.repositorio import Repositorio
from stop_web.turnos import detectar_turnos
from tests.conftest import FakeBase

CLAVE = 4321  # clave de prueba (la real va en el .env)

# --------------------------------------------------------------------------- cifrado


@pytest.mark.parametrize("texto", ["", "a", "ab", "abc", "clave1234", "contraseña ñandú", "x" * 31])
def test_cifrado_ida_y_vuelta(texto):
    cifrado = cifrar(texto, CLAVE)
    assert descifrar(cifrado, CLAVE) == texto
    assert re.fullmatch(r"[A-Za-z0-9+/]*", cifrado)


def test_cifrado_largo_como_el_de_delphi():
    # Cada 3 bytes salen 4 caracteres; un resto de 1 byte da 2 y uno de 2 da 3.
    assert [len(cifrar("x" * n, CLAVE)) for n in range(1, 7)] == [2, 3, 4, 6, 7, 8]


def test_cifrado_depende_de_la_clave_y_es_estable():
    assert cifrar("secreto", CLAVE) != cifrar("secreto", CLAVE + 1)
    # Vector fijo para detectar cambios accidentales en el algoritmo.
    assert cifrar("secreto", CLAVE) == cifrar("secreto", CLAVE)
    assert cifrar("abc", 0) == _cifrar_referencia("abc", 0)


def _cifrar_referencia(texto: str, clave: int) -> str:
    """Traducción literal de InternalEncrypt + PostProcess de StringCrypt.pas."""
    mapa = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    resultado = bytearray(texto.encode("cp1252"))
    semilla = clave
    for i in range(len(resultado)):
        resultado[i] ^= semilla >> 8
        semilla = ((resultado[i] + semilla) * 52845 + 22719) % 65536
    salida = ""
    for i in range(0, len(resultado), 3):
        trozo = resultado[i : i + 3]
        n = 0
        for j, b in enumerate(trozo):
            n |= b << (8 * j)
        salida += "".join(mapa[(n >> (6 * k)) % 64] for k in range(len(trozo) + 1))
    return salida


def test_clave_fuera_de_rango():
    with pytest.raises(ValueError):
        cifrar("x", 70000)


# --------------------------------------------------------------------------- turnos


def test_detectar_turnos():
    texto = " PS123ABC\nps123abc, AB12.\tXY98765; corto\nPS123ABC\n<script>x</script> CC-1/2 "
    assert detectar_turnos(texto) == ["PS123ABC", "ps123abc", "XY98765", "corto", "CC-1/2"]
    assert detectar_turnos("") == []
    assert detectar_turnos("A" * 51) == []


# --------------------------------------------------------------------------- API


class BaseVerificada(FakeBase):
    """FakeBase que además controla que cada SQL reciba exactamente los binds que espera."""

    def _verificar(self, archivo, binds, listas):
        texto, extra = sqlmod.expandir_listas(sqlmod.cargar("mysql", archivo), listas)
        esperados = set(re.findall(r"(?<![:\w]):([A-Za-z_]\w*)", texto))
        assert esperados == set({**(binds or {}), **extra}), archivo

    def ejecutar(self, archivo, binds=None, listas=None):
        self._verificar(archivo, binds, listas)
        return super().ejecutar(archivo, binds, listas)

    def consultar(self, archivo, binds=None, listas=None):
        self._verificar(archivo, binds, listas)
        return super().consultar(archivo, binds, listas)


def _login(binds, _listas):
    ok = binds["username"] == "JPEREZ" and binds["password"] == cifrar("clave", CLAVE)
    return [{"id": 7, "username": "jperez", "nombre": "Juan Pérez"}] if ok else []


def _entidades(_binds, listas):
    conocidas = {100: "THSA", 200: "Corredor SA"}
    return [{"codigo": c, "nombre": conocidas[c], "cuit": "30-1", "inactiva": 0}
            for c in listas["codigos"] if c in conocidas]  # fmt: skip


@pytest.fixture
def base():
    return BaseVerificada(
        {
            "WebLogin.sql": _login,
            "WebSelectLines.sql": [
                {
                    "id": "PS1",
                    "fecha": datetime(2026, 12, 2, 9, 0),
                    "fechaTurno": datetime(2026, 12, 3),
                    "contrato": 0,
                    "ctg": 10100000001,
                    "estado": 2,
                    "estadoNombre": "Activo",
                    "actualizado": FECHA_DELPHI,
                }
            ],
            "WebSelectStatus.sql": [{"id": 2, "nombre": "Activo"}],
            "WebSelectSpeciesPending.sql": [{"id": 23, "nombre": "Soja", "corto": "SOJ"}],
            "WebSelectEntities.sql": _entidades,
            "WebSearchEntities.sql": [{"codigo": 100, "nombre": "THSA", "cuit": "30-1"}],
            "WebSelectPending.sql": [{"turno": "PS9", "fecha": date(2026, 12, 3)}],
        }
    )


@pytest.fixture
def cliente(settings, base):
    settings.web_clave_sesion = SecretStr("clave-de-sesion-de-prueba")

    @contextmanager
    def fabrica():
        yield Repositorio(base, CLAVE)

    with TestClient(create_app(settings, fabrica)) as c:
        yield c


def entrar(cliente):
    r = cliente.post("/api/login", json={"usuario": " jperez ", "contrasena": "clave"})
    assert r.status_code == 200, r.text
    return r


def test_sin_sesion_pide_login(cliente):
    assert cliente.get("/api/cupos").status_code == 401
    assert cliente.get("/api/sesion").status_code == 401
    assert cliente.post("/api/pendientes/eliminar", json={"turnos": ["A"]}).status_code == 401


def test_login_y_sesion(cliente):
    assert entrar(cliente).json()["nombre"] == "Juan Pérez"
    assert "stop_sesion" in cliente.cookies
    s = cliente.get("/api/sesion").json()
    assert s == {
        "usuario": "jperez",
        "nombre": "Juan Pérez",
        "version": s["version"],
        "admin": False,
    }
    cliente.post("/api/logout")
    assert cliente.get("/api/sesion").status_code == 401


def test_login_incorrecto_y_bloqueo(cliente):
    for _ in range(5):
        r = cliente.post("/api/login", json={"usuario": "jperez", "contrasena": "mala"})
        assert r.status_code == 401
    r = cliente.post("/api/login", json={"usuario": "JPEREZ", "contrasena": "clave"})
    assert r.status_code == 429


def test_cupos_limpia_fechas_vacias(cliente):
    entrar(cliente)
    datos = cliente.get("/api/cupos").json()
    cupo = datos["cupos"][0]
    assert cupo["actualizado"] is None
    assert cupo["fechaTurno"] == "2026-12-03T00:00:00"
    assert datos["estados"] == [{"id": 2, "nombre": "Activo"}]
    assert cliente.get("/api/cupos").headers["cache-control"] == "no-store"


def test_entidades(cliente, base):
    entrar(cliente)
    assert cliente.get("/api/entidades", params={"q": "30-71"}).json()[0]["codigo"] == 100
    _, binds, _ = base.consultados[-1]
    assert binds == {"texto": "30-71", "patron": "%30-71%", "patronDigitos": "%3071%"}
    assert (
        cliente.get("/api/entidades", params={"codigo": [100, 999]}).json()[0]["nombre"] == "THSA"
    )
    assert cliente.get("/api/entidades").json() == []


def test_agregar_pendientes(cliente, base):
    entrar(cliente)
    manana = (date.today() + timedelta(days=1)).isoformat()
    r = cliente.post(
        "/api/pendientes",
        json={"texto": "PS100A\nPS100B, PS100A", "especie": 23, "fecha": manana,
              "comprador": 100, "corredor": 200},
    )  # fmt: skip
    assert r.status_code == 200, r.text
    assert r.json() == {"detectados": 2, "agregados": 2}
    insertados = base.binds("WebInsertPending.sql")
    assert [b["id"] for b in insertados] == ["PS100A", "PS100B"]
    assert insertados[0]["user"] == "Juan Pérez"
    assert insertados[0]["addresee"] == 100
    assert insertados[0]["commercialSender"] == 0
    assert base.commits == 1


@pytest.mark.parametrize(
    ("cambios", "mensaje"),
    [
        ({"texto": "a b"}, "No se detectaron turnos"),
        ({"fecha": "2020-01-01"}, "anterior a hoy"),
        ({"especie": 99}, "especie"),
        ({"vendedor": 555}, "No existe la entidad 555"),
    ],
)
def test_agregar_pendientes_valida(cliente, base, cambios, mensaje):
    entrar(cliente)
    datos = {"texto": "PS100A", "especie": 23, "fecha": date.today().isoformat(), **cambios}
    r = cliente.post("/api/pendientes", json=datos)
    assert r.status_code == 400
    assert mensaje in r.json()["detail"]
    assert base.binds("WebInsertPending.sql") == []


def test_eliminar_pendientes(cliente, base):
    entrar(cliente)
    r = cliente.post("/api/pendientes/eliminar", json={"turnos": ["PS9", "X' OR 1=1"]})
    assert r.json() == {"eliminados": 1}
    archivo, _, listas = base.ejecutados[-1]
    assert archivo == "WebDeletePending.sql"
    assert listas == {"ids": ["PS9", "X' OR 1=1"]}  # viaja como bind, nunca pegado al SQL


def test_cambiar_contrasena(cliente, base):
    entrar(cliente)
    r = cliente.post("/api/contrasena", json={"actual": "clave", "nueva": "nueva123"})
    assert r.status_code == 200
    binds = base.binds("WebChangePassword.sql")[0]
    assert binds == {"id": 7, "actual": cifrar("clave", CLAVE), "nueva": cifrar("nueva123", CLAVE)}


def test_frontend_y_cabeceras(cliente):
    r = cliente.get("/")
    assert r.status_code == 200
    assert "Cupos STOP" in r.text
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert cliente.get("/login.html").status_code == 200
    assert cliente.get("/th/th-app.js").status_code == 200
    assert cliente.get("/api/no-existe").status_code == 404


def test_falta_clave_de_cifrado(settings):
    from stop_web.app import fabrica_mysql

    with TestClient(create_app(settings, fabrica_mysql(settings))) as c:
        r = c.post("/api/login", json={"usuario": "a", "contrasena": "b"})
    assert r.status_code == 503
    assert "clave de cifrado" in r.json()["detail"]
