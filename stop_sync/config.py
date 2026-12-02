"""Configuración leída de variables de entorno y del archivo .env de la carpeta del proyecto.

Los secretos se guardan como SecretStr: nunca se imprimen ni se loguean.
"""

from datetime import time
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROYECTO_DIR = Path(__file__).resolve().parent.parent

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
        env_file=PROYECTO_DIR / ".env",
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
