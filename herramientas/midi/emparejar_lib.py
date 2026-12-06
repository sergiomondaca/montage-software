"""Asocia cada librería leída del teclado con el .X7L del catálogo que tiene los mismos nombres en el mismo orden."""
import pickle, sqlite3, sys
from collections import defaultdict
from pathlib import Path
from montage_sonidos.config import carpeta_datos

PARES = Path(r"C:\Users\sergi\AppData\Local\MontageSonidos\pares_midi")
def nombre(r):
    return next(x[11:31].split(b"\0")[0].decode("ascii", "replace") for x in r if x[8:11] == bytes([0x30, 0x40, 0]))
slots = defaultdict(list)       # slot de librería -> [(archivo pkl, nombre)]
for f in sorted(PARES.glob("m*.pkl")):
    b, nn = int(f.stem[1:3], 16), int(f.stem[4:])
    slot = (b - 0x28) // 5 + 1
    slots[slot].append((f, nombre(pickle.load(open(f, "rb"))).strip()))
con = sqlite3.connect(carpeta_datos() / "catalogo.sqlite")
arch = defaultdict(list)
for aid, ruta, nom in con.execute("SELECT a.id, a.ruta, p.nombre FROM performances p JOIN archivos a ON a.id=p.archivo_id "
                                   "WHERE a.extension='.X7L' AND a.error IS NULL ORDER BY a.id, p.indice"):
    arch[(aid, ruta)].append(nom.strip())
res = {}
for slot, lst in sorted(slots.items()):
    noms = [n for _, n in lst]
    cands = [k for k, v in arch.items() if v[:len(noms)] == noms]
    print(slot, len(noms), noms[0], "->", [Path(r).name for _, r in cands][:3])
    if cands:
        res[slot] = (cands[0][1], [f for f, _ in lst])
pickle.dump(res, open("libs_emparejadas.pkl", "wb"))
