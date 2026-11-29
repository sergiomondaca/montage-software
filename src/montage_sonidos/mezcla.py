"""Constructor de librerías con sonidos de varios archivos (fase 2).

Cada waveform que usa un sonido (del propio archivo, o de una ranura cuyas muestras trae el
respaldo) se copia una sola vez y queda como propia de la librería nueva (banco 1). Se conserva su
número cuando no choca con otra; si choca, se le da el siguiente libre y se reescriben la lista del
índice (cola EPFM) y los elementos de los sonidos que la usan. Ver
docs/superpowers/specs/2026-11-29-fase-2-constructor-design.md.
"""
from __future__ import annotations

import dataclasses
import os
import struct
from dataclasses import dataclass, field
from pathlib import Path

from .constructor import InformeConstruccion, _par, _escribir
from .dpfm import NoSoportado, reescribir_referencias, ubicar_referencias
from .entradas import Entrada, datos_de, entradas, registros_datos
from .indice import _huella
from .referencias import referencias_waveform
from .waveforms import Waveform, waveforms
from .ysfc import ArchivoYSFC, ErrorFormato, abrir_indices, abrir_ysfc, leer_ysfc

# Bloques que la librería puede llevar enteros, de un solo origen (no se renumeran).
DE_UN_ORIGEN = {"ARP": "los arpegios", "MSQ": "las motion sequences", "CRV": "las curvas"}
# Se omiten: apuntan a números de Performance que cambian, o no son parte de una librería.
OMITIR = {"LST": "Live Sets", "FVT": "favoritos", "SNG": "songs", "BLK": "bloques",
          "PAT": "patterns", "PCH": "cadenas de patterns"}
ORDEN = ["PFM", "WFM", "ARP", "MSQ", "CRV", "SYS", "WIM"]
GRUPO_LIBRERIA = 0x3F1


class ErrorMezcla(Exception):
    """No se puede generar la librería; el mensaje se puede mostrar tal cual."""


@dataclass
class Seleccion:
    ruta: Path
    indice: int


@dataclass
class _Origen:
    ruta: Path
    archivo: ArchivoYSFC
    huella: str
    perfs: list[Entrada]
    wfs: dict[tuple[int, int], Waveform]

    @property
    def version(self) -> str:
        return self.archivo.version

    def entradas_de(self, tipo: str) -> list[Entrada]:
        b = next((x for x in self.archivo.bloques if x.id == "E" + tipo), None)
        return entradas(b, self.version) if b else []


@dataclass
class _Plan:
    sonidos: list[tuple[_Origen, Entrada, dict]] = field(default_factory=list)   # mapa (b,n)->(1,m)
    copias: list[tuple[_Origen, Waveform, int]] = field(default_factory=list)    # waveform y nº nuevo
    enteros: dict[str, _Origen] = field(default_factory=dict)                     # ARP/MSQ/CRV
    motivos: list[str] = field(default_factory=list)
    version: str = ""


def _abrir(ruta: Path, cache: dict) -> _Origen:
    clave = str(Path(ruta).resolve()).lower()
    if clave not in cache:
        a = abrir_ysfc(Path(ruta))
        b = next((x for x in a.bloques if x.id == "EPFM"), None)
        perfs = entradas(b, a.version) if b else []
        wfs = {(w.entrada.id >> 16, w.numero): w for w in waveforms(a)}
        cache[clave] = _Origen(Path(ruta), a, _huella(abrir_indices(Path(ruta)), Path(ruta).stat().st_size),
                               perfs, wfs)
    return cache[clave]


def _donde(banco: int, numero: int) -> str:
    return f"nº {numero} del propio archivo" if banco == 1 else f"de la ranura {banco - 1}, nº {numero}"


