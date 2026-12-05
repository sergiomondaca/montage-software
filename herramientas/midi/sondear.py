"""Solo lectura: qué librerías responden (n.º 1 de cada banco Library 1-40)."""
import time, midi_win as m
s = m.Sesion(0, 1)
try:
    for b in range(0x28, 0x50):
        with s._lock: s.recibidos.clear()
        s.enviar(bytes([0xF0, 0x43, 0x20, 0x7F, 0x1C, 0x02, 0x0E, b, 0, 0xF7]))
        t0 = time.time()
        while time.time() - t0 < 1.5:
            time.sleep(0.05)
            with s._lock:
                if s.recibidos and s.recibidos[-1][8] == 0x0F: break
        with s._lock: r = list(s.recibidos)
        nom = next((x[11:31].split(b"\0")[0].decode("ascii", "replace") for x in r if x[8:11] == bytes([0x30, 0x40, 0])), None)
        if nom: print(f"Library {b - 0x27}: {nom}", flush=True)
finally:
    s.cerrar()
