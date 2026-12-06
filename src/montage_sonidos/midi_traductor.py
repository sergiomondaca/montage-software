"""Traduce la carga DPFM de una Performance (archivos .X7A/.X7L) a los mensajes SysEx del edit buffer.

Las reglas campo a campo se aprendieron comparando miles de pares reales «archivo ↔ dump del teclado»
(herramientas/midi) y están en datos/mapas_midi.json. Un sonido se traduce solo si cada regla puede
aplicarse con seguridad; si no, se lanza NoSoportado con el motivo. Ver docs/formato/midi.md.
"""
from __future__ import annotations

import json
import struct
from functools import lru_cache
from pathlib import Path

DATOS = Path(__file__).with_name("datos") / "mapas_midi.json"
CABECERA_EDIT = (0x0E, 0x25, 0x00)
PIE_EDIT = (0x0F, 0x25, 0x00)
BLOQUE_00_7F = bytes([0x01, 0x00, 0x00, 0x00])


class NoSoportado(Exception):
    """El sonido no se puede traducir con seguridad (el mensaje dice por qué)."""


# ---------------------------------------------------------------- estructura de la carga

def _rec(c: bytes, p: int) -> tuple[bytes, int]:
    if p + 4 > len(c):
        raise NoSoportado("la Performance es más corta de lo esperado")
    n = struct.unpack_from(">I", c, p)[0]
    if p + 4 + n > len(c):
        raise NoSoportado("registro más largo que la Performance")
    return c[p + 4:p + 4 + n], p + 4 + n


def dividir(c: bytes) -> dict:
    """Separa la carga en registros: comunes, motion sequences y, por parte, cabecera, elementos/teclas/
    operadores, común FM y arpegios."""
    p, comun = 0, []
    for _ in range(5):
        r, p = _rec(c, p)
        comun.append(r)
    n = struct.unpack_from(">I", c, p)[0]
    p += 4
    if not 1 <= n <= 16:
        raise NoSoportado(f"número de partes inesperado ({n})")
    cabs = []
    for _ in range(n):
        r, p = _rec(c, p)
        cabs.append(r)
    for _ in range(2):
        r, p = _rec(c, p)
        comun.append(r)
    partes = []
    for i in range(n):
        tipo, cnt = struct.unpack_from(">II", c, p)
        p += 8
        if (tipo, cnt) not in ((0, 8), (0, 4), (1, 73), (2, 8)):
            raise NoSoportado(f"parte {i + 1} de una forma no conocida ({tipo}, {cnt})")
        es = []
        for _ in range(cnt):
            r, p = _rec(c, p)
            es.append(r)
        fm = None
        if tipo == 2:                    # FM: el 1.er registro es el común; los 8 operadores van después
            ultimo, p = _rec(c, p)
            fm, es = es[0], es[1:] + [ultimo]
        partes.append({"cab": cabs[i], "elems": es, "tipo": tipo, "fm": fm})
    for _ in range(2):
        r, p = _rec(c, p)
        comun.append(r)
    mseq = []
    for _ in range(n + 1):
        r, p = _rec(c, p)
        mseq.append(r)
    r, p = _rec(c, p)
    comun.append(r)
    for parte in partes:
        parte["arp"], p = _rec(c, p)
    if p != len(c):
        raise NoSoportado("sobran datos al final de la Performance")
    return {"comun": comun, "mseq": mseq, "partes": partes}


def _region(nivel: str, s: dict, p: int = 0, e: int = 0) -> bytes:
    ms = s["mseq"]
    if nivel == "comun":
        return b"".join(s["comun"]) + ms[0] + ms[-1]
    parte = s["partes"][p]
    if nivel == "parte":
        return parte["cab"] + parte["arp"] + ms[p] + ms[p + 1] + ms[0] + ms[-1]
    cab = parte["cab"]
    desplazada = bytes((x >> (e % 8)) & 0xFF for x in cab)
    if nivel == "fmcomun":
        return parte["fm"] + cab
    if nivel == "operador":
        return parte["elems"][e] + parte["fm"] + cab + desplazada
    return parte["elems"][e] + cab + desplazada


# ---------------------------------------------------------------- direcciones de bloque

