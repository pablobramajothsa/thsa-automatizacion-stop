"""Parámetros: el .env que se edita desde la app web, su recarga y el acceso a la pantalla."""

from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from stop_sync import parametros as params
from stop_sync.config import ConfigViva, Settings
from stop_web.app import create_app
from stop_web.repositorio import Repositorio
from tests.test_web import CLAVE, base  # noqa: F401  (fixture)

ENV = """# Configuración de prueba
MYSQL_HOST=db.local
MYSQL_USER=stop

# STOP
STOP_API_KEY="clave-secreta-de-stop"
WEB_CLAVE_SESION=sesion-de-prueba-con-mas-de-32-caracteres
"""


@pytest.fixture
def env(tmp_path):
    ruta = tmp_path / ".env"
    ruta.write_text(ENV, encoding="utf-8")
    return ruta


@pytest.fixture
def fijos(tmp_path):
    return {"data_dir": tmp_path / "data", "log_dir": tmp_path / "logs"}


# --------------------------------------------------------------------------- archivo .env


def test_formatear_pone_comillas_solo_si_hace_falta():
    assert params.formatear("db.local") == "db.local"
    assert params.formatear("") == ""
    assert params.formatear('a b"c\\d') == '"a b\\"c\\\\d"'
    assert params.formatear("p#ss") == '"p#ss"'


def test_escribir_env_conserva_comentarios_y_orden(env):
    params.escribir_env(env, {"MYSQL_HOST": "otra.base", "MYSQL_PORT": "3307", "MYSQL_USER": None})
    texto = env.read_text(encoding="utf-8")
    assert texto.startswith("# Configuración de prueba\nMYSQL_HOST=otra.base\n\n# STOP\n")
    assert "MYSQL_USER" not in texto  # None borra la línea: vuelve al valor por defecto
    assert texto.rstrip().endswith("MYSQL_PORT=3307")
    assert "# Agregado desde Parámetros" in texto
    assert not env.with_suffix(".tmp").exists()


def test_valores_con_caracteres_especiales_vuelven_iguales(env, fijos):
    clave = 'p#a ss"wo\\rd'
    params.guardar(env, {"MYSQL_PASSWORD": clave}, **fijos)
    assert Settings(_env_file=env, **fijos).mysql_password.get_secret_value() == clave


@pytest.mark.parametrize(
    ("cambios", "clave"),
    [
        ({"MYSQL_PASSWORD": "a${HOME}"}, "MYSQL_PASSWORD"),  # python-dotenv lo interpolaría
        ({"MYSQL_HOST": "a\nb"}, "MYSQL_HOST"),
        ({"USUARIOS_CLAVE_CIFRADO": "70000"}, "USUARIOS_CLAVE_CIFRADO"),
        ({"USUARIOS_CLAVE_CIFRADO": "abc"}, "USUARIOS_CLAVE_CIFRADO"),
        ({"AFIP_ENTORNO": "test"}, "AFIP_ENTORNO"),
        ({"NO_EXISTE": "1"}, "NO_EXISTE"),
        ({"MYSQL_PORT": "tres"}, "MYSQL_PORT"),  # lo rechaza Settings
        ({"HORA_INICIO": "25:00"}, "HORA_INICIO"),
    ],
)
def test_valores_invalidos_no_tocan_el_archivo(env, fijos, cambios, clave):
    antes = env.read_text(encoding="utf-8")
    with pytest.raises(params.ErrorParametros) as e:
        params.guardar(env, cambios, **fijos)
    assert clave in e.value.errores
    assert env.read_text(encoding="utf-8") == antes


def test_guardar_devuelve_solo_lo_que_cambio(env, fijos):
    cambiados = params.guardar(
        env,
        {
            "MYSQL_HOST": "db.local",  # igual: no cuenta
            "STOP_API_KEY": "",  # clave vacía: no se toca
            "AUTO_UPDATE": "false",
            "STOP_GUARDAR_PEDIDOS": True,
            "USUARIOS_CLAVE_CIFRADO": "1234",
        },
        **fijos,
    )
    assert cambiados == ["AUTO_UPDATE", "STOP_GUARDAR_PEDIDOS", "USUARIOS_CLAVE_CIFRADO"]
    s = Settings(_env_file=env, **fijos)
    assert s.auto_update is False and s.stop_guardar_pedidos is True
    assert s.stop_api_key.get_secret_value() == "clave-secreta-de-stop"
    assert params.configurado(s)


def test_valores_publicos_no_muestran_claves(env, fijos):
    s = Settings(_env_file=env, **fijos)
    publicos = params.valores_publicos(s)
    assert "clave-secreta-de-stop" not in repr(publicos)
    api_key = next(p for p in publicos if p["clave"] == "STOP_API_KEY")
    assert api_key["configurada"] is True and "valor" not in api_key
    host = next(p for p in publicos if p["clave"] == "MYSQL_HOST")
    assert host["valor"] == "db.local"
    assert {p["clave"] for p in publicos} == set(params.POR_CLAVE)
    assert all(hasattr(s, p.campo) for p in params.PARAMETROS)


