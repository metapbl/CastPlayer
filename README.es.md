<p align="center">
  <strong>Language:</strong>
  <a href="README.md">English</a> |
  <a href="README.ko.md">한국어</a> |
  <a href="README.zh-CN.md">简体中文</a> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.es.md">Español</a> |
  <a href="README.ru.md">Русский</a>
</p>

<p align="center"><sub>Este documento es una traducción automática con IA de la versión en inglés. Si hay diferencias, prevalece la versión en inglés.</sub></p>

<h1 align="center">CastPlayer</h1>

<p align="center">
  <a href="https://github.com/metapbl/CastPlayer/releases"><img alt="Release" src="https://img.shields.io/github/v/release/metapbl/CastPlayer?style=flat-square"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue?style=flat-square"></a>
  <a href="#desde-el-código-fuente"><img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white"></a>
  <a href="#requisitos"><img alt="Windows 11" src="https://img.shields.io/badge/Windows-11-0078D4?style=flat-square"></a>
</p>

<p align="center">Una aplicación ligera para Windows (y para macOS, compilada en tu propio Mac) que envía vídeos locales a Chromecast with Google TV. El PC es el mando; el televisor reproduce.</p>

## Funciones

- Abre mp4, mkv, avi, ts, mov y más, y elige un formato que el televisor pueda reproducir. Solo convierte cuando hace falta.
- La barra de búsqueda del televisor y del PC muestra la duración completa desde el principio, y se puede buscar con el mando del televisor.
- Selección de pista de audio, subtítulos (srt, smi, ass/ssa, vtt y subtítulos de texto dentro del vídeo), tamaño y sincronía de los subtítulos. Los subtítulos de imagen (PGS o VobSub dentro del vídeo, .sup/.idx junto a él) se convierten a texto con OCR.
- Si la red se corta un rato (por ejemplo, al desconectar y volver a conectar el cable), la reproducción continúa donde estaba sin que tengas que hacer nada.
- La interfaz está disponible en English, 한국어, 简体中文, 日本語, Español y Русский.

## Capturas de pantalla

| Claro | Oscuro |
|---|---|
| <img src="docs/images/demo-light-en-v5.gif" alt="Conectar a un televisor, abrir un vídeo, cargarlo y luego buscar y cambiar el audio y los subtítulos"> | <img src="docs/images/demo-dark-ko-v5.gif" alt="Conectar a un televisor, abrir un vídeo, cargarlo y luego buscar y cambiar el audio y los subtítulos"> |

Miniatura de ejemplo: Johannes Vermeer, Girl with a Pearl Earring (c. 1665), public domain.

## Requisitos

