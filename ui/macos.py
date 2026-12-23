"""macOS에서만 쓰는 화면 부품 (D172): 아이콘 그림, 시스템 도움말 메뉴 등록."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication

from ui import theme

# Segoe 아이콘 글꼴이 없으므로 시스템 아이콘을 쓴다. 시스템 아이콘에 없거나 모양이 다른 것(10초 앞뒤, −, +, 놓기)은 직접 그린다
_THEME = {
    "play": QIcon.ThemeIcon.MediaPlaybackStart, "pause": QIcon.ThemeIcon.MediaPlaybackPause,
    "stop": QIcon.ThemeIcon.MediaPlaybackStop, "vol": QIcon.ThemeIcon.AudioVolumeHigh,
    "mute": QIcon.ThemeIcon.AudioVolumeMuted, "refresh": QIcon.ThemeIcon.ViewRefresh,
}
_LINES = {   # 24칸 위의 꺾은선들
    "minus": (((5, 12), (19, 12)),), "plus": (((5, 12), (19, 12)), ((12, 5), (12, 19))),
    "drop": (((12, 3), (12, 17)), ((6, 11), (12, 17), (18, 11)), ((5, 21), (19, 21))),
}


def _draw_ten(p: QPainter, size: int, forward: bool) -> None:
    """10초 뒤로·앞으로: 위가 끊긴 원 화살표 안에 숫자 10."""
    font = QFont(QApplication.font())
    font.setPixelSize(round(size * 0.42))
    font.setBold(True)
    p.setFont(font)
    p.drawText(QRectF(0, size * 0.08, size, size), Qt.AlignmentFlag.AlignCenter, "10")
    if forward:                                            # 화살표만 좌우 반전, 숫자는 그대로
        p.translate(size, 0)
        p.scale(-1, 1)
    r = QRectF(size * 0.1, size * 0.14, size * 0.8, size * 0.8)
    arc = QPainterPath()
    arc.arcMoveTo(r, 90)
    arc.arcTo(r, 90, -300)
    p.strokePath(arc, QPen(p.pen().color(), size * 0.08))
    top, a = QPointF(r.center().x(), r.top()), size * 0.17
    p.setBrush(p.pen().color())
    p.setPen(Qt.PenStyle.NoPen)
    p.drawPolygon(QPolygonF([top + QPointF(-a, 0), top + QPointF(a * 0.4, -a), top + QPointF(a * 0.4, a)]))


def pixmap(name: str, size: int, color: str) -> QPixmap:
    """테마 색 이름으로 칠한 아이콘. 시스템 아이콘은 OS 테마 색으로 나오므로 모양만 쓴다."""
    app = QApplication.instance()
    dpr = app.devicePixelRatio() if isinstance(app, QApplication) else 1.0
    pm = QPixmap(round(size * dpr), round(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if name in _THEME:
        QIcon.fromTheme(_THEME[name]).paint(p, 0, 0, size, size)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        p.fillRect(QRectF(0, 0, size, size), QColor(theme.color(color)))
    elif name in _LINES:
        p.setPen(QPen(QColor(theme.color(color)), size / 14))
        for line in _LINES[name]:
            p.drawPolyline(QPolygonF([QPointF(x * size / 24, y * size / 24) for x, y in line]))
    else:
        p.setPen(QColor(theme.color(color)))
        _draw_ten(p, size, name == "fwd")
    p.end()
    return pm


def icon(name: str, size: int, primary: bool) -> QIcon:
    ic = QIcon()
    for mode, state, color in (
            (QIcon.Mode.Normal, QIcon.State.Off, "on_accent" if primary else "text"),
            (QIcon.Mode.Normal, QIcon.State.On, "on_accent"),       # 켜진 토글은 바탕이 강조색
            (QIcon.Mode.Disabled, QIcon.State.Off, "faint"), (QIcon.Mode.Disabled, QIcon.State.On, "faint")):
        ic.addPixmap(pixmap(name, size, color), mode, state)
    return ic


def register_help_menu(title: str) -> bool:
    """메뉴 막대에서 title 메뉴를 찾아 시스템에 도움말 메뉴로 알린다. 찾으면 True.
    알리지 않으면 Shift+Cmd+/가 이 메뉴를 펼치지 못한다. Qt에 없는 기능이라 Objective-C를 직접 부른다."""
    import ctypes
    from ctypes import c_char_p, c_long, c_void_p
    from typing import Any
    objc = ctypes.CDLL("/usr/lib/libobjc.dylib")
    for f in (objc.objc_getClass, objc.sel_registerName):
        f.restype, f.argtypes = c_void_p, [c_char_p]

    def send(obj: Any, selector: bytes, *args: Any, restype: Any = c_void_p, argtypes: tuple = ()) -> Any:
        call = ctypes.CFUNCTYPE(restype, c_void_p, c_void_p, *argtypes)(("objc_msgSend", objc))
        return call(obj, objc.sel_registerName(selector), *args)

    app = send(objc.objc_getClass(b"NSApplication"), b"sharedApplication")
    bar = send(app, b"mainMenu")
    for i in range(send(bar, b"numberOfItems", restype=c_long)):
        menu = send(send(bar, b"itemAtIndex:", i, argtypes=(c_long,)), b"submenu")
        name = send(send(menu, b"title"), b"UTF8String", restype=c_char_p)
        if name is not None and name.decode("utf-8") == title:
            send(app, b"setHelpMenu:", menu, restype=None, argtypes=(c_void_p,))
            return True
    return False
