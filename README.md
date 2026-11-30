# spotify-lcd-lyrics

Muestra la letra de lo que suena en Spotify, sincronizada en tiempo real, en un LCD 16x2 I2C conectado a un Arduino.

```
Spotify (escritorio) ──► lcd-lyrics (PC) ──► USB ──► Arduino ──► LCD 16x2
                              │
                              └─► lrclib.net (letras con tiempos)
```

- Se muestra **una línea de la letra a la vez**, repartida entre las dos filas (16 + 16 caracteres), cortada entre palabras y centrada. No hay scroll.
- Si una línea no cabe en la pantalla, se divide en varias pantallas que avanzan al ritmo de la canción.
- Con `--mode dos` se ve la forma anterior: la línea actual arriba y la siguiente abajo, con scroll.
- Los tiempos salen del propio Spotify. Si adelantas, retrocedes o pausas, la letra sigue la canción.
- **Karaoke (opcional, apagado de fábrica):** la palabra que se está cantando aparece subrayada. Se activa manteniendo pulsada la tecla 2 o desde el icono de la bandeja. Si LRCLIB tiene el tiempo de cada palabra, el subrayado va exacto; si no, se calcula repartiendo la línea.
- **Reloj:** con Spotify cerrado, el LCD muestra la hora y la fecha.
- Al cambiar de canción se ven el título y el artista durante 3 segundos.
- Las letras se guardan en el PC (unos 2 KB por canción, como máximo 5000 canciones), así que las que ya sonaron aparecen al instante y sin internet.
- Las tildes se muestran sin acento. La `ñ`, la `Ñ` y la nota musical `♪` son caracteres dibujados aparte.
- **Japonés:** se muestra en katakana de media anchura, el que trae de fábrica la mayoría de estos LCD (ROM A00). Los kanji y el hiragana se cambian por su lectura usando el diccionario de [pykakasi](https://codeberg.org/miurahr/pykakasi), y cada palabra que empieza con kanji va separada por un espacio: `夜に駆ける` → `ﾖﾙﾆ ｶｹﾙ`. Si tu pantalla tiene la ROM europea (A02), en lugar de katakana verás otros símbolos.

> Proyecto personal, sin relación con Spotify. Las letras vienen de [LRCLIB](https://lrclib.net), una base de datos libre. Al programa solo le llegan el artista, el título, el álbum y la duración de la canción.

## Qué necesitas

- Arduino Uno, Nano o compatible (ATmega328P).
- Opcional: un teclado de membrana 4x4 para cambiar de modo y controlar Spotify.
- LCD 16x2 con módulo I2C PCF8574, en la dirección `0x27` o `0x3F`. El firmware detecta cuál de las dos es.
- La app de **escritorio** de Spotify en el mismo PC, en Windows 10/11 o Linux. Si la música suena en el móvil, el programa no la ve.

### Cableado

| LCD (I2C) | Arduino Uno/Nano |
|-----------|------------------|
| GND       | GND              |
| VCC       | 5V               |
| SDA       | A4               |
| SCL       | A5               |

El teclado 4x4 (opcional) tiene 8 cables. Conéctalos a cualquier pin libre entre D2–D13 y A0–A3 (no uses D0/D1 ni A4/A5). El orden da igual, porque se averigua con la calibración (ver más abajo).

Si la pantalla se enciende pero no ves letras, gira el potenciómetro azul del módulo I2C para subir el contraste.

## Instalación

### 1. Firmware del Arduino

Con el Arduino IDE:

1. Instala la librería **LiquidCrystal I2C** (de Frank de Brabander) desde el gestor de librerías.
2. Abre `firmware/lcd_lyrics/lcd_lyrics.ino` y cárgalo a la placa.

Con `arduino-cli`:

```sh
arduino-cli lib install "LiquidCrystal I2C"
arduino-cli compile -b arduino:avr:uno firmware/lcd_lyrics
arduino-cli upload  -b arduino:avr:uno -p COM3 firmware/lcd_lyrics   # o /dev/ttyUSB0
```

En cada release también va `lcd_lyrics-atmega328p.hex`, ya compilado, por si prefieres cargarlo con `avrdude`.

Al encender, la pantalla muestra `LCD Lyrics / Esperando PC...`.

### 2. Programa del PC

Descarga el archivo de tu sistema desde [Releases](../../releases):

- **Windows:** `spotify-lcd-lyrics-vX.Y.Z-windows-x64.zip`. Descomprímelo en una carpeta fija (por ejemplo `C:\Programas\lcd-lyrics`) y ejecuta `lcd-lyrics.exe`.
- **Linux:** `spotify-lcd-lyrics-vX.Y.Z-linux-x64.tar.gz`:

  ```sh
  tar xzf spotify-lcd-lyrics-*-linux-x64.tar.gz
  cd spotify-lcd-lyrics-*-linux-x64
  ./lcd-lyrics
  ```

  En Linux tu usuario necesita permiso para usar el puerto serie (luego cierra sesión y vuelve a entrar):

  ```sh
  sudo usermod -aG dialout $USER     # en Arch: uucp
  ```

También puedes instalarlo desde el código fuente con Python 3.10 o posterior:

```sh
pip install .
lcd-lyrics
```

## Uso

Abre Spotify, pon una canción y ejecuta `lcd-lyrics`. El programa encuentra solo el puerto del Arduino.

```
lcd-lyrics [opciones]

  -p, --port PUERTO   puerto del Arduino (COM3, /dev/ttyUSB0...). Por defecto se detecta
  -o, --offset SEG    adelanta (+) o atrasa (-) la letra. Ej: --offset 0.5
  -m, --mode MODO     una | dos | info | progreso (por defecto, el último elegido)
  --calibrar-teclado  averigua los pines del teclado 4x4 y los guarda en el Arduino
  --player NOMBRE     reproductor a leer (por defecto: spotify)
  --no-lcd            muestra la letra en la consola, sin Arduino
  --list-ports        lista los puertos serie y sale
  --autostart         arranca oculto al iniciar sesión (se activa al abrir Spotify)
  --no-autostart      quita el arranque automático
  --log ARCHIVO       escribe los mensajes en un archivo
  --no-tray           sin icono en la bandeja del sistema
  --no-cache          no guardar las letras en el PC
  -V, --version
```

### Teclado 4x4

```
┌───┬───┬───┬───┐   1  Letra: la línea actual en las 2 filas
│ 1 │ 2 │ 3 │ A │   2  Letra: actual arriba, siguiente abajo
├───┼───┼───┼───┤   3  Canción y artista
│ 4 │ 5 │ 6 │ B │   A  Progreso: tiempo y barra
├───┼───┼───┼───┤   4 / 5 / 6  Anterior / Play-Pausa / Siguiente
│ 7 │ 8 │ 9 │ C │   7 / 9  Letra después / antes (0,25 s por pulsación)
├───┼───┼───┼───┤   8  Quitar el ajuste de la letra
│ * │ 0 │ # │ D │   B  Encender / apagar la luz
└───┴───┴───┴───┘   0  Ver el modo y el ajuste actuales
                    C / D  Volumen de Spotify +5 % / −5 %
                    # / *  Volumen de Spotify +20 % / −20 %
```

**Manteniendo pulsado** (más de medio segundo):

| Tecla | Qué hace |
|-------|----------|
| 4 / 6 | Retroceder / avanzar 10 s en la canción (se repite mientras la mantengas) |
| 1 | Japonés en katakana ↔ romaji |
| 2 | Activar / desactivar el subrayado de karaoke |
| 0 | Ver el reloj |
| 7, 9, C, D, # y * | Repiten su acción mientras las mantengas |

Al pulsar una tecla, el LCD muestra durante 1,5 s qué cambió. El modo y el ajuste de la letra quedan guardados para la próxima vez.

El volumen es **solo el de Spotify**: en Windows se cambia en el mezclador de volumen por aplicación, y en Linux por MPRIS o, si Spotify no lo admite, por PulseAudio/PipeWire (`pactl`). El volumen general del PC no cambia.

**Calibración (una sola vez).** Así el programa averigua en qué pines está cada cable:

```sh
lcd-lyrics --calibrar-teclado
```

El LCD pide que pulses 1, 2, 3, A, 4, 7 y `*`. Con eso deduce las filas y las columnas y las guarda en la EEPROM del Arduino. Si no calibras, se usa la conexión de la mayoría de tutoriales: filas D9–D6, columnas D5–D2.

Sin teclado también puedes probarlo: `lcd-lyrics --no-lcd` en Windows usa el teclado del PC (teclas 0-9, A-D).

### Icono en la bandeja del sistema

Junto al reloj de Windows aparece un icono con forma de pantalla LCD. Con clic derecho puedes ver qué está sonando, cambiar de modo, controlar Spotify, activar el karaoke, poner el japonés en romaji, encender o apagar la luz, **pausar** (suelta el puerto para usar el Arduino IDE), activar el arranque automático, ver el registro y **salir**. Para no mostrarlo, usa `--no-tray`.

### Arrancar solo al abrir Spotify

```sh
lcd-lyrics --autostart          # puedes añadir --port / --offset y se recuerdan
lcd-lyrics --no-autostart       # para quitarlo
```

Con esto, `lcd-lyrics` arranca oculto cada vez que inicias sesión. Mientras Spotify está cerrado, el LCD muestra el reloj. **Cuando abres Spotify**, aparece la letra. Para usar el Arduino IDE, elige **Pausar** en el icono de la bandeja: así se suelta el puerto.

- En Windows se registra en el inicio de sesión del usuario y usa `lcd-lyrics-bg.exe`, la versión sin ventana. Lo puedes desactivar también desde *Administrador de tareas → Aplicaciones de inicio*.
- En Linux crea `~/.config/autostart/spotify-lcd-lyrics.desktop`.
- Los mensajes quedan en `%LOCALAPPDATA%\spotify-lcd-lyrics\lcd-lyrics.log` en Windows, y en `~/.cache/spotify-lcd-lyrics/lcd-lyrics.log` en Linux.
- Solo puede correr una copia a la vez. Si ya hay una en segundo plano, abrir otra muestra un aviso.

Mientras `lcd-lyrics` usa el puerto, el Monitor Serie del Arduino IDE tiene que estar cerrado. Lo mismo al revés: para cargar otro sketch, primero cierra `lcd-lyrics`.

## Problemas frecuentes

| Problema | Solución |
|----------|----------|
| Solo se ve el reloj aunque suene música | Usa la app de escritorio, no la web ni el móvil. En Windows, revisa que Spotify aparezca en el panel multimedia (el que sale al subir o bajar el volumen). |
| `LCD no disponible` | Comprueba el cable USB. Indica el puerto a mano con `--port`. Cierra el Monitor Serie. |
| La letra va desfasada | Usa `--offset 0.5` si va tarde, o `--offset -0.5` si va adelantada. |
| Linux: la letra no sigue los saltos | Algunas versiones de Spotify para Linux siempre informan la posición `0`. En ese caso el programa lleva su propio reloj desde que empieza la canción, y no detecta los saltos dentro de ella. |
| Sale el título en vez de la letra | LRCLIB no tiene letra sincronizada para esa canción. |

## Protocolo serie

115200 baudios, una orden por línea (`\n`):

| Orden | Efecto |
|-------|--------|
| `0<texto>` | Escribe en la fila de arriba (máx. 96 caracteres, con scroll) |
| `1<texto>` | Escribe en la fila de abajo |
| `L0` / `L1` | Apaga o enciende la luz de fondo |
| `G<n><16 hex>` | Redefine el carácter propio `n` (0–7): 8 filas de 5 bits. Se usa para las letras subrayadas |
| `C` | Calibra el teclado (el Arduino responde `KEYPAD OK rows=… cols=…`) |
| `?` | El Arduino responde `LCDLYRICS READY` |

El Arduino manda `P<tecla>` al pulsar, `H<tecla>` si se mantiene pulsada (a los 600 ms y luego cada 250 ms) y `R<tecla>` al soltar.

Caracteres propios: `\x01` = ñ, `\x02` = ♪, `\x03` = Ñ, `\x04`–`\x07` = barra de 1/5 a 4/5, y `\xff` = bloque lleno.

## Desarrollo

```sh
pip install -r requirements.txt pytest pyinstaller
PYTHONPATH=src python -m pytest tests
PYTHONPATH=src python -m lcd_lyrics --no-lcd
```

Para publicar una release, sube un tag `vX.Y.Z`. GitHub Actions compila los binarios de Windows y Linux y el firmware, y los publica en la release:

```sh
git tag v0.1.0 && git push origin v0.1.0
```

## Licencia

MIT. El dibujo de los caracteres del LCD (`src/lcd_lyrics/font_a00.py`) viene de
[wokwi-elements](https://github.com/wokwi/wokwi-elements), también con licencia MIT.
