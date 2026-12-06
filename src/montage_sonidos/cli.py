"""Línea de comandos: montage-sonidos inspeccionar | inventario | construir | indexar | ventana."""
from __future__ import annotations

import argparse
import csv
import struct
import sys
from pathlib import Path

from .constructor import construir_libreria
from .entradas import datos_de, entradas
from .referencias import faltantes
from .inventario import buscar, duplicados, resumen_seguro, solo_en_nube
from .ysfc import ErrorFormato, abrir_ysfc


def _waveforms_de_cola(cola: bytes) -> list[str]:
    n = len(cola) // 4
    return [f"{b}:{w}" for b, w in struct.iter_unpack(">HH", cola[:n * 4])]


def _inspeccionar(args) -> int:
    a = abrir_ysfc(Path(args.ruta))
    print(f"Archivo: {args.ruta}")
    print(f"Versión: {a.version}")
    print("Bloques:")
    for b in a.bloques:
        n = int.from_bytes(bytes(b.datos[8:12]), "big") if len(b.datos) >= 12 else 0
        print(f"  {b.id}  offset 0x{b.offset:08X}  {len(b.datos):>12,} bytes  {n} registros")
    if args.entradas:
        tipo = args.entradas.upper()
        bloque = next((b for b in a.bloques if b.id == "E" + tipo), None)
        if bloque is None:
            raise ErrorFormato(f"el archivo no tiene bloque E{tipo}")
        es = entradas(bloque, a.version)
        if args.hex is not None:
            e = es[args.hex]
            datos = bytes(datos_de(a, tipo, e)[:512])
            print(f"\nDatos de la entrada {e.indice} ({e.nombre_largo}), primeros {len(datos)} bytes:")
            for i in range(0, len(datos), 16):
                print(f"  {i:04X}: {datos[i:i + 16].hex(' ')}")
            return 0
        print(f"\nEntradas de E{tipo}:")
        for e in es:
            wf = _waveforms_de_cola(e.cola) if tipo == "PFM" else []
            extra = f"  waveforms: {' '.join(wf)}" if wf else ""
            if tipo == "PFM" and (faltan := faltantes(a, e)):
                extra += "  FALTAN: " + " ".join(f"{r.banco}:{r.numero}" for r in faltan)
            print(f"  {e.indice:>4}  id 0x{e.id:08X}  {e.tam_datos:>11,} b  banderas {e.banderas.hex()}  "
                  f"{e.nombre_largo!r}{extra}")
    return 0


def _inventario(args) -> int:
    rutas = buscar(Path(args.carpeta))
    total = sum(p.stat().st_size for p in rutas)
    nube = sum(p.stat().st_size for p in rutas if solo_en_nube(p))
    print(f"{len(rutas)} archivos, {total / 2**20:,.0f} MB en total "
          f"({nube / 2**20:,.0f} MB solo en la nube; leerlos los descargará).")
    if not args.si and input("¿Continuar? (s/n) ").strip().lower() != "s":
        print("Cancelado.")
        return 1
    filas = []
    for p in rutas:
        r = resumen_seguro(p)
        filas.append(r)
        if "error" in r:
            print(f"  ERROR  {p.name}: {r['error']}")
        else:
            ok = "ok" if r["ida_y_vuelta"] else "DIFIERE"
            print(f"  {r['extension']:5} {r['tipo_real']:12} v{r['version']}  {ok:7} {p.name}  "
                  f"{' '.join(f'{k}={v}' for k, v in r['bloques'].items())}")
    grupos = duplicados([f for f in filas if "huella" in f])
    if grupos:
        print("\nArchivos con el mismo contenido:")
        for g in grupos:
            print("  - " + "  =  ".join(Path(x).name for x in g))
    if args.csv:
        campos = ["ruta", "extension", "tipo_real", "con_waveforms", "version", "bloques",
                  "tamano_bytes", "ida_y_vuelta", "huella", "error"]
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=campos)
            w.writeheader()
            for r in filas:
                w.writerow({k: r.get(k, "") for k in campos})
        print(f"\nInventario guardado en {args.csv}")
    return 0


