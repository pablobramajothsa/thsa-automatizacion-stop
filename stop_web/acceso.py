"""Quién puede entrar a Parámetros.

* Mientras la app no está configurada (sin base o sin clave de cifrado), solo desde el mismo
  servidor (localhost) y sin login: es la configuración inicial.
* Después, con login y siendo administrador (WEB_ADMINS). Si WEB_ADMINS está vacío, cualquier
  usuario que entre desde el mismo servidor.
"""

from fastapi import Request

from stop_sync.config import Settings
from stop_web.repositorio import Usuario

_HOSTS_LOCALES = {"127.0.0.1", "::1", "localhost"}


def es_local(request: Request) -> bool:
    """El pedido viene del mismo servidor y va dirigido a localhost (evita DNS rebinding)."""
    cliente = request.client.host if request.client else ""
    if cliente.startswith("::ffff:"):
        cliente = cliente[7:]
    destino = (request.url.hostname or "").strip("[]").lower()
    return cliente in _HOSTS_LOCALES and destino in _HOSTS_LOCALES


def administradores(settings: Settings) -> set[str]:
    return {u.strip().upper() for u in settings.web_admins.split(",") if u.strip()}


def es_admin(usuario: Usuario | None, settings: Settings, request: Request) -> bool:
    if usuario is None:
        return False
    admins = administradores(settings)
    if admins:
        return usuario.usuario.upper() in admins
    return es_local(request)
