"""Aprende reglas campo a campo (DPFM → MIDI) y las aplica con control de soporte.

Una muestra es (región: bytes, midi: {clave_bloque: bytes}). Un campo es (clave_bloque, lo, tamaño, nombre).
Reglas:
  ("directo", lector, offset)      valor = lector(región, offset)
  ("nibbles", offset)              valor = u8; en MIDI va como (v >> 4, v & 15)
  ("bits", [(bit, offset|None, j|constante)])
  ("nombre", offset)               carácter; tras el primer 0 del nombre, todo 0
  ("tabla", offset, {clave: valor})  clave = u8 en offset; clave no vista → no soportado
  ("constante", valor)
La red de seguridad: cada byte de la región que ninguna regla usa debe tener un valor visto al aprender.
"""
from __future__ import annotations

import re

import numpy as np

import alinear_np as A
import especiales as E


def valor_midi(datos: bytes, lo: int, sz: int) -> int:
    v = 0
    for k in range(sz):
        v = v * 128 + datos[lo + k]
    return v


def _leer(lec: str, r: bytes, o: int) -> int | None:
    if o + (2 if lec.startswith("u16") else 1) > len(r):
        return None
    u = r[o]
    if lec == "u8":
        return u
    if lec == "u16le":
        return u | r[o + 1] << 8
    if lec == "u16be":
        return u << 8 | r[o + 1]
    if lec == "u8+64":
        return (u - 256 if u >= 128 else u) + 64
    if lec == "u8+128":
        return (u + 128) & 0xFF
    if lec == "u8-1":                     # 0 = apagado; si no, valor + 1 (p. ej. profundidad del LFO de parte)
        return max(u - 1, 0)
    raise ValueError(lec)


def _clave(r: bytes, regla) -> int:
    o, ancho = regla[1], regla[3]
    k = 0
    for i in range(ancho):
        k = k * 256 + (r[o + i] if o + i < len(r) else 0)
    return k


def _a_bytes(v: int, sz: int) -> list[int]:
    out = []
    for _ in range(sz):
        out.insert(0, v & 0x7F)
        v >>= 7
    return out


def _usa(regla) -> list[int]:
    t = regla[0]
    if t == "directo":
        return [regla[2]] + ([regla[2] + 1] if regla[1].startswith("u16") else [])
    if t in ("nibbles", "nombre"):
        return [regla[1]]
    if t == "tabla":
        return list(range(regla[1], regla[1] + regla[3]))
    if t == "condicional":
        return [regla[1], regla[2]]
    if t in ("bits", "bitstabla", "nocero"):
        return [x[1] for x in regla[1] if x[1] is not None]
    return []


