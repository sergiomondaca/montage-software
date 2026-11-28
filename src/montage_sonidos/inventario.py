"""Inventario de una colección de archivos .X7*."""
from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path

from .entradas import entradas, registros_datos, serializar_datos, serializar_entradas
from .ysfc import ArchivoYSFC, ErrorFormato, abrir_ysfc

EXTENSIONES = {".x7l", ".x7u", ".x7a", ".x7b"}
# Bloques de muestras: enormes y opacos, no se re-serializan en la comprobación.
BLOQUES_GRANDES = {"DWIM"}
# Atributos de Windows para archivos de OneDrive que están solo en la nube.
_EN_NUBE = 0x00400000 | 0x00040000 | 0x00001000  # RECALL_ON_DATA_ACCESS | RECALL_ON_OPEN | OFFLINE


def tipo_real(archivo: ArchivoYSFC) -> str:
    ids = {b.id for b in archivo.bloques}
    if "EBLK" in ids:
        return "Bloque"
    if "EPFM" in ids:
        return "Con sonidos"
    return "Desconocido"


def solo_en_nube(ruta: Path) -> bool:
    atributos = getattr(os.stat(ruta), "st_file_attributes", 0)
    return bool(atributos & _EN_NUBE)


def comprobar_ida_y_vuelta(archivo: ArchivoYSFC) -> bool:
    """Cada bloque (salvo los de muestras) se re-serializa idéntico."""
    for b in archivo.bloques:
        if b.id in BLOQUES_GRANDES or b.id in ("EBLK", "DBLK"):
            continue
        if b.id.startswith("E"):
            nuevo = serializar_entradas(b.id, entradas(b, archivo.version))
        else:
            nuevo = serializar_datos(b.id, registros_datos(b))
        if nuevo != bytes(b.datos):
            return False
    return True


def _huella(archivo: ArchivoYSFC, tamano: int) -> str:
    h = hashlib.sha256(str(tamano).encode())
    for b in archivo.bloques:
        if b.id not in BLOQUES_GRANDES:
            h.update(b.datos)
    return h.hexdigest()


def resumen(ruta: Path) -> dict:
    ruta = Path(ruta)
    tamano = ruta.stat().st_size
    a = abrir_ysfc(ruta)
    bloques = {}
    for b in a.bloques:
        bloques[b.id] = int.from_bytes(bytes(b.datos[8:12]), "big") if len(b.datos) >= 12 else 0
    return {
        "ruta": str(ruta),
        "extension": ruta.suffix.upper(),
        "tipo_real": tipo_real(a),
        "con_waveforms": bloques.get("EWIM", 0) > 0,
        "version": a.version,
        "bloques": bloques,
        "tamano_bytes": tamano,
        "ida_y_vuelta": comprobar_ida_y_vuelta(a),
        "huella": _huella(a, tamano),
    }


def buscar(carpeta: Path) -> list[Path]:
    return sorted(p for p in Path(carpeta).rglob("*") if p.is_file() and p.suffix.lower() in EXTENSIONES)


def duplicados(resumenes: list[dict]) -> list[list[str]]:
    grupos: dict[str, list[str]] = {}
    for r in resumenes:
        grupos.setdefault(r["huella"], []).append(r["ruta"])
    return [sorted(g) for g in grupos.values() if len(g) > 1]


def resumen_seguro(ruta: Path) -> dict:
    try:
        return resumen(ruta)
    except (ErrorFormato, OSError) as e:
        return {"ruta": str(ruta), "extension": Path(ruta).suffix.upper(), "error": str(e)}
