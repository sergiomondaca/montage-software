# Fase 1 — Catálogo y diagnóstico — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Una ventana local, solo lectura, que cataloga la colección del usuario y su respaldo del teclado, agrupa "Mis sonidos" (prefijo SX), muestra las waveforms de cada sonido y de dónde vienen, marca los sonidos incompletos y propone en qué librería del PC buscar lo que falta.

**Architecture:** Un índice SQLite local que se llena desde los archivos `.X7*` usando `abrir_indices` (solo bloques E*, sin muestras, sin bloquear archivos) y se actualiza de forma incremental. Una capa `consultas` devuelve diccionarios listos para JSON. La ventana es `pywebview` (Edge WebView2, ya instalado en el PC) con HTML/JS/CSS sin compilación, que llama a `consultas` por su `js_api`.

**Tech Stack:** Python 3.12, `sqlite3` (estándar), `pywebview>=6` (única dependencia nueva), HTML/CSS/JS sin frameworks, pytest.

**Spec:** `docs/superpowers/specs/2026-11-28-montage-sonidos-design.md` (§2 Catálogo, Diagnóstico, Organización; §7.2 Fase 1). Base técnica: `docs/formato/ysfc.md`, `docs/formato/referencias.md`.

## Global Constraints

- Todo lo visible en español (UI, mensajes, commits).
- Solo lectura sobre los archivos del usuario: se abren con `abrir_indices` (lectura normal, sin mmap). Nada de esta fase escribe `.X7*`.
- Fuentes por defecto: `C:\Users\sergi\OneDrive\Keyboard & Racks\Montage 7` (recursivo) y `C:\Users\sergi\dev\montage-sonidos\salida` (donde está hoy `MontageBackup.X7A`). Configurables.
- Índice y configuración en `%LOCALAPPDATA%\MontageSonidos\` (`catalogo.sqlite`, `config.json`). Nunca dentro de OneDrive.
- Prefijo de "Mis sonidos": `"SX"` por defecto, configurable (`config.json` → `"prefijo_mis_sonidos"`).
- Las pruebas unitarias usan archivos sintéticos (`tests/conftest.py`); las pruebas con archivos reales llevan `@pytest.mark.real`.
- Solo MONTAGE 1ª gen. Las versiones de formato vistas son 4.0.1–4.0.5; la parte fija de `Entr` es de 22 bytes desde 4.0.4 (`largo_fijo`).

## Hechos que usa este plan (de la fase 0 y del respaldo de hoy)

- Id de Performance: `id >> 12` = grupo. En el respaldo: `0x3F2` = banco User (711 sonidos), `0x3F3`/`0x3F4` = sonidos de librerías; en un `.X7L`, `0x3F1`.
- `nombre_largo` = `"<categoría>:<nombre>"`; `nombre` = nombre visible.
- Waveform: `id >> 16` = banco (1 = User o el propio archivo .X7L; 2–9 = ranura de librería 1–8). En el respaldo: banco 1 (5), 2 (102, = MONTAGE Expanded), 6 (61, = KApro CS80), 7 (80), 8 (2).
- Referencias: cola de la entrada EPFM, `referencias_waveform`; faltantes: `faltantes(archivo, entrada)`. En el respaldo, 4 sonidos SX usan `(9, 1)`, que no existe.
- El respaldo **no** guarda el nombre de la librería de cada ranura: se deduce comparando las waveforms de la ranura con las de cada `.X7L` del PC.

## Review Focus

1. **Archivo cambiado o borrado entre dos indexaciones**: al reindexar, sus filas viejas desaparecen o se reemplazan; nunca quedan sonidos duplicados o fantasmas.
2. **Un archivo ilegible entre 50 buenos**: el índice sigue con los demás y la vista Archivos lo muestra con su error en español.
3. **Nombres con caracteres raros** (`` ` ``, `'`, `&`, espacios de relleno a la derecha, latin-1): se muestran limpios (sin espacios finales) y la búsqueda los encuentra.
4. **Lista de 2.445 sonidos**: la búsqueda filtra sin congelar la ventana (filtrado en SQL, máximo 500 filas por respuesta, con "y N más").
5. **Archivos solo en la nube**: antes de una indexación que descargaría datos, la UI muestra cuántos MB y pide confirmación.

---

### Task 1: Configuración e índice SQLite incremental

