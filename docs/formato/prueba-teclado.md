# Prueba en el teclado — hito de la fase 0

Fecha: 2026-11-28. MONTAGE 7, firmware 3.51.

- Respaldo completo `.X7A` hecho antes de la prueba (en pendrive).
- Archivo: `salida/prueba-olszak.X7L`, generado con
  `montage-sonidos construir "Sounds/Olszak Pack.X7L" --perf 0,12,14` (sha256 empieza por `42479b1f7df49486`).
  - WO CFX Grand Piano (waveforms 18–24), WO CS80 Strings (14), WO CS80 Attack Bass (6, 7, 8, 15).
  - 12 de las 25 waveforms; números a propósito no consecutivos.

| Comprobación | Resultado |
|---|---|
| Carga sin error | Sí |
| Los 3 sonidos suenan | Sí |
| Espacio según el teclado | 83,9 MB (la herramienta calculó 83,9 MB de muestras) |
| Suena igual que el original | No comparado todavía |

Conclusiones:
- El teclado acepta librerías con waveforms de numeración no consecutiva: no hace falta renumerar
  waveforms para armar subconjuntos de una misma librería.
- El tamaño de muestras calculado por la herramienta coincide con el que muestra el teclado.

## Fase 2: librerías mezcladas (2026-11-29)

| Archivo | Origen | Resultado |
|---|---|---|
| hito1-mezcla.X7L | CF + Olszak + T9T9 (4.0.3), waveforms renumeradas | Carga, suenan todos |
| hito2-arpegio.X7L | Oriental + CF (4.0.3) | Carga; Tulum LOOPs no suena (sin comparar con el original); ARP apagado al cargar |
| hito3-sx.X7L | respaldo (4.0.5), ids en grupo 0x3F1 | Probablemente vacío: lo que se oyó eran los SX de User, dañados por haber borrado las librerías del teclado |
| hito4 y pruebas A–F | respaldo (4.0.5), ids en grupo 0x3F1 | Cargan vacías |
| hito4-arpegios.X7L, prueba-G-sirius.X7L | respaldo (4.0.5), ids en grupo 0x3F2 | Cargan con todos sus sonidos; el arpegio de usuario de SX Sirius suena |

Conclusiones:
- El grupo de los ids de Performance de una librería depende del formato: 0x3F1000+k hasta 4.0.3,
  0x3F2000+k desde 4.0.4. Con el grupo equivocado el teclado carga la librería sin sonidos, sin aviso.
- El área de relleno de la cabecera se escribe siempre como en una librería (0x50 FF + 00), no la
  del respaldo (que trae la tabla de ranuras). No se probó si la del respaldo molestaba.
- El estado del ARP al cargar es el guardado en el sonido: la copia no lo cambia.

### Librería de sonidos SX y cambio de nombres (2026-11-29)

| Archivo | Origen | Resultado |
|---|---|---|
| SX Mis Sonidos.X7L | 63 sonidos SX del respaldo, 6 waveforms (29 MB) | Cargan todos; SX ELO Telephone y SX Boogie Wonderland no suenan desde el teclado: todas sus partes tienen Keyboard Control apagado (los toca una song), igual que en User |
| prueba-nombres.X7L | 3 sonidos renombrados (hasta 19 caracteres) | Los nombres aparecen bien |

- El nombre de un sonido está en los bytes 4–23 de su carga (terminado en 00 si es más corto) y en
  la entrada EPFM; cambiar ambos basta para que el teclado muestre el nombre nuevo.
