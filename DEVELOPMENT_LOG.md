# MapMyPic Development Log

## 2026-12-17 ~ 2026-12-18

### 1. 프로젝트 초기화 및 설계
- `AGENTS.md`, `.gitignore`, `README.md` 작성 및 GitHub(`ch1126park-collab/20261217_MapMyPic`) 연동
- 아키텍처 확정: Python FastAPI 로컬 백엔드 + Leaflet(OpenStreetMap) + 장소 검색 UI (`docs/001.설계문서_20261217.md`)
- 구현 계획 수립 (`docs/002.구현계획_20261217.md`)

### 2. 핵심 모듈 및 백엔드 구현 (TDD)
- `app/exif_service.py`: DD ↔ DMS 변환, JPEG EXIF GPS 읽기/쓰기/제거, `GPSProcessingMethod` 기반 원본 vs `MapMyPic` 주입 구분, `DateTimeOriginal` 조회, 폴더/하위 폴더 스캔
- `app/main.py`: `/api/photos`, `/api/photo-file`, `/api/thumb`(200px 경량 썸네일 캐시), `/api/geotag`, `/api/clear-gps`, `/api/pick-folder`(Windows `IFileDialog` `FOS_PICKFOLDERS`, UTF-8), `/api/shutdown`
- `tests/`: `pytest` 11개 테스트 전체 통과 (실제 사진 픽스처 테스트 포함)

### 3. 프론트엔드 UI 및 단일 `.exe` 패키징
- `app/static/index.html`:
  - Leaflet 일반/위성 지도 전환, ArcGIS World Geocoder + Nominatim 장소 검색(Plus Code/한글 국가명 정리), 좌표 직접 입력/붙여넣기, 최근 위치 히스토리
  - 인라인 썸네일 + 크기 조절 슬라이드 바(`localStorage` 저장) + 좌우 간격 드래그 리사이저
  - 파일명/촬영일시 정렬, `Shift+클릭` 범위 선택, `↑`/`↓` 방향키 탐색, 선택 사진 하이라이트, 폴더명 우선 경로 표시
  - 확대 보기 모달 (`←`/`→` 이전·다음, `↑`/`↓` 및 휠 확대·축소, 마우스 드래그 패닝, `Space` 선택 토글, `Enter` 즉시 GPS 적용, 선택 상태 배지 및 촬영일시 표시)
  - 지도 위 드래그 앤 드롭 GPS 주입 (실시간 핀 미리보기 + 확인 팝업)
  - `하위 폴더` 및 `원본 덮어쓰기` 기본 체크 + 최초 실행 안내 팝업(`다시 보지 않기` / `실행 취소` / `진행(확인)`)
- `launcher.py`, `build_exe.ps1`, `app/static/app.ico`: PyInstaller(`--onefile`) 기반 단일 실행 파일(`dist/MapMyPic.exe`) 빌드 및 브라우저 종료 시 서버 자동 종료
- `.github/workflows/release.yml`: 태그(`v*`) 푸시 시 Windows `MapMyPic.exe` 자동 빌드 및 GitHub Release 업로드

### 4. 안정성 및 사용성 추가 개선
- `launcher.py`: 실행 시 `8000`번부터 사용 가능한 빈 포트 자동 탐색
- `app/main.py` / `app/static/index.html`:
  - `/favicon.ico`로 `app.ico` 제공하여 브라우저 탭 파비콘 적용
  - Google Maps Plus Code(예: `75GC+H8V`) 직접 디코딩으로 해외 주소 정확도 개선
  - 손상/비표준 이미지(`UnidentifiedImageError` 등) 예외 처리로 `/api/thumb`, `/api/geotag` 500 오류 방지
  - 새로고침/탭 이동 시 서버가 꺼지지 않도록 `beforeunload` 기반 `/api/shutdown` 호출 제거
  - `[폴더 찾기]` 다이얼로그 열 때 현재 입력된 폴더 경로 기본 선택(`SetFolder` / `SetFileName`)
  - 상단 헤더 `[? 도움말]` 버튼 및 단축키 안내 모달 추가
- `.github/workflows/test.yml`: `main` 푸시 및 PR 시 `pytest -v` 자동 실행 CI 워크플로우 추가
- `build_exe.ps1`: 빌드 시 `C:\DATA\Development\20260421_ChansPhotoFrame_byAI\Tools\MapMyPic\MapMyPic.exe`로 자동 배포

## 2026-12-27 (v1.1.0)
- `dotnet_app/ExifService.cs`: GDI+ UTF-16LE `GPSProcessingMethod` 널 바이트 제거로 `GPS (MapMyPic)` 인식 버그 수정, 수동 적용 정확도(`MapMyPic:high|medium|low`) 저장/파싱 추가, `ReadPhotoItem()` 1회 오픈 통합 + `Parallel.For` 병렬 스캔.
- `dotnet_app/Program.cs`: `/api/geotag`·`/api/clear-gps` 오류 로깅 및 `failed` 건수 응답, `CleanOldLogs(14)`, `/api/browse` 상위 경로 폴백, `/api/thumb` EXIF 내장 썸네일(`0x501B`) 즉시 반환 + 300건 메모리 캐시/무효화, `AppVersion = "1.1.0"` 및 어셈블리 버전 설정.
- `app/static/index.html`: 배지 오른쪽 한국어 주소 표시(`localStorage` 캐시 영속화, `isConnected` 순서 버그 수정), 정확도 선택(`높음/중간/낮음`) 및 정확도 필터(`중간 이하`/`낮음만`) + 필터 건수/초기화 버튼, 50장 단위 분할 렌더링, 폴더 브라우저 브레드크럼·최근 폴더(초기화 포함)·상위 버튼 폴백, 도움말 모달 안내 보강 및 주소 캐시 초기화 버튼, 헤더/타이틀 `v1.1.0` 배지, `Esc` 모달 일괄 닫기.
- `.github/workflows/`: `release.yml`을 `build_dotnet.ps1` 빌드로 전환, `test.yml`에 `.NET` 빌드 검증 추가, `v1.1.0` 태그 푸시.

## 2026-12-27 (v1.1.1 / v1.1.2)
- `v1.1.1`: 버전 배지·어셈블리 버전 동기화, 도움말 모달 주소 캐시 건수(`N건`) 표시 및 릴리스 태그 발행.
- `v1.1.2`: 폴더 스캔 시 `불러오기` 버튼 비활성화 및 `불러오는 중...` 표시, 선택 정확도(`localStorage`) 기억 및 변경 시 상태바 안내, 마지막 연 폴더 자동 복원·자동 스캔·`Enter` 불러오기, 유효하지 않은 마지막 폴더(400) 자동 정리, `로그 폴더 열기` 버튼(`/api/open-logs`) 추가.

## 2026-12-27 (v1.1.3)
- `dotnet_app/Program.cs`: `/api/reveal-file?path=...` (탐색기에서 파일 선택 상태로 열기), `AppVersion = "1.1.3"`.
- `app/static/index.html`: 확대 보기 모달에 `📂 폴더 열기`, `📋 좌표 복사`, `📍 지도에서 보기`, `🗺️ Google 지도` 버튼 추가 및 하단 선택 좌표 옆 `↗ Google 지도` 링크 추가.
- `README.md`: 초경량 `.NET` 빌드(~124 KB) 및 최신 기능·단축키 안내 반영.
