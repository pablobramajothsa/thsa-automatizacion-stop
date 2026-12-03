"""Parámetros del sistema: qué se puede configurar, cómo se guarda en el .env y cómo se prueba.

La pantalla Parámetros de la app web usa este módulo. Reglas:

* Las claves (``secreto``) nunca salen hacia la pantalla: solo si están configuradas o no.
  Vacío = no cambiar.
* Antes de escribir se valida todo con ``Settings``: un valor inválido no llega al .env.
* El .env se reescribe conservando comentarios y orden, de forma atómica.
"""

import os
import re
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from dotenv import dotenv_values
from pydantic import SecretStr, ValidationError

from stop_sync.config import Settings

Tipo = Literal["texto", "entero", "bool", "hora", "opcion", "secreto", "ruta"]


@dataclass(frozen=True)
class Parametro:
    clave: str  # nombre en el .env
    grupo: str
    etiqueta: str
    tipo: Tipo = "texto"
    ayuda: str = ""
    opciones: tuple[str, ...] = ()
    reinicio: bool = False  # se aplica recién al reiniciar el servicio
    prueba: str | None = None  # grupo de prueba de conexión al que pertenece

    @property
    def campo(self) -> str:
        return self.clave.lower()


GRUPOS: dict[str, str] = {
    "acceso": "Acceso a la app",
    "mysql": "Base logística (MySQL)",
    "oracle": "Algoritmo (Oracle)",
    "stop": "STOP (SSTA)",
    "afip": "AFIP: Carta de Porte Electrónica",
    "servicio": "Servicio de sincronización",
    "web": "Servidor web",
}

PARAMETROS: tuple[Parametro, ...] = (
    Parametro("USUARIOS_CLAVE_CIFRADO", "acceso", "Clave de cifrado de contraseñas", "secreto",
              "Número de 0 a 65535 con el que el sistema anterior cifraba las contraseñas de "
              "logistica.users (CRYPT_KEY de CyTT). Sin esta clave nadie puede ingresar."),
    Parametro("WEB_ADMINS", "acceso", "Administradores",
              ayuda="Usuarios que pueden entrar a Parámetros, separados por coma. Vacío: solo "
                    "desde el mismo servidor."),
    Parametro("WEB_SESION_HORAS", "acceso", "Duración de la sesión (horas)", "entero",
              reinicio=True),
    Parametro("MYSQL_HOST", "mysql", "Servidor", prueba="mysql"),
    Parametro("MYSQL_PORT", "mysql", "Puerto", "entero", prueba="mysql"),
    Parametro("MYSQL_DATABASE", "mysql", "Base", prueba="mysql"),
    Parametro("MYSQL_USER", "mysql", "Usuario", prueba="mysql"),
    Parametro("MYSQL_PASSWORD", "mysql", "Contraseña", "secreto", prueba="mysql"),
    Parametro("ORACLE_DSN", "oracle", "Conexión", ayuda="host:puerto/servicio (p. ej. "
              "192.168.16.4:1521/BASE) o host:puerto:SID. Un alias como BASE necesita un "
              "tnsnames.ora en el servidor.", prueba="oracle"),
    Parametro("ORACLE_USER", "oracle", "Usuario", prueba="oracle"),
    Parametro("ORACLE_PASSWORD", "oracle", "Contraseña", "secreto", prueba="oracle"),
    Parametro("ORACLE_CLIENT_LIB_DIR", "oracle", "Carpeta del Oracle Instant Client", "ruta",
              "Oracle 11g necesita el modo thick. Vacío: se busca en el PATH.", reinicio=True,
              prueba="oracle"),
    Parametro("STOP_BASE_URL", "stop", "Dirección de la API", prueba="stop"),
    Parametro("STOP_API_KEY", "stop", "API key", "secreto", prueba="stop"),
    Parametro("STOP_DIAS_ATRAS", "stop", "Días hacia atrás", "entero"),
    Parametro("STOP_DIAS_ADELANTE", "stop", "Días hacia adelante", "entero"),
    Parametro("STOP_TIMEOUT_SEGUNDOS", "stop", "Tiempo de espera (segundos)", "entero"),
    Parametro("STOP_GUARDAR_PEDIDOS", "stop", "Guardar pedidos en stopRequest", "bool"),
    Parametro("STOP_GUARDAR_RESPUESTAS", "stop", "Guardar respuestas en stopResponse", "bool"),
    Parametro("AFIP_ENTORNO", "afip", "Entorno", "opcion", opciones=("produccion", "homologacion"),
              prueba="afip"),
    Parametro("AFIP_CUIT_REPRESENTADA", "afip", "CUIT representada", "entero",
              "Sin guiones.", prueba="afip"),
    Parametro("AFIP_CERTIFICADO_PFX", "afip", "Certificado (.pfx)", "ruta",
              "Ruta del .pfx en el servidor, o subilo con el botón.", prueba="afip"),
    Parametro("AFIP_CERTIFICADO_PASSWORD", "afip", "Contraseña del certificado", "secreto",
              prueba="afip"),
    Parametro("AFIP_TIMEOUT_SEGUNDOS", "afip", "Tiempo de espera (segundos)", "entero"),
    Parametro("AUTO_UPDATE", "servicio", "Actualización automática", "bool",
              "Si se apaga, el servicio queda en pausa hasta que se vuelva a prender."),
    Parametro("HORA_INICIO", "servicio", "Desde", "hora"),
    Parametro("HORA_FIN", "servicio", "Hasta", "hora"),
    Parametro("INTERVALO_MINUTOS", "servicio", "Cada (minutos)", "entero"),
    Parametro("DIAS_CPE", "servicio", "Días de CPE a revisar en Algoritmo", "entero"),
    Parametro("FECHA_VACIA", "servicio", "Fechas que no vienen", "opcion",
              "delphi = 1899-12-30, como el sistema anterior; null = vacío.",
              opciones=("delphi", "null")),
    Parametro("LOG_LEVEL", "servicio", "Detalle de los logs", "opcion",
              opciones=("INFO", "DEBUG", "WARNING", "ERROR"), reinicio=True),
    Parametro("WEB_HOST", "web", "Dirección donde escucha",
              ayuda="0.0.0.0 = toda la red interna.", reinicio=True),
    Parametro("WEB_PORT", "web", "Puerto", "entero", reinicio=True),
    Parametro("WEB_COOKIE_SEGURA", "web", "Solo HTTPS", "bool",
              "Prendelo solo si la app se publica detrás de HTTPS.", reinicio=True),
)  # fmt: skip

