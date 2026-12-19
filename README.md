# MapMyPic

GPS EXIF 정보가 없는 사진에 GPS 위치 정보를 손쉽게 주입할 수 있는 로컬 웹 애플리케이션(단일 `.exe` 실행 지원)입니다.

## 주요 기능
- **단일 `.exe` 실행**: 추가 런타임 설치 없이 `MapMyPic.exe` 실행만으로 빈 포트 자동 탐색 후 로컬 서버 및 브라우저 자동 실행
- **장소 검색 & 지도 클릭**: ArcGIS World Geocoder + OpenStreetMap 기반 도로명/해외 주소 검색(Google Maps Plus Code 직접 디코딩 지원), 일반/위성 지도 전환, 좌표 직접 입력/붙여넣기
- **드래그 앤 드롭 GPS 주입**: 목록에서 선택한 사진들을 지도 위로 드래그하여 실시간 핀 확인 후 일괄 적용
- **확대 보기 모달 & 단축키**:
  - 더블클릭: 고해상도 확대 보기 모달 열기
  - `←` / `→`: 이전/다음 사진 이동
  - `↑` / `↓` 또는 마우스 휠: 확대/축소 (확대 상태에서 마우스 드래그 이동 지원)
  - `Space`: 현재 사진 선택/해제 토글
  - `Enter`: 현재 지도의 좌표로 즉시 GPS 적용
  - `Shift+클릭`: 목록 범위 선택
- **원본 vs MapMyPic 구분**: `GPSProcessingMethod` EXIF 태그를 통해 원본 GPS와 `MapMyPic` 주입 GPS를 UI에서 구분 표시
- **도움말 모달**: 상단 헤더의 `[? 도움말]` 버튼으로 단축키 및 사용법을 언제든 확인 가능

## 개발 및 빌드
- **테스트 실행**: `pytest -v`
- **로컬 실행**: `python launcher.py`
- **단일 `.exe` 빌드**: `.\build_exe.ps1` → `dist\MapMyPic.exe`

프로젝트의 단계별 개발 규칙 및 `superpowers` 스킬 활용 가이드는 [AGENTS.md](./AGENTS.md)를 참고하세요.
