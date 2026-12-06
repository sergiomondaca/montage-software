"""Campos sin correspondencia exacta: mejor candidato y su acierto."""
import pickle, sys, numpy as np, alinear_np as A
regs, midis, res = pickle.load(open(sys.argv[1], "rb"))
L = A.lecturas(A.matriz(regs))
filas = []
for k, (sz, nm, cands, vv) in res.items():
    if cands:
        continue
    ok, kk = A.mejor(L, vv)
    filas.append((ok / len(vv), k, nm[:30], kk, len(set(vv.tolist()))))
filas.sort(reverse=True)
import collections
print("acierto >=99%:", sum(f[0] >= .99 for f in filas), " 90-99%:", sum(.9 <= f[0] < .99 for f in filas), " <90%:", sum(f[0] < .9 for f in filas))
for f in filas[-int(sys.argv[2]):]:
    print(f"{f[0]:.2f}", f[1], f[2], f[3], "distintos", f[4])
