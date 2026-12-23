# PyInstaller onedir, 콘솔 창 없음 (D014, D043). 빌드: .venv\Scripts\pyinstaller.exe --noconfirm CastPlayer.spec
# ffmpeg·ffprobe는 넣지 않는다 (D042). config.json·logs·cache·bin은 exe 옆에 실행 중 생긴다.
import glob
import re
import shutil
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

# 그림 자막 OCR 모델 (D154): python -m core.ocr --fetch로 받은 3개를 _internal\models에 (core.paths.models_dir)
MAC = sys.platform == 'darwin'          # .app은 자기 Mac에서 쓰려고 빌드함: tools/build_macos.sh (D177)
sys.path.insert(0, SPECPATH)
from core import ocr                    # noqa: E402
OCR = ocr.available()                   # Intel Mac·macOS 14에는 OCR 패키지가 없음 (D173)
assert OCR or MAC, 'OCR 패키지 없음: requirements.txt와 pgsrip을 설치'
assert not OCR or len(glob.glob('models/*.onnx')) == 3, 'models/ 없음: .venv\\Scripts\\python -m core.ocr --fetch'
# OCR 패키지의 설정 파일(yaml·json)과 버전·등록 정보(import 때 읽음: trakit 버전, babelfish 변환기)
# rapidocr이 함께 둔 기본 모델(onnx 30MB)은 쓰지 않음: pgsrip은 글자 인식만, 모델은 models\에서
OCR_PKGS = ('rapidocr', 'pgsrip', 'babelfish', 'cleanit', 'trakit')
ocr_datas = [] if not OCR else [('models/*.onnx', 'models')] + [d for p in OCR_PKGS for d in (*collect_data_files(p, excludes=['**/*.onnx']), *copy_metadata(p))]
a = Analysis(['main.py'], pathex=['tools/build_stubs'],                  # pysrt(GPLv3) 대신 빈 대역 (D159)
             datas=[('assets/cast.ico', 'assets'),          # 창 아이콘 (core.paths.asset_path)
                                 *ocr_datas],
             hiddenimports=collect_submodules('babelfish'))   # 변환기는 등록 정보로 늦게 import됨 (없으면 변환 실패)
assert all('build_stubs' in src for name, src, kind in a.pure if name == 'pysrt'), '진짜 pysrt(GPLv3)가 들어감'
# opencv의 동영상 입출력용 ffmpeg(39MB)는 그림 자막 OCR에 쓰지 않음 (cv2는 그림 배열만 다룸)
a.binaries = [b for b in a.binaries if 'opencv_videoio_ffmpeg' not in b[0]]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='CastPlayer',
    console=False,
    icon='assets/cast.ico',   # exe 파일 아이콘 (D066)
)
coll = COLLECT(exe, a.binaries, a.datas, name='CastPlayer')

if MAC:
    version = re.search(r'APP_VERSION = "(.+?)"', open('ui/dialogs.py', encoding='utf-8').read()).group(1)
    app = BUNDLE(coll, name='CastPlayer.app', icon='assets/cast.ico', version=version,
                 bundle_identifier='io.github.metapbl.castplayer',
                 info_plist={
                     'LSMinimumSystemVersion': '14.0',
                     # 로컬 네트워크 허용 창에 보이는 이유, 검색하는 서비스 (T34)
                     'NSLocalNetworkUsageDescription': 'CastPlayer finds your TV on the local network and sends video to it.',
                     'NSBonjourServices': ['_googlecast._tcp'],
                 })
else:
    # 배포물에 라이선스·고지·설명(README 6개 언어)을 exe 옆에 둔다 (MIT·LGPL 고지, D067, D087)
    for doc in ('LICENSE', 'THIRD_PARTY_NOTICES.md', *glob.glob('README*.md')):
        shutil.copy(doc, f'{DISTPATH}/CastPlayer/{doc}')