**Files:**
- Create: `src/montage_sonidos/config.py`
- Create: `src/montage_sonidos/indice.py`
- Test: `tests/test_indice.py`

**Interfaces:**
- Consumes: `abrir_indices(ruta) -> ArchivoYSFC`, `entradas(bloque, version)`, `waveforms(archivo)`, `referencias_waveform(entrada)`, `tipo_real(archivo)`, `buscar(carpeta)`, `solo_en_nube(ruta)` (fase 0).
- Produces:
  - `@dataclass class Config: carpetas: list[str]; prefijo_mis_sonidos: str = "SX"; ruta_indice: str`; `cargar_config(ruta: Path | None = None) -> Config` (crea `config.json` con los valores por defecto si no existe); `guardar_config(c: Config, ruta: Path | None = None) -> None`.
  - `abrir_indice(ruta: Path) -> sqlite3.Connection` (crea el esquema si falta; `row_factory = sqlite3.Row`).
  - Esquema:
    - `archivos(id INTEGER PK, ruta TEXT UNIQUE, nombre TEXT, extension TEXT, tamano INT, mtime REAL, version TEXT, tipo TEXT, huella TEXT, error TEXT)`
    - `performances(id INTEGER PK, archivo_id INT, indice INT, perf_id INT, grupo INT, nombre TEXT, categoria INT, incompleto INT)`
    - `waveforms(id INTEGER PK, archivo_id INT, wid INT, banco INT, numero INT, nombre TEXT, tam INT)`
    - `usos(performance_id INT, banco INT, numero INT, resuelta INT)`
    - índices en `performances(nombre)`, `performances(archivo_id)`, `waveforms(archivo_id)`, `usos(performance_id)`.
  - `indexar(con, rutas: list[Path], al_progresar: Callable[[str], None] | None = None) -> ResumenIndexacion` con `@dataclass ResumenIndexacion: nuevos: int; actualizados: int; sin_cambios: int; eliminados: int; con_error: int`.
  - `mb_a_descargar(rutas: list[Path]) -> float` (suma de `solo_en_nube`).

Reglas: un archivo con igual `tamano` y `mtime` que en el índice no se relee. Uno cambiado se borra (con sus filas hijas) y se reinserta. Los que ya no están en `rutas` se eliminan. Un `ErrorFormato`/`OSError` se guarda en `archivos.error` y no detiene la indexación. Nombres guardados con `.rstrip()`. `huella` = la de `inventario._huella`, pero calculada solo sobre bloques E* (lo que da `abrir_indices`). `incompleto = 1` si `faltantes` no está vacío.

- [ ] **Step 1: Pruebas que fallan** en `tests/test_indice.py` (archivos sintéticos con `armar_ysfc` en `tmp_path`, índice en `tmp_path / "i.sqlite"`):
  - `test_indexa_performances_waveforms_y_usos`: una librería con 2 perfs (una usa `(1,1)`, otra `(1,1),(2,5)`) y 1 waveform `0x10001` → 2 filas en `performances`, 1 en `waveforms`, 3 en `usos`; la segunda perf tiene `incompleto == 1` y su uso `(2,5)` tiene `resuelta == 0`.
  - `test_nombres_sin_espacios_finales`: nombre `"Chick`s Mark V      "` se guarda como `"Chick`s Mark V"`.
  - `test_reindexar_sin_cambios_no_relee`: segunda llamada → `ResumenIndexacion(nuevos=0, actualizados=0, sin_cambios=1, eliminados=0, con_error=0)`.
  - `test_archivo_modificado_se_reemplaza`: reescribir el archivo con 1 perf (y `os.utime` distinto) → `actualizados == 1` y quedan 1 perf y sus usos, sin duplicados.
  - `test_archivo_borrado_se_elimina`: indexar `[a, b]`, luego `[a]` → `eliminados == 1` y no quedan filas de `b` en ninguna tabla.
  - `test_archivo_invalido_no_detiene`: `[malo, bueno]` → `con_error == 1`, `nuevos == 1`, `archivos.error` del malo contiene `"no es un archivo YSFC"`.
  - `test_config_por_defecto`: `cargar_config(tmp_path / "c.json")` crea el archivo con `prefijo_mis_sonidos == "SX"` y las dos carpetas por defecto.
  - `@pytest.mark.real test_indexa_respaldo_real`: indexar `salida/MontageBackup.X7A` → 2445 performances, 250 waveforms y exactamente 4 performances con `incompleto == 1`.
