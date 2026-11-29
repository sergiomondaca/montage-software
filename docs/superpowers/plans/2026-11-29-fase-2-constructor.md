# Fase 2 — Constructor de librería: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generar un `.X7L` que mezcla sonidos de varias librerías y del respaldo, renumerando sus waveforms, armado desde un panel "Mi librería" en la ventana.

**Architecture:** Tres módulos de formato nuevos (`dpfm.py` ubica y reescribe referencias dentro de la carga de una Performance; `conversion.py` lleva cargas y entradas de 4.0.1–4.0.4 a 4.0.5; `mezcla.py` construye el archivo multi-origen reutilizando la escritura de `constructor.py`). Encima, `borrador.py` guarda la selección y `consultas.Catalogo` expone su estado a la ventana; la página suma una tercera columna.

**Tech Stack:** Python 3 (stdlib + pywebview), SQLite, HTML/JS/CSS sin compilación, pytest.

**Spec:** `docs/superpowers/specs/2026-11-29-fase-2-constructor-design.md` (y el diseño general `2026-11-28-montage-sonidos-design.md`).

## Global Constraints

- Todo lo visible (mensajes, avisos, interfaz, commits) en español.
- Los originales se abren solo en lectura; toda escritura va a temporal → verificación → `os.replace`; si el destino existe se pide confirmación.
- Antes de reemplazar, se relee lo generado y cada referencia (waveform; arpegio/motion sequence/curva vía bloque copiado) debe resolver dentro del archivo o ser de fábrica (banco 0).
- Salida: misma versión que los orígenes si todos comparten versión; si no, 4.0.5 (formato del teclado con fw 3.51) con conversión validada.
- Capacidad de librerías: 1,75 GB (`CAPACIDAD = 1_750 * 2**20`, a confirmar contra el manual y anotar).
- Waveform referenciada por `(banco, nº)`: 0 = fábrica, 1 = el propio archivo, 2–9 = ranura 1–8.
- Pruebas con archivos reales usan `archivo_real()` / `COLECCION` y se saltan si el archivo no está.

## Review Focus

1. Sonido de varias partes o de batería cuyo diseño de carga no se reconoce → no debe mezclarse a ciegas: `NoSoportado`, y el panel lo dice al agregarlo.
2. Dos sonidos que comparten waveform, o el mismo sonido tomado de `X.X7L` y de su copia idéntica `X.X7U` → la waveform se copia una sola vez y el tamaño la cuenta una vez.
3. Dos orígenes con arpegios (o motion sequences, o curvas) de usuario en la misma librería → no generar; motivo que nombre ambos archivos.
4. Reindexar con el borrador abierto (ids de Performance cambian, un archivo desaparece) → el borrador sigue apuntando a ruta + índice + nombre; lo que ya no existe se muestra como tal, no rompe la ventana.
5. Generar sobre un nombre que ya existe, o con la ventana cerrándose a mitad → el destino previo queda intacto.

---

### Task 1: Ubicar y reescribir referencias a waveform dentro de la carga DPFM

**Files:**
- Create: `src/montage_sonidos/dpfm.py`
- Create: `tests/test_dpfm.py`
- Modify: `docs/formato/referencias.md` (sección DPFM: completar lo descubierto)

**Interfaces:**
- Produces:
  - `class NoSoportado(ErrorFormato)` — diseño de carga no reconocido.
  - `@dataclass RefEnCarga(offset_numero: int, offset_banco: int, banco: int, numero: int)`
  - `ubicar_referencias(carga: bytes, version: str) -> list[RefEnCarga]` — una por elemento cuyo banco ≥ 1 (las de fábrica no se listan).
  - `reescribir_referencias(carga: bytes, version: str, mapa: dict[tuple[int, int], tuple[int, int]]) -> bytes` — cambia (banco, nº) según `mapa`; lo que no está en `mapa` queda igual.

Hechos de partida (recon, spec §4): número `u16 LE` en +0x10 del elemento y banco en número + 7; Performances de 1 parte: 4.0.1–4.0.4 carga 6634 bytes, elementos desde 0x6B4 cada 0x96; 4.0.5 carga 6746 bytes, primer número en 0x71F, elementos cada 0x99; cabeceras de parte de 0x2F6 bytes contiguas tras la sección común. Partes de batería y FM-X: por descubrir con los análisis de `scratchpad` como punto de partida.

