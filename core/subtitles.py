"""자막: 후보 찾기, 문자 인코딩 판별, WebVTT 변환, 캐시.

- 외부 자막: 영상과 같은 폴더, 이름이 같은 파일 (영화.srt, 영화.ko.smi, 영화.kor.ass ...)
- SMI: 클래스(KRCC, ENCC 등)마다 트랙을 나눈다
- 내장 텍스트 자막: ffmpeg -c:s webvtt로 한 번에 모두 추출, cache/subtitles/에 저장
- 시간 기준: 영상 파일 시작 0초 (HLS tfdt, keyframes.py와 같은 기준)
  내장 추출은 -copyts를 쓰지 않으므로 ffmpeg가 파일 시작 시각을 빼서 0초 기준이 된다
- 싱크 조절: 트랙별 지연값을 요청 시점에 반영해 VTT를 만든다
"""
from __future__ import annotations

import codecs
import contextlib
import hashlib
import html
import json
import logging
import re
import shutil
import subprocess
import threading
from collections import deque
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

from .i18n import N_, language, tr
from .paths import cache_dir, ffmpeg_path
from .probe import MediaInfo, SubtitleStream
from .proc import NO_WINDOW, bind_to_job, drain_tail, read_bytes

_LOGGER = logging.getLogger(__name__)
_CACHE_VERSION = 1
VTT_MIME = "text/vtt"
SUB_OFF = "off"                      # PlaylistItem.subtitle_key: 자막 끔
SUB_EXTS = (".srt", ".smi", ".sami", ".ass", ".ssa", ".vtt")
IMAGE_SUB_EXTS = (".sup", ".idx")    # 외부 그림 자막, .idx는 같은 이름 .sub와 짝 (D149)
TEXT_SUB_CODECS = {"subrip", "ass", "ssa", "mov_text", "webvtt", "text"}
OCR_CODECS = {"hdmv_pgs_subtitle", "dvd_subtitle"}   # 꺼내서 글자로 바꿀 수 있는 내장 그림 자막: PGS, VobSub (D161)
SCALE_MIN, SCALE_MAX = 0.5, 2.0
LAST_CUE_LEN = 5.0                   # SMI 마지막 자막의 끝 시각이 없을 때 표시 시간(초)
ProgressFn = Callable[[int], None]

_LANG = {
    "ko": "ko", "kor": "ko", "korean": "ko", "kr": "ko",
    "en": "en", "eng": "en", "english": "en",
    "ja": "ja", "jpn": "ja", "jp": "ja", "japanese": "ja",
    "zh": "zh", "chi": "zh", "zho": "zh", "chs": "zh", "cht": "zh",
    "fr": "fr", "fre": "fr", "fra": "fr", "de": "de", "ger": "de", "deu": "de",
    "iw": "he", "in": "id",   # DVD에 남은 옛 코드
    "es": "es", "spa": "es", "ru": "ru", "rus": "ru", "russian": "ru",
}
_SMI_CLASS_LANG = {"KRCC": "ko", "KOCC": "ko", "KOKRCC": "ko", "ENCC": "en",
                   "EGCC": "en", "ENUSCC": "en", "JPCC": "ja", "JACC": "ja"}


class SubtitleError(RuntimeError):
    pass


PENDING = N_("추출 중")       # 뒤에서 추출 중인 내장 자막 (D109)
STOPPED = N_("추출 중단")     # 뒤에서 추출하다 정지 등으로 멈춤 (D110)
OCR_TODO = N_("변환 전")      # 고르면 OCR로 바꾸는 그림 자막 (D147)
OCR_NOLANG = N_("이 언어는 변환 못 함")   # 동봉 모델로 못 읽는 언어 (D154)
OCR_RUNNING = N_("변환 중")   # 뒤에서 변환 중 (D147)
OCR_FAILED = N_("변환 실패")  # 예외·글자 0개 (D151)


def norm_lang(code: str | None) -> str:
    """'kor', 'ko-KR', 'korean' → 'ko'. 모르면 2·3글자 코드 그대로('nob', 'ita'), 아니면 'und'."""
    c = (code or "").strip().lower().replace("_", "-")
    if c in _LANG:
        return _LANG[c]
    head = c.split("-")[0]
    return _LANG.get(head, head if len(head) in (2, 3) and head.isalpha() else "und")


