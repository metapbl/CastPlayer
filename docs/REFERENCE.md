# REFERENCE — CastPlayer
<!-- 필요할 때 검색해 읽는다. 참조는 R§n, 코드 위치는 파일 > 함수. -->
<!-- 출처: docs/legacy/claude.md §5~8 (2026-10-23 adopt). 코드와 다르면 코드가 사실이다. -->

## R§1 아키텍처
- 흐름: 파일 열기 → `probe` → `planner.make_plan`(DIRECT/REMUX/TRANSCODE) → `keyframes`(REMUX, 캐시) → `subtitles.load_subtitles` → `PlaybackController.play` → `MediaServer`에 리소스 등록 → `CastManager.play_media` → 수신기가 HTTP로 가져감
- DIRECT는 원본 mp4를 `/media/<token>`로, REMUX·TRANSCODE는 `HlsSession`이 ffmpeg 1개의 fMP4 출력을 조각으로 나눠 `/hls/<token>/`로, 자막은 `/sub/<token>/<trackId>.vtt`
- 스레드: pychromecast 소켓 스레드(콜백) · `cast-worker`(블로킹 명령 큐) · `TaskRunner`(불러오기·음성 변경, 1개) · Qt 메인. 콜백은 `ui/bridge.py`가 Signal로 넘긴다
- 시작 순서 (`main.py > main`): AppConfig.load → 로그 → QApplication → ffmpeg 확인 → EncoderDetector.start → MediaServer.start → CastBridge → CastManager → PlaybackController → MainWindow. 종료: `cm.shutdown → ctrl.shutdown → server.stop`

### 모듈
- `core/paths.py` — `app_dir()`(frozen이면 exe 폴더), `bin_dir`, `ffmpeg_path`, `ffprobe_path`, `config_path`, `cache_dir`. 로그 폴더 함수는 없고 `main.py`·`main_window._open_logs`가 `app_dir()/"logs"`를 직접 씀
- `core/config.py` — `AppConfig`(server_port 8765, last_device_uuid/name/host, known_hosts, volume, subtitle_scale, auto_connect, debug_log). `known_hosts`는 사용자가 추가한 IP만, `last_device_host`는 mDNS 실패 시 힌트
- `core/proc.py` — `NO_WINDOW`, `bind_to_job`(Job Object KILL_ON_CLOSE)
- `core/media_server.py` — `FileResource`(Range 지원), `HlsResource`(get(name)→(data, mime)|None), `register(res, prefix) -> "/prefix/<token>"`. CORS, `SLOW_SEND`=5초 넘는 조각 전송은 "← 느림"
- `core/cast_manager.py` — pychromecast 래퍼
  - 상수: `CONNECT_TIMEOUT`=15, `CMD_TIMEOUT`=5, `READY_WAIT`=5, `LOAD_WAIT`=15, `CLOSE_LOAD_WAIT`=3
  - 공개 명령(큐, 비동기): connect, disconnect, play_media, pause, resume, seek, set_subtitle, set_text_style, check_session, stop, set_volume, set_muted
  - `_do_connect`: `get_chromecast_from_cast_info(tries=3, retry_wait=2, timeout=10)` — 끊긴 뒤 재접속에도 쓰임. 맨 앞에서 `_lost = None`
  - `_do_play` → `_wait_loaded`: LOAD 응답 또는 새 세션 번호를 기다림 (`block_until_active` 쓰지 않음)
  - 끊김 기록 `_on_conn_status`: `_last_point`(활성 상태일 때만 갱신) → LOST 때 `_lost_point=(위치, 일시정지)`, 연달아 끊기면 처음 값 유지. DISCONNECTED("다시 연결 포기")면 `drop()`
  - `check_session`: `_wait_rx_ready` → `_judge`(수신 앱·세션·contentId 확인) → 살아 있으면 요청 상태 복원
  - `rescan`: 연결이 없으면 브라우저·zeroconf를 새로 띄움 → 목록이 비었다가 mDNS 응답으로 채워짐
