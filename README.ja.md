<p align="center">
  <strong>Language:</strong>
  <a href="README.md">English</a> |
  <a href="README.ko.md">한국어</a> |
  <a href="README.zh-CN.md">简体中文</a> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.es.md">Español</a> |
  <a href="README.ru.md">Русский</a>
</p>

<p align="center"><sub>この文書は英語版を AI で翻訳したものです。内容が異なる場合は英語版に従ってください。</sub></p>

<h1 align="center">CastPlayer</h1>

<p align="center">
  <a href="https://github.com/metapbl/CastPlayer/releases"><img alt="Release" src="https://img.shields.io/github/v/release/metapbl/CastPlayer?style=flat-square"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue?style=flat-square"></a>
  <a href="#ソースから実行"><img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white"></a>
  <a href="#動作環境"><img alt="Windows 11" src="https://img.shields.io/badge/Windows-11-0078D4?style=flat-square"></a>
</p>

<p align="center">ローカル動画を Chromecast with Google TV に送る軽量な Windows アプリ（macOS では自分の Mac でビルド）。PC はリモコン、再生はテレビが行います。</p>

## 機能

- mp4、mkv、avi、ts、mov などを開くと、テレビが再生できる形式を選んで送ります。変換は必要なときだけ行います。
- テレビと PC の両方のシークバーに最初から全体の長さが表示され、テレビのリモコンでもシークできます。
- 音声トラックの選択、字幕（srt、smi、ass/ssa、vtt、動画内のテキスト字幕）、字幕のサイズと同期の調整。画像字幕（動画内の PGS・VobSub、横に置いた .sup/.idx）は OCR で文字に変換して送ります。
- ネットワークがしばらく切れても（LAN ケーブルを抜いて挿し直す程度）、何もしなくてもその位置から再生を続けます。
- 画面は English、한국어、简体中文、日本語、Español、Русский で使えます。

## スクリーンショット

| ライト | ダーク |
|---|---|
| <img src="docs/images/demo-light-en-v5.gif" alt="テレビに接続し、動画を開いて読み込み、シークして音声と字幕を切り替える様子"> | <img src="docs/images/demo-dark-ko-v5.gif" alt="テレビに接続し、動画を開いて読み込み、シークして音声と字幕を切り替える様子"> |

サンプルのサムネイル：Johannes Vermeer, Girl with a Pearl Earring (c. 1665), public domain.

## 動作環境