def test_config_viva_relee_y_conserva_la_anterior_si_es_invalida(env, fijos):
    viva = ConfigViva(env, **fijos)
    assert viva.actual.mysql_host == "db.local"
    params.escribir_env(env, {"MYSQL_HOST": "nueva.base"})
    assert viva.actual.mysql_host == "nueva.base"
    params.escribir_env(env, {"MYSQL_PORT": "no-es-numero"})  # escrito a mano, sin validar
    assert viva.recargar() is False
    assert viva.actual.mysql_host == "nueva.base"


# --------------------------------------------------------------------------- API


@contextmanager
def cliente_para(viva, base, local):  # noqa: F811
    @contextmanager
    def fabrica():
        yield Repositorio(base, CLAVE)

    if local:
        c = TestClient(create_app(viva, fabrica), client=("127.0.0.1", 5000),
                       base_url="http://localhost")  # fmt: skip
    else:
        c = TestClient(create_app(viva, fabrica), client=("10.0.0.8", 5000))
    with c:
        yield c


def test_sin_configurar_solo_desde_el_servidor(env, fijos, base):  # noqa: F811
    viva = ConfigViva(env, **fijos)
    with cliente_para(viva, base, local=False) as c:
        assert c.get("/api/estado").json()["configurado"] is False
        r = c.get("/api/parametros")
        assert r.status_code == 403 and "localhost" in r.json()["detail"]

    with cliente_para(viva, base, local=True) as c:
        assert c.get("/api/estado").json()["local"] is True
        datos = c.get("/api/parametros").json()
        assert datos["configurado"] is False
        r = c.put("/api/parametros", json={"valores": {"USUARIOS_CLAVE_CIFRADO": str(CLAVE)}})
        assert r.status_code == 200, r.text
        assert r.json()["configurado"] is True and r.json()["cambiados"] == [
            "USUARIOS_CLAVE_CIFRADO"
        ]
        # Ya configurada: ni desde el servidor se entra sin login.
        assert c.get("/api/parametros").status_code == 401


def test_dns_rebinding_no_cuenta_como_local(env, fijos, base):  # noqa: F811
    viva = ConfigViva(env, **fijos)
    with cliente_para(viva, base, local=True) as c:
        r = c.get("/api/parametros", headers={"host": "atacante.example"})
    assert r.status_code == 403


def configurar(env, fijos, admins=""):
    params.guardar(env, {"USUARIOS_CLAVE_CIFRADO": str(CLAVE), "WEB_ADMINS": admins}, **fijos)


def entrar(c):
    r = c.post("/api/login", json={"usuario": "jperez", "contrasena": "clave"})
    assert r.status_code == 200, r.text


def test_configurada_pide_administrador(env, fijos, base):  # noqa: F811
    configurar(env, fijos, admins="OTRO")
    viva = ConfigViva(env, **fijos)
    with cliente_para(viva, base, local=True) as c:
        assert c.get("/api/parametros").status_code == 401
        entrar(c)
        assert c.get("/api/sesion").json()["admin"] is False
        assert c.get("/api/parametros").status_code == 403


def test_administrador_ve_guarda_y_prueba(env, fijos, base):  # noqa: F811
    configurar(env, fijos, admins="otro, jperez")
    viva = ConfigViva(env, **fijos)
    with cliente_para(viva, base, local=False) as c:
        entrar(c)
        assert c.get("/api/sesion").json()["admin"] is True
        r = c.get("/api/parametros")
        assert r.status_code == 200
        assert "clave-secreta-de-stop" not in r.text and str(CLAVE) not in r.text

        r = c.put("/api/parametros", json={"valores": {"MYSQL_PORT": "x", "HORA_FIN": "20:00"}})
        assert r.status_code == 400
        assert set(r.json()["errores"]) == {"MYSQL_PORT"}

        r = c.put("/api/parametros", json={"valores": {"WEB_PORT": "8091", "HORA_FIN": "20:00"}})
        assert r.status_code == 200
        assert r.json()["reinicio"] == ["WEB_PORT"]
        assert viva.actual.web_port == 8091 and viva.actual.hora_fin.hour == 20

        r = c.post("/api/parametros/probar", json={"grupo": "nada"})
        assert r.json()["ok"] is False


def test_subir_certificado(env, fijos, base):  # noqa: F811
    configurar(env, fijos, admins="JPEREZ")
    viva = ConfigViva(env, **fijos)
    with cliente_para(viva, base, local=False) as c:
        entrar(c)
        url = "/api/parametros/certificado"
        assert (
            c.post(url, content=b"0abc", headers={"content-type": "text/plain"}).status_code == 415
        )
        tipo = {"content-type": "application/octet-stream"}
        assert c.post(url, content=b"no es pfx", headers=tipo).status_code == 400
        r = c.post(url, content=b"\x30\x82\x01\x00", headers=tipo)
        assert r.status_code == 200, r.text
    destino = fijos["data_dir"] / "certificados" / "afip_produccion.pfx"
    assert destino.read_bytes() == b"\x30\x82\x01\x00"
    assert viva.actual.afip_certificado_pfx == destino
