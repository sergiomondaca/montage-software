"""Consultas del catálogo para la ventana. Todo devuelve tipos JSON (dict/list/str/int/float/bool/None)."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from .config import Config
from .indice import abrir_indice, indexar, mb_a_descargar
from .inventario import buscar
from .organizacion import es_mio, tema, variante
from .ranuras import candidatos, identificar_ranuras

GRUPO_USER = 0x3F2
MB = 2**20


def _like(busqueda: str) -> str:
    return f"%{busqueda.strip()}%"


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

    # --- vistas ---------------------------------------------------------------------------
    def mis_sonidos(self, busqueda: str = "") -> dict:
        prefijo = self.config.prefijo_mis_sonidos
        # El mismo sonido puede estar en varios archivos: gana el respaldo completo (.X7A, que trae
        # las librerías de cada ranura) y, entre iguales, el último copiado al PC.
        filas = self.con.execute(
            "SELECT p.id, p.nombre, p.grupo, p.incompleto, p.archivo_id, a.nombre AS archivo, a.extension "
            "FROM performances p JOIN archivos a ON a.id=p.archivo_id WHERE p.nombre LIKE ? "
            "ORDER BY a.extension<>'.X7A', a.creado DESC", (_like(busqueda),)).fetchall()
        respaldo = self._ultimo_respaldo()
        temas: dict[str, dict[str, dict]] = {}
        otros = set()
        for f in filas:
            if es_mio(f["nombre"], prefijo):
                por_nombre = temas.setdefault(tema(f["nombre"], prefijo), {})
                por_nombre.setdefault(f["nombre"], {
                    "id": f["id"], "nombre": f["nombre"], "variante": variante(f["nombre"], prefijo),
                    "incompleto": bool(f["incompleto"]), "archivo": f["archivo"]})
            elif f["grupo"] == GRUPO_USER and respaldo is not None and f["archivo_id"] == respaldo:
                otros.add(f["nombre"])
        return {"temas": [{"tema": t, "sonidos": sorted(s.values(), key=lambda x: (x["variante"], x["nombre"]))}
                          for t, s in sorted(temas.items(), key=lambda x: x[0].lower())],
                "otros_user": len(otros)}

    def catalogo(self, busqueda: str = "", archivo_id: int | None = None, limite: int = 500) -> dict:
        donde, params = "p.nombre LIKE ?", [_like(busqueda)]
        if archivo_id is not None:
            donde += " AND p.archivo_id=?"
            params.append(archivo_id)
        total = self.con.execute(f"SELECT COUNT(*) FROM performances p WHERE {donde}", params).fetchone()[0]
        filas = self.con.execute(
            f"SELECT p.id, p.nombre, p.categoria, p.incompleto, a.nombre AS archivo, "
            f"(SELECT COUNT(*) FROM usos u WHERE u.performance_id=p.id) AS n_wf, "
            f"(SELECT COALESCE(SUM(w.tam),0) FROM usos u JOIN waveforms w ON w.archivo_id=p.archivo_id "
            f" AND w.banco=u.banco AND w.numero=u.numero WHERE u.performance_id=p.id) AS bytes "
            f"FROM performances p JOIN archivos a ON a.id=p.archivo_id WHERE {donde} "
            f"ORDER BY p.nombre COLLATE NOCASE LIMIT ?", params + [limite]).fetchall()
        return {"total": total, "sonidos": [
            {"id": f["id"], "nombre": f["nombre"], "archivo": f["archivo"], "categoria": f["categoria"],
             "n_waveforms": f["n_wf"], "mb": round(f["bytes"] / MB, 1), "incompleto": bool(f["incompleto"])}
            for f in filas]}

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