def _planificar(selecciones: list[Seleccion]) -> _Plan:
    plan, cache = _Plan(), {}
    sonidos = []
    for s in selecciones:
        o = _abrir(s.ruta, cache)
        if not 0 <= s.indice < len(o.perfs):
            plan.motivos.append(f"{o.ruta.name} no tiene el sonido nº {s.indice}.")
            continue
        sonidos.append((o, o.perfs[s.indice]))

    versiones = sorted({o.version for o, _ in sonidos})
    if len(versiones) > 1:
        por_version = {v: sorted({o.ruta.name for o, _ in sonidos if o.version == v}) for v in versiones}
        detalle = "; ".join(f"{v}: {', '.join(n)}" for v, n in por_version.items())
        plan.motivos.append("Los sonidos vienen de archivos con formatos distintos "
                            f"({detalle}). Por ahora una librería solo junta sonidos del mismo formato.")
    plan.version = versiones[0] if versiones else ""

    for tipo, nombre in DE_UN_ORIGEN.items():
        con = {}
        for o, _ in sonidos:
            if o.entradas_de(tipo):
                con.setdefault(o.huella, o)
        if len(con) > 1:
            nombres = ", ".join(sorted(o.ruta.name for o in con.values()))
            plan.motivos.append(f"{nombre.capitalize()} de usuario vendrían de más de un archivo "
                                f"({nombres}); por ahora solo pueden venir de uno.")
        elif con:
            plan.enteros[tipo] = next(iter(con.values()))

    # Números nuevos: se conserva el original (si era propio y está libre); si no, el siguiente libre.
    nuevo_de: dict[tuple[str, int, int], int] = {}
    usados: set[int] = set()
    for o, e in sonidos:
        refs = referencias_waveform(e)
        faltan = [r for r in refs if (r.banco, r.numero) not in o.wfs
                  or o.wfs[(r.banco, r.numero)].tam_muestras == 0]
        if faltan:
            plan.motivos.append(f"«{e.nombre.strip()}» ({o.ruta.name}): le falta la waveform "
                                + ", ".join(_donde(r.banco, r.numero) for r in faltan) + ".")
            continue
        mapa = {}
        for r in refs:
            clave = (o.huella, r.banco, r.numero)
            if clave not in nuevo_de:
                n = r.numero if r.banco == 1 and r.numero not in usados else _libre(usados)
                usados.add(n)
                nuevo_de[clave] = n
                plan.copias.append((o, o.wfs[(r.banco, r.numero)], n))
            mapa[(r.banco, r.numero)] = (1, nuevo_de[clave])
        if any(k != v for k, v in mapa.items()):
            try:
                ubicar_referencias(bytes(datos_de(o.archivo, "PFM", e)), o.version,
                                   [(r.banco, r.numero) for r in refs])
            except NoSoportado:
                plan.motivos.append(f"«{e.nombre.strip()}» ({o.ruta.name}): este tipo de sonido (varias "
                                    "partes o batería) aún no se puede mezclar con waveforms de otros archivos.")
                continue
        plan.sonidos.append((o, e, mapa))
    return plan


def _libre(usados: set[int]) -> int:
    n = 1
    while n in usados:
        n += 1
    return n


def revisar(selecciones: list[Seleccion]) -> list[str]:
    """Motivos por los que no se puede generar la librería (lista vacía: se puede)."""
    return _planificar(selecciones).motivos


def _cargas(o: _Origen, tipo: str, lista: list[Entrada]) -> list[memoryview]:
    bloque = next(x for x in o.archivo.bloques if x.id == "D" + tipo)
    por_offset, pos = {}, 12
    for r in registros_datos(bloque):
        por_offset[pos] = r.carga
        pos += len(r.crudo)
    try:
        return [por_offset[e.offset_datos] for e in lista]
    except KeyError as k:
        raise ErrorFormato(f"una entrada de E{tipo} apunta a un offset sin datos ({k})", str(o.ruta))


