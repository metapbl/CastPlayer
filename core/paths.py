"""실행 위치 기준 경로 (개발 실행 / PyInstaller exe 공통)."""
import os
import shutil
import sys
from pathlib import Path


def app_dir() -> Path:
    if getattr(sys, "frozen", False):          # PyInstaller exe
        if sys.platform == "darwin":           # .app 안에는 쓰지 않음: 다시 빌드하면 지워짐 (D177)
            d = Path.home() / "Library" / "Application Support" / "CastPlayer"
            d.mkdir(parents=True, exist_ok=True)
            return d
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent  # 소스 실행: castplayer/


def bin_dir() -> Path:
    return app_dir() / "bin"


def _find_tool(name: str) -> Path:
    """프로그램 옆 bin/ → PATH 순서 (D042). 못 찾으면 bin/ 경로를 돌려주고 호출 쪽이 is_file()로 판정."""
    local = bin_dir() / (name if sys.platform == "darwin" else f"{name}.exe")
    if local.is_file():
        return local
    path = os.environ.get("PATH", "")
    if sys.platform == "darwin":               # Finder에서 켠 앱의 PATH에는 Homebrew가 없음 (D177)
        path += ":/opt/homebrew/bin:/usr/local/bin"
    found = shutil.which(name, path=path)
    return Path(found) if found else local


def ffmpeg_path() -> Path:
    return _find_tool("ffmpeg")


def ffprobe_path() -> Path:
    return _find_tool("ffprobe")


def config_path() -> Path:
    return app_dir() / "config.json"


# 키프레임 분석 캐시 등
def cache_dir() -> Path:
    return app_dir() / "cache"


def models_dir() -> Path:
    """그림 자막 OCR 모델 (D154). 소스 실행은 프로그램 옆 models/, exe는 _internal/models/."""
    return Path(getattr(sys, "_MEIPASS", app_dir())) / "models"


def asset_path(name: str) -> Path:
    """함께 배포하는 파일(아이콘 등). exe에서는 _internal(sys._MEIPASS) 아래에 있다."""
    return Path(getattr(sys, "_MEIPASS", app_dir())) / "assets" / name
