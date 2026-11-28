import struct

import pytest

from conftest import archivo_real, armar_ysfc, bloque_registros, registro_data, registro_entr
from montage_sonidos.constructor import construir_libreria
from montage_sonidos.entradas import datos_de, entradas
from montage_sonidos.referencias import faltantes, referencias_waveform
from montage_sonidos.waveforms import waveforms
from montage_sonidos.ysfc import abrir_ysfc, escribir_ysfc


def _cola(*nums):
    """Cada uso es un número (banco 1) o una tupla (banco, número)."""
    return b"".join(struct.pack(">HH", *(n if isinstance(n, tuple) else (1, n))) for n in nums)


def _origen(tmp_path, usos):
    """usos: por cada perf, los números de waveform (banco 1) que usa. 3 waveforms: w1, w2, w3."""
    perfs, dpfm, off = [], [], 12
    for i, nums in enumerate(usos):
        carga = f"perf{i}".encode() * 3
        perfs.append(registro_entr(len(carga), off, 0x3f1000 + i, f"1:P{i}", f"P{i}", cola=_cola(*nums)))
        dpfm.append(registro_data(carga)); off += 8 + len(carga)
    ewfm, ewim, dwfm, dwim, o1, o2 = [], [], [], [], 12, 12
    for n in (1, 2, 3):
        meta, muestras = f"meta{n}".encode(), bytes([n]) * (100 * n)
        ewfm.append(registro_entr(len(meta), o1, 0x10000 + n, f"256:w{n}.wav", ""))
        ewim.append(registro_entr(len(muestras), o2, 0x10000 + n, f"256:w{n}.wav", ""))
        dwfm.append(registro_data(meta)); dwim.append(registro_data(muestras))
        o1 += 8 + len(meta); o2 += 8 + len(muestras)
    d = armar_ysfc([
        ("EPFM", bloque_registros("EPFM", perfs)),
        ("EWFM", bloque_registros("EWFM", ewfm)),
        ("ELST", bloque_registros("ELST", [registro_entr(1, 0x0c, 0x10000, "Live", "")])),
        ("ESYS", bloque_registros("ESYS", [registro_entr(3, 0x0c, 0, "System", "")])),
        ("EWIM", bloque_registros("EWIM", ewim)),
        ("DPFM", bloque_registros("DPFM", dpfm)),
        ("DWFM", bloque_registros("DWFM", dwfm)),
        ("DLST", bloque_registros("DLST", [registro_data(b"L")])),
        ("DSYS", bloque_registros("DSYS", [registro_data(b"sys")])),
        ("DWIM", bloque_registros("DWIM", dwim)),
    ], version="4.0.2")
    ruta = tmp_path / "origen.X7L"
    ruta.write_bytes(d)
    return ruta


def _perfs(a):
    return entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version)


def test_copia_solo_lo_necesario(tmp_path):
    origen = _origen(tmp_path, [[1], [2], [3]])
    inf = construir_libreria(origen, [0, 2], tmp_path / "nueva.X7L")
    a = abrir_ysfc(tmp_path / "nueva.X7L")
    assert [e.nombre for e in _perfs(a)] == ["P0", "P2"]
    assert [w.numero for w in waveforms(a)] == [1, 3]
    assert inf.performances == ["P0", "P2"]
    assert inf.waveforms == ["w1.wav", "w3.wav"]
    assert inf.tam_bytes == 100 + 300


def test_datos_y_muestras_se_copian_intactos(tmp_path):
    origen = _origen(tmp_path, [[1], [2], [3]])
    construir_libreria(origen, [2], tmp_path / "nueva.X7L")
    a = abrir_ysfc(tmp_path / "nueva.X7L")
    [e] = _perfs(a)
    assert bytes(datos_de(a, "PFM", e)) == b"perf2" * 3
    [w] = waveforms(a)
    assert bytes(datos_de(a, "WIM", w.muestras[0])) == b"\x03" * 300
    assert referencias_waveform(e)[0].numero == 3 and faltantes(a, e) == []


