"""Qué librería del PC está en cada ranura de un respaldo, y dónde buscar waveforms que faltan.

El respaldo (.X7A) no guarda el nombre de la librería de cada ranura. Se deduce comparando las
waveforms de cada banco (2–9 = ranura 1–8) con las waveforms (banco 1) de cada .X7L/.X7U indexado,
por (número, nombre, tamaño).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

UMBRAL = 0.9
EXTENSIONES_LIBRERIA = (".X7L", ".X7U")


@dataclass
class Ranura:
    banco: int
    numero_ranura: int
    archivo_id: int | None
    nombre_archivo: str | None
    coincidencia: float
    n_waveforms: int
    mb: float


@dataclass
class Candidato:
    archivo_id: int
    nombre_archivo: str
    motivo: str


def _conjunto(con: sqlite3.Connection, archivo_id: int, banco: int) -> set[tuple]:
    return {(f["numero"], f["nombre"], f["tam"]) for f in con.execute(
        "SELECT numero, nombre, tam FROM waveforms WHERE archivo_id=? AND banco=?", (archivo_id, banco))}


def _librerias(con: sqlite3.Connection, excluir: int,
               extensiones: tuple[str, ...] = EXTENSIONES_LIBRERIA) -> list[sqlite3.Row]:
    marcas = ",".join("?" * len(extensiones))
    return con.execute(
        f"SELECT a.id, a.nombre, a.extension FROM archivos a WHERE a.error IS NULL AND a.id<>? "
        f"AND a.extension IN ({marcas}) AND EXISTS (SELECT 1 FROM waveforms w WHERE w.archivo_id=a.id AND w.banco=1) "
        f"ORDER BY a.nombre", (excluir, *extensiones)).fetchall()


def _coincidencias(con: sqlite3.Connection, respaldo_id: int) -> dict[int, list[tuple[float, sqlite3.Row]]]:
    """Por cada banco ≥ 2 del respaldo: lista (coincidencia, librería) de mayor a menor."""
    bancos = [f[0] for f in con.execute(
        "SELECT DISTINCT banco FROM waveforms WHERE archivo_id=? AND banco>=2 ORDER BY banco", (respaldo_id,))]
    libs = [(lib, _conjunto(con, lib["id"], 1)) for lib in _librerias(con, respaldo_id)]
    resultado = {}
    for banco in bancos:
        s = _conjunto(con, respaldo_id, banco)
        puntajes = [(len(s & conj) / len(s), lib) for lib, conj in libs if s]
        # a igual coincidencia se prefiere .X7L (los .X7U suelen ser copias)
        puntajes.sort(key=lambda x: (-x[0], x[1]["extension"] != ".X7L", x[1]["nombre"]))
        resultado[banco] = puntajes
    return resultado


def identificar_ranuras(con: sqlite3.Connection, respaldo_id: int) -> list[Ranura]:
    ranuras = []
    for banco, puntajes in _coincidencias(con, respaldo_id).items():
        n, tam = con.execute("SELECT COUNT(*), COALESCE(SUM(tam),0) FROM waveforms WHERE archivo_id=? AND banco=?",
                             (respaldo_id, banco)).fetchone()
        mejor, lib = puntajes[0] if puntajes else (0.0, None)
        ok = lib is not None and mejor >= UMBRAL
        ranuras.append(Ranura(banco, banco - 1, lib["id"] if ok else None, lib["nombre"] if ok else None,
                              round(mejor, 3), n, round(tam / 2**20, 1)))
    return ranuras


def candidatos(con: sqlite3.Connection, respaldo_id: int, banco: int, numero: int) -> list[Candidato]:
    """Librerías del PC que podrían ser la que faltaba en esa ranura: tienen una waveform con ese
    número y no coinciden con ninguna librería ya cargada en el respaldo. Solo .X7L: un .X7U es un
    banco User, no algo que se cargue en una ranura de librería."""
    cargadas = {lib["id"] for puntajes in _coincidencias(con, respaldo_id).values()
                for p, lib in puntajes if p >= UMBRAL}
    lista = []
    for lib in _librerias(con, respaldo_id, (".X7L",)):
        if lib["id"] in cargadas:
            continue
        tiene = con.execute("SELECT 1 FROM waveforms WHERE archivo_id=? AND banco=1 AND numero=?",
                            (lib["id"], numero)).fetchone()
        if tiene:
            lista.append(Candidato(lib["id"], lib["nombre"], f"tiene waveform nº {numero} y no está cargada"))
    return lista