- [ ] **Step 1: Pruebas sintéticas**

```python
def test_ubica_elementos_de_una_parte_403():
    carga = bytearray(6634)
    for k, (banco, n) in enumerate([(1, 3), (1, 7), (0, 2085)]):
        o = 0x6B4 + k * 0x96 + 0x10
        struct.pack_into("<H", carga, o, n); carga[o + 7] = banco
    refs = ubicar_referencias(bytes(carga), "4.0.3")
    assert [(r.banco, r.numero) for r in refs] == [(1, 3), (1, 7)]

def test_ubica_elementos_de_una_parte_405():   # igual, 6746 bytes, base 0x71F, paso 0x99
def test_reescribe_solo_lo_del_mapa():
    nueva = reescribir_referencias(carga, "4.0.3", {(1, 7): (1, 2)})
    assert [(r.banco, r.numero) for r in ubicar_referencias(nueva, "4.0.3")] == [(1, 3), (1, 2)]
    assert len(nueva) == len(carga)
def test_tamano_desconocido_es_no_soportado():
    with pytest.raises(NoSoportado): ubicar_referencias(bytes(7000), "4.0.3")
```

- [ ] **Step 2:** `pytest tests/test_dpfm.py -v` → FAIL (módulo no existe).
- [ ] **Step 3:** Implementar los diseños de 1 parte.
- [ ] **Step 4:** `pytest tests/test_dpfm.py -v` → PASS.
- [ ] **Step 5: Prueba contra toda la colección**

```python
def test_coincide_con_el_indice_en_la_coleccion():
    # para cada .X7L/.X7U/.X7A local (no solo en la nube) y cada Performance:
    #   si ubicar_referencias no lanza NoSoportado, el conjunto {(banco, nº)} encontrado
    #   debe ser igual al de referencias_waveform(entrada).
    # Al final: cero discrepancias; imprime cuántas quedaron NoSoportado por tamaño de carga.
    # Además: ninguna carga de 6634 o 6746 bytes puede quedar NoSoportado.
```
Correr: `pytest tests/test_dpfm.py -v -s` → PASS, con el resumen de no soportados.

- [ ] **Step 6: Ampliar a varias partes, batería y FM-X** — investigar (cabeceras de parte de 0x2F6, tipo de parte en la sección común) y agregar diseños hasta que la prueba del Step 5 los cubra sin discrepancias. Cada diseño nuevo lleva una prueba sintética. Lo que no se logre queda `NoSoportado` y se anota en `docs/formato/referencias.md` con su conteo. Expected final: cero discrepancias; anotada la cobertura (sonidos soportados / total con referencias).
- [ ] **Step 7: Commit** — `git commit -m "Ubica y reescribe referencias a waveform dentro de las Performances"`

### Task 2: Conversión de 4.0.1–4.0.4 a 4.0.5

**Files:**
- Create: `src/montage_sonidos/conversion.py`
- Create: `tests/test_conversion.py`
- Modify: `docs/formato/ysfc.md` (diferencias entre versiones)

**Interfaces:**
- Consumes: `NoSoportado` (Task 1).
- Produces:
  - `VERSION_TECLADO = "4.0.5"`
  - `convertir_carga(tipo: str, carga: bytes, version: str) -> bytes` — tipo `"PFM"`, `"WFM"`, `"WIM"`; para 4.0.5 devuelve la carga igual; lanza `NoSoportado` si no sabe convertir.
  - `convertir_campos(campos: bytes, version: str) -> bytes` — parte fija de `Entr` sin `tam`/`offset` (10 bytes antes de 4.0.4, 14 desde 4.0.4) llevada a 4.0.5.

Pares de control: en `salida/MontageBackup.X7A` los grupos de Performance `0x3F3`/`0x3F4` y los bancos 2 y 6 de waveforms son MONTAGE_Expanded (4.0.2) y KApro CS80 (4.0.4) ya convertidos por el teclado. Emparejar por nombre.

- [ ] **Step 1: Prueba con pares reales**

