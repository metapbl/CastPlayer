"""작은 대화상자: IP 입력, 확인, 정보."""
from __future__ import annotations

import ipaddress
import platform
import subprocess
from importlib import metadata

import PySide6
from PySide6.QtWidgets import QInputDialog, QLineEdit, QMessageBox, QWidget

from core.encoders import EncoderProfile
from core.i18n import tr
from core.paths import ffmpeg_path
from core.proc import NO_WINDOW

APP_NAME = "CastPlayer"
APP_VERSION = "1.5.0"


def ask_ip(parent: QWidget) -> str | None:
    text = ""
    while True:
        text, ok = QInputDialog.getText(parent, tr("IP로 기기 추가"), tr("크롬캐스트 IP 주소:"),
                                     QLineEdit.EchoMode.Normal, text)
        if not ok:
            return None
        text = text.strip()
        try:
            return str(ipaddress.IPv4Address(text))
        except ValueError:
            QMessageBox.warning(parent, APP_NAME, tr("올바른 IP 주소가 아닙니다: {ip}", ip=text))


def confirm(parent: QWidget, text: str) -> bool:
    r = QMessageBox.question(parent, APP_NAME, text,
                             QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
                             QMessageBox.StandardButton.Cancel)
    return r == QMessageBox.StandardButton.Ok


def _ffmpeg_version() -> str:
    try:
        r = subprocess.run([str(ffmpeg_path()), "-version"], capture_output=True,
                           timeout=5, creationflags=NO_WINDOW, check=False)
        return r.stdout.decode("utf-8", "replace").splitlines()[0]
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return tr("확인 실패")


def show_about(parent: QWidget, encoder: EncoderProfile | None) -> None:
    try:
        pcc = metadata.version("pychromecast")
    except metadata.PackageNotFoundError:
        pcc = "?"
    QMessageBox.about(parent, tr("{app} 정보", app=APP_NAME), (
        f"<b>{APP_NAME} {APP_VERSION}</b><br>{tr('로컬 동영상 → Chromecast 송출')}<br><br>"
        f"Python {platform.python_version()}<br>PySide6 {PySide6.__version__}<br>"
        f"pychromecast {pcc}<br>{_ffmpeg_version()}<br>"
        + tr("인코더: {name}", name=encoder.name if encoder else tr("감지 중 또는 없음"))))
