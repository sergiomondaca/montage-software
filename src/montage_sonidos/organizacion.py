"""Organización de "Mis sonidos": prefijo propio del usuario (por defecto "SX") + tema.

"SX Jump" → tema "Jump", variante 1; "SX-2 Separate Ways" → tema "Separate Ways", variante 2.
"""
from __future__ import annotations

import re
from functools import lru_cache


@lru_cache(maxsize=16)
def _patron(prefijo: str) -> re.Pattern:
    # prefijo, luego opcionalmente "-" y/o un número de variante, luego espacio o fin
    return re.compile(rf"^{re.escape(prefijo)}(?:-?(\d+))?(?:\s+|$)", re.IGNORECASE)


def es_mio(nombre: str, prefijo: str) -> bool:
    return bool(prefijo) and _patron(prefijo).match(nombre.strip()) is not None


def _limpio(texto: str) -> str:
    return texto.strip().rstrip("*").strip()


def tema(nombre: str, prefijo: str) -> str:
    m = _patron(prefijo).match(nombre.strip()) if prefijo else None
    return _limpio(nombre.strip()[m.end():] if m else nombre)


def variante(nombre: str, prefijo: str) -> int:
    m = _patron(prefijo).match(nombre.strip()) if prefijo else None
    return int(m.group(1)) if m and m.group(1) else 1