# ================= 자막 데이터 =================
@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str        # WebVTT 본문 (이스케이프 완료, <i><b><u>만 허용)


@dataclass
class SubtitleTrack:
    key: str                     # "ext:영화.smi:KRCC" / "emb:3"
    label: str
    language: str                # Cast language (ko, en, und ...)
    supported: bool
    cues: tuple[Cue, ...] = ()
    track_id: int = 0            # Cast trackId (지원 트랙만 1부터)
    external: bool = False
    note: str = ""               # N_ 키: 지원 안 함 / 읽기 실패 / 추출 실패 / 비어 있음
    codec: str = ""              # 내장 자막 형식 (subrip, hdmv_pgs_subtitle …), 화면 표기용
    stream_title: str = ""       # 파일에 적힌 트랙 제목 (풍선 도움말, D096)
    image: bool = False          # OCR로 바꾸는 그림 자막 (D146)

    @property
    def selectable(self) -> bool:
        """송출할 수 있거나, 고르면 변환을 시작하는 그림 자막 (D147)."""
        return self.supported or self.note in (OCR_TODO, OCR_RUNNING)

    @property
    def title(self) -> str:
        """내장 자막 label은 "#번호 …"라 "내장"을 보여 줄 때 붙인다 (D085). TV 자막 이름도 이것."""
        return self.label if self.external else tr("내장") + self.label

    @property
    def display(self) -> str:
        parts = [self.title, f"({self.language})"]
        parts.append(f"({tr(self.note)})" if self.note else tr("{n}개", n=len(self.cues)))
        return " ".join(parts)


# ================= 문자 인코딩 =================
def read_text(path: Path) -> str:
    """UTF-16 BOM → UTF-8(BOM 포함) → 조금 깨진 UTF-8 → CP949 → charset-normalizer 순으로 판별."""
    raw = path.read_bytes()
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw.decode("utf-16", "replace")
    if raw.startswith(codecs.BOM_UTF8):
        return raw[3:].decode("utf-8", "replace")
    text = raw.decode("utf-8", "replace")
    bad, wide = text.count("\ufffd"), sum(c > "\x7f" for c in text)   # wide는 깨진 글자 포함
    if bad * 10 <= wide:       # ASCII가 아닌 글자의 10%까지만 깨짐 → 조금 손상된 UTF-8. 다른 인코딩은 거의 다 깨짐
        return text
    try:
        return raw.decode("cp949")
    except UnicodeDecodeError:
        pass
    try:
        from charset_normalizer import from_bytes
        best = from_bytes(raw).best()
        if best is not None:
            _LOGGER.debug("자막 인코딩 판별: %s → %s", path.name, best.encoding)
            return str(best)
    except ImportError:
        _LOGGER.debug("charset-normalizer 없음, CP949로 읽음")
    return raw.decode("cp949", "replace")


# ================= 본문 정리 =================
_KEEP_RE = re.compile(r"<\s*(/?)\s*([ibu])\s*>", re.I)
_TAG_RE = re.compile(r"<[^>]*>")
_ASS_TAG_RE = re.compile(r"\{\\[^}]*\}")


def clean_markup(s: str) -> str:
    """<i><b><u>만 남기고 태그 제거, &<> 이스케이프, 빈 줄 제거."""
    s = _ASS_TAG_RE.sub("", s)
    s = _KEEP_RE.sub(lambda m: f"\x01{m[1]}{m[2].lower()}\x02", s)
    s = _TAG_RE.sub("", s)
    s = html.unescape(s).replace("\xa0", " ")
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    s = s.replace("\x01", "<").replace("\x02", ">")
    lines = (ln.strip() for ln in s.split("\n"))
    return "\n".join(ln for ln in lines if ln)


# ================= SRT / WebVTT =================
_TS = r"(?:(\d+):)?(\d{1,2}):(\d{1,2})[.,](\d{1,3})"
_CUE_RE = re.compile(rf"{_TS}\s*-->\s*{_TS}")


def _secs(h: str | None, m: str, s: str, frac: str) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(frac.ljust(3, "0")) / 1000