```python
def test_reproduce_la_conversion_del_teclado_pfm():
    # Para cada Performance de MONTAGE_Expanded.X7L y KApro CS80.X7L con par (mismo nombre) en el respaldo:
    #   convertir_carga("PFM", original, version_original) == carga_del_respaldo,
    #   salvo los bytes de referencia a waveform (banco 1 en la .X7L vs banco de ranura en el respaldo),
    #   que se comparan tras normalizar con ubicar_referencias.
def test_reproduce_la_conversion_del_teclado_waveforms():  # idem EWFM/DWFM, campos de Entr y EWIM
def test_405_queda_igual():
def test_version_desconocida_es_no_soportado():
```
- [ ] **Step 2:** `pytest tests/test_conversion.py -v` → FAIL.
- [ ] **Step 3:** Investigar las diferencias (diff byte a byte de los pares; cargas de 1 parte crecen 112 bytes) e implementar.
- [ ] **Step 4:** `pytest tests/test_conversion.py -v` → PASS. Si alguna diferencia no se logra explicar para un tipo o versión, ese caso lanza `NoSoportado` y la prueba se limita a lo soportado; anotar en `docs/formato/ysfc.md` y en el ledger (la mezcla entre versiones de ese caso queda bloqueada con motivo, spec §6.3).
- [ ] **Step 5: Commit** — `git commit -m "Conversión de Performances y waveforms al formato 4.0.5"`

### Task 3: Constructor multi-origen

**Files:**
- Create: `src/montage_sonidos/mezcla.py`
- Create: `tests/test_mezcla.py`
- Modify: `src/montage_sonidos/constructor.py` (solo si hace falta exponer `_par`, `_escribir`, `_registro_entr`; mismos nombres)
- Modify: `src/montage_sonidos/cli.py` (comando `mezclar`)
- Modify: `tests/conftest.py` (variante de `libreria()` que acepte cargas DPFM reales y versión)

**Interfaces:**
- Consumes: Task 1 (`ubicar_referencias`, `reescribir_referencias`, `NoSoportado`), Task 2 (`convertir_carga`, `convertir_campos`, `VERSION_TECLADO`), `constructor._par/_escribir`, `waveforms.waveforms`, `ysfc.abrir_ysfc/abrir_indices`.
- Produces:
  - `@dataclass Seleccion(ruta: Path, indice: int)`
  - `class ErrorMezcla(Exception)` — mensaje en español, listo para mostrar.
  - `revisar(selecciones: list[Seleccion]) -> list[str]` — motivos por los que no se puede generar (vacía = se puede). Barato: no lee muestras.
  - `construir_mezcla(selecciones: list[Seleccion], destino: Path, sobrescribir: bool = False) -> InformeConstruccion` (el de `constructor.py`).
  - CLI: `montage-sonidos mezclar DESTINO ORIGEN:i,j [ORIGEN:k ...] [--sobrescribir]`.

Reglas (spec §6.2):
- Versión de salida: la común si todas las fuentes comparten versión; si no, `VERSION_TECLADO` con conversión.
- Dependencia `(banco, nº)` de un sonido: banco 0 → nada; 1 → del mismo archivo; 2–9 → del mismo archivo solo si es `.X7A` y trae ese banco con muestras; si no, motivo "le falta la waveform ranura R nº N".
- Clave de deduplicación: `(huella del origen, banco, nº)`; la huella es la de `indice._huella` (archivos de contenido idéntico → misma clave).
- Números nuevos 1…N en orden de primera aparición; todas pasan a banco 1. Ids de waveform `(1 << 16) | n` en EWFM y EWIM.
- Ids de Performance `0x3F1000 + k` (grupo librería), en el orden de la selección.
- En cada sonido: cola EPFM reescrita con los pares nuevos (mismo orden); carga DPFM convertida si corresponde y reescrita con `reescribir_referencias` cuando el mapa cambia algo; si eso lanza `NoSoportado` → motivo "«nombre»: este tipo de sonido aún no se puede mezclar".
- ARP, MSQ, CRV: por cada tipo, a lo sumo un origen de la selección con entradas; su bloque se copia entero (números intactos). Dos orígenes con el mismo tipo → motivo que nombra ambos archivos. SYS: del primer origen. LST, FVT, SNG, BLK, PAT, PCH: se omiten con aviso.
- Cabecera: la de un origen con la versión de salida; si ninguno la tiene, la del primero con la versión reescrita.
- Verificación al releer: nombres en orden; cada cola solo con banco 0/1 presentes; `ubicar_referencias` de cada carga coincide con su cola (si es soportada); tamaños de muestras iguales a los copiados.

- [ ] **Step 1: Pruebas**

