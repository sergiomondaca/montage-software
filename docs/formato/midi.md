# Comunicación MIDI con el MONTAGE (SysEx)

Prueba de solo lectura hecha el 2026-12-04 con el teclado conectado por USB (Windows, winmm, sin
dependencias). Firmware informado: 3.51.0.

## Puertos

Windows expone el teclado como entradas `MONTAGE-1..3` y salidas `MONTAGE-1..3`. Las peticiones
SysEx se responden por el puerto 1. Si Soundmondo (Chrome) o Montage Total Librarian tienen el
puerto abierto, el teclado no responde a otra aplicación: hay que cerrarlos.

## Peticiones (solo lectura)

| Petición | Bytes | Respuesta |
|---|---|---|
| Versión de firmware | `F0 43 20 7F 1C 02 0B 00 00 F7` | `F0 43 00 7F 1C 00 0C 02 0B 00 00 03 05 01 00 00 01 04 00 65 F7` (3.51.0) |
| Performance en edición (edit buffer) | `F0 43 20 7F 1C 02 0E 25 00 F7` | 394 mensajes (SX Sirius 5P, 5 partes) |

## Formato de los mensajes de respuesta

`F0 43 0n 7F 1C [cuenta 14 bits BE] 02 [dirección 3 bytes] [datos…] [suma] F7`

- Suma de control: `(suma de 02 + dirección + datos + suma) mod 128 == 0` (no incluye la cuenta).
  Verificada en los 394 mensajes.
- El dump de una Performance va entre una cabecera `0E 25 00` y un pie `0F 25 00` (sin datos).
- Bloques observados (dirección alta → contenido):
  - `00 7F 00` (4 bytes), luego `30 xx 00`: parte común (nombre de la Performance en `30 40 00`,
    nombres de los Assign en `30 50 00`).
  - `31 0p 00` (121 bytes): parte p (empieza con el nombre de la parte, 20 caracteres).
  - `32`–`38`: otros parámetros por parte (`3p` con medio `e·16 + p`).
  - `41 ep 00` (103 bytes) y `42 ep 00` (70 bytes): elemento e de la parte p (8 elementos).
- Los datos son de 7 bits por byte y siguen la lista de parámetros de Yamaha (Data List); no son la
  carga DPFM de los archivos. En SX Sirius 5P: 22 724 bytes MIDI contra 21 614 de la carga DPFM;
  solo coinciden tramos de valores por defecto.

## Conclusión

- Las waveforms no viajan por MIDI (tampoco con Soundmondo, Montage Connect ni Total Librarian):
  un sonido con waveforms propias solo suena si su librería está cargada en el teclado.
- Enviar un sonido de un archivo al edit buffer requiere traducir la carga DPFM a estos bloques de
  parámetros. La traducción se puede aprender y verificar con pares reales: seleccionar cada sonido
  de User (cambio de programa) y pedir su edit buffer, y compararlo con el mismo sonido del respaldo.

## Lo aprendido al construir el traductor (2026-12)

- **Leer sin seleccionar**: `F0 43 20 7F 1C 02 0E mm nn F7` con mm 20–24 (User 1–5), 25 (edit buffer)
  o 28–4F (Library; la ranura k empieza en el banco 28 + 5·(k−1)). Las posiciones vacías no responden.
- **Orden de la respuesta**: cabecera `0E mm nn`, bloques ordenados por dirección, pie `0F mm nn`
  (verificado en 2 239 volcados). `00 7F 00` vale siempre `01 00 00 00`. Hay dos bloques comunes que
  el Data List no lista: `30 70` y `30 71` (4 bytes).
- **Más direcciones**: `30 lm` son 32 instancias (4 pistas × 8 secuencias, medio = l·16 + m);
  batería `5p kk` (47 bytes por tecla, 73 teclas); FM-X `48 0p` (común, 86 bytes) y `49 op` (operador).
- **Estructura DPFM** (ver `midi_traductor.dividir`): 5 registros comunes, nº de partes, una cabecera
  por parte (762 bytes en 4.0.5), y por parte (tipo, cuenta) = (0, 8 o 4) elementos AWM2, (1, 73) teclas
  o (2, 8) operadores FM (con un registro común FM antes); luego motion sequences y arpegios.
- **Reglas**: la traducción es campo a campo y se aprendió de pares archivo ↔ volcado
  (`herramientas/midi`). Casos no obvios: profundidad de destino del LFO de parte = byte − 1 (0 = apagado)
  y su interruptor = byte ≠ 0; nombres que tras el primer 0 se rellenan con 0; destino de Controller Set
  condicionado a su origen. Un valor nunca visto deja el sonido como no soportado.
- **Waveforms**: el byte 1 de `41 ep` y de `5p kk` es Wave Select (0 Preset, 1 User, 2–9 ranuras 1–8).
  Al enviar, el banco se reapunta a la ranura donde está la librería ahora. El id de una Performance de
  librería en un respaldo es `0x3F0000 + banco·0x100 + nº`: así se sabe qué ranura ocupaba.
- **Escribir el edit buffer**: mandar la misma secuencia con cabecera `0E 25 00` y pie `0F 25 00`. Probado
  el 2026-12-06 con SX Empty Rooms: 248 mensajes, leído de vuelta idéntico, suena igual que el original.
- **Lo que no cuadra todavía**: el byte 24 de `30 40` (reservado) no sale del archivo; 11 sonidos de
  librería con partes de 4 elementos tienen 8 encendidos en el teclado.
