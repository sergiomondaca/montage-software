"""Ventana local del catálogo (pywebview + HTML/JS en ui/)."""
from __future__ import annotations

import importlib.resources
import traceback

from .config import Config


class Api:
    """Lo que la página puede llamar con window.pywebview.api.<método>().

    Nunca lanza: si algo falla devuelve {"error": "<mensaje>"} para que la página lo muestre.
    """

    def __init__(self, catalogo, teclado=None):
        import threading

        from .teclado import Teclado
        self._c = catalogo
        self._t = teclado if teclado is not None else Teclado()
        self._ranuras = None            # nombres del primer sonido de cada ranura, leídos del teclado
        self._candado = threading.Lock()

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

    def catalogo_por_libreria(self, busqueda=""):
        return self._seguro(lambda: self._c.catalogo_por_libreria(busqueda or ""))

    def detalle(self, performance_id):
        return self._seguro(self._c.detalle, int(performance_id))

    def archivos(self):
        return self._seguro(self._c.archivos)

    def preparar_indexacion(self):
        return self._seguro(self._c.preparar_indexacion)

    def indexar(self):
        return self._seguro(self._c.indexar)

    # --- borrador de librería -------------------------------------------------------------
    def borrador(self):
        return self._seguro(lambda: self._c.borrador())

    def agregar_al_borrador(self, performance_id):
        return self._seguro(lambda: self._c.agregar_al_borrador(int(performance_id)))

    def quitar_del_borrador(self, posicion):
        return self._seguro(lambda: self._c.quitar_del_borrador(int(posicion)))

    def renombrar_borrador(self, nombre):
        return self._seguro(lambda: self._c.renombrar_borrador(str(nombre or "")))

    def renombrar(self, performance_id, nombre):
        return self._seguro(lambda: self._c.renombrar(int(performance_id), str(nombre or "")))

    def renombrar_sonido(self, posicion, nombre):
        return self._seguro(lambda: self._c.renombrar_sonido(int(posicion), str(nombre or "")))

    def generar_borrador(self, sobrescribir=False):
        return self._seguro(lambda: self._c.generar_borrador(bool(sobrescribir)))

    # --- escuchar en el teclado -------------------------------------------------------------
    def teclado_estado(self, probar=False):
        return self._seguro(lambda: self._t.estado(bool(probar)))

    def releer_ranuras(self):
        """Olvida qué librerías tiene cargadas el teclado: se vuelven a leer en el próximo envío."""
        with self._candado:
            self._ranuras = None
        return {"ok": True}

    def _nombres_ranuras(self):
        with self._candado:
            if self._ranuras is None:
                self._ranuras = self._t.nombres_ranuras()
            return dict(self._ranuras)

    def escuchar(self, performance_id, aceptar_avisos=False):
        """Envía el sonido al edit buffer. Si hay avisos y no se aceptaron, los devuelve sin enviar."""
        def hacer():
            plan, msgs = self._c.preparar_escucha(int(performance_id), self._nombres_ranuras())
            if plan.avisos and not aceptar_avisos:
                return {"avisos": plan.avisos, "nombre": plan.nombre}
            eco = self._t.enviar_edit(msgs)
            enviados = {bytes(m[8:11]): m for m in msgs}
            vuelta = {bytes(m[8:11]): m for m in eco}
            distintos = sum(1 for k in set(enviados) | set(vuelta) if enviados.get(k) != vuelta.get(k))
            return {"enviado": True, "nombre": plan.nombre, "diferencias": distintos, "avisos": plan.avisos}
        return self._seguro(hacer)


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
