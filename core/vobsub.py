"""영상 안 VobSub 꺼내기 (D165): ffmpeg가 -f vob로 쓴 파일은 .sub과 같은 구조라, 시각·위치를 읽어 .idx만 만들면 된다."""
from __future__ import annotations

import logging
import re
import subprocess
from pathlib import Path

from .paths import ffprobe_path
from .proc import NO_WINDOW

_LOGGER = logging.getLogger(__name__)
_PACK, _END, _PRIVATE_1 = 0xBA, 0xB9, 0xBD
_FIRST_SUB = 0x20                  # 자막 하나만 꺼내므로 늘 첫 번호


def read_header(path: Path, index: int, timeout: float = 30.0) -> bytes:
    """그 자막 스트림의 extradata (색상표 줄이 든 .idx 머리). 못 읽으면 b"" → 색상표 없이 읽음."""
    cmd = [str(ffprobe_path()), "-v", "error", "-select_streams", str(index), "-show_entries", "stream=extradata",
           "-show_data", "-of", "default=nk=1:nw=1", str(path)]
    try:
        out = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                             creationflags=NO_WINDOW, check=False).stdout.decode("ascii", "replace")
    except (OSError, subprocess.TimeoutExpired) as err:
        _LOGGER.warning("VobSub 색상표 읽기 실패: %s", err)
        return b""
    # "00000000: 7369 7a65 3a20 ...  size: ..." 줄의 16진수 칸만
    rows = re.findall(r"^[0-9a-f]{8}: ((?:[0-9a-f]{2,4} )+)", out, re.MULTILINE)
    return bytes.fromhex("".join(rows))


def _starts(sub: bytes) -> list[tuple[int, int]]:
    """자막마다 (시작 ms, 그 묶음의 파일 위치): 시각(PTS)이 적힌 패킷이 그림 하나의 시작."""
    out: list[tuple[int, int]] = []
    i = pack = 0
    while i + 6 <= len(sub) and sub[i:i + 3] == b"\x00\x00\x01" and sub[i + 3] != _END:
        if sub[i + 3] == _PACK:
            if i + 14 > len(sub):
                break
            pack = i
            i += 14 + (sub[i + 13] & 7)
            continue
        size = int.from_bytes(sub[i + 4:i + 6], "big")
        pes = sub[i + 6:i + 6 + size]
        if sub[i + 3] == _PRIVATE_1 and len(pes) > 8 and pes[1] & 0x80 and pes[3 + pes[2]:][:1] == bytes([_FIRST_SUB]):
            b = pes[3:8]
            pts = (b[0] >> 1 & 7) << 30 | b[1] << 22 | b[2] >> 1 << 15 | b[3] << 7 | b[4] >> 1
            out.append((round(pts / 90), pack))
        i += 6 + size
    return out


def build_idx(header: bytes, sub: bytes) -> str:
    """꺼낸 .sub과 짝이 되는 .idx. header에서는 색상표 줄만 씀 (원본 .idx의 다른 줄이 섞여 있을 수 있음)."""
    palette = re.search(r"^[ \t]*palette:([ \t0-9a-f,]+)", header.decode("latin-1").replace("\r", "\n"),
                        re.MULTILINE | re.IGNORECASE)
    lines = [f"palette: {palette[1].strip()}"] if palette else []
    lines.append("id: --, index: 0")
    for ms, pos in _starts(sub):
        lines.append(f"timestamp: {ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}:{ms % 1000:03d}, "
                     f"filepos: {pos:09x}")
    return "\n".join(lines) + "\n"
