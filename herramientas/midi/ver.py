"""Muestra, para un campo, valor MIDI frente a los bytes DPFM alrededor del mejor offset, en muestras que fallan."""
import sys, pickle, numpy as np, alinear_np as A, mapa as M
f, k, lo = sys.argv[1], sys.argv[2], int(sys.argv[3], 0)
regs, midis, res = pickle.load(open(f, "rb"))
L = A.lecturas(A.matriz(regs))
sz, nm, cands, vv = res[(k, lo)]
ok, (lec, o) = A.mejor(L, vv)
print(nm[:60], "| mejor", lec, o, ok, "/", len(vv))
vis = set()
for i in np.nonzero(L[lec][:, o] != vv)[0][:400]:
    clave = (int(vv[i]), regs[i][o - 2:o + 3].hex(" "))
    if clave in vis: continue
    vis.add(clave)
    print("  MIDI", int(vv[i]), hex(int(vv[i])), " DPFM[o-2..o+2]", clave[1])
    if len(vis) >= int(sys.argv[4] if len(sys.argv) > 4 else 8): break
