# Montage Sonidos — Diseño

Fecha: 2026-11-28
Estado: borrador para aprobación

## 1. Intención y porqué

El usuario tiene un Yamaha MONTAGE 7 (primera generación) y una colección grande de sonidos en
`C:\Users\sergi\OneDrive\Keyboard & Racks\Montage 7\` (17 librerías `.X7L` ≈ 2,2 GB, 6 `.X7U`,
24 `.X7B`, 3 `.X7A`). Hoy usa las herramientas de John Melas (Total Librarian, Performance Editor,
Waveform Editor) y Yamaha MONTAGE Connect, y la gestión de sonidos le resulta engorrosa.

Dos dolores concretos:

1. **Sonidos que no suenan.** Una Performance guarda solo *referencias* a sus waveforms. Ha
   cargado sonidos cuya waveform no quedó cargada en el teclado, y la parte queda muda sin aviso.
2. **Librerías "todo o nada".** De una librería normalmente quiere unos pocos sonidos, pero hay
   que cargarla entera. La colección completa no cabe en la flash del Montage (≈1,75 GB, máx.
   8 librerías), así que elegir qué cargar es un problema real.

Lo que quiere: una gestión de sonidos **con sus waveforms siempre conectadas**, donde pueda
elegir sonidos individuales de cualquier librería y generar **su propia librería**, y también
agregar y quitar sonidos uno a uno.

## 2. Objetivos

- **Catálogo:** indexar todos sus archivos del Montage y mostrar cada Performance con su árbol de
  dependencias: Performance → Partes → Elementos/operadores → Waveform (y demás recursos de
  usuario, ver §5.2), indicando dónde vive cada una: Preset (de fábrica), User, o qué librería.
- **Diagnóstico:** marcar con claridad cualquier Performance con una dependencia que no está
  incluida en el mismo archivo ni es de fábrica ("este sonido no va a sonar completo").
- **Constructor de librería:** seleccionar Performances de varias fuentes y generar un `.X7L`
  nuevo que contenga esas Performances y **exactamente** las waveforms de usuario/librería que
  usan (sin duplicados, sin las de fábrica). Medidor de tamaño en vivo (MB) durante la selección.
- **Edición individual:** abrir un `.X7L` (o `.X7U`) existente y agregar o quitar Performances una
  a una. Al quitar, una waveform solo se elimina si ningún otro sonido del archivo la usa. Al
  agregar, se arrastran sus dependencias.
- **Organización:** dos vistas:
  - *Mis sonidos*: los editados por el usuario, que nombra con grupo + tema; agrupados por
    artista/tema deducidos del nombre. Criterio (decisión del diseñador, revisable): entra todo
    sonido que esté en archivos de usuario (`.X7U`, `.X7A`, `.X7B`) y todo sonido de cualquier
    origen cuyo nombre siga el patrón grupo + tema.
  - *Catálogo*: fábrica y librerías compradas, por categoría Yamaha y por librería de origen.
- Todo lo visible, en español.

## 3. No objetivos (por ahora)

- Comunicación MIDI con el teclado (ni leer ni escribir). Queda para una etapa posterior; la
  primera tarea de esa etapa sería solo *leer* qué tiene cargado el teclado y avisar faltantes.
- Edición de parámetros de sonido (lo que hace el Performance Editor de Melas).
- Edición de muestras/waveforms (lo que hace el Waveform Editor de Melas).
- MODX, MONTAGE M y archivos `.X8*`. Solo MONTAGE (1ª gen.) y archivos `.X7*`.
- Leer formatos propietarios de Melas (`.plibmg`, `.allmg`).
- Copiar o descompilar código de los programas de Melas o Yamaha. El formato se deduce
  estudiando los archivos del propio usuario y la documentación pública de Yamaha.

## 4. Anti-objetivos (sería un fracaso aunque "funcione")

- Generar un archivo que el Montage cargue pero con sonidos mudos o waveforms equivocadas sin
  que la herramienta lo haya advertido.
- Generar un archivo que cuelgue o corrompa la memoria del teclado.
- Modificar o sobrescribir cualquier archivo original del usuario. Siempre se escribe un archivo
  nuevo; nunca se edita en sitio.
- Obligar a tener el teclado conectado para usar la herramienta.
- Copiar waveforms de fábrica dentro de una librería (desperdicia espacio).

## 5. Restricciones y hechos del dominio

### 5.1 Formatos
- `.X7L` (Library), `.X7U` (User), `.X7A` (Backup completo) son formatos binarios propietarios
  no documentados por Yamaha. **Hay que hacer ingeniería inversa** sobre los archivos del usuario.
- Yamaha sí publica el *MONTAGE Data List* (estructura de parámetros y bulk dumps MIDI); sirve
  como referencia para interpretar los bloques de Performance, aunque no describe el contenedor.
- Melas demuestra que leer y escribir estos formatos es factible.
- Observación: varios `.X7U` pesan exactamente lo mismo que su `.X7L` (CS80, Expanded, PSC);
  probablemente son copias renombradas. La herramienta debe identificar el tipo real por el
  contenido, no por la extensión.
- Los `.X7B` de `BKP\` (~80 KB, canciones 2017–2018) deben investigarse en la fase 0 para saber
  qué contienen; previsiblemente no traen muestras.

### 5.2 Dependencias de una Performance
La waveform es la dependencia principal, pero una Performance también puede usar recursos de
usuario que deben arrastrarse igual: arpegios de usuario, curvas de usuario, micro-afinaciones
de usuario, motion sequences / patrones de usuario y similares (lista exacta a confirmar en la
fase 0). El modelo de dependencias debe ser genérico (tipo de recurso + origen + id), no
exclusivo de waveforms.

### 5.3 Teclado
- Capacidad de flash de usuario ≈1,75 GB, máximo 8 librerías cargadas. El medidor de tamaño debe
  usar el tamaño que ocupará en el teclado (aproximar con el tamaño de las muestras si no se
  puede saber exacto, y decirlo).
- Límites por librería (número de Performances, waveforms, etc.): confirmar en la fase 0 y
  validarlos antes de escribir.

### 5.4 Firmware
- El teclado tiene **firmware 3.51** (la última versión del MONTAGE de 1ª gen., así que no se
  esperan cambios). Los archivos que se escriben deben corresponder a la versión de formato de
  3.51. Los archivos de origen se guardaron entre 2017 y 2018 con firmwares anteriores, y el
  lector debe aceptarlos (o decir con claridad cuáles no entiende).
- El catálogo de waveforms de fábrica se toma del Data List correspondiente a 3.5x.

### 5.5 Resolución de referencias a librerías
- Es probable que una Performance de usuario referencie las waveforms de una librería por
  *ranura* ("Library 3") y no por un identificador de la librería. Hay que confirmarlo en la fase 0.
- Si es así, la fuente de verdad sobre qué había en cada ranura es un `.X7A` reciente. Antes de
  la fase 0, el usuario genera un respaldo `.X7A` actual del teclado (los que existen son de 2018).
- Para archivos antiguos (`.X7U`, `.X7B` de 2017–2018) cuyo estado de ranuras no se conoce, la
  herramienta propone la librería de origen más probable (comparando nombres y tamaños de
  waveforms) y **pide confirmación al usuario**. Nunca resuelve en silencio una referencia dudosa.

### 5.6 Entorno
- Windows 11, Python 3.12 instalado. Archivos en OneDrive (pueden estar "solo en la nube";
  leerlos fuerza su descarga, así que conviene avisar del tamaño antes de indexar).

## 6. Enfoques considerados

| Enfoque | Ventajas | Inconvenientes |
|---|---|---|
| **A. Motor Python + interfaz web local en ventana propia** (elegido) | Python es lo más ágil para ingeniería inversa de binarios; el usuario ya usa Python; UI web cómoda para listas grandes y filtros | Ejecutable más pesado, arranque algo más lento |
| B. Tauri (Rust + web), como su Calendario Lateral | `.exe` liviano y rápido; stack conocido | Iterar sobre un formato desconocido en Rust es lento; probablemente obligaría a investigar en Python y reescribir |
| C. Python + Qt (PySide6) | Un solo lenguaje, ventana nativa | UI más anticuada y más costosa de hacer cómoda |

Descartado: app puramente en navegador (archivos de 400–600 MB, escritura incómoda).

**Elegido: A**, porque el grueso del riesgo y del trabajo está en descifrar el formato.

## 7. Diseño

### 7.1 Componentes
1. **Lector/escritor de formatos (`formato`)**: parsea `.X7L/.X7U/.X7A/.X7B` a un modelo en memoria
   y serializa `.X7L/.X7U` nuevos. Sin dependencias de UI. Es el corazón y lleva la mayor parte
   de las pruebas.
2. **Modelo de dominio**: Performance, Parte, Elemento, Recurso (waveform, arpegio, curva…),
   con referencias `(tipo, origen, id)`. Incluye el catálogo de waveforms de fábrica (nombres y
   números) para resolver referencias Preset.
3. **Índice/catálogo**: recorre las carpetas del usuario, extrae metadatos (sin cargar las
   muestras en memoria) y los guarda en un índice local para no releer archivos de cientos de MB
   en cada arranque.
4. **Resolvedor de dependencias**: dado un conjunto de Performances, calcula el cierre de
   dependencias, detecta faltantes y estima el tamaño.
5. **Constructor**: arma el `.X7L` nuevo, renumera referencias internas para que apunten a los
   recursos dentro del archivo nuevo, valida límites y escribe a un archivo nuevo.
6. **Interfaz**: ventana local con las vistas *Mis sonidos*, *Catálogo*, *Mi librería* (en
   construcción, con medidor de MB) y el detalle de dependencias de cada sonido.

### 7.2 Fases
- **Fase 0 — Formato y prueba en el teclado (bloqueante).** Descifrar el contenedor `.X7L` y la
  forma en que una Performance referencia sus waveforms. Hito: generar un `.X7L` con 2–3
  Performances sacadas de una librería existente (al menos una con waveforms propias), que el
  usuario cargue en su Montage y **suene igual que el original**. Antes de la prueba, el usuario
  hace un respaldo completo del teclado. Si este hito no se logra, se para y se replantea.
  El usuario está junto al teclado todo el día, así que la fase 0 puede ser muy iterativa:
  pruebas pequeñas y frecuentes, y archivos de control creados en el teclado a pedido (por
  ejemplo, la misma Performance guardada con un solo cambio) para comparar byte a byte.
- **Fase 1 — Catálogo y diagnóstico (solo lectura).** Indexar la colección, vistas, árbol de
  dependencias, avisos de faltantes, detección de archivos duplicados.
- **Fase 2 — Constructor de librería.** Selección multi-origen, medidor de tamaño, generación del
  `.X7L`.
- **Fase 3 — Edición individual.** Abrir un `.X7L`/`.X7U`, agregar o quitar Performances con
  manejo correcto de dependencias, guardar como archivo nuevo.
- **Etapa futura (fuera de este diseño):** MIDI para leer el estado del teclado.

### 7.3 Seguridad de datos
- Los archivos originales se abren solo en lectura.
- Toda escritura va a un archivo nuevo; si el nombre existe, se pide confirmación o se usa otro.
- Antes de escribir, el constructor relee lo que generó y verifica que cada referencia resuelve.

## 8. Decisiones que quedan al constructor
- Estructura del proyecto, librerías concretas (p. ej. pywebview vs. servidor local + navegador,
  framework de UI), formato del índice (p. ej. SQLite).
- Cómo deducir artista/tema del nombre del sonido (separadores, etc.) y qué hacer con nombres
  que no siguen el patrón.
- Empaquetado como `.exe` (puede esperar al final de la fase 2).
- Metodología de ingeniería inversa (comparar archivos, hexdumps, archivos de prueba hechos en
  el teclado con cambios mínimos).
