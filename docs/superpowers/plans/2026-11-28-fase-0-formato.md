# Fase 0 — Formato YSFC y prueba en el teclado — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Descifrar el contenedor de los archivos `.X7*` lo suficiente para generar un `.X7L` con 2–3 Performances sacadas de una librería existente, con sus waveforms, que cargue y suene igual en el MONTAGE 7 del usuario.

**Architecture:** Un paquete Python `montage_sonidos` con un lector/escritor del contenedor YSFC que no interpreta nada (bloques opacos, ida y vuelta byte a byte), y encima capas que van interpretando lo que se confirme: entradas de catálogo, waveforms, referencias Performance→waveform. Una herramienta de línea de comandos `inspeccionar` sirve de banco de trabajo para la ingeniería inversa. Las tareas 1–4 tienen interfaces cerradas; las tareas 5–7 fijan la interfaz y las pruebas, pero el detalle de bytes sale de lo que se descubra en la tarea 5 (es investigación).

**Tech Stack:** Python 3.12, pytest, solo biblioteca estándar (`struct`, `mmap`, `dataclasses`, `argparse`).

**Spec:** `docs/superpowers/specs/2026-11-28-montage-sonidos-design.md`

## Global Constraints

- Python 3.12; sin dependencias fuera de la biblioteca estándar en el paquete (pytest solo para pruebas).
- Todo texto visible al usuario (mensajes de CLI, errores, informes, commits) en español.
- Los archivos originales se abren **solo en lectura** (`open(..., "rb")` / `mmap.ACCESS_READ`). Nunca se escribe sobre una ruta existente sin confirmación explícita.
- Solo MONTAGE 1ª gen., archivos `.X7*`. El formato que se escribe es el de firmware 3.51.
- Las pruebas unitarias no dependen de los archivos de OneDrive: usan bytes sintéticos. Las pruebas con archivos reales llevan la marca `real` y se saltan si el archivo no existe.
- Archivos de OneDrive pueden estar "solo en la nube": leer uno lo descarga entero. Antes de recorrer la colección, la CLI muestra el tamaño total y pide confirmación.
- Colección del usuario: `C:\Users\sergi\OneDrive\Keyboard & Racks\Montage 7\`.

## Hechos ya observados (punto de partida, a confirmar)

Vistos con `xxd` en `T9T9.X7L`, `Chick's Mark V.X7L` y `BKP/Jump.X7B`. Enteros del contenedor en **big-endian**.

- `0x00`: `"YAMAHA-YSFC"` relleno con `\x00` hasta 16 bytes.
- `0x10`: versión ASCII (`"4.0.1"`, `"4.0.2"`, `"4.0.3"`) rellena con `\x00` hasta 16 bytes.
- `0x20`: u32 = tamaño en bytes del catálogo (= 8 × nº de bloques). Luego `0xFF` hasta `0x30`.
- `0x30`: u32 desconocido (`0x51` en librerías, `0` en `.X7B`). `0x3C`: u32 que suele ser `0xFFFFFFFF`, pero en `KApro CS80.X7U` vale `0x00002817` (¿tamaño total de muestras en alguna unidad?). Los bytes `0x30`–`0x3F` se conservan tal cual en la ida y vuelta; si el constructor cambia las muestras, hay que averiguar qué es `0x3C` antes de escribirlo (Task 6).
- Versiones vistas: `4.0.1` a `4.0.4`.
- `KApro CS80.X7U` trae además `EMSQ/DMSQ` (motion sequences) y `ECRV/DCRV` (curvas de usuario): son dependencias de las Performances que habrá que arrastrar (§5.2 del diseño). En la fase 0 el constructor las copia enteras y lo avisa.
- `0x40`: catálogo, pares `(id: 4 ASCII, offset: u32)`. Relleno `0xFF` hasta el primer bloque.
- Ids vistos: `EPFM/DPFM` (Performances), `EWFM/DWFM` (waveforms), `EWIM/DWIM` (muestras), `ELST/DLST` (Live Sets), `ESYS/DSYS` (sistema), `EBLK/DBLK` (en `.X7B`). Bloques `E*` = índice de entradas; `D*` = datos.
- Bloque `E*`: `id(4) + u32 tamaño + u32 nº entradas`, seguido de registros `"Entr" + u32 largo + cuerpo`. El cuerpo de una entrada de `EPFM` parece: u32 tamaño de datos, u32 offset en el bloque `D*`, campos de id/flags, y dos nombres terminados en `\x00` (p. ej. `"177:AFR FLUTE/MARIMB AF1"` y `"AFR FLUTE/MARIMB AF1"`).
- Bloque `D*`: `id(4) + u32 + u32 nº`, seguido de registros `"Data" + u32 largo + carga`. En `.X7B` la carga es little-endian y contiene mensajes SysEx del MONTAGE (`F0 43 00 7F 1C …`), es decir, el *bulk dump* documentado en el *MONTAGE Data List*.

