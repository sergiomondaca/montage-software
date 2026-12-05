"""Extrae las filas (dirección, tamaño, rango, nombre) de una tabla de parámetros del Data List, por columna."""
import re, sys
from pypdf import PdfReader

def trozos(pagina):
    out = []
    def v(text, cm, tm, fd, fs):
        if text.strip():
            out.append((tm[4], tm[5], text))
    pagina.extract_text(visitor_text=v)
    return out

def lineas(pagina, x0, x1):
    ts = [t for t in trozos(pagina) if x0 <= t[0] < x1]
    filas = {}
    for x, y, s in ts:
        filas.setdefault(round(y), []).append((x, s))
    return [(y, " ".join(s.strip() for x, s in sorted(f))) for y, f in sorted(filas.items(), reverse=True)]

if __name__ == "__main__":
    r = PdfReader(sys.argv[1])
    p = r.pages[int(sys.argv[2]) - 1]
    print(p.mediabox)
    xs = sorted({round(t[0]) for t in trozos(p)})
    print(xs[:80])

FILA3 = re.compile(r"^([0-9A-Fa-z]{2}) ([0-9a-zA-Z]{2}) ([0-9A-F]{2}) (\d+) (.*)$")
FILA1 = re.compile(r"^([0-9A-F]{2}) (\d+) (.*)$")

def parametros(ruta, pag0, pag1):
    """Lista [(bloque 'HH MM', bajo:int, tamaño:int, resto)] en orden de lectura."""
    r = PdfReader(ruta)
    out, bloque = [], None
    for i in range(pag0 - 1, pag1):
        for x0, x1 in ((0, 300), (300, 600)):
            for y, s in lineas(r.pages[i], x0, x1):
                m = FILA3.match(s)
                if m:
                    bloque = f"{m[1]} {m[2]}"
                    out.append((bloque, int(m[3], 16), int(m[4]), m[5], i + 1))
                    continue
                m = FILA1.match(s)
                if m and bloque and int(m[2]) <= 64:
                    out.append((bloque, int(m[1], 16), int(m[2]), m[3], i + 1))
    return out
