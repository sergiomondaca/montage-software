"""Aprende con la mitad de los sonidos y traduce la otra mitad; informa soporte y exactitud por nivel.

Uso: VER=4.0.5 python validar.py [comun|parte|elemento] [todo]
  'todo' aprende y evalúa con todos los sonidos (comprueba que el mapa reproduce lo aprendido).
"""
import os
import sys
import zlib
from collections import Counter

import muestras as MU
import pares
from aprender_mapa import Mapa


def normalizar(nivel, regs, midis, ids):
    """Quita lo que depende del estado del teclado y no del archivo."""
    keep = []
    for i, (r, m, sid) in enumerate(zip(regs, midis, ids)):
        if nivel in ("elemento", "tecla"):
            m = dict(m)
            clave = "41 ep" if nivel == "elemento" else "5p kk"
            a = bytearray(m[clave])
            banco_archivo = r[1]
            if str(sid).startswith("L"):
                slot = int(sid[1:].split("-")[0])
                if a[1] == slot + 1 and banco_archivo == 1:
                    a[1] = 1                      # "esta librería" en el archivo = su ranura en el teclado
            elif banco_archivo >= 2:
                continue                          # User con waveform de librería no cargada: el teclado apaga el elemento
            m[clave] = bytes(a)
        keep.append((r, m, sid))
    return [k[0] for k in keep], [k[1] for k in keep], [k[2] for k in keep]


def main():
    nivel = sys.argv[1]
    todo = len(sys.argv) > 2 and sys.argv[2] == "todo"
    v, ps = pares.cargar_todo(os.environ.get("VER"))
    regs, midis, ids = normalizar(nivel, *MU.construir(nivel, ps))
    cs = MU.campos_validos(nivel, midis)
    prueba = lambda sid: (zlib.crc32(str(sid).encode()) & 1) == 1
    ent = [i for i, s in enumerate(ids) if todo or not prueba(s)]
    tst = [i for i, s in enumerate(ids) if todo or prueba(s)]
    mapa = Mapa()
    reg = 149 if os.environ.get('VER') != '4.0.2' else 146
    hasta = {'elemento': reg, 'tecla': reg, 'operador': 51, 'fmcomun': 70, 'elemento_vacio': 0}.get(nivel)
    mapa.aprender([regs[i] for i in ent], [midis[i] for i in ent], cs, hasta)
    tipos = Counter(r[0] for _, r in mapa.reglas.values())
    import alinear_np as A
    L = A.lecturas(A.matriz([regs[i] for i in ent]))
    amb = 0
    for (k, lo), (sz, r) in mapa.reglas.items():
        if r[0] == "directo":
            vv = __import__("numpy").array([__import__("aprender_mapa").valor_midi(midis[i][k], lo, sz) for i in ent])
            if len(A.buscar(L, vv)) > 1:
                amb += 1
    print(f"  directos ambiguos (elegidos por orden): {amb}")
    largos = {c[0]: len(midis[0][c[0]]) for c in cs}
    sop = exact = 0
    motivos, fallos, bytes_mal = Counter(), Counter(), Counter()
    for i in tst:
        mot = mapa.soporta(regs[i])
        if mot:
            motivos[mot.split(" con valor")[0].split(":")[0]] += 1
            continue
        sop += 1
        t = mapa.traducir(regs[i], largos)
        malos = [k for k in largos if t[k] != midis[i][k]]
        if not malos:
            exact += 1
        for k in malos:
            fallos[k] += 1
            for j in range(len(t[k])):
                if t[k][j] != midis[i][k][j]:
                    bytes_mal[(k, j, mapa.reglas.get((k, j), (0, ("?",)))[1][0])] += 1
    print(f"[{v} {nivel}] muestras aprendidas {len(ent)}, probadas {len(tst)}; campos {len(cs)} reglas {dict(tipos)}")
    print(f"  soportadas {sop}/{len(tst)}; exactas entre soportadas {exact}/{sop}")
    print("  motivos de no soporte:", motivos.most_common(6))
    print("  bloques con diferencias:", fallos.most_common(8))
    print("  bytes con diferencias:", bytes_mal.most_common(8))
    return mapa


if __name__ == "__main__":
    main()
