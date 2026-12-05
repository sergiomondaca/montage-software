"""Alineación vectorizada: para cada campo MIDI (valor por muestra) busca offsets DPFM que lo reproducen."""
import numpy as np

def matriz(regs):
    L = max(len(r) for r in regs)
    M = np.zeros((len(regs), L + 1), dtype=np.int64)
    for i, r in enumerate(regs):
        M[i, :len(r)] = list(r)
    return M

def lecturas(M):
    u8 = M[:, :-1]
    le = M[:, :-1] | (M[:, 1:] << 8)
    be = (M[:, :-1] << 8) | M[:, 1:]
    s8 = np.where(u8 >= 128, u8 - 256, u8)
    return {"u8": u8, "u16le": le, "u16be": be, "u8+64": s8 + 64, "u8+128": (u8 + 128) & 0xFF}

def buscar(L, v):
    """v: vector de valores MIDI por muestra. Devuelve [(lector, offset)]."""
    out = []
    for k, A in L.items():
        ok = np.all(A == v[:, None], axis=0)
        out += [(k, int(o)) for o in np.nonzero(ok)[0]]
    return out

def mejor(L, v):
    best = (0, None)
    for k, A in L.items():
        s = (A == v[:, None]).sum(axis=0)
        o = int(s.argmax())
        if s[o] > best[0]:
            best = (int(s[o]), (k, o))
    return best
