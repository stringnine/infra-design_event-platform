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

## 2026-12-09 — AWS 설계·검증 계획 문서화

- 사용자 요청: 합의한 아키텍처와 진행 원칙을 기준으로 이슈 생성·작업 브랜치 분기 후 Markdown부터 작성.
- 관련 이슈 [#5](https://github.com/stringnine/infra-design_event-platform/issues/5), 담당자 stringnine·documentation 라벨.
- 같은 작업의 기존 이슈가 없음을 확인하고 gh 활성 계정을 사용했다. 템플릿의 5개 본문 섹션·작업 체크리스트를 유지했다.
- 로컬 main과 원격 main이 같은 cc9c7d47임을 확인하고 docs/5-aws-architecture-plan을 최신 origin/main에서 분기했다.
- 작성: [아키텍처](docs/ARCHITECTURE.md), [요구사항](docs/REQUIREMENTS.md), [검증 계획](docs/VALIDATION.md), README 링크·작업 범위·공식 참고 출처.
- 도구: Codex, PowerShell·Git·gh, GitHub 읽기 연결, AWS·HashiCorp·Grafana 공식 문서, Python 문서 검사.
- 합의 설계와 미구현 상태를 구분하고 P0~P4, W1 지속 조회·W2 10초 신청, S1·S2·백업·재생성·최종 정리를 연결했다.
- 기존 후보와 추가 제안 목표를 구분했다. 신청 p95 1초·DB 전환 3분·DB 복구 30분은 추가 제안으로 표시하고 첫 실험 전 사용자 검토 대상으로 뒀다.
- 검토 보완: k6 HTTP 지연과 브라우저 전체 지연을 구분하고 예상 4xx를 일괄 성공 처리하지 않도록 정의했다. RTO 시작점은 장애 선언으로 고정하고 앱 회복·용량 복원·DB 복구를 구분했다.
- 검토 보완: 현재 Nginx healthz의 제한, backend 교체 시 프록시 재연결, 캐시 제외 API, DB 풀 총량·NAT 장애 범위·State 비밀값 위험을 명시했다.
- 초기 문서 검사: Markdown 6개 상대 파일 링크 23개·코드 펜스·인코딩 오류 0건, 프로필 5개·RPS·신청 수·월간 중단 예산·DB 풀 산식 확인, git diff --check 통과.
- 추가 확인: bundled marked 17.0.5로 Markdown 7개·표 22개 파싱 성공, 변경 문서 7개 Gitleaks 탐지 0건, 앱·실행 설정·워크플로 변경 0건과 제외 경로 확인.
- Mermaid 4개는 검토용 원본이다. AWS 아이콘 그림·렌더링·PDF 내보내기는 이번 Markdown 작성 이후 별도 작업이다.
- 앱 소스·워크플로·Terraform 코드는 수정하지 않았고 앱 테스트·Docker·AWS 실험은 재실행하지 않았다. 기존 검증 기록을 새로 실행한 것으로 쓰지 않았다.
- AWS 자원·인증·실제 tfvars·State·plan에는 접근하지 않았으며 생성·변경·삭제를 수행하지 않았다. 커밋·푸시·PR 생성은 이번 문서 초안 작성 단계에서 수행하지 않았다.

## 2026-12-09 — AWS 아키텍처 draw.io 원본·이미지 작성

- 사용자 요청: 합의한 AWS 설계를 기존 draw.io 방식으로 열고 편집할 수 있는 원본 작성.
- 기존 이슈 #5와 `docs/5-aws-architecture-plan`에서 문서 작업을 계속했다. 초기에 이슈 본문에 그림 제작 항목을 추가했으며, 이후 사용자의 지시에 따라 이슈·PR을 생성 후 자동 수정·삭제하지 않는 규칙을 AGENTS.md에 반영했다. 해당 지시 이후 이슈·PR은 수정하지 않았다.
- 도구: Codex, Python XML·lxml, draw.io 공식 형식·AWS4 도형 참조, computer-use 스킬의 draw.io 편집기·PNG 내보내기.
- 작성: `docs/images/aws-architecture-target.drawio`, 같은 그래프의 `.xml`, 실제 내보낸 `.png`, 열기·수정 안내. 아키텍처 문서에 PNG와 원본 링크를 연결하고 출처·현재 상태를 갱신했다.
- 구성: P4 목표, AZ 2개·서브넷 6개, ALB 1개·NAT 2개·EC2 기본 2대/최대 4대, RDS Primary·Standby, Valkey Primary·Replica, 운영 서비스 패널.
- 미정 값은 후보·예시로 표시했다. 실제 AWS 배포 상태나 실험 결과로 표시하지 않았다.
- 실제 검증: 공식 mxfile XSD 통과, ID 중복·parent/source/target 참조·양수 도형 크기 검사, draw.io·XML 그래프 일치 확인. 편집기에서 도형 123개·커넥터 16개와 AWS 아이콘 표시를 확인하고 2200×1500px 흰 배경 PNG를 내보내 시각 검토했다.
- 도구 경로 보완: 브라우저의 기기 파일 선택이 연결되지 않아 편집기의 다이어그램 XML 붙여넣기로 불러왔다. PNG는 내보내기 뒤 별도 저장 위치 창에서 다운로드를 선택해 저장했다.
- 실제 그림 수정: 초기 PNG의 범례가 직각 연결선으로 꺾이고 하단 문구가 리전 경계와 겹친 것을 발견했다. 범례를 수평선 도형으로 변경하고 문구 위치를 옮긴 뒤 XML을 다시 적용·내보내 수정 결과를 확인했다.
- 최종 문서 검사: Markdown 8개·표 23개 파싱, 상대 파일 링크 39개 정상, XML 2개와 PNG 내부 mxfile 정보를 포함한 Gitleaks 탐지 0건, git diff --check 통과.
- 앱 코드·워크플로·Terraform·AWS 자원은 변경하지 않았고 앱 검사·부하·장애 실험은 재실행하지 않았다. 커밋·푸시·PR 생성은 수행하지 않았다.

## 2026-12-11 — 사용자 최종 아키텍처 이미지 참조 연결

- 사용자 요청에 따라 `docs/images/campus link-architecture.png`를 최종 표시 이미지로 사용했다.
- 루트 README에 이미지를 삽입하고 아키텍처 문서·그림 안내·보고서 경로 예시를 같은 PNG로 변경했다. 공백은 Markdown 링크에서 `%20`으로 표기했다.
- 보관 중인 XML은 초안으로 표시하고, 현재 폴더에 없는 기존 draw.io 파일의 링크를 제거했다. 이미지·XML 파일은 삭제하거나 수정하지 않았다.
- 이미지 파일 존재·문서 상대 경로와 `git diff --check`를 확인했다. 앱 검사·브라우저 조작·AWS 작업·이슈/PR 수정·커밋·푸시는 수행하지 않았다.

## 2026-12-11 — 설계 문서·최종 그림 커밋·PR 전달 준비

- 사용자 요청: 현재 문서·아키텍처 그림의 커밋·푸시와 main 대상 일반 PR 생성.
- 기존 이슈 #5와 `docs/5-aws-architecture-plan`을 유지하고, 최신 origin/main과 분기 기준 일치·같은 브랜치의 기존 PR 없음·gh 활성 계정 stringnine을 확인했다.
- 설계 문서·그림·출처와 작업 지침·AI 활용 기록을 두 커밋으로 분리하고, 이슈 번호를 포함한 명사형 한 줄 메시지를 적용한다.
- 최종 로컬 검증: 변경 대상 10개 파일·Markdown 8개, 상대 파일 링크 38개 정상, 초안 XML의 XSD·141개 셀 ID/연결 참조 검사 통과, 최종 PNG 2200×1421px 로드 성공.
- 변경 파일과 PNG 내부 정보를 포함한 Gitleaks 탐지 0건, `git diff --check` 통과. 공개 대상은 문서·XML·사용자 최종 PNG로 제한한다.
- 현재 보관 파일과 맞도록 검증 상태 표와 아이콘 출처 설명을 보완했다. 기존 이슈 본문·체크리스트·상태는 수정하지 않았다.
- 앱·실행 설정·워크플로 변경이 없어 로컬 Gradle·pnpm·컨테이너 검사를 반복하지 않았다. 원격 앱 CI는 PR 생성 후 실제 실행 결과로 확인하며 AWS 실험·Terraform 구현·머지는 이번 요청에 포함하지 않는다.
- 스테이징 검사 보완: 미추적 XML 끝의 공백·빈 줄이 `git diff --cached --check`에서 발견돼 제거했다. 기존 `git diff --check`만으로는 미추적 파일을 검사하지 못한 부분이며, XML 그래프 불변 확인 후 스테이징 검사를 다시 수행했다.

## 2026-12-11 — Terraform·AWS 배포 기반 구현과 정적 검사

- 사용자 승인: 이슈 생성·워크플로에 따른 구현, 실제 AWS 자원 없이 코드·정적 검사까지만 수행. 현재 AWS 인증 정보는 불필요하며 bootstrap plan·실제 S3 backend init부터 로컬 인증이 필요함을 설명했다.
- 기존 중복 작업이 없음을 확인하고 이슈 [#7](https://github.com/stringnine/infra-design_event-platform/issues/7)을 템플릿으로 생성했다. 담당자 stringnine·enhancement 라벨, 최신 origin/main `0763c3d`의 `feat/7-aws-terraform-deployment`에서 작업했다.
- GitHub 연결의 쓰기 권한 403으로 gh 생성으로 전환했다. 이슈 생성 이후 본문·체크리스트·상태는 수정하지 않았다.
- 구현: bootstrap·6개 모듈·단일 lab·P0~P4 입력 예시·Provider Lock File, AWS Compose·Nginx·User Data·런타임 시크릿·DB 초기화·배포 번들·Smoke·정적 검사 스크립트와 main 대상 인프라 CI.
- 비밀번호는 코드·User Data·로그에 직접 넣지 않는다. 앱 시크릿은 런타임에 조회하고 RDS master 계정과 앱 역할을 분리했다. Valkey AUTH는 고정 Provider 특성상 State에 포함될 수 있음을 명시했다.
- 설계 보완: Private DB 준비에 필요한 SSM 노드를 초기 모드에서 1대 실행하되 앱은 기동하지 않는다. 데이터 CMK·공유 ASG 역할은 lab 삭제·재생성과 분리해 bootstrap에서 보호한다.
- 실제 정적 결과: Terraform 두 루트 validate·fmt, HCL 33개·P0~P4·배포 계약, 런타임 계약 7개, ShellCheck·Bash -n, 가상 Compose 설정 검사, actionlint 통과. Checkov 232개 통과·실패 0·명시적 예외 30·파싱 오류 0.
- 실제 오류와 수정: PowerShell 인자 인용, Windows cp949·Checkov Python 연결, 중복 HCL namespace·객체 표현, ASG 준비 노드 0대의 SSM 경로 누락을 수정·재검증했다. 상세는 [정적 검증 기록](evidence/infra/2026-12-11-validation.md)에 기록했다.
- 배포 안내·인증 시점·잔존 위험·정적 보안 예외·외부 출처·Git/Docker 제외를 갱신했다. 실제 앱 Java·React 코드는 변경하지 않았다.
- 실제 AWS API·인증 파일·시크릿·기존 tfvars/State/plan에 접근하지 않았고 plan/apply/destroy·유료 호출·이미지 게시·앱 컨테이너 기동·원격 CI·커밋·푸시·PR을 수행하지 않았다. Nginx 실행 파일 검사는 Docker Engine 미기동으로 미실행이다.
- 최종 공개 대상 70개 파일·Markdown 9개·상대 링크 49개와 추적/미추적 공백 검사 통과, Gitleaks 탐지 0건. State·실제 입력·로컬 자료 제외와 Provider Lock File 추적 가능 상태를 확인했다.

## 2026-12-11 — Terraform·배포 코드 커밋·PR 전달 준비

- 사용자 요청: 이슈 #7 구현의 커밋·푸시·main 대상 일반 PR 생성, CI 결과 조회·대기 없이 PR 생성 시 종료.
- 기존 이슈·브랜치와 최신 origin/main의 동일 기준, gh 활성 계정 stringnine, 같은 브랜치의 기존 PR 없음을 확인했다.
- Terraform·배포 실행 코드·정적 검사 CI·문서/증빙을 의미 있는 네 커밋으로 분리하고 이슈 번호를 포함한 명사형 한 줄 메시지를 적용한다.
- 기존 정적 검사 결과와 AWS·Nginx 실행 파일 미검증 상태를 PR 템플릿에 구분해 기록한다. 코드 변경이 없어 긴 정적 검사를 반복하지 않고 공개 대상·공백·커밋 시크릿 검사를 수행한다.
- AWS 인증·API·plan/apply/destroy·이미지 게시·실제 배포·머지는 요청 범위 밖이며, 기존 이슈와 생성 이후 PR을 자동 수정하지 않는다.
- 커밋 직전 스테이징 검사에서 bootstrap 파일 끝의 추가 빈 줄을 발견해 정리했다. HCL 파싱 결과 불변과 Terraform fmt 검사를 확인했으며 구성 의미는 변경하지 않았다.

## 2026-12-11 — Windows·Linux Provider Lock 수정

- 사용자 요청: 두 OS에 맞는 Lock 파일 수정·검증 후 기존 PR #8 브랜치에 커밋·푸시, CI 결과 대기 제외.
- 실제 CI 실패 원인: Linux Provider 설치는 성공했으나 기존 Windows h1만 등록된 Lock의 readonly 초기화 이후 unpacked cache 검증 실패. 최초 Windows 검증만으로 Linux 호환성을 충분히 확인하지 못한 오류다.
- 공식 providers lock으로 windows_amd64·linux_amd64의 서명된 패키지를 확인하고 두 루트의 동일 Lock에 Linux h1을 추가했다. Provider 버전과 CI 읽기 전용 검사는 변경하지 않았다.
- Windows와 기존 Ubuntu WSL의 Linux Terraform 1.17.2에서 각각 bootstrap·lab의 backend 비활성 readonly init·validate를 통과했다. Linux CLI 공식 SHA-256·Lock 불변·두 파일 일치·fmt도 확인했다.
- [검증 기록](evidence/infra/2026-12-11-validation.md)과 Lock 갱신 안내를 보완했다. AWS API·인증·plan/apply/destroy·앱 검사는 수행하지 않았다.
- 이슈·PR 본문·체크리스트 수정 없이 기존 feat/7-aws-terraform-deployment에 추가 커밋·푸시하고 원격 CI 결과는 조회·대기하지 않는다.

## 2026-12-11 — Private EC2 기동 순서 의존성 보강

- 사용자 요청: 워크플로에 따른 기동 의존성 수정·정적 검사와 새 plan 생성 명령 안내. 실제 apply는 미승인 상태로 유지했다.
- 같은 작업의 기존 이슈가 없음을 확인하고 템플릿으로 [#9](https://github.com/stringnine/infra-design_event-platform/issues/9)를 생성했다. gh 활성 계정 stringnine·bug 라벨을 지정하고 최신 origin/main `7629684`에서 `fix/9-private-ec2-startup-dependencies`로 분기했다. GitHub 연결 도구의 생성 권한 403은 gh로 전환해 해결했으며 생성 후 이슈는 수정하지 않았다.
- 초기 구현의 누락: 서브넷·인스턴스 프로필 참조만으로는 NAT 경로·HTTPS 송신 규칙·IAM 정책 연결의 완료를 보장하지 못했다. 기존 정적 통과가 실제 부팅 순서까지 검증한 것은 아니었다.
- `network.app_subnet_ids`는 인터넷·NAT 경로, 서브넷 라우팅 연결, S3 Gateway Endpoint를 기다리도록 보강했다. `security.app_security_group_id`는 HTTPS 송신 규칙을, `security.instance_profile_name`은 앱 정책과 SSM 권한 연결을 기다리도록 보강했다.
- 전체 모듈에 광범위한 depends_on을 추가하지 않고 기존 Launch Template·ASG의 출력 참조를 통해 생성 순서를 전달했다. 자원 종류·사양·프로필·앱 코드·이미지·번들 구성은 변경하지 않았다.
- 실제 검사: Terraform fmt와 두 루트의 별도 TF_DATA_DIR·backend 비활성·readonly init/validate, HCL 33개·P0~P4·배포 계약, 런타임 계약 7개, ShellCheck 모두 통과. Checkov 232개 통과·실패 0개·기존 명시적 예외 30개 유지. 실행 로그는 Git 제외 경로 `.local/startup-static-checks.log`에 보관했다.
- 공개 변경분의 Gitleaks 탐지 0건과 `git diff --check` 통과를 확인했다. 검사 로그·보고서·새 plan 경로의 Git 제외도 확인했다.
- 운영자 안내에 기본 입력·배포 참조 입력의 두 파일 사용과 코드 수정 후 saved plan 재생성 원칙을 반영했다. Terraform 출력 의존성의 공식 출처를 THIRD_PARTY.md에 기록했다.
- 실제 AWS API·인증 파일·시크릿·State·기존 실제 tfvars/plan 접근과 plan/apply/destroy는 수행하지 않았다. 앱·컨테이너 실행 검사·원격 CI·커밋·푸시·PR 생성은 수행하지 않았다. 기존 로컬 입력·plan과 사용자 이미지 `docs/images/local-lab-plan.png`는 보존했다.

## 2026-12-11 — 기동 순서 보강 커밋·PR 전달 준비

- 사용자 요청: 이슈 #9 수정의 커밋·푸시·main 대상 일반 PR 생성. 원격 CI 조회·대기, 머지와 실제 apply는 제외했다.
- 운영자가 생성한 새 saved plan을 오프라인으로 검토해 79개 생성·변경 0개·삭제 0개, P0 준비 모드, 보강한 출력 의존성 3곳의 반영을 확인했다. 비밀값과 plan 원문은 출력하지 않았다.
- 검증 완료 후 코드 변경이 없어 기존 Terraform 두 루트 정적 검사·계약 검사 7개·Checkov 232개 통과 결과를 사용하고, 커밋 전 공백·변경분 시크릿 검사를 수행한다.
- Terraform 수정과 문서·출처·AI 기록을 별도 커밋으로 구성하고 이슈 번호를 포함한 명사형 한 줄 메시지를 사용한다. 실제 입력·State·plan·로그와 사용자 미추적 이미지는 공개 변경에서 제외한다.
- PR 템플릿의 전체 섹션·체크리스트를 유지하고 실제 검증 결과와 미실행 항목을 구분한다. 필수 CI 확인은 미완료로 표시하고 담당자 stringnine·bug 라벨을 초기 생성 시 지정한다. 기존 이슈는 수정하지 않으며 PR 생성 완료 후 종료한다.

## 2026-12-11 — RDS 앱 역할 초기화 권한 오류 수정

- 사용자 제보: 로컬 준비 도우미의 init-db가 포괄적인 진단 숨김 메시지로 반복 실패. 실제 RDS 초기화의 원인을 표시하지 못한 도우미 설계 오류도 함께 확인했다.
- 중복 이슈 없음과 gh 활성 계정 stringnine·최신 main `9d2eb28`을 확인하고 템플릿으로 [#11](https://github.com/stringnine/infra-design_event-platform/issues/11)을 생성했다. bug 라벨·담당자 stringnine, 작업 브랜치 `fix/11-rds-app-role-initialization`을 사용했다.
- 읽기 전용 진단: 설치된 psql 17.12, SSM 터널, TLS DB 접속 정상. RDS 관리자는 CREATEROLE 보유·PostgreSQL SUPERUSER 미보유, event_app 역할은 아직 미생성 상태였다. 마스터 시크릿은 연결 프로세스 메모리에서만 사용했고 값·주소·원문은 출력하거나 파일에 저장하지 않았다.
- 원인: 기존 ALTER ROLE에서 NOSUPERUSER·NOREPLICATION 등 관리자에게 허용되지 않은 속성 변경을 요청했다. 새 역할의 안전한 기본값과 기존 역할의 권한 속성 검사를 사용하고, 로그인·비밀번호·필요한 접근 권한만 설정하도록 수정했다. 높은 권한이 있는 기존 역할은 변경 없이 거부한다.
- 오류 진단은 초기화 단계·고정 오류 종류·SQLSTATE만 반환하도록 수정했다. 로컬 도우미도 이 진단 표식만 전달하며 SQL·비밀번호·호스트명이 담긴 원문은 출력하지 않는다.
- 실제 검증: 단위·보안 회귀 11개, HCL 33개·프로필·배포 정적 계약, Python 문법 검사 통과. 기존 로컬 PostgreSQL 17.11 이미지의 네트워크·호스트 포트·영구 볼륨 없는 임시 DB에서 비-superuser CREATEROLE 관리자를 만들어 기존 SQL의 42501 오류 재현, 수정 SQL의 생성·재실행·권한 검사와 높은 권한 역할 거부를 확인했다. 생성한 테스트 컨테이너만 식별해 제거했다.
- 실제 RDS 17.12에는 읽기 전용 조회만 수행했으며 수정 후 초기화 재실행은 운영자 확인 대상으로 남겼다. Terraform·앱 이미지·배포 번들 변경, S3 업로드·apply·커밋·푸시·PR·원격 CI 확인은 수행하지 않았다. 기존 시크릿·입력·터널 설정·사용자 이미지는 보존했다.

## 2026-12-11 — 앱 전환 plan의 S3·DB 설정 차이 보완

- 사용자 요청: S3 SSE-C 차단 유지·rds.force_ssl 적용 방식 수정, 정적 검사 후 새 앱 모드 plan 명령 안내. 사용자의 명시적 지시에 따라 기존 `fix/11-rds-app-role-initialization` 브랜치를 유지했다.
- 중복 작업 없음과 gh 활성 계정을 확인하고 템플릿으로 [#12](https://github.com/stringnine/infra-design_event-platform/issues/12)를 생성했다. 담당자 stringnine·bug 라벨을 지정했으며 기존 #11 초기화 수정과 사용자 파일은 보존했다. 같은 브랜치에서 추가 이슈를 진행하는 것은 이번 사용자 지시에 따른 예외다.
- 운영자 후속 실행의 로컬 기록에서 DB 초기화 exit 0·verify-full TLS, S3 업로드·SHA-256·KMS 검증 성공을 확인했다. 실제 비밀값은 출력하지 않았다.
- 초기 구현의 누락: S3의 SSE-C 기본 차단과 DB 파라미터 적용 방식을 명시하지 않아 앱 모드 plan에 전환과 무관한 변경이 포함됐다. 기존 정적 통과만으로 서비스가 반환한 기본값 차이를 발견하지 못했으며, 0개 생성·6개 변경·0개 삭제의 saved plan을 오프라인 검토해 확인했다.
- lab artifact·audit의 blocked_encryption_types를 SSE-C로 명시했다. artifact SSE-KMS·Bucket Key 활성화와 audit SSE-S3·Bucket Key 비활성 상태를 유지하고, rds.force_ssl 값 1의 apply_method를 기존 pending-reboot로 명시했다.
- 실제 정적 결과: Terraform fmt·bootstrap/lab의 별도 TF_DATA_DIR·backend 비활성 readonly init/validate, HCL 33개·P0~P4·배포 계약, 회귀 11개·ShellCheck 통과. Checkov 232개 통과·실패 0개·기존 예외 30개 유지. 로그는 Git 제외 경로 `.local/app-mode-settings-static-checks.log`에 보관했다.
- 배포 안내와 공식 출처를 보완했다. 새 plan은 기존 계획을 보존하는 별도 이름으로 운영자가 생성·검토하도록 안내한다. 이번 수정에서 실제 AWS API·State·실제 tfvars·시크릿 접근, plan/apply·DB 재부팅·앱 배포·커밋·푸시·PR·원격 CI 확인은 수행하지 않았다.

## 2026-12-11 — 앱 초기화·전환 설정 수정 커밋·PR 전달 준비

- 사용자 요청: 현재 브랜치에서 #11·#12 변경의 커밋·푸시·main 대상 일반 PR 생성. CI 결과 조회·대기, 머지와 실제 apply는 제외했다.
- 새 앱 모드 saved plan의 오프라인 검토에서 0개 생성·3개 변경·0개 삭제, Launch Template·ASG·정상 대상 수 경보만 변경되는 것을 확인했다. S3 SSE-C 차단·DB 파라미터 적용 방식과 데이터 자원 유지, 번들·시크릿 참조 일치도 확인했으며 원문·비밀값은 출력하지 않았다.
- 검증 이후 코드 변경이 없어 기존 정적 검사·회귀 11개·격리 PostgreSQL 검증 결과를 사용한다. 커밋 전 공개 변경분·신규 테스트의 시크릿 검사와 스테이징 공백 검사를 수행한다.
- 초기화 코드·회귀 검사는 #11, Terraform 설정은 #12의 별도 커밋으로 구성하고 공통 문서·출처·AI 기록을 추가 커밋으로 분리한다. 사용자 미추적 이미지와 실제 입력·State·plan·로컬 도우미·검사 로그는 제외한다.
- PR 템플릿 전체 섹션·체크리스트를 유지하고 두 이슈를 연결한다. 담당자 stringnine·bug 라벨을 초기 생성 시 지정하고 필수 CI 확인은 미완료로 남긴다. 기존 이슈와 생성 후 PR은 자동 수정하지 않으며 생성 완료 후 종료한다.