```python
def test_mezcla_dos_librerias_renumera_sin_choques(tmp_path):
    # A: sonido "a" usa (1,1); B: sonido "b" usa (1,1) — distinta waveform.
    # Resultado: "a" → (1,1), "b" → (1,2); EWFM con ids 0x10001 y 0x10002; cargas DPFM reescritas.
def test_waveform_compartida_se_copia_una_vez(tmp_path):
def test_copia_identica_x7u_cuenta_como_mismo_origen(tmp_path):
def test_sonido_del_respaldo_lleva_su_waveform_de_ranura(tmp_path):
    # .X7A con sonido que usa (2,10) y banco 2 con muestras → salida: (1,1) con esas muestras.
def test_ranura_sin_muestras_es_motivo(tmp_path):
def test_dos_origenes_con_arpegios_es_motivo(tmp_path):
    assert "a.X7L" in m and "b.X7L" in m
def test_versiones_distintas_salen_en_405(tmp_path):
def test_destino_existente_no_se_toca_sin_sobrescribir(tmp_path):
def test_falla_de_verificacion_deja_destino_previo(tmp_path, monkeypatch):
def test_mezcla_real_cf_y_olszak(tmp_path):   # archivos reales, se salta si no están
```
- [ ] **Step 2:** `pytest tests/test_mezcla.py -v` → FAIL.
- [ ] **Step 3:** Implementar `mezcla.py` y el comando `mezclar`.
- [ ] **Step 4:** `pytest -q` → todo PASS (incluidas las 117 previas).
- [ ] **Step 5: Commit** — `git commit -m "Constructor de librerías con varios orígenes"`

### Task 4: Hitos en el teclado (parada para el usuario)

**Files:**
- Modify: `docs/formato/prueba-teclado.md` (resultados)

- [ ] **Step 1:** Generar con `montage-sonidos mezclar` en `salida/`:
  1. `hito1-mezcla.X7L`: 2 sonidos de `CF CP1 Montage.X7L` + 2 de `Olszak Pack.X7L` + 1 de `Chick's Mark V.X7L` (versiones distintas → 4.0.5, si la Task 2 lo permite; si no, solo los dos 4.0.3).
  2. `hito2-arpegio.X7L`: 1 sonido de `Oriental Inst&Perc.X7L` que use arpegio de usuario + 1 de `CF CP1`.
  3. `hito3-sx.X7L`: 3 sonidos SX del respaldo que usan ranuras (incluido uno de la ranura 5 o 6).
- [ ] **Step 2:** Parar y pedir al usuario que cargue cada archivo (en una ranura libre, sin las librerías originales cuando sea posible) y confirme: carga sin error, cada sonido suena, el arpegio es el correcto, tamaño mostrado por el teclado. Expected: los tres hitos OK. Si alguno falla: superpowers:systematic-debugging antes de seguir.
- [ ] **Step 3:** Anotar resultados y commit — `git commit -m "Resultados de los hitos de la fase 2 en el teclado"`

### Task 5: Borrador y consultas para el panel

**Files:**
- Create: `src/montage_sonidos/borrador.py`
- Create: `tests/test_borrador.py`
- Modify: `src/montage_sonidos/consultas.py`, `tests/test_consultas.py`

**Interfaces:**
- Consumes: `mezcla.Seleccion`, `mezcla.revisar`, `mezcla.construir_mezcla`, tablas del índice (`performances`, `archivos`, `waveforms`, `usos`), `Catalogo._ultimo_respaldo`.
- Produces:
  - `@dataclass ItemBorrador(ruta: str, indice: int, nombre: str)`; `@dataclass Borrador(nombre: str = "Mi librería", items: list[ItemBorrador])`.
  - `cargar_borrador(ruta: Path) -> Borrador`, `guardar_borrador(b: Borrador, ruta: Path) -> None` (JSON en `carpeta_datos() / "borrador.json"`; archivo corrupto → borrador vacío).
  - `CAPACIDAD: int` en `borrador.py`.
  - En `Catalogo`: `borrador() -> dict`, `agregar_al_borrador(performance_id: int) -> dict`, `quitar_del_borrador(posicion: int) -> dict`, `renombrar_borrador(nombre: str) -> dict`, `generar_borrador(sobrescribir: bool = False) -> dict`.
  - Dict de `borrador()`: `{"nombre", "sonidos": [{"posicion", "nombre", "archivo", "existe": bool}], "n_waveforms", "mb", "capacidad_mb", "libre_hoy_mb" (None sin respaldo), "motivos": [str], "puede_generar": bool}`.
  - `generar_borrador` devuelve `{"existe": True, "ruta"}` si el destino existe y no se pidió sobrescribir; si no, `{"ruta", "informe": {performances, waveforms, mb, avisos}}`.
  - Filas de `catalogo()` y `mis_sonidos()` ganan `"incluible": bool` y `"motivo": str | None` (desde `incompleto` y `usos`, sin abrir archivos).

