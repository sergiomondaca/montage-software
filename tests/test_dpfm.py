import struct
from collections import Counter
from pathlib import Path

import pytest

from montage_sonidos.dpfm import (NoSoportado, reescribir_arpegios, reescribir_curvas, reescribir_referencias,
                                  ubicar_arpegios, ubicar_curvas, ubicar_referencias)
from montage_sonidos.entradas import datos_de, entradas
from montage_sonidos.inventario import buscar, solo_en_nube
from montage_sonidos.referencias import referencias_waveform
from montage_sonidos.ysfc import abrir_ysfc

from conftest import COLECCION, carga_perf, respaldo_real


def carga_una_parte(tam, base, paso, refs):
    version = "4.0.5" if tam == 6746 else "4.0.3"
    return carga_perf(refs, version)


def pares(refs):
    return [(r.banco, r.numero) for r in refs]


def test_ubica_elementos_de_una_parte_403():
    carga = carga_una_parte(6634, 0x6B4, 0x96, [(1, 3), (1, 7), (0, 2085)])
    assert pares(ubicar_referencias(carga, "4.0.3")) == [(1, 3), (1, 7)]


def test_ubica_elementos_de_una_parte_405():
    carga = carga_una_parte(6746, 0x70F, 0x99, [(2, 10), (0, 1), (6, 1)])
    assert pares(ubicar_referencias(carga, "4.0.5")) == [(2, 10), (6, 1)]


def test_no_coincide_con_el_indice_es_no_soportado():
    carga = carga_una_parte(6634, 0x6B4, 0x96, [(1, 3), (1, 7)])
    assert pares(ubicar_referencias(carga, "4.0.3", [(1, 3), (1, 7)])) == [(1, 3), (1, 7)]
    with pytest.raises(NoSoportado):
        ubicar_referencias(carga, "4.0.3", [(1, 3)])
    with pytest.raises(NoSoportado):
        reescribir_referencias(carga, "4.0.3", {(1, 3): (1, 1)}, [(1, 3), (1, 7), (1, 9)])


def test_reescribe_solo_lo_del_mapa():
    carga = carga_una_parte(6634, 0x6B4, 0x96, [(1, 3), (1, 7), (0, 2085)])
    nueva = reescribir_referencias(carga, "4.0.3", {(1, 7): (1, 2)}, [(1, 3), (1, 7)])
    assert pares(ubicar_referencias(nueva, "4.0.3")) == [(1, 3), (1, 2)]
    assert len(nueva) == len(carga)
    assert sum(a != b for a, b in zip(nueva, carga)) == 1  # solo cambió el byte bajo del número


def test_reescribe_banco_de_ranura_a_propio():
    carga = carga_una_parte(6746, 0x70F, 0x99, [(2, 10)])
    nueva = reescribir_referencias(carga, "4.0.5", {(2, 10): (1, 1)}, [(2, 10)])
    assert pares(ubicar_referencias(nueva, "4.0.5")) == [(1, 1)]


def test_sin_cadena_de_elementos_no_hay_referencias():
    carga = bytes(7000)
    assert ubicar_referencias(carga, "4.0.3") == []
    with pytest.raises(NoSoportado):
        ubicar_referencias(carga, "4.0.3", [(1, 1)])


def test_ubica_varias_partes():
    carga = bytearray(carga_perf([(1, 4)], "4.0.3", tam=10319, base=0x9AA))
    otra = carga_perf([(1, 9), (0, 30)], "4.0.3", tam=10319, base=0x1600)
    carga[0x1600:0x1600 + 8 * 0x96] = otra[0x1600:0x1600 + 8 * 0x96]
    assert pares(ubicar_referencias(bytes(carga), "4.0.3")) == [(1, 4), (1, 9)]


def test_ubica_teclas_de_bateria():
    refs = [(1, n) for n in range(1, 74)]
    carga = carga_perf(refs, "4.0.3", n=73, tam=16384, base=0x100)
    assert len(ubicar_referencias(carga, "4.0.3", refs)) == 73


def test_cadena_de_otro_largo_no_cuenta():
    carga = carga_perf([(1, 4)], "4.0.3", n=5)  # 5 registros: no es ni parte AWM ni batería
    assert ubicar_referencias(carga, "4.0.3") == []


def _performances_locales():
    if not COLECCION.exists():
        pytest.skip("no está la colección")
    rutas = [p for p in buscar(COLECCION) if not solo_en_nube(p)]
    respaldo = respaldo_real()
    if respaldo is not None and respaldo not in rutas:
        rutas.append(respaldo)
    for p in rutas:
        a = abrir_ysfc(p)
        b = next((x for x in a.bloques if x.id == "EPFM"), None)
        if b is None:
            continue
        for e in entradas(b, a.version):
            yield p, a.version, e, bytes(datos_de(a, "PFM", e))


