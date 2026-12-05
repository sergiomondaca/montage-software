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
    elif version == "4.0.5":
        return v, out + cargar_respaldo_nuevo()[1]
    libs = pickle.load(open(Path(__file__).with_name("libs_emparejadas.pkl"), "rb"))
    for slot, (ruta, pkls) in libs.items():
        a = abrir_indices(Path(ruta), extra=("DPFM",))
        if version and a.version != version:
            continue
        perfs = entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version)
        for i, f in enumerate(pkls):
            out.append((f"L{slot}-{i}", perfs[i].nombre.strip(), bytes(datos_de(a, "PFM", perfs[i])), pickle.load(open(f, "rb"))))
    return v, out


def cargar_respaldo_libs():
    """Pares 4.0.5 extra: copias de librerías dentro del respaldo que hoy están cargadas en el teclado."""
    a = abrir_indices(RESPALDO, extra=("DPFM",))
    perfs = entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version)
    nombres = [e.nombre.strip() for e in perfs]
    libs = pickle.load(open(Path(__file__).with_name("libs_emparejadas.pkl"), "rb"))
    out = []
    for slot, (ruta, pkls) in libs.items():
        dumps = [pickle.load(open(f, "rb")) for f in pkls]
        noms = [next(x[11:31].split(b"\0")[0].decode("ascii", "replace") for x in d if x[8:11] == bytes([0x30, 0x40, 0])).strip() for d in dumps]
        for ini in range(len(nombres) - len(noms) + 1):
            if ini >= 71 and nombres[ini:ini + len(noms)] == noms:      # después de los sonidos de User
                for i, d in enumerate(dumps):
                    e = perfs[ini + i]
                    out.append((f"R{slot}-{i}", e.nombre.strip(), bytes(datos_de(a, "PFM", e)), d))
                break
    return out


RESPALDO_NUEVO = RESPALDO.with_name("MontageBackupno.X7A")


def _nombre_dump(d):
    return next(x[11:31].split(b"\0")[0].decode("ascii", "replace") for x in d if x[8:11] == bytes([0x30, 0x40, 0])).strip()


def cargar_respaldo_nuevo():
    """Pares 4.0.5 del respaldo del 2026-12-05: cada librería leída del teclado (por ranura) con su copia en el respaldo."""
    a = abrir_indices(RESPALDO_NUEVO, extra=("DPFM",))
    perfs = entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version)
    nombres = [e.nombre.strip() for e in perfs]
    por_slot = {}
    for f in sorted(PARES.glob("m*.pkl")):
        b = int(f.stem[1:3], 16)
        por_slot.setdefault((b - 0x28) // 5 + 1, []).append(f)
    out, desde = [], 0
    for slot, fs in sorted(por_slot.items()):
        dumps = [pickle.load(open(f, "rb")) for f in fs]
        noms = [_nombre_dump(d) for d in dumps]
        ini = next((i for i in range(desde, len(nombres) - len(noms) + 1) if nombres[i:i + len(noms)] == noms), None)
        print(f"ranura {slot}: {len(noms)} sonidos, en el respaldo desde {ini}")
        if ini is None:
            continue
        desde = ini + len(noms)
        for i, d in enumerate(dumps):
            e = perfs[ini + i]
            out.append((f"N{slot}-{i}", e.nombre.strip(), bytes(datos_de(a, "PFM", e)), d))
    return a.version, out
