import os
from pathlib import Path

import pytest

from conftest import COLECCION, libreria, respaldo_real
from montage_sonidos.indice import abrir_indice, indexar
from montage_sonidos.inventario import buscar
from montage_sonidos.ranuras import candidatos, identificar_ranuras



def _id(con, nombre):
    return con.execute("SELECT id FROM archivos WHERE nombre=?", (nombre,)).fetchone()[0]


@pytest.fixture
def con(tmp_path):
    return abrir_indice(tmp_path / "i.sqlite")


def _arm(tmp_path, nombre, datos):
    p = tmp_path / nombre
    p.write_bytes(datos)
    return p


def test_identifica_ranura_por_waveforms(tmp_path, con):
    resp = _arm(tmp_path, "resp.X7A", libreria([("SX A", [(2, 1)])], wfs=((0x20001, "a", 10), (0x20002, "b", 20)), grupo=0x3F2))
    lib = _arm(tmp_path, "lib.X7L", libreria([("L", [(1, 1)])], wfs=((0x10001, "a", 10), (0x10002, "b", 20))))
    indexar(con, [resp, lib])
    [r] = identificar_ranuras(con, _id(con, "resp.X7A"))
    assert (r.banco, r.numero_ranura, r.nombre_archivo, r.coincidencia, r.n_waveforms) == (2, 1, "lib.X7L", 1.0, 2)


def test_ranura_sin_coincidencia(tmp_path, con):
    resp = _arm(tmp_path, "resp.X7A", libreria([("SX A", [])], wfs=((0x30001, "zz", 5),), grupo=0x3F2))
    lib = _arm(tmp_path, "lib.X7L", libreria([("L", [])], wfs=((0x10001, "a", 10),)))
    indexar(con, [resp, lib])
    [r] = identificar_ranuras(con, _id(con, "resp.X7A"))
    assert r.archivo_id is None and r.nombre_archivo is None and r.numero_ranura == 2


def test_candidatos_excluye_cargadas(tmp_path, con):
    resp = _arm(tmp_path, "resp.X7A", libreria([("SX A", [(9, 1)])], wfs=((0x20001, "a", 10),), grupo=0x3F2))
    lib_a = _arm(tmp_path, "libA.X7L", libreria([("L", [])], wfs=((0x10001, "a", 10),)))
    lib_b = _arm(tmp_path, "libB.X7L", libreria([("L", [])], wfs=((0x10001, "otra", 7),)))
    sin_wf = _arm(tmp_path, "solo_sonidos.X7L", libreria([("L", [])], wfs=()))
    indexar(con, [resp, lib_a, lib_b, sin_wf])
    cs = candidatos(con, _id(con, "resp.X7A"), 9, 1)
    assert [c.nombre_archivo for c in cs] == ["libB.X7L"]
    assert "no está cargada" in cs[0].motivo


@pytest.mark.real
def test_ranuras_respaldo_real(tmp_path, con):
    respaldo = respaldo_real()
    if respaldo is None or not COLECCION.exists():
        pytest.skip("faltan archivos reales")
    rutas = buscar(COLECCION)
    indexar(con, rutas + ([respaldo] if respaldo not in rutas else []))
    rid = _id(con, "MontageBackup.X7A")
    por_banco = {r.banco: r for r in identificar_ranuras(con, rid)}
    assert por_banco[2].nombre_archivo.lower().replace("_", " ").startswith("montage expanded")
    assert por_banco[6].nombre_archivo.startswith("KApro CS80")
    nombres = [c.nombre_archivo for c in candidatos(con, rid, 9, 1)]
    assert nombres and not any(n.lower().replace("_", " ").startswith(("montage expanded", "kapro cs80"))
                               for n in nombres)


def test_candidatos_solo_librerias_x7l(tmp_path, con):
    resp = _arm(tmp_path, "resp.X7A", libreria([("SX A", [(9, 1)])], wfs=((0x20001, "a", 10),), grupo=0x3F2))
    user = _arm(tmp_path, "MontageUser.X7U", libreria([("SX A", [])], wfs=((0x10001, "grito", 5),), grupo=0x3F2))
    lib = _arm(tmp_path, "libB.X7L", libreria([("L", [])], wfs=((0x10001, "otra", 7),)))
    indexar(con, [resp, user, lib])
    assert [c.nombre_archivo for c in candidatos(con, _id(con, "resp.X7A"), 9, 1)] == ["libB.X7L"]