- `core/planner.py` — `COPY_AUDIO={aac, mp3}`, `pick_audio`(None이면 default 플래그 → 첫 트랙), `make_plan`(규칙은 PRD §3 F2)
- `core/probe.py` — `probe() -> MediaInfo`, `check_pts_order`(B프레임 h264/hevc 앞 5초 pts가 저장 순서대로만 증가하면 `pts_broken`)
- `core/encoders.py` — nvenc → qsv → amf → libx264 감지(720p 0.5초 시험, 20초 제한)
- `core/keyframes.py` — ffprobe compact 출력을 이름으로 파싱, 98% 이상 읽으면 사용 (디스크 캐시 없음, D103)
- `core/transcoder.py` — `build_args`(`-copyts -start_at_zero`, 영상 복사 탐색 +0.25초, `MOVFLAGS`=frag_keyframe+empty_moov+default_base_moof+frag_discont+delay_moov, `-use_editlist 0`), `FFmpegProcess`(1회 실행, stderr 마지막 20줄)
- `core/hls.py` — `SEG_LEN`=6, `WAIT_AHEAD`=3, `MAX_AHEAD`=10, `MEMORY_LIMIT`=512MB, `WAIT_TIMEOUT`=30. `fixed_timeline`(TRANSCODE), `keyframe_timeline`(REMUX). `HlsSession.get(name)`: init은 조각 0부터, 처음 받은 init만 사용(재시작한 ffmpeg의 init은 달라도 버림), tfdt 보정 없음(.ts 탐색 때 영상 첫 tfdt가 약 1.9초 늦지만 체감 문제 없음, D145)
- `core/subtitles.py` — 인코딩 판별 UTF-16 BOM → UTF-8 BOM → UTF-8(ASCII가 아닌 글자의 10%까지 깨진 것 포함) → CP949 → charset-normalizer, SRT/SMI/ASS 파서, `SubtitleSet.auto_select`, `text_style(scale)`
- `core/player.py` — `PlaybackController`: load, play, seek, set_audio, select_subtitle, set_subtitle_scale, adjust_subtitle_delay(wait), `mark_lost`/`recover`/`forget_lost`(세대 번호 `_lost_gen`), stop, shutdown
- `ui/main_window.py` — 상수 `AUTO_HOST_FALLBACK_MS`=8000, `RECONNECT_WINDOW`=30, `SEEK_STEP`=5, `SEEK_COALESCE_MS`=300, `VOL_STEP`=5. 연결 흐름: `_connect`, `_connect_selected`(`_reconnect_uuid=None`), `_on_connected`(resume이면 `ctrl.recover()`), `_on_lost`, `_on_disconnected`(곧바로 `ctrl.shutdown()` → `cm.rescan()`), `_reconnect_timeout`
- `ui/widgets.py` — `SeekSlider`(드래그 중 미리보기, 키보드 포커스 없음), `fmt_time`. `ui/dialogs.py` — `APP_VERSION`. `ui/help.py` — 도움말 창과 주제 8개 글(D168). `ui/macos.py` — macOS 아이콘, 도움말 메뉴 등록(D170)
- `tools/cast_test.py` — 명령 p, r, s, o, g 초, a 번호, t, c 번호, y 초, z 배율, v 볼륨, m on|off, i, x(연결 끊기), q. `--selftest`(player 11건 + manager 10건), `--droptest`(장면 3개), `--log`, `-v` 압축(`_CompactFilter`), `-vv` 원본