- [ ] **Step 2:** `python -m pytest -q tests/test_indice.py` → fallan por `ModuleNotFoundError`.
- [ ] **Step 3: Implementar `config.py` e `indice.py`.** Todo en una transacción por archivo.
- [ ] **Step 4:** `python -m pytest -q` → todo PASA.
- [ ] **Step 5: Commit** `"Índice SQLite incremental de la colección"`.

### Task 2: "Mis sonidos" y temas

**Files:**
- Create: `src/montage_sonidos/organizacion.py`
- Test: `tests/test_organizacion.py`

**Interfaces:**
- Produces:
  - `es_mio(nombre: str, prefijo: str) -> bool` — verdadero si el nombre empieza con el prefijo seguido de fin, espacio, `-` o un dígito (ej. `"SX Jump"`, `"SX-2 Separate Ways"`; no `"SXR Lead"`). Sin distinguir mayúsculas.
  - `tema(nombre: str, prefijo: str) -> str` — el nombre sin el prefijo ni la variante: `"SX-2 Separate Ways"` → `"Separate Ways"`; `"SX Jrney Dont Stop *"` → `"Jrney Dont Stop"` (quita `*` y espacios finales); un nombre que no es mío se devuelve limpio.
  - `variante(nombre: str, prefijo: str) -> int` — `"SX-2 …"` → 2, `"SX …"` → 1.

- [ ] **Step 1: Pruebas que fallan:**
  - `test_es_mio`: `("SX Jump", True)`, `("SX-2 Separate Ways", True)`, `("sx Kay & Lavender", True)`, `("SXR Lead", False)`, `("Telephone Call", False)`.
  - `test_tema_quita_prefijo_variante_y_asterisco`: los tres ejemplos de arriba.
  - `test_variante`: `"SX-2 Separate Ways"` → 2, `"SX Separate Ways"` → 1.
  - `test_prefijo_configurable`: con prefijo `"ZZ"`, `es_mio("ZZ Hola", "ZZ")` y `tema(...) == "Hola"`.
- [ ] **Step 2:** ejecutar → fallan. **Step 3:** implementar con una expresión regular construida con `re.escape(prefijo)`. **Step 4:** ejecutar → PASAN.
- [ ] **Step 5: Commit** `"Agrupación de Mis sonidos por tema"`.

### Task 3: Ranuras del respaldo y candidatos para lo que falta

**Files:**
- Create: `src/montage_sonidos/ranuras.py`
- Test: `tests/test_ranuras.py`

**Interfaces:**
- Consumes: el índice de la Task 1 (tablas `archivos`, `waveforms`).
- Produces:
  - `@dataclass class Ranura: banco: int; numero_ranura: int; archivo_id: int | None; nombre_archivo: str | None; coincidencia: float; n_waveforms: int; mb: float` (`numero_ranura = banco - 1`; `coincidencia` 0–1).
  - `identificar_ranuras(con, respaldo_id: int) -> list[Ranura]` — para cada banco ≥ 2 con waveforms en el respaldo, busca el archivo `.X7L`/`.X7U` indexado cuyas waveforms (banco 1, comparadas por `(numero, nombre, tam)`) mejor coinciden. `coincidencia` = |intersección| / |waveforms del banco|. Si es < 0.9, `archivo_id = None`.
  - `@dataclass class Candidato: archivo_id: int; nombre_archivo: str; motivo: str`
  - `candidatos(con, respaldo_id: int, banco: int, numero: int) -> list[Candidato]` — para una referencia que falta: archivos de librería con waveforms que tengan una waveform con ese `numero` y que **no** estén identificados en otra ranura del respaldo. Ordenados por nombre. `motivo` en español, ej. `"tiene waveform nº 1 y no está cargada"`.

