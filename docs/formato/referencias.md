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

## Dentro de los datos de la Performance (DPFM) — parcial
- Performances de 1 parte (carga de 6634 bytes): 8 bloques de elemento de 0x96 bytes desde 0x6B4.
- En cada bloque, el byte +0x10 (y probablemente +0x11, u16 little-endian) es el número de
  waveform: T9T9 muestra 0x0825 = 2085 (fábrica); Chick 1,2,3,4,4,5 = coincide con la lista del
  índice; CS80 nº 11 → 0x3a, 0x37, 0x39.
- El byte +0x0F vale 0x80 o 0x00 incluso en sonidos solo de fábrica; el banco no está claro.
- Performances de varias partes (p. ej. Bosendorfer, 13996 bytes) tienen otra disposición.
- **Pendiente (fase 2, al mezclar librerías):** ubicar banco y número con archivos de control
  hechos en el teclado, para poder renumerar.
