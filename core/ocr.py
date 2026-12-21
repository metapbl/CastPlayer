"""그림 자막(PGS, VobSub) OCR — pgsrip 해석 + RapidOCR (D146, D153, D154).

모델은 배포물에 넣고 실행 중에는 내려받지 않는다 (download=False).
개발자는 `python -m core.ocr --fetch`로 models/에 받는다.
"""
from __future__ import annotations

import hashlib
import sys

from .paths import models_dir

# 동봉하는 모델: 화면 언어 6개를 덮는 셋 (D154). 언어 코드는 pgsrip의 ISO 639-1
FETCH_LANGS = ("en", "ko", "ru")   # PP-OCRv6 small(영·스페인·중·일), PP-OCRv5 korean, cyrillic


def _engine(download: bool):
    from pgsrip.engines.rapidocr import RapidOcrEngine
    return RapidOcrEngine(model_dir=str(models_dir()), download=download)


def fetch() -> int:
    """개발용: 동봉할 모델을 models/에 받고 파일 이름·SHA256을 출력 (THIRD_PARTY_NOTICES용)."""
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
