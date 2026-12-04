import importlib.resources
import json

from conftest import libreria
from montage_sonidos.ventana import Api
from montage_sonidos.ysfc import ErrorFormato


class _CatalogoQueFalla:
    def detalle(self, performance_id):
        raise ErrorFormato("x")

    def catalogo(self, busqueda="", archivo_id=None, limite=500):
        return {"total": 0, "sonidos": []}


def test_api_devuelve_error_en_vez_de_lanzar():
    api = Api(_CatalogoQueFalla())
    assert api.detalle(1) == {"error": "x"}
    assert api.catalogo("a") == {"total": 0, "sonidos": []}


def test_ui_incluida_en_el_paquete():
    ui = importlib.resources.files("montage_sonidos") / "ui"
    html = (ui / "index.html").read_text(encoding="utf-8")
    assert "app.js" in html and "estilos.css" in html
    assert (ui / "app.js").is_file() and (ui / "estilos.css").is_file()


def test_ui_no_usa_dialogos_del_navegador():
    js = (importlib.resources.files("montage_sonidos") / "ui" / "app.js").read_text(encoding="utf-8")
    for prohibido in ("alert(", "confirm(", "prompt("):
        assert prohibido not in js


def test_cli_indexar(tmp_path, monkeypatch, capsys):
    from montage_sonidos.cli import main
    col = tmp_path / "col"
    col.mkdir()
    (col / "lib.X7L").write_bytes(libreria([("A", [])]))
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"carpetas": [str(col)], "prefijo_mis_sonidos": "SX",
                               "ruta_indice": str(tmp_path / "i.sqlite")}), encoding="utf-8")
    monkeypatch.setenv("MONTAGE_SONIDOS_CONFIG", str(cfg))
    assert main(["indexar", "--si"]) == 0
    assert "nuevos: 1" in capsys.readouterr().out

class _CatalogoQueSiempreFalla:
    def __getattr__(self, nombre):
        def falla(*args, **kwargs):
            raise RuntimeError(f"falló {nombre}")
        return falla


def test_api_borrador_nunca_lanza():
    api = Api(_CatalogoQueSiempreFalla())
    for llamada in (lambda: api.borrador(), lambda: api.agregar_al_borrador(3), lambda: api.quitar_del_borrador(0),
                    lambda: api.renombrar_borrador("x"), lambda: api.generar_borrador(),
                    lambda: api.renombrar_sonido(0, "x"), lambda: api.renombrar(1, "x"), lambda: api.catalogo_por_libreria("x"),
                    lambda: api.generar_borrador(True)):
        r = llamada()
        assert set(r) == {"error"} and r["error"].startswith("falló ")
