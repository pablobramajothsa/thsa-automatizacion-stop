"""App web: visor de cupos (reemplazo de CyTT) y turnos sin CTG (reemplazo de StopClient).

API JSON bajo ``/api`` y el frontend estático (estructura de apps TH) en ``/``. La sesión va en
una cookie firmada; cada pedido abre su propia conexión a MySQL y la cierra al terminar.
"""

import logging
import secrets
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Any

import pymysql
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware

from stop_sync import __version__
from stop_sync.config import ConfigViva, Settings
from stop_sync.db.mysql import MySQL
from stop_sync.parametros import configurado
from stop_sync.valores import ARGENTINA
from stop_web.acceso import es_admin, es_local
from stop_web.parametros_api import rutas_parametros
from stop_web.repositorio import NuevosPendientes, Repositorio, Usuario
from stop_web.turnos import detectar_turnos

logger = logging.getLogger("stop_web")

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_TURNOS_POR_CARGA = 500

FabricaRepositorio = Callable[[], AbstractContextManager[Repositorio]]


# --- Modelos de entrada -------------------------------------------------------------------


class Login(BaseModel):
    usuario: str = Field(min_length=1, max_length=100)
    contrasena: str = Field(min_length=1, max_length=200)


class CambioContrasena(BaseModel):
    actual: str = Field(min_length=1, max_length=200)
    nueva: str = Field(min_length=4, max_length=200)


class CargaPendientes(BaseModel):
    texto: str = Field(max_length=100_000)
    especie: int = Field(gt=0)
    fecha: date
    comprador: int = Field(default=0, ge=0)
    corredor: int = Field(default=0, ge=0)
    entregador: int = Field(default=0, ge=0)
    vendedor: int = Field(default=0, ge=0)


class BajaPendientes(BaseModel):
    turnos: list[str] = Field(min_length=1, max_length=MAX_TURNOS_POR_CARGA)


# --- Intentos de login --------------------------------------------------------------------


class LimiteIntentos:
    """Bloquea un usuario unos minutos después de varios intentos fallidos seguidos."""

    def __init__(self, maximo: int = 5, ventana_segundos: int = 300) -> None:
        self.maximo = maximo
        self.ventana = ventana_segundos
        self._fallos: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recientes(self, clave: str, ahora: float) -> list[float]:
        return [t for t in self._fallos.get(clave, []) if ahora - t < self.ventana]

    def bloqueado(self, clave: str) -> bool:
        with self._lock:
            return len(self._recientes(clave, time.monotonic())) >= self.maximo

    def fallo(self, clave: str) -> None:
        with self._lock:
            ahora = time.monotonic()
            self._fallos[clave] = [*self._recientes(clave, ahora), ahora]

    def exito(self, clave: str) -> None:
        with self._lock:
            self._fallos.pop(clave, None)


# --- App ----------------------------------------------------------------------------------


def _clave_cifrado(settings: Settings) -> int | None:
    valor = settings.usuarios_clave_cifrado.get_secret_value().strip()
    return int(valor) if valor.isdigit() else None


def fabrica_mysql(config: ConfigViva | Settings) -> FabricaRepositorio:
    viva = config if isinstance(config, ConfigViva) else ConfigViva.fija(config)

    @contextmanager
    def abrir() -> Iterator[Repositorio]:
        settings = viva.actual  # toma los cambios hechos en Parámetros
        clave = _clave_cifrado(settings)
        if clave is None:
            raise HTTPException(
                503, "Falta configurar la clave de cifrado de contraseñas en Parámetros."
            )
        base = MySQL(settings)
        try:
            yield Repositorio(base, clave)
        finally:
            base.cerrar()

    return abrir


