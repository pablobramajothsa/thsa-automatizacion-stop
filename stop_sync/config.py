"""Configuración leída de variables de entorno y del archivo .env de la carpeta del proyecto.

Los secretos se guardan como SecretStr: nunca se imprimen ni se loguean. Los valores se cargan
desde la pantalla Parámetros de la app web, que escribe el .env (ver ``stop_sync.parametros``);
``ConfigViva`` vuelve a leerlo cuando cambia, así el servicio y la web no necesitan reiniciarse.
"""

import logging
import threading
from datetime import time
from pathlib import Path
from typing import Any, Literal

from pydantic import SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

PROYECTO_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = PROYECTO_DIR / ".env"

logger = logging.getLogger("stop_sync.config")

WSAA_URLS = {
    "produccion": "https://wsaa.afip.gov.ar/ws/services/LoginCms",
    "homologacion": "https://wsaahomo.afip.gov.ar/ws/services/LoginCms",
}
WSCPE_WSDL_URLS = {
    "produccion": "https://cpea-ws.afip.gob.ar/wscpe/services/soap?wsdl",
    "homologacion": "https://cpea-ws-qaext.afip.gob.ar/wscpe/services/soap?wsdl",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_PATH,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # MySQL "logistica"
    mysql_host: str = "192.168.16.14"
    mysql_port: int = 3306
    mysql_user: str = ""
    mysql_password: SecretStr = SecretStr("")
    mysql_database: str = "logistica"

    # Oracle de Algoritmo
    oracle_dsn: str = "BASE"
    oracle_user: str = ""
    oracle_password: SecretStr = SecretStr("")
    oracle_client_lib_dir: str | None = None

    # STOP (SSTA)
    stop_base_url: str = "https://www.ssta.gob.ar/turnos/v1.1.0"
    stop_api_key: SecretStr = SecretStr("")
    stop_guardar_pedidos: bool = True
    stop_guardar_respuestas: bool = True
    stop_dias_atras: int = 2
    stop_dias_adelante: int = 5
    stop_timeout_segundos: int = 120

    # AFIP
    afip_entorno: Literal["produccion", "homologacion"] = "produccion"
    afip_cuit_representada: int = 0
    afip_certificado_pfx: Path | None = None
    afip_certificado_password: SecretStr = SecretStr("")
    afip_timeout_segundos: int = 60

    # Planificación
    auto_update: bool = True
    hora_inicio: time = time(7, 0)
    hora_fin: time = time(22, 0)
    intervalo_minutos: int = 20
    dias_cpe: int = 60

    fecha_vacia: Literal["delphi", "null"] = "delphi"

    # App web (visor de cupos y turnos sin CTG)
    web_host: str = "0.0.0.0"  # noqa: S104 - se publica en la red interna
    web_port: int = 8090
    web_clave_sesion: SecretStr = SecretStr("")
    web_sesion_horas: int = 12
    web_cookie_segura: bool = False
    # Usuarios (de logistica.users) que pueden entrar a Parámetros, separados por coma.
    web_admins: str = ""
    # Clave del cifrado de contraseñas de logistica.users (la misma que usaba CyTT).
    usuarios_clave_cifrado: SecretStr = SecretStr("")

    data_dir: Path = Path("data")
    log_dir: Path = Path("logs")
    log_level: str = "INFO"

    def ruta(self, ruta: Path) -> Path:
        """Resuelve una ruta relativa contra la carpeta del proyecto."""
        return ruta if ruta.is_absolute() else PROYECTO_DIR / ruta

    @property
    def data_path(self) -> Path:
        return self.ruta(self.data_dir)

    @property
    def log_path(self) -> Path:
        return self.ruta(self.log_dir)

    @property
    def wsaa_url(self) -> str:
        return WSAA_URLS[self.afip_entorno]

    @property
    def wscpe_wsdl_url(self) -> str:
        return WSCPE_WSDL_URLS[self.afip_entorno]


class ConfigViva:
    """Configuración que se vuelve a leer del .env cuando el archivo cambia.

    Si el .env nuevo tiene un valor inválido se mantiene la configuración anterior y se loguea.
    ``fijos`` son valores que pisan al .env (para tests).
    """

    def __init__(self, ruta: Path | None = ENV_PATH, **fijos: Any) -> None:
        self.ruta = ruta
        self._fijos = fijos
        self._lock = threading.Lock()
        self._marca = self._marca_archivo()
        self._actual = self._cargar()

    @classmethod
    def fija(cls, settings: Settings) -> "ConfigViva":
        """Envuelve una configuración que no cambia (sin archivo .env)."""
        viva = cls.__new__(cls)
        viva.ruta = None
        viva._fijos = {}
        viva._lock = threading.Lock()
        viva._marca = None
        viva._actual = settings
        return viva

    def _cargar(self) -> Settings:
        return Settings(_env_file=self.ruta, **self._fijos)  # type: ignore[call-arg]

    def _marca_archivo(self) -> tuple[int, int] | None:
        try:
            st = self.ruta.stat() if self.ruta else None
        except OSError:
            return None
        return (st.st_mtime_ns, st.st_size) if st else None

    def recargar(self) -> bool:
        """Vuelve a leer el .env si cambió. Devuelve True si hay una configuración nueva."""
        if self.ruta is None:
            return False
        with self._lock:
            marca = self._marca_archivo()
            if marca == self._marca:
                return False
            self._marca = marca
            try:
                self._actual = self._cargar()
            except ValidationError as e:
                logger.error("el .env tiene valores inválidos; se sigue con los anteriores: %s", e)
                return False
            logger.info("configuración actualizada desde %s", self.ruta.name)
            return True

    @property
    def fijos(self) -> dict[str, Any]:
        return dict(self._fijos)

    @property
    def actual(self) -> Settings:
        self.recargar()
        return self._actual
