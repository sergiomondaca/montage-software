"""Aprende con todos los pares y escribe src/montage_sonidos/datos/mapas_midi.json."""
import json
import os
from collections import Counter
from pathlib import Path

import muestras as MU
import pares
import validar
from aprender_mapa import Mapa, exportar

DESTINO = Path(__file__).resolve().parents[2] / "src" / "montage_sonidos" / "datos" / "mapas_midi.json"
NIVELES = ("comun", "parte", "elemento", "tecla", "operador", "fmcomun")
salida = {}
for ver in ("4.0.5", "4.0.2"):
    v, ps = pares.cargar_todo(ver)
    reg = 149 if ver == "4.0.5" else 146
    hasta = {"elemento": reg, "tecla": reg, "operador": 51, "fmcomun": 70}
    salida[ver] = {}
    for nivel in NIVELES:
        regs, midis, ids = validar.normalizar(nivel, *MU.construir(nivel, ps))
        cs = MU.campos_validos(nivel, midis)
        m = Mapa()
        m.aprender(regs, midis, cs, hasta.get(nivel))
        largos = {c[0]: len(midis[0][c[0]]) for c in cs}
        salida[ver][nivel] = exportar(m, largos, hasta.get(nivel))
        print(ver, nivel, len(regs), "muestras", Counter(r[0] for _, r in m.reglas.values()), flush=True)
    # elementos que el archivo no trae (partes de 4 elementos): el vacío más frecuente
    vac = Counter()
    for sid, nm, c, d in ps:
        s = MU.estructura.dividir(c)
        b = pares.bloques(d)
        for p, parte in enumerate(s["partes"] if s else []):
            if parte["tipo"] == 0 and len(parte["elems"]) == 4:
                for e in range(4, 8):
                    vac[(bytes(b[(0x41, e * 16 + p, 0)]) + bytes(b[(0x42, e * 16 + p, 0)])).hex()] += 1
    salida[ver]["elemento_vacio"] = vac.most_common(1)[0][0] if vac else None
DESTINO.parent.mkdir(exist_ok=True)
DESTINO.write_text(json.dumps(salida, separators=(",", ":")), encoding="utf-8")
print("escrito", DESTINO, DESTINO.stat().st_size // 1024, "KB")
