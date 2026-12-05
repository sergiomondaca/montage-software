import sys, pickle, numpy as np, alinear_np as A, aprender, especiales as E
f = sys.argv[1]
regs, midis, res = pickle.load(open(f, "rb"))
L = A.lecturas(A.matriz(regs))
for (k, lo), (sz, nm, cands, vv) in sorted(res.items()):
    if cands: continue
    msg = "?"
    if sz == 2:
        # reinterpretar como nibbles: hi*16+lo a partir del valor 7 bits
        hi, lo7 = vv >> 7, vv & 0x7F
        vn = hi * 16 + lo7
        c = A.buscar(L, vn)
        if c: msg = f"nibbles {c[:2]}"
    if msg == "?" and sz == 1:
        b = E.bits_de_bits(L, vv)
        if b: msg = "bits " + " ".join(f"{x[0]}:{'c'+str(x[2]) if x[1] is None else str(x[1])+'.'+str(x[2])}" for x in b)
    print(k, lo, nm[:34], "->", msg)
