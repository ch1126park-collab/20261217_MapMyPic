# MapMyPic Development Log

## 2026-12-17

### 1. 프로젝트 초기화 및 설계
- `AGENTS.md`, `.gitignore`, `README.md` 작성 및 GitHub(`ch1126park-collab/20261217_MapMyPic`) 연동
- 아키텍처 확정: Python FastAPI 로컬 백엔드 + Leaflet(OpenStreetMap) + Nominatim 장소 검색 UI (`docs/001.설계문서_20261217.md`)
- 구현 계획 수립 (`docs/002.구현계획_20261217.md`)

### 2. 핵심 모듈 및 백엔드 구현 (TDD)
- `app/exif_service.py`: DD ↔ DMS 변환, JPEG EXIF GPS 읽기/쓰기, 폴더 스캔 구현
- `app/main.py`: `/api/photos`, `/api/photo-file`, `/api/geotag` 엔드포인트 구현
- `pytest` 단위/API 테스트 7개 전체 통과 확인

### 3. 프론트엔드 UI 및 단일 `.exe` 패키징
- `app/static/index.html`: Leaflet 지도, 장소 검색, 지도 클릭 핀 지정, GPS 없는 사진 필터링 및 일괄 적용 UI 구현
- `launcher.py`, `build_exe.ps1`: PyInstaller(`--onefile`) 기반 단일 실행 파일(`dist/MapMyPic.exe`) 빌드 및 실행 검증

### 4. 사용성 개선
- **서버 자동 종료**: 브라우저 탭 종료 시 `beforeunload` → `/api/shutdown` 호출로 백그라운드 서버 자동 종료
- **폴더 선택 다이얼로그**: `/api/pick-folder` + `[폴더 찾기]` 버튼으로 Windows 탐색기 폴더 선택 지원
