import json
import os

import pytest

from conftest import libreria
from montage_sonidos.config import cargar_config
from montage_sonidos.indice import ResumenIndexacion, abrir_indice, indexar

RESPALDO_REAL = os.path.join(os.path.dirname(__file__), "..", "salida", "MontageBackup.X7A")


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


def test_archivo_con_error_se_reintenta(tmp_path, con, monkeypatch):
    from montage_sonidos import indice
    lib = _escribir(tmp_path / "lib.X7L", libreria([("A", [])]))
    real = indice.abrir_indices

    def bloqueado(ruta):
        raise OSError("archivo bloqueado por la sincronización")
    monkeypatch.setattr(indice, "abrir_indices", bloqueado)
    assert indexar(con, [lib]).con_error == 1
    monkeypatch.setattr(indice, "abrir_indices", real)
    r = indexar(con, [lib])
    assert (r.con_error, r.sin_cambios) == (0, 0)
    assert _filas(con, "performances") == 1
    assert con.execute("SELECT error FROM archivos").fetchone()[0] is None


def test_archivo_que_desaparece_no_corta_la_indexacion(tmp_path, con):
    a = _escribir(tmp_path / "a.X7L", libreria([("A", [])]))
    r = indexar(con, [tmp_path / "ya_no_esta.X7L", a])
    assert r.nuevos == 1
    assert _filas(con, "archivos") == 1
