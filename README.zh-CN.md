<p align="center">
  <strong>Language:</strong>
  <a href="README.md">English</a> |
  <a href="README.ko.md">한국어</a> |
  <a href="README.zh-CN.md">简体中文</a> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.es.md">Español</a> |
  <a href="README.ru.md">Русский</a>
</p>

<p align="center"><sub>本文档由 AI 从英文版翻译而来。如有出入，以英文版为准。</sub></p>

<h1 align="center">CastPlayer</h1>

<p align="center">
  <a href="https://github.com/metapbl/CastPlayer/releases"><img alt="Release" src="https://img.shields.io/github/v/release/metapbl/CastPlayer?style=flat-square"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue?style=flat-square"></a>
  <a href="#从源码运行"><img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white"></a>
  <a href="#系统要求"><img alt="Windows 11" src="https://img.shields.io/badge/Windows-11-0078D4?style=flat-square"></a>
</p>

<p align="center">一款轻量的 Windows 应用（在 macOS 上可自行构建），把本地视频投放到 Chromecast with Google TV。PC 只当遥控器，由电视播放。</p>

## 功能

- 可打开 mp4、mkv、avi、ts、mov 等格式，并选择电视能播放的形式发送。仅在需要时才转换。
- 电视和 PC 两边的进度条从一开始就显示完整时长，也可以用电视遥控器跳转。
- 选择音轨，字幕（srt、smi、ass/ssa、vtt 以及视频内的文本字幕），调整字幕大小和同步。图像字幕（视频内的 PGS 或 VobSub、放在旁边的 .sup/.idx）会用 OCR 转换为文字发送。
- 网络短暂中断时（例如拔掉网线再插上），无需任何操作即可从原位置继续播放。
- 界面支持 English、한국어、简体中文、日本語、Español 和 Русский。

## 截图

| 浅色 | 深色 |
|---|---|
| <img src="docs/images/demo-light-en-v5.gif" alt="连接电视、打开视频、加载，然后跳转并切换音轨和字幕"> | <img src="docs/images/demo-dark-ko-v5.gif" alt="连接电视、打开视频、加载，然后跳转并切换音轨和字幕"> |

示例缩略图：Johannes Vermeer, Girl with a Pearl Earring (c. 1665), public domain.

## 系统要求

