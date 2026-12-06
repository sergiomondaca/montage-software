import os, pickle, numpy as np, pares, estructura, aprender, alinear_np as A
from collections import Counter
v, ps = pares.cargar_todo(os.environ.get("VER"))
params = pickle.load(open(os.environ.get("PARAMS", "params.pkl"), "rb"))
tablas = sorted({b for b, *_ in params if b.startswith("30 ")})
regs, midis = [], []
for n, nm, c, d in ps:
    s = estructura.dividir(c)
    if not s:
        continue
    b = pares.bloques(d)
    regs.append(b"".join(s["comun"]) + s["mseq_comun"][0] + s["mseq_comun"][-1])
    midis.append(b)
print("muestras", len(regs), "largo", len(regs[0]))
L = A.lecturas(A.matriz(regs))
res = {}
def direcciones(t):
    m = t.split()[1]
    if m in ("lm", "6m"):
        base = 0x00 if m == "lm" else 0x60
        return [(f"{t}#{i}", (0x30, base + i, 0)) for i in range(16 if m == "lm" else 8)]
    return [(t, (0x30, int(m, 16), 0))]
for t in tablas:
    for clave, dirm in direcciones(t):
        for lo, sz, nm in aprender.campos(params, t):
            if any(lo + sz > len(m.get(dirm, b"")) for m in midis):
                continue
            vv = np.array([aprender.valor_midi(m[dirm], lo, sz) for m in midis])
            res[(clave, lo)] = (sz, nm, A.buscar(L, vv), vv)
tot = len(res); uni = sum(1 for x in res.values() if len(x[2]) == 1); sin = [k for k, x in res.items() if not x[2]]
print("campos", tot, "únicos", uni, "ambiguos", tot - uni - len(sin), "sin", len(sin))
print("sin por bloque", Counter(k[0].split('#')[0] for k in sin))
pickle.dump((regs, midis, res), open(f"comun_al_{os.environ.get('VER')}.pkl", "wb"))
