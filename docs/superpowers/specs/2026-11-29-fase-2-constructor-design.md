# Fase 2 — Constructor de librería: diseño

Parte del diseño general `2026-11-28-montage-sonidos-design.md` (§7.2, fase 2). Se apoya en la
fase 0 (lectura/escritura YSFC, `construir_libreria` de un solo origen) y la fase 1 (índice SQLite,
ventana pywebview).

## 1. Intención

Armar un `.X7L` propio eligiendo sonidos de cualquier archivo, viendo cuánto ocupa mientras se
arma, y generarlo listo para cargar en el MONTAGE 7 (fw 3.51), sin sonidos mudos.

**Por qué:** las librerías son "todo o nada"; la colección (~2,2 GB) no cabe en la flash
(~1,75 GB); y un sonido cargado sin su waveform queda mudo.

## 2. Metas, no-metas, anti-metas

**Metas**
- A. Mezclar en una librería sonidos de varias `.X7L` (librerías compradas).
- B. Incluir los sonidos propios (prefijo SX) del respaldo `.X7A`: las waveforms que usan desde
  ranuras de librería se copian **desde el mismo respaldo** (trae las muestras de cada ranura) y
  pasan a ser propias de la librería nueva (librería autosuficiente).
- Medidor de tamaño, y aviso de si cabe junto a las librerías cargadas hoy (último respaldo).

**No-metas (esta fase)**
- Editar sonidos, renombrarlos o cambiar su orden más allá del orden de selección.
- Abrir un `.X7L` existente y quitarle/agregarle sonidos (fase 3).
- MIDI / leer el teclado en vivo.
- Live Sets / favoritos (se omiten, como en la fase 0).

**Anti-metas (fallaría aunque "funcione")**
- Un archivo generado que carga pero con algún sonido mudo o con un arpegio/motion sequence
  equivocado.
- Escribir sobre un archivo original o sobre un archivo de salida sin confirmación.
- Que el panel deje agregar algo que después no se puede generar, sin decir por qué en el momento.

## 3. Restricciones

- Formato de salida: el que usa hoy el teclado, **YSFC 4.0.5** (firmware 3.51).
- Toda escritura a archivo nuevo, vía temporal + verificación + `os.replace` (como en la fase 0).
- El constructor relee lo generado y comprueba que toda referencia (waveform, arpegio, motion
  sequence, curva) resuelve dentro del archivo o es de fábrica.
- Todo lo visible en español.
- Capacidad de la flash de librerías: 1,75 GB (dato del diseño general; el constructor confirma el
  valor exacto en bytes y los límites de sonidos/waveforms por librería contra el manual).

## 4. Hallazgos de formato (recon 2026-11-29, a confirmar en el plan)

- **Referencia a waveform dentro de un elemento:** `u16 LE número` en +0x10 del elemento y un byte
  de banco unos bytes después (0 = fábrica, 1 = el propio archivo, 2–9 = ranura 1–8). Visto en
  librería (`… 01 00 00 00 00 92 01 01`) y en el respaldo (`… 0a 00 00 00 00 95 01 02` = ranura 1).
- **Elementos:** 8 por parte AWM. Paso 0x96 en 4.0.1–4.0.4 (primer elemento en 0x6B4 en sonidos de
  1 parte, 6634 bytes); paso 0x99 en 4.0.5 (6746 bytes; número en 0x71F, 0x7B8, …).
- **Partes:** sección común del sonido, luego una cabecera de 0x2F6 bytes por parte (contienen los
  nombres "Assign 1…8"), luego los datos por parte. Partes de batería (73 teclas) y FM-X tienen otra
  disposición.
- **Versiones en la colección:** 4.0.1 (Bosendorfer), 4.0.2, 4.0.3, 4.0.4 (KApro CS80) y 4.0.5
  (respaldo y User del teclado). La carga DPFM cambia de tamaño entre 4.0.4 y 4.0.5 (+112 bytes en
  sonidos de 1 parte).
- **Pares de control gratuitos:** el respaldo contiene, ya convertidas por el teclado a 4.0.5, las
  librerías cargadas en sus ranuras (ranura 1 = MONTAGE_Expanded, ranura 5 = KApro CS80), cuyas
  `.X7L` originales en formato viejo están en el PC.
- **El respaldo trae las muestras de las ranuras:** DWIM de `MontageBackup.X7A` = 855 MB (banco 2:
  169 MB, banco 6: 470 MB, banco 7: 209 MB, banco 8: 2,3 MB). Los sonidos SX pueden llevarse sus
  waveforms de ranura —incluidas las ranuras 6 y 7, sin copia en el PC— sin conversión de formato
  (todo es 4.0.5). Solo falta lo que el respaldo no trae (banco 9 = ranura 8).
- **Otras dependencias:** arpegios de usuario (Expanded 30, Oriental 15, Bosendorfer 1), motion
  sequences (CS80 16, respaldo 16) y curvas (CS80 2, respaldo 3). Al mezclar chocan igual que las
  waveforms.

## 5. Enfoques considerados

1. **Panel "Mi librería" en la ventana (elegido por el usuario).** Botón **+** en Catálogo y Mis
   sonidos; un panel lateral junta la selección, muestra tamaño y genera. Rápido cuando los sonidos
   están repartidos en muchas librerías.
2. **Pestaña "Constructor" con casillas por archivo.** Como las herramientas actuales; lento con
   sonidos repartidos. Descartado.

Orden acordado: primero A (librerías `.X7L`), luego B (sonidos SX del respaldo) dentro de la misma
fase.