POR_CLAVE = {p.clave: p for p in PARAMETROS}

_SIMPLE = re.compile(r"^[A-Za-z0-9_.:/@+\-]*$")
_LINEA = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")
_lock = threading.Lock()


class ErrorParametros(ValueError):
    """Valores inválidos: ``errores`` tiene un mensaje por clave del .env."""

    def __init__(self, errores: dict[str, str]) -> None:
        super().__init__("; ".join(f"{k}: {v}" for k, v in errores.items()))
        self.errores = errores


# --------------------------------------------------------------------------- lectura


def _texto(valor: Any) -> str:
    if isinstance(valor, SecretStr):
        return valor.get_secret_value()
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if hasattr(valor, "strftime") and hasattr(valor, "hour"):
        return valor.strftime("%H:%M")
    return "" if valor is None else str(valor)


def configurado(settings: Settings) -> bool:
    """La app web puede funcionar: hay base y clave de cifrado de contraseñas."""
    clave = settings.usuarios_clave_cifrado.get_secret_value().strip()
    return bool(settings.mysql_user and clave.isdigit())


def valores_publicos(settings: Settings) -> list[dict[str, Any]]:
    """Parámetros para la pantalla, sin el valor de ninguna clave."""
    salida = []
    for p in PARAMETROS:
        valor = getattr(settings, p.campo)
        dato: dict[str, Any] = {
            "clave": p.clave,
            "grupo": p.grupo,
            "etiqueta": p.etiqueta,
            "tipo": p.tipo,
            "ayuda": p.ayuda,
            "opciones": list(p.opciones),
            "reinicio": p.reinicio,
            "prueba": p.prueba,
            "en_entorno": p.clave in os.environ,
        }
        if p.tipo == "secreto":
            dato["configurada"] = bool(_texto(valor))
        else:
            dato["valor"] = _texto(valor)
        salida.append(dato)
    return salida


