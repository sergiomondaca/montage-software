import struct

import pytest

from conftest import archivo_real, armar_ysfc, bloque_registros, registro_data, registro_entr
from montage_sonidos.entradas import (datos_de, entradas, registros_datos, serializar_datos,
                                      serializar_entradas)
from montage_sonidos.ysfc import Bloque, ErrorFormato, abrir_ysfc, leer_ysfc


def _bloque(crudo: bytes) -> Bloque:
    return Bloque(crudo[:4].decode(), 0, memoryview(crudo))


def test_entrada_sintetica():
    b = _bloque(bloque_registros("EPFM", [registro_entr(0x19ea, 0x0c, 0x003f1000,
                                                       "99:99 SYNTH BRASS SOLO", "99 SYNTH BRASS SOLO")]))
    [e] = entradas(b)
    assert (e.indice, e.tam_datos, e.offset_datos, e.id) == (0, 0x19ea, 0x0c, 0x003f1000)
    assert e.nombre_largo == "99:99 SYNTH BRASS SOLO"
    assert e.nombre == "99 SYNTH BRASS SOLO"
    assert e.cola == b""


def test_entrada_con_lista_de_waveforms_en_la_cola():
    cola = b"\x00\x01\x00\x01\x00\x01\x00\x02"
    b = _bloque(bloque_registros("EPFM", [registro_entr(1, 0x0c, 0x003f1000, "16:X", "X", cola=cola)]))
    assert entradas(b)[0].cola == cola


def test_bloque_entradas_ida_y_vuelta():
    crudo = bloque_registros("EPFM", [registro_entr(3, 0x0c, 1, "1:A", "A"),
                                      registro_entr(4, 0x17, 2, "2:B", "B", cola=b"\x00\x01\x00\x01")])
    assert serializar_entradas("EPFM", entradas(_bloque(crudo))) == crudo


def test_bloque_datos_ida_y_vuelta():
    crudo = bloque_registros("DPFM", [registro_data(b"abc"), registro_data(b"defg")])
    regs = registros_datos(_bloque(crudo))
    assert [bytes(r.carga) for r in regs] == [b"abc", b"defg"]
    assert serializar_datos("DPFM", regs) == crudo


def test_entr_con_largo_invalido():
    crudo = bytearray(bloque_registros("EPFM", [registro_entr(3, 0x0c, 1, "1:A", "A")]))
    crudo[16:20] = struct.pack(">I", 9999)
    with pytest.raises(ErrorFormato):
        entradas(_bloque(bytes(crudo)))


def test_datos_de_sintetico():
    d = armar_ysfc([
        ("EPFM", bloque_registros("EPFM", [registro_entr(3, 0x0c, 1, "1:A", "A"),
                                           registro_entr(4, 0x0c + 8 + 3, 2, "2:B", "B")])),
        ("DPFM", bloque_registros("DPFM", [registro_data(b"abc"), registro_data(b"defg")])),
    ])
    a = leer_ysfc(d)
    es = entradas(a.bloques[0])
    assert bytes(datos_de(a, "PFM", es[1])) == b"defg"


@pytest.mark.real
def test_t9t9_tiene_15_performances():
    a = abrir_ysfc(archivo_real("Sounds/Toto/T9T9_montage/Toto.X7L"))
    es = entradas(next(b for b in a.bloques if b.id == "EPFM"))
    assert len(es) == 15
    assert es[0].nombre == "99 SYNTH BRASS SOLO"


@pytest.mark.real
def test_datos_de_coinciden_con_tam():
    a = abrir_ysfc(archivo_real("Sounds/Toto/T9T9_montage/Toto.X7L"))
    for e in entradas(next(b for b in a.bloques if b.id == "EPFM")):
        assert len(datos_de(a, "PFM", e)) == e.tam_datos


@pytest.mark.real
def test_ida_y_vuelta_bloques_chick():
    a = abrir_ysfc(archivo_real("Sounds/Chick Mark V/Chick's Mark V.X7L"))
    for b in a.bloques:
        if b.id == "DWIM":
            continue  # 418 MB; se cubre con la ida y vuelta del contenedor
        if b.id.startswith("E"):
            assert serializar_entradas(b.id, entradas(b)) == bytes(b.datos), b.id
        else:
            assert serializar_datos(b.id, registros_datos(b)) == bytes(b.datos), b.id


def test_entrada_version_404_tiene_4_bytes_mas():
    flags = b"\x00\x00\x00\x02\x00\x40" + b"\x00\x00\x27\x73"
    b = _bloque(bloque_registros("EPFM", [registro_entr(0x19ea, 0x0c, 0x003f2000, "99:R.R.", "*PJ CS80 New Brass 1",
                                                       flags=flags, cola=b"\x00\x01\x00\x01")]))
    [e] = entradas(b, "4.0.4")
    assert e.nombre == "*PJ CS80 New Brass 1"
    assert e.nombre_largo == "99:R.R."
    assert e.cola == b"\x00\x01\x00\x01"
    assert serializar_entradas("EPFM", [e]) == bytes(b.datos)


@pytest.mark.real
def test_cs80_404_nombres_y_waveforms():
    a = abrir_ysfc(archivo_real("Sounds/CS80-montage/KApro CS80.X7U"))
    es = entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version)
    assert es[0].nombre == "*PJ CS80 New Brass 1"
    assert es[11].cola == b"\x00\x01\x00\x37\x00\x01\x00\x39\x00\x01\x00\x3a"