## R§2 외부 사양·제약
- Cast 기본 미디어 수신기 (`CC1AD845`) 지원 형식 (출처: https://developers.google.com/cast/docs/media)
  - 영상: H.264 High Level 5.1 이하(4K30), HEVC Main/Main10 Level 5.1 이하(4K60), VP9 Profile 2
  - 컨테이너: MP4, WebM, MP2T 등. MKV·AVI는 재생 불가
  - 자막: WebVTT, TTML. CORS 헤더 필요
  - AC-3/E-AC-3는 패스스루라 소리가 안 날 수 있음 → AAC로 변환
- pychromecast 14.1.1 (https://github.com/home-assistant-libs/pychromecast)
  - `play_media()`는 `stream_type`을 안 주면 LIVE → BUFFERED 명시 (D002)
  - `play_media(subtitles=...)`는 자막 1개만, `media_info`의 tracks를 덮어씀 → 쓰지 않음 (D019)
  - 채널 연결 시 GET_STATUS 자동 전송. `MediaStatus.update`는 빈 status 목록을 무시
  - 연결이 끊기면 `channel_disconnected()`가 미디어 상태를 비운 **뒤** LOST를 알림 (T5)
  - `block_until_active`는 이벤트가 켜져 있으면 바로 돌아오고, 세션 번호 없는 메시지에서 이전 번호 유지 (T7)
  - 연결 직후 볼륨을 보내면 TV 볼륨을 덮어씀 (T11)
- 수신기 실측
  - 처음 켤 자막의 tracks 정보는 BUFFERING 이후 도착 → PLAYING/PAUSED 뒤 EDIT_TRACKS_INFO
  - `textTrackStyle`(글자 크기)은 EDIT_TRACKS_INFO로 바로 바뀜
  - LOAD 응답(새 세션)까지 2.07~2.80초 (REMUX HLS)
  - 버퍼링 직전마다 같은 조각을 약 8초 간격으로 재요청. REMUX 조각 평균 약 10.6초, 4~39MB
  - TV가 꺼져 있으면 mDNS 미검색, 저장 IP 확인도 timeout

## R§3 설계 근거
<!-- 내용은 docs/discovery/DECISIONS.md에 있다. 여기는 색인만. -->
- D001 — 표준 HTTP 서버, 8765, 토큰 경로, CORS
- D003 — core는 Qt 비의존, 콜백 → Signal
- D004 — pychromecast 명령은 cast-worker 큐
- D005 — 정지 시 기본 수신 앱만 종료
- D008 — 음성 AAC 변환·복사 규칙
- D013 — 외부 프로세스 Job Object
- D015 — HLS VOD (A안 duration 전달 버림)
- D016 — HLS 조각·시간축 세부
- D018 — ffmpeg 세션당 1개, 교체
- D019 — 자막 WebVTT, tracks 직접
- D023 — 싱크 변경은 다시 불러오기
- D024 — 표시 시각 결함 → TRANSCODE
- D029 — 끊김 복구 (자원 유지, RECEIVER_STATUS 뒤 확인)
- D033 — 실제 끊김 보강 설계 (미구현)
- D042 — ffmpeg `bin/` → PATH, 동봉 안 함
- D046 — 첫 번째가 아닌 음성 트랙은 REMUX
- D050 — 재생 상태 전환 로그로 버퍼링 판정
- D077 — 로그 기록 중 화면 10초 멈춤 → 모든 스레드 호출 위치를 로그에

## R§4 함정 대장
| ID | 증상 | 원인 | 대처 | 근거 |
|---|---|---|---|---|
| T1 | 탐색 바 길이가 받은 만큼 계속 늘어남 | 길이 정보 없는 fMP4 실시간 스트림에서 수신기가 `media_info.duration`을 무시 | HLS VOD + ENDLIST | D015, 2026-10-16 로그 |
| T2 | 싱크를 바꿔도 화면 자막이 그대로 | 수신기가 한 번 받은 VTT를 다시 요청하지 않음 (EDIT_TRACKS_INFO로 껐다 켜도 GET 없음). 또 LOAD의 자막 트랙은 켜지 않은 것까지 버퍼링 중에 모두 받아 감 (실측 54개를 3초에, 바꿀 때 GET 없음, 2026-11-20 콘솔 시험) | 새 토큰 주소로 다시 불러오기. 뒤에서 추출한 자막도 자리만 미리 넣어 두는 방식은 안 됨 → 다시 불러오기 (D112). 자막 응답을 붙잡아 두는 방식도 안 됨: 첫 요청부터 90초 붙잡자 약 46초 재생 뒤 IDLE/ERROR("재생하지 못했습니다"), 붙잡은 6건은 보내기 전에 포기 (2026-11-20 `--holdsub 90`) | D023, D112 |
| T3 | x265 mp4가 DIRECT에서 끊김 | B프레임인데 ctts(표시 시각)가 빠짐 — MKVToolNix 45 이전으로 만든 mp4의 알려진 결함 | `pts_broken` → TRANSCODE | D024 |
| T4 | .ts가 LOAD_FAILED | `empty_moov`가 `aac_adtstoasc` 첫 패킷 전에 moov를 써서 AudioSpecificConfig가 빠짐 | `delay_moov` + `-use_editlist 0` | D016 |
| T5 | 끊긴 위치가 0으로 기록됨 | pychromecast가 상태를 비운 뒤 LOST를 알림 | `_last_point`를 계속 기록해 두고 사용 | D029 |
| T6 | 다시 연결 직후 또 끊김 (BAD_LENGTH) | 우리 요청과 pychromecast의 GET_STATUS·PING이 같은 SSL 소켓에 겹쳐 씀 | RECEIVER_STATUS를 받은 뒤 요청 | D029 |
| T7 | 다시 불러온 직후 STOP이 `INVALID_MEDIA_SESSION_ID` | `block_until_active`가 이전 세션 번호로 바로 돌아옴 | LOAD 응답·새 세션 번호 대기 | D029 |
| T8 | 랜선 분리 뒤 이어 재생 실패 | pychromecast가 약 4초 만에 재접속 포기 → 포기 처리에서 자원·기억 정리 → 다시 꽂은 뒤 약 48초 mDNS 목록 비어 [연결] 실패 | 보강 설계 (미구현) | D033, 2026-10-23 GUI 시험 |
| T9 | 짧은 끊김 뒤 오류 310 → IDLE | 끊길 때 HLS 세션을 정리해 TV가 다음 조각에서 404 | 끊겨도 자원 유지 | D029 |
| T10 | .ts 키프레임 0개 | ffprobe 줄 끝 `\|` 때문에 K 플래그 파싱 실패 | compact 형식 + 이름 파싱 | keyframes.py |
| T11 | 연결하면 TV 볼륨이 바뀜 | 연결 직후 `set_volume(cfg.volume)`이 TV 값을 덮어씀 | 그 줄 삭제 (미구현) | D032 |
| T12 | 남은 일시정지 세션 위 LOAD가 22초 걸리고 PLAYING 뒤 약 8초 정지 | 남은 세션 탓이 아니었음: 연결이 끊겼다 붙은 뒤 TV가 옛 HTTP 연결을 재사용해 생긴 지연 (T26). 남은 세션 위 LOAD는 0.56초 (2026-11-25) | T26 | D135 |
| T13 | 30초 끊김 뒤 다시 붙는 데 60초가 넘음 | pychromecast는(14.0.10, 14.1.1도 같음) 재연결 실패마다 다음 시도 간격을 2·4·8·16·32초로 두 배씩 늘림(`socket_client.mdns_backoff`). `tries`를 늘려도 간격은 그대로 늘어남 | 포기 신호(DISCONNECTED) 뒤 우리가 마지막 IP로 3초 간격 재시도 (`cast_manager._retry_connect`) | D056, 2026-10-23 원본 확인 |
| T14 | 61~90초 사이에 꽂아도 자동으로 다시 연결 안 됨 | 포기 뒤 30초 대기의 자동 연결은 기기 목록이 바뀔 때만 돈다. 목록을 유지(검색 재기동 안 함)하면 기기가 목록에 남아 있어 변화가 없음 | 마지막 IP 재시도 기한을 90초로 늘림 | D059, 2026-10-23 GUI 시험 3차 |
| T15 | 재생 요청이 "start app CC1AD845 timed out after 10.0 s" | TV에 다른 Android 앱이 떠 있으면 기본 수신 앱 실행이 약 18초 걸림. 앱이 뜬 뒤에도 다시 요청하지 않음 | 수신 앱 실행 대기 30초 (`CastManager.LAUNCH_WAIT`) | D074, 2026-10-23 droptest |
| T16 | 리모컨으로 탐색한 직후 버퍼링이 판정에 셈됨 | TV 리모컨 탐색은 우리 프로그램을 거치지 않아 `탐색:` 로그가 없음 → `--count-buffering`이 10초 제외를 못 함 | 보류. 판정 로그를 볼 때 `HLS 생산 시작` 위치 점프로 구분 | O109, 2026-10-25 exe 시험 |
| T17 | 배포 zip의 exe에 지운 줄 알았던 영상 이름이 남음 | zip을 공개 전 정리 커밋보다 먼저 빌드함. 주석은 exe에 안 들어가지만 docstring은 기본 빌드(최적화 없음)에서 들어감 | 릴리스 직전 마지막 코드 커밋 뒤 다시 빌드하고, exe 안 `core`·`ui` 모듈 문자열을 검색(`PyInstaller.archive.readers.CArchiveReader` → `PYZ.pyz`) | D041, 2026-10-27 릴리스 점검 |
| T18 | GUI 자가검사에서 첫 Space가 일시정지 대신 "재생"으로 가거나, 종료 정리 시험에 HLS 경로가 없음 | 가짜 TV(`_GuiCM`)의 `device`가 None인 채로 `_fresh()`가 `ctrl.play`를 불러 "연결된 기기가 없습니다"로 조용히 실패 (`_route` 없음, `active` 거짓) | 재생 중 상태가 필요한 시험은 `cm.device = _dev()`를 먼저 넣고 `_fresh(cm)` (`_gui(loaded=True)`가 그렇게 함). 결과가 이상하면 출력에 "연결된 기기가 없습니다"가 있는지 본다 | D071, 2026-10-29 작업 2·4 |
| T19 | 빠른 연속 탐색 중 `Error writing to socket: [SSL] internal error` 뒤 traceback 없이 꺼짐 | pychromecast `SocketClient.send_message`가 잠금 없이 `sendall`. cast-worker와 소켓 스레드(ping·GET_STATUS)가 한 SSL 객체에 동시에 쓰면 OpenSSL 메모리가 깨져 access violation (로컬 TLS로 쓰기 2개 → 5번 중 3번 꺼짐) | pychromecast 14.1.1의 자체 소켓 잠금(읽기·쓰기 모두). 전에 쓰던 우리 `send_message` 감싸기(D073)는 뺌: 라이브러리는 소켓 잠금 → `send_message` 순서라 밖에서 또 잠그면 서로 기다리다 멈춤 | D179, O111, 2026-11-02 |
| T20 | 자막 싱크를 바꾸면 위치가 잠깐 0:00, 그 사이 좌우키가 0 근처로 탐색 | LOAD 뒤 TV가 이전 세션 IDLE·새 세션 BUFFERING을 위치 0으로 약 2.6초 보낸 뒤에야 시작 위치를 보고 | `CastManager._load_from`: 새 세션이 PLAYING/PAUSED가 될 때까지 `position()`·상태 신호는 요청 시작 위치. 그 사이 탐색은 보내지 않고 마지막 값만 두었다가 재생 시작 뒤 한 번 (BUFFERING 중 SEEK는 TV가 5초 넘게 응답 안 해 거짓 "이동 실패", 이어서 INVALID_REQUEST) | 계획 2026-11-02-reload-position |
| T21 | 재생 요청 직후 TV가 `LOAD_FAILED`, 앱에는 아무 알림도 없음 | HE-AAC 96kHz 7.1을 복사해 보냄. 오류 코드(`detailedErrorCode`)가 없으면 pychromecast가 `load_media_failed`를 부르지 않음 | 복사 조건 제한(`planner._audio_copy_ok`), IDLE/ERROR로 알림 | D075, 2026-11-04 실기기 |
| T22 | 밝게 테마에서 창 폭에 따라 버튼 바탕이 흰색↔회색으로 달라 보임 (전에는 테두리도) | 앱이 아니라 디스플레이의 콘텐츠 적응 밝기(CABC 등): 화면 내용(흰 면적)에 따라 밝기를 바꿈. 사용자 화면 영상의 픽셀은 폭과 관계없이 같은 색(#dde1e5 근처) | 코드를 고치기 전에 화면 영상·캡처의 픽셀 색부터 잰다. 같으면 디스플레이 탓. 흰 바탕과 너무 가까운 색은 피함(켜진 버튼은 진한 윤곽, 테마 1.3.0~) | D076, 2026-11-10 사용자 확인 |
| T23 | 자막 싱크를 바꿔도 다시 불러오기가 1~2초 늦거나 안 됨(시험) | 플레이어 잠금(`PlaybackController._lock`)을 잡은 채 작업 스레드에서 Qt 신호를 보냄 → 화면 스레드가 그 잠금을 기다리면 신호 전달이 막힘 | core 콜백은 잠금 밖에서 부른다 (`_notify_subs`·`on_reload`) | D121, 2026-11-21 자가검사 |
| T24 | 자가검사는 모두 통과인데 출력에 AttributeError 스택이 찍힘 | Qt 신호 처리(슬롯)·뒤 스레드의 예외는 PySide6가 출력만 하고 호출한 쪽으로 올라오지 않아 `check`가 모름. 실제 원인은 F9-14 시험의 가짜 불러오기가 None을 돌려준 것 | 가짜 작업은 실제와 같은 모양을 돌려준다. 자가검사가 `sys.excepthook`·`threading.excepthook`으로 모아 "처리되지 않은 예외 없음"으로 판정 | 2026-11-21 자가검사 |
| T25 | 첫 재생 직후 "TV가 이 영상을 재생하지 못했습니다" (추출이 3초 직후 끝난 경우) | 첫 LOAD 응답 0.57초 뒤 자막 다시 불러오기 LOAD → TV가 첫 것을 LOAD_CANCELLED, 두 번째를 2초 뒤 LOAD_FAILED(오류 코드 없음, 2026-11-25 `-v` 13:55:59) | 재생 요청~새 세션 PLAYING 사이(`CastManager.loading`)의 자막 다시 불러오기는 PLAYING 뒤로 미룸 | D134 |
| T26 | 랜선을 다시 꽂은 뒤 재생하면 TV가 PC에 첫 요청을 보내기까지 늘 약 21초 (옛 T12·O103의 22초) | 랜선이 빠지면 Windows가 PC 쪽 TCP 연결을 지움(RST는 경로 없음으로 못 나감). 다시 꽂은 뒤 TV가 쌓아 둔 옛 연결로 요청을 보내면 PC가 응답 없이 버림(DropReason "transport endpoint was not found"). TV는 연결마다 약 10초 재전송하다 포기, 옛 연결 2개 × 10초 뒤 새 연결은 즉시 성공 (2026-11-25 pktmon, 6회 모두 21.2~21.7초) | 모든 응답에 `Connection: close` — TV가 연결을 쌓아 두지 않음 | D135 |
| T27 | 상태 표시줄 문구 폭 시험이 실제와 다름 — 화면 없는 시험에서 영문이 실제의 2배 넘게 넓게 재짐 | 화면 없는 Qt(`QT_QPA_PLATFORM=offscreen`)에는 Windows 글꼴이 없어 "Sans Serif" 대체 글꼴로 잼 (2026-12-02) | 글자 폭 시험은 `windows` 플랫폼 하위 프로세스에서 창을 띄우지 않고 잰다(`tools/cast_test.py > _notice_widths`). 언어마다 창 하나를 다시 써서 시간을 줄임 | D141 |
| T28 | Arche 2.0에서 카드를 @base로 칠하면 라이트에서 켜진 버튼이 회색으로 채워져 꺼진 버튼처럼 보임. 화면에 띄우지 않고 찍은 라이트 창은 메뉴바 글자가 흐림 | 테마가 버튼 바탕을 @surface(라이트 #f0f0f0)로 칠하고, Windows 스타일은 비활성 창 메뉴바 글자를 흐리게 그림 (2026-12-02) | 버튼이 놓이는 카드는 @surface 유지. 메뉴바 색은 `activateWindow()` 한 창으로 확인 | D142 |
| T29 | 빌드 exe에서만 그림 자막 변환 실패(소스 실행은 정상) | PyInstaller가 정적 분석으로 못 찾는 것: babelfish 언어 변환기(등록 정보로 늦게 import), trakit 등이 import 때 읽는 패키지 버전 정보. 또 import 때 끌려오는 쓰지 않는 의존성(pysrt, GPLv3)이 그대로 들어감 | spec에 `collect_submodules('babelfish')`·OCR 패키지 `copy_metadata`·pysrt 빈 대역. 확인은 같은 spec으로 콘솔 exe(`core.ocr.convert`만 부르는 작은 스크립트)를 따로 빌드해 합성 `.sup`를 읽혀 봄. 들어간 패키지는 `build/CastPlayer/Analysis-00.toc`에서 뽑아 라이선스 확인 | D159, 2026-12-21 빌드 |
| T30 | m2ts에서 꺼낸 PGS가 첫 자막 시각만큼 앞으로 당겨짐 (첫 자막이 이른 파일) | ffmpeg는 MPEG-TS 입력에서 고른 트랙만으로 시작 시각을 다시 잡음 → 자막만 고르면 첫 자막이 0초. mkv는 해당 없음 | 영상 트랙을 `-f null -` 출력으로 함께 읽음 (`ocr_track`) | 2026-12-22 스펙 검토, 합성 m2ts 시작 0·100초 |
| T31 | 자막 묶음을 새로 만든 뒤 다른 자막이 켜지거나 조절됨 | trackId는 송출 가능한 트랙만 1부터 매겨 추출·변환이 끝날 때마다 바뀜. TV는 마지막 LOAD 때의 번호만 앎 | 켜진 자막은 key로 다시 찾고, TV에는 `_cast_ids`(key → LOAD 때 번호)로 보냄 | 2026-12-22 스펙 검토 |
| T32 | 꺼낸 VobSub 전체가 최대 0.5초 늦음 (첫 자막이 0.5초보다 이른 파일) | ffmpeg vob 출력이 첫 시각을 0.5초로 맞추려고 전체를 뒤로 미룸 (`-muxpreload`·`-muxdelay 0`으로는 안 꺼짐) | `-avoid_negative_ts disabled` (`ocr_track`) | 2026-12-22 스펙 검토, 첫 자막 0초인 합성 mkv |
| T33 | macOS에서 꺼진 버튼·글자가 회색이 아니라 검게 보임 | macOS 팔레트의 꺼진 글자색은 반투명 검정인데 `QColor.name()`이 투명도를 버림 | `theme.derive`가 색을 창 바탕에 섞음. 테마 원본에는 없어 다시 생성하면 빠지므로 다시 얹음 (D182) | 2026-12-23 GitHub macOS 캡처 |
| T34 | macOS에서 처음 실행하면 기기를 하나도 못 찾음 | 로컬 네트워크 접근 허용 창이 뜨고, 허용하기 전에는 검색이 막힘 | 창에서 허용. 놓쳤으면 시스템 설정 → 개인정보 보호 및 보안 → 로컬 네트워크. README에 안내 | 2026-12-23 GitHub macOS 캡처(허용 창). 막히는 동작은 실기기에서 확인할 것 |
| T35 | 켠 뒤 1분 넘게 창이 안 뜸 (macOS 앱에서 70초) | `HTTPServer.server_bind`가 `socket.getfqdn`으로 컴퓨터 이름을 DNS에 물음. 답이 없으면 끝까지 기다림 | `_Server.server_bind`에서 조회를 건너뜀(이름은 쓰지 않음) | 2026-12-24 GitHub Intel Mac 앱 로그 |
| T36 | macOS에서 `osascript`로 앱을 끝내면 정상 종료인데도 "User canceled (-128)" 오류가 나옴 | Qt 앱이 종료 요청에 그렇게 답함 | 오류 대신 프로세스가 사라졌는지로 판정 | 2026-12-23 GitHub macOS 확인 |
| T37 | 연결된 채 IP로 기기를 추가한 뒤 끊기면 다시 연결되지 않고 "연결 끊김"이 끝없이 반복됨 | mDNS로 찾은 기기는 끊기면 검색에 쓴 zeroconf로 주소를 다시 찾음. 닫혀 있으면 pychromecast가 기다리지 않고 재시도하고 포기(DISCONNECTED)도 알리지 않음 | 연결 중에는 검색을 닫지 않음. `add_known_host`는 `host_browser.add_hosts`로 주소만 더함 (`rescan`도 연결 중에는 그대로 둠) | 2026-12-24 실제 SocketClient로 재현, 15초에 약 126만 번. 이 PC 안의 가짜 Chromecast로 고친 뒤 확인: 20초 끊김에 LOST 1번, 4.3초 만에 다시 연결 |
| T38 | `PySide6`·`PySide6_Addons` 등을 pip로 지운 뒤 QtCore를 불러오지 못함(DLL 오류). 빌드는 성공으로 끝나지만 Qt 플러그인이 빠짐 | 지운 패키지들이 `PySide6_Essentials`와 같은 파일을 함께 갖고 있어 그 몫까지 지워짐 | 지운 뒤 `pip install --force-reinstall --no-deps PySide6_Essentials==<버전> shiboken6==<버전>`. 새로 만든 `.venv`는 해당 없음 | 2026-12-24 개발 `.venv` |

## R§5 환경·도구
- 개발 환경: Windows 11, PowerShell 7, Python 3.15.1 `.venv`(설계 기준 3.11+), PyChromecast 14.1.1, zeroconf 0.151.5, protobuf 7.36.2, PySide6 6.12.0, charset-normalizer 3.5.2 (2026-10-23 확인). PyInstaller 미설치
- 네트워크: PC 유선, Chromecast 5GHz 무선(유선 불가 위치), 같은 서브넷. 방화벽은 기기를 못 찾을 때만 Python 허용 규칙 추가
- 인코더 실측: `h264_amf` (nvenc·qsv 실패)
- 실기기 끊김 시험: PC 랜선을 뽑았다가 다시 꽂는다 (droptest와 달리 실제 끊김). 성공 기준은 D051
- droptest 원리: `sc._force_recon = True; sc.socketpair[1].send(b"x")` — 실제 원격 끊김과 같은 경로. pychromecast 내부 속성이 없으면 "이 버전에서는 끊김 시험 불가"
- 랜선 없이 30초 불통 흉내 (2026-12-24): droptest를 부르는 임시 스크립트에서 `drop_connection` 뒤 30초 동안 `socket.create_connection`은 시간 초과로, `MediaServer.lookup`은 대기로 바꾸고 `Monitor.wait` 제한을 40초 늘린다. 연결은 곧바로 끊으므로 하트비트로 끊김을 알아채는 과정은 보지 못함
- 소켓 잠금 (D179): pychromecast `SocketClient._socket_lock`에 맡김. 올리면 `sendall`·`recv`가 아직 그 잠금 안에만 있는지, 자가검사(O111·O106)가 쓰는 `connecting`·`socket`·`remote_selector_key`·`_read_bytes_from_socket`이 그대로인지 확인
- 크래시 단서: 소스 실행 때 `.venv\Scripts\python -X faulthandler main.py -v` → 강제 종료 시 터미널에 스레드별 스택. exe에서는 남지 않음. 단 화면 멈춤(응답 없음)은 로그 기록 중이면 exe에서도 로그에 남음 (D077)
- 음성 2개 시험 파일 만들기: `ffmpeg -i <mp4> -t 600 -map 0:v -map 0:a -map 0:a -c:v copy -c:a:0 copy -c:a:1 aac -b:a:1 128k -filter:a:1 "volume=0.2" <음성 2개>.mp4`
- 로그 (D070): GUI `logs/castplayer.log`는 옵션 "로그 기록"을 켰을 때만, 실행마다 새로(1MB×3 순환, `castplayer.1.log` 형식), `-v`는 옵션과 무관하게 DEBUG 기록. tools `logs/cast_test_YYYYMMDD_HHMMSS.log`. 기록 중 화면이 10초 넘게 응답 없으면 `Timeout (0:00:10)!` 뒤에 모든 스레드의 호출 위치가 이어진다 (D077)
