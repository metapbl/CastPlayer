#!/bin/bash
# Builds CastPlayer.app on this Mac and puts it in Applications (D177).
#   curl -fsSL https://raw.githubusercontent.com/metapbl/CastPlayer/main/tools/build_macos.sh | bash
# In a source folder it builds that source, elsewhere it downloads the main branch.
set -euo pipefail

PY_VERSION=3.13.17        # last 3.13 checked to have an installer on python.org
FFMPEG_VERSION=9.1
DATA="$HOME/Library/Application Support/CastPlayer"

say() { printf '\n==> %s\n' "$1"; }
die() { printf '\nError: %s\n' "$1" >&2; exit 1; }

main() {
    [ "$(uname -s)" = Darwin ] || die "This script is for macOS."
    [ "$(sw_vers -productVersion | cut -d. -f1)" -ge 14 ] || die "macOS 14 or later is required."
    ! pgrep -xq CastPlayer || die "Quit CastPlayer first, then run this again."

    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT

    if ! xcode-select -p >/dev/null 2>&1; then
        say "Installing Apple's Command Line Tools. Click Install in the window that opens."
        xcode-select --install || true
        until xcode-select -p >/dev/null 2>&1; do sleep 10; done
    fi

    export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
    python=$(command -v python3.13 || true)
    if [ -z "$python" ]; then
        say "Installing Python $PY_VERSION from python.org. Enter your Mac password if asked."
        curl -fL -o "$work/python.pkg" "https://www.python.org/ftp/python/$PY_VERSION/python-$PY_VERSION-macos11.pkg"
        pkgutil --check-signature "$work/python.pkg" | grep "Python Software Foundation" >/dev/null \
            || die "The Python installer is not signed by the Python Software Foundation."
        sudo installer -pkg "$work/python.pkg" -target /
        python=/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13
    fi

    if ! { [ -x "$DATA/bin/ffmpeg" ] && [ -x "$DATA/bin/ffprobe" ]; } \
            && ! { command -v ffmpeg && command -v ffprobe; } >/dev/null; then
        say "Installing ffmpeg"
        if [ "$(uname -m)" = arm64 ]; then
            command -v brew >/dev/null || die "Install Homebrew from https://brew.sh first, then run this again."
            brew install ffmpeg
        else                                # Homebrew has no ready-made ffmpeg for Intel (D175)
            mkdir -p "$DATA/bin"
            for tool in ffmpeg ffprobe; do
                curl -fL -o "$work/$tool.zip" "https://evermeet.cx/ffmpeg/$tool-$FFMPEG_VERSION.zip"
                unzip -oq "$work/$tool.zip" -d "$DATA/bin"
            done
        fi
    fi

    if [ -f CastPlayer.spec ]; then
        src=$PWD
    else
        say "Downloading CastPlayer"
        curl -fL https://github.com/metapbl/CastPlayer/archive/refs/heads/main.tar.gz | tar xz -C "$work"
        src=$work/CastPlayer-main
    fi
    cd "$src"

    say "Installing the libraries (a few minutes)"
    "$python" -m venv "$work/venv"
    "$work/venv/bin/pip" install -q -r requirements.txt pyinstaller==6.22.3
    "$work/venv/bin/pip" install -q --no-deps pgsrip==0.4.0
    "$work/venv/bin/python" -m core.ocr --fetch

    say "Building CastPlayer.app"
    "$work/venv/bin/pyinstaller" --noconfirm --log-level WARN \
        --distpath "$work/dist" --workpath "$work/build" CastPlayer.spec

    dest=/Applications
    [ -w "$dest" ] || dest=$HOME/Applications
    mkdir -p "$dest"
    rm -rf "$dest/CastPlayer.app"
    ditto "$work/dist/CastPlayer.app" "$dest/CastPlayer.app"
    say "Done: $dest/CastPlayer.app"
    echo "Choose Allow when macOS asks about finding devices on local networks."
    open "$dest/CastPlayer.app"
}

main </dev/null
