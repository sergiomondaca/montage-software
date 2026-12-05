import pickle, sys, numpy as np, pares, estructura, aprender, alinear_np as A
from collections import defaultdict
import os
v, ps = pares.cargar_todo(os.environ.get('VER'))
params = pickle.load(open("datalist/params.pkl", "rb"))
BLOQUES = {"31 0p": lambda p: [(0x31, 0x00 | p)], "31 1p": lambda p: [(0x31, 0x10 | p)], "31 2p": lambda p: [(0x31, 0x20 | p)],
           "31 3p": lambda p: [(0x31, 0x30 | p)], "31 4p": lambda p: [(0x31, 0x40 | p)], "31 5p": lambda p: [(0x31, 0x50 | p)],
           "31 6p": lambda p: [(0x31, 0x60 | p)], "37 0p": lambda p: [(0x37, p)], "38 0p": lambda p: [(0x38, p)],
           "38 1p": lambda p: [(0x38, 0x10 | p)]}
for H, k in ((0x32, "32 sp"), (0x33, "33 sp"), (0x34, "34 sp"), (0x35, "35 sp")):
    for s in range(8):
        BLOQUES[f"{k}#{s}"] = (lambda H, s: lambda p: [(H, s * 16 + p)])(H, s)
for c in range(8):
    BLOQUES[f"36 cp#{c}"] = (lambda c: lambda p: [(0x36, c * 16 + p)])(c)
regs, midis = [], []
for n, nm, c, d in ps:
    s = estructura.dividir(c)
    if not s:
        continue
    b = pares.bloques(d)
    np_ = len(s["partes"])
    for p, parte in enumerate(s["partes"]):
        ms = s["mseq_comun"]
        regs.append(parte["cab"] + parte["arp"] + ms[p] + ms[p + 1] + ms[0] + ms[-1])
        midis.append({k: bytes(b.get(f(p)[0] + (0,), b"")) for k, f in BLOQUES.items()})
print("partes muestra", len(regs))
L = A.lecturas(A.matriz(regs))
res = {}
for k in BLOQUES:
    tabla = k.split("#")[0]
    for lo, sz, nm in aprender.campos(params, tabla):
        if any(lo + sz > len(m[k]) for m in midis):
            continue
        vv = np.array([aprender.valor_midi(m[k], lo, sz) for m in midis])
        res[(k, lo)] = (sz, nm, A.buscar(L, vv), vv)
tot = len(res); uni = sum(1 for x in res.values() if len(x[2]) == 1); sin = [k for k, x in res.items() if not x[2]]
print("campos", tot, "únicos", uni, "ambiguos", tot - uni - len(sin), "sin", len(sin))
from collections import Counter
print("sin por bloque", Counter(k[0].split('#')[0] for k in sin))
pickle.dump((regs, midis, res), open(f"partes_al_{os.environ.get('VER')}.pkl", "wb"))
