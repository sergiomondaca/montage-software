import pytest

from conftest import archivo_real, armar_ysfc, bloque_registros, registro_data, registro_entr
from montage_sonidos.entradas import entradas
from montage_sonidos.waveforms import waveforms
from montage_sonidos.ysfc import abrir_ysfc, leer_ysfc


def _archivo(wfm_ids, wim):
    """wim: lista de (id, tamaño)."""
    ewfm = [registro_entr(1, 0x0c, i, f"256:w{i}.wav", "") for i in wfm_ids]
    ewim = [registro_entr(t, 0x0c, i, f"256:w{i}.wav", "") for i, t in wim]
    return leer_ysfc(armar_ysfc([
        ("EWFM", bloque_registros("EWFM", ewfm)),
        ("EWIM", bloque_registros("EWIM", ewim)),
        ("DWFM", bloque_registros("DWFM", [registro_data(b"x") for _ in wfm_ids])),
        ("DWIM", bloque_registros("DWIM", [registro_data(b"y") for _ in wim])),
    ]))


def test_waveform_sintetica():
    ws = waveforms(_archivo([0x10001, 0x10002], [(0x10001, 300), (0x10002, 100)]))
    assert [w.numero for w in ws] == [1, 2]
    assert [w.nombre for w in ws] == ["w65537.wav", "w65538.wav"]
    assert [w.tam_muestras for w in ws] == [300, 100]
    assert [len(w.muestras) for w in ws] == [1, 1]


def test_waveform_sin_muestras_tiene_tamano_cero():
    ws = waveforms(_archivo([0x10001], []))
    assert ws[0].tam_muestras == 0 and ws[0].muestras == []


def test_archivo_sin_waveforms():
    a = leer_ysfc(armar_ysfc([("EPFM", bloque_registros("EPFM", []))]))
    assert waveforms(a) == []


@pytest.mark.real
def test_chick_suma_de_muestras():
    a = abrir_ysfc(archivo_real("Sounds/Chick Mark V/Chick's Mark V.X7L"))
    ws = waveforms(a)
    ewim = entradas(next(b for b in a.bloques if b.id == "EWIM"))
    assert len(ws) == 5
    assert sum(w.tam_muestras for w in ws) == sum(e.tam_datos for e in ewim)
    assert ws[0].nombre == "1_low 001.wav"
