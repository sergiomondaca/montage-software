import struct
from collections import Counter
from pathlib import Path

import pytest

from montage_sonidos.dpfm import NoSoportado, ubicar_referencias, reescribir_referencias
from montage_sonidos.entradas import datos_de, entradas
from montage_sonidos.inventario import buscar, solo_en_nube
from montage_sonidos.referencias import referencias_waveform
from montage_sonidos.ysfc import abrir_ysfc

from conftest import COLECCION


def carga_una_parte(tam, base, paso, refs):
    # el banco de cada elemento está antes de su número: −0x8F (≤ 4.0.4) o −0x92 (4.0.5)
    atras = 0x92 if tam == 6746 else 0x8F
    carga = bytearray(tam)
    for k, (banco, n) in enumerate(refs):
        o = base + k * paso + 0x10
        struct.pack_into("<H", carga, o, n)
        carga[o - atras] = banco
    return bytes(carga)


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


def test_tamano_desconocido_es_no_soportado():
    with pytest.raises(NoSoportado):
        ubicar_referencias(bytes(7000), "4.0.3")


def _performances_locales():
    if not COLECCION.exists():
        pytest.skip("no está la colección")
    rutas = [p for p in buscar(COLECCION) if not solo_en_nube(p)]
    respaldo = Path(__file__).parents[1] / "salida" / "MontageBackup.X7A"
    if respaldo.exists():
        rutas.append(respaldo)
    for p in rutas:
        a = abrir_ysfc(p)
        b = next((x for x in a.bloques if x.id == "EPFM"), None)
        if b is None:
            continue
        for e in entradas(b, a.version):
            yield p, a.version, e, bytes(datos_de(a, "PFM", e))


def test_cobertura_en_la_coleccion():
    """Sobre todos los archivos locales: las Performances de 1 parte casi siempre coinciden con su
    índice; las que no (partes de batería con el mismo tamaño) quedan NoSoportado al verificar."""
    soportados, no_cuadran, por_tamano = 0, [], Counter()
    for p, version, e, carga in _performances_locales():
        esperado = set(pares(referencias_waveform(e)))
        if not esperado:
            continue
        try:
            hallado = set(pares(ubicar_referencias(carga, version)))
        except NoSoportado:
            por_tamano[(version >= "4.0.5", len(carga))] += 1
            continue
        if hallado == esperado:
            soportados += 1
            assert ubicar_referencias(carga, version, esperado)  # no lanza
        else:
            no_cuadran.append((p.name, e.nombre.strip()))
            with pytest.raises(NoSoportado):
                ubicar_referencias(carga, version, esperado)
    total = soportados + len(no_cuadran) + sum(por_tamano.values())
    print(f"\nsoportados {soportados}/{total}; no cuadran {len(no_cuadran)}; "
          f"varias partes: {sum(por_tamano.values())}")
    if total:
        assert soportados / (soportados + len(no_cuadran)) > 0.95  # 1 parte: casi todo cuadra
