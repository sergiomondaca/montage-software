"""MIDI por winmm (ctypes), solo lo justo para SysEx: listar puertos, enviar y recibir.

Sin dependencias: Windows trae winmm. Ver teclado.py para el protocolo del MONTAGE."""
import ctypes
import ctypes.wintypes as wt
import threading
import time

winmm = ctypes.WinDLL("winmm")
CALLBACK_FUNCTION = 0x00030000
MIM_LONGDATA = 0x3C4
MAXPNAMELEN = 32


class MIDIINCAPSW(ctypes.Structure):
    _fields_ = [("wMid", wt.WORD), ("wPid", wt.WORD), ("vDriverVersion", wt.UINT),
                ("szPname", wt.WCHAR * MAXPNAMELEN), ("dwSupport", wt.DWORD)]


class MIDIOUTCAPSW(ctypes.Structure):
    _fields_ = [("wMid", wt.WORD), ("wPid", wt.WORD), ("vDriverVersion", wt.UINT),
                ("szPname", wt.WCHAR * MAXPNAMELEN), ("wTechnology", wt.WORD), ("wVoices", wt.WORD),
                ("wNotes", wt.WORD), ("wChannelMask", wt.WORD), ("dwSupport", wt.DWORD)]


class MIDIHDR(ctypes.Structure):
    pass


MIDIHDR._fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", wt.DWORD), ("dwBytesRecorded", wt.DWORD),
                    ("dwUser", ctypes.c_size_t), ("dwFlags", wt.DWORD), ("lpNext", ctypes.POINTER(MIDIHDR)),
                    ("reserved", ctypes.c_size_t), ("dwOffset", wt.DWORD), ("dwReserved", ctypes.c_size_t * 8)]

MMSYSERR_ALLOCATED = 4          # el puerto lo tiene abierto otra aplicación


class ErrorMidi(OSError):
    def __init__(self, codigo: int, funcion: str):
        super().__init__(f"{funcion} falló (código {codigo})")
        self.codigo = codigo


CALLBACK = ctypes.WINFUNCTYPE(None, wt.HANDLE, wt.UINT, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t)


def entradas():
    out = []
    for i in range(winmm.midiInGetNumDevs()):
        c = MIDIINCAPSW()
        winmm.midiInGetDevCapsW(i, ctypes.byref(c), ctypes.sizeof(c))
        out.append(c.szPname)
    return out


def salidas():
    out = []
    for i in range(winmm.midiOutGetNumDevs()):
        c = MIDIOUTCAPSW()
        winmm.midiOutGetDevCapsW(i, ctypes.byref(c), ctypes.sizeof(c))
        out.append(c.szPname)
    return out


class Sesion:
    """Abre entrada y salida; recoge cada SysEx recibido (ver recibidos())."""

    def __init__(self, i_in, i_out, n_bufs=32, tam=65536):
        self._recibidos, self._lock = [], threading.Lock()
        self._cb = CALLBACK(self._al_recibir)
        self.h_in, self.h_out = wt.HANDLE(), wt.HANDLE()
        r = winmm.midiInOpen(ctypes.byref(self.h_in), i_in, self._cb, 0, CALLBACK_FUNCTION)
        if r:
            raise ErrorMidi(r, "midiInOpen")
        r = winmm.midiOutOpen(ctypes.byref(self.h_out), i_out, 0, 0, 0)
        if r:
            winmm.midiInClose(self.h_in)
            raise ErrorMidi(r, "midiOutOpen")
        self._bufs, self._hdrs = [], []
        for _ in range(n_bufs):
            b = ctypes.create_string_buffer(tam)
            h = MIDIHDR(lpData=ctypes.cast(b, ctypes.c_void_p), dwBufferLength=tam)
            winmm.midiInPrepareHeader(self.h_in, ctypes.byref(h), ctypes.sizeof(h))
            winmm.midiInAddBuffer(self.h_in, ctypes.byref(h), ctypes.sizeof(h))
            self._bufs.append(b)
            self._hdrs.append(h)
        self._activo = True
        winmm.midiInStart(self.h_in)

    def _al_recibir(self, h, msg, inst, p1, p2):
        if msg != MIM_LONGDATA or not self._activo:
            return
        hdr = ctypes.cast(p1, ctypes.POINTER(MIDIHDR)).contents
        datos = ctypes.string_at(hdr.lpData, hdr.dwBytesRecorded)
        with self._lock:
            self._recibidos.append(datos)
        hdr.dwBytesRecorded = 0
        winmm.midiInAddBuffer(self.h_in, ctypes.byref(hdr), ctypes.sizeof(hdr))   # reusar el buffer

    def vaciar(self):
        with self._lock:
            self._recibidos.clear()

    def recibidos(self) -> list[bytes]:
        with self._lock:
            return list(self._recibidos)

    def enviar(self, datos: bytes):
        b = ctypes.create_string_buffer(datos, len(datos))
        h = MIDIHDR(lpData=ctypes.cast(b, ctypes.c_void_p), dwBufferLength=len(datos))
        winmm.midiOutPrepareHeader(self.h_out, ctypes.byref(h), ctypes.sizeof(h))
        r = winmm.midiOutLongMsg(self.h_out, ctypes.byref(h), ctypes.sizeof(h))
        if r:
            winmm.midiOutUnprepareHeader(self.h_out, ctypes.byref(h), ctypes.sizeof(h))
            raise ErrorMidi(r, "midiOutLongMsg")
        limite = time.time() + 5
        while not (h.dwFlags & 1) and time.time() < limite:      # MHDR_DONE
            time.sleep(0.002)
        winmm.midiOutUnprepareHeader(self.h_out, ctypes.byref(h), ctypes.sizeof(h))

    def cerrar(self):
        self._activo = False
        winmm.midiInStop(self.h_in)
        winmm.midiInReset(self.h_in)
        for h in self._hdrs:
            winmm.midiInUnprepareHeader(self.h_in, ctypes.byref(h), ctypes.sizeof(h))
        winmm.midiInClose(self.h_in)
        winmm.midiOutClose(self.h_out)

