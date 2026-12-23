# 주제별 도움말과 macOS 소스 실행 (D168~D173)
Status: done | Started: 2026-12-23 | Source: PRD F9(F9-20·23~25), F11, §2.1·§2.3·§2.6·§5·§6 (D168~D173)

Goal: F1을 누르면 주제 8개짜리 도움말 창이 뜨고, 열어 둔 채 본 창을 쓸 수 있다. macOS 14 이상에서 README 순서대로 설치해 `python main.py`로 실행하면 Windows처럼 TV로 송출된다(그림 자막은 macOS 15 이상 + Apple Silicon에서만). 끝나면 1.5.0 배포물이 준비된다.
Structure:
- `ui/help.py` (새로) — 주제 목록, 글, 비모달 창. `ui/dialogs.py`의 도움말 부분(`SHORTCUTS`·`MODES`·`HELP_QSS`·`build_help`·`show_help`와 칩 함수)은 지움
- `ui/menus.py` — 메뉴 "정보" → "도움말", macOS 메뉴 역할(정보·종료)
- `ui/main_window.py` — 도움말 창 하나 유지, 언어·테마 바뀔 때 다시 그림, 로그 폴더 열기, 아이콘
- `ui/macos.py` (새로) — 도움말 메뉴를 시스템에 등록 (`setHelpMenu:`, GainDB의 방식. 저작권자가 같아 MIT로 다시 씀)
- `requirements.txt` — 그림 자막 패키지에 설치 조건 (D173)
- `.github/workflows/macos.yml` (새로) — 손으로 시작, 읽기 권한만, 자가검사와 화면 캡처
- `tools/cast_test.py`, `core/lang/*.py`, `README*.md`, `docs/images/`, `AGENTS.md`
Global constraints: core는 Qt를 import하지 않는다(D003). 화면 문장은 `tr()`와 5개 사전을 같은 커밋에서(D084), README는 6개 언어를 같은 커밋에서(D086). 테스트는 `tools/cast_test.py`에만(D031). 자가검사 25초 이내(D157, 지금 22~24초 → 새 시험은 모두 합쳐 0.5초 안). 새 의존성 없음. Windows에서 보이는 것은 도움말과 메뉴 이름 말고는 바뀌지 않음. push·빌드·TV 송출은 실행 전에 묻는다(D048). 문서·캡처에 사용자 경로·기기 이름을 남기지 않는다(D041).
Test seam: 화면 없는 Qt로 띄운 `MainWindow`(가짜 TV)의 메뉴·F1과 그 결과로 뜬 창. macOS 전용 동작은 `sys.platform`과 외부 명령을 가로채 Windows에서 먼저 보고, 실제 동작은 GitHub 실행기와 실기기에서 본다.

## Tasks
- [x] 1. 도움말 창의 틀: 왼쪽 주제 목록 + 오른쪽 글, 비모달, 메뉴 이름 — `ui/help.py > HelpWindow`, `ui/menus.py`, `ui/main_window.py` (D168, D172)
  - 먼저 실패하는 시험 F9-20(고침)·F9-24: F1로 열림, 본 창이 막히지 않음, 두 번 열어도 하나, 대화상자가 떠 있으면 안 열림, Esc로 닫힘, 본 창을 닫으면 함께 닫힘, 언어·테마를 바꾸면 글과 색이 바뀌고 고른 주제 유지
  - 이 작업에서는 지금 있는 내용(송출 방식, 지원 형식, 단축키)만 세 주제의 글로 옮김. 단축키 글자는 앱에 등록된 키에서 `NativeText`로 읽음(F9-23의 확장자·단축키 부분)
  - Check: `.venv\Scripts\python -m tools.cast_test --selftest` → 전부 통과. 라이트·다크 창을 그림으로 확인 — 2026-12-23 209/209, 두 테마 확인
- [x] 2. 도움말 글 8개 주제와 번역 — `ui/help.py > 주제 글`, `core/lang/*.py` 5개 (after: 1)
  - 순서(help.md §4): 한국어 글 작성 → 문장마다 동작·숫자를 코드와 대조(문맥 없는 subagent, 코드 위치를 적음) → 실제 창 그림으로 사용자 승인(F9-25) → 승인된 글로 5개 언어 번역 → 커밋
  - 꼭 넣을 것: 화면에 안 보이는 기능(끌어다 놓기, Shift+클릭), 원본 파일을 바꾸지 않는다는 것, 로그가 다시 켜면 지워지는 것, 정지하면 TV 앱이 끝나는 것, ffmpeg 설치와 방화벽은 README 해당 절로 링크
  - 화면 이름은 글에 직접 쓰지 않고 그 화면의 번역 키를 끼워 넣음
  - 먼저 실패하는 시험 F9-23: 6개 언어에서 모든 주제가 열림, 한글이 남지 않음, 글 속 이름이 실제 창·메뉴에서 읽은 글자와 같음, 링크의 절이 그 언어 README에 있음. 창 높이가 화면 안(F9-25의 자동으로 볼 수 있는 부분)
  - Check: `--selftest` 통과 | 사용자: 실제 창 그림의 한국어 글 승인 — 2026-12-23 대조에서 틀린 문장 1개·오해할 문장들 고침, 사용자 승인, 6개 언어 창 그림 확인
