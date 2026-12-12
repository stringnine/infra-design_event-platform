# 백엔드 실행·검증 안내

## 기반
Java 21, Spring Boot 4.1.1, Gradle 9.7.1, 로컬 PostgreSQL 17.11·Valkey 8.1.12다. AWS 관리형 엔진은 PostgreSQL 17.12·Valkey 8.0을 사용했다.
Wrapper SHA-256과 의존성 Lock File을 추적한다.
도메인별 controller/service/repository/dto/entity/code, 공통 global 구조를 사용한다.
한마음 저장소는 구조 참고 자료이며 기능 코드는 이번 과제용으로 새로 작성했다.

## 로컬 실행
1. JDK 21을 사용한다.
2. scripts/dev/New-LocalEnv.ps1로 추적되지 않는 .env를 생성한다.
3. 컨테이너가 필요할 때 Docker Desktop Linux 엔진을 켠다.
4. docker compose up -d --wait postgres를 실행한다.
5. scripts/dev/Start-Backend.ps1로 앱을 실행한다.

환경 생성 스크립트는 기존 .env를 덮어쓰지 않고 임의의 개발용 키·비밀번호를 생성한다.
값을 화면에 출력하지 않는다. Start-Backend.ps1은 허용된 환경 변수만 전달하고 종료 시 복원한다.
로그인할 관리자·가상 사용자 비밀번호는 사용자가 로컬 .env에서 확인한다.

local 프로필과 SEED_ENABLED=true일 때만 seed를 실행한다.
관리자는 ADMIN_LOGIN_ID/ADMIN_PASSWORD를 사용한다. 기존 비밀번호·권한은 덮어쓰지 않는다.
가상 사용자는 testuser00001부터 SEED_USER_COUNT개이며 SEED_USER_PASSWORD를 사용한다.
행사가 하나도 없을 때 가상 행사 3개를 생성한다. 기존 데이터는 삭제하지 않는다.
prod 프로필은 seed를 실행하지 않는다.

캐시는 .env에서 CACHE_ENABLED=true를 설정하고 아래 명령으로 Valkey를 실행한 뒤 앱을 재기동한다.

~~~powershell
docker compose --profile cache up -d --wait postgres valkey
~~~

앱까지 컨테이너로 실행하는 방식은 다음과 같다. 호스트 앱과 같은 8080에서 동시에 실행하지 않는다.

~~~powershell
docker compose --profile app --profile cache up -d --build --wait
~~~

호스트 앱은 Ctrl+C, 컨테이너는 docker compose --profile app --profile cache down으로 종료한다.
데이터 볼륨은 유지하며 -v 옵션은 기본 절차에 포함하지 않는다.

## 인증
JWT는 HttpOnly·SameSite=Lax·/api 경로의 EVENT_ACCESS_TOKEN 쿠키로 전달한다.
Access Token은 30분이며 서버 세션·Refresh Token·인증용 Redis는 사용하지 않는다.
모든 인스턴스에 같은 JWT 설정·안전한 서명 키를 공급해야 한다.
AWS는 EC2 역할로 Secrets Manager에서 공유 키를 조회해 보호된 런타임 환경 파일로 공급한다.

CSRF는 별도 HttpOnly 쿠키와 기본 BREACH 마스킹을 사용한다. 클라이언트 순서는 API.md를 따른다.
매 JWT 요청마다 CSRF를 바꾸지 않으며, 실제 로그인·로그아웃 후에는 CSRF를 다시 조회한다.
로컬 HTTP는 COOKIE_SECURE=false, prod 기본은 true다.
HTTP 전용 AWS 과제 시연은 가상 계정으로 한정하고 false를 명시해야 한다.
HTTPS를 구현했다고 기록하지 않는다.

쿠키 삭제는 복사된 JWT의 즉시 무효화를 의미하지 않는다. 토큰 자체는 만료까지 유효하다.

