# AI 활용 기록

## 2026-12-09 — 백엔드 MVP 초기 구현

- 도구: Codex, GitHub 읽기 도구, 공식 문서 검색, PowerShell, Gradle, Docker.
- 사용자 요청: 참고 백엔드의 도메인별 계층을 활용한 독립 MVP, JWT 인증, 구현 후 묶음 통합 검증,
  no-push/의 PDF·시크릿·빌드 산출물 Git 제외.
- 사전 지침: AWS·유료 서비스·Git commit/push/PR은 별도 승인, 실제 개인정보·시크릿 출력 금지,
  사용자/관리자 권한 구분, 정원·중복은 DB 기준, 측정 결과를 임의로 만들지 않기.
- 생성 내용: 공통 응답·오류 처리, 가입·로그인, 행사·신청·관리자 API, 선택적 캐시,
  Health Check·메트릭·인스턴스 헤더, Flyway, 로컬 seed·Compose·Wrapper·검증 기반.
- 에이전트 검증: Gradle 컴파일/JAR/포맷, Docker 없는 단위 검사, 실제 PostgreSQL·Valkey 통합 검사,
  Git ignore 검사, PowerShell 구문 검사, Compose 구성 검사.
- 사용자가 직접 검토·실행한 것으로 간주하지 않는다. 사용자 코드 리뷰·시연 확인은 대기 중이다.
- 실제 AWS 인프라·k6 성능·가용성·RPO·RTO는 아직 검증하지 않았다.
- 최종 실행 결과와 명령은 evidence/backend/의 검증 기록으로 연결한다.
- 최종 Docker 이미지에서도 임시 DB로 실제 HTTP 흐름 13항목이 통과했다.
  검증용 컨테이너·임시 데이터는 정리했으며 Docker Engine과 로컬 이미지는 남겨 두었다.

### 실제 오류 1 — 관리형 엔진 버전을 Docker 태그로 잘못 적용

- AI 제안: ElastiCache에서 본 Valkey 8.2 버전을 로컬에도 적용해 valkey/valkey:8.2를 지정했다.
- 발견: 최초 integrationTest는 컨테이너 준비 중 Docker 이미지 404로 실패했다. 업무 테스트는 시작하지 못했다.
- 원인: AWS 관리형 엔진 버전과 공식 upstream Docker 태그가 같다고 가정하고 존재를 확인하지 않았다.
- 수정: 공식 Valkey 릴리스·Docker 태그를 확인하고 Compose·통합 테스트를 valkey/valkey:8.1.12로 고정했다.
- 확인 자료: https://valkey.io/download/8.1/
- 재검증: 수정된 이미지로 컨테이너가 기동했고 캐시·DB 통합 검증을 수행했다.
- 예방: 클라우드 지원 버전과 로컬 이미지 버전을 별도로 확인하고 patch·Digest를 기록한다.

### 실제 오류 2 — 쿠키 JWT에 기본 Bearer/세션 CSRF 정책을 그대로 적용

- AI 제안: JWT 쿠키 resolver와 Resource Server DSL, 기본 CSRF 구성을 함께 사용했다.
- 발견: 로그인 후 로그아웃이 예상 204 대신 403으로 실패했다.
  추가 회귀 검사에서 로그인 쿠키가 있는 POST가 CSRF 헤더 없이 예상 403 대신 201로 처리됐다.
- 원인: 헤더 Bearer 인증의 CSRF 예외와 매 요청 JWT 인증을 새 로그인처럼 처리하는 CSRF 갱신 정책을
  쿠키 인증에 그대로 적용했다. 처음의 CSRF 검사는 비로그인 요청만 확인해 이 결함을 놓쳤다.
- 수정: Spring Security의 JwtAuthenticationProvider와 Bearer 필터를 명시적으로 구성해
  쿠키 요청의 CSRF 검사를 유지했다. 요청별 세션 인증 전략에 의한 자동 갱신은 제거하고,
  실제 로그인·로그아웃 Controller에서 CSRF 쿠키를 갱신하도록 했다.
- 회귀 검사: 인증된 쿠키+CSRF 누락 거절, 로그인·로그아웃·재로그인, 연속 변경 요청,
  동일 사용자의 동시 신청을 추가·재검증했다.
- 재검증: 최종 단위 검사 7개와 전체 통합 검사 17개가 실패 없이 통과했다.
- 예방: 비로그인/로그인, 헤더/쿠키, CSRF 누락/정상/갱신을 구분해 실제 HTTP로 확인한다.

## 확인 구분