def test_cobertura_en_la_coleccion():
    """Sobre todos los archivos locales: casi todas las Performances con waveforms propias o de ranura
    coinciden con su índice; las que no quedan NoSoportado al verificar (nunca se reescriben)."""
    soportados, no_cuadran = 0, []
    for p, version, e, carga in _performances_locales():
        esperado = set(pares(referencias_waveform(e)))
        if not esperado:
            continue
        hallado = set(pares(ubicar_referencias(carga, version)))
        if hallado == esperado:
            soportados += 1
            assert ubicar_referencias(carga, version, esperado)  # no lanza
        else:
            no_cuadran.append((p.name, e.nombre.strip()))
            with pytest.raises(NoSoportado):
                ubicar_referencias(carga, version, esperado)
    total = soportados + len(no_cuadran)
    print(f"\nsoportados {soportados}/{total}; no cuadran {len(no_cuadran)}")
    if total:
        assert soportados / total > 0.9


# --- Arpegios y curvas de usuario: (banco, nº) como las waveforms ---

def test_ubica_arpegios_de_usuario_y_de_ranura():
    carga = carga_perf([], "4.0.5", arps=[[0x1763, 0x2803, 0x2901, 0, 0x01AF]])
    assert pares(ubicar_arpegios(carga)) == [(1, 3), (2, 1)]   # los de fábrica (< 0x2800) no cuentan


def test_ubica_arpegios_de_cada_parte():
    carga = carga_perf([], "4.0.3", tam=10319, partes=3, arps=[[0x2800], [], [0, 0, 0, 0, 0, 0, 0, 0x2C07]])
    assert pares(ubicar_arpegios(carga)) == [(1, 0), (5, 7)]


def test_reescribe_arpegios():
    carga = carga_perf([], "4.0.3", arps=[[0x2901, 0x1763, 0x2803]])
    nueva = reescribir_arpegios(carga, {(2, 1): (1, 0)})
    assert pares(ubicar_arpegios(nueva)) == [(1, 0), (1, 3)]
    assert len(nueva) == len(carga) and sum(a != b for a, b in zip(nueva, carga)) == 2


def test_ubica_y_reescribe_curvas():
    carga = carga_perf([], "4.0.5", partes=2, tam=10463, curvas=[(0, 6, 6, 0), (1, 15, 1, 1)])
    assert pares(ubicar_curvas(carga)) == [(6, 0), (1, 1)]
    nueva = reescribir_curvas(carga, {(6, 0): (1, 2)})
    assert pares(ubicar_curvas(nueva)) == [(1, 2), (1, 1)]
    assert len(nueva) == len(carga)


def test_carga_sin_estructura_es_no_soportado():
    for f in (ubicar_arpegios, ubicar_curvas):
        with pytest.raises(NoSoportado):
            f(bytes(7000))


def test_arpegios_y_curvas_en_la_coleccion():
    """En todos los archivos locales la estructura se entiende y cada arpegio o curva de usuario
    existe en el propio archivo; solo un respaldo puede apuntar a una ranura que no trae."""
    from montage_sonidos.ysfc import abrir_ysfc as abrir
    ids = {}
    fuera = []
    for p, version, e, carga in _performances_locales():
        if p not in ids:
            a = abrir(p)
            ids[p] = {t: {(x.id >> 16, x.id & 0xFFFF) for x in entradas(b, a.version)}
                      for t in ("ARP", "CRV") for b in a.bloques if b.id == "E" + t}
        for tipo, f in (("ARP", ubicar_arpegios), ("CRV", ubicar_curvas)):
            for r in f(carga):                                     # no lanza
                if (r.banco, r.numero) not in ids[p].get(tipo, set()):
                    fuera.append((p.name, tipo, e.nombre.strip(), r.banco, r.numero))
    assert all(nombre.upper().endswith(".X7A") for nombre, *_ in fuera), fuera


# --- Nombre del sonido (bytes 4–23 de la carga) ---

def test_poner_nombre():
    from montage_sonidos.dpfm import poner_nombre
    carga = bytearray(carga_perf([], "4.0.5"))
    carga[4:24] = b"SX Sirius\x00\x00\x008\xc2*\x00\x00 \xbd\xb6"
    nueva = poner_nombre(bytes(carga), "SX Sirius 5P")
    assert nueva[4:24] == b"SX Sirius 5P" + bytes(8)
    assert len(nueva) == len(carga) and nueva[24:] == bytes(carga[24:]) and nueva[:4] == bytes(carga[:4])
    assert poner_nombre(bytes(carga), "A" * 20)[4:24] == b"A" * 20


@pytest.mark.parametrize("malo", ["", "   ", "A" * 21, "Canción", "Tab\tx"])
def test_nombre_invalido(malo):
    from montage_sonidos.dpfm import validar_nombre
    with pytest.raises(ValueError):
        validar_nombre(malo)


def test_nombre_valido_se_limpia():
    from montage_sonidos.dpfm import validar_nombre
    assert validar_nombre("  SX Sirius 5P  ") == "SX Sirius 5P"
