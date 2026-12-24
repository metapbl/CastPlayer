"""콘솔 테스트 (통합): probe → plan → DIRECT / HLS(REMUX·TRANSCODE) 송출 + 자막 + 연결 끊김 시험.

실행 (castplayer 폴더에서):
    python -m tools.cast_test "D:\\video\\movie.mkv"
    python -m tools.cast_test "D:\\video\\movie.mkv" --audio 2 --sub 1 --start 600 --host 192.0.2.10 -v
    python -m tools.cast_test --selftest                            # TV 없이 끊김·복구 자가검사
    python -m tools.cast_test "D:\\video\\movie.mkv" --droptest -v  # 실기기 끊김 시험 3장면 자동
    python -m tools.cast_test "D:\\video\\movie.mkv" -v --log       # logs/cast_test_날짜_시각.log 에도 기록
    python -m tools.cast_test "D:\\video\\movie.mkv" -v --log a     # a.log에 이어 쓰기 (확장자 생략 시 .log)

로그 단계: (없음)=INFO  -v=DEBUG(pychromecast 중복·긴 메시지 압축)  -vv=DEBUG 원본 전부
"""
# 자가검사는 가짜 객체(SimpleNamespace 등)를 진짜 타입 자리에 넣으므로 이 두 규칙은 끈다 (D068)
# pyright: reportAttributeAccessIssue=false, reportArgumentType=false
import argparse
import ast          # 자가검사: 번역 키 검사 (F10-4)
import logging
import queue
import os
import re
import selectors
import shutil
import string       # 자가검사: 번역 {이름} 비교 (F10-4)
import subprocess   # 명령줄 기록용 list2cmdline
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
from typing import Any, Callable, TextIO

from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel
from pychromecast.controllers.media import MediaStatus
from pychromecast.error import NotConnected, PyChromecastError, RequestFailed
from pychromecast.socket_client import (CONNECTION_STATUS_DISCONNECTED, CONNECTION_STATUS_LOST,
                                        ConnectionStatus, SocketClient)

import core.cast_manager as cm_mod  # 자가검사에서 pychromecast 연결 함수 대역 교체
import core.media_server as ms_mod  # 자가검사에서 SLOW_SEND 대역 교체
import main as main_mod             # 자가검사: GUI 로그 파일 (D070)
import core.paths as paths_mod     # 자가검사에서 bin_dir 대역 교체
import core.planner as planner_mod  # player_mod.make_plan을 바꿔도 진짜 make_plan을 부르기 위해
import core.player as player_mod   # 자가검사에서 local_ip_for·make_plan 대역 교체
from core.cast_manager import (CastCallbacks, CastManager, DeviceInfo, MediaRequest,
                               PlaybackState)
from core.config import AppConfig
from core.encoders import EncoderDetector
from core.media_server import HlsResource, MediaServer
from core.paths import app_dir, cache_dir, ffmpeg_path, ffprobe_path   # app_dir 추가
from core.planner import Mode, PlanError
from core.player import PlaybackController
from core.playlist import PlaylistItem
from core.probe import AudioStream, MediaInfo, ProbeError, VideoStream
from core.subtitles import Cue, SubtitleSet, SubtitleTrack, read_text, text_style
import ui.main_window as mw_mod     # 자가검사: 화면 없는 창 (D071), 대기 시간·대화창 대역 교체
from ui import theme
from ui.bridge import CastBridge

_LOGGER = logging.getLogger("cast_test")

HELP = """명령: p=일시정지  r=재개  s=정지(앱 종료)  o=처음부터 재생
      g 초=이동(재생 끝난 뒤면 다시 불러옴)  a 번호=음성 변경  t=트랙 목록
      c 번호=자막 선택(0=끄기)  y 초=자막 싱크(+늦춤 -당김, 0=원래대로)  z 배율=자막 크기
      v 0.3=볼륨  m on|off=음소거  i=현재 위치  x=연결 끊김 시험  q=종료"""

# 탐색기 '경로 복사' 등에서 섞여 들어오는 보이지 않는 문자
_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200e\u200f\u202a\u202b\u202c\u202d\u202e\ufeff"))

LOG_DIR = app_dir() / "logs"   # --log 파일명 생략 시 (paths 기준, GUI와 같은 폴더)
LOG_EXT = ".log"               # GUI 로그와 같은 확장자 (D070)
RAW_LIMIT = 600     # -v에서 TV가 보낸 메시지(Received:)를 남길 최대 글자 수


def clean_path(s: str) -> Path:
    return Path(s.translate(_INVISIBLE).strip().strip('"'))


# ===================== 로그 파일 (--log) · 압축 (-v) =====================
class _LogSink:
    """로그 파일 하나. 모든 스레드가 같은 잠금으로 줄 단위 기록 후 즉시 flush (비정상 종료 대비)."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        fresh = not path.exists() or path.stat().st_size == 0
        self._f = open(path, "a", encoding="utf-8")  # pylint: disable=consider-using-with
        self._lock = threading.Lock()
        if not fresh:
            self.raw("")                                  # 이어 쓸 때 앞 기록과 한 줄 띄움

    def raw(self, text: str) -> None:
        """그대로 기록 (logging 줄은 이미 시각 포함)."""
        with self._lock:
            try:
                self._f.write(text + "\n")
                self._f.flush()
            except ValueError:                            # 종료 중 닫힌 뒤 늦게 온 출력
                pass

    def line(self, text: str) -> None:
        """print·입력 줄: 앞에 [시:분:초]."""
        self.raw(f"[{datetime.now():%H:%M:%S}] {text}")


class _Tee:
    """sys.stdout/stderr 대체: 화면에는 그대로, 파일에는 완성된 줄만 시각을 붙여 기록.
    스레드별로 줄을 모아 섞이지 않게 하고, '\\r'로 덮어쓰는 진행률은 마지막 상태만 남긴다."""

    def __init__(self, console: TextIO, sink: _LogSink) -> None:
        self.console, self._sink = console, sink
        self._parts: dict[int, str] = {}

    def write(self, s: str) -> int:
        self.console.write(s)
        tid = threading.get_ident()
        *lines, rest = (self._parts.get(tid, "") + s).split("\n")
        for ln in lines:
            self._sink.line(ln.rstrip("\r").rsplit("\r", 1)[-1])
        self._parts[tid] = rest.rsplit("\r", 1)[-1]
        return len(s)

    def flush(self) -> None:
        self.console.flush()

    def console_only(self, text: str) -> None:
        """입력 안내(프롬프트)는 화면에만. 파일에는 record()가 입력과 합쳐 한 줄로 남김."""
        self.console.write(text)
        self.console.flush()

    def record(self, text: str) -> None:
        self._sink.line(text)

    def __getattr__(self, name: str) -> Any:              # encoding, isatty, fileno 등
        return getattr(self.console, name)


class _SinkHandler(logging.Handler):
    """logging → 로그 파일 (print와 같은 파일·같은 잠금)."""

    def __init__(self, sink: _LogSink) -> None:
        super().__init__()
        self._sink = sink

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._sink.raw(self.format(record))
        except Exception:  # pylint: disable=broad-except
            self.handleError(record)


class _CompactFilter(logging.Filter):
    """-v 전용: pychromecast DEBUG의 중복·과다 출력을 줄임 (화면·파일 공통).
    - 'Media:Updated status ...', 'Received status: CastStatus(...)': 바로 앞 Received 원문의 반복 → 버림
    - '... Received: ...'(TV가 보낸 원문): RAW_LIMIT자까지만 (playerState·currentTime·activeTrackIds·
      idleReason은 앞부분에 있음). 보내는 메시지(Sending:)와 연결 흐름 줄은 그대로 둔다.
    같은 필터가 화면·파일 핸들러에 각각 붙으므로 한 기록에 두 번 불린다 → 처음 한 번만 처리."""

    DROP = ("Media:Updated status", "Received status:")

    def filter(self, record: logging.LogRecord) -> bool:
        if getattr(record, "_compacted", False):          # 두 번째 핸들러: 이미 처리됨
            return True
        if not record.name.startswith("pychromecast"):
            return True
        msg = record.getMessage()
        if msg.startswith(self.DROP):
            return False                                  # 표시 없이 버림 → 다음 핸들러도 버림
        if "] Received: " in msg and len(msg) > RAW_LIMIT:
            record.msg, record.args = f"{msg[:RAW_LIMIT]} …(+{len(msg) - RAW_LIMIT}자)", None
        record._compacted = True                          # pylint: disable=protected-access
        return True


def open_log(name: str) -> _LogSink:
    """name=''이면 logs/cast_test_날짜_시각.log, 아니면 지정 경로(현재 폴더 기준).
    확장자를 생략하면 .log를 붙이고, 직접 쓴 확장자는 그대로 둔다. 항상 이어 쓰기."""
    if not name:
        path = LOG_DIR / f"cast_test_{datetime.now():%Y%m%d_%H%M%S}{LOG_EXT}"
    else:
        path = clean_path(name).resolve()
        if not path.suffix:
            path = path.with_suffix(LOG_EXT)
    sink = _LogSink(path)
    sink.raw(f"===== 시작 {datetime.now():%Y-%m-%d %H:%M:%S} =====")
    sink.raw("명령: python -m tools.cast_test " + subprocess.list2cmdline(sys.argv[1:]))
    return sink


def setup_logging(verbose: int, selftest: bool, sink: _LogSink | None) -> None:
    """화면 핸들러는 원래 stderr에 직접 (tee를 거치면 시각이 두 번 붙음). 파일은 _SinkHandler."""
    level = (logging.DEBUG if verbose
             else logging.ERROR if selftest else logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if sink:
        handlers.append(_SinkHandler(sink))
    compact = _CompactFilter() if verbose == 1 else None
    root = logging.getLogger()
    root.setLevel(level)
    for h in handlers:
        h.setFormatter(fmt)
        if compact:
            h.addFilter(compact)
        root.addHandler(h)


def ask(prompt: str) -> str:
    """input() 대신: --log일 때 입력한 명령도 '> g 3000'처럼 파일에 남김."""
    out = sys.stdout
    if isinstance(out, _Tee):
        out.console_only(prompt)
        line = input()
        out.record(prompt + line)
        return line
    return input(prompt)


def parse_cmd(line: str) -> tuple[str | None, str | None]:
    """'g 300', 'g300', 'y - 5' 모두 인식. 명령(한 글자) 뒤의 공백은 모두 지우고 붙여 읽음."""
    line = line.strip()
    if not line:
        return None, None
    rest = "".join(line[1:].split())
    return line[0].lower(), (rest or None)


def print_info(info: MediaInfo) -> None:
    print(f"파일: {info.path.name}  ({info.format_name}, {info.duration:.0f}초)")
    v = info.video
    if v:
        print(f"영상: {v.codec} {v.profile} L{v.level} {v.width}x{v.height} "
              f"{float(v.fps):.3f}fps {v.pix_fmt} tag={v.tag}")
    for a in info.audio:
        print("음성:", a.label)


def print_subs(ctrl: PlaybackController) -> None:
    """자막 목록 (번호는 c 명령용, *는 켜진 자막)."""
    subs = ctrl.subs
    if not subs or not subs.tracks:
        print("자막: 없음")
        return
    cur = ctrl.subtitle
    for n, t in enumerate(subs.tracks, 1):
        mark = "*" if cur is t else " "
        d = subs.delay(t.track_id) if t.supported else 0.0
        extra = f"  싱크 {d:+.2f}초" if d else ""
        print(f"{mark}자막 {n}: {t.display}{extra}")
    print(f"  {'(자막 끔)  ' if cur is None else ''}글자 크기 {ctrl.subtitle_scale:.2f}")


def progress(stage: str, pct: int) -> None:
    print(f"\r{stage} {pct:3d}%", end="", flush=True)
    if pct >= 100:
        print()


def print_plan(ctrl: PlaybackController) -> None:
    assert ctrl.plan is not None
    print("재생 방식:", ctrl.plan.summary)
    # DIRECT로 돌아온 뒤에도 남아 있는 timeline·encoder는 표시하지 않음 (남은 이슈 10)
    if ctrl.timeline and ctrl.plan.mode is not Mode.DIRECT:
        print(f"HLS 조각: {ctrl.timeline.count}개")
    if ctrl.encoder and ctrl.plan.mode is Mode.TRANSCODE:
        print("인코더:", ctrl.encoder.name)


# ===================== 연결 끊김 시험 (실기기) =====================
def drop_connection(cm: CastManager) -> str | None:
    """실제 '원격에서 연결이 닫힘'과 같은 경로로 끊는다. 반환: 실패 이유 (None=성공).
    pychromecast 내부 속성 사용 (socket_client 원본 확인):
      _force_recon=True → 소켓 스레드가 다음 루프에서 채널 정리 → LOST → 곧바로 다시 연결.
      socketpair[1]에 1바이트를 써서 select 대기를 즉시 깨운다 (disconnect()와 같은 방식)."""
    cast = cm._cast  # pylint: disable=protected-access
    if cast is None:
        return "연결된 기기가 없습니다."
    sc = cast.socket_client
    pair = getattr(sc, "socketpair", None)
    if not hasattr(sc, "_force_recon") or pair is None:
        return "설치된 pychromecast 버전에서는 끊김 시험을 할 수 없습니다 (내부 속성 없음)."
    sc._force_recon = True  # pylint: disable=protected-access
    try:
        pair[1].send(b"x")
    except OSError as err:
        _LOGGER.warning("select 깨우기 실패(최대 5초 뒤 끊김): %s", err)
    return None


class UiQueue:
    """GUI의 Qt 큐 연결 흉내: 콜백을 받은 순서대로 별도 스레드 하나에서 실행."""

    def __init__(self) -> None:
        self._q: queue.Queue[Callable[[], None]] = queue.Queue()
        threading.Thread(target=self._run, name="ui-sim", daemon=True).start()

    def post(self, fn: Callable[[], None]) -> None:
        self._q.put(fn)

    def _run(self) -> None:
        while True:
            fn = self._q.get()
            try:
                fn()
            except Exception:  # pylint: disable=broad-except
                _LOGGER.exception("ui 작업 실패")


class Monitor:
    """끊김 시험용 사건 기록: state, lost, marked, reconnected, alive, load, load_failed, delay."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self.events: list[tuple[float, str, Any]] = []
        self.state = "UNKNOWN"
        self.lost_hook: Callable[[], None] | None = None   # mark_lost 직후 ui 스레드에서 1회 실행

    def add(self, kind: str, value: Any = None) -> None:
        with self._cond:
            self.events.append((time.monotonic(), kind, value))
            if kind == "state":
                self.state = value
            self._cond.notify_all()

    def since(self, t: float, kind: str) -> list[tuple[float, Any]]:
        return [(ts, v) for ts, k, v in list(self.events) if ts >= t and k == kind]

    def wait(self, pred: Callable[[], Any], timeout: float) -> bool:
        end = time.monotonic() + timeout
        with self._cond:
            while not pred():
                left = end - time.monotonic()
                if left <= 0:
                    return False
                self._cond.wait(left)
            return True


def instrument(cm: CastManager, mon: Monitor) -> None:
    """play_media·check_session 호출을 기록 (ctrl은 self.cm.play_media로 부르므로 교체가 반영됨)."""
    play, check = cm.play_media, cm.check_session

    def play_media(req: MediaRequest) -> None:
        mon.add("load", req)
        play(req)

    def check_session(then: Callable[[bool], None]) -> None:
        def done(alive: bool) -> None:
            mon.add("alive", alive)
            then(alive)
        check(done)

    cm.play_media, cm.check_session = play_media, check_session


def droptest(cm: CastManager, ctrl: PlaybackController, mon: Monitor) -> bool:
    """실기기 끊김 시험 3장면. 각 장면: 통과 / 부분 통과(세션이 없어 끊긴 위치에서 다시 불러옴) / 실패."""
    results: list[str] = []

    def report(name: str, verdict: str, detail: str) -> None:
        results.append(verdict)
        print(f"[끊김 시험] {name}: {verdict} — {detail}")

    def cycle(t0: float) -> str | None:
        err = drop_connection(cm)
        if err:
            return err
        print("  연결을 끊었습니다. 다시 연결 대기…")
        if not mon.wait(lambda: mon.since(t0, "lost"), 10):
            return "LOST가 오지 않음 (이 방법으로는 끊김이 재현되지 않음)"
        if not mon.wait(lambda: mon.since(t0, "reconnected"), 30):
            return "30초 안에 다시 연결되지 않음"
        if not mon.wait(lambda: mon.since(t0, "alive"), 20):
            return "세션 확인 결과가 오지 않음"
        return None

    def facts(t0: float) -> tuple[bool, list[MediaRequest], list[Any]]:
        alive = mon.since(t0, "alive")[-1][1]
        loads = [v for _, v in mon.since(t0, "load")]
        fails = [v for _, v in mon.since(t0, "load_failed")]
        return alive, loads, fails

    def point_text(pos0: float) -> str:
        lp = cm.lost_point
        if lp is None:
            return "끊긴 위치 기록 없음"
        return f"끊긴 위치 {lp[0]:.1f}초{'(일시정지)' if lp[1] else ''} / 끊기 직전 {pos0:.1f}초"

    def wait_reloaded(t: float, timeout: float = 60) -> bool:
        """t 이후 새로 불러오기(LOAD)가 나갔으면, 그 뒤 PLAYING이 아닌 상태(이전 세션 IDLE,
        새 세션 BUFFERING 등)를 한 번 거쳐 다시 PLAYING이 될 때까지 기다린다.
        불러오기 전부터 PLAYING이던 상태로 바로 통과하지 않기 위함 (종료 시 STOP 경합 방지)."""
        if not mon.wait(lambda: mon.since(t, "load"), 5):
            return True                      # 다시 불러오지 않았음 → 기다릴 것 없음
        t_load = mon.since(t, "load")[0][0]

        def ready() -> bool:
            other = False
            for _, v in mon.since(t_load, "state"):
                if v != "PLAYING":
                    other = True
                elif other:
                    return True
            return False

        return mon.wait(ready, timeout)

    # ---- 1. 재생 중 끊김 ----
    name = "1/3 재생 중 끊김"
    print(f"[끊김 시험] {name}: 재생 시작 대기…")
    if not mon.wait(lambda: mon.state == "PLAYING", 90):
        report(name, "실패", "재생이 시작되지 않음")
        return False
    print("  20초 재생 후 끊습니다.")
    time.sleep(20)
    t0, pos0 = time.monotonic(), cm.position()
    err = cycle(t0)
    if err:
        report(name, "실패", err)
        return False
    playing = mon.wait(lambda: mon.state == "PLAYING", 60)
    time.sleep(8)
    alive, loads, fails = facts(t0)
    lp, pos1 = cm.lost_point, cm.position()
    lp_ok = lp is not None and abs(lp[0] - pos0) < 3 and not lp[1]
    detail = (f"{point_text(pos0)}, 세션 {'유지' if alive else '없음'}, 다시 불러오기 {len(loads)}회, "
              f"로드 실패 {fails or '없음'}, 현재 {pos1:.1f}초 {mon.state}")
    if alive and not loads and not fails and playing and pos1 > pos0 + 5 and lp_ok:
        report(name, "통과", detail)
    elif (not alive and len(loads) == 1 and not fails and playing and lp_ok
          and abs((loads[0].start_time or 0.0) - pos0) < 5):
        report(name, "부분 통과", detail)
    else:
        report(name, "실패", detail)

    # ---- 2. 일시정지 중 끊김 ----
    name = "2/3 일시정지 중 끊김"
    print(f"[끊김 시험] {name}")
    cm.pause()
    if not mon.wait(lambda: mon.state == "PAUSED", 15):
        report(name, "실패", "일시정지되지 않음")
    else:
        time.sleep(2)
        t0, pos0 = time.monotonic(), cm.position()
        err = cycle(t0)
        if err:
            report(name, "실패", err)
        else:
            mon.wait(lambda: mon.state == "PAUSED", 60)
            time.sleep(3)
            alive, loads, fails = facts(t0)
            lp = cm.lost_point
            lp_ok = lp is not None and abs(lp[0] - pos0) < 1.5 and lp[1]
            still = mon.state == "PAUSED"
            detail = (f"{point_text(pos0)}, 세션 {'유지' if alive else '없음'}, "
                      f"다시 불러오기 {len(loads)}회, 로드 실패 {fails or '없음'}, 상태 {mon.state}")
            if alive and not loads and not fails and still and lp_ok:
                report(name, "통과", detail)
            elif (not alive and len(loads) == 1 and loads[0].autoplay is False
                  and not fails and still and lp_ok):
                report(name, "부분 통과", detail)
            else:
                report(name, "실패", detail)
    cm.resume()
    mon.wait(lambda: mon.state == "PLAYING", 20)

    # ---- 3. 싱크 변경 직후 끊김 ----
    name = "3/3 싱크 변경 직후 끊김"
    print(f"[끊김 시험] {name}")
    if ctrl.subtitle is None:
        subs = ctrl.subs
        n = next((i for i, t in enumerate(subs.tracks if subs else [], 1) if t.supported), 0)
        if n:
            t = ctrl.select_subtitle(n)
            assert t is not None
            print(f"  자막 {n}번을 켰습니다: {t.display}")
    if ctrl.subtitle is None:
        report(name, "건너뜀", "고를 수 있는 자막이 없음")
    elif not mon.wait(lambda: mon.state == "PLAYING", 30):
        report(name, "실패", "재생 중이 아님")
    else:
        time.sleep(3)
        t0 = time.monotonic()

        def hook() -> None:     # ui 스레드에서 mark_lost 바로 다음 (recover보다 반드시 먼저)
            mon.add("delay", ctrl.adjust_subtitle_delay(0.5))

        mon.lost_hook = hook
        err = cycle(t0)
        mon.lost_hook = None
        if err:
            report(name, "실패", err)
        else:
            mon.wait(lambda: mon.since(t0, "load"), 20)
            first = mon.since(t0, "load")
            t_load = first[0][0] if first else time.monotonic()
            playing = mon.wait(
                lambda: any(v == "PLAYING" for _, v in mon.since(t_load, "state")), 60)
            time.sleep(5)
            loads = mon.since(t0, "load")
            fails = [v for _, v in mon.since(t0, "load_failed")]
            alive_ts, alive = mon.since(t0, "alive")[0]
            early = [ts for ts, _ in loads if ts < alive_ts]
            delayed = bool(mon.since(t0, "delay"))
            detail = (f"싱크 변경 {'끊긴 동안 실행' if delayed else '실행 안 됨'}, "
                      f"세션 {'유지' if alive else '없음'}, 다시 불러오기 {len(loads)}회"
                      f"({f'복구 확인 전 {len(early)}회' if early else '모두 복구 확인 뒤'}), "
                      f"로드 실패 {fails or '없음'}, 상태 {mon.state}")
            ok = delayed and len(loads) == 1 and not early and not fails and playing
            report(name, "통과" if ok else "실패", detail)
        t_back = time.monotonic()
        ctrl.adjust_subtitle_delay(0)       # 원래 싱크로 되돌림 (다시 불러옴)
        if not wait_reloaded(t_back):                                  # 새 세션 PLAYING까지
            print("  (원래 싱크로 다시 불러온 뒤 재생을 확인하지 못함 — 판정에는 영향 없음)")

    print("[끊김 시험] 결과:", ", ".join(results))
    return "실패" not in results


# ===================== 자가검사 (TV 없이) =====================
class _FakeCM:
    """CastManager 대역. 실제처럼 끊기면 수신기 상태(위치·일시정지)가 지워진다."""

    def __init__(self) -> None:
        self.device = SimpleNamespace(host="10.0.0.9", name="시험 TV")
        self.pos, self.is_paused = 0.0, False
        self.loading = False     # 재생 요청 뒤 첫 재생 전
        self.other_app = False   # 다시 연결 때 TV에 다른 앱 (D138)

        self.lost_point: tuple[float, bool] | None = None
        self.loads: list[MediaRequest] = []
        self.pending: Callable[[bool], None] | None = None

    def position(self) -> float:
        return self.pos

    @property
    def paused(self) -> bool:
        return self.is_paused

    def play_media(self, req: MediaRequest) -> None:
        self.loads.append(req)

    def seek(self, _pos: float) -> None:
        pass

    def set_subtitle(self, _tid: int | None) -> None:
        pass

    def set_text_style(self, _style: dict) -> None:
        pass

    def stop(self, then: Callable[[], None] | None = None) -> None:
        if then:
            then()

    def check_session(self, then: Callable[[bool], None]) -> None:
        self.pending = then

    def drop(self, pos: float, paused: bool) -> None:
        self.lost_point = (pos, paused)
        self.pos, self.is_paused = 0.0, False

    def answer(self, alive: bool) -> None:
        then, self.pending = self.pending, None
        if then:
            then(alive)


class _FakeServer:
    def __init__(self) -> None:
        self.n = 0
        self.unregistered: list[str] = []

    def register(self, _res: Any, prefix: str = "media") -> str:
        self.n += 1
        return f"{prefix}/{self.n}"

    def url_for(self, route: str, ip: str) -> str:
        return f"http://{ip}:8765/{route}"

    def unregister(self, route: str) -> None:
        self.unregistered.append(route)


class _FakeSubs:
    supported = True
    tracks: list = []

    def __init__(self) -> None:
        self._d = 0.0

    def get(self, _name: str) -> None:
        return None

    def cast_tracks(self, _base: str) -> list[dict]:
        return [{"trackId": 1}]

    def find(self, _key: str | None) -> None:
        return None

    def delay(self, _tid: int) -> float:
        return self._d

    def set_delay(self, _tid: int, v: float) -> None:
        self._d = v

    def track(self, tid: int) -> Any:
        return SimpleNamespace(label="시험 자막", track_id=tid)


def _fake_plan(order: int) -> Any:
    return SimpleNamespace(mode=Mode.DIRECT, video_copy=True, summary="DIRECT (시험)",
                           audio_copy=True, fps_cap=None,
                           audio=SimpleNamespace(order=order, label=f"음성 {order + 1}"))


def _fresh(cm: _FakeCM | None = None, callbacks: CastCallbacks | None = None
           ) -> tuple[_FakeCM, PlaybackController, _FakeServer]:
    cm, server = cm or _FakeCM(), _FakeServer()
    ctrl = PlaybackController(cm, server, None, callbacks or CastCallbacks())  # type: ignore[arg-type]
    ctrl.item = SimpleNamespace(title="시험", audio_stream=None, subtitle_key=None)
    ctrl.info = SimpleNamespace(path=Path("selftest.mp4"), duration=6000.0)
    ctrl.plan = _fake_plan(0)
    ctrl.subs, ctrl._sub_id = _FakeSubs(), 1  # pylint: disable=protected-access
    ctrl.play(0.0)
    cm.loads.clear()
    return cm, ctrl, server


def _start(req: MediaRequest) -> float:
    return req.start_time or 0.0


def _desc(cm: _FakeCM) -> str:
    if not cm.loads:
        return "다시 불러오기 없음"
    return "불러오기 " + ", ".join(
        f"@{_start(r):.1f}초{'' if r.autoplay else '(일시정지)'}" for r in cm.loads)


def _sp_alive():
    cm, ctrl, _ = _fresh()
    cm.drop(1000.0, False)
    ctrl.mark_lost()
    rec = ctrl.recover()
    cm.answer(True)
    return rec and not cm.loads, _desc(cm)


def _sp_dead_pos():
    cm, ctrl, _ = _fresh()
    cm.drop(1234.5, False)
    ctrl.mark_lost()
    ctrl.recover()
    cm.answer(False)
    r = cm.loads[-1] if cm.loads else None
    return len(cm.loads) == 1 and _start(r) == 1234.5 and r is not None and r.autoplay, _desc(cm)


def _sp_dead_paused():
    cm, ctrl, _ = _fresh()
    cm.drop(500.0, True)
    ctrl.mark_lost()
    ctrl.recover()
    cm.answer(False)
    r = cm.loads[-1] if cm.loads else None
    return len(cm.loads) == 1 and _start(r) == 500.0 and r is not None and not r.autoplay, _desc(cm)


def _sp_delay_held():
    cm, ctrl, server = _fresh()
    route = ctrl._route  # pylint: disable=protected-access
    cm.drop(800.0, False)
    ctrl.mark_lost()
    ctrl.adjust_subtitle_delay(0.5)
    held = not cm.loads and ctrl._route == route and not server.unregistered  # noqa
    ctrl.recover()
    cm.pos = 805.0                 # 복구 뒤 수신기가 알려 준 현재 위치
    cm.answer(True)
    ok = held and len(cm.loads) == 1 and _start(cm.loads[0]) == 805.0
    return ok, f"끊긴 동안 {'보류됨' if held else '실행됨(HLS 세션 닫힘)'}, {_desc(cm)}"


def _sp_delay_during_check():
    cm, ctrl, _ = _fresh()
    cm.drop(400.0, False)
    ctrl.mark_lost()
    ctrl.recover()
    ctrl.adjust_subtitle_delay(0.5)          # 세션 확인 응답을 기다리는 중
    held = not cm.loads
    cm.pos = 402.0
    cm.answer(True)
    ok = held and len(cm.loads) == 1 and _start(cm.loads[0]) == 402.0
    return ok, f"확인 중 {'보류됨' if held else '실행됨'}, {_desc(cm)}"


def _sp_audio_held():
    cm, ctrl, _ = _fresh()
    cm.drop(900.0, True)
    ctrl.mark_lost()
    ctrl.set_audio(1)
    held = not cm.loads
    ctrl.recover()
    cm.answer(False)
    r = cm.loads[-1] if cm.loads else None
    audio = ctrl.plan.audio if ctrl.plan else None
    ok = (held and len(cm.loads) == 1 and _start(r) == 900.0 and r is not None and not r.autoplay
          and audio is not None and audio.order == 1)
    return ok, f"끊긴 동안 {'보류됨' if held else '실행됨'}, {_desc(cm)}"


def _sp_giveup():
    cm, ctrl, _ = _fresh()
    cm.drop(700.0, False)
    ctrl.mark_lost()
    ctrl.shutdown()                          # 재연결 포기 → 송출 정리 (끊김 기억은 남음)
    rec = ctrl.recover()
    ok = rec and cm.pending is None and len(cm.loads) == 1 and _start(cm.loads[0]) == 700.0
    return ok, _desc(cm)


def _sp_user_disconnect():
    cm, ctrl, _ = _fresh()
    cm.drop(600.0, False)
    ctrl.mark_lost()
    ctrl.forget_lost()                       # 메뉴 "연결 해제"
    ctrl.shutdown()
    rec = ctrl.recover()
    return not rec and not cm.loads, _desc(cm)


def _sp_stop():
    cm, ctrl, _ = _fresh()
    cm.drop(600.0, False)
    ctrl.mark_lost()
    ctrl.stop()
    rec = ctrl.recover()
    return not rec and not cm.loads, _desc(cm)


