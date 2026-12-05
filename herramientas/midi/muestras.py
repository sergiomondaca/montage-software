"""Arma muestras (región DPFM, bloques MIDI) por nivel: comun, parte, elemento."""
from __future__ import annotations

import pickle
from pathlib import Path

import estructura
import pares

PARAMS = pickle.load(open(Path(__file__).with_name("params.pkl"), "rb"))


def campos_tabla(tabla: str) -> list[tuple[int, int, str]]:
    vistos = {}
    for b, lo, sz, rest, pg in PARAMS:
        if b == tabla and lo not in vistos:
            vistos[lo] = (sz, rest)
    return sorted((lo, sz, r) for lo, (sz, r) in vistos.items())


def _bloques_comun():
    out = {}
    for t in sorted({b for b, *_ in PARAMS if b.startswith("30 ")}):
        m = t.split()[1]
        if m in ("lm", "6m"):
            base = 0x00 if m == "lm" else 0x60
            for i in range(16 if m == "lm" else 8):
                out[f"{t}#{i}"] = (t, lambda p, a=base + i: (0x30, a, 0))
        else:
            out[t] = (t, lambda p, a=int(m, 16): (0x30, a, 0))
    return out


def _bloques_parte():
    out = {}
    for t, H, M in (("31 0p", 0x31, 0x00), ("31 1p", 0x31, 0x10), ("31 2p", 0x31, 0x20), ("31 3p", 0x31, 0x30),
                    ("31 4p", 0x31, 0x40), ("31 5p", 0x31, 0x50), ("31 6p", 0x31, 0x60), ("37 0p", 0x37, 0x00),
                    ("38 0p", 0x38, 0x00), ("38 1p", 0x38, 0x10)):
        out[t] = (t, lambda p, H=H, M=M: (H, M | p, 0))
    for H, t in ((0x32, "32 sp"), (0x33, "33 sp"), (0x34, "34 sp"), (0x35, "35 sp")):
        for s in range(8):
            out[f"{t}#{s}"] = (t, lambda p, H=H, s=s: (H, s * 16 + p, 0))
    for c in range(8):
        out[f"36 cp#{c}"] = ("36 cp", lambda p, c=c: (0x36, c * 16 + p, 0))
    return out


def _bloques_elemento():
    return {"41 ep": ("41 ep", lambda pe: (0x41, pe[1] * 16 + pe[0], 0)),
            "42 ep": ("42 ep", lambda pe: (0x42, pe[1] * 16 + pe[0], 0))}


BLOQUES = {"comun": _bloques_comun(), "parte": _bloques_parte(), "elemento": _bloques_elemento()}


def region(nivel: str, s: dict, p: int = 0, e: int = 0) -> bytes:
    ms = s["mseq_comun"]
    if nivel == "comun":
        return b"".join(s["comun"]) + ms[0] + ms[-1]
    parte = s["partes"][p]
    if nivel == "parte":
        return parte["cab"] + parte["arp"] + ms[p] + ms[p + 1] + ms[0] + ms[-1]
    cab = parte["cab"]
    return parte["elems"][e] + cab + bytes((x >> e) & 0xFF for x in cab)   # bit 0 de la copia = bit e del original


def campos(nivel: str) -> list[tuple[str, int, int, str]]:
    out = []
    for clave, (tabla, _) in BLOQUES[nivel].items():
        out += [(clave, lo, sz, nm) for lo, sz, nm in campos_tabla(tabla)]
    return out


def construir(nivel: str, ps) -> tuple[list[bytes], list[dict], list[str]]:
    """Muestras de un nivel. Devuelve (regiones, midis, id de sonido de cada muestra)."""
    regs, midis, ids = [], [], []
    for sid, nm, c, d in ps:
        s = estructura.dividir(c)
        if not s:
            continue
        b = pares.bloques(d)
        if nivel == "comun":
            unidades = [(0, 0)]
        elif nivel == "parte":
            unidades = [(p, 0) for p in range(len(s["partes"]))]
        else:
            unidades = [(p, e) for p in range(len(s["partes"])) for e in range(8)]
        for p, e in unidades:
            m = {}
            for clave, (tabla, dirf) in BLOQUES[nivel].items():
                dir_ = dirf((p, e)) if nivel == "elemento" else dirf(p)
                if dir_ in b:
                    m[clave] = bytes(b[dir_])
            regs.append(region(nivel, s, p, e))
            midis.append(m)
            ids.append(sid)
    return regs, midis, ids


def campos_validos(nivel: str, midis: list[dict]) -> list[tuple]:
    """Campos presentes en todos los dumps (descarta filas mal leídas del PDF)."""
    cs = [c for c in campos(nivel) if all(c[0] in m and c[1] + c[2] <= len(m[c[0]]) for m in midis)]
    cs = [x for c in cs for x in ([c] if c[2] <= 2 else [(c[0], c[1] + j, 1, f"{c[3]} [byte {j}]") for j in range(c[2])])]
    # bytes que ninguna fila del PDF cubre: campos de 1 byte
    claves = {c[0] for c in campos(nivel)}
    for k in claves:
        if not all(k in m for m in midis):
            continue
        largo = min(len(m[k]) for m in midis)
        cubierto = set()
        for c in cs:
            if c[0] == k:
                cubierto.update(range(c[1], c[1] + c[2]))
        cs += [(k, lo, 1, "hueco") for lo in range(largo) if lo not in cubierto]
    return cs
