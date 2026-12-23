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

from core.i18n import N_, language, tr
from core.subtitles import SUB_EXTS
from ui import theme

REPO = "https://github.com/metapbl/CastPlayer"
README = {   # 화면 언어 → (README 파일, 설치 절의 주소)
    "en": ("README.md", "installation"), "ko": ("README.ko.md", "%EC%84%A4%EC%B9%98"), "zh_CN": ("README.zh-CN.md", "安装"),
    "ja": ("README.ja.md", "インストール"), "es": ("README.es.md", "instalación"), "ru": ("README.ru.md", "установка"),
}
NAMES = {    # 글 속의 {이름} → 화면에 쓰는 번역 키. 화면 글자를 글에 직접 쓰지 않는다
    "menu": N_("메뉴"), "open": N_("파일 열기…"), "rescan": N_("기기 다시 찾기"), "add_ip": N_("IP로 기기 추가…"),
    "disconnect": N_("기기 연결 해제"), "options": N_("옵션"), "auto": N_("시작 시 마지막 기기 자동 연결"),
    "log": N_("로그 기록"), "open_logs": N_("로그 폴더 열기"), "connect": N_("연결"), "resume": N_("이어서 재생"),
    "cancel": N_("취소"), "audio": N_("음성"), "sub": N_("자막"), "size": N_("자막 크기"), "sync": N_("자막 싱크"),
    "off": N_("끄기"), "direct": N_("원본 송출"), "remux": N_("HLS 변환"), "transcode": N_("HLS 재인코딩"),
    "nolang": N_("이 언어는 변환 못 함"), "unsupported": N_("지원 안 함"),
}
TOPICS = (   # (제목, 문단들)
    (N_("빠른 시작"), (
        N_("1. TV와 PC를 같은 네트워크에 연결하고 프로그램을 켭니다. 처음에는 목록에서 기기를 고르고 {connect}을 누르세요. "
           "다음부터는 마지막에 쓴 기기에 자동으로 연결합니다. 파일은 기기에 연결된 뒤에 열 수 있습니다."),
        N_("2. 동영상 파일을 창으로 끌어다 놓거나 {menu} → {open}로 엽니다. 준비가 끝나면 TV에서 바로 재생됩니다. "
           "PC 화면에는 영상이 나오지 않습니다."),
        N_("3. 창의 버튼이나 단축키, TV 리모컨으로 조작합니다. 정지하거나 프로그램을 끄면 TV의 플레이어도 종료됩니다. "
           "영상은 PC가 계속 보내 주므로, 보는 동안 PC를 끄거나 절전 상태로 두지 마세요."),
        N_("원본 동영상과 자막 파일은 바꾸지 않습니다. 꺼내거나 변환한 자막은 임시로만 두고, 프로그램을 끄면 지웁니다."))),
    (N_("기기 연결"), (
        N_("기기가 목록에 없으면 {menu} → {rescan}를 누르세요. 그래도 없으면 {menu} → {add_ip}에 TV의 IP 주소를 넣고, "
           "목록에 나타난 기기를 골라 {connect}을 누르세요. IP 주소는 TV의 네트워크 설정에서 볼 수 있습니다."),
        N_("재생 중에 연결이 끊겨도 2분 안에 다시 연결되면 보던 자리에서 이어집니다. 그보다 오래 걸리면 재생을 종료하고, "
           "기기가 다시 보일 때 {connect} 버튼이 {resume}으로 바뀝니다. 누르면 끊긴 위치부터 이어집니다. "
           "이 위치는 다른 파일을 열거나 다른 기기에 연결하거나 프로그램을 끄면 지워집니다."),
        N_("{menu} → {disconnect}를 누르면 TV의 재생을 멈추고 연결을 끊습니다. 다시 연결해도 저절로 이어지지 않고, "
           "재생 버튼을 누르면 보던 자리부터 재생합니다."),
        N_("프로그램을 켤 때 자동으로 연결하지 않게 하려면 {options} → {auto}을 끄세요."))),
    (N_("송출 방식"), (
        N_("파일을 열면 TV가 재생할 수 있는지 보고 방식을 자동으로 고릅니다. 고른 방식은 파일 이름 아래에 보입니다."),
        N_("{direct}: TV가 바로 재생할 수 있는 mp4입니다. 화질과 소리가 원본 그대로입니다."),
        N_("{remux}: 영상은 그대로 두고 파일 형식(컨테이너)을 TV에 맞게 변환합니다. TV가 재생할 수 있는 영상이 든 mkv, 음성이 Dolby나 DTS인 "
           "mp4, 첫 번째가 아닌 음성을 고른 mp4가 여기에 해당합니다. 화질은 그대로이고, 음성은 필요할 때만 변환합니다."),
        N_("{transcode}: 10비트 H.264나 XviD처럼 TV가 재생하지 못하는 영상을 재인코딩합니다. PC 자원을 많이 쓰고 화질이 조금 "
           "낮아집니다. FHD보다 크고 31fps가 넘는 영상은 프레임 수를 절반으로 줄입니다."))),
    (N_("음성과 자막"), (
        N_("{audio} 목록에서 다른 음성을 고르면 보던 자리에서 다시 불러오느라 잠깐 끊깁니다. "
           "TV에 그대로 보낼 수 없는 음성은 스테레오 AAC로 변환합니다."),
        N_("{sub} 목록에는 영상에 들어 있는 내장 자막과, 같은 폴더에 영상과 같은 이름으로 둔 자막 파일이 나옵니다. "
           "영화.ko.srt처럼 이름에 언어를 적어 두면 언어를 알아봅니다."),
        N_("화면 언어와 같은 언어의 자막이 있으면 자동으로 켜집니다. 없으면 첫 번째 자막 파일을 켜고, 자막 파일도 없으면 "
           "끈 채로 재생합니다. 자막을 끄려면 {off}를 고르세요."),
        N_("{size}를 바꾸면 TV에 바로 보이고, 다음에 켤 때도 유지됩니다."),
        N_("{sync}의 − 버튼은 자막을 빨리, + 버튼은 늦게 나오게 합니다. 한 번에 0.5초, Shift를 누른 채 클릭하면 0.1초씩 바뀝니다. "
           "마지막으로 누르고 1.5초 뒤에 영상을 다시 불러오느라 잠깐 끊깁니다. 파일을 다시 열면 0으로 돌아갑니다."))),
    (N_("그림 자막"), (
        N_("블루레이의 PGS, DVD의 VobSub, sup·idx 파일은 글자가 아니라 그림으로 된 자막입니다. 이런 자막을 고르거나 자동으로 선택되면 텍스트로 변환해 보냅니다. "
           "idx 파일은 같은 이름의 sub 파일이 옆에 있어야 합니다."),
        N_("변환은 재생하는 동안 백그라운드에서 진행되고, 영화 한 편에 보통 1~2분 걸립니다. 목록에 진행률이 보이고, 끝나면 영상을 다시 불러와 "
           "자막을 켭니다. 변환 중에 다른 자막을 고르면 변환을 멈춥니다."),
        N_("글자가 가끔 틀리거나 말줄임표가 빠질 수 있습니다. 같은 내용의 텍스트 자막이 있으면 그것을 고르는 편이 정확합니다."),
        N_("영어, 한국어, 중국어, 일본어, 러시아어와 스페인어, 프랑스어, 독일어 같은 여러 유럽 언어를 읽을 수 있습니다. "
           "아랍어, 태국어, 힌디어 등은 읽지 못해 \"{nolang}\"이 붙고 고를 수 없습니다."),
        N_("내장 DVB 자막에는 \"{unsupported}\"이 붙고 고를 수 없습니다. macOS 14와 Intel Mac에서는 그림 자막이 모두 그렇습니다."))),
    (N_("문제가 생겼을 때"), (
        N_("기기를 찾지 못하면 TV가 켜져 있는지, PC와 TV가 같은 공유기에 연결돼 있는지 확인하세요."),
        N_("macOS에서는 시스템 설정 → 개인정보 보호 및 보안 → 로컬 네트워크에서 허용했는지도 확인하세요."),
        N_("기기는 연결되는데 영상이 나오지 않으면 방화벽이 막았을 수 있습니다. TV는 PC의 8765 포트로 영상을 받으므로, "
           "개인 네트워크에서 CastPlayer를 허용하세요."),
        N_("큰 파일을 불러오는 데 오래 걸리면 {cancel}를 눌러 멈출 수 있습니다."),
        N_("문제를 알릴 때는 {options} → {log}을 켜고 같은 문제를 다시 일으킨 뒤, {open_logs}로 로그 파일을 복사해 두세요. "
           "{log}이 켜진 채 프로그램을 다시 켜면 이전 로그는 지워집니다."),
        N_("로그에는 TV와 PC의 IP 주소, TV 이름, 파일 이름과 경로가 들어 있을 수 있습니다. 올리기 전에 그 부분을 가리세요."))),
)


