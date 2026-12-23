<p align="center">
  <strong>Language:</strong>
  <a href="README.md">English</a> |
  <a href="README.ko.md">한국어</a> |
  <a href="README.zh-CN.md">简体中文</a> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.es.md">Español</a> |
  <a href="README.ru.md">Русский</a>
</p>

<h1 align="center">CastPlayer</h1>

<p align="center">
  <a href="https://github.com/metapbl/CastPlayer/releases"><img alt="Release" src="https://img.shields.io/github/v/release/metapbl/CastPlayer?style=flat-square"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue?style=flat-square"></a>
  <a href="#from-source"><img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white"></a>
  <a href="#requirements"><img alt="Windows 11" src="https://img.shields.io/badge/Windows-11-0078D4?style=flat-square"></a>
</p>

<p align="center">A lightweight app for Windows (and macOS, built on your own Mac) that casts local videos to Chromecast with Google TV. The PC is the remote; the TV plays.</p>

## Features

- Opens mp4, mkv, avi, ts, mov and more, and picks a form the TV can play. It converts only when needed.
- The seek bar on both the TV and the PC shows the full length from the start, and you can seek with the TV remote.
- Audio track selection, subtitles (srt, smi, ass/ssa, vtt, and text subtitles inside the video), subtitle size and sync. Image subtitles (PGS or VobSub inside the video, .sup/.idx next to it) are converted to text with OCR.
- If the network drops for a while (such as unplugging and replugging the cable), playback resumes where it was without you touching anything.
- The interface is available in English, 한국어, 简体中文, 日本語, Español and Русский.

## Screenshots

| Light | Dark |
|---|---|
| <img src="docs/images/demo-light-en-v5.gif" alt="Connecting to a TV, opening a video, loading it, then seeking and changing audio and subtitles"> | <img src="docs/images/demo-dark-ko-v5.gif" alt="Connecting to a TV, opening a video, loading it, then seeking and changing audio and subtitles"> |

Sample thumbnail: Johannes Vermeer, Girl with a Pearl Earring (c. 1665), public domain.

## Requirements

