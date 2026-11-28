import json
import os

import pytest

from conftest import libreria
from montage_sonidos.config import Config
from montage_sonidos.consultas import Catalogo


@pytest.fixture
def cat(tmp_path):
    col = tmp_path / "col"
    col.mkdir()
    (col / "resp.X7A").write_bytes(libreria(
        [("SX Jump", []), ("SX-2 Jump", []), ("Dark Mini   ", []), ("SX Lost", [(9, 1)])],
        wfs=((0x20001, "a", 2**20),), grupo=0x3F2))
    (col / "libA.X7L").write_bytes(libreria([("WO Piano", [(1, 1)])], wfs=((0x10001, "a", 2**20),)))
    (col / "libB.X7L").write_bytes(libreria([("Otro Piano", [(1, 1)])], wfs=((0x10001, "otra", 3 * 2**20),)))
    c = Catalogo(Config(carpetas=[str(col)], prefijo_mis_sonidos="SX", ruta_indice=str(tmp_path / "i.sqlite")))
    c.indexar()
    return c


def _id(cat, nombre):
    return next(s["id"] for s in cat.catalogo(nombre)["sonidos"] if s["nombre"] == nombre)


def test_mis_sonidos_agrupa_por_tema(cat):
    r = cat.mis_sonidos()
    temas = {t["tema"]: t for t in r["temas"]}
    assert list(temas) == ["Jump", "Lost"]
    assert [s["variante"] for s in temas["Jump"]["sonidos"]] == [1, 2]
    assert temas["Lost"]["sonidos"][0]["incompleto"] is True
    assert r["otros_user"] == 1


def test_mis_sonidos_sin_duplicados_entre_respaldos(tmp_path, cat):
    col = tmp_path / "col"
    (col / "MontageUser.X7U").write_bytes(libreria([("SX Jump", [])], wfs=(), grupo=0x3F2))
    cat.indexar()
    jump = next(t for t in cat.mis_sonidos()["temas"] if t["tema"] == "Jump")
    assert [s["nombre"] for s in jump["sonidos"]] == ["SX Jump", "SX-2 Jump"]


def test_mis_sonidos_busqueda(cat):
    assert [t["tema"] for t in cat.mis_sonidos("lost")["temas"]] == ["Lost"]


def test_catalogo_busqueda_sin_mayusculas(cat):
    r = cat.catalogo("dark")
    assert r["total"] == 1 and r["sonidos"][0]["nombre"] == "Dark Mini"


def test_catalogo_respeta_limite(cat):
    r = cat.catalogo("", limite=2)
    assert len(r["sonidos"]) == 2 and r["total"] == 6


def test_catalogo_tamano_de_waveforms(cat):
    piano = next(s for s in cat.catalogo("Otro Piano")["sonidos"])
    assert piano["n_waveforms"] == 1 and piano["mb"] == 3.0


def test_detalle_marca_faltante_con_candidatos(cat):
    d = cat.detalle(_id(cat, "SX Lost"))
    [w] = d["waveforms"]
    assert (w["estado"], w["ranura"], w["banco"], w["numero"]) == ("falta", 8, 9, 1)
    assert w["candidatos"] == ["libB.X7L"]
    assert d["origen"] == "User"


def test_detalle_solo_fabrica(cat):
    d = cat.detalle(_id(cat, "Dark Mini"))
    assert d["waveforms"] == [] and d["solo_fabrica"] is True


def test_detalle_waveform_presente(cat):
    d = cat.detalle(_id(cat, "WO Piano"))
    [w] = d["waveforms"]
    assert (w["estado"], w["nombre"], w["mb"]) == ("en el archivo", "a", 1.0)
    assert d["origen"] == "Archivo .X7L"


