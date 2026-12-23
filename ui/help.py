"""도움말 창 (F1): 왼쪽 주제 목록, 오른쪽 고른 주제의 글 (D168).

본 창을 막지 않는다. 글자는 보여 줄 때 tr(), 색은 theme가 정한다.
"""
from __future__ import annotations

import html
import math
from typing import Callable

from PySide6.QtCore import QSignalBlocker
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QListWidget, QPushButton, QTextBrowser,
                               QVBoxLayout, QWidget)

from core.i18n import N_, tr
from ui import theme

MODES = (   # 이름은 재생 카드와 같은 말 (D126)
    (N_("그대로 보냄"), (N_("mp4"), N_("H.264·HEVC 영상 + AAC·MP3 음성"))),
    (N_("HLS 변환"), (N_("mkv·avi·mov·ts 등"), N_("mp4에서 다른 음성 트랙을 고를 때"))),
    (N_("HLS 재인코딩"), (N_("10비트 H.264"), N_("XviD 등 TV가 못 읽는 영상"),
                       N_("PC 자원 사용"), N_("화질 조금 낮아짐"))),
)
SUB_EXTS = ("srt", "smi", "ass", "ssa", "vtt")


def _p(*lines: str) -> str:
    return "<p>" + "<br>".join(lines) + "</p>"


class HelpWindow(QDialog):
    def __init__(self, parent: QWidget, video_exts: tuple[str, ...],
                 shortcuts: Callable[[], list[tuple[str, str]]]) -> None:
        super().__init__(parent)
        self._video_exts, self._shortcuts = video_exts, shortcuts
        self.topics = QListWidget()
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        self._close = QPushButton()
        self._close.setMinimumWidth(88)
        self._close.clicked.connect(self.reject)
        self._row = QHBoxLayout()
        self._row.setSpacing(16)
        self._row.addWidget(self.topics)
        self._row.addWidget(self.browser, 1)
        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(self._close)
        self._outer = v = QVBoxLayout(self)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(12)
        v.addLayout(self._row, 1)
        v.addLayout(foot)
        self.resize(720, 440)
        self.topics.currentRowChanged.connect(self._show_topic)
        theme.notifier.changed.connect(self._show_topic)   # 링크 색은 setHtml 때 정해짐
        self.retranslate()

    def retranslate(self) -> None:
        """지금 언어로 다시 채움. 고른 주제는 그대로."""
        self.setWindowTitle(tr("도움말"))
        self._close.setText(tr("닫기"))
        row = max(self.topics.currentRow(), 0)
        with QSignalBlocker(self.topics):
            self.topics.clear()
            self.topics.addItems([title for title, _body in self._pages()])
            self.topics.setCurrentRow(row)
        self.topics.ensurePolished()
        self.topics.setFixedWidth(self.topics.sizeHintForColumn(0) + 2 * self.topics.frameWidth() + 24)
        self._show_topic()
        self._fit_height()

    def _fit_height(self) -> None:
        """가장 긴 주제가 스크롤 없이 들어가는 높이로. 화면보다 크면 글만 스크롤된다."""
        m = self._outer.contentsMargins()
        doc = QTextDocument()
        doc.setDefaultFont(self.browser.font())
        doc.setTextWidth(self.width() - m.left() - m.right() - self._row.spacing() - self.topics.width())
        tallest = 0
        for title, body in self._pages():
            doc.setHtml(self._page(title, body))
            tallest = max(tallest, math.ceil(doc.size().height()))
        need = tallest + m.top() + m.bottom() + self._outer.spacing() + self._close.sizeHint().height()
        self.resize(self.width(), min(max(need, 440), self.screen().availableGeometry().height() - 60))

    def _show_topic(self, _row: int = 0) -> None:
        self.browser.setStyleSheet(
            theme.qss("QTextBrowser { background: @surface; border: none; padding: 0; }"))
        self.browser.setHtml(self._page(*self._pages()[self.topics.currentRow()]))

    @staticmethod
    def _page(title: str, body: str) -> str:
        return f"<h3>{html.escape(title)}</h3>{body}"

    def _pages(self) -> list[tuple[str, str]]:
        """모든 주제의 (제목, HTML)."""
        modes = "".join(_p(f"<b>{tr(name)}</b>", *(tr(line) for line in lines)) for name, lines in MODES)
        formats = (_p(f"<b>{tr('영상')}</b>", ", ".join(e.lstrip(".") for e in self._video_exts))
                   + _p(f"<b>{tr('자막')}</b>", ", ".join((*SUB_EXTS, tr("내장 텍스트 자막"))),
                        f"sup, idx, PGS, VobSub: {tr('그림 자막은 글자로 바꿔 보냄')}", tr("영상 안의 DVB는 안 됨"))
                   + _p(f"<b>{tr('음성')}</b>", f"AAC: {tr('그대로')}",
                        f"Dolby, DTS, FLAC, Opus {tr('등은 스테레오로 바꿈')}"))
        keys = "<table cellpadding='2'>" + "".join(
            f"<tr><td><b>{html.escape(k)}</b>&nbsp;&nbsp;&nbsp;</td><td>{html.escape(t)}</td></tr>"
            for k, t in self._shortcuts()) + "</table>"
        return [(tr("송출 방식"), modes), (tr("지원 형식"), formats), (tr("단축키"), keys)]