- Windows 11（Windows 10 可能可用，但未经测试）
- macOS 14 或更高版本，用一行命令构建应用，或从源码运行。转换图像字幕需要搭载 Apple Silicon 的 Mac 和 macOS 15 或更高版本
- 同一网络（子网）中的 Chromecast with Google TV
- ffmpeg 和 ffprobe（见[安装](#安装)；本程序不附带）

## 安装

### 可执行文件（推荐）

1. 从 [GitHub Releases](https://github.com/metapbl/CastPlayer/releases) 下载 zip，解压到任意文件夹。
2. 安装 ffmpeg。在 PowerShell 或命令提示符中运行：

   ```
   winget install Gyan.FFmpeg
   ```

3. 运行 `CastPlayer.exe`。

程序先在 `CastPlayer.exe` 旁边的 `bin\` 文件夹（`bin\ffmpeg.exe`、`bin\ffprobe.exe`）中查找 ffmpeg，找不到再从 PATH 中查找。
两处都没有时，程序会在启动时显示提示并退出。

首次运行时如果 Windows 防火墙询问，请允许在专用网络上访问。
电视会从 PC 的 8765 端口获取视频。

### 从源码运行

需要 Python 3.13。`pgsrip` 和 `--fetch` 这两行会安装字幕 OCR 库（不含 opencv-python），并把模型下载到 `models\`。

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pip install --no-deps pgsrip==0.4.0
.venv\Scripts\python -m core.ocr --fetch
.venv\Scripts\python main.py
```

加上 `-v` 时，仅本次运行写入详细（DEBUG）日志。

#### macOS

要作为应用使用，用一行命令在你自己的 Mac 上构建。开始之前：

- **仅 Apple Silicon：** 如果尚未安装 ffmpeg，请先安装 [Homebrew](https://brew.sh/)。
- 在新的 Mac 上，会弹出窗口询问是否安装 Apple 的命令行工具。请点击**安装**并等待。这可能需要 10 分钟以上，期间终端不会显示新内容。
- 可能会要求输入 Mac 密码。

把下面这一行粘贴到终端：

```
curl -fsSL https://raw.githubusercontent.com/metapbl/CastPlayer/main/tools/build_macos.sh | bash
```

它会在缺少 Python 3.13 和 ffmpeg 时进行安装，用当前源码（main 分支，可能比最新发布版更新）构建 `CastPlayer.app`，放入“应用程序”文件夹并打开。更新时，退出 CastPlayer 并再次运行同一行命令，设置会保留。构建的应用没有 Apple 签名，请只在构建它的 Mac 上使用。构建只在 Intel Mac 上验证过，尚未在 Apple Silicon 上验证。

如果要直接从源码运行：

1. 安装 Python 3.13 和 ffmpeg。Apple Silicon Mac 使用 [Homebrew](https://brew.sh/)：

   ```
   brew install python@3.13 ffmpeg
   ```

   在 Intel Mac 上，Homebrew 会花几个小时编译。请用 [python.org](https://www.python.org/downloads/macos/) 的安装程序安装 Python 3.13，ffmpeg 则使用 ffmpeg.org 为 macOS 链接的 [evermeet.cx](https://evermeet.cx/ffmpeg/) 的现成文件，放入 `bin/` 文件夹。在源码文件夹中：

   ```
   mkdir -p bin
   curl -fLO https://evermeet.cx/ffmpeg/ffmpeg-9.1.zip
   curl -fLO https://evermeet.cx/ffmpeg/ffprobe-9.1.zip
   unzip -o ffmpeg-9.1.zip -d bin
   unzip -o ffprobe-9.1.zip -d bin
   ```

2. 在源码文件夹中安装并运行：

   ```
   python3.13 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   .venv/bin/pip install --no-deps pgsrip==0.4.0
   .venv/bin/python -m core.ocr --fetch
   .venv/bin/python main.py
   ```

首次运行时，macOS 会询问是否允许查找本地网络中的设备。请选择**允许**，否则找不到电视。之后可以在 系统设置 → 隐私与安全性 → 本地网络 中更改。

在 macOS 14 和 Intel Mac 上会跳过 OCR 软件包，图像字幕显示为灰色的"不支持"。需要重新编码的视频始终使用 CPU。其他功能相同。

## 使用方法

1. 启动后，程序会搜索设备并自动连接上次使用的设备。首次使用时，从列表中选择设备并按 **连接**。
2. 把视频文件拖到窗口上，或用 `Ctrl+O` 打开。要停止加载大文件，按 **取消** 或 `Esc`。
3. 用窗口中的按钮、下面的快捷键或电视遥控器控制播放。

如果设备没有出现在列表中，请用 **菜单 → 按 IP 添加设备…** 输入电视的 IP 地址（例如 `192.0.2.10`）。

### 界面语言

首次启动时跟随系统显示语言；如果该语言不在这六种之中，则使用 English。
可在 **选项 → 语言** 中更改，无需重启即可立即生效。
界面文字以韩语编写，其他语言由 AI 翻译。如有不妥之处，欢迎在 GitHub Issues 中指出。

### 快捷键

| 键 | 操作 |
|---|---|
| Space | 播放 / 暂停 |
| ← / → | 后退 / 前进 5 秒（连按时合并为一次跳转） |
| ↑ / ↓ | 音量 ±5% |
| M | 切换静音 |
| S | 停止（关闭电视播放器） |
| Ctrl+O | 打开文件 |
| F5 | 重新搜索设备 |
| F1 | 按主题查看帮助 |
| Ctrl+Q | 退出 |
| Shift+单击 | 字幕同步按钮改为 0.1 秒步进 |

在 Mac 上用 ⌘ 代替 Ctrl。如果按 F1 或 F5 时改变的是屏幕亮度等设置，请同时按住 fn。

### 投放方式

| 方式 | 何时 | 做什么 |
|---|---|---|
| DIRECT | mp4 + H.264/HEVC + AAC/MP3，默认音轨 | 直接发送文件 |
| REMUX | 电视能播放视频，但容器或音频编码不合适，或选择了其他音轨 | 复制视频，以 HLS 发送 |
| TRANSCODE | 电视无法播放的视频（XviD、10 位 H.264 等） | 重新编码为 H.264，以 HLS 发送 |

音频为 AAC 时直接发送，其他格式转换为双声道 AAC。

## 限制

- 图像字幕在第一次被选中时（包括自动选择）用 OCR 转换为文字（一部电影通常需要 1～2 分钟，播放时在后台进行）。偶尔会认错字，省略号（…）常会丢失。视频内的 DVB 字幕不受支持，显示为灰色。随附模型可识别六种界面语言，其他文字（如泰语）显示"无法转换此语言"。
- 只使用 Chromecast 的默认媒体接收器。停止时只关闭该应用，不影响其他应用（如 YouTube）。但如果在播放 YouTube 时用本程序投放视频，会取代 YouTube，因此停止后电视会回到主屏幕。

## 文件位置

以下文件会创建在可执行文件（或源码文件夹）旁边：

在 macOS 上构建的应用把它们保存在 `~/Library/Application Support/CastPlayer/`。

- `config.json` — 上次的设备、音量、字幕大小、语言等设置（可用 `server_port` 更改端口）
- `logs\castplayer.log` — 日志。默认不记录，在 **选项 → 记录日志** 中开启。每次运行重新写入（每个 1 MB，最多 4 个）。在终端中加 `-v` 运行时，仅本次运行写入详细（DEBUG）日志
- `cache\` — 字幕缓存（包括转换后的图像字幕），程序关闭时删除（也可用 **选项 → 清除缓存…** 清除）

## 问题与贡献

请在 [GitHub Issues](https://github.com/metapbl/CastPlayer/issues) 中报告错误和提问。
欢迎提交问题和拉取请求，但不保证回复或合并。

## 许可证

`MIT` — Copyright (c) 2026 META PUBLIC。见 [LICENSE](LICENSE)。
所用库的许可证见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
本程序不包含 ffmpeg，需要用户另行安装。
