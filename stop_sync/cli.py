"""Línea de comandos: ``python -m stop_sync <comando>``.

Cada comando equivale a un botón del StopServer; ``servicio`` es el timer automático.
"""

import argparse
import logging
import signal
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from stop_sync import __version__, parametros, registro
from stop_sync.afip.wscpe import Wscpe
from stop_sync.config import ConfigViva, Settings
from stop_sync.db.mysql import MySQL, RegistroStopMySQL
from stop_sync.db.oracle import Oracle
from stop_sync.planificador import Estado, Planificador
from stop_sync.sincronizador import Sincronizador
from stop_sync.stop.cliente import ClienteStop

logger = logging.getLogger("stop_sync")


@contextmanager
def sincronizador(settings: Settings) -> Iterator[Sincronizador]:
    mysql = MySQL(settings)
    oracle = Oracle(settings)
    stop = ClienteStop(
        settings,
        RegistroStopMySQL(mysql, settings.stop_guardar_pedidos, settings.stop_guardar_respuestas),
    )
    try:
        yield Sincronizador(settings, mysql, oracle, stop, Wscpe(settings))
    finally:
        mysql.cerrar()
        oracle.cerrar()


def _servicio(settings: Settings, _: argparse.Namespace) -> int:
    # Los cambios hechos en Parámetros (el .env) se toman sin reiniciar el servicio.
    config = ConfigViva()

    def ciclo() -> dict[str, str]:
        # Conexiones nuevas en cada ciclo: entre ciclos pasan 20 minutos.
        with sincronizador(config.actual) as s:
            return s.ciclo()

    def releer() -> None:
        if config.recargar():
            s = config.actual
            planificador.configurar(
                s.hora_inicio, s.hora_fin, s.intervalo_minutos, activo=s.auto_update
            )

    planificador = Planificador(
        ciclo,
        Estado(settings.data_path / "estado.json"),
        settings.hora_inicio,
        settings.hora_fin,
        settings.intervalo_minutos,
        antes_de_cada_vuelta=releer,
    )
    planificador.configurar(
        settings.hora_inicio, settings.hora_fin, settings.intervalo_minutos, settings.auto_update
    )
    if not settings.auto_update:
        logger.warning("AUTO_UPDATE=false: el servicio queda en pausa hasta que se active")

    def detener(*_: object) -> None:
        planificador.detener.set()

    signal.signal(signal.SIGINT, detener)
    signal.signal(signal.SIGTERM, detener)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, detener)
    planificador.correr()
    return 0


def _tarea(metodo: Callable[[Sincronizador], object]) -> Callable[..., int]:
    def correr(settings: Settings, _: argparse.Namespace) -> int:
        with sincronizador(settings) as s:
            resultado = metodo(s)
        print(resultado)
        return 0

    return correr


def _ciclo(settings: Settings, _: argparse.Namespace) -> int:
    with sincronizador(settings) as s:
        resultado = s.ciclo()
    print(resultado)
    return 0 if all(v == "ok" for v in resultado.values()) else 1


def _cpe(settings: Settings, args: argparse.Namespace) -> int:
    with sincronizador(settings) as s:
        n = s.actualizar_cpes(args.ctg, solo_necesarias=False)
    print(f"CPE actualizadas: {n} de {len(args.ctg)}")
    return 0 if n == len(set(args.ctg)) else 1


def _cpe_archivo(settings: Settings, args: argparse.Namespace) -> int:
    with sincronizador(settings) as s:
        print(f"CPE actualizadas: {s.actualizar_cpes_desde_archivo(Path(args.archivo))}")
    return 0


def _probar(settings: Settings, _: argparse.Namespace) -> int:
    """Prueba cada conexión por separado y muestra qué funciona."""
    pruebas: list[tuple[str, Callable[[], object]]] = [
        (f"{parametros.GRUPOS[grupo]} · {nombre}", prueba)
        for grupo, lista in parametros.pruebas(settings).items()
        for nombre, prueba in lista
    ]
    pruebas.append(
        ("AFIP WSAA (ticket)", lambda: f"vence {Wscpe(settings).wsaa.ticket().expiracion}")
    )
    fallas = 0
    for nombre, prueba in pruebas:
        try:
            print(f"[OK]    {nombre}: {prueba()}")
        except Exception as e:
            fallas += 1
            print(f"[ERROR] {nombre}: {type(e).__name__}: {e}")
    return 1 if fallas else 0


COMANDOS: dict[str, tuple[str, Callable[..., int]]] = {
    "servicio": ("corre el ciclo automático según el horario (para NSSM)", _servicio),
    "ciclo": ("corre un ciclo completo ahora", _ciclo),
    "turnos": (
        "actualiza turnos, egresos y CPE (botón 'Turnos')",
        _tarea(lambda s: s.actualizar_turnos()),
    ),
    "turnos-simples": (
        "actualiza la lista simplificada de turnos",
        _tarea(lambda s: s.actualizar_turnos_simples()),
    ),
    "especies": ("actualiza las especies de STOP", _tarea(lambda s: s.actualizar_especies())),
    "terminales": (
        "actualiza las terminales de STOP",
        _tarea(lambda s: s.actualizar_terminales()),
    ),
    "provincias": (
        "actualiza las provincias de STOP",
        _tarea(lambda s: s.actualizar_provincias()),
    ),
    "localidades": (
        "actualiza las localidades de STOP",
        _tarea(lambda s: s.actualizar_localidades()),
    ),
    "entidades": (
        "copia las entidades de Algoritmo",
        _tarea(lambda s: s.actualizar_entidades()),
    ),
    "contratos": (
        "copia los contratos de Algoritmo",
        _tarea(lambda s: s.actualizar_contratos()),
    ),
    "cpe-pendientes": (
        "consulta en AFIP las CPE pendientes",
        _tarea(lambda s: s.actualizar_cpes_pendientes()),
    ),
    "cpe-egresos": (
        "consulta en AFIP las CPE de los egresos recientes",
        _tarea(lambda s: s.actualizar_cpes_egresos()),
    ),
    "cpe": ("consulta en AFIP las CPE de los CTG indicados", _cpe),
    "cpe-archivo": ("consulta en AFIP las CPE de un archivo (un CTG por línea)", _cpe_archivo),
    "probar": ("prueba las conexiones (MySQL, Oracle, STOP, AFIP)", _probar),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m stop_sync", description=f"Automatización STOP v{__version__}"
    )
    sub = parser.add_subparsers(dest="comando", required=True, metavar="comando")
    for nombre, (ayuda, _) in COMANDOS.items():
        p = sub.add_parser(nombre, help=ayuda, description=ayuda)
        if nombre == "cpe":
            p.add_argument("ctg", nargs="+", type=int)
        elif nombre == "cpe-archivo":
            p.add_argument("archivo")
    args = parser.parse_args(argv)

    settings = Settings()
    registro.configurar(settings.log_path, settings.log_level)
    try:
        return COMANDOS[args.comando][1](settings, args)
    except KeyboardInterrupt:
        return 130
    except Exception:
        logger.exception("el comando '%s' terminó con error", args.comando)
        return 1


if __name__ == "__main__":
    sys.exit(main())
