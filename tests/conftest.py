import struct
from pathlib import Path

import pytest

COLECCION = Path(r"C:\Users\sergi\OneDrive\Keyboard & Racks\Montage 7")


def armar_ysfc(bloques: list[tuple[str, bytes]], version: str = "4.0.3",
               relleno: bytes = b"\xff" * 0x50 + b"\x00") -> bytes:
    """Arma un archivo YSFC sintético con la estructura observada."""
    cat_tam = 8 * len(bloques)
    cab = b"YAMAHA-YSFC".ljust(16, b"\x00") + version.encode().ljust(16, b"\x00")
    cab += struct.pack(">I", cat_tam) + b"\xff" * 12
    cab += struct.pack(">I", len(relleno)) + b"\xff" * 12
    pos = 0x40 + cat_tam + len(relleno)
    catalogo = b""
    for id_, datos in bloques:
        catalogo += id_.encode() + struct.pack(">I", pos)
        pos += len(datos)
    return cab + catalogo + relleno + b"".join(d for _, d in bloques)


def bloque(id_: str, cuerpo: bytes, n: int) -> bytes:
    return id_.encode() + struct.pack(">II", len(cuerpo), n) + cuerpo


@pytest.fixture
def ysfc_sintetico() -> bytes:
    return armar_ysfc([
        ("EPFM", bloque("EPFM", b"Entr" + struct.pack(">I", 4) + b"abcd", 1)),
        ("DPFM", bloque("DPFM", b"Data" + struct.pack(">I", 3) + b"xyz", 1)),
    ])


def archivo_real(relativa: str) -> Path:
    ruta = COLECCION / relativa
    if not ruta.exists():
        pytest.skip(f"no existe {ruta}")
    return ruta


def registro_entr(tam: int, off: int, id_: int, nombre_largo: str, nombre: str,
                  flags: bytes = b"\x00\x00\x00\x02\x00\x02", cola: bytes = b"") -> bytes:
    cuerpo = (struct.pack(">III", tam, off, id_) + flags + nombre_largo.encode("latin-1") + b"\x00"
              + nombre.encode("latin-1") + b"\x00" + cola)
    return b"Entr" + struct.pack(">I", len(cuerpo)) + cuerpo


def registro_data(carga: bytes) -> bytes:
    return b"Data" + struct.pack(">I", len(carga)) + carga


def bloque_registros(id_: str, registros: list[bytes]) -> bytes:
    cuerpo = struct.pack(">I", len(registros)) + b"".join(registros)
    return id_.encode() + struct.pack(">I", len(cuerpo)) + cuerpo


def _cola(*refs):
    return b"".join(struct.pack(">HH", b, n) for b, n in refs)


def carga_perf(refs, version="4.0.3", n=8, base=None, tam=None):
    """Carga DPFM con una cadena de `n` registros [u32 BE largo][cuerpo] (8 = elementos de una parte,
    73 = teclas de batería): banco en el 2.º byte del cuerpo, número u16 LE en los 2 últimos.
    refs: [(banco, nº)…] para los primeros registros; el resto queda vacío."""
    nuevo = version >= "4.0.5"
    largo = 0x95 if nuevo else 0x92
    tam = tam or (6746 if nuevo else 6634)
    base = base if base is not None else (0x70F if nuevo else 0x6B4) - 4
    carga = bytearray(tam)
    for k in range(n):
        s = base + k * (4 + largo)
        struct.pack_into(">I", carga, s, largo)
        if k < len(refs):
            banco, num = refs[k]
            carga[s + 5] = banco
            struct.pack_into("<H", carga, s + 4 + largo - 2, num)
    return bytes(carga)


def libreria_real(perfs, wfs, grupo=0x3F1, version="4.0.3", extras=()):
    """Como libreria(), pero con cargas DPFM de verdad.
    perfs: [(nombre, [(banco, nº)…])] — cola y elementos iguales (los de banco 0 solo en la carga).
    wfs: [(id, nombre, tamaño de muestras)]. extras: [(tipo, n_entradas)], p. ej. [("ARP", 2)]."""
    flags = b"\x00\x00\x00\x02\x00\x02" + (b"\x00" * 4 if version >= "4.0.4" else b"")
    bloques, datos = [], []

    def par(tipo, filas):
        """filas: [(id, nombre_largo, nombre, cola, carga)] -> bloques E/D con offsets correctos."""
        regs_e, regs_d, off = [], [], 12
        for id_, largo, corto, cola, carga in filas:
            regs_e.append(registro_entr(len(carga), off, id_, largo, corto, flags=flags, cola=cola))
            regs_d.append(registro_data(carga))
            off += 8 + len(carga)
        bloques.append(("E" + tipo, bloque_registros("E" + tipo, regs_e)))
        datos.append(("D" + tipo, bloque_registros("D" + tipo, regs_d)))

    par("PFM", [((grupo << 12) + i, f"1:{n}", n, _cola(*[x for x in r if x[0]]), carga_perf(r, version))
                for i, (n, r) in enumerate(perfs)])
    if wfs:
        par("WFM", [(i, f"256:{n}", "", b"", n.encode()[:4].ljust(4, b"_")) for i, n, _ in wfs])
    for tipo, cuantos in extras:
        par(tipo, [(k, f"1:{tipo}{k}", f"{tipo}{k}", b"", b"ar") for k in range(cuantos)])
    par("SYS", [(0, "0:sys", "sys", b"", b"sys")])
    if wfs:
        par("WIM", [(i, f"256:{n}", "", b"", n.encode()[:1] * t) for i, n, t in wfs])
    return armar_ysfc(bloques + datos, version=version)


def libreria(perfs, wfs=((0x10001, "a.wav", 10),), grupo=0x3F1, version="4.0.2"):
    """perfs: lista de (nombre, [(banco, nº)…]); wfs: (id, nombre, tamaño de muestras)."""
    ep = [registro_entr(3, 0x0c, (grupo << 12) + i, f"1:{n}", n, cola=_cola(*r)) for i, (n, r) in enumerate(perfs)]
    ew = [registro_entr(1, 0x0c, i, f"256:{n}", "") for i, n, _ in wfs]
    ei = [registro_entr(t, 0x0c, i, f"256:{n}", "") for i, n, t in wfs]
    return armar_ysfc([
        ("EPFM", bloque_registros("EPFM", ep)),
        ("EWFM", bloque_registros("EWFM", ew)),
        ("EWIM", bloque_registros("EWIM", ei)),
        ("DPFM", bloque_registros("DPFM", [registro_data(b"abc") for _ in perfs])),
        ("DWFM", bloque_registros("DWFM", [registro_data(b"m") for _ in wfs])),
        ("DWIM", bloque_registros("DWIM", [registro_data(b"x" * t) for _, _, t in wfs])),
    ], version=version)
