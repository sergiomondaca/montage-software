"""Waveforms de un archivo: entradas EWFM y sus muestras en EWIM (mismo id)."""
from __future__ import annotations

from dataclasses import dataclass

from .entradas import Entrada, entradas
from .ysfc import ArchivoYSFC


@dataclass
class Waveform:
    indice: int
    nombre: str
    entrada: Entrada
    muestras: list[Entrada]
    tam_muestras: int

    @property
    def numero(self) -> int:
        """Número con que la referencian las Performances (parte baja del id)."""
        return self.entrada.id & 0xFFFF


def _entradas_de(archivo: ArchivoYSFC, id_: str) -> list[Entrada]:
    bloque = next((b for b in archivo.bloques if b.id == id_), None)
    return entradas(bloque, archivo.version) if bloque else []


def waveforms(archivo: ArchivoYSFC) -> list[Waveform]:
    por_id: dict[int, list[Entrada]] = {}
    for e in _entradas_de(archivo, "EWIM"):
        por_id.setdefault(e.id, []).append(e)
    lista = []
    for e in _entradas_de(archivo, "EWFM"):
        muestras = por_id.get(e.id, [])
        nombre = e.nombre_largo.split(":", 1)[1] if ":" in e.nombre_largo else e.nombre_largo
        lista.append(Waveform(e.indice, nombre, e, muestras, sum(m.tam_datos for m in muestras)))
    return lista
