# AGENTS.md - MapMyPic 프로젝트 가이드

- **앱 이름**: `MapMyPic`
- **GitHub 저장소**: `https://github.com/ch1126park-collab/20261217_MapMyPic.git`

이 프로젝트는 **GPS EXIF 정보가 없는 사진에 GPS 위치 정보를 주입하는 앱(`MapMyPic`)**을 개발하는 것을 목표로 합니다.  
개발 전 과정에서 `superpowers` 스킬들을 체계적으로 활용하여 품질과 일관성을 유지하며, 모든 소스코드와 문서는 위 GitHub 저장소(`origin`)에 저장합니다.

---

## 단계별 필수/권장 스킬

### 1. 기획 및 설계 단계
- **`brainstorming`**: 앱의 요구사항(지원 이미지 포맷, 위치 지정 방식, 일괄 처리, 원본 보존 정책, 기술 스택 등)을 구체화하고 설계를 확정하기 전에 반드시 사용합니다.
- **`writing-plans`**: 설계가 확정되면, 구현에 들어가기 전에 단계별 작업 계획을 작성할 때 사용합니다.

### 2. 구현 및 개발 단계
- **`using-git-worktrees`**: 기존 작업과 격리된 브랜치/워크트리에서 안전하게 기능 개발을 시작할 때 사용합니다.
- **`test-driven-development`**: GPS 좌표 변환(DD ↔ DMS), EXIF 읽기/쓰기, 파일 백업 등 핵심 로직을 구현하기 전에 테스트를 먼저 작성하여 안정성을 보장합니다.
- **`executing-plans`**: 작성된 구현 계획을 현재 세션에서 단계별로 직접 실행할 때 사용합니다.
- **`subagent-driven-development`** / **`dispatching-parallel-agents`**: UI, EXIF 처리 모듈, 테스트 등 독립적인 작업을 여러 에이전트로 나누어 처리할 때 사용합니다.
- **`generative_ui`** *(전역 기본 규칙 연동)*: UI 변경 사항을 구현하기 전, 인터랙티브 HTML 비포/애프터 미리보기를 생성해 승인을 받을 때 사용합니다.

### 3. 디버깅 및 검증 단계
- **`systematic-debugging`**: 메타데이터 손상, 포맷 호환성 문제, 좌표 오차 등 버그나 테스트 실패가 발생했을 때 근본 원인을 체계적으로 분석하기 위해 사용합니다.
- **`verification-before-completion`**: 기능 구현이나 수정이 끝났다고 보고하기 전에 실제 테스트와 빌드 결과를 직접 실행하여 검증할 때 사용합니다.

### 4. 리뷰 및 마무리 단계
- **`requesting-code-review`** / **`receiving-code-review`**: 주요 기능 구현 완료 후 코드 품질을 점검하거나 리뷰 피드백을 기술적으로 검증·반영할 때 사용합니다.
- **`finishing-a-development-branch`**: 모든 구현과 테스트가 통과한 뒤 브랜치를 병합하거나 마무리할 때 사용합니다.

---

## 기본 원칙
- **`using-superpowers`**: 모든 작업 시작 시 현재 상황에 맞는 스킬이 있는지 먼저 확인하고 해당 스킬의 지침을 따릅니다.
- **UI 변경 시 Before/After 사전 승인 필수**: UI를 수정하거나 새로 추가할 때는 코드를 고치기 전에 반드시 `generative_ui` 등을 사용해 **Before / After 미리보기**를 사용자에게 먼저 보여주고, **승인을 받은 뒤**에 실제 코드를 수정합니다.