## Review Focus

1. **Archivos con extensión engañosa** (`.X7U` que en realidad es una librería): el tipo se decide por el contenido (los bloques presentes), y la CLI muestra ambos si no coinciden.
2. **Archivo truncado o que no es YSFC**: error claro en español con la ruta y el offset, nunca una traza de Python ni un resultado parcial silencioso.
3. **Archivos de cientos de MB**: abrir y listar `Olszak Pack.X7L` (611 MB) no carga todo en memoria (usa `mmap`) y tarda segundos, no minutos.
4. **Una waveform usada por dos Performances seleccionadas** se copia una sola vez y ambas apuntan a la copia.
5. **Ruta de salida que ya existe** (incluida la de un original): el constructor se niega, y no sobrescribe sin `--sobrescribir`.

---

### Task 1: Proyecto y lector/escritor del contenedor YSFC

**Files:**
- Create: `pyproject.toml` (paquete `montage_sonidos`, layout `src/`, pytest con marca `real`)
- Create: `src/montage_sonidos/__init__.py`
- Create: `src/montage_sonidos/ysfc.py`
- Create: `tests/conftest.py` (fixture `ysfc_sintetico() -> bytes` que arma un archivo con 2 bloques `EPFM`/`DPFM`; constante `COLECCION = Path(r"C:\Users\sergi\OneDrive\Keyboard & Racks\Montage 7")`)
- Test: `tests/test_ysfc.py`

**Interfaces:**
- Produces:
  - `class ErrorFormato(Exception)` con atributos `ruta: str | None`, `offset: int | None`; mensaje en español.
  - `@dataclass class Bloque: id: str; offset: int; datos: memoryview` (los bytes completos del bloque, desde su id hasta el inicio del siguiente bloque o fin de archivo).
  - `@dataclass class ArchivoYSFC: version: str; cabecera: bytes; bloques: list[Bloque]` (`cabecera` = bytes `0x00`–fin del catálogo + relleno, guardados para la ida y vuelta).
  - `leer_ysfc(datos: bytes | memoryview, ruta: str | None = None) -> ArchivoYSFC`
  - `abrir_ysfc(ruta: Path) -> ArchivoYSFC` (usa `mmap.ACCESS_READ`).
  - `escribir_ysfc(archivo: ArchivoYSFC) -> bytes` (regenera cabecera y catálogo a partir de `bloques` y sus tamaños actuales; los offsets se recalculan).

