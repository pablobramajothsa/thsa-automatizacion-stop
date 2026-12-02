"""Detección de turnos en el texto pegado por el usuario (como el memo de StopClient)."""

import re

LARGO_MINIMO = 5
LARGO_MAXIMO = 50

# StopClient separaba por renglones, puntos y comas; acá también por espacios, tabs y ';'
# (los códigos de turno no tienen espacios).
_SEPARADORES = re.compile(r"[\s.,;]+")
_VALIDO = re.compile(r"^[A-Za-z0-9_\-/]+$")


def detectar_turnos(texto: str) -> list[str]:
    """Turnos únicos en el orden en que aparecen; descarta lo que tenga menos de 5 caracteres."""
    vistos: dict[str, None] = {}
    for parte in _SEPARADORES.split(texto or ""):
        if LARGO_MINIMO <= len(parte) <= LARGO_MAXIMO and _VALIDO.match(parte):
            vistos.setdefault(parte, None)
    return list(vistos)
