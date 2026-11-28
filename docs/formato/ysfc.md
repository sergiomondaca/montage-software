# Formato YSFC (.X7L / .X7U / .X7A / .X7B) — notas de ingeniería inversa

Enteros del contenedor en big-endian. "✔" = confirmado con ida y vuelta sobre archivos reales.

## Cabecera
| Offset | Tamaño | Contenido | Estado |
|---|---|---|---|
| 0x00 | 16 | `"YAMAHA-YSFC"` + `\x00` | ✔ |
| 0x10 | 16 | versión ASCII (`4.0.1`–`4.0.4`) + `\x00` | ✔ |
| 0x20 | 4 | tamaño del catálogo (8 × nº de bloques) | ✔ |
| 0x24 | 12 | `0xFF` | ✔ |
| 0x30 | 4 | tamaño del área de relleno entre catálogo y primer bloque (`0x51` en librerías/user, `0` en .X7B) | ✔ (T9T9, Chick, CS80, Jump: `fin_catálogo + valor = primer bloque`) |
| 0x34 | 8 | `0xFF` | visto |
| 0x3C | 4 | normalmente `0xFFFFFFFF`; `0x00002817` en `KApro CS80.X7U` | desconocido |
| 0x40 | 8·n | catálogo: id (4 ASCII) + offset u32 | ✔ |
| … | relleno | `0xFF`×0x50 + `0x00` en los vistos; se conserva tal cual | ✔ |

## Bloques
Cada bloque va desde su offset hasta el siguiente (o fin de archivo). Empieza con su id de 4 letras.
Ids vistos: EPFM/DPFM, EWFM/DWFM, EWIM/DWIM, ELST/DLST, ESYS/DSYS, EMSQ/DMSQ, ECRV/DCRV, EBLK/DBLK.
