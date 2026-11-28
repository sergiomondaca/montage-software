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

## Registros dentro de los bloques ✔ (T9T9, Chick's Mark V: ida y vuelta por bloque)
- Bloque: `id(4)` + `u32 tamaño (= largo del bloque − 8)` + `u32 nº registros` + registros.
- `Entr`: `"Entr"` + `u32 largo` + cuerpo:
  - `u32 tam_datos` (tamaño de la carga del registro Data correspondiente)
  - `u32 offset_datos` (relativo al inicio del bloque D*, apunta al `"Data"`)
  - `u32 id` — Performances: `0x003F1000 + n`; waveforms y muestras: `0x0001_0000 + n` (n desde 1)
  - 6 bytes de banderas (por descifrar)
  - `nombre_largo\0` (Performances: `"<categoría>:<nombre de 20 car.>"`; waveforms: `"256:<archivo>.wav"`)
  - `nombre\0`
  - **cola**: en EPFM, la lista de waveforms que usa la Performance, como pares `u16` (`0x0001`, nº de waveform). Ej.: Chick's Mark V → `(1,1) (1,2) (1,3) (1,4) (1,5)`. Vacía si solo usa waveforms de fábrica.
- `Data`: `"Data"` + `u32 largo` + carga, sin relleno entre registros.
- EWFM y EWIM tienen una entrada por waveform con el mismo id y nombre: EWIM.tam_datos = bytes de muestras.

## Inventario de la colección (2026-11-28)
50 archivos leídos sin error; todos los bloques (salvo DWIM, opaco) se re-serializan idénticos. Ver `inventario.csv`.
- Ids de bloque nuevos: `EARP/DARP` (arpegios de usuario), `EFVT/DFVT` (¿favoritos?), `ESNG/DSNG` (songs, en .X7A).
- Duplicados de contenido: MONTAGE_Expanded .X7L=.X7U, PSC 1a/2a/3b .X7L=.X7U, MOTIFPRE1-2.X7L=MOTIFXFLIVESET.X7U.
- `KApro CS80.X7L` y `.X7U` son casi iguales pero no idénticos (por investigar qué cambia).
- Los archivos MOTIF* no tienen Performances: solo Live Sets que apuntan a sonidos de fábrica.
- Versión 4.0.4: las entradas `Entr` llevan 4 bytes extra tras las banderas (parte fija de 22 bytes).