class Mapa:
    def __init__(self):
        self.reglas: dict[tuple, tuple] = {}     # (clave, lo) -> (tamaño, regla)
        self.vistos: dict[int, set] = {}         # offset no usado -> valores vistos
        self.largo = 0
        self.nombres: dict[str, list[list[int]]] = {}   # bloque -> [[inicio, fin], ...] de cada nombre

    # ---------- aprendizaje ----------
    def aprender(self, regs: list[bytes], midis: list[dict], campos: list[tuple], vistos_hasta: int | None = None):
        M = A.matriz(regs)
        L = A.lecturas(M)
        self.largo = M.shape[1] - 1
        por_bloque: dict = {}
        for c in campos:
            pass
        for c in sorted(campos, key=lambda c: (c[0], c[1])):
            m = re.search(r"Name (\d+)", c[3])
            if m and c[2] == 1:
                grupos = self.nombres.setdefault(c[0], [])
                if int(m[1]) == 1 or not grupos or c[1] != grupos[-1][1] + 1:
                    grupos.append([c[1], c[1]])
                else:
                    grupos[-1][1] = c[1]
            por_bloque.setdefault(c[0], []).append(c)
        for clave, cs in por_bloque.items():
            cs.sort(key=lambda c: c[1])
            vvs = {lo: np.array([valor_midi(m[clave], lo, sz) for m in midis]) for _, lo, sz, _ in cs}
            cands = {lo: A.buscar(L, vvs[lo]) for _, lo, sz, _ in cs}
            fijo = {lo: c[0] for lo, c in cands.items() if len(c) == 1}
            los = [c[1] for c in cs]
            prev = -1
            for i, (_, lo, sz, nombre) in enumerate(cs):
                vv = vvs[lo]
                if lo in fijo:
                    regla = ("directo",) + fijo[lo]
                elif cands[lo] and vv.min() != vv.max():
                    sig = next((fijo[l][1] for l in los[i + 1:] if l in fijo), 10 ** 9)
                    dentro = [c for c in cands[lo] if prev < c[1] < sig] or cands[lo]
                    c = min(dentro, key=lambda c: (c[0] != "u8", abs(c[1] - (prev + 1))))
                    regla = ("directo",) + c + (tuple(x for x in cands[lo] if x != c),)
                elif cands[lo]:
                    sig = next((fijo[l][1] for l in los[i + 1:] if l in fijo), 10 ** 9)
                    dentro = [c for c in cands[lo] if prev < c[1] < sig] or cands[lo]
                    c = min(dentro, key=lambda c: (c[0] != "u8", abs(c[1] - (prev + 1))))
                    regla = ("directo",) + c
                    if vv.min() == vv.max():
                        regla = ("constante", int(vv[0]))    # sin evidencia de dónde está: constante + red
                elif vv.min() == vv.max():
                    regla = ("constante", int(vv[0]))
                else:
                    regla = self._especial(M, L, vv, sz, nombre)
                self.reglas[(clave, lo)] = (sz, regla)
                usados = _usa(regla)
                if usados and regla[0] == "directo":
                    prev = usados[0]
        usados = {o for _, r in self.reglas.values() for o in _usa(r)}
        fuentes = {o for _, r in self.reglas.values() if r[0] in ("bits", "bitstabla", "nibbles", "condicional") for o in _usa(r)}
        self.vistos_fuente = {o: set(M[:, o].tolist()) for o in fuentes}
        self.vistos = {o: set(M[:, o].tolist()) for o in range(self.largo if vistos_hasta is None else vistos_hasta) if o not in usados}

    def _especial(self, M, L, vv, sz, nombre):
        if nombre.strip().startswith("reserved"):   # reservado: no cambia el sonido; se envía el valor habitual
            return ("constante", int(np.bincount(vv).argmax()))
        if "Name" in nombre:
            ok = ((L["u8"] == vv[:, None]) | (vv[:, None] == 0)).all(axis=0)
            exact = (L["u8"] == vv[:, None]).sum(axis=0)
            o = int(np.argmax(np.where(ok, exact, -1)))
            if ok[o]:
                return ("nombre", o)
        menos1 = np.flatnonzero((np.maximum(M - 1, 0) == vv[:, None]).all(axis=0))
        if len(menos1):
            return ("directo", "u8-1", int(menos1[0]))
        if sz == 2:
            vn = (vv >> 7) * 16 + (vv & 0x7F)
            c = [x for x in A.buscar(L, vn) if x[0] == "u8"]
            if c:
                return ("nibbles", c[0][1])
        b = E.bits_de_bits(L, vv, bits=7 * sz)
        if b:
            return ("bits", b, self._alternativas_bits(M, vv, b))
        cond = self._condicional(M, vv)
        if cond:
            return ("condicional",) + cond
        nc = self._no_cero(M, vv, 7 * sz)
        if nc:
            return ("nocero", nc)
        bt = self._bits_tabla(M, vv, 7 * sz)
        if bt:
            return ("bitstabla", bt)
        # tabla sobre el byte que mejor explica el valor (función con excepciones marcadas)
        mejor = None
        for ancho in (1, 2):
            for o in range(M.shape[1] - ancho):
                claves = M[:, o] if ancho == 1 else M[:, o] * 256 + M[:, o + 1]
                cuenta: dict = {}
                for k, v in zip(claves.tolist(), vv.tolist()):
                    cuenta.setdefault(k, {}).setdefault(v, 0)
                    cuenta[k][v] += 1
                tabla = {}
                for k, vs in cuenta.items():          # mayoría si lo contrario es ≤ 1 % de ese valor
                    v, n = max(vs.items(), key=lambda t: t[1])
                    if n >= 0.99 * sum(vs.values()):
                        tabla[k] = v
                cubre = sum(1 for k in claves.tolist() if k in tabla)
                if mejor is None or cubre > mejor[0] or (cubre == mejor[0] and len(tabla) < len(mejor[2])):
                    mejor = (cubre, o, tabla, ancho)
        return ("tabla", mejor[1], mejor[2], mejor[3])

    @staticmethod
    def _alternativas_bits(M, vv, b):
        """Para cada bit variable, todos los planos (o, j, inv) que lo explican en los datos."""
        u8 = M[:, :-1]
        alts = {}
        for bit, o, j in b:
            if o is None:
                continue
            t = (vv >> bit) & 1
            lst = []
            for jj in range(8):
                pl = (u8 >> jj) & 1
                for inv in (0, 1):
                    for oo in np.nonzero(np.all((pl ^ inv) == t[:, None], axis=0))[0]:
                        lst.append((int(oo), jj, inv))
            alts[bit] = lst
        return alts

    @staticmethod
    def _no_cero(M, vv, nbits):
        """Cada bit vale 1 si un byte de origen es distinto de 0 (exacto en todas las muestras)."""
        nz = M != 0
        out = []
        for b in range(nbits):
            y = ((vv >> b) & 1).astype(bool)
            if y.min() == y.max():
                out.append((b, None, int(y[0])))
                continue
            o = np.flatnonzero((nz == y[:, None]).all(axis=0))
            if not len(o):
                return None
            out.append((b, int(o[0]), 0))
        return out if any(o is not None for _, o, _ in out) else None

    @staticmethod
    def _condicional(M, vv):
        """(o, c): valor = 0 si byte c == 0, si no byte o. None si no hay pareja que lo explique siempre."""
        u8 = M[:, :-1]
        nz = vv != 0
        if not nz.any():
            return None
        cand_o = np.nonzero(np.all(u8[nz] == vv[nz, None], axis=0))[0]
        for o in cand_o:
            difiere = u8[:, o] != vv              # aquí el valor debe venir anulado por c == 0
            ok = np.all(((u8 == 0) == difiere[:, None]) | ((u8 == 0) & (vv[:, None] == 0)), axis=0)
            ok &= np.all((u8 != 0) | (vv[:, None] == 0), axis=0)
            cs = np.nonzero(ok)[0]
            cs = [c for c in cs if c != o]
            if cs and difiere.any():
                return int(o), int(min(cs, key=lambda c: abs(c - o)))
        return None

    @staticmethod
    def _bits_tabla(M, vv, nbits):
        """Cada bit desde el plano de bits (o, j) que mejor lo explica (≥ 95 %); los valores del byte que
        lo contradijeron quedan como excepciones (no soportados)."""
        u8 = M[:, :-1]
        out = []
        for b in range(nbits):
            t = (vv >> b) & 1
            if t.min() == t.max():
                out.append((b, None, int(t[0]), 0, ()))
                continue
            mejor = (0, None, None, None)
            for j in range(8):
                pl = (u8 >> j) & 1
                for inv in (0, 1):
                    acierto = ((pl ^ inv) == t[:, None]).mean(axis=0)
                    o = int(acierto.argmax())
                    if acierto[o] > mejor[0]:
                        mejor = (float(acierto[o]), o, j, inv)
            if mejor[0] < 0.95:
                return None
            _, o, j, inv = mejor
            col = u8[:, o]
            malos = sorted(set(col[(((col >> j) & 1) ^ inv) != t].tolist()))
            if np.isin(col, malos).mean() > 0.02:
                return None
            out.append((b, o, j, inv, tuple(malos)))
        return out

    # ---------- aplicación ----------
    def soporta(self, r: bytes) -> str | None:
        """None si se puede traducir; si no, el motivo."""
        for o, vs in self.vistos.items():
            v = r[o] if o < len(r) else 0
            if v not in vs:
                return f"byte {o} con valor {v} nunca visto"
        for o, vs in getattr(self, "vistos_fuente", {}).items():
            v = r[o] if o < len(r) else 0
            if v not in vs:
                return f"fuente {o} con valor {v} nunca visto"
        for (clave, lo), (sz, regla) in self.reglas.items():
            if regla[0] == "bits" and len(regla) > 2:
                for bit, planos in regla[2].items():
                    vals = {((r[o] >> j) & 1) ^ inv for o, j, inv in planos}
                    if len(vals) > 1:
                        return f"{clave}+{lo}: bit {bit} ambiguo"
            if regla[0] == "directo" and len(regla) > 3:
                v = _leer(regla[1], r, regla[2])
                for lec, o in regla[3]:
                    if _leer(lec, r, o) != v:
                        return f"{clave}+{lo}: posición ambigua"
            if regla[0] == "tabla" and _clave(r, regla) not in regla[2]:
                return f"{clave}+{lo}: valor sin tabla"
            if regla[0] == "bitstabla":
                for b, o, j, inv, malos in regla[1]:
                    if o is not None and (r[o] if o < len(r) else 0) in malos:
                        return f"{clave}+{lo}: bit {b} dudoso"
        return None

    def traducir(self, r: bytes, bloques: dict[str, int]) -> dict[str, bytes]:
        """bloques: {clave: largo}. Devuelve los datos MIDI de cada bloque."""
        out = {k: bytearray(n) for k, n in bloques.items()}
        cero_nombre: dict[str, bool] = {}
        for (clave, lo), (sz, regla) in sorted(self.reglas.items(), key=lambda t: (t[0][0], t[0][1])):
            if clave not in out:
                continue
            t = regla[0]
            if t == "directo":
                v = _leer(regla[1], r, regla[2]) or 0
            elif t == "constante":
                v = regla[1]
            elif t == "nibbles":
                u = r[regla[1]]
                v = (u >> 4) * 128 + (u & 15)
            elif t == "bits":
                v = 0
                for b, o, j in regla[1]:
                    if o is None:
                        bit = j
                    elif j >= 0:
                        bit = (r[o] >> j) & 1
                    else:
                        bit = 1 - ((r[o] >> (-j - 1)) & 1)
                    v |= bit << b
            elif t == "condicional":
                v = 0 if r[regla[2]] == 0 else r[regla[1]]
            elif t == "nocero":
                v = 0
                for b, o, c in regla[1]:
                    v |= (c if o is None else int((r[o] if o < len(r) else 0) != 0)) << b
            elif t == "bitstabla":
                v = 0
                for b, o, j, inv, malos in regla[1]:
                    v |= (j if o is None else (((r[o] >> j) & 1) ^ inv)) << b
            elif t == "nombre":
                v = r[regla[1]]
                if cero_nombre.get(clave) or v == 0:
                    cero_nombre[clave] = True
                    v = 0
            elif t == "tabla":
                v = regla[2][_clave(r, regla)]
            out[clave][lo:lo + sz] = bytes(_a_bytes(v, sz))
        for k, grupos in self.nombres.items():
            if k not in out:
                continue
            nom = out[k]
            for ini, fin in grupos:
                cero = False
                for j in range(ini, fin + 1):
                    cero = cero or nom[j] == 0
                    if cero:
                        nom[j] = 0
        return {k: bytes(v) for k, v in out.items()}


def _a_json(x):
    if isinstance(x, (set, frozenset)):
        return sorted(x)
    if isinstance(x, tuple):
        return [_a_json(v) for v in x]
    if isinstance(x, list):
        return [_a_json(v) for v in x]
    if isinstance(x, dict):
        return {str(k): _a_json(v) for k, v in x.items()}
    if hasattr(x, "item"):
        return x.item()
    return x


def exportar(mapa: "Mapa", largos: dict, vistos_hasta) -> dict:
    """Mapa → dict JSON para el traductor de la aplicación."""
    return {
        "reglas": [[k, lo, sz, _a_json(r)] for (k, lo), (sz, r) in sorted(mapa.reglas.items())],
        "vistos": {str(o): sorted(vs) for o, vs in mapa.vistos.items()},
        "vistos_fuente": {str(o): sorted(vs) for o, vs in getattr(mapa, "vistos_fuente", {}).items()},
        "nombres": mapa.nombres,
        "largos": largos,
    }
