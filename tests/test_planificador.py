from datetime import datetime, time, timedelta

from stop_sync.planificador import Estado, Planificador, proxima_ejecucion

INICIO = time(7)
FIN = time(22)
VEINTE = timedelta(minutes=20)


def test_dentro_del_horario_cuenta_desde_el_ultimo_ciclo():
    ahora = datetime(2026, 12, 2, 10, 5)
    ultima = datetime(2026, 12, 2, 9, 50)
    assert proxima_ejecucion(ahora, ultima, INICIO, FIN, VEINTE) == datetime(2026, 12, 2, 10, 10)


def test_sin_ciclo_previo_corre_enseguida():
    ahora = datetime(2026, 12, 2, 10, 5)
    assert proxima_ejecucion(ahora, None, INICIO, FIN, VEINTE) <= ahora


def test_antes_del_horario_espera_a_la_hora_de_inicio():
    ahora = datetime(2026, 12, 2, 5, 0)
    ultima = datetime(2026, 12, 1, 21, 50)
    assert proxima_ejecucion(ahora, ultima, INICIO, FIN, VEINTE) == datetime(2026, 12, 2, 7, 0)


def test_despues_del_horario_espera_a_manana():
    ahora = datetime(2026, 12, 2, 23, 0)
    ultima = datetime(2026, 12, 2, 21, 50)
    assert proxima_ejecucion(ahora, ultima, INICIO, FIN, VEINTE) == datetime(2026, 12, 3, 7, 0)


def test_a_las_siete_corre_el_primer_ciclo_del_dia():
    ahora = datetime(2026, 12, 2, 7, 0, 5)
    ultima = datetime(2026, 12, 1, 21, 50)
    assert proxima_ejecucion(ahora, ultima, INICIO, FIN, VEINTE) <= ahora


class Reloj:
    def __init__(self, ahora: datetime) -> None:
        self.ahora = ahora

    def __call__(self) -> datetime:
        return self.ahora


def test_paso_guarda_el_comienzo_aunque_el_ciclo_falle(tmp_path):
    reloj = Reloj(datetime(2026, 12, 2, 10, 0))
    estado = Estado(tmp_path / "estado.json")
    llamadas = []

    def ciclo():
        llamadas.append(reloj.ahora)
        reloj.ahora += timedelta(minutes=3)
        raise RuntimeError("falla")

    p = Planificador(ciclo, estado, INICIO, FIN, 20, reloj=reloj)
    assert p.paso() is True
    assert estado.ultima() == datetime(2026, 12, 2, 10, 0)
    assert p.paso() is False  # 10:03, el próximo es 10:20
    reloj.ahora = datetime(2026, 12, 2, 10, 20)
    assert p.paso() is True
    assert len(llamadas) == 2


def test_estado_inexistente_o_corrupto(tmp_path):
    ruta = tmp_path / "estado.json"
    assert Estado(ruta).ultima() is None
    ruta.write_text("{no es json", encoding="utf-8")
    assert Estado(ruta).ultima() is None


def test_configurar_en_caliente_y_pausa(tmp_path):
    reloj = Reloj(datetime(2026, 12, 2, 10, 0))
    llamadas = []
    p = Planificador(lambda: llamadas.append(1), Estado(tmp_path / "e.json"), INICIO, FIN, 20,
                     reloj=reloj)  # fmt: skip
    p.configurar(INICIO, FIN, 20, activo=False)
    assert p.paso() is False  # en pausa (AUTO_UPDATE=false) no corre
    p.configurar(INICIO, FIN, 5, activo=True)
    assert p.paso() is True
    reloj.ahora += timedelta(minutes=5)
    assert p.paso() is True  # el intervalo nuevo ya rige
    assert len(llamadas) == 2
