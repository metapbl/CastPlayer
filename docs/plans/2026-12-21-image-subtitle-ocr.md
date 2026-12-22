# 그림 자막 OCR (D146~D156)
Status: done (2026-12-22) | Started: 2026-12-21 | Source: PRD F5, §2.1·§2.3·§2.6·§4·§5 (D146~D156)

Goal: 내장 PGS와 영상 옆 `.sup`·`.idx`+`.sub` 그림 자막을 고르면(자동 선택 포함) 뒤에서 RapidOCR로 글자로 바꿔 다른 자막처럼 TV에 보인다. 컨테이너 안의 VobSub·DVB는 회색 "지원 안 함" 그대로다. 인터넷 연결 없이 동봉 모델만 쓴다.
Structure:
- `core/ocr.py` (새로) — 그림 자막 → `Cue` 목록. pgsrip의 PGS·VobSub 해석과 RapidOCR 엔진(`download=False`, `models/` 동봉 모델), 진행률·취소, 스레드 수 제한, 언어 → 모델 판단. `python -m core.ocr --fetch`로 개발자가 모델을 `models/`에 받음
- `core/subtitles.py` — 그림 자막 트랙(내장 PGS·외부 `.sup`·`.idx`) 목록, 상태 글(변환 전·변환 중·변환 실패·이 언어는 변환 못 함·지원 안 함), 자동 선택 순서, 변환 결과 캐시(`cache/subtitles`)
- `core/player.py` — `_OcrJob`(내장 자막 `_SubJob`과 같은 모양): 고르거나 자동 선택되면 시작, 다른 자막·정지·새 파일이면 취소, 끝나면 새 묶음으로 바꾸고 그 트랙이 켜져 있으면 다시 불러오기(D112)
- `ui/tracks.py`·`ui/dialogs.py`·`core/lang/*.py` — 목록 표기, 도움말 지원 형식 칩, 새 문장 5개 사전
- `requirements.txt`·`requirements.lock.txt`·`CastPlayer.spec`·`THIRD_PARTY_NOTICES.md`·`README*.md`·`.gitignore`(`models/`)
Global constraints: core는 Qt를 import하지 않는다(D003). 자막 문장은 `tr()`와 5개 사전을 같은 커밋에서(D084). README를 바꾸면 6개 언어를 같은 커밋에서(D086). 테스트는 `tools/cast_test.py`에만(D031). 자가검사 25초 이내(D157, 원래 D104의 20초). 영화 자막 데이터·실제 파일 이름을 저장소에 넣지 않는다(D041). 실행 중 네트워크 접근 없음(D154). `pip install`은 실행 전 확인(D048).
Test seam: `PlaybackController.load()`·`select_subtitle()`·`stop()`과 `SubtitleSet.tracks`/`auto_select()` (가짜 cast + 가짜 OCR 엔진). 진짜 모델은 `core.ocr`의 공개 함수에 합성 그림으로.

## Tasks
- [x] 1. 개발 환경 Python 3.13: `.venv`를 3.13으로 다시 만들고 기존 requirements + pyinstaller·pip-audit·ruff 설치, `pyrightconfig.json`의 Python 버전 확인 (D152)
  - Check: `--selftest` 160/160·20초 이내, `ruff check`·`pyright` 0건 — 동작 변경 없음(구조 작업) — 2026-12-21 3.13.17, 패키지 목록이 3.15 .venv와 같음(lock 그대로), 160/160·19.7초(같은 때 3.15는 21.6초, PC 부하 차이), ruff·pyright 0건. 옛 환경은 `.venv315`로 보관
