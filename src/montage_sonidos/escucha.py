"""Preparar el envío de un sonido al edit buffer: a qué ranura apuntar sus waveforms y qué avisar.

Las waveforms de una Performance se referencian por (banco, nº): banco 1 = las propias del archivo
(en un .X7L, la librería misma; en un respaldo, las de User) y bancos 2–9 = ranuras de librería 1–8
del teclado en el momento en que se guardó. Al escuchar, cada librería se busca en la ranura donde
está cargada ahora (identificada leyendo el nombre del primer sonido de cada ranura del teclado).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from .entradas import datos_de, entradas
from .midi_traductor import NoSoportado, dpfm_a_midi
from .ranuras import identificar_ranuras
from .ysfc import abrir_indices


@dataclass
class Plan:
    performance_id: int
    nombre: str
    ruta: str
    indice: int
    extension: str
    bancos: dict[int, int] = field(default_factory=dict)    # banco en el archivo → banco en el teclado
    avisos: list[str] = field(default_factory=list)


def _waveforms(n: int) -> str:
    return f"{n} waveform" if n == 1 else f"{n} waveforms"


def _lista(nombres: str | list[str]) -> list[str]:
    return [n.strip() for n in ([nombres] if isinstance(nombres, str) else nombres)]


def identificar_cargadas(con: sqlite3.Connection, nombres: dict[int, str | list[str]]) -> dict[int, list[int]]:
    """Ranura del teclado → archivos .X7L del catálogo que empiezan con los mismos sonidos que esa ranura
    (nombres: los primeros sonidos de cada ranura, como los da Teclado.nombres_ranuras)."""
    out = {}
    for ranura, ns in nombres.items():
        ns = _lista(ns)
        candidatos = con.execute(
            "SELECT a.id FROM archivos a JOIN performances p ON p.archivo_id=a.id "
            "WHERE a.extension='.X7L' AND a.error IS NULL AND p.nombre=? "
            "AND p.indice=(SELECT MIN(indice) FROM performances q WHERE q.archivo_id=a.id) ORDER BY a.id",
            (ns[0],)).fetchall() if ns else []
        out[ranura] = [f["id"] for f in candidatos if [x["nombre"] for x in con.execute(
            "SELECT nombre FROM performances WHERE archivo_id=? ORDER BY indice LIMIT ?",
            (f["id"], len(ns)))] == ns]
    return out


def _firma_respaldo(con: sqlite3.Connection, archivo_id: int, ranura: int) -> list[str]:
    """Nombres de los primeros sonidos que tenía la ranura en el respaldo. El id de una Performance de
    librería es 0x3F0000 + banco MIDI·0x100 + nº (0x3F2800 = banco 28), y la ranura k ocupa los bancos 28+5(k−1) … +4."""
    b0 = 0x28 + 5 * (ranura - 1)
    return [f["nombre"] for f in con.execute(
        "SELECT nombre FROM performances WHERE archivo_id=? AND perf_id BETWEEN ? AND ? ORDER BY perf_id LIMIT 2",
        (archivo_id, 0x3F0000 + (b0 << 8), 0x3F0000 + ((b0 + 4) << 8) + 0xFF))]


def _equivalentes(con: sqlite3.Connection, archivo_id: int) -> set[int]:
    """El archivo y sus copias idénticas (misma huella)."""
    filas = con.execute("SELECT b.id FROM archivos a JOIN archivos b ON b.huella=a.huella WHERE a.id=?",
                        (archivo_id,)).fetchall()
    return {f["id"] for f in filas} | {archivo_id}


def _ranura_actual(cargadas: dict[int, list[int]], ids: set[int]) -> int | None:
    return next((k for k in sorted(cargadas) if ids & set(cargadas[k])), None)


def planificar(con: sqlite3.Connection, performance_id: int, cargadas: dict[int, list[int]],
               nombres: dict[int, str | list[str]] | None = None) -> Plan:
    """cargadas: ranura del teclado → archivos identificados (identificar_cargadas); nombres: los primeros
    sonidos de cada ranura del teclado, para reconocer librerías de un respaldo que no están en el PC."""
    p = con.execute("SELECT p.id, p.nombre, p.indice, p.archivo_id, a.ruta, a.nombre AS archivo, a.extension "
                    "FROM performances p JOIN archivos a ON a.id=p.archivo_id WHERE p.id=?",
                    (performance_id,)).fetchone()
    if p is None:
        raise KeyError(f"no existe el sonido {performance_id}")
    plan = Plan(p["id"], p["nombre"], p["ruta"], p["indice"], p["extension"])
    por_banco: dict[int, int] = {}
    faltan = 0
    for u in con.execute("SELECT banco, resuelta FROM usos WHERE performance_id=?", (performance_id,)):
        por_banco[u["banco"]] = por_banco.get(u["banco"], 0) + 1
        faltan += 0 if u["resuelta"] else 1
    respaldo = p["extension"] == ".X7A"
    if respaldo:
        en_respaldo = {r.banco: r for r in identificar_ranuras(con, p["archivo_id"])}
    for banco, n in sorted(por_banco.items()):
        if banco == 1 and respaldo:
            continue                    # waveforms de User del teclado: se suponen las mismas
        if banco == 1 and p["extension"] == ".X7U":
            plan.avisos.append(f"Usa {_waveforms(n)} de usuario de «{p['archivo']}»: solo suena bien si ese "
                               f"archivo está cargado como User en el teclado.")
            continue
        if banco == 1:
            k = _ranura_actual(cargadas, _equivalentes(con, p["archivo_id"]))
            descripcion = f"«{p['archivo']}»"
        elif respaldo:
            k, descripcion = _ranura_de_respaldo(con, p["archivo_id"], banco - 1, en_respaldo.get(banco),
                                                 cargadas, nombres)
            if descripcion is None:
                plan.avisos.append(f"Usa {_waveforms(n)} de la ranura {banco - 1}, cuya librería no se pudo "
                                   f"identificar: puede no sonar bien.")
                continue
        else:
            plan.avisos.append(f"Usa {_waveforms(n)} de la ranura {banco - 1}, cuya librería no se pudo "
                               f"identificar: puede no sonar bien.")
            continue
        if k is None:
            plan.avisos.append(f"Usa {_waveforms(n)} de {descripcion}, que no está cargada en el "
                               f"teclado: puede no sonar bien.")
        elif k + 1 != banco:
            plan.bancos[banco] = k + 1
    if faltan and not respaldo:
        verbo = "falta" if faltan == 1 else "faltan"
        plan.avisos.append(f"Al archivo le {verbo} {_waveforms(faltan)}: puede no sonar bien.")
    return plan


def mensajes(plan: Plan) -> list[bytes]:
    """Lee la Performance de su archivo y la traduce a los mensajes del edit buffer."""
    a = abrir_indices(Path(plan.ruta), extra=("DPFM",))
    bloque = next((b for b in a.bloques if b.id == "EPFM"), None)
    e = next((x for x in entradas(bloque, a.version) if x.indice == plan.indice), None) if bloque else None
    if e is None:
        raise NoSoportado(f"«{plan.nombre}» ya no está en {Path(plan.ruta).name}: reindexa")
    try:
        return dpfm_a_midi(bytes(datos_de(a, "PFM", e)), a.version, bancos=plan.bancos)
    except NoSoportado as x:
        raise NoSoportado(f"No se puede enviar «{plan.nombre}»: {x}") from x


def _ranura_de_respaldo(con, archivo_id, ranura, identificada, cargadas, nombres):
    """Dónde está ahora la librería que el respaldo tenía en `ranura`: (ranura actual o None, descripción).
    La descripción es None si no se sabe qué librería era."""
    firma = _firma_respaldo(con, archivo_id, ranura)
    archivo = identificada.archivo_id if identificada is not None else None
    if archivo is not None:
        descripcion = f"«{identificada.nombre_archivo}» (ranura {ranura} del respaldo)"
    elif firma:
        descripcion = f"la librería que empieza con «{firma[0]}» (ranura {ranura} del respaldo)"
    else:
        return None, None
    if firma and nombres:
        coinciden = [k for k, ns in sorted(nombres.items()) if _lista(ns) and firma[:len(_lista(ns))] == _lista(ns)]
        if coinciden:
            return (ranura if ranura in coinciden else coinciden[0]), descripcion
    if archivo is not None:
        return _ranura_actual(cargadas, _equivalentes(con, archivo)), descripcion
    return None, descripcion
