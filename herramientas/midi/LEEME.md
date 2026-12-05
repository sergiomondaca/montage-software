# Herramientas de análisis MIDI (fase 3)

Scripts de desarrollo para aprender la traducción de la carga DPFM (archivos) a los bloques SysEx
del edit buffer. No son parte de la aplicación.

- `midi_win.py`: MIDI por winmm (ctypes).
- `sondear.py`, `recolectar.py`, `recolectar_lib.py`: **solo lectura**; piden al teclado
  Performances guardadas por banco y número (`F0 43 20 7F 1C 02 0E mm nn F7`, sin seleccionarlas)
  y guardan cada dump en `%LOCALAPPDATA%\MontageSonidos\pares_midi` (fuera del repositorio).
- `emparejar_lib.py`, `pares.py`: arman pares (carga DPFM, dump MIDI) con el respaldo y los .X7L.
- `tabla_pdf.py`: extrae del Data List (pp. 201–227) las tablas de parámetros (dirección, tamaño).
- `estructura.py`, `recorrer.py`: dividen la carga DPFM en registros.
- `alinear_np.py`, `aprender.py`, `elem.py`, `partes.py`, `diag*.py`: buscan, para cada parámetro
  MIDI, el campo DPFM que lo reproduce en todas las muestras (por versión: `VER=4.0.5` o `4.0.2`).