# --------------------------------------------------------------------------- escritura


def formatear(valor: str) -> str:
    """Valor listo para el .env; entre comillas dobles si tiene caracteres especiales."""
    if _SIMPLE.match(valor):
        return valor
    return '"' + valor.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _normalizar(p: Parametro, valor: Any) -> str:
    texto = str(valor).strip() if p.tipo != "secreto" else str(valor)
    if p.tipo == "bool":
        texto = "true" if texto.lower() in {"true", "1", "si", "sí", "on"} else "false"
    if "${" in texto:
        raise ErrorParametros({p.clave: "No puede contener la secuencia ${."})
    if "\n" in texto or "\r" in texto:
        raise ErrorParametros({p.clave: "No puede tener saltos de línea."})
    if (
        p.clave == "USUARIOS_CLAVE_CIFRADO"
        and texto
        and not (texto.isdigit() and int(texto) <= 0xFFFF)
    ):
        raise ErrorParametros({p.clave: "Tiene que ser un número entre 0 y 65535."})
    if p.opciones and texto and texto not in p.opciones:
        raise ErrorParametros({p.clave: f"Tiene que ser uno de: {', '.join(p.opciones)}."})
    return texto


def preparar_cambios(cambios: Mapping[str, Any]) -> dict[str, str | None]:
    """Normaliza lo que manda la pantalla. ``None`` = borrar la línea (volver al valor por
    defecto). Las claves vacías o ausentes no se tocan."""
    salida: dict[str, str | None] = {}
    errores: dict[str, str] = {}
    for clave, valor in cambios.items():
        p = POR_CLAVE.get(clave)
        if p is None:
            errores[clave] = "Parámetro desconocido."
            continue
        if valor is None or (p.tipo == "secreto" and valor == ""):
            continue
        try:
            texto = _normalizar(p, valor)
        except ErrorParametros as e:
            errores.update(e.errores)
            continue
        salida[clave] = texto if texto != "" else None
    if errores:
        raise ErrorParametros(errores)
    return salida


def validar(ruta: Path | None, cambios: Mapping[str, str | None], **fijos: Any) -> Settings:
    """Settings que quedaría con los cambios aplicados; ErrorParametros si algo no valida."""
    actuales = {k: v for k, v in (dotenv_values(ruta, encoding="utf-8") if ruta else {}).items()}
    for clave, valor in cambios.items():
        if valor is None:
            actuales.pop(clave, None)
        else:
            actuales[clave] = valor
    datos = {k.lower(): v for k, v in actuales.items() if v is not None}
    try:
        return Settings(_env_file=None, **{**datos, **fijos})  # type: ignore[call-arg]
    except ValidationError as e:
        errores = {}
        for error in e.errors():
            campo = str(error["loc"][0]).upper() if error["loc"] else "?"
            errores[campo] = _mensaje(error)
        raise ErrorParametros(errores) from e


def _mensaje(error: Mapping[str, Any]) -> str:
    tipo = str(error.get("type", ""))
    if tipo.startswith("int"):
        return "Tiene que ser un número entero."
    if tipo.startswith("bool"):
        return "Tiene que ser sí o no."
    if tipo.startswith("time"):
        return "Tiene que ser una hora (HH:MM)."
    if tipo == "literal_error":
        return "Valor no permitido."
    return str(error.get("msg", "Valor inválido."))


def escribir_env(ruta: Path, cambios: Mapping[str, str | None]) -> None:
    """Aplica los cambios en el .env conservando comentarios y orden (escritura atómica)."""
    with _lock:
        lineas = ruta.read_text(encoding="utf-8").splitlines() if ruta.exists() else []
        pendientes = dict(cambios)
        salida: list[str] = []
        for linea in lineas:
            m = _LINEA.match(linea)
            if m and m.group(1) in pendientes:
                valor = pendientes.pop(m.group(1))
                if valor is not None:
                    salida.append(f"{m.group(1)}={formatear(valor)}")
                continue
            salida.append(linea)
        nuevos = [(k, v) for k, v in pendientes.items() if v is not None]
        if nuevos:
            if salida and salida[-1].strip():
                salida.append("")
            fecha = datetime.now(UTC).astimezone().strftime("%Y-%m-%d %H:%M")
            salida.append(f"# Agregado desde Parámetros ({fecha})")
            salida += [f"{k}={formatear(v)}" for k, v in nuevos]
        ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = ruta.with_name(ruta.name + ".tmp")
        temporal.write_text("\n".join(salida) + "\n", encoding="utf-8")
        os.replace(temporal, ruta)


