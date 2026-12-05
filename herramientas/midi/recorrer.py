import struct
def recorrer(c):
    """Recorre la carga como [u32 largo][cuerpo]; un u32 pequeño seguido de un registro válido se toma como cuenta."""
    p, out = 0, []
    while p + 4 <= len(c):
        v = struct.unpack_from(">I", c, p)[0]
        if p + 4 + v <= len(c) and v >= 1 and not (v <= 73 and p + 8 <= len(c) and 4 <= struct.unpack_from(">I", c, p + 4)[0] <= len(c) - p - 8 and v < 20 and _cuenta_ok(c, p + 4, v)):
            out.append(("R", p + 4, v)); p += 4 + v
        else:
            out.append(("N", p, v)); p += 4
    return out
def _cuenta_ok(c, p, n):
    for _ in range(n):
        if p + 4 > len(c): return False
        v = struct.unpack_from(">I", c, p)[0]
        if p + 4 + v > len(c): return False
        p += 4 + v
    return True
