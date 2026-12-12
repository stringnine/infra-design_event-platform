# Event Platform 작업 지침

## 목적과 범위
- 인프라 설계 및 구축 개인 과제다. 성능·확장, 가용성 검증과 증빙을 우선한다.
- 설명과 문서는 한국어, 코드·식별자·파일명은 영어를 사용한다.
- 현재 승인 범위는 백엔드·프론트 MVP, Git 제외 규칙과 로컬 실행·검증·컨테이너 기반, GitHub 템플릿·작업 규칙·이슈·브랜치·PR CI, 합의한 AWS 설계·정량 요구사항·검증 계획의 Markdown 문서화와 draw.io 아키텍처 원본·이미지다. 커밋·푸시·PR 생성은 해당 사용자 요청 범위와 시점을 따른다.
- 이슈 #7의 추가 승인 범위는 Terraform·AWS 배포 코드·정적 검사 CI 구현과 로컬 정적 검사다. 실제 AWS API 조회·인증·plan/apply/destroy·유료 호출·이미지 게시 승인은 포함하지 않는다.
- 사용량 절약을 우선하고 computer-use 조작은 사용자의 명시적 요청이 있을 때만 수행한다. PR 생성 요청은 생성 완료 후 종료하며 원격 CI 조회·대기는 별도 요청이 있을 때만 수행한다.
- 프론트는 React·TypeScript·pnpm, 블루 #2563EB와 합의한 5개 화면이다. 인증은 JWT 쿠키, 일반 사용자와 관리자를 구분한다.

## 구조와 구현
- `app/backend/`: Java 21, Spring Boot 4.1.1, Gradle Wrapper 9.7.1.
- `auth`, `user`, `event`, `registration` 도메인 안에 필요한 `controller/service/repository/dto/entity/code`를 둔다.
- `global`: 공통 보안, 설정, 응답, 예외, 관측 기능.
- PostgreSQL 17, Flyway, JPA를 사용한다. 정원 확보는 DB의 조건부 UPDATE와 신청 저장을 한 트랜잭션에서 처리한다.
- `config/`는 서버 설정, `scripts/`는 실행 작업, 루트 `tests/`는 시스템 실험용이다.
- 앱의 단위·통합 테스트는 `app/backend/src/test/`에 둔다.
- DTO는 Java record, 의존성은 생성자로 주입하고 공통 API 응답을 사용한다.
- 신규 라이브러리는 실제 필요와 이유를 확인하고 버전을 고정한다.
- `app/frontend/`: Node.js 24, pnpm 10.34.9, React 19.3.1, TypeScript 6.0.3, Vite 8.4.2. `src/` 아래 app·api·auth·components·hooks·lib·pages·styles로 책임을 나눈다.
- 프론트는 같은 출처의 `/api`를 사용하고 HttpOnly 쿠키와 메모리 CSRF를 연동한다. JWT·비밀번호를 localStorage에 저장하지 않는다.
- 서버 상태와 원본 자료는 백엔드가 결정한다. 정원은 상세에서 5초마다·신청 후 갱신하며 네트워크 오류가 난 신청은 자동 재시도하지 않는다.

## 검증
- 개발 중: `app/backend/gradlew.bat -p app/backend compileJava bootJar`.
- 포맷: `app/backend/gradlew.bat -p app/backend spotlessCheck`.
- 컨테이너가 필요 없는 단위 검사: `app/backend/gradlew.bat -p app/backend test`.
- PostgreSQL·Valkey 통합 검사: `app/backend/gradlew.bat -p app/backend integrationTest`.
- 사용자의 요청에 따라 컨테이너 통합 검증은 핵심 코드 작성 후 묶어서 실행한다. 기능마다 컨테이너를 기동하지 않는다.
- 실행한 검사와 미실행 검사를 구분하고, 실패를 숨기거나 측정 수치를 만들지 않는다.
- PR CI는 `.github/workflows/backend-ci.yml`과 `frontend-ci.yml`로 나누고 main 대상 PR에서 모두 실행한다. 경로 필터나 프론트 앱 미구현을 이유로 한 생략 조건을 두지 않는다.
- CI 백엔드 검사는 `check integrationTest bootJar`로 단위·통합 검사를 모두 포함한다. 프론트는 Node.js 24·pnpm의 `check`와 `build`를 기준으로 준비한다.
- 프론트 검사: `pnpm -C app/frontend check`, `pnpm -C app/frontend build`. 실행·미실행 결과를 구분하고 원격 CI 결과는 실제 PR에서 확인한다.
- 프론트 브라우저 검증은 가상 계정·자료와 격리된 로컬 DB를 사용한다. `config/nginx/frontend.conf`는 SPA 라우팅·같은 출처 API 프록시, `app/frontend/Dockerfile`은 비루트 Nginx 정적 서빙을 담당한다.
- AWS 설계는 `docs/ARCHITECTURE.md`, 목표·가정은 `docs/REQUIREMENTS.md`, 실험·판정은 `docs/VALIDATION.md`를 함께 확인한다. AWS 구축과 P0~P4 실험은 완료했으며 목표·실제 결과·상용화 대안을 구분한다. 최종 결과는 docs/REPORT.md와 evidence/report/를 기준으로 확인한다.
- 인프라 실험은 P0~P4 프로필과 W1 조회·W2 신청 부하를 구분한다. S1 장애·S2 성장의 개선 전후·백업 복구·재생성 증빙을 실제 실행 뒤 기록한다. 이 문서화 요청은 AWS 생성·변경·삭제나 Terraform 구현 승인을 대신하지 않는다.
- Terraform·배포 구현 및 인증 준비·정적 보안 예외는 `docs/INFRASTRUCTURE.md`를 기준으로 확인한다. 초기 준비 모드는 앱을 기동하지 않는 SSM 노드 1대이며, 공유 DB 데이터·시크릿·번들은 운영자가 준비한 뒤 앱 모드로 전환한다.

