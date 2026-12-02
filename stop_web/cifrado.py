"""Cifrado de contraseñas compatible con el StringCrypt.pas del sistema anterior.

Las contraseñas de ``logistica.users`` están guardadas con este algoritmo (XOR con una semilla
de 16 bits + una codificación tipo base64 propia, en little-endian). No es un hash seguro, pero
es lo que hay en la tabla y la comparten otros programas: para validar un login se cifra lo que
escribe el usuario y se compara con lo guardado, igual que CyTT.

La clave **no** está en el código: viene de ``USUARIOS_CLAVE_CIFRADO`` en el .env.
"""

C1 = 52845
C2 = 22719
_MAPA = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
_INDICE = {c: i for i, c in enumerate(_MAPA)}
_CODIFICACION = "cp1252"  # AnsiString de Delphi en Windows en español


def _semilla(clave: int) -> int:
    if not 0 <= clave <= 0xFFFF:
        raise ValueError("La clave de cifrado debe ser un número entre 0 y 65535")
    return clave


def _codificar(datos: bytes) -> str:
    partes = []
    for i in range(0, len(datos), 3):
        trozo = datos[i : i + 3]
        n = int.from_bytes(trozo, "little")
        partes.append("".join(_MAPA[(n >> (6 * j)) % 64] for j in range(len(trozo) + 1)))
    return "".join(partes)


def _decodificar(texto: str) -> bytes:
    datos = bytearray()
    for i in range(0, len(texto), 4):
        trozo = texto[i : i + 4]
        if len(trozo) < 2:
            break
        n = sum(_INDICE.get(c, 0) << (6 * j) for j, c in enumerate(trozo))
        datos += n.to_bytes(4, "little")[: len(trozo) - 1]
    return bytes(datos)


def cifrar(texto: str, clave: int) -> str:
    semilla = _semilla(clave)
    salida = bytearray()
    for byte in texto.encode(_CODIFICACION, errors="replace"):
        cifrado = byte ^ (semilla >> 8)
        salida.append(cifrado)
        semilla = ((cifrado + semilla) * C1 + C2) & 0xFFFF
    return _codificar(bytes(salida))


def descifrar(texto: str, clave: int) -> str:
    semilla = _semilla(clave)
    salida = bytearray()
    for byte in _decodificar(texto):
        salida.append(byte ^ (semilla >> 8))
        semilla = ((byte + semilla) * C1 + C2) & 0xFFFF
    return bytes(salida).decode(_CODIFICACION, errors="replace")
