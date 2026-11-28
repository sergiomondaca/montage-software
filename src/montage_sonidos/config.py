"""Configuración del usuario (config.json en %LOCALAPPDATA%\\MontageSonidos)."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

COLECCION = r"C:\Users\sergi\OneDrive\Keyboard & Racks\Montage 7"
SALIDA = str(Path(__file__).resolve().parents[2] / "salida")


def carpeta_datos() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "MontageSonidos"


@dataclass
class Config:
    carpetas: list[str] = field(default_factory=lambda: [COLECCION, SALIDA])
    prefijo_mis_sonidos: str = "SX"
    ruta_indice: str = field(default_factory=lambda: str(carpeta_datos() / "catalogo.sqlite"))


def _ruta_por_defecto() -> Path:
    env = os.environ.get("MONTAGE_SONIDOS_CONFIG")
    return Path(env) if env else carpeta_datos() / "config.json"


def cargar_config(ruta: Path | None = None) -> Config:
    ruta = Path(ruta) if ruta else _ruta_por_defecto()
    if not ruta.exists():
        c = Config()
        guardar_config(c, ruta)
        return c
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    base = Config()
    return Config(carpetas=datos.get("carpetas", base.carpetas),
                  prefijo_mis_sonidos=datos.get("prefijo_mis_sonidos", base.prefijo_mis_sonidos),
                  ruta_indice=datos.get("ruta_indice", base.ruta_indice))


def guardar_config(c: Config, ruta: Path | None = None) -> None:
    ruta = Path(ruta) if ruta else _ruta_por_defecto()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(asdict(c), ensure_ascii=False, indent=2), encoding="utf-8")