def parse_timed_text(text: str) -> list[Cue]:
    """SRT와 WebVTT 공통: '-->' 줄 다음부터 빈 줄 전까지가 자막 1개."""
    out: list[Cue] = []
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    i, n = 0, len(lines)
    while i < n:
        m = _CUE_RE.search(lines[i])
        i += 1
        if not m:
            continue
        body = []
        while i < n and lines[i].strip() and not _CUE_RE.search(lines[i]):
            body.append(lines[i])
            i += 1
        g = m.groups()
        start, end = _secs(*g[:4]), _secs(*g[4:])
        txt = clean_markup("\n".join(body))
        if txt and end > start:
            out.append(Cue(start, end, txt))
    out.sort(key=lambda c: c.start)
    return out


# ================= SMI =================
_SYNC_RE = re.compile(r"<sync\b([^>]*)>", re.I)
_START_RE = re.compile(r"start\s*=\s*['\"]?(-?\d+)", re.I)
_END_RE = re.compile(r"end\s*=\s*['\"]?(-?\d+)", re.I)
_P_RE = re.compile(r"<p\b([^>]*)>", re.I)
_CLASS_RE = re.compile(r"class\s*=\s*['\"]?([\w-]+)", re.I)
_BR_RE = re.compile(r"<br\s*/?>", re.I)
_STYLE_RE = re.compile(r"\.([\w-]+)\s*\{([^}]*)\}", re.S)
_STYLE_LANG_RE = re.compile(r"lang\s*:\s*([\w-]+)", re.I)
_STYLE_NAME_RE = re.compile(r"name\s*:\s*([^;]+)", re.I)


def parse_smi(text: str) -> dict[str, tuple[str, str, list[Cue]]]:
    """{클래스: (언어, 이름, 자막)}. &nbsp;만 있는 SYNC는 그 클래스의 자막 지우기."""
    body_at = re.search(r"<body", text, re.I)
    head = text[:body_at.start()] if body_at else ""
    styles: dict[str, tuple[str, str]] = {}
    for m in _STYLE_RE.finditer(head):
        lm, nm = _STYLE_LANG_RE.search(m[2]), _STYLE_NAME_RE.search(m[2])
        styles[m[1].upper()] = (norm_lang(lm[1]) if lm else "und",
                                nm[1].strip() if nm else "")

    events: dict[str, list[tuple[float, float | None, str]]] = {}
    syncs = list(_SYNC_RE.finditer(text))
    for k, m in enumerate(syncs):
        sm = _START_RE.search(m[1])
        if not sm:
            continue
        start = int(sm[1]) / 1000
        em = _END_RE.search(m[1])
        end = int(em[1]) / 1000 if em else None
        stop = syncs[k + 1].start() if k + 1 < len(syncs) else len(text)
        block = re.split(r"</body", text[m.end():stop], flags=re.I)[0]
        ps = list(_P_RE.finditer(block))
        parts = [("", block)] if not ps else []
        for j, pm in enumerate(ps):
            cm = _CLASS_RE.search(pm[1])
            pe = ps[j + 1].start() if j + 1 < len(ps) else len(block)
            parts.append((cm[1].upper() if cm else "", block[pm.end():pe]))
        for cls, raw in parts:
            raw = re.sub(r"\s*\n\s*", " ", raw)          # 원본 줄바꿈은 공백
            txt = clean_markup(_BR_RE.sub("\n", raw))      # <br>만 줄바꿈
            events.setdefault(cls, []).append((start, end, txt))

    result: dict[str, tuple[str, str, list[Cue]]] = {}
    for cls, evs in events.items():
        evs.sort(key=lambda e: e[0])
        cues = []
        for idx, (s, e, txt) in enumerate(evs):
            if not txt:
                continue
            nxt = evs[idx + 1][0] if idx + 1 < len(evs) else None
            end = e if e is not None else (nxt if nxt is not None else s + LAST_CUE_LEN)
            if end > s:
                cues.append(Cue(s, end, txt))
        if not cues:
            continue
        lang, name = styles.get(cls, ("und", ""))
        if lang == "und":
            lang = _SMI_CLASS_LANG.get(cls, "und")
        result[cls] = (lang, name, cues)
    return result


# ================= ASS / SSA =================
def _ass_time(s: str) -> float:
    h, m, rest = s.strip().split(":")
    return int(h) * 3600 + int(m) * 60 + float(rest)


