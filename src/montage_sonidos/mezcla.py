"""Constructor de librerías con sonidos de varios archivos (fase 2).

Cada waveform que usa un sonido (del propio archivo, o de una ranura cuyas muestras trae el
respaldo) se copia una sola vez y queda como propia de la librería nueva (banco 1). Se conserva su
número cuando no choca con otra; si choca, se le da el siguiente libre y se reescriben la lista del
índice (cola EPFM) y los elementos de los sonidos que la usan.

Los arpegios y curvas de usuario se referencian igual, con (banco, nº): se copian solo los que usan
los sonidos elegidos, numerados desde 0 en el banco 1, y se reescriben las referencias. Ver
docs/superpowers/specs/2026-11-29-fase-2-constructor-design.md y docs/formato/referencias.md.
"""
from __future__ import annotations

import dataclasses
import os
import struct
from dataclasses import dataclass, field
from pathlib import Path

from .constructor import InformeConstruccion, _par, _escribir
from .dpfm import (NoSoportado, poner_nombre, reescribir_arpegios, reescribir_curvas, reescribir_referencias,
                   ubicar_arpegios, ubicar_curvas, ubicar_referencias, validar_nombre)
from .entradas import Entrada, datos_de, entradas, registros_datos
from .indice import _huella
from .referencias import referencias_waveform
from .waveforms import Waveform, waveforms
from .ysfc import ArchivoYSFC, ErrorFormato, abrir_indices, abrir_ysfc, leer_ysfc

# Bloques que la librería lleva enteros, de un solo origen: no se sabe si las Performances los
# referencian ni cómo (en ningún par CS80 aparece una referencia con banco).
DE_UN_ORIGEN = {"MSQ": "las motion sequences"}
# Entradas que los sonidos referencian por (banco, nº): se copian las usadas y se renumeran.
# tipo: (nombre en singular, plural, máximo por librería)
RENUMERADOS = {"ARP": ("el arpegio", "arpegios", 256), "CRV": ("la curva", "curvas", 8)}
# Se omiten: apuntan a números de Performance que cambian, o no son parte de una librería.
OMITIR = {"LST": "Live Sets", "FVT": "favoritos", "SNG": "songs", "BLK": "bloques",
          "PAT": "patterns", "PCH": "cadenas de patterns"}
ORDEN = ["PFM", "WFM", "ARP", "MSQ", "CRV", "SYS", "WIM"]
def grupo_libreria(version: str) -> int:
    """Grupo de los ids de Performance de una librería: 0x3F1 hasta 4.0.3, 0x3F2 desde 4.0.4 (como
    KApro CS80). Con 0x3F1 en 4.0.5 el teclado carga la librería pero no muestra sus sonidos."""
    return 0x3F2 if tuple(int(x) for x in version.split(".")) >= (4, 0, 4) else 0x3F1


class ErrorMezcla(Exception):
    """No se puede generar la librería; el mensaje se puede mostrar tal cual."""


@dataclass
class Seleccion:
    ruta: Path
    indice: int
    nombre: str | None = None          # nombre nuevo en la librería (el original no se toca)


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

    def por_ref(self, tipo: str) -> dict[tuple[int, int], Entrada]:
        """{(banco, nº): entrada}; el id lleva el banco en los 16 bits altos."""
        return {(e.id >> 16, e.id & 0xFFFF): e for e in self.entradas_de(tipo)}


def _ubicar(tipo: str, carga: bytes):
    return ubicar_arpegios(carga) if tipo == "ARP" else ubicar_curvas(carga)


def _reescribir(tipo: str, carga: bytes, mapa: dict) -> bytes:
    return reescribir_arpegios(carga, mapa) if tipo == "ARP" else reescribir_curvas(carga, mapa)


@dataclass
class _Sonido:
    origen: _Origen
    entrada: Entrada
    mapa: dict                                          # waveforms (b,n)->(1,m)
    otros: dict = field(default_factory=dict)           # tipo -> {(b,n): (1,k)}
    nombre: str | None = None                           # nombre nuevo, ya validado

    @property
    def nombre_final(self) -> str:
        return self.nombre if self.nombre else self.entrada.nombre


