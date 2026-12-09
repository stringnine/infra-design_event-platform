# 백엔드 MVP 검증 — 2026-12-09

## 검증 대상

- 검증 당시 브랜치: codex/backend-mvp. 이 검증 시점에는 commit·push하지 않았으며 이후 feat/1-backend-mvp로 이름을 변경했다.
- Java 21.0.9, Gradle Wrapper 9.7.1, Spring Boot 4.1.1.
- Docker Engine 29.9.2 Linux, Docker Compose v5.6.1.
- PostgreSQL 17.11, Valkey 8.1.12. 실제 외부 개인정보·AWS 리소스는 사용하지 않았다.
- 핵심 기능을 작성한 뒤 Docker 통합 검증을 묶어서 수행했다.

## Java 검사

실행 명령:

~~~powershell
.\app\backend\gradlew.bat -p app/backend spotlessApply test integrationTest bootJar --write-locks --no-daemon
.\app\backend\gradlew.bat -p app/backend spotlessCheck test bootJar --no-daemon
~~~

두 명령 모두 BUILD SUCCESSFUL이다. 마지막 spotlessCheck로 포맷이 적용된 상태도 확인했다.
최종 JUnit XML 기준 실패·오류·건너뜀은 모두 0개다.

| 분류 | 클래스 | 성공 |
| --- | --- | ---: |
| 단위 | JwtSecurityTests | 5 |
| 단위 | EventReadCacheTests | 2 |
| 통합 | AuthIntegrationTests | 7 |
| 통합 | AuthTokenIntegrationTests | 1 |
| 통합 | CacheIntegrationTests | 2 |
| 통합 | RegistrationIntegrationTests | 7 |
| 합계 | 단위 7 + 통합 17 | 24 |

통합 검사는 테스트 JVM 내 PostgreSQL·Valkey를 공유하고 개발용 DB를 사용하지 않았다.
Gradle HTML/XML 원본은 app/backend/build/reports/tests/와 build/test-results/에 생성되며 Git에서는 제외한다.

주요 확인 결과:

- 인증된 JWT 쿠키가 있어도 CSRF 헤더 없는 변경 요청은 403이다.
- 만료된 JWT 쿠키로도 공개 행사를 조회할 수 있으며 보호된 경로는 401이다.
- USER의 관리자 접근은 403, 개인 신청 목록은 본인 자료만 반환한다.
- 정원 5명에 서로 다른 사용자 20건을 병렬 요청: 201 5건, 409 15건. DB 정원 카운터·신청 행은 각각 5개다.
- 동일 사용자의 병렬 신청 20건: 201 1건, 409 19건. 카운터·신청 행은 각각 1개다.
- 위 병렬 검사는 최대 12개 작업 스레드로 실행했다. RPS·p95 측정이 아니다.
- DB INSERT 실패 시 같은 트랜잭션의 정원 증가도 롤백됐다.
- Redis 메타데이터 캐시 적중과 캐시된 행사에 대한 실시간 DB 정원 조회를 확인했다.
- 캐시 장애의 DB 대체 조회·재시도 대기는 단위 검사로 확인했다.

초기 실패와 수정은 [ai-log.md](../../ai-log.md)에 기록했다. 최초 Valkey 이미지 태그 오류와
쿠키 JWT의 CSRF 정책 결함을 수정한 뒤 전체 통합 검사를 다시 실행한 결과다.

## Docker 패키징·실제 HTTP 흐름

~~~powershell
docker build -t event-platform-backend:local -f app/backend/Dockerfile .
~~~

이미지 빌드에 성공했다. 개발 DB·고정 포트를 사용하지 않는 별도 프로젝트
event-platform-backend-verify를 기동해 건강 상태가 healthy가 된 뒤 검사했다.
당시 임시 override는 .local/compose.verify.yml이었으며 같은 설정을 tests/smoke/compose.verify.yml에 보관했다.

~~~powershell
docker compose -p event-platform-backend-verify -f docker-compose.yml -f .local/compose.verify.yml --profile app up -d --no-build --wait
$verificationAddress = (docker compose -p event-platform-backend-verify -f docker-compose.yml -f .local/compose.verify.yml --profile app port backend 8080).Trim()
python -X utf8 tests/smoke/backend_smoke.py --base-url "http://$verificationAddress"
~~~

결과는 PASS다. 13개 항목은 liveness, 인스턴스 헤더, 가상 seed, 회원가입, 로그인,
권한, 행사 생성, 신청, 중복 거절, 잔여 정원, 내 신청, 관리자 신청자, 로그아웃이다.
로그아웃 후 보호 경로 401도 확인했다. 캐시 비활성 상태로 검사했으며 비밀번호·쿠키는 출력하지 않았다.

검사 후 해당 프로젝트의 컨테이너·임시 DB 볼륨·네트워크를 정리했다.
정리 전 Compose 프로젝트 라벨을 확인했고 이후 해당 프로젝트 컨테이너가 없음을 확인했다.
Docker Engine과 검증한 앱 이미지는 남겨 두었다.

- 호스트 JAR SHA-256: 7add46732b1a6d80eb115064e33b9b529df9280782d8e97c2792ea233a26089e
- 로컬 이미지 ID: sha256:92e90cf31c277c09cf879946e7fff16cb2434a614ce95d7908103280e333e424

## 제외 규칙·설정 확인

- git check-ignore로 no-push/의 PDF 2개, .env, 빌드 출력, Terraform State·실제 tfvars 제외를 확인했다.
- git ls-files no-push 결과는 비어 있다. 참고 PDF는 추적 중이지 않다.
- .env.example, Gradle Wrapper JAR, gradle.lockfile은 제외되지 않는다.
- Docker 빌드에서도 no-push/, PDF와 실제 .env를 제외한다.
- 로컬 .env를 임의 시크릿으로 생성했으며 기존 환경을 덮어쓰지 않았다.
- 개발 스크립트 2개 PowerShell 파서 오류 0개, 스모크 Python 구문 검사 성공.
- docker compose --profile app --profile cache config --quiet 성공.
- git diff --check 및 Git 추적 대상 텍스트의 줄 끝 공백·개인 키/AWS 액세스 키 패턴 검사 성공.

## 확인 범위

이는 에이전트가 실제 수행한 로컬 기능·정합성·패키징 검사다.
사용자의 코드 리뷰와 시연 확인은 별개다. AWS 배포, k6 부하, 200 RPS, p95,
월간 가용성, 장애 복구·RPO·RTO, HTTPS는 아직 검증하지 않았다.