- [x] 3. macOS에서 실행되게 고침 — `ui/macos.py`, `ui/main_window.py > _open_logs, 아이콘`, `ui/menus.py > 역할`, `core/paths.py > _find_tool`, `main.py > ffmpeg 안내`, `requirements.txt` (after: 1)
  - 먼저 실패하는 시험(플랫폼을 가로챔): F11-3 로그 폴더는 `open`으로 엶, F11-4 그림 자막 패키지가 없으면 그 트랙만 "지원 안 함", `bin/ffmpeg`(확장자 없음)를 찾음, Segoe 글꼴이 없으면 아이콘이 글꼴 글자가 아니라 그림으로 나옴
  - 아이콘: Windows는 지금 글꼴 그대로. macOS는 Qt의 시스템 아이콘(`QIcon.fromTheme`)을 쓰고, 없는 것(10초 앞뒤)은 직접 그림
  - requirements: rapidocr·onnxruntime에 조건 `sys_platform != "darwin" or (platform_machine == "arm64" and platform_release >= "24")` (macOS 15 = Darwin 24). Windows에서 설치되는 목록은 그대로인지 확인
  - Check: `--selftest` 통과, 조건식을 Windows·Intel Mac·Apple Silicon 14·15 값으로 계산해 기대와 같음 — 2026-12-23 조건식 6가지(26 포함) 맞음. 아이콘은 Windows에서 플랫폼만 바꿔 그림으로 확인, 실제 macOS 모양은 4번에서
- [x] 4. GitHub macOS 실행기에서 자가검사와 캡처 — `.github/workflows/macos.yml`, `tools/cast_test.py > 플랫폼별 부분` (D171) (after: 2, 3)
  - 자가검사의 Windows 전용 부분을 고침: 시험용 한글 글꼴 경로, 창 폭 측정(D141), `.exe` 이름. 건너뛴 항목은 이유와 함께 표시. 시간 제한 시험은 개발 PC에서만 판정
  - 실행기: Apple Silicon, Python 3.13, `brew install ffmpeg`, README의 설치 명령 그대로, 자가검사, 실제 화면(cocoa)으로 본 창·도움말 창을 6개 언어·라이트·다크로 캡처, 도움말 메뉴 등록 결과 확인
  - push가 필요하므로 실행 전에 묻는다. 실행기에서 나온 실패를 고칠 때마다 다시 push하는 것도 그때 함께 묻는다
  - Check: 실행기에서 자가검사 전부 통과(F11-1, 그림 자막 변환 포함), 캡처를 보고 아이콘·글자 깨짐 없음(F11-2). Windows `--selftest` 통과
  - 결과(커밋 57b6b7d): macOS 26 Apple Silicon 214/214(실행 51330983820), macOS 15 Intel 174/174(실행 51330917570, 그림 자막 시험은 건너뜀), Windows 216/216. 캡처에서 찾은 검은 꺼진 버튼·아이콘 모양을 고침(T33). pychromecast 고정(D174), Intel용 ffmpeg는 evermeet.cx(D175)
- [x] 5. README 6개 언어와 그림 — `README*.md`, `docs/images/`, `tools/cast_test.py > 그림 만들기` (after: 2, 4)
  - 요구 사항에 macOS 14 이상(소스 실행만, 그림 자막은 15 이상 + Apple Silicon), macOS 설치 순서, F1 설명, Mac 단축키(⌘). `AGENTS.md`의 첫 줄·구조도 맞춤
  - 다크 GIF는 한국어 화면이라 메뉴 이름이 바뀜 → 다시 만들고 파일 이름의 버전을 올림
  - Check: readme.md §6 점검(절 구성·링크·그림), 6개 README의 설치 명령이 같음, 자가검사의 도움말 링크 시험 통과
  - 결과: 절 수·설치 명령이 6개에서 같음, GIF v4 두 개 각 0.7MB 이하, 도움말 링크 시험 통과
- [x] 6. 1.5.0 준비 — `ui/dialogs.py > APP_VERSION`, `THIRD_PARTY_NOTICES.md` (after: 5)
  - 버전 1.5.0, pip-audit(D167의 1건 말고 0건, Pillow의 고친 버전이 있으면 올릴지 물음), 빌드(실행 전 확인), zip
  - Check: 빌드 오류 없음, 모델 3개, 시험 흔적 없음, 시험 exe가 PGS·VobSub를 읽음, 저장소와 exe의 개인 정보 점검(D054) 0건, zip 크기 기록
  - 결과: 빌드 오류 없음, 모델 3개, 시험 흔적 없음, 같은 spec의 시험 exe가 PGS·VobSub 글자를 읽음, 개인 정보 0건, 폴더 353MB·zip 160.4MB. 실기기 시험 중 사용자 의견으로 지원 형식 표·용어 통일(D176) 뒤 다시 빌드함. pip-audit는 D167의 1건뿐(고친 버전 없음). MP3 음성을 HLS로 보낼 때의 표시를 "AAC 2ch로 변환"으로 고침
