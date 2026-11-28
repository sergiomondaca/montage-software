"""Constructor de librerías: copia Performances elegidas y solo las waveforms que usan.

Fase 0: un solo archivo de origen; las waveforms conservan su id original (no se renumeran),
así que los datos de las Performances se copian sin tocar. Las Performances se renumeran
seguidas. Ver docs/formato/referencias.md.
"""
from __future__ import annotations

import os
import struct
from dataclasses import dataclass, field
from pathlib import Path

from .entradas import Entrada, entradas, registros_datos
from .referencias import faltantes, referencias_waveform
from .waveforms import waveforms
from .ysfc import INICIO_CATALOGO, ArchivoYSFC, Bloque, ErrorFormato, abrir_indices, abrir_ysfc

# Bloques que se copian enteros (no sabemos aún qué usa cada Performance de ellos).
COPIAR_ENTEROS = {"SYS": None, "ARP": "arpegios de usuario", "MSQ": "motion sequences",
                  "CRV": "curvas de usuario"}
# Se omiten: Live Sets y favoritos apuntan a números de Performance que cambian.
OMITIR = {"LST": "Live Sets", "FVT": "favoritos", "SNG": "songs", "BLK": "bloques"}


@dataclass
class InformeConstruccion:
    performances: list[str]
    waveforms: list[str]
    tam_bytes: int
    avisos: list[str] = field(default_factory=list)


def _bloque_por_id(a: ArchivoYSFC, id_: str) -> Bloque | None:
    return next((b for b in a.bloques if b.id == id_), None)


NOMBRES_BLOQUE = {"EPFM": "Performances"}


def _bloque(a: ArchivoYSFC, id_: str, ruta: Path) -> Bloque:
    """Como _bloque_por_id, pero el bloque es obligatorio."""
    b = _bloque_por_id(a, id_)
    if b is None:
        que = NOMBRES_BLOQUE.get(id_, "el bloque")
        raise ErrorFormato(f"el archivo no tiene {que} (bloque {id_})", str(ruta))
    return b


def _registro_entr(e: Entrada, tam: int, offset: int, campos: bytes) -> bytes:
    cuerpo = (struct.pack(">II", tam, offset) + campos + e.nombre_largo.encode("latin-1") + b"\x00"
              + e.nombre.encode("latin-1") + b"\x00" + e.cola)
    return b"Entr" + struct.pack(">I", len(cuerpo)) + cuerpo


def _par(tipo: str, elegidas: list[Entrada], cargas: list[memoryview], ids: list[int] | None = None
         ) -> tuple[list, list]:
    """Arma los bloques E{tipo} y D{tipo} (como listas de trozos) para las entradas elegidas."""
    regs_e, trozos_d, off = [], [], 12
    for k, (e, carga) in enumerate(zip(elegidas, cargas)):
        campos = e.campos if ids is None else struct.pack(">I", ids[k]) + e.campos[4:]
        regs_e.append(_registro_entr(e, len(carga), off, campos))
        trozos_d += [b"Data" + struct.pack(">I", len(carga)), carga]
        off += 8 + len(carga)
    cuerpo_e = struct.pack(">I", len(regs_e)) + b"".join(regs_e)
    bloque_e = [("E" + tipo).encode() + struct.pack(">I", len(cuerpo_e)) + cuerpo_e]
    tam_d = 4 + sum(len(t) for t in trozos_d)
    bloque_d = [("D" + tipo).encode() + struct.pack(">II", tam_d, len(elegidas))] + trozos_d
    return bloque_e, bloque_d


def _cargas(a: ArchivoYSFC, tipo: str, elegidas: list[Entrada], ruta: Path) -> list[memoryview]:
    regs = registros_datos(_bloque(a, "D" + tipo, ruta))
    por_offset = {}
    pos = 12
    for r in regs:
        por_offset[pos] = r.carga
        pos += len(r.crudo)
    try:
        return [por_offset[e.offset_datos] for e in elegidas]
    except KeyError as k:
        raise ErrorFormato(f"una entrada de E{tipo} apunta a un offset sin datos ({k})", str(ruta))


def _escribir(destino: Path, cabecera: bytes, bloques: list[tuple[str, list]]) -> None:
    cat_tam_orig = struct.unpack_from(">I", cabecera, 0x20)[0]
    relleno = cabecera[INICIO_CATALOGO + cat_tam_orig:]
    inicio = bytearray(cabecera[:INICIO_CATALOGO])
    inicio[0x20:0x24] = struct.pack(">I", 8 * len(bloques))
    inicio[0x30:0x34] = struct.pack(">I", len(relleno))
    pos = INICIO_CATALOGO + 8 * len(bloques) + len(relleno)
    catalogo = bytearray()
    for id_, trozos in bloques:
        catalogo += id_.encode() + struct.pack(">I", pos)
        pos += sum(len(t) for t in trozos)
    with open(destino, "xb") as f:
        f.write(bytes(inicio) + bytes(catalogo) + relleno)
        for _, trozos in bloques:
            for t in trozos:
                f.write(t)


