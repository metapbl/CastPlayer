"""빌드 전용 pysrt 대역 (D159). CastPlayer.spec의 pathex가 진짜 pysrt보다 먼저 찾는다.

pgsrip·cleanit은 import할 때 pysrt를 불러오지만 CastPlayer는 그 기능(SRT 파일 쓰기·열기)을 쓰지 않는다.
진짜 pysrt는 GPLv3라 MIT 배포본에 넣지 않으려고 이름만 있는 이것을 대신 넣는다. 쓰려고 하면 오류.
"""


class _NotBundled:
    def __init__(self, *_args: object, **_kwargs: object) -> None:
        raise RuntimeError("pysrt is not bundled (D159)")


class SubRipFile(_NotBundled):
    pass


class SubRipItem(_NotBundled):
    pass


class SubRipTime(_NotBundled):
    pass


def open(*_args: object, **_kwargs: object) -> SubRipFile:  # noqa: A001  # pysrt.open과 같은 이름
    raise RuntimeError("pysrt is not bundled (D159)")