- [x] 6b. macOS 앱을 한 줄로 빌드 — `tools/build_macos.sh`, `CastPlayer.spec`, `core/paths.py`, README 6개 (D177) (after: 6)
  - Check: `--selftest` 통과(F11-6 저장 위치) | 두 macOS 실행기에서 빌드·실행·종료(F11-6) | Windows 1.5.0 다시 빌드
  - 결과: Intel macOS 15 통과(실행 51364804413, 자가검사 178/178, 빌드·실행·종료·설정 유지). 창이 70초 늦게 뜨던 것을 고침(T35). Windows 다시 빌드 끝(자가검사 220/220). Apple Silicon macOS 15 통과(실행 51376134772: 빌드·실행·종료, 빌드한 앱이 그림 자막을 읽음). 자가검사는 218개 중 1개가 시험 쪽 문제(실제 Homebrew의 ffmpeg를 찾음)라 고침, Mac에서 다시 확인할 것. ffmpeg·Homebrew는 실행기에 이미 있었음. Intel용 ffmpeg는 SHA-256 대조를 넣음(실행기 확인 전)
- [x] 7. Acceptance — PRD F9-20·23·24·25, F11-1~5 (after: 6)
  - Check: 전체 시험 `.venv\Scripts\python -m tools.cast_test --selftest --log` 통과·25초 이내
  - Spec review: 문맥 없는 subagent에게 이 계획 파일, PRD F9·F11 절, `git diff {계획 시작 커밋}..`을 주고 빠진 것·요청 없이 더한 것·잘못 구현한 것을 받음. 실기기 시험 전에 함. 고친 것이 있으면 6번의 빌드를 다시 함
  - Spec review 결과(빌드 전에 함): 코드 버그 0건. README의 Python 3.13 설치 누락(Apple Silicon·Intel), OCR 시간, fn 키, CPU 재인코딩, AI 번역 안내를 고침. 남긴 것: 도움말 글에 macOS 로컬 네트워크 권한 없음(README에는 있음), 방화벽 문장이 Windows 기준
  - Device (Windows, 빌드한 exe): ① F1로 도움말이 뜨고 본 창을 계속 쓸 수 있음 ② 주제 8개가 읽히고 다크·라이트가 자연스러움 ③ 썸네일이 뜬 뒤에도 긴 파일 이름 끝이 보임 — 2026-12-24 다시 빌드한 1.5.0에서 3개 모두 예
  - Device (macOS 26, Intel, VMware 가상 머신에 새로 설치, 빌드한 앱, 로그 기록 켬): ① README의 한 줄로 앱이 빌드되고 켜짐 ② 기기가 검색되고 연결됨 ③ 재생·탐색·텍스트 자막·정지가 Windows와 같음 ④ 그림 자막은 회색 "지원 안 함" ⑤ F1로 도움말, ⇧⌘/로 도움말 메뉴가 펼쳐짐(언어를 바꾼 뒤에도) ⑥ 아이콘·한글이 깨지지 않음 ⑦ 로그 폴더 열기가 Finder로 열림 ⑧ 종료 뒤 `pgrep ffmpeg`에 아무것도 없음 — 2026-12-24 macOS 26(Intel, VMware, 새 설치)에서 8개 모두 예. 텍스트·그림 자막을 넣은 mkv로 확인. fn+F1은 PC 키보드라 반응 없음(F1은 됨). 의견: 꺼진 "로그 기록"이 켜고 끄는 메뉴인지 알아보기 어려움
  - 통과하면 GitHub Releases 공개 글을 보여 주고 공개 여부를 묻는다
  - 결과: 최신 소스(39bd3c6)로 Intel macOS 15 179/179(실행 51384685498), Apple Silicon macOS 26 219/219(실행 51390383632), 두 곳 모두 앱 빌드·실행·종료 통과. 2026-12-24 1.5.0 공개. 미확인: Apple Silicon의 TV 재생, ffmpeg가 없는 Apple Silicon에서의 설치

## Self-review
- PRD features missing: none (F9 도움말, F11, §2.3 `.app` 안 함, §5·§6 macOS)
- Acceptance criteria not turned into tests: F9-25 → 글이 읽기 쉬운지는 사람 판단. F11-2 → 캡처를 눈으로 봄. F11-5 → 실제 TV·Mac 필요
- Order dependencies: 2·3 after 1, 4 after 2·3, 5 after 2·4, 6 after 5, 7 after 6. 2번이 사용자 승인을 기다리는 동안 3번을 할 수 있음
- 위험: Intel Mac에서 zeroconf를 소스로 설치할 때 컴파일러가 필요할 수 있음(7번 Mac ①에서 드러남, 필요하면 README에 한 줄 추가). macOS의 시스템 아이콘 이름은 문서로만 확인한 것이라 4번 캡처에서 확인