def test_archivos_lista_error_y_duplicados(tmp_path, cat):
    col = tmp_path / "col"
    (col / "malo.X7L").write_bytes(b"RIFF" + b"\x00" * 50)
    (col / "copia.X7U").write_bytes((col / "libA.X7L").read_bytes())
    cat.indexar()
    r = cat.archivos()
    malo = next(a for a in r["archivos"] if a["nombre"] == "malo.X7L")
    assert "no es un archivo YSFC" in malo["error"]
    assert ["copia.X7U", "libA.X7L"] in r["duplicados"]
    assert r["ranuras"] == [{"numero_ranura": 1, "nombre_archivo": "libA.X7L", "n_waveforms": 1, "mb": 1.0}]


def test_preparar_indexacion(cat):
    r = cat.preparar_indexacion()
    assert r["archivos"] == 3 and r["mb_nube"] == 0


def test_resultados_son_json(cat):
    pid = _id(cat, "SX Lost")
    for r in (cat.mis_sonidos(), cat.catalogo(), cat.detalle(pid), cat.archivos(), cat.preparar_indexacion(),
              cat.indexar()):
        json.dumps(r)


def test_ranuras_del_ultimo_respaldo_copiado_aunque_su_fecha_sea_vieja(tmp_path):
    import time
    col = tmp_path / "col"
    col.mkdir()
    viejo = col / "viejo.X7A"
    viejo.write_bytes(libreria([("SX A", [])], wfs=((0x20001, "zz", 2**20),), grupo=0x3F2))
    os.utime(viejo, (1_600_000_000, 1_600_000_000))  # 2020
    time.sleep(0.05)
    nuevo = col / "MontageBackup.X7A"  # el teclado lo guarda con fecha 2000-01-01
    nuevo.write_bytes(libreria([("SX A", [])], wfs=((0x20001, "a", 2**20),), grupo=0x3F2))
    os.utime(nuevo, (946_684_800, 946_684_800))
    (col / "libA.X7L").write_bytes(libreria([("L", [])], wfs=((0x10001, "a", 2**20),)))
    c = Catalogo(Config(carpetas=[str(col)], ruta_indice=str(tmp_path / "i.sqlite")))
    c.indexar()
    assert c.archivos()["ranuras"][0]["nombre_archivo"] == "libA.X7L"


def test_mis_sonidos_prefiere_el_respaldo_completo(tmp_path, cat):
    import time
    time.sleep(0.05)
    (tmp_path / "col" / "MontageUser.X7U").write_bytes(libreria([("SX Lost", [(9, 1)])], wfs=(), grupo=0x3F2))
    cat.indexar()
    lost = next(t for t in cat.mis_sonidos()["temas"] if t["tema"] == "Lost")
    assert lost["sonidos"][0]["archivo"] == "resp.X7A"


def test_otros_user_solo_del_ultimo_respaldo(tmp_path, cat):
    import time
    viejo = tmp_path / "col" / "pack2018.X7A"
    viejo.write_bytes(libreria([("Money Wah", []), ("Time Strings", [])], wfs=(), grupo=0x3F2))
    os.utime(viejo, (1_530_000_000, 1_530_000_000))
    time.sleep(0.05)
    nuevo = tmp_path / "col" / "resp2.X7A"  # el último copiado al PC: solo 1 sonido sin prefijo
    nuevo.write_bytes(libreria([("SX Jump", []), ("Dark Mini", [])], wfs=(), grupo=0x3F2))
    cat.indexar()
    assert cat.mis_sonidos()["otros_user"] == 1


def test_indexacion_concurrente_no_falla(tmp_path, cat):
    import threading
    col = tmp_path / "col"
    for i in range(8):
        (col / f"extra{i}.X7L").write_bytes(libreria([(f"Extra {i}", [])]))
    errores, hilos = [], []

    def correr():
        try:
            Catalogo(cat.config).indexar()
        except Exception as e:  # noqa: BLE001
            errores.append(repr(e))
    for _ in range(3):
        hilos.append(threading.Thread(target=correr))
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert errores == []
    assert cat.catalogo("Extra")["total"] == 8
