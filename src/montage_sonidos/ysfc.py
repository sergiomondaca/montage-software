"""Contenedor YSFC de los archivos .X7* del MONTAGE.

Estructura (enteros big-endian), ver docs/formato/ysfc.md:
  0x00  "YAMAHA-YSFC" (16 bytes)      0x10  versión ASCII (16 bytes)
  0x20  u32 tamaño del catálogo       0x30  u32 tamaño del área de relleno
  0x40  catálogo: (id 4 ASCII, offset u32) × n
  luego el área de relleno y los bloques, uno tras otro.
"""
from __future__ import annotations

import mmap
import struct
from dataclasses import dataclass
from pathlib import Path

MAGIA = b"YAMAHA-YSFC"
INICIO_CATALOGO = 0x40


class ErrorFormato(Exception):
    def __init__(self, mensaje: str, ruta: str | None = None, offset: int | None = None):
        partes = [mensaje]
        if ruta:
            partes.append(f"archivo: {ruta}")
        if offset is not None:
            partes.append(f"offset: 0x{offset:X}")
        super().__init__(" — ".join(partes))
        self.ruta = ruta
        self.offset = offset


@dataclass
class Bloque:
    id: str
    offset: int
    datos: memoryview


@dataclass
class ArchivoYSFC:
    version: str
    cabecera: bytes
    bloques: list[Bloque]


def _u32(datos, pos: int) -> int:
    return struct.unpack_from(">I", datos, pos)[0]


def leer_ysfc(datos: bytes | memoryview, ruta: str | None = None) -> ArchivoYSFC:
    vista = memoryview(datos)
    if len(vista) < INICIO_CATALOGO or bytes(vista[:len(MAGIA)]) != MAGIA:
        raise ErrorFormato("no es un archivo YSFC del MONTAGE", ruta, 0)
    version = bytes(vista[0x10:0x20]).rstrip(b"\x00").decode("ascii", "replace")
    cat_tam = _u32(vista, 0x20)
    relleno = _u32(vista, 0x30)
    fin_cat = INICIO_CATALOGO + cat_tam
    if cat_tam % 8 or fin_cat > len(vista):
        raise ErrorFormato("catálogo de bloques inválido", ruta, 0x20)

    entradas: list[tuple[str, int]] = []
    for pos in range(INICIO_CATALOGO, fin_cat, 8):
        id_ = bytes(vista[pos:pos + 4]).decode("ascii", "replace")
        off = _u32(vista, pos + 4)
        if off >= len(vista):
            raise ErrorFormato(f"el bloque {id_} apunta fuera del archivo", ruta, off)
        entradas.append((id_, off))

    inicio_bloques = fin_cat + relleno
    if entradas and min(o for _, o in entradas) != inicio_bloques:
        inicio_bloques = min(o for _, o in entradas)
    ordenados = sorted(o for _, o in entradas) + [len(vista)]
    bloques = []
    for id_, off in entradas:
        fin = ordenados[ordenados.index(off) + 1]
        if bytes(vista[off:off + 4]).decode("ascii", "replace") != id_:
            raise ErrorFormato(f"en el offset del bloque {id_} no está su identificador", ruta, off)
        bloques.append(Bloque(id_, off, vista[off:fin]))
    return ArchivoYSFC(version, bytes(vista[:inicio_bloques]), bloques)


def abrir_ysfc(ruta: Path) -> ArchivoYSFC:
    with open(ruta, "rb") as f:
        if f.seek(0, 2) == 0:
            raise ErrorFormato("el archivo está vacío", str(ruta), 0)
        mapa = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    return leer_ysfc(memoryview(mapa), str(ruta))


def abrir_indices(ruta: Path, extra: tuple[str, ...] = ()) -> ArchivoYSFC:
    """Lee solo la cabecera y los bloques de índice (E*), más los de `extra` (p. ej. "DPFM"), con
    lectura normal (sin mmap).

    Sirve para verificar o catalogar sin cargar muestras y sin dejar el archivo bloqueado.
    """
    ruta_txt = str(ruta)
    with open(ruta, "rb") as f:
        tam = f.seek(0, 2)
        f.seek(0)
        cab = f.read(INICIO_CATALOGO)
        if len(cab) < INICIO_CATALOGO or cab[:len(MAGIA)] != MAGIA:
            raise ErrorFormato("no es un archivo YSFC del MONTAGE", ruta_txt, 0)
        cat_tam = _u32(cab, 0x20)
        catalogo = f.read(cat_tam)
        if cat_tam % 8 or len(catalogo) != cat_tam:
            raise ErrorFormato("catálogo de bloques inválido o archivo truncado", ruta_txt, 0x20)
        entradas_cat = [(catalogo[p:p + 4].decode("ascii", "replace"), _u32(catalogo, p + 4))
                        for p in range(0, cat_tam, 8)]
        for id_, off in entradas_cat:
            if off >= tam:
                raise ErrorFormato(f"el bloque {id_} apunta fuera del archivo", ruta_txt, off)
        ordenados = sorted(o for _, o in entradas_cat) + [tam]
        inicio_bloques = ordenados[0] if entradas_cat else INICIO_CATALOGO + cat_tam
        f.seek(0)
        cabecera = f.read(inicio_bloques)
        bloques = []
        for id_, off in entradas_cat:
            if not id_.startswith("E") and id_ not in extra:
                continue
            fin = ordenados[ordenados.index(off) + 1]
            f.seek(off)
            datos = f.read(fin - off)
            if datos[:4].decode("ascii", "replace") != id_:
                raise ErrorFormato(f"en el offset del bloque {id_} no está su identificador", ruta_txt, off)
            bloques.append(Bloque(id_, off, memoryview(datos)))
    version = cabecera[0x10:0x20].rstrip(b"\x00").decode("ascii", "replace")
    return ArchivoYSFC(version, cabecera, bloques)


def escribir_ysfc(archivo: ArchivoYSFC) -> bytes:
    cab = archivo.cabecera
    cat_tam_orig = _u32(cab, 0x20)
    relleno = cab[INICIO_CATALOGO + cat_tam_orig:]
    cat_tam = 8 * len(archivo.bloques)
    pos = INICIO_CATALOGO + cat_tam + len(relleno)
    catalogo = bytearray()
    for b in archivo.bloques:
        catalogo += b.id.encode("ascii") + struct.pack(">I", pos)
        pos += len(b.datos)
    inicio = bytearray(cab[:INICIO_CATALOGO])
    inicio[0x20:0x24] = struct.pack(">I", cat_tam)
    inicio[0x30:0x34] = struct.pack(">I", len(relleno))
    return bytes(inicio) + bytes(catalogo) + relleno + b"".join(bytes(b.datos) for b in archivo.bloques)