- [ ] **Step 1: Pruebas que fallan** en `tests/test_ysfc.py`:
  - `test_lee_version_y_bloques`: con `ysfc_sintetico`, `version == "4.0.3"` y `[b.id for b in a.bloques] == ["EPFM", "DPFM"]`.
  - `test_ida_y_vuelta_identica`: `escribir_ysfc(leer_ysfc(d)) == d`.
  - `test_rechaza_no_ysfc`: `leer_ysfc(b"RIFF....")` lanza `ErrorFormato` con `"no es un archivo YSFC"` en el mensaje.
  - `test_rechaza_offset_fuera_de_archivo`: un catálogo con offset > len(datos) lanza `ErrorFormato` con `offset` igual a ese valor.
  - `test_recalcula_offsets`: alargar `bloques[0].datos` en 16 bytes y reescribir; al releer, `bloques[1].offset` aumenta en 16.
  - `@pytest.mark.real test_ida_y_vuelta_t9t9` y `test_ida_y_vuelta_jump_x7b`: sobre `Sounds/Toto/T9T9_montage/T9T9.X7L` y `BKP/Jump.X7B`, la ida y vuelta es idéntica byte a byte (skip si no existe).
- [ ] **Step 2:** `pytest -v` → fallan por `ModuleNotFoundError`.
- [ ] **Step 3: Implementar `ysfc.py`.** Constantes de cabecera según "Hechos ya observados". El relleno entre catálogo y primer bloque es `0xFF`. Si la ida y vuelta real no da idéntico, investigar la diferencia (no ocultarla) y anotar la regla en `docs/formato/ysfc.md`.
- [ ] **Step 4:** `pytest -v` → todo PASA (las `real` pasan en la máquina del usuario).
- [ ] **Step 5: Commit** `git commit -m "Lector y escritor del contenedor YSFC con ida y vuelta exacta"`

### Task 2: Entradas de los bloques E*/D*

**Files:**
- Create: `src/montage_sonidos/entradas.py`
- Create: `docs/formato/ysfc.md` (tabla de campos confirmados y por confirmar)
- Test: `tests/test_entradas.py`

**Interfaces:**
- Consumes: `Bloque`, `ArchivoYSFC`, `ErrorFormato` (Task 1).
- Produces:
  - `@dataclass class Entrada: indice: int; tam_datos: int; offset_datos: int; campos: bytes; nombre_largo: str; nombre: str; crudo: bytes` (`campos` = bytes entre offset y nombres, opacos por ahora; `crudo` = registro completo).
  - `@dataclass class RegistroDatos: indice: int; carga: memoryview; crudo: memoryview`
  - `entradas(bloque: Bloque) -> list[Entrada]` (solo bloques `E*`).
  - `registros_datos(bloque: Bloque) -> list[RegistroDatos]` (solo bloques `D*`).
  - `datos_de(archivo: ArchivoYSFC, tipo: str, entrada: Entrada) -> memoryview` (tipo = `"PFM"`, `"WFM"`, `"WIM"`, …; resuelve la entrada de `E{tipo}` en `D{tipo}`).
  - `serializar_entradas(id: str, lista: list[Entrada]) -> bytes` y `serializar_datos(id: str, lista: list[RegistroDatos]) -> bytes`, que reconstruyen el bloque.

- [ ] **Step 1: Pruebas que fallan:**
  - `test_entrada_sintetica`: un registro `Entr` armado a mano con `tam_datos=0x19ea`, `offset_datos=0x0c`, nombres `"99:99 SYNTH BRASS SOLO"` / `"99 SYNTH BRASS SOLO"` se lee con esos valores.
  - `test_bloque_entradas_ida_y_vuelta`: `serializar_entradas("EPFM", entradas(b)) == bytes(b.datos)` en sintético.
  - `test_entr_con_largo_invalido`: largo que excede el bloque → `ErrorFormato`.
  - `@pytest.mark.real test_t9t9_tiene_15_performances`: `len(entradas(EPFM)) == 15` y la primera se llama `"99 SYNTH BRASS SOLO"`.
  - `@pytest.mark.real test_datos_de_coinciden_con_tam`: para cada entrada de `EPFM` de T9T9, `len(datos_de(a, "PFM", e)) == e.tam_datos`.
