# PR CI

## 실행 조건

`main` 대상 PR의 생성·추가 커밋·재오픈(`opened`, `synchronize`, `reopened`) 시 세 워크플로가 실행된다. PR 설명 수정은 실행 조건에 포함하지 않는다. 경로 필터나 앱 유무에 따른 검사 생략 조건은 없다. 같은 PR·워크플로의 새 실행은 이전 실행을 취소한다.

| 워크플로 | 검사 환경·명령 |
| --- | --- |
| [Backend CI](../.github/workflows/backend-ci.yml) | Ubuntu 24.04·Java 21, `./gradlew check integrationTest bootJar --no-daemon` |
| [Frontend CI](../.github/workflows/frontend-ci.yml) | Ubuntu 24.04·Node.js 24·pnpm 10.34.9, `install --frozen-lockfile`, `check`, `build` |
| [Infrastructure CI](../.github/workflows/infra-ci.yml) | Terraform 1.17.2·Python 3.13.3, fmt·3개 스택 validate·배포 계약·회귀 검사·Compose·ShellCheck·Checkov |

Actions 참조는 커밋 SHA로 고정하고 권한은 `contents: read`로 제한했다. push·머지 후 배포를 수행하는 CD는 구성하지 않았다.

## 검사 범위

백엔드 `check`에는 Spotless·단위 검사가 포함된다. `integrationTest`를 별도로 실행해 PostgreSQL·Valkey Testcontainers 검사를 수행한다. 실패해도 취소된 실행이 아니면 생성된 테스트 보고서를 7일간 보관한다. 개발용 `.env`나 AWS 인증은 CI에 제공하지 않는다.

프론트 `check`는 ESLint·Prettier·TypeScript 검사이며 `build`는 타입 검사와 프로덕션 번들 생성이다. packageManager와 pnpm lockfile로 설치 버전을 고정한다.

인프라는 bootstrap/lab/recovery를 `init -backend=false -lockfile=readonly`로 검사한다. 배포 계약과 실행기는 가상 입력·모의 응답으로 검증한다. AWS 인증·plan/apply/destroy·GHCR 게시·컨테이너 실행을 CI에서 수행하지 않는다. Checkov 예외는 자원별 사유를 기록하며 전체 실패 무시나 soft-fail을 사용하지 않는다.

## 머지와 실제 적용

저장소 운영 규칙은 필수 CI 통과 후 `main` 머지이며 필수 리뷰 승인 인원은 두지 않는다. 워크플로 파일 자체가 GitHub 보호 규칙을 설정하는 것은 아니다. 원격 보호 규칙은 GitHub 저장소 설정에서 관리한다.

실제 배포는 운영자가 로컬 AWS 인증 후 plan을 검토하고 명시적으로 apply하는 방식이다. 원격 CI 상태 조회·머지·배포는 각각 사용자 요청 범위에 따른다.

초기 CI 구성 검증은 [2026-12-09 기록](../evidence/ci/2026-12-09-validation.md), 최종 인프라 정적 분석은 [2026-12-13 기록](../evidence/report/2026-12-13-checkov.txt)을 참고한다.
