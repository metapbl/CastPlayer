"""메인 창.

스레드 규칙: 이 파일의 슬롯은 모두 UI 스레드에서 돈다.
바로 끝나는 호출(cm.pause, ctrl.seek 등)만 여기서 하고, load·set_audio는 TaskRunner로 보낸다.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable
from uuid import UUID

from PySide6.QtCore import QByteArray, QEvent, QLocale, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetrics, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QBoxLayout, QComboBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QMainWindow, QMessageBox, QProgressBar,
                               QPushButton, QSizePolicy, QSlider, QStackedWidget, QVBoxLayout,
                               QWidget)

from core.cast_manager import CastManager, DeviceInfo, PlaybackState
from core.config import AppConfig
from core.i18n import N_, language, set_language, startup_language, tr
from core.paths import app_dir, cache_dir
from core.planner import Mode, Plan, PlanError
from core.player import PlaybackController
from core.playlist import Playlist, PlaylistItem
from core.probe import MediaInfo
from core.subtitles import OCR_RUNNING, PENDING
from core.thumbs import thumbnail
from ui import macos, theme
from ui.bridge import CastBridge
from ui.dialogs import APP_NAME, ask_ip, confirm, show_about
from ui.help import HelpWindow
from ui.menus import build_menus, retranslate_menus
from ui.tasks import TaskRunner, stop_and_wait
from ui.tracks import audio_text, subtitle_text
from ui.widgets import SeekSlider, fmt_time

_LOGGER = logging.getLogger(__name__)
VIDEO_EXTS = (".mp4", ".mkv", ".avi", ".mov", ".ts", ".m2ts",
              ".webm", ".wmv", ".m4v", ".mpg", ".mpeg", ".flv")
DISCOVERY_WINDOW_MS = 8000      # mDNS는 끝 신호가 없어 이 시간 뒤 찾기 결과를 알림 (D120)
RESUME_SCAN_MS = 10_000          # 포기 뒤 그 기기가 보일 때까지 다시 찾는 간격 (D139)
AUTO_HOST_FALLBACK_MS = 8000     # mDNS로 마지막 기기를 못 찾으면 저장된 IP로 검색
SEEK_STEP, SEEK_COALESCE_MS = 5.0, 300
SEEK_BACK, SEEK_FWD = -10.0, 10.0   # 화면 버튼 (D093), 키 ←/→는 SEEK_STEP
SYNC_WAIT = 1.5                     # 자막 싱크 버튼: 마지막 입력 뒤 이 시간(초)에 한 번 다시 불러옴
VOL_STEP = 5

# 연결 상태: (표시 문구 키, 테마 색 이름)
ST_NONE, ST_BUSY, ST_OK, ST_LOST = (N_("미연결"), "muted"), (N_("연결 중"), "warn"), \
    (N_("연결됨"), "success"), (N_("끊김"), "danger")

H = 32                                                     # 버튼·입력 높이 (D076)
ICON_FONTS = ["Segoe Fluent Icons", "Segoe MDL2 Assets"]   # Windows 11, 없으면 10
GLYPH = {"play": "", "pause": "", "stop": "", "vol": "",
         "mute": "", "refresh": "", "back": "",
         "minus": "", "plus": "", "drop": ""}
FWD_ICON = 20                                              # 앞으로 10초 아이콘 크기(논리 px)


def _fwd_icon() -> QIcon:
    """글꼴에 "10초 앞으로"가 없어(ED3D는 30초) "10초 뒤로"의 화살표만 좌우로 뒤집고 숫자는
    그대로 그린다 (D093). 테마 글자색·꺼짐 색으로 두 벌."""
    app = QApplication.instance()
    dpr = app.devicePixelRatio() if isinstance(app, QApplication) else 1.0
    font = QFont()
    font.setFamilies(ICON_FONTS)
    font.setPixelSize(14)                                  # 다른 아이콘 버튼과 같은 크기
    rect, half = QRectF(0, 0, FWD_ICON, FWD_ICON), FWD_ICON / 2
    icon = QIcon()
    for mode, name in ((QIcon.Mode.Normal, "text"), (QIcon.Mode.Disabled, "faint")):
        pm = QPixmap(round(FWD_ICON * dpr), round(FWD_ICON * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setFont(font)
        p.setPen(QColor(theme.color(name)))
        p.setClipRect(QRectF(0, half, FWD_ICON, half))     # 아래쪽 숫자 "10"은 그대로
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, GLYPH["back"])
        p.setClipRect(QRectF(0, 0, FWD_ICON, half))        # 위쪽 화살표는 좌우 반전
        p.translate(FWD_ICON, 0)
        p.scale(-1, 1)
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, GLYPH["back"])
        p.end()
        icon.addPixmap(pm, mode)
    return icon


def _set_glyph(w: QPushButton | QLabel, name: str) -> None:
    """아이콘을 넣는다. Windows는 Segoe 글꼴 글자, macOS는 그림 (F11). "fwd"만 둘 다 그림."""
    w.setProperty("glyph", name)                           # _restyle이 새 테마 색으로 다시 넣음
    if sys.platform != "darwin" and name != "fwd":
        w.setText(GLYPH[name])
    elif isinstance(w, QLabel):
        w.setPixmap(macos.pixmap(name, 28, "muted"))
    else:
        size = FWD_ICON if name in ("fwd", "back", "vol", "mute") else 16
        w.setText("")
        w.setIconSize(QSize(size, size))
        w.setIcon(macos.icon(name, size, w.property("role") == "primary") if sys.platform == "darwin" else _fwd_icon())


QSS = """
QWidget#root { background: @base; }
QFrame#card { background: @surface; border: 1px solid @line2; border-radius: 10px; }
QFrame#drop { border: 1px dashed @faint; border-radius: 8px; }
QLabel#title { font-size: 15px; font-weight: bold; color: @text; }
QLabel#title[big="true"] { font-size: 19px; }
QLabel#sub, QLabel#field, QLabel#drop_icon { color: @muted; }
QPushButton[icon_btn="true"] { padding: 0; }
QPushButton#big { border-radius: 20px; }
QPushButton#logBadge { background: transparent; color: @text2; border: 1px solid @line2; border-radius: 4px; padding: 0 8px; }
QPushButton#logBadge:hover { background: @raised; }
QPushButton#logBadge:focus { border: 1px solid @accent; padding: 0 8px; }
"""


def _plan_text(plan: Plan, info: MediaInfo) -> str:
    """송출 방식을 읽기 쉬운 한 줄로. 자세한 이유는 풍선 도움말(plan.summary)."""
    ext = info.path.suffix.lstrip(".").upper() or tr("파일")
    how = {Mode.DIRECT: tr("{ext} 원본 송출", ext=ext),
           Mode.REMUX: tr("{ext} → HLS 변환", ext=ext),
           Mode.TRANSCODE: tr("{ext} → HLS 재인코딩", ext=ext)}[plan.mode]
    video = tr("영상 원본") if plan.video_copy else tr("영상 재인코딩")
    if plan.fps_cap:
        video += f" {float(plan.fps_cap):.0f}fps"
    audio = (tr("음성 없음") if plan.audio is None
             else tr("음성 원본") if plan.audio_copy else tr("음성 AAC 2ch로 변환"))
    return " | ".join((how, video, audio))   # 가운뎃점은 작은 글씨에서 구분이 안 보임


LANG_FONTS = {   # 화면 언어의 표준 UI 글꼴 (Windows, macOS). 없는 글꼴은 Qt가 건너뜀 (D128)
    "ja": ("Yu Gothic UI", "Hiragino Sans"),
    "zh_CN": ("Microsoft YaHei UI", "PingFang SC"),
}


def apply_language_font(app: QApplication) -> None:
    """지금 화면 언어의 글꼴을 앞에, 시스템 기본 글꼴을 끝에 (D128).
    시스템 글꼴에 없는 글자를 Qt가 다른 언어 글꼴(예: SimSun)로 채워 모양이 섞이는 것을 막음."""
    f = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont)
    f.setFamilies([*LANG_FONTS.get(language(), ()), f.family()])
    app.setFont(f)


class _Cover(QWidget):
    """썸네일: 그림 비율 그대로, 자르지 않고 받은 공간의 가로나 세로 최대까지. 나머지는 배경 (D119)."""
    MIN_H = 48                      # 이보다 낮으면 숨김 [AI]

    def __init__(self) -> None:
        super().__init__()
        self._src: QPixmap | None = None
        self.left = False               # 옆 칸에서는 왼쪽 정렬 (카드 안쪽 선에 맞춤, D124)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)

    def set_pixmap(self, pm: QPixmap | None) -> None:
        self._src = pm
        self.update()

    def showing(self) -> bool:
        return self._src is not None and self.isVisible() and self.height() >= self.MIN_H

    def target_rect(self) -> QRect:
        """그림을 그릴 자리 (세로 가운데, 가로는 가운데 또는 왼쪽)."""
        if not self._src:
            return QRect()
        s = self._src.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        x = 0 if self.left else (self.width() - s.width()) // 2
        return QRect(x, (self.height() - s.height()) // 2,
                     s.width(), s.height())

    def paintEvent(self, _e) -> None:  # noqa: N802 (Qt)
        if not (self._src and self.height() >= self.MIN_H and self.width() > 0):
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(self.target_rect(), self._src)


class _FilePage(QWidget):
    """파일이 열린 윗칸: 글자 아래가 넉넉하면 글자 위·썸네일 아래, 낮으면 썸네일을 왼쪽 고정 폭 칸에 (D124)."""
    SIDE_W = 160                    # 옆 칸 폭: 16:9면 160×90. 파일이 바뀌어도 글자 자리가 같게 고정 [AI]
    STACK_MIN = 180                 # 글자 아래 남는 높이가 옆 칸 16:9 높이(90)의 2배 이상이면 위아래 [AI]

    def __init__(self, info: QWidget, thumb: _Cover) -> None:
        super().__init__()
        self.info, self.thumb = info, thumb
        self.box = QBoxLayout(QBoxLayout.Direction.TopToBottom, self)
        self.box.setContentsMargins(0, 8, 0, 8)
        self.box.addWidget(info)
        self.box.addWidget(thumb)
        self.stacked: bool | None = None
        self._arrange(True)

    def _arrange(self, stacked: bool) -> None:
        if stacked == self.stacked:
            return
        self.stacked = stacked
        b = self.box
        b.setDirection(QBoxLayout.Direction.TopToBottom if stacked
                       else QBoxLayout.Direction.RightToLeft)       # 옆: 첫 항목(글자)이 오른쪽
        b.setSpacing(8 if stacked else 12)
        b.setStretchFactor(self.info, 0 if stacked else 1)
        b.setStretchFactor(self.thumb, 1 if stacked else 0)
        b.setAlignment(self.info, Qt.AlignmentFlag.AlignTop if stacked else Qt.AlignmentFlag.AlignVCenter)
        self.thumb.left = not stacked
        pol = QSizePolicy.Policy
        self.thumb.setSizePolicy(pol.Ignored if stacked else pol.Fixed, pol.Ignored)  # Ignored면 고정 폭도 0으로 셈
        if stacked:
            self.thumb.setMinimumWidth(0)
            self.thumb.setMaximumWidth(16777215)                    # QWIDGETSIZE_MAX
        else:
            self.thumb.setFixedWidth(self.SIDE_W)
        b.activate()        # 창의 resizeEvent(파일 이름 줄임)가 바뀐 너비를 보도록 바로 적용

    def resizeEvent(self, e) -> None:  # noqa: N802 (Qt)
        m = self.box.contentsMargins()
        room = self.height() - m.top() - m.bottom() - self.info.sizeHint().height() - 8
        self._arrange(room >= self.STACK_MIN)
        super().resizeEvent(e)


class MainWindow(QMainWindow):
    thumb_ready = Signal(str, bytes)   # 영상 경로, 썸네일 JPEG(b"" = 실패) — 작업 스레드에서 보냄

    def __init__(self, cfg: AppConfig, cm: CastManager, ctrl: PlaybackController,
                 bridge: CastBridge, set_log: Callable[[bool], str | None],
                 log_error: str | None, verbose: bool = False) -> None:
        super().__init__()
        self.cfg, self.cm, self.ctrl, self.bridge = cfg, cm, ctrl, bridge
        self._set_log = set_log
        self.tasks = TaskRunner(self)
        self.playlist = Playlist()
        self._conn = ST_NONE
        self._state = "IDLE"               # 수신기 플레이어 상태
        self._last_pos = 0.0
        self._expect_disconnect = False    # 우리가 끊는 중 (자동 재연결 안 함)
        self._auto_tried = False
        self._reconnect_uuid: UUID | None = None
        self._resume_uuid: UUID | None = None    # 다시 연결을 포기한 기기 → [이어서 재생] (D139, D140)
        self._resume_seen = False                # 포기한 뒤 그 기기가 검색에 다시 보였음
        self._seek_acc = 0.0
        self._vol_updating = False
        self._conn_extra: tuple[str, dict] = ("", {})   # 연결 상태 뒤 글 (키, 채울 값)
        self._err = False                  # 상태줄 글이 오류 → 경고색
        self._title = ""                   # 연 파일 이름 (줄이기 전)
        self._load_step: tuple[str, int] | None = None   # 불러오기 단계 (키, %)
        self._verbose = verbose            # -v 실행 (로그 표시, D122)
        self._scan_gen = 0                 # 기기 찾기 회차 (D120). 늦게 온 타이머 무시
        self._scanning = False
        self._scan_seen: set[UUID] = set()

        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        self.resize(680, 0)
        self._build_ui()
        self.state_label = QLabel()          # 상태줄 오른쪽 지금 상태 (D114)
        self.statusBar().addPermanentWidget(self.state_label)
        self.log_sep = QFrame()              # 상태 글자와 로그 배지 사이 (D136)
        self.log_sep.setFrameShape(QFrame.Shape.VLine)
        self.statusBar().addPermanentWidget(self.log_sep)
        self.log_badge = QPushButton()       # 로그 기록 중 배지, 누르면 로그 폴더 (D122, D136)
        self.log_badge.setObjectName("logBadge")
        self.log_badge.clicked.connect(self._open_logs)
        self.statusBar().addPermanentWidget(self.log_badge)
        self._log_on = False
        self._help: HelpWindow | None = None
        self._retranslate()
        self.acts = build_menus(self, cfg.auto_connect, cfg.log_file or verbose, cfg.theme, cfg.language)
        self.acts.log_file.setEnabled(not verbose)   # -v는 옵션과 무관하게 기록 → 기록 중으로 보이고 못 바꿈 (D133)
        self._wire()
        if cfg.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(cfg.window_geometry.encode()))

        self._poll = QTimer(self, interval=500)
        self._poll.timeout.connect(self._on_poll)
        self._poll.start()
        self._seek_timer = QTimer(self, singleShot=True, interval=SEEK_COALESCE_MS)
        self._seek_timer.timeout.connect(self._flush_seek)
        self._set_conn(ST_NONE)            # 연결 표시를 처음부터 보임 (F1-3)
        cm.start_discovery()
        self._start_scan()
        if log_error:                       # 찾기 알림보다 뒤에 → 오류가 보이게
            self._msg(log_error, error=True)
        self._show_log(not log_error and (verbose or cfg.log_file))
        if cfg.auto_connect and cfg.last_device_uuid and cfg.last_device_host:
            QTimer.singleShot(AUTO_HOST_FALLBACK_MS, self._auto_host_fallback)

    # ================= 화면 =================
    def _build_ui(self) -> None:
        """A안 (D076): 기기 / 미디어 / 트랙 카드. 높이 H, 오른쪽 끝 한 선."""
        def btn(text: str, tip: str = "", width: int = 96, role: str = "") -> QPushButton:
            b = QPushButton(text)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setFixedHeight(H)
            b.setMinimumWidth(width)          # 글자가 긴 언어에서는 넓어짐 (D095)
            if tip:
                b.setToolTip(tip)
            if role:
                b.setProperty("role", role)
            return b

        def icon(glyph: str, tip: str, size: int = H, role: str = "") -> QPushButton:
            b = btn("", tip, size, role)
            _set_glyph(b, glyph)
            b.setFixedSize(size, size)
            b.setProperty("icon_btn", True)
            f = QFont()
            f.setFamilies(ICON_FONTS)
            f.setPixelSize(16 if size > H else 14)
            b.setFont(f)
            return b

        def label(text: str = "", name: str = "", width: int = 0,
                  align: Qt.AlignmentFlag | None = None) -> QLabel:
            lb = QLabel(text)
            if name:
                lb.setObjectName(name)
            if width:
                lb.setFixedWidth(width)
            if align is not None:
                lb.setAlignment(align)
            return lb

        def combo() -> QComboBox:
            c = QComboBox()
            c.setFixedHeight(H)
            c.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            c.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
            return c

        def card(parent: QVBoxLayout, stretch: int = 0) -> QVBoxLayout:
            f = QFrame()
            f.setObjectName("card")
            v = QVBoxLayout(f)
            v.setContentsMargins(16, 14, 16, 14)
            v.setSpacing(10)
            parent.addWidget(f, stretch)
            return v

        def hbox(*ws, spacing: int = 8) -> QHBoxLayout:
            h = QHBoxLayout()
            h.setSpacing(spacing)
            for w in ws:
                if w is None:
                    h.addStretch(1)
                elif isinstance(w, tuple):
                    h.addWidget(*w)
                else:
                    h.addWidget(w)
            return h

        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        center = Qt.AlignmentFlag.AlignCenter
        root = QVBoxLayout()
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(12)

        # 기기
        self.conn_label = label()
        self.dev_combo = combo()
        self.dev_combo.setMinimumWidth(160)
        self.btn_rescan = icon("refresh", "")
        self.btn_connect = btn("")
        dv_card = card(root)
        dv_card.addLayout(hbox(self.conn_label, (self.dev_combo, 1), self.btn_rescan,
                               self.btn_connect))
        self.device_card = dv_card.parentWidget()

        # 미디어: 윗칸 한 자리를 끌어다 놓기 영역 / 파일 정보가 번갈아 씀 → 상태와 무관하게 같은
        # 높이 (D091). 창을 세로로 늘리면 이 윗칸만 커짐 (D094)
        mv = card(root, 1)
        self.media_card = mv.parentWidget()
        self.media_slot = QStackedWidget()
        self.drop = QFrame()
        self.drop.setObjectName("drop")
        dv = QVBoxLayout(self.drop)
        dv.setContentsMargins(16, 8, 16, 8)
        dv.setSpacing(8)
        drop_icon = label("", "drop_icon", align=center)
        _set_glyph(drop_icon, "drop")
        f = QFont()
        f.setFamilies(ICON_FONTS)
        f.setPixelSize(28)
        drop_icon.setFont(f)
        self.drop_hint = label("", "sub", align=center)
        self.btn_open_big = btn("", QKeySequence("Ctrl+O").toString(QKeySequence.SequenceFormat.NativeText), 112, "primary")
        dv.addStretch(1)                    # 한 줄로 가운데에 모임 (최소 높이를 낮게, D118)
        dv.addLayout(hbox(None, drop_icon, self.drop_hint, self.btn_open_big, None))
        dv.addStretch(1)
        self.media_slot.addWidget(self.drop)

        self.info_box = QWidget()
        self.file_label = label("", "title")
        self.plan_label = label("", "sub")
        for lb in (self.file_label, self.plan_label):
            lb.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.plan_label.setWordWrap(True)      # 긴 언어·좁은 창에서 잘리지 않고 다음 줄로
        self.thumb_label = _Cover()          # 배치는 _FilePage (D124)

        self.load_box = QWidget()
        self.load_stage = label("", "sub")
        self.load_bar = QProgressBar()
        self.load_bar.setRange(0, 100)
        self.load_pct = label("", "sub", 40, right)
        self.btn_cancel = btn("", "Esc", 72)
        lh = hbox(self.load_stage, (self.load_bar, 1), self.load_pct, self.btn_cancel)
        lh.setContentsMargins(0, 0, 0, 0)
        self.load_box.setLayout(lh)
        self.line2 = QStackedWidget()        # 송출 방식 / 불러오기 진행 — 높이는 둘 중 큰 쪽 (D091)
        self.line2.addWidget(self.plan_label)
        self.line2.addWidget(self.load_box)
        self.file_label.ensurePolished()     # 큰 창의 큰 글꼴(19px, D096) 기준으로 높이 고정 → 카드가 흔들리지 않음
        big_font = QFont(self.file_label.font())
        big_font.setPixelSize(19)
        self.file_label.setMinimumHeight(QFontMetrics(big_font).height())
        self.plan_label.ensurePolished()     # 줄바꿈 높이가 상태마다 달라 카드가 흔들리지 않게 고정
        self.line2.setFixedHeight(max(self.load_box.sizeHint().height(),
                                      2 * self.plan_label.fontMetrics().lineSpacing()))
        tv = QVBoxLayout(self.info_box)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.setSpacing(2)
        tv.addWidget(self.file_label)
        tv.addWidget(self.line2)
        self.file_page = _FilePage(self.info_box, self.thumb_label)
        self.media_slot.addWidget(self.file_page)
        mv.addWidget(self.media_slot, 1)

        self.pos_label = label("00:00", "sub", 56)
        self.dur_label = label("00:00", "sub", 56, right)
        self.seek = SeekSlider()
        self.seek.setFixedHeight(H)
        mv.addLayout(hbox(self.pos_label, (self.seek, 1), self.dur_label, spacing=10))

        self.btn_back = icon("back", "")
        self.btn_play = icon("play", "", 40, "primary")
        self.btn_play.setObjectName("big")
        self.btn_fwd = icon("fwd", "")
        self.btn_stop = icon("stop", "")
        self.btn_mute = icon("vol", "")
        self.btn_mute.setCheckable(True)
        self.vol = QSlider(Qt.Orientation.Horizontal)
        self.vol.setRange(0, 100)
        self.vol.setFixedSize(140, H)
        self.vol.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.vol_label = label("", "sub", 40, right)
        mv.addLayout(hbox(self.btn_back, self.btn_play, self.btn_fwd, self.btn_stop, None,
                          self.btn_mute, self.vol, self.vol_label))

        # 트랙
        self.audio_combo, self.sub_combo = combo(), combo()
        self.btn_scale_dn = icon("minus", "")
        self.btn_scale_up = icon("plus", "")
        self.scale_label = label("", "", 64, center)
        self.btn_sync_dn = icon("minus", "")
        self.btn_sync_up = icon("plus", "")
        self.sync_label = label("", "", 64, center)
        g = QGridLayout()
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(10)
        self.lbl_audio, self.lbl_sub = label("", "field"), label("", "field")   # 너비는 언어마다 다름
        self.lbl_scale, self.lbl_sync = label("", "field"), label("", "field")
        g.addWidget(self.lbl_audio, 0, 0)
        g.addWidget(self.audio_combo, 0, 1, 1, 4)
        g.addWidget(self.lbl_sub, 1, 0)
        g.addWidget(self.sub_combo, 1, 1, 1, 4)
        g.addWidget(self.lbl_scale, 2, 0)
        g.addLayout(hbox(self.btn_scale_dn, self.scale_label, self.btn_scale_up, spacing=6),
                    2, 1)
        g.setColumnStretch(2, 1)
        g.addWidget(self.lbl_sync, 2, 3)
        g.addLayout(hbox(self.btn_sync_dn, self.sync_label, self.btn_sync_up, spacing=6),
                    2, 4)
        tr_card = card(root)
        tr_card.addLayout(g)
        self.track_card = tr_card.parentWidget()

        w = QWidget()
        w.setObjectName("root")
        w.setLayout(root)
        self.setCentralWidget(w)
        self.setStyleSheet(theme.qss(QSS))
        self.scale_label.setText(f"{self.ctrl.subtitle_scale:.1f}")
        self._set_volume_ui(self.cfg.volume, False)

    def _retranslate(self) -> None:
        """고정 글자를 현재 언어로 넣는다. 상태에 따라 바뀌는 글자는 _update_ui 등이 넣는다 (D085)."""
        self.btn_rescan.setToolTip(tr("기기 다시 찾기 (F5)"))
        self.btn_open_big.setText(tr("파일 열기"))
        self.btn_cancel.setText(tr("취소"))
        self.btn_back.setToolTip(tr("{n}초 뒤로", n=f"{-SEEK_BACK:.0f}"))
        self.btn_play.setToolTip(tr("재생 / 일시정지 (Space)"))
        self.btn_fwd.setToolTip(tr("{n}초 앞으로", n=f"{SEEK_FWD:.0f}"))
        self.btn_stop.setToolTip(tr("정지 (S) · TV 플레이어 종료"))
        self.btn_mute.setToolTip(tr("음소거 (M)"))
        self.btn_scale_dn.setToolTip(tr("자막 작게"))
        self.btn_scale_up.setToolTip(tr("자막 크게"))
        tip = N_("자막 싱크 {sign} 0.5초 (Shift+클릭: 0.1초)")
        self.btn_sync_dn.setToolTip(tr(tip, sign="−"))
        self.btn_sync_up.setToolTip(tr(tip, sign="+"))
        for lb, key in ((self.lbl_audio, N_("음성")), (self.lbl_sub, N_("자막")),
                        (self.lbl_scale, N_("자막 크기")), (self.lbl_sync, N_("자막 싱크"))):
            lb.setText(tr(key))
        self._show_sync()

    def _wire(self) -> None:
        b, a = self.bridge, self.acts
        b.devices_changed.connect(self._on_devices)
        b.connected.connect(self._on_connected)
        b.connection_failed.connect(self._on_connect_failed)
        b.disconnected.connect(self._on_disconnected)
        b.connection_lost.connect(self._on_lost)
        b.media_status.connect(self._on_status)
        b.volume.connect(self._on_volume)
        b.subtitles.connect(self._on_subtitles)
        b.reload.connect(self._on_reload)    # 메서드로 연결 → 작업 스레드에서 와도 화면 스레드에서 실행
        b.other_app.connect(self._on_other_app)
        b.finished.connect(lambda: self._on_playback_end(N_("재생 완료")))
        b.app_closed.connect(lambda: self._on_playback_end(N_("TV에서 플레이어가 종료되었습니다.")))
        b.load_failed.connect(lambda c, n: self._msg(tr("불러오기 실패: {name} ({code})",
                                                        name=n, code=c), error=True))
        b.error.connect(lambda m: self._msg(m, error=True))

        self.tasks.progress.connect(self._on_progress)
        self.tasks.succeeded.connect(self._on_task_ok)
        self.tasks.failed.connect(self._on_task_fail)
        self.tasks.cancelled.connect(self._on_task_cancel)
        self.thumb_ready.connect(self._on_thumb)
        self.btn_cancel.clicked.connect(self.tasks.cancel)
        self.tasks.started.connect(lambda _k: self._update_ui())

        self.btn_connect.clicked.connect(self._connect_toggle)
        self.dev_combo.currentIndexChanged.connect(lambda _i: self._update_ui())
        self.btn_rescan.clicked.connect(self._rescan)
        self.btn_open_big.clicked.connect(self._open_dialog)
        self.btn_play.clicked.connect(self._toggle_play)
        self.btn_stop.clicked.connect(self._stop)
        self.btn_back.clicked.connect(lambda: self._nudge(SEEK_BACK))
        self.btn_fwd.clicked.connect(lambda: self._nudge(SEEK_FWD))
        self.btn_mute.toggled.connect(self._on_mute)
        self.vol.valueChanged.connect(self._on_vol_slider)
        self.seek.seek_requested.connect(self._seek_to)
        self.seek.preview.connect(lambda s: self.pos_label.setText(fmt_time(s)))
        self.audio_combo.activated.connect(self._on_audio_pick)
        self.sub_combo.activated.connect(self._on_sub_pick)
        self.btn_scale_dn.clicked.connect(lambda: self._scale(-0.1))
        self.btn_scale_up.clicked.connect(lambda: self._scale(+0.1))
        self.btn_sync_dn.clicked.connect(lambda: self._sync(-1))
        self.btn_sync_up.clicked.connect(lambda: self._sync(+1))

        a.open_file.triggered.connect(self._open_dialog)
        a.rescan.triggered.connect(self._rescan)
        a.add_ip.triggered.connect(self._add_ip)
        a.disconnect.triggered.connect(self._user_disconnect)
        a.quit.triggered.connect(self.close)
        a.auto_connect.toggled.connect(self._set_auto)
        for mode, act in a.themes.items():
            act.triggered.connect(lambda _c=False, m=mode: self._set_theme(m))
        for code, act in a.languages.items():
            act.triggered.connect(lambda _c=False, c=code: self._set_language(c))
        theme.notifier.changed.connect(self._restyle)
        self._sync_theme_menu()
        a.log_file.toggled.connect(self._toggle_log)
        a.open_logs.triggered.connect(self._open_logs)
        a.clear_cache.triggered.connect(self._clear_cache)
        a.help.triggered.connect(self._show_help)
        a.about.triggered.connect(lambda: show_about(self, self.ctrl.detector.get(0)))

        # M·S는 버튼이 비활성이어도 단축키가 동작하므로 연결 상태를 직접 확인
        for key, fn in (("Space", self._toggle_play), ("Left", lambda: self._nudge(-SEEK_STEP)),
                        ("Right", lambda: self._nudge(SEEK_STEP)),
                        ("Up", lambda: self._vol_step(VOL_STEP)),
                        ("Down", lambda: self._vol_step(-VOL_STEP)),
                        ("M", lambda: self._connected and self.btn_mute.toggle()),
                        ("S", lambda: self._connected and self._stop()),
                        ("Escape", self.tasks.cancel)):
            QShortcut(QKeySequence(key), self).activated.connect(fn)

    def _show_help(self) -> None:
        """도움말 창은 하나, 본 창을 막지 않음. 대화상자가 떠 있으면 열지 않음 (D172)."""
        if QApplication.activeModalWidget() is not None:
            return
        if self._help is None:
            self._help = HelpWindow(self, self._shortcuts)
        self._help.show()
        self._help.raise_()
        self._help.activateWindow()

    def _shortcuts(self) -> list[tuple[str, str]]:
        """도움말의 단축키 표: (이 OS의 키 표기, 설명). 메뉴 단축키는 메뉴에서 읽는다."""
        def key(k: str | QKeySequence) -> str:
            seq = QKeySequence(k)
            return {"Left": "←", "Right": "→", "Up": "↑", "Down": "↓"}.get(
                seq.toString(), seq.toString(QKeySequence.SequenceFormat.NativeText))
        a = self.acts
        return [(key("Space"), tr("재생 / 일시정지")),
                (f"{key('Left')} / {key('Right')}", tr("5초 뒤로 / 앞으로")),
                (f"{key('Up')} / {key('Down')}", tr("볼륨 ±5%")),
                (key("M"), tr("음소거 전환")), (key("S"), tr("정지 (TV 플레이어 종료)")),
                (key(a.open_file.shortcut()), tr("파일 열기")), (key(a.rescan.shortcut()), tr("기기 다시 찾기")),
                (key(a.help.shortcut()), tr("도움말")), (key(a.quit.shortcut()), tr("프로그램 종료")),
                (key("Esc"), tr("불러오기·음성 변경 취소")),
                (tr("Shift+클릭"), tr("자막 싱크 버튼을 0.1초 단위로"))]

    # ================= 상태 반영 =================
    def _msg(self, text: str, error: bool = False) -> None:
        self._err = error
        self._paint_status()
        self.statusBar().showMessage(text, 0 if error else 8000)
        if error:
            _LOGGER.warning("UI 알림: %s", text)

    def _paint_status(self) -> None:
        self.statusBar().setStyleSheet(
            theme.qss("QStatusBar { color: @danger; }") if self._err else "")

    def _set_conn(self, st: tuple[str, str], extra: str = "", **kw: object) -> None:
        """extra는 번역 키, kw는 채울 값. 언어가 바뀌면 같은 값으로 다시 그린다."""
        self._conn, self._conn_extra = st, (extra, kw)
        text = tr(st[0]) + (tr(extra, **kw) if extra else "")
        self.conn_label.setText(
            f"<span style='color:{theme.color(st[1])}'>●</span>&nbsp;{text}")
        self._update_ui()

    def _restyle(self) -> None:
        """테마가 바뀌면 이 창이 직접 넣은 색을 다시 칠한다."""
        self.setStyleSheet(theme.qss(QSS))
        for w in (*self.findChildren(QPushButton), *self.findChildren(QLabel)):
            if w.property("glyph"):
                _set_glyph(w, w.property("glyph"))
        self._paint_status()
        self._set_conn(self._conn, self._conn_extra[0], **self._conn_extra[1])
        self._sync_theme_menu()

    def _sync_theme_menu(self) -> None:
        """고대비면 OS 색이 우선이라 테마 선택을 끄고 이유를 보인다 (D143)."""
        on = theme.high_contrast()
        self.acts.theme_group.setEnabled(not on)
        self.acts.contrast_note.setVisible(on)
        self.acts.contrast_sep.setVisible(on)

    def _set_title(self, name: str) -> None:
        self._title = name
        self.file_label.setToolTip(name)
        self._elide_title()

    def _elide_title(self) -> None:
        fm = self.file_label.fontMetrics()
        self.file_label.setText(fm.elidedText(self._title, Qt.TextElideMode.ElideMiddle,
                                              max(40, self.file_label.width())))

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        big = self.media_slot.height() >= 2 * self.media_slot.minimumSizeHint().height()
        if self.file_label.property("big") != big:      # 창이 크면 파일 이름을 조금 크게 (D096)
            self.file_label.setProperty("big", big)
            self.file_label.style().unpolish(self.file_label)
            self.file_label.style().polish(self.file_label)
        self._elide_title()

    def _show_thumb(self, data: bytes) -> None:
        """썸네일 그림을 바꾼다 (b"" = 없음). 보일지는 남은 공간으로 정함. 파일로 남기지 않음 (D102)."""
        pm = QPixmap()
        ok = bool(data) and pm.loadFromData(data)
        self.thumb_label.set_pixmap(pm if ok else None)
        self.thumb_label.setVisible(ok)          # 없으면 옆 칸도 비우지 않고 글자가 왼쪽부터
        self.file_page.box.activate()            # 바뀐 글자 너비로 파일 이름을 다시 줄임
        self._elide_title()

    def _on_thumb(self, video: str, data: bytes) -> None:
        info = self.ctrl.info
        if info is not None and str(info.path) == video:    # 그사이 다른 파일을 열었으면 버림
            self._show_thumb(data)

    @property
    def _connected(self) -> bool:
        return self._conn is ST_OK

    def _update_ui(self) -> None:
        busy = self.tasks.busy is not None
        loaded = self.ctrl.info is not None
        ok = self._connected
        self.btn_open_big.setEnabled(ok and not busy)
        has_file = loaded or bool(self._title)
        self.media_slot.setCurrentIndex(1 if has_file else 0)
        self.drop_hint.setText(tr("동영상 파일을 여기에 끌어다 놓으세요") if ok
                               else tr("먼저 기기를 연결하세요"))
        dev = self.cm.device
        here = dev is not None and self.dev_combo.currentData() == dev.uuid
        resume = (dev is None and self._resume_seen and self.ctrl.lost_point is not None
                  and self.dev_combo.currentData() == self._resume_uuid)   # 포기 뒤 다시 보임 (D139, D140)
        self.btn_connect.setText(tr("연결 해제") if here else tr("이어서 재생") if resume else tr("연결"))
        self.acts.open_file.setEnabled(ok and not busy)
        self.acts.disconnect.setEnabled(self.cm.device is not None)
        self.acts.clear_cache.setEnabled(not self.ctrl.active and not busy)
        ctl = ok and loaded and not busy
        for w in (self.btn_play, self.btn_stop, self.btn_back, self.btn_fwd, self.seek,
                  self.audio_combo, self.sub_combo, self.btn_scale_dn, self.btn_scale_up):
            w.setEnabled(ctl)
        sub_on = ctl and self.ctrl.subtitle is not None
        self.btn_sync_dn.setEnabled(sub_on)
        self.btn_sync_up.setEnabled(sub_on)
        for w in (self.vol, self.btn_mute):
            w.setEnabled(ok)
        playing = self.ctrl.active and self._state in ("PLAYING", "BUFFERING")
        _set_glyph(self.btn_play, "pause" if playing else "play")
        self.setAcceptDrops(ok and not busy)
        self._show_state()

    def _show_state(self) -> None:
        """상태줄 오른쪽: 불러오는 중·재생 중·일시정지·버퍼링 중·정지·다시 연결 중 (+ 자막 추출 %) (D114)."""
        if self.tasks.busy:
            text = tr("불러오는 중")
            if self._load_step:
                text += f" · {tr(self._load_step[0])} {self._load_step[1]}%"
        elif self._conn is ST_LOST:
            text = tr("다시 연결 중")
        elif not self.ctrl.info:
            text = ""
        elif not self.ctrl.active:
            text = tr("정지")
        else:
            text = {"PLAYING": tr("재생 중"), "PAUSED": tr("일시정지"),
                    "BUFFERING": tr("버퍼링 중")}.get(self._state, tr("불러오는 중"))
        if not text and self._scanning:
            text = tr("기기 찾는 중 · {n}대", n=len(self._scan_seen))
        if text and self.ctrl.extracting_subs:
            text += " · " + tr("자막 추출 {n}%", n=self.ctrl.sub_progress)
        self.state_label.setText(text)

    def _fill_tracks(self) -> None:
        info, plan = self.ctrl.info, self.ctrl.plan
        self.audio_combo.clear()
        for a in info.audio if info else ():
            self.audio_combo.addItem(audio_text(a), a.order)
            if a.title:                             # 트랙 제목은 풍선 도움말 (D096)
                self.audio_combo.setItemData(self.audio_combo.count() - 1, a.title,
                                             Qt.ItemDataRole.ToolTipRole)
        if plan and plan.audio is not None:
            self.audio_combo.setCurrentIndex(plan.audio.order)
        self.sub_combo.clear()
        self.sub_combo.addItem(tr("끄기"), 0)
        subs, cur = self.ctrl.subs, self.ctrl.subtitle
        key = self.ctrl.item.subtitle_key if self.ctrl.item else None   # 변환 중인 그림 자막도 선택으로 보임
        for n, t in enumerate(subs.tracks if subs else [], 1):
            pct = self.ctrl.ocr_progress if t.note == OCR_RUNNING else self.ctrl.sub_progress
            self.sub_combo.addItem(subtitle_text(t, pct), n)
            if t.stream_title:
                self.sub_combo.setItemData(n, t.stream_title, Qt.ItemDataRole.ToolTipRole)
            if not t.selectable:                    # 회색 비활성, 자리만 남김
                self.sub_combo.model().item(n).setEnabled(False)  # pyright: ignore[reportAttributeAccessIssue]  # 기본 모델은 QStandardItemModel
            if cur is t or t.key == key:
                self.sub_combo.setCurrentIndex(n)
        self._show_sync()

    def _on_subtitles(self, state: str, pct: int) -> None:
        """내장 자막 뒤에서 추출 (D109): 진행률은 글자만 바꾸고, 끝나거나 멈추면 목록을 다시 채움."""
        if state in ("progress", "ocr"):            # ocr: 그림 자막 변환 진행 (D147)
            note = PENDING if state == "progress" else OCR_RUNNING
            for n, t in enumerate(self.ctrl.subs.tracks if self.ctrl.subs else [], 1):
                if t.note == note:
                    self.sub_combo.setItemText(n, subtitle_text(t, pct))
            self._show_state()
            return
        self._fill_tracks()
        if state == "ready":
            self._msg(tr("내장 자막을 준비했습니다."))

    def _show_plan(self) -> None:
        p, info = self.ctrl.plan, self.ctrl.info
        if info is not None:
            self._set_title(info.path.name)
        self.plan_label.setText(_plan_text(p, info) if p and info else "")
        self.plan_label.setToolTip(p.summary if p else "")

    def _show_sync(self) -> None:
        t, subs = self.ctrl.subtitle, self.ctrl.subs
        d = subs.delay(t.track_id) if (t and subs) else 0.0
        self.sync_label.setText(tr("{n}초", n=f"{d:+.1f}"))

    # ================= 기기 =================
    def _on_devices(self, devs: list[DeviceInfo]) -> None:
        if self._resume_uuid is not None and any(d.uuid == self._resume_uuid for d in devs):
            self._resume_seen = True             # 포기 뒤 온 목록에 그 기기 → [이어서 재생] (D139)
        if self._scanning:                   # 새로 나타난 기기마다 알림 (D120)
            for d in devs:
                if d.uuid not in self._scan_seen:
                    self._scan_seen.add(d.uuid)
                    self._msg(tr("기기를 찾았습니다: {name}", name=d.name))
        cur = self.dev_combo.currentData()
        self.dev_combo.clear()
        for d in devs:
            self.dev_combo.addItem(d.name, d.uuid)
            self.dev_combo.setItemData(self.dev_combo.count() - 1, d.host,
                                       Qt.ItemDataRole.ToolTipRole)
        target = self.cm.device.uuid if self.cm.device else (cur or self._saved_uuid())
        idx = self.dev_combo.findData(target)
        if idx >= 0:
            self.dev_combo.setCurrentIndex(idx)
        if self.cm.device is not None or self._conn is ST_BUSY:
            return
        uuids = {d.uuid for d in devs}
        # 시작 시 자동 연결 (끊긴 뒤 다시 연결은 CastManager가 120초까지, D137) (UUID로 찾음 → 발견된 최신 IP로 연결)
        saved = self._saved_uuid()
        if self.cfg.auto_connect and not self._auto_tried and saved is not None and saved in uuids:
            self._auto_tried = True
            self._connect(saved)

    def _saved_uuid(self) -> UUID | None:
        try:
            return UUID(self.cfg.last_device_uuid) if self.cfg.last_device_uuid else None
        except ValueError:
            return None

    def _auto_host_fallback(self) -> None:
        """mDNS로 못 찾으면 저장된 IP로 검색. 그 IP의 기기 UUID가 같아야 연결된다
        (공유기가 IP를 다른 장비에 줬을 수 있음)."""
        host = self.cfg.last_device_host
        if self._auto_tried or self.cm.device is not None or not host:
            return
        self._msg(tr("{name}을(를) 자동으로 찾지 못해 {host}로 확인합니다…",
                     name=self.cfg.last_device_name or tr("마지막 기기"), host=host))
        self.cm.add_known_host(host)
        QTimer.singleShot(AUTO_HOST_FALLBACK_MS, self._auto_give_up)

    def _auto_give_up(self) -> None:
        if not self._auto_tried and self.cm.device is None:
            self._auto_tried = True
            self._msg(tr("{name}을(를) 찾지 못했습니다.",
                         name=self.cfg.last_device_name or tr("마지막 기기")))

    def _connect(self, uuid: UUID) -> None:
        if uuid == self._resume_uuid and self.ctrl.lost_point is not None:
            self._reconnect_uuid = uuid       # [이어서 재생] → 연결 뒤 끊긴 위치부터 (D139, D140)
        same = uuid == self._reconnect_uuid   # 끊긴 기기 → 송출·끊김 기억 유지 (D033 ②)
        if self.ctrl.active and not same:
            self.ctrl.stop()
        elif not same:
            self.ctrl.forget_lost()           # 다른 기기에 연결하면 끊긴 위치를 잊음 (D140)
        self._expect_disconnect = self.cm.device is not None
        self._set_conn(ST_BUSY)
        self.cm.connect(uuid, keep_lost=same)

    def _connect_selected(self) -> None:
        uuid = self.dev_combo.currentData()
        if uuid is None:
            self._msg(tr("기기를 먼저 찾으세요 (F5)."))
            return
        self._connect(uuid)

    def _connect_toggle(self) -> None:
        """버튼 하나: 고른 기기가 연결된 기기면 해제, 아니면 연결 (D076)."""
        dev = self.cm.device
        if dev is not None and self.dev_combo.currentData() == dev.uuid:
            self._user_disconnect()
        else:
            self._connect_selected()

    def _rescan(self) -> None:
        self._start_scan()
        self.cm.rescan()
        if self.cm.device is not None:       # 연결된 동안은 목록만 다시 알림 → 바로 완료 (D120)
            self._scan_done(self._scan_gen)

    def _start_scan(self) -> None:
        """기기 찾기 현황 (D120): 찾는 중 → 새 기기마다 이름 → DISCOVERY_WINDOW_MS 뒤 결과."""
        self._scan_gen += 1
        self._scanning, self._scan_seen = True, set()
        self._msg(tr("기기를 찾는 중…"))
        gen = self._scan_gen
        QTimer.singleShot(DISCOVERY_WINDOW_MS, self, lambda: self._scan_done(gen))
        self._show_state()

    def _scan_done(self, gen: int) -> None:
        if gen != self._scan_gen or not self._scanning:
            return
        self._scanning = False
        n = self.dev_combo.count()
        if n:
            self._msg(tr("기기 찾기 완료: {n}대", n=n))
        elif not (self.cfg.auto_connect and not self._auto_tried and self.cfg.last_device_host
                  and self.cm.device is None):   # 자동 연결의 IP 확인 중이면 그쪽이 알림
            self._msg(tr("기기를 찾지 못했습니다. 같은 네트워크인지 확인하거나 "
                         "메뉴 → IP로 기기 추가를 쓰세요."), error=True)
        self._show_state()

    def _on_reload(self, key: str) -> None:
        self._msg(tr(key))                   # 다시 불러오기 이유 (D121)

    def _on_other_app(self) -> None:
        """다시 연결됐지만 TV에 다른 앱 → 이어 재생하지 않음, ▶는 _last_pos부터 (D138, D140)."""
        self._msg(tr("TV에서 다른 앱을 쓰고 있습니다. ▶를 누르면 이어서 재생합니다."))
        self._update_ui()

    def _show_log(self, on: bool) -> None:
        """상태줄 맨 오른쪽 로그 배지와 풍선 도움말 (D122, D136)."""
        self._log_on = on
        self.log_sep.setVisible(on)
        self.log_badge.setVisible(on)
        self.log_badge.setText((tr("디버그 로그 기록 중") if self._verbose else tr("로그 기록 중")) if on else "")
        self.log_badge.setToolTip("\n".join((
            tr("디버그 로그를 기록하고 있습니다 (-v로 실행).") if self._verbose
            else tr("로그를 기록하고 있습니다."),
            os.path.join("logs", "castplayer.log"),
            tr("프로그램을 다시 켜면 이 로그는 지워집니다."),
            tr("누르면 로그 폴더를 엽니다."))))

    def _add_ip(self) -> None:
        ip = ask_ip(self)
        if not ip:
            return
        if ip not in self.cfg.known_hosts:
            self.cfg.known_hosts.append(ip)
            self.cfg.save()
        self._start_scan()
        self.cm.add_known_host(ip)
        self._msg(tr("{ip} 확인 중… 목록에 나타나면 [연결]을 누르세요.", ip=ip))

    def _user_disconnect(self) -> None:
        self._expect_disconnect = True
        self._reconnect_uuid = self._resume_uuid = None
        self.ctrl.forget_lost()          # 직접 끊었으면 끊김 위치로 이어 가지 않음
        self.cm.disconnect()             # 정지 → 수신 앱 종료 → 연결 해제
        self.ctrl.shutdown()

    def _on_connected(self, dev: DeviceInfo) -> None:
        resume = self._reconnect_uuid == dev.uuid      # 끊긴 기기에 다시 연결됨
        self._reconnect_uuid = self._resume_uuid = None
        self._expect_disconnect = False
        self.cfg.last_device_uuid, self.cfg.last_device_name = str(dev.uuid), dev.name
        self.cfg.last_device_host = dev.host
        self.cfg.save()
        self._set_conn(ST_OK)
        if resume and self.ctrl.recover():              # 자동 이어 재생
            self._msg(tr("다시 연결됨. 끊긴 위치부터 이어서 재생합니다."))
        elif self.ctrl.info and not self.ctrl.active:
            self._msg(tr("연결됨. 재생 버튼을 누르면 이어서 재생합니다."))

    def _on_connect_failed(self, msg: str) -> None:
        self._set_conn(ST_NONE)
        self._msg(msg, error=True)

    def _on_lost(self, dev: DeviceInfo) -> None:
        lp = self.cm.lost_point                  # 끊긴 순간 위치 (지난 시간 반영) → ▶ 위치 (D138)
        self._last_pos = lp[0] if lp else (self.cm.position() or self._last_pos)
        self.ctrl.mark_lost()            # 송출 유지 (shutdown하면 TV가 404를 받음)
        self._state = "IDLE"
        self._reconnect_uuid = dev.uuid
        self._set_conn(ST_LOST, N_(" — 다시 연결 중…"))

    def _on_disconnected(self) -> None:
        self._state = "IDLE"
        if self._expect_disconnect:
            self._expect_disconnect = False
            if self._conn is not ST_BUSY:
                self._set_conn(ST_NONE)
            return
        # CastManager가 끊긴 뒤 120초까지 다시 연결하다 포기함 → 추가 대기 없이 정리 (D137).
        # 끊긴 위치는 프로그램을 끌 때까지 기억, 같은 기기가 보이면 [이어서 재생] (D139, D140)
        self._resume_uuid, self._reconnect_uuid = self._reconnect_uuid, None
        self._resume_seen = False
        QTimer.singleShot(RESUME_SCAN_MS, self, self._resume_scan)
        self.ctrl.shutdown()
        self._set_conn(ST_NONE)
        self._msg(tr("다시 연결하지 못했습니다. 기기가 보이면 [이어서 재생]을 누르세요.")
                  if self.ctrl.lost_point is not None
                  else tr("기기에 다시 연결하지 못했습니다. [연결]을 눌러 주세요."), error=True)

    def _resume_scan(self) -> None:
        """포기 뒤 그 기기가 다시 보일 때까지 조용히 다시 찾기 (D139).
        mDNS 목록에 남아 있던 기기는 돌아와도 알림이 없어 새로고침해야 보였다 (2026-12-01 실기기)."""
        if (self._resume_uuid is None or self._resume_seen or self.cm.device is not None
                or self.ctrl.lost_point is None):
            return
        self.cm.rescan()
        QTimer.singleShot(RESUME_SCAN_MS, self, self._resume_scan)

    # ================= 파일 =================
    def _open_dialog(self) -> None:
        if not self._connected:
            return
        exts = " ".join(f"*{e}" for e in sorted(VIDEO_EXTS))
        start = self.cfg.last_folder if Path(self.cfg.last_folder or ".").is_dir() else ""
        path, _ = QFileDialog.getOpenFileName(self, tr("동영상 열기"), start,
                                              f"{tr('동영상')} ({exts});;{tr('모든 파일')} (*)")
        if path:
            self._open(Path(path))

    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls() and self._connected and not self.tasks.busy:
            e.acceptProposedAction()
        else:
            if not self._connected:
                self._msg(tr("먼저 기기를 연결하세요."))
            e.ignore()

    def dropEvent(self, e) -> None:
        files = [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]
        if files:
            self._open(files[0])

    def _open(self, path: Path) -> None:
        if not path.is_file():
            self._msg(tr("파일이 없습니다: {path}", path=path), error=True)
            return
        was_active = self.ctrl.active
        if was_active and not confirm(
                self, tr("재생 중인 파일을 정지하고 새 파일을 재생하겠습니까?\n\n{name}",
                         name=path.name)):
            return
        item = PlaylistItem(path)
        self.playlist.set_single(item)
        self.cfg.last_folder = str(path.parent)
        self.cfg.save()
        self._set_title(path.name)
        self.plan_label.setText("")
        self._show_thumb(b"")

        def job():
            if was_active:
                stop_and_wait(self.ctrl)
            info = self.ctrl.load(item, on_progress=self.tasks.report)   # 취소는 새 파일로 바꾸기 전까지
            self.ctrl.play(0.0)
            return info

        self.tasks.submit("load", job)

    def _on_progress(self, stage: str, pct: int) -> None:
        self.load_stage.setText(tr(stage))   # core가 N_ 키로 보냄
        self.load_bar.setValue(pct)
        self.load_pct.setText(f"{pct}%")
        self.line2.setCurrentWidget(self.load_box)
        self._load_step = (stage, pct)
        self._show_state()

    def _on_task_ok(self, kind: str, result) -> None:
        self.line2.setCurrentWidget(self.plan_label)
        self._load_step = None
        if kind == "load":
            self._last_pos = 0.0
            self.seek.set_duration(result.duration)
            self.dur_label.setText(fmt_time(result.duration))
            self._fill_tracks()
            self._msg(tr("재생 요청을 보냈습니다."))
            info = result
            threading.Thread(       # 재생을 기다리게 하지 않음 (D097)
                target=lambda: self.thumb_ready.emit(str(info.path), thumbnail(info) or b""),
                name="thumb", daemon=True).start()
        elif kind == "audio":
            self._msg(tr("음성 트랙을 바꿨습니다."))
        self._show_plan()
        self._update_ui()

    def _on_task_fail(self, kind: str, msg: str) -> None:
        self.line2.setCurrentWidget(self.plan_label)
        self._load_step = None
        self._msg(tr("불러오기 실패: {msg}", msg=msg) if kind == "load"
                  else tr("음성 변경 실패: {msg}", msg=msg), error=True)
        if kind == "audio":
            self._fill_tracks()      # 콤보를 원래 트랙으로
        self._update_ui()

    def _on_task_cancel(self, kind: str) -> None:
        """하던 작업을 버리고 그 전 상태로 (D099). 불러오기면 파일 열기 전 화면."""
        self.line2.setCurrentWidget(self.plan_label)
        self._load_step = None
        if kind == "load":
            info = self.ctrl.info
            self._set_title(info.path.name if info else "")
            self._show_plan()
        else:
            self._fill_tracks()      # 콤보를 원래 트랙으로
        self._msg(tr("불러오기를 취소했습니다.") if kind == "load" else tr("음성 변경을 취소했습니다."))
        self._update_ui()

    # ================= 재생 제어 =================
    def _toggle_play(self) -> None:
        if not (self._connected and self.ctrl.info) or self.tasks.busy:
            return
        if not self.ctrl.active:          # 정지·완료·재연결 뒤 → 마지막 위치부터
            self.ctrl.play(self._last_pos)
        elif self._state in ("PLAYING", "BUFFERING"):
            self.cm.pause()
        else:
            self.cm.resume()

    def _stop(self) -> None:
        if self.ctrl.active:
            self._last_pos = 0.0
            self.ctrl.stop()
            self._msg(tr("정지 (TV 플레이어 종료)"))
            self._update_ui()

    def _seek_to(self, sec: float) -> None:
        if self.ctrl.info:
            self._last_pos = sec
            self.ctrl.seek(sec)

    def _nudge(self, delta: float) -> None:
        if not (self.ctrl.info and self._connected):
            return
        if not self._seek_timer.isActive():
            self._seek_acc = self.cm.position() if self.ctrl.active else self._last_pos
        dur = self.ctrl.info.duration
        self._seek_acc = min(max(0.0, self._seek_acc + delta), max(0.0, dur - 1))
        self.seek.set_position(self._seek_acc)
        self.pos_label.setText(fmt_time(self._seek_acc))
        self._seek_timer.start()

    def _flush_seek(self) -> None:
        if not self._connected:          # 끊기기 직전에 시작한 탐색은 버림
            return
        self._seek_to(self._seek_acc)

    def _on_status(self, st: PlaybackState) -> None:
        self._state = st.player_state
        # 송출이 없으면 TV의 다른 앱(유튜브 등) 상태 → ▶ 위치를 덮어쓰지 않음 (D138)
        if st.player_state in ("PLAYING", "PAUSED", "BUFFERING") and self.ctrl.active:
            self._last_pos = st.position
            if not self._seek_timer.isActive():
                self.seek.set_position(st.position)
                self.pos_label.setText(fmt_time(st.position))
        self._update_ui()

    def _on_poll(self) -> None:
        if (self.ctrl.active and self._state == "PLAYING"
                and not self.seek.dragging and not self._seek_timer.isActive()):
            pos = self.cm.position()
            self._last_pos = pos
            self.seek.set_position(pos)
            self.pos_label.setText(fmt_time(pos))

    def _on_playback_end(self, text: str) -> None:
        self._state = "IDLE"
        if text == N_("재생 완료"):
            self._last_pos = 0.0
        self._msg(tr(text))
        self._update_ui()

    # ---- 볼륨 ----
    def _set_volume_ui(self, level: float, muted: bool) -> None:
        self._vol_updating = True
        self.vol.setValue(round(level * 100))
        self.btn_mute.blockSignals(True)
        self.btn_mute.setChecked(muted)
        self.btn_mute.blockSignals(False)
        self._show_mute()
        self._vol_updating = False
        self.vol_label.setText(f"{round(level * 100)}%")

    def _on_mute(self, muted: bool) -> None:
        self._show_mute()
        self.cm.set_muted(muted)

    def _show_mute(self) -> None:
        _set_glyph(self.btn_mute, "mute" if self.btn_mute.isChecked() else "vol")

    def _on_volume(self, level, muted) -> None:
        if level is None or self.vol.isSliderDown():
            return
        self._set_volume_ui(float(level), bool(muted))
        self.cfg.volume = float(level)

    def _on_vol_slider(self, v: int) -> None:
        self.vol_label.setText(f"{v}%")
        if not self._vol_updating and self._connected:
            self.cfg.volume = v / 100
            self.cm.set_volume(v / 100)

    def _vol_step(self, d: int) -> None:
        if self._connected:
            self.vol.setValue(min(100, max(0, self.vol.value() + d)))

    # ---- 음성 / 자막 ----
    def _on_audio_pick(self, idx: int) -> None:
        order = self.audio_combo.itemData(idx)
        plan = self.ctrl.plan
        if order is None or (plan and plan.audio and plan.audio.order == order):
            return
        if not self.tasks.submit(
                "audio", lambda: self.ctrl.set_audio(order, on_progress=self.tasks.report)):
            self._fill_tracks()

    def _on_sub_pick(self, idx: int) -> None:
        try:
            self.ctrl.select_subtitle(self.sub_combo.itemData(idx) or 0)
        except PlanError as err:
            self._msg(str(err), error=True)
        self._fill_tracks()      # 멈춘 변환의 "변환 중 n%"도 지움 (F5-9)
        self._update_ui()

    def _scale(self, d: float) -> None:
        s = self.ctrl.set_subtitle_scale(self.ctrl.subtitle_scale + d)
        self.scale_label.setText(f"{s:.1f}")
        self.cfg.subtitle_scale = s

    def _sync(self, sign: int) -> None:
        shift = QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier
        try:
            self.ctrl.adjust_subtitle_delay(sign * (0.1 if shift else 0.5), wait=SYNC_WAIT)
        except PlanError as err:
            self._msg(str(err), error=True)
        self._show_sync()

    # ================= 옵션 =================
    def _set_auto(self, on: bool) -> None:
        self.cfg.auto_connect = on
        self.cfg.save()

    def _set_theme(self, mode: str) -> None:
        self.cfg.theme = mode
        self.cfg.save()
        app = QApplication.instance()
        assert isinstance(app, QApplication)
        theme.apply_theme(app, mode)

    def _set_language(self, setting: str) -> None:
        """다시 켜지 않고 바로 바꾼다 (D085). 떠 있는 상태줄 알림은 다음 알림부터."""
        self.cfg.language = setting
        self.cfg.save()
        set_language(startup_language(setting, QLocale.system().uiLanguages()))
        app = QApplication.instance()
        assert isinstance(app, QApplication)
        apply_language_font(app)
        self._retranslate()
        retranslate_menus(self.acts)
        self._set_conn(self._conn, self._conn_extra[0], **self._conn_extra[1])   # _update_ui 포함
        self._fill_tracks()
        self._show_plan()
        self._show_log(self._log_on)
        if self._help is not None:
            self._help.retranslate()
        self._register_help_menu()

    def changeEvent(self, e) -> None:
        super().changeEvent(e)
        if e.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self._register_help_menu()

    def _register_help_menu(self) -> None:
        """macOS의 Shift+Cmd+/가 도움말 메뉴를 펼치게 (D172). Qt가 메뉴 막대를 만들거나 이름을 바꾼 뒤에."""
        if sys.platform == "darwin":
            QTimer.singleShot(0, self, lambda: macos.register_help_menu(tr("도움말")))

    def _toggle_log(self, on: bool) -> None:
        err = self._set_log(on)
        self.cfg.log_file = on
        self.cfg.save()
        if err:
            self._msg(err, error=True)
        else:
            self._msg(tr("로그 기록 켬") if on else tr("로그 기록 끔"))
        self._show_log((on and not err) or self._verbose)

    def _open_logs(self) -> None:
        d = app_dir() / "logs"
        d.mkdir(exist_ok=True)
        if sys.platform == "darwin":
            subprocess.run(["open", str(d)], check=False)
        else:
            os.startfile(d)   # noqa: S606 (Windows 전용)

    def _clear_cache(self) -> None:
        if self.ctrl.active or not confirm(
                self, tr("자막 추출 캐시를 지우겠습니까?\n(다음에 열 때 다시 만듭니다)")):
            return
        for sub in ("keyframes", "subtitles"):
            shutil.rmtree(cache_dir() / sub, ignore_errors=True)
        self._msg(tr("캐시를 비웠습니다."))

    # ================= 종료 =================
    def closeEvent(self, e) -> None:
        if self.tasks.busy == "load" and QMessageBox.question(
                self, APP_NAME, tr("파일을 불러오는 중입니다. 종료하겠습니까?")) \
                != QMessageBox.StandardButton.Yes:
            e.ignore()
            return
        self.cfg.window_geometry = bytes(self.saveGeometry().toBase64().data()).decode()
        self.cfg.save()
        self._poll.stop()
        if self._help is not None:
            self._help.close()
        self.statusBar().showMessage(tr("종료 중… (정지 → TV 플레이어 종료 → 연결 해제)"))
        e.accept()          # 실제 정리는 main.py finally
