"""Para campos sin correspondencia: prueba lectura en nibbles (tamaño 2) y composición bit a bit (tamaño 1)."""
import numpy as np, alinear_np as A

def nibbles(midis_bytes):
    return None

def por_bits(L, vv, bits=7):
    """[(bit, offset, modo)] con modo 'eq' (byte == bit) o 'nz' (byte != 0) o 'not' (byte == 0); None si algún bit no aparece."""
    u8 = L["u8"]
    out = []
    for b in range(bits):
        t = (vv >> b) & 1
        if t.min() == t.max():
            out.append((b, None, int(t[0])))      # constante en todas las muestras
            continue
        hallado = None
        for modo, X in (("eq", u8), ("nz", (u8 != 0).astype(np.int64)), ("not", (u8 == 0).astype(np.int64))):
            ok = np.nonzero(np.all(X == t[:, None], axis=0))[0]
            if len(ok):
                hallado = (b, int(ok[0]), modo, len(ok)); break
        if not hallado:
            return None
        out.append(hallado)
    return out

def bits_de_bits(L, vv, bits=7):
    """Cada bit MIDI desde un bit DPFM (offset, j). [(b, o, j)] o (b, None, constante). None si falla algún bit."""
    u8 = L["u8"]
    planos = [((u8 >> j) & 1) for j in range(8)]
    out = []
    for b in range(bits):
        t = (vv >> b) & 1
        if t.min() == t.max():
            out.append((b, None, int(t[0]))); continue
        hall = None
        for j in range(8):
            ok = np.nonzero(np.all(planos[j] == t[:, None], axis=0))[0]
            if len(ok):
                hall = (b, int(ok[0]), j); break
            ok = np.nonzero(np.all(planos[j] != t[:, None], axis=0))[0]
            if len(ok):
                hall = (b, int(ok[0]), -j - 1); break    # invertido
        if not hall:
            return None
        out.append(hall)
    return out

def dependencia(M, vv, cerca=None, ancho=2):
    """Offsets (o..o+ancho-1) cuyo contenido determina vv (función). Devuelve [(o, n_claves)] ordenado."""
    out = []
    n = M.shape[1] - ancho
    for o in range(n):
        claves = M[:, o]
        for k in range(1, ancho):
            claves = claves * 256 + M[:, o + k]
        # función: cada clave -> un solo valor
        orden = np.lexsort((vv, claves))
        c, v = claves[orden], vv[orden]
        mismo = c[1:] == c[:-1]
        if np.any(mismo & (v[1:] != v[:-1])):
            continue
        out.append((o, int(len(np.unique(claves)))))
    out.sort(key=lambda t: (-t[1], abs(t[0] - cerca) if cerca is not None else t[0]))
    return out
