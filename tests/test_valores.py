from datetime import datetime
from decimal import Decimal

from stop_sync.valores import a_entero, decimal_, fecha_iso, si_no, solo_digitos, texto


def test_a_entero_tolera_decimales_textos_y_nulos():
    assert a_entero(320) == 320
    assert a_entero(31560.0) == 31560
    assert a_entero(Decimal("320.00")) == 320
    assert a_entero("78499669") == 78499669
    assert a_entero("320.00") == 320
    assert a_entero(None) == 0
    assert a_entero("") == 0
    assert a_entero("abc") == 0


def test_texto_quita_espacios_y_comillas():
    assert texto({"a": '  "X" '}, "a") == "X"
    assert texto({"a": None}, "a") == ""
    assert texto({}, "a") == ""


def test_si_no_y_decimal():
    assert si_no({"a": "S"}, "a") is True
    assert si_no({"a": "N"}, "a") is False
    assert si_no({}, "a") is False
    assert decimal_({"lat": -33.78}, "lat") == -33.78
    assert decimal_({"lat": None}, "lat") == 0.0


def test_fecha_iso():
    assert fecha_iso({"f": "2019-10-28T19:47:16"}, "f") == datetime(2019, 10, 28, 19, 47, 16)
    assert fecha_iso({"f": None}, "f") is None
    assert fecha_iso({"f": "no es fecha"}, "f") is None


def test_solo_digitos_como_process_cuit():
    assert solo_digitos("30-12345678-9") == 30123456789
    assert solo_digitos("") == 0
