import sys, pickle, alinear_np as A, mapa as M
for f in sys.argv[1:]:
    regs, midis, res = pickle.load(open(f, "rb"))
    L = A.lecturas(A.matriz(regs))
    m = M.elegir(res, L)
    ev = M.evaluar(res, m, L)
    malos = {k: round(v, 2) for k, v in sorted(ev.items()) if v < 1}
    print(f, "bloques", len(ev), "perfectos", sum(v == 1 for v in ev.values()), "imperfectos:", malos)