## 캐시와 정합성
- CACHE_ENABLED=false면 Redis를 사용하지 않는다.
- 행사 목록 페이지·상세 메타데이터 TTL은 기본 60초다.
- 행사 생성 커밋 후 목록 캐시를 무효화한다.
- 정원·개인 내역은 PostgreSQL에서 읽는다.
- Redis 오류는 DB 대체 조회로 처리하고 5초 동안 재시도를 우회한다.
- 캐시 장애·무효화 경쟁 중 소개 정보는 TTL 동안 오래된 값일 수 있다. 최종 신청 승인은 DB가 결정한다.

로컬 DB 역할은 개발용 소유자다. AWS RDS는 운영자가 준비한 전용 event_app 역할로 실행하며 master 계정을 앱에 제공하지 않는다.

## 관측
| 경로·헤더 | 역할 |
| --- | --- |
| /actuator/health/liveness | ALB·컨테이너의 앱 프로세스 검사 |
| /actuator/health/readiness | 앱 수용 상태 검사 |
| /actuator/health | DB 등을 포함한 전체 건강 상태 |
| /actuator/metrics | ADMIN용 메트릭 |
| X-App-Instance | 처리 인스턴스 |
| X-App-Version | 앱 버전 |
| X-Request-Id | 요청 식별자 |

DB·캐시 장애로 앱이 불필요하게 전부 교체되지 않도록 ALB는 liveness를 검사한다.
DB 상태·오류율은 별도로 감시한다. AWS는 Docker awslogs·CloudWatch Agent·대시보드·경보를 사용한다. 외부 알림 수신처는 연결하지 않고 콘솔에서 관측한다.

내장 http.server.requests와 추가 지표를 제공한다.
- event_platform.auth.logins: 성공·실패
- event_platform.cache.lookups: hit/miss/bypass/error
- event_platform.registrations.completed: DB 커밋 후 확정 신청 건수

캐시 히트율은 hit/(hit+miss)로 계산하며 우회·오류는 별도로 기록한다.

## 검사
~~~powershell
.\app\backend\gradlew.bat -p app/backend spotlessCheck test bootJar
.\app\backend\gradlew.bat -p app/backend integrationTest
~~~

test는 Docker 없는 검사, integrationTest는 integration 태그 검사다.
통합 검사는 PostgreSQL 1개·Valkey 1개를 테스트 JVM에서 공유하고 개발 DB와 연결하지 않는다.
테스트마다 서로 다른 사용자·행사를 생성한다. 비밀번호·JWT 키는 런타임에만 생성한다.
Dockerfile은 프로젝트 루트를 빌드 컨텍스트로 사용한다.
이미지 빌드·컨테이너 기동은 Java 테스트와 별도로 검증 결과를 기록한다.

## 패키징 검사 재현

Python 3과 로컬 .env가 필요하다. 다음 검사는 개발 DB 볼륨 대신 별도 임시 DB와 임의의 로컬 포트를 쓴다.
가상 관리자·사용자·행사로 가입부터 신청·로그아웃까지 확인한다.
캐시 기능 자체는 앞의 integrationTest로 확인한다.

~~~powershell
docker build -t event-platform-backend:local -f app/backend/Dockerfile .
docker compose -p event-platform-backend-verify -f docker-compose.yml -f tests/smoke/compose.verify.yml --profile app up -d --no-build --wait
$verificationAddress = (docker compose -p event-platform-backend-verify -f docker-compose.yml -f tests/smoke/compose.verify.yml --profile app port backend 8080).Trim()
python -X utf8 tests/smoke/backend_smoke.py --base-url "http://$verificationAddress"
~~~

확인 후 아래 명령으로 검증 전용 프로젝트의 임시 데이터까지 정리한다.
일반 개발 프로젝트의 종료 명령과 구분한다.

~~~powershell
docker compose -p event-platform-backend-verify -f docker-compose.yml -f tests/smoke/compose.verify.yml --profile app down --volumes --remove-orphans
~~~

실제 수행 결과: [2026-12-09 검증 기록](../evidence/backend/2026-12-09-validation.md).