def test_waveform_compartida_una_vez(tmp_path):
    origen = _origen(tmp_path, [[1, 2], [2], [3]])
    inf = construir_libreria(origen, [0, 1], tmp_path / "nueva.X7L")
    assert inf.waveforms == ["w1.wav", "w2.wav"]
    assert inf.tam_bytes == 100 + 200


def test_solo_fabrica_no_copia_waveforms(tmp_path):
    origen = _origen(tmp_path, [[], [2], [3]])
    inf = construir_libreria(origen, [0], tmp_path / "nueva.X7L")
    assert inf.waveforms == [] and inf.tam_bytes == 0
    assert waveforms(abrir_ysfc(tmp_path / "nueva.X7L")) == []


def test_performances_se_renumeran_seguidas(tmp_path):
    origen = _origen(tmp_path, [[1], [2], [3]])
    construir_libreria(origen, [2, 0], tmp_path / "nueva.X7L")
    assert [e.id for e in _perfs(abrir_ysfc(tmp_path / "nueva.X7L"))] == [0x3f1000, 0x3f1001]


def test_live_set_se_omite_con_aviso(tmp_path):
    inf = construir_libreria(_origen(tmp_path, [[1]]), [0], tmp_path / "nueva.X7L")
    ids = [b.id for b in abrir_ysfc(tmp_path / "nueva.X7L").bloques]
    assert "ELST" not in ids and "DLST" not in ids and "ESYS" in ids
    assert any("Live Set" in a for a in inf.avisos)


def test_no_sobrescribe(tmp_path):
    origen = _origen(tmp_path, [[1]])
    destino = tmp_path / "nueva.X7L"
    destino.write_bytes(b"no tocar")
    with pytest.raises(FileExistsError, match="ya existe"):
        construir_libreria(origen, [0], destino)
    assert destino.read_bytes() == b"no tocar"


def test_no_escribe_sobre_el_origen(tmp_path):
    origen = _origen(tmp_path, [[1]])
    antes = origen.read_bytes()
    with pytest.raises(FileExistsError):
        construir_libreria(origen, [0], origen, sobrescribir=True)
    assert origen.read_bytes() == antes


def test_indice_inexistente(tmp_path):
    with pytest.raises(IndexError, match="no existe la Performance 7"):
        construir_libreria(_origen(tmp_path, [[1]]), [7], tmp_path / "n.X7L")


def test_avisa_waveforms_externas(tmp_path):
    inf = construir_libreria(_origen(tmp_path, [[1, (2, 1)]]), [0], tmp_path / "n.X7L")
    assert any("P0" in a and "no vienen en el archivo" in a for a in inf.avisos)


def test_resultado_reabre_e_ida_y_vuelta(tmp_path):
    destino = tmp_path / "nueva.X7L"
    construir_libreria(_origen(tmp_path, [[1], [2], [3]]), [1], destino)
    assert escribir_ysfc(abrir_ysfc(destino)) == destino.read_bytes()


@pytest.mark.real
def test_olszak_tres_perfs(tmp_path):
    origen = archivo_real("Sounds/Olszak Pack.X7L")
    destino = tmp_path / "olszak3.X7L"
    inf = construir_libreria(origen, [0, 1, 2], destino)
    a = abrir_ysfc(destino)
    assert len(_perfs(a)) == 3
    assert destino.stat().st_size < origen.stat().st_size
    for e in _perfs(a):
        assert faltantes(a, e) == []
    assert inf.tam_bytes == sum(w.tam_muestras for w in waveforms(a))


def test_cli_construir(tmp_path, capsys):
    from montage_sonidos.cli import main
    origen = _origen(tmp_path, [[1], [2], [3]])
    destino = tmp_path / "cli.X7L"
    assert main(["construir", str(origen), "--perf", "0,2", "--salida", str(destino)]) == 0
    salida = capsys.readouterr().out
    assert "P0" in salida and "w3.wav" in salida and "MB" in salida
    assert destino.exists()


