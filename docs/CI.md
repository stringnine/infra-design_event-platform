# PR CI

## 실행 조건

- `.github/workflows/backend-ci.yml`: Backend CI.
- `.github/workflows/frontend-ci.yml`: Frontend CI.
- 두 워크플로 모두 main 대상 PR의 생성·추가 커밋·재오픈·내용/대상 수정 시 실행한다.
- 변경 경로 필터와 검사 생략 조건을 두지 않는다. 한쪽만 수정한 PR도 양쪽을 검사한다.
- push·머지 후 실행·배포는 포함하지 않는다. 머지 전에 검사하는 pull_request 이벤트를 사용한다.
- 동일 PR에 새 실행이 시작되면 같은 워크플로의 이전 실행을 취소한다.
- Actions는 확인한 공식 커밋 SHA로 고정하고 저장소 권한은 contents: read로 제한한다.

## 백엔드

Ubuntu 24.04, Temurin Java 21, 프로젝트 Gradle Wrapper를 사용한다.
Gradle 캐시는 무료 basic 공급자를 사용하고 fork PR은 읽기 전용으로 처리한다.

app/backend에서 아래 명령을 실행한다.

~~~sh
chmod +x gradlew
./gradlew check integrationTest bootJar --no-daemon
~~~

check에 포함된 Spotless·단위 검사, 별도로 등록된 integrationTest, 실행 JAR 빌드를 수행한다.
integrationTest를 명시하지 않으면 현재 check만으로는 컨테이너 통합 검사가 실행되지 않는다.
Testcontainers가 PostgreSQL·Valkey를 테스트 JVM 내에서 공유하며, CI에 개발용 .env나 AWS 인증값을 제공하지 않는다.
검사가 실패한 경우에도 취소된 실행이 아니면 생성된 단위·통합 검사 보고서를 7일간 보관한다.

## 프론트

Ubuntu 24.04, Node.js 24, pnpm을 사용한다. app/frontend에서 다음 명령을 실행한다.

~~~sh
pnpm install --frozen-lockfile
pnpm check
pnpm build
~~~

프론트 구현 시 다음 파일과 스크립트를 함께 추가한다.

- app/frontend/package.json: packageManager에 고정된 pnpm 버전, scripts에 check와 build 정의.
- check 스크립트: 린트·포맷·타입 검사 구성.
- app/frontend/pnpm-lock.yaml: 설치 결과를 고정하는 lockfile.

현재 프론트 앱은 미구현이다. 사용자의 지시에 따라 앱 유무에 따른 생략도 두지 않았다.
이 상태로 GitHub에서 실행하면 Frontend CI는 필요한 파일이 없어 실패한다.
프론트 구현 전에는 실제 린트·빌드 검증이 완료된 것으로 기록하지 않는다.

## 머지 조건

GitHub의 main 보호 규칙에서 Backend CI와 Frontend CI를 필수 검사로 지정한다.
실제 실행 후 표시되는 job 이름으로 선택하고 필수 리뷰 승인 인원은 두지 않는다.
Frontend CI를 필수로 지정하면 프론트 앱 구현·검증 전까지 해당 PR의 머지가 제한된다.
이 파일과 워크플로 작성만으로 원격 보호 규칙이 적용되는 것은 아니다.
커밋·푸시·PR 생성은 사용자가 요청한 시점에 진행한다. 원격 보호 규칙 변경과 PR 머지는 별도 요청 범위를 따른다.

로컬 구성 검사 결과: [2026-12-09 CI 검증 기록](../evidence/ci/2026-12-09-validation.md).