- Windows 11（Windows 10 でも動く可能性はありますが、テストしていません）
- macOS は 14 以降。1 行のコマンドでアプリをビルドするか、ソースから実行。画像字幕の変換には macOS 15 以降の Apple Silicon Mac が必要です
- 同じネットワーク（サブネット）にある Chromecast with Google TV
- ffmpeg と ffprobe（[インストール](#インストール)を参照。同梱していません）

## インストール

### 実行ファイル（推奨）

1. [GitHub Releases](https://github.com/metapbl/CastPlayer/releases) から zip をダウンロードし、任意のフォルダーに展開します。
2. ffmpeg をインストールします。PowerShell またはコマンドプロンプトで：

   ```
   winget install Gyan.FFmpeg
   ```

3. `CastPlayer.exe` を実行します。

ffmpeg は、まず `CastPlayer.exe` の隣の `bin\` フォルダー（`bin\ffmpeg.exe`、`bin\ffprobe.exe`）を探し、なければ PATH から探します。
どちらにもない場合は、起動時にメッセージを表示して終了します。

初回起動時に Windows ファイアウォールが確認してきたら、プライベートネットワークでのアクセスを許可してください。
テレビは PC のポート 8765 から動画を取得します。

### ソースから実行

Python 3.13 が必要です。`pgsrip` と `--fetch` の行は字幕 OCR ライブラリを opencv-python なしでインストールし、モデルを `models\` にダウンロードします。

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pip install --no-deps pgsrip==0.4.0
.venv\Scripts\python -m core.ocr --fetch
.venv\Scripts\python main.py
```

`-v` を付けると、その実行だけ詳細な（DEBUG）ログを書き出します。

#### macOS

アプリとして使うには、1 行のコマンドで自分の Mac でビルドします。始める前に：

- **Apple Silicon のみ：** ffmpeg がない場合は、先に [Homebrew](https://brew.sh/) をインストールしてください。
- 新しい Mac では、Apple のコマンドラインツールをインストールするか確認するウィンドウが表示されます。**インストール** を押して待ってください。10 分以上かかることがあり、その間ターミナルには何も表示されません。
- Mac のパスワードを求められることがあります。

次の 1 行をターミナルに貼り付けます。

```
curl -fsSL https://raw.githubusercontent.com/metapbl/CastPlayer/main/tools/build_macos.sh | bash
```

Python 3.13 と ffmpeg がなければインストールし、現在のソース（main ブランチ。最新リリースより新しい場合があります）から `CastPlayer.app` をビルドして、アプリケーションフォルダーに入れて起動します。更新するときは CastPlayer を終了し、同じ 1 行をもう一度実行します。設定は残ります。ビルドしたアプリには Apple の署名がないため、ビルドした Mac だけで使ってください。ビルドは Intel Mac でのみ確認済みで、Apple Silicon ではまだ確認していません。

ソースから直接実行する場合：

1. Python 3.13 と ffmpeg をインストールします。Apple Silicon Mac では [Homebrew](https://brew.sh/) を使います。

   ```
   brew install python@3.13 ffmpeg
   ```

   Intel Mac では、Homebrew が何時間もかけてコンパイルします。Python 3.13 は [python.org](https://www.python.org/downloads/macos/) のインストーラーで入れ、ffmpeg は ffmpeg.org が macOS 用としてリンクしている [evermeet.cx](https://evermeet.cx/ffmpeg/) のビルド済みファイルを `bin/` フォルダーに入れてください。ソースのフォルダーで：

   ```
   mkdir -p bin
   curl -fLO https://evermeet.cx/ffmpeg/ffmpeg-9.1.zip
   curl -fLO https://evermeet.cx/ffmpeg/ffprobe-9.1.zip
   unzip -o ffmpeg-9.1.zip -d bin
   unzip -o ffprobe-9.1.zip -d bin
   ```

2. ソースのフォルダーでインストールして実行します。

   ```
   python3.13 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   .venv/bin/pip install --no-deps pgsrip==0.4.0
   .venv/bin/python -m core.ocr --fetch
   .venv/bin/python main.py
   ```

初回起動時に、ローカルネットワーク上のデバイスの検索を許可するか macOS が確認します。**許可** を選ばないとテレビが見つかりません。後から システム設定 → プライバシーとセキュリティ → ローカルネットワーク で変更できます。

macOS 14 と Intel Mac では OCR パッケージを省き、画像字幕は「非対応」としてグレーで表示されます。再エンコードが必要な動画は常に CPU で変換します。そのほかは同じように動きます。

## 使い方

1. 起動するとデバイスを探し、前回使ったデバイスに自動で接続します。初回は一覧からデバイスを選び、**接続** を押します。
2. 動画ファイルをウィンドウにドラッグするか、`Ctrl+O` で開きます。大きなファイルの読み込みを止めるには **キャンセル** または `Esc` を押します。
3. 再生の操作は、ウィンドウのボタン、下のショートカット、またはテレビのリモコンで行います。

デバイスが一覧に出てこない場合は、**メニュー → IP でデバイスを追加…** にテレビの IP アドレス（例：`192.0.2.10`）を入力してください。

### 画面の言語

初回起動時はシステムの表示言語に従い、6 つの言語にない場合は English になります。
**オプション → 言語** で変更でき、再起動しなくてもすぐに切り替わります。
画面の文章は韓国語が原文で、ほかの言語は AI による翻訳です。おかしな点は GitHub Issues でお知らせください。

### ショートカット

| キー | 動作 |
|---|---|
| Space | 再生 / 一時停止 |
| ← / → | 5 秒戻る / 進む（連打するとまとめて 1 回で移動） |
| ↑ / ↓ | 音量 ±5% |
| M | ミュート切り替え |
| S | 停止（テレビのプレーヤーを終了） |
| Ctrl+O | ファイルを開く |
| F5 | デバイスを再検索 |
| F1 | トピック別のヘルプ |
| Ctrl+Q | 終了 |
| Shift+クリック | 字幕同期ボタンを 0.1 秒単位で |

Mac では Ctrl の代わりに ⌘ を使います。F1 や F5 で画面の明るさなどが変わる場合は、fn を一緒に押してください。

### 送信方式

| 方式 | いつ | 何をするか |
|---|---|---|
| DIRECT | mp4 + H.264/HEVC + AAC/MP3、既定の音声トラック | ファイルをそのまま送る |
| REMUX | テレビは映像を再生できるが、コンテナや音声コーデックが合わない、または別の音声トラックを選んだ | 映像はコピーし、HLS で送る |
| TRANSCODE | テレビが再生できない映像（XviD、10 ビット H.264 など） | H.264 に再エンコードし、HLS で送る |

音声は AAC ならそのまま、それ以外は 2 チャンネルの AAC に変換します。

## 制限

- 画像字幕は最初に選択されたとき（自動選択を含む）に OCR で文字に変換します（映画 1 本で通常 1～2 分、再生しながら裏で）。ときどき文字を読み違え、三点リーダー（…）はよく抜けます。動画内の DVB 字幕には対応しておらず、グレーで表示されます。同梱モデルは画面の 6 言語を読めます。ほかの文字（タイ語など）は「この言語は変換できません」と表示されます。
- Chromecast の Default Media Receiver だけを使います。停止するとそのアプリだけを終了するので、ほかのアプリ（YouTube など）には影響しません。ただし、YouTube の再生中にこのアプリで動画を送ると YouTube と置き換わるため、停止後はテレビのホーム画面に戻ります。

## ファイルの場所

実行ファイル（またはソースフォルダー）の隣に次のものが作られます。

macOS でビルドしたアプリは `~/Library/Application Support/CastPlayer/` に保存します。

- `config.json` — 前回のデバイス、音量、字幕サイズ、言語などの設定（`server_port` でポートを変更可能）
- `logs\castplayer.log` — ログ。既定では書き出さず、**オプション → ログを記録** をオンにすると書き出します。起動のたびに新しく書きます（1 MB ずつ最大 4 個）。ターミナルから `-v` を付けて実行すると、その実行だけ詳細な（DEBUG）ログを書き出します
- `cache\` — 字幕のキャッシュ（変換した画像字幕を含む）。アプリを閉じると削除（**オプション → キャッシュを消去…** でも消去）

## 問題報告と貢献

バグ報告や質問は [GitHub Issues](https://github.com/metapbl/CastPlayer/issues) へどうぞ。
Issue とプルリクエストは歓迎しますが、返信や取り込みは保証しません。

## ライセンス

`MIT` — Copyright (c) 2026 META PUBLIC。[LICENSE](LICENSE) を参照してください。
使用しているライブラリのライセンスは [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) にあります。
ffmpeg は同梱しておらず、利用者が別途インストールします。