def construir_libreria(origen: Path, indices_perf: list[int], destino: Path,
                       sobrescribir: bool = False) -> InformeConstruccion:
    origen, destino = Path(origen), Path(destino)
    if destino.exists() and (not sobrescribir or os.path.samefile(destino, origen)):
        raise FileExistsError(f"el archivo de salida ya existe: {destino}")
    a = abrir_ysfc(origen)
    perfs = entradas(_bloque(a, "EPFM", origen), a.version)
    for i in indices_perf:
        if not 0 <= i < len(perfs):
            raise IndexError(f"no existe la Performance {i} (el archivo tiene {len(perfs)})")
    elegidas = [perfs[i] for i in indices_perf]
    avisos = []

    usados = set()
    for e in elegidas:
        usados |= {r.waveform_id for r in referencias_waveform(e)}
        if faltan := faltantes(a, e):
            lista = ", ".join(f"{r.banco}:{r.numero}" for r in faltan)
            avisos.append(f"{e.nombre.strip()}: usa waveforms que no vienen en el archivo ({lista}); "
                          "sonará incompleto salvo que esa librería esté cargada en la misma ranura")
    ws = [w for w in waveforms(a) if w.entrada.id in usados]
    for w in ws:
        if w.tam_muestras == 0:
            avisos.append(f"La waveform {w.nombre} está en el índice pero sin muestras: los sonidos que la "
                          "usan quedarán mudos en esa parte.")

    base_id = elegidas[0].id & ~0xFFF if elegidas else 0x3F1000
    ids_perf = [base_id + k for k in range(len(elegidas))]
    bloques_e, bloques_d = [], []
    ids_origen = [b.id for b in a.bloques]
    for id_ in ids_origen:
        if not id_.startswith("E"):
            continue
        tipo = id_[1:]
        if tipo == "PFM":
            e, d = _par("PFM", elegidas, _cargas(a, "PFM", elegidas, origen), ids_perf)
        elif tipo in ("WFM", "WIM"):
            ent = [w.entrada for w in ws] if tipo == "WFM" else [m for w in ws for m in w.muestras]
            if not ent:
                continue
            e, d = _par(tipo, ent, _cargas(a, tipo, ent, origen))
        elif tipo in COPIAR_ENTEROS:
            e, d = [bytes(_bloque(a, id_, origen).datos)], [bytes(_bloque(a, "D" + tipo, origen).datos)]
            if COPIAR_ENTEROS[tipo]:
                avisos.append(f"Se copiaron todos los {COPIAR_ENTEROS[tipo]} del origen.")
        else:
            nombre = OMITIR.get(tipo, f"bloques {id_}")
            avisos.append(f"Se omitieron los {nombre} del origen.")
            continue
        bloques_e.append((id_, e))
        bloques_d.append(("D" + tipo, d))
    if struct.unpack_from(">I", a.cabecera, 0x3C)[0] != 0xFFFFFFFF:
        avisos.append("La cabecera del origen tiene un campo desconocido en 0x3C; se copió tal cual.")

    # Se escribe a un temporal, se verifica y solo entonces reemplaza al destino: si algo falla,
    # el destino (o la librería que había antes) queda intacto.
    temporal = destino.with_name(destino.name + ".tmp")
    try:
        _escribir(temporal, a.cabecera, bloques_e + bloques_d)
        _verificar(temporal, elegidas, ws)
        os.replace(temporal, destino)
    finally:
        if temporal.exists():
            os.remove(temporal)
    return InformeConstruccion([e.nombre.strip() for e in elegidas], [w.nombre for w in ws],
                               sum(w.tam_muestras for w in ws), avisos)


def _verificar(destino: Path, elegidas: list[Entrada], ws) -> None:
    # abrir_indices no usa mmap: el archivo no queda bloqueado si la verificación falla.
    _comprobar(abrir_indices(destino), destino, elegidas, ws)


def _comprobar(b: ArchivoYSFC, destino: Path, elegidas: list[Entrada], ws) -> None:
    nuevas = entradas(_bloque(b, "EPFM", destino), b.version)
    if [e.nombre for e in nuevas] != [e.nombre for e in elegidas]:
        raise ErrorFormato("verificación: las Performances escritas no coinciden", str(destino))
    presentes = {w.entrada.id: w.tam_muestras for w in waveforms(b)}
    if presentes != {w.entrada.id: w.tam_muestras for w in ws}:
        raise ErrorFormato("verificación: las waveforms escritas no coinciden", str(destino))
    for e_nueva, e_vieja in zip(nuevas, elegidas):
        if e_nueva.cola != e_vieja.cola or len(faltantes(b, e_nueva)) != len(_faltantes_en(e_vieja, presentes)):
            raise ErrorFormato(f"verificación: {e_nueva.nombre!r} perdió waveforms", str(destino))


def _faltantes_en(e: Entrada, presentes: dict[int, int]):
    return [r for r in referencias_waveform(e) if r.waveform_id not in presentes]
