"""Ventana local del catálogo (pywebview + HTML/JS en ui/)."""
from __future__ import annotations

import importlib.resources
import traceback

from .config import Config


class Api:
    """Lo que la página puede llamar con window.pywebview.api.<método>().

    Nunca lanza: si algo falla devuelve {"error": "<mensaje>"} para que la página lo muestre.
    """

    def __init__(self, catalogo):
        self._c = catalogo

    def _seguro(self, f, *args):
        try:
            return f(*args)
        except Exception as e:  # la página debe recibir siempre una respuesta
            traceback.print_exc()
            return {"error": str(e) or e.__class__.__name__}

    def mis_sonidos(self, busqueda=""):
        return self._seguro(self._c.mis_sonidos, busqueda or "")

    def catalogo(self, busqueda="", archivo_id=None, limite=500):
        return self._seguro(self._c.catalogo, busqueda or "", archivo_id, int(limite))

    def detalle(self, performance_id):
        return self._seguro(self._c.detalle, int(performance_id))

    def archivos(self):
        return self._seguro(self._c.archivos)

    def preparar_indexacion(self):
        return self._seguro(self._c.preparar_indexacion)

    def indexar(self):
        return self._seguro(self._c.indexar)


def abrir_ventana(config: Config) -> None:
    import webview

    from .consultas import Catalogo

    pagina = importlib.resources.files("montage_sonidos") / "ui" / "index.html"
    # sqlite3 exige usar la conexión en el hilo que la creó: el catálogo se crea en el hilo de la API
    api = Api(_CatalogoPerezoso(config))
    webview.create_window("Montage Sonidos", str(pagina), js_api=api, width=1280, height=800, min_size=(900, 600))
    webview.start()


class _CatalogoPerezoso:
    """Crea el Catalogo (y su conexión SQLite) en cada hilo que lo use."""

    def __init__(self, config: Config):
        import threading
        self._config = config
        self._local = threading.local()

    def __getattr__(self, nombre):
        from .consultas import Catalogo
        if not hasattr(self._local, "c"):
            self._local.c = Catalogo(self._config)
        return getattr(self._local.c, nombre)