Reglas: tamaño = suma de `waveforms.tam` únicos por `(huella, banco, nº)` de los items; libre hoy = `CAPACIDAD − Σ tam` de bancos 2–9 del último respaldo; `agregar_al_borrador` corre `mezcla.revisar` solo para ese sonido y, si hay motivo, no lo agrega y devuelve `{"error": motivo}`; un item cuyo `(ruta, indice, nombre)` ya no está en el índice queda con `existe: False` y entra en `motivos`. Destino: `config.carpetas[-1]` (carpeta de salida) `/ f"{nombre}.X7L"`, con el nombre saneado para Windows.

- [ ] **Step 1: Pruebas**

```python
def test_borrador_sobrevive_ida_y_vuelta(tmp_path):
def test_borrador_corrupto_es_vacio(tmp_path):
def test_tamano_cuenta_waveform_compartida_una_vez(cat):
def test_libre_hoy_resta_ranuras_del_respaldo(cat):
def test_no_agrega_incompleto_y_dice_por_que(cat):
def test_item_que_desaparece_tras_reindexar(cat, tmp_path):
def test_generar_pide_confirmacion_si_existe(cat, tmp_path):
def test_nombre_con_caracteres_invalidos_se_sanea(cat):
```
- [ ] **Step 2:** `pytest tests/test_borrador.py tests/test_consultas.py -v` → FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** `pytest -q` → PASS.
- [ ] **Step 5: Commit** — `git commit -m "Borrador de librería y su estado para la ventana"`

### Task 6: Panel "Mi librería" en la ventana

**Files:**
- Modify: `src/montage_sonidos/ventana.py` (métodos de `Api` que envuelven los de Task 5 con `_seguro`)
- Modify: `src/montage_sonidos/ui/index.html`, `ui/app.js`, `ui/estilos.css`
- Modify: `tests/test_ventana.py`

**Interfaces:**
- Consumes: métodos de `Catalogo` de la Task 5.
- Produces: `Api.borrador()`, `Api.agregar_al_borrador(pid)`, `Api.quitar_del_borrador(pos)`, `Api.renombrar_borrador(nombre)`, `Api.generar_borrador(sobrescribir=False)`.

Interfaz (spec §6.1): tercera columna "Mi librería" (oculta en la pestaña Archivos) con nombre editable, lista con ✕, resumen "N sonidos · W waveforms · X MB", barra de porcentaje de `capacidad_mb`, línea "Libre hoy según tu respaldo", motivos en color de aviso, botón Generar (desactivado si `!puede_generar`). Botón **+** en cada fila de Catálogo y Mis sonidos; desactivado con `title=motivo` si `!incluible`; el clic en **+** no abre el detalle. Generar: si responde `existe`, usar `preguntar()` y repetir con `sobrescribir=true`; al terminar, mostrar el informe en el área de detalle.

- [ ] **Step 1: Prueba de la Api** — `test_api_borrador_nunca_lanza` (cada método nuevo devuelve `{"error": …}` ante un `Catalogo` que lanza).
- [ ] **Step 2:** `pytest tests/test_ventana.py -v` → FAIL.
- [ ] **Step 3:** Implementar Api y página.
- [ ] **Step 4:** `pytest -q` → PASS. Abrir `montage-sonidos ventana`, tomar captura (sin clics sobre el escritorio del usuario) y comprobar con llamadas a `Catalogo` que agregar/quitar/generar responden como la página espera.
- [ ] **Step 5: Commit** — `git commit -m "Panel Mi librería en la ventana"`
- [ ] **Step 6:** Pedir al usuario que arme una librería desde el panel, la genere y la cargue en el teclado. Expected: suena todo; anotar en `docs/formato/prueba-teclado.md` y commit.
