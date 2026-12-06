import pytest

from conftest import libreria
from montage_sonidos.escucha import identificar_cargadas, planificar
from montage_sonidos.indice import abrir_indice, indexar


@pytest.fixture
def con(tmp_path):
    col = tmp_path / "col"
    col.mkdir()
    # respaldo: en su ranura 1 (banco 2) estaba libA; SX Lost usa la ranura 8, que no se identifica
    (col / "resp.X7A").write_bytes(libreria(
        [("SX Jump", [(2, 1)]), ("Dark Mini", []), ("SX Lost", [(9, 1)])],
        wfs=((0x20001, "a", 2**20),), grupo=0x3F2))
    (col / "libA.X7L").write_bytes(libreria([("WO Piano", [(1, 1)]), ("WO Bajo", [])], wfs=((0x10001, "a", 2**20),)))
    (col / "libB.X7L").write_bytes(libreria([("Otro Piano", [(1, 1)])], wfs=((0x10001, "otra", 3 * 2**20),)))
    c = abrir_indice(tmp_path / "i.sqlite")
    indexar(c, sorted(col.iterdir()))
    return c


def _perf(con, nombre):
    return con.execute("SELECT id FROM performances WHERE nombre=?", (nombre,)).fetchone()["id"]


def _archivo(con, nombre):
    return con.execute("SELECT id FROM archivos WHERE nombre=?", (nombre,)).fetchone()["id"]


def test_identificar_cargadas_por_nombre_del_primer_sonido(con):
    r = identificar_cargadas(con, {1: "Otro Piano", 3: "WO Piano", 5: "Desconocido"})
    assert r == {1: [_archivo(con, "libB.X7L")], 3: [_archivo(con, "libA.X7L")], 5: []}


def test_identificar_no_usa_el_segundo_sonido(con):
    assert identificar_cargadas(con, {1: "WO Bajo"}) == {1: []}


def test_libreria_cargada_en_otra_ranura_se_redirige(con):
    p = planificar(con, _perf(con, "WO Piano"), {3: [_archivo(con, "libA.X7L")]})
    assert p.bancos == {1: 4}
    assert p.avisos == []


def test_libreria_no_cargada_avisa(con):
    p = planificar(con, _perf(con, "WO Piano"), {1: [_archivo(con, "libB.X7L")]})
    assert p.bancos == {}
    assert len(p.avisos) == 1 and "libA.X7L" in p.avisos[0] and "no está cargada" in p.avisos[0]


def test_copia_identica_cuenta_como_cargada(tmp_path, con):
    col = tmp_path / "col"
    (col / "copia.X7L").write_bytes((col / "libA.X7L").read_bytes())
    indexar(con, sorted(col.iterdir()))
    p = planificar(con, _perf(con, "WO Piano"), {2: [_archivo(con, "copia.X7L")]})
    assert p.bancos == {1: 3} and p.avisos == []


def test_respaldo_sigue_a_la_libreria_a_su_ranura_actual(con):
    p = planificar(con, _perf(con, "SX Jump"), {3: [_archivo(con, "libA.X7L")]})
    assert p.bancos == {2: 4}
    assert p.avisos == []


def test_respaldo_con_libreria_ya_no_cargada_avisa(con):
    p = planificar(con, _perf(con, "SX Jump"), {})
    assert p.bancos == {}
    assert len(p.avisos) == 1 and "libA.X7L" in p.avisos[0]


def test_respaldo_con_ranura_no_identificada_avisa(con):
    p = planificar(con, _perf(con, "SX Lost"), {1: [_archivo(con, "libA.X7L")]})
    assert p.bancos == {}
    assert len(p.avisos) == 1 and "ranura 8" in p.avisos[0]


def test_solo_fabrica_sin_avisos(con):
    p = planificar(con, _perf(con, "Dark Mini"), {})
    assert p.bancos == {} and p.avisos == []
    assert p.nombre == "Dark Mini" and p.ruta.endswith("resp.X7A")


def test_mensajes_lee_la_performance_del_archivo_y_la_traduce(con):
    from montage_sonidos.escucha import mensajes
    from montage_sonidos.midi_traductor import NoSoportado
    p = planificar(con, _perf(con, "Dark Mini"), {})
    with pytest.raises(NoSoportado, match="más corta"):     # carga sintética de 3 bytes
        mensajes(p)


def test_catalogo_prepara_escucha_con_las_ranuras_del_teclado(tmp_path, con):
    from montage_sonidos.config import Config
    from montage_sonidos.consultas import Catalogo
    c = Catalogo(Config(carpetas=[], ruta_indice=str(tmp_path / "i.sqlite")))
    with pytest.raises(Exception, match="más corta"):
        c.preparar_escucha(_perf(con, "WO Piano"), {2: "WO Piano"})
    plan = c.plan_escucha(_perf(con, "WO Piano"), {2: "WO Piano"})
    assert plan.bancos == {1: 3} and plan.avisos == []


def test_catalogo_usa_los_nombres_para_librerias_del_respaldo(tmp_path, con_respaldo):
    from montage_sonidos.config import Config
    from montage_sonidos.consultas import Catalogo
    c = Catalogo(Config(carpetas=[], ruta_indice=str(tmp_path / "j.sqlite")))
    plan = c.plan_escucha(_perf(con_respaldo, "SX Jump"), {4: ["Glory", "Lib1 B"]})
    assert plan.bancos == {2: 5}


@pytest.fixture
def con_respaldo(tmp_path):
    """Respaldo cuyas librerías no están en el PC: solo sus sonidos, con ids por banco MIDI
    (0x3F2800 = banco 28 = ranura 1; 0x3F2D00 = ranura 2)."""
    col = tmp_path / "col2"
    col.mkdir()
    (col / "resp.X7A").write_bytes(libreria(
        [("SX Jump", [(2, 1)], 0x3F2000), ("SX Glory", [(3, 1)], 0x3F2001),
         ("Glory", [], 0x3F2800), ("Lib1 B", [], 0x3F2801),
         ("Glory", [], 0x3F2D00), ("Lib2 B", [], 0x3F2D01)], wfs=(), grupo=0x3F2))
    c = abrir_indice(tmp_path / "j.sqlite")
    indexar(c, sorted(col.iterdir()))
    return c


def test_respaldo_reconoce_la_libreria_por_sus_sonidos(con_respaldo):
    c = con_respaldo
    p = planificar(c, _perf(c, "SX Jump"), {}, {2: ["Glory", "Lib2 B"], 4: ["Glory", "Lib1 B"]})
    assert p.bancos == {2: 5} and p.avisos == []
    p = planificar(c, _perf(c, "SX Glory"), {}, {2: ["Glory", "Lib2 B"], 4: ["Glory", "Lib1 B"]})
    assert p.bancos == {} and p.avisos == []          # sigue en la ranura 2


def test_respaldo_libreria_de_otra_ranura_no_cargada(con_respaldo):
    c = con_respaldo
    p = planificar(c, _perf(c, "SX Jump"), {}, {2: ["Glory", "Lib2 B"]})
    assert p.bancos == {}
    assert len(p.avisos) == 1 and "ranura 1 del respaldo" in p.avisos[0] and "«Glory»" in p.avisos[0]


def test_identificar_cargadas_compara_los_primeros_nombres(con):
    assert identificar_cargadas(con, {1: ["WO Piano", "WO Bajo"], 2: ["WO Piano", "Otro"]}) == \
        {1: [_archivo(con, "libA.X7L")], 2: []}