위 결과는 에이전트가 실제 실행한 자동 검사다. 로컬 통합 요청 수는 서비스 RPS 측정값이 아니다.
코드·문서·출처는 사용자가 설명할 수 있도록 최종 제출 전에 직접 검토해야 한다.

## 2026-12-09 — GitHub 작업 규칙 정비

- 사용자 요청: 한마음 저장소의 이슈·PR 템플릿 참고, 현재 백엔드 작업 이슈 생성과 `feat/이슈번호-작업명` 브랜치로 변경, 커밋 규칙 기록.
- 승인 범위: 로컬 템플릿·작업 지침 변경과 GitHub 이슈 생성, 로컬 브랜치명 변경. 커밋·푸시·PR 생성은 제외.
- 확인: 원격 저장소는 stringnine/infra-design_event-platform, 활성 gh 계정은 stringnine이며 기존 이슈는 없다.
- 사용자의 최종 지시에 따라 dev 없이 최신 main에서 작업 브랜치를 분기하고 일반 PR의 base도 main으로 설정한다.
- 머지 정책은 필수 CI 통과, 필수 리뷰 승인 인원 없음으로 반영한다. GitHub 보호 규칙과 CI 워크플로는 이번 요청에서 변경하지 않는다.
- 템플릿으로 생성한 이슈: [#1 백엔드 MVP 및 개발 기반 구축](https://github.com/stringnine/infra-design_event-platform/issues/1). 담당자 stringnine, 라벨 enhancement 지정.
- GitHub 플러그인의 이슈 쓰기가 403으로 거절되어, 로그인된 gh 계정으로 중복 여부를 다시 확인한 뒤 생성했다.
- 로컬 브랜치를 codex/backend-mvp에서 feat/1-backend-mvp로 변경했다. HEAD는 origin/main과 같은 5147181로 유지했고 기존 작업 파일을 보존했다.
- 이슈·PR 템플릿의 참조 섹션과 타입 목록, CI 체크리스트, 줄 끝 공백과 Git 제외 여부를 확인했다. 애플리케이션 코드는 변경하지 않아 Java·Docker 검사를 반복하지 않았다.

## 2026-12-09 — main 대상 PR CI 구성

- 관련 이슈 #1의 개발 기반 범위에서 backend-ci.yml과 frontend-ci.yml을 작성했다.
- 백엔드·프론트 레퍼런스의 권한·실행 취소·환경 설정 구조를 참고하고 main 대상 PR만 받도록 변경했다.
- 백엔드는 Java 21·Gradle Wrapper의 check integrationTest bootJar를 사용하고 단위·통합 보고서를 보관한다.
- 프론트는 Node.js 24·package.json에 고정된 pnpm 버전으로 install --frozen-lockfile, check, build를 준비했다.
- 사용자 확인으로 프론트 앱 구현은 제외했다. 후속 지시에 따라 변경 경로·앱 미구현에 따른 생략 조건도 두지 않았다.
- 프론트 파일이 없는 상태에서 실제 실행하면 Frontend CI가 실패하고 필수 검사 적용 시 머지를 막는 점을 설명하고 문서에 기록했다.
- 실제 검증: 공식 체크섬으로 확인한 actionlint 1.7.12 진단 0개, Gradle dry-run의 Spotless·단위·통합·JAR 태스크 포함 확인, git diff --check 성공.
- 미실행: GitHub Actions 원격 실행, 프론트 실제 설치·검사·빌드. Java 소스 변경이 없어 기존 7개·17개 검사는 반복하지 않았다.
- 커밋·푸시·PR·원격 보호 규칙 변경은 수행하지 않았다. 상세 결과는 evidence/ci/2026-12-09-validation.md에 기록했다.

## 2026-12-09 — 커밋·푸시·PR 전달

- 사용자로부터 커밋·푸시·main 대상 PR 생성 요청을 받았다. 관련 이슈는 #1, 브랜치는 feat/1-backend-mvp다.
- 초기 원격 main과 로컬 HEAD가 같은 기준 커밋임을 확인하고 동일 브랜치의 기존 PR이 없음을 확인했다.
- 개발 기반·API 기능 및 검증·CI와 작업 지침·문서 단위로 커밋을 나눈다. 명사형 한 줄 메시지에 이슈 번호를 포함한다.
- 푸시 전 검토: Git 추적 대상 98개 파일의 제외 경로·비밀값 패턴·줄 끝 공백 확인과 actionlint 진단 0개 확인.
- 기존 통합 검사 17개와 Docker HTTP 검사 13항목 기록을 보존하며, PR 생성 이후 원격 CI 결과는 PR 본문에 기록한다.
- 프론트 미구현에 따른 Frontend CI 실패는 사전에 사용자에게 설명했고 생략 조건을 추가하지 않는다. 프론트 앱 구현은 이번 승인 범위에 포함하지 않는다.
- PR은 리뷰 가능한 일반 PR로 생성하며 담당자는 활성 gh 계정 stringnine, 라벨은 enhancement·documentation을 사용한다.
- main 보호 규칙 변경과 PR 머지는 수행하지 않는다.

## 2026-12-09 — 캠퍼스링크 프론트 MVP 구현

- 사용자 요청: 합의한 화면 흐름과 이벤터스 참고 UI, 블루 키컬러, pnpm·React·TypeScript로 즉시 프론트 구현 및 기존 GitHub 작업 흐름 적용.
- 관련 이슈 [#3](https://github.com/stringnine/infra-design_event-platform/issues/3), 최신 main 기준 `feat/3-frontend-mvp` 브랜치 사용.
- 도구: Codex, 공식 문서·패키지 메타데이터, PowerShell, Node·pnpm, Docker, computer-use 스킬의 로컬 브라우저 조작.
- 구현: 공개 홈·상세, 로그인·회원가입, 내 신청, 관리자 행사 생성·신청자 조회와 실제 백엔드 연결.
- 인증: 같은 출처 API, HttpOnly JWT 쿠키, 메모리 CSRF, 인증 후 원래 행사 복귀, USER·ADMIN 화면 분리.
- 신청: 학교명·개인 1회 신청, 상세 정원 5초 갱신, 신청 후 재조회, 불확실한 요청의 자동 재시도 방지.
- 디자인: #2563EB, 반응형 카드·상세 신청 패널·모바일 하단 신청 버튼, 직접 작성한 로고·SVG·CSS 그래픽과 시스템 글꼴.
- 실행 기반: 프론트 비루트 Nginx 이미지, SPA fallback·API 프록시·healthz, Compose web 프로필.
- 실제 검증: pnpm check·build, Docker 빌드·설정·비루트 사용자, Nginx HTTP 10항목, 가상 자료로 회원가입부터 신청·관리까지 브라우저 흐름 확인.
- 별도 API 신청 후 상세 정원 100 → 99명 자동 갱신, 실제 백엔드 중단·복구 후 오류·재시도, 375px·1440px 가로 넘침 없음 확인.
- 사용자가 수정한 CI의 opened·synchronize·reopened 조건을 유지하고 edited 이벤트를 다시 추가하지 않았다.
- 상세 증빙: [프론트 검증 기록](evidence/frontend/2026-12-09-validation.md). 원격 CI는 PR의 실제 실행 결과와 구분한다.
- 최종 Git 추가 대상 145개 파일의 Gitleaks 탐지 0건과 no-push/·.env·캐시·빌드 제외, 줄 끝 공백 검사를 확인했다.
- 검증용 임시 DB·계정을 사용하는 로컬 미리보기는 화면 검토용으로 유지한다. 비밀번호·쿠키·실제 .env·참고 PDF는 추적하지 않는다.
- AWS 리소스·Terraform·성능 실험과 PR 머지는 이번 구현에 포함하지 않는다.

### 실제 오류 3 — 초기 TypeScript 설정과 JSX 오류

- 발견: 첫 check에서 CSS side-effect import 선언 누락(TS2882)과 unknown 오류 객체의 JSX 조건(TS2322)으로 실패했다.
- 수정: Vite 클라이언트 타입을 tsconfig에 연결하고 오류 조건을 Boolean 값으로 변환했다.
- 재검증: 린트·포맷·타입 검사·프로덕션 빌드를 다시 실행해 통과했다. 검사 규칙을 비활성화하지 않았다.

### 실제 오류 4 — 모바일 배너의 그래픽과 문구 겹침

- 발견: 375px 화면에서 티켓 그래픽과 하단 설명이 가까워 읽기 어려웠다.
- 수정: 모바일 배너 최소 높이와 공간을 조정하고 상세 하단 고정 신청 버튼을 연결했다.
- 재검증: 실제 모바일 폭에서 겹침·가로 넘침과 신청 모달 동작을 다시 확인하고 화면을 저장했다.

### 검증 환경 수정 — 재시작 후 API 포트 변경

- 발견: 백엔드 중단·복구 실험의 임의 호스트 포트가 재시작 후 변경돼 개발 프록시가 이전 포트를 바라봤다.
- 수정: 제외 경로의 검증용 Compose override에 18080을 지정하고 개발 프록시를 같은 대상으로 재시작했다.
- 재검증: 실제 중단 오류와 복구 후 재시도로 목록 4개 조회 성공. 앱에서 오류를 숨기거나 가짜 목록으로 대체하지 않았다.
