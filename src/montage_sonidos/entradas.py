"""Registros de los bloques E* (índice, "Entr") y D* (datos, "Data").

Bloque: id(4) + u32 tamaño (= largo del bloque - 8) + u32 nº registros + registros.
Entr:   "Entr" + u32 largo + cuerpo
        cuerpo = u32 tam_datos, u32 offset_datos (relativo al inicio del bloque D*, apunta a su
        registro "Data"), u32 id, 6 bytes de banderas, nombre_largo\\0, nombre\\0, cola.
        En EPFM la cola es la lista de waveforms usadas: pares u16 (banco, número).
Data:   "Data" + u32 largo + carga
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

from .ysfc import ArchivoYSFC, Bloque, ErrorFormato

CABECERA_BLOQUE = 12
FIJO_ENTR = 18
FIJO_ENTR_404 = 22


def largo_fijo(version: str) -> int:
    """Desde 4.0.4 las entradas llevan 4 bytes más tras las banderas."""
    try:
        partes = tuple(int(x) for x in version.split("."))
    except ValueError:
        return FIJO_ENTR
    return FIJO_ENTR_404 if partes >= (4, 0, 4) else FIJO_ENTR


@dataclass
class Entrada:
    indice: int
    tam_datos: int
    offset_datos: int
    campos: bytes  # id (4) + banderas (6, o 10 desde 4.0.4)
    nombre_largo: str
    nombre: str
    cola: bytes
    crudo: bytes

    @property
    def id(self) -> int:
        return struct.unpack_from(">I", self.campos, 0)[0]

    @property
    def banderas(self) -> bytes:
        return self.campos[4:]


@dataclass
class RegistroDatos:
    indice: int
    carga: memoryview
    crudo: memoryview


def _registros(bloque: Bloque, etiqueta: bytes):
    d = bloque.datos
    if len(d) < CABECERA_BLOQUE:
        raise ErrorFormato(f"bloque {bloque.id} demasiado corto", offset=bloque.offset)
    n = struct.unpack_from(">I", d, 8)[0]
    pos = CABECERA_BLOQUE
    for i in range(n):
        if pos + 8 > len(d) or d[pos:pos + 4].tobytes() != etiqueta:
            raise ErrorFormato(f"registro {i} del bloque {bloque.id} no empieza con {etiqueta.decode()}",
                               offset=bloque.offset + pos)
        largo = struct.unpack_from(">I", d, pos + 4)[0]
        fin = pos + 8 + largo
        if fin > len(d):
            raise ErrorFormato(f"registro {i} del bloque {bloque.id} se sale del bloque",
                               offset=bloque.offset + pos)
        yield i, d[pos + 8:fin], d[pos:fin]
        pos = fin


def _cadena(cuerpo: bytes, pos: int, bloque: Bloque) -> tuple[str, int]:
    fin = cuerpo.find(b"\x00", pos)
    if fin < 0:
        raise ErrorFormato(f"nombre sin terminar en el bloque {bloque.id}", offset=bloque.offset)
    return cuerpo[pos:fin].decode("latin-1"), fin + 1


def entradas(bloque: Bloque, version: str = "") -> list[Entrada]:
    if not bloque.id.startswith("E"):
        raise ErrorFormato(f"{bloque.id} no es un bloque de índice (E*)", offset=bloque.offset)
    fijo = largo_fijo(version)
    lista = []
    for i, cuerpo, crudo in _registros(bloque, b"Entr"):
        c = cuerpo.tobytes()
        if len(c) < fijo:
            raise ErrorFormato(f"entrada {i} del bloque {bloque.id} demasiado corta", offset=bloque.offset)
        tam, off = struct.unpack_from(">II", c, 0)
        largo, p = _cadena(c, fijo, bloque)
        nombre, p = _cadena(c, p, bloque)
        lista.append(Entrada(i, tam, off, c[8:fijo], largo, nombre, c[p:], crudo.tobytes()))
    return lista


def registros_datos(bloque: Bloque) -> list[RegistroDatos]:
    if not bloque.id.startswith("D"):
        raise ErrorFormato(f"{bloque.id} no es un bloque de datos (D*)", offset=bloque.offset)
    return [RegistroDatos(i, carga, crudo) for i, carga, crudo in _registros(bloque, b"Data")]


def _bloque(id_: str, registros: list[bytes]) -> bytes:
    cuerpo = struct.pack(">I", len(registros)) + b"".join(registros)
    return id_.encode("ascii") + struct.pack(">I", len(cuerpo)) + cuerpo


def serializar_entradas(id_: str, lista: list[Entrada]) -> bytes:
    regs = []
    for e in lista:
        cuerpo = (struct.pack(">II", e.tam_datos, e.offset_datos) + e.campos
                  + e.nombre_largo.encode("latin-1") + b"\x00" + e.nombre.encode("latin-1") + b"\x00" + e.cola)
        regs.append(b"Entr" + struct.pack(">I", len(cuerpo)) + cuerpo)
    return _bloque(id_, regs)


def serializar_datos(id_: str, lista: list[RegistroDatos]) -> bytes:
    return _bloque(id_, [b"Data" + struct.pack(">I", len(r.carga)) + bytes(r.carga) for r in lista])


def datos_de(archivo: ArchivoYSFC, tipo: str, entrada: Entrada) -> memoryview:
    bloque = next((b for b in archivo.bloques if b.id == "D" + tipo), None)
    if bloque is None:
        raise ErrorFormato(f"el archivo no tiene bloque D{tipo}")
    pos = entrada.offset_datos
    d = bloque.datos
    if pos + 8 > len(d) or d[pos:pos + 4].tobytes() != b"Data":
        raise ErrorFormato(f"la entrada {entrada.nombre!r} no apunta a un registro de datos",
                           offset=bloque.offset + pos)
    largo = struct.unpack_from(">I", d, pos + 4)[0]
    return d[pos + 8:pos + 8 + largo]
