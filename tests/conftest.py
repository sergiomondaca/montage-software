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