def parse_ass(text: str) -> list[Cue]:
    """[Events]의 Dialogue만 읽음. 스타일은 버리고 글자만 살림."""
    out: list[Cue] = []
    fmt: list[str] | None = None
    in_events = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("["):
            in_events = s.lower() == "[events]"
            continue
        if not in_events:
            continue
        low = s.lower()
        if low.startswith("format:"):
            fmt = [f.strip().lower() for f in s[7:].split(",")]
        elif low.startswith("dialogue:") and fmt:
            vals = s[9:].split(",", len(fmt) - 1)
            if len(vals) < len(fmt):
                continue
            row = dict(zip(fmt, vals))
            try:
                start, end = _ass_time(row["start"]), _ass_time(row["end"])
            except (KeyError, ValueError):
                continue
            raw = re.sub(r"\{[^}]*\}", "", row.get("text", ""))
            raw = raw.replace("\\N", "\n").replace("\\n", "\n").replace("\\h", " ")
            txt = clean_markup(raw)
            if txt and end > start:
                out.append(Cue(start, end, txt))
    out.sort(key=lambda c: c.start)
    return out


# ================= WebVTT 출력 =================
def _ts(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def render_vtt(cues: tuple[Cue, ...], delay: float = 0.0) -> bytes:
    """delay > 0: 자막을 늦춤, < 0: 당김. 0초 이전으로 밀린 자막은 잘라냄."""
    out = ["WEBVTT", ""]
    for c in cues:
        s, e = c.start + delay, c.end + delay
        if e <= 0:
            continue
        out += [f"{_ts(max(0.0, s))} --> {_ts(e)}", c.text, ""]
    return "\n".join(out).encode("utf-8")


def clamp_scale(v: float) -> float:
    return round(min(SCALE_MAX, max(SCALE_MIN, v)), 2)


def text_style(scale: float = 1.0) -> dict:
    """투명 배경 + 검은 테두리 (pychromecast 기본 스타일과 같음) + 글자 크기."""
    return {"backgroundColor": "#FFFFFF00", "foregroundColor": "#FFFFFFFF",
            "edgeType": "OUTLINE", "edgeColor": "#000000FF",
            "fontScale": clamp_scale(scale)}


# ================= 외부 자막 =================
def find_external(video: Path) -> list[Path]:
    stem = video.stem.lower()
    try:
        entries = list(video.parent.iterdir())
    except OSError:
        return []
    out = [p for p in entries
           if p.suffix.lower() in SUB_EXTS + IMAGE_SUB_EXTS and p.is_file()
           and (p.stem.lower() == stem or p.stem.lower().startswith(stem + "."))]
    return sorted(out, key=lambda p: p.name.lower())


def _file_lang(video: Path, path: Path) -> str:
    """'영화.kor.srt' → ko. 이름 뒤쪽 조각부터 언어 코드를 찾음."""
    from .ocr import is_language   # 순환 import: ocr이 이 모듈의 Cue를 씀
    for part in reversed(path.stem[len(video.stem):].strip(".").split(".")):
        # 파일 이름의 모르는 3글자 조각(sdh, hdr 등)은 언어로 보지 않음. 그림 자막은 OCR 모델을 고르려고 더 넓게 봄 (D154)
        known = len(part) != 3 or part.lower() in _LANG or (
            path.suffix.lower() in IMAGE_SUB_EXTS and is_language(part))
        lang = norm_lang(part) if known else "und"
        if lang != "und":
            return lang
    return "und"


def _external_tracks(video: Path) -> list[SubtitleTrack]:
    tracks: list[SubtitleTrack] = []
    for path in find_external(video):
        ext, flang = path.suffix.lower(), _file_lang(video, path)
        if ext in IMAGE_SUB_EXTS:
            tracks += _external_images(path, flang)
            continue
        try:
            text = read_text(path)
            if ext in (".smi", ".sami"):
                classes = parse_smi(text)
                if not classes:
                    raise ValueError("자막 없음")   # 로그 전용
                for cls, (lang, _name, cues) in classes.items():
                    tracks.append(SubtitleTrack(
                        key=f"ext:{path.name}:{cls}",
                        label=f"{path.name} [{cls}]" if cls else path.name,
                        language=lang if lang != "und" else flang,
                        supported=True, cues=tuple(cues), external=True))
                continue
            cues = parse_ass(text) if ext in (".ass", ".ssa") else parse_timed_text(text)
            if not cues:
                raise ValueError("자막 없음")   # 로그 전용
            tracks.append(SubtitleTrack(f"ext:{path.name}", path.name, flang, True,
                                        tuple(cues), external=True))
        except (OSError, ValueError) as err:
            _LOGGER.warning("외부 자막 읽기 실패: %s (%s)", path.name, err)
            tracks.append(SubtitleTrack(f"ext:{path.name}", path.name, flang, False,
                                        external=True, note=N_("읽기 실패")))
    return tracks


def _external_images(path: Path, flang: str) -> list[SubtitleTrack]:
    """.sup은 트랙 하나, .idx는 든 언어마다 하나 (D162). 언어는 .idx 안의 정보 → 없으면 파일 이름."""
    from .ocr import available, idx_languages, is_language   # 순환 import: ocr이 이 모듈의 Cue를 씀
    key = f"ext:{path.name}"
    if path.suffix.lower() != ".idx" or not available():
        return [SubtitleTrack(key, path.name, flang, False, external=True, note=_ocr_note(flang), image=True)]
    try:
        langs = idx_languages(path) if path.with_suffix(".sub").is_file() else {}
    except SubtitleError as err:
        _LOGGER.warning("%s", err)
        langs = {}
    if not langs:
        return [SubtitleTrack(key, path.name, flang, False, external=True, note=N_("읽기 실패"), image=True)]
    tracks = []
    for index, code in langs.items():
        lang = norm_lang(code)
        lang = lang if is_language(lang) else flang
        tracks.append(SubtitleTrack(f"{key}:{index}", path.name, lang, False,
                                    external=True, note=_ocr_note(lang), image=True))
    return tracks


# ================= 내장 자막 =================
def _cache_file(path: Path, kind: str = "") -> Path:
    st = path.stat()
    key = f"{_CACHE_VERSION}|{path.resolve()}|{st.st_size}|{st.st_mtime_ns}" + (f"|{kind}" if kind else "")
    return cache_dir() / "subtitles" / (hashlib.sha1(key.encode("utf-8")).hexdigest() + ".json")


def progress_pct(sec: float, duration: float, read: int, size: int) -> int:
    """읽은 양 기준 %, 알 수 없으면 자막 시각 기준 (D115). 자막 시각은 듬성한 트랙 때문에 멈춘 듯 보임."""
    by_time = sec * 100 / duration if duration > 0 else 0
    by_bytes = read * 100 / size if size > 0 else 0
    return int(min(99, max(0, by_time, by_bytes)))


def _run_with_progress(cmd: list[str], duration: float,
                       on_progress: ProgressFn | None, size: int = 0) -> None:
    _LOGGER.debug("자막 추출: %s", subprocess.list2cmdline(cmd))
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    except OSError as err:
        raise SubtitleError(f"ffmpeg 실행 실패: {err}") from err   # 로그 전용
    bind_to_job(proc)
    assert proc.stdout is not None   # PIPE로 열었음
    tail: deque[str] = deque(maxlen=5)
    drain = threading.Thread(target=drain_tail, args=(proc.stderr, tail),
                             name="sub-stderr", daemon=True)
    drain.start()
    try:
        for raw in proc.stdout:
            line = raw.decode("ascii", "replace").strip()
            if not (line.startswith("out_time_us=") and on_progress):
                continue
            try:
                us = int(line.split("=", 1)[1])
            except ValueError:
                us = 0                         # N/A: 첫 자막 전. 읽은 양만으로 알림
            on_progress(progress_pct(us / 1e6, duration, read_bytes(proc), size))   # 값이 같아도 불러 취소를 봄 (F5-9)
    except BaseException:
        proc.kill()                            # 취소 등: 끝까지 읽지 않고 바로 멈춤 (D099)
        raise
    finally:
        proc.stdout.close()
        rc = proc.wait()
        drain.join(2)
    if rc != 0:
        raise SubtitleError(f"자막 추출 실패: {tail[-1] if tail else f'종료 코드 {rc}'}")   # 로그 전용
    if on_progress:
        on_progress(100)


def _read_cache(cf: Path) -> dict[int, list[Cue]]:
    try:
        data = json.loads(cf.read_text(encoding="utf-8"))
        return {int(k): [Cue(*c) for c in v] for k, v in data.items()}
    except (OSError, ValueError, TypeError):
        return {}


def _write_cache(cf: Path, cached: dict[int, list[Cue]]) -> None:
    try:
        cf.parent.mkdir(parents=True, exist_ok=True)
        cf.write_text(json.dumps({str(k): [[c.start, c.end, c.text] for c in v]
                                  for k, v in cached.items()}, ensure_ascii=False),
                      encoding="utf-8")
    except OSError:
        _LOGGER.warning("자막 캐시 저장 실패", exc_info=True)


def cached_embedded(info: MediaInfo, streams: list[SubtitleStream]) -> dict[int, list[Cue]] | None:
    """캐시에 모든 트랙이 있으면 그 결과, 아니면 None (추출이 필요함)."""
    try:
        cached = _read_cache(_cache_file(info.path))
    except OSError:
        return None
    return cached if all(s.index in cached for s in streams) else None


def extract_embedded(info: MediaInfo, streams: list[SubtitleStream],
                     on_progress: ProgressFn | None = None) -> dict[int, list[Cue]]:
    """여러 내장 트랙을 ffmpeg 한 번으로 추출. {스트림 index: 자막}."""
    try:
        cf = _cache_file(info.path)
    except OSError as err:
        raise SubtitleError(f"파일 정보 읽기 실패: {err}") from err   # 로그 전용
    cached = _read_cache(cf)
    need = [s for s in streams if s.index not in cached]
    if not need:
        _LOGGER.debug("자막 캐시 사용: %s", cf.name)
        return cached

    tmp = cf.parent / f"{cf.stem}-{threading.get_ident()}.tmp"   # 취소 중인 앞 추출과 겹치지 않게
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)
    try:
        cmd = [str(ffmpeg_path()), "-hide_banner", "-nostdin", "-loglevel", "error",
               "-nostats", "-progress", "pipe:1", "-y", "-i", str(info.path)]
        for s in need:
            cmd += ["-map", f"0:{s.index}", "-c:s", "webvtt", "-f", "webvtt",
                    str(tmp / f"{s.index}.vtt")]
        try:
            size = info.path.stat().st_size
        except OSError:
            size = 0
        _run_with_progress(cmd, info.duration, on_progress, size)
        for s in need:
            p = tmp / f"{s.index}.vtt"
            cached[s.index] = parse_timed_text(read_text(p)) if p.exists() else []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    _write_cache(cf, cached)
    _LOGGER.info("내장 자막 추출: %s", ", ".join(f"#{k} {len(v)}개" for k, v in cached.items()))
    return cached


