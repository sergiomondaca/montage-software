"""Referencias a waveform dentro de la carga de una Performance (bloque DPFM).

Los elementos de una parte AWM (8) y las teclas de una parte de batería (73) son registros
consecutivos `[u32 BE largo][cuerpo]` de largo fijo: 0x92 hasta 4.0.4, 0x95 en 4.0.5. En cada
registro, el segundo byte del cuerpo es el banco de la waveform (0 = fábrica, 1 = el propio archivo,
2–9 = ranura 1–8) y los dos últimos bytes son su número (u16 little-endian). Se dedujo comparando
KApro CS80.X7L con su copia en un respaldo y se verificó contra el índice de toda la colección.
Ver docs/formato/referencias.md.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Iterable

from .ysfc import ErrorFormato

CADENAS_VALIDAS = (8, 73)  # elementos de una parte AWM, teclas de una parte de batería


class NoSoportado(ErrorFormato):
    """El diseño de esta carga no se entendió: no se puede reescribir con seguridad."""


@dataclass
class RefEnCarga:
    offset_numero: int
    offset_banco: int
    banco: int
    numero: int


def _es_405(version: str) -> bool:
    return tuple(int(x) for x in version.split(".")) >= (4, 0, 5)


def largo_registro(version: str) -> int:
    return 0x95 if _es_405(version) else 0x92


def _registros(carga: bytes, largo: int) -> list[int]:
    """Inicio de cada registro que pertenece a una cadena de 8 o 73 registros de ese largo."""
    inicios, p, fin = [], 0, len(carga) - 4
    while p <= fin:
        if struct.unpack_from(">I", carga, p)[0] == largo:
            q, n = p, 0
            while q + 4 + largo <= len(carga) and struct.unpack_from(">I", carga, q)[0] == largo:
                q += 4 + largo
                n += 1
            if n in CADENAS_VALIDAS:
                inicios += [p + k * (4 + largo) for k in range(n)]
                p = q
                continue
        p += 1
    return inicios


def ubicar_referencias(carga: bytes, version: str,
                       esperadas: Iterable[tuple[int, int]] | None = None) -> list[RefEnCarga]:
    """Referencias (banco ≥ 1) de cada elemento o tecla. Con `esperadas` (la lista del índice EPFM),
    lo hallado debe coincidir exactamente con ella; si no, el diseño no se entendió bien y se lanza
    NoSoportado en vez de arriesgar una reescritura equivocada."""
    refs = _ubicar(carga, version)
    if esperadas is not None and {(r.banco, r.numero) for r in refs} != set(esperadas):
        raise NoSoportado("las referencias halladas en la Performance no coinciden con su índice")
    return refs


def _ubicar(carga: bytes, version: str) -> list[RefEnCarga]:
    largo = largo_registro(version)
    refs = []
    for s in _registros(carga, largo):
        o_banco, o_num = s + 5, s + 4 + largo - 2
        if carga[o_banco] >= 1:
            refs.append(RefEnCarga(o_num, o_banco, carga[o_banco], struct.unpack_from("<H", carga, o_num)[0]))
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


# --- Arpegios y curvas de usuario ---------------------------------------------------------------
#
# La carga empieza con 5 secciones comunes [u32 BE largo][cuerpo], sigue un u32 con el nº de partes y
# una cabecera [u32 largo][cuerpo] por parte (754 bytes; 762 en 4.0.5). Los últimos 144 bytes de cada
# cabecera son 16 registros de asignación de controlador de 9 bytes: byte 3 = banco de la curva
# (0 = fábrica, 1 = el propio archivo, 2–9 = ranura 1–8), byte 5 = su número. Al final de la carga hay
# un registro [u32 0x3A][58 bytes] por parte; sus primeros 16 bytes son los 8 arpegios (u16 LE):
# < 0x2800 = de fábrica; si no, 0x2800 + (banco − 1) × 0x100 + nº. Verificado en toda la colección.
# Ver docs/formato/referencias.md.

LARGO_ARP = 0x3A
BASE_ARP = 0x2800
_TAM_ASIGNACIONES = 16 * 9


@dataclass
class RefCampo:
    offset: int
    banco: int
    numero: int


def _u32(carga: bytes, p: int) -> int:
    if p + 4 > len(carga):
        raise NoSoportado("la carga de la Performance es más corta de lo esperado")
    return struct.unpack_from(">I", carga, p)[0]


def _estructura(carga: bytes) -> tuple[list[tuple[int, int]], list[int]]:
    """(inicio, largo) del cuerpo de cada cabecera de parte, e inicio del cuerpo de cada registro de
    arpegios. Lanza NoSoportado si la carga no tiene la forma conocida."""
    p = 0
    for _ in range(5):
        p += 4 + _u32(carga, p)
    n = _u32(carga, p)
    p += 4
    if not 1 <= n <= 16:
        raise NoSoportado(f"nº de partes inesperado ({n})")
    cabeceras = []
    for _ in range(n):
        largo = _u32(carga, p)
        if largo < _TAM_ASIGNACIONES or p + 4 + largo > len(carga):
            raise NoSoportado("cabecera de parte con un largo inesperado")
        cabeceras.append((p + 4, largo))
        p += 4 + largo
    arps, q = [], len(carga)
    while len(arps) < n and q - 4 - LARGO_ARP >= p and _u32(carga, q - 4 - LARGO_ARP) == LARGO_ARP:
        arps.insert(0, q - LARGO_ARP)
        q -= 4 + LARGO_ARP
    if len(arps) != n:
        raise NoSoportado("no hay un registro de arpegios por parte al final de la Performance")
    return cabeceras, arps


def ubicar_arpegios(carga: bytes) -> list[RefCampo]:
    """Arpegios que no son de fábrica, en orden de parte y de casilla (offset = el u16)."""
    refs = []
    for s in _estructura(carga)[1]:
        for k in range(8):
            v = struct.unpack_from("<H", carga, s + 2 * k)[0]
            if v >= BASE_ARP:
                banco = (v - BASE_ARP >> 8) + 1
                if banco > 9:
                    raise NoSoportado(f"número de arpegio fuera de rango (0x{v:04X})")
                refs.append(RefCampo(s + 2 * k, banco, v & 0xFF))
    return refs


def ubicar_curvas(carga: bytes) -> list[RefCampo]:
    """Curvas de usuario en las asignaciones de controlador de cada parte (offset = el registro)."""
    refs = []
    for ini, largo in _estructura(carga)[0]:
        base = ini + largo - _TAM_ASIGNACIONES
        for k in range(16):
            q = base + 9 * k
            if carga[q + 3] > 9:
                raise NoSoportado("banco de curva fuera de rango")
            if carga[q + 3] >= 1:
                refs.append(RefCampo(q, carga[q + 3], carga[q + 5]))
    return refs


def _nuevo_numero(banco: int, numero: int) -> None:
    if not (1 <= banco <= 9 and 0 <= numero <= 0xFF):
        raise ValueError(f"referencia inválida ({banco}, {numero})")


def reescribir_arpegios(carga: bytes, mapa: dict[tuple[int, int], tuple[int, int]]) -> bytes:
    nueva = bytearray(carga)
    for r in ubicar_arpegios(carga):
        if (r.banco, r.numero) in mapa:
            banco, numero = mapa[(r.banco, r.numero)]
            _nuevo_numero(banco, numero)
            struct.pack_into("<H", nueva, r.offset, BASE_ARP + ((banco - 1) << 8) + numero)
    return bytes(nueva)


def reescribir_curvas(carga: bytes, mapa: dict[tuple[int, int], tuple[int, int]]) -> bytes:
    nueva = bytearray(carga)
    for r in ubicar_curvas(carga):
        if (r.banco, r.numero) in mapa:
            banco, numero = mapa[(r.banco, r.numero)]
            _nuevo_numero(banco, numero)
            nueva[r.offset + 3], nueva[r.offset + 5] = banco, numero
    return bytes(nueva)


# --- Nombre del sonido --------------------------------------------------------------------------
#
# Bytes 4–23 de la carga (dentro de la primera sección común): hasta 20 caracteres ASCII; si es más
# corto termina en un byte nulo (lo que sigue es basura que el teclado ignora). Verificado en las 7 716
# Performances de la colección contra el nombre del índice. El índice (EPFM) lleva el mismo nombre.

LARGO_NOMBRE = 20


def validar_nombre(nombre: str) -> str:
    """El nombre limpio, o ValueError con un mensaje para mostrar."""
    limpio = nombre.strip()
    if not limpio:
        raise ValueError("El nombre no puede quedar vacío.")
    if len(limpio) > LARGO_NOMBRE:
        raise ValueError(f"El nombre puede tener hasta {LARGO_NOMBRE} caracteres.")
    if any(not 0x20 <= ord(ch) <= 0x7E for ch in limpio):
        raise ValueError("El nombre solo puede llevar letras sin tilde ni ñ, números, espacios y signos simples.")
    return limpio


def poner_nombre(carga: bytes, nombre: str) -> bytes:
    nombre = validar_nombre(nombre)
    if len(carga) < 4 + LARGO_NOMBRE:
        raise NoSoportado("la carga de la Performance es más corta de lo esperado")
    return carga[:4] + nombre.encode("ascii").ljust(LARGO_NOMBRE, b"\x00") + carga[4 + LARGO_NOMBRE:]