FORMATS = (   # (종류, (형식, 설명)들). 여는 영상 확장자가 모두 있는지는 자가검사가 확인한다
    (N_("영상"), (
        ("mp4, m4v", N_("가장 흔한 형식. H.264·HEVC 영상이면 대부분 {direct}")),
        ("mkv", N_("영화에 많이 쓰는 형식. H.264·HEVC 영상이면 화질 손실 없이 {remux}")),
        ("mov", N_("아이폰이나 카메라로 촬영한 동영상. mkv와 같은 방식으로 송출")),
        ("ts, m2ts", N_("방송 녹화나 블루레이 영상. H.264·HEVC는 mkv와 같은 방식, MPEG-2는 {transcode}")),
        ("webm", N_("웹에서 쓰는 형식. VP9·AV1 영상이므로 {transcode}")),
        ("avi, wmv, flv, mpg, mpeg", N_("오래된 형식. 대부분 {transcode}")))),
    (N_("자막"), (
        (", ".join(e.lstrip(".") for e in SUB_EXTS), N_("텍스트로 표시")),
        (N_("내장 텍스트 자막"), N_("텍스트로 표시")),
        ("sup, idx, PGS, VobSub", N_("텍스트로 변환해 표시")),
        (N_("내장 DVB 자막"), N_("지원 안 함")))),
    (N_("음성"), (
        ("AAC", N_("대부분 원본 유지")),
        ("MP3", N_("mp4를 원본 송출할 때만 유지, 그 외에는 스테레오로 변환")),
        (N_("Dolby, DTS, FLAC, Opus 등"), N_("스테레오로 변환")))),
)