@dataclass
class _Plan:
    sonidos: list[_Sonido] = field(default_factory=list)
    copias: list[tuple[_Origen, Waveform, int]] = field(default_factory=list)    # waveform y nº nuevo
    renumerados: dict[str, list[tuple[_Origen, Entrada, int]]] = field(default_factory=dict)
    enteros: dict[str, _Origen] = field(default_factory=dict)                     # MSQ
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
        nombre = None
        if s.nombre is not None:
            try:
                nombre = validar_nombre(s.nombre)
            except ValueError as e:
                plan.motivos.append(f"«{o.perfs[s.indice].nombre.strip()}» ({o.ruta.name}): el nombre nuevo "
                                    f"no sirve. {e}")
                continue
        sonidos.append((o, o.perfs[s.indice], nombre))

    versiones = sorted({o.version for o, _, _ in sonidos})
    if len(versiones) > 1:
        por_version = {v: sorted({o.ruta.name for o, _, _ in sonidos if o.version == v}) for v in versiones}
        detalle = "; ".join(f"{v}: {', '.join(n)}" for v, n in por_version.items())
        plan.motivos.append("Los sonidos vienen de archivos con formatos distintos "
                            f"({detalle}). Por ahora una librería solo junta sonidos del mismo formato.")
    plan.version = versiones[0] if versiones else ""

    for tipo, nombre in DE_UN_ORIGEN.items():
        con = {}
        for o, _, _ in sonidos:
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
    otro_de: dict[str, dict[tuple[str, int, int], int]] = {t: {} for t in RENUMERADOS}
    for o, e, nombre in sonidos:
        quien = f"«{e.nombre.strip()}» ({o.ruta.name})"
        refs = referencias_waveform(e)
        faltan = [r for r in refs if (r.banco, r.numero) not in o.wfs
                  or o.wfs[(r.banco, r.numero)].tam_muestras == 0]
        if faltan:
            plan.motivos.append(f"{quien}: le falta la waveform "
                                + ", ".join(_donde(r.banco, r.numero) for r in faltan) + ".")
            continue
        carga = bytes(datos_de(o.archivo, "PFM", e))
        try:
            otros_refs = {t: _en_orden(_ubicar(t, carga)) for t in RENUMERADOS}
        except NoSoportado:
            plan.motivos.append(f"{quien}: no se entendió la forma de esta Performance (arpegios y "
                                "curvas); no se puede copiar con seguridad.")
            continue
        falta_otro = [f"{RENUMERADOS[t][0]} {_donde(b, n)}" for t, lista in otros_refs.items()
                      for b, n in lista if (b, n) not in o.por_ref(t)]
        if falta_otro:
            plan.motivos.append(f"{quien}: usa " + ", ".join(falta_otro) + ", que no está en el archivo.")
            continue
        otros = {}
        for t, lista in otros_refs.items():
            otros[t] = {}
            for b, n in lista:
                clave = (o.huella, b, n)
                if clave not in otro_de[t]:
                    otro_de[t][clave] = len(otro_de[t])
                    plan.renumerados.setdefault(t, []).append((o, o.por_ref(t)[(b, n)], otro_de[t][clave]))
                otros[t][(b, n)] = (1, otro_de[t][clave])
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
                ubicar_referencias(carga, o.version, [(r.banco, r.numero) for r in refs])
            except NoSoportado:
                plan.motivos.append(f"{quien}: este tipo de sonido (varias partes o batería) aún no se "
                                    "puede mezclar con waveforms de otros archivos.")
                continue
        plan.sonidos.append(_Sonido(o, e, mapa, otros, nombre))
    for t, (_, plural, maximo) in RENUMERADOS.items():
        if len(plan.renumerados.get(t, [])) > maximo:
            plan.motivos.append(f"Los sonidos elegidos usan {len(plan.renumerados[t])} {plural} de usuario; "
                                f"una librería admite {maximo}.")
    return plan