- [ ] **Step 1: Pruebas que fallan** (índice con archivos sintéticos):
  - `test_identifica_ranura_por_waveforms`: respaldo con banco 2 = waveforms `{1:"a",2:"b"}` y una librería con `{1:"a",2:"b"}` en banco 1 → `Ranura(banco=2, numero_ranura=1, nombre_archivo="lib.X7L", coincidencia=1.0, …)`.
  - `test_ranura_sin_coincidencia`: banco 3 con nombres que no están en ninguna librería → `archivo_id is None`.
  - `test_candidatos_excluye_cargadas`: libA cargada en banco 2 y libB no cargada, ambas con waveform nº 1 → `candidatos(con, r, 9, 1)` devuelve solo libB.
  - `@pytest.mark.real test_ranuras_respaldo_real`: con la colección y el respaldo indexados, banco 2 → `MONTAGE_Expanded.X7L` (o su `.X7U` duplicado) y banco 6 → `KApro CS80` (.X7L o .X7U); `candidatos(…, 9, 1)` no está vacío y no incluye ninguno de los dos.
- [ ] **Step 2:** ejecutar → fallan. **Step 3:** implementar con consultas SQL sobre `waveforms`. **Step 4:** ejecutar → PASAN.
- [ ] **Step 5: Commit** `"Identificación de ranuras y candidatos para waveforms faltantes"`.

### Task 4: Capa de consultas para la ventana

**Files:**
- Create: `src/montage_sonidos/consultas.py`
- Test: `tests/test_consultas.py`

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces (todas devuelven tipos JSON: dict/list/str/int/float/bool/None):
  - `class Catalogo:` con `__init__(self, config: Config)` (abre el índice) y los métodos:
    - `mis_sonidos(self, busqueda: str = "") -> dict` → `{"temas": [{"tema": str, "sonidos": [{"id", "nombre", "variante", "incompleto", "archivo"}]}], "otros_user": int}`. Solo performances de archivos .X7A/.X7U con `grupo == 0x3F2` o de cualquier archivo si `es_mio`. Temas ordenados alfabéticamente.
    - `catalogo(self, busqueda: str = "", archivo_id: int | None = None, limite: int = 500) -> dict` → `{"sonidos": [{"id", "nombre", "archivo", "categoria", "n_waveforms", "mb", "incompleto"}], "total": int}`. Filtro `LIKE` sin distinguir mayúsculas.
    - `detalle(self, performance_id: int) -> dict` → `{"nombre", "archivo", "ruta", "origen" ("User" | "Librería en respaldo" | "Archivo .X7L" …), "waveforms": [{"banco", "numero", "nombre", "mb", "estado" ("en el archivo" | "falta"), "ranura": int | None, "candidatos": [str]}], "solo_fabrica": bool}`.
    - `archivos(self) -> dict` → `{"archivos": [{"id", "nombre", "ruta", "tipo", "version", "mb", "n_sonidos", "n_waveforms", "error"}], "duplicados": [[str]], "ranuras": [{"numero_ranura", "nombre_archivo", "n_waveforms", "mb"}]}` (`ranuras` del `.X7A` más reciente).
    - `preparar_indexacion(self) -> dict` → `{"archivos": int, "mb_total": float, "mb_nube": float}`.
    - `indexar(self) -> dict` → el `ResumenIndexacion` como dict.

- [ ] **Step 1: Pruebas que fallan** (config apuntando a `tmp_path` con 2 sintéticos: un respaldo `.X7A` con perfs `"SX Jump"`, `"SX-2 Jump"`, `"Dark Mini"` (grupo 0x3F2) y una librería):
  - `test_mis_sonidos_agrupa_por_tema`: un tema `"Jump"` con 2 sonidos (variantes 1 y 2) y `otros_user == 1`.
  - `test_catalogo_busqueda_sin_mayusculas`: `catalogo("dark")["total"] == 1`.
  - `test_catalogo_respeta_limite`: con 3 sonidos y `limite=2` → 2 sonidos y `total == 3`.
  - `test_detalle_marca_faltante_con_candidatos`: un sonido con `(9,1)` faltante → su waveform tiene `estado == "falta"`, `ranura == 8` y `candidatos` incluye el nombre de la librería no cargada.
  - `test_detalle_solo_fabrica`: sonido sin cola → `waveforms == []` y `solo_fabrica is True`.
  - `test_archivos_lista_error_y_duplicados`: un archivo inválido aparece con `error`; dos copias iguales aparecen en `duplicados`.
  - `test_resultados_son_json`: `json.dumps` de cada método no falla.
- [ ] **Step 2:** ejecutar → fallan. **Step 3:** implementar. **Step 4:** ejecutar → PASAN.
- [ ] **Step 5: Commit** `"Consultas del catálogo para la interfaz"`.