def _sp_seek_log():
    lines: list[str] = []

    class _Grab(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            lines.append(record.getMessage())

    log = logging.getLogger("core.player")
    grab, level, prop = _Grab(), log.level, log.propagate
    log.addHandler(grab)
    log.setLevel(logging.INFO)               # 자가검사는 ERROR만 보이므로 잠시 낮춤
    log.propagate = False
    try:
        _cm, ctrl, _ = _fresh()
        ctrl.seek(123.45)
    finally:
        log.removeHandler(grab)
        log.setLevel(level)
        log.propagate = prop
    return "탐색: 123.5초" in lines, f"{lines}"


def _sp_new_play():
    cm, ctrl, _ = _fresh()
    cm.drop(300.0, False)
    ctrl.mark_lost()
    ctrl.play(0.0)                           # 직접 연결 후 새로 재생 → 끊김 상태 지움
    rec = ctrl.recover()
    ctrl.adjust_subtitle_delay(0.5)          # 이제는 바로 다시 불러와야 함
    return not rec and len(cm.loads) == 2, _desc(cm)


def _sp_late_answer():
    cm, ctrl, _ = _fresh()
    cm.drop(100.0, False)
    ctrl.mark_lost()
    ctrl.recover()
    first, cm.pending = cm.pending, None
    cm.drop(200.0, False)                    # 확인 중 다시 끊김
    ctrl.mark_lost()
    assert first is not None
    first(False)                             # 첫 번째 확인 결과가 늦게 도착
    ignored = not cm.loads
    ctrl.recover()
    cm.answer(False)
    ok = ignored and len(cm.loads) == 1 and _start(cm.loads[0]) == 200.0
    return ok, f"늦은 결과 {'무시됨' if ignored else '반영됨'}, {_desc(cm)}"


_PLAYER_CASES = [
    ("재생 중 끊김 → 세션 유지면 다시 불러오지 않음", _sp_alive),
    ("세션 없음 → 끊긴 위치부터 (상태가 지워진 뒤에도)", _sp_dead_pos),
    ("일시정지 중 끊김 → 일시정지 유지로 다시 불러옴", _sp_dead_paused),
    ("끊긴 동안 싱크 변경 → 보류 후 복구 뒤 1회", _sp_delay_held),
    ("세션 확인 중 싱크 변경 → 보류 후 1회", _sp_delay_during_check),
    ("끊긴 동안 음성 변경 → 보류 후 끊긴 위치에서 1회", _sp_audio_held),
    ("재연결 포기 후 다시 연결 → 끊긴 위치부터", _sp_giveup),
    ("메뉴 연결 해제 후 → 이어 재생 안 함", _sp_user_disconnect),
    ("정지 후 → 이어 재생 안 함", _sp_stop),
    ("탐색하면 INFO 한 줄 (버퍼링 판정용)", _sp_seek_log),
    ("새로 재생한 뒤 → 끊김 상태 해제", _sp_new_play),
    ("늦게 온 세션 확인 결과 → 무시", _sp_late_answer),
]


class _FakeCtl:
    """GET_STATUS를 받는 컨트롤러 대역: fails번 exc를 던진 뒤 reply로 응답."""

    def __init__(self, fails: int = 0, exc: Callable[[], Exception] = NotConnected,
                 reply: tuple = (True, {"status": []})) -> None:
        self.fails, self.exc, self.reply, self.sent = fails, exc, reply, 0

    def send_message(self, _msg: dict, callback_function=None, **_kw) -> None:
        self.sent += 1
        if self.fails > 0:
            self.fails -= 1
            raise self.exc()
        if callback_function:
            callback_function(*self.reply)


def _manager_cases(check: Callable[[str, bool, str], None]) -> None:
    # pylint: disable=protected-access
    cm = CastManager(CastCallbacks())
    cm.READY_POLL = 0.01
    cast = object()
    cm._cast = cast

    def case(name: str, fn: Callable[[], tuple[bool, str]]) -> None:
        try:
            ok, detail = fn()
        except Exception as err:  # pylint: disable=broad-except
            ok, detail = False, f"예외: {err!r}"
        check(name, ok, detail)

    def add_host():
        added, closed = [], []
        cm._browser = SimpleNamespace(host_browser=SimpleNamespace(add_hosts=added.extend),
                                      stop_discovery=lambda: closed.append("검색"))
        cm._zconf = SimpleNamespace(close=lambda: closed.append("zeroconf"))
        saved, cm.start_discovery = cm.start_discovery, lambda: None
        try:
            cm.add_known_host("192.0.2.10")
        finally:
            cm.start_discovery, cm._browser, cm._zconf = saved, None, None
        return added == ["192.0.2.10"] and not closed, f"추가 {added}, 닫음 {closed}"

    case("연결된 채 IP로 기기 추가 → 검색을 닫지 않음 (닫으면 끊긴 뒤 다시 연결이 끝없이 헛돎)", add_host)

    def ask_retry():
        ctl = _FakeCtl(fails=3)
        r, why = cm._ask(cast, ctl, time.monotonic() + 1.0)
        return r is not None and ctl.sent == 4, f"시도 {ctl.sent}회 {why}"

    def ask_timeout():
        ctl = _FakeCtl(fails=10_000)
        r, why = cm._ask(cast, ctl, time.monotonic() + 0.2)
        return r is None and "채널 준비 안 됨" in why, why

    def ask_error():
        ctl = _FakeCtl(fails=1, exc=lambda: PyChromecastError("시험 오류"))
        r, why = cm._ask(cast, ctl, time.monotonic() + 1.0)
        return r is None and ctl.sent == 1 and "오류" in why, f"시도 {ctl.sent}회 {why}"

    def ask_false():
        r, why = cm._ask(cast, _FakeCtl(reply=(False, None)), time.monotonic() + 1.0)
        return r is None and why == "응답 없음", why

    def status(url: str, state: str, pos: float) -> MediaStatus:
        st = MediaStatus()
        st.content_id, st.player_state, st.current_time = url, state, pos
        st.media_session_id = 1
        st.last_updated = datetime.now(timezone.utc)
        return st

    lost = ConnectionStatus(CONNECTION_STATUS_LOST, None, None)
    req_a = MediaRequest(url="http://t/a", mime="video/mp4", title="t", duration=6000.0)

    def point_paused():
        cm._req = req_a
        cm.new_media_status(status(req_a.url, "PAUSED", 321.0))
        cm.new_media_status(MediaStatus())       # LOST 직전 pychromecast가 보내는 빈 상태
        cm._on_conn_status(cast, lost)
        lp = cm.lost_point
        return lp is not None and abs(lp[0] - 321.0) < 0.01 and lp[1], f"{lp}"

    def point_playing():
        cm._req = req_a
        cm.new_media_status(status(req_a.url, "PLAYING", 100.0))
        time.sleep(0.3)
        cm.new_media_status(MediaStatus())
        cm._on_conn_status(cast, lost)
        lp = cm.lost_point
        return lp is not None and abs(lp[0] - 100.3) < 0.15 and not lp[1], f"{lp}"

    def point_before_first_status():
        cm._req = MediaRequest(url="http://t/b", mime="video/mp4", title="t",
                               start_time=50.0, autoplay=False)
        cm._on_conn_status(cast, lost)           # 기록은 이전 주소(a) 것뿐
        lp = cm.lost_point
        return lp == (50.0, True), f"{lp}"

    def state_log():
        lines: list[str] = []

        class _Grab(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                if record.getMessage().startswith("재생 상태:"):
                    lines.append(record.getMessage())

        log = logging.getLogger("core.cast_manager")
        grab, level, prop = _Grab(), log.level, log.propagate
        log.addHandler(grab)
        log.setLevel(logging.INFO)               # 자가검사는 ERROR만 보이므로 잠시 낮춤
        log.propagate = False                    # 화면에는 내보내지 않음
        try:
            cm._req = req_a
            cm._play_state = ("PAUSED", time.monotonic())
            cm.new_media_status(status(req_a.url, "PLAYING", 10.0))
            cm.new_media_status(status(req_a.url, "PLAYING", 10.5))   # 같은 상태 → 줄 없음
            time.sleep(0.2)
            cm.new_media_status(status(req_a.url, "BUFFERING", 10.7))
            cm.new_media_status(MediaStatus())                        # 빈 상태(UNKNOWN) → 무시
            cm.new_media_status(status(req_a.url, "PLAYING", 11.0))
        finally:
            log.removeHandler(grab)
            log.setLevel(level)
            log.propagate = prop
        heads = [ln.split(",")[0] for ln in lines]
        want = ["재생 상태: PAUSED → PLAYING", "재생 상태: PLAYING → BUFFERING",
                "재생 상태: BUFFERING → PLAYING"]
        secs = float(lines[1].split(", ")[1].rstrip("초")) if len(lines) > 1 else -1.0
        return heads == want and secs >= 0.2, f"{lines}"

    def jump_log():
        """TV 리모컨 탐색(O109): 위치가 크게 뛰면 상태 전환 줄보다 먼저 '위치 점프:' 한 줄."""
        lines: list[str] = []

        class _Grab(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                lines.append(record.getMessage().split(",")[0])

        log = logging.getLogger("core.cast_manager")
        grab, level, prop = _Grab(), log.level, log.propagate
        log.addHandler(grab)
        log.setLevel(logging.INFO)
        log.propagate = False
        try:
            cm._req, cm._last_point = req_a, None
            cm._play_state = ("PLAYING", time.monotonic())
            cm.new_media_status(status(req_a.url, "PLAYING", 10.0))
            cm.new_media_status(status(req_a.url, "PAUSED", 10.5))    # 자연스러운 진행 → 없음
            cm.new_media_status(status(req_a.url, "PLAYING", 20.5))   # 리모컨 +10초
        finally:
            log.removeHandler(grab)
            log.setLevel(level)
            log.propagate = prop
        want = ["재생 상태: PLAYING → PAUSED", "위치 점프: 10.5 → 20.5초",
                "재생 상태: PAUSED → PLAYING"]
        return lines == want, f"{lines}"

    # ---- 연달아 끊김·확인 중 끊김·수신기 상태 대기 ----
    apps_reply = (True, {"status": {"applications": [{"appId": "CC1AD845"}]}})  # 기본 수신 앱
    media_reply = (True, {"status": [{"playerState": "PLAYING",
                                      "media": {"contentId": req_a.url}}]})

    def fake_cast(rx: _FakeCtl, media: _FakeCtl) -> Any:
        media.status = MediaStatus()             # type: ignore[attr-defined]
        return SimpleNamespace(socket_client=SimpleNamespace(receiver_controller=rx),
                               media_controller=media)

    def point_double_lost():
        cm._req = req_a
        cm.new_media_status(status(req_a.url, "PAUSED", 654.0))
        cm._on_conn_status(cast, lost)
        first = cm._lost
        cm._on_conn_status(cast, lost)           # 다시 연결 직후 또 끊김 (_req는 이미 비어 있음)
        lp = cm.lost_point
        ok = (first is not None and cm._lost is first and lp is not None
              and abs(lp[0] - 654.0) < 0.01 and lp[1])
        return ok, f"{lp}, 요청 기억 {'유지' if cm._lost is first else '지워짐'}"

    def check_held():
        class _LostOnSend(_FakeCtl):
            def send_message(self, msg, callback_function=None, **kw):
                cm._on_conn_status(fc, lost)     # 확인 중에 다시 끊김
                super().send_message(msg, callback_function=callback_function, **kw)

        fc = fake_cast(_LostOnSend(reply=apps_reply), _FakeCtl(reply=media_reply))
        cm._cast, cm._req = fc, None
        cm._lost = mem = (req_a, None)
        cm._rx_ready.set()
        got = threading.Event()
        cm.check_session(lambda _alive: got.set())
        called = got.wait(0.3)
        ok = not called and cm._lost is mem
        return ok, (f"결과 {'전달됨' if called else '보류'}, "
                    f"요청 기억 {'유지' if cm._lost is mem else '지워짐'}")

    def check_waits_rx():
        rx = _FakeCtl(reply=apps_reply)
        fc = fake_cast(rx, _FakeCtl(reply=media_reply))
        cm._cast, cm._req = fc, None
        cm._lost = (req_a, None)
        cm._rx_ready.clear()                     # 다시 연결 직후: 수신기 상태 아직 안 옴
        res: list[bool] = []
        got = threading.Event()
        cm.check_session(lambda alive: (res.append(alive), got.set()))
        time.sleep(0.3)
        early = rx.sent
        cm.new_cast_status(SimpleNamespace(volume_level=1.0, volume_muted=False,
                                           app_id="CC1AD845"))
        got.wait(2.0)
        ok = early == 0 and rx.sent == 1 and res == [True]
        return ok, f"상태 받기 전 전송 {early}회, 뒤 {rx.sent}회, 결과 {res}"

    def check_other_app():
        """다시 연결 때 TV에 다른 앱(유튜브)이 떠 있으면 세션 없음 + other_app (D138).
        대기 화면(isIdleScreen)은 다른 앱으로 치지 않는다."""
        idle = (True, {"status": {"applications": [{"appId": "E8C28D3C", "isIdleScreen": True}]}})
        fc = fake_cast(_FakeCtl(reply=idle), _FakeCtl(reply=media_reply))
        cm._cast, cm._req = fc, None
        cm._lost = (req_a, None)
        cm._rx_ready.set()
        got0 = threading.Event()
        cm.check_session(lambda _alive: got0.set())
        got0.wait(2.0)
        idle_other = cm.other_app
        youtube = (True, {"status": {"applications": [{"appId": "233637DE"}]}})
        fc = fake_cast(_FakeCtl(reply=youtube), _FakeCtl(reply=media_reply))
        cm._cast, cm._req = fc, None
        cm._lost = (req_a, None)
        cm._rx_ready.set()
        res: list[bool] = []
        got = threading.Event()
        cm.check_session(lambda alive: (res.append(alive), got.set()))
        got.wait(2.0)
        ok = res == [False] and cm.other_app and not idle_other
        return ok, f"결과 {res}, 다른 앱 {cm.other_app}, 대기 화면은 다른 앱 {idle_other}"

    def reload_holds_pos():
        """다시 불러오는 동안 TV가 보내는 위치 0을 내보내지 않음 (2026-11-02 실기기 로그 순서)."""
        req_r = MediaRequest(url="http://t/r", mime="video/mp4", title="t",
                             start_time=2173.6, duration=6000.0)
        seen: list[tuple[float, float]] = []
        got: list[PlaybackState] = []

        def push(state: str, pos: float, sid: int) -> None:
            st = status(req_r.url, state, pos)
            st.media_session_id = sid
            mc.status = st
            cm.new_media_status(st)
            seen.append((round(cm.position(), 1), round(got[-1].position, 1)))

        def play_media(*_a: Any, **_kw: Any) -> None:
            push("IDLE", 0.0, 1)                 # 이전 세션 중단 (INTERRUPTED)
            push("BUFFERING", 0.0, 2)            # 새 세션, 위치 아직 0 → 대기 해제

        mc = SimpleNamespace(status=status(req_a.url, "PLAYING", 2173.6), play_media=play_media)
        cm._cast = SimpleNamespace(app_id=cm_mod.APP_MEDIA_RECEIVER, media_controller=mc)
        cm.cb.on_media_status = got.append
        try:
            cm._do_play(req_r)
            push("BUFFERING", 2173.6, 2)
            push("PLAYING", 2174.0, 2)
        finally:
            cm._cast, cm.cb.on_media_status = cast, None
        want = [(2173.6, 2173.6)] * 3 + [(2174.0, 2174.0)]
        return seen == want, f"(위치, 상태 신호) {seen}"

    def reload_defers_seek():
        """다시 불러오는 중 탐색은 새 세션이 재생을 시작한 뒤 마지막 값 한 번만 (BUFFERING 중
        보내면 TV가 5초 넘게 응답하지 않아 거짓 '이동 실패', 2026-11-02 실기기 로그)."""
        req_r = MediaRequest(url="http://t/r2", mime="video/mp4", title="t",
                             start_time=1834.4, duration=6000.0)
        sent: list[float] = []
        sent_ev = threading.Event()

        def push(state: str, pos: float, sid: int) -> None:
            st = status(req_r.url, state, pos)
            st.media_session_id = sid
            mc.status = st
            cm.new_media_status(st)

        def seek(pos: float, timeout: float = 0.0) -> None:
            sent.append(pos)
            sent_ev.set()

        mc = SimpleNamespace(status=status(req_a.url, "PLAYING", 1834.4), seek=seek,
                             play_media=lambda *_a, **_kw: push("BUFFERING", 0.0, 2))
        cm._cast = SimpleNamespace(app_id=cm_mod.APP_MEDIA_RECEIVER, media_controller=mc)
        try:
            cm._do_play(req_r)
            cm._media_cmd("seek", 2200.0)
            cm._media_cmd("seek", 2225.0)
            during, held = list(sent), round(cm.position(), 1)
            push("PLAYING", 1834.5, 2)
            sent_ev.wait(2.0)
            time.sleep(0.1)                      # 두 번 나가지 않는지
        finally:
            cm._cast = cast
        ok = during == [] and held == 2225.0 and sent == [2225.0]
        return ok, f"불러오는 중 보냄 {during}, 위치 {held}, 재생 뒤 보냄 {sent}"

    def loading_until_start():
        """재생 요청부터 새 세션이 PLAYING이 될 때까지 loading (D134). LOAD가 실패하면 바로 풀림."""
        req_r = MediaRequest(url="http://t/r3", mime="video/mp4", title="t", start_time=50.0)
        req_f = MediaRequest(url="http://t/r4", mime="video/mp4", title="t")
        seen: list[bool] = []

        def push(url: str, state: str, sid: int) -> None:
            st = status(url, state, 0.0)
            st.media_session_id = sid
            mc.status = st
            cm.new_media_status(st)

        mc = SimpleNamespace(status=status(req_a.url, "PLAYING", 50.0),
                             play_media=lambda *_a, **_kw: push(req_r.url, "BUFFERING", 2))
        cm._cast = SimpleNamespace(app_id=cm_mod.APP_MEDIA_RECEIVER, media_controller=mc)
        try:
            cm._loading = req_r                  # play_media가 큐에 넣을 때 하는 일
            seen.append(cm.loading)
            cm._do_play(req_r)
            seen.append(cm.loading)              # 세션은 생겼지만 아직 BUFFERING
            push(req_r.url, "PLAYING", 2)
            seen.append(cm.loading)
            mc.play_media = lambda *_a, **kw: kw["callback_function"](     # TV가 LOAD를 거절
                False, {"type": "LOAD_FAILED"})
            cm._loading = req_f
            cm._do_play(req_f)
            seen.append(cm.loading)
        finally:
            cm._cast, cm._loading = cast, None
        return seen == [True, True, False, False], f"요청 뒤·BUFFERING·PLAYING·실패 {seen}"

    def launch_waits():
        """다른 Android 앱이 떠 있으면 수신 앱 실행이 약 18초 걸린다 (O105, 2026-10-23 droptest).
        기본 10초로 기다리면 LOAD를 보내지 못하므로 그보다 길게 기다린 뒤 LOAD."""
        calls: list[Any] = []
        mc = SimpleNamespace(status=status("", "IDLE", 0.0), play_media=lambda *_a, **_kw:
                             (calls.append("load"), push_new()))

        def push_new() -> None:
            st = status("http://t/l", "BUFFERING", 0.0)
            st.media_session_id = 9
            mc.status = st
            cm.new_media_status(st)

        def start_app(app_id: str, timeout: float = 10.0) -> None:
            calls.append(("start", app_id, timeout))

        cm._cast = SimpleNamespace(app_id="ANDROID_APP", media_controller=mc, start_app=start_app)
        try:
            cm._do_play(MediaRequest(url="http://t/l", mime="video/mp4", title="t"))
        finally:
            cm._cast = cast
        ok = (len(calls) == 2 and calls[0][1] == cm_mod.APP_MEDIA_RECEIVER
              and calls[0][2] >= 25.0 and calls[1] == "load")
        return ok, f"{calls}"

    def error_idle_alerts():
        """오류 코드 없는 LOAD_FAILED는 pychromecast가 알리지 않으므로 IDLE/ERROR로 알린다.
        코드가 있어 이미 알렸으면 두 번 알리지 않고, 다른 주소의 오류는 무시한다."""
        got: list[str] = []
        codes: list[int] = []

        def idle_error(url: str) -> None:
            st = status(url, "IDLE", 0.0)
            st.idle_reason = "ERROR"
            cm.new_media_status(st)

        cm._cast = SimpleNamespace()
        cm.cb.on_error, cm.cb.on_load_failed = got.append, lambda c, _n: codes.append(c)
        cm._req, cm._expect_app, cm._failed_fired = req_a, True, False
        try:
            idle_error("http://t/old")
            other = len(got)
            idle_error(req_a.url)
            idle_error(req_a.url)
            once = len(got)
            cm._failed_fired = False
            cm.load_media_failed(1, 104)
            idle_error(req_a.url)
        finally:
            cm._cast, cm.cb.on_error, cm.cb.on_load_failed = cast, None, None
            cm._req, cm._expect_app = None, False
        ok = other == 0 and once == 1 and len(got) == 1 and codes == [104]
        return ok, f"다른 주소 {other}회, 같은 주소 {once}회, 코드 있음 {codes}, 전체 {got}"

    def undelivered_cmd():
        """소켓 쓰기 오류 등으로 명령을 못 보내면 pychromecast는 RequestFailed → "재생 실패"가 아니라 복구 중 안내 (O106)."""
        got: list[str] = []

        def fail(*_a, **_kw):
            raise RequestFailed("play")

        cm._cast = SimpleNamespace(media_controller=SimpleNamespace(play=fail))
        cm.cb.on_error = got.append
        try:
            cm._media_cmd("play")
        finally:
            cm._cast, cm.cb.on_error = cast, None
        return (len(got) == 1 and got[0].startswith("연결 복구 중이라") and "실패" not in got[0]), f"{got}"

    try:
        case("O106 명령을 보내지 못함(RequestFailed) → \"재생 실패\" 대신 연결 복구 중 안내", undelivered_cmd)
        case("세션 확인: 준비 전 오류 3회 뒤 응답 → 다시 시도해 받음", ask_retry)
        case("세션 확인: 준비 전 오류가 계속 → 기한 뒤 '채널 준비 안 됨'", ask_timeout)
        case("세션 확인: 그 밖의 오류 → 다시 시도 없이 실패", ask_error)
        case("세션 확인: 대기 요청 강제 완료(False) → '응답 없음'", ask_false)
        case("끊긴 위치: 일시정지 중 (빈 상태에 지워지지 않음)", point_paused)
        case("재생 상태 전환 로그: 바뀔 때만 한 줄, 이전 상태 유지 시간", state_log)
        case("위치 점프 로그: 리모컨 탐색은 상태 전환 줄보다 먼저 (O109)", jump_log)
        case("끊긴 위치: 재생 중 경과 시간 반영", point_playing)
        case("끊긴 위치: 첫 상태 전 끊김 → 시작 위치·autoplay 기준", point_before_first_status)
        case("끊긴 위치: 연달아 두 번 끊김 → 처음 위치 유지", point_double_lost)
        case("세션 확인: 확인 중 다시 끊김 → 판정 보류·기억 유지", check_held)
        case("세션 확인: 수신기 상태 받기 전에는 보내지 않음", check_waits_rx)
        case("F6-7 세션 확인: TV에 다른 앱 → 세션 없음·다른 앱 표시, 대기 화면은 아님 (D138)", check_other_app)
        case("다시 불러오는 동안 위치 0 → 시작 위치 유지", reload_holds_pos)
        case("다시 불러오는 중 탐색 → 재생 시작 뒤 마지막 값 한 번", reload_defers_seek)
        case("재생 요청~첫 PLAYING 동안만 불러오는 중, 실패하면 풀림 (D134)", loading_until_start)
        case("다른 앱이 떠 있음 → 수신 앱 실행을 18초 넘게 기다린 뒤 LOAD", launch_waits)
        case("오류 코드 없는 재생 실패(IDLE/ERROR) → 현재 주소만 한 번 알림", error_idle_alerts)
    finally:
        cm._cast, cm._req, cm._expect_app = None, None, False
        cm.shutdown(timeout=1.0)


def _reconnect_cases(check: Callable[[str, bool, str], None]) -> None:
    """pychromecast가 포기한 뒤 마지막 IP로 직접 다시 연결 (D056). 기한·간격은 짧게 줄여 시험."""
    # pylint: disable=protected-access
    lost = ConnectionStatus(CONNECTION_STATUS_LOST, None, None)
    gone = ConnectionStatus(CONNECTION_STATUS_DISCONNECTED, None, None)
    req = MediaRequest(url="http://t/r", mime="video/mp4", title="t", duration=6000.0)

    def run(fails: int, cut_after: float | None = None, found_host: str | None = None) -> dict:
        ev = {"connected": [], "disconnected": 0, "tries": []}
        done = threading.Event()

        def on_conn(dev) -> None:
            ev["connected"].append(dev)
            done.set()

        def on_gone() -> None:
            ev["disconnected"] += 1
            done.set()

        cm = CastManager(CastCallbacks(on_connected=on_conn, on_disconnected=on_gone))
        cm.RECONNECT_FOR, cm.RECONNECT_EVERY = 0.6, 0.1
        old = SimpleNamespace(disconnect=lambda timeout=None: None)
        new = SimpleNamespace(register_status_listener=lambda _l: None,
                              media_controller=SimpleNamespace(
                                  register_status_listener=lambda _l: None),
                              register_connection_listener=lambda _l: None,
                              socket_client=SimpleNamespace(host="10.0.0.9"), status=None,
                              disconnect=lambda timeout=None: None)
        dev = DeviceInfo(uuid4(), "시험 TV", None, "10.0.0.9")

        def open_cast(d: DeviceInfo) -> Any:
            ev["tries"].append((time.monotonic(), d.host))
            if len(ev["tries"]) <= fails:
                raise PyChromecastError("시험 연결 실패")
            return new

        cm._open_cast = open_cast                # type: ignore[method-assign]
        cm._cast, cm._device, cm._req = old, dev, req
        if found_host:                           # 검색 목록에 같은 기기가 새 IP로 보임
            cm._browser = SimpleNamespace(devices={dev.uuid: SimpleNamespace(host=found_host)},
                                          stop_discovery=lambda: None)
        try:
            cm._on_conn_status(old, lost)
            ev["lost_kept"] = cm._lost
            cm._on_conn_status(old, gone)        # pychromecast가 다시 연결을 포기
            if cut_after is not None:
                time.sleep(cut_after)
                cm._cast = None                  # 사용자가 끊음 (_do_disconnect와 같은 효과)
                n = len(ev["tries"])
                time.sleep(0.4)
                ev["after_cut"] = len(ev["tries"]) - n
            else:
                done.wait(2.0)
            ev["now_cast"], ev["new"], ev["dev"], ev["lost"] = cm._cast, new, dev, cm._lost
        finally:
            cm._cast = None
            cm.shutdown(timeout=1.0)
        return ev

    def give_up():
        ev = run(fails=10_000)
        t = [x[0] for x in ev["tries"]]
        gaps = [b - a for a, b in zip(t, t[1:])]
        ok = (ev["disconnected"] == 1 and len(t) >= 4 and not ev["connected"]
              and all(0.08 <= g < 0.3 for g in gaps)
              and all(h == "10.0.0.9" for _, h in ev["tries"]))
        return ok, f"시도 {len(t)}회, 간격 {[round(g, 2) for g in gaps]}, 해제 {ev['disconnected']}회"

    def succeed():
        ev = run(fails=2)
        ok = (len(ev["tries"]) == 3 and len(ev["connected"]) == 1
              and ev["connected"][0].uuid == ev["dev"].uuid and ev["now_cast"] is ev["new"]
              and ev["lost"] is not None and ev["lost"] is ev["lost_kept"]
              and ev["disconnected"] == 0)
        return ok, (f"시도 {len(ev['tries'])}회, 연결 {len(ev['connected'])}회, "
                    f"기억 {'유지' if ev['lost'] is not None else '지워짐'}")

    def user_cut():
        ev = run(fails=10_000, cut_after=0.25)
        return ev["after_cut"] == 0 and ev["disconnected"] == 0,             f"끊은 뒤 시도 {ev['after_cut']}회, 해제 알림 {ev['disconnected']}회"

    def new_ip():
        ev = run(fails=1, found_host="10.0.0.42")
        hosts = [h for _, h in ev["tries"]]
        dev = ev["connected"][0] if ev["connected"] else None
        ok = hosts and all(h == "10.0.0.42" for h in hosts) and dev is not None and dev.host == "10.0.0.42"
        return bool(ok), f"시도 IP {hosts}, 연결 {dev.host if dev else '-'}"

    def window():
        return CastManager.RECONNECT_FOR == 120.0, f"RECONNECT_FOR {CastManager.RECONNECT_FOR}"

    def late(fails=5):
        ev = run(fails=fails)                    # 기한(0.6초) 안 마지막 시도에서야 돌아옴
        t = [x[0] for x in ev["tries"]]
        frac = (t[-1] - t[0]) / 0.6 if len(t) > 1 else 0.0
        need = 0.75 if sys.platform == "win32" else 0.6     # 덜 실패한 만큼 일찍 돌아옴
        ok = len(ev["connected"]) == 1 and ev["disconnected"] == 0 and frac >= need
        if not ok and fails > 3 and sys.platform != "win32":   # 느린 Mac 실행기는 간격이 밀려 기한을 넘김 → 한 번 덜 실패하고 다시
            return late(fails - 1)
        return ok, f"시도 {len(t)}회, 성공 시점 기한의 {frac:.0%}, 연결 {len(ev['connected'])}회"

    for name, fn in (("F6-3 다시 연결 기한은 끊긴 뒤 120초 (D137)", window),
                     ("F6-3 다시 연결 중 검색에 같은 기기가 새 IP로 보이면 그 IP로 시도 (D137)", new_ip),
                     ("F6-3 기한 끝 무렵(90초 넘어서)에 돌아와도 조작 없이 연결 (D137)", late),
                     ("다시 연결: 기한까지 같은 간격으로 마지막 IP에 시도한 뒤 포기", give_up),
                     ("다시 연결: 도중 성공 → 끊김 기억 유지한 채 연결 알림", succeed),
                     ("다시 연결: 사용자가 끊으면 시도 중단", user_cut)):
        try:
            ok, detail = fn()
        except Exception as err:  # pylint: disable=broad-except
            ok, detail = False, f"예외: {err!r}"
        check(name, ok, detail)


def _keep_lost_cases(check: Callable[[str, bool, str], None]) -> None:
    """다시 연결 포기 뒤 같은 기기에 연결하면 끊김 기억 유지, 다른 기기면 지움 (D033 ②)."""
    # pylint: disable=protected-access
    req = MediaRequest(url="http://t/k", mime="video/mp4", title="t", duration=6000.0)
    same, other = uuid4(), uuid4()

    def fake_cast(*_a, **_kw) -> Any:
        return SimpleNamespace(wait=lambda timeout=None: None,
                               register_status_listener=lambda _l: None,
                               media_controller=SimpleNamespace(
                                   register_status_listener=lambda _l: None),
                               register_connection_listener=lambda _l: None,
                               socket_client=SimpleNamespace(host="10.0.0.9"), status=None,
                               disconnect=lambda timeout=None: None)

    def run(target, keep: bool) -> bool:
        got = threading.Event()
        cm = CastManager(CastCallbacks(on_connected=lambda _d: got.set()))
        cm._browser = SimpleNamespace(devices={
            u: SimpleNamespace(friendly_name="시험 TV", model_name=None, host="10.0.0.9")
            for u in (same, other)})
        cm._lost = mem = (req, None)            # 포기 뒤: _cast는 없고 기억만 남음
        try:
            cm.connect(target, keep_lost=keep)
            got.wait(2.0)
            return cm._lost is mem
        finally:
            cm._cast, cm._browser = None, None
            cm.shutdown(timeout=1.0)

    def late_device(appear_after: float | None) -> tuple[bool, str]:
        res: dict[str, Any] = {}
        done = threading.Event()
        cm = CastManager(CastCallbacks(
            on_connected=lambda d: (res.setdefault("ok", d), done.set()),
            on_connection_failed=lambda m: (res.setdefault("fail", m), done.set())))
        cm.FIND_WAIT = 0.6
        devs: dict = {}
        cm._browser = SimpleNamespace(devices=devs)
        try:
            t0 = time.monotonic()
            cm.connect(same)
            if appear_after is not None:
                time.sleep(appear_after)             # 다시 찾기 중 mDNS 응답이 늦게 옴
                devs[same] = SimpleNamespace(friendly_name="시험 TV", model_name=None,
                                             host="10.0.0.9")
            done.wait(2.0)
            took = time.monotonic() - t0
        finally:
            cm._cast, cm._browser = None, None
            cm.shutdown(timeout=1.0)
        if appear_after is not None:
            return "ok" in res, f"{took:.2f}초 뒤 {'연결' if 'ok' in res else res}"
        return ("fail" in res and took >= 0.55), f"{took:.2f}초 뒤 {res}"

    saved = cm_mod.pychromecast.get_chromecast_from_cast_info
    cm_mod.pychromecast.get_chromecast_from_cast_info = fake_cast
    try:
        for name, appear in (("[연결]: 목록에 없던 기기가 대기 시간 안에 나타나면 연결", 0.3),
                             ("[연결]: 대기 시간까지 안 나타나면 그때 실패", None)):
            try:
                ok, detail = late_device(appear)
                check(name, ok, detail)
            except Exception as err:  # pylint: disable=broad-except
                check(name, False, f"예외: {err!r}")
        for name, target, keep, want in (
                ("포기 뒤 연결: 같은 기기(keep_lost) → 끊김 기억 유지", same, True, True),
                ("포기 뒤 연결: 다른 기기 → 끊김 기억 지움", other, False, False)):
            try:
                kept = run(target, keep)
                check(name, kept == want, f"기억 {'유지' if kept else '지워짐'}")
            except Exception as err:  # pylint: disable=broad-except
                check(name, False, f"예외: {err!r}")
    finally:
        cm_mod.pychromecast.get_chromecast_from_cast_info = saved


def _buffering_cases(check: Callable[[str, bool, str], None]) -> None:
    def ln(t: str, msg: str) -> str:
        return f"2026-01-01 {t},000 INFO core.x: {msg}"

    lines = [
        ln("10:00:00", "재생: REMUX @0.0 → http://10.0.0.2:8765/hls/x/master.m3u8"),
        ln("10:00:05", "재생 상태: PLAYING → BUFFERING, 3.0초"),     # 불러오기 뒤 5초 → 뺌
        ln("10:05:00", "재생 상태: PLAYING → BUFFERING, 290.0초"),   # 셈
        ln("10:06:00", "탐색: 1200.0초"),
        ln("10:06:09", "재생 상태: PLAYING → BUFFERING, 9.0초"),     # 탐색 뒤 9초 → 뺌
        ln("10:07:00", "자막 싱크 반영: 1250.0초에서 다시 불러옴"),
        ln("10:07:11", "재생 상태: PLAYING → BUFFERING, 11.0초"),    # 10초 넘음 → 셈
        ln("10:08:00", "재생 상태: BUFFERING → PLAYING, 0.5초"),     # 다른 전환 → 무시
        ln("10:09:00", "위치 점프: 1300.0 → 1310.0초"),              # 리모컨 탐색 (O109)
        ln("10:09:02", "재생 상태: PLAYING → BUFFERING, 60.0초"),    # 점프 뒤 2초 → 뺌
        "깨진 줄",
    ]
    try:
        counted, excluded, span = count_buffering_lines(lines)
        ok = ([t[11:19] for t, _ in counted] == ["10:05:00", "10:07:11"]
              and [why for _, why in excluded] == ["재생:", "탐색:", "위치 점프:"]
              and span == 542.0)
        detail = f"셈 {len(counted)}회, 뺌 {len(excluded)}회, 구간 {span:.0f}초"
    except Exception as err:  # pylint: disable=broad-except
        ok, detail = False, f"예외: {err!r}"
    check("버퍼링 판정: 조작 뒤 10초 안은 빼고 셈", ok, detail)
    with tempfile.TemporaryDirectory() as tmp:
        for n in ("castplayer.1.log", "castplayer.log", "castplayer.txt"):
            Path(tmp, n).write_text("", encoding="utf-8")
        names = [Path(p).name for p in gui_log_paths(Path(tmp))]
    check("버퍼링 판정: 기본 입력은 castplayer*.log를 오래된 것부터",
          names == ["castplayer.1.log", "castplayer.log"], f"{names}")


def _paths_cases(check: Callable[[str, bool, str], None]) -> None:
    saved = (paths_mod.bin_dir, os.environ.get("PATH", ""))
    exe = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
    with tempfile.TemporaryDirectory() as tmp:
        bin_, other = Path(tmp, "bin"), Path(tmp, "other")
        bin_.mkdir()
        other.mkdir()
        paths_mod.bin_dir = lambda: bin_
        try:
            (other / exe).write_bytes(b"")
            (other / exe).chmod(0o755)                      # macOS는 실행 권한이 있어야 PATH에서 찾음
            os.environ["PATH"] = str(other)
            p = paths_mod.ffmpeg_path()
            check("ffmpeg 찾기: bin에 없으면 PATH", p.parent == other and p.is_file(), f"{p}")
            (bin_ / exe).write_bytes(b"")
            p = paths_mod.ffmpeg_path()
            check("ffmpeg 찾기: bin이 PATH보다 먼저", p.parent == bin_, f"{p}")
            os.environ["PATH"] = ""
            paths_mod.sys = SimpleNamespace(platform="win32")   # pyright: ignore[reportAttributeAccessIssue]  # Mac은 실제 Homebrew 폴더도 봄
            p = paths_mod.ffprobe_path()
            check("ffmpeg 찾기: 둘 다 없음 → 없는 경로", not p.is_file(), f"{p}")
            (bin_ / "ffmpeg").write_bytes(b"")
            paths_mod.sys = SimpleNamespace(platform="darwin")  # pyright: ignore[reportAttributeAccessIssue]
            p = paths_mod.ffmpeg_path()
            check("F11 macOS는 bin/ffmpeg (확장자 없음)", p == bin_ / "ffmpeg", f"{p}")
        finally:
            paths_mod.bin_dir, os.environ["PATH"] = saved
            paths_mod.sys = sys
    icon = paths_mod.asset_path("cast.ico")
    check("배포 파일: 아이콘 경로 (소스 실행)", icon.is_file(), f"{icon.relative_to(app_dir())}")


def _socket_lock_cases(check: Callable[[str, bool, str], None]) -> None:
    """O111·O106: 보내기·채널 닫기·읽기가 겹쳐도 소켓은 한 번에 하나만 쓰고, 서로 기다리다 멈추지 않는다
    (R§4 T19). 진짜 SocketClient에 소켓만 대역 (pychromecast 14.1.1 원본 확인, R§5)."""
    busy = [0, 0]   # [지금 소켓을 쓰는 수, 최대값]
    done: list[str] = []

    def use(*_args: Any) -> bytes:
        busy[0] += 1
        busy[1] = max(busy)
        time.sleep(0.002)
        busy[0] -= 1
        return b"x"

    sc = SocketClient(cast_type="cast", tries=1, timeout=1, retry_wait=1, services=set(), zconf=None)
    sc.connecting = False
    sc.socket = SimpleNamespace(sendall=use, recv=use, pending=lambda: 0,      # type: ignore[assignment]
                                settimeout=lambda _t: None)
    sc.remote_selector_key = SimpleNamespace(events=selectors.EVENT_READ)      # type: ignore[assignment]
    # pylint: disable=protected-access
    jobs: dict[str, Callable[[], Any]] = {
        "보내기": lambda: sc.send_message("receiver-0", "urn:x-cast:selftest", {}),
        "채널 닫기": lambda: sc.disconnect_channel("receiver-0"),
        "읽기": sc._read_bytes_from_socket}

    def run(name: str) -> None:
        for _ in range(20):
            jobs[name]()
        done.append(name)

    ts = [threading.Thread(target=run, args=(n,), daemon=True) for n in jobs]
    for t in ts:
        t.start()
    for t in ts:
        t.join(5)
    sc.selector.close()
    for s in sc.socketpair:
        s.close()
    check("O111·O106 → 보내기·채널 닫기·읽기 동시 → 소켓 사용 겹침 0, 서로 기다리다 멈추지 않음",
          busy[1] == 1 and len(done) == 3, f"동시에 {busy[1]}개, 끝남 {sorted(done)}")


def _log_cases(check: Callable[[str, bool, str], None]) -> None:
    """PRD F7-5~F7-8 (D070): GUI 로그 파일. 루트 로거의 수준·핸들러는 끝나면 되돌린다."""
    root = logging.getLogger()
    level = root.level
    log = logging.getLogger("cast_test.gui_log")

    def run(tmp: Path, verbose: bool, on: bool) -> str | None:
        file_log, err = main_mod.setup_logging(verbose, on, tmp / "logs", console=False)
        log.debug("DEBUG 줄")
        log.info("새 줄")
        file_log.set(False)
        return err

    try:
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            run(tmp, False, False)
            found = sorted(p.name for p in tmp.rglob("castplayer*"))
            check("F7-5 로그 기록 꺼짐 → castplayer*.log 없음", not found, f"{found}")
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            (tmp / "logs").mkdir()
            (tmp / "logs" / "castplayer.log").write_text("지난 줄\n", encoding="utf-8")
            (tmp / "logs" / "castplayer.1.log").write_text("지난 줄\n", encoding="utf-8")
            run(tmp, False, True)
            text = (tmp / "logs" / "castplayer.log").read_text(encoding="utf-8")
            left = sorted(p.name for p in (tmp / "logs").iterdir())
            check("F7-6 로그 기록 켬 → 지난 로그 지우고 새로 씀",
                  "새 줄" in text and "지난 줄" not in text and "DEBUG 줄" not in text
                  and left == ["castplayer.log"], f"{left}")
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            run(tmp, True, False)
            path = tmp / "logs" / "castplayer.log"
            text = path.read_text(encoding="utf-8") if path.is_file() else ""
            check("F7-7 -v → 옵션이 꺼져 있어도 DEBUG 줄 기록", "DEBUG 줄" in text,
                  f"{len(text.splitlines())}줄")
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            (tmp / "logs").write_text("", encoding="utf-8")   # 폴더 자리에 파일 → 만들 수 없음
            err = run(tmp, False, True)
            check("F7-8 쓸 수 없으면 알림 문구",
                  bool(err) and str(err).startswith("로그 파일을 만들 수 없습니다"), f"{err}")
        hang = main_mod.HANG_SEC
        main_mod.HANG_SEC = 0.3
        try:
            with tempfile.TemporaryDirectory() as t:
                file_log, _err = main_mod.setup_logging(False, True, Path(t) / "logs",
                                                        console=False)

                def frozen_gui(sec: float) -> None:     # 화면 스레드가 막힌 것처럼
                    time.sleep(sec)
                for _ in range(3):                      # 제때 부르면 기록 없음
                    file_log.heartbeat()
                    frozen_gui(0.1)
                text = (Path(t) / "logs" / "castplayer.log").read_text(encoding="utf-8")
                quiet = "Timeout" not in text
                file_log.heartbeat()
                frozen_gui(0.6)
                file_log.set(False)
                text = (Path(t) / "logs" / "castplayer.log").read_text(encoding="utf-8")
                check("F7-10 로그 기록 중 화면이 멈춤 → 스레드 호출 위치 기록, 제때면 기록 없음",
                      quiet and "Timeout" in text and "frozen_gui" in text,
                      f"{quiet}, {len(text.splitlines())}줄")
        finally:
            main_mod.HANG_SEC = hang
    except Exception as err:  # pylint: disable=broad-except
        check("GUI 로그 파일", False, f"예외: {err!r}")
    finally:
        root.setLevel(level)


def _plan_style_cases(check: Callable[[str, bool, str], None]) -> None:
    """PRD F2-6·F5-6 (D069): 지금 동작을 고정."""
    v = VideoStream(0, "mpeg4", "Advanced Simple Profile", 5, 3840, 2160, "yuv420p",
                    Fraction(60), "XVID")
    info = MediaInfo(Path("movie.avi"), "avi", 600.0, v, (), ())
    plan = planner_mod.make_plan(info)
    check("F2-6 4K 60fps XviD → TRANSCODE, 30fps",
          plan.mode is Mode.TRANSCODE and plan.fps_cap == 30, f"{plan.summary}")

    def aac_copy(profile: str, rate: int, channels: int) -> bool:
        a = AudioStream(1, 0, "aac", channels, "", "", True, profile, rate)
        h = VideoStream(0, "h264", "High", 41, 1920, 1080, "yuv420p", Fraction(24), "avc1")
        return planner_mod.make_plan(MediaInfo(Path("m.mkv"), "matroska,webm", 600.0, h,
                                               (a,), ())).audio_copy
    # 2026-11-04 실기기: HE-AAC 96kHz 7.1 원본은 LOAD_FAILED, 음성만 바꾼 파일은 재생됨
    got = (aac_copy("LC", 48000, 2), aac_copy("LC", 48000, 6), aac_copy("", 48000, 2),
           aac_copy("HE-AAC", 48000, 2), aac_copy("HE-AACv2", 44100, 2),
           aac_copy("LC", 96000, 2), aac_copy("LC", 48000, 8))
    check("AAC 복사 조건: HE-AAC·48kHz 초과·6채널 초과는 음성 변환",
          got == (True, True, True, False, False, False, False), f"{got}")

    def mp3_text(name: str, fmt: str, codec: str) -> str:
        a = AudioStream(1, 0, "mp3", 2, "", "", True, "", 48000)
        h = VideoStream(0, codec, "High", 41, 1920, 1080, "yuv420p", Fraction(24), "avc1")
        i = MediaInfo(Path(name), fmt, 600.0, h, (a,), ())
        return mw_mod._plan_text(planner_mod.make_plan(i), i).split(" | ")[2]   # pylint: disable=protected-access
    texts = [mp3_text("m.mp4", "mov,mp4,m4a", "h264"), mp3_text("m.mkv", "matroska,webm", "h264"),
             mp3_text("m.avi", "avi", "mpeg4")]
    check("MP3 음성 표시: mp4 그대로 보낼 때만 '음성 원본', HLS는 AAC로 변환",
          texts == ["음성 원본", "음성 AAC 2ch로 변환", "음성 AAC 2ch로 변환"], f"{texts}")
    st = text_style(5.0)
    want = {"backgroundColor": "#FFFFFF00", "foregroundColor": "#FFFFFFFF",
            "edgeType": "OUTLINE", "edgeColor": "#000000FF"}
    check("F5-6 자막 스타일: 투명 배경·흰 글자·검은 테두리",
          all(st.get(k) == x for k, x in want.items()), f"{st}")
    check("F5-6 자막 크기 배율 0.5~2.0으로 맞춤",
          (text_style(5.0)["fontScale"], text_style(0.1)["fontScale"]) == (2.0, 0.5),
          f"5.0→{text_style(5.0)['fontScale']}, 0.1→{text_style(0.1)['fontScale']}")


# ===================== GUI 자가검사 (화면 없는 Qt, D071) =====================
# 테마를 적용하기 전이라 어둡게 색. 테마를 바꾸는 시험(F9-1)은 마지막에 돌고 되돌린다
def _dot(st: tuple[str, str]) -> str:   # 연결 점 색. 테마를 적용한 뒤에만 읽을 수 있음
    return theme.color(st[1])


class _GuiCM(_FakeCM):
    """_FakeCM + 창이 부르는 나머지 명령(start_discovery·pause·connect 등)을 기록만 한다."""

    def __init__(self) -> None:
        super().__init__()
        self.device = None
        self.calls: list[tuple[str, tuple]] = []

    def __getattr__(self, name: str) -> Callable[..., None]:
        return lambda *a, **_k: self.calls.append((name, a))

    def stop(self, then: Callable[[], None] | None = None) -> None:
        self.calls.append(("stop", ()))
        super().stop(then)

    def names(self) -> list[str]:
        return [c[0] for c in self.calls]


def _dev(host: str = "10.0.0.9") -> DeviceInfo:
    return DeviceInfo(uuid=uuid4(), name="시험 TV", model="시험", host=host)


def _gui(loaded: bool = False, log_error: str | None = None, cfg: AppConfig | None = None,
         set_log: Callable[[bool], str | None] = lambda _on: None
         ) -> tuple[Any, _GuiCM, PlaybackController, CastBridge]:
    """가짜 TV 연결을 붙인 실제 메인 창. loaded면 파일을 열어 재생 중인 상태로 연결까지 한다."""
    cm, bridge = _GuiCM(), CastBridge()
    if loaded:
        cm.device = _dev()                     # 재생 요청에 기기 주소가 필요
        _cm, ctrl, _ = _fresh(cm, bridge.callbacks)
    else:
        ctrl = PlaybackController(cm, _FakeServer(), None, bridge.callbacks)
    cfg = cfg or AppConfig(auto_connect=False)
    cfg.save = lambda: None                    # config.json을 건드리지 않음
    w = mw_mod.MainWindow(cfg, cm, ctrl, bridge, set_log=set_log, log_error=log_error)
    if not log_error:                          # 시작 찾기 알림(D120)을 지워 빈 상태줄에서 시작
        w._scan_gen += 1                       # pylint: disable=protected-access
        w._scanning = False                    # pylint: disable=protected-access
        w.statusBar().clearMessage()
    w.show()
    w.activateWindow()
    QTest.qWaitForWindowActive(w)              # 단축키는 활성 창에서만 동작
    if loaded:
        w.seek.set_duration(ctrl.info.duration if ctrl.info else 0.0)   # _on_task_ok가 하는 일
        _connect(w, cm, bridge, cm.device)
    cm.calls.clear()
    return w, cm, ctrl, bridge


def _connect(w: Any, cm: _GuiCM, bridge: CastBridge, dev: DeviceInfo | None = None) -> None:
    cm.device = dev or _dev()
    bridge.connected.emit(cm.device)
    QApplication.processEvents()


def _close(w: Any) -> None:
    w.close()
    w.deleteLater()
    QApplication.processEvents()


def _conn_cases(check: Callable[[str, bool, str], None]) -> None:
    """PRD F7-8 표시·F1-1·F1-2·F1-3·F1-5 (D071): 지금 동작을 고정."""
    msg = "로그 파일을 만들 수 없습니다: logs\\castplayer.log (시험)"
    w, *_ = _gui(log_error=msg)
    check("F7-8 시작 때 상태줄에 로그 오류 알림", w.statusBar().currentMessage() == msg,
          w.statusBar().currentMessage())
    _close(w)

    w, *_ = _gui()
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(Path(tempfile.gettempdir()) / "movie.mp4"))])
    ev = QDragEnterEvent(QPoint(1, 1), Qt.DropAction.CopyAction, mime,
                         Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    w.dragEnterEvent(ev)
    check("F1-2 연결 전 끌어다 놓기 → 안 열리고 안내",
          not ev.isAccepted() and w.statusBar().currentMessage() == "먼저 기기를 연결하세요.",
          w.statusBar().currentMessage())
    _close(w)

    dev = _dev()
    cfg = AppConfig(last_device_uuid=str(dev.uuid), last_device_name=dev.name,
                    last_device_host=dev.host)
    w, cm, _ctrl, bridge = _gui(cfg=cfg)
    bridge.devices_changed.emit([dev])
    QApplication.processEvents()
    asked = ("connect", (dev.uuid,)) in cm.calls
    _connect(w, cm, bridge, dev)
    check("F1-1 저장된 기기가 보이면 자동 연결 → ● 초록",
          asked and _dot(mw_mod.ST_OK) in w.conn_label.text(), f"연결 요청 {asked}, {w.conn_label.text()}")
    _close(w)

    saved = mw_mod.AUTO_HOST_FALLBACK_MS
    mw_mod.AUTO_HOST_FALLBACK_MS = 200         # 8초 + 8초 → 줄임. 창이 뜨는 시간보다는 길게 (느린 Mac)
    try:
        w, cm, _ctrl, _bridge = _gui(cfg=AppConfig(
            last_device_uuid=str(dev.uuid), last_device_name=dev.name, last_device_host=dev.host))
        _wait_for(lambda: "찾지 못했습니다" in w.statusBar().currentMessage())
        text = w.statusBar().currentMessage()
        check("F1-3 저장된 기기를 못 찾음 → 안내, ● 회색",
              text == "시험 TV을(를) 찾지 못했습니다." and _dot(mw_mod.ST_NONE) in w.conn_label.text()
              and ("add_known_host", (dev.host,)) in cm.calls, f"{text}, {cm.names()}")
        _close(w)
    finally:
        mw_mod.AUTO_HOST_FALLBACK_MS = saved

    saved_ask = mw_mod.ask_ip
    mw_mod.ask_ip = lambda _parent: "192.0.2.10"
    try:
        w, cm, _ctrl, bridge = _gui()
        w.acts.add_ip.trigger()
        dev = _dev("192.0.2.10")
        bridge.devices_changed.emit([dev])
        QApplication.processEvents()
        listed = w.dev_combo.findData(dev.uuid) >= 0
        w.btn_connect.click()
        check("F1-5 IP로 기기 추가 → 저장·검색, 목록에 나타나 연결",
              w.cfg.known_hosts == ["192.0.2.10"] and ("add_known_host", ("192.0.2.10",)) in cm.calls
              and listed and ("connect", (dev.uuid,)) in cm.calls,
              f"저장 {w.cfg.known_hosts}, 목록 {listed}, {cm.names()}")
        _close(w)
    finally:
        mw_mod.ask_ip = saved_ask


class _Grab(logging.Handler):
    """with 안에서 한 로거의 INFO 메시지를 모은다 (자가검사는 ERROR만 보이므로 잠시 낮춤)."""

    def __init__(self, name: str, level: int = logging.INFO) -> None:
        super().__init__()
        self.lines: list[str] = []
        self.level_ = level
        self.log = logging.getLogger(name)
        self.saved = (self.log.level, self.log.propagate)

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(record.getMessage())

    def __enter__(self) -> list[str]:
        self.log.addHandler(self)
        self.log.setLevel(self.level_)
        self.log.propagate = False
        return self.lines

    def __exit__(self, *_exc: object) -> None:
        self.log.removeHandler(self)
        self.log.level, self.log.propagate = self.saved


def _key(w: Any, *keys: Qt.Key) -> None:
    for k in keys:
        QTest.keyClick(w, k)
    QApplication.processEvents()


def _wait_for(cond: Callable[[], bool], sec: float = 3.0) -> bool:
    """Qt 이벤트를 돌리며 cond가 참이 될 때까지 (PySide6에는 QTest.qWaitFor가 없음)."""
    end = time.monotonic() + sec
    while not cond() and time.monotonic() < end:
        QTest.qWait(20)
    return cond()


def _seeks(lines: list[str]) -> list[str]:
    return [x for x in lines if x.startswith("탐색:")]


def _play_cases(check: Callable[[str, bool, str], None]) -> None:
    """PRD F3-1·F3-2·F3-4·F3-5·F2-5와 pyright 정리 뒤 확인 대기 항목 (D071): 지금 동작을 고정."""
    K = Qt.Key
    wait = mw_mod.SEEK_COALESCE_MS + 150

    def status(state: str, pos: float) -> None:
        bridge.media_status.emit(PlaybackState(state, pos, 6000.0, None))

    w, cm, ctrl, bridge = _gui(loaded=True)
    status("PLAYING", 100.0)
    _key(w, K.Key_Space)
    status("PAUSED", 100.0)
    _key(w, K.Key_Space)
    check("F3-1 Space → 일시정지, 다시 Space → 재생", cm.names() == ["pause", "resume"],
          f"{cm.names()}")

    status("PLAYING", 100.0)
    cm.pos = 100.0
    with _Grab("core.player") as lines:
        _key(w, K.Key_Right, K.Key_Right, K.Key_Right)
        _wait_for(lambda: bool(_seeks(lines)), wait / 1000 + 0.5)
        QTest.qWait(50)                        # 두 번 보내지 않는지
    check("F3-2 → 3번(0.3초 안) → 탐색 1번 +15초, 로그 `탐색:` 1줄",
          _seeks(lines) == ["탐색: 115.0초"], f"{lines}")
    cm.pos = 100.0
    with _Grab("core.player") as lines:
        _key(w, K.Key_Left)
        _wait_for(lambda: bool(_seeks(lines)), wait / 1000 + 0.5)
    check("← → 5초 뒤로 탐색", _seeks(lines) == ["탐색: 95.0초"], f"{lines}")

    cm.calls.clear()
    _key(w, K.Key_Up)
    up = w.vol.value()
    _key(w, K.Key_Down)
    check("↑/↓ → 볼륨 ±5%", up == 55 and cm.calls == [("set_volume", (0.55,)),
                                                      ("set_volume", (0.5,))], f"{cm.calls}")
    cm.calls.clear()
    _key(w, K.Key_M)
    check("M → 음소거", cm.calls == [("set_muted", (True,))] and w.btn_mute.isChecked(),
          f"{cm.calls}")

    cm.pos = 321.0
    _wait_for(lambda: w.pos_label.text() == "05:21", 1.0)
    check("재생 중 0.5초마다 위치 표시 갱신", w.pos_label.text() == "05:21", w.pos_label.text())

    with _Grab("core.player") as lines:
        w.seek.setSliderDown(True)
        w.seek.setSliderPosition(200 * w.seek.SCALE)
        dragging = w.pos_label.text()
        w.seek.setSliderDown(False)
        QApplication.processEvents()
    check("탐색 바 끌어 놓기 → 그 위치로 탐색 1번",
          _seeks(lines) == ["탐색: 200.0초"] and dragging == "03:20", f"끄는 중 {dragging}, {lines}")
    with _Grab("core.player") as lines:
        QTest.mouseClick(w.seek, Qt.MouseButton.LeftButton, pos=QPoint(w.seek.width() * 3 // 4,
                                                                      w.seek.height() // 2))
    sec = float(_seeks(lines)[0][4:-1]) if len(_seeks(lines)) == 1 else -1.0
    check("탐색 바 클릭 → 그 자리로 바로 탐색", 3000.0 < sec < 6000.0, f"{lines}")

    step = player_mod._stage(w.tasks.report, "키프레임 분석")   # pylint: disable=protected-access
    assert step is not None
    step(40)
    QApplication.processEvents()
    check("F9-4 불러오는 중 → 진행 막대 \"키프레임 분석 40%\"",
          w.load_box.isVisible() and w.load_bar.value() == 40
          and w.load_stage.text() == "키프레임 분석" and w.load_pct.text() == "40%",
          f"{w.load_box.isVisible()}, {w.load_stage.text()} {w.load_pct.text()}")

    with tempfile.TemporaryDirectory() as t:
        path = Path(t) / "other.mp4"
        path.write_bytes(b"")
        asked: list[str] = []
        saved = mw_mod.confirm
        mw_mod.confirm = lambda _parent, text: asked.append(text) or False   # 취소
        try:
            cm.calls.clear()
            w._open(path)   # pylint: disable=protected-access
        finally:
            mw_mod.confirm = saved
    check("F2-5 재생 중 새 파일 → 확인 창, 취소하면 그대로",
          len(asked) == 1 and ctrl.active and "stop" not in cm.names()
          and w.file_label.text() == "" and w.tasks.busy is None,
          f"확인 {len(asked)}번, {cm.names()}, {w.file_label.text()}")

    _key(w, K.Key_S)
    check("S → 정지", "stop" in cm.names() and not ctrl.active
          and w.statusBar().currentMessage() == "정지 (TV 플레이어 종료)", f"{cm.names()}")
    _close(w)

    w, cm, ctrl, bridge = _gui(loaded=True)
    status("PLAYING", 5990.0)
    finished = bridge.callbacks.on_finished      # 수신기 IDLE/FINISHED → ctrl 정리 → 창
    assert finished is not None
    finished()
    QApplication.processEvents()
    ended = w.statusBar().currentMessage()
    w.btn_play.click()
    starts = [_start(r) for r in cm.loads]
    check("재생 완료 뒤 재생 버튼 → 처음부터 다시 불러옴",
          ended == "재생 완료" and starts == [0.0], f"{ended}, {_desc(cm)}")
    _close(w)

    w, cm, ctrl, bridge = _gui()
    _connect(w, cm, bridge)
    bridge.volume.emit(0.37, False)
    QApplication.processEvents()
    check("F3-4 연결 때 볼륨 명령 없음, 슬라이더가 TV 볼륨을 따름",
          w.vol.value() == 37 and "set_volume" not in cm.names(), f"{w.vol.value()}, {cm.names()}")
    _key(w, K.Key_S)
    check("F3-5 파일을 열지 않은 연결 → 정지 버튼 비활성, S → 정지 명령 없음",
          not w.btn_stop.isEnabled() and "stop" not in cm.names(), f"{cm.names()}")
    _close(w)


class _FakeSession:
    """HlsSession 대역: ffmpeg를 띄우지 않고 시작 위치·닫힘만 기록."""

    def __init__(self, *_a: Any, **_k: Any) -> None:
        self.closed = False

    def get(self, _name: str) -> None:
        return None

    def close(self) -> None:
        self.closed = True


def _media_cases(check: Callable[[str, bool, str], None]) -> None:
    """PRD F5-2·F5-3·F4-1 (D071): 지금 동작을 고정."""
    w, cm, ctrl, _bridge = _gui(loaded=True)
    ctrl.info = SimpleNamespace(path=Path("selftest.mkv"), duration=6000.0, audio=())
    ctrl.subs = SubtitleSet([
        SubtitleTrack("ext:selftest.srt", "selftest.srt", "ko", True, (Cue(1.0, 2.0, "시험"),),
                      track_id=1, external=True),
        SubtitleTrack("emb:3", "#1 DVB", "ko", False, note="지원 안 함")])
    ctrl._sub_id = 1   # pylint: disable=protected-access
    w._fill_tracks()   # pylint: disable=protected-access
    w._update_ui()     # pylint: disable=protected-access
    model = w.sub_combo.model()
    check("F5-2 내장 DVB(그림 자막) → 목록에 회색 \"지원 안 함\" (D161)",
          w.sub_combo.count() == 3 and not model.item(2).isEnabled() and model.item(1).isEnabled()
          and "지원 안 함" in w.sub_combo.itemText(2),
          f"{[w.sub_combo.itemText(i) for i in range(w.sub_combo.count())]}")

    cm.pos = 300.0
    saved_wait = mw_mod.SYNC_WAIT
    mw_mod.SYNC_WAIT = 0.3                     # 시험 시간 단축: 1.5초와 같은 순서를 0.3초로 확인
    try:
        with _Grab("core.player") as lines:
            for _ in range(3):
                w.btn_sync_up.click()
            QTest.qWait(150)
            early = len(cm.loads)
            _wait_for(lambda: len(cm.loads) >= 1, 1.0)
            QTest.qWait(100)                   # 두 번 불러오지 않는지
    finally:
        mw_mod.SYNC_WAIT = saved_wait
    synced = [x for x in lines if x.startswith("자막 싱크 반영")]
    check("F5-3 싱크 +0.5 3번 → 마지막 입력 뒤 대기 시간에 한 번만 +1.5초로 다시 불러옴, 로그 1줄",
          early == 0 and len(cm.loads) == 1 and _start(cm.loads[0]) == 300.0 and len(synced) == 1
          and ctrl.subs.delay(1) == 1.5 and w.sync_label.text() == "+1.5초",
          f"대기 전 {early}번, {_desc(cm)}, {w.sync_label.text()}, {synced}")
    stopping, before = [], len(cm.loads)
    saved_stop, cm.stop = cm.stop, lambda then=None: stopping.append(then)   # TV가 정지하는 데 시간이 걸림
    ctrl.adjust_subtitle_delay(0.5, wait=0.1)
    ctrl.stop()
    time.sleep(0.3)                            # qWait는 예약 스레드를 막음
    cm.stop = saved_stop
    check("F5-3 자막 싱크를 바꾸고 바로 정지 → 다시 불러오지 않음", len(stopping) == 1 and len(cm.loads) == before,
          f"정지 {len(stopping)}번, 정지 뒤 재생 요청 {len(cm.loads) - before}번")
    _close(w)

    v = VideoStream(0, "h264", "High", 41, 1920, 1080, "yuv420p", Fraction(24), "avc1")
    audio = tuple(AudioStream(i + 1, i, "aac", 2, lang, "", i == 0)
                  for i, lang in enumerate(("ko", "en")))
    info = MediaInfo(Path("selftest.mp4"), "mov,mp4,m4a,3gp,3g2,mj2", 6000.0, v, audio, ())
    saved = (player_mod.make_plan, player_mod.HlsSession)
    player_mod.make_plan, player_mod.HlsSession = planner_mod.make_plan, _FakeSession
    try:
        w, cm, ctrl, _bridge = _gui(loaded=True)
        ctrl.info, ctrl.plan = info, planner_mod.make_plan(info, 0)
        ctrl.timeline = player_mod.fixed_timeline(info.duration)   # 키프레임 분석 건너뜀
        ctrl.subs, ctrl._sub_id = None, None   # pylint: disable=protected-access
        w._fill_tracks()   # pylint: disable=protected-access
        before = ctrl.plan.mode
        cm.pos = 1234.0
        w.audio_combo.setCurrentIndex(1)
        w.audio_combo.activated.emit(1)
        # busy가 풀린 뒤에 완료 신호가 UI 스레드에 도착하므로 알림까지 기다림
        _wait_for(lambda: w.statusBar().currentMessage() != "")
        r = cm.loads[-1] if cm.loads else None
        check("F4-1 음성 2개 mp4를 1번으로 재생 중 2번 → 현재 위치에서 REMUX로 다시 불러옴",
              before is Mode.DIRECT and ctrl.plan is not None and ctrl.plan.mode is Mode.REMUX
              and len(cm.loads) == 1 and r is not None and _start(r) == 1234.0
              and r.url.endswith("/master.m3u8")
              and w.statusBar().currentMessage() == "음성 트랙을 바꿨습니다.",
              f"{before.value} → {ctrl.plan.mode.value if ctrl.plan else '-'}, {_desc(cm)}, "
              f"{w.statusBar().currentMessage()}")
        _close(w)
    finally:
        player_mod.make_plan, player_mod.HlsSession = saved


def _lost_cases(check: Callable[[str, bool, str], None]) -> None:
    """PRD F6-1·F6-2·F6-4 창 경로 (D071): 지금 동작을 고정."""
    w, cm, ctrl, bridge = _gui(loaded=True)
    dev = cm.device
    bridge.media_status.emit(PlaybackState("PLAYING", 1000.0, 6000.0, None))
    cm.drop(1000.0, False)
    bridge.connection_lost.emit(dev)           # pychromecast가 스스로 다시 붙는 끊김
    QApplication.processEvents()
    lost = _dot(mw_mod.ST_LOST) in w.conn_label.text()
    _connect(w, cm, bridge, dev)
    cm.answer(False)                           # 수신기 세션 없음
    r = cm.loads[-1] if cm.loads else None
    check("F6-1 재생 중 끊겼다 다시 연결 → 끊긴 위치·재생 상태로 다시 불러옴",
          lost and len(cm.loads) == 1 and r is not None and _start(r) == 1000.0 and r.autoplay
          and w.statusBar().currentMessage() == "다시 연결됨. 끊긴 위치부터 이어서 재생합니다.",
          f"끊김 표시 {lost}, {_desc(cm)}, {w.statusBar().currentMessage()}")
    _close(w)

    w, cm, ctrl, bridge = _gui(loaded=True)
    dev = cm.device
    bridge.media_status.emit(PlaybackState("PAUSED", 500.0, 6000.0, None))
    cm.drop(500.0, True)
    bridge.connection_lost.emit(dev)           # 120초 안에 다시 붙음 (D137)
    QApplication.processEvents()
    kept = ctrl.active
    _connect(w, cm, bridge, dev)
    cm.answer(False)
    r = cm.loads[-1] if cm.loads else None
    check("F6-2 일시정지 중 끊겼다 다시 연결 → 송출 유지, 일시정지로 다시 불러옴",
          kept and len(cm.loads) == 1 and r is not None and _start(r) == 500.0 and not r.autoplay,
          f"송출 유지 {kept}, {_desc(cm)}")
    _close(w)

    w, cm, ctrl, bridge = _gui(loaded=True)
    dev = cm.device
    bridge.media_status.emit(PlaybackState("PLAYING", 800.0, 6000.0, None))
    cm.drop(800.0, False)
    bridge.connection_lost.emit(dev)
    QApplication.processEvents()
    cm.other_app = True                        # 끊긴 동안 TV에서 유튜브를 켬
    _connect(w, cm, bridge, dev)
    cm.answer(False)
    QApplication.processEvents()
    held, text, kept = len(cm.loads), w.statusBar().currentMessage(), ctrl.active
    bridge.media_status.emit(PlaybackState("PLAYING", 11.6, 300.0, None))   # 유튜브의 재생 상태
    QApplication.processEvents()
    w._toggle_play()                           # ▶  # pylint: disable=protected-access
    r = cm.loads[-1] if cm.loads else None
    check("F6-7 다시 연결 때 TV에 다른 앱 → 이어 재생하지 않고 안내, ▶는 끊긴 위치부터 (D138, D140)",
          held == 0 and not kept and text == "TV에서 다른 앱을 쓰고 있습니다. ▶를 누르면 이어서 재생합니다."
          and len(cm.loads) == 1 and r is not None and _start(r) == 800.0 and r.autoplay,
          f"자동 요청 {held}건, 송출 {'유지' if kept else '정리'}, {text!r}, ▶ 뒤 {_desc(cm)}")
    _close(w)

    def give_up(paused: bool = False) -> tuple[Any, _GuiCM, PlaybackController, CastBridge, DeviceInfo, str]:
        w, cm, ctrl, bridge = _gui(loaded=True)
        dev = cm.device
        assert dev is not None                 # loaded면 연결된 상태
        bridge.devices_changed.emit([dev])     # 목록에 이미 있음 (포기해도 목록은 남음)
        QApplication.processEvents()
        bridge.media_status.emit(PlaybackState("PAUSED" if paused else "PLAYING", 1500.0, 6000.0, None))
        cm.drop(1500.0, paused)
        bridge.connection_lost.emit(dev)
        cm.device = None
        bridge.disconnected.emit()             # 120초 기한이 지나 포기 (D137: 추가 대기 없음)
        QApplication.processEvents()
        return w, cm, ctrl, bridge, dev, w.statusBar().currentMessage()

    saved_scan = mw_mod.RESUME_SCAN_MS
    mw_mod.RESUME_SCAN_MS = 30                 # 10초 → 시험에서는 줄임
    try:
        w, cm, ctrl, bridge, dev, _t = give_up()
        cm.calls.clear()
        _wait_for(lambda: cm.names().count("rescan") >= 2)
        scans = cm.names().count("rescan")
        bridge.devices_changed.emit([dev])     # 다시 찾기로 그 기기가 보임
        QApplication.processEvents()
        cm.calls.clear()
        QTest.qWait(150)
        after_seen = cm.names().count("rescan")
        label = w.btn_connect.text()
        _close(w)
    finally:
        mw_mod.RESUME_SCAN_MS = saved_scan
    check("F6-8 포기 뒤 그 기기가 보일 때까지 조용히 다시 찾기, 보이면 멈추고 [이어서 재생] (D139)",
          scans >= 2 and after_seen == 0 and label == "이어서 재생",
          f"다시 찾기 {scans}회 → 보인 뒤 {after_seen}회, 버튼 {label!r}")

    w, cm, ctrl, bridge, dev, text = give_up()
    route_gone = not ctrl.active
    before = w.btn_connect.text()
    bridge.devices_changed.emit([dev])         # 포기 뒤 같은 기기가 다시 보임
    QApplication.processEvents()
    auto = ("connect", (dev.uuid,)) in cm.calls
    check("F6-4 다시 연결 기한이 지나면 바로 안내 뒤 송출 정리, 기기가 보여도 자동 연결 안 함 (D137, D139)",
          text == "다시 연결하지 못했습니다. 기기가 보이면 [이어서 재생]을 누르세요."
          and route_gone and _dot(mw_mod.ST_NONE) in w.conn_label.text() and not auto and not cm.loads,
          f"{text}, 송출 {'정리' if route_gone else '유지'}, 자동 연결 {auto}, 요청 {len(cm.loads)}")
    shown = w.btn_connect.text()
    w.btn_connect.click()
    asked = ("connect", (dev.uuid,)) in cm.calls
    _connect(w, cm, bridge, dev)
    r = cm.loads[-1] if cm.loads else None
    check("F6-8 포기 뒤 같은 기기가 보이면 [이어서 재생], 누르면 끊긴 위치·상태로 이어짐 (D139, D140)",
          before == "연결" and shown == "이어서 재생" and asked and len(cm.loads) == 1
          and r is not None and _start(r) == 1500.0 and r.autoplay,
          f"전 {before!r} → 보임 {shown!r}, 연결 요청 {asked}, {_desc(cm)}")
    _close(w)

    w, cm, ctrl, bridge, dev, _t = give_up(paused=True)
    bridge.devices_changed.emit([dev])
    QApplication.processEvents()
    w.btn_connect.click()
    _connect(w, cm, bridge, dev)
    r = cm.loads[-1] if cm.loads else None
    paused_ok = len(cm.loads) == 1 and r is not None and not r.autoplay
    _close(w)
    w, cm, ctrl, bridge, dev, _t = give_up()
    w._user_disconnect()                       # 메뉴 → 연결 해제  # pylint: disable=protected-access
    bridge.devices_changed.emit([dev])
    QApplication.processEvents()
    after_cut = w.btn_connect.text()
    _close(w)
    w, cm, ctrl, bridge, dev, _t = give_up()
    other = _dev("10.0.0.77")
    bridge.devices_changed.emit([other, dev])
    QApplication.processEvents()
    w.dev_combo.setCurrentIndex(w.dev_combo.findData(other.uuid))
    w.btn_connect.click()                      # 다른 기기에 연결
    _connect(w, cm, bridge, other)
    w.dev_combo.setCurrentIndex(w.dev_combo.findData(dev.uuid))
    w._update_ui()                             # pylint: disable=protected-access
    after_other = w.btn_connect.text()
    other_loads = len(cm.loads)
    _close(w)
    if sys.platform == "win32":                # 화면 없는 모드에는 Windows 글꼴이 없어 실제 폭과 다름
        stdout, stderr = (_WIDTHS or _start_widths()).communicate(timeout=60)
        rows = [ln.split() for ln in stdout.splitlines() if ln.startswith("W ")]
        bad = [r for r in rows if int(r[3]) > int(r[4])]
        check("F6-4 포기 안내는 6개 언어 모두 잘리지 않음: 기본 창(680)은 -v 배지까지, 가장 좁은 창(490)은 로그 표시 없이 (D141)",
              len(rows) == 12 and not bad, f"넘침 {[' '.join(r[1:]) for r in bad]}, 행 {len(rows)} {stderr[-200:]}")
    else:
        print("  [건너뜀] F6-4 포기 안내 폭 (D141) — Windows 글꼴로 재는 시험")

    w, cm, ctrl, bridge = _gui()               # 송출하던 파일 없음
    dev = _dev()
    _connect(w, cm, bridge, dev)
    bridge.connection_lost.emit(dev)
    cm.device = None
    bridge.disconnected.emit()
    QApplication.processEvents()
    bare = w.statusBar().currentMessage()
    _close(w)
    check("F6-4 송출하던 파일이 없었으면 포기 안내는 [연결] (D139)",
          bare == "기기에 다시 연결하지 못했습니다. [연결]을 눌러 주세요.", bare)
    check("F6-8 일시정지 중이었으면 일시정지로 이어짐, 연결 해제·다른 기기 연결 뒤에는 [연결] (D140, F6-5)",
          paused_ok and after_cut == "연결" and after_other == "연결" and other_loads == 0,
          f"일시정지 {paused_ok}, 연결 해제 뒤 {after_cut!r}, 다른 기기 뒤 원래 기기 {after_other!r}, 요청 {other_loads}")


def _start_widths() -> subprocess.Popen[str]:
    """_notice_widths를 실제 Windows 글꼴로 따로 띄움. 자가검사 시작 때 띄워 다른 시험과 겹쳐 돈다."""
    return subprocess.Popen([sys.executable, "-c", "from tools.cast_test import _notice_widths; _notice_widths()"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                            env={**os.environ, "QT_QPA_PLATFORM": "windows", "PYTHONIOENCODING": "utf-8"},   # 3.13 파이프 기본은 cp949 (D152)
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


_WIDTHS: subprocess.Popen[str] | None = None


def _notice_widths() -> None:
    """D141 폭 측정 (실제 Windows 글꼴, 창은 띄우지 않음): 'W 언어 조건 필요폭 남는폭' 줄."""
    from core import i18n
    from core.i18n import tr
    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)
    theme.apply_theme(app, "system")
    text = "다시 연결하지 못했습니다. 기기가 보이면 [이어서 재생]을 누르세요."
    for lang in ("ko", "en", "ja", "zh_CN", "es", "ru"):
        i18n.set_language(lang)
        mw_mod.apply_language_font(app)
        w, *_ = _gui()
        w._verbose = True                      # pylint: disable=protected-access
        w.state_label.setText(tr("정지"))
        need = w.statusBar().fontMetrics().horizontalAdvance(tr(text))
        for width, badge in ((680, True), (490, False)):
            w._show_log(badge)                 # pylint: disable=protected-access
            parts = (w.state_label, w.log_sep, w.log_badge) if badge else (w.state_label,)
            used = sum(x.sizeHint().width() for x in parts) + 6 * len(parts) + 16   # 칸 사이·여백
            print(f"W {lang} {width}{'+배지' if badge else ''} {need} {width - used}")
        w.deleteLater()


def _log_slow_close_cases(check: Callable[[str, bool, str], None]) -> None:
    """PRD F7-9·F7-4·F3-6 (D071): 지금 동작을 고정."""
    root = logging.getLogger()
    level = root.level
    try:
        with tempfile.TemporaryDirectory() as t:
            logs = Path(t) / "logs"
            file_log, _err = main_mod.setup_logging(False, False, logs, console=False)
            w, *_ = _gui(set_log=file_log.set)
            before = (logs / "castplayer.log").exists()
            w.acts.log_file.trigger()          # 옵션 메뉴 "로그 기록" 켬
            logging.getLogger("cast_test.gui_log").info("켠 뒤 줄")
            file_log.set(False)
            path = logs / "castplayer.log"
            text = path.read_text(encoding="utf-8") if path.is_file() else ""
            check("F7-9 실행 중 \"로그 기록\"을 켜면 다시 시작하지 않아도 INFO 줄 기록",
                  not before and "켠 뒤 줄" in text and w.cfg.log_file
                  and w.statusBar().currentMessage() == "로그 기록 켬",
                  f"켜기 전 파일 {before}, {len(text.splitlines())}줄")
            _close(w)
    finally:
        root.setLevel(level)

    server = MediaServer(port=0, bind="127.0.0.1")
    saved = ms_mod.SLOW_SEND
    try:
        server.start()
        httpd = server._httpd                  # pylint: disable=protected-access
        assert httpd is not None
        server.port = httpd.server_address[1]  # 0번으로 열어 빈 포트를 받음
        route = server.register(HlsResource(lambda name: (b"x" * 1000, "video/mp4")), prefix="hls")
        url = server.url_for(route, "127.0.0.1")
        result = []
        for slow in (0.0, 5.0):               # 0초 기준이면 어떤 조각도 느림
            ms_mod.SLOW_SEND = slow
            with _Grab("core.media_server", logging.DEBUG) as lines:   # 느리지 않은 전송은 DEBUG
                for name in ("seg_1.m4s", "master.m3u8"):
                    with urllib.request.urlopen(f"{url}/{name}", timeout=5) as resp:
                        resp.read()
                _wait_for(lambda: any(x.startswith("전송:") for x in lines), 1.0)
            result.append([x for x in lines if "← 느림" in x])
        check("F7-4 조각 전송이 기준 시간을 넘으면 \"← 느림\" 줄 (조각만, 넘지 않으면 없음)",
              len(result[0]) == 1 and "seg_1.m4s" in result[0][0] and not result[1], f"{result}")
        conns = []
        for name in ("master.m3u8", "nothing/404"):
            try:
                with urllib.request.urlopen(f"{url}/{name}", timeout=5) as resp:
                    conns.append(resp.headers.get("Connection"))
            except urllib.error.HTTPError as err:
                conns.append(err.headers.get("Connection"))
        check("O103 모든 응답이 Connection: close → 랜선 재연결 뒤 TV가 끊긴 연결을 다시 쓰지 않음 (D135)",
              conns == ["close", "close"], f"{conns}")
    finally:
        ms_mod.SLOW_SEND = saved
        server.stop()

    gcm = _GuiCM()
    gcm.device = _dev()
    cm, ctrl, srv = _fresh(gcm)
    session, route = _FakeSession(), ctrl._route   # pylint: disable=protected-access
    ctrl._session = session                        # pylint: disable=protected-access
    stopped: list[bool] = []
    tmp_cache = Path(tempfile.mkdtemp()) / "cache"
    (tmp_cache / "subtitles").mkdir(parents=True)
    (tmp_cache / "subtitles" / "x.json").write_text("{}", encoding="utf-8")
    saved_cache = main_mod.cache_dir
    main_mod.cache_dir = lambda: tmp_cache
    held = open(tmp_cache / "subtitles" / "x.sup", "wb")   # 취소한 ffmpeg는 0.5초쯤 뒤에 멈춤
    threading.Timer(0.5, held.close).start()
    try:
        main_mod.cleanup(cm, ctrl, SimpleNamespace(stop=lambda: stopped.append(True)))
    finally:
        main_mod.cache_dir = saved_cache
    check("F2-17 종료 정리 뒤 cache 폴더 없음, 자막 변환을 막 취소해 파일이 열려 있어도 (D117)", not tmp_cache.exists(), f"남음 {tmp_cache.exists()}")
    check("F3-6 창을 닫은 뒤 정리 → 수신 앱 종료·HLS 세션 닫기·경로 해제·서버 종료",
          cm.names() == ["shutdown"] and session.closed and route in srv.unregistered
          and not ctrl.active and stopped == [True],
          f"{cm.names()}, 세션 {'닫힘' if session.closed else '열림'}, 서버 {stopped}")


def _ui_cases(check: Callable[[str, bool, str], None]) -> None:
    """PRD F9 화면·테마 (D076)."""
    w, cm, _ctrl, bridge = _gui()
    drop_off = w.drop.isVisible() and not w.btn_open_big.isEnabled()
    dev = _dev()
    bridge.devices_changed.emit([dev, _dev("10.0.0.8")])
    _connect(w, cm, bridge, dev)
    w.dev_combo.setCurrentIndex(w.dev_combo.findData(dev.uuid))
    check("F9-3 파일 없음 → 끌어다 놓기 안내, 미연결이면 [파일 열기] 비활성",
          drop_off and w.drop.isVisible() and w.btn_open_big.isEnabled()
          and w.drop_hint.text() == "동영상 파일을 여기에 끌어다 놓으세요",
          f"{drop_off}, {w.drop_hint.text()}")
    here = w.btn_connect.text()
    w.dev_combo.setCurrentIndex(1)
    other = w.btn_connect.text()
    w.dev_combo.setCurrentIndex(0)
    cm.calls.clear()
    w.btn_connect.click()
    check("F9-2 연결된 기기 → \"연결 해제\", 다른 기기 → \"연결\", 해제 누르면 해제",
          (here, other) == ("연결 해제", "연결") and "disconnect" in cm.names(),
          f"{here}, {other}, {cm.names()}")
    _close(w)

    w, cm, ctrl, bridge = _gui(loaded=True)
    bridge.media_status.emit(PlaybackState("PLAYING", 100.0, 6000.0, None))
    QApplication.processEvents()
    cm.pos = 100.0
    got = []
    for b in (w.btn_back, w.btn_fwd):
        with _Grab("core.player") as lines:
            b.click()
            _wait_for(lambda: bool(_seeks(lines)), mw_mod.SEEK_COALESCE_MS / 1000 + 0.5)
        got += _seeks(lines)
    check("F9-5 [−10초]·[+10초] → 10초 뒤·10초 앞으로 탐색 (D093), 줄 이름 자막 크기·자막 싱크 (D095)",
          got == ["탐색: 90.0초", "탐색: 110.0초"]
          and (w.lbl_scale.text(), w.lbl_sync.text()) == ("자막 크기", "자막 싱크"),
          f"{got}, {w.lbl_scale.text()}, {w.lbl_sync.text()}")
    _close(w)

    with tempfile.TemporaryDirectory() as t:
        path = Path(t) / "movie.mp4"
        path.write_bytes(b"")
        cfg = AppConfig(auto_connect=False)
        w, cm, ctrl, bridge = _gui(cfg=cfg)
        _connect(w, cm, bridge)
        w.tasks.submit = lambda *_a: True          # 불러오기는 하지 않음
        w._open(path)   # pylint: disable=protected-access
        asked: list[str] = []
        saved = mw_mod.QFileDialog
        mw_mod.QFileDialog = SimpleNamespace(       # 대화창 대신 시작 폴더만 기록
            getOpenFileName=lambda _p, _t, start, _f: (asked.append(start), ("", ""))[1])
        try:
            w._open_dialog()   # pylint: disable=protected-access
        finally:
            mw_mod.QFileDialog = saved
        check("F9-6 파일을 연 폴더에서 다음 파일 열기 시작",
              asked == [t] and cfg.last_folder == t, f"{asked}, {cfg.last_folder}")
        _close(w)

    cfg = AppConfig(auto_connect=False)
    w, *_ = _gui(cfg=cfg)
    w.setGeometry(60, 70, 600, 480)               # 화면 없는 Qt의 화면(800×600) 안
    QApplication.processEvents()
    want = w.geometry()
    _close(w)
    w, *_ = _gui(cfg=cfg)
    got_geo = w.geometry()
    check("F9-7 창 크기·위치 기억", got_geo == want and cfg.window_geometry != "",
          f"{want} → {got_geo}")
    _close(w)

    cfg = AppConfig(auto_connect=False)
    first = cfg.theme
    applied: list[str] = []
    saved_apply = theme.apply_theme
    # 화면 없는 Qt에는 색 모드가 없어 팔레트가 바뀌지 않으므로 넘긴 모드로 본다
    theme.apply_theme = lambda app, mode: (applied.append(mode), saved_apply(app, mode))[1]
    try:
        w, *_ = _gui(cfg=cfg)
        w.acts.themes["light"].trigger()
        QApplication.processEvents()
        light = (applied[-1:], cfg.theme)
        _close(w)
        w, *_ = _gui(cfg=cfg)
        checked = w.acts.themes["light"].isChecked()
        w.acts.themes["system"].trigger()          # 뒤 시험을 위해 되돌림
        _close(w)
    finally:
        theme.apply_theme = saved_apply
    check("F9-1 옵션 → 테마 → 밝게: 바로 바뀌고 저장, 다시 열어도 밝게",
          first == "system" and light == (["light"], "light") and checked,
          f"{first}, {light}, 다시 열었을 때 {checked}")

    saved_hc = theme.high_contrast
    try:
        theme.high_contrast = lambda: True
        w, *_ = _gui()
        a = w.acts
        on = (a.theme_group.isEnabled(), a.contrast_note.isVisible(), a.contrast_note.isEnabled(),
              a.contrast_note.text())
        theme.high_contrast = lambda: False
        theme.notifier.changed.emit()              # 고대비를 끈 것처럼
        off = (a.theme_group.isEnabled(), a.contrast_note.isVisible())
        _close(w)
    finally:
        theme.high_contrast = saved_hc
    check("F9-21 고대비면 테마 항목 비활성·안내 보임, 끄면 다시 활성·안내 숨김 (D143)",
          on == (False, True, False, "고대비가 켜져 있습니다. 시스템 설정에서 바꾸세요.") and off == (True, False),
          f"켬 {on}, 끔 {off}")


def _hangul_texts(w: Any) -> list[str]:
    """창에 보이는 글자(라벨·버튼·풍선 도움말·콤보 항목·메뉴) 중 한글이 든 것.
    기기 이름(데이터)과 언어 메뉴의 "한국어"(각 언어 자기 이름, D086)는 뺌."""
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QWidget
    from core.i18n import LANGUAGES
    found: list[str] = []
    for c in [w, *w.findChildren(QWidget)]:
        texts = [c.toolTip(), c.windowTitle()]
        if isinstance(c, (QLabel, QAbstractButton)):
            texts.append(c.text())
        if isinstance(c, QComboBox) and c is not w.dev_combo:
            texts += [c.itemText(i) for i in range(c.count())]
        found += [t for t in texts if _HANGUL.search(t)]

    def walk(menu: Any) -> None:
        for act in menu.actions():
            if _HANGUL.search(act.text()) and act.text() not in LANGUAGES.values():
                found.append(act.text())
            if act.menu():
                walk(act.menu())
    walk(w.menuBar())
    return found


def _lang_cases(check: Callable[[str, bool, str], None]) -> None:
    """F10-1·F10-2·F10-3: Windows 표시 언어 따르기, 옵션 → 언어로 바로 바뀜."""
    from core import i18n
    from core.lang import en, ja
    got = [main_mod.startup_language("system", tags)
           for tags in (["ja-JP"], ["de-DE"], ["zh-TW"])] + [main_mod.startup_language("es", ["ja-JP"])]
    try:
        i18n.set_language(got[0])
        w, *_ = _gui()
        ja_menu = w.acts.open_file.text()
        _close(w)
        i18n.set_language(got[1])
        w, *_ = _gui()
        en_menu = w.acts.open_file.text()
        _close(w)
    finally:
        i18n.set_language("ko")
    check("F10-1·F10-2 시스템 언어 ja-JP → ja, de-DE·zh-TW → en, 설정이 es면 es. 그 언어로 메뉴",
          got == ["ja", "en", "en", "es"] and ja_menu == ja.STRINGS.get("파일 열기…", "파일 열기…")
          and en_menu == en.STRINGS["파일 열기…"], f"{got}, {ja_menu!r}, {en_menu!r}")

    cfg = AppConfig(auto_connect=False)
    w, _cm, ctrl, _bridge = _gui(loaded=True, cfg=cfg)
    try:
        v = VideoStream(0, "h264", "High", 41, 1920, 1080, "yuv420p", Fraction(24), "avc1")
        audio = tuple(AudioStream(i + 1, i, "aac", 2, lang, "", i == 0)
                      for i, lang in enumerate(("ko", "en")))
        ctrl.info = MediaInfo(Path("selftest.mkv"), "matroska,webm", 6000.0, v, audio, ())
        ctrl.plan = planner_mod.make_plan(ctrl.info, 0)
        ctrl.subs = SubtitleSet([
            SubtitleTrack("ext:selftest.srt", "selftest.srt", "ko", True, (Cue(1.0, 2.0, "x"),),
                          track_id=1, external=True),
            SubtitleTrack("emb:3", "#1 DVB", "ko", False, note="지원 안 함")])
        w._fill_tracks()   # pylint: disable=protected-access
        w._show_plan()     # pylint: disable=protected-access
        before = len(_hangul_texts(w))
        connect_ko = w.btn_connect.text()      # 기기 목록이 비어 "연결"
        w.acts.languages["en"].trigger()
        QApplication.processEvents()
        left = _hangul_texts(w)
        plan_text, connect = w.plan_label.toolTip(), w.btn_connect.text()
        others = {}
        for code in ("zh_CN", "ja", "es", "ru"):
            w.acts.languages[code].trigger()
            QApplication.processEvents()
            others[code] = _hangul_texts(w)
        w.acts.languages["en"].trigger()       # 아래 "다시 켬" 확인은 en 기준
        _close(w)
        i18n.set_language("ko")
        i18n.set_language(main_mod.startup_language(cfg.language, ["ko-KR"]))   # 다시 켠 것처럼
        w2, *_ = _gui(cfg=cfg)
        again = (w2.btn_open_big.text(), w2.acts.languages["en"].isChecked())
        _close(w2)
    finally:
        i18n.set_language("ko")
    check("F10-3 파일 연 상태에서 옵션 → 언어 → English: 다시 켜지 않아도 화면에 한글 없음, 저장·유지",
          before > 0 and not left and "container conversion" in plan_text
          and (connect_ko, connect) == ("연결", "Connect") and cfg.language == "en"
          and again == ("Open file", True),
          f"전 {before}개, 남음 {left[:5]}, {plan_text!r}, {connect_ko!r}→{connect!r}, "
          f"{cfg.language}, {again}")
    check("F10-3 简体中文·日本語·Español·Русский로 바꿔도 화면에 한글 없음",
          not any(others.values()), f"{ {k: v[:3] for k, v in others.items() if v} }")


def _thumb_cases(check: Callable[[str, bool, str], None]) -> None:
    """F9-12 (D097, D101): 표지가 있으면 표지, 없으면 10% 지점 장면. 창이 크면 보이고 작으면 숨김."""
    from PySide6.QtGui import QImage
    import core.probe as probe_mod
    import core.thumbs as thumbs_mod
    run = lambda *a: subprocess.run([str(ffmpeg_path()), "-v", "error", "-y", *a], check=True,  # noqa: E731
                                    capture_output=True,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        run("-f", "lavfi", "-i", "color=red:s=64x64", "-frames:v", "1", str(t / "cover.png"))
        # 앞 0.3초 파랑, 그 뒤 초록 → 10% 지점(0.6초)은 초록
        scene = "color=blue:s=160x90:d=0.3[a];color=green:s=160x90:d=5.7[b];[a][b]concat"
        run("-f", "lavfi", "-i", scene, "-c:v", "libx264", "-preset", "ultrafast", str(t / "plain.mkv"))
        run("-f", "lavfi", "-i", scene, "-i", str(t / "cover.png"), "-map", "0", "-map", "1",
            "-c:v:0", "libx264", "-preset", "ultrafast", "-c:v:1", "png",
            "-disposition:v:1", "attached_pic", str(t / "cover.mp4"))
        got = {}
        thumbs_dir = cache_dir() / "thumbs"
        before = set(thumbs_dir.iterdir()) if thumbs_dir.exists() else set()
        for name in ("plain.mkv", "cover.mp4"):
            info = probe_mod.probe(t / name)
            out = thumbs_mod.thumbnail(info)
            img = QImage.fromData(out) if isinstance(out, bytes) else QImage()
            c = img.pixelColor(img.width() // 2, img.height() // 2) if not img.isNull() else None
            got[name] = (info.cover, img.width(), c.name() if c else None)
        after = set(thumbs_dir.iterdir()) if thumbs_dir.exists() else set()
        check("F9-12 썸네일은 메모리(바이트)로만, 캐시 폴더에 새 파일을 남기지 않음 (D102)",
              after == before, f"새 파일 {len(after - before)}개")

        def tone(hexcol: str | None) -> str:
            if not hexcol:
                return "?"
            r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
            return max((r, "red"), (g, "green"), (b, "blue"))[1]

        check("F9-12 표지 있는 MP4 → 표지(빨강), 없는 MKV → 10% 지점 장면(초록), 원본이 작으면 원본 크기 (D119)",
              got["plain.mkv"][0] is None and tone(got["plain.mkv"][2]) == "green"
              and got["cover.mp4"][0] is not None and tone(got["cover.mp4"][2]) == "red"
              and got["plain.mkv"][1] == 160 and got["cover.mp4"][1] == 64,
              f"{got}")

        # F9-17: 위아래 검은 띠(320×120 내용을 320×180에) → 띠를 잘라 내용 비율
        bars = "testsrc=size=320x120:rate=24:duration=6,pad=320:180:0:30:black"
        run("-f", "lavfi", "-i", bars, "-c:v", "libx264", "-preset", "ultrafast", str(t / "bars.mkv"))
        wide = thumbs_mod.thumbnail(probe_mod.probe(t / "bars.mkv")) or b""
        img = QImage.fromData(wide)
        ratio = img.width() / img.height() if img.height() else 0
        check("F9-17 위아래 검은 띠를 잘라 내용 비율, 가로는 원본 크기 (D119)",
              img.width() == 320 and abs(ratio - 320 / 120) <= 0.05, f"{img.width()}×{img.height()}")

        w, *_ = _gui()
        w._set_title("Selftest.Long.File.Name." * 8 + "mkv")   # pylint: disable=protected-access
        w._update_ui()                                      # pylint: disable=protected-access
        QApplication.processEvents()
        w._show_thumb((t / "cover.png").read_bytes())       # pylint: disable=protected-access
        QTest.qWait(20)
        lb = w.file_label
        text_w = lb.fontMetrics().horizontalAdvance(lb.text())
        check("F9-12 썸네일이 늦게 나타나 자리가 좁아져도 긴 파일 이름 끝이 잘리지 않음",
              w.thumb_label.isVisible() and text_w <= lb.width() and lb.text().endswith("mkv"),
              f"글자 {text_w}, 자리 {lb.width()}, 썸네일 {w.thumb_label.isVisible()}")
        w._set_title("selftest.mkv")                        # pylint: disable=protected-access
        w._update_ui()                                      # pylint: disable=protected-access
        page, th_w = w.file_page, w.thumb_label
        w.resize(680, w.minimumSizeHint().height())
        side = _wait_for(lambda: page.stacked is False and th_w.showing(), 1.0)
        slot_min = w.media_slot.minimumSizeHint().height()
        sq = (th_w.width(), th_w.x(), w.info_box.x())
        w._show_thumb(wide)                                 # pylint: disable=protected-access
        QTest.qWait(20)
        wd = (th_w.width(), th_w.x(), w.info_box.x())
        r = th_w.target_rect()
        side_fit = r.width() <= th_w.width() and r.height() <= th_w.height()
        w.resize(680, w.minimumSizeHint().height() + 300)
        big = _wait_for(lambda: page.stacked is True and th_w.showing(), 1.0)
        w._show_thumb((t / "cover.png").read_bytes())       # pylint: disable=protected-access
        QTest.qWait(20)
        tw, th, fw = th_w.width(), th_w.height(), w.file_label.width()
        r = th_w.target_rect()
        fits = (r.width() <= tw and r.height() <= th and (r.width() == tw or r.height() == th)
                and abs(r.width() / max(1, r.height()) - 1.0) <= 0.05)   # cover.png는 정사각형
        w._show_thumb(b"")                                  # pylint: disable=protected-access
        QTest.qWait(20)
        none_full = not th_w.isVisible() and abs(w.file_label.width() - fw) <= 2
        _close(w)
        check("F9-17 창의 썸네일은 그림 비율 그대로, 자르지 않고 칸 안에 (D119)", fits and side_fit,
              f"위아래 그림 {r.width()}×{r.height()}, 칸 {tw}×{th}, 옆 칸 안 {side_fit}")
        check("F9-12 창이 낮으면 썸네일이 왼쪽 고정 폭 칸, 그림이 바뀌어도 폭·글자 자리 같음 (D124)",
              side and sq == wd and sq[0] == page.SIDE_W and sq[2] >= sq[1] + page.SIDE_W,
              f"옆 배치 {side}, 정사각 (폭, 그림 x, 글자 x) {sq}, 가로로 긴 그림 {wd}")
        check("F9-15 윗칸 최소 높이는 글자 두 줄+여백, 높이면 글자 위·썸네일 아래 가득, 그림 없으면 글자만 (D124)",
              slot_min <= 80 and big and abs(tw - fw) <= 2 and th >= 250 and none_full,
              f"윗칸 최소 {slot_min}px, 위아래 {big}, 썸네일 {tw}×{th}, 파일 이름 너비 {fw}, 그림 없음 {none_full}")

    _help_cases(check)
    _macos_cases(check)

    # D128: 화면 없는 Qt에는 Windows 글꼴이 없어 실제 글리프는 못 봄 → 글꼴 목록 순서만 확인
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    w, *_ = _gui()
    got = {}
    for code in ("ja", "zh_CN", "en", "ko"):           # 마지막은 자가검사 기본 언어로 되돌림
        w._set_language(code)                           # pylint: disable=protected-access
        got[code] = app.font().families()
    _close(w)
    sys_fam = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()
    check("F10-6 일본어·중국어 화면은 그 언어 글꼴(Windows·macOS)을 앞에, 시스템 글꼴을 끝에. 다른 언어는 시스템 글꼴만 (D128)",
          got["ja"] == [*mw_mod.LANG_FONTS["ja"], sys_fam] and got["zh_CN"] == [*mw_mod.LANG_FONTS["zh_CN"], sys_fam]
          and got["en"] == got["ko"] == [sys_fam], f"{got}")


def _help_pages(d: Any) -> dict[str, str]:
    """도움말 창의 {주제: 보이는 글}. 목록을 하나씩 골라 읽는다."""
    pages = {}
    for i in range(d.topics.count()):
        d.topics.setCurrentRow(i)
        pages[d.topics.item(i).text()] = d.browser.toPlainText()
    return pages


def _help_cases(check: Callable[[str, bool, str], None]) -> None:
    """도움말 창 F9-20·F9-23·F9-24 (D168, D172)."""
    from PySide6.QtGui import QKeySequence
    from PySide6.QtWidgets import QDialog
    from urllib.parse import unquote
    from core.i18n import LANGUAGES
    from ui.help import HelpWindow
    w, *_ = _gui()

    def opened() -> list[Any]:
        return [d for d in w.findChildren(HelpWindow) if d.isVisible()]
    box = QDialog(w)
    box.setModal(True)
    box.show()
    w.acts.help.trigger()
    blocked = not opened()
    box.close()
    w.activateWindow()
    QTest.keyClick(w, Qt.Key.Key_F1)
    first = opened()
    w.acts.help.trigger()
    again = opened()
    free = bool(first) and not first[0].isModal() and QApplication.activeModalWidget() is None
    if first:
        _wait_for(lambda: QApplication.activeWindow() is first[0], 1.0)   # 그 전의 Esc는 본 창이 받음
        QTest.keyClick(first[0], Qt.Key.Key_Escape)
    esc = not opened()
    w.acts.help.trigger()
    d = opened()[0]
    menu = [a.text() for a in w.menuBar().actions()]
    check("F9-20 F1·도움말 메뉴 → 도움말 창 하나, 본 창을 막지 않음, 대화상자가 떠 있으면 안 열림, Esc로 닫힘 (D168, D172)",
          blocked and len(first) == 1 and again == first and free and esc and menu == ["메뉴", "옵션", "도움말"],
          f"대화상자 중 막음 {blocked}, 열린 수 {len(first)}→{len(again)}, 막지 않음 {free}, Esc {esc}, 메뉴 {menu}")

    pages = _help_pages(d)
    exts, keys = pages.get("지원 형식", ""), pages.get("단축키", "")
    want = [QKeySequence(k).toString(QKeySequence.SequenceFormat.NativeText) for k in ("Ctrl+O", "F5", "F1", "Ctrl+Q")]
    check("F9-23 지원 형식에 여는 영상 확장자 전부, 안 되는 것은 영상 안 DVB만. 단축키는 이 OS의 표기",
          all(e.lstrip(".") in exts.replace(",", " ").split() for e in mw_mod.VIDEO_EXTS)
          and all(s in exts for s in ("sup", "idx", "PGS", "VobSub", "내장 DVB 자막"))
          and all(k in keys for k in (*want, "Space", "←", "Shift+클릭")), f"{exts!r}, {keys!r}")

    bad = []
    screen_h = d.screen().availableGeometry().height()
    for code in LANGUAGES:
        w._set_language(code)                           # pylint: disable=protected-access
        texts = _help_pages(d)
        body = " ".join(texts.values())
        a = w.acts                                      # 이름은 사전이 아니라 화면에서 읽음
        shown = [x.text() for x in (a.open_file, a.rescan, a.add_ip, a.disconnect, a.auto_connect, a.log_file, a.open_logs,
                                    w.btn_connect, w.btn_cancel)] + [x.text() for x in w.menuBar().actions()[:2]]
        d.topics.setCurrentRow(5)
        links = re.findall(r'href="([^"]+)"', d.browser.toHtml())
        doc, anchor = unquote(links[0]).rsplit("/", 1)[1].split("#")
        heads = [x[3:].strip().lower() for x in (app_dir() / doc).read_text(encoding="utf-8").splitlines() if x.startswith("## ")]
        why = [n for n in shown if n not in body] + [t for t, x in texts.items() if not x.strip()]
        if len(texts) != 8 or why or "{" in body or anchor not in heads or d.height() > screen_h or (
                code != "ko" and _HANGUL.search(body)):
            bad.append((code, len(texts), why, anchor, d.height()))
    check("F9-23 6개 언어의 도움말: 주제 8개, 한글 안 남음, 글 속 이름이 메뉴·버튼 글자와 같음, README 설치 절 링크, 화면 높이 안 (D168)",
          not bad, f"{bad}")
    w._set_language("ko")                               # pylint: disable=protected-access
    d.topics.setCurrentRow(1)
    before = (d.topics.count(), d.browser.toHtml())
    w._set_language("en")                               # pylint: disable=protected-access
    en = (d.windowTitle(), d.topics.currentRow(), _HANGUL.search(" ".join(_help_pages(d).values())))
    d.topics.setCurrentRow(1)
    w._set_language("ko")                               # pylint: disable=protected-access
    html = d.browser.toHtml()
    d.browser.setHtml("")
    theme.notifier.changed.emit()
    check("F9-24 도움말이 열린 채 언어·테마를 바꾸면 글이 바로 바뀌고 고른 주제 유지 (D172)",
          en[0] == "Help" and en[1] == 1 and en[2] is None and before == (d.topics.count(), html)
          and d.browser.toHtml() == html, f"{en}, 주제 {before[0]}개")
    w.close()
    check("F9-20 본 창을 닫으면 도움말 창도 닫힘", not d.isVisible(), "")
    _close(w)


def _macos_cases(check: Callable[[str, bool, str], None]) -> None:
    """F11 (D169, D172): 플랫폼 이름만 macOS로 바꿔 본다. 실제 동작은 GitHub 실행기와 실기기에서."""
    from PySide6.QtGui import QColor, QPalette
    pal = QPalette(QColor("#ffffff"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, QColor(0, 0, 0, 64))
    faint = theme.derive(pal, False)["faint"]
    check("F11 macOS가 반투명으로 주는 꺼진 글자색은 바탕에 섞어 회색으로", faint == "#bfbfbf", faint)
    saved_sys = paths_mod.sys
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "CastPlayer.app" / "Contents" / "MacOS" / "CastPlayer"
        asked: list[str] = []
        home, which = Path.home, shutil.which
        paths_mod.sys = SimpleNamespace(platform="darwin", frozen=True, executable=str(exe))   # pyright: ignore[reportAttributeAccessIssue]
        Path.home = classmethod(lambda _c: Path(tmp))   # type: ignore[assignment]
        shutil.which = lambda _n, path="", **_k: asked.append(path)   # type: ignore[assignment]
        try:
            data = paths_mod.app_dir()
            made = data.is_dir()
            paths_mod.ffmpeg_path()
        finally:
            paths_mod.sys = saved_sys
            Path.home, shutil.which = home, which       # type: ignore[assignment]
        check("F11-6 Mac 앱은 설정·로그를 앱 밖(Application Support)에 두고, ffmpeg를 Homebrew 폴더에서도 찾음 (D177)",
              made and data == Path(tmp) / "Library" / "Application Support" / "CastPlayer"
              and asked[0].endswith(":/opt/homebrew/bin:/usr/local/bin"), f"{data.name}, {asked[0][-34:]}")
    import socket
    asked_name: list[str] = []
    getfqdn = socket.getfqdn
    socket.getfqdn = lambda name="": asked_name.append(name) or "x"   # type: ignore[assignment]
    srv = MediaServer(port=0)
    try:
        srv.start()
    finally:
        socket.getfqdn = getfqdn
        srv.stop()
    check("서버를 켤 때 컴퓨터 이름을 DNS로 묻지 않음 (느린 DNS에서 창이 늦게 뜸, T35)", not asked_name, f"{asked_name}")
    from PySide6.QtWidgets import QPushButton
    from ui import macos as mac_mod
    import ui.menus as menus_mod
    menus_mod.sys = SimpleNamespace(platform="darwin")  # pyright: ignore[reportAttributeAccessIssue]
    try:
        w, *_ = _gui()
        opts = w.acts.open_logs.associatedObjects()[-1]
        row = next(a for a in opts.actions() if a.text() == "로그 기록 켜기")
        names = [row.text()]
        row.trigger()
        names.append(row.text())
        on = w.cfg.log_file
        w._set_language("en")                           # pylint: disable=protected-access
        names.append(row.text())
        row.trigger()
        names.append(row.text())
        w._set_language("ko")                           # pylint: disable=protected-access
        auto = [a.text() for a in opts.actions() if "자동 연결" in a.text()]
        marks = [a.text() for a in opts.actions() if a.isCheckable()]
        _close(w)
    finally:
        menus_mod.sys = sys
    check("F11-7 macOS 옵션 메뉴는 체크 표시 대신 켜기·끄기로 보이고 누르면 바뀜 (D178)",
          names == ["로그 기록 켜기", "로그 기록 끄기", "Turn off logging", "Turn on logging"] and on
          and auto == ["시작 시 마지막 기기 자동 연결 " + ("끄기" if w.cfg.auto_connect else "켜기")] and not marks, f"{names}, {auto}, 체크 {marks}")
    runs, titles = [], []
    saved = (mw_mod.sys, mw_mod.subprocess, mac_mod.register_help_menu)
    mw_mod.sys = SimpleNamespace(platform="darwin")     # pyright: ignore[reportAttributeAccessIssue]
    mw_mod.subprocess = SimpleNamespace(run=lambda a, **_k: runs.append(a))  # pyright: ignore[reportAttributeAccessIssue]
    mac_mod.register_help_menu = lambda title: bool(titles.append(title)) or True
    try:
        w, *_ = _gui()
        w._open_logs()                                  # pylint: disable=protected-access
        check("F11-3 macOS에서 로그 폴더는 open 명령으로 엶", runs == [["open", str(app_dir() / "logs")]], f"{len(runs)}회")
        icons = [b for b in w.findChildren(QPushButton) if b.property("icon_btn")]
        bad = [b.toolTip() for b in icons if b.text() or b.icon().isNull()]
        ten = [_painted(b) for b in (w.btn_back, w.btn_fwd)]   # 시스템 아이콘은 화면 없는 Qt에 없어 캡처로 봄 (F11-2)
        check("F11 macOS의 아이콘 버튼은 글꼴 글자가 아니라 그림", len(icons) == 10 and not bad and all(ten),
              f"{len(icons)}개, 빈 것 {bad}, 10초 {ten}")
        _wait_for(lambda: bool(titles), 1.0)
        w._set_language("en")                           # pylint: disable=protected-access
        _wait_for(lambda: "Help" in titles, 1.0)
        w._set_language("ko")                           # pylint: disable=protected-access
        check("F11 macOS 도움말 메뉴 등록: 창이 활성일 때와 언어를 바꾼 뒤 지금 이름으로", titles[:1] == ["도움말"] and "Help" in titles,
              f"{titles}")
        _close(w)
    finally:
        mw_mod.sys, mw_mod.subprocess, mac_mod.register_help_menu = saved


def _painted(b: Any) -> bool:
    img = b.icon().pixmap(b.iconSize()).toImage()
    return any(img.pixelColor(x, y).alpha() for x in range(img.width()) for y in range(img.height()))


def _cancel_cases(check: Callable[[str, bool, str], None]) -> None:
    """F2-10 (D099): 불러오는 중 [취소]·Esc → 진행 줄 숨김, 파일 없음 화면, 상태줄 안내."""
    for how in ("button", "esc"):
        w, cm, _ctrl, bridge = _gui()
        _connect(w, cm, bridge)
        w._set_title("selftest.mkv")                      # pylint: disable=protected-access

        def job():
            for pct in range(1000):                       # 오래 걸리는 분석 흉내
                w.tasks.report("키프레임 분석", pct % 100)
                time.sleep(0.01)
            return None

        w.tasks.submit("load", job)
        shown = _wait_for(w.load_box.isVisible)
        if how == "button":
            w.btn_cancel.click()
        else:
            QTest.keyClick(w, Qt.Key.Key_Escape)
        _wait_for(lambda: w.tasks.busy is None and not w.load_box.isVisible())
        state = (shown, w.load_box.isVisible(), w.media_slot.currentIndex(), w.tasks.busy,
                 w.statusBar().currentMessage())
        if w.tasks.busy:                               # 취소가 안 들었으면 닫기 확인 창이 뜨지 않게
            w.tasks.cancel()
            _wait_for(lambda: w.tasks.busy is None, 15.0)
        _close(w)
        check(f"F2-10 불러오는 중 {'[취소]' if how == 'button' else 'Esc'} → 진행 줄 숨김, "
              "파일 없음 화면, 안내",
              state == (True, False, 0, None, "불러오기를 취소했습니다."), f"{state}")

    w, cm, _ctrl, bridge = _gui()
    _connect(w, cm, bridge)
    w.tasks.submit("audio", lambda: [w.tasks.report("키프레임 분석", 0) or time.sleep(0.01)
                                     for _ in range(1000)])
    _wait_for(lambda: w.tasks.busy == "audio")
    w.tasks.cancel()
    _wait_for(lambda: w.tasks.busy is None, 15.0)
    _wait_for(lambda: bool(w.statusBar().currentMessage()))   # 취소 신호는 큐로 늦게 옴
    msg = w.statusBar().currentMessage()
    _close(w)
    check("F2-10 음성 변경 중 취소 → \"음성 변경을 취소했습니다.\"",
          msg == "음성 변경을 취소했습니다.", msg)


def _state_line_cases(check: Callable[[str, bool, str], None]) -> None:
    """F9-13 (D113) 언어 이름, F9-14 (D114) 상태줄 오른쪽 상시 표시."""
    from ui.tracks import language_name
    names = [language_name(c) for c in ("ita", "nob", "tur", "")]
    check("F9-13 언어 이름: 15개는 번역, 그 밖은 그 언어 자체 이름, 없으면 \"언어 정보 없음\"",
          names == ["이탈리아어", "norsk bokmål", "Türkçe", "언어 정보 없음"], f"{names}")
    w, _cm, ctrl, bridge = _gui(loaded=True)
    seen = []
    gate = threading.Event()

    def job():
        w.tasks.report("키프레임 분석", 45)
        gate.wait(5)
        # 실제 ctrl.load처럼 ctrl.info를 채우고 MediaInfo 모양을 돌려줌 (None이면 _on_task_ok가 예외).
        # 영상이 없어 썸네일은 바로 None
        ctrl.info = SimpleNamespace(path=Path("selftest.mkv"), duration=6000.0, cover=None, video=None,
                                    audio=())
        return ctrl.info

    w.tasks.submit("load", job)
    _wait_for(lambda: w.state_label.text().endswith("45%"))
    seen.append(w.state_label.text())
    gate.set()
    _wait_for(lambda: w.tasks.busy is None)
    for st in ("PLAYING", "PAUSED"):
        bridge.media_status.emit(PlaybackState(st, 10.0, 6000.0, None))
        QApplication.processEvents()
        seen.append(w.state_label.text())
    ctrl._sub_job = SimpleNamespace(pct=42)        # pylint: disable=protected-access
    w._show_state()                                # 추출 진행 알림이 부르는 것 # pylint: disable=protected-access
    seen.append(w.state_label.text())
    ctrl._sub_job = None                           # pylint: disable=protected-access
    w._stop()                                      # pylint: disable=protected-access
    QApplication.processEvents()
    seen.append(w.state_label.text())
    _close(w)
    check("F9-14 상태줄 오른쪽: 불러오는 중 → 재생 중 → 일시정지 → 추출 중 덧붙임 → 정지",
          seen == ["불러오는 중 · 키프레임 분석 45%", "재생 중", "일시정지",
                   "일시정지 · 자막 추출 42%", "정지"], f"{seen}")


def _status_more_cases(check: Callable[[str, bool, str], None]) -> None:
    """F1-6 (D120) 기기 찾기 현황, F9-18 (D121) 다시 불러오기 이유, F9-19 (D122) 로그 표시."""
    saved = mw_mod.DISCOVERY_WINDOW_MS
    mw_mod.DISCOVERY_WINDOW_MS = 300
    try:
        for found in (True, False):
            w, _cm, _ctrl, bridge = _gui()
            msgs: list[tuple[str, bool]] = []
            orig = w._msg                                      # pylint: disable=protected-access
            w._msg = lambda text, error=False, o=orig: (msgs.append((text, error)), o(text, error))
            w._rescan()                                        # pylint: disable=protected-access
            right = ""
            if found:
                bridge.devices_changed.emit([_dev()])
                QApplication.processEvents()
                right = w.state_label.text()
            _wait_for(lambda: len(msgs) >= (3 if found else 2), 2.0)
            _close(w)
            if found:
                check("F1-6 기기 찾기: 찾는 중 → 찾았습니다(오른쪽 n대) → 완료 n대 (D120)",
                      msgs == [("기기를 찾는 중…", False), ("기기를 찾았습니다: 시험 TV", False),
                               ("기기 찾기 완료: 1대", False)] and right == "기기 찾는 중 · 1대",
                      f"{msgs}, 오른쪽 {right!r}")
            else:
                check("F1-6 기기 없음 → 경고색 \"기기를 찾지 못했습니다…\" (D120)",
                      len(msgs) == 2 and msgs[1][1] and msgs[1][0].startswith("기기를 찾지 못했습니다"),
                      f"{msgs}")
    finally:
        mw_mod.DISCOVERY_WINDOW_MS = saved

    reasons: list[str] = []
    _cm, ctrl, _ = _fresh(callbacks=CastCallbacks(on_reload=reasons.append))
    ctrl.adjust_subtitle_delay(0.5)
    check("F9-18 자막 싱크를 바꾸면 다시 불러오기 직전에 이유 알림 (D121)",
          reasons == ["자막 싱크를 적용하기 위해 영상을 다시 불러옵니다."], f"{reasons}")

    def badge(win: Any) -> str:
        return "(숨김)" if win.log_badge.isHidden() else win.log_badge.text()

    w, *_ = _gui()
    seen = [badge(w)]
    w.acts.log_file.setChecked(True)
    seen.append(badge(w))
    tip = w.log_badge.toolTip()
    w.acts.log_file.setChecked(False)
    seen.append(badge(w))
    _close(w)
    cm, bridge = _GuiCM(), CastBridge()
    ctrl = PlaybackController(cm, _FakeServer(), None, bridge.callbacks)
    cfg = AppConfig(auto_connect=False)
    cfg.save = lambda: None
    w = mw_mod.MainWindow(cfg, cm, ctrl, bridge, set_log=lambda _on: None, log_error=None, verbose=True)
    seen.append(badge(w))
    vtip = w.log_badge.toolTip()
    menu = (w.acts.log_file.isChecked(), w.acts.log_file.isEnabled(), cfg.log_file)
    _close(w)
    check("F9-19 로그 배지: 꺼짐 숨김 → 켜면 \"로그 기록 중\" → 끄면 숨김, -v면 \"디버그 로그 기록 중\" (D122, D136)",
          seen == ["(숨김)", "로그 기록 중", "(숨김)", "디버그 로그 기록 중"], f"{seen}")
    check("F9-19c 로그 배지 풍선 도움말: 첫 줄은 모드, 파일 위치, 다시 켜면 지워짐 안내 (D136)",
          tip.startswith("로그를 기록하고 있습니다.") and vtip.startswith("디버그 로그를")
          and "castplayer.log" in tip and "다시 켜면 이 로그는 지워집니다" in tip, tip.replace("\n", " / "))
    check("F9-19b -v면 \"로그 기록\" 메뉴가 체크된 채 비활성, 저장 설정은 그대로 (D133)",
          menu == (True, False, False), f"{menu}")


def _track_text_cases(check: Callable[[str, bool, str], None]) -> None:
    """F9-11 (D092, D096): 음성·자막 목록은 사람이 읽는 형태, 트랙 제목은 풍선 도움말."""
    from core.i18n import N_
    w, _cm, ctrl, _bridge = _gui(loaded=True)
    v = VideoStream(0, "h264", "High", 41, 1920, 1080, "yuv420p", Fraction(24), "avc1")
    audio = (AudioStream(1, 0, "eac3", 6, "kor", "한국어 [Dolby Digital Plus with Dolby Atmos 5.1]", True),
             AudioStream(2, 1, "aac", 2, "eng", "", False))
    ctrl.info = MediaInfo(Path("selftest.mkv"), "matroska,webm", 6000.0, v, audio, ())
    ctrl.plan = planner_mod.make_plan(ctrl.info, 0)
    cues = lambda n: tuple(Cue(i, i + 0.5, "x") for i in range(n))   # noqa: E731
    ctrl.subs = SubtitleSet([
        SubtitleTrack("emb:5", "#5 kor subrip 'x'", "ko", True, cues(2352), track_id=1,
                      codec="subrip", stream_title="한국어"),
        SubtitleTrack("ext:a", "selftest.en.srt", "en", True, cues(1342), track_id=2, external=True),
        SubtitleTrack("emb:6", "#6 kor hdmv_pgs_subtitle", "ko", False, note=N_("지원 안 함"),
                      codec="hdmv_pgs_subtitle")])
    w._fill_tracks()   # pylint: disable=protected-access
    a_texts = [w.audio_combo.itemText(i) for i in range(w.audio_combo.count())]
    s_texts = [w.sub_combo.itemText(i) for i in range(w.sub_combo.count())]
    tips = (w.audio_combo.itemData(0, Qt.ItemDataRole.ToolTipRole),
            w.sub_combo.itemData(1, Qt.ItemDataRole.ToolTipRole))
    grey = not w.sub_combo.model().item(3).isEnabled()   # pyright: ignore[reportAttributeAccessIssue]
    _close(w)
    check("F9-11 음성·자막 목록: 언어 · 형식 · 기본/줄 수, 트랙 제목은 풍선 도움말",
          a_texts == ["한국어 · Dolby Digital Plus 5.1 · 기본", "영어 · AAC stereo"]
          and s_texts == ["끄기", "한국어 · 내장 SRT · 2352줄", "영어 · selftest.en.srt · 1342줄",
                          "한국어 · 내장 PGS · 지원 안 함"]
          and tips == ("한국어 [Dolby Digital Plus with Dolby Atmos 5.1]", "한국어") and grey,
          f"{a_texts}, {s_texts}, {tips}, 회색 {grey}")


def _layout_cases(check: Callable[[str, bool, str], None]) -> None:
    """F9-9·F9-10 (D091, D094): 미디어 카드 높이는 상태와 무관, 세로로 늘리면 윗칸만 커짐."""
    w, cm, ctrl, bridge = _gui()
    _connect(w, cm, bridge)
    w.resize(680, 0)
    QApplication.processEvents()
    heights = [w.media_card.height()]                     # 파일 없음
    w._set_title("selftest.mkv")                          # pylint: disable=protected-access
    w._on_progress("키프레임 분석", 40)                    # pylint: disable=protected-access
    w._update_ui()                                        # pylint: disable=protected-access
    QApplication.processEvents()
    heights.append(w.media_card.height())                 # 불러오는 중
    w.line2.setCurrentWidget(w.plan_label)
    ctrl.info = SimpleNamespace(path=Path("selftest.mkv"), duration=6000.0, audio=())
    w._update_ui()                                        # pylint: disable=protected-access
    QApplication.processEvents()
    heights.append(w.media_card.height())                 # 재생 중
    check("F9-9 파일 없음·불러오는 중·재생 중 미디어 카드 높이 같음",
          len(set(heights)) == 1, f"{heights}")
    from PySide6.QtWidgets import QPushButton
    shown = [b.text() for b in w.findChildren(QPushButton) if b.isVisible()]
    check("파일이 열린 화면에 [파일 열기] 버튼 없음, 메뉴 Ctrl+O는 있음 (D105)",
          "파일 열기" not in shown and w.acts.open_file.shortcut().toString() == "Ctrl+O",
          f"{shown}")

    def sizes() -> tuple[int, ...]:
        QApplication.processEvents()
        return (w.media_slot.height(), w.device_card.height(), w.track_card.height(),
                w.btn_play.height(), w.media_card.height())

    w.resize(680, w.minimumSizeHint().height())
    small = sizes()
    w.resize(680, w.minimumSizeHint().height() + 200)
    big = sizes()
    _close(w)
    check("F9-10 세로로 200px 늘리면 미디어 카드 윗칸만 +200, 다른 카드·조작줄 그대로",
          big[0] - small[0] == 200 and big[1:4] == small[1:4] and big[4] - small[4] == 200,
          f"(윗칸, 기기, 트랙, 재생 버튼, 미디어) {small} → {big}")


def _gui_cases(check: Callable[[str, bool, str], None]) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")   # 창을 화면에 띄우지 않음
    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)
    theme.apply_theme(app, "system")                        # 2.0: 적용 전에는 색이 없음 (KeyError)
    for fn in (_conn_cases, _play_cases, _media_cases, _lost_cases, _log_slow_close_cases,
               _ui_cases, _lang_cases, _layout_cases, _track_text_cases, _state_line_cases, _status_more_cases, _cancel_cases,
               _thumb_cases, _ocr_cases, _ocr_ui_cases):
        try:
            fn(check)
        except Exception as err:  # pylint: disable=broad-except
            check(f"GUI {fn.__name__}", False, f"예외: {err!r}")


# ===================== 그림 자막 OCR (D146, D151, D154) =====================
def _sup_segment(kind: int, pts_ms: int, data: bytes) -> bytes:
    pts = pts_ms * 90
    return b"PG" + pts.to_bytes(4, "big") + bytes(4) + bytes([kind]) + len(data).to_bytes(2, "big") + data


def _pgs_rle(rows: list[bytes]) -> bytes:
    """PGS 줄 단위 RLE. 색 0(투명)·1(글자) 두 가지만."""
    out = bytearray()
    for row in rows:
        i = 0
        while i < len(row):
            c, n = row[i], 1
            while i + n < len(row) and row[i + n] == c and n < 16383:
                n += 1
            if c and n == 1:
                out.append(c)
            elif not c:
                out += bytes([0, n]) if n < 64 else bytes([0, 0x40 | n >> 8, n & 0xFF])
            else:
                out += bytes([0, 0x80 | n, c]) if n < 64 else bytes([0, 0xC0 | n >> 8, n & 0xFF, c])
            i += n
        out += b"\x00\x00"
    return bytes(out)


def _write_sup(path: Path, cues: list[tuple[int, int, list[bytes]]]) -> None:
    """합성 PGS: (시작 ms, 끝 ms, 줄마다 색 번호 bytes) → .sup. 1920×1080 화면 아래쪽에 그림 하나."""
    out = bytearray()
    for n, (start, end, rows) in enumerate(cues):
        w, h = len(rows[0]), len(rows)
        x, y = (1920 - w) // 2, 900
        pcs = (b"\x07\x80\x04\x38\x10" + (n * 2).to_bytes(2, "big") + b"\x80\x00\x00\x01"
               + b"\x00\x00\x00\x00" + x.to_bytes(2, "big") + y.to_bytes(2, "big"))
        wds = b"\x01\x00" + x.to_bytes(2, "big") + y.to_bytes(2, "big") + w.to_bytes(2, "big") + h.to_bytes(2, "big")
        pds = b"\x00\x00" + b"\x00\x10\x80\x80\x00" + b"\x01\xeb\x80\x80\xff"   # 0 투명, 1 흰 글자
        rle = _pgs_rle(rows)
        ods = (b"\x00\x00\x00\xc0" + (len(rle) + 4).to_bytes(3, "big")
               + w.to_bytes(2, "big") + h.to_bytes(2, "big") + rle)
        for kind, data in ((0x16, pcs), (0x17, wds), (0x14, pds), (0x15, ods), (0x80, b"")):
            out += _sup_segment(kind, start, data)
        clear = b"\x07\x80\x04\x38\x10" + (n * 2 + 1).to_bytes(2, "big") + b"\x00\x00\x00\x00"
        for kind, data in ((0x16, clear), (0x17, wds), (0x80, b"")):
            out += _sup_segment(kind, end, data)
    path.write_bytes(bytes(out))


def _vobsub_spu(rows: list[bytes], ms: int) -> bytes:
    """VobSub 그림 1개(SPU). 색 0(투명)·1(글자), ms 뒤에 사라짐 (단위가 1024/90ms라 최대 6ms 어긋남)."""
    def field(first: int) -> bytes:
        out = bytearray()
        for row in rows[first::2]:
            nib: list[int] = []
            i = 0
            while i < len(row):
                n = 1
                while i + n < len(row) and row[i + n] == row[i] and n < 255:
                    n += 1
                code = n << 2 | row[i]
                size = 1 if n < 4 else 2 if n < 16 else 3 if n < 64 else 4
                nib += [code >> 4 * k & 15 for k in reversed(range(size))]
                i += n
            nib += [0] * (len(nib) % 2)
            out += bytes(a << 4 | b for a, b in zip(nib[::2], nib[1::2]))
        return bytes(out)
    top, bottom = field(0), field(1)
    w, h = len(rows[0]), len(rows)
    x, y = (1920 - w) // 2, 900
    ctrl = 4 + len(top) + len(bottom)
    area = ((x << 12 | x + w - 1) << 24 | y << 12 | y + h - 1).to_bytes(6, "big")
    seq = (b"\x03\x00\x10" + b"\x04\x00\xf0" + b"\x05" + area
           + b"\x06" + (4).to_bytes(2, "big") + (4 + len(top)).to_bytes(2, "big") + b"\x01\xff")
    stop = ctrl + 4 + len(seq)
    body = (ctrl.to_bytes(2, "big") + top + bottom + b"\x00\x00" + stop.to_bytes(2, "big") + seq
            + round(ms * 90 / 1024).to_bytes(2, "big") + stop.to_bytes(2, "big") + b"\x02\xff")
    return (len(body) + 2).to_bytes(2, "big") + body


def _write_vobsub(idx: Path, langs: list[tuple[str, list[tuple[int, int, list[bytes]]]]]) -> None:
    """합성 VobSub: [(언어, [(시작 ms, 끝 ms, 줄)])] → .idx + 같은 이름 .sub. 언어 순서가 index."""
    head = "size: 1920x1080\npalette: 000000, ffffff" + ", 000000" * 14 + "\n"
    sub = bytearray()
    for n, (lang, cues) in enumerate(langs):
        head += f"\nid: {lang}, index: {n}\n"
        for start, end, rows in cues:
            head += (f"timestamp: {start // 3600000:02d}:{start // 60000 % 60:02d}:{start // 1000 % 60:02d}:"
                     f"{start % 1000:03d}, filepos: {len(sub):09x}\n")
            spu, pts = _vobsub_spu(rows, end - start), start * 90
            stamp = bytes([0x21 | pts >> 29 & 0x0E, pts >> 22 & 0xFF, pts >> 14 & 0xFE | 1, pts >> 7 & 0xFF, pts << 1 & 0xFE | 1])
            for i in range(0, len(spu), 2000):
                pes = b"\x81" + (b"\x80\x05" + stamp if i == 0 else b"\x00\x00") + bytes([0x20 + n]) + spu[i:i + 2000]
                sub += (b"\x00\x00\x01\xba\x44\x00\x04\x00\x04\x01\x01\x89\xc3\xf8"
                        + b"\x00\x00\x01\xbd" + len(pes).to_bytes(2, "big") + pes)
    idx.write_text(head, encoding="utf-8")
    idx.with_suffix(".sub").write_bytes(bytes(sub))


def _same_cues(got: Any, want: list[tuple[float, float, str]]) -> bool:
    return (len(got) == len(want) and all(abs(c.start - s) < 0.01 and abs(c.end - e) < 0.01 and c.text == text
                                          for c, (s, e, text) in zip(got, want)))


def _text_rows(text: str, italic: bool = False) -> list[bytes]:
    """Qt로 흰 글자를 그려 색 번호(0/1) 줄로. 실제 자막처럼 큰 산세리프."""
    from PySide6.QtGui import QColor, QFont, QImage, QPainter
    img = QImage(900, 90, QImage.Format.Format_Grayscale8)
    img.fill(QColor(0, 0, 0))
    # offscreen Qt는 시스템 글꼴 목록이 없어 한글이 네모로 그려짐 → 글꼴 파일을 직접 등록
    fid = QFontDatabase.addApplicationFont(
        "/System/Library/Fonts/AppleSDGothicNeo.ttc" if sys.platform == "darwin"
        else str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "malgun.ttf"))
    families = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
    font = QFont(families[0] if families else "Malgun Gothic", 40)
    font.setItalic(italic)
    p = QPainter(img)
    p.setFont(font)
    p.setPen(QColor(255, 255, 255))
    p.drawText(img.rect(), Qt.AlignmentFlag.AlignCenter, text)
    p.end()
    bits, bpl = bytes(img.constBits()), img.bytesPerLine()
    return [bytes(1 if v >= 128 else 0 for v in bits[r * bpl:r * bpl + img.width()]) for r in range(img.height())]


def _no_ocr_cases(check: Callable[[str, bool, str], None]) -> None:
    """F11-4: 그림 자막 패키지가 없는 Mac. 패키지가 있는 곳에서는 없는 것처럼 꾸민다."""
    import contextlib
    import io
    import core.ocr as ocr_mod
    import core.subtitles as subs_mod
    from core.probe import SubtitleStream
    v = VideoStream(0, "h264", "High", 41, 1920, 1080, "yuv420p", Fraction(24), "avc1")
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "movie.mkv"
        video.write_bytes(b"x")
        Path(tmp, "movie.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nx\n", encoding="utf-8")
        for ext in ("sup", "idx", "sub"):
            Path(tmp, f"movie.{ext}").write_bytes(b"PG")
        info = MediaInfo(video, "matroska,webm", 600.0, v, (), (
            SubtitleStream(2, 0, "hdmv_pgs_subtitle", "kor", "", False, False),))
        had = {m: sys.modules.get(m) for m in ("rapidocr", "onnxruntime")}
        sys.modules.update(dict.fromkeys(had))          # type: ignore[arg-type]  # None = 설치 안 됨
        try:
            got = {t.key: t.note for t in subs_mod.load_subtitles(info).tracks}
            with contextlib.redirect_stdout(io.StringIO()):
                fetched = ocr_mod.fetch()
        finally:
            for m, old in had.items():
                sys.modules.pop(m)
                if old:
                    sys.modules[m] = old
        check("F11-4 그림 자막 패키지가 없으면 그림 자막만 \"지원 안 함\", 글자 자막은 그대로. 모델 받기 명령도 오류 없이 끝남 (D170, D173)",
              fetched == 0 and got == {"emb:2": "지원 안 함", "ext:movie.sup": "지원 안 함", "ext:movie.idx": "지원 안 함", "ext:movie.srt": ""},
              f"{got}, 받기 {fetched}")


def _ocr_cases(check: Callable[[str, bool, str], None]) -> None:
    import core.ocr as ocr_mod
    from core.proc import LoadCancelled
    from core.subtitles import SubtitleError
    _no_ocr_cases(check)
    if not ocr_mod.available():
        print("  [건너뜀] 그림 자막 OCR 시험 전부 — 이 기기에는 변환 패키지가 없음 (D173)")
        return
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        ko, en, bad = Path(tmp) / "ko.sup", Path(tmp) / "en.sup", Path(tmp) / "bad.sup"
        _write_sup(ko, [(1000, 2500, _text_rows("안녕하세요")), (3000, 4200, _text_rows("반갑습니다", italic=True))])
        _write_sup(en, [(500, 1800, _text_rows("Hello there"))])
        bad.write_bytes(b"PG" + bytes(range(200)))
        got = [(c.start, c.end, c.text) for c in ocr_mod.convert(ko, "ko")]
        check("그림 자막 OCR: 합성 PGS 한국어(기울임 포함) → 같은 글자·시각 (D146)",
              got == [(1.0, 2.5, "안녕하세요"), (3.0, 4.2, "반갑습니다")], f"{got}")
        t1 = time.monotonic()   # 패키지·첫 모델 불러오기는 PC 상태에 따라 2~5초로 흔들려 판정에서 뺌
        got = [(c.start, c.end, c.text) for c in ocr_mod.convert(en, "en")]
        check("그림 자막 OCR: 합성 PGS 영어 → 같은 글자·시각", got == [(0.5, 1.8, "Hello there")], f"{got}")
        try:
            ocr_mod.convert(en, "th")
            why = "예외 없음"
        except ocr_mod.OcrUnsupported:
            why = "OcrUnsupported"
        check("그림 자막 OCR: 모델 없는 언어(태국어) → OcrUnsupported (D154)",
              why == "OcrUnsupported" and not ocr_mod.can_read("th") and ocr_mod.can_read("ko"), why)
        try:
            ocr_mod.convert(bad, "en")
            why = "예외 없음"
        except SubtitleError as err:
            why = f"SubtitleError {err}"
        check("그림 자막 OCR: 깨진 .sup → SubtitleError (D151)", why.startswith("SubtitleError"), why)
        calls: list[int] = []

        def stop(pct: int) -> None:
            calls.append(pct)
            raise LoadCancelled()
        try:
            ocr_mod.convert(ko, "ko", stop)
            why = "끝까지 감"
        except LoadCancelled:
            why = "멈춤"
        check("그림 자막 OCR: 진행 알림이 예외를 던지면 그 자리에서 멈춤", why == "멈춤" and len(calls) == 1,
              f"{why}, 알림 {calls}")
    sec = time.monotonic() - t1
    if sys.platform == "win32":
        check("그림 자막 OCR 시험 3초 이내, 첫 불러오기 빼고 (D104)", sec <= 3.0, f"{sec:.1f}초, 첫 불러오기 {t1 - t0:.1f}초")
    else:
        print(f"  [건너뜀] 그림 자막 OCR 시험 시간 (D104) — 개발 PC에서만 판정, 여기서는 {sec:.1f}초")
    _ocr_list_cases(check)
    _ocr_job_cases(check)
    _ocr_extract_cases(check)
    _ocr_text_cases(check)
    _vobsub_idx_cases(check)
    _vobsub_embedded_cases(check)


def _vobsub_embedded_cases(check: Callable[[str, bool, str], None]) -> None:
    """영상 안 VobSub를 꺼내 변환 (F5-13, D161, D165). 꺼내기·글자 인식 모두 진짜."""
    import core.subtitles as subs_mod
    import core.vobsub as vob_mod
    from core.ocr import convert
    from core.probe import probe
    from core.subtitles import SubtitleError
    with tempfile.TemporaryDirectory() as tmp:
        idx, video = Path(tmp) / "src.idx", Path(tmp) / "movie.mkv"
        _write_vobsub(idx, [("en", [(700, 1500, [b"\x01" * 40] * 20)]),
                            ("ko", [(0, 1500, _text_rows("안녕하세요")), (3000, 4200, _text_rows("반갑습니다"))])])
        subprocess.run([str(ffmpeg_path()), "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc=size=160x90:rate=24:duration=5", "-i", str(idx), "-map", "0", "-map", "1",
                        "-c:v", "libx264", "-preset", "ultrafast", "-c:s", "copy", str(video)],
                       check=True, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        info = probe(video)
        tracks = subs_mod.load_subtitles(info).tracks
        ko = next((t for t in tracks if t.language == "ko"), None)
        cache = subs_mod._cache_file(video, "ocr")
        cues: Any = []
        try:
            if ko and ko.selectable:
                cues = subs_mod.ocr_track(info, ko)
            left = [p.name for p in cache.parent.glob(f"{cache.stem}-*")]
        finally:
            cache.unlink(missing_ok=True)
        check("F5-13 mkv 안 VobSub(두 번째 트랙, 첫 자막 0초) → 글자·시작·끝 시각이 원본과 같음, 임시 파일 안 남음 (D161, D165)",
              _same_cues(cues, [(0.0, 1.5, "안녕하세요"), (3.0, 4.2, "반갑습니다")]) and not left,
              f"{[(t.language, t.note) for t in tracks]}, {cues}, 남음 {left}")

        sub = Path(tmp) / "x.sub"
        _write_vobsub(sub.with_suffix(".idx"), [("ko", [(1000, 2500, _text_rows("안녕하세요"))])])
        whole = sub.read_bytes()
        sub.with_suffix(".idx").write_text(vob_mod.build_idx(b"", whole), encoding="ascii")
        got = convert(sub.with_suffix(".idx"), "ko")
        check("색상표가 없는 VobSub(mpg 등)도 변환됨", _same_cues(got, [(1.0, 2.5, "안녕하세요")]), f"{got}")
        heads = [b"Palette:\t000000, ffffff\0", b"  palette: 000000, ffffff\r", b"size: 1x1\rpalette:000000, ffffff\r"]
        found = [vob_mod.build_idx(h, whole).lower().count("ffffff") for h in heads]
        check("색상표 줄은 대문자·탭·앞 공백·끝 NUL·CR 줄바꿈이어도 찾음 (D165)", found == [1, 1, 1], f"{found}")
        why = []
        for name, data in (("잘림", whole[:len(whole) // 2]), ("빈 파일", b""), ("엉뚱한 내용", bytes(range(256)) * 20),
                           ("머리만", whole[:20])):
            sub.write_bytes(data)
            try:
                sub.with_suffix(".idx").write_text(vob_mod.build_idx(b"palette: zz", data), encoding="ascii")
                convert(sub.with_suffix(".idx"), "ko")
                why.append(f"{name} 예외 없음")
            except SubtitleError:
                pass
            except Exception as err:  # pylint: disable=broad-except
                why.append(f"{name} {err!r}")
        check("깨진 VobSub → SubtitleError (그 트랙만 변환 실패, D151)", not why, f"{why}")


def _vobsub_idx_cases(check: Callable[[str, bool, str], None]) -> None:
    """여러 언어가 든 외부 .idx (F5-14, D162, D163). 글자 인식은 진짜 모델."""
    import core.subtitles as subs_mod
    v = VideoStream(0, "h264", "High", 41, 1920, 1080, "yuv420p", Fraction(24), "avc1")
    dot = [b"\x01" * 40] * 20
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "movie.mkv"
        video.write_bytes(b"x")
        info = MediaInfo(video, "matroska,webm", 600.0, v, (), ())
        idx = Path(tmp) / "movie.idx"
        _write_vobsub(idx, [("en", [(500, 1800, _text_rows("Hello there"))]), ("ko", [(1000, 2500, _text_rows("안녕하세요"))]),
                            ("fr", [])])
        _write_vobsub(Path(tmp) / "movie.jpn.idx", [("--", [(0, 1000, dot)])])
        Path(tmp, "movie.empty.idx").write_text("# VobSub index file\n", encoding="utf-8")
        Path(tmp, "movie.empty.sub").write_bytes(b"")
        _write_vobsub(Path(tmp) / "movie.nosub.idx", [("ko", [(0, 1000, dot)])])
        Path(tmp, "movie.nosub.sub").unlink()
        subs = subs_mod.load_subtitles(info)
        got = {t.key: (t.label, t.language, t.note) for t in subs.tracks}
        check("F5-14 영어·한국어가 든 .idx는 언어마다 한 줄, 자막 0개인 언어는 올리지 않음 (D162)",
              got.get("ext:movie.idx:0") == ("movie.idx", "en", "변환 전")
              and got.get("ext:movie.idx:1") == ("movie.idx", "ko", "변환 전") and "ext:movie.idx:2" not in got, f"{got}")
        check("F5-14 .idx 안에 언어가 없으면 파일 이름의 언어 (D162)", got.get("ext:movie.jpn.idx:0", ("", "", ""))[1] == "ja",
              f"{got.get('ext:movie.jpn.idx:0')}")
        check("언어가 하나도 없거나 짝 .sub이 없는 .idx는 \"읽기 실패\" (D162)",
              all(got.get(f"ext:movie.{n}.idx", ("", "", ""))[2] == "읽기 실패" for n in ("empty", "nosub")), f"{got}")
        odd = Path(tmp) / "odd.kor.idx"
        _write_vobsub(odd, [(c, [(0, 1000, dot)]) for c in ("??", "un", "pt-BR", "iw", "nb")])
        odd.write_text(odd.read_text(encoding="utf-8") + "\nid: en, index: 2\ntimestamp: 00:00:00:000, filepos: 000000000\n",
                       encoding="utf-8")
        odd_info = MediaInfo(Path(tmp) / "odd.mkv", "matroska,webm", 600.0, v, (), ())
        langs = [t.language for t in subs_mod.load_subtitles(odd_info).tracks]
        check("F5-14 .idx의 모르는 언어 코드는 파일 이름의 언어, 옛 코드 iw는 히브리어, 겹친 번호는 앞의 것 (D162)",
              langs == ["ko", "ko", "pt", "he", "nb"], f"{langs}")
        pick = subs.auto_select("ko")
        cache = subs_mod._ocr_cache(info, pick)[0] if pick else idx
        sub = idx.with_suffix(".sub")
        os.utime(sub, ns=(1, 1))
        check("짝 .sub만 바뀌어도 이전 변환 결과를 쓰지 않음 (D155)", pick is not None
              and subs_mod._ocr_cache(info, pick)[0] != cache, cache.name)
        cache = subs_mod._ocr_cache(info, pick)[0] if pick else Path(tmp) / "none"
        try:
            cues = subs_mod.ocr_track(info, pick) if pick and pick.key == "ext:movie.idx:1" else []
            after = {t.key: t.note for t in subs_mod.load_subtitles(info).tracks}
        finally:
            cache.unlink(missing_ok=True)
        check("F5-14 화면 한국어 → 한국어 줄 자동 선택, 그 언어의 자막만 글자·시작·끝 시각이 맞게 변환 (D163)",
              _same_cues(cues, [(1.0, 2.5, "안녕하세요")]), f"고름 {pick and pick.key}, {cues}")
        check("한 언어를 변환해도 같은 .idx의 다른 언어는 \"변환 전\" 그대로 (캐시가 섞이지 않음)",
              after.get("ext:movie.idx:1") == "" and after.get("ext:movie.idx:0") == "변환 전", f"{after}")


def _ocr_extract_cases(check: Callable[[str, bool, str], None]) -> None:
    """내장 PGS 꺼내기: m2ts 시각, 취소가 늦지 않음, 임시 파일이 겹치지 않음. 글자 인식은 가짜."""
    import core.ocr as ocr_mod
    import core.subtitles as subs_mod
    from core.probe import probe
    from core.proc import LoadCancelled
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    saved = ocr_mod.convert
    with tempfile.TemporaryDirectory() as tmp:
        sup, video = Path(tmp) / "src.sup", Path(tmp) / "a.m2ts"
        _write_sup(sup, [(2000, 3500, [b"\x01" * 40] * 20)])
        subprocess.run([str(ffmpeg_path()), "-v", "error", "-y", "-copyts", "-f", "lavfi", "-i",
                        "testsrc=size=160x90:rate=24:duration=5", "-i", str(sup), "-map", "0", "-map", "1",
                        "-c:v", "libx264", "-preset", "ultrafast", "-c:s", "copy", "-output_ts_offset", "100",
                        str(video)], check=True, capture_output=True, creationflags=no_window)
        info = probe(video)
        track = subs_mod.load_subtitles(info).tracks[0]
        both, names = threading.Barrier(2, timeout=5), []

        def fake(path, _lang, _p=None, _i=0):
            names.append(path.name)
            both.wait()                       # 두 변환이 동시에 임시 파일을 가진 상태
            return [Cue(i.start / 1000, i.end / 1000, "a") for i in ocr_mod._read_items(path, 0)]
        ocr_mod.convert = fake
        out: list = []

        def run() -> None:
            try:
                out.append([(c.start, c.end) for c in subs_mod.ocr_track(info, track)])
            except Exception as err:  # pylint: disable=broad-except
                out.append(repr(err))
        cache = subs_mod._cache_file(video, "ocr-ko" if track.language == "und" else "ocr")
        try:
            threads = [threading.Thread(target=run) for _ in range(2)]
            for th in threads:
                th.start()
            for th in threads:
                th.join(10)
            left = list(cache.parent.glob("*.sup"))
        finally:
            ocr_mod.convert = saved
            cache.unlink(missing_ok=True)
        check("m2ts(시작 100초)의 이른 첫 PGS도 파일 시작 기준 시각 그대로 (D146)",
              out[:1] == [[(2.0, 3.5)]], f"{out}")
        check("F5-9 같은 트랙 변환 둘이 겹쳐도 임시 .sup이 서로 다르고 남지 않음",
              len(set(names)) == 2 and out == [[(2.0, 3.5)]] * 2 and not left, f"{names}, {out}, 남음 {left}")

    def cancel(_pct: int) -> None:
        raise LoadCancelled()
    t0 = time.monotonic()
    code = "import time\nfor _ in range(40): print('out_time_us=N/A', flush=True); time.sleep(0.1)"
    try:
        subs_mod._run_with_progress([sys.executable, "-c", code], 100.0, cancel)
        raised = False
    except LoadCancelled:
        raised = True
    sec = time.monotonic() - t0
    check("F5-9 첫 자막이 나오기 전(진행 시각 N/A)에도 취소하면 ffmpeg를 바로 끝냄 (D147)",
          raised and sec < 2.0, f"취소 {raised}, {sec:.1f}초")


def _ocr_text_cases(check: Callable[[str, bool, str], None]) -> None:
    """텍스트 자막 추출과 그림 자막 변환이 같이 돌 때 (D112, D147, D151). 추출·변환 모두 가짜."""
    import core.subtitles as subs_mod
    from core.probe import SubtitleStream
    from core.subtitles import SubtitleError
    v = VideoStream(0, "h264", "High", 41, 1920, 1080, "yuv420p", Fraction(24), "avc1")
    gate, played, ocr_calls, fail = threading.Event(), threading.Event(), [], [False]

    def slow(_info, streams, on_progress=None):
        while not gate.wait(0.02):
            if on_progress:
                on_progress(50)
        return {s.index: [Cue(1.0, 2.0, "hello")] for s in streams}

    def fake_ocr(_info, track, _p=None):
        played.wait(2.0)        # 늘 재생 요청 뒤에 끝남 (먼저 끝나면 다시 불러올 것이 없어 요청이 1번)
        ocr_calls.append(track.key)
        if fail[0]:
            raise SubtitleError("시험 실패")   # 로그 전용
        return [Cue(1.0, 2.0, "안녕")]

    names = ("extract_embedded", "cached_embedded", "SUB_WAIT", "ocr_track", "probe")
    saved = {n: getattr(player_mod, n) for n in names}
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "movie.mp4"
        video.write_bytes(b"x")
        info = MediaInfo(video, "mov,mp4,m4a,3gp,3g2,mj2", 600.0, v, (), (
            SubtitleStream(1, 0, "subrip", "eng", "", False, False),
            SubtitleStream(2, 1, "hdmv_pgs_subtitle", "kor", "", False, False)))
        for n, val in zip(names, (slow, lambda _i, _s: None, 0.05, fake_ocr, lambda _p, on_progress=None: info)):
            setattr(player_mod, n, val)
        try:
            def run(manual: bool, fail_it: bool):
                gate.clear()
                played.clear()
                ocr_calls.clear()
                fail[0] = fail_it
                cm = _FakeCM()
                ctrl = PlaybackController(cm, _FakeServer(), None, CastCallbacks())
                item = PlaylistItem(video)
                if manual:
                    item.subtitle_key = "off"
                ctrl.load(item)
                ctrl.play(0.0)
                played.set()
                if manual:
                    ctrl.select_subtitle(2)
                _until(lambda: ctrl._ocr_job is None and (fail_it or len(cm.loads) == 2), 2.0)
                before = len(cm.loads)
                gate.set()
                _until(lambda: not ctrl.extracting_subs, 2.0)
                time.sleep(0.05)
                return cm, ctrl, before

            cm, ctrl, before = run(manual=True, fail_it=False)
            on, tid = ctrl.subtitle, ctrl._sub_id
            check("F5-3 직접 고른 그림 자막은 텍스트 추출이 끝나 번호가 바뀌어도 그대로 켜져 있음, 다시 불러오지 않음",
                  on is not None and on.key == "emb:2" and tid == 2 and before == len(cm.loads) == 2,
                  f"켜짐 {on and on.key} 번호 {tid}, 요청 {before}→{len(cm.loads)}")
            sent: list = []
            cm.set_subtitle = sent.append
            ctrl.select_subtitle(0)
            ctrl.select_subtitle(2)
            check("그 뒤 껐다 켜면 TV가 아는 번호(1)로 켬", sent == [None, 1] and len(cm.loads) == 2, f"{sent}")
            ctrl.select_subtitle(1)
            last = cm.loads[-1]
            check("TV에 없는 텍스트 자막을 고르면 다시 불러와 그 자막을 켬 (D112)",
                  len(cm.loads) == 3 and last.active_track == 1 and ctrl.subtitle is not None
                  and ctrl.subtitle.key == "emb:1" and sent == [None, 1], f"{_desc(cm)}, {sent}")

            cm, ctrl, before = run(manual=False, fail_it=False)
            check("F5-8 자동으로 켠 그림 자막도 텍스트 추출이 끝날 때 또 다시 불러오지 않음",
                  before == len(cm.loads) == 2 and ctrl.subtitle is not None and ctrl.subtitle.key == "emb:2",
                  f"요청 {before}→{len(cm.loads)}")

            cm, ctrl, before = run(manual=False, fail_it=True)
            t = ctrl.subs.find("emb:1") if ctrl.subs else None
            note = ctrl.subs.tracks[1].note if ctrl.subs else "?"
            check("F5-10 변환 실패는 텍스트 추출이 끝나도 \"변환 실패\" 그대로, 다시 변환하지 않음 (D151)",
                  note == subs_mod.OCR_FAILED and ocr_calls == ["emb:2"] and t is not None,
                  f"{note}, 변환 {ocr_calls}")
        finally:
            gate.set()
            for n, val in saved.items():
                setattr(player_mod, n, val)


def _ocr_ui_cases(check: Callable[[str, bool, str], None]) -> None:
    """그림 자막 목록 글자·고를 수 있음·진행률 (D146, D150)."""
    import core.subtitles as subs_mod
    from ui.tracks import subtitle_text
    w, _cm, ctrl, _bridge = _gui(loaded=True)
    ctrl.info = SimpleNamespace(path=Path("selftest.mkv"), duration=6000.0, audio=())

    def img(key: str, note: str) -> SubtitleTrack:
        return SubtitleTrack(key, "#1", "ko", False, note=note, codec="hdmv_pgs_subtitle", image=True)
    ctrl.subs = SubtitleSet([img("emb:2", subs_mod.OCR_RUNNING), img("emb:3", subs_mod.OCR_TODO),
                             img("emb:4", subs_mod.OCR_NOLANG), img("emb:5", subs_mod.OCR_FAILED)])
    job = SimpleNamespace(pct=37, key="emb:2", cancel=lambda: None)
    ctrl._ocr_job = job     # type: ignore[assignment]  # pylint: disable=protected-access
    ctrl._sub_id = None                                     # pylint: disable=protected-access
    assert ctrl.item is not None                            # loaded=True
    ctrl.item.subtitle_key = "emb:2"
    w._fill_tracks()   # pylint: disable=protected-access
    model = w.sub_combo.model()
    texts = [w.sub_combo.itemText(i) for i in range(w.sub_combo.count())]
    enabled = [model.item(i).isEnabled() for i in range(1, w.sub_combo.count())]  # pyright: ignore[reportAttributeAccessIssue]
    check("F5-2·F5-10 목록: 변환 중 n%·변환 전은 고를 수 있음, 이 언어는 변환 못 함·변환 실패는 회색, 변환 중인 트랙이 선택됨",
          texts[1:] == ["한국어 · 내장 PGS · 변환 중 37%", "한국어 · 내장 PGS · 변환 전",
                        "한국어 · 내장 PGS · 이 언어는 변환 못 함", "한국어 · 내장 PGS · 변환 실패"]
          and enabled == [True, True, False, False] and w.sub_combo.currentIndex() == 1,
          f"{texts}, 고를 수 있음 {enabled}, 선택 {w.sub_combo.currentIndex()}")
    vob = subtitle_text(SubtitleTrack("emb:6", "#1", "ko", False, note=subs_mod.OCR_TODO, codec="dvd_subtitle", image=True))
    check("F5-2 목록의 영상 안 VobSub 표기 (D161)", vob == "한국어 · 내장 VobSub · 변환 전", vob)
    job.pct = 64
    w._on_subtitles("ocr", 64)   # pylint: disable=protected-access
    check("변환 진행 알림은 그 줄 글자만 바꿈 (목록을 다시 채우지 않아 열린 목록이 닫히지 않음)",
          w.sub_combo.itemText(1).endswith("변환 중 64%") and w.sub_combo.currentIndex() == 1,
          w.sub_combo.itemText(1))
    w._on_sub_pick(0)   # pylint: disable=protected-access
    check("F5-9 변환 중 다른 자막(끄기)을 고르면 그 줄이 바로 \"변환 전\"으로 (D147)",
          w.sub_combo.itemText(1) == "한국어 · 내장 PGS · 변환 전" and w.sub_combo.currentIndex() == 0,
          f"{w.sub_combo.itemText(1)}, 선택 {w.sub_combo.currentIndex()}")
    txt = subtitle_text(SubtitleTrack("ext:m.kor.sup", "m.kor.sup", "ko", True, (Cue(0.0, 1.0, "a"),),
                                      external=True, image=True))
    check("변환한 외부 그림 자막은 파일 이름·줄 수", txt == "한국어 · m.kor.sup · 1줄", txt)
    _close(w)


def _ocr_job_cases(check: Callable[[str, bool, str], None]) -> None:
    """뒤에서 그림 자막 변환 _OcrJob (F5-8~F5-10, D147, D151). 내장 꺼내기는 진짜, 나머지는 가짜 OCR."""
    import core.subtitles as subs_mod
    from core.proc import LoadCancelled
    from core.subtitles import SubtitleError
    with tempfile.TemporaryDirectory() as tmp:
        sup, mkv = Path(tmp) / "ko.sup", Path(tmp) / "pgs_ko.mkv"
        _write_sup(sup, [(1000, 2500, _text_rows("안녕하세요"))])
        # -copyts: 없으면 ffmpeg가 .sup 입력의 첫 시각(1초)을 0으로 당겨 넣음
        subprocess.run([str(ffmpeg_path()), "-v", "error", "-y", "-copyts", "-f", "lavfi", "-i",
                        "testsrc=size=160x90:rate=24:duration=3", "-i", str(sup), "-map", "0", "-map", "1",
                        "-c:v", "libx264", "-preset", "ultrafast", "-c:s", "copy",
                        "-metadata:s:s:0", "language=kor", str(mkv)],
                       check=True, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        from core.probe import probe
        info = probe(mkv)
        track = subs_mod.load_subtitles(info).tracks[0]
        cache = subs_mod._cache_file(mkv, "ocr")
        try:
            got = [(c.start, c.end, c.text) for c in subs_mod.ocr_track(info, track)]
        finally:
            cache.unlink(missing_ok=True)
        check("내장 PGS를 ffmpeg로 .sup으로 꺼내 OCR → 파일 시작 기준 같은 시각 (D146)",
              got == [(1.0, 2.5, "안녕하세요")], f"{got}")

        gate, seen, fail = threading.Event(), [], [False]

        def fake(_info, _track, on_progress=None):
            try:
                while not gate.wait(0.02):
                    if on_progress:
                        on_progress(30)
            except LoadCancelled:
                seen.append("취소")
                raise
            if fail[0]:
                raise SubtitleError("시험 실패")   # 로그 전용
            return [Cue(1.0, 2.0, "안녕")]

        saved = player_mod.ocr_track
        player_mod.ocr_track = fake
        try:
            def run(fail_it: bool = False):
                gate.clear()
                seen.clear()
                fail[0] = fail_it
                cm, why, notes = _FakeCM(), [], []
                ctrl = PlaybackController(cm, _FakeServer(), None,
                                          CastCallbacks(on_reload=why.append,
                                                        on_subtitles=lambda s, p: notes.append((s, p))))
                ctrl.load(PlaylistItem(mkv))
                ctrl.play(0.0)
                cm.pos = 12.0
                return cm, ctrl, why, notes

            def tracks(req) -> int:
                return len((req.media_info or {}).get("tracks", []))

            def note(ctrl) -> str:
                return ctrl.subs.tracks[0].note if ctrl.subs else "?"

            cm, ctrl, why, notes = run()
            _until(lambda: bool(notes), 2.0)
            running, key = note(ctrl), ctrl.item.subtitle_key if ctrl.item else None
            gate.set()
            _until(lambda: len(cm.loads) > 1, 3.0)
            last = cm.loads[-1]
            check("F5-8 화면 한국어 + 내장 PGS뿐 → 자동 선택, 재생 먼저(자막 없이), 목록 \"변환 중\"·진행 알림 (D147)",
                  key == "emb:1" and running == "변환 중" and tracks(cm.loads[0]) == 0 and ("ocr", 30) in notes,
                  f"고름 {key}, {running}, 첫 요청 트랙 {tracks(cm.loads[0])}, 알림 {notes[:3]}")
            check("F5-8 변환이 끝나면 그 위치에서 다시 불러오기 1회, 그 자막이 켜짐, 이유 알림",
                  len(cm.loads) == 2 and tracks(last) == 1 and last.active_track == 1 and _start(last) == 12.0
                  and why == ["변환한 그림 자막을 적용하기 위해 영상을 다시 불러옵니다."], f"{_desc(cm)}, 알림 {why}")

            cm, ctrl, why, _ = run()
            ctrl.select_subtitle(0)
            _until(lambda: bool(seen) and not any(th.name == "sub-ocr" for th in threading.enumerate()), 2.0)
            alive = [th.name for th in threading.enumerate() if th.name == "sub-ocr"]
            check("F5-9 변환 중 자막 끄기 → 변환 멈춤(스레드 끝남), 다시 불러오지 않음, 목록은 \"변환 전\"",
                  seen == ["취소"] and not alive and len(cm.loads) == 1 and note(ctrl) == "변환 전",
                  f"{seen}, 남은 스레드 {alive}, {_desc(cm)}, {note(ctrl)}")
            ctrl.select_subtitle(1)
            back = note(ctrl)
            ctrl.stop()
            _until(lambda: len(seen) > 1, 2.0)
            check("F5-9 다시 고르면 변환 다시 시작, 정지하면 멈춤",
                  back == "변환 중" and seen == ["취소", "취소"] and note(ctrl) == "변환 전",
                  f"다시 고름 {back}, {seen}, 정지 뒤 {note(ctrl)}")

            cm, ctrl, why, _ = run(fail_it=True)
            gate.set()
            _until(lambda: note(ctrl) != "변환 중", 2.0)
            t0 = ctrl.subs.tracks[0] if ctrl.subs else None
            check("F5-10 변환 실패 → 그 트랙만 회색 \"변환 실패\", 자막 끔, 재생은 그대로 (D151)",
                  t0 is not None and t0.note == "변환 실패" and not t0.selectable
                  and ctrl.item is not None and ctrl.item.subtitle_key == "off" and len(cm.loads) == 1 and ctrl.active,
                  f"{t0 and t0.note}, {ctrl.item and ctrl.item.subtitle_key}, {_desc(cm)}")
        finally:
            player_mod.ocr_track = saved
            gate.set()


def _ocr_list_cases(check: Callable[[str, bool, str], None]) -> None:
    """그림 자막 목록·자동 선택·변환 캐시 (D148~D150, D154, D155). OCR은 가짜."""
    import core.ocr as ocr_mod
    import core.subtitles as subs_mod
    from core.probe import SubtitleStream
    v = VideoStream(0, "h264", "High", 41, 1920, 1080, "yuv420p", Fraction(24), "avc1")
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "movie.mkv"
        video.write_bytes(b"x")
        Path(tmp, "movie.kor.sup").write_bytes(b"PG")
        _write_vobsub(Path(tmp) / "movie.eng.idx", [("--", [(0, 1000, [b"\x01" * 40] * 20)])])
        Path(tmp, "movie.idx").write_text("", encoding="utf-8")            # 짝 .sub 없음
        Path(tmp, "movie.sup").write_bytes(b"PG")                         # 언어 없음 → 화면 언어로 (D158)
        for code in ("tha", "ita", "sdh"):
            Path(tmp, f"movie.{code}.sup").write_bytes(b"PG")
        st = lambda i, codec, lang: SubtitleStream(i, i - 2, codec, lang, "", False, False)  # noqa: E731
        info = MediaInfo(video, "matroska,webm", 600.0, v, (), (
            st(2, "hdmv_pgs_subtitle", "kor"), st(3, "dvd_subtitle", "kor"), st(4, "hdmv_pgs_subtitle", "tha"),
            st(5, "dvb_subtitle", "kor")))
        subs = subs_mod.load_subtitles(info)
        got = {t.key: (t.selectable, t.note, t.language) for t in subs.tracks}
        check("F5-2 내장 PGS·VobSub는 고를 수 있음(변환 전), 내장 DVB는 회색 \"지원 안 함\" (D146, D161)",
              got.get("emb:2") == got.get("emb:3") == (True, "변환 전", "ko")
              and got.get("emb:5") == (False, "지원 안 함", "ko")
              and not subs.cast_tracks("u"), f"{got}")
        check("F5-11 영상 옆 .sup·.idx(+.sub)는 외부 그림 자막, 짝 .sub 없는 .idx는 \"읽기 실패\" (D149)",
              got.get("ext:movie.kor.sup") == (True, "변환 전", "ko")
              and got.get("ext:movie.eng.idx:0") == (True, "변환 전", "en")
              and got.get("ext:movie.idx") == (False, "읽기 실패", "und"), f"{got}")
        check("F5-10 모델 없는 언어(태국어) PGS는 회색 \"이 언어는 변환 못 함\" (D154)",
              got.get("emb:4") == (False, "이 언어는 변환 못 함", "tha"), f"{got}")
        check("언어 정보 없는 그림 자막은 고를 수 있고 화면 언어로 읽음 (D158)",
              got.get("ext:movie.sup") == (True, "변환 전", "und"), f"{got}")

        check("F5-10 외부 그림 자막의 3글자 언어: tha는 변환 못 함, ita는 이탈리아어, sdh(청각장애인용)는 언어 없음 (D154)",
              [got.get(f"ext:movie.{c}.sup") for c in ("tha", "ita", "sdh")]
              == [(False, "이 언어는 변환 못 함", "tha"), (True, "변환 전", "ita"), (True, "변환 전", "und")], f"{got}")
        codes = "nld ces ron slk isl msa eus nob nb dut cze nor".split()
        bad = [c for c in codes if not ocr_mod.can_read(c)]
        check("그림 자막 언어 코드: ISO 639-2 T·B 코드와 노르웨이어 nob 모두 읽을 수 있음 (D154)", not bad, f"못 읽음 {bad}")

        calls: list[str] = []
        saved = ocr_mod.convert
        ocr_mod.convert = lambda path, lang, _p=None, _i=0: calls.append(f"{path.name} {lang}") or [Cue(1.0, 2.0, "안녕")]
        sup = next(t for t in subs.tracks if t.key == "ext:movie.kor.sup")
        und = next(t for t in subs.tracks if t.key == "ext:movie.sup")
        cache_files = [subs_mod._cache_file(Path(tmp, n), k)
                       for n, k in (("movie.kor.sup", "ocr"), ("movie.sup", "ocr-zh"))]
        try:
            first = subs_mod.ocr_track(info, sup)
            again = subs_mod.ocr_track(info, sup)
            after = subs_mod.load_subtitles(info).find("ext:movie.kor.sup")
            saved_lang = subs_mod.language
            subs_mod.language = lambda: "zh_CN"
            try:
                subs_mod.ocr_track(info, und)
            finally:
                subs_mod.language = saved_lang
            other = subs_mod.load_subtitles(info).find("ext:movie.sup")
        finally:
            ocr_mod.convert = saved
            for cf in cache_files:
                cf.unlink(missing_ok=True)
        check("그림 자막 변환 결과는 캐시: 같은 트랙을 다시 고르면 다시 변환하지 않고, 다시 열면 바로 송출 가능 (D155)",
              calls[:1] == ["movie.kor.sup ko"] and first == again == [Cue(1.0, 2.0, "안녕")]
              and after is not None and after.supported and after.track_id > 0 and after.image,
              f"변환 {calls}, 다시 연 트랙 {after}")
        check("언어 정보 없는 그림 자막은 화면 언어 모델로 변환 (화면 简体中文 → zh) (D158)",
              calls[1:] == ["movie.sup zh"], f"{calls}")
        check("언어 정보 없는 그림 자막의 변환 결과는 화면 언어를 바꾸면 쓰지 않음 (D158)",
              other is not None and other.note == "변환 전", f"{other}")

    def t(key: str, lang: str, ext: bool = False, image: bool = False) -> SubtitleTrack:
        return SubtitleTrack(key, key, lang, not image, () if image else (Cue(0.0, 1.0, "a"),), external=ext,
                             image=image, note=subs_mod.OCR_TODO if image else "")
    order = [
        SubtitleSet([t("ext en", "en", ext=True), t("emb ko 그림", "ko", image=True), t("emb ko", "ko")]).auto_select("ko"),
        SubtitleSet([t("ext en", "en", ext=True), t("emb ko 그림", "ko", image=True)]).auto_select("ko"),
        SubtitleSet([t("ext ko 그림", "ko", ext=True, image=True), t("emb ko", "ko")]).auto_select("ko"),
        SubtitleSet([t("ext en 그림", "en", ext=True, image=True), t("emb ko", "ko")]).auto_select("ja"),
        SubtitleSet([t("emb ru 그림", "ru", image=True)]).auto_select("ja"),
        SubtitleSet([t("ext ko 그림", "ko", ext=True, image=True), t("ext ko", "ko", ext=True)]).auto_select("ko"),
    ]
    keys = [x.key if x else None for x in order]
    check("F5-7 자동 선택: 외부 그 언어(텍스트 → 그림) → 내장 텍스트 그 언어 → 내장 그림 그 언어 → 첫 외부 → 끄기 (D148, D166)",
          keys == ["emb ko", "emb ko 그림", "ext ko 그림", "ext en 그림", None, "ext ko"], f"{keys}")


# ===================== 키프레임 목차 (F2-9, D098) =====================
def _keyframe_index_cases(check: Callable[[str, bool, str], None]) -> None:
    """ffmpeg로 키프레임 간격이 불규칙한 작은 MKV·MP4(B프레임 포함)와 목차 없는 MKV를 만들어,
    목차로 읽은 시각이 ffprobe로 파일 전체를 읽은 결과와 같은지 본다."""
    import core.keyframes as kf_mod
    with tempfile.TemporaryDirectory() as tmp:
        files = {"mkv": Path(tmp) / "kf.mkv", "mp4": Path(tmp) / "kf.mp4",
                 "live": Path(tmp) / "kf_live.mkv"}
        for name, path in files.items():
            cmd = [str(ffmpeg_path()), "-v", "error", "-y", "-f", "lavfi",
                   "-i", "testsrc=size=160x90:rate=24", "-t", "6", "-c:v", "libx264",
                   "-preset", "ultrafast", "-bf", "2", "-g", "1000", "-sc_threshold", "0",
                   "-force_key_frames", "0,1.5,2.7,4,5.2"]
            cmd += (["-live", "1"] if name == "live" else []) + [str(path)]
            subprocess.run(cmd, check=True, capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        got = {}
        for name, path in files.items():
            base = kf_mod._start_time(path)                       # pylint: disable=protected-access
            scan = kf_mod._scan_keyframes(path, base, 6.0, None)  # pylint: disable=protected-access
            idx = kf_mod.index_keyframes(path, base, 6.0)
            got[name] = (scan, idx)
        same = all(idx is not None and len(idx) == len(scan)
                   and all(abs(a - b) < 0.001 for a, b in zip(idx, scan))
                   for name, (scan, idx) in got.items() if name != "live")
        check("F2-9 MKV Cues·MP4 stss 목차로 읽은 키프레임 = 파일 전체를 읽은 결과 (B프레임·불규칙 간격)",
              same and len(got["mkv"][0]) == 5, f"{got}")
        check("F2-9 목차 없는 MKV(-live 1) → 목차 읽기 안 함(None) → 전체 읽기로 감",
              got["live"][1] is None and len(got["live"][0]) == 5, f"{got['live']}")
        kf_dir = cache_dir() / "keyframes"
        before = set(kf_dir.iterdir()) if kf_dir.exists() else set()
        for path in files.values():
            kf_mod.keyframes(path, 6.0)
        after = set(kf_dir.iterdir()) if kf_dir.exists() else set()
        check("F2-9 목차 읽기·전체 읽기 모두 키프레임 캐시 파일을 새로 남기지 않음 (D103)",
              after == before, f"새 파일 {len(after - before)}개")

        from core.proc import LoadCancelled

        def cancel(_pct: int) -> None:
            raise LoadCancelled()

        t0 = time.monotonic()
        try:
            kf_mod.keyframes(files["live"], 6.0, on_progress=cancel)
            raised = False
        except LoadCancelled:
            raised = True
        took = time.monotonic() - t0
        check("F2-10 전체 읽기 중 취소 → 취소 예외로 바로 빠짐",
              raised and took < 3, f"예외 {raised}, {took:.2f}초")

        import core.probe as probe_mod
        try:
            probe_mod.probe(files["mkv"], on_progress=cancel)
            raised = False
        except LoadCancelled:
            raised = True
        check("F2-10 정보 읽기(ffprobe) 중 취소 → 취소 예외로 빠짐 (D099)", raised, f"예외 {raised}")

        # 마지막 진행 알림 뒤(자막 추출 중) 취소 → 새 파일로 바꾸지 않음 (D099)
        ctrl = PlaybackController(_FakeCM(), _FakeServer(), None, CastCallbacks())
        ctrl.load(PlaylistItem(files["mkv"]))
        flag = threading.Event()

        def report(_stage: str, _pct: int) -> None:
            if flag.is_set():
                raise LoadCancelled()

        real_subs = player_mod.load_subtitles
        player_mod.load_subtitles = lambda info, cb=None: (flag.set(), real_subs(info, cb))[1]
        try:
            ctrl.load(PlaylistItem(files["mp4"]), on_progress=report)
            raised = False
        except LoadCancelled:
            raised = True
        finally:
            player_mod.load_subtitles = real_subs
        kept = ctrl.info.path.name if ctrl.info else None
        check("F2-10 불러오기 마지막(자막 추출) 중 취소 → 취소 예외, 이전 파일 그대로",
              raised and kept == "kf.mkv", f"예외 {raised}, 파일 {kept}")

        import core.subtitles as subs_mod
        srt, withsub = Path(tmp) / "s.srt", Path(tmp) / "kf_sub.mkv"
        srt.write_text("1\n00:00:01,000 --> 00:00:02,000\nhello\n", encoding="utf-8")
        subprocess.run([str(ffmpeg_path()), "-v", "error", "-y", "-i", str(files["mkv"]),
                        "-i", str(srt), "-map", "0", "-map", "1", "-c", "copy", "-c:s", "srt",
                        str(withsub)], check=True, capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        info = probe_mod.probe(withsub)
        sub_dir = cache_dir() / "subtitles"
        before = set(sub_dir.iterdir()) if sub_dir.exists() else set()
        try:
            subs_mod.extract_embedded(info, list(info.subtitles), on_progress=cancel)
            raised = False
        except LoadCancelled:
            raised = True
        after = set(sub_dir.iterdir()) if sub_dir.exists() else set()
        check("F2-10 자막 추출 중 취소 → 취소 예외, 자막 캐시 파일 없음 (D099)",
              raised and after == before, f"예외 {raised}, 새 파일 {len(after - before)}개")

        real_run, runs = subs_mod._run_with_progress, []   # pylint: disable=protected-access

        def overlap(cmd, *args):
            real_run(cmd, *args)
            runs.append(cmd)
            if len(runs) == 1:                 # 첫 추출이 끝나기 전에 같은 파일을 또 추출
                again = threading.Thread(target=subs_mod.extract_embedded, args=(info, list(info.subtitles)))
                again.start()
                again.join()
                subs_mod._cache_file(withsub).unlink(missing_ok=True)   # pylint: disable=protected-access

        subs_mod._run_with_progress = overlap  # pylint: disable=protected-access
        try:
            cues = subs_mod.extract_embedded(info, list(info.subtitles))
        finally:
            subs_mod._run_with_progress = real_run   # pylint: disable=protected-access
            subs_mod._cache_file(withsub).unlink(missing_ok=True)   # pylint: disable=protected-access
        check("같은 파일의 자막 추출이 겹쳐도 서로의 임시 파일을 지우지 않음",
              len(runs) == 2 and [len(c) for c in cues.values()] == [1], f"{len(runs)}번 추출, {cues}")


# ===================== 내장 자막 뒤에서 추출 (F2-12~14, F5-7, D107~D112) =====================
def _bg_subs_cases(check: Callable[[str, bool, str], None]) -> None:
    """가짜로 늦춘 추출로 재생 먼저 → 끝나면 자동 선택될 때만 다시 불러오기, 정지하면 중단."""
    import core.subtitles as subs_mod
    from core.proc import LoadCancelled
    with tempfile.TemporaryDirectory() as tmp:
        srt = Path(tmp) / "s.srt"
        srt.write_text("1\n00:00:01,000 --> 00:00:02,000\nhello\n", encoding="utf-8")
        files = {}
        for lang in ("kor", "eng"):
            files[lang] = Path(tmp) / f"bg_{lang}.mkv"
            subprocess.run([str(ffmpeg_path()), "-v", "error", "-y", "-f", "lavfi", "-i",
                            "testsrc=size=160x90:rate=24:duration=2", "-i", str(srt),
                            "-map", "0", "-map", "1", "-c:v", "libx264", "-preset", "ultrafast",
                            "-c:s", "srt", "-metadata:s:s:0", f"language={lang}", str(files[lang])],
                           check=True, capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        gate, seen, why = threading.Event(), [], []

        def slow(info, streams, on_progress=None):
            try:
                while not gate.wait(0.02):
                    if on_progress:
                        on_progress(50)
            except LoadCancelled:
                seen.append("취소")
                raise
            return {s.index: [Cue(1.0, 2.0, "hello")] for s in streams}

        saved = (player_mod.extract_embedded, player_mod.cached_embedded, player_mod.SUB_WAIT)
        player_mod.extract_embedded, player_mod.cached_embedded = slow, lambda _i, _s: None
        player_mod.SUB_WAIT = 0.3
        try:
            def run(lang: str, release: bool, wait_first: bool = False, loading: bool = False):
                gate.clear()
                seen.clear()
                if wait_first:
                    gate.set()
                cm = _FakeCM()
                cm.loading = loading
                why.clear()
                ctrl = PlaybackController(cm, _FakeServer(), None, CastCallbacks(on_reload=why.append))
                ctrl.load(PlaylistItem(files[lang]))
                pending = [t.note for t in ctrl.subs.tracks] if ctrl.subs else []
                ctrl.play(0.0)
                cm.pos = 12.0
                if release:
                    gate.set()
                    _until(lambda: len(cm.loads) > 1 or not ctrl._sub_job, 3.0)  # pylint: disable=protected-access
                    time.sleep(0.1)
                return cm, ctrl, pending

            def tracks(req) -> int:
                return len((req.media_info or {}).get("tracks", []))

            cm, ctrl, pending = run("kor", release=True)
            first, last = cm.loads[0], cm.loads[-1]
            check("F2-12 추출이 3초를 넘음 → 내장 자막 없이 재생 먼저, 목록은 \"추출 중\"",
                  tracks(first) == 0 and pending == ["추출 중"], f"첫 요청 트랙 {tracks(first)}, {pending}")
            check("F2-12 끝나면 자동 선택된 내장 한국어 → 그 위치에서 다시 불러오기 1회",
                  len(cm.loads) == 2 and tracks(last) == 1 and last.active_track == 1
                  and _start(last) == 12.0, _desc(cm))
            check("F9-18 뒤에서 추출한 자막을 붙이려 다시 불러오기 직전에 이유 알림 (D121)",
                  why == ["내장 자막을 적용하기 위해 영상을 다시 불러옵니다."], f"{why}")
            cm, ctrl, _ = run("kor", release=True, loading=True)
            n_loading = len(cm.loads)
            cm.loading = False
            on_status = ctrl._cb.on_media_status  # pylint: disable=protected-access
            assert on_status is not None         # PlaybackController가 감쌈
            on_status(PlaybackState("PLAYING", 12.0, None, None))
            check("F2-18 첫 재생 시작 전에 추출이 끝나면 다시 불러오기는 첫 재생(PLAYING) 뒤로 (D134, 겹친 LOAD는 TV가 실패)",
                  n_loading == 1 and len(cm.loads) == 2 and tracks(cm.loads[-1]) == 1
                  and why == ["내장 자막을 적용하기 위해 영상을 다시 불러옵니다."],
                  f"시작 전 요청 {n_loading}개, 시작 뒤 {_desc(cm)}, 알림 {why}")
            cm, ctrl, _ = run("eng", release=True)
            ok = ctrl.subs is not None and [t.supported for t in ctrl.subs.tracks] == [True]
            check("F2-12 자동 선택되지 않는 내장 영어(화면 한국어) → 목록만 채우고 다시 불러오지 않음",
                  len(cm.loads) == 1 and ok, f"{_desc(cm)}, 고를 수 있음 {ok}")
            cm, ctrl, _ = run("kor", release=False, wait_first=True)
            time.sleep(0.2)
            check("F2-13 3초 안에 끝남 → 자막을 넣은 재생 요청 1회, 다시 불러오기 없음",
                  len(cm.loads) == 1 and tracks(cm.loads[0]) == 1, _desc(cm))
            cm, ctrl, _ = run("kor", release=False)
            ctrl.mark_lost()
            time.sleep(0.1)
            alive = not seen
            ctrl.stop()
            _until(lambda: bool(seen), 2.0)
            notes = [t.note for t in ctrl.subs.tracks] if ctrl.subs else []
            check("F2-14 끊긴 동안은 추출 계속, 정지하면 추출 중단",
                  alive and seen == ["취소"] and notes == ["추출 중단"], f"끊김 중 계속 {alive}, {seen}, {notes}")
            n0 = len(cm.loads)
            ctrl.play(0.0)
            again = [t.note for t in ctrl.subs.tracks] if ctrl.subs else []
            gate.set()
            # 작업이 끝난 표시는 목록보다 먼저 바뀌므로 목록을 기다림
            _until(lambda: any(t.supported for t in ctrl.subs.tracks) if ctrl.subs else False, 3.0)
            done = [t.supported for t in ctrl.subs.tracks] if ctrl.subs else []
            check("F2-15 추출 중 정지 → 다시 재생하면 재생 요청 먼저, 추출 다시 시작 (D116)",
                  len(cm.loads) > n0 and again == ["추출 중"] and done == [True],
                  f"요청 {len(cm.loads) - n0}개, 재생 직후 {again}, 끝난 뒤 고를 수 있음 {done}")
            cm, ctrl, _ = run("eng", release=True)
            cm.drop(1234.0, False)
            ctrl.mark_lost()
            had = ctrl.lost_point is not None
            ctrl.load(PlaylistItem(files["kor"]))   # 끊김 기억이 남은 채 다른 파일
            gone = ctrl.lost_point is None
            rec = ctrl.recover()
            check("F6-6 끊김 기억이 남은 채 다른 파일을 열면 옛 위치를 쓰지 않음 (D058, D140)",
                  had and gone and not rec, f"기억 {had} → 연 뒤 {'지워짐' if gone else '남음'}, 복구 {rec}")
        finally:
            player_mod.extract_embedded, player_mod.cached_embedded, player_mod.SUB_WAIT = saved
            gate.set()

    def t(key, lang, ext):
        return SubtitleTrack(key, key, lang, True, external=ext)
    s = SubtitleSet([t("e-ko", "ko", False), t("e-en", "en", False)])
    s2 = SubtitleSet([t("x-ko", "ko", True), t("e-en", "en", False)])
    got = [getattr(s.auto_select("en"), "key", None), getattr(s.auto_select("ko"), "key", None),
           getattr(s2.auto_select("ru"), "key", None), getattr(s.auto_select("ru"), "key", None),
           subs_mod.norm_lang("rus")]
    check("F5-7 자동 선택은 화면 언어: en→영어, ko→한국어, ru 없음→첫 외부→끄기, rus→ru",
          got == ["e-en", "e-ko", "x-ko", None, "ru"], f"{got}")
    pcts = [subs_mod.progress_pct(22.0, 100.0, 50, 100), subs_mod.progress_pct(22.0, 100.0, 0, 100),
            subs_mod.progress_pct(22.0, 100.0, 90, 0)]
    check("F2-16 자막 추출 진행률은 읽은 양(바이트) 기준, 못 읽으면 자막 시각 (D115)",
          pcts == [50, 22, 22], f"{pcts}")
    from ui.tracks import language_name, subtitle_text
    names = [language_name(subs_mod.norm_lang(c)) for c in ("ita", "tha", "qaa", "", "und")]
    check("F9-11 언어 코드: 사전에 있는 3글자 코드는 이름, Qt도 모르는 코드는 대문자, 없으면 \"언어 정보 없음\" (D096, D113)",
          names == ["이탈리아어", "태국어", "QAA", "언어 정보 없음", "언어 정보 없음"], f"{names}")
    fl = [subs_mod._file_lang(Path("m.mkv"), Path(n))       # pylint: disable=protected-access
          for n in ("m.kor.sdh.srt", "m.sdh.srt", "m.en.srt")]
    check("F5 외부 자막 파일 이름의 모르는 3글자 조각은 언어로 보지 않음", fl == ["ko", "und", "en"], f"{fl}")
    txt = subtitle_text(SubtitleTrack("emb:2", "#1", "ko", False, note=subs_mod.PENDING,
                                      codec="subrip"), 42)
    check("F2-12 추출 중인 내장 자막 목록 글자에 진행률", txt.endswith("추출 중 42%"), txt)


def _until(cond: Callable[[], bool], sec: float) -> bool:
    end = time.monotonic() + sec
    while not cond() and time.monotonic() < end:
        time.sleep(0.02)
    return cond()


def _hold_subtitles(sec: float) -> None:
    """실험: 수신기가 응답을 오래 기다려 주는지 (뒤에서 추출한 자막을 끊김 없이 붙일 수 있는지).
    첫 자막 요청 시각 + sec까지 모든 자막 응답을 붙잡는다. 콘솔 시험 전용."""
    orig, lock, start = SubtitleSet.get, threading.Lock(), []

    def held(self: SubtitleSet, name: str):
        with lock:
            if not start:
                start.append(time.monotonic())
        wait = start[0] + sec - time.monotonic()
        if wait > 0:
            logging.getLogger("cast_test").info("자막 응답 지연 실험: %s %.0f초 붙잡음", name, wait)
            time.sleep(wait)
        logging.getLogger("cast_test").info("자막 응답 지연 실험: %s 보냄", name)
        return orig(self, name)

    SubtitleSet.get = held  # type: ignore[method-assign]


# ===================== 화면 언어 (F10, D079~D086) =====================
_HANGUL = re.compile(r"[가-힣]")
I18N_SOURCES = ("core", "ui", "main.py")
# 언어 이름·사전, 테마(QSS 주석만 한글)는 화면 글자가 아님
I18N_SKIP = ("core/i18n.py", "ui/theme.py")


def scan_i18n(root: Path) -> tuple[dict[str, str], list[str], list[str]]:
    """소스를 읽어 (tr·N_ 키 → 처음 나온 곳, 키가 문자열 상수가 아닌 호출,
    tr·N_·로그·assert·명령줄 help 밖 한글 문자열)."""
    keys: dict[str, str] = {}
    bad: list[str] = []
    loose: list[str] = []
    files = [p for s in I18N_SOURCES for p in ((root / s).rglob("*.py") if (root / s).is_dir()
                                                 else [root / s])
             if p.is_file() and p.parent.name != "lang"]
    for path in sorted(files):
        rel = path.relative_to(root).as_posix()
        if rel in I18N_SKIP:
            continue
        src = path.read_text(encoding="utf-8")
        tree = ast.parse(src)
        lines = src.splitlines()
        skip: set[int] = set()   # tr·로그 호출 안, 문서 문자열, assert 문구, help=
        for node in ast.walk(tree):
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
                skip.add(id(node.value))
            if isinstance(node, ast.Assert) and node.msg:
                skip.update(id(n) for n in ast.walk(node.msg))
            if isinstance(node, ast.keyword) and node.arg == "help":
                skip.update(id(n) for n in ast.walk(node.value))
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
            owner = f.value.id if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else ""
            if name in ("tr", "N_"):
                arg = node.args[0] if node.args else None
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    keys.setdefault(arg.value, f"{rel}:{node.lineno}")
                elif not isinstance(arg, (ast.Name, ast.Subscript, ast.Attribute)):
                    bad.append(f"{rel}:{node.lineno}")   # f-문자열·이어 붙이기: 키가 사전과 안 맞음
                # 변수 키(tr(st[0]) 등)는 N_로 표시한 상수에서 온다
            elif owner != "_LOGGER":
                continue
            skip.update(id(n) for n in ast.walk(node))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                    and id(node) not in skip and _HANGUL.search(node.value)
                    and "# 로그 전용" not in lines[node.lineno - 1]):   # 로그로만 가는 문장 (D081)
                loose.append(f"{rel}:{node.lineno} {node.value[:40]!r}")
    return keys, bad, loose


def _fields(text: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(text) if f is not None}


def _i18n_key_cases(check: Callable[[str, bool, str], None]) -> None:
    """F10-4: 코드의 tr 키가 사전마다 있고, 남는 키가 없고, {이름}이 같다."""
    from core import i18n
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "main.py").write_text(
            '"""문서 문자열."""\n'
            'a = tr("열기 {n}", n=1)\n'
            'b = i18n.tr(f"{a}개")\n'
            '_LOGGER.info("로그 %s", "한글 인수")\n'
            'c = "감싸지 않음"\n'
            'D = N_("상수")\n'
            'assert c, "단언 문구"\n'
            'ap.add_argument("-v", help="도움말")\n'
            'e = tr(D)\n'
            'why = "이유"   # 로그 전용\n', encoding="utf-8")
        got = scan_i18n(Path(tmp))
    check("검사기 자체: tr·N_ 키, f-문자열 키, 로그·문서 문자열·assert·help 제외, 감싸지 않은 한글",
          got == ({"열기 {n}": "main.py:2", "상수": "main.py:6"}, ["main.py:3"],
                  ["main.py:5 '감싸지 않음'"]), f"{got}")
    keys, bad, loose = scan_i18n(Path(__file__).resolve().parent.parent)
    check("F10-4 tr() 키는 문자열 상수나 N_ 상수", not bad, ", ".join(bad[:5]))
    for code, table in i18n._TABLES.items():   # pyright: ignore[reportPrivateUsage]  # 사전 목록은 시험만 봄
        # shortcut: 아직 비어 있는 사전(작업 5·7 전)은 빠진 키를 세기만 한다. 채우기 시작하면 엄격
        missing = [k for k in keys if k not in table] if table else []
        unused = [k for k in table if k not in keys]
        fmt = [k for k in keys if k in table and _fields(k) != _fields(table[k])]
        check(f"F10-4 사전 {code}: 빠진 키·남는 키·{{이름}} 불일치 없음",
              not (missing or unused or fmt),
              f"키 {len(keys)}개, 번역 {len(table)}개, 빠짐 {missing[:3]}, 남음 {unused[:3]}, "
              f"불일치 {fmt[:3]}")
    check("tr()·N_·로그 밖 한글 문자열 0개 (로그로만 가면 줄 끝에 '# 로그 전용')", not loose,
          ", ".join(loose[:5]))


def _i18n_cases(check: Callable[[str, bool, str], None]) -> None:
    import core.config as config_mod
    from core import i18n
    cases = {("ja-JP",): "ja", ("de-DE",): "en", ("zh-TW",): "en", ("zh-Hant-HK",): "en",
             ("zh-Hans-CN",): "zh_CN", ("zh-CN",): "zh_CN", ("ko-KR",): "ko", (): "en",
             ("de-DE", "es-ES"): "es"}
    got = {k: i18n.pick_language(list(k)) for k in cases}
    check("i18n pick_language: Windows 표시 언어 → 6개 중 하나, 없으면 en (번체는 en)",
          got == cases, f"{ {k: v for k, v in got.items() if cases[k] != v} }")
    saved = i18n.language()
    try:
        i18n.set_language("en")
        missing = i18n.tr("사전에 없는 문장 {n}", n=3)
        i18n.set_language("ko")
        ko = i18n.tr("{n}초", n=5)
    finally:
        i18n.set_language(saved)
    check("i18n tr: 사전에 없으면 키 그대로, {이름} 채움",
          missing == "사전에 없는 문장 3" and ko == "5초", f"{missing!r}, {ko!r}")
    check("i18n LANGUAGES: 6개, 자기 이름",
          list(i18n.LANGUAGES.items()) == [("en", "English"), ("ko", "한국어"),
                                           ("zh_CN", "简体中文"), ("ja", "日本語"),
                                           ("es", "Español"), ("ru", "Русский")],
          f"{i18n.LANGUAGES}")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "config.json"
        path.write_text('{"theme": "dark"}', encoding="utf-8")
        saved_path = config_mod.config_path
        config_mod.config_path = lambda: path
        try:
            cfg = AppConfig.load()
        finally:
            config_mod.config_path = saved_path
        text, got = '{"server_port": 9000, "last_folder": "영화"}', {}
        config_mod.config_path = lambda: path
        try:
            for name, raw in (("BOM", text.encode("utf-8-sig")), ("ANSI", text.encode("cp949")), ("목록", b"[]")):
                path.write_bytes(raw)
                try:
                    got[name] = AppConfig.load().server_port
                except Exception as err:  # pylint: disable=broad-except
                    got[name] = repr(err)
        finally:
            config_mod.config_path = saved_path
        ports = {}
        for port in (70000, "8765"):
            server = MediaServer(port=port, bind="127.0.0.1")  # pyright: ignore[reportArgumentType]  # 손으로 고친 설정
            try:
                server.start()
            except Exception as err:  # pylint: disable=broad-except
                ports[port] = type(err).__name__
        sub = Path(tmp) / "broken.srt"
        line = "1\n00:00:01,000 --> 00:00:02,000\n안녕하세요, 집에 갑시다.\n\n" * 40
        sub.write_bytes(line.encode("utf-8") + b"\xec\x95\n")
        utf8 = read_text(sub)
        sub.write_bytes(line.encode("cp949"))
        cp949 = read_text(sub)
        spanish = "1\n00:00:01,000 --> 00:00:02,000\nEstamos aquí para ver la casa.\n\n" * 40
        sub.write_bytes(spanish.encode("latin-1"))   # 거의 ASCII라 UTF-8로 읽어도 깨진 글자가 적음
        latin = read_text(sub)
    check("config: language 없는 파일 → \"system\"", cfg.language == "system", cfg.language)
    check("config: 메모장 등으로 고친 파일(BOM)은 읽고, 못 읽는 인코딩·내용은 기본값으로 켜짐",
          got == {"BOM": 9000, "ANSI": 8765, "목록": 8765}, f"{got}")
    check("config: 쓸 수 없는 server_port → 포트 안내(RuntimeError)로 끝남",
          ports == {70000: "RuntimeError", "8765": "RuntimeError"}, f"{ports}")
    check("F5-5 UTF-8 자막에 깨진 바이트가 있어도 나머지 글자는 그대로, CP949·Latin-1은 전처럼 읽음",
          utf8.startswith(line) and cp949 == line and latin == spanish,
          f"{utf8[:50]!r}, {cp949[:50]!r}, {latin[:60]!r}")
    _i18n_key_cases(check)


def selftest() -> int:
    global _WIDTHS  # pylint: disable=global-statement
    if sys.platform == "win32":
        _WIDTHS = _start_widths()
    oks: list[bool] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        oks.append(bool(ok))
        print(f"  [{'통과' if ok else '실패'}] {name}" + (f" — {detail}" if detail else ""))

    saved = (player_mod.local_ip_for, player_mod.make_plan)
    player_mod.local_ip_for = lambda _host: "10.0.0.2"
    player_mod.make_plan = lambda _info, order: _fake_plan(order or 0)
    # Qt 신호 처리·뒤 스레드의 예외는 출력만 되고 시험을 실패시키지 않으므로 모아서 마지막에 판정
    stray: list[str] = []
    hooks = (sys.excepthook, threading.excepthook)

    def on_stray(kind: type[BaseException], err: BaseException | None, tb) -> None:
        stray.append(f"{kind.__name__}: {err}")
        hooks[0](kind, err if err is not None else kind(), tb)

    sys.excepthook = on_stray
    threading.excepthook = lambda a: (stray.append(f"{a.exc_type.__name__}: {a.exc_value} "
                                                   f"(스레드 {a.thread.name if a.thread else '?'})"),
                                      hooks[1](a))
    try:
        print("[자가검사] player.py — 끊김·복구 순서")
        for name, fn in _PLAYER_CASES:
            try:
                ok, detail = fn()
            except Exception as err:  # pylint: disable=broad-except
                ok, detail = False, f"예외: {err!r}"
            check(name, ok, detail)
        print("[자가검사] cast_manager.py — 세션 판정·끊긴 위치 기록")
        _manager_cases(check)
        print("[자가검사] cast_manager.py — 마지막 IP로 다시 연결 (120초, D137)")
        _reconnect_cases(check)
        _keep_lost_cases(check)
        print("[자가검사] --count-buffering — 버퍼링 횟수 판정 (D050)")
        _buffering_cases(check)
        print("[자가검사] paths.py — ffmpeg·ffprobe 찾기 (bin → PATH)")
        _paths_cases(check)
        print("[자가검사] cast_manager.py — 소켓 동시 쓰기 막기 (O111)")
        _socket_lock_cases(check)
        print("[자가검사] planner.py·subtitles.py — 4K fps 절반, 자막 스타일 (D069)")
        _plan_style_cases(check)
        print("[자가검사] main.py — GUI 로그 기록 옵션 (D070)")
        _log_cases(check)
        print("[자가검사] keyframes.py — 키프레임 목차 읽기 (F2-9)")
        try:
            _keyframe_index_cases(check)
        except Exception as err:  # pylint: disable=broad-except
            check("F2-9 키프레임 목차", False, f"예외: {err!r}")
        print("[자가검사] player.py — 내장 자막 뒤에서 추출 (F2-12~14, F5-7)")
        try:
            _bg_subs_cases(check)
        except Exception as err:  # pylint: disable=broad-except
            check("F2-12 뒤에서 자막 추출", False, f"예외: {err!r}")
        print("[자가검사] i18n.py — 화면 언어 (F10)")
        try:
            _i18n_cases(check)
        except Exception as err:  # pylint: disable=broad-except
            check("i18n", False, f"예외: {err!r}")
        print("[자가검사] main_window.py — 화면 없는 창 + 가짜 TV (D071)")
        _gui_cases(check)
        check("시험 중 처리되지 않은 예외(Qt 신호 처리·뒤 스레드) 없음", not stray, f"{stray[:3]}")
    finally:
        player_mod.local_ip_for, player_mod.make_plan = saved
        sys.excepthook, threading.excepthook = hooks
    print(f"[자가검사] {len(oks)}개 중 {sum(oks)}개 통과")
    return 0 if all(oks) else 1


# ===================== 버퍼링 판정 (D050) =====================
BUFFER_EVENT = "재생 상태: PLAYING → BUFFERING"
BUFFER_GRACE = 10.0     # 이 조작들 뒤 이 시간(초) 안의 버퍼링은 세지 않음
BUFFER_TRIGGERS = ("재생:", "탐색:", "위치 점프:", "음성 변경:", "자막 싱크 반영:")


def count_buffering_lines(lines) -> tuple[list[tuple[str, str]], list[tuple[str, str]], float]:
    """GUI 로그 줄 → (센 것 [(시각, 줄)], 뺀 것 [(시각, 조작)], 첫 줄~끝 줄 초)."""
    counted: list[tuple[str, str]] = []
    excluded: list[tuple[str, str]] = []
    first = last = None
    op: tuple[datetime, str] | None = None
    for line in lines:
        try:
            t = datetime.strptime(line[:23], "%Y-%m-%d %H:%M:%S,%f")
        except ValueError:
            continue                          # 여러 줄 traceback 등
        first, last = first or t, t
        msg = line.split(": ", 1)[1] if ": " in line[24:] else ""
        trig = next((p for p in BUFFER_TRIGGERS if msg.startswith(p)), None)
        if trig:
            op = (t, trig)
        elif msg.startswith(BUFFER_EVENT):
            if op and (t - op[0]).total_seconds() <= BUFFER_GRACE:
                excluded.append((line[:23], op[1]))
            else:
                counted.append((line[:23], msg))
    span = (last - first).total_seconds() if first and last else 0.0
    return counted, excluded, span


def gui_log_paths(logs: Path) -> list[str]:
    """회전된 GUI 로그를 오래된 것부터 (castplayer.3.log … castplayer.log)."""
    return [str(p) for p in (logs / f"castplayer.{n}.log" for n in (3, 2, 1))
            if p.is_file()] + [str(logs / "castplayer.log")]


def count_buffering(paths: list[str]) -> int:
    if not paths:
        paths = gui_log_paths(app_dir() / "logs")
    lines: list[str] = []
    for p in paths:
        lines += Path(p).read_text(encoding="utf-8", errors="replace").splitlines()
    counted, excluded, span = count_buffering_lines(lines)
    print("로그:", ", ".join(Path(p).name for p in paths))
    print(f"구간: {span / 60:.1f}분")
    for t, why in excluded:
        print(f"  뺌  {t}  ({why} 뒤 {BUFFER_GRACE:.0f}초 안)")
    for t, msg in counted:
        print(f"  셈  {t}  {msg}")
    print(f"버퍼링 {len(counted)}회 (뺀 것 {len(excluded)}회)")
    return 0


# ===================== 실제 화면 캡처 (F11-2, D171) =====================
def make_captures(out: Path) -> int:
    """실제 플랫폼에서 본 창(파일 없음 | 조작 가능)과 도움말 8개 주제를 6개 언어·라이트·다크로 찍는다.
    macOS는 도움말 메뉴 등록(Shift+Cmd+/)도 확인하고, 못 하면 1을 돌려준다."""
    from PySide6.QtGui import QPainter, QPixmap
    from PySide6.QtWidgets import QPushButton
    from core.i18n import LANGUAGES, tr
    from ui import macos
    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)
    out.mkdir(parents=True, exist_ok=True)
    ok = True

    def sheet(shots: list[Any], name: str) -> None:
        w, h = max(s.width() for s in shots), max(s.height() for s in shots)
        pm = QPixmap(w * 2, h * -(-len(shots) // 2))
        pm.fill("#888888")
        p = QPainter(pm)
        for i, s in enumerate(shots):
            s.setDevicePixelRatio(1)
            p.drawPixmap(i % 2 * w, i // 2 * h, s)
        p.end()
        pm.save(str(out / name))

    for mode in ("light", "dark"):
        theme.apply_theme(app, mode)
        w, cm, _ctrl, bridge = _gui()
        _connect(w, cm, bridge)
        for lang in LANGUAGES:
            w._set_language(lang)                           # pylint: disable=protected-access
            w._update_ui()                                  # pylint: disable=protected-access
            QTest.qWait(200)
            shots = [w.grab()]
            for b in w.findChildren(QPushButton):
                b.setEnabled(True)
            shots.append(w.grab())
            sheet(shots, f"main-{lang}-{mode}.png")
            if sys.platform == "darwin":
                got = macos.register_help_menu(tr("도움말"))
                ok = ok and got
                print(f"도움말 메뉴 등록 {lang}: {'예' if got else '아니요'}")
            w.acts.help.trigger()
            d = w._help                                     # pylint: disable=protected-access
            shots = []
            for i in range(d.topics.count()):
                d.topics.setCurrentRow(i)
                QTest.qWait(30)
                shots.append(d.grab())
            sheet(shots, f"help-{lang}-{mode}.png")
            if sys.platform == "darwin":                    # 메뉴 막대는 창 밖이라 화면째로
                subprocess.run(["screencapture", "-x", str(out / f"screen-{lang}-{mode}.png")], check=False)
            d.close()
        _close(w)
    print(f"캡처 {len(list(out.glob('*.png')))}개: {out}")
    return 0 if ok else 1


# ===================== 실행 =====================
# ===================== README 이미지 (D083, D089) =====================
GIF_MAX = 2_000_000   # GIF 하나당. README가 빨리 열리도록 (D089, D125)
SCENE_SEC = 1.25      # 장면 하나를 보여 주는 시간
RESIZE_STEPS, RESIZE_SEC = 6, 0.06   # 창 높이가 바뀌는 사이 장면 수(-1)와 장 당 시간 (D131)
GIF_MARGIN = 24       # 창 둘레 바탕 여백·그림자 (D131)
GIF_VERSION = 5       # 그림을 바꾸면 올림: 같은 이름이면 GitHub 이미지 캐시가 옛 그림을 보여 줌 (D130)


def make_shots(out: Path) -> int:
    """가짜 TV를 붙인 실제 창을 찍어 demo-light-en-vN.gif·demo-dark-ko-vN.gif를 만든다 (D125, D129, D131).
    이름에 언어와 GIF_VERSION을 넣음: 이름이 같으면 GitHub 이미지 캐시가 옛 그림을 계속 보여 줌 (D130).
    화면 없는 Qt는 글꼴이 없어 글자가 □로 나오므로 Windows 플랫폼에서 창을 잠깐 띄워 활성화하고 찍는다."""
    from PySide6.QtCore import Qt
    from core import i18n
    from core.i18n import N_, tr
    from ui.widgets import fmt_time
    app = QApplication.instance() or QApplication([])
    out.mkdir(parents=True, exist_ok=True)
    i18n.set_language("en")
    player_mod.local_ip_for = lambda _host: "192.0.2.2"   # 로그에 실제 PC 주소를 남기지 않음
    # 예시값만 (D041): 문서용 IP 192.0.2.x
    dev = DeviceInfo(uuid=uuid4(), name="Living Room TV", model="Chromecast", host="192.0.2.10")
    v = VideoStream(0, "hevc", "Main 10", 150, 3840, 2160, "yuv420p10le", Fraction(24), "hev1")
    audio = (AudioStream(1, 0, "eac3", 6, "en", "", True), AudioStream(2, 1, "aac", 2, "ko", "", False))
    info = MediaInfo(Path("Sample Movie (2024).mkv"), "matroska,webm", 7080.0, v, audio, ())
    cue = tuple(Cue(i * 5.0, i * 5.0 + 2, "x") for i in range(1342))   # 영화 한 편쯤
    subs = SubtitleSet([
        SubtitleTrack("ext:a", "Sample Movie (2024).en.srt", "en", True, cue, track_id=1, external=True),
        SubtitleTrack("ext:b", "Sample Movie (2024).ko.srt", "ko", True, cue, track_id=2, external=True)])
    # 썸네일: 페르메이르 "진주 귀걸이를 한 소녀" (퍼블릭 도메인, D106)
    thumb = (out / "thumb-sample.jpg").read_bytes()

    def window(mode: str) -> tuple[Any, _GuiCM, PlaybackController, CastBridge]:
        theme.apply_theme(app, mode)
        cm, bridge = _GuiCM(), CastBridge()
        cm.device = dev
        _cm, ctrl, _ = _fresh(cm, bridge.callbacks)     # 재생 중 상태 (가짜 TV)
        ctrl.info = None
        cfg = AppConfig(auto_connect=False)
        cfg.save = lambda: None
        w = mw_mod.MainWindow(cfg, cm, ctrl, bridge, set_log=lambda _on: None, log_error=None)
        w.resize(680, 0)
        w.show()                    # 화면에 띄워 활성화: 비활성 창은 라이트 메뉴바 글자가 흐림 (T28)
        w.activateWindow()
        w.raise_()
        until = time.monotonic() + 0.8
        while time.monotonic() < until and not w.isActiveWindow():
            app.processEvents()
        cm.device = None
        bridge.devices_changed.emit([dev])
        return w, cm, ctrl, bridge

    def playing(w: Any, cm: _GuiCM, ctrl: PlaybackController, pos: float) -> None:
        ctrl.info, ctrl.subs = info, subs
        ctrl.plan = planner_mod.make_plan(info, 0)
        w.line2.setCurrentWidget(w.plan_label)
        w.seek.set_duration(info.duration)
        w.dur_label.setText(fmt_time(info.duration))
        w._fill_tracks()                    # pylint: disable=protected-access
        w._show_plan()                      # pylint: disable=protected-access
        w._state = "PLAYING"                # pylint: disable=protected-access
        cm.pos = pos
        w.seek.set_position(pos)
        w.pos_label.setText(fmt_time(pos))
        w._update_ui()                      # pylint: disable=protected-access
        w._show_thumb(thumb)                # pylint: disable=protected-access

    from PySide6.QtGui import QColor, QImage, QPainter
    small, tall = 0, 260        # 창 높이 = 최소 + 이 값. 작으면 썸네일 옆, 크면 위아래 (D124)

    def gif(mode: str, backdrop: str, lang: str) -> Path | None:
        """한 테마·언어의 장면을 찍어 GIF로 묶는다. 실패하면 None."""
        i18n.set_language(lang)
        shots: list[tuple[Any, float]] = []   # (QPixmap, 보여 줄 초). 끝에 같은 크기 바탕에 얹음

        def snap(w: Any, extra: float, repeat: int = 1, sec: float = SCENE_SEC) -> None:
            app.processEvents()
            w.resize(680, w.minimumSizeHint().height() + int(extra))
            app.processEvents()
            shots.append((w.grab(), sec * repeat))

        def grow(w: Any, a: int, b: int) -> None:
            """창 높이가 a → b로 바뀌는 사이 장면 (빈 바탕이 창이 커질 자리로 보이게, D131)."""
            for k in range(1, RESIZE_STEPS):
                snap(w, a + (b - a) * k / RESIZE_STEPS, sec=RESIZE_SEC)

        w, cm, ctrl, bridge = window(mode)
        snap(w, small)                                              # 미연결
        cm.device = dev                                             # 연결된 기기 → 버튼 "Disconnect"
        bridge.connected.emit(dev)
        snap(w, small)                                              # 연결됨, 파일 없음
        w._set_title(info.path.name)                                # pylint: disable=protected-access
        w._on_progress(N_("키프레임 분석"), 40)                      # pylint: disable=protected-access
        w._update_ui()                                              # pylint: disable=protected-access
        snap(w, small)                                              # 불러오는 중
        playing(w, cm, ctrl, 754.0)
        w._msg(tr("재생 요청을 보냈습니다."))                         # pylint: disable=protected-access
        snap(w, small, 2)                                           # 재생 중 (썸네일 왼쪽)
        playing(w, cm, ctrl, 764.0)
        snap(w, small)                                              # +10초
        w.statusBar().clearMessage()
        grow(w, small, tall)
        snap(w, tall, 2)                                            # 창을 키움 (썸네일 아래)
        w.audio_combo.setCurrentIndex(1)
        w.sub_combo.setCurrentIndex(2)
        w._msg(tr("음성 트랙을 바꿨습니다."))                         # pylint: disable=protected-access
        snap(w, tall, 3)                                            # 음성·자막 바꿈
        grow(w, tall, small)                                        # 처음 장면(낮은 창)으로 이어지게
        _close(w)

        # 창을 GitHub 바탕색 위에 여백·그림자와 함께 얹음 → 낮은 창 아래 빈 곳이 바탕으로 보임 (D131)
        frames: list[Path] = []
        m = GIF_MARGIN
        width = max(p.width() for p, _ in shots) + 2 * m
        height = max(p.height() for p, _ in shots) + 2 * m
        shade = QColor(0, 0, 0)
        for p, _sec in shots:
            img = QImage(width, height, QImage.Format.Format_RGB32)
            img.fill(QColor(backdrop))
            painter = QPainter(img)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            for i in range(m // 2, 0, -2):                        # 바깥으로 갈수록 옅은 그림자
                shade.setAlpha(max(2, 22 - i))
                painter.setBrush(shade)
                painter.drawRoundedRect(m - i, m - i + 3, p.width() + 2 * i, p.height() + 2 * i, 8 + i, 8 + i)
            painter.drawPixmap(m, m, p)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QColor(128, 128, 128, 90))             # 창 테두리 (어두운 바탕에서도 구분)
            painter.drawRect(m, m, p.width() - 1, p.height() - 1)
            painter.end()
            frames.append(out / f"_frame{len(frames):02d}.png")
            img.save(str(frames[-1]))
        listing = out / "_frames.txt"                              # 장면마다 보여 줄 시간이 달라 concat 목록으로
        lines = [f"file '{f.name}'\nduration {sec:.2f}" for f, (_p, sec) in zip(frames, shots)]
        listing.write_text("\n".join(lines + [f"file '{frames[-1].name}'"]) + "\n", encoding="utf-8")
        path = out / f"demo-{mode}-{lang}-v{GIF_VERSION}.gif"
        cmd = [str(ffmpeg_path()), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
               "-i", str(listing),
               "-vf", "split[a][b];[a]palettegen=max_colors=256[p];[b][p]paletteuse=dither=sierra2_4a",
               "-loop", "0", str(path)]
        r = subprocess.run(cmd, capture_output=True, text=True, check=False)
        for f in [*frames, listing]:
            f.unlink()
        if r.returncode != 0:
            print("ffmpeg 실패:", r.stderr.strip())
            return None
        return path

    ok = True
    for mode, backdrop, lang in (("light", "#ffffff", "en"), ("dark", "#0d1117", "ko")):
        path = gif(mode, backdrop, lang)
        if path is None:
            ok = False
            continue
        size = path.stat().st_size
        ok = ok and size <= GIF_MAX
        print(f"{path} {size / 1e6:.2f}MB (기준 {GIF_MAX / 1e6:.0f}MB 이하: {'예' if size <= GIF_MAX else '아니요'})")
    theme.apply_theme(app, "dark")
    return 0 if ok else 1


def main() -> int:   # 인자 해석·로그 준비만 하고 본 실행은 run()
    # 3.13은 파이프로 받을 때 cp949로 내보내 '—' 등에서 멈춤 (3.15는 UTF-8 모드 기본). 훅은 UTF-8로 읽음 (D152)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")   # type: ignore[union-attr]
    ap = argparse.ArgumentParser()
    ap.add_argument("file", nargs="?")
    ap.add_argument("--host", action="append", default=[], help="크롬캐스트 IP(반복 가능)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--audio", type=int, help="음성 트랙 번호(1부터)")
    ap.add_argument("--sub", type=int, help="자막 번호(1부터, 0=끄기). 없으면 자동 선택")
    ap.add_argument("--start", type=float, default=0.0, help="시작 위치(초)")
    ap.add_argument("--selftest", action="store_true", help="TV 없이 끊김·복구 자가검사")
    ap.add_argument("--droptest", action="store_true", help="실기기 연결 끊김 시험 (3장면 자동)")
    ap.add_argument("--holdsub", type=float, metavar="초",
                    help="실험: TV의 첫 자막 요청부터 이 시간 동안 자막 응답을 붙잡음 (뒤에서 추출 흉내)")
    ap.add_argument("--shots", action="store_true",
                    help="README 작동 장면 GIF(다크·라이트)를 docs/images/에 만듦 (D125)")
    ap.add_argument("--capture", metavar="폴더", help="실제 화면으로 본 창·도움말 창을 6개 언어·두 테마로 캡처 (F11-2)")
    ap.add_argument("--count-buffering", nargs="*", metavar="로그",
                    help="GUI 로그에서 PLAYING→BUFFERING 횟수 판정 (D050). "
                         "생략 시 logs/castplayer*.log")
    ap.add_argument("--log", nargs="?", const="", metavar="파일",
                    help="화면 출력·로그·입력 명령을 UTF-8 파일에도 기록 (이어 쓰기). "
                         "파일 생략 시 logs/cast_test_날짜_시각.log, "
                         "확장자 생략 시 .log")
    ap.add_argument("-v", "--verbose", action="count", default=0,
                    help="-v=DEBUG(압축)  -vv=DEBUG 원본 전부")
    args = ap.parse_args()

    sink = open_log(args.log) if args.log is not None else None
    setup_logging(args.verbose, args.selftest, sink)    # 화면 핸들러가 원래 stderr를 잡은 뒤에
    if sink:
        sys.stdout = _Tee(sys.stdout, sink)             # type: ignore[assignment]
        sys.stderr = _Tee(sys.stderr, sink)             # traceback도 파일로
        print("로그 파일:", sink.path)
    code: int | str = "예외"
    try:
        code = run(args, ap)
        return code
    finally:
        if sink:
            sys.stdout.flush()
            sink.raw(f"===== 종료 {datetime.now():%Y-%m-%d %H:%M:%S} (코드 {code}) =====")


def run(args: argparse.Namespace, ap: argparse.ArgumentParser) -> int:
    if args.selftest:
        return selftest()
    if args.count_buffering is not None:
        return count_buffering(args.count_buffering)
    if args.shots:
        return make_shots(app_dir() / "docs" / "images")
    if args.capture:
        return make_captures(Path(args.capture))
    if not args.file:
        ap.error("파일을 지정하세요 (또는 --selftest)")

    for p in (ffmpeg_path(), ffprobe_path()):
        if not p.is_file():
            print("파일 없음:", p)
            return 2
    path = clean_path(args.file).resolve()
    if not path.is_file():
        print("파일이 없습니다:", path)
        return 2

    detector = EncoderDetector(ffmpeg_path())
    detector.start()

    found, connected = threading.Event(), threading.Event()
    mon, ui = Monitor(), UiQueue()
    flags = {"lost": False, "closing": False}
    ctrl: PlaybackController | None = None

    def on_status(s) -> None:
        dur = f"{s.duration:.3f}" if s.duration else "?"
        print(f"[상태] {s.player_state} {s.position:.1f}/{dur} {s.idle_reason or ''}")
        mon.add("state", s.player_state)

    def on_connected(d) -> None:
        print(f"[연결] {d.name} ({d.host})")
        connected.set()
        if flags["lost"]:                 # GUI _on_connected: 끊긴 기기에 다시 연결됨
            flags["lost"] = False
            mon.add("reconnected")
            assert ctrl is not None
            ui.post(ctrl.recover)

    def on_lost(d) -> None:
        print(f"[연결 끊김] {d.name} — pychromecast가 다시 연결을 시도합니다")
        flags["lost"] = True
        mon.add("lost")

        def job() -> None:                # GUI _on_lost
            assert ctrl is not None
            ctrl.mark_lost()
            mon.add("marked")
            hook, mon.lost_hook = mon.lost_hook, None
            if hook:
                hook()
        ui.post(job)

    def on_disconnected() -> None:
        print("[연결 해제]")
        if flags["lost"] and not flags["closing"]:
            print("[재연결 포기] 송출을 정리합니다 (GUI는 30초 동안 다시 찾아 이어 갑니다)")
            assert ctrl is not None
            ui.post(ctrl.shutdown)

    def on_load_failed(c, n) -> None:
        print(f"[로드 실패] {c} {n}")
        mon.add("load_failed", f"{c} {n}")

    def on_error(m) -> None:
        print("[오류]", m)
        mon.add("error", m)

    cb = CastCallbacks(
        on_devices_changed=lambda d: found.set() if d else None,
        on_connected=on_connected,
        on_connection_failed=lambda m: print("[연결 실패]", m),
        on_disconnected=on_disconnected,
        on_volume=lambda v, m: print(f"[볼륨] {v:.2f}{' (음소거)' if m else ''}"),
        on_media_status=on_status,
        on_finished=lambda: print("[재생 완료]"),
        on_load_failed=on_load_failed,
        on_app_closed=lambda: print("[수신 앱 종료됨]"),
        on_error=on_error,
        on_connection_lost=on_lost,
    )

    cfg = AppConfig.load()   # 자막 크기만 사용
    server = MediaServer(port=args.port)
    server.start()
    cm = CastManager(cb, known_hosts=args.host)
    ctrl = PlaybackController(cm, server, detector, cb, subtitle_scale=cfg.subtitle_scale)
    instrument(cm, mon)
    if args.holdsub:
        _hold_subtitles(args.holdsub)
    try:
        audio = args.audio - 1 if args.audio else None
        info = ctrl.load(PlaylistItem(path, audio_stream=audio), on_progress=progress)
        if args.sub is not None:
            try:
                ctrl.select_subtitle(args.sub)
            except PlanError as err:
                print("[자막 선택 실패]", err)
        print_info(info)
        print_subs(ctrl)
        if audio is None and len(info.audio) > 1 and not args.droptest:
            sel = ask("음성 트랙 번호 [기본]: ").strip()
            if sel:
                ctrl.set_audio(int(sel) - 1, on_progress=progress)
        print_plan(ctrl)

        cm.start_discovery()
        print("기기 검색 중... (최대 10초)")
        found.wait(10)
        time.sleep(1.0)  # 다른 기기도 잡히도록 잠시 대기
        devs = cm.devices()
        if not devs:
            print("기기를 찾지 못했습니다. --host <IP> 로 지정해 보세요.")
            return 1
        for i, d in enumerate(devs):
            print(f"  [{i}] {d.name} ({d.model}, {d.host})")
        idx = int(ask("기기 번호 [0]: ") or 0) if len(devs) > 1 else 0
        cm.connect(devs[idx].uuid)
        if not connected.wait(20):
            print("연결 시간 초과")
            return 1

        ctrl.play(args.start)
        if args.droptest:
            print("[끊김 시험] 3장면을 자동으로 진행합니다 (약 3~5분). 화면을 지켜보실 필요는 없습니다.")
            return 0 if droptest(cm, ctrl, mon) else 1

        print(HELP)
        while True:
            cmd, arg = parse_cmd(ask("> "))
            if cmd is None:
                continue
            try:
                if cmd == "p":
                    cm.pause()
                elif cmd == "r":
                    cm.resume()
                elif cmd == "s":
                    ctrl.stop()
                elif cmd == "o":
                    ctrl.play(0.0)
                elif cmd == "g" and arg:
                    ctrl.seek(float(arg))
                elif cmd == "a" and arg:
                    ctrl.set_audio(int(arg) - 1, on_progress=progress)
                    print_plan(ctrl)
                elif cmd == "t":
                    print_info(info)
                    print_subs(ctrl)
                elif cmd == "c" and arg:
                    t = ctrl.select_subtitle(int(arg))
                    print("[자막]", t.display if t else "끔")
                elif cmd == "y" and arg:
                    d = ctrl.adjust_subtitle_delay(float(arg))
                    print(f"[자막 싱크] {d:+.2f}초 (+는 늦춤)")
                elif cmd == "z" and arg:
                    print(f"[자막 크기] {ctrl.set_subtitle_scale(float(arg)):.2f}")
                elif cmd == "v" and arg:
                    cm.set_volume(float(arg))
                elif cmd == "m" and arg in ("on", "off"):
                    cm.set_muted(arg == "on")
                elif cmd == "i":
                    print(f"위치: {cm.position():.1f}초")
                elif cmd == "x":
                    err = drop_connection(cm)
                    print("[끊김 시험]", err or "연결을 끊었습니다. pychromecast가 다시 연결합니다.")
                elif cmd == "q":
                    break
                else:
                    print(HELP)
            except (ValueError, PlanError) as err:
                print("[입력 오류]", err)
    except (ProbeError, PlanError) as err:
        print("[분석 실패]", err)
        return 1
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        flags["closing"] = True
        print("종료 처리 중... (정지 → 수신 앱 종료 → ffmpeg 정리 → 연결 해제)")
        cm.shutdown()
        ctrl.shutdown()
        server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