## 6. Diseño

### 6.1 Panel "Mi librería"
```
┌ Catálogo ──────────────────────┐ ┌ Mi librería: "Sergio Pianos" ───────┐
│ CFX Concert        [+]         │ │ CFX Concert     (Bosendorfer)  ✕    │
│ Olszak Pad 2       [+]         │ │ Olszak Pad 2    (Olszak)       ✕    │
│ Mark V Tremolo     [+]         │ │ ─────────────────────────────────── │
└────────────────────────────────┘ │ 2 sonidos · 9 waveforms · 312 MB    │
                                   │ ▓▓▓░░░░░░░░░  18% de 1,75 GB        │
                                   │ Libre hoy según tu respaldo: 410 MB │
                                   │ [Generar .X7L]                      │
                                   └─────────────────────────────────────┘
```
- **+** en cada sonido de Catálogo y Mis sonidos. Si un sonido no se puede incluir, el **+** queda
  desactivado con el motivo al pasar el mouse (p. ej. "le falta una waveform de la ranura 6, que no
  está en tus carpetas").
- Sonidos de una `.X7L` que apuntan a otra ranura (p. ej. 8 de Bosendorfer, banco 2) y sonidos del
  respaldo cuya ranura no viene en el respaldo no se pueden incluir: **+** desactivado con motivo.
- **✕** quita un sonido. Nombre editable (es el nombre del archivo).
- **Tamaño:** suma de waveforms únicas (una waveform compartida por dos sonidos cuenta una vez;
  dos archivos con el mismo contenido cuentan como uno). Sonidos solo de fábrica suman 0.
- **Medidor:** porcentaje de la capacidad total y "libre hoy" = capacidad − librerías cargadas en
  el último respaldo.
- **Generar:** escribe en la carpeta de salida configurada; si el archivo existe, pide confirmación
  con el diálogo propio. Al terminar muestra el informe (sonidos, waveforms, tamaño, omitidos y por
  qué) y la ruta.
- La selección se guarda sola en disco y sobrevive al cierre de la ventana (un borrador).

### 6.2 Constructor multi-origen (núcleo, sin interfaz)
1. Junta las dependencias de cada sonido: waveforms del propio archivo (banco 1), de ranuras (banco
   2–9, solo B: se copian desde el mismo respaldo), arpegios, motion sequences y curvas de usuario.
2. Asigna números nuevos 1…N sin choques; deduplica por (archivo de origen o contenido igual, nº).
3. Convierte cada sonido al formato 4.0.5 si viene de uno anterior.
4. Reescribe en cada sonido: lista del índice (cola EPFM) y, en la carga DPFM, número y banco de
   cada elemento (banco → 1). Arpegios y curvas de usuario (incluidos los de ranura de un respaldo)
   se referencian también con (banco, nº): se copian solo los usados, numerados desde 0 en el banco
   1, y se reescriben las referencias (cambio del 2026-11-29, tras el hito 3: copiar el bloque entero
   dejaba referencias a "ranura N" que en una librería apuntan a otra cosa). Si un sonido usa uno que
   no está en su archivo, es un motivo. Las motion sequences se siguen copiando enteras, de un solo
   origen: no se halló cómo las referencia una Performance.
5. Copia las waveforms (EWFM/DWFM, EWIM/DWIM) y demás dependencias con sus números nuevos.
6. Escribe a temporal, relee y verifica (§3), reemplaza.

### 6.3 Seguridad y verificación
- **Prueba de conversión:** convertir a 4.0.5 los sonidos de MONTAGE_Expanded y KApro CS80 debe
  reproducir byte a byte (salvo diferencias explicadas) las versiones que el teclado guardó en el
  respaldo. Si no se logra, la mezcla de sonidos de formato viejo con sonidos 4.0.5 se bloquea en el
  panel con su motivo, y A se genera en el formato de sus orígenes cuando todos comparten familia.
- **Prueba de ubicación:** el localizador de elementos se valida en toda la colección: para cada
  sonido, las referencias encontradas en la carga DPFM deben coincidir con su lista del índice.
  Sonidos cuyo tipo de parte no se logre ubicar se marcan "no se puede mezclar todavía".
- **Hitos en el teclado:** (1) librería mezclada de 2 `.X7L` → carga y todo suena; (2) incluye un
  sonido con arpegio de usuario → el arpegio es el correcto; (3) librería de sonidos SX del respaldo
  → suenan sin la librería original cargada.

## 7. Decisiones tomadas por Claude (corregibles)
- Formato de salida 4.0.5, porque es el del teclado hoy y permite juntar A y B.
- Arpegios, motion sequences y curvas de usuario entran en el alcance: sin ellos la mezcla puede
  romper sonidos en silencio (anti-meta).
- Un solo borrador guardado, no varias librerías en paralelo.
- Deduplicación de waveforms por origen + número, tratando archivos de contenido idéntico como uno.
- Sin archivos de control grabados en el teclado salvo que el análisis de la colección no alcance.

## 8. Lo que queda al constructor
- Ubicación exacta del byte de banco, de las referencias a arpegio/motion sequence/curva y de los
  elementos en partes de batería, FM-X y sonidos de varias partes.
- Las diferencias 4.0.4 → 4.0.5 en cargas DPFM y en entradas EWFM/EWIM.
- Límites de la librería (sonidos y waveforms máximos) y capacidad exacta.
- Detalles del panel (orden de la lista, atajos, estilo), siguiendo la ventana actual.
