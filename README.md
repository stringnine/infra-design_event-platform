# Event Platform

대규모 트래픽에 대응하는 대학 연합 행사 예약 플랫폼 인프라 설계 및 구축 과제다.

- GitHub: [공개 저장소](https://github.com/stringnine/infra-design_event-platform)
- 우선순위: 성능·확장 → 가용성
- AWS 실험 리전: 서울(ap-northeast-2)
- 현재 구현: 캠퍼스링크 MVP, Terraform 구축, P0~P4 부하·장애·확장·백업 복구 검증
- [최종 보고서 Markdown](docs/REPORT.md) · [동일 내용 PDF](docs/REPORT.pdf) · [정제한 실험 수치](evidence/report/2026-12-13-results.json)

![캠퍼스링크 AWS 아키텍처](evidence/images/campus%20link-architecture.png)

## 주요 결과

| 검증 | 실제 결과 |
| --- | --- |
| P1 조회 | 200 RPS·120,003건, API p95 14.47~16.48ms, 오류/drop 0 |
| S1 앱 장애 | 같은 로컬 명령 기준 요청 회복 P0 208.53초 → P1 13.90초 |
| S2 성장 | P3 정상 앱 대수 2→4→2, 공통 부하 오류/drop 0 |
| P4·복구 | DB 읽기/쓰기 회복 30.11초·캐시 읽기 연속성, PITR 업무 검사 12개 통과 |
| 목표 미달 | 일부 발생기 조건 실패, PITR RPO 약 18분·RTO 53분 17초 |
| 정적 분석 | Checkov 255 통과·0 실패·41개 자원별 예외 |

성공 기능과 전체 판정을 구분했다. 비용은 실제 청구액 대신 공개 단가 모델로 작성했다.

## 앱 기능

회원가입, JWT 쿠키 로그인·로그아웃, USER/ADMIN 권한, 공개 행사 목록·상세·정원 조회,
참가 신청·내 신청, 관리자 행사 생성·신청자 조회를 제공한다.
신청 기간·중복·정원은 DB에서 검증한다. 선택적 Valkey 캐시, Health Check,
처리 인스턴스·앱 버전 헤더와 가상 데이터 생성을 포함한다.

## 구성

~~~text
app/frontend/      React·TypeScript·pnpm, 5개 화면과 API 연동
app/backend/       API·Flyway·단위/통합 테스트
config/nginx/      프론트 정적 서빙·SPA 라우팅·API 프록시
infra/terraform/   State bootstrap·P0~P4 lab·별도 recovery·AWS 모듈
config/compose/    AWS 컨테이너 실행 설정
scripts/dev/       로컬 환경 생성·실행
scripts/deploy/    배포 번들·앱 기동·운영자 DB 준비
scripts/infra/     정적 검사·운영자 프로필 plan 준비
scripts/load/      부하·장애·자동 확장 검증 실행기
scripts/recovery/  표식·PITR 복원·업무 검증
tests/             시스템 실험·실행기 회귀 검사
docs/              최종 보고서 PDF/Markdown·설계·검증 결과·실행 안내
evidence/          이미지·정제한 수치·실제 검증 기록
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
- [요구사항·평가 기준](docs/REQUIREMENTS.md)
- [PR CI 구성과 현재 실행 조건](docs/CI.md)
- [프론트 실행·화면·연동 안내](docs/FRONTEND.md)
- [AWS 실제 구성·보안·실험 프로필](docs/ARCHITECTURE.md)
- [아키텍처·실험 이미지와 증빙](evidence/README.md)
- [인프라 실험 조건·실제 결과·판정](docs/VALIDATION.md)
- [Terraform·AWS 배포 코드·인증 준비·정적 검사 안내](docs/INFRASTRUCTURE.md)

최종 제출 항목과 ZIP 제외 경로는 [제출 안내](docs/SUBMISSION.md)에 정리했다. 실제 입력·State·plan 없이 예시·고정 버전과 운영자 실행 절차를 제공한다.

## 검증

~~~powershell
.\app\backend\gradlew.bat -p app/backend spotlessCheck test bootJar
.\app\backend\gradlew.bat -p app/backend integrationTest
~~~

첫 명령은 Docker가 필요 없다. 통합 테스트는 격리된 PostgreSQL·Valkey를 한 실행 안에서 공유한다.
실제 수행 결과는 evidence/backend/에 기록한다. 로컬 테스트를 AWS 성능·가용성 달성으로 해석하지 않는다.
백엔드 검증은 [단위 7개·통합 17개와 Docker HTTP 검사 13항목 성공](evidence/backend/2026-12-09-validation.md)이다.

프론트는 `pnpm -C app/frontend check`와 `pnpm -C app/frontend build`로 검사한다.
[프론트 화면·실제 연동·Nginx 검증과 증빙](evidence/frontend/2026-12-09-validation.md)에 실행 결과를 기록했다.

인프라·실행기는 로컬 회귀 135개와 bootstrap/lab/recovery 정적 검사를 통과했다. [최종 결과·증빙](evidence/report/README.md)과 [구축·재현 절차](docs/INFRASTRUCTURE.md)를 함께 제공한다.
