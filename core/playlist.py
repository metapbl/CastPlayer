"""재생할 파일 하나와 고른 음성·자막."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class PlaylistItem:
    path: Path
    audio_stream: int | None = None   # 2단계: 선택한 음성 트랙 (ffprobe 순번)
    subtitle_key: str | None = None   # 3단계: 선택한 자막 식별자
    title: str = ""

    def __post_init__(self) -> None:
        if not self.title:
            self.title = self.path.stem
