# Fase 3 — Escuchar un sonido en el teclado

## Intención

Al recorrer el catálogo, el usuario quiere oír un sonido en el MONTAGE antes de incluirlo en una
librería, sin cargar archivos por pendrive. Como Soundmondo y Montage Total Librarian, la herramienta
envía el sonido por USB-MIDI al *edit buffer* del teclado: se toca de inmediato y no reemplaza nada
guardado mientras el usuario no pulse Store.

## Objetivos

- Botón **Escuchar en el teclado** en el detalle de cada sonido del catálogo y de Mis sonidos.
- Aviso antes de enviar cuando el sonido usa waveforms que no están en el teclado (según el último
  respaldo): "puede no sonar bien; carga la librería X". Pedido explícito del usuario.
- Indicador de conexión con el teclado (conectado / ocupado por otra aplicación / sin teclado).

## No objetivos

- Enviar waveforms (el MIDI del MONTAGE no lo permite; verificado: ni Soundmondo ni Montage Connect
  lo hacen).
- Guardar en el teclado (Store) o escribir en bancos User / librerías por MIDI.
- Editar parámetros del sonido.

## Anti-objetivos

- Cambiar o borrar algo guardado en el teclado sin que el usuario lo haga a mano.
- Enviar un sonido mal traducido sin saberlo: un envío solo se ofrece si la traducción de ese tipo de
  sonido está verificada contra datos reales.

## Restricciones

- Windows, sin dependencias nuevas (MIDI por winmm/ctypes, como en la prueba del 2026-12-04).
- Firmware 3.51; formato de archivo 4.0.5 como referencia (también 4.0.1–4.0.4 si la traducción lo
  cubre).
- El puerto MIDI no puede estar tomado por Soundmondo o Total Librarian: se detecta y se avisa.
- Todo en español.

## Lo que ya se sabe (docs/formato/midi.md)

- Petición del edit buffer: `F0 43 20 7F 1C 02 0E 25 00 F7`; respuesta: cabecera `0E 25 00`, bloques
  `00 7F 00`, `30–38 xx 00` (común y partes), `41/42 ep 00` (elementos), pie `0F 25 00`; suma de
  control verificada.
- Los datos MIDI son la lista de parámetros de Yamaha (7 bits por byte), distinta de la carga DPFM.

## Enfoques considerados

1. **Mapa de parámetros desde el Data List de Yamaha, verificado con pares reales** (elegido). El
   documento oficial da cada parámetro (dirección, tamaño, rango); se arma la traducción DPFM → MIDI y
   se valida contra pares "archivo ↔ dump del teclado" del mismo sonido. Lo más rápido y explicable.
2. **Aprender la traducción solo con pares, sin documento.** Funciona para lo que varía en los
   sonidos del usuario, pero los parámetros que nunca cambian quedan sin evidencia. Se usa como
   complemento del 1, no solo.
3. **Copiar la Performance desde el teclado y modificarla.** Descartado: necesita que el sonido ya
   esté en el teclado, que es justo lo que se quiere evitar.

## Diseño

1. **Recolección de pares** (herramienta de desarrollo, con permiso del usuario y el teclado libre):
   para cada sonido de User del respaldo, pedirlo al teclado y guardar el dump junto a su carga DPFM.
   Si el Data List permite pedir una Performance guardada por número sin seleccionarla, se usa eso;
   si no, se selecciona con Bank Select + Program Change y se pide el edit buffer (cambia el sonido
   seleccionado; nada se guarda). Los pares van a una carpeta de datos local, no al repositorio.
2. **Traductor** `dpfm_a_midi(carga, version) -> list[bytes]` (mensajes SysEx completos, con cabecera
   y pie), por bloques: común, cada parte, cada elemento/tecla de batería/operador FM.
3. **Verificación**: prueba que traduce todos los pares recolectados y exige igualdad byte a byte con
   el dump del teclado; los tipos de sonido que no pasen al 100 % quedan "no soportados" y la ventana
   no ofrece Escuchar para ellos (con el motivo).
4. **Waveforms**: en el envío, una waveform propia de la librería X (banco 1 en su archivo) se apunta
   a la ranura donde X está cargada según el último respaldo; si X no está cargada, aviso antes de
   enviar. Las de fábrica pasan tal cual. Igual para arpegios y curvas de usuario.
5. **Ventana**: botón en el detalle, indicador de conexión, mensajes de error en la barra de estado.
   El envío corre en un hilo; la ventana no se bloquea.

## Lo que decide el implementador

Organización interna del traductor, formato de almacenamiento de los pares, tiempos entre mensajes.

## Pendiente del usuario

- El **Data List del MONTAGE** en PDF (el sitio de Yamaha bloquea la descarga automática).
- Permiso para que, durante la recolección, la herramienta cambie el sonido seleccionado en el
  teclado (solo si el Data List no ofrece pedirlo sin seleccionarlo).