- [ ] **Step 2:** ejecutar → fallan.
- [ ] **Step 3: Implementar.** Si `offset_datos` resulta ser relativo a otra base que la supuesta, la prueba `test_datos_de_coinciden_con_tam` lo revela; documentar la regla en `docs/formato/ysfc.md`.
- [ ] **Step 4:** ejecutar → PASAN.
- [ ] **Step 5: Commit** `"Lectura de entradas y registros de datos YSFC"`

### Task 3: CLI `inspeccionar` e inventario de la colección

**Files:**
- Create: `src/montage_sonidos/cli.py` (entrada `montage-sonidos = montage_sonidos.cli:main` en `pyproject.toml`)
- Create: `src/montage_sonidos/inventario.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: Tasks 1–2.
- Produces:
  - `tipo_real(archivo: ArchivoYSFC) -> str` → `"Librería"` si hay `EWIM` o `0x30 == 0x51`, `"Bloque"` si hay `EBLK`, si no `"Desconocido"` (refinar con lo que se vea en el inventario y documentarlo).
  - `resumen(ruta: Path) -> dict` con claves `ruta, extension, tipo_real, version, bloques: {id: nº entradas}, tamano_bytes`.
  - CLI: `montage-sonidos inspeccionar RUTA [--entradas TIPO] [--hex INDICE]` y `montage-sonidos inventario CARPETA [--csv SALIDA] [--si]`.

- [ ] **Step 1: Pruebas que fallan** (con `capsys` y archivos sintéticos en `tmp_path`):
  - `test_inspeccionar_muestra_bloques`: la salida contiene `"Versión: 4.0.3"` y `"EPFM"`.
  - `test_inspeccionar_archivo_invalido`: código de salida 2 y mensaje `"no es un archivo YSFC"` en stderr, sin traza.
  - `test_extension_enganosa`: un sintético con `EWIM` guardado como `.X7U` → `resumen()["tipo_real"] == "Librería"` y la CLI imprime `"Ojo: la extensión dice User pero el contenido es una Librería"`.
  - `test_inventario_pide_confirmacion`: sin `--si`, imprime el tamaño total en MB y no lee si la respuesta no es `s`.
- [ ] **Step 2:** ejecutar → fallan.
- [ ] **Step 3: Implementar.**
- [ ] **Step 4:** ejecutar → PASAN.
- [ ] **Step 5: Ejecutar sobre la colección real** `montage-sonidos inventario "C:\Users\sergi\OneDrive\Keyboard & Racks\Montage 7" --csv docs/formato/inventario.csv --si`. Esperado: los ~50 archivos `.X7*` leídos sin `ErrorFormato` y con ida y vuelta idéntica (añadir la comprobación al inventario). Cualquier archivo que falle se anota en `docs/formato/ysfc.md` y se corrige el lector antes de seguir.
- [ ] **Step 6: Commit** `"CLI inspeccionar e inventario de la colección"` (incluye `inventario.csv`).

### Task 4: Waveforms y su tamaño

**Files:**
- Create: `src/montage_sonidos/waveforms.py`
- Test: `tests/test_waveforms.py`

**Interfaces:**
- Consumes: Tasks 1–2.
- Produces:
  - `@dataclass class Waveform: indice: int; nombre: str; entrada: Entrada; muestras: list[Entrada]; tam_muestras: int` (`muestras` = entradas de `EWIM` que pertenecen a esta waveform).
  - `waveforms(archivo: ArchivoYSFC) -> list[Waveform]`.

- [ ] **Step 1: Investigar** con `inspeccionar --entradas WFM` y `--entradas WIM` sobre `Chick's Mark V.X7L` cómo una entrada de `EWFM` apunta a sus entradas de `EWIM` (rango de índices, contador, o ids en sus `campos`). Anotar la regla en `docs/formato/ysfc.md`.
- [ ] **Step 2: Pruebas que fallan:**
  - `test_waveform_sintetica`: un sintético con 2 waveforms de 3 y 1 muestras → `[len(w.muestras) for w in ws] == [3, 1]`.
  - `@pytest.mark.real test_chick_suma_de_muestras`: la suma de `tam_muestras` de todas las waveforms de `Chick's Mark V.X7L` es igual a la suma de `tam_datos` de todas las entradas de `EWIM` (ninguna muestra huérfana ni contada dos veces).
