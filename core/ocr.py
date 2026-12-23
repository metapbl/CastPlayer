"""그림 자막(PGS, VobSub) OCR — pgsrip 해석 + RapidOCR (D146, D153, D154).

모델은 배포물에 넣고 실행 중에는 내려받지 않는다 (download=False).
개발자는 `python -m core.ocr --fetch`로 models/에 받는다.
"""
from __future__ import annotations

import hashlib
import logging
import os
import sys
import threading
from importlib.util import find_spec
from pathlib import Path
from typing import Any, Callable

from .paths import models_dir
from .subtitles import Cue, SubtitleError, clean_markup

_LOGGER = logging.getLogger(__name__)

# 동봉하는 모델: 화면 언어 6개를 덮는 셋 (D154). 언어 코드는 pgsrip의 ISO 639-1
FETCH_LANGS = ("en", "ko", "ru")   # PP-OCRv6 small(영·스페인·중·일), PP-OCRv5 korean, cyrillic
_BUNDLED_V5 = {"korean", "cyrillic"}
_NORWEGIAN = {"nb", "nob", "nn", "nno"}   # pgsrip 모델 표에는 "no"만 있음 (글자는 같음)
_CHUNK = 20                        # 진행 알림·취소 확인 간격 (그림 수)

_engine_obj: Any = None
_engine_lock = threading.Lock()    # 모델은 한 번만 불러 같이 씀. 변환은 한 번에 하나


class OcrUnsupported(SubtitleError):
    """동봉 모델로 읽을 수 없는 언어 (D154)."""