## 이슈와 브랜치
- 변경 작업은 관련 이슈를 확인하고 이슈 단위 브랜치에서 진행한다. 같은 작업의 이슈는 중복 생성하지 않는다.
- 단순 질문·읽기 전용 조사에는 이슈나 브랜치 생성을 강제하지 않는다.
- 이슈·PR 생성 전 `.github/`의 해당 템플릿을 반드시 읽고 사용한다. 웹·CLI·API 등 생성 방식과 관계없이 본문 섹션과 체크리스트를 유지하고, 안내 문구를 실제 작업 내용으로 채운다. 임의 양식으로 대체하지 않는다.
- 이슈 본문은 `.github/ISSUE_TEMPLATE/feature_request.md`를 사용한다.
- 이슈와 PR의 Assignee는 별도 지정이 없으면 대상 GitHub 호스트에 `gh`로 로그인된 활성 계정으로 설정한다.
- 이슈와 PR에는 작업 성격에 맞는 Label을 설정한다.
- 이슈·PR은 생성 후 별도 사용자 요청이 없으면 본문·체크리스트·제목·담당자·라벨·상태를 자동 수정하거나 삭제하지 않는다. 작업 변경과 검증 결과는 저장소 파일·커밋·최종 작업 보고에 기록한다.
- 기본적으로 최신 `main`에서 분기하고, 스택 PR은 합의한 부모 브랜치에서 분기한다. `dev` 브랜치는 사용하지 않는다.
- `main`에 직접 커밋하거나 푸시하지 않는다. 한 이슈·브랜치에는 하나의 응집된 작업 범위를 담는다.
- 타입은 `feat`, `fix`, `chore`, `docs`, `refactor`, `style`을 사용한다.
- 이슈 제목: `[Type] 작업 내용`. 예: `[Feat] 대학 연합 행사 예약 백엔드 MVP 구현`.
- 브랜치명: `type/이슈번호-작업명`. 작업명은 영어 소문자·하이픈을 사용한다. 예: `feat/1-backend-mvp`.

## 커밋
- 커밋 실행은 사용자가 요청한 범위와 시점을 따른다. 커밋을 요청받으면 의미 있는 작업 단위를 완료하고 검증한 시점에 나누어 커밋하며, 전체 이슈의 변경을 무조건 하나의 커밋으로 미루지 않는다.
- 관련 변경만 스테이징하고 Gradle Spotless 설정을 따른다. 필요하면 `app/backend/gradlew.bat -p app/backend spotlessApply`를 실행한다.
- 커밋 메시지는 `type: 작업 내용 (#이슈번호)` 형식 한 줄로 작성한다.
- 핵심 변경을 한 문장으로 요약하고 작업 내용은 반드시 명사형(추가·수정·연결·개선 등)으로 끝낸다. `~합니다/했습니다` 체와 별도 본문은 사용하지 않는다.
- 예: `feat: JWT 인증 및 행사 신청 API 추가 (#1)`.
- 상세 이유와 검증 결과는 PR에 작성한다.
- 현재 별도 pre-commit 훅은 설정하지 않았다. 훅이 도입되면 자동 수정 없이 `spotlessCheck`를 실행하고, 검증을 통과시키기 위해 Git 훅을 우회하지 않는다.

## Pull Request
- 푸시와 PR 생성은 사용자가 요청한 범위와 시점에 진행한다.
- 일반 PR의 base는 `main`, 스택 PR의 base는 합의한 부모 브랜치로 설정한다.
- 별도 요청이 없으면 리뷰 가능한 일반 PR로 생성한다.
- 제목: `Type(#이슈번호): 핵심 작업 내용`. 제목과 본문의 설명 문장은 명사형으로 작성한다.
- 본문은 `.github/pull_request_template.md`를 사용하고 관련 이슈·변경 내용·검증 명령과 실제 결과를 작성한다.
- 스크린샷은 리뷰에 도움이 되는 경우 첨부하고, 실행하지 않은 검증을 완료로 표시하지 않는다.
- 리뷰어는 사용자가 지정한 경우 설정한다. 필수 리뷰 승인 인원은 두지 않는다.
- 머지는 저장소의 필수 CI 검사 통과 후 진행한다. 이 문서만으로 GitHub의 보호 규칙이 적용되지는 않는다.
- PR 생성 요청만으로 머지하지 않는다. 머지는 사용자의 명시적 요청 범위를 따른다.

## AWS·데이터 승인 경계
- AWS 생성·변경·삭제와 유료 서비스 호출은 별도 승인과 사용자의 plan 검토가 필요하다.
- Terraform은 정적 검사만 CI로 자동화하고 실제 apply/destroy는 사용자가 검토 후 실행한다.
- 기존 파일이나 중요 데이터를 삭제하지 않는다.

## 보안과 기록
- `no-push/`는 참고 PDF와 로컬 자료 보관용이며 Git·Docker 빌드·제출 패키지에서 제외한다.
- 실제 `.env`, AWS 인증 파일, 시크릿, tfvars, State와 plan 내용을 읽어 출력하거나 커밋하지 않는다.
- `.env.example`, `.terraform.lock.hcl`, Gradle Wrapper와 의존성 Lock File은 추적한다.
- JWT·비밀번호·쿠키·요청 본문을 로그에 남기지 않는다. 실제 개인정보 없이 가상 데이터를 사용한다.
- 변경 내역과 실제 AI 오류·수정·검증은 `ai-log.md`, 외부 코드·라이브러리 출처는 `THIRD_PARTY.md`에 기록한다.
- 완료 시 구현 기능, 검증 결과와 한계를 보고한다.