- [ ] **Step 3:** ejecutar → fallan. **Step 4:** implementar. **Step 5:** ejecutar → PASAN.
- [ ] **Step 6: Commit** `"Lectura de waveforms y sus muestras"`

### Task 5: Referencias Performance → waveform (investigación con el teclado)

Esta tarea necesita al usuario en el teclado. Se le pide cada archivo de control con instrucciones exactas en español.

**Files:**
- Create: `src/montage_sonidos/referencias.py`
- Create: `docs/formato/referencias.md`
- Create: `tests/datos/control/` (archivos de control pequeños del usuario, versionados)
- Test: `tests/test_referencias.py`

**Interfaces:**
- Consumes: Tasks 1–4.
- Produces:
  - `@dataclass class RefWaveform: parte: int; elemento: int; origen: str; numero: int` (`origen` ∈ `"Preset"`, `"User"`, `"Librería"`; para `"Librería"`, `numero` es el índice de waveform dentro del archivo cuando la Performance está en ese mismo `.X7L`).
  - `referencias_waveform(datos_pfm: memoryview) -> list[RefWaveform]` (solo elementos con waveform asignada; partes AWM2, no FM-X).
  - `reescribir_referencias(datos_pfm: bytes, mapa: dict[int, int]) -> bytes` (cambia números de waveform de librería según `mapa` viejo→nuevo; resto idéntico).

- [ ] **Step 1: Hipótesis desde la documentación.** Comprobar si la carga de cada registro `DPFM` es el *bulk dump* SysEx (como en `.X7B`). Si lo es, ubicar en el *MONTAGE Data List* (en `Montage 7\Manuales`) los parámetros "Element Waveform Bank" y "Waveform Number" del bloque de Elemento y calcular dónde caen.
- [ ] **Step 2: Archivos de control.** Pedir al usuario, en una Performance nueva de 1 parte y 1 elemento:
  (a) waveform Preset nº 1, guardar como `.X7B` → `ctrl_preset_1.X7B`;
  (b) igual pero waveform Preset nº 2 → `ctrl_preset_2.X7B`;
  (c) waveform de la librería de Chick's Mark V (la que esté cargada en el teclado), dejando la Performance en User → `ctrl_lib.X7B`, e indicar en qué ranura está cargada esa librería.
  Comparar `a`/`b` (debería cambiar solo el número de waveform) y `a`/`c` (banco y número).
- [ ] **Step 3: Pruebas que fallan:**
  - `test_control_preset`: `referencias_waveform` de `ctrl_preset_1` → `[RefWaveform(parte=1, elemento=1, origen="Preset", numero=1)]`; de `ctrl_preset_2` → `numero=2`.
  - `test_control_libreria`: de `ctrl_lib` → `origen == "Librería"`.
  - `@pytest.mark.real test_chick_refs_resuelven`: en `Chick's Mark V.X7L`, cada `RefWaveform` con origen `"Librería"` tiene `numero < len(waveforms(archivo))`.
  - `test_reescribir_solo_cambia_el_numero`: `reescribir_referencias(d, {0: 5})` difiere de `d` solo en los bytes del número de waveform.
- [ ] **Step 4:** ejecutar → fallan. **Step 5:** implementar según `docs/formato/referencias.md`. **Step 6:** ejecutar → PASAN.
- [ ] **Step 7:** Documentar en `referencias.md` si una Performance de User referencia la librería por ranura (dato clave para §5.5 del diseño) y los demás recursos de usuario encontrados (arpegios, curvas…) con su ubicación, aunque aún no se manejen.
- [ ] **Step 8: Commit** `"Referencias de Performance a waveform, verificadas con archivos de control"`

### Task 6: Constructor mínimo de librería

