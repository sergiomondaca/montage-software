"""Conversación con el MONTAGE por USB-MIDI: leer sonidos guardados y escribir el edit buffer.

Petición de volcado: F0 43 20 7F 1C 02 0E mm nn F7 (mm 20–24 User 1–5, 25 edit buffer, 28–4F Library;
la ranura de librería k empieza en el banco 28 + 5·(k−1)). El teclado responde con cabecera 0E mm nn,
los bloques de parámetros y pie 0F mm nn; una posición vacía no responde. Escribir el edit buffer es
mandar esa misma secuencia con cabecera 0E 25 00: no guarda nada en el teclado.

La sesión MIDI se abre solo durante cada operación, para no quitarle el puerto a otras aplicaciones.
"""
from __future__ import annotations

import threading
import time
from contextlib import contextmanager

from .midi_win import MMSYSERR_ALLOCATED, ErrorMidi

EDIT = 0x25
RANURAS = range(1, 9)


class SinTeclado(Exception):
    pass


class Ocupado(Exception):
    pass


class SinRespuesta(Exception):
    pass


def peticion(mm: int, nn: int) -> bytes:
    return bytes([0xF0, 0x43, 0x20, 0x7F, 0x1C, 0x02, 0x0E, mm, nn, 0xF7])


def banco_ranura(k: int) -> int:
    return 0x28 + 5 * (k - 1)


def nombre_de(dump: list[bytes]) -> str | None:
    """Nombre de la Performance en un volcado (bloque común 30 40 00, bytes 0–19)."""
    for m in dump:
        if m[8:11] == bytes([0x30, 0x40, 0x00]):
            return m[11:31].split(b"\0")[0].decode("ascii", "replace").strip()
    return None


def puertos(entradas: list[str], salidas: list[str]) -> tuple[int, int] | None:
    """Índices (entrada, salida) del primer puerto del MONTAGE (MONTAGE-1)."""
    def buscar(nombres):
        cand = [i for i, n in enumerate(nombres) if "MONTAGE" in n.upper()]
        return next((i for i in cand if nombres[i].upper().endswith("-1")), cand[0] if cand else None)
    i, o = buscar(entradas), buscar(salidas)
    return None if i is None or o is None else (i, o)


def _listar_windows():
    from . import midi_win
    return midi_win.entradas(), midi_win.salidas()


def _abrir_windows(i, o):
    from . import midi_win
    return midi_win.Sesion(i, o)


class Teclado:
    def __init__(self, abrir=None, listar=None, espera: float = 1.5, limite: float = 15.0, pausa: float = 0.005):
        self._abrir = abrir or _abrir_windows
        self._listar = listar or _listar_windows
        self._espera, self._limite, self._pausa = espera, limite, pausa
        self._candado = threading.Lock()

    def _puertos(self) -> tuple[int, int]:
        p = puertos(*self._listar())
        if p is None:
            raise SinTeclado("No se encuentra el MONTAGE: revisa el cable USB y que esté encendido.")
        return p

    @contextmanager
    def _sesion(self):
        with self._candado:
            i, o = self._puertos()
            try:
                s = self._abrir(i, o)
            except ErrorMidi as e:
                if e.codigo == MMSYSERR_ALLOCATED:
                    raise Ocupado("El puerto MIDI del MONTAGE lo está usando otra aplicación "
                                  "(¿Soundmondo o un editor?). Ciérrala y vuelve a intentar.") from e
                raise
            try:
                yield s
            finally:
                s.cerrar()

    def estado(self, probar: bool = False) -> dict:
        """sin_teclado / ocupado / conectado. Sin `probar` solo mira los nombres de los puertos."""
        try:
            self._puertos()
            if probar:
                with self._sesion():
                    pass
        except SinTeclado as e:
            return {"estado": "sin_teclado", "texto": str(e)}
        except Ocupado as e:
            return {"estado": "ocupado", "texto": str(e)}
        return {"estado": "conectado", "texto": "MONTAGE conectado"}

    def _pedir(self, s, mm: int, nn: int) -> list[bytes] | None:
        s.vaciar()
        s.enviar(peticion(mm, nn))
        t0 = time.monotonic()
        while True:
            r = s.recibidos()
            if r and r[-1][8] == 0x0F:
                return r
            t = time.monotonic() - t0
            if (not r and t > self._espera) or t > self._limite:
                return None
            time.sleep(0.02)

    def pedir(self, mm: int, nn: int) -> list[bytes] | None:
        with self._sesion() as s:
            return self._pedir(s, mm, nn)

    def nombres_ranuras(self) -> dict[int, list[str]]:
        """Ranura de librería → nombres de sus primeros sonidos (las ranuras vacías no aparecen).
        Se lee el primero de cada ranura; si dos ranuras empiezan igual, también el segundo."""
        out: dict[int, list[str]] = {}
        with self._sesion() as s:
            for k in RANURAS:
                d = self._pedir(s, banco_ranura(k), 0)
                nombre = nombre_de(d) if d else None
                if nombre:
                    out[k] = [nombre]
            repetidos = [k for k, ns in out.items() if sum(1 for x in out.values() if x[0] == ns[0]) > 1]
            for k in repetidos:
                d = self._pedir(s, banco_ranura(k), 1)
                nombre = nombre_de(d) if d else None
                if nombre:
                    out[k].append(nombre)
        return out

    def enviar_edit(self, mensajes: list[bytes]) -> list[bytes]:
        """Escribe el edit buffer y lo lee de vuelta (para comprobar que llegó igual)."""
        with self._sesion() as s:
            for m in mensajes:
                s.enviar(m)
                time.sleep(self._pausa)
            r = self._pedir(s, EDIT, 0)
        if r is None:
            raise SinRespuesta("El teclado no respondió al leer de vuelta el sonido enviado.")
        return r