def _p(*lines: str) -> str:
    return "<p>" + "<br>".join(lines) + "</p>"


class HelpWindow(QDialog):
    def __init__(self, parent: QWidget, shortcuts: Callable[[], list[tuple[str, str]]]) -> None:
        super().__init__(parent)
        self._shortcuts = shortcuts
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

    @staticmethod
    def _formats(names: dict[str, str]) -> str:
        """지원 형식 표: 종류 | 형식 | 설명. 종류 사이에만 선."""
        rows = []
        for n, (kind, items) in enumerate(FORMATS):
            for i, (what, how) in enumerate(items):
                line = "border-top: 1px solid @line; " if n and not i else ""
                rows.append(f'<tr><td style="{line}padding: 4px 16px 4px 0">{f"<b>{tr(kind)}</b>" if not i else ""}</td>'
                            f'<td width="30%" style="{line}padding: 4px 8px 4px 0">{tr(what)}</td>'
                            f'<td style="{line}padding: 4px 0">{tr(how, **names)}</td></tr>')
        return theme.qss('<table width="100%" cellspacing="0" style="border-collapse: collapse; margin-top: 8px">'
                         + "".join(rows) + "</table>")

    def _pages(self) -> list[tuple[str, str]]:
        """모든 주제의 (제목, HTML)."""
        names = {k: f"<b>{html.escape(tr(v))}</b>" for k, v in NAMES.items()}
        pages = [(tr(title), "".join(_p(tr(text, **names)) for text in texts)) for title, texts in TOPICS]
        doc, install = README[language()]
        pages[-1] = (pages[-1][0], pages[-1][1] + _p(
            f'<a href="{REPO}/blob/main/{doc}#{install}">{tr("설치와 방화벽 안내 (README)")}</a>',
            f'<a href="{REPO}/issues">{tr("문제 알리기 (GitHub Issues)")}</a>'))
        keys = "<table cellpadding='2'>" + "".join(
            f"<tr><td><b>{html.escape(k)}</b>&nbsp;&nbsp;&nbsp;</td><td>{html.escape(t)}</td></tr>"
            for k, t in self._shortcuts()) + "</table>"
        return [*pages, (tr("지원 형식"), self._formats(names)), (tr("단축키"), keys)]
