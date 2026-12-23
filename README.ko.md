<p align="center">
  <strong>Language:</strong>
  <a href="README.md">English</a> |
  <a href="README.ko.md">한국어</a> |
  <a href="README.zh-CN.md">简体中文</a> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.es.md">Español</a> |
  <a href="README.ru.md">Русский</a>
</p>

<p align="center"><sub>이 문서는 영어판을 AI로 번역한 것입니다. 내용이 다르면 영어판을 따릅니다.</sub></p>

<h1 align="center">CastPlayer</h1>

<p align="center">
  <a href="https://github.com/metapbl/CastPlayer/releases"><img alt="Release" src="https://img.shields.io/github/v/release/metapbl/CastPlayer?style=flat-square"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue?style=flat-square"></a>
  <a href="#소스에서-실행"><img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white"></a>
  <a href="#요구-사항"><img alt="Windows 11" src="https://img.shields.io/badge/Windows-11-0078D4?style=flat-square"></a>
</p>

<p align="center">Windows PC의 로컬 동영상을 Chromecast with Google TV로 보내는 가벼운 프로그램. macOS에서는 자기 Mac에서 빌드해 씁니다. PC는 리모컨, 재생은 TV가 합니다.</p>

## 기능

- mp4, mkv, avi, ts, mov 등을 열면 TV가 재생할 수 있는 형태를 골라 보냅니다. 필요할 때만 변환합니다.
- TV와 PC 양쪽 탐색 바가 처음부터 전체 길이를 보이고, TV 리모컨으로도 탐색할 수 있습니다.
- 음성 트랙 선택, 자막(srt, smi, ass/ssa, vtt, 내장 텍스트 자막), 자막 크기·싱크 조절. 그림 자막(내장 PGS·VobSub, 옆에 둔 .sup/.idx)은 OCR을 이용해 텍스트로 변환해 보냅니다.
- 네트워크가 잠시 끊겨도(랜선을 뽑았다 꽂는 정도) 손대지 않으면 그 자리에서 이어 재생합니다.
- 화면은 English, 한국어, 简体中文, 日本語, Español, Русский로 쓸 수 있습니다.

## 스크린샷

| 밝게 | 어둡게 |
|---|---|
| <img src="docs/images/demo-light-en-v5.gif" alt="TV에 연결하고 동영상을 열어 불러온 뒤 탐색하고 음성·자막을 바꾸는 장면"> | <img src="docs/images/demo-dark-ko-v5.gif" alt="TV에 연결하고 동영상을 열어 불러온 뒤 탐색하고 음성·자막을 바꾸는 장면"> |

예시 썸네일: Johannes Vermeer, Girl with a Pearl Earring (c. 1665), public domain.

## 요구 사항