- [x] 2. OCR 의존성·모델: requirements에 `pgsrip`(`--no-deps`, 설치 명령을 README 개발자 절에) + pgsrip·RapidOCR이 실제로 import하는 의존성, `opencv-python-headless`만. `core/ocr.py`의 `--fetch`가 세 모델(PP-OCRv6 small, PP-OCRv5 korean, cyrillic)을 `models/`에 받음. `models/`는 git 제외. lock 다시 만듦 (D153, D154) (after: 1)
  - Check: `pip list`에 `opencv-python`(headless 아닌 것) 없음, `python -m core.ocr --fetch` 뒤 `models/`에 3개 파일·SHA256 출력, `pip-audit -r requirements.lock.txt` 알려진 취약점 0 — 2026-12-21 opencv는 headless 5.1.0.95 하나(`pip check`는 pgsrip의 opencv-python 요구를 경고, 의도한 것), `--fetch`로 PP-OCRv6 small 21.2MB·korean 13.5MB·cyrillic 8.1MB(SHA256 출력), 내려받기 끈 상태로 en·ko·ru·es·ja·zh 읽음·th 못 읽음. pgsrip은 import 때 패키지 전체를 불러서 click·cleanit 등도 필요. lock은 `--no-deps` 설치용(머리 줄 영어: pip-audit가 cp949로 읽음), 기존 filelock 4.2.6 취약점 → 4.3.0으로 올림, `pip-audit --no-deps` 0건. AGENTS·보안 정책의 pip-audit 명령에 `--no-deps`. 자가검사 160/160·18.4초
- [x] 3. `core/ocr.py` 변환 함수: `.sup`/`.idx` 경로 + 언어 → `Cue` 목록, `on_progress(pct)`가 예외를 던지면 즉시 멈춤, 스레드 수 = 코어 절반(최소 1), 모델 없는 언어는 `OcrUnsupported`, 해석 실패·글자 0개는 `SubtitleError`. 결과 글자는 기존 자막처럼 이스케이프(보안 정책 §4) (D146, D151, D154, D156) (after: 2)
  - 먼저 실패하는 시험: `tools/cast_test.py`에 최소 PGS 작성기(합성 그림 → `.sup`)를 두고, Qt로 그린 "안녕하세요"·"Hello"(기울임 1개 포함) 3장을 `.sup`으로 만들어 진짜 모델로 읽음 → 같은 글자·시각. 태국어 언어 코드 → `OcrUnsupported`. 깨진 `.sup` → `SubtitleError`. 진행 콜백이 예외를 던지면 그 자리에서 멈춤
  - Check: `--selftest` 통과, 이 시험들 합쳐 3초 이내 — 2026-12-21 166/166, OCR 시험 6개 1.8초(모델 로드 포함). 합성 PGS는 cast_test의 `_write_sup`(흰 글자 1색 + 투명). offscreen Qt는 시스템 글꼴이 없어 한글이 네모로 그려짐 → `malgun.ttf`를 직접 등록. 깨진 `.sup`은 해석 예외 없이 그림 0개 → "글자를 읽지 못함"으로 같은 SubtitleError. 전체 자가검사 20.4~20.5초 → 기준을 25초로 올림(D157, Q127)
- [x] 4. 자막 목록: 내장 PGS는 고를 수 있는 그림 트랙(변환 전), 내장 VobSub·DVB·xsub는 회색 "지원 안 함", 외부 `.sup`·`.idx`(+같은 이름 `.sub`)를 외부 그림 트랙으로, 모델 없는 언어는 회색 "이 언어는 변환 못 함". 자동 선택: 외부 그 언어 → 내장 텍스트 그 언어 → 내장 그림 그 언어 → 첫 외부 → 끄기. 변환 결과 캐시는 `cache/subtitles`에 (D148, D149, D150, D154, D155) (after: 3)
  - 먼저 실패하는 시험: F5-2(고침), F5-11, F5-10의 "이 언어는 변환 못 함" 절반, F5-7 순서에 그림 자막 끼움. 캐시가 있으면 다시 변환하지 않음(가짜 엔진 호출 0회)
  - Check: `--selftest` 통과 — 2026-12-21 171/171·20.3초. `SubtitleTrack.image`·`selectable`(송출 가능 또는 "변환 전"), 변환 전 트랙은 track_id 없이 TV 트랙 목록에서 빠짐. `ocr_track()`이 캐시(`cache/subtitles`, 내장은 영상 기준·외부는 그림 파일 기준) → 없으면 내장은 ffmpeg `-c:s copy -f sup`로 꺼내 OCR(진행률 반반). 다시 열 때 캐시가 있으면 바로 송출 가능. 언어 없는(und) 그림 자막은 화면 언어 모델로 읽어 봄(D158, Q128, 173/173). 옛 GUI F5-2 시험(PGS 회색)은 VobSub로 바꿈. 내장 꺼내기 경로는 5번에서 실제 mkv로 시험
