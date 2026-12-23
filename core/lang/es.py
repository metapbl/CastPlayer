"""es 사전 (AI 번역, D079). 키는 코드의 한국어 문장 (core/i18n.py). 순서는 en.py와 같음."""

STRINGS: dict[str, str] = {
    '{what} 실패: {err}':
        'Error en {what}: {err}',
    '연결된 기기가 없습니다.':
        'No hay ningún dispositivo conectado.',
    '기기 정보를 찾을 수 없습니다.':
        'No se encontró la información del dispositivo.',
    '자막 설정 응답 없음':
        'Sin respuesta al ajuste de subtítulos',
    'TV가 이 영상을 재생하지 못했습니다.':
        'El televisor no pudo reproducir este vídeo.',
    '연결 복구 중이라 {what} 명령을 보내지 못했습니다. 잠시 후 다시 시도하세요.':
        'Se está restableciendo la conexión, por lo que no se envió la orden {what}. Inténtelo de nuevo en un momento.',
    '연결 실패: {err}':
        'Error de conexión: {err}',
    '재생 요청':
        'solicitud de reproducción',
    '자막 설정':
        'ajuste de subtítulos',
    '수신 앱 종료':
        'cierre de la app receptora',
    '내부 오류: {err}':
        'Error interno: {err}',
    '볼륨 설정':
        'ajuste de volumen',
    '음소거':
        'silencio',
    '일시정지':
        'pausa',
    '재생':
        'reproducción',
    '이동':
        'búsqueda',
    'ffmpeg 실행 실패: {err}':
        'No se pudo ejecutar ffmpeg: {err}',
    '종료 코드 {rc}':
        'código de salida {rc}',
    '키프레임 분석 실패: {err}':
        'Falló el análisis de fotogramas clave: {err}',
    'ffprobe 실행 실패: {err}':
        'No se pudo ejecutar ffprobe: {err}',
    '키프레임 분석 실패 ({reached}/{duration}초에서 중단): {err}':
        'Falló el análisis de fotogramas clave (se detuvo en {reached}/{duration} s): {err}',
    '포트 {port}를 열 수 없습니다: {err}':
        'No se pudo abrir el puerto {port}: {err}',
    '재인코딩용 인코더가 없습니다.':
        'No hay ningún codificador para recodificar.',
    'ffmpeg 오류: {msg}':
        'Error de ffmpeg: {msg}',
    '영상 복사':
        'vídeo copiado',
    '영상 재인코딩':
        'vídeo recodificado',
    '음성 없음':
        'sin audio',
    '{codec} 코덱 미지원':
        'códec {codec} no compatible',
    '음성 트랙 #{n}이 없습니다.':
        'No existe la pista de audio n.º {n}.',
    '영상 트랙이 없습니다.':
        'No hay pista de vídeo.',
    '음성 {label} 복사':
        'audio {label} copiado',
    '음성 {label} → AAC 2ch':
        'audio {label} → AAC 2ch',
    '표시 시각 정보 없음(ctts 누락)':
        'sin marcas de tiempo de presentación (falta ctts)',
    '컨테이너 변환':
        'conversión de contenedor',
    'HEVC 태그 {tag}→hvc1':
        'etiqueta HEVC {tag}→hvc1',
    '기본 외 음성 트랙 선택':
        'pista de audio no predeterminada',
    'H.264 {profile} 미지원':
        'H.264 {profile} no compatible',
    'H.264 레벨 {level} 초과':
        'nivel H.264 superior a {level}',
    'HEVC {profile} 미지원':
        'HEVC {profile} no compatible',
    'HEVC 레벨 {level} 초과':
        'nivel HEVC superior a {level}',
    '4K H.264 한계로 {fps}fps':
        '{fps} fps por el límite de H.264 en 4K',
    '자막 추출':
        'Extrayendo subtítulos',
    '전체 길이를 알 수 없어 HLS로 보낼 수 없습니다.':
        'Se desconoce la duración total, por lo que no se puede enviar como HLS.',
    '사용 가능한 H.264 인코더가 없습니다.':
        'No hay ningún codificador H.264 disponible.',
    '불러온 파일이 없습니다.':
        'No hay ningún archivo cargado.',
    'HLS 준비가 되지 않았습니다.':
        'HLS no está listo.',
    '켜진 자막이 없습니다.':
        'No hay ningún subtítulo activado.',
    '키프레임 분석':
        'Analizando fotogramas clave',
    '자막 #{n}이 없습니다.':
        'No existe el subtítulo n.º {n}.',
    '자막 #{n}은 고를 수 없습니다 ({why}).':
        'No se puede elegir el subtítulo n.º {n} ({why}).',
    '내장#{n}':
        'Integrado n.º {n}',
    '(기본)':
        '(predeterminada)',
    '(지원 안 함)':
        '(no compatible)',
    'ffprobe 오류':
        'Error de ffprobe',
    'ffprobe 출력 해석 실패':
        'No se pudo leer la salida de ffprobe',
    '내장':
        'Integrado ',
    '{n}개':
        '{n} líneas',
    '지원 안 함':
        'no compatible',
    '읽기 실패':
        'error de lectura',
    '추출 실패':
        'error de extracción',
    '비어 있음':
        'vacío',
    '{names}을(를) 찾지 못했습니다.\n\n찾아본 곳:\n- {folder}\n- PATH 환경 변수\n\nPowerShell이나 명령 프롬프트에서 설치할 수 있습니다:\nwinget install Gyan.FFmpeg\n\n설치한 뒤 CastPlayer를 다시 실행해 주세요.':
        'No se encontró {names}.\n\nSe buscó en:\n- {folder}\n- la variable de entorno PATH\n\nPuede instalarlo desde PowerShell o el símbolo del sistema:\nwinget install Gyan.FFmpeg\n\nDespués de instalarlo, vuelva a ejecutar CastPlayer.',
    '{names}을(를) 찾지 못했습니다.\n\n찾아본 곳:\n- {folder}\n- PATH 환경 변수\n\n터미널에서 설치할 수 있습니다:\nbrew install ffmpeg\n(Intel Mac은 README의 설치 절을 보세요)\n\n설치한 뒤 CastPlayer를 다시 실행해 주세요.':
        'No se encontró {names}.\n\nSe buscó en:\n- {folder}\n- la variable de entorno PATH\n\nPuede instalarlo desde Terminal:\nbrew install ffmpeg\n(En un Mac con Intel, consulte la sección Instalación del README)\n\nDespués de instalarlo, vuelva a ejecutar CastPlayer.',
    '로그 파일을 만들 수 없습니다: {path} ({err})':
        'No se pudo crear el archivo de registro: {path} ({err})',
    '{err}\n\nCastPlayer가 이미 실행 중이거나 다른 프로그램이 포트 {port}를 쓰고 있습니다.\nconfig.json의 server_port로 포트를 바꿀 수 있습니다.':
        '{err}\n\nCastPlayer ya se está ejecutando o otro programa está usando el puerto {port}.\nPuede cambiar el puerto con server_port en config.json.',
    '재생 / 일시정지':
        'Reproducir / Pausa',
    '볼륨 ±5%':
        'Volumen ±5%',
    '음소거 전환':
        'Activar/desactivar silencio',
    '정지 (TV 플레이어 종료)':
        'Detener (cierra el reproductor del televisor)',
    '파일 열기':
        'Abrir archivo',
    '기기 다시 찾기':
        'Buscar dispositivos de nuevo',
    '프로그램 종료':
        'Salir',
    'Shift+클릭':
        'Mayús+clic',
    '자막 싱크 버튼을 0.1초 단위로':
        'Botones de sincronía de subtítulos en pasos de 0,1 s',
    '지원 형식':
        'Formatos compatibles',
    '송출 방식':
        'Método de envío',
    '도움말':
        'Ayuda',
    '단축키':
        'Atajos de teclado',
    '5초 뒤로 / 앞으로':
        'Atrás / adelante 5 s',
    '영상':
        'Vídeo',
    '닫기':
        'Cerrar',
    '원본 송출':
        'Enviado directamente',
    'HLS 변환':
        'HLS',
    'HLS 재인코딩':
        'HLS recodificado',
    '{app} 정보':
        'Acerca de {app}',
    'IP로 기기 추가':
        'Añadir dispositivo por IP',
    '기기 IP 주소:':
        'Dirección IP del Chromecast:',
    '확인 실패':
        'no se pudo comprobar',
    '인코더: {name}':
        'Codificador: {name}',
    '올바른 IP 주소가 아닙니다: {ip}':
        'No es una dirección IP válida: {ip}',
    '로컬 동영상 → Chromecast 송출':
        'Vídeos locales → Chromecast',
    '감지 중 또는 없음':
        'detectando o ninguno',
    '미연결':
        'Sin conexión',
    '연결 중':
        'Conectando',
    '연결됨':
        'Conectado',
    '끊김':
        'Desconectado',
    '파일':
        'Archivo',
    '영상 원본':
        'vídeo sin cambios',
    '자막 싱크 {sign} 0.5초 (Shift+클릭: 0.1초)':
        'Sincronía de subtítulos {sign}0,5 s (Mayús+clic: 0,1 s)',
    '{ext} 원본 송출':
        '{ext} enviado directamente',
    '{ext} → HLS 변환':
        '{ext} → HLS',
    '{ext} → HLS 재인코딩':
        '{ext} → HLS recodificado',
    '음성 원본':
        'audio sin cambios',
    '음성 AAC 2ch로 변환':
        'audio convertido a AAC estéreo',
    '기기 다시 찾기 (F5)':
        'Buscar dispositivos de nuevo (F5)',
    '{n}초 뒤로':
        'Atrás {n} s',
    '재생 / 일시정지 (Space)':
        'Reproducir / Pausa (Espacio)',
    '{n}초 앞으로':
        'Adelante {n} s',
    '정지 (S) · TV 플레이어 종료':
        'Detener (S) · cierra el reproductor del televisor',
    '음소거 (M)':
        'Silencio (M)',
    '자막 작게':
        'Subtítulos más pequeños',
    '자막 크게':
        'Subtítulos más grandes',
    '끄기':
        'Desactivados',
    '{n}초':
        '{n} s',
    '{name}을(를) 자동으로 찾지 못해 {host}로 확인합니다…':
        'No se encontró {name} automáticamente. Comprobando {host}…',
    '기기를 찾는 중…':
        'Buscando dispositivos…',
    '{ip} 확인 중… 목록에 나타나면 [연결]을 누르세요.':
        'Comprobando {ip}… Pulse [Conectar] cuando aparezca en la lista.',
    ' — 다시 연결 중…':
        ' — reconectando…',
    '동영상 열기':
        'Abrir vídeo',
    '재생 완료':
        'Reproducción terminada',
    '캐시를 비웠습니다.':
        'Se vació la caché.',
    '종료 중… (정지 → TV 플레이어 종료 → 연결 해제)':
        'Saliendo… (detener → cerrar el reproductor del televisor → desconectar)',
    '음성':
        'Audio',
    '자막':
        'Subtítulos',
    '자막 크기':
        'Tamaño de subtítulos',
    '자막 싱크':
        'Sincronía de subtítulos',
    '동영상 파일을 여기에 끌어다 놓으세요':
        'Arrastre aquí un archivo de vídeo',
    '먼저 기기를 연결하세요':
        'Conecte primero un dispositivo',
    '연결 해제':
        'Desconectar',
    '연결':
        'Conectar',
    '{name}을(를) 찾지 못했습니다.':
        'No se encontró {name}.',
    '기기를 먼저 찾으세요 (F5).':
        'Busque primero los dispositivos (F5).',
    '다시 연결됨. 끊긴 위치부터 이어서 재생합니다.':
        'Reconectado. Continuando desde donde se detuvo.',
    '기기에 다시 연결하지 못했습니다. [연결]을 눌러 주세요.': 'No se pudo volver a conectar al dispositivo. Pulse [Conectar].',
    '다시 연결하지 못했습니다. 기기가 보이면 [이어서 재생]을 누르세요.': 'No se pudo reconectar. [Reanudar] al ver el dispositivo',
    '이어서 재생': 'Reanudar',
    '파일이 없습니다: {path}':
        'No se encontró el archivo: {path}',
    '재생 요청을 보냈습니다.':
        'Solicitud de reproducción enviada.',
    '불러오기 실패: {msg}':
        'Error al cargar: {msg}',
    '음성 변경 실패: {msg}':
        'Error al cambiar la pista de audio: {msg}',
    'TV에서 플레이어가 종료되었습니다.':
        'Se cerró el reproductor en el televisor',
    '불러오기 실패: {name} ({code})':
        'Error al cargar: {name} ({code})',
    '연결됨. 재생 버튼을 누르면 이어서 재생합니다.':
        'Conectado. Pulse Reproducir para continuar.',
    '동영상':
        'Vídeos',
    '모든 파일':
        'Todos los archivos',
    '먼저 기기를 연결하세요.':
        'Conecte primero un dispositivo.',
    '재생 중인 파일을 정지하고 새 파일을 재생하겠습니까?\n\n{name}':
        '¿Detener el archivo en reproducción y cambiar al nuevo?\n\n{name}',
    '음성 트랙을 바꿨습니다.':
        'Pista de audio cambiada.',
    '로그 기록 켬':
        'Registro activado',
    '로그 기록 끔':
        'Registro desactivado',
    '자막 추출 캐시를 지우겠습니까?\n(다음에 열 때 다시 만듭니다)':
        '¿Vaciar la caché de subtítulos?\n(Se vuelve a crear la próxima vez que se abra un archivo)',
    '파일을 불러오는 중입니다. 종료하겠습니까?':
        'Se está cargando un archivo. ¿Salir de todos modos?',
    '마지막 기기':
        'El último dispositivo',
    '메뉴':
        'Menú',
    '파일 열기…':
        'Abrir archivo…',
    'IP로 기기 추가…':
        'Añadir dispositivo por IP…',
    '기기 연결 해제':
        'Desconectar dispositivo',
    '옵션':
        'Opciones',
    '시작 시 마지막 기기 자동 연결':
        'Conectar al último dispositivo al iniciar',
    '테마':
        'Tema',
    '언어':
        'Idioma',
    '로그 기록':
        'Registro',
    '시작 시 마지막 기기 자동 연결 켜기':
        'Activar la conexión al último dispositivo al iniciar',
    '시작 시 마지막 기기 자동 연결 끄기':
        'Desactivar la conexión al último dispositivo al iniciar',
    '로그 기록 켜기':
        'Activar el registro',
    '로그 기록 끄기':
        'Desactivar el registro',
    '로그 폴더 열기':
        'Abrir carpeta de registros',
    '캐시 비우기…':
        'Vaciar caché…',
    'CastPlayer 정보':
        'Acerca de CastPlayer',
    '시스템 설정 따르기':
        'Usar la configuración del sistema',
    '어둡게':
        'Oscuro',
    '밝게':
        'Claro',
    '고대비가 켜져 있습니다. 시스템 설정에서 바꾸세요.':
        'El contraste alto está activado. Cámbielo en la configuración del sistema.',
    # ---- ui/tracks.py (F9-11, D096) ----
    '한국어': 'Coreano',
    '영어': 'Inglés',
    '일본어': 'Japonés',
    '중국어': 'Chino',
    '스페인어': 'Español',
    '프랑스어': 'Francés',
    '독일어': 'Alemán',
    '러시아어': 'Ruso',
    '이탈리아어': 'Italiano',
    '포르투갈어': 'Portugués',
    '태국어': 'Tailandés',
    '베트남어': 'Vietnamita',
    '인도네시아어': 'Indonesio',
    '아랍어': 'Árabe',
    '힌디어': 'Hindi',
    '언어 정보 없음': 'Sin información de idioma',
    '기본': 'predeterminada',
    '내장 {fmt}': 'integrado {fmt}',
    '{n}줄': '{n} líneas',
    # ---- 불러오기 취소 (F2-10, D099) ----
    '취소': 'Cancelar',
    '불러오기를 취소했습니다.': 'Se canceló la carga.',
    '정보 읽기': 'Leyendo información del archivo',
    '음성 변경을 취소했습니다.': 'Se canceló el cambio de audio.',
    '추출 중': 'Extrayendo',
    '추출 중단': 'Extracción detenida',
    '변환 전': 'Sin convertir',
    '이 언어는 변환 못 함': 'No se puede convertir este idioma',
    '변환 중': 'Convirtiendo',
    '변환 실패': 'Error de conversión',
    '추출 중 {n}%': 'Extrayendo {n}%',
    '변환 중 {n}%': 'Convirtiendo {n}%',
    '내장 자막을 준비했습니다.': 'Los subtítulos incrustados están listos.',
    '불러오는 중': 'Cargando',
    '다시 연결 중': 'Reconectando',
    '정지': 'Detenido',
    '재생 중': 'Reproduciendo',
    '버퍼링 중': 'Almacenando en búfer',
    '자막 추출 {n}%': 'Extrayendo subtítulos {n}%',
    '기기를 찾았습니다: {name}': 'Dispositivo encontrado: {name}',
    '기기 찾기 완료: {n}대': 'Búsqueda terminada: {n} dispositivos',
    '기기를 찾지 못했습니다. 같은 네트워크인지 확인하거나 메뉴 → IP로 기기 추가를 쓰세요.': 'No se encontraron dispositivos. Comprueba que estás en la misma red o usa Menú → Añadir dispositivo por IP….',
    '기기 찾는 중 · {n}대': 'Buscando dispositivos · {n}',
    '로그 기록 중': 'Registrando',
    '디버그 로그 기록 중': 'Registro de depuración activo',
    '로그를 기록하고 있습니다.': 'Se está escribiendo un archivo de registro.',
    '디버그 로그를 기록하고 있습니다 (-v로 실행).': 'Se está escribiendo un registro de depuración (iniciado con -v).',
    '프로그램을 다시 켜면 이 로그는 지워집니다.': 'Este registro se borra al reiniciar el programa.',
    '누르면 로그 폴더를 엽니다.': 'Pulse para abrir la carpeta de registros.',
    '내장 자막을 적용하기 위해 영상을 다시 불러옵니다.': 'Recargando para añadir los subtítulos incrustados.',
    '자막 싱크를 적용하기 위해 영상을 다시 불러옵니다.': 'Recargando para aplicar la sincronía de subtítulos.',
    '변환한 그림 자막을 적용하기 위해 영상을 다시 불러옵니다.': 'Recargando para añadir los subtítulos de imagen convertidos.',
    'TV에서 다른 앱을 쓰고 있습니다. ▶를 누르면 이어서 재생합니다.': 'Otra aplicación está en uso en el televisor. Pulse ▶ para continuar la reproducción.',
    # ---- ui/help.py 도움말 글 (D168) ----
    '빠른 시작':
        'Inicio rápido',
    '1. TV와 PC를 같은 네트워크에 연결하고 프로그램을 켭니다. 처음에는 목록에서 기기를 고르고 {connect}을 누르세요. 다음부터는 마지막에 쓴 기기에 자동으로 연결합니다. 파일은 기기에 연결된 뒤에 열 수 있습니다.':
        '1. Conecte el televisor y el PC a la misma red e inicie el programa. La primera vez, elija su dispositivo en la lista y pulse {connect}. Después, el programa se conecta solo al último dispositivo. Podrá abrir un archivo cuando haya un dispositivo conectado.',
    '2. 동영상 파일을 창으로 끌어다 놓거나 {menu} → {open}로 엽니다. 준비가 끝나면 TV에서 바로 재생됩니다. PC 화면에는 영상이 나오지 않습니다.':
        '2. Arrastre un archivo de vídeo a la ventana o use {menu} → {open} para abrirlo. Se reproduce en el televisor en cuanto está listo. El vídeo no se muestra en el PC.',
    '3. 창의 버튼이나 단축키, TV 리모컨으로 조작합니다. 정지하거나 프로그램을 끄면 TV의 플레이어도 종료됩니다. 영상은 PC가 계속 보내 주므로, 보는 동안 PC를 끄거나 절전 상태로 두지 마세요.':
        '3. Controle la reproducción con los botones de la ventana, los atajos de teclado o el mando del televisor. Al detener la reproducción o cerrar el programa, también se cierra el reproductor del televisor. El PC envía el vídeo todo el tiempo, así que no lo apague ni deje que se suspenda mientras ve la película.',
    '원본 동영상과 자막 파일은 바꾸지 않습니다. 꺼내거나 변환한 자막은 임시로만 두고, 프로그램을 끄면 지웁니다.':
        'Los archivos originales de vídeo y subtítulos no se modifican. Los subtítulos extraídos o convertidos se guardan solo temporalmente y se borran al cerrar el programa.',
    '기기 연결':
        'Conectar un dispositivo',
    '기기가 목록에 없으면 {menu} → {rescan}를 누르세요. 그래도 없으면 {menu} → {add_ip}에 TV의 IP 주소를 넣고, 목록에 나타난 기기를 골라 {connect}을 누르세요. IP 주소는 TV의 네트워크 설정에서 볼 수 있습니다.':
        'Si su dispositivo no está en la lista, use {menu} → {rescan}. Si sigue sin aparecer, escriba la dirección IP del televisor en {menu} → {add_ip}, elija el dispositivo cuando aparezca en la lista y pulse {connect}. La dirección IP se encuentra en los ajustes de red del televisor.',
    '재생 중에 연결이 끊겨도 2분 안에 다시 연결되면 보던 자리에서 이어집니다. 그보다 오래 걸리면 재생을 종료하고, 기기가 다시 보일 때 {connect} 버튼이 {resume}으로 바뀝니다. 누르면 끊긴 위치부터 이어집니다. 이 위치는 다른 파일을 열거나 다른 기기에 연결하거나 프로그램을 끄면 지워집니다.':
        'Si la conexión se corta durante la reproducción y vuelve en menos de 2 minutos, el vídeo continúa donde estaba. Si tarda más, la reproducción termina y, cuando el dispositivo vuelve a aparecer, el botón {connect} cambia a {resume}. Púlselo para continuar desde donde se cortó. Esta posición se olvida al abrir otro archivo, conectarse a otro dispositivo o cerrar el programa.',
    '{menu} → {disconnect}를 누르면 TV의 재생을 멈추고 연결을 끊습니다. 다시 연결해도 저절로 이어지지 않고, 재생 버튼을 누르면 보던 자리부터 재생합니다.':
        '{menu} → {disconnect} detiene la reproducción en el televisor y corta la conexión. Al volver a conectarse, el vídeo no continúa solo. Pulse el botón de reproducir para seguir donde estaba.',
    '프로그램을 켤 때 자동으로 연결하지 않게 하려면 {options} → {auto}을 끄세요.':
        'Para que el programa no se conecte solo al iniciarse, desactive {options} → {auto}.',
    '파일을 열면 TV가 재생할 수 있는지 보고 방식을 자동으로 고릅니다. 고른 방식은 파일 이름 아래에 보입니다.':
        'Al abrir un archivo, el programa comprueba si el televisor puede reproducirlo y elige el método por sí solo. El método elegido se muestra debajo del nombre del archivo.',
    '{direct}: TV가 바로 재생할 수 있는 mp4입니다. 화질과 소리가 원본 그대로입니다.':
        '{direct}: un mp4 que el televisor puede reproducir directamente. La imagen y el sonido no cambian.',
    '{remux}: 영상은 그대로 두고 파일 형식(컨테이너)을 TV에 맞게 변환합니다. TV가 재생할 수 있는 영상이 든 mkv, 음성이 Dolby나 DTS인 mp4, 첫 번째가 아닌 음성을 고른 mp4가 여기에 해당합니다. 화질은 그대로이고, 음성은 필요할 때만 변환합니다.':
        '{remux}: la imagen no cambia, solo se adapta el contenedor al televisor. Se usa con un mkv cuyo vídeo puede reproducir el televisor, un mp4 con audio Dolby o DTS y un mp4 en el que ha elegido una pista de audio distinta de la primera. La calidad de imagen es la misma y el audio se convierte solo cuando hace falta.',
    '{transcode}: 10비트 H.264나 XviD처럼 TV가 재생하지 못하는 영상을 재인코딩합니다. PC 자원을 많이 쓰고 화질이 조금 낮아집니다. FHD보다 크고 31fps가 넘는 영상은 프레임 수를 절반으로 줄입니다.':
        '{transcode}: el vídeo que el televisor no puede reproducir, como H.264 de 10 bits o XviD, se vuelve a comprimir. Consume muchos recursos del PC y reduce un poco la calidad de imagen. Los vídeos de más de Full HD con más de 31 fotogramas por segundo se reducen a la mitad de fotogramas.',
    '음성과 자막':
        'Audio y subtítulos',
    '{audio} 목록에서 다른 음성을 고르면 보던 자리에서 다시 불러오느라 잠깐 끊깁니다. TV에 그대로 보낼 수 없는 음성은 스테레오 AAC로 변환합니다.':
        'Al elegir otra pista en la lista {audio}, el vídeo se vuelve a cargar en la misma posición, por lo que se interrumpe un momento. El audio que no se puede enviar tal cual al televisor se convierte a AAC estéreo.',
    '{sub} 목록에는 영상에 들어 있는 내장 자막과, 같은 폴더에 영상과 같은 이름으로 둔 자막 파일이 나옵니다. 영화.ko.srt처럼 이름에 언어를 적어 두면 언어를 알아봅니다.':
        'La lista {sub} muestra los subtítulos incluidos en el vídeo y los archivos de subtítulos de la misma carpeta que tienen el mismo nombre que el vídeo. Si indica el idioma en el nombre, como en pelicula.es.srt, el programa lo reconoce.',
    '화면 언어와 같은 언어의 자막이 있으면 자동으로 켜집니다. 없으면 첫 번째 자막 파일을 켜고, 자막 파일도 없으면 끈 채로 재생합니다. 자막을 끄려면 {off}를 고르세요.':
        'Los subtítulos en el mismo idioma que el programa se activan solos. Si no hay, se usa el primer archivo de subtítulos, y si tampoco hay archivos, los subtítulos quedan desactivados. Para quitarlos, elija {off}.',
    '{size}를 바꾸면 TV에 바로 보이고, 다음에 켤 때도 유지됩니다.':
        'Los cambios en {size} se ven al momento en el televisor y se conservan la próxima vez que inicie el programa.',
    '{sync}의 − 버튼은 자막을 빨리, + 버튼은 늦게 나오게 합니다. 한 번에 0.5초, Shift를 누른 채 클릭하면 0.1초씩 바뀝니다. 마지막으로 누르고 1.5초 뒤에 영상을 다시 불러오느라 잠깐 끊깁니다. 파일을 다시 열면 0으로 돌아갑니다.':
        'En {sync}, el botón − muestra los subtítulos antes y el botón + los muestra después. Cada clic cambia 0,5 segundos, o 0,1 segundos si mantiene pulsada la tecla Mayús. El vídeo se vuelve a cargar 1,5 segundos después del último clic, por lo que se interrumpe un momento. El valor vuelve a 0 al abrir de nuevo el archivo.',
    '그림 자막':
        'Subtítulos de imagen',
    '블루레이의 PGS, DVD의 VobSub, sup·idx 파일은 글자가 아니라 그림으로 된 자막입니다. 이런 자막을 고르거나 자동으로 선택되면 텍스트로 변환해 보냅니다. idx 파일은 같은 이름의 sub 파일이 옆에 있어야 합니다.':
        'Los PGS de Blu-ray, los VobSub de DVD y los archivos sup e idx son subtítulos formados por imágenes, no por texto. Cuando elige uno, o se elige automáticamente, se convierte a texto y se envía. Un archivo idx necesita a su lado el archivo sub con el mismo nombre.',
    '변환은 재생하는 동안 백그라운드에서 진행되고, 영화 한 편에 보통 1~2분 걸립니다. 목록에 진행률이 보이고, 끝나면 영상을 다시 불러와 자막을 켭니다. 변환 중에 다른 자막을 고르면 변환을 멈춥니다.':
        'La conversión se hace en segundo plano durante la reproducción y suele tardar de 1 a 2 minutos por película. La lista muestra el progreso. Al terminar, el vídeo se vuelve a cargar y los subtítulos se activan. Si elige otro subtítulo, la conversión se detiene.',
    '글자가 가끔 틀리거나 말줄임표가 빠질 수 있습니다. 같은 내용의 텍스트 자막이 있으면 그것을 고르는 편이 정확합니다.':
        'Puede haber alguna letra equivocada o faltar puntos suspensivos. Si hay un subtítulo de texto con el mismo contenido, es más exacto.',
    '영어, 한국어, 중국어, 일본어, 러시아어와 스페인어, 프랑스어, 독일어 같은 여러 유럽 언어를 읽을 수 있습니다. 아랍어, 태국어, 힌디어 등은 읽지 못해 "{nolang}"이 붙고 고를 수 없습니다.':
        'El programa puede leer inglés, coreano, chino, japonés, ruso y muchos idiomas europeos, como español, francés y alemán. No puede leer árabe, tailandés, hindi y algunos otros, que aparecen con "{nolang}" y no se pueden elegir.',
    '내장 DVB 자막에는 "{unsupported}"이 붙고 고를 수 없습니다. macOS 14와 Intel Mac에서는 그림 자막이 모두 그렇습니다.':
        'Los subtítulos DVB dentro de un vídeo aparecen con "{unsupported}" y no se pueden elegir. En macOS 14 y en los Mac con Intel ocurre lo mismo con todos los subtítulos de imagen.',
    '문제가 생겼을 때':
        'Si algo no funciona',
    '기기를 찾지 못하면 TV가 켜져 있는지, PC와 TV가 같은 공유기에 연결돼 있는지 확인하세요.':
        'Si no se encuentra ningún dispositivo, compruebe que el televisor está encendido y que el PC y el televisor están conectados al mismo router.',
    'macOS에서는 시스템 설정 → 개인정보 보호 및 보안 → 로컬 네트워크에서 허용했는지도 확인하세요.':
        'En macOS, compruebe también que el acceso está permitido en Ajustes del Sistema → Privacidad y seguridad → Red local.',
    '기기는 연결되는데 영상이 나오지 않으면 방화벽이 막았을 수 있습니다. TV는 PC의 8765 포트로 영상을 받으므로, 개인 네트워크에서 CastPlayer를 허용하세요.':
        'Si el dispositivo se conecta pero no aparece el vídeo, puede que lo bloquee un cortafuegos. El televisor obtiene el vídeo del puerto 8765 del PC, así que permita CastPlayer en las redes privadas.',
    '큰 파일을 불러오는 데 오래 걸리면 {cancel}를 눌러 멈출 수 있습니다.':
        'Si un archivo grande tarda mucho en cargarse, pulse {cancel} para detener la carga.',
    '문제를 알릴 때는 {options} → {log}을 켜고 같은 문제를 다시 일으킨 뒤, {open_logs}로 로그 파일을 복사해 두세요. {log}이 켜진 채 프로그램을 다시 켜면 이전 로그는 지워집니다.':
        'Para informar de un problema, active {options} → {log}, haga que el problema se repita y copie los archivos con {open_logs}. Si reinicia el programa con {log} activado, el registro anterior se borra.',
    '로그에는 TV와 PC의 IP 주소, TV 이름, 파일 이름과 경로가 들어 있을 수 있습니다. 올리기 전에 그 부분을 가리세요.':
        'El registro puede contener las direcciones IP del televisor y del PC, el nombre del televisor y nombres y rutas de archivos. Ocúltelos antes de publicarlo.',
    '설치와 방화벽 안내 (README)':
        'Instalación y cortafuegos (README)',
    '문제 알리기 (GitHub Issues)':
        'Informar de un problema (GitHub Issues)',
    '대부분 원본 유지':
        'Casi siempre se mantiene',
    '불러오기·음성 변경 취소':
        'Cancelar la carga o el cambio de audio',
    '가장 흔한 형식. H.264·HEVC 영상이면 대부분 {direct}':
        'El formato más común. Vídeo H.264 o HEVC: normalmente {direct}',
    '영화에 많이 쓰는 형식. H.264·HEVC 영상이면 화질 손실 없이 {remux}':
        'Habitual en películas. Vídeo H.264 o HEVC: {remux}, sin cambiar la calidad de imagen',
    '아이폰이나 카메라로 촬영한 동영상. mkv와 같은 방식으로 송출':
        'Vídeo grabado con un iPhone o una cámara. Igual que mkv',
    '방송 녹화나 블루레이 영상. H.264·HEVC는 mkv와 같은 방식, MPEG-2는 {transcode}':
        'Grabaciones de TV y Blu-ray. H.264 o HEVC: igual que mkv. MPEG-2: {transcode}',
    '웹에서 쓰는 형식. VP9·AV1 영상이므로 {transcode}':
        'Se usa en la web. El vídeo es VP9 o AV1, por eso: {transcode}',
    '오래된 형식. 대부분 {transcode}':
        'Formatos antiguos. Normalmente {transcode}',
    '텍스트로 표시':
        'Se muestran en el televisor como texto',
    '내장 텍스트 자막':
        'Subtítulos de texto dentro del vídeo',
    '텍스트로 변환해 표시':
        'Las imágenes se convierten a texto',
    '내장 DVB 자막':
        'DVB dentro del vídeo',
    'mp4를 원본 송출할 때만 유지, 그 외에는 스테레오로 변환':
        'Se mantiene solo si el mp4 se envía directamente; si no, se convierte a estéreo',
    'Dolby, DTS, FLAC, Opus 등':
        'Dolby, DTS, FLAC, Opus, etc.',
    '스테레오로 변환':
        'Se convierte a estéreo',
}
