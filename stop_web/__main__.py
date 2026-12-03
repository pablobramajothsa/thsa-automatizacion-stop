"""Arranca la app web: ``python -m stop_web``."""

import uvicorn

from stop_sync import registro
from stop_sync.config import ConfigViva
from stop_web.app import create_app


def main() -> None:
    config = ConfigViva()  # .env de la carpeta del proyecto; se relee cuando cambia
    settings = config.actual
    registro.configurar(settings.log_path, settings.log_level, nombre="stop_web.log")
    uvicorn.run(
        create_app(config),
        host=settings.web_host,
        port=settings.web_port,
        log_config=None,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
