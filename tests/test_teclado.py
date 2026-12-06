import pytest

from montage_sonidos import teclado as tk
from montage_sonidos.midi_traductor import mensaje


def _dump(nombre: str, mm: int, nn: int) -> list[bytes]:
    return [mensaje((0x0E, mm, nn)), mensaje((0x30, 0x40, 0x00), nombre.encode().ljust(20, b"\0") + bytes(10)),
            mensaje((0x0F, mm, nn))]


class SesionFalsa:
    """Responde como el MONTAGE: peticiones de volcado y escritura del edit buffer."""

    def __init__(self, guardados):
        self.guardados = dict(guardados)          # (mm, nn) → dump
        self.enviados, self._rec, self._escribiendo, self.cerrada = [], [], None, False

    def enviar(self, datos: bytes):
        self.enviados.append(datos)
        if datos[:7] == bytes([0xF0, 0x43, 0x20, 0x7F, 0x1C, 0x02, 0x0E]):     # petición de volcado
            self._rec += self.guardados.get((datos[7], datos[8]), [])
        elif datos[8] == 0x0E:
            self._escribiendo = [datos]
        elif self._escribiendo is not None:
            self._escribiendo.append(datos)
            if datos[8] == 0x0F:
                self.guardados[(0x25, 0)] = self._escribiendo
                self._escribiendo = None

    def vaciar(self):
        self._rec = []

    def recibidos(self):
        return list(self._rec)

    def cerrar(self):
        self.cerrada = True


def _teclado(sesion, salidas=("Microsoft GS Wavetable Synth", "MONTAGE-1", "MONTAGE-2")):
    return tk.Teclado(abrir=lambda i, o: sesion, listar=lambda: (["MONTAGE-1", "MONTAGE-2"], list(salidas)),
                      espera=0.05, limite=0.5)


def test_puertos_elige_montage_1():
    assert tk.puertos(["MONTAGE-1", "MONTAGE-2"], ["Microsoft GS Wavetable Synth", "MONTAGE-1"]) == (0, 1)
    assert tk.puertos(["MIDI X"], ["MIDI X"]) is None


def test_estado_sin_teclado():
    t = tk.Teclado(abrir=None, listar=lambda: ([], ["Microsoft GS Wavetable Synth"]))
    assert t.estado()["estado"] == "sin_teclado"


def test_estado_ocupado_si_el_puerto_esta_tomado():
    def abrir(i, o):
        raise tk.ErrorMidi(4, "midiInOpen")
    t = tk.Teclado(abrir=abrir, listar=lambda: (["MONTAGE-1"], ["MONTAGE-1"]))
    e = t.estado(probar=True)
    assert e["estado"] == "ocupado" and "otra aplicación" in e["texto"]


def test_nombres_de_ranuras_lee_el_primer_sonido_de_cada_una():
    s = SesionFalsa({(0x28, 0): _dump("WO Piano", 0x28, 0), (0x28 + 5 * 2, 0): _dump("Otro", 0x32, 0)})
    assert _teclado(s).nombres_ranuras() == {1: ["WO Piano"], 3: ["Otro"]}
    assert s.cerrada


def test_nombres_de_ranuras_lee_el_segundo_si_dos_ranuras_empiezan_igual():
    s = SesionFalsa({(0x28, 0): _dump("Glory", 0x28, 0), (0x28, 1): _dump("Uno", 0x28, 1),
                     (0x2D, 0): _dump("Glory", 0x2D, 0), (0x2D, 1): _dump("Dos", 0x2D, 1),
                     (0x32, 0): _dump("Otro", 0x32, 0)})
    assert _teclado(s).nombres_ranuras() == {1: ["Glory", "Uno"], 2: ["Glory", "Dos"], 3: ["Otro"]}


def test_enviar_al_edit_buffer_y_leer_de_vuelta():
    s = SesionFalsa({})
    msgs = _dump("SX Jump", 0x25, 0)
    r = _teclado(s).enviar_edit(msgs)
    assert s.enviados[:3] == msgs
    assert r == msgs


def test_enviar_sin_respuesta_de_vuelta():
    class Muda(SesionFalsa):
        def enviar(self, datos):
            self.enviados.append(datos)
    s = Muda({})
    with pytest.raises(tk.SinRespuesta):
        _teclado(s).enviar_edit(_dump("X", 0x25, 0))
