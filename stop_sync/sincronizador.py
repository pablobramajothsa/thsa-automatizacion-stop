"""Tareas de sincronización (equivalen a los botones y al timer del StopServer).

Ciclo automático (cada INTERVALO_MINUTOS dentro del horario):

1. **Turnos**: baja de STOP los cupos activos (hoy-2 a hoy+5), borra los que ya no vienen,
   guarda el resto en ``logistica.stop``, trae de Algoritmo los egresos de esos cupos (y de
   los "turnos sin CTG" cargados a mano en ``stopPending``) y consulta en AFIP las CPE de
   sus CTG.
2. **Entidades** y **contratos** de Algoritmo -> ``logistica.entities`` / ``contracts``.
3. **CPE pendientes**: CTG de cartas de porte sin descargar en Algoritmo, CTG de ``stop`` y
   ``williamsDischarge_v9`` que todavía no tienen CPE, y CTG de egresos recientes.

Las listas maestras de STOP (especies, terminales, provincias, localidades) y los turnos
simples se actualizan solo a pedido, como en el sistema anterior.
"""

import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

from stop_sync.afip.wsaa import WsaaError
from stop_sync.afip.wscpe import ConsultorCpe
from stop_sync.config import Settings
from stop_sync.db.sql import en_tandas
from stop_sync.stop.modelos import Especie, Localidad, Provincia, Terminal, Turno, TurnoSimple
from stop_sync.valores import FECHA_DELPHI, a_entero, solo_digitos

logger = logging.getLogger("stop_sync.sincronizador")

TANDA_ORACLE = 900


class BaseLogistica(Protocol):
    def ejecutar(
        self,
        archivo: str,
        binds: Mapping[str, Any] | None = None,
        listas: Mapping[str, Sequence[Any]] | None = None,
    ) -> int: ...

    def consultar(
        self,
        archivo: str,
        binds: Mapping[str, Any] | None = None,
        listas: Mapping[str, Sequence[Any]] | None = None,
    ) -> list[dict[str, Any]]: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...


class BaseAlgoritmo(Protocol):
    def consultar(
        self,
        archivo: str,
        binds: Mapping[str, Any] | None = None,
        listas: Mapping[str, Sequence[Any]] | None = None,
    ) -> list[dict[str, Any]]: ...


class FuenteStop(Protocol):
    def especies(self) -> list[Especie]: ...
    def terminales(self) -> list[Terminal]: ...
    def provincias(self) -> list[Provincia]: ...
    def localidades(self) -> list[Localidad]: ...
    def turnos(self, desde: date, hasta: date) -> list[Turno]: ...
    def turnos_simples(self, desde: date, hasta: date) -> list[TurnoSimple]: ...


def _s(valor: Any) -> str:
    """Como AsString de Delphi: NULL -> cadena vacía."""
    return "" if valor is None else str(valor)


