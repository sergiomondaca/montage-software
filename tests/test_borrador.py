import json
from pathlib import Path

import pytest

from conftest import libreria_real
from montage_sonidos.borrador import Borrador, ItemBorrador, cargar_borrador, guardar_borrador, nombre_de_archivo
from montage_sonidos.config import Config
from montage_sonidos.consultas import Catalogo

MB = 2**20


@pytest.fixture
def cat(tmp_path):
    col, salida = tmp_path / "col", tmp_path / "salida"
    col.mkdir()
    salida.mkdir()
    lib = libreria_real([("Uno", [(1, 1)]), ("Dos", [(1, 1)]), ("Tres", [(1, 2)])],
                        [(0x10001, "comun", 2 * MB), (0x10002, "otra", MB)])
    (col / "lib1.X7L").write_bytes(lib)
    (col / "lib1.X7U").write_bytes(lib)
    (col / "resp.X7A").write_bytes(libreria_real(
        [("SX Roto", [(9, 1)])], [(0x30001, "deRanura", 3 * MB)], grupo=0x3F2, version="4.0.5"))
    c = Catalogo(Config(carpetas=[str(col)], carpeta_salida=str(salida),
                       ruta_indice=str(tmp_path / "datos" / "i.sqlite")))
    c.indexar()
    return c


def _id(cat, nombre, archivo):
    return next(s["id"] for s in cat.catalogo(nombre)["sonidos"] if s["nombre"] == nombre and s["archivo"] == archivo)


def test_borrador_sobrevive_ida_y_vuelta(tmp_path):
    ruta = tmp_path / "b.json"
    b = Borrador("Para el show", [ItemBorrador("C:/x/a.X7L", 3, "Piano")])
    guardar_borrador(b, ruta)
    assert cargar_borrador(ruta) == b


def test_borrador_corrupto_es_vacio(tmp_path):
    ruta = tmp_path / "b.json"
    ruta.write_text("{no es json", encoding="utf-8")
    assert cargar_borrador(ruta) == Borrador()
    assert cargar_borrador(tmp_path / "no_existe.json") == Borrador()


def test_tamano_cuenta_waveform_compartida_una_vez(cat):
    cat.agregar_al_borrador(_id(cat, "Uno", "lib1.X7L"))
    r = cat.agregar_al_borrador(_id(cat, "Dos", "lib1.X7U"))       # copia idéntica: misma waveform
    assert [s["nombre"] for s in r["sonidos"]] == ["Uno", "Dos"]
    assert r["n_waveforms"] == 1 and r["mb"] == 2.0
    assert r["puede_generar"] is True and r["motivos"] == []


def test_libre_hoy_resta_ranuras_del_respaldo(cat):
    r = cat.borrador()
    assert r["capacidad_mb"] == 1750 and r["libre_hoy_mb"] == 1750 - 3.0
    assert r["sonidos"] == [] and r["puede_generar"] is False


def test_no_agrega_incompleto_y_dice_por_que(cat):
    pid = _id(cat, "SX Roto", "resp.X7A")
    r = cat.agregar_al_borrador(pid)
    assert "error" in r and "ranura 8" in r["error"]
    assert cat.borrador()["sonidos"] == []
    fila = next(s for s in cat.catalogo("SX Roto")["sonidos"])
    assert fila["incluible"] is False and "ranura 8" in fila["motivo"]
    assert next(s for s in cat.catalogo("Uno")["sonidos"])["incluible"] is True
    mio = cat.mis_sonidos()["temas"][0]["sonidos"][0]
    assert mio["incluible"] is False and "ranura 8" in mio["motivo"]


def test_item_que_desaparece_tras_reindexar(cat, tmp_path):
    cat.agregar_al_borrador(_id(cat, "Tres", "lib1.X7L"))
    (tmp_path / "col" / "lib1.X7L").unlink()
    cat.indexar()
    r = cat.borrador()
    assert r["sonidos"][0]["existe"] is False
    assert any("Tres" in m for m in r["motivos"]) and r["puede_generar"] is False
    assert cat.quitar_del_borrador(0)["sonidos"] == []