- Windows 11 (Windows 10 may work but is not tested)
- macOS 14 or later, as an app you build with one command or from source. Converting image subtitles needs macOS 15 or later on Apple Silicon
- A Chromecast with Google TV on the same network (subnet)
- ffmpeg and ffprobe (see [Installation](#installation); they are not included)

## Installation

### Executable (recommended)

1. Download the zip from [GitHub Releases](https://github.com/metapbl/CastPlayer/releases) and extract it to any folder.
2. Install ffmpeg. In PowerShell or Command Prompt:

   ```
   winget install Gyan.FFmpeg
   ```

3. Run `CastPlayer.exe`.

The app looks for ffmpeg first in the `bin\` folder next to `CastPlayer.exe` (`bin\ffmpeg.exe`, `bin\ffprobe.exe`), then on PATH.
If neither has it, the app shows a message on startup and exits.

If Windows Firewall asks on first run, allow access on private networks.
The TV fetches the video from port 8765 on the PC.

### From source

Requires Python 3.13. The `pgsrip` and `--fetch` lines install the subtitle OCR library (without opencv-python) and download its models into `models\`.

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pip install --no-deps pgsrip==0.4.0
.venv\Scripts\python -m core.ocr --fetch
.venv\Scripts\python main.py
```

Add `-v` to write a detailed (DEBUG) log for that run only.

#### macOS

To get CastPlayer as an app, build it on your own Mac with one line. Before you start:

- **Apple Silicon only:** install [Homebrew](https://brew.sh/) first, unless ffmpeg is already installed.
- On a new Mac, a window asks to install Apple's Command Line Tools. Click **Install** and wait. This can take more than 10 minutes, and Terminal shows nothing new meanwhile.
- You may be asked for your Mac password.

Paste this line into Terminal:

```
curl -fsSL https://raw.githubusercontent.com/metapbl/CastPlayer/main/tools/build_macos.sh | bash
```

It installs Python 3.13 and ffmpeg if they are missing, builds `CastPlayer.app` from the current source (the main branch, which can be newer than the latest release), puts it in Applications and opens it. To update CastPlayer, quit it and run the same line again; your settings are kept. The built app is not signed by Apple, so use it only on the Mac that built it. The build has been checked on Intel Macs only, not yet on Apple Silicon.

To run from source instead:

1. Install Python 3.13 and ffmpeg. On a Mac with Apple Silicon, use [Homebrew](https://brew.sh/):

   ```
   brew install python@3.13 ffmpeg
   ```

   On an Intel Mac, Homebrew would compile them for hours. Install Python 3.13 with the installer from [python.org](https://www.python.org/downloads/macos/), and put the ready-made files from [evermeet.cx](https://evermeet.cx/ffmpeg/), the macOS builds that ffmpeg.org links to, into the `bin/` folder instead. In the source folder:

   ```
   mkdir -p bin
   curl -fLO https://evermeet.cx/ffmpeg/ffmpeg-9.1.zip
   curl -fLO https://evermeet.cx/ffmpeg/ffprobe-9.1.zip
   unzip -o ffmpeg-9.1.zip -d bin
   unzip -o ffprobe-9.1.zip -d bin
   ```

2. In the source folder, install the app and run it:

   ```
   python3.13 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   .venv/bin/pip install --no-deps pgsrip==0.4.0
   .venv/bin/python -m core.ocr --fetch
   .venv/bin/python main.py
   ```

On first run, macOS asks whether to allow finding devices on local networks. Choose **Allow**, or no TV is found. You can change this later in System Settings → Privacy & Security → Local Network.

On macOS 14 and on Intel Macs the OCR packages are skipped, and image subtitles appear greyed out as "not supported". Video that must be re-encoded always uses the CPU. Everything else works the same.

## Usage

1. On start, the app finds devices and connects to the one you used last. The first time, pick a device from the list and press **Connect**.
2. Drag a video file onto the window, or open one with `Ctrl+O`. To stop loading a large file, press **Cancel** or `Esc`.
3. Control playback with the window's buttons, the shortcuts below, or the TV remote.

If your device does not appear, use **Menu → Add device by IP…** and enter the TV's IP address (for example `192.0.2.10`).

### Interface language

On first start the app follows the system display language, and uses English if that language is not one of the six.
Change it in **Options → Language**. The change applies at once, without restarting.
The texts were written in Korean and translated by AI. Corrections are welcome in GitHub Issues.

### Shortcuts

| Key | Action |
|---|---|
| Space | Play / pause |
| ← / → | Back / forward 5 seconds (repeated presses are combined into one jump) |
| ↑ / ↓ | Volume ±5% |
| M | Toggle mute |
| S | Stop (closes the player on the TV) |
| Ctrl+O | Open file |
| F5 | Search for devices again |
| F1 | Help, by topic |
| Ctrl+Q | Quit |
| Shift+click | Subtitle sync buttons in 0.1-second steps |

On a Mac, use ⌘ instead of Ctrl. If F1 or F5 changes the screen brightness or another setting, hold fn as well.

### Casting modes

| Mode | When | What it does |
|---|---|---|
| DIRECT | mp4 + H.264/HEVC + AAC/MP3, default audio track | Sends the file as is |
| REMUX | The TV can play the video, but the container or audio codec does not fit, or another audio track is chosen | Copies the video and sends it as HLS |
| TRANSCODE | Video the TV cannot play (XviD, 10-bit H.264, etc.) | Re-encodes to H.264 and sends it as HLS |

Audio is sent as is when it is AAC; anything else is converted to 2-channel AAC.

## Limitations

- Image subtitles are converted to text with OCR the first time one is selected, automatically or by you (usually 1–2 minutes for a feature film, in the background while it plays). Letters are occasionally wrong and ellipses (…) are often dropped. DVB subtitles inside a video are not supported and appear greyed out. The bundled models read the six UI languages; other scripts (e.g. Thai) show "Cannot convert this language".
- Only the Chromecast's Default Media Receiver is used. Stopping closes only that app, so other apps (such as YouTube) are left alone. However, casting a video while YouTube is playing replaces YouTube, so after you stop, the TV returns to its home screen.

## Files

These are created next to the executable (or the source folder):

The app built on macOS keeps them in `~/Library/Application Support/CastPlayer/`.

- `config.json` — last device, volume, subtitle size, language and other settings (change the port with `server_port`)
- `logs\castplayer.log` — log. Off by default; turn it on with **Options → Logging**. It starts fresh on every run (1 MB each, up to 4 files). Running from a terminal with `-v` writes a detailed (DEBUG) log for that run only
- `cache\` — subtitle cache, including converted image subtitles; deleted when the app closes (or with **Options → Clear cache…**)

## Issues and contributions

Report bugs and ask questions in [GitHub Issues](https://github.com/metapbl/CastPlayer/issues).
Issues and pull requests are welcome, but there is no guarantee of a response or a merge.

## License

`MIT` — Copyright (c) 2026 META PUBLIC. See [LICENSE](LICENSE).
Licenses of the libraries used are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
ffmpeg is not included; users install it separately.
