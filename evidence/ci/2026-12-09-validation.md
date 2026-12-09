# PR CI 구성 검증 — 2026-12-09

## 대상과 조건

- 관련 이슈: [#1 백엔드 MVP 및 개발 기반 구축](https://github.com/stringnine/infra-design_event-platform/issues/1).
- 작업 브랜치: feat/1-backend-mvp.
- backend-ci.yml과 frontend-ci.yml을 별도 구성했다.
- main 대상 pull_request의 opened·synchronize·reopened·edited 이벤트만 받는다.
- push 트리거, 경로 필터, 앱 미구현을 이유로 한 job/step 생략은 없다.
- 프론트는 CI 파일만 작성하며 앱 구현은 이번 범위에서 제외했다.

## 수행한 검사

~~~powershell
.\.local\tools\actionlint\actionlint.exe -oneline .github/workflows/backend-ci.yml .github/workflows/frontend-ci.yml
.\app\backend\gradlew.bat -p app/backend check integrationTest bootJar --dry-run --no-daemon
git diff --check
~~~

- actionlint 1.7.12 종료 코드 0, 진단 없음.
- actionlint는 공식 배포 ZIP의 SHA-256을 공식 checksums.txt와 대조한 후 실행했다.
  ZIP SHA-256: 6e7241b51e6817ea6a047693d8e6fed13b31819c9a0dd6c5a726e1592d22f6e9.
- Gradle dry-run BUILD SUCCESSFUL. Spotless, test, integrationTest, bootJar가 실행 계획에 포함됐다.
- dry-run의 SKIPPED 표시는 실행 계획만 확인한 결과이며 검사를 새로 통과했다는 뜻이 아니다.
- git diff --check 성공. 두 워크플로 파일은 Git 제외 대상이 아니다.
- 고정한 Actions 커밋의 공식 action.yml을 조회해 pnpm의 package_json_file,
  Gradle의 basic 캐시·Wrapper 검사 등 사용 입력과 Node 24 런타임을 확인했다.

## 실행하지 않은 검사

애플리케이션 코드는 변경하지 않아 PostgreSQL·Valkey 검사를 다시 기동하지 않았다.
기존 실행 결과는 단위 7개·통합 17개, 실패 0개이며
[백엔드 검증 기록](../backend/2026-12-09-validation.md)에 별도로 남아 있다.

프론트 package.json과 pnpm-lock.yaml이 없으므로 실제 설치·check·build는 수행할 수 없다.
사용자의 지시에 따라 미구현 생략 조건을 두지 않았고, 현재 상태로 실행하면 Frontend CI는 실패한다.

이 구성 검증 시점에는 커밋·푸시·PR 생성을 하지 않았다. GitHub Actions 실행 및 main 보호 규칙 적용도 수행하지 않았다.
