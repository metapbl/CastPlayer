"""config.json 로드/저장."""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field, fields

from .paths import config_path

_LOGGER = logging.getLogger(__name__)


@dataclass
class AppConfig:
    server_port: int = 8765
    last_device_uuid: str | None = None
    known_hosts: list[str] = field(default_factory=list)  # 수동 입력 IP
    volume: float = 0.5
    subtitle_scale: float = 1.0   # 3단계: 자막 글자 크기 (0.5~2.0)
    last_device_name: str | None = None   # 4단계: 안내 문구용
    last_device_host: str | None = None   # 4단계: mDNS로 못 찾을 때 시도할 IP (힌트)
    auto_connect: bool = True             # 4단계: 시작 시 마지막 기기 자동 연결
    log_file: bool = False                # 옵션 "로그 기록" (D070, -v는 이 값을 바꾸지 않음)
    theme: str = "system"                 # 옵션 "테마": system / dark / light (D076)
    last_folder: str = ""                 # 마지막으로 파일을 연 폴더 (D076)
    window_geometry: str = ""             # 창 크기·위치, QWidget.saveGeometry의 base64 (D076)
    language: str = "system"              # 옵션 "언어": system / en·ko·zh_CN·ja·es·ru (F10, D086)

    @classmethod
    def load(cls) -> "AppConfig":
        path = config_path()
        if not path.exists():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))   # 메모장 등이 붙인 BOM 허용
            if not isinstance(data, dict):
                raise ValueError("설정이 {} 형식이 아님")   # 로그 전용
        except (OSError, ValueError):   # JSON 오류와 UTF-8이 아닌 파일 포함
            _LOGGER.warning("config.json 읽기 실패, 기본값 사용", exc_info=True)
            return cls()
        allowed = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in allowed})

    def save(self) -> None:
        try:
            config_path().write_text(
                json.dumps(asdict(self), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            _LOGGER.warning("config.json 저장 실패", exc_info=True)
