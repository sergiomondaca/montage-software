"""Referencias de una Performance a waveforms del propio archivo.

Se leen de la "cola" de su entrada en EPFM: pares u16 big-endian (banco, número), ordenados y sin
repetir. El id de la waveform es (banco << 16) | número, el mismo que usa su entrada en EWFM.
En una librería el banco 1 es el propio archivo; otros bancos apuntan a lo que había en otras
ranuras cuando se creó el sonido (en un .X7A, cada ranura conserva su banco). Las waveforms de
fábrica no aparecen en la lista. Ver docs/formato/referencias.md.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

from .entradas import Entrada
from .waveforms import waveforms
from .ysfc import ArchivoYSFC, ErrorFormato


@dataclass(frozen=True)
class RefWaveform:
    banco: int
    numero: int

    @property
    def waveform_id(self) -> int:
        return (self.banco << 16) | self.numero


def referencias_waveform(entrada: Entrada) -> list[RefWaveform]:
    cola = entrada.cola
    if len(cola) % 4:
        raise ErrorFormato(f"la lista de waveforms de {entrada.nombre!r} tiene un largo inválido ({len(cola)} bytes)")
    return [RefWaveform(b, n) for b, n in struct.iter_unpack(">HH", cola)]


def faltantes(archivo: ArchivoYSFC, entrada: Entrada) -> list[RefWaveform]:
    """Waveforms que usa la Performance y que no están dentro del archivo."""
    presentes = {w.entrada.id for w in waveforms(archivo)}
    return [r for r in referencias_waveform(entrada) if r.waveform_id not in presentes]
