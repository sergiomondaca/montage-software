"""Consultas del catálogo para la ventana. Todo devuelve tipos JSON (dict/list/str/int/float/bool/None)."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from .borrador import (CAPACIDAD, ItemBorrador, cargar_borrador, cargar_nombres, clave_sonido, guardar_borrador,
                       guardar_nombres, nombre_de_archivo)
from .config import Config
from .dpfm import validar_nombre
from .escucha import Plan, identificar_cargadas, mensajes, planificar
from .indice import abrir_indice, indexar, mb_a_descargar
from .inventario import buscar
from .mezcla import ErrorMezcla, Seleccion, construir_mezcla, revisar
from .organizacion import es_mio, tema, variante
from .ranuras import candidatos, identificar_ranuras

GRUPO_USER = 0x3F2
SIN_LIBRERIA = "Sin librería"
MB = 2**20


def _like(busqueda: str) -> str:
    return f"%{busqueda.strip()}%"


def _donde(banco: int, numero: int) -> str:
    return f"nº {numero} del propio archivo" if banco == 1 else f"de la ranura {banco - 1}, nº {numero}"


class Catalogo:
    def __init__(self, config: Config):
        self.config = config
        self.con = abrir_indice(Path(config.ruta_indice))

    # --- indexación -----------------------------------------------------------------------
    def rutas(self) -> list[Path]:
        vistas, lista = set(), []
        for carpeta in self.config.carpetas:
            if Path(carpeta).is_dir():
                for p in buscar(Path(carpeta)):
                    if str(p).lower() not in vistas:
                        vistas.add(str(p).lower())
                        lista.append(p)
        return lista

    def preparar_indexacion(self) -> dict:
        rutas = self.rutas()
        return {"archivos": len(rutas), "mb_total": round(sum(p.stat().st_size for p in rutas) / MB, 1),
                "mb_nube": round(mb_a_descargar(rutas), 1)}

    def indexar(self) -> dict:
        return asdict(indexar(self.con, self.rutas()))

    def _ultimo_respaldo(self) -> int | None:
        """El .X7A copiado al PC más recientemente (su fecha de modificación no sirve: el teclado
        guarda con fecha 2000-01-01)."""
        f = self.con.execute("SELECT id FROM archivos WHERE extension='.X7A' AND error IS NULL "
                             "ORDER BY creado DESC LIMIT 1").fetchone()
        return f["id"] if f else None

    def _motivo(self, performance_id: int, incompleto: bool) -> str | None:
        """Por qué un sonido no se puede llevar a una librería, sin abrir archivos (solo el índice)."""
        if not incompleto:
            return None
        faltan = self.con.execute("SELECT banco, numero FROM usos WHERE performance_id=? AND resuelta=0 "
                                  "ORDER BY banco, numero", (performance_id,)).fetchall()
        return "Le falta la waveform " + ", ".join(_donde(f["banco"], f["numero"]) for f in faltan) + "."

    # --- vistas ---------------------------------------------------------------------------
    def _preparar_alias(self) -> None:
        """Tabla temporal alias(pid, propio) con los nombres propios, para buscar y ordenar en SQL."""
        self.con.execute("CREATE TEMP TABLE IF NOT EXISTS alias(pid INTEGER PRIMARY KEY, propio TEXT)")
        self.con.execute("DELETE FROM alias")
        for clave, propio in self._nombres().items():
            ruta, indice, nombre = clave.split("|", 2)
            f = self.con.execute("SELECT p.id FROM performances p JOIN archivos a ON a.id=p.archivo_id "
                                 "WHERE a.ruta=? AND p.indice=? AND p.nombre=?", (ruta, int(indice), nombre)).fetchone()
            if f is not None:
                self.con.execute("INSERT OR REPLACE INTO alias VALUES (?, ?)", (f["id"], propio))
        # Escribir en la tabla temporal abre una transacción que retiene la base: sin cerrarla, la
        # ventana no podía reindexar ("database is locked") desde su otro hilo.
        self.con.commit()

    def mis_sonidos(self, busqueda: str = "") -> dict:
        prefijo = self.config.prefijo_mis_sonidos
        self._preparar_alias()
        # El mismo sonido puede estar en varios archivos: gana el respaldo completo (.X7A, que trae
        # las librerías de cada ranura) y, entre iguales, el último copiado al PC. Dentro de ese
        # archivo se muestran todos, aunque dos sonidos se llamen igual.
        filas = self.con.execute(
            "SELECT p.id, p.nombre, al.propio, p.grupo, p.incompleto, p.archivo_id, a.nombre AS archivo "
            "FROM performances p JOIN archivos a ON a.id=p.archivo_id LEFT JOIN alias al ON al.pid=p.id "
            "WHERE p.nombre LIKE ? OR al.propio LIKE ? "
            "ORDER BY a.extension<>'.X7A', a.creado DESC, p.indice", (_like(busqueda), _like(busqueda))).fetchall()
        respaldo = self._ultimo_respaldo()
        temas: dict[str, list[dict]] = {}
        duenio: dict[str, int] = {}
        otros = set()
        for f in filas:
            if es_mio(f["nombre"], prefijo):
                if duenio.setdefault(f["nombre"], f["archivo_id"]) != f["archivo_id"]:
                    continue
                mostrado = f["propio"] or f["nombre"]
                propio_es_mio = es_mio(mostrado, prefijo)
                motivo = self._motivo(f["id"], bool(f["incompleto"]))
                temas.setdefault(tema(mostrado, prefijo) if propio_es_mio else mostrado.strip(), []).append({
                    "id": f["id"], "nombre": mostrado, "original": f["nombre"] if f["propio"] else None,
                    "variante": variante(mostrado, prefijo) if propio_es_mio else 1,
                    "incompleto": bool(f["incompleto"]), "archivo": f["archivo"],
                    "incluible": motivo is None, "motivo": motivo})
            elif f["grupo"] == GRUPO_USER and respaldo is not None and f["archivo_id"] == respaldo:
                otros.add(f["nombre"])
        return {"temas": [{"tema": t, "sonidos": sorted(s, key=lambda x: (x["variante"], x["nombre"].lower()))}
                          for t, s in sorted(temas.items(), key=lambda x: x[0].lower())],
                "otros_user": len(otros)}

    def _filas_catalogo(self, busqueda: str, archivo_id: int | None, limite: int | None):
        self._preparar_alias()
        donde, params = "(p.nombre LIKE ? OR al.propio LIKE ?)", [_like(busqueda), _like(busqueda)]
        if archivo_id is not None:
            donde += " AND p.archivo_id=?"
            params.append(archivo_id)
        total = self.con.execute(f"SELECT COUNT(*) FROM performances p LEFT JOIN alias al ON al.pid=p.id "
                                 f"WHERE {donde}", params).fetchone()[0]
        filas = self.con.execute(
            f"SELECT p.id, p.nombre, al.propio, p.categoria, p.incompleto, p.perf_id, p.grupo, a.nombre AS archivo, "
            f"a.extension, a.huella, a.creado, p.archivo_id, p.huella_carga, (SELECT MIN(q.grupo) FROM performances q WHERE q.archivo_id=p.archivo_id) AS grupo_min, "
            f"(SELECT COUNT(*) FROM usos u WHERE u.performance_id=p.id) AS n_wf, "
            f"(SELECT COALESCE(SUM(w.tam),0) FROM usos u JOIN waveforms w ON w.archivo_id=p.archivo_id "
            f" AND w.banco=u.banco AND w.numero=u.numero WHERE u.performance_id=p.id) AS bytes "
            f"FROM performances p JOIN archivos a ON a.id=p.archivo_id LEFT JOIN alias al ON al.pid=p.id "
            f"WHERE {donde} ORDER BY COALESCE(al.propio, p.nombre) COLLATE NOCASE"
            + (" LIMIT ?" if limite is not None else ""), params + ([limite] if limite is not None else [])).fetchall()
        return total, filas

    def _fila_catalogo(self, f) -> dict:
        motivo = self._motivo(f["id"], bool(f["incompleto"]))
        return {"id": f["id"], "nombre": f["propio"] or f["nombre"], "original": f["nombre"] if f["propio"] else None,
                "archivo": f["archivo"], "categoria": f["categoria"], "n_waveforms": f["n_wf"],
                "mb": round(f["bytes"] / MB, 1), "incompleto": bool(f["incompleto"]),
                "incluible": motivo is None, "motivo": motivo}

    def catalogo(self, busqueda: str = "", archivo_id: int | None = None, limite: int = 500) -> dict:
        total, filas = self._filas_catalogo(busqueda, archivo_id, limite)
        return {"total": total, "sonidos": [self._fila_catalogo(f) for f in filas]}

    @staticmethod
    def _libreria_de(f) -> str:
        """A qué librería pertenece un sonido. En un respaldo (.X7A/.X7B), los de User van primero: el
        grupo más bajo del archivo, ids por debajo de 0x800; lo demás son copias de librerías cargadas."""
        if f["extension"] in (".X7A", ".X7B"):
            if f["grupo"] == f["grupo_min"] and (f["perf_id"] & 0xFFF) < 0x800:
                return SIN_LIBRERIA
            return f"Librerías en {f['archivo']}"
        return f["archivo"][:-4] if f["extension"] == ".X7L" else f["archivo"]

    def catalogo_por_libreria(self, busqueda: str = "") -> dict:
        """Sonidos agrupados por librería, sin repetidos: un .X7U idéntico a una .X7L no aparece; la
        copia de una librería dentro de un respaldo tampoco si esa librería está como .X7L; lo que no
        es de ninguna librería va a Sin librería, una sola vez por nombre (gana el respaldo más
        reciente, como en Mis sonidos)."""
        _, filas = self._filas_catalogo(busqueda, None, None)
        huellas_x7l = {f["huella"] for f in self.con.execute("SELECT huella FROM archivos WHERE extension='.X7L'")}
        nombres_x7l = {f["nombre"] for f in self.con.execute(
            "SELECT DISTINCT p.nombre FROM performances p JOIN archivos a ON a.id=p.archivo_id "
            "WHERE a.extension='.X7L'")}
        grupos: dict[str, list] = {}
        vistos: set[tuple] = set()
        for f in filas:
            libreria = self._libreria_de(f)
            if f["extension"] not in (".X7L", ".X7A", ".X7B"):
                if f["huella"] in huellas_x7l:
                    continue                                   # copia idéntica de una librería
                libreria = SIN_LIBRERIA
            elif libreria.startswith("Librerías en ") and f["nombre"] in nombres_x7l:
                continue                                       # esa librería ya está como .X7L
            if f["huella_carga"] is not None and libreria != SIN_LIBRERIA:   # Sin librería tiene su propia regla
                clave = (libreria, f["nombre"], f["huella_carga"])
                if clave in vistos:
                    continue                                   # copia idéntica en el mismo grupo
                vistos.add(clave)
            grupos.setdefault(libreria, []).append(f)
        if SIN_LIBRERIA in grupos:
            preferencia = sorted(grupos[SIN_LIBRERIA], key=lambda f: (f["extension"] != ".X7A", -(f["creado"] or 0)))
            duenio: dict[str, int] = {}
            for f in preferencia:
                duenio.setdefault(f["nombre"], f["archivo_id"])
            grupos[SIN_LIBRERIA] = [f for f in grupos[SIN_LIBRERIA] if duenio[f["nombre"]] == f["archivo_id"]]
        orden = sorted(grupos, key=lambda n: (n == SIN_LIBRERIA, n.lower()))
        return {"total": sum(len(grupos[n]) for n in orden),
                "librerias": [{"nombre": n, "sonidos": [self._fila_catalogo(f) for f in grupos[n]]} for n in orden]}

    def detalle(self, performance_id: int) -> dict:
        p = self.con.execute(
            "SELECT p.*, a.nombre AS archivo, a.ruta, a.extension FROM performances p "
            "JOIN archivos a ON a.id=p.archivo_id WHERE p.id=?", (performance_id,)).fetchone()
        if p is None:
            return {"error": f"no existe el sonido {performance_id}"}
        if p["extension"] == ".X7A":
            origen = "User" if p["grupo"] == GRUPO_USER else "Librería en respaldo"
        else:
            origen = f"Archivo {p['extension']}"
        wfs = []
        for u in self.con.execute("SELECT * FROM usos WHERE performance_id=? ORDER BY banco, numero", (performance_id,)):
            w = self.con.execute("SELECT nombre, tam FROM waveforms WHERE archivo_id=? AND banco=? AND numero=?",
                                 (p["archivo_id"], u["banco"], u["numero"])).fetchone()
            presente = bool(u["resuelta"]) and w is not None
            wfs.append({
                "banco": u["banco"], "numero": u["numero"],
                "nombre": w["nombre"] if presente else None,
                "mb": round(w["tam"] / MB, 1) if presente else None,
                "estado": "en el archivo" if presente else "falta",
                "ranura": u["banco"] - 1 if u["banco"] >= 2 else None,
                "candidatos": [] if presente else
                [c.nombre_archivo for c in candidatos(self.con, p["archivo_id"], u["banco"], u["numero"])],
            })
        return {"id": p["id"], "nombre": p["nombre"], "archivo": p["archivo"], "ruta": p["ruta"],
                "origen": origen, "incompleto": bool(p["incompleto"]), "waveforms": wfs, "solo_fabrica": not wfs}

    # --- escuchar en el teclado -----------------------------------------------------------
    def plan_escucha(self, performance_id: int, nombres_ranuras: dict[int, list[str]]) -> Plan:
        """nombres_ranuras: ranura del teclado → nombres de sus primeros sonidos (Teclado.nombres_ranuras)."""
        return planificar(self.con, performance_id, identificar_cargadas(self.con, nombres_ranuras), nombres_ranuras)

    def preparar_escucha(self, performance_id: int,
                         nombres_ranuras: dict[int, list[str]]) -> tuple[Plan, list[bytes]]:
        plan = self.plan_escucha(performance_id, nombres_ranuras)
        return plan, mensajes(plan)

    def archivos(self) -> dict:
        filas = self.con.execute(
            "SELECT a.*, (SELECT COUNT(*) FROM performances p WHERE p.archivo_id=a.id) AS n_s, "
            "(SELECT COUNT(*) FROM waveforms w WHERE w.archivo_id=a.id) AS n_w "
            "FROM archivos a ORDER BY a.nombre COLLATE NOCASE").fetchall()
        por_huella: dict[str, list[str]] = {}
        for f in filas:
            if f["huella"]:
                por_huella.setdefault(f["huella"], []).append(f["nombre"])
        respaldo = self._ultimo_respaldo()
        ranuras = [] if respaldo is None else [
            {"numero_ranura": r.numero_ranura, "nombre_archivo": r.nombre_archivo, "n_waveforms": r.n_waveforms,
             "mb": r.mb} for r in identificar_ranuras(self.con, respaldo)]
        return {
            "archivos": [{"id": f["id"], "nombre": f["nombre"], "ruta": f["ruta"], "tipo": f["tipo"],
                          "version": f["version"], "mb": round(f["tamano"] / MB, 1), "n_sonidos": f["n_s"],
                          "n_waveforms": f["n_w"], "error": f["error"]} for f in filas],
            "duplicados": sorted(sorted(g, key=str.lower) for g in por_huella.values() if len(g) > 1),
            "ranuras": ranuras,
        }

    # --- borrador de librería -------------------------------------------------------------
    def _ruta_borrador(self) -> Path:
        return Path(self.config.ruta_indice).parent / "borrador.json"

    def _destino(self, nombre: str) -> Path:
        return Path(self.config.carpeta_salida) / f"{nombre_de_archivo(nombre)}.X7L"

    def _en_indice(self, item: ItemBorrador):
        return self.con.execute(
            "SELECT p.id, p.archivo_id, a.huella FROM performances p JOIN archivos a ON a.id=p.archivo_id "
            "WHERE a.ruta=? AND p.indice=? AND p.nombre=?", (item.ruta, item.indice, item.nombre)).fetchone()

    def borrador(self) -> dict:
        b = cargar_borrador(self._ruta_borrador())
        sonidos, motivos, selecciones, tamanos = [], [], [], {}
        for pos, item in enumerate(b.items):
            f = self._en_indice(item)
            archivo = Path(item.ruta).name
            sonidos.append({"posicion": pos, "nombre": item.nuevo_nombre or item.nombre,
                            "original": item.nombre if item.nuevo_nombre else None,
                            "archivo": archivo, "existe": f is not None})
            if f is None:
                motivos.append(f"«{item.nombre}» ya no está en {archivo} (¿se movió o se borró el archivo?).")
                continue
            selecciones.append(Seleccion(Path(item.ruta), item.indice, item.nuevo_nombre))
            for w in self.con.execute(
                    "SELECT u.banco, u.numero, w.tam FROM usos u JOIN waveforms w ON w.archivo_id=? "
                    "AND w.banco=u.banco AND w.numero=u.numero WHERE u.performance_id=?", (f["archivo_id"], f["id"])):
                tamanos[(f["huella"], w["banco"], w["numero"])] = w["tam"]   # la misma waveform cuenta una vez
        if selecciones:
            try:
                motivos += revisar(selecciones)
            except Exception as e:  # un archivo ilegible no debe romper la ventana
                motivos.append(f"No se pudo revisar la selección: {e}")
        respaldo = self._ultimo_respaldo()
        libre = None
        if respaldo is not None:
            usado = self.con.execute("SELECT COALESCE(SUM(tam),0) FROM waveforms WHERE archivo_id=? "
                                     "AND banco BETWEEN 2 AND 9", (respaldo,)).fetchone()[0]
            libre = round((CAPACIDAD - usado) / MB, 1)
        return {"nombre": b.nombre, "sonidos": sonidos, "n_waveforms": len(tamanos),
                "mb": round(sum(tamanos.values()) / MB, 1), "capacidad_mb": round(CAPACIDAD / MB),
                "libre_hoy_mb": libre, "motivos": motivos, "puede_generar": bool(sonidos) and not motivos}

    def _ruta_nombres(self) -> Path:
        return Path(self.config.ruta_indice).parent / "nombres.json"

    def _nombres(self) -> dict[str, str]:
        return cargar_nombres(self._ruta_nombres())

    def renombrar(self, performance_id: int, nombre: str) -> dict:
        """Nombre propio de un sonido para las librerías que se generen; el original no se toca.
        También se aplica a ese sonido si ya está en el borrador."""
        f = self.con.execute("SELECT p.indice, p.nombre, a.ruta FROM performances p JOIN archivos a "
                             "ON a.id=p.archivo_id WHERE p.id=?", (performance_id,)).fetchone()
        if f is None:
            return {"error": f"no existe el sonido {performance_id}"}
        try:
            limpio = validar_nombre(nombre)
        except ValueError as e:
            return {"error": str(e)}
        propio = None if limpio == f["nombre"].strip() else limpio
        nombres, clave = self._nombres(), clave_sonido(f["ruta"], f["indice"], f["nombre"])
        if propio:
            nombres[clave] = propio
        else:
            nombres.pop(clave, None)
        guardar_nombres(nombres, self._ruta_nombres())
        b = cargar_borrador(self._ruta_borrador())
        tocados = [i for i in b.items if (i.ruta, i.indice, i.nombre) == (f["ruta"], f["indice"], f["nombre"])]
        for i in tocados:
            i.nuevo_nombre = propio
        if tocados:
            guardar_borrador(b, self._ruta_borrador())
        return {"id": performance_id, "nombre": propio or f["nombre"], "original": f["nombre"] if propio else None}

    def agregar_al_borrador(self, performance_id: int) -> dict:
        f = self.con.execute("SELECT p.indice, p.nombre, a.ruta FROM performances p JOIN archivos a "
                             "ON a.id=p.archivo_id WHERE p.id=?", (performance_id,)).fetchone()
        if f is None:
            return {"error": f"no existe el sonido {performance_id}"}
        motivos = revisar([Seleccion(Path(f["ruta"]), f["indice"])])
        if motivos:
            return {"error": " ".join(motivos)}
        b = cargar_borrador(self._ruta_borrador())
        b.items.append(ItemBorrador(f["ruta"], f["indice"], f["nombre"],
                                    self._nombres().get(clave_sonido(f["ruta"], f["indice"], f["nombre"]))))
        guardar_borrador(b, self._ruta_borrador())
        return self.borrador()

    def quitar_del_borrador(self, posicion: int) -> dict:
        b = cargar_borrador(self._ruta_borrador())
        if 0 <= posicion < len(b.items):
            del b.items[posicion]
            guardar_borrador(b, self._ruta_borrador())
        return self.borrador()

    def renombrar_borrador(self, nombre: str) -> dict:
        b = cargar_borrador(self._ruta_borrador())
        b.nombre = nombre.strip() or b.nombre
        guardar_borrador(b, self._ruta_borrador())
        return self.borrador()

    def renombrar_sonido(self, posicion: int, nombre: str) -> dict:
        """Nombre que llevará el sonido en la librería generada; el original no se toca."""
        b = cargar_borrador(self._ruta_borrador())
        if not 0 <= posicion < len(b.items):
            return {"error": f"no hay un sonido en la posición {posicion + 1}"}
        try:
            limpio = validar_nombre(nombre)
        except ValueError as e:
            return {"error": str(e)}
        item = b.items[posicion]
        item.nuevo_nombre = None if limpio == item.nombre.strip() else limpio
        guardar_borrador(b, self._ruta_borrador())
        return self.borrador()

    def generar_borrador(self, sobrescribir: bool = False) -> dict:
        estado = self.borrador()
        if not estado["puede_generar"]:
            return {"error": " ".join(estado["motivos"]) or "La librería no tiene sonidos."}
        b = cargar_borrador(self._ruta_borrador())
        destino = self._destino(b.nombre)
        if destino.exists() and not sobrescribir:
            return {"existe": True, "ruta": str(destino)}
        destino.parent.mkdir(parents=True, exist_ok=True)
        try:
            inf = construir_mezcla([Seleccion(Path(i.ruta), i.indice, i.nuevo_nombre) for i in b.items], destino,
                                   sobrescribir=sobrescribir)
        except ErrorMezcla as e:
            return {"error": str(e)}
        return {"ruta": str(destino), "informe": {"performances": inf.performances, "waveforms": inf.waveforms,
                                                  "mb": round(inf.tam_bytes / MB, 1), "avisos": inf.avisos}}
