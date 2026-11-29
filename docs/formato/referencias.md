# Referencias de una Performance a sus waveforms

## Lista en la entrada del índice (EPFM) ✔
La cola de cada entrada `Entr` de EPFM es la lista ordenada y sin repetir de las waveforms **no de
fábrica** que usa la Performance: pares `u16` big-endian `(banco, número)`.

- `waveform_id = (banco << 16) | número`, el mismo id de su entrada en EWFM/EWIM.
- En una librería .X7L, banco 1 = waveforms del propio archivo.
- En un .X7A (respaldo completo), las waveforms conservan el banco de su ranura: vistos 2, 3 y 6
  (Pink Floyd Pack, Rock Synth Pack). Coincide con el Data List: 1 = User, 2–9 = Library 1–8.
- Un banco que no está en el archivo = waveform externa: el sonido sonará incompleto si en esa
  ranura del teclado no está la librería que tenía quien lo creó.
  **Caso real:** `Bosendorfer.X7L`, 8 de 16 sonidos usan waveforms del banco 2 que no vienen en
  el archivo (p. ej. "In the Distance" → (2,14), (2,15)).
- Verificado en 8 librerías/respaldos: todas las demás referencias resuelven dentro del archivo.

## Dentro de los datos de la Performance (DPFM) ✔ 1 parte (2026-11-29)
- Número de waveform: `u16 LE` en +0x10 de cada elemento. Banco (0 fábrica, 1 propio, 2–9 ranura):
  un byte **antes** del número, a −0x8F (≤ 4.0.4) o −0x92 (4.0.5). Se dedujo alineando las 164
  Performances de `KApro CS80.X7L` (banco 1) con su copia en un respaldo (ranura 5 = banco 6):
  el único byte que pasa de 01 a 06 en cada elemento.
- 1 parte, ≤ 4.0.4: carga de 6634 bytes, 8 elementos, número en 0x6C4 + k·0x96.
- 1 parte, 4.0.5: carga de 6746 bytes, 8 elementos, número en 0x71F + k·0x99 (cada elemento crece
  3 bytes, insertados justo antes del número).
- El tamaño es fijo aunque la parte sea de otro tipo: 36 Performances de 6634/6746 bytes (batería u
  otras) no coinciden con su índice. `dpfm.ubicar_referencias(..., esperadas)` las rechaza
  (`NoSoportado`) en vez de reescribirlas.
- Varias partes: tamaño 6634 + (N−1)·3685 cuando todas son AWM normales; cabeceras de parte de
  0x2F6 contiguas, y la parte 1 se corre 0x2F6 por cada parte extra. Pero partes FM-X y de batería
  miden distinto y el modelo simple solo acierta 6 de 87: **pendiente**. Quedan `NoSoportado`.
- Cobertura en la colección local: 898 de 1047 Performances con waveforms propias o de ranura;
  todas las que solo usan waveforms de fábrica (6669) no necesitan reescritura.