def _en_orden(refs) -> list[tuple[int, int]]:
    """(banco, nº) distintos, en el orden en que aparecen en la carga (numeración estable)."""
    return list(dict.fromkeys((r.banco, r.numero) for r in refs))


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
    for s in plan.sonidos:
        o, e, mapa = s.origen, s.entrada, s.mapa
        refs = [(r.banco, r.numero) for r in referencias_waveform(e)]
        carga = bytes(_cargas(o, "PFM", [e])[0])
        if any(k != v for k, v in mapa.items()):
            carga = reescribir_referencias(carga, o.version, mapa, refs)
        for t, m in s.otros.items():
            if m:
                carga = _reescribir(t, carga, m)
        cola = b"".join(struct.pack(">HH", *mapa[r]) for r in refs) + e.cola[4 * len(refs):]
        if s.nombre:
            carga = poner_nombre(carga, s.nombre)
        perfs.append(dataclasses.replace(e, cola=cola, nombre=s.nombre_final))
        cargas_pfm.append(carga)
    ids_perf = [(grupo_libreria(plan.version) << 12) + k for k in range(len(perfs))]

    bloques: dict[str, tuple[list, list]] = {"PFM": _par("PFM", perfs, cargas_pfm, ids_perf)}
    if plan.copias:
        wfm_e, wfm_c, wfm_ids, wim_e, wim_c, wim_ids = [], [], [], [], [], []
        for o, w, n in plan.copias:
            nuevo_id = (1 << 16) | n
            wfm_e.append(w.entrada); wfm_c += _cargas(o, "WFM", [w.entrada]); wfm_ids.append(nuevo_id)
            wim_e += w.muestras; wim_c += _cargas(o, "WIM", w.muestras); wim_ids += [nuevo_id] * len(w.muestras)
        bloques["WFM"] = _par("WFM", wfm_e, wfm_c, wfm_ids)
        bloques["WIM"] = _par("WIM", wim_e, wim_c, wim_ids)
    for tipo, lista in plan.renumerados.items():
        bloques[tipo] = _par(tipo, [e for _, e, _ in lista],
                             [_cargas(o, tipo, [e])[0] for o, e, _ in lista],
                             [(1 << 16) | k for _, _, k in lista])
        singular = RENUMERADOS[tipo][0].split(" ", 1)[1]
        avisos.append(f"Se copió 1 {singular} de usuario." if len(lista) == 1
                      else f"Se copiaron {len(lista)} {RENUMERADOS[tipo][1]} de usuario.")
    for tipo, o in plan.enteros.items():
        todas = o.entradas_de(tipo)
        bloques[tipo] = _par(tipo, todas, _cargas(o, tipo, todas), [(1 << 16) | k for k in range(len(todas))])
        avisos.append(f"Se copiaron {DE_UN_ORIGEN[tipo]} de usuario de {o.ruta.name}.")
    primero = plan.sonidos[0].origen
    if next((b for b in primero.archivo.bloques if b.id == "ESYS"), None) is not None:
        bloques["SYS"] = ([bytes(next(b for b in primero.archivo.bloques if b.id == "ESYS").datos)],
                          [bytes(next(b for b in primero.archivo.bloques if b.id == "DSYS").datos)])
    omitidos = sorted({OMITIR[b.id[1:]] for s in plan.sonidos for b in s.origen.archivo.bloques
                       if b.id.startswith("E") and b.id[1:] in OMITIR})
    if omitidos:
        avisos.append("Se omitieron: " + ", ".join(omitidos) + ".")

    orden = [t for t in ORDEN if t in bloques]
    lista = [("E" + t, bloques[t][0]) for t in orden] + [("D" + t, bloques[t][1]) for t in orden]
    temporal = destino.with_name(destino.name + ".tmp")
    try:
        if temporal.exists():
            os.remove(temporal)
        _escribir(temporal, _cabecera_de_libreria(primero.archivo.cabecera), lista)
        _verificar(temporal, plan)
        os.replace(temporal, destino)
    finally:
        if temporal.exists():
            os.remove(temporal)
    return InformeConstruccion([s.nombre_final.strip() for s in plan.sonidos],
                               [w.nombre for _, w, _ in plan.copias],
                               sum(w.tam_muestras for _, w, _ in plan.copias), avisos)


RELLENO_LIBRERIA = b"\xff" * 0x50 + b"\x00"   # el de todas las librerías reales


def _cabecera_de_libreria(cabecera: bytes) -> bytes:
    """Los 64 bytes iniciales del origen con el relleno de una librería. El de un respaldo trae la
    tabla de ranuras y los nombres de las librerías cargadas, que no corresponden a una librería."""
    inicio = bytearray(cabecera[:0x40])
    inicio[0x20:0x24] = bytes(4)                 # sin catálogo: _escribir lo arma
    return bytes(inicio) + RELLENO_LIBRERIA


def _verificar(ruta: Path, plan: _Plan) -> None:
    """Relee lo escrito (sin mmap) y comprueba que cada referencia resuelve dentro del archivo."""
    with open(ruta, "rb") as f:
        b = leer_ysfc(f.read(), str(ruta))
    nuevas = entradas(next(x for x in b.bloques if x.id == "EPFM"), b.version)
    if [e.nombre for e in nuevas] != [s.nombre_final for s in plan.sonidos]:
        raise ErrorMezcla("Verificación: los sonidos escritos no coinciden con los elegidos.")
    presentes = {(w.entrada.id >> 16, w.numero): w.tam_muestras for w in waveforms(b)}
    esperadas = {(1, n): w.tam_muestras for _, w, n in plan.copias}
    if presentes != esperadas:
        raise ErrorMezcla("Verificación: las waveforms escritas no coinciden con las copiadas.")
    otros = {t: {(x.id >> 16, x.id & 0xFFFF) for x in entradas(blq, b.version)}
             for t in RENUMERADOS for blq in b.bloques if blq.id == "E" + t}
    for e, s in zip(nuevas, plan.sonidos):
        mapa = s.mapa
        carga = bytes(datos_de(b, "PFM", e))
        for t in RENUMERADOS:
            refs_t = [(r.banco, r.numero) for r in _ubicar(t, carga)]
            if any(r[0] != 1 or r not in otros.get(t, set()) for r in refs_t):
                raise ErrorMezcla(f"Verificación: «{e.nombre.strip()}» apunta a {RENUMERADOS[t][0]} que no está.")
        refs = [(r.banco, r.numero) for r in referencias_waveform(e)]
        if any(r not in presentes for r in refs):
            raise ErrorMezcla(f"Verificación: «{e.nombre.strip()}» apunta a una waveform que no está.")
        if any(k != v for k, v in mapa.items()):
            try:
                ubicar_referencias(carga, b.version, refs)
            except NoSoportado:
                raise ErrorMezcla(f"Verificación: los elementos de «{e.nombre.strip()}» no coinciden "
                                  "con su lista de waveforms.")