- [x] 5. 뒤에서 변환 `_OcrJob`: 그림 트랙을 고르거나 자동 선택되면 내장은 ffmpeg로 `.sup`을 꺼내고(진행률 앞 절반) OCR(뒤 절반), 목록에 "변환 중 n%", 끝나면 새 묶음으로 바꾸고 싱크값을 옮기고 그 트랙이 켜져 있으면 다시 불러오기(재생 시작 전이면 D134 규칙). 다른 자막·끄기·정지·새 파일이면 취소(남는 ffmpeg·스레드 없음), 실패는 그 트랙만 "변환 실패", 연결 끊긴 동안은 D029대로 멈추지 않음 (D147, D151) (after: 4)
  - 먼저 실패하는 시험: F5-8(화면 한국어 + 내장 PGS뿐 → 자동 선택 → 진행 알림 → 다시 불러오기 1회, 가짜 엔진), F5-9(변환 중 다른 자막 → 취소, `Get-Process ffmpeg` 증가 없음), F5-10의 "변환 실패" 절반(가짜 엔진이 예외 → 회색, 재생 계속)
  - Check: `--selftest` 통과 — 2026-12-21 179/179·20.6초. 내장 PGS를 진짜 ffmpeg로 꺼내 진짜 모델로 읽는 시험 추가(시각 1.0~2.5초 일치). 시험 mkv는 `-copyts`로 만들어야 함(없으면 ffmpeg가 .sup 입력의 첫 시각을 0으로 당겨 넣음, 꺼내는 쪽은 파일 시작 기준이라 문제없음). 변환 중 고른 트랙은 TV 자막 끔, 끝나면 `SubtitleSet.with_cues`로 새 묶음(trackId 다시 매김·싱크 옮김) → 켜져 있으면 "그림 자막 변환" 다시 불러오기(D134·끊김 보류는 기존 `_reload_for_subtitle` 경로). 정지 뒤 다시 재생하면 변환 다시 시작. 화면 알림 상태 "ocr"·"ocr_done"은 6번에서 목록 표기와 함께 다룸(지금은 진행마다 목록을 다시 채움, 그림 자막은 아직 회색). ffmpeg 남음 확인은 가짜 엔진이라 직접 못 함 — 취소 때 ffmpeg 종료는 기존 `_run_with_progress` 경로
- [x] 6. 화면: 목록 표기("변환 중 n%"·"변환 실패"·"이 언어는 변환 못 함"·그림 자막 줄 표기), 도움말 지원 형식 칩(PGS 지원, VobSub ✕ 유지), 새 문장 5개 사전 (D146, D150) (after: 5)
  - 먼저 실패하는 시험: GUI 자가검사(offscreen) — 목록 글과 회색 여부, 도움말 칩 목록, 사전에 새 키 빠짐 없음(기존 사전 검사)
  - Check: `--selftest` 통과 — 2026-12-21 183/183. 목록: "변환 중 n%"(진행 알림은 그 줄 글자만 바꿈)·"변환 전"은 고를 수 있음, "이 언어는 변환 못 함"·"변환 실패"는 회색, 변환 중인 트랙은 `subtitle_key`로 선택 표시. 변환한 그림 자막은 다른 자막처럼 "형식·n줄". 도움말: sup·idx·PGS 지원 칩 + "그림 자막은 글자로 바꿔 보냄", ✕ VobSub + "영상 안의 VobSub·DVB는 안 됨"(옛 "그림 자막은 안 됨" 키 삭제). 상태줄에 변환 진행률은 넣지 않음(목록에 있음)