def guardar(ruta: Path, cambios: Mapping[str, Any], **fijos: Any) -> list[str]:
    """Valida y guarda. Devuelve las claves que cambiaron (sin valores)."""
    preparados = preparar_cambios(cambios)
    anteriores = dotenv_values(ruta, encoding="utf-8") if ruta.exists() else {}
    efectivos = {k: v for k, v in preparados.items() if anteriores.get(k) != v}
    if not efectivos:
        return []
    validar(ruta, efectivos, **fijos)
    escribir_env(ruta, efectivos)
    return sorted(efectivos)


# --------------------------------------------------------------------------- pruebas


@dataclass
class ResultadoPrueba:
    ok: bool
    detalle: str
    pasos: list[str] = field(default_factory=list)


def _certificado(settings: Settings) -> str:
    from cryptography.hazmat.primitives.serialization import pkcs12

    ruta = settings.afip_certificado_pfx
    if not ruta:
        raise ValueError("Falta el certificado .pfx.")
    datos = settings.ruta(Path(ruta)).read_bytes()
    clave = settings.afip_certificado_password.get_secret_value()
    _, cert, _ = pkcs12.load_key_and_certificates(datos, clave.encode() or None)
    if cert is None:
        raise ValueError("El .pfx no tiene certificado.")
    vence = cert.not_valid_after_utc.astimezone().strftime("%d/%m/%Y")
    return f"certificado válido hasta el {vence}"


def pruebas(settings: Settings) -> dict[str, list[tuple[str, Callable[[], object]]]]:
    """Pruebas de conexión por grupo. No piden ticket a AFIP (eso lo hace el servicio)."""
    from stop_sync.afip.wscpe import Wscpe
    from stop_sync.db.mysql import MySQL
    from stop_sync.db.oracle import Oracle
    from stop_sync.stop.cliente import ClienteStop

    def mysql() -> str:
        base = MySQL(settings)
        try:
            return f"MySQL {base.ping()}"
        finally:
            base.cerrar()

    def oracle() -> str:
        from stop_sync.db.oracle import carpeta_configuracion

        base = Oracle(settings)
        try:
            return f"Oracle {base.ping()}"
        except Exception as e:
            if "ORA-12154" not in str(e):
                raise
            carpeta = carpeta_configuracion()
            donde = str(Path(carpeta) / "tnsnames.ora") if carpeta else "ningún tnsnames.ora"
            raise RuntimeError(
                f"ORA-12154: no se encontró «{settings.oracle_dsn}». Se buscó en {donde}. "
                "Poné host:puerto/servicio (p. ej. 192.168.16.4:1521/BASE) o revisá ese "
                "archivo. Si cambiaste la carpeta o el tnsnames, reiniciá StopWeb y StopSync."
            ) from e
        finally:
            base.cerrar()

    return {
        "mysql": [("Conexión", mysql)],
        "oracle": [("Conexión", oracle)],
        "stop": [("Token", lambda: "token OK" if ClienteStop(settings).token() else "")],
        "afip": [
            ("Certificado", lambda: _certificado(settings)),
            ("WSCPE", lambda: f"servicio {Wscpe(settings).dummy()}"),
        ],
    }


def probar(settings: Settings, grupo: str) -> ResultadoPrueba:
    lista = pruebas(settings).get(grupo)
    if lista is None:
        return ResultadoPrueba(False, "No hay prueba para ese grupo.")
    pasos, ok = [], True
    for nombre, prueba in lista:
        try:
            pasos.append(f"{nombre}: {prueba()}")
        except Exception as e:
            ok = False
            pasos.append(f"{nombre}: {_error_legible(e)}")
            break
    return ResultadoPrueba(ok, "Funciona." if ok else "No funciona.", pasos)


def _error_legible(e: Exception) -> str:
    texto = str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__
    return texto[:300]
