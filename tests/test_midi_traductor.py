import pickle
from pathlib import Path

import pytest

from montage_sonidos import midi_traductor as mt
from conftest import archivo_real

PARES = Path.home() / "AppData" / "Local" / "MontageSonidos" / "pares_midi"


def test_mensaje_vacio_igual_al_del_teclado():
    # cabecera de un dump real de Library 1 n.º 1: f0 43 00 7f 1c 00 04 02 0e 28 00 48 f7
    assert mt.mensaje((0x0E, 0x28, 0x00)) == bytes.fromhex("f0 43 00 7f 1c 00 04 02 0e 28 00 48 f7")


def test_mensaje_con_datos_cuenta_y_suma():
    m = mt.mensaje((0x00, 0x7F, 0x00), mt.BLOQUE_00_7F)
    assert m == bytes.fromhex("f0 43 00 7f 1c 00 08 02 00 7f 00 01 00 00 00 7e f7")
    assert sum(m[7:-1]) % 128 == 0


def test_direcciones():
    assert mt._direccion("31 0p", p=3) == (0x31, 0x03, 0)
    assert mt._direccion("38 1p", p=2) == (0x38, 0x12, 0)
    assert mt._direccion("41 ep", p=1, e=7) == (0x41, 0x71, 0)
    assert mt._direccion("5p kk", p=2, e=72) == (0x52, 72, 0)
    assert mt._direccion("49 op", p=0, e=5) == (0x49, 0x50, 0)
    assert mt._direccion("30 lm#9") == (0x30, 0x11, 0)
    assert mt._direccion("36 cp#3", p=4) == (0x36, 0x34, 0)
    assert mt._direccion("30 70") == (0x30, 0x70, 0)


def test_version_mapa():
    assert mt.version_mapa("4.0.5") == "4.0.5"
    assert mt.version_mapa("4.0.3") == "4.0.2"
    with pytest.raises(mt.NoSoportado):
        mt.version_mapa("3.0.0")


def test_carga_corta_no_soportada():
    with pytest.raises(mt.NoSoportado):
        mt.dpfm_a_midi(b"\x00\x00", "4.0.5")


@pytest.mark.real
def test_sx_jump_igual_al_dump_del_teclado():
    from montage_sonidos.entradas import datos_de, entradas
    from montage_sonidos.ysfc import abrir_indices

    respaldo = archivo_real("Respaldos/MontageBackup.X7A")
    dump = PARES / "user1_001.pkl"
    if not dump.exists():
        pytest.skip("sin dumps del teclado")
    a = abrir_indices(respaldo, extra=("DPFM",))
    e = entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version)[1]
    assert e.nombre.strip() == "SX Jump"
    d = pickle.load(open(dump, "rb"))
    msgs = mt.dpfm_a_midi(bytes(datos_de(a, "PFM", e)), a.version, cabecera=tuple(d[0][8:11]), pie=tuple(d[-1][8:11]))
    assert msgs == list(d)


def test_regla_nocero_enciende_el_bit_si_el_byte_no_es_cero():
    m = mt._Mapa({"reglas": [["41 ep", 35, 2, ["nocero", [[0, 0, 0], [1, 1, 0], [2, None, 1]]]]],
                  "vistos": {}, "vistos_fuente": {}, "nombres": {}, "largos": {"41 ep": 40}})
    assert list(m.traducir(bytes([0x49, 0x00]), ["41 ep"])["41 ep"][35:37]) == [0, 0b101]
    assert list(m.traducir(bytes([0x00, 0x80]), ["41 ep"])["41 ep"][35:37]) == [0, 0b110]


def test_lectura_menos_uno_para_profundidad_del_lfo():
    assert mt._leer("u8-1", bytes([0]), 0) == 0
    assert mt._leer("u8-1", bytes([1]), 0) == 0
    assert mt._leer("u8-1", bytes([128]), 0) == 127


def test_cambiar_bancos_solo_toca_el_banco_de_waveform_de_elementos_y_teclas():
    bl = {(0x41, 0x00, 0): bytes([1, 2, 5, 9]), (0x41, 0x10, 0): bytes([1, 1, 5, 9]),
          (0x52, 40, 0): bytes([1, 2, 7]), (0x42, 0x00, 0): bytes([0, 2, 2]), (0x31, 0x00, 0): bytes([2, 2])}
    r = mt.cambiar_bancos(bl, {2: 4})
    assert r[(0x41, 0x00, 0)] == bytes([1, 4, 5, 9])
    assert r[(0x41, 0x10, 0)] == bytes([1, 1, 5, 9])
    assert r[(0x52, 40, 0)] == bytes([1, 4, 7])
    assert r[(0x42, 0x00, 0)] == bytes([0, 2, 2]) and r[(0x31, 0x00, 0)] == bytes([2, 2])
