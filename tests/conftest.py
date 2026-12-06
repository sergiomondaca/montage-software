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


def carga_perf(refs, version="4.0.3", n=8, base=None, tam=None, partes=1, arps=(), curvas=()):
    """Carga DPFM con la estructura real: 5 secciones comunes, nº de partes, cabeceras de parte
    (754 bytes, 762 en 4.0.5; sus últimos 144 son 16 registros de controlador de 9 bytes), y al final
    un registro [u32 0x3A][58] de arpegios por parte (8 u16 LE). Más una cadena de `n` registros
    [u32 BE largo][cuerpo] (8 = elementos de una parte, 73 = teclas de batería): banco en el 2.º byte
    del cuerpo, número u16 LE en los 2 últimos.
    refs: [(banco, nº)…] para los primeros registros; el resto queda vacío.
    arps: [[u16 × hasta 8] por parte]. curvas: [(parte, registro, banco, nº)]."""
    nuevo = version >= "4.0.5"
    largo = 0x95 if nuevo else 0x92
    tam = tam or (6746 if nuevo else 6634)
    base = base if base is not None else (0x70F if nuevo else 0x6B4) - 4
    carga = bytearray(tam)
    comun, lp = (512, 762) if nuevo else (432, 754)
    struct.pack_into(">I", carga, 0, comun)
    p = 4 + comun
    for _ in range(4):
        struct.pack_into(">I", carga, p, 4)
        p += 8
    struct.pack_into(">I", carga, p, partes)
    p += 4
    cabeceras = []
    for _ in range(partes):
        struct.pack_into(">I", carga, p, lp)
        cabeceras.append(p + 4)
        for j in range(16):
            carga[p + 4 + lp - 144 + 9 * j + 5] = 5   # tipo de curva de fábrica
        p += 4 + lp
    for parte, j, banco, num in curvas:
        q = cabeceras[parte] + lp - 144 + 9 * j
        carga[q], carga[q + 3], carga[q + 5] = 1, banco, num
    for k in range(partes):
        s = tam - 62 * (partes - k)
        struct.pack_into(">I", carga, s, 0x3A)
        valores = list(arps[k]) if k < len(arps) else []
        for j, v in enumerate(valores):
            struct.pack_into("<H", carga, s + 4 + 2 * j, v)
    for k in range(n):
        s = base + k * (4 + largo)
        struct.pack_into(">I", carga, s, largo)
        if k < len(refs):
            banco, num = refs[k]
            carga[s + 5] = banco
            struct.pack_into("<H", carga, s + 4 + largo - 2, num)
    return bytes(carga)


def libreria_real(perfs, wfs, grupo=0x3F1, version="4.0.3", extras=(), etiqueta="", relleno=None):
    """Como libreria(), pero con cargas DPFM de verdad.
    perfs: [(nombre, [(banco, nº)…])] o [(nombre, refs, {arps=…, curvas=…})] — cola y elementos
    iguales (los de banco 0 solo en la carga).
    wfs: [(id, nombre, tamaño de muestras)].
    extras: [(tipo, n_entradas)] con ids 0x10000+k, o [(tipo, [ids…])]; p. ej. [("ARP", 2)].
    La carga de cada entrada extra es f"{etiqueta}{tipo}{id:x}"."""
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

    filas = []
    for i, (n, r, *op) in enumerate(perfs):
        opciones = dict(op[0]) if op else {}
        id_perf = opciones.pop("id", (grupo << 12) + i)          # {"id": 0x3F2800} fija el id de la Performance
        filas.append((id_perf, f"1:{n}", n, _cola(*[x for x in r if x[0]]),
                      carga_perf(r, version, **opciones)))
    par("PFM", filas)
    if wfs:
        par("WFM", [(i, f"256:{n}", "", b"", n.encode()[:4].ljust(4, b"_")) for i, n, _ in wfs])
    for tipo, cuales in extras:
        ids = [0x10000 + k for k in range(cuales)] if isinstance(cuales, int) else list(cuales)
        par(tipo, [(i, f"1:{tipo}{i:x}", f"{tipo}{i:x}", b"", f"{etiqueta}{tipo}{i:x}".encode())
                   for i in ids])
    par("SYS", [(0, "0:sys", "sys", b"", b"sys")])
    if wfs:
        par("WIM", [(i, f"256:{n}", "", b"", n.encode()[:1] * t) for i, n, t in wfs])
    if relleno is None:
        return armar_ysfc(bloques + datos, version=version)
    return armar_ysfc(bloques + datos, version=version, relleno=relleno)


def libreria(perfs, wfs=((0x10001, "a.wav", 10),), grupo=0x3F1, version="4.0.2"):
    """perfs: lista de (nombre, [(banco, nº)…]) o (nombre, refs, id de Performance);
    wfs: (id, nombre, tamaño de muestras)."""
    ep = [registro_entr(3, 0x0c, p[2] if len(p) > 2 else (grupo << 12) + i, f"1:{p[0]}", p[0], cola=_cola(*p[1]))
          for i, p in enumerate(perfs)]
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


def respaldo_real() -> Path | None:
    """El respaldo real del teclado: en la colección de OneDrive o, si todavía no se movió, en salida/."""
    from montage_sonidos.inventario import solo_en_nube
    if COLECCION.exists():
        for p in COLECCION.rglob("MontageBackup.X7A"):
            if not solo_en_nube(p):
                return p
    viejo = Path(__file__).resolve().parents[1] / "salida" / "MontageBackup.X7A"
    return viejo if viejo.exists() else None
