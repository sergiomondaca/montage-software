"""Borrador de la librería que se está armando en la ventana (se guarda solo, en JSON).

Cada sonido se recuerda por ruta del archivo + posición en su índice + nombre: así sobrevive a una
reindexación (los ids de la base cambian) y, si el archivo ya no está, se puede decir cuál falta.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

# Memoria de librerías del MONTAGE (a confirmar contra el manual).
CAPACIDAD = 1_750 * 2**20
NOMBRE_POR_DEFECTO = "Mi librería"
_RESERVADOS = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


@dataclass
class ItemBorrador:
    ruta: str
    indice: int
    nombre: str                         # el original: con él se reencuentra el sonido en el índice
    nuevo_nombre: str | None = None     # el que llevará en la librería generada


@dataclass
class Borrador:
    nombre: str = NOMBRE_POR_DEFECTO
    items: list[ItemBorrador] = field(default_factory=list)


def cargar_borrador(ruta: Path) -> Borrador:
    """El borrador guardado; si no existe o está dañado, uno vacío."""
    try:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        return Borrador(str(datos.get("nombre") or NOMBRE_POR_DEFECTO),
                        [ItemBorrador(str(i["ruta"]), int(i["indice"]), str(i["nombre"]),
                                      str(i["nuevo_nombre"]) if i.get("nuevo_nombre") else None)
                         for i in datos["items"]])
    except (OSError, ValueError, KeyError, TypeError):
        return Borrador()


def guardar_borrador(b: Borrador, ruta: Path) -> None:
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(ruta.name + ".tmp")
    temporal.write_text(json.dumps(asdict(b), ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporal, ruta)


def nombre_de_archivo(nombre: str) -> str:
    """El nombre del borrador convertido en un nombre de archivo válido en Windows."""
    limpio = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", nombre)
    limpio = re.sub(r"\s+", " ", limpio).strip(" .")
    if not limpio:
        return NOMBRE_POR_DEFECTO
    if limpio.split(".")[0].upper() in _RESERVADOS:
        limpio += "_"
    return limpio


# --- Nombres propios: el nombre que el usuario le da a un sonido para sus librerías -------------

def clave_sonido(ruta: str, indice: int, nombre: str) -> str:
    return f"{ruta}|{indice}|{nombre}"


def cargar_nombres(ruta: Path) -> dict[str, str]:
    try:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in datos.items()}
    except (OSError, ValueError, AttributeError):
        return {}


def guardar_nombres(nombres: dict[str, str], ruta: Path) -> None:
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(ruta.name + ".tmp")
    temporal.write_text(json.dumps(nombres, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporal, ruta)
