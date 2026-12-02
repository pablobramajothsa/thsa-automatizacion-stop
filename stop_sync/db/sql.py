"""Carga de los archivos SQL y armado seguro de parámetros.

Reglas (para no repetir los problemas del sistema anterior, que armaba el SQL con Format):

* Los valores siempre viajan como binds con nombre (``:nombre``).
* Las listas para ``IN (...)`` se escriben en el SQL como ``{nombre}`` y se expanden a
  ``:nombre_0, :nombre_1, ...``; si la lista está vacía se usa ``NULL``.
* Las líneas que empiezan con ``--`` son comentarios y se quitan antes de ejecutar.
"""

import re
from collections.abc import Mapping, Sequence
from functools import cache
from pathlib import Path
from typing import Any

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"

_NOMBRE_LISTA = re.compile(r"^[a-z][a-z0-9_]*$")
_PARAMETRO = re.compile(r"(?<![:\w]):([A-Za-z_]\w*)")


@cache
def cargar(motor: str, archivo: str) -> str:
    """Texto del SQL sin las líneas de comentario."""
    texto = (SQL_DIR / motor / archivo).read_text(encoding="utf-8")
    lineas = [linea for linea in texto.splitlines() if not linea.lstrip().startswith("--")]
    return "\n".join(lineas).strip()


def expandir_listas(
    sql: str, listas: Mapping[str, Sequence[Any]] | None
) -> tuple[str, dict[str, Any]]:
    binds: dict[str, Any] = {}
    for nombre, valores in (listas or {}).items():
        if not _NOMBRE_LISTA.match(nombre):
            raise ValueError(f"Nombre de lista inválido: {nombre!r}")
        marcador = "{" + nombre + "}"
        if marcador not in sql:
            raise ValueError(f"El SQL no tiene la lista {marcador}")
        if valores:
            nombres = [f"{nombre}_{i}" for i in range(len(valores))]
            binds.update(zip(nombres, valores, strict=True))
            sql = sql.replace(marcador, ", ".join(f":{n}" for n in nombres))
        else:
            sql = sql.replace(marcador, "NULL")
    return sql, binds


def sentencias(sql: str) -> list[str]:
    """Separa un script en sentencias (los SQL del proyecto no tienen ';' dentro de textos)."""
    return [s.strip() for s in re.split(r";\s*(?:\n|$)", sql) if s.strip()]


def a_pyformat(sql: str) -> str:
    """``:nombre`` -> ``%(nombre)s`` (estilo de PyMySQL); escapa los ``%`` literales."""
    return _PARAMETRO.sub(r"%(\1)s", sql.replace("%", "%%"))


def en_tandas(valores: Sequence[Any], tamanio: int) -> list[Sequence[Any]]:
    return [valores[i : i + tamanio] for i in range(0, len(valores), tamanio)]
