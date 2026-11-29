"""Referencias a waveform dentro de la carga de una Performance (bloque DPFM).

Cada elemento AWM guarda el número de su waveform (u16 little-endian) y, antes, el banco (0 =
fábrica, 1 = el propio archivo, 2–9 = ranura 1–8): 0x8F bytes antes hasta 4.0.4, 0x92 en 4.0.5
(deducido comparando KApro CS80.X7L con su copia en un respaldo). La posición de los elementos
depende de la versión del archivo y del diseño de la Performance. Ver docs/formato/referencias.md.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Iterable

from .ysfc import ErrorFormato

ELEMENTOS_POR_PARTE = 8


def _atras_banco(version: str) -> int:
    return 0x92 if _es_405(version) else 0x8F


class NoSoportado(ErrorFormato):
    """El diseño de esta carga todavía no se reconoce: no se puede reescribir con seguridad."""


@dataclass
class RefEnCarga:
    offset_numero: int
    offset_banco: int
    banco: int
    numero: int


# (versión ≥ 4.0.5, tamaño de carga) -> offsets del número de waveform de cada elemento.
# Solo Performances de 1 parte: las de varias partes combinan tipos de parte (AWM, FM-X, batería)
# de tamaños distintos y su diseño aún no se conoce (ver docs/formato/referencias.md).
def _una_parte(base: int, paso: int) -> list[int]:
    return [base + k * paso + 0x10 for k in range(ELEMENTOS_POR_PARTE)]


DISENOS: dict[tuple[bool, int], list[int]] = {
    (False, 6634): _una_parte(0x6B4, 0x96),
    (True, 6746): _una_parte(0x70F, 0x99),
}


def _es_405(version: str) -> bool:
    return tuple(int(x) for x in version.split(".")) >= (4, 0, 5)


def _offsets(carga: bytes, version: str) -> list[int]:
    offsets = DISENOS.get((_es_405(version), len(carga)))
    if offsets is None:
        raise NoSoportado(f"diseño de Performance no reconocido ({len(carga)} bytes, versión {version})")
    return offsets


def ubicar_referencias(carga: bytes, version: str,
                       esperadas: Iterable[tuple[int, int]] | None = None) -> list[RefEnCarga]:
    """Referencias (banco ≥ 1) de cada elemento. Con `esperadas` (la lista del índice EPFM), lo
    hallado debe coincidir exactamente con ella; si no, el diseño no se entendió bien (parte de
    batería, FM-X, …) y se lanza NoSoportado en vez de arriesgar una reescritura equivocada."""
    refs = _ubicar(carga, version)
    if esperadas is not None and {(r.banco, r.numero) for r in refs} != set(esperadas):
        raise NoSoportado("las referencias halladas en la Performance no coinciden con su índice")
    return refs


def _ubicar(carga: bytes, version: str) -> list[RefEnCarga]:
    refs = []
    atras = _atras_banco(version)
    for o in _offsets(carga, version):
        banco = carga[o - atras]
        if banco >= 1:
            refs.append(RefEnCarga(o, o - atras, banco, struct.unpack_from("<H", carga, o)[0]))
    return refs


def reescribir_referencias(carga: bytes, version: str, mapa: dict[tuple[int, int], tuple[int, int]],
                           esperadas: Iterable[tuple[int, int]]) -> bytes:
    """Cambia (banco, nº) según `mapa`. Exige la lista del índice (`esperadas`): solo se reescribe
    una carga cuyo diseño se verificó contra ella."""
    nueva = bytearray(carga)
    for r in ubicar_referencias(carga, version, esperadas):
        if (r.banco, r.numero) in mapa:
            banco, numero = mapa[(r.banco, r.numero)]
            struct.pack_into("<H", nueva, r.offset_numero, numero)
            nueva[r.offset_banco] = banco
    return bytes(nueva)
