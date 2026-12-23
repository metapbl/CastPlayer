"""en 사전. 키는 코드의 한국어 문장 (core/i18n.py)."""

STRINGS: dict[str, str] = {
    # ---- core/cast_manager.py ----
    "{what} 실패: {err}": "{what} failed: {err}",
    "연결된 기기가 없습니다.": "No device is connected.",
    "기기 정보를 찾을 수 없습니다.": "Device information could not be found.",
    "자막 설정 응답 없음": "No response to the subtitle setting",
    "TV가 이 영상을 재생하지 못했습니다.": "The TV could not play this video.",
    "연결 복구 중이라 {what} 명령을 보내지 못했습니다. 잠시 후 다시 시도하세요.":
        "The connection is being restored, so the {what} command was not sent. "
        "Try again in a moment.",
    "연결 실패: {err}": "Connection failed: {err}",
    "재생 요청": "Play request",
    "자막 설정": "Subtitle setting",
    "수신 앱 종료": "Closing the receiver app",
    "내부 오류: {err}": "Internal error: {err}",
    "볼륨 설정": "Volume setting",
    "음소거": "Mute",
    "일시정지": "Pause",
    "재생": "Play",
    "이동": "Seek",
    # ---- core/hls.py, keyframes.py, media_server.py, transcoder.py ----
    "ffmpeg 실행 실패: {err}": "Could not run ffmpeg: {err}",
    "종료 코드 {rc}": "exit code {rc}",
    "키프레임 분석 실패: {err}": "Keyframe analysis failed: {err}",
    "ffprobe 실행 실패: {err}": "Could not run ffprobe: {err}",
    "키프레임 분석 실패 ({reached}/{duration}초에서 중단): {err}":
        "Keyframe analysis failed (stopped at {reached}/{duration} s): {err}",
    "포트 {port}를 열 수 없습니다: {err}": "Could not open port {port}: {err}",
    "재인코딩용 인코더가 없습니다.": "No encoder is available for re-encoding.",
    "ffmpeg 오류: {msg}": "ffmpeg error: {msg}",
    # ---- core/planner.py ----
    "영상 복사": "video copied",
    "영상 재인코딩": "video re-encoded",
    "음성 없음": "no audio",
    "{codec} 코덱 미지원": "{codec} codec not supported",
    "음성 트랙 #{n}이 없습니다.": "There is no audio track #{n}.",
    "영상 트랙이 없습니다.": "There is no video track.",
    "음성 {label} 복사": "audio {label} copied",
    "음성 {label} → AAC 2ch": "audio {label} → AAC 2ch",
    "표시 시각 정보 없음(ctts 누락)": "no presentation timestamps (ctts missing)",
    "컨테이너 변환": "container conversion",
    "HEVC 태그 {tag}→hvc1": "HEVC tag {tag}→hvc1",
    "기본 외 음성 트랙 선택": "non-default audio track selected",
    "H.264 {profile} 미지원": "H.264 {profile} not supported",
    "H.264 레벨 {level} 초과": "H.264 level above {level}",
    "HEVC {profile} 미지원": "HEVC {profile} not supported",
    "HEVC 레벨 {level} 초과": "HEVC level above {level}",
    "4K H.264 한계로 {fps}fps": "{fps} fps due to the 4K H.264 limit",
    # ---- core/player.py ----
    "자막 추출": "Extracting subtitles",
    "전체 길이를 알 수 없어 HLS로 보낼 수 없습니다.":
        "The total length is unknown, so the video cannot be sent as HLS.",
    "사용 가능한 H.264 인코더가 없습니다.": "No H.264 encoder is available.",
    "불러온 파일이 없습니다.": "No file is loaded.",
    "HLS 준비가 되지 않았습니다.": "HLS is not ready.",
    "켜진 자막이 없습니다.": "No subtitle is turned on.",
    "키프레임 분석": "Analyzing keyframes",
    "자막 #{n}이 없습니다.": "There is no subtitle #{n}.",
    "자막 #{n}은 고를 수 없습니다 ({why}).": "Subtitle #{n} cannot be selected ({why}).",
    # ---- core/probe.py, subtitles.py ----
    "내장#{n}": "Embedded #{n}",
    "(기본)": "(default)",
    "(지원 안 함)": "(not supported)",
    "ffprobe 오류": "ffprobe error",
    "ffprobe 출력 해석 실패": "Could not read the ffprobe output",
    "내장": "Embedded ",
    "{n}개": "{n} lines",
    "지원 안 함": "not supported",
    "읽기 실패": "read failed",
    "추출 실패": "extraction failed",
    "비어 있음": "empty",
    # ---- main.py ----
    "{names}을(를) 찾지 못했습니다.\n\n찾아본 곳:\n- {folder}\n- PATH 환경 변수\n\n"
    "PowerShell이나 명령 프롬프트에서 설치할 수 있습니다:\nwinget install Gyan.FFmpeg\n\n"
    "설치한 뒤 CastPlayer를 다시 실행해 주세요.":
        "{names} not found.\n\nLooked in:\n- {folder}\n- the PATH environment variable\n\n"
        "You can install it from PowerShell or Command Prompt:\nwinget install Gyan.FFmpeg\n\n"
        "Run CastPlayer again after installing.",
    "{names}을(를) 찾지 못했습니다.\n\n찾아본 곳:\n- {folder}\n- PATH 환경 변수\n\n"
    "터미널에서 설치할 수 있습니다:\nbrew install ffmpeg\n(Intel Mac은 README의 설치 절을 보세요)\n\n"
    "설치한 뒤 CastPlayer를 다시 실행해 주세요.":
        "{names} not found.\n\nLooked in:\n- {folder}\n- the PATH environment variable\n\n"
        "You can install it from Terminal:\nbrew install ffmpeg\n(On an Intel Mac, see Installation in the README)\n\n"
        "Run CastPlayer again after installing.",
    "로그 파일을 만들 수 없습니다: {path} ({err})": "Could not create the log file: {path} ({err})",
    "{err}\n\nCastPlayer가 이미 실행 중이거나 다른 프로그램이 포트 {port}를 쓰고 있습니다.\n"
    "config.json의 server_port로 포트를 바꿀 수 있습니다.":
        "{err}\n\nCastPlayer is already running, or another program is using port {port}.\n"
        "You can change the port with server_port in config.json.",
    # ---- ui/dialogs.py ----
    "재생 / 일시정지": "Play / Pause",
    "볼륨 ±5%": "Volume ±5%",
    "음소거 전환": "Toggle mute",
    "정지 (TV 플레이어 종료)": "Stop (closes the TV player)",
    "파일 열기": "Open file",
    "기기 다시 찾기": "Search for devices again",
    "프로그램 종료": "Quit",
    "Shift+클릭": "Shift+click",
    "자막 싱크 버튼을 0.1초 단위로": "Subtitle sync buttons in 0.1 s steps",
    "지원 형식": "Supported formats",
    "송출 방식": "Sending method",
    "도움말": "Help",
    "단축키": "Keyboard shortcuts",
    "5초 뒤로 / 앞으로": "Back / forward 5 s",
    "영상": "Video",
    "닫기": "Close",
    "원본 송출": "Sent directly",
    "HLS 변환": "HLS",
    "HLS 재인코딩": "HLS re-encoded",
    "{app} 정보": "About {app}",
    "IP로 기기 추가": "Add device by IP",
    "기기 IP 주소:": "Chromecast IP address:",
    "확인 실패": "could not check",
    "인코더: {name}": "Encoder: {name}",
    "올바른 IP 주소가 아닙니다: {ip}": "Not a valid IP address: {ip}",
    "로컬 동영상 → Chromecast 송출": "Local videos → Chromecast",
    "감지 중 또는 없음": "detecting, or none",
    # ---- ui/main_window.py ----
    "미연결": "Not connected",
    "연결 중": "Connecting",
    "연결됨": "Connected",
    "끊김": "Disconnected",
    "파일": "File",
    "영상 원본": "video unchanged",
    "자막 싱크 {sign} 0.5초 (Shift+클릭: 0.1초)": "Subtitle sync {sign}0.5 s (Shift+click: 0.1 s)",
    "{ext} 원본 송출": "{ext} sent directly",
    "{ext} → HLS 변환": "{ext} → HLS",
    "{ext} → HLS 재인코딩": "{ext} → HLS re-encoded",
    "음성 원본": "audio unchanged",
    "음성 AAC 2ch로 변환": "audio converted to AAC stereo",
    "기기 다시 찾기 (F5)": "Search for devices again (F5)",
    "{n}초 뒤로": "Back {n} s",
    "재생 / 일시정지 (Space)": "Play / Pause (Space)",
    "{n}초 앞으로": "Forward {n} s",
    "정지 (S) · TV 플레이어 종료": "Stop (S) · closes the TV player",
    "음소거 (M)": "Mute (M)",
    "자막 작게": "Smaller subtitles",
    "자막 크게": "Larger subtitles",
    "끄기": "Off",
    "{n}초": "{n} s",
    "{name}을(를) 자동으로 찾지 못해 {host}로 확인합니다…":
        "{name} was not found automatically. Checking {host}…",
    "기기를 찾는 중…": "Searching for devices…",
    "{ip} 확인 중… 목록에 나타나면 [연결]을 누르세요.":
        "Checking {ip}… Press [Connect] when it appears in the list.",
    " — 다시 연결 중…": " — reconnecting…",
    "동영상 열기": "Open video",
    "재생 완료": "Playback finished",
    "캐시를 비웠습니다.": "The cache was cleared.",
    "종료 중… (정지 → TV 플레이어 종료 → 연결 해제)":
        "Quitting… (stop → close the TV player → disconnect)",
    "음성": "Audio",
    "자막": "Subtitles",
    "자막 크기": "Subtitle size",
    "자막 싱크": "Subtitle sync",
    "동영상 파일을 여기에 끌어다 놓으세요": "Drag a video file here",
    "먼저 기기를 연결하세요": "Connect a device first",
    "연결 해제": "Disconnect",
    "연결": "Connect",
    "{name}을(를) 찾지 못했습니다.": "{name} was not found.",
    "기기를 먼저 찾으세요 (F5).": "Search for devices first (F5).",
    "다시 연결됨. 끊긴 위치부터 이어서 재생합니다.": "Reconnected. Resuming from where it stopped.",
    '기기에 다시 연결하지 못했습니다. [연결]을 눌러 주세요.': 'Could not reconnect to the device. Press [Connect].',
    '다시 연결하지 못했습니다. 기기가 보이면 [이어서 재생]을 누르세요.': "Couldn't reconnect. [Resume] when the device appears",
    '이어서 재생': 'Resume',
    "파일이 없습니다: {path}": "File not found: {path}",
    "재생 요청을 보냈습니다.": "Play request sent.",
    "불러오기 실패: {msg}": "Loading failed: {msg}",
    "음성 변경 실패: {msg}": "Changing the audio track failed: {msg}",
    "TV에서 플레이어가 종료되었습니다.": "The player was closed on the TV",
    "불러오기 실패: {name} ({code})": "Loading failed: {name} ({code})",
    "연결됨. 재생 버튼을 누르면 이어서 재생합니다.": "Connected. Press Play to continue.",
    "동영상": "Videos",
    "모든 파일": "All files",
    "먼저 기기를 연결하세요.": "Connect a device first.",
    "재생 중인 파일을 정지하고 새 파일을 재생하겠습니까?\n\n{name}":
        "Stop the file that is playing and switch to the new file?\n\n{name}",
    "음성 트랙을 바꿨습니다.": "Audio track changed.",
    "로그 기록 켬": "Logging on",
    "로그 기록 끔": "Logging off",
    "자막 추출 캐시를 지우겠습니까?\n(다음에 열 때 다시 만듭니다)":
        "Clear the subtitle cache?\n(It is rebuilt the next time a file is opened)",
    "파일을 불러오는 중입니다. 종료하겠습니까?": "A file is loading. Quit anyway?",
    "마지막 기기": "The last device",
    # ---- ui/menus.py ----
    "메뉴": "Menu",
    "파일 열기…": "Open file…",
    "IP로 기기 추가…": "Add device by IP…",
    "기기 연결 해제": "Disconnect device",
    "옵션": "Options",
    "시작 시 마지막 기기 자동 연결": "Connect to the last device at startup",
    "테마": "Theme",
    "언어": "Language",
    "로그 기록": "Logging",
    "시작 시 마지막 기기 자동 연결 켜기": "Turn on connecting to the last device at startup",
    "시작 시 마지막 기기 자동 연결 끄기": "Turn off connecting to the last device at startup",
    "로그 기록 켜기": "Turn on logging",
    "로그 기록 끄기": "Turn off logging",
    "로그 폴더 열기": "Open log folder",
    "캐시 비우기…": "Clear cache…",
    "CastPlayer 정보": "About CastPlayer",
    "시스템 설정 따르기": "Use system setting",
    "어둡게": "Dark",
    "밝게": "Light",
    "고대비가 켜져 있습니다. 시스템 설정에서 바꾸세요.": "High contrast is on. Change it in system settings.",
    # ---- ui/tracks.py (F9-11, D096) ----
    '한국어': 'Korean',
    '영어': 'English',
    '일본어': 'Japanese',
    '중국어': 'Chinese',
    '스페인어': 'Spanish',
    '프랑스어': 'French',
    '독일어': 'German',
    '러시아어': 'Russian',
    '이탈리아어': 'Italian',
    '포르투갈어': 'Portuguese',
    '태국어': 'Thai',
    '베트남어': 'Vietnamese',
    '인도네시아어': 'Indonesian',
    '아랍어': 'Arabic',
    '힌디어': 'Hindi',
    '언어 정보 없음': 'No language info',
    '기본': 'default',
    '내장 {fmt}': 'embedded {fmt}',
    '{n}줄': '{n} lines',
    # ---- 불러오기 취소 (F2-10, D099) ----
    '취소': 'Cancel',
    '불러오기를 취소했습니다.': 'Loading was cancelled.',
    '정보 읽기': 'Reading file info',
    '음성 변경을 취소했습니다.': 'Audio change was cancelled.',
    '추출 중': 'Extracting',
    '추출 중단': 'Extraction stopped',
    '변환 전': 'Not converted',
    '이 언어는 변환 못 함': 'Cannot convert this language',
    '변환 중': 'Converting',
    '변환 실패': 'Conversion failed',
    '추출 중 {n}%': 'Extracting {n}%',
    '변환 중 {n}%': 'Converting {n}%',
    '내장 자막을 준비했습니다.': 'Embedded subtitles are ready.',
    '불러오는 중': 'Loading',
    '다시 연결 중': 'Reconnecting',
    '정지': 'Stopped',
    '재생 중': 'Playing',
    '버퍼링 중': 'Buffering',
    '자막 추출 {n}%': 'Extracting subtitles {n}%',
    '기기를 찾았습니다: {name}': 'Found device: {name}',
    '기기 찾기 완료: {n}대': 'Device search done: {n} found',
    '기기를 찾지 못했습니다. 같은 네트워크인지 확인하거나 메뉴 → IP로 기기 추가를 쓰세요.': 'No devices found. Check that you are on the same network, or use Menu → Add device by IP….',
    '기기 찾는 중 · {n}대': 'Searching for devices · {n} found',
    '로그 기록 중': 'Logging to file',
    '디버그 로그 기록 중': 'Debug logging to file',
    '로그를 기록하고 있습니다.': 'Writing a log file.',
    '디버그 로그를 기록하고 있습니다 (-v로 실행).': 'Writing a debug log file (started with -v).',
    '프로그램을 다시 켜면 이 로그는 지워집니다.': 'This log is cleared when the program restarts.',
    '누르면 로그 폴더를 엽니다.': 'Click to open the log folder.',
    '내장 자막을 적용하기 위해 영상을 다시 불러옵니다.': 'Reloading to add embedded subtitles.',
    '자막 싱크를 적용하기 위해 영상을 다시 불러옵니다.': 'Reloading to apply subtitle sync.',
    '변환한 그림 자막을 적용하기 위해 영상을 다시 불러옵니다.': 'Reloading to add converted image subtitles.',
    'TV에서 다른 앱을 쓰고 있습니다. ▶를 누르면 이어서 재생합니다.': 'Another app is in use on the TV. Press ▶ to continue playback.',
    # ---- ui/help.py 도움말 글 (D168) ----
    "빠른 시작":
        "Quick start",
    "1. TV와 PC를 같은 네트워크에 연결하고 프로그램을 켭니다. 처음에는 목록에서 기기를 고르고 {connect}을 누르세요. 다음부터는 마지막에 쓴 기기에 자동으로 연결합니다. 파일은 기기에 연결된 뒤에 열 수 있습니다.":
        "1. Connect the TV and the PC to the same network and start the program. The first time, choose your device in the list and press {connect}. After that, the program connects to the last device by itself. You can open a file once a device is connected.",
    "2. 동영상 파일을 창으로 끌어다 놓거나 {menu} → {open}로 엽니다. 준비가 끝나면 TV에서 바로 재생됩니다. PC 화면에는 영상이 나오지 않습니다.":
        "2. Drag a video file onto the window, or use {menu} → {open} to open one. It plays on the TV as soon as it is ready. The video is not shown on the PC.",
    "3. 창의 버튼이나 단축키, TV 리모컨으로 조작합니다. 정지하거나 프로그램을 끄면 TV의 플레이어도 종료됩니다. 영상은 PC가 계속 보내 주므로, 보는 동안 PC를 끄거나 절전 상태로 두지 마세요.":
        "3. Control playback with the buttons in the window, the keyboard shortcuts or the TV remote. Stopping, or closing the program, also closes the player on the TV. The PC keeps sending the video, so do not turn it off or let it sleep while you watch.",
    "원본 동영상과 자막 파일은 바꾸지 않습니다. 꺼내거나 변환한 자막은 임시로만 두고, 프로그램을 끄면 지웁니다.":
        "Your original video and subtitle files are never changed. Extracted or converted subtitles are kept only temporarily and are deleted when you close the program.",
    "기기 연결":
        "Connecting a device",
    "기기가 목록에 없으면 {menu} → {rescan}를 누르세요. 그래도 없으면 {menu} → {add_ip}에 TV의 IP 주소를 넣고, 목록에 나타난 기기를 골라 {connect}을 누르세요. IP 주소는 TV의 네트워크 설정에서 볼 수 있습니다.":
        "If your device is not in the list, use {menu} → {rescan}. If it is still missing, enter the IP address of the TV in {menu} → {add_ip}, then choose the device when it appears in the list and press {connect}. You can find the IP address in the network settings of the TV.",
    "재생 중에 연결이 끊겨도 2분 안에 다시 연결되면 보던 자리에서 이어집니다. 그보다 오래 걸리면 재생을 종료하고, 기기가 다시 보일 때 {connect} 버튼이 {resume}으로 바뀝니다. 누르면 끊긴 위치부터 이어집니다. 이 위치는 다른 파일을 열거나 다른 기기에 연결하거나 프로그램을 끄면 지워집니다.":
        "If the connection drops during playback and comes back within 2 minutes, the video continues from where you were. If it takes longer, playback is ended, and when the device is found again the {connect} button changes to {resume}. Press it to continue from where the connection was lost. This position is forgotten when you open another file, connect to another device or close the program.",
    "{menu} → {disconnect}를 누르면 TV의 재생을 멈추고 연결을 끊습니다. 다시 연결해도 저절로 이어지지 않고, 재생 버튼을 누르면 보던 자리부터 재생합니다.":
        "{menu} → {disconnect} stops playback on the TV and disconnects. The video does not continue by itself when you connect again. Press the play button to continue from where you were.",
    "프로그램을 켤 때 자동으로 연결하지 않게 하려면 {options} → {auto}을 끄세요.":
        "To stop the program from connecting by itself at startup, turn off {options} → {auto}.",
    "파일을 열면 TV가 재생할 수 있는지 보고 방식을 자동으로 고릅니다. 고른 방식은 파일 이름 아래에 보입니다.":
        "When you open a file, the program checks whether the TV can play it and chooses the method by itself. The chosen method is shown below the file name.",
    "{direct}: TV가 바로 재생할 수 있는 mp4입니다. 화질과 소리가 원본 그대로입니다.":
        "{direct}: an mp4 that the TV can play directly. Picture and sound stay exactly as they are.",
    "{remux}: 영상은 그대로 두고 파일 형식(컨테이너)을 TV에 맞게 변환합니다. TV가 재생할 수 있는 영상이 든 mkv, 음성이 Dolby나 DTS인 mp4, 첫 번째가 아닌 음성을 고른 mp4가 여기에 해당합니다. 화질은 그대로이고, 음성은 필요할 때만 변환합니다.":
        "{remux}: the picture is left as it is and only packaged differently for the TV. This is used for an mkv with video that the TV can play, an mp4 with Dolby or DTS audio, and an mp4 for which you chose an audio track other than the first. Picture quality stays the same, and audio is converted only when needed.",
    "{transcode}: 10비트 H.264나 XviD처럼 TV가 재생하지 못하는 영상을 재인코딩합니다. PC 자원을 많이 쓰고 화질이 조금 낮아집니다. FHD보다 크고 31fps가 넘는 영상은 프레임 수를 절반으로 줄입니다.":
        "{transcode}: video that the TV cannot play, such as 10-bit H.264 or XviD, is compressed again. This uses a lot of PC resources and lowers the picture quality slightly. Video larger than Full HD with more than 31 frames per second is reduced to half the frame rate.",
    "음성과 자막":
        "Audio and subtitles",
    "{audio} 목록에서 다른 음성을 고르면 보던 자리에서 다시 불러오느라 잠깐 끊깁니다. TV에 그대로 보낼 수 없는 음성은 스테레오 AAC로 변환합니다.":
        "When you choose another track in the {audio} list, the video is loaded again at the same position, so playback pauses briefly. Audio that cannot be sent to the TV as it is becomes stereo AAC.",
    "{sub} 목록에는 영상에 들어 있는 내장 자막과, 같은 폴더에 영상과 같은 이름으로 둔 자막 파일이 나옵니다. 영화.ko.srt처럼 이름에 언어를 적어 두면 언어를 알아봅니다.":
        "The {sub} list shows the subtitles inside the video and the subtitle files in the same folder that have the same name as the video. Put the language in the name, as in movie.en.srt, and the program recognizes it.",
    "화면 언어와 같은 언어의 자막이 있으면 자동으로 켜집니다. 없으면 첫 번째 자막 파일을 켜고, 자막 파일도 없으면 끈 채로 재생합니다. 자막을 끄려면 {off}를 고르세요.":
        "Subtitles in the same language as the program are turned on by themselves. If there are none, the first subtitle file is used, and if there is no subtitle file either, subtitles stay off. To turn subtitles off, choose {off}.",
    "{size}를 바꾸면 TV에 바로 보이고, 다음에 켤 때도 유지됩니다.":
        "A change to {size} shows on the TV right away and is kept the next time you start the program.",
    "{sync}의 − 버튼은 자막을 빨리, + 버튼은 늦게 나오게 합니다. 한 번에 0.5초, Shift를 누른 채 클릭하면 0.1초씩 바뀝니다. 마지막으로 누르고 1.5초 뒤에 영상을 다시 불러오느라 잠깐 끊깁니다. 파일을 다시 열면 0으로 돌아갑니다.":
        "In {sync}, the − button shows subtitles earlier and the + button shows them later. Each click changes 0.5 seconds, or 0.1 seconds if you hold Shift. The video is loaded again 1.5 seconds after the last click, so playback pauses briefly. The value returns to 0 when you open the file again.",
    "그림 자막":
        "Picture subtitles",
    "블루레이의 PGS, DVD의 VobSub, sup·idx 파일은 글자가 아니라 그림으로 된 자막입니다. 이런 자막을 고르거나 자동으로 선택되면 텍스트로 변환해 보냅니다. idx 파일은 같은 이름의 sub 파일이 옆에 있어야 합니다.":
        "PGS on Blu-ray, VobSub on DVD, and sup and idx files are subtitles made of pictures, not text. When you choose one, or one is chosen automatically, it is converted to text and sent. An idx file needs the sub file with the same name next to it.",
    "변환은 재생하는 동안 백그라운드에서 진행되고, 영화 한 편에 보통 1~2분 걸립니다. 목록에 진행률이 보이고, 끝나면 영상을 다시 불러와 자막을 켭니다. 변환 중에 다른 자막을 고르면 변환을 멈춥니다.":
        "Conversion runs in the background during playback and usually takes 1 to 2 minutes for a feature film. The list shows the progress. When it is done, the video is loaded again and the subtitles are turned on. Choosing another subtitle stops the conversion.",
    "글자가 가끔 틀리거나 말줄임표가 빠질 수 있습니다. 같은 내용의 텍스트 자막이 있으면 그것을 고르는 편이 정확합니다.":
        "Some letters may be wrong, and ellipses may be missing. If there is a text subtitle with the same content, it is more accurate.",
    "영어, 한국어, 중국어, 일본어, 러시아어와 스페인어, 프랑스어, 독일어 같은 여러 유럽 언어를 읽을 수 있습니다. 아랍어, 태국어, 힌디어 등은 읽지 못해 \"{nolang}\"이 붙고 고를 수 없습니다.":
        "The program can read English, Korean, Chinese, Japanese, Russian and many European languages such as Spanish, French and German. It cannot read Arabic, Thai, Hindi and some others. These are marked \"{nolang}\" and cannot be chosen.",
    "내장 DVB 자막에는 \"{unsupported}\"이 붙고 고를 수 없습니다. macOS 14와 Intel Mac에서는 그림 자막이 모두 그렇습니다.":
        "DVB subtitles inside a video are marked \"{unsupported}\" and cannot be chosen. On macOS 14 and on Intel Macs, this applies to all picture subtitles.",
    "문제가 생겼을 때":
        "If something goes wrong",
    "기기를 찾지 못하면 TV가 켜져 있는지, PC와 TV가 같은 공유기에 연결돼 있는지 확인하세요.":
        "If no device is found, check that the TV is on and that the PC and the TV are connected to the same router.",
    "macOS에서는 시스템 설정 → 개인정보 보호 및 보안 → 로컬 네트워크에서 허용했는지도 확인하세요.":
        "On macOS, also check that access is allowed in System Settings → Privacy & Security → Local Network.",
    "기기는 연결되는데 영상이 나오지 않으면 방화벽이 막았을 수 있습니다. TV는 PC의 8765 포트로 영상을 받으므로, 개인 네트워크에서 CastPlayer를 허용하세요.":
        "If the device connects but no video appears, a firewall may be blocking it. The TV gets the video from port 8765 on the PC, so allow CastPlayer on private networks.",
    "큰 파일을 불러오는 데 오래 걸리면 {cancel}를 눌러 멈출 수 있습니다.":
        "If a large file takes long to load, press {cancel} to stop loading.",
    "문제를 알릴 때는 {options} → {log}을 켜고 같은 문제를 다시 일으킨 뒤, {open_logs}로 로그 파일을 복사해 두세요. {log}이 켜진 채 프로그램을 다시 켜면 이전 로그는 지워집니다.":
        "To report a problem, turn on {options} → {log}, make the problem happen again, then use {open_logs} and copy the log files. If you restart the program while {log} is on, the previous log is deleted.",
    "로그에는 TV와 PC의 IP 주소, TV 이름, 파일 이름과 경로가 들어 있을 수 있습니다. 올리기 전에 그 부분을 가리세요.":
        "The log can contain the IP addresses of the TV and the PC, the name of the TV, and file names and paths. Hide these before you post it.",
    "설치와 방화벽 안내 (README)":
        "Installation and firewall (README)",
    "문제 알리기 (GitHub Issues)":
        "Report a problem (GitHub Issues)",
    "대부분 원본 유지":
        "Mostly kept as is",
    "불러오기·음성 변경 취소":
        "Cancel loading or an audio change",
    "가장 흔한 형식. H.264·HEVC 영상이면 대부분 {direct}":
        "The most common format. H.264 or HEVC video: usually {direct}",
    "영화에 많이 쓰는 형식. H.264·HEVC 영상이면 화질 손실 없이 {remux}":
        "Common for movies. H.264 or HEVC video: {remux}, picture quality unchanged",
    "아이폰이나 카메라로 촬영한 동영상. mkv와 같은 방식으로 송출":
        "Video from an iPhone or a camera. Same as mkv",
    "방송 녹화나 블루레이 영상. H.264·HEVC는 mkv와 같은 방식, MPEG-2는 {transcode}":
        "TV recordings and Blu-ray. H.264 or HEVC: same as mkv. MPEG-2: {transcode}",
    "웹에서 쓰는 형식. VP9·AV1 영상이므로 {transcode}":
        "Used on the web. The video is VP9 or AV1, so: {transcode}",
    "오래된 형식. 대부분 {transcode}":
        "Older formats. Usually {transcode}",
    "텍스트로 표시":
        "Shown on the TV as text",
    "내장 텍스트 자막":
        "Text subtitles inside a video",
    "텍스트로 변환해 표시":
        "Pictures are converted to text",
    "내장 DVB 자막":
        "DVB inside a video",
    "mp4를 원본 송출할 때만 유지, 그 외에는 스테레오로 변환":
        "Kept only when an mp4 is sent directly, otherwise converted to stereo",
    "Dolby, DTS, FLAC, Opus 등":
        "Dolby, DTS, FLAC, Opus, etc.",
    "스테레오로 변환":
        "Converted to stereo",
}
