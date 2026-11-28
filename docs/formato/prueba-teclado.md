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
