"""메뉴바: [메뉴] [옵션] [도움말]. 동작 연결은 MainWindow가 한다."""
from __future__ import annotations

import sys
from dataclasses import dataclass

from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import QMainWindow, QMenu

from core.i18n import LANGUAGES, N_, tr


@dataclass
class MenuActions:
    open_file: QAction
    rescan: QAction
    add_ip: QAction
    disconnect: QAction
    quit: QAction
    auto_connect: QAction
    themes: dict[str, QAction]     # system / dark / light
    theme_group: QActionGroup
    contrast_note: QAction         # 고대비일 때만 보이는 비활성 안내 (D143)
    contrast_sep: QAction
    languages: dict[str, QAction]  # system / en·ko·zh_CN·ja·es·ru (F10)
    log_file: QAction
    open_logs: QAction
    clear_cache: QAction
    help: QAction
    about: QAction
    texts: list[tuple[QAction, str]]   # (항목, 번역 키): retranslate_menus가 글자를 넣음


_TEXTS: list[tuple[QAction, str]] = []   # build_menus 한 번 동안 모음


def _add(win: QMainWindow, menu: QMenu, text: str, shortcut: str | None = None,
         checked: bool | None = None) -> QAction:
    act = QAction(win)
    act.setMenuRole(QAction.MenuRole.NoRole)   # macOS가 글자를 보고 항목을 옮기지 않게
    _TEXTS.append((act, text))
    if shortcut:
        act.setShortcut(QKeySequence(shortcut))
    if checked is not None:
        act.setCheckable(True)
        act.setChecked(checked)
    menu.addAction(act)
    return act


def _mac_switch(win: QMainWindow, menu: QMenu, act: QAction, turn_on: str, turn_off: str) -> None:
    """macOS 메뉴는 꺼진 체크 항목에 아무 표시가 없어, 할 일을 이름으로 보이는 항목으로 바꿔 놓음 (D178)."""
    if sys.platform != "darwin":
        return
    shown = QAction(win)
    shown.setMenuRole(QAction.MenuRole.NoRole)
    menu.insertAction(act, shown)
    menu.removeAction(act)

    def show() -> None:
        shown.setText(tr(turn_off) if act.isChecked() else tr(turn_on))
        shown.setEnabled(act.isEnabled())
    shown.triggered.connect(lambda: act.trigger())
    act.changed.connect(show)       # 켜짐·비활성·언어(글자)가 바뀔 때마다
    show()


def _menu(parent, key: str) -> QMenu:
    menu = parent.addMenu("")
    _TEXTS.append((menu.menuAction(), key))
    return menu


def build_menus(win: QMainWindow, auto_connect: bool, log_file: bool,
                theme: str, language: str) -> MenuActions:
    bar = win.menuBar()
    _TEXTS.clear()

    m = _menu(bar, N_("메뉴"))
    open_file = _add(win, m, N_("파일 열기…"), "Ctrl+O")
    m.addSeparator()
    rescan = _add(win, m, N_("기기 다시 찾기"), "F5")
    add_ip = _add(win, m, N_("IP로 기기 추가…"))
    disconnect = _add(win, m, N_("기기 연결 해제"))
    m.addSeparator()
    quit_ = _add(win, m, N_("프로그램 종료"), "Ctrl+Q")
    quit_.setMenuRole(QAction.MenuRole.QuitRole)

    o = _menu(bar, N_("옵션"))
    auto = _add(win, o, N_("시작 시 마지막 기기 자동 연결"), checked=auto_connect)
    _mac_switch(win, o, auto, N_("시작 시 마지막 기기 자동 연결 켜기"), N_("시작 시 마지막 기기 자동 연결 끄기"))
    t = _menu(o, N_("테마"))
    note = _add(win, t, N_("고대비가 켜져 있습니다. 시스템 설정에서 바꾸세요."))
    note.setEnabled(False)
    note_sep = t.addSeparator()
    group = theme_group = QActionGroup(win)
    themes = {}
    for key, text in (("system", N_("시스템 설정 따르기")), ("dark", N_("어둡게")),
                      ("light", N_("밝게"))):
        themes[key] = group.addAction(_add(win, t, text, checked=key == theme))
    lang_menu = _menu(o, N_("언어"))
    group = QActionGroup(win)
    languages = {"system": group.addAction(
        _add(win, lang_menu, N_("시스템 설정 따르기"), checked=language == "system"))}
    lang_menu.addSeparator()
    for code, name in LANGUAGES.items():   # 각 언어는 자기 이름 그대로 (번역 안 함)
        act = QAction(name, win)
        act.setCheckable(True)
        act.setChecked(code == language)
        lang_menu.addAction(act)
        languages[code] = group.addAction(act)
    o.addSeparator()
    log = _add(win, o, N_("로그 기록"), checked=log_file)
    _mac_switch(win, o, log, N_("로그 기록 켜기"), N_("로그 기록 끄기"))
    logs = _add(win, o, N_("로그 폴더 열기"))
    o.addSeparator()
    cache = _add(win, o, N_("캐시 비우기…"))

    i = _menu(bar, N_("도움말"))
    help_ = _add(win, i, N_("도움말"), "F1")   # 주제별 창 (D168)
    i.addSeparator()
    about = _add(win, i, N_("CastPlayer 정보"))
    about.setMenuRole(QAction.MenuRole.AboutRole)

    acts = MenuActions(open_file, rescan, add_ip, disconnect, quit_, auto, themes, theme_group, note,
                       note_sep, languages, log, logs, cache, help_, about, list(_TEXTS))
    retranslate_menus(acts)
    return acts


def retranslate_menus(acts: MenuActions) -> None:
    for act, key in acts.texts:
        act.setText(tr(key))
