"""Busca para cada parámetro MIDI de un bloque el campo DPFM que lo reproduce en todas las muestras."""
import pickle
from collections import defaultdict

def campos(params, bloque):
    vistos = {}
    for b, lo, sz, rest, pg in params:
        if b == bloque and lo not in vistos:
            vistos[lo] = (sz, rest)
    return sorted((lo, sz, r) for lo, (sz, r) in vistos.items())

def valor_midi(datos, lo, sz):
    v = 0
    for k in range(sz):
        v = v * 128 + datos[lo + k]
    return v

LECTORES = {
    "u8": lambda r, o: r[o] if o < len(r) else None,
    "u16le": lambda r, o: r[o] | r[o + 1] << 8 if o + 1 < len(r) else None,
    "u16be": lambda r, o: r[o] << 8 | r[o + 1] if o + 1 < len(r) else None,
}

def alinear(muestras, cs):
    """muestras: [(registro_dpfm, datos_midi_del_bloque)]. Devuelve {lo: [(lector, offset)]} con todos los candidatos."""
    largo = len(muestras[0][0])
    out = {}
    for lo, sz, nombre in cs:
        cands = []
        for lec, f in LECTORES.items():
            for o in range(largo):
                if all(f(r, o) == valor_midi(m, lo, sz) for r, m in muestras):
                    cands.append((lec, o))
        out[lo] = cands
    return out