def test_generar_pide_confirmacion_si_existe(cat, tmp_path):
    cat.renombrar_borrador("Prueba")
    cat.agregar_al_borrador(_id(cat, "Uno", "lib1.X7L"))
    r = cat.generar_borrador()
    destino = tmp_path / "salida" / "Prueba.X7L"
    assert r["ruta"] == str(destino) and destino.exists()
    assert r["informe"]["performances"] == ["Uno"] and r["informe"]["mb"] == 2.0
    previo = destino.read_bytes()
    assert cat.generar_borrador() == {"existe": True, "ruta": str(destino)}
    assert destino.read_bytes() == previo
    assert "informe" in cat.generar_borrador(sobrescribir=True)


def test_nombre_con_caracteres_invalidos_se_sanea(cat, tmp_path):
    assert nombre_de_archivo('Mi: lib/2?') == "Mi lib2"
    assert nombre_de_archivo('  ...  ') == "Mi librería"
    assert nombre_de_archivo("CON") == "CON_"
    cat.renombrar_borrador('Show <Viernes>')
    cat.agregar_al_borrador(_id(cat, "Uno", "lib1.X7L"))
    r = cat.generar_borrador()
    assert r["ruta"] == str(tmp_path / "salida" / "Show Viernes.X7L")
    assert cat.borrador()["nombre"] == "Show <Viernes>"


def test_borrador_se_guarda_junto_al_indice(cat, tmp_path):
    cat.agregar_al_borrador(_id(cat, "Uno", "lib1.X7L"))
    datos = json.loads((tmp_path / "datos" / "borrador.json").read_text(encoding="utf-8"))
    assert datos["items"][0]["nombre"] == "Uno"
    json.dumps(cat.borrador())


def test_renombrar_sonido_del_borrador(cat, tmp_path):
    cat.agregar_al_borrador(_id(cat, "Uno", "lib1.X7L"))
    r = cat.renombrar_sonido(0, "  Mi Piano ")
    assert r["sonidos"][0]["nombre"] == "Mi Piano" and r["sonidos"][0]["original"] == "Uno"
    assert cat.renombrar_sonido(0, "Demasiado largo para el MONTAGE") == {
        "error": "El nombre puede tener hasta 20 caracteres."}
    assert cat.borrador()["sonidos"][0]["nombre"] == "Mi Piano"
    g = cat.generar_borrador()
    assert g["informe"]["performances"] == ["Mi Piano"]
    r = cat.renombrar_sonido(0, "Uno")                       # volver al original lo deja sin cambio
    assert r["sonidos"][0]["original"] is None
    cat.indexar()
    assert cat.borrador()["sonidos"][0]["existe"] is True     # el borrador sigue encontrando el original


def test_borrador_viejo_sin_nombres_nuevos(tmp_path):
    ruta = tmp_path / "b.json"
    ruta.write_text('{"nombre": "X", "items": [{"ruta": "a.X7L", "indice": 1, "nombre": "Uno"}]}', encoding="utf-8")
    assert cargar_borrador(ruta).items[0].nuevo_nombre is None


# --- Nombre propio de un sonido (desde la lista) ---

def test_renombrar_desde_la_lista(cat):
    pid = _id(cat, "Uno", "lib1.X7L")
    r = cat.renombrar(pid, " Piano Show ")
    assert r == {"id": pid, "nombre": "Piano Show", "original": "Uno"}
    fila = next(s for s in cat.catalogo("Uno")["sonidos"] if s["id"] == pid)
    assert fila["nombre"] == "Piano Show" and fila["original"] == "Uno"
    assert cat.agregar_al_borrador(pid)["sonidos"][0]["nombre"] == "Piano Show"
    otro = Catalogo(cat.config)                                   # se guarda en disco
    assert next(s for s in otro.catalogo("Uno")["sonidos"] if s["id"] == pid)["nombre"] == "Piano Show"
    assert cat.renombrar(pid, "Uno") == {"id": pid, "nombre": "Uno", "original": None}
    assert cat.renombrar(pid, "Ñandú") == {"error": "El nombre solo puede llevar letras sin tilde ni ñ, "
                                                     "números, espacios y signos simples."}


