# Third-party notices

CastPlayer는 MIT 라이선스입니다([LICENSE](LICENSE)). 실행 파일(Releases zip)에는 아래 구성 요소가 함께 들어 있고, 각 구성 요소는 자기 라이선스를 따릅니다.
CastPlayer is MIT-licensed ([LICENSE](LICENSE)). The executable (Releases zip) bundles the components below, each under its own license.

**ffmpeg와 ffprobe는 들어 있지 않습니다.** 사용자가 따로 설치합니다.
**ffmpeg and ffprobe are not included.** Users install them separately.

## Components

이 목록은 2026-12-22 빌드(PyInstaller 6.22.3, Python 3.13.17)에 실제로 들어간 것을 기준으로 합니다.
This list reflects what is actually bundled in the 2026-12-22 build (PyInstaller 6.22.3, Python 3.13.17).

| Component | Version | License | Source |
|---|---|---|---|
| PySide6 (Qt for Python) and Qt 6 libraries | 6.12.0 | LGPL-3.0-only | https://pyside.org · https://code.qt.io |
| shiboken6 | 6.12.0 | LGPL-3.0-only | https://pyside.org |
| zeroconf | 0.151.5 | LGPL-2.1-or-later | https://github.com/python-zeroconf/python-zeroconf |
| PyChromecast | 14.0.10 | MIT | https://github.com/home-assistant-libs/pychromecast |
| protobuf | 7.36.2 | BSD-3-Clause | https://github.com/protocolbuffers/protobuf |
| ifaddr | 0.2.0 | MIT | https://github.com/pydron/ifaddr |
| requests | 2.34.2 | Apache-2.0 | https://github.com/psf/requests |
| urllib3 | 2.8.0 | MIT | https://github.com/urllib3/urllib3 |
| idna | 3.20 | BSD-3-Clause | https://github.com/kjd/idna |
| certifi | 2026.10.19 | MPL-2.0 | https://github.com/certifi/python-certifi |
| charset-normalizer | 3.5.2 | MIT | https://github.com/jawah/charset_normalizer |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause | https://github.com/pypa/packaging |
| setuptools (pkg_resources, with its vendored packages) | 84.2.1 | MIT | https://github.com/pypa/setuptools |
| onnxruntime | 1.32.0 | MIT | https://github.com/microsoft/onnxruntime |
| RapidOCR (`rapidocr`) | 3.10.1 | Apache-2.0 | https://github.com/RapidAI/RapidOCR |
| PP-OCR models (see [OCR models](#ocr-models)) | PP-OCRv6, PP-OCRv5 | Apache-2.0 | https://github.com/PaddlePaddle/PaddleOCR |
| pgsrip | 0.4.0 | MIT | https://github.com/ratoaq2/pgsrip |
| OpenCV (`opencv-python-headless`, without its FFmpeg DLL) | 5.1.0.95 | Apache-2.0 | https://github.com/opencv/opencv-python |
| NumPy (with OpenBLAS, BSD-3-Clause) | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | https://github.com/numpy/numpy |
| Pillow | 13.0.0 | MIT-CMU | https://github.com/python-pillow/Pillow |
| Shapely | 2.2.0 | BSD-3-Clause | https://github.com/shapely/shapely |
| GEOS (`geos*.dll`, part of Shapely) | bundled with Shapely 2.2.0 | LGPL-2.1 | https://github.com/libgeos/geos |
| pyclipper | 1.4.0 | MIT | https://github.com/fonttools/pyclipper |
| PyYAML | 6.0.5 | MIT | https://github.com/yaml/pyyaml |
| OmegaConf | 2.4.0 | BSD-3-Clause | https://github.com/hydra-ecosystem/omegaconf |
| babelfish | 0.6.1 | BSD-3-Clause | https://github.com/Diaoul/babelfish |
| cleanit | 0.5.1 | Apache-2.0 | https://github.com/ratoaq2/cleanit |
| trakit | 0.6.0 | MIT | https://github.com/ratoaq2/trakit |
| rebulk | 6.0.4 | MIT | https://github.com/Toilal/rebulk |
| pytesseract (Python wrapper only, Tesseract is not included) | 0.3.13 | Apache-2.0 | https://github.com/madmaze/pytesseract |
| click | 8.5.1 | BSD-3-Clause | https://github.com/pallets/click |
| colorama | 0.4.6 | BSD-3-Clause | https://github.com/tartley/colorama |
| colorlog | 6.12.0 | MIT | https://github.com/borntyping/python-colorlog |
| tqdm | 4.70.2 | MPL-2.0 AND MIT | https://github.com/tqdm/tqdm |
| appdirs | 1.4.4 | MIT | https://github.com/ActiveState/appdirs |
| chardet | 7.7.0 | 0BSD | https://github.com/chardet/chardet |
| defusedxml | 0.7.1 | PSF-2.0 | https://github.com/tiran/defusedxml |
| jsonschema | 4.26.0 | MIT | https://github.com/python-jsonschema/jsonschema |
| jsonschema-specifications | 2025.9.1 | MIT | https://github.com/python-jsonschema/jsonschema-specifications |
| referencing | 0.37.0 | MIT | https://github.com/python-jsonschema/referencing |
| rpds-py | 2026.9.1 | MIT | https://github.com/crate-py/rpds |
| attrs | 26.1.0 | MIT | https://github.com/python-attrs/attrs |
| tomli | 2.5.0 | MIT | https://github.com/hukkin/tomli |
| Python runtime and standard library | 3.13.17 | PSF-2.0 | https://www.python.org |
| OpenSSL (`libssl-3*.dll`, `libcrypto-3*.dll`, part of Python) | 3.5.9 | Apache-2.0 | https://www.openssl.org |
| libffi (`libffi-8.dll`, part of Python) | 3.x | MIT | https://github.com/libffi/libffi |
| Microsoft Visual C++ Runtime (`VCRUNTIME140*.dll`, `MSVCP140*.dll`) | 14.x | Microsoft Visual C++ Redistributable license | https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist |
| PyInstaller bootloader | 6.22.3 | GPL-2.0-or-later with bootloader exception | https://github.com/pyinstaller/pyinstaller |

Python에 함께 들어 있는 라이브러리(bzip2, xz/lzma, expat, mpdecimal, zstd 등)의 고지는 Python 라이선스 문서를 따릅니다: https://docs.python.org/3/license.html
Notices for libraries that ship with Python (bzip2, xz/lzma, expat, mpdecimal, zstd and others) are in the Python license document: https://docs.python.org/3/license.html

PyInstaller 부트로더 예외에 따라, 부트로더와 결합해 배포해도 CastPlayer에는 GPL이 적용되지 않습니다.
Under the PyInstaller bootloader exception, distributing CastPlayer with the bootloader does not place CastPlayer under the GPL.

pysrt(GPLv3)는 들어 있지 않습니다. pgsrip과 cleanit이 import할 때 찾는 이름만 있는 빈 모듈(`tools/build_stubs/pysrt.py`, CastPlayer 코드)을 대신 넣었습니다.
pysrt (GPLv3) is not included. An empty module (`tools/build_stubs/pysrt.py`, CastPlayer code) stands in for the names pgsrip and cleanit import.

## OCR models

그림 자막 OCR 모델입니다. RapidOCR 공식 배포처에서 받은 ONNX 파일을 고치지 않고 `_internal\models\`에 넣었습니다.
Models for image subtitle OCR: unmodified ONNX files from the official RapidOCR distribution, placed in `_internal\models\`.

Source: `https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/`

| File | Path at the source | SHA256 |
|---|---|---|
| `PP-OCRv6_rec_small.onnx` | `PP-OCRv6/rec/` | `6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884` |
| `korean_PP-OCRv5_rec_mobile.onnx` | `PP-OCRv5/rec/` | `cd6e2ea50f6943ca7271eb8c56a877a5a90720b7047fe9c41a2e541a25773c9b` |
| `cyrillic_PP-OCRv5_rec_mobile.onnx` | `PP-OCRv5/rec/` | `90f761b4bfcce0c8c561c0cb5c887b0971d3ec01c32164bdf7374a35b0982711` |

Apache License 2.0: https://www.apache.org/licenses/LICENSE-2.0

## LGPL components (PySide6, Qt, shiboken6, zeroconf, GEOS)

- 이 구성 요소들은 실행 파일 안에 합쳐 넣지 않고, `_internal\` 폴더에 별도 파일(Qt DLL, `.pyd`, 파이썬 모듈)로 들어 있습니다. 사용자는 같은 인터페이스의 수정 버전으로 바꿔 넣어 CastPlayer를 실행할 수 있습니다.
  These components are not merged into the executable. They are separate files (Qt DLLs, `.pyd` files, Python modules) in the `_internal\` folder, and users may replace them with modified versions that keep the same interface.
- CastPlayer의 소스 코드 전체는 이 저장소에 있으므로, 다른 버전의 라이브러리로 직접 빌드할 수도 있습니다 (`CastPlayer.spec`, README의 "소스에서 실행").
  The full CastPlayer source is in this repository, so you can also rebuild it against other library versions (`CastPlayer.spec`, "From source" in the README).
- 라이브러리 소스: Qt https://code.qt.io , PySide6·shiboken6 https://code.qt.io/cgit/pyside/pyside-setup.git , zeroconf https://github.com/python-zeroconf/python-zeroconf , GEOS https://github.com/libgeos/geos
  Library sources are at the links above.
- 라이선스 전문: LGPL-3.0 https://www.gnu.org/licenses/lgpl-3.0.html , LGPL-2.1 https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html , GPL-3.0(LGPL-3.0이 참조) https://www.gnu.org/licenses/gpl-3.0.html
  Full license texts are at the links above.

## Icon

`assets/cast.ico`는 CastPlayer 저장소 소유자가 제공한 것으로, CastPlayer와 함께 MIT 라이선스로 배포합니다.
`assets/cast.ico` was provided by the CastPlayer repository owner and is distributed with CastPlayer under the MIT License.
