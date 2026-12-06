"""Traduce cada par con el traductor de la aplicación y compara la secuencia completa con el dump del teclado.

Uso: python probar_e2e.py [4.0.5|4.0.2]
"""
import sys
from collections import Counter

import pares
from montage_sonidos.midi_traductor import NoSoportado, dpfm_a_midi

ver = sys.argv[1] if len(sys.argv) > 1 else "4.0.5"
v, ps = pares.cargar_todo(ver)
total = sop = exactos = 0
motivos, difs = Counter(), Counter()
for sid, nm, c, d in ps:
    total += 1
    cab, pie = tuple(d[0][8:11]), tuple(d[-1][8:11])
    try:
        ranura = int(str(sid)[1:].split("-")[0]) if str(sid).startswith("L") else None
        msgs = dpfm_a_midi(c, ver, cabecera=cab, pie=pie, ranura_propia=ranura)
    except NoSoportado as e:
        motivos[str(e).split(":")[-1].split("(")[0].strip()[:60]] += 1
        continue
    sop += 1
    if msgs == list(d):
        exactos += 1
    else:
        a = {bytes(x[8:11]): x for x in msgs}
        b = {bytes(x[8:11]): x for x in d}
        for k in set(a) | set(b):
            if a.get(k) != b.get(k):
                difs[k.hex(" ")[:5]] += 1
print(f"[{ver}] sonidos {total}; soportados {sop}; idénticos al teclado {exactos}")
print("  motivos de no soporte:", motivos.most_common(6))
print("  bloques distintos:", difs.most_common(10))