def construir_mezcla(selecciones: list[Seleccion], destino: Path,
                     sobrescribir: bool = False) -> InformeConstruccion:
    destino = Path(destino)
    if destino.exists() and not sobrescribir:
        raise FileExistsError(f"el archivo de salida ya existe: {destino}")
    for s in selecciones:
        if destino.exists() and os.path.samefile(destino, s.ruta):
            raise FileExistsError(f"la salida no puede ser uno de los archivos de origen: {destino}")
    plan = _planificar(selecciones)
    if plan.motivos:
        raise ErrorMezcla("\n".join(plan.motivos))
    if not plan.sonidos:
        raise ErrorMezcla("No hay sonidos para la librería.")
    avisos = []

    # Performances: cola y carga con los números nuevos.
    perfs, cargas_pfm = [], []
    for o, e, mapa in plan.sonidos:
        refs = [(r.banco, r.numero) for r in referencias_waveform(e)]
        carga = bytes(_cargas(o, "PFM", [e])[0])
        if any(k != v for k, v in mapa.items()):
            carga = reescribir_referencias(carga, o.version, mapa, refs)
        cola = b"".join(struct.pack(">HH", *mapa[r]) for r in refs) + e.cola[4 * len(refs):]
        perfs.append(dataclasses.replace(e, cola=cola))
        cargas_pfm.append(carga)
    ids_perf = [(GRUPO_LIBRERIA << 12) + k for k in range(len(perfs))]

    bloques: dict[str, tuple[list, list]] = {"PFM": _par("PFM", perfs, cargas_pfm, ids_perf)}
    if plan.copias:
        wfm_e, wfm_c, wfm_ids, wim_e, wim_c, wim_ids = [], [], [], [], [], []
        for o, w, n in plan.copias:
            nuevo_id = (1 << 16) | n
            wfm_e.append(w.entrada); wfm_c += _cargas(o, "WFM", [w.entrada]); wfm_ids.append(nuevo_id)
            wim_e += w.muestras; wim_c += _cargas(o, "WIM", w.muestras); wim_ids += [nuevo_id] * len(w.muestras)
        bloques["WFM"] = _par("WFM", wfm_e, wfm_c, wfm_ids)
        bloques["WIM"] = _par("WIM", wim_e, wim_c, wim_ids)
    for tipo, o in plan.enteros.items():
        bloques[tipo] = ([bytes(next(b for b in o.archivo.bloques if b.id == "E" + tipo).datos)],
                         [bytes(next(b for b in o.archivo.bloques if b.id == "D" + tipo).datos)])
        avisos.append(f"Se copiaron {DE_UN_ORIGEN[tipo]} de usuario de {o.ruta.name}.")
    primero = plan.sonidos[0][0]
    if next((b for b in primero.archivo.bloques if b.id == "ESYS"), None) is not None:
        bloques["SYS"] = ([bytes(next(b for b in primero.archivo.bloques if b.id == "ESYS").datos)],
                          [bytes(next(b for b in primero.archivo.bloques if b.id == "DSYS").datos)])
    omitidos = sorted({OMITIR[b.id[1:]] for o, _, _ in plan.sonidos for b in o.archivo.bloques
                       if b.id.startswith("E") and b.id[1:] in OMITIR})
    if omitidos:
        avisos.append("Se omitieron: " + ", ".join(omitidos) + ".")

    orden = [t for t in ORDEN if t in bloques]
    lista = [("E" + t, bloques[t][0]) for t in orden] + [("D" + t, bloques[t][1]) for t in orden]
    temporal = destino.with_name(destino.name + ".tmp")
    try:
        if temporal.exists():
            os.remove(temporal)
        _escribir(temporal, primero.archivo.cabecera, lista)
        _verificar(temporal, plan)
        os.replace(temporal, destino)
    finally:
        if temporal.exists():
            os.remove(temporal)
    return InformeConstruccion([e.nombre.strip() for _, e, _ in plan.sonidos],
                               [w.nombre for _, w, _ in plan.copias],
                               sum(w.tam_muestras for _, w, _ in plan.copias), avisos)


def _verificar(ruta: Path, plan: _Plan) -> None:
    """Relee lo escrito (sin mmap) y comprueba que cada referencia resuelve dentro del archivo."""
    with open(ruta, "rb") as f:
        b = leer_ysfc(f.read(), str(ruta))
    nuevas = entradas(next(x for x in b.bloques if x.id == "EPFM"), b.version)
    if [e.nombre for e in nuevas] != [e.nombre for _, e, _ in plan.sonidos]:
        raise ErrorMezcla("Verificación: los sonidos escritos no coinciden con los elegidos.")
    presentes = {(w.entrada.id >> 16, w.numero): w.tam_muestras for w in waveforms(b)}
    esperadas = {(1, n): w.tam_muestras for _, w, n in plan.copias}
    if presentes != esperadas:
        raise ErrorMezcla("Verificación: las waveforms escritas no coinciden con las copiadas.")
    for e, (o, vieja, mapa) in zip(nuevas, plan.sonidos):
        refs = [(r.banco, r.numero) for r in referencias_waveform(e)]
        if any(r not in presentes for r in refs):
            raise ErrorMezcla(f"Verificación: «{e.nombre.strip()}» apunta a una waveform que no está.")
        if any(k != v for k, v in mapa.items()):
            try:
                ubicar_referencias(bytes(datos_de(b, "PFM", e)), b.version, refs)
            except NoSoportado:
                raise ErrorMezcla(f"Verificación: los elementos de «{e.nombre.strip()}» no coinciden "
                                  "con su lista de waveforms.")