def test_renombrar_actualiza_lo_que_ya_esta_en_el_borrador(cat):
    pid = _id(cat, "Dos", "lib1.X7L")
    cat.agregar_al_borrador(pid)
    cat.renombrar(pid, "Pad Show")
    assert cat.borrador()["sonidos"][0]["nombre"] == "Pad Show"
    assert cat.generar_borrador()["informe"]["performances"] == ["Pad Show"]


def test_mis_sonidos_muestra_el_nombre_propio(cat):
    pid = _id(cat, "SX Roto", "resp.X7A")
    cat.renombrar(pid, "SX Roto Final")
    temas = cat.mis_sonidos()["temas"]
    assert [t["tema"] for t in temas] == ["Roto Final"]          # el tema sale del nombre nuevo
    s = temas[0]["sonidos"][0]
    assert s["nombre"] == "SX Roto Final" and s["original"] == "SX Roto"


def test_buscar_por_el_nombre_nuevo_y_por_el_original(cat):
    pid = _id(cat, "Uno", "lib1.X7L")
    cat.renombrar(pid, "Piano Show")
    assert pid in [x["id"] for x in cat.catalogo("show")["sonidos"]]
    assert pid in [x["id"] for x in cat.catalogo("uno")["sonidos"]]
    assert cat.catalogo("show")["total"] == 1
    roto = _id(cat, "SX Roto", "resp.X7A")
    cat.renombrar(roto, "SX Telefono")
    assert [t["tema"] for t in cat.mis_sonidos("telef")["temas"]] == ["Telefono"]
    assert [t["tema"] for t in cat.mis_sonidos("roto")["temas"]] == ["Telefono"]


def test_lista_ordenada_por_el_nombre_nuevo(cat):
    cat.renombrar(_id(cat, "Uno", "lib1.X7L"), "Aaa Primero")
    nombres = [x["nombre"] for x in cat.catalogo("")["sonidos"]]
    assert nombres[0] == "Aaa Primero"


def test_mis_sonidos_muestra_repetidos_del_mismo_archivo(tmp_path):
    col = tmp_path / "col"
    col.mkdir()
    (col / "resp.X7A").write_bytes(libreria_real(
        [("SX Sirius", [(1, 1)]), ("SX Sirius", [(1, 1)]), ("SX Otro", [(1, 1)])],
        [(0x10001, "a", MB)], grupo=0x3F2, version="4.0.5"))
    (col / "copia.X7U").write_bytes(libreria_real(
        [("SX Sirius", [(1, 1)])], [(0x10001, "a", MB)], grupo=0x3F2, version="4.0.5"))
    c = Catalogo(Config(carpetas=[str(col)], ruta_indice=str(tmp_path / "i.sqlite")))
    c.indexar()
    sirius = next(t for t in c.mis_sonidos()["temas"] if t["tema"] == "Sirius")
    assert len(sirius["sonidos"]) == 2 and {x["archivo"] for x in sirius["sonidos"]} == {"resp.X7A"}


# --- Catálogo agrupado por librería ---

def test_catalogo_por_libreria(tmp_path):
    import os
    import time
    col = tmp_path / "col"
    col.mkdir()
    lib = libreria_real([("Piano", [(1, 1)]), ("Pad", [])], [(0x10001, "a", MB)])
    (col / "Mi Pack.X7L").write_bytes(lib)
    (col / "Mi Pack.X7U").write_bytes(lib)                       # copia idéntica: no se repite
    (col / "MontageUser.X7U").write_bytes(libreria_real(           # archivo de usuario: Sin librería
        [("SX Uno", []), ("Solo en X7U", [])], [], grupo=0x3F2, version="4.0.5"))
    time.sleep(0.05)
    (col / "resp.X7A").write_bytes(libreria_real(
        [("SX Uno", []), ("Bajo de User", []),
         ("Piano", [], {"id": 0x3F2800}),                          # copia de una librería que tienes
         ("Organ XS", [], {"id": 0x3F2801})],                      # de una librería que no tienes
        [], grupo=0x3F2, version="4.0.5"))
    c = Catalogo(Config(carpetas=[str(col)], ruta_indice=str(tmp_path / "i.sqlite")))
    c.indexar()
    r = c.catalogo_por_libreria()
    assert [g["nombre"] for g in r["librerias"]] == ["Librerías en resp.X7A", "Mi Pack", "Sin librería"]
    grupos = {g["nombre"]: [(x["nombre"], x["archivo"]) for x in g["sonidos"]] for g in r["librerias"]}
    assert grupos["Mi Pack"] == [("Pad", "Mi Pack.X7L"), ("Piano", "Mi Pack.X7L")]
    assert grupos["Librerías en resp.X7A"] == [("Organ XS", "resp.X7A")]
    assert grupos["Sin librería"] == [("Bajo de User", "resp.X7A"), ("Solo en X7U", "MontageUser.X7U"),
                                      ("SX Uno", "resp.X7A")]          # SX Uno una vez, del respaldo
    assert r["total"] == 6
    s = next(x for x in r["librerias"][1]["sonidos"] if x["nombre"] == "Piano")
    assert s["n_waveforms"] == 1 and s["mb"] == 1.0 and s["incluible"] is True
    b = c.catalogo_por_libreria("bajo")
    assert [g["nombre"] for g in b["librerias"]] == ["Sin librería"] and b["total"] == 1
    json.dumps(r)


