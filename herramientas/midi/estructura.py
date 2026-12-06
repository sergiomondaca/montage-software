"""Divide la carga DPFM de una Performance con solo partes normales (AWM) en regiones."""
import struct

def _rec(c, p):
    n = struct.unpack_from(">I", c, p)[0]
    return c[p + 4:p + 4 + n], p + 4 + n

def dividir(c):
    """{'comun': [registros], 'partes': [{'cab','elems','mseq','arp'}], 'extra': [...]} o None si no es solo AWM."""
    p, comun = 0, []
    for _ in range(5):
        r, p = _rec(c, p); comun.append(r)
    n = struct.unpack_from(">I", c, p)[0]; p += 4
    cabs = []
    for _ in range(n):
        r, p = _rec(c, p); cabs.append(r)
    for _ in range(2):
        r, p = _rec(c, p); comun.append(r)
    elems, tipos, fmc = [], [], []
    for _ in range(n):
        tipo, cnt = struct.unpack_from(">II", c, p); p += 8
        if (tipo, cnt) not in ((0, 8), (0, 4), (1, 73), (2, 8)):
            return None
        es = []
        for _ in range(cnt):
            r, p = _rec(c, p); es.append(r)
        extra = None
        if tipo == 2:
            ultimo, p = _rec(c, p)         # FM: el 1.er registro es el común; los operadores 1–8 son los otros 8
            extra, es = es[0], es[1:] + [ultimo]
        elems.append(es); tipos.append(tipo); fmc.append(extra)
    for _ in range(2):
        r, p = _rec(c, p); comun.append(r)
    mseq = []
    for _ in range(n + 1):
        r, p = _rec(c, p); mseq.append(r)
    r, p = _rec(c, p); comun.append(r)
    arps = []
    for _ in range(n):
        r, p = _rec(c, p); arps.append(r)
    if p != len(c):
        return None
    return {"comun": comun, "mseq_comun": mseq, "partes": [
        {"cab": cabs[i], "elems": elems[i], "arp": arps[i], "tipo": tipos[i], "fm": fmc[i]} for i in range(n)]}