- [x] 7. 배포 준비: `CastPlayer.spec`에 `models/`·onnxruntime 넣기, `THIRD_PARTY_NOTICES.md`(pgsrip·onnxruntime MIT, RapidOCR·opencv·PP-OCR 모델 Apache-2.0, 모델 파일 이름·SHA256), README 6개 언어(지원 형식, 한계: 말줄임표 누락·컨테이너 안 VobSub 미지원·변환 시간, 개발자 설치 명령) (D146, D151, D153, D154) (after: 6)
  - Check: 빌드(실행 전 확인) → `dist\CastPlayer`에 모델 3개·onnxruntime DLL 있음, 시험 흔적(`bin`·`logs`·`cache`·`config.json`) 없음, 빌드 exe에서 OCR이 도는지는 8번 실기기 ⑦에서 빌드본으로 확인, zip 크기 기록. README 6개 언어가 같은 절 구성(readme.md §6) — 2026-12-22 빌드 오류 없음, 모델 3개·`onnxruntime.dll` 있음, 시험 흔적 없음, pip-audit 0건, 폴더 약 349MB·zip 155.6MB(1.4.0은 55.3MB, opencv 본체 86MB가 가장 큼). 안 쓰는 rapidocr 기본 모델 30MB·opencv ffmpeg DLL 39MB 제외. 같은 spec으로 만든 콘솔 exe에서 한·영·러 합성 `.sup` 읽음 — babelfish 변환기·패키지 버전 정보 누락을 여기서 찾아 고침(R§4 T29). pysrt(GPLv3)는 빈 대역(D159). 고지는 `Analysis-00.toc`에서 뽑은 목록. 자가검사 183/183·21.3~21.9초(재시작 직후 첫 실행은 30.6초, OCR 시험 6.3초로 시간 기준만 실패)
- [x] 8. Acceptance — PRD F5 인수 기준 전체와 성공 기준 — 자동 시험·스펙 검토까지 끝냄. 다시 빌드와 실기기 F5-12는 `2026-12-22-vobsub.md` 5·6번으로 옮김 (D164)
  - Check: 전체 시험 `.venv\Scripts\python -m tools.cast_test --selftest --log` 통과·25초 이내 | Device: F5-12 — 한국어 PGS 영화를 GUI로 열어(로그 기록 켬) ① 목록에서 PGS가 고를 수 있게 보임 ② 자동 선택되고 "변환 중 n%"가 오름 ③ 약 1분 안에 TV에 자막이 텍스트 자막과 같은 모양(투명 배경·흰 글자·검은 테두리)으로 뜸 ④ 대사와 시각이 맞음 ⑤ 크기·싱크 조절이 됨 ⑥ 다른 자막으로 바꾸고 다시 PGS로 오면 바로 켜짐(캐시) ⑦ 빌드한 exe로 영어 PGS 영화도 같음
  - Spec review: 문맥 없는 subagent에게 이 계획 파일, PRD F5 절, `git diff {계획 시작 커밋}..`을 주고 빠진 것·요청 없이 더한 것·잘못 구현한 것을 받음
  - 2026-12-22 스펙 검토 결과: 빠진 것 1(여러 언어가 든 `.idx`는 첫 언어만 — 다음 VobSub 세션에서, D160), 더한 것 없음, 잘못 구현 13. 재현 시험을 먼저 넣고(12개 추가) 고침: 텍스트 추출이 끝나면 다른 자막이 켜짐(T31), m2ts 시각(T30), 취소가 첫 자막까지 늦음, 임시 .sup 겹침, 취소한 줄의 "변환 중 n%" 남음, 실패 트랙 재변환, 불필요한 다시 불러오기, 3글자 언어 코드, 화면 언어별 캐시, pgsrip 없을 때 영상이 안 열림, README의 자동 선택 문구. 자가검사 195/195·22.6초. 남김: 변환 취소 직후 종료하면 임시 .sup이 남을 수 있음(다음 종료 때 지워짐). 고친 코드로 다시 빌드 필요

## Self-review
- PRD features missing: none (F5 그림 자막, §2.3 컨테이너 안 VobSub 지원 안 함, §2.6 라이선스, §4 Python 3.13·OCR, §5 모델 동봉, 보안 정책 OCR 줄·모델 출처)
- Acceptance criteria not turned into tests: F5-12 → TV 화면 모양·실제 대사 정확도는 TV와 실제 영화가 필요해 실기기
- Order dependencies: 2 after 1, 3 after 2, 4 after 3, 5 after 4, 6 after 5, 7 after 6
- 위험: 자가검사 시간(진짜 모델 로드 약 1~2초 예상, 3번에서 실측), pgsrip `--no-deps` 설치 뒤 pgsrip이 실제로 import하는 모듈 누락(2번에서 import 시험으로 확인), 빌드에 onnxruntime DLL 누락(7번)
