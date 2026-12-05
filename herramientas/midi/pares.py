"""Carga pares (dump MIDI del teclado, carga DPFM del respaldo) de los sonidos de User 1."""
import pickle
from pathlib import Path
from montage_sonidos.ysfc import abrir_indices
from montage_sonidos.entradas import entradas, datos_de

RESPALDO = Path(r"C:\Users\sergi\OneDrive\Keyboard & Racks\Montage 7\Respaldos\MontageBackup.X7A")
PARES = Path(r"C:\Users\sergi\AppData\Local\MontageSonidos\pares_midi")

def cargar():
    a = abrir_indices(RESPALDO, extra=("DPFM",))
    perfs = entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version)
    out = []
    for nn in range(128):
        f = PARES / f"user1_{nn:03d}.pkl"
        if not f.exists():
            continue
        e = perfs[nn]
        out.append((nn, e.nombre.strip(), bytes(datos_de(a, "PFM", e)), pickle.load(open(f, "rb"))))
    return a.version, out

def bloques(dump):
    """{(H,M,L): datos} de cada mensaje (sin cabecera ni suma)."""
    return {tuple(x[8:11]): x[11:-2] for x in dump}

def cargar_todo(version=None):
    """Pares de User 1 más los de las librerías emparejadas: [(id, nombre, carga, dump)]."""
    v, out = cargar()
    if version and v != version:
        out = []
    libs = pickle.load(open(Path(__file__).with_name("libs_emparejadas.pkl"), "rb"))
    for slot, (ruta, pkls) in libs.items():
        a = abrir_indices(Path(ruta), extra=("DPFM",))
        if version and a.version != version:
            continue
        perfs = entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version)
        for i, f in enumerate(pkls):
            out.append((f"L{slot}-{i}", perfs[i].nombre.strip(), bytes(datos_de(a, "PFM", perfs[i])), pickle.load(open(f, "rb"))))
    return v, out
