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

## Arpegios y curvas de usuario (DPFM) ✔ (2026-11-29)

Se referencian, como las waveforms, con (banco, nº): banco 0 = fábrica, 1 = el propio archivo (en un
respaldo, User), 2–9 = ranura 1–8. En los bloques ARP/CRV el id de cada entrada es `banco << 16 | nº`
(en una librería siempre banco 1; en un respaldo, p. ej. ARP 0x2000x = las copias de Expanded en la
ranura 1, CRV 0x6000x = las de CS80 en la ranura 5).

Forma de la carga, verificada en las 21 fuentes locales (11 000+ partes, 4.0.1 a 4.0.5) sin una
excepción:

1. 5 secciones comunes `[u32 BE largo][cuerpo]` (la primera mide 432 bytes; 512 en 4.0.5).
2. u32 BE: nº de partes (1–16).
3. Una cabecera de parte `[u32 largo][cuerpo]` por parte: 754 bytes (762 en 4.0.5). Sus **últimos
   144 bytes** son 16 registros de asignación de controlador de 9 bytes:
   `[activo, fuente, destino, banco_curva, ?, nº_curva, ?, polaridad, ratio]`. Con banco 0, el byte
   5 es el tipo de curva de fábrica (5 = el habitual).
4. … (elementos, teclas, etc.) …
5. Al final, un registro `[u32 0x3A][58 bytes]` por parte. Sus primeros 16 bytes son los **8
   arpegios** de la parte (u16 LE): < 0x2800 = de fábrica (0 = ninguno); si no,
   `0x2800 + (banco − 1) × 0x100 + nº`.

Cómo se dedujo: el byte de curva, con los pares de KApro CS80 (librería, banco 1) contra sus copias
en el respaldo (ranura 5, banco 6): fuera de las waveforms y un tipo de efecto, es la única
diferencia. Los arpegios, porque los valores ≥ 0x2800 aparecen solo en archivos con bloque ARP
(Expanded 10240–10269 con 30 arpegios; en el respaldo 0x29xx = ranura 1) y todos existen en su
archivo, salvo en el Pink Floyd Pack (.X7A), un respaldo que apunta a arpegios de una ranura que no
trae. Las 8 asignaciones de la zona común nunca llevan banco de curva.

Motion sequences: solo KApro CS80 trae (16). En los pares de CS80 no aparece ninguna referencia que
cambie de banco, así que o ningún sonido las usa o no se referencian así. Sin resolver.