class Sincronizador:
    def __init__(
        self,
        settings: Settings,
        logistica: BaseLogistica,
        algoritmo: BaseAlgoritmo,
        stop: FuenteStop,
        cpe: ConsultorCpe,
        reloj: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._settings = settings
        self._logistica = logistica
        self._algoritmo = algoritmo
        self._stop = stop
        self._cpe = cpe
        self._reloj = reloj

    # ------------------------------------------------------------------ ciclo
    def ciclo(self) -> dict[str, str]:
        """Una pasada completa del timer. Una tarea que falla no frena a las demás."""
        tareas: list[tuple[str, Callable[[], object]]] = [
            ("turnos", lambda: self.actualizar_turnos(con_cpes_pendientes=False)),
            ("entidades", self.actualizar_entidades),
            ("contratos", self.actualizar_contratos),
            ("cpe_pendientes", self.actualizar_cpes_pendientes),
        ]
        resultado: dict[str, str] = {}
        for nombre, tarea in tareas:
            try:
                tarea()
                resultado[nombre] = "ok"
            except Exception:
                logger.exception("falló la tarea '%s'", nombre)
                self._logistica.rollback()
                resultado[nombre] = "error"
        return resultado

    # ------------------------------------------------------------------ utilidades
    def _ahora(self) -> datetime:
        return self._reloj().replace(microsecond=0)

    def _ventana(self) -> tuple[date, date]:
        hoy = self._reloj().date()
        s = self._settings
        return hoy - timedelta(days=s.stop_dias_atras), hoy + timedelta(days=s.stop_dias_adelante)

    def _fechas_vacias(self, parametros: dict[str, Any]) -> dict[str, Any]:
        """Reemplaza las fechas faltantes según FECHA_VACIA (en los parámetros, solo las
        fechas pueden quedar en None)."""
        if self._settings.fecha_vacia == "null":
            return parametros
        return {k: (FECHA_DELPHI if v is None else v) for k, v in parametros.items()}

    def _guardar(self, archivo: str, filas: Iterable[dict[str, Any]]) -> int:
        cantidad = 0
        for parametros in filas:
            self._logistica.ejecutar(archivo, self._fechas_vacias(parametros))
            cantidad += 1
        self._logistica.commit()
        return cantidad

    # ------------------------------------------------------------------ listas de STOP
    def actualizar_especies(self) -> int:
        n = self._guardar("InsertSpecies.sql", (e.parametros() for e in self._stop.especies()))
        logger.info("especies actualizadas: %d", n)
        return n

    def actualizar_terminales(self) -> int:
        n = self._guardar("InsertTerminal.sql", (t.parametros() for t in self._stop.terminales()))
        logger.info("terminales actualizadas: %d", n)
        return n

    def actualizar_provincias(self) -> int:
        n = self._guardar("InsertState.sql", (p.parametros() for p in self._stop.provincias()))
        logger.info("provincias actualizadas: %d", n)
        return n

    def actualizar_localidades(self) -> int:
        n = self._guardar(
            "InsertCounty.sql", (loc.parametros() for loc in self._stop.localidades())
        )
        logger.info("localidades actualizadas: %d", n)
        return n

    # ------------------------------------------------------------------ turnos
    def actualizar_turnos_simples(self) -> int:
        turnos = self._stop.turnos_simples(*self._ventana())
        if not turnos:
            logger.info("STOP no devolvió turnos simples")
            return 0
        ahora = self._ahora()
        self._logistica.ejecutar(
            "DeleteMissingSimpleTurn.sql", listas={"ids": [t.id for t in turnos]}
        )
        n = self._guardar("InsertSimpleTurn.sql", (t.parametros(ahora) for t in turnos))
        logger.info("turnos simples actualizados: %d", n)
        self.actualizar_cpes(t.ctg for t in turnos)
        return n

    def actualizar_turnos(self, con_cpes_pendientes: bool = True) -> int:
        turnos = self._stop.turnos(*self._ventana())
        if not turnos:
            logger.info("STOP no devolvió turnos")
            return 0
        ahora = self._ahora()
        ids = [t.id for t in turnos]
        self._logistica.ejecutar("DeleteMissingTurn.sql", listas={"ids": ids})
        n = self._guardar("InsertTurn.sql", (t.parametros(ahora) for t in turnos))
        logger.info("turnos actualizados: %d", n)

        # Los "turnos sin CTG" cargados a mano también se buscan en los egresos.
        pendientes = [_s(f["id"]) for f in self._logistica.consultar("SelectPendingTurns.sql")]
        self.actualizar_egresos(
            [i.upper() for i in ids + pendientes], [str(t.ctg) for t in turnos if t.ctg]
        )
        self.actualizar_cpes(t.ctg for t in turnos)
        if con_cpes_pendientes:
            self.actualizar_cpes_pendientes()
        return n

    # ------------------------------------------------------------------ Algoritmo
    def actualizar_egresos(self, turnos: Sequence[str], ctgs: Sequence[str]) -> int:
        """Egresos de Algoritmo de los cupos/CTG recibidos y de los cupos descargados que
        siguen en la base."""
        n = self._guardar("InsertDischarge.sql", map(_egreso, self._egresos(turnos, ctgs)))

        descargados = self._logistica.consultar("SelectDischargedTurns.sql")
        turnos_base = [_s(f["id"]) for f in descargados]
        ctgs_base = [str(a_entero(f["ctg"])) for f in descargados if a_entero(f["ctg"])]
        n += self._guardar(
            "InsertDischarge.sql", map(_egreso, self._egresos(turnos_base, ctgs_base))
        )
        logger.info("egresos actualizados: %d", n)
        return n

    def _egresos(self, turnos: Sequence[str], ctgs: Sequence[str]) -> list[dict[str, Any]]:
        encontrados: dict[tuple[Any, Any], dict[str, Any]] = {}
        consultas = [{"turnos": t, "ctgs": []} for t in en_tandas(list(turnos), TANDA_ORACLE)]
        consultas += [{"turnos": [], "ctgs": c} for c in en_tandas(list(ctgs), TANDA_ORACLE)]
        for listas in consultas:
            for fila in self._algoritmo.consultar("SelectEgresosAlg.sql", listas=listas):
                encontrados[(fila["point"], fila["number"])] = fila
        return list(encontrados.values())

    def actualizar_entidades(self) -> int:
        filas = self._algoritmo.consultar("SelectEntitiesAlg.sql")
        n = self._guardar(
            "InsertEntity.sql",
            (
                {
                    "codigo": _s(f["codigo"]),
                    "nombre": _s(f["nombre"]),
                    "cuit": _s(f["cuit"]),
                    "nombre_fantasia": _s(f["nombre_fantasia"]),
                    "processedCuit": solo_digitos(_s(f["cuit"])),
                    "inactive": bool(a_entero(f["inactiva"])),
                }
                for f in filas
            ),
        )
        logger.info("entidades actualizadas: %d", n)
        return n

    def actualizar_contratos(self) -> int:
        validos = []
        for f in self._algoritmo.consultar("SelectContractsAlg.sql"):
            try:
                validos.append(_contrato(f))
            except ValueError:
                logger.warning("contrato con datos no numéricos, se omite: %r", f.get("id"))
        n = self._guardar("InsertContract.sql", validos)
        logger.info("contratos actualizados: %d", n)
        return n

    # ------------------------------------------------------------------ CPE (AFIP)
    def cpe_necesaria(self, ctg: int) -> bool:
        filas = self._logistica.consultar("IsCpeNeeded.sql", {"ctg": ctg})
        return not filas or a_entero(filas[0]["cantidad"]) == 0

    def actualizar_cpe(self, ctg: int) -> bool:
        """Consulta la CPE en AFIP y la guarda. Un error de un CTG se loguea y no corta."""
        try:
            parametros = self._cpe.consultar(ctg)
            self._logistica.ejecutar("InsertCPE.sql", self._fechas_vacias(parametros))
            self._logistica.commit()
            return True
        except WsaaError:
            raise
        except Exception as e:
            logger.warning("no se pudo actualizar la CPE %d: %s", ctg, e)
            self._logistica.rollback()
            return False

    def actualizar_cpes(
        self,
        ctgs: Iterable[int],
        solo_necesarias: bool = True,
        vistos: set[int] | None = None,
    ) -> int:
        vistos = set() if vistos is None else vistos
        actualizadas = 0
        for ctg in ctgs:
            ctg = a_entero(ctg)
            if ctg <= 0 or ctg in vistos:
                continue
            vistos.add(ctg)
            if solo_necesarias and not self.cpe_necesaria(ctg):
                continue
            actualizadas += self.actualizar_cpe(ctg)
        return actualizadas

    def actualizar_cpes_pendientes(self) -> int:
        dias = {"dias": self._settings.dias_cpe}
        vistos: set[int] = set()

        cartas = self._algoritmo.consultar("SelectCartasPortePendientesAlg.sql", dias)
        n = self.actualizar_cpes((f["ctg"] for f in cartas), vistos=vistos)

        faltantes = self._logistica.consultar("SelectMissingCTG.sql")
        n += self.actualizar_cpes(
            (f["ctg"] for f in faltantes), solo_necesarias=False, vistos=vistos
        )

        n += self.actualizar_cpes_egresos(vistos)
        logger.info("CPE pendientes actualizadas: %d", n)
        return n

    def actualizar_cpes_egresos(self, vistos: set[int] | None = None) -> int:
        """CPE de los egresos de los últimos DIAS_CPE días (botón "CPS Alg" del anterior)."""
        filas = self._algoritmo.consultar(
            "SelectMissingCTG_Egresos.sql", {"dias": self._settings.dias_cpe}
        )
        return self.actualizar_cpes((f["ctg"] for f in filas), vistos=vistos)

    def actualizar_cpes_desde_archivo(self, ruta: Path) -> int:
        """Un CTG por línea; se consultan todos aunque ya estén en la base."""
        ctgs = [a_entero(linea) for linea in ruta.read_text(encoding="utf-8").splitlines()]
        n = self.actualizar_cpes(ctgs, solo_necesarias=False)
        logger.info("CPE actualizadas desde %s: %d", ruta.name, n)
        return n


def _egreso(f: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "point": a_entero(f["point"]),
        "number": a_entero(f["number"]),
        "type": _s(f["type"])[:1],
        "turn": _s(f["turn"]),
        "species": _s(f["species"]),
        "season": _s(f["season"]),
        "transporter": _s(f["transporter"]),
        "transport": _s(f["transport"]),
        "domain": _s(f["domain"]),
        "trailerDomain": _s(f["trailerdomain"]),
        "plant": a_entero(f["plant"]),
        "client": _s(f["client"]),
        "origin": _s(f["origin"]),
        "destination": _s(f["destination"]),
        "distance": a_entero(f["distance"]),
        "tare": a_entero(f["tare"]),
        "grossWeight": a_entero(f["grossweight"]),
        "netWeight": a_entero(f["netweight"]),
        "field": a_entero(f["field"]),
        "receiver": _s(f["receiver"]),
        "runner": _s(f["runner"]),
        "deliverer": _s(f["deliverer"]),
        "contract": a_entero(f["contract"]),
        "ctg": a_entero(f["ctg"]),
    }


def _contrato(f: Mapping[str, Any]) -> dict[str, Any]:
    """Como el StrToInt del anterior: si un código no es numérico, ValueError."""
    return {
        "id": int(_s(f["id"])),
        "cnt_fecha": _s(f["cnt_fecha"]),
        "cnt_comprador": int(_s(f["cnt_comprador"])),
        "cnt_corredor": int(_s(f["cnt_corredor"])),
        "cnt_entregador": int(_s(f["cnt_entregador"])),
        "cnt_vendedor": int(_s(f["cnt_vendedor"])),
        "cnt_especie": _s(f["cnt_especie"]),
        "cnt_cosecha": _s(f["cnt_cosecha"]),
        "cnt_procedencia": int(_s(f["cnt_procedencia"])),
        "cnt_prcNombre": _s(f["cnt_prcnombre"]),
        "cnt_destino": int(_s(f["cnt_destino"])),
        "cnt_dstNombre": _s(f["cnt_dstnombre"]),
    }