# ================= 그림 자막 OCR =================
def _ocr_lang(lang: str) -> str:
    """언어 정보 없는 그림 자막은 화면 언어 모델로 읽어 봄 (D158). zh_CN → zh."""
    return language().split("_")[0] if lang == "und" else lang


def _ocr_note(lang: str) -> str:
    from .ocr import available, can_read   # 순환 import: ocr이 이 모듈의 Cue를 씀
    if not available():
        return N_("지원 안 함")
    return OCR_TODO if can_read(_ocr_lang(lang)) else OCR_NOLANG


def _ocr_cache(info: MediaInfo, track: SubtitleTrack) -> tuple[Path, int]:
    """(캐시 파일, 번호). 내장은 영상 파일·스트림 번호, 외부는 그림 자막 파일·.idx 안의 트랙 번호 (D155, D162)."""
    tail = track.key.rpartition(":")[2]            # "emb:3", "ext:영화.idx:1", "ext:영화.sup"
    index = int(tail) if tail.isdecimal() else 0
    # 언어 정보가 없으면 결과가 화면 언어에 달림 (D158)
    kind = "ocr" if track.language != "und" else f"ocr-{_ocr_lang('und')}"
    try:
        if track.external:
            image = info.path.parent / track.label
            if image.suffix.lower() == ".idx":     # 그림은 짝 .sub에 있음
                st = image.with_suffix(".sub").stat()
                kind += f"|{st.st_size}|{st.st_mtime_ns}"
            return _cache_file(image, kind), index
        return _cache_file(info.path, kind), index
    except OSError as err:
        raise SubtitleError(f"파일 정보 읽기 실패: {err}") from err   # 로그 전용