# --- Carpetas: solo la colección; las librerías generadas van a su propia carpeta ---

def test_config_por_defecto_solo_lee_la_coleccion():
    from montage_sonidos.config import COLECCION
    c = Config()
    assert c.carpetas == [COLECCION]
    assert c.carpeta_salida == str(Path(COLECCION) / "Mis librerías")


def test_config_vieja_sin_carpeta_de_salida(tmp_path):
    from montage_sonidos.config import cargar_config
    ruta = tmp_path / "config.json"
    ruta.write_text(json.dumps({"carpetas": ["C:/col"], "prefijo_mis_sonidos": "SX",
                                "ruta_indice": "C:/i.sqlite"}), encoding="utf-8")
    c = cargar_config(ruta)
    assert c.carpetas == ["C:/col"] and c.carpeta_salida == str(Path(Config().carpeta_salida))


def test_generar_crea_la_carpeta_de_salida(cat, tmp_path):
    cat.config.carpeta_salida = str(tmp_path / "nueva" / "Mis librerías")
    cat.agregar_al_borrador(_id(cat, "Uno", "lib1.X7L"))
    r = cat.generar_borrador()
    assert r["ruta"] == str(tmp_path / "nueva" / "Mis librerías" / "Mi librería.X7L")


def test_consultar_no_bloquea_el_reindexado(cat, tmp_path):
    """La ventana consulta en un hilo y reindexa en otro, cada uno con su conexión: las consultas no
    pueden dejar una transacción abierta (pasó con la tabla temporal de nombres propios)."""
    cat.renombrar(_id(cat, "Uno", "lib1.X7L"), "Piano Show")
    cat.catalogo("")
    cat.catalogo_por_libreria("")
    cat.mis_sonidos("")
    assert cat.con.in_transaction is False
    (tmp_path / "col" / "lib1.X7U").unlink()
    otro = Catalogo(cat.config)
    otro.con.execute("PRAGMA busy_timeout = 200")
    assert otro.indexar()["eliminados"] == 1


def test_copias_identicas_dentro_de_un_respaldo_se_muestran_una_vez(tmp_path):
    """El teclado guarda la misma librería más de una vez en un respaldo: las copias idénticas se
    muestran una vez; dos sonidos distintos con el mismo nombre se muestran los dos."""
    col = tmp_path / "col"
    col.mkdir()
    (col / "pack.X7A").write_bytes(libreria_real(
        [("SX Mio", []),
         ("Keys", [], {"id": 0x3F2800}), ("Keys", [], {"id": 0x3F2D00}),                # copia idéntica
         ("Flutes", [], {"id": 0x3F2801}), ("Flutes", [], {"id": 0x3F2D01, "arps": [[0x1763]]})],  # distintos
        [], grupo=0x3F2, version="4.0.5"))
    c = Catalogo(Config(carpetas=[str(col)], ruta_indice=str(tmp_path / "i.sqlite")))
    c.indexar()
    g = next(x for x in c.catalogo_por_libreria()["librerias"] if x["nombre"] == "Librerías en pack.X7A")
    assert sorted(x["nombre"] for x in g["sonidos"]) == ["Flutes", "Flutes", "Keys"]
