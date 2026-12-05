"""Solo lectura: pide al teclado las Performances User 1-5 (sin seleccionarlas) y guarda cada dump."""
import pickle, sys, time
from pathlib import Path
import midi_win as m

destino = Path(sys.argv[1]); destino.mkdir(parents=True, exist_ok=True)
bancos = [int(b, 16) for b in sys.argv[2].split(",")]
s = m.Sesion(0, 1)
try:
    for b in bancos:
        for nn in range(128):
            f = destino / f"m{b:02x}_{nn:03d}.pkl"
            if f.exists():
                continue
            with s._lock:
                s.recibidos.clear()
            t0 = time.time()
            s.enviar(bytes([0xF0, 0x43, 0x20, 0x7F, 0x1C, 0x02, 0x0E, b, nn, 0xF7]))
            while time.time() - t0 < (2 if not s.recibidos else 10):
                time.sleep(0.05)
                with s._lock:
                    if s.recibidos and s.recibidos[-1][8] == 0x0F:
                        break
            with s._lock:
                r = list(s.recibidos)
            nombre = next((x[11:31].split(b"\0")[0].decode("ascii", "replace") for x in r
                           if x[8:11] == bytes([0x30, 0x40, 0x00])), "?")
            ok = bool(r) and r[-1][8] == 0x0F
            print(f"Banco {b:02x} n.º {nn + 1}: {len(r)} msj, {time.time() - t0:.1f}s, {nombre}{'' if ok else ' INCOMPLETO'}", flush=True)
            if ok:
                pickle.dump(r, open(f, "wb"))
            elif not r:
                break
finally:
    s.cerrar()