- Windows 11 (Windows 10은 동작할 수 있으나 시험하지 않았습니다)
- macOS는 14 이상. 한 줄 명령으로 앱을 빌드하거나 소스에서 실행. 그림 자막 변환은 macOS 15 이상의 Apple Silicon Mac에서만 됩니다
- 같은 네트워크(서브넷)에 있는 Chromecast with Google TV
- ffmpeg·ffprobe ([설치](#설치) 참고. 이 프로그램에 들어 있지 않습니다)

## 설치

### 실행 파일 (권장)

1. [GitHub Releases](https://github.com/metapbl/CastPlayer/releases)에서 zip을 받아 원하는 폴더에 풉니다.
2. ffmpeg를 설치합니다. PowerShell이나 명령 프롬프트에서:

   ```
   winget install Gyan.FFmpeg
   ```

3. `CastPlayer.exe`를 실행합니다.

ffmpeg는 `CastPlayer.exe` 옆의 `bin\` 폴더(`bin\ffmpeg.exe`, `bin\ffprobe.exe`)를 먼저 찾고, 없으면 PATH에서 찾습니다.
둘 다 없으면 시작할 때 안내창을 띄우고 종료합니다.

처음 실행할 때 Windows 방화벽이 허용 여부를 물으면 개인 네트워크에서 허용해 주세요.
TV가 PC의 포트 8765로 동영상을 받아 갑니다.

### 소스에서 실행

Python 3.13이 필요합니다. `pgsrip` 줄과 `--fetch` 줄은 자막 OCR 라이브러리를 opencv-python 없이 설치하고 모델을 `models\`에 받습니다.

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pip install --no-deps pgsrip==0.4.0
.venv\Scripts\python -m core.ocr --fetch
.venv\Scripts\python main.py
```

`-v`를 붙이면 이번 실행만 자세한 로그(DEBUG)를 남깁니다.

#### macOS

앱으로 쓰려면 명령 한 줄로 자기 Mac에서 빌드합니다. 시작하기 전에 확인하세요.

- **Apple Silicon만 해당:** ffmpeg가 없으면 [Homebrew](https://brew.sh/)를 먼저 설치하세요.
- 새 Mac에서는 Apple 명령줄 도구를 설치하겠냐는 창이 뜹니다. **설치**를 누르고 기다리세요. 10분 넘게 걸릴 수 있고, 그동안 터미널에는 새 글자가 나오지 않습니다.
- Mac 암호를 물을 수 있습니다.

터미널에 다음 한 줄을 붙여넣으세요.

```
curl -fsSL https://raw.githubusercontent.com/metapbl/CastPlayer/main/tools/build_macos.sh | bash
```

Python 3.13과 ffmpeg가 없으면 설치하고, 지금 소스(main 브랜치, 최신 릴리스보다 새것일 수 있음)로 `CastPlayer.app`을 빌드해 응용 프로그램 폴더에 넣고 실행합니다. 새 버전으로 바꿀 때는 CastPlayer를 끄고 같은 줄을 다시 실행합니다. 설정은 그대로 남습니다. 빌드한 앱에는 Apple 서명이 없으니 빌드한 Mac에서만 쓰세요. 빌드는 Intel Mac에서만 확인했고, Apple Silicon에서는 아직 확인하지 못했습니다.

소스에서 바로 실행하려면:

1. Python 3.13과 ffmpeg를 설치합니다. Apple Silicon Mac은 [Homebrew](https://brew.sh/)로 설치합니다.

   ```
   brew install python@3.13 ffmpeg
   ```

   Intel Mac에서는 Homebrew가 몇 시간 동안 직접 컴파일합니다. Python 3.13은 [python.org](https://www.python.org/downloads/macos/)의 설치 파일로 설치하고, ffmpeg는 ffmpeg.org가 macOS용으로 연결해 둔 [evermeet.cx](https://evermeet.cx/ffmpeg/)의 완성 파일을 `bin/` 폴더에 넣으세요. 소스 폴더에서:

   ```
   mkdir -p bin
   curl -fLO https://evermeet.cx/ffmpeg/ffmpeg-9.1.zip
   curl -fLO https://evermeet.cx/ffmpeg/ffprobe-9.1.zip
   unzip -o ffmpeg-9.1.zip -d bin
   unzip -o ffprobe-9.1.zip -d bin
   ```

2. 소스 폴더에서 설치하고 실행합니다.

   ```
   python3.13 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   .venv/bin/pip install --no-deps pgsrip==0.4.0
   .venv/bin/python -m core.ocr --fetch
   .venv/bin/python main.py
   ```

처음 실행하면 macOS가 로컬 네트워크의 기기를 찾도록 허용할지 묻습니다. **허용**을 누르지 않으면 TV를 찾지 못합니다. 나중에 시스템 설정 → 개인정보 보호 및 보안 → 로컬 네트워크에서 바꿀 수 있습니다.

macOS 14와 Intel Mac에서는 OCR 패키지를 건너뛰고, 그림 자막은 "지원 안 함"으로 회색으로 보입니다. 재인코딩이 필요한 영상은 항상 CPU로 변환합니다. 나머지는 똑같이 동작합니다.

## 사용법

1. 실행하면 기기를 찾아 마지막에 쓴 기기에 자동으로 연결합니다. 처음이면 목록에서 기기를 고르고 **연결**을 누릅니다.
2. 동영상 파일을 창에 끌어다 놓거나 `Ctrl+O`로 엽니다. 큰 파일의 불러오기를 멈추려면 **취소**나 `Esc`를 누릅니다.
3. 재생 제어는 창의 버튼이나 아래 단축키, 또는 TV 리모컨으로 합니다.

기기가 목록에 나오지 않으면 **메뉴 → IP로 기기 추가…**에 TV의 IP 주소(예: `192.0.2.10`)를 넣어 보세요.

### 화면 언어

처음 실행하면 시스템 표시 언어를 따르고, 6개 언어에 없으면 English로 보입니다.
**옵션 → 언어**에서 바꿀 수 있고, 다시 켜지 않아도 바로 바뀝니다.
한국어가 원문이고 나머지 언어는 AI로 번역했습니다. 어색한 곳은 GitHub Issues로 알려 주세요.

### 단축키

| 키 | 동작 |
|---|---|
| Space | 재생 / 일시정지 |
| ← / → | 5초 뒤로 / 앞으로 (연타하면 모아서 한 번에 이동) |
| ↑ / ↓ | 볼륨 ±5% |
| M | 음소거 전환 |
| S | 정지 (TV 플레이어 종료) |
| Ctrl+O | 파일 열기 |
| F5 | 기기 다시 찾기 |
| F1 | 주제별 도움말 |
| Ctrl+Q | 프로그램 종료 |
| Shift+클릭 | 자막 싱크 버튼을 0.1초 단위로 |

Mac에서는 Ctrl 대신 ⌘를 씁니다. F1이나 F5를 눌렀을 때 화면 밝기 등이 바뀌면 fn을 함께 누르세요.

### 송출 방식

| 방식 | 언제 | 하는 일 |
|---|---|---|
| DIRECT | mp4 + H.264/HEVC + AAC/MP3, 기본 음성 트랙 | 파일을 원본 송출 |
| REMUX | 영상은 TV가 재생할 수 있으나 컨테이너·음성 코덱이 맞지 않거나 다른 음성 트랙 선택 | 영상은 원본을 유지하고 HLS로 송출 |
| TRANSCODE | TV가 재생할 수 없는 영상(XviD, H.264 10bit 등) | H.264로 재인코딩해 HLS로 송출 |

음성은 AAC면 원본을 유지하고, 나머지는 AAC 2채널로 변환합니다.

## 한계

- 그림 자막은 처음 선택될 때(자동 선택 포함) OCR을 이용해 텍스트로 변환합니다(영화 한 편에 보통 1~2분, 재생하는 동안 백그라운드에서). 글자가 가끔 틀리고 말줄임표(…)는 자주 빠집니다. 내장 DVB 자막은 지원하지 않아 회색으로 보입니다. 동봉 모델은 화면 언어 6개를 읽고, 그 밖의 문자(태국어 등)는 "이 언어는 변환 못 함"으로 보입니다.
- Chromecast의 기본 미디어 수신 앱만 씁니다. 정지하면 그 앱만 종료하므로 다른 앱(유튜브 등)은 건드리지 않습니다. 다만 유튜브를 보던 중에 이 프로그램으로 동영상을 보내면 유튜브 자리를 대신하므로, 정지한 뒤에는 TV 홈 화면으로 돌아갑니다.

## 파일 위치

실행 파일(또는 소스 폴더) 옆에 다음이 생깁니다.

macOS에서 빌드한 앱은 `~/Library/Application Support/CastPlayer/`에 둡니다.

- `config.json` — 마지막 기기, 볼륨, 자막 크기, 언어 등 설정 (`server_port`로 포트 변경 가능)
- `logs\castplayer.log` — 로그. 기본은 남기지 않고, **옵션 → 로그 기록**을 켜면 남깁니다. 실행할 때마다 새로 씁니다 (1MB씩 최대 4개). 터미널에서 `-v`를 붙여 실행하면 이번 실행만 자세한(DEBUG) 로그를 남깁니다
- `cache\` — 자막 캐시(변환한 그림 자막 포함). 프로그램을 끄면 지워짐 (**옵션 → 캐시 비우기…**로도 지움)

## 이슈와 기여

버그 신고와 질문은 [GitHub Issues](https://github.com/metapbl/CastPlayer/issues)에 남겨 주세요.
이슈와 풀 리퀘스트는 환영하지만, 답변이나 반영을 보장하지는 않습니다.

## 라이선스

`MIT` — Copyright (c) 2026 META PUBLIC. [LICENSE](LICENSE)를 보세요.
사용한 라이브러리의 라이선스는 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)에 있습니다.
ffmpeg는 이 프로그램에 포함되지 않으며, 사용자가 따로 설치합니다.
