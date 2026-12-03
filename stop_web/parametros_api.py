"""API de la pantalla Parámetros: ver, guardar y probar la configuración (el .env)."""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from stop_sync import parametros as params
from stop_sync.config import ConfigViva
from stop_web.acceso import es_admin, es_local
from stop_web.repositorio import Usuario

logger = logging.getLogger("stop_web.parametros")

MAX_CERTIFICADO = 1024 * 1024


class Guardado(BaseModel):
    valores: dict[str, str | int | bool | None] = Field(max_length=len(params.PARAMETROS))


class Prueba(BaseModel):
    grupo: str = Field(max_length=20)


def rutas_parametros(viva: ConfigViva) -> APIRouter:
    router = APIRouter(prefix="/api/parametros")

    def quien(request: Request) -> str:
        """Controla el acceso; devuelve quién está operando (para el log)."""
        settings = viva.actual
        if not params.configurado(settings):
            if es_local(request):
                return "configuración inicial (localhost)"
            raise HTTPException(
                403,
                "La app todavía no está configurada. Abrí "
                f"http://localhost:{settings.web_port} desde el servidor para cargar los "
                "parámetros.",
            )
        datos = request.session.get("usuario")
        if not datos:
            raise HTTPException(401, "Iniciá sesión para continuar.")
        usuario = Usuario(int(datos["id"]), str(datos["usuario"]), str(datos["nombre"]))
        if not es_admin(usuario, settings, request):
            raise HTTPException(403, "Solo los administradores pueden ver los parámetros.")
        return usuario.usuario

    Quien = Annotated[str, Depends(quien)]

    def ruta_env():  # type: ignore[no-untyped-def]
        if viva.ruta is None:
            raise HTTPException(409, "Esta instalación no usa archivo .env.")
        return viva.ruta

    def respuesta() -> dict[str, Any]:
        settings = viva.actual
        return {
            "grupos": params.GRUPOS,
            "parametros": params.valores_publicos(settings),
            "configurado": params.configurado(settings),
        }

    @router.get("")
    def ver(_: Quien) -> dict[str, Any]:
        return respuesta()

    @router.put("")
    def guardar(datos: Guardado, operador: Quien) -> Any:
        ruta = ruta_env()
        try:
            cambiados = params.guardar(ruta, datos.valores, **viva.fijos)
        except params.ErrorParametros as e:
            return JSONResponse(
                {"detail": "Revisá los parámetros marcados.", "errores": e.errores},
                status_code=400,
            )
        viva.recargar()
        if cambiados:
            logger.info("%s cambió parámetros: %s", operador, ", ".join(cambiados))
        reinicio = [c for c in cambiados if params.POR_CLAVE[c].reinicio]
        return {**respuesta(), "cambiados": cambiados, "reinicio": reinicio}

    @router.post("/probar")
    def probar(datos: Prueba, _: Quien) -> dict[str, Any]:
        r = params.probar(viva.actual, datos.grupo)
        return {"ok": r.ok, "detalle": r.detalle, "pasos": r.pasos}

    @router.post("/certificado")
    async def certificado(request: Request, operador: Quien) -> Any:
        """Sube el .pfx de AFIP (cuerpo binario) y lo deja en data/certificados/."""
        if request.headers.get("content-type", "").split(";")[0] != "application/octet-stream":
            raise HTTPException(415, "Mandá el archivo .pfx como application/octet-stream.")
        contenido = await request.body()
        if not contenido or len(contenido) > MAX_CERTIFICADO:
            raise HTTPException(400, "El archivo está vacío o es demasiado grande.")
        if contenido[0] != 0x30:  # un PKCS#12 es una secuencia DER
            raise HTTPException(400, "El archivo no parece un certificado .pfx / .p12.")
        settings = viva.actual
        destino = settings.data_path / "certificados" / f"afip_{settings.afip_entorno}.pfx"
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporal = destino.with_suffix(".tmp")
        temporal.write_bytes(contenido)
        temporal.replace(destino)
        params.guardar(ruta_env(), {"AFIP_CERTIFICADO_PFX": str(destino)}, **viva.fijos)
        viva.recargar()
        logger.info("%s subió el certificado de AFIP (%d bytes)", operador, len(contenido))
        return respuesta()

    return router
