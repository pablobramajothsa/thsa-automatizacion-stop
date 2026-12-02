"""Conversión tolerante de valores que llegan de los servicios (JSON de STOP, SOAP de AFIP).

Replica el criterio del sistema anterior: un dato que falta o no se puede convertir queda en
0, cadena vacía o "fecha vacía", en lugar de cortar la sincronización.
"""

from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

# Hora argentina (sin horario de verano).
ARGENTINA = timezone(timedelta(hours=-3))

# Fecha 0 de Delphi (TDateTime = 0). Es lo que guardaba el StopServer cuando un dato no venía.
FECHA_DELPHI = datetime(1899, 12, 30)


def texto(datos: Mapping[str, Any], clave: str) -> str:
    valor = datos.get(clave)
    if valor is None:
        return ""
    return str(valor).strip().replace('"', "")


def entero(datos: Mapping[str, Any], clave: str) -> int:
    return a_entero(datos.get(clave))


def a_entero(valor: Any) -> int:
    """Entero a partir de int, float, Decimal o texto ("320.00" -> 320). Si no se puede, 0."""
    if valor is None or isinstance(valor, bool):
        return int(valor or 0)
    if isinstance(valor, int):
        return valor
    if isinstance(valor, float | Decimal):
        return int(valor)
    try:
        return int(Decimal(str(valor).strip()))
    except (ArithmeticError, ValueError):
        return 0


def decimal_(datos: Mapping[str, Any], clave: str) -> float:
    valor = datos.get(clave)
    if valor is None:
        return 0.0
    try:
        return float(valor)
    except (TypeError, ValueError):
        return 0.0


def si_no(datos: Mapping[str, Any], clave: str) -> bool:
    """True si el valor es "S"; cualquier otra cosa es False."""
    return datos.get(clave) == "S"


def fecha_iso(datos: Mapping[str, Any], clave: str) -> datetime | None:
    """Fecha ISO 8601 ("2019-10-28T19:47:16"). None si falta o es inválida."""
    valor = datos.get(clave)
    if not valor:
        return None
    try:
        return datetime.fromisoformat(str(valor))
    except ValueError:
        return None


def solo_digitos(texto_: str) -> int:
    """Número formado por los dígitos del texto: "30-12345678-9" -> 30123456789 (ProcessCuit)."""
    digitos = "".join(c for c in texto_ if c.isdigit())
    return int(digitos) if digitos else 0
