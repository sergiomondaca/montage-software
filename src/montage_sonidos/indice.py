"""Índice SQLite de la colección: archivos, Performances, waveforms y qué usa cada sonido.

Se llena con abrir_indices (solo bloques E*, sin muestras) y se actualiza de forma incremental:
un archivo con el mismo tamaño y fecha de modificación no se relee.
"""
from __future__ import annotations

import hashlib
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .entradas import datos_de, entradas
from .inventario import solo_en_nube, tipo_real
from .referencias import referencias_waveform
from .waveforms import waveforms
from .ysfc import ArchivoYSFC, ErrorFormato, abrir_indices

ESQUEMA = """
CREATE TABLE IF NOT EXISTS archivos(
    id INTEGER PRIMARY KEY, ruta TEXT UNIQUE, nombre TEXT, extension TEXT, tamano INT, mtime REAL,
    creado REAL, version TEXT, tipo TEXT, huella TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS performances(
    id INTEGER PRIMARY KEY, archivo_id INT, indice INT, perf_id INT, grupo INT, nombre TEXT,
    categoria INT, incompleto INT, huella_carga TEXT);
CREATE TABLE IF NOT EXISTS waveforms(
    id INTEGER PRIMARY KEY, archivo_id INT, wid INT, banco INT, numero INT, nombre TEXT, tam INT);
CREATE TABLE IF NOT EXISTS usos(performance_id INT, banco INT, numero INT, resuelta INT);
CREATE INDEX IF NOT EXISTS i_perf_nombre ON performances(nombre);
CREATE INDEX IF NOT EXISTS i_perf_archivo ON performances(archivo_id);
CREATE INDEX IF NOT EXISTS i_wf_archivo ON waveforms(archivo_id);
CREATE INDEX IF NOT EXISTS i_usos_perf ON usos(performance_id);
"""


@dataclass
class ResumenIndexacion:
    nuevos: int = 0
    actualizados: int = 0
    sin_cambios: int = 0
    eliminados: int = 0
    con_error: int = 0


VERSION_ESQUEMA = 3   # 3: huella del contenido de cada Performance


def abrir_indice(ruta: Path) -> sqlite3.Connection:
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(ruta))
    con.row_factory = sqlite3.Row
    if con.execute("PRAGMA user_version").fetchone()[0] < VERSION_ESQUEMA:
        # esquema viejo: se rehace y la próxima indexación relee todo
        con.executescript("DROP TABLE IF EXISTS usos; DROP TABLE IF EXISTS performances; "
                          "DROP TABLE IF EXISTS waveforms; DROP TABLE IF EXISTS archivos;")
        con.execute(f"PRAGMA user_version = {VERSION_ESQUEMA}")
    con.executescript(ESQUEMA)
    return con


def fecha_llegada(st) -> float:
    """Cuándo llegó el archivo a este PC. Los archivos guardados por el teclado traen fecha de
    modificación 2000-01-01 (no tiene reloj), así que se usa la fecha de creación en el disco."""
    return getattr(st, "st_birthtime", st.st_ctime)


def mb_a_descargar(rutas: list[Path]) -> float:
    return sum(p.stat().st_size for p in rutas if solo_en_nube(p)) / 2**20


def _huella(a: ArchivoYSFC, tamano: int) -> str:
    h = hashlib.sha256(str(tamano).encode())
    for b in a.bloques:
        if b.id.startswith("E"):          # la huella del archivo no depende de los bloques extra
            h.update(b.datos)
    return h.hexdigest()


def _huella_carga(a: ArchivoYSFC, e) -> str | None:
    """Resumen del contenido de una Performance: dos copias idénticas (p. ej. la misma librería
    guardada dos veces en un respaldo) tienen la misma."""
    try:
        return hashlib.sha1(bytes(datos_de(a, "PFM", e))).hexdigest()
    except ErrorFormato:
        return None


def _borrar(con: sqlite3.Connection, archivo_id: int) -> None:
    con.execute("DELETE FROM usos WHERE performance_id IN (SELECT id FROM performances WHERE archivo_id=?)",
                (archivo_id,))
    con.execute("DELETE FROM performances WHERE archivo_id=?", (archivo_id,))
    con.execute("DELETE FROM waveforms WHERE archivo_id=?", (archivo_id,))
    con.execute("DELETE FROM archivos WHERE id=?", (archivo_id,))


