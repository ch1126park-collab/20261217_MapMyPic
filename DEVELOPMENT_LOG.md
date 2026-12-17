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
