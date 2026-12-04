import struct

import pytest

from conftest import archivo_real
from montage_sonidos.ysfc import ErrorFormato, abrir_ysfc, escribir_ysfc, leer_ysfc


def test_lee_version_y_bloques(ysfc_sintetico):
    a = leer_ysfc(ysfc_sintetico)
    assert a.version == "4.0.3"
    assert [b.id for b in a.bloques] == ["EPFM", "DPFM"]


def test_ida_y_vuelta_identica(ysfc_sintetico):
    assert escribir_ysfc(leer_ysfc(ysfc_sintetico)) == ysfc_sintetico


def test_rechaza_no_ysfc():
    with pytest.raises(ErrorFormato, match="no es un archivo YSFC"):
        leer_ysfc(b"RIFF....")


def test_rechaza_offset_fuera_de_archivo(ysfc_sintetico):
    d = bytearray(ysfc_sintetico)
    malo = len(d) + 100
    d[0x44:0x48] = struct.pack(">I", malo)
    with pytest.raises(ErrorFormato) as e:
        leer_ysfc(bytes(d))
    assert e.value.offset == malo


def test_recalcula_offsets(ysfc_sintetico):
    a = leer_ysfc(ysfc_sintetico)
    antes = a.bloques[1].offset
    a.bloques[0].datos = memoryview(bytes(a.bloques[0].datos) + b"\x00" * 16)
    b = leer_ysfc(escribir_ysfc(a))
    assert b.bloques[1].offset == antes + 16


@pytest.mark.real
def test_ida_y_vuelta_t9t9():
    ruta = archivo_real("Sounds/Toto/T9T9_montage/Toto.X7L")
    assert escribir_ysfc(abrir_ysfc(ruta)) == ruta.read_bytes()


@pytest.mark.real
def test_ida_y_vuelta_jump_x7b():
    ruta = archivo_real("BKP/Jump.X7B")
    assert escribir_ysfc(abrir_ysfc(ruta)) == ruta.read_bytes()


def test_abrir_indices_lee_solo_bloques_e_y_no_bloquea(tmp_path, ysfc_sintetico):
    from montage_sonidos.ysfc import abrir_indices
    ruta = tmp_path / "a.X7L"
    ruta.write_bytes(ysfc_sintetico)
    a = abrir_indices(ruta)
    assert a.version == "4.0.3"
    assert [b.id for b in a.bloques] == ["EPFM"]
    assert bytes(a.bloques[0].datos) == bytes(leer_ysfc(ysfc_sintetico).bloques[0].datos)
    ruta.unlink()  # en Windows falla si el archivo quedó abierto


def test_abrir_indices_archivo_truncado(tmp_path, ysfc_sintetico):
    from montage_sonidos.ysfc import abrir_indices
    ruta = tmp_path / "t.X7L"
    ruta.write_bytes(ysfc_sintetico[:0x60])
    with pytest.raises(ErrorFormato) as e:
        abrir_indices(ruta)
    assert e.value.ruta == str(ruta)
