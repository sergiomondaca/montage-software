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

## Dentro de los datos de la Performance (DPFM) ✔ (2026-11-29)
- Los elementos de una parte AWM (8) y las teclas de una parte de batería (73) son registros
  consecutivos `[u32 BE largo][cuerpo]` de largo fijo: **0x92** hasta 4.0.4, **0x95** en 4.0.5.
  En el cuerpo: 2.º byte = banco (0 fábrica, 1 propio, 2–9 ranura 1–8); 2 últimos bytes = número
  de waveform (u16 LE). Deducido alineando las 164 Performances de `KApro CS80.X7L` (banco 1) con su
  copia en un respaldo (ranura 5 = banco 6): el único byte que pasa de 01 a 06 por elemento.
- `dpfm.ubicar_referencias` busca esas cadenas (8 o 73 registros seguidos del largo de la versión)
  en cualquier parte de la carga, así que sirve para Performances de 1 o varias partes.
- Cobertura en la colección local: 990 de 1047 Performances con waveforms propias o de ranura
  coinciden exactamente con su índice. Las 57 restantes (p. ej. "Dark Mini" de MONTAGE_Expanded, o
  "SX Jump" del respaldo, cuyo índice lista una waveform que no aparece en ningún elemento: ¿índice
  desactualizado tras editar?) quedan `NoSoportado` y no se reescriben nunca.
- Los sonidos que solo usan waveforms de fábrica no necesitan reescritura.
