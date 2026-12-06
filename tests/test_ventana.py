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


# --- escuchar en el teclado ---------------------------------------------------------------------
from montage_sonidos import teclado as tk
from montage_sonidos.escucha import Plan


class _CatalogoEscucha:
    def __init__(self, avisos=()):
        self.avisos, self.nombres = list(avisos), []

    def preparar_escucha(self, performance_id, nombres):
        self.nombres.append(nombres)
        return Plan(performance_id, "SX Jump", "r.X7A", 0, ".X7A", avisos=list(self.avisos)), [b"a", b"b"]


class _TecladoFalso:
    def __init__(self, eco=None, error=None):
        self.enviados, self.lecturas, self.eco, self.error = [], 0, eco, error

    def nombres_ranuras(self):
        self.lecturas += 1
        if self.error:
            raise self.error
        return {1: "WO Piano"}

    def enviar_edit(self, msgs):
        self.enviados.append(msgs)
        return self.eco if self.eco is not None else list(msgs)

    def estado(self, probar=False):
        return {"estado": "conectado", "texto": "MONTAGE conectado"}


def test_escuchar_con_avisos_pregunta_antes_de_enviar():
    t = _TecladoFalso()
    api = Api(_CatalogoEscucha(["Usa 2 waveforms de «X»"]), teclado=t)
    r = api.escuchar(7)
    assert r == {"avisos": ["Usa 2 waveforms de «X»"], "nombre": "SX Jump"}
    assert t.enviados == []
    r = api.escuchar(7, True)
    assert r["enviado"] is True and t.enviados == [[b"a", b"b"]]


def test_escuchar_compara_lo_que_el_teclado_devuelve():
    api = Api(_CatalogoEscucha(), teclado=_TecladoFalso())
    assert api.escuchar(7) == {"enviado": True, "nombre": "SX Jump", "diferencias": 0, "avisos": []}
    api = Api(_CatalogoEscucha(), teclado=_TecladoFalso(eco=[b"a", b"c"]))
    assert api.escuchar(7)["diferencias"] == 1


def test_escuchar_lee_las_ranuras_una_vez():
    c, t = _CatalogoEscucha(), _TecladoFalso()
    api = Api(c, teclado=t)
    api.escuchar(1)
    api.escuchar(2)
    assert t.lecturas == 1 and c.nombres == [{1: "WO Piano"}, {1: "WO Piano"}]
    api.releer_ranuras()
    api.escuchar(3)
    assert t.lecturas == 2


def test_escuchar_con_puerto_ocupado_devuelve_el_motivo():
    api = Api(_CatalogoEscucha(), teclado=_TecladoFalso(error=tk.Ocupado("lo usa otra aplicación")))
    assert api.escuchar(1) == {"error": "lo usa otra aplicación"}
