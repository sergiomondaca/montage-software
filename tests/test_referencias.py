import pytest

from conftest import archivo_real, armar_ysfc, bloque_registros, registro_entr
from montage_sonidos.entradas import entradas
from montage_sonidos.referencias import RefWaveform, faltantes, referencias_waveform
from montage_sonidos.ysfc import Bloque, ErrorFormato, abrir_ysfc, leer_ysfc


def _entrada(cola: bytes):
    crudo = bloque_registros("EPFM", [registro_entr(1, 0x0c, 0x3f1000, "1:X", "X", cola=cola)])
    return entradas(Bloque("EPFM", 0, memoryview(crudo)))[0]


def test_sin_cola_no_hay_referencias():
    assert referencias_waveform(_entrada(b"")) == []


def test_cola_con_dos_waveforms():
    refs = referencias_waveform(_entrada(b"\x00\x01\x00\x37\x00\x01\x00\x39"))
    assert refs == [RefWaveform(banco=1, numero=0x37), RefWaveform(banco=1, numero=0x39)]


def test_cola_de_largo_impar_es_error():
    with pytest.raises(ErrorFormato, match="lista de waveforms"):
        referencias_waveform(_entrada(b"\x00\x01\x00"))


def test_waveform_id_combina_banco_y_numero():
    assert RefWaveform(2, 0x15).waveform_id == 0x00020015


def test_faltantes_sintetico():
    a = leer_ysfc(armar_ysfc([
        ("EPFM", bloque_registros("EPFM", [registro_entr(1, 0x0c, 0x3f1000, "1:X", "X",
                                                         cola=b"\x00\x01\x00\x01\x00\x02\x00\x01")])),
        ("EWFM", bloque_registros("EWFM", [registro_entr(1, 0x0c, 0x10001, "256:a.wav", "")])),
    ]))
    e = entradas(a.bloques[0])[0]
    assert faltantes(a, e) == [RefWaveform(2, 1)]


@pytest.mark.real
def test_chick_primera_perf_usa_5_waveforms():
    a = abrir_ysfc(archivo_real("Sounds/Chick Mark V/Chick's Mark V.X7L"))
    e = entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version)[0]
    assert referencias_waveform(e) == [RefWaveform(1, n) for n in range(1, 6)]


@pytest.mark.real
def test_t9t9_solo_usa_waveforms_de_fabrica():
    a = abrir_ysfc(archivo_real("Sounds/Toto/T9T9_montage/T9T9.X7L"))
    for e in entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version):
        assert referencias_waveform(e) == []


@pytest.mark.real
@pytest.mark.parametrize("rel", [
    "Sounds/Chick Mark V/Chick's Mark V.X7L",
    "Sounds/CS80-montage/KApro CS80.X7L",
    "Sounds/Olszak Pack.X7L",
    "Sounds/Oriental Inst&Perc.X7L",
    "Sounds/CF CP1 Montage.X7L",
    "Sounds/Montage Xpanded/MONTAGE_Expanded.X7L",
    "Sounds/Yamaha Montage Pink Floyd 2018/FILES/Montage Pink Floyd Pack.X7A",
    "Sounds/Toto/ROCK SYNTH PACK.X7A",
])
def test_librerias_completas_no_tienen_faltantes(rel):
    a = abrir_ysfc(archivo_real(rel))
    for e in entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version):
        assert faltantes(a, e) == [], e.nombre


@pytest.mark.real
def test_bosendorfer_tiene_sonidos_con_waveforms_externas():
    a = abrir_ysfc(archivo_real("Sounds/Bosendorfer_Piano/Bosendorfer.X7L"))
    es = {e.nombre.strip(): e for e in entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version)}
    assert faltantes(a, es["Mellow Imperial"]) == [RefWaveform(2, 1)]
    assert faltantes(a, es["In the Distance"]) == [RefWaveform(2, 14), RefWaveform(2, 15)]
    assert len([n for n, e in es.items() if faltantes(a, e)]) == 8
