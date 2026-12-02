"""Configuración de logs: consola + archivo diario en LOG_DIR (se guardan 60 días)."""

import logging
import logging.handlers
from pathlib import Path


def configurar(carpeta: Path, nivel: str = "INFO") -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    formato = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    archivo = logging.handlers.TimedRotatingFileHandler(
        carpeta / "stop_sync.log", when="midnight", backupCount=60, encoding="utf-8"
    )
    archivo.setFormatter(formato)
    consola = logging.StreamHandler()
    consola.setFormatter(formato)
    raiz = logging.getLogger()
    raiz.handlers[:] = [archivo, consola]
    raiz.setLevel(nivel.upper())
    # zeep es muy verboso en DEBUG/INFO.
    logging.getLogger("zeep").setLevel(logging.WARNING)