- Windows 11 (Windows 10 puede funcionar, pero no se ha probado)
- macOS 14 o posterior, como aplicación que compilas con una sola línea o desde el código fuente. Para convertir subtítulos de imagen se necesita macOS 15 o posterior en un Mac con Apple Silicon
- Un Chromecast with Google TV en la misma red (subred)
- ffmpeg y ffprobe (ver [Instalación](#instalación); no se incluyen)

## Instalación

### Ejecutable (recomendado)

1. Descarga el zip desde [GitHub Releases](https://github.com/metapbl/CastPlayer/releases) y extráelo en cualquier carpeta.
2. Instala ffmpeg. En PowerShell o en el Símbolo del sistema:

   ```
   winget install Gyan.FFmpeg
   ```

3. Ejecuta `CastPlayer.exe`.

La aplicación busca ffmpeg primero en la carpeta `bin\` junto a `CastPlayer.exe` (`bin\ffmpeg.exe`, `bin\ffprobe.exe`) y después en el PATH.
Si no está en ninguno de los dos, muestra un mensaje al iniciarse y se cierra.

Si el Firewall de Windows pregunta en el primer inicio, permite el acceso en redes privadas.
El televisor obtiene el vídeo del puerto 8765 del PC.

### Desde el código fuente

Requiere Python 3.13. Las líneas de `pgsrip` y `--fetch` instalan la biblioteca de OCR de subtítulos (sin opencv-python) y descargan sus modelos en `models\`.

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pip install --no-deps pgsrip==0.4.0
.venv\Scripts\python -m core.ocr --fetch
.venv\Scripts\python main.py
```

Añade `-v` para escribir un registro detallado (DEBUG) solo en esa ejecución.

#### macOS

Para usar CastPlayer como aplicación, compílala en tu propio Mac con una sola línea. Antes de empezar:

- **Solo Apple Silicon:** instala antes [Homebrew](https://brew.sh/) si no tienes ffmpeg.
- En un Mac nuevo, una ventana pregunta si quieres instalar las herramientas de línea de comandos de Apple. Pulsa **Instalar** y espera. Puede tardar más de 10 minutos y, mientras tanto, Terminal no muestra nada nuevo.
- Puede que se te pida la contraseña del Mac.

Pega esta línea en Terminal:

```
curl -fsSL https://raw.githubusercontent.com/metapbl/CastPlayer/main/tools/build_macos.sh | bash
```

Instala Python 3.13 y ffmpeg si faltan, compila `CastPlayer.app` con el código actual (la rama main, que puede ser más reciente que la última versión publicada), la coloca en Aplicaciones y la abre. Para actualizar CastPlayer, ciérralo y ejecuta de nuevo la misma línea; los ajustes se conservan. La aplicación compilada no está firmada por Apple, así que úsala solo en el Mac que la compiló. La compilación solo se ha comprobado en Mac con Intel, todavía no en Apple Silicon.

Para ejecutarla desde el código fuente:

1. Instala Python 3.13 y ffmpeg. En un Mac con Apple Silicon, usa [Homebrew](https://brew.sh/):

   ```
   brew install python@3.13 ffmpeg
   ```

   En un Mac con Intel, Homebrew tardaría horas en compilarlos. Instala Python 3.13 con el instalador de [python.org](https://www.python.org/downloads/macos/) y pon en la carpeta `bin/` los archivos de ffmpeg ya compilados de [evermeet.cx](https://evermeet.cx/ffmpeg/), los que enlaza ffmpeg.org para macOS. En la carpeta del código fuente:

   ```
   mkdir -p bin
   curl -fLO https://evermeet.cx/ffmpeg/ffmpeg-9.1.zip
   curl -fLO https://evermeet.cx/ffmpeg/ffprobe-9.1.zip
   unzip -o ffmpeg-9.1.zip -d bin
   unzip -o ffprobe-9.1.zip -d bin
   ```

2. En la carpeta del código fuente, instala la aplicación y ejecútala:

   ```
   python3.13 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   .venv/bin/pip install --no-deps pgsrip==0.4.0
   .venv/bin/python -m core.ocr --fetch
   .venv/bin/python main.py
   ```

En el primer inicio, macOS pregunta si se permite buscar dispositivos en la red local. Elige **Permitir**; si no, no se encontrará el televisor. Puedes cambiarlo después en Ajustes del Sistema → Privacidad y seguridad → Red local.

En macOS 14 y en los Mac con Intel se omiten los paquetes de OCR, y los subtítulos de imagen aparecen en gris como "no compatible". El vídeo que haya que recodificar usa siempre la CPU. Todo lo demás funciona igual.

## Uso

1. Al iniciarse, la aplicación busca dispositivos y se conecta al último que usaste. La primera vez, elige un dispositivo de la lista y pulsa **Conectar**.
2. Arrastra un archivo de vídeo a la ventana o ábrelo con `Ctrl+O`. Para detener la carga de un archivo grande, pulsa **Cancelar** o `Esc`.
3. Controla la reproducción con los botones de la ventana, los atajos de abajo o el mando del televisor.

Si tu dispositivo no aparece, usa **Menú → Añadir dispositivo por IP…** e introduce la dirección IP del televisor (por ejemplo `192.0.2.10`).

### Idioma de la interfaz

En el primer inicio, la aplicación sigue el idioma de visualización del sistema y usa English si ese idioma no es uno de los seis.
Cámbialo en **Opciones → Idioma**. El cambio se aplica al momento, sin reiniciar.
Los textos se escribieron en coreano y se tradujeron con IA. Las correcciones son bienvenidas en GitHub Issues.

### Atajos de teclado

| Tecla | Acción |
|---|---|
| Space | Reproducir / Pausa |
| ← / → | Atrás / adelante 5 s (las pulsaciones seguidas se combinan en un solo salto) |
| ↑ / ↓ | Volumen ±5% |
| M | Activar/desactivar silencio |
| S | Detener (cierra el reproductor del televisor) |
| Ctrl+O | Abrir archivo |
| F5 | Buscar dispositivos de nuevo |
| F1 | Ayuda por temas |
| Ctrl+Q | Salir |
| Mayús+clic | Botones de sincronía de subtítulos en pasos de 0,1 s |

En un Mac, usa ⌘ en lugar de Ctrl. Si F1 o F5 cambian el brillo de la pantalla u otro ajuste, mantén pulsada también la tecla fn.

### Modos de envío

| Modo | Cuándo | Qué hace |
|---|---|---|
| DIRECT | mp4 + H.264/HEVC + AAC/MP3, pista de audio predeterminada | Envía el archivo tal cual |
| REMUX | El televisor puede reproducir el vídeo, pero el contenedor o el códec de audio no encajan, o se elige otra pista de audio | Copia el vídeo y lo envía como HLS |
| TRANSCODE | Vídeo que el televisor no puede reproducir (XviD, H.264 de 10 bits, etc.) | Lo recodifica a H.264 y lo envía como HLS |

El audio se envía tal cual si es AAC; cualquier otro se convierte a AAC de 2 canales.

## Limitaciones

- Los subtítulos de imagen se convierten a texto con OCR la primera vez que se seleccionan, también de forma automática (normalmente 1 o 2 minutos por película, en segundo plano mientras se reproduce). A veces hay letras erróneas y los puntos suspensivos (…) suelen perderse. Los subtítulos DVB dentro del vídeo no son compatibles y aparecen en gris. Los modelos incluidos leen los seis idiomas de la interfaz; otras escrituras (p. ej., tailandés) muestran "No se puede convertir este idioma".
- Solo se usa el Default Media Receiver del Chromecast. Al detener se cierra solo esa aplicación, así que las demás (como YouTube) no se tocan. Sin embargo, si envías un vídeo mientras se reproduce YouTube, este lo reemplaza, de modo que al detener el televisor vuelve a la pantalla de inicio.

## Archivos

Se crean junto al ejecutable (o a la carpeta del código fuente):

La aplicación compilada en macOS los guarda en `~/Library/Application Support/CastPlayer/`.

- `config.json` — último dispositivo, volumen, tamaño de subtítulos, idioma y otros ajustes (el puerto se cambia con `server_port`)
- `logs\castplayer.log` — registro. Desactivado por defecto; actívalo con **Opciones → Registro**. Se escribe de nuevo en cada ejecución (1 MB cada uno, hasta 4 archivos). Al ejecutar desde una terminal con `-v` se escribe un registro detallado (DEBUG) solo en esa ejecución
- `cache\` — caché de subtítulos, incluidos los subtítulos de imagen convertidos; se borra al cerrar la aplicación (o con **Opciones → Vaciar caché…**)

## Problemas y contribuciones

Informa de errores y haz preguntas en [GitHub Issues](https://github.com/metapbl/CastPlayer/issues).
Las incidencias y las pull requests son bienvenidas, pero no se garantiza respuesta ni integración.

## Licencia

`MIT` — Copyright (c) 2026 META PUBLIC. Consulta [LICENSE](LICENSE).
Las licencias de las bibliotecas usadas están en [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
ffmpeg no se incluye; cada usuario lo instala por separado.