**Files:**
- Create: `src/montage_sonidos/constructor.py`
- Modify: `src/montage_sonidos/cli.py` (subcomando `construir`)
- Test: `tests/test_constructor.py`

**Interfaces:**
- Consumes: `abrir_ysfc`, `escribir_ysfc`, `entradas`, `serializar_entradas`, `serializar_datos`, `waveforms`, `referencias_waveform`, `reescribir_referencias`.
- Produces:
  - `construir_libreria(origen: Path, indices_perf: list[int], destino: Path, sobrescribir: bool = False) -> InformeConstruccion`
  - `@dataclass class InformeConstruccion: performances: list[str]; waveforms: list[str]; tam_bytes: int; avisos: list[str]`
  - CLI: `montage-sonidos construir ORIGEN.X7L --perf 0,3,7 --salida DESTINO.X7L [--sobrescribir]`.

Reglas: se copian solo las Performances pedidas y las waveforms de librería que usan (cada una una vez), con sus muestras; se renumeran las referencias; las Preset no se copian. Los bloques que no se entienden (`ESYS/DSYS`, etc.) se copian tal cual del origen y se anota en `avisos`. `ELST/DLST` se omiten (avisar). La cabecera usa la versión del origen. Después de escribir, se relee el destino y se verifica que todas las referencias resuelven; si no, se borra el destino y se lanza `ErrorFormato`.

- [ ] **Step 1: Pruebas que fallan** (sintéticos):
  - `test_copia_solo_lo_necesario`: origen con 3 perfs y 3 waveforms (perf 0 usa w0, perf 2 usa w2) → construir `[0, 2]` da 2 perfs y 2 waveforms; la perf 2 ahora referencia la waveform 1.
  - `test_waveform_compartida_una_vez`: perfs 0 y 1 usan w0 → 1 waveform en destino, ambas apuntan a ella.
  - `test_preset_no_se_copia`: perf con solo referencias Preset → 0 waveforms y `tam_bytes` pequeño.
  - `test_no_sobrescribe`: destino existente → `FileExistsError` con mensaje en español y el archivo intacto.
  - `test_resultado_reabre_e_ida_y_vuelta`: el destino se abre con `abrir_ysfc` y `escribir_ysfc(abrir_ysfc(destino)) == destino.read_bytes()`.
  - `@pytest.mark.real test_chick_tres_perfs`: construir 3 perfs de `Chick's Mark V.X7L` en `tmp_path`; `tam_bytes` < tamaño del origen; todas las refs resuelven.
- [ ] **Step 2:** ejecutar → fallan. **Step 3:** implementar. **Step 4:** ejecutar → PASAN.
- [ ] **Step 5: Commit** `"Constructor mínimo de librería con copia de waveforms"`

### Task 7: Prueba en el teclado (hito de la fase 0)

Pasos manuales con el usuario; el resultado se registra en `docs/formato/prueba-teclado.md`.

- [ ] **Step 1:** El usuario hace un respaldo completo `.X7A` actual del teclado a un pendrive y lo copia al PC (`Montage 7\BKP\respaldo-2026-11.X7A`). Además anota qué librería hay en cada ranura.
- [ ] **Step 2:** Elegir con el usuario 3 Performances de `Chick's Mark V.X7L`, al menos una con varios elementos. Generar `prueba-chick.X7L` con `construir`. Mostrar el informe.
- [ ] **Step 3:** El usuario lo carga en una ranura libre (o borra una librería que tenga respaldada) y toca cada Performance comparándola con la original. Registrar: carga sin error (sí/no), cada Performance suena (sí/no), suena igual (sí/no/diferencias), espacio usado que muestra el teclado vs `tam_bytes`.
- [ ] **Step 4:** Si algo falla, volver a la tarea correspondiente con el síntoma. Si todo pasa, la fase 0 está cumplida. Actualizar la memoria del proyecto y hacer commit de `prueba-teclado.md` con `"Fase 0 validada en el teclado"`.
