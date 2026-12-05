import os, pickle, numpy as np, pares, estructura, aprender, alinear_np as A, especiales as E
v, ps = pares.cargar_todo(os.environ.get("VER"))
regs, m38 = [], []
for n, nm, c, d in ps:
    s = estructura.dividir(c)
    if not s: continue
    b = pares.bloques(d)
    for p, parte in enumerate(s["partes"]):
        regs.append(b"".join(parte["elems"]))
        m38.append(bytes(b[(0x38, p, 0)]) + bytes(b[(0x38, 0x10 | p, 0)]))
M = A.matriz(regs); L = A.lecturas(M)
largo = len(regs[0]) // 8
for k in range(3):
    for j in range(9):
        vv = np.array([m[k * 9 + j] for m in m38])
        if vv.min() == vv.max():
            print(f"set {k+1} byte {j}: constante {vv[0]}"); continue
        bb = E.bits_de_bits(L, vv)
        txt = "?" if bb is None else " ".join(f"b{x[0]}:" + (f"c{x[2]}" if x[1] is None else f"e{x[1]//largo}+{x[1]%largo}.{x[2]}") for x in bb)
        c = A.buscar(L, vv)
        print(f"set {k+1} byte {j}: distintos {len(set(vv.tolist()))} directo {c[:2]} bits {txt}")