def ocr_track(info: MediaInfo, track: SubtitleTrack, on_progress: ProgressFn | None = None) -> list[Cue]:
    """그림 자막 트랙 → Cue (D146). 캐시가 있으면 그것(D155). 내장은 .sup·.sub으로 꺼내고(진행률 앞 절반) OCR."""
    from . import ocr, vobsub
    cf, k = _ocr_cache(info, track)
    cached = _read_cache(cf)
    if k in cached:
        return cached[k]
    lang = _ocr_lang(track.language)
    if track.external:
        cues = ocr.convert(info.path.parent / track.label, lang, on_progress, k)
    else:
        cf.parent.mkdir(parents=True, exist_ok=True)
        dvd = track.codec == "dvd_subtitle"
        name = f"{cf.stem}-{threading.get_ident()}"   # 취소 중인 앞 변환과 겹치지 않게
        image, idx = cf.with_name(name + (".sub" if dvd else ".sup")), cf.with_name(name + ".idx")
        try:
            size = info.path.stat().st_size
        except OSError:
            size = 0
        half = (lambda p: on_progress(p // 2)) if on_progress else None
        # 영상도 함께 읽기(버림): m2ts는 고른 트랙만으로 시작 시각을 잡아 첫 자막이 0초로 당겨짐 (R§4 T30)
        # vob은 첫 자막이 0.5초보다 이르면 전체를 뒤로 미룸 → 끔 (R§4 T32)
        fmt = ["-avoid_negative_ts", "disabled", "-f", "vob"] if dvd else ["-f", "sup"]
        video = ["-map", f"0:{info.video.index}", "-c:v", "copy", "-f", "null", "-"] if info.video else []
        try:
            _run_with_progress([str(ffmpeg_path()), "-hide_banner", "-nostdin", "-loglevel", "error",
                                "-nostats", "-progress", "pipe:1", "-y", "-i", str(info.path),
                                "-map", f"0:{k}", "-c:s", "copy", *fmt, str(image), *video],
                               info.duration, half, size)
            if dvd:                              # -f vob 출력은 .sub과 같은 구조, 짝 .idx만 만듦 (D165)
                try:
                    idx.write_text(vobsub.build_idx(vobsub.read_header(info.path, k), image.read_bytes()), "ascii")
                except OSError as err:
                    raise SubtitleError(f"VobSub 꺼내기 실패: {err}") from err   # 로그 전용
            cues = ocr.convert(idx if dvd else image, lang, (lambda p: on_progress(50 + p // 2)) if on_progress else None)
        finally:
            for tmp in (image, idx):
                with contextlib.suppress(OSError):   # 못 지워도 변환 결과는 씀, 종료 때 cache/째 지움
                    tmp.unlink(missing_ok=True)
    cached[k] = cues
    _write_cache(cf, cached)
    return cues


# ================= 묶음 =================
class SubtitleSet:
    """파일 1개의 자막 트랙 전체. get(name)으로 /sub/<token>/<trackId>.vtt 요청 처리."""

    def __init__(self, tracks: list[SubtitleTrack]) -> None:
        self.tracks = tracks
        self._by_id = {t.track_id: t for t in tracks if t.supported}
        self._delay: dict[int, float] = {}
        self._lock = threading.Lock()

    @property
    def supported(self) -> list[SubtitleTrack]:
        return [t for t in self.tracks if t.supported]

    def track(self, track_id: int | None) -> SubtitleTrack | None:
        return self._by_id.get(track_id) if track_id else None

    def find(self, key: str | None) -> SubtitleTrack | None:
        return next((t for t in self.tracks if t.selectable and t.key == key), None)

    def auto_select(self, lang: str = "ko") -> SubtitleTrack | None:
        """외부 그 언어(텍스트 → 그림) → 내장 텍스트 그 언어 → 내장 그림 그 언어 → 첫 외부 자막 → 끄기.
        lang은 화면 언어 (D111, D148, D166)."""
        ok = [t for t in self.tracks if t.selectable]
        for pred in (lambda t: t.external and not t.image and t.language == lang,
                     lambda t: t.external and t.language == lang,
                     lambda t: not t.external and not t.image and t.language == lang,
                     lambda t: not t.external and t.language == lang,
                     lambda t: t.external):
            found = next((t for t in ok if pred(t)), None)
            if found:
                return found
        return None

    def with_cues(self, key: str, cues: list[Cue]) -> SubtitleSet:
        """그림 자막을 변환한 뒤의 새 묶음: 다른 트랙 상태는 그대로, trackId는 다시 매김, 싱크값 옮김."""
        tracks = [replace(t, supported=True, cues=tuple(cues), note="") if t.key == key else replace(t)
                  for t in self.tracks]
        new = SubtitleSet(_number(tracks))
        new.copy_delays(self)
        return new

    def with_images(self, old: SubtitleSet) -> SubtitleSet:
        """텍스트 자막 추출이 끝난 새 묶음에 그림 자막의 상태·변환 결과를 이전 묶음에서 옮김."""
        kept = {t.key: t for t in old.tracks if t.image}
        return SubtitleSet(_number([replace(kept.get(t.key, t)) for t in self.tracks]))

    def delay(self, track_id: int) -> float:
        with self._lock:
            return self._delay.get(track_id, 0.0)

    def set_delay(self, track_id: int, sec: float) -> None:
        with self._lock:
            self._delay[track_id] = round(sec, 3)

    def copy_delays(self, old: SubtitleSet) -> None:
        """뒤에서 추출한 뒤 새 묶음으로 바꿀 때 싱크값을 같은 트랙(key)으로 옮긴다."""
        for t in self.supported:
            o = old.find(t.key)
            if o:
                self.set_delay(t.track_id, old.delay(o.track_id))

    def get(self, name: str) -> tuple[bytes, str] | None:
        m = re.fullmatch(r"(\d+)\.vtt", name)
        t = self.track(int(m[1])) if m else None
        if t is None:
            return None
        d = self.delay(t.track_id)
        _LOGGER.debug("자막 요청: 트랙 %d (지연 %+.2f초)", t.track_id, d)
        return render_vtt(t.cues, d), VTT_MIME

    def cast_tracks(self, base_url: str) -> list[dict]:
        """MediaInformation.tracks."""
        return [{"trackId": t.track_id, "type": "TEXT", "subtype": "SUBTITLES",
                 "trackContentId": f"{base_url}/{t.track_id}.vtt",
                 "trackContentType": VTT_MIME, "name": t.title, "language": t.language}
                for t in self.supported]


def load_subtitles(info: MediaInfo, on_progress: ProgressFn | None = None,
                   embedded: dict[int, list[Cue]] | None = None,
                   pending: bool = False) -> SubtitleSet:
    """embedded: 이미 추출한 내장 자막 (없으면 여기서 추출). pending: 내장 텍스트 자막은 "추출 중"으로."""
    tracks = _external_tracks(info.path)
    text_streams = [s for s in info.subtitles if s.codec in TEXT_SUB_CODECS]
    cues_by_index: dict[int, list[Cue]] = embedded or {}
    if text_streams and embedded is None and not pending:
        try:
            cues_by_index = extract_embedded(info, text_streams, on_progress)
        except SubtitleError as err:
            _LOGGER.warning("%s", err)
    for s in info.subtitles:
        label = f"#{s.order + 1} {s.language or 'und'} {s.codec}"
        if s.title:
            label += f" '{s.title}'"
        lang, key = norm_lang(s.language), f"emb:{s.index}"
        note = (_ocr_note(lang) if s.codec in OCR_CODECS
                else N_("지원 안 함") if s.codec not in TEXT_SUB_CODECS
                else PENDING if pending
                else N_("추출 실패") if s.index not in cues_by_index
                else N_("비어 있음") if not cues_by_index[s.index] else "")
        tracks.append(SubtitleTrack(key, label, lang, not note,
                                    () if note else tuple(cues_by_index[s.index]),
                                    note=note, codec=s.codec, stream_title=s.title,
                                    image=s.codec in OCR_CODECS))
    for t in tracks:                       # 이미 변환한 그림 자막은 바로 송출 (D155)
        if t.note == OCR_TODO:
            try:
                cf, k = _ocr_cache(info, t)
            except SubtitleError:
                continue
            cues = _read_cache(cf).get(k)
            if cues:
                t.supported, t.cues, t.note = True, tuple(cues), ""
    return SubtitleSet(_number(tracks))


def _number(tracks: list[SubtitleTrack]) -> list[SubtitleTrack]:
    """송출할 트랙에 Cast trackId를 1부터 매김."""
    next_id = 1
    for t in tracks:
        t.track_id = next_id if t.supported else 0
        next_id += t.supported
    return tracks
