import pickle, pares, recorrer, aprender, collections
import os
v, ps = pares.cargar_todo(os.environ.get('VER'))
params = pickle.load(open("datalist/params.pkl", "rb"))
L = 149 if os.environ.get('VER') == '4.0.5' else 146
mu = []
for n, nm, c, d in ps:
    r = [x for x in recorrer.recorrer(c) if x[0] == "R" and x[2] == L]
    b = pares.bloques(d)
    partes = sorted({k[1] & 0x0F for k in b if k[0] == 0x41})
    if len(r) != 8 * len(partes):
        continue
    for i, p in enumerate(partes):
        for e in range(8):
            reg = c[r[i * 8 + e][1]: r[i * 8 + e][1] + L]
            mu.append((reg, bytes(b[(0x41, e * 16 + p, 0)]) + bytes(b[(0x42, e * 16 + p, 0)])))
print("muestras", len(mu))
cs = [(lo, sz, nm) for lo, sz, nm in aprender.campos(params, "41 ep")] + \
     [(103 + lo, sz, nm) for lo, sz, nm in aprender.campos(params, "42 ep") if lo + sz <= 70]
al = aprender.alinear(mu, cs)
sin = [(lo, nm[:30]) for lo, sz, nm in cs if not al[lo]]
uni = sum(1 for lo in al if len(al[lo]) == 1)
print("campos", len(cs), "únicos", uni, "ambiguos", sum(1 for lo in al if len(al[lo]) > 1), "sin candidato", len(sin))
for s in sin: print("  sin:", s)
pickle.dump((mu, cs, al), open(f"elem_al_{os.environ.get('VER')}.pkl", "wb"))
