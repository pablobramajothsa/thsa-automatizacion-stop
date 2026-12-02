"""Registros que devuelve la API de STOP y su conversión a parámetros SQL.

Cada clase sabe leerse del JSON de STOP (``desde_json``) y armar los parámetros con nombre
que usan los SQL de ``stop_sync/sql/mysql`` (``parametros``). Los nombres de los campos JSON
son los del servicio de la SSTA; los de los parámetros, los de las tablas de ``logistica``.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from stop_sync.valores import decimal_, entero, fecha_iso, si_no, texto

Json = Mapping[str, Any]


@dataclass(frozen=True)
class Especie:
    id: int
    nombre: str

    @classmethod
    def desde_json(cls, d: Json) -> "Especie":
        return cls(id=entero(d, "codGrano"), nombre=texto(d, "especie"))

    def parametros(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.nombre}


@dataclass(frozen=True)
class Terminal:
    id: int
    cuit: str
    nombre: str
    codigo: str
    descripcion: str
    localidad: int
    provincia: int
    zona: int
    zona_descripcion: str

    @classmethod
    def desde_json(cls, d: Json) -> "Terminal":
        return cls(
            id=entero(d, "idTerminal"),
            cuit=texto(d, "idCuit"),
            nombre=texto(d, "razonSocial"),
            codigo=texto(d, "codigo"),
            descripcion=texto(d, "descripcion"),
            localidad=entero(d, "codLocalidad"),
            provincia=entero(d, "codProvincia"),
            zona=entero(d, "zona"),
            zona_descripcion=texto(d, "zonaDescripcion"),
        )

    def parametros(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "cuit": self.cuit,
            "name": self.nombre,
            "code": self.codigo,
            "description": self.descripcion,
            "county": self.localidad,
            "state": self.provincia,
            "zone": self.zona,
            "zoneDescription": self.zona_descripcion,
        }


@dataclass(frozen=True)
class Provincia:
    id: int
    nombre: str

    @classmethod
    def desde_json(cls, d: Json) -> "Provincia":
        return cls(id=entero(d, "codProvincia"), nombre=texto(d, "provincia"))

    def parametros(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.nombre}


@dataclass(frozen=True)
class Localidad:
    id: int
    nombre: str
    latitud: float
    longitud: float
    provincia: int

    @classmethod
    def desde_json(cls, d: Json) -> "Localidad":
        return cls(
            id=entero(d, "codLocalidad"),
            nombre=texto(d, "localidad"),
            latitud=decimal_(d, "latitud"),
            longitud=decimal_(d, "longitud"),
            provincia=entero(d, "codProvincia"),
        )

    def parametros(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.nombre,
            "longitude": self.longitud,
            "latitude": self.latitud,
            "state": self.provincia,
        }


@dataclass(frozen=True)
class TurnoSimple:
    """Un cupo de ``misturnosactivossimple`` (tabla ``logistica.stopSimple``)."""

    id: str
    fecha: datetime | None
    turno: str
    turno_detalle: str
    especie: int
    terminal: int
    localidad: int
    ctg: int
    carta_porte: int
    estado: int
    estado_planta: int
    estado_planta_nombre: str
    activado: datetime | None
    arribado: datetime | None
    descargado: datetime | None
    cosecha: str
    renspa: int
    establecimiento_origen: int
    contrato: int
    planta_ruca: int
    peso_neto: int
    km: int
    horas: int
    dominio: str

    @classmethod
    def desde_json(cls, d: Json) -> "TurnoSimple":
        return cls(
            id=texto(d, "idCupoTerminal"),
            fecha=fecha_iso(d, "fecha"),
            turno=texto(d, "idTurnoDetalle"),
            turno_detalle=texto(d, "turnoDetalle"),
            especie=entero(d, "codGrano"),
            terminal=entero(d, "idTerminal"),
            localidad=entero(d, "codLocalidadDestino"),
            ctg=entero(d, "ctg"),
            # El StopServer leía "cp", que el servicio no envía (siempre quedaba 0).
            carta_porte=entero(d, "cartaPorte") or entero(d, "cp"),
            estado=entero(d, "idCupoEstado"),
            estado_planta=entero(d, "idEstadoEnPlanta"),
            estado_planta_nombre=texto(d, "estadoEnPlanta"),
            activado=fecha_iso(d, "fechaActivado"),
            arribado=fecha_iso(d, "fechaArribado"),
            descargado=fecha_iso(d, "fechaDescargado"),
            cosecha=texto(d, "cosecha"),
            renspa=entero(d, "renspa"),
            establecimiento_origen=entero(d, "nroEstablecimientoOrigen"),
            contrato=entero(d, "nroContrato"),
            planta_ruca=entero(d, "nroPlantaRuca"),
            peso_neto=entero(d, "pesoNetoEstimado"),
            km=entero(d, "kmRecorrer"),
            horas=entero(d, "cantHorasSalidaCamion"),
            dominio=texto(d, "dominio"),
        )

    def parametros(self, ahora: datetime) -> dict[str, Any]:
        return {
            "id": self.id,
            "currentDate": self.fecha,
            "turn": self.turno,
            "turnDetail": self.turno_detalle,
            "species": self.especie,
            "terminal": self.terminal,
            "county": self.localidad,
            "ctg": self.ctg,
            "cp": self.carta_porte,
            "status": self.estado,
            "ownStatus": self.estado_planta,
            "ownStatusName": self.estado_planta_nombre,
            "activated": self.activado,
            "arrived": self.arribado,
            "unloaded": self.descargado,
            "season": self.cosecha,
            "renspa": self.renspa,
            "originCode": self.establecimiento_origen,
            "contract": self.contrato,
            "rucaPlant": self.planta_ruca,
            "netWeight": self.peso_neto,
            "distance": self.km,
            "hours": self.horas,
            "domain": self.dominio,
            "updated": ahora,
        }


# (columna en logistica.stop, campo con el CUIT en STOP). STOP también informa si cada CUIT
# fue validado por AFIP ("cuit...Afip" = S/N), pero el sistema anterior no lo guardaba.
CUITS_TURNO = (
    ("originCuit", "idCuitOrigen"),
    ("intermediaryCuit", "idCuitIntermediario"),
    ("matCuit", "idCuitMercadoATermino"),
    ("commercialSenderCuit", "idCuitRemComercial"),
    ("runnerVCuit", "idCuitCorredorV"),
    ("runnerCCuit", "idCuitCorredorC"),
    ("commercialRepresentativeCuit", "idCuitRepresentanteEntregador"),
    ("destinationCuit", "idCuitDestino"),
    ("addreseeCuit", "idCuitDestinatario"),
    ("transportRepresentativeCuit", "idCuitIntermediarioFlete"),
    ("transportCuit", "idCuitTransportista"),
    ("chofferCuit", "idCuitChofer"),
)

# (columna en logistica.stop, campo de fecha en STOP)
FECHAS_TURNO = (
    ("date", "fecha"),
    ("ctgDateFrom", "fechaCTG_Desde"),
    ("ctgDateTo", "fechaCTG_Hasta"),
    ("cpDateLoad", "fechaCP_Carga"),
    ("cpDateVoid", "fechaCP_Vto"),
    ("created", "creado"),
    ("modified", "modificado"),
    ("activatedDate", "fechaActivado"),
    ("arrivedDate", "fechaArribado"),
    ("rejectedDate", "fechaRechazado"),
    ("deviatedDateD", "fechaDesviadoD"),
    ("returnDate", "fechaRegresado"),
    ("deviatedDateO", "fechaDesviadoO"),
    ("cancelledDate", "fechaAnulado"),
    ("confirmedDate", "fechaConfirmado"),
    ("unloadedDate", "fechaDescargado"),
    ("reactivatedDate", "fechaReActivado"),
)

# (columna en logistica.stop, campo entero en STOP)
ENTEROS_TURNO = (
    ("turnId", "idCupo"),
    ("status", "idCupoEstado"),
    ("terminal", "idTerminal"),
    ("ctg", "ctg"),
    ("cp", "cartaPorte"),
    ("originCounty", "codLocalidadOrigen"),
    ("destinationCounty", "codLocalidadDestino"),
    ("detailTurnId", "idTurnoDetalle"),
    ("species", "codGrano"),
    ("renspa", "renspa"),
    ("originPlace", "codEstablecimientoOrigen"),
    ("netWeight", "pesoNetoEstimado"),
    ("distance", "kmRecorrer"),
    ("hoursFromTruckStart", "cantHorasSalidaCamion"),
    ("contract", "nroContrato"),
    ("rucaPlantNumber", "nroPlantaRuca"),
    ("ownStatus", "idEstadoPlanta"),
    ("createdBy", "creadoPor"),
    ("modifiedBy", "modificadoPor"),
)


@dataclass(frozen=True)
class Turno:
    """Un cupo completo de ``misturnosactivos`` (tabla ``logistica.stop``)."""

    id: str
    ctg: int
    datos: Mapping[str, Any]

    @classmethod
    def desde_json(cls, d: Json) -> "Turno":
        return cls(id=texto(d, "idCupoTerminal"), ctg=entero(d, "ctg"), datos=dict(d))

    def parametros(self, ahora: datetime) -> dict[str, Any]:
        d = self.datos
        p: dict[str, Any] = {
            "id": self.id,
            "cancelled": si_no(d, "esAnulado"),
            "rejected": si_no(d, "esRechazado"),
            "deviation": si_no(d, "desvio"),
            "season": texto(d, "cosecha"),
            "domain": texto(d, "dominio"),
        }
        p.update({columna: entero(d, campo) for columna, campo in CUITS_TURNO})
        p.update({columna: entero(d, campo) for columna, campo in ENTEROS_TURNO})
        p.update({columna: fecha_iso(d, campo) for columna, campo in FECHAS_TURNO})
        p["creationDate"] = ahora
        p["updated"] = ahora
        return p
