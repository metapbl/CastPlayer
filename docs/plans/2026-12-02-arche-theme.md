# Arche Light/Dark 테마 (D142, D143)

PRD F9. Graphite/Paper 1.4.3 → Arche Light/Dark 2.0.2 (designarche `references/pyside6-theme.md` Update 절).

1. [x] 테마 파일 교체: 1.4.3 원본과 앱 `ui/theme.py`를 비교해 앱에서 직접 고친 곳은 창 QSS로 옮김 → 2.0.2를 `--force`로 생성 → 확인: `sorted(theme.TOKENS)`가 `['danger', 'success', 'success2', 'warn']` — 직접 고친 곳은 로그 배지 QSS 3줄뿐, `ui/main_window.py` QSS로 옮김. 생성 파일의 E731은 2.0.3에서 고쳐져 `ruff.toml` 제외 없앰
2. [x] 옛 흔적 정리: `assets/icons`, `CastPlayer.spec`의 아이콘 datas 줄, THIRD_PARTY_NOTICES·README 6개 언어의 Graphite/Paper 이름·아이콘 경로 → 확인: 저장소에서 `Graphite|Paper|assets/icons` 검색 결과가 결정·이력 문서뿐 — README·고지에는 원래 없었음
3. [x] 창 QSS·색 사용 점검: `TOKENS[모드]`·`resolve()`·`icon_path` 두 인자 호출 없앰, base/surface 밝기를 가정한 규칙과 QMenu 규칙 확인 → 확인: ruff·pyright 통과, 시작 때 `Could not parse stylesheet` 없음 — 바탕 @base·카드 @surface 유지(카드를 @base로 바꾸면 라이트에서 켜진 버튼이 회색 채움으로 꺼진 버튼처럼 보임). 다크는 카드가 바탕보다 어두움
4. [x] 고대비 메뉴(D143): 테마 항목 그룹 비활성 + 맨 위 안내(비활성 QAction·구분선), `notifier.changed`에 연결, 문구 5개 사전 → 확인: F9-21 자가검사
5. [x] 자가검사: F9-1을 `apply_theme`에 넘긴 모드로 단언(offscreen은 팔레트가 안 바뀜), 색 문자열 단언은 `theme.color()`로 → 확인: `--selftest` 159/159, 18.7초
6. [x] 스크린샷: 소스·빌드 각각 다크·라이트 (`THEME_SHOT` 임시 코드, 끝나면 지우고 다시 빌드) → 확인: PNG를 사용자에게 보냄, 앱 코드에 `THEME_SHOT` 없음 — 소스는 가짜 TV 재생 중 화면, 빌드는 미연결 첫 화면. 다시 빌드한 `dist\CastPlayer`에 시험 흔적 없음
7. [x] 사람 확인: F9-8(어둡게·밝게 정렬·대비), F9-22(대비 테마 수생·사막, 켠 채 바꾸기) — 2026-12-02 사용자 1~5번 모두 예 (이번 확인의 GUI 로그는 남지 않아 로그 판정 없음)