def clave_sesion(settings: Settings) -> str:
    """WEB_CLAVE_SESION si está; si no, una clave al azar guardada en data/ (se crea sola)."""
    clave = settings.web_clave_sesion.get_secret_value()
    if clave:
        return clave
    archivo = settings.data_path / "web_clave_sesion.txt"
    try:
        clave = archivo.read_text(encoding="utf-8").strip()
    except OSError:
        clave = ""
    if len(clave) < 32:
        clave = secrets.token_urlsafe(48)
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(clave, encoding="utf-8")
        logger.info("se generó una clave de sesión nueva en %s", archivo)
    return clave


def create_app(config: ConfigViva | Settings, fabrica: FabricaRepositorio | None = None) -> FastAPI:
    viva = config if isinstance(config, ConfigViva) else ConfigViva.fija(config)
    settings = viva.actual
    fabrica = fabrica or fabrica_mysql(viva)
    intentos = LimiteIntentos()

    app = FastAPI(
        title="Automatización STOP · THSA",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(
        SessionMiddleware,
        secret_key=clave_sesion(settings),
        session_cookie="stop_sesion",
        max_age=settings.web_sesion_horas * 3600,
        same_site="strict",
        https_only=settings.web_cookie_segura,
    )

    @app.middleware("http")
    async def cabeceras_seguridad(request: Request, call_next):  # type: ignore[no-untyped-def]
        respuesta = await call_next(request)
        respuesta.headers["X-Content-Type-Options"] = "nosniff"
        respuesta.headers["X-Frame-Options"] = "DENY"
        respuesta.headers["Referrer-Policy"] = "same-origin"
        respuesta.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "frame-ancestors 'none'; form-action 'self'"
        )
        if request.url.path.startswith("/api/"):
            respuesta.headers["Cache-Control"] = "no-store"
        else:
            # El navegador revalida con ETag: después de actualizar la app no queda nada viejo.
            respuesta.headers["Cache-Control"] = "no-cache"
        return respuesta

    @app.exception_handler(pymysql.MySQLError)
    async def error_mysql(request: Request, exc: pymysql.MySQLError) -> JSONResponse:
        logger.error("error de MySQL en %s: %s", request.url.path, exc)
        return JSONResponse(
            {"detail": "No se pudo consultar la base logistica. Probá de nuevo en un rato."},
            status_code=503,
        )

    def repo() -> Iterator[Repositorio]:
        with fabrica() as r:
            yield r

    def usuario_actual(request: Request) -> Usuario:
        datos = request.session.get("usuario")
        if not datos:
            raise HTTPException(401, "Iniciá sesión para continuar.")
        return Usuario(int(datos["id"]), str(datos["usuario"]), str(datos["nombre"]))

    Repo = Annotated[Repositorio, Depends(repo)]
    Actual = Annotated[Usuario, Depends(usuario_actual)]

    # --- Sesión ---

    @app.get("/api/estado")
    def estado(request: Request) -> dict[str, Any]:
        """Público: si la app ya está configurada (si no, Parámetros se abre desde el servidor)."""
        return {
            "configurado": configurado(viva.actual),
            "local": es_local(request),
            "version": __version__,
        }

    @app.get("/api/sesion")
    def sesion(usuario: Actual, request: Request) -> dict[str, Any]:
        return {
            "usuario": usuario.usuario,
            "nombre": usuario.nombre,
            "version": __version__,
            "admin": es_admin(usuario, viva.actual, request),
        }

    @app.post("/api/login")
    def login(datos: Login, request: Request, r: Repo) -> dict[str, Any]:
        clave = datos.usuario.strip().upper()
        if intentos.bloqueado(clave):
            raise HTTPException(429, "Demasiados intentos. Esperá unos minutos y probá de nuevo.")
        usuario = r.login(datos.usuario, datos.contrasena)
        if usuario is None:
            intentos.fallo(clave)
            logger.info("login fallido para %s", clave)
            raise HTTPException(401, "Usuario o contraseña incorrectos.")
        intentos.exito(clave)
        request.session.clear()
        request.session["usuario"] = {
            "id": usuario.id,
            "usuario": usuario.usuario,
            "nombre": usuario.nombre,
        }
        logger.info("login de %s", usuario.usuario)
        return {"usuario": usuario.usuario, "nombre": usuario.nombre, "version": __version__}

    @app.post("/api/logout")
    def logout(request: Request) -> dict[str, bool]:
        request.session.clear()
        return {"ok": True}

    @app.post("/api/contrasena")
    def cambiar_contrasena(datos: CambioContrasena, usuario: Actual, r: Repo) -> dict[str, bool]:
        if not r.cambiar_contrasena(usuario.id, datos.actual, datos.nueva):
            raise HTTPException(400, "La contraseña actual no es correcta.")
        logger.info("%s cambió su contraseña", usuario.usuario)
        return {"ok": True}

    # --- Visor de cupos ---

    @app.get("/api/cupos")
    def cupos(_: Actual, r: Repo) -> dict[str, Any]:
        return {
            "cupos": r.cupos(),
            "estados": r.estados(),
            "generado": datetime.now(ARGENTINA).replace(tzinfo=None),
        }

    # --- Turnos sin CTG ---

    @app.get("/api/especies")
    def especies(_: Actual, r: Repo) -> list[dict[str, Any]]:
        return r.especies()

    @app.get("/api/entidades")
    def entidades(
        _: Actual,
        r: Repo,
        q: Annotated[str, Query(max_length=100)] = "",
        codigo: Annotated[list[int] | None, Query(max_length=20)] = None,
    ) -> list[dict[str, Any]]:
        if codigo:
            return r.entidades(codigo)
        return r.buscar_entidades(q)

    @app.get("/api/pendientes")
    def pendientes(_: Actual, r: Repo) -> list[dict[str, Any]]:
        return r.pendientes()

    @app.post("/api/pendientes")
    def agregar_pendientes(datos: CargaPendientes, usuario: Actual, r: Repo) -> dict[str, Any]:
        turnos = detectar_turnos(datos.texto)
        if not turnos:
            raise HTTPException(400, "No se detectaron turnos en el texto.")
        if len(turnos) > MAX_TURNOS_POR_CARGA:
            raise HTTPException(400, f"Cargá como máximo {MAX_TURNOS_POR_CARGA} turnos por vez.")
        if datos.fecha < datetime.now(ARGENTINA).date():
            raise HTTPException(400, "La fecha del turno no puede ser anterior a hoy.")
        if datos.especie not in {int(e["id"]) for e in r.especies()}:
            raise HTTPException(400, "La especie elegida no existe.")
        codigos = {
            "comprador": datos.comprador,
            "corredor": datos.corredor,
            "entregador": datos.entregador,
            "vendedor": datos.vendedor,
        }
        existentes = {int(e["codigo"]) for e in r.entidades([c for c in codigos.values() if c])}
        for campo, codigo in codigos.items():
            if codigo and codigo not in existentes:
                raise HTTPException(400, f"No existe la entidad {codigo} ({campo}).")
        agregados = r.agregar_pendientes(
            NuevosPendientes(turnos=turnos, **datos.model_dump(exclude={"texto"})), usuario
        )
        logger.info(
            "%s cargó %d turnos sin CTG (%d nuevos)", usuario.usuario, len(turnos), agregados
        )
        return {"detectados": len(turnos), "agregados": agregados}

    @app.post("/api/pendientes/eliminar")
    def eliminar_pendientes(datos: BajaPendientes, usuario: Actual, r: Repo) -> dict[str, int]:
        eliminados = r.eliminar_pendientes(datos.turnos)
        logger.info("%s eliminó %d turnos sin CTG", usuario.usuario, eliminados)
        return {"eliminados": eliminados}

    app.include_router(rutas_parametros(viva))

    @app.api_route("/api/{_resto:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
    def api_inexistente(_resto: str) -> None:
        raise HTTPException(404, "No existe ese recurso.")

    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app