def _insertar(con: sqlite3.Connection, ruta: Path, tamano: int, mtime: float, creado: float) -> bool:
    """Inserta un archivo y su contenido. Devuelve False si no se pudo leer."""
    fila = (str(ruta), ruta.name, ruta.suffix.upper(), tamano, mtime, creado)
    try:
        a = abrir_indices(ruta, extra=("DPFM",))
        perfs_bloque = next((b for b in a.bloques if b.id == "EPFM"), None)
        perfs = entradas(perfs_bloque, a.version) if perfs_bloque else []
        ws = waveforms(a)
        usos = [(e, referencias_waveform(e)) for e in perfs]
    except (ErrorFormato, OSError) as e:
        con.execute("INSERT INTO archivos(ruta, nombre, extension, tamano, mtime, creado, error) VALUES (?,?,?,?,?,?,?)",
                    fila + (str(e),))
        return False
    cur = con.execute("INSERT INTO archivos(ruta, nombre, extension, tamano, mtime, creado, version, tipo, huella) "
                      "VALUES (?,?,?,?,?,?,?,?,?)", fila + (a.version, tipo_real(a), _huella(a, tamano)))
    archivo_id = cur.lastrowid
    presentes = {w.entrada.id for w in ws}
    con.executemany("INSERT INTO waveforms(archivo_id, wid, banco, numero, nombre, tam) VALUES (?,?,?,?,?,?)",
                    [(archivo_id, w.entrada.id, w.entrada.id >> 16, w.numero, w.nombre.rstrip(), w.tam_muestras)
                     for w in ws])
    for e, refs in usos:
        cat = e.nombre_largo.split(":", 1)[0]
        incompleto = any(r.waveform_id not in presentes for r in refs)
        cur = con.execute("INSERT INTO performances(archivo_id, indice, perf_id, grupo, nombre, categoria, incompleto, "
                          "huella_carga) VALUES (?,?,?,?,?,?,?,?)",
                          (archivo_id, e.indice, e.id, e.id >> 12, e.nombre.rstrip(),
                           int(cat) if cat.isdigit() else None, int(incompleto), _huella_carga(a, e)))
        con.executemany("INSERT INTO usos(performance_id, banco, numero, resuelta) VALUES (?,?,?,?)",
                        [(cur.lastrowid, r.banco, r.numero, int(r.waveform_id in presentes)) for r in refs])
    return True


# Una sola indexación a la vez en todo el proceso (la ventana puede pedirla desde varios hilos).
_CANDADO = threading.Lock()


def indexar(con: sqlite3.Connection, rutas: list[Path],
            al_progresar: Callable[[str], None] | None = None) -> ResumenIndexacion:
    with _CANDADO:
        return _indexar(con, rutas, al_progresar)


def _indexar(con: sqlite3.Connection, rutas: list[Path],
             al_progresar: Callable[[str], None] | None) -> ResumenIndexacion:
    r = ResumenIndexacion()
    rutas = [Path(p) for p in rutas]
    actuales = {str(p) for p in rutas}
    for fila in con.execute("SELECT id, ruta FROM archivos").fetchall():
        if fila["ruta"] not in actuales:
            with con:
                _borrar(con, fila["id"])
            r.eliminados += 1
    for p in rutas:
        previo = con.execute("SELECT id, tamano, mtime, error FROM archivos WHERE ruta=?", (str(p),)).fetchone()
        try:
            st = p.stat()
        except OSError:  # desapareció o se movió mientras se indexaba (p. ej. OneDrive sincronizando)
            if previo:
                with con:
                    _borrar(con, previo["id"])
                r.eliminados += 1
            continue
        # un archivo que falló antes se reintenta siempre: el error pudo ser pasajero
        if (previo and previo["error"] is None
                and previo["tamano"] == st.st_size and previo["mtime"] == st.st_mtime):
            r.sin_cambios += 1
            continue
        if al_progresar:
            al_progresar(p.name)
        with con:
            if previo:
                _borrar(con, previo["id"])
            ok = _insertar(con, p, st.st_size, st.st_mtime, fecha_llegada(st))
        if not ok:
            r.con_error += 1
        elif previo:
            r.actualizados += 1
        else:
            r.nuevos += 1
    return r