def _direccion(clave: str, p: int = 0, e: int = 0) -> tuple[int, int, int]:
    base, _, inst = clave.partition("#")
    h, m = base.split()
    H = int(h, 16) if h != "5p" else 0x50 | p
    if m == "kk":
        return (H, e, 0)
    if h == "30":
        if m == "lm":                      # 4 pistas × 8 secuencias
            return (0x30, (int(inst) // 8) * 16 + int(inst) % 8, 0)
        if m == "6m":
            return (0x30, 0x60 + int(inst), 0)
        return (0x30, int(m, 16), 0)
    if m in ("sp", "cp"):
        return (H, int(inst) * 16 + p, 0)
    if m in ("ep", "op"):
        return (H, e * 16 + p, 0)
    return (H, int(m[0], 16) * 16 + p, 0)          # "0p", "1p", …


# ---------------------------------------------------------------- reglas

def _leer(lec: str, r: bytes, o: int) -> int:
    u = r[o] if o < len(r) else 0
    u2 = r[o + 1] if o + 1 < len(r) else 0
    if lec == "u8":
        return u
    if lec == "u16le":
        return u | u2 << 8
    if lec == "u16be":
        return u << 8 | u2
    if lec == "u8+64":
        return (u - 256 if u >= 128 else u) + 64
    if lec == "u8+128":
        return (u + 128) & 0xFF
    if lec == "u8-1":                     # 0 = apagado; si no, valor + 1
        return max(u - 1, 0)
    raise ValueError(lec)


def _byte(r: bytes, o: int) -> int:
    return r[o] if o < len(r) else 0


def _clave_tabla(r: bytes, o: int, ancho: int) -> int:
    k = 0
    for i in range(ancho):
        k = k * 256 + _byte(r, o + i)
    return k


class _Mapa:
    def __init__(self, d: dict):
        self.reglas = [(k, lo, sz, r) for k, lo, sz, r in d["reglas"]]
        self.vistos = {int(o): set(v) for o, v in d["vistos"].items()}
        self.vistos_fuente = {int(o): set(v) for o, v in d["vistos_fuente"].items()}
        self.nombres = d["nombres"]
        self.largos = d["largos"]
        for _, _, _, r in self.reglas:
            if r[0] == "tabla":
                r[2] = {int(k): v for k, v in r[2].items()}
            if r[0] == "bitstabla":
                for x in r[1]:
                    x[4] = set(x[4])

    def comprobar(self, r: bytes, donde: str) -> None:
        for o, vs in self.vistos.items():
            if _byte(r, o) not in vs:
                raise NoSoportado(f"{donde}: un dato (byte {o} = {_byte(r, o)}) no apareció en ningún sonido de referencia")
        for o, vs in self.vistos_fuente.items():
            if _byte(r, o) not in vs:
                raise NoSoportado(f"{donde}: un dato (byte {o} = {_byte(r, o)}) no apareció en ningún sonido de referencia")
        for k, lo, sz, regla in self.reglas:
            t = regla[0]
            if t == "directo" and len(regla) > 3:
                v = _leer(regla[1], r, regla[2])
                if any(_leer(lec, r, o) != v for lec, o in regla[3]):
                    raise NoSoportado(f"{donde}: parámetro {k}+{lo} ambiguo en este sonido")
            elif t == "bits" and len(regla) > 2:
                for bit, planos in regla[2].items():
                    if len({((_byte(r, o) >> j) & 1) ^ inv for o, j, inv in planos}) > 1:
                        raise NoSoportado(f"{donde}: parámetro {k}+{lo} ambiguo en este sonido")
            elif t == "tabla" and _clave_tabla(r, regla[1], regla[3]) not in regla[2]:
                raise NoSoportado(f"{donde}: parámetro {k}+{lo} con un valor sin equivalencia conocida")
            elif t == "bitstabla":
                for b, o, j, inv, malos in regla[1]:
                    if o is not None and _byte(r, o) in malos:
                        raise NoSoportado(f"{donde}: parámetro {k}+{lo} con un valor dudoso")

    def traducir(self, r: bytes, claves: list[str]) -> dict[str, bytearray]:
        out = {k: bytearray(self.largos[k]) for k in claves}
        for k, lo, sz, regla in self.reglas:
            if k not in out:
                continue
            t = regla[0]
            if t == "directo":
                v = _leer(regla[1], r, regla[2])
            elif t == "constante":
                v = regla[1]
            elif t == "nibbles":
                u = _byte(r, regla[1])
                v = (u >> 4) * 128 + (u & 15)
            elif t == "bits":
                v = 0
                for b, o, j in regla[1]:
                    if o is None:
                        bit = j
                    elif j >= 0:
                        bit = (_byte(r, o) >> j) & 1
                    else:
                        bit = 1 - ((_byte(r, o) >> (-j - 1)) & 1)
                    v |= bit << b
            elif t == "bitstabla":
                v = 0
                for b, o, j, inv, malos in regla[1]:
                    v |= (j if o is None else (((_byte(r, o) >> j) & 1) ^ inv)) << b
            elif t == "condicional":
                v = 0 if _byte(r, regla[2]) == 0 else _byte(r, regla[1])
            elif t == "nocero":
                v = 0
                for b, o, c in regla[1]:
                    v |= (c if o is None else int(_byte(r, o) != 0)) << b
            elif t == "nombre":
                v = _byte(r, regla[1])
            elif t == "tabla":
                v = regla[2][_clave_tabla(r, regla[1], regla[3])]
            else:
                raise ValueError(t)
            for i in range(sz - 1, -1, -1):
                out[k][lo + i] = v & 0x7F
                v >>= 7
        for k, grupos in self.nombres.items():
            if k in out:
                for ini, fin in grupos:
                    cero = False
                    for j in range(ini, fin + 1):
                        cero = cero or out[k][j] == 0
                        if cero:
                            out[k][j] = 0
        return out


@lru_cache(maxsize=1)
def _mapas() -> dict:
    datos = json.loads(DATOS.read_text(encoding="utf-8"))
    out = {}
    for ver, niveles in datos.items():
        out[ver] = {n: (_Mapa(d) if isinstance(d, dict) else d) for n, d in niveles.items()}
    return out


def version_mapa(version: str) -> str:
    """Formato de archivo → mapa: 4.0.5 usa el suyo; 4.0.1–4.0.4 usan el de 4.0.2."""
    partes = tuple(int(x) for x in version.split("."))
    if partes >= (4, 0, 5):
        return "4.0.5"
    if partes >= (4, 0, 1):
        return "4.0.2"
    raise NoSoportado(f"formato de archivo {version} sin traducción")


# ---------------------------------------------------------------- mensajes

def mensaje(direccion: tuple[int, int, int], datos: bytes = b"", dispositivo: int = 0) -> bytes:
    """Un mensaje de volcado (bulk dump) con su suma de control."""
    cuerpo = bytes([0x02, *direccion]) + datos
    n = 4 + len(datos)               # la cuenta cubre 02, la dirección y los datos
    suma = (-sum(cuerpo)) & 0x7F
    return bytes([0xF0, 0x43, dispositivo & 0x0F, 0x7F, 0x1C, (n >> 7) & 0x7F, n & 0x7F]) + cuerpo + bytes([suma, 0xF7])


def cambiar_bancos(bloques: dict[tuple[int, int, int], bytes],
                   bancos: dict[int, int]) -> dict[tuple[int, int, int], bytes]:
    """Cambia el banco de waveform (Wave Select: 0 Preset, 1 User, 2–9 ranuras de librería 1–8) de
    cada elemento (41 ep) y tecla de batería (5p kk) según bancos {banco en el archivo: banco nuevo}."""
    out = dict(bloques)
    for d, datos in bloques.items():
        if (d[0] == 0x41 or (d[0] >> 4) == 5) and datos[1] in bancos:
            out[d] = datos[:1] + bytes([bancos[datos[1]]]) + datos[2:]
    return out


def bloques_midi(carga: bytes, version: str, ranura_propia: int | None = None,
                 bancos: dict[int, int] | None = None) -> dict[tuple[int, int, int], bytes]:
    """Datos de cada bloque de parámetros de la Performance (sin cabecera ni pie).

    ranura_propia: si la carga viene de un .X7L, la ranura (1–8) donde esa librería está cargada en el
    teclado; sus waveforms propias (banco 1 en el archivo) pasan a esa ranura.
    bancos: cambios de banco de waveform en general (ver cambiar_bancos)."""
    mp = _mapas()[version_mapa(version)]
    s = dividir(carga)
    out: dict[tuple[int, int, int], bytes] = {(0x00, 0x7F, 0x00): BLOQUE_00_7F}

    def agregar(nivel, region, p=0, e=0, donde=""):
        m = mp[nivel]
        m.comprobar(region, donde)
        for k, datos in m.traducir(region, list(m.largos)).items():
            out[_direccion(k, p, e)] = bytes(datos)

    agregar("comun", _region("comun", s), donde="común")
    for p, parte in enumerate(s["partes"]):
        agregar("parte", _region("parte", s, p), p, donde=f"parte {p + 1}")
        if parte["tipo"] == 0:
            for e in range(len(parte["elems"])):
                agregar("elemento", _region("elemento", s, p, e), p, e, donde=f"parte {p + 1}, elemento {e + 1}")
            if len(parte["elems"]) < 8:
                vacio = mp.get("elemento_vacio")
                if not vacio:
                    raise NoSoportado(f"parte {p + 1}: elementos ausentes sin modelo")
                v = bytes.fromhex(vacio)
                for e in range(len(parte["elems"]), 8):
                    out[(0x41, e * 16 + p, 0)] = v[:103]
                    out[(0x42, e * 16 + p, 0)] = v[103:]
        elif parte["tipo"] == 1:
            for k in range(73):
                agregar("tecla", _region("tecla", s, p, k), p, k, donde=f"parte {p + 1}, tecla {k + 1}")
        else:
            agregar("fmcomun", _region("fmcomun", s, p), p, donde=f"parte {p + 1} (FM)")
            for o in range(8):
                agregar("operador", _region("operador", s, p, o), p, o, donde=f"parte {p + 1}, operador {o + 1}")
    cambios = dict(bancos or {})
    if ranura_propia is not None:
        cambios[1] = ranura_propia + 1
    return cambiar_bancos(out, cambios) if cambios else out


def dpfm_a_midi(carga: bytes, version: str, dispositivo: int = 0,
                cabecera: tuple[int, int, int] = CABECERA_EDIT, pie: tuple[int, int, int] = PIE_EDIT,
                ranura_propia: int | None = None, bancos: dict[int, int] | None = None) -> list[bytes]:
    """Mensajes SysEx completos (cabecera, bloques en orden de dirección, pie) para el edit buffer."""
    bl = bloques_midi(carga, version, ranura_propia, bancos)
    return ([mensaje(cabecera, b"", dispositivo)]
            + [mensaje(d, bl[d], dispositivo) for d in sorted(bl)]
            + [mensaje(pie, b"", dispositivo)])