def test_cli_construir_no_sobrescribe(tmp_path, capsys):
    from montage_sonidos.cli import main
    origen = _origen(tmp_path, [[1]])
    destino = tmp_path / "cli.X7L"
    destino.write_bytes(b"x")
    assert main(["construir", str(origen), "--perf", "0", "--salida", str(destino)]) == 2
    assert "ya existe" in capsys.readouterr().err


def test_favoritos_se_omiten(tmp_path):
    origen = _origen(tmp_path, [[1]])
    from montage_sonidos.ysfc import Bloque, escribir_ysfc as esc, leer_ysfc
    a = leer_ysfc(origen.read_bytes())
    bloques = a.bloques[:4] + [Bloque("EFVT", 0, memoryview(bloque_registros("EFVT", [registro_entr(1, 0x0c, 0, "Fav", "")])))] \
        + a.bloques[4:] + [Bloque("DFVT", 0, memoryview(bloque_registros("DFVT", [registro_data(b"f")])))]
    a.bloques = bloques
    origen.write_bytes(esc(a))
    inf = construir_libreria(origen, [0], tmp_path / "n.X7L")
    assert "EFVT" not in [b.id for b in abrir_ysfc(tmp_path / "n.X7L").bloques]
    assert any("favoritos" in x for x in inf.avisos)


def test_fallo_de_verificacion_no_deja_archivo(tmp_path, monkeypatch):
    from montage_sonidos import constructor
    from montage_sonidos.ysfc import ErrorFormato

    def falla(*args):
        raise ErrorFormato("verificación simulada")
    monkeypatch.setattr(constructor, "_comprobar", falla)
    destino = tmp_path / "n.X7L"
    with pytest.raises(ErrorFormato, match="verificación simulada"):
        construir_libreria(_origen(tmp_path, [[1]]), [0], destino)
    assert not destino.exists()
    assert list(tmp_path.glob("*.tmp")) == []


def test_sobrescribir_conserva_la_anterior_si_falla(tmp_path):
    destino = tmp_path / "n.X7L"
    destino.write_bytes(b"anterior")
    with pytest.raises(IndexError):
        construir_libreria(_origen(tmp_path, [[1]]), [7], destino, sobrescribir=True)
    assert destino.read_bytes() == b"anterior"


def test_sobrescribir_reemplaza_si_sale_bien(tmp_path):
    destino = tmp_path / "n.X7L"
    destino.write_bytes(b"anterior")
    construir_libreria(_origen(tmp_path, [[1]]), [0], destino, sobrescribir=True)
    assert [e.nombre for e in _perfs(abrir_ysfc(destino))] == ["P0"]


def test_archivo_sin_performances(tmp_path):
    from montage_sonidos.ysfc import ErrorFormato
    origen = tmp_path / "live.X7U"
    origen.write_bytes(armar_ysfc([("ELST", bloque_registros("ELST", [registro_entr(1, 0x0c, 0, "L", "")])),
                                   ("DLST", bloque_registros("DLST", [registro_data(b"L")]))]))
    with pytest.raises(ErrorFormato, match="no tiene Performances"):
        construir_libreria(origen, [0], tmp_path / "n.X7L")


def test_avisa_waveform_sin_muestras(tmp_path):
    origen = _origen(tmp_path, [[1]])
    from montage_sonidos.ysfc import leer_ysfc, escribir_ysfc as esc
    a = leer_ysfc(origen.read_bytes())
    for b in a.bloques:
        if b.id == "EWIM":  # deja EWIM solo con las muestras de w2 y w3
            regs = entradas(b)[1:]
            from montage_sonidos.entradas import serializar_entradas
            b.datos = memoryview(serializar_entradas("EWIM", regs))
    origen.write_bytes(esc(a))
    inf = construir_libreria(origen, [0], tmp_path / "n.X7L")
    assert any("w1.wav" in x and "sin muestras" in x for x in inf.avisos)
