# Event Platform

대규모 트래픽에 대응하는 대학 연합 행사 예약 플랫폼 인프라 설계 및 구축 과제다.

- GitHub: https://github.com/stringnine/infra-design_event-platform
- 우선순위: 성능·확장 → 가용성
- AWS 실험 리전: 서울(ap-northeast-2)
- 현재 구현: 캠퍼스링크 MVP, Terraform 구축, P0~P4 부하·장애·확장·백업 복구 검증
- [최종 보고서 Markdown](docs/REPORT.md) · [동일 내용 PDF](docs/REPORT.pdf) · [정제한 실험 수치](evidence/report/2026-12-13-results.json)

![AWS 목표 아키텍처](docs/images/campus%20link-architecture.png)

## 백엔드 기능

회원가입, JWT 쿠키 로그인·로그아웃, USER/ADMIN 권한, 공개 행사 목록·상세·정원 조회,
참가 신청·내 신청, 관리자 행사 생성·신청자 조회를 제공한다.
신청 기간·중복·정원은 DB에서 검증한다. 선택적 Valkey 캐시, Health Check,
처리 인스턴스·앱 버전 헤더와 가상 데이터 생성을 포함한다.

## 구성

~~~text
app/frontend/      React·TypeScript·pnpm, 5개 화면과 API 연동
app/backend/       API·Flyway·단위/통합 테스트
config/nginx/      프론트 정적 서빙·SPA 라우팅·API 프록시
infra/terraform/   State bootstrap·P0~P4 실험 환경·AWS 모듈
config/compose/    AWS 컨테이너 실행 설정
scripts/dev/       로컬 환경 생성·실행
scripts/deploy/    배포 번들·앱 기동·운영자 DB 준비
scripts/infra/     AWS 인증 없는 정적 검사
docs/              요구사항·아키텍처·검증 계획·실행·API 계약
evidence/          실제 검증 기록
no-push/           과제 참고 PDF 등 로컬 전용 자료 (Git·Docker 제외)
~~~

## 로컬 실행 (PowerShell)

JDK 21을 사용한다. 컨테이너 실행 시에는 Docker Desktop Linux 엔진이 필요하다.

~~~powershell
.\scripts\dev\New-LocalEnv.ps1
docker compose up -d --wait postgres
.\scripts\dev\Start-Backend.ps1
~~~

캐시는 .env의 CACHE_ENABLED=true로 설정하고 아래 명령으로 Valkey를 기동한 뒤 앱을 재시작한다.

~~~powershell
docker compose --profile cache up -d --wait postgres valkey
~~~

백엔드까지 컨테이너로 실행하려면 다음 명령을 사용한다.

~~~powershell
docker compose --profile app up -d --build --wait
~~~

캐시도 사용할 때는 --profile cache를 추가한다.
프론트까지 컨테이너로 실행하려면 다음 명령을 사용한다. 프론트 주소는 http://localhost:8088이다.

~~~powershell
docker compose --profile app --profile web up -d --build --wait
~~~

프론트 개발 서버는 Node.js 24·pnpm 10.34.9 환경에서 별도 터미널로 실행한다.

~~~powershell
pnpm -C app/frontend install --frozen-lockfile
pnpm -C app/frontend dev
~~~

개발 서버 주소는 http://localhost:5173이다. 기본 백엔드 프록시 대상은 http://127.0.0.1:8080이다.

- Health: http://localhost:8080/actuator/health/liveness
- 행사 목록: http://localhost:8080/api/events
- [실행·검증 안내](docs/BACKEND.md)
- [API 계약](docs/API.md)
- [MVP 요구사항](docs/REQUIREMENTS.md)
- [PR CI 구성과 현재 실행 조건](docs/CI.md)
- [프론트 실행·화면·연동 안내](docs/FRONTEND.md)
- [AWS 목표 아키텍처·배치·보안·실험 프로필](docs/ARCHITECTURE.md)
- [AWS 그림 원본·draw.io 열기·수정 안내](docs/images/README.md)
- [인프라 실험 조건·판정·증빙 계획](docs/VALIDATION.md)
- [Terraform·AWS 배포 코드·인증 준비·정적 검사 안내](docs/INFRASTRUCTURE.md)

기존 설계 문서는 작성 당시의 목표·준비 상태를 담고 있다. 실제 AWS 구축·실험 결과와 목표 판정은 [최종 보고서](docs/REPORT.md)를 기준으로 확인한다.
수치 목표 중 초기 후보·추가 제안은 실제 실험 결과와 구분했다.

## 검증

~~~powershell
.\app\backend\gradlew.bat -p app/backend spotlessCheck test bootJar
.\app\backend\gradlew.bat -p app/backend integrationTest
~~~

첫 명령은 Docker가 필요 없다. 통합 테스트는 격리된 PostgreSQL·Valkey를 한 실행 안에서 공유한다.
실제 수행 결과는 evidence/backend/에 기록한다. 로컬 테스트를 AWS 성능·가용성 달성으로 해석하지 않는다.
현재 검증은 [단위 7개·통합 17개와 Docker HTTP 검사 13항목 성공](evidence/backend/2026-12-09-validation.md)이다.

프론트는 `pnpm -C app/frontend check`와 `pnpm -C app/frontend build`로 검사한다.
[프론트 화면·실제 연동·Nginx 검증과 증빙](evidence/frontend/2026-12-09-validation.md)에 실행 결과를 기록했다.

## 제외 자료와 시크릿

no-push/, 실제 .env, tfvars·State·plan·개인 키·빌드 산출물은 추적하지 않는다.
로컬 환경 생성 스크립트는 임의의 개발용 시크릿을 생성하고 값을 화면에 출력하지 않는다.
.gitignore는 이미 추적된 파일을 제거하지 않는다. 최종 ZIP에서도 no-push/, .git/,
빌드·캐시·시크릿을 별도로 제외해야 한다. 참고 PDF는 이동·수정하지 않았다.