def _construir(args) -> int:
    try:
        indices = [int(x) for x in args.perf.split(",") if x.strip()]
    except ValueError:
        raise ErrorFormato(f"--perf debe ser una lista de números separados por comas, no {args.perf!r}")
    inf = construir_libreria(Path(args.origen), indices, Path(args.salida), args.sobrescribir)
    print(f"Librería creada: {args.salida}")
    print(f"Performances ({len(inf.performances)}):")
    for n in inf.performances:
        print(f"  - {n}")
    print(f"Waveforms ({len(inf.waveforms)}), {inf.tam_bytes / 2**20:,.1f} MB de muestras:")
    for n in inf.waveforms:
        print(f"  - {n}")
    for a in inf.avisos:
        print(f"Aviso: {a}")
    return 0


def _mezclar(args) -> int:
    from .mezcla import Seleccion, construir_mezcla
    selecciones = []
    for texto in args.origenes:
        ruta, _, lista = texto.rpartition(":")
        try:
            indices = [int(x) for x in lista.split(",") if x.strip()]
        except ValueError:
            indices = []
        if not ruta or not indices:
            raise ErrorFormato(f"cada origen va como RUTA:i,j (índices desde 0), no {texto!r}")
        selecciones += [Seleccion(Path(ruta), i) for i in indices]
    inf = construir_mezcla(selecciones, Path(args.destino), args.sobrescribir)
    print(f"Librería creada: {args.destino}")
    print(f"Sonidos ({len(inf.performances)}):")
    for n in inf.performances:
        print(f"  - {n}")
    print(f"Waveforms ({len(inf.waveforms)}), {inf.tam_bytes / 2**20:,.1f} MB de muestras.")
    for a in inf.avisos:
        print(f"Aviso: {a}")
    return 0


def _indexar(args) -> int:
    from .config import cargar_config
    from .consultas import Catalogo
    cat = Catalogo(cargar_config())
    p = cat.preparar_indexacion()
    print(f"{p['archivos']} archivos, {p['mb_total']:,.0f} MB ({p['mb_nube']:,.0f} MB solo en la nube; "
          "leerlos los descargará).")
    if not args.si and input("¿Continuar? (s/n) ").strip().lower() != "s":
        print("Cancelado.")
        return 1
    r = cat.indexar()
    print(", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in r.items()))
    print(f"Índice: {cat.config.ruta_indice}")
    return 0


def _ventana(args) -> int:
    from .config import cargar_config
    from .ventana import abrir_ventana
    abrir_ventana(cargar_config())
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="montage-sonidos", description="Herramientas para archivos del MONTAGE")
    sub = p.add_subparsers(dest="orden", required=True)
    i = sub.add_parser("inspeccionar", help="muestra la estructura de un archivo .X7*")
    i.add_argument("ruta")
    i.add_argument("--entradas", metavar="TIPO", help="lista las entradas de un tipo (PFM, WFM, WIM, LST…)")
    i.add_argument("--hex", type=int, metavar="INDICE", help="vuelca los datos de una entrada (requiere --entradas)")
    v = sub.add_parser("inventario", help="recorre una carpeta y resume todos los .X7*")
    v.add_argument("carpeta")
    v.add_argument("--csv", metavar="SALIDA")
    v.add_argument("--si", action="store_true", help="no pedir confirmación")
    c = sub.add_parser("construir", help="crea una librería nueva con algunas Performances de otra")
    c.add_argument("origen")
    c.add_argument("--perf", required=True, help="índices de Performances separados por comas, p. ej. 0,3,7")
    c.add_argument("--salida", required=True)
    c.add_argument("--sobrescribir", action="store_true")
    m = sub.add_parser("mezclar", help="crea una librería con sonidos de uno o varios archivos")
    m.add_argument("destino")
    m.add_argument("origenes", nargs="+", metavar="RUTA:i,j", help="archivo y números de sonido (desde 0)")
    m.add_argument("--sobrescribir", action="store_true")
    x = sub.add_parser("indexar", help="actualiza el índice del catálogo con las carpetas de la configuración")
    x.add_argument("--si", action="store_true", help="no pedir confirmación")
    sub.add_parser("ventana", help="abre la ventana del catálogo")
    args = p.parse_args(argv)
    ordenes = {"inspeccionar": _inspeccionar, "inventario": _inventario, "construir": _construir,
               "indexar": _indexar, "ventana": _ventana, "mezclar": _mezclar}
    from .mezcla import ErrorMezcla
    try:
        return ordenes[args.orden](args)
    except ErrorMezcla as e:
        print(f"No se puede generar la librería:\n{e}", file=sys.stderr)
        return 2
    except FileExistsError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    except ErrorFormato as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    except (OSError, IndexError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
