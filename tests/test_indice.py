import json
import os
import struct

import pytest

from conftest import armar_ysfc, bloque_registros, registro_data, registro_entr
from montage_sonidos.config import cargar_config
from montage_sonidos.indice import ResumenIndexacion, abrir_indice, indexar

RESPALDO_REAL = os.path.join(os.path.dirname(__file__), "..", "salida", "MontageBackup.X7A")


def _cola(*refs):
    return b"".join(struct.pack(">HH", b, n) for b, n in refs)


def libreria(perfs, wfs=((0x10001, "a.wav", 10),), grupo=0x3F1):
    """perfs: lista de (nombre, [(banco, nº)…]); wfs: (id, nombre, tamaño de muestras)."""
    ep = [registro_entr(3, 0x0c, (grupo << 12) + i, f"1:{n}", n, cola=_cola(*r)) for i, (n, r) in enumerate(perfs)]
    ew = [registro_entr(1, 0x0c, i, f"256:{n}", "") for i, n, _ in wfs]
    ei = [registro_entr(t, 0x0c, i, f"256:{n}", "") for i, n, t in wfs]
    return armar_ysfc([
        ("EPFM", bloque_registros("EPFM", ep)),
        ("EWFM", bloque_registros("EWFM", ew)),
        ("EWIM", bloque_registros("EWIM", ei)),
        ("DPFM", bloque_registros("DPFM", [registro_data(b"abc") for _ in perfs])),
        ("DWFM", bloque_registros("DWFM", [registro_data(b"m") for _ in wfs])),
        ("DWIM", bloque_registros("DWIM", [registro_data(b"x" * t) for _, _, t in wfs])),
    ], version="4.0.2")


def _escribir(ruta, datos, mtime=None):
    ruta.write_bytes(datos)
    if mtime:
        os.utime(ruta, (mtime, mtime))
    return ruta


def _filas(con, tabla):
    return con.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]


@pytest.fixture
def con(tmp_path):
    return abrir_indice(tmp_path / "i.sqlite")


def test_indexa_performances_waveforms_y_usos(tmp_path, con):
    lib = _escribir(tmp_path / "lib.X7L", libreria([("Uno", [(1, 1)]), ("Dos", [(1, 1), (2, 5)])]))
    indexar(con, [lib])
    assert (_filas(con, "performances"), _filas(con, "waveforms"), _filas(con, "usos")) == (2, 1, 3)
    dos = con.execute("SELECT * FROM performances WHERE nombre='Dos'").fetchone()
    assert dos["incompleto"] == 1
    uso = con.execute("SELECT resuelta FROM usos WHERE performance_id=? AND banco=2", (dos["id"],)).fetchone()
    assert uso["resuelta"] == 0


def test_nombres_sin_espacios_finales(tmp_path, con):
    lib = _escribir(tmp_path / "lib.X7L", libreria([("Chick`s Mark V      ", [])]))
    indexar(con, [lib])
    assert con.execute("SELECT nombre FROM performances").fetchone()[0] == "Chick`s Mark V"


def test_reindexar_sin_cambios_no_relee(tmp_path, con):
    lib = _escribir(tmp_path / "lib.X7L", libreria([("Uno", [])]))
    indexar(con, [lib])
    assert indexar(con, [lib]) == ResumenIndexacion(nuevos=0, actualizados=0, sin_cambios=1, eliminados=0, con_error=0)


def test_archivo_modificado_se_reemplaza(tmp_path, con):
    lib = _escribir(tmp_path / "lib.X7L", libreria([("Uno", [(1, 1)]), ("Dos", [(1, 1)])]), mtime=1_000_000)
    indexar(con, [lib])
    _escribir(lib, libreria([("Tres", [(1, 1)])]), mtime=2_000_000)
    r = indexar(con, [lib])
    assert r.actualizados == 1
    assert [x[0] for x in con.execute("SELECT nombre FROM performances")] == ["Tres"]
    assert _filas(con, "usos") == 1 and _filas(con, "waveforms") == 1


def test_archivo_borrado_se_elimina(tmp_path, con):
    a = _escribir(tmp_path / "a.X7L", libreria([("A", [(1, 1)])]))
    b = _escribir(tmp_path / "b.X7L", libreria([("B", [(1, 1)])]))
    indexar(con, [a, b])
    assert indexar(con, [a]).eliminados == 1
    for t in ("archivos", "performances", "waveforms", "usos"):
        assert _filas(con, t) == 1, t


def test_archivo_invalido_no_detiene(tmp_path, con):
    malo = _escribir(tmp_path / "malo.X7L", b"RIFF" + b"\x00" * 100)
    bueno = _escribir(tmp_path / "bueno.X7L", libreria([("A", [])]))
    r = indexar(con, [malo, bueno])
    assert (r.con_error, r.nuevos) == (1, 1)
    err = con.execute("SELECT error FROM archivos WHERE nombre='malo.X7L'").fetchone()[0]
    assert "no es un archivo YSFC" in err


def test_config_por_defecto(tmp_path):
    ruta = tmp_path / "c.json"
    c = cargar_config(ruta)
    assert ruta.exists() and c.prefijo_mis_sonidos == "SX"
    assert any("Montage 7" in x for x in c.carpetas) and any(x.endswith("salida") for x in c.carpetas)
    assert json.loads(ruta.read_text(encoding="utf-8"))["prefijo_mis_sonidos"] == "SX"


def test_config_por_variable_de_entorno(tmp_path, monkeypatch):
    ruta = tmp_path / "otra.json"
    monkeypatch.setenv("MONTAGE_SONIDOS_CONFIG", str(ruta))
    cargar_config()
    assert ruta.exists()


@pytest.mark.real
def test_indexa_respaldo_real(con):
    from pathlib import Path
    ruta = Path(RESPALDO_REAL)
    if not ruta.exists():
        pytest.skip("no está el respaldo")
    indexar(con, [ruta])
    assert _filas(con, "performances") == 2445 and _filas(con, "waveforms") == 250
    assert con.execute("SELECT COUNT(*) FROM performances WHERE incompleto=1").fetchone()[0] == 4
