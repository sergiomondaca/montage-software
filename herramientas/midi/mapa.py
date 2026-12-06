"""Elige un campo DPFM por parámetro MIDI: únicos como anclas, ambiguos por orden entre anclas."""
import numpy as np, alinear_np as A
from collections import defaultdict

def elegir(res, L=None):
    por_bloque = defaultdict(list)
    for (k, lo), x in res.items():
        por_bloque[k].append((lo, x))
    mapa = {}
    for k, campos in por_bloque.items():
        campos.sort(key=lambda t: t[0])
        fijo = {lo: x[2][0] for lo, x in campos if len(x[2]) == 1}
        los = [lo for lo, _ in campos]
        prev = -1
        for i, (lo, (sz, nm, cands, vv)) in enumerate(campos):
            if lo in fijo:
                mapa[(k, lo)] = fijo[lo]; prev = fijo[lo][1]; continue
            sig = next((fijo[l][1] for l in los[i + 1:] if l in fijo), 10 ** 9)
            if not cands:
                if L is None:
                    continue
                ok, best = A.mejor(L, vv)
                if best: mapa[(k, lo)] = best
                continue
            pref = "u8" if sz == 1 or True else "u16le"
            dentro = [c for c in cands if prev < c[1] < sig]
            pool = dentro or cands
            c = min(pool, key=lambda c: (c[0] != pref, abs(c[1] - (prev + 1))))
            mapa[(k, lo)] = c; prev = c[1]
    return mapa

def evaluar(res, mapa, L):
    """Fracción de muestras con el bloque completo correcto, por bloque."""
    por_bloque = defaultdict(list)
    for (k, lo), (sz, nm, cands, vv) in res.items():
        if (k, lo) in mapa:
            lec, o = mapa[(k, lo)]
            por_bloque[k].append(L[lec][:, o] == vv)
        else:
            por_bloque[k].append(np.zeros(len(vv), bool))
    return {k: float(np.all(np.array(v), axis=0).mean()) for k, v in por_bloque.items()}