### Task 5: Ventana (pywebview + HTML/JS)

**Files:**
- Modify: `pyproject.toml` (dependencia `pywebview>=6`; script ya existente)
- Create: `src/montage_sonidos/ventana.py`
- Create: `src/montage_sonidos/ui/index.html`, `src/montage_sonidos/ui/app.js`, `src/montage_sonidos/ui/estilos.css` (incluidos como package data)
- Modify: `src/montage_sonidos/cli.py` (subcomandos `indexar` y `ventana`)
- Test: `tests/test_ventana.py`

**Interfaces:**
- Consumes: `Catalogo` (Task 4), `cargar_config`.
- Produces:
  - `class Api:` envoltorio de `Catalogo` para `js_api`; cada método captura excepciones y devuelve `{"error": "<mensaje en español>"}` en vez de lanzar.
  - `abrir_ventana(config: Config) -> None` → `webview.create_window("Montage Sonidos", <ruta a ui/index.html>, js_api=Api(...), width=1280, height=800)` + `webview.start()`.
  - CLI: `montage-sonidos indexar [--si]` (usa las carpetas de la config; muestra el resumen) y `montage-sonidos ventana`.

Pantalla (vanilla JS; `window.pywebview.api.<método>()` devuelve promesas):

```
┌ Montage Sonidos ─────────────────────────────────────────────────────┐
│ [Mis sonidos] [Catálogo] [Archivos]   Buscar: [________] [Reindexar] │
├───────────────────────┬──────────────────────────────────────────────┤
│ ▾ Separate Ways (2)   │ SX Separate Ways                ⚠ incompleto │
│     SX Separate Ways ⚠│ Origen: MontageBackup.X7A · User             │
│     SX-2 Separate…   ⚠│ Waveforms                                    │
│ ▸ Jump (1)            │   ✖ Ranura 8 · nº 1 — falta                  │
│ …                     │     Buscar en: Bosendorfer.X7L, Olszak…      │
│ Otros en User: 641    │   (las de fábrica no se listan)              │
└───────────────────────┴──────────────────────────────────────────────┘
```

- Pestaña *Archivos*: tabla de archivos (nombre, tipo, versión, MB, sonidos, waveforms, error), lista de duplicados y tabla "Ranuras del respaldo" (ranura, librería identificada o "no identificada", waveforms, MB).
- *Reindexar*: llama a `preparar_indexacion`; si `mb_nube > 0`, pide confirmación ("Se descargarán N MB de OneDrive. ¿Continuar?") con un diálogo propio en HTML (no `alert/confirm`).
- La búsqueda espera 250 ms después de la última tecla antes de consultar.
- Textos en español; el sonido incompleto lleva ⚠ y color de aviso; el detalle se muestra al hacer clic.

- [ ] **Step 1: Pruebas que fallan** en `tests/test_ventana.py`:
  - `test_api_devuelve_error_en_vez_de_lanzar`: un `Api` con un `Catalogo` cuyo `detalle` lanza `ErrorFormato("x")` → `Api.detalle(1) == {"error": "x"}`.
  - `test_ui_incluida_en_el_paquete`: `importlib.resources.files("montage_sonidos") / "ui" / "index.html"` existe y referencia `app.js` y `estilos.css`.
  - `test_cli_indexar`: con config sintética en `tmp_path` (`MONTAGE_SONIDOS_CONFIG` como variable de entorno que apunta a la config), `main(["indexar", "--si"]) == 0` y la salida contiene `"nuevos"`.
- [ ] **Step 2:** ejecutar → fallan. **Step 3:** implementar; `cargar_config` respeta `MONTAGE_SONIDOS_CONFIG`. **Step 4:** ejecutar → PASAN.
- [ ] **Step 5: Verificación manual** con la skill `run`: `pip install -e .`, `montage-sonidos indexar --si` sobre la colección real y luego `montage-sonidos ventana`. Comprobar en la ventana real: el tema "Separate Ways" muestra ⚠; el detalle de "SX Separate Ways" dice Ranura 8 · nº 1 — falta, con candidatos; la pestaña Archivos muestra la ranura 1 = MONTAGE_Expanded y la ranura 5 = KApro CS80; buscar "cfx" encuentra "WO CFX Grand Piano". Tomar captura.
- [ ] **Step 6: Commit** `"Ventana del catálogo"`.
