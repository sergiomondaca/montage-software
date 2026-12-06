import pickle, sys, aprender
from collections import Counter
mu, cs, al = pickle.load(open(sys.argv[1], "rb"))
largo = len(mu[0][0])
for lo, sz, nm in cs:
    if al[lo]:
        continue
    mejor = []
    for lec, f in aprender.LECTORES.items():
        for o in range(largo):
            ok = sum(f(r, o) == aprender.valor_midi(m, lo, sz) for r, m in mu)
            mejor.append((ok, lec, o))
    mejor.sort(reverse=True)
    vals = Counter(aprender.valor_midi(m, lo, sz) for r, m in mu)
    print(lo, nm[:28], "valores MIDI", dict(vals.most_common(4)), "mejor", mejor[:2], "de", len(mu))