def _engine(download: bool = False) -> Any:
    from pgsrip.engines.rapidocr import RapidOcrEngine
    workers = max(1, (os.cpu_count() or 2) // 2)   # 재인코딩 송출과 같이 돌아도 끊기지 않게 (D156)
    return RapidOcrEngine(model_dir=str(models_dir()), download=download, workers=workers)


def _language(lang: str) -> Any:
    """'ko'·'kor'·'zh' → babelfish Language, 동봉 모델로 못 읽으면 None."""
    try:
        from pgsrip.engines.rapidocr import model_of
    except ImportError as err:                    # 소스 설치에서 pgsrip 줄을 빠뜨림: 그림 자막만 못 씀 (D151)
        _LOGGER.warning("그림 자막 OCR을 쓸 수 없음: %s", err)
        return None
    language = _parse(lang)
    model = model_of(language, "small") if language else None
    return language if model and (model[0] == "PP-OCRv6" or model[1] in _BUNDLED_V5) else None


def _parse(lang: str) -> Any:
    """ISO 639-1 또는 639-2(B·T 코드) → babelfish Language, 모르는 코드면 None."""
    from babelfish import Language
    if lang in _NORWEGIAN:
        lang = "no"
    for parse in (Language.fromalpha2,) if len(lang) == 2 else (Language.fromalpha3b, Language.fromalpha3t):
        try:
            return parse(lang)
        except Exception:  # pylint: disable=broad-except  # und·모르는 코드
            pass
    return None


def is_language(code: str) -> bool:
    """파일 이름 조각·.idx의 코드가 아는 언어인지 (sdh·hdr·und 등은 아님)."""
    try:
        return code != "und" and _parse(code.lower()) is not None
    except ImportError:
        return False


def available() -> bool:
    """그림 자막 패키지가 설치돼 있는지. macOS 14·Intel Mac에는 설치 파일이 없음 (D170, D173)."""
    return all(find_spec(m) for m in ("pgsrip", "rapidocr", "onnxruntime"))


def can_read(lang: str) -> bool:
    """이 언어의 그림 자막을 동봉 모델로 읽을 수 있는지 (모델을 불러오지 않음)."""
    return _language(lang) is not None


def idx_languages(path: Path) -> dict[int, str]:
    """.idx에 든 {트랙 번호: 언어 코드}. 언어가 안 적혔으면 "", 자막 0개인 트랙은 뺌 (D162).
    번호가 겹치면 앞의 것 (pgsrip이 읽는 것과 같게)."""
    try:
        from pgsrip.formats import vobsub
        tracks = vobsub.read_idx(path.read_bytes(), path.name).tracks
    except Exception as err:  # pylint: disable=broad-except  # 신뢰하지 않는 입력, pgsrip 없는 소스 설치
        raise SubtitleError(f".idx 읽기 실패: {path.name} ({err})") from err   # 로그 전용
    first = {t.index: t for t in reversed(tracks)}
    return {i: t.language or "" for i, t in sorted(first.items()) if t.entries}


def _read_items(path: Path, index: int) -> list[Any]:
    from pgsrip.formats import vobsub
    from pgsrip.formats.pgs import read_display_sets, read_items
    try:
        if path.suffix.lower() == ".idx":
            idx = path.read_bytes()
            sub = path.with_suffix(".sub").read_bytes()
            return vobsub.read_items(idx, sub, index, path.name)
        return read_items(list(read_display_sets(path.read_bytes(), path.name)), path.name)
    except Exception as err:  # pylint: disable=broad-except  # 신뢰하지 않는 입력: 해석 실패는 모두 같은 처리
        raise SubtitleError(f"그림 자막 해석 실패: {path.name} ({err})") from err   # 로그 전용


def convert(path: Path, lang: str, on_progress: Callable[[int], None] | None = None,
            index: int = 0) -> list[Cue]:
    """.sup / .idx(+.sub)의 index번 트랙 → Cue. on_progress가 예외를 던지면 그 자리에서 멈춘다.
    모델 없는 언어는 OcrUnsupported, 해석 실패·글자 0개는 SubtitleError."""
    global _engine_obj  # pylint: disable=global-statement
    language = _language(lang)
    if language is None:
        raise OcrUnsupported(f"동봉 모델로 못 읽는 언어: {lang}")   # 로그 전용
    items = _read_items(path, index)
    with _engine_lock:
        if _engine_obj is None:
            _engine_obj = _engine()
        engine = _engine_obj
        engine.prepare([language])
        if not engine.supports(language):
            raise SubtitleError(f"OCR 모델을 불러오지 못함: {lang} ({models_dir()})")   # 로그 전용
        cues: list[Cue] = []
        for start in range(0, len(items), _CHUNK):
            chunk = [i for i in items[start:start + _CHUNK] if i.height]   # 빈 그림(지우기)은 뺌
            try:
                readings = engine.recognize(chunk, language, None) if chunk else []
            except Exception as err:  # pylint: disable=broad-except
                raise SubtitleError(f"OCR 실패: {err}") from err   # 로그 전용
            for item, reading in zip(chunk, readings):
                text = clean_markup(reading.text or "")
                if text and item.end > item.start:
                    cues.append(Cue(item.start / 1000, item.end / 1000, text))
            if on_progress:
                on_progress(min(99, (start + _CHUNK) * 100 // len(items)))
    if not cues:
        raise SubtitleError(f"그림 자막에서 글자를 읽지 못함: {path.name}")   # 로그 전용
    _LOGGER.info("그림 자막 OCR: %s %d개", lang, len(cues))
    return cues


def fetch() -> int:
    """개발용: 동봉할 모델을 models/에 받고 파일 이름·SHA256을 출력 (THIRD_PARTY_NOTICES용)."""
    if not available():                           # macOS 14·Intel Mac: README의 설치 순서가 오류로 끝나지 않게 (F11-4)
        print("OCR packages are not installed. Image subtitles will be shown as not supported.")
        return 0
    from babelfish import Language
    models_dir().mkdir(exist_ok=True)
    engine = _engine(download=True)
    engine.prepare([Language.fromalpha2(c) for c in FETCH_LANGS], print)
    for path in sorted(models_dir().glob("*.onnx")):
        print(f"{path.name}  {path.stat().st_size / 1e6:.1f}MB  "
              f"sha256 {hashlib.sha256(path.read_bytes()).hexdigest()}")
    missing = [c for c in FETCH_LANGS if not engine.supports(Language.fromalpha2(c))]
    if missing:
        print("models not fetched:", ", ".join(missing))
        return 1
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--fetch"]:
        sys.exit(fetch())
    print("usage: python -m core.ocr --fetch")
    sys.exit(2)
