# 외부 구성요소와 출처

백엔드 구현 기준 직접 도입한 구성요소와 주요 런타임·검증 의존성을 정리한다.
전이 의존성의 정확한 버전은 app/backend/gradle.lockfile, 배포 JAR의 BOOT-INF/lib에서 확인한다.
라이선스는 현재 해석한 Maven POM과 동봉 LICENSE를 기준으로 확인했다.

| 구성요소 | 버전 | 라이선스 | 출처·용도 |
| --- | --- | --- | --- |
| OpenJDK / Eclipse Temurin | Java 21 | GPL-2.0 with Classpath Exception | https://adoptium.net/ · 컴파일·실행 |
| Gradle Wrapper | 9.7.1 | Apache-2.0 | https://gradle.org/ · 빌드·Wrapper |
| Spring Boot | 4.1.1 | Apache-2.0 | https://spring.io/projects/spring-boot · API·자동 구성 |
| Spring Security | 7.1.1 | Apache-2.0 | https://spring.io/projects/spring-security · JWT·권한·CSRF |
| Hibernate ORM | 7.4.5.Final | Apache-2.0 | https://hibernate.org/orm/ · JPA |
| Flyway Community | 12.4.0 | Apache-2.0 | https://github.com/flyway/flyway · DB 마이그레이션 |
| PostgreSQL 서버 | 17.11 | PostgreSQL License | https://www.postgresql.org/ · DB |
| PostgreSQL JDBC | 42.7.13 | BSD-2-Clause | https://jdbc.postgresql.org/ · JDBC 드라이버 |
| Valkey 서버 | 8.1.12 | BSD-3-Clause | https://valkey.io/download/8.1/ · 조회 캐시 |
| Lettuce | 7.5.2.RELEASE | MIT | https://github.com/redis/lettuce · Valkey 클라이언트 |
| Jackson Databind | 3.1.5 | Apache-2.0 | https://github.com/FasterXML/jackson-databind · JSON |
| Nimbus JOSE + JWT | 10.9.1 | Apache-2.0 | https://connect2id.com/products/nimbus-jose-jwt · JWT 서명·검증 |
| Micrometer | 1.17.1 | Apache-2.0 | https://micrometer.io/ · 메트릭 |
| Testcontainers | 2.0.5 | MIT | https://java.testcontainers.org/ · 격리 DB·캐시 통합 검사 |
| JUnit Jupiter | 6.0.3 | EPL-2.0 | https://junit.org/ · 테스트 |
| Spotless Gradle Plugin | 8.10.3 | Apache-2.0 | https://github.com/diffplug/spotless · 포맷 |

JUnit·AssertJ·Mockito 등 테스트 전이 의존성은 Spring Boot BOM과 Lock File로 관리한다.
기반 Docker 이미지에 포함된 OS/JRE의 고지와 라이선스는 각 이미지에 동봉된 내용을 따른다.
상용 Flyway 제품·유료 API는 사용하지 않았다.

## 설계 참고
- https://github.com/Team-Hanmaum/hanmaum-backend : 도메인별 계층·공통 응답 구성 참고. 한마음 기능 코드는 복사하지 않았다.
- https://github.com/Team-Hanmaum/hanmaum-backend/tree/dev/.github : 이슈·PR 템플릿의 섹션 구성을 참고하고 프로젝트의 타입·검증·머지 규칙에 맞게 작성했다.
- https://github.com/Team-Hanmaum/hanmaum-backend/blob/dev/.github/workflows/ci.yml : 백엔드 CI의 Java·Gradle·검사 보고서 구조 참고.
- https://github.com/Team-Hanmaum/hanmaum-frontend/blob/dev/.github/workflows/ci.yml : 프론트 CI의 pnpm·Node·check/build 구조 참고.
- https://docs.spring.io/spring-security/reference/7.1/servlet/exploits/csrf.html : 쿠키 기반 CSRF·마스킹·로그인 후 갱신 기준.
- https://java.testcontainers.org/test_framework_integration/manual_lifecycle_control/ : 테스트 실행 중 공유 컨테이너 수명 관리.

프론트에 외부 이미지·로고·폰트는 도입하지 않았다. 프론트 라이브러리는 아래 별도 표에 기록한다.
전이 의존성 버전은 lockfile, 실제 배포 이미지의 OS·런타임 고지는 각 고정 이미지에 동봉된 LICENSE/NOTICE를 기준으로 한다.

## CI 구성요소

Actions의 전체 고정 커밋 SHA는 각 워크플로의 uses에 기록했다.
사용 입력은 해당 고정 커밋의 공식 action.yml에서 확인했다.

| 구성요소 | 참조 버전 | 출처 |
| --- | --- | --- |
| Checkout | v7.0.1 | https://github.com/actions/checkout |
| Setup Java | v6.0.1 | https://github.com/actions/setup-java |
| Setup Gradle | v6.4.0 | https://github.com/gradle/actions |
| Upload Artifact | v7.0.2 | https://github.com/actions/upload-artifact |
| Setup pnpm | v6.1.0 | https://github.com/pnpm/action-setup |
| Setup Node | v7.0.0 | https://github.com/actions/setup-node |
| actionlint (로컬 검증 도구) | 1.7.12 | https://github.com/rhysd/actionlint |

프론트 CI의 기준 런타임은 Node.js 24다. pnpm 10.34.9를 package.json의 packageManager에 고정한다.
actionlint는 공식 릴리스 체크섬을 대조해 .local에 보관하며 Git에는 포함하지 않는다.

## 프론트 구성요소

직접 의존성의 버전·라이선스는 실제 설치한 package.json에서 확인했다.
정확한 전이 버전·무결성은 app/frontend/pnpm-lock.yaml을 따른다.

| 구성요소 | 버전 | 라이선스 | 출처·용도 |
| --- | --- | --- | --- |
| Node.js | 24.23.0 | MIT 및 동봉 고지 | https://nodejs.org/ · 개발·빌드 |
| pnpm | 10.34.9 | MIT | https://pnpm.io/ · 패키지 관리 |
| React / React DOM | 19.3.1 | MIT | https://react.dev/ · UI |
| React Router DOM | 7.18.7 | MIT | https://reactrouter.com/ · SPA 라우팅 |
| Lucide React | 1.89.0 | ISC | https://lucide.dev/ · SVG 아이콘 |
| Vite | 8.4.2 | MIT | https://vite.dev/ · 개발 서버·번들 |
| Vite React Plugin | 6.3.1 | MIT | https://github.com/vitejs/vite-plugin-react · React 변환 |
| TypeScript | 6.0.3 | Apache-2.0 | https://www.typescriptlang.org/ · 타입 검사 |
| ESLint / @eslint/js | 10.16.0 / 10.0.1 | MIT | https://eslint.org/ · 정적 검사 |
| TypeScript ESLint | 8.75.0 | MIT | https://typescript-eslint.io/ · TS 린트 |
| React Hooks / Refresh ESLint | 7.1.1 / 0.5.8 | MIT | https://github.com/facebook/react · Hooks, https://github.com/ArnaudBarre/eslint-plugin-react-refresh · 개발 갱신 검사 |
| Prettier | 3.10.2 | MIT | https://prettier.io/ · 포맷 |
| globals | 17.15.0 | MIT | https://github.com/sindresorhus/globals · 브라우저·Node 전역 선언 |
| @types/react / react-dom / node | 19.3.3 / 19.3.0 / 24.19.4 | MIT | https://github.com/DefinitelyTyped/DefinitelyTyped · 타입 선언 |
| Nginx | 1.30.8-alpine | BSD-2-Clause | https://nginx.org/ · 비루트 정적 서빙·API 프록시 |

- https://event-us.kr/ : 행사 목록·배너·포스터 카드·상세 신청 패널의 화면 구성 참고.
- 캠퍼스링크 로고·파비콘·카테고리 포스터·배너는 직접 작성한 SVG·CSS이며 이벤터스의 이미지나 로고를 복사하지 않았다.
- 시스템 글꼴을 사용하며 외부 폰트 파일·CDN·유료 자산 요청은 없다.
- Node·Nginx 컨테이너 태그는 docker-library/official-images의 현재 등록 태그를 확인했다. 실제 배포 이미지의 OS·전이 의존성 고지는 각 digest 고정 이미지의 LICENSE/NOTICE를 따른다.

## AWS 설계·검증 참고
- [ALB 서브넷·대상·분산](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/application-load-balancers.html)
- [NAT Gateway의 AZ 장애 범위](https://docs.aws.amazon.com/vpc/latest/userguide/nat-gateway-basics.html)
- [RDS Multi-AZ DB instance](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZSingleStandby.html)
- [RDS 전환·재연결](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.Failover.html)
- [RDS PITR와 별도 DB 복구](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html)
- [ElastiCache Valkey Multi-AZ](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/AutoFailover.html)
- [ASG 목표 추적·워밍업](https://docs.aws.amazon.com/autoscaling/ec2/userguide/as-scaling-target-tracking.html)
- [CloudWatch Agent 수집 지표](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/metrics-collected-by-CloudWatch-agent.html)
- [Terraform S3 State·잠금](https://developer.hashicorp.com/terraform/language/backend/s3)
- [VPC NAT·Public IPv4 요금](https://aws.amazon.com/vpc/pricing/)
- [k6 내장 지표](https://grafana.com/docs/k6/latest/using-k6/metrics/reference/)
- [k6 누락 iteration](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/dropped-iterations/)
- [k6 기대 응답·실패 집계](https://grafana.com/docs/k6/latest/javascript-api/k6-http/set-response-callback/)


## Terraform·배포·정적 검사 구성요소

이슈 #7, 2026-12-11 기준. 도구는 로컬 `.local/`과 CI에서만 설치하며 앱 의존성은 추가하지 않았다.

| 구성요소 | 고정 버전 | 라이선스·공식 출처 |
| --- | --- | --- |
| Terraform CLI | 1.17.2 | BUSL-1.1, [HashiCorp](https://github.com/hashicorp/terraform) |
| AWS Provider | 6.25.0 | MPL-2.0, [고정 릴리스](https://github.com/hashicorp/terraform-provider-aws/releases/tag/v6.25.0). 공식 Registry 설치 체크섬은 bootstrap/lab/recovery의 `.terraform.lock.hcl`에 기록 |
| Checkov | 3.4.14 | Apache-2.0, [PyPI](https://pypi.org/project/checkov/3.4.14/) |
| bc-python-hcl2 | 0.4.5 | MIT, [PyPI](https://pypi.org/project/bc-python-hcl2/0.4.5/), Checkov와 같은 HCL 파서 사용 |
| PyYAML | 6.0.3 | MIT, [PyPI](https://pypi.org/project/PyYAML/6.0.3/) |
| ShellCheck | 0.12.0 | GPL-3.0, [공식 릴리스](https://github.com/koalaman/shellcheck/releases/tag/v0.12.0) |
| Docker Compose CLI | 2.40.3 | Apache-2.0, [공식 릴리스](https://github.com/docker/compose/releases/tag/v2.40.3) |
| setup-terraform Action | 3.1.2 | MPL-2.0, [HashiCorp](https://github.com/hashicorp/setup-terraform). workflow에 commit SHA 고정 |
| setup-python Action | v6 고정 SHA | MIT, [Actions](https://github.com/actions/setup-python). workflow의 SHA와 Python 3.13.3 사용 |

Checkov의 전이 HCL 파서는 패키지 의존성으로 설치된다. 인프라 계약 검사는 Checkov HCL 객체 표현을 고려하며 Terraform의 실제 Provider 스키마 검사를 함께 실행한다.
ShellCheck Linux/Windows 배포 파일과 Compose Linux 플러그인의 공식 asset SHA-256을 확인했다. CI·User Data 설치 코드에 Linux 체크섬을 고정했다.
AL2023의 Docker·AWS CLI·SSM·CloudWatch Agent·Python·jq 등 운영 패키지는 고정 AMI의 repository snapshot에서 설치하는 코드이며 실제 EC2에서의 설치 버전·호환성은 배포 전에 확인한다.

- [S3 backend·잠금·권한](https://developer.hashicorp.com/terraform/language/backend/s3)
- [고정 AWS Provider의 S3 암호화 설정](https://github.com/hashicorp/terraform-provider-aws/blob/v6.25.0/website/docs/r/s3_bucket_server_side_encryption_configuration.html.markdown), [S3 SSE-C 기본 차단 변경](https://docs.aws.amazon.com/AmazonS3/latest/userguide/default-s3-c-encryption-setting-faq.html): 앱 전환 시 기존 SSE-C 차단을 해제하지 않도록 명시하는 근거.
- [Terraform 출력 의존성과 숨은 기동 의존성](https://developer.hashicorp.com/terraform/language/meta-arguments/depends_on): 네트워크 경로·IAM 정책·송신 규칙이 준비된 출력만 EC2가 소비하도록 연결하는 근거. 프로젝트 모듈에 맞게 직접 작성했으며 외부 모듈 코드 복사 없음.
- [ASG의 CMK EBS 키 정책](https://docs.aws.amazon.com/autoscaling/ec2/userguide/key-policy-requirements-EBS-encryption.html)
- [AWS CLI IAM Identity Center 로그인](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html)
- [Compose 서비스·env_file](https://docs.docker.com/reference/compose-file/services/)
- [공식 RDS CA 번들](https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem)
- [PostgreSQL 17 ALTER ROLE 권한](https://www.postgresql.org/docs/17/sql-alterrole.html), [RDS 관리자 역할 제약](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Appendix.PostgreSQL.CommonDBATasks.Roles.rds_superuser.html): 비-superuser 관리자에서 앱 역할을 초기화하는 SQL과 권한 속성 검사의 근거. 직접 작성한 초기화·진단 코드이며 외부 완성 스크립트 복사 없음.

Terraform·IAM 정책·배포 스크립트는 본 프로젝트의 P0~P4 설계에 맞춰 작성했다. 외부 완성 Terraform 모듈을 복사하거나 원격 모듈로 도입하지 않았다.

## 배포 환경 가상 데이터 준비

- [PostgreSQL 17 psql](https://www.postgresql.org/docs/17/app-psql.html): 환경 변수에서 읽은 값을 SQL 리터럴로 인용하고 오류 시 중단하는 운영자 실행 방식 참고.
- [Python 3.13 urllib.request](https://docs.python.org/3.13/library/urllib.request.html): 쿠키를 유지하는 API 호출과 외부 리다이렉트 차단 구현 참고.
- `scripts/data/`는 본 프로젝트의 API·Flyway 스키마에 맞춰 직접 작성했다. BCrypt 해시 재사용은 기존 `LocalSeedRunner`와 같은 가상 자료 생성 방식이다. 신규 외부 라이브러리·외부 완성 seed 코드 도입 없음.

## k6 P0 조회 기준 측정

- k6 **2.4.0**, AGPL-3.0: [공식 릴리스](https://github.com/grafana/k6/releases/tag/v2.4.0). Windows amd64 ZIP의 공식 SHA-256을 설치 스크립트에 고정하고 실제 다운로드 파일과 확인했다. 바이너리는 `.local/`에만 보관하며 저장소에 포함하지 않는다.
- [constant-arrival-rate](https://grafana.com/docs/k6/latest/using-k6/scenarios/executors/constant-arrival-rate/), [집계와 custom summary](https://grafana.com/docs/k6/latest/results-output/end-of-test/custom-summary/), [웹 대시보드·HTML 내보내기](https://grafana.com/docs/k6/latest/results-output/web-dashboard/): 고정 속도 시나리오, API별 수치·실패 결과, 로컬 HTML 그래프 생성의 공식 동작 참고.
- `tests/load/w1-read.js`·`scripts/load/`는 프로젝트의 목록/상세/정원 API와 W1 비율에 맞춰 직접 작성했다. 외부 원격 JS·HTML 리포트 라이브러리·클라우드 부하 서비스를 사용하지 않는다. 발생기 CPU/RSS는 Python 표준 라이브러리의 Windows API 호출로 수집한다.
- [Dropped iterations](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/dropped-iterations/), [Arrival-rate VU allocation](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/arrival-rate-vu-allocation/): 미전송 iteration과 실제 HTTP 실패를 구분하고 발생기 설정·대상 지연 가능성을 확인하는 진단 기준. 첫 200 RPS의 누락 2회를 완전 통과로 처리하지 않는 근거.
- [SharedArray](https://grafana.com/docs/k6/latest/javascript-api/k6-data/sharedarray/), [k6/execution](https://grafana.com/docs/k6/latest/javascript-api/k6-execution/): W2의 보호된 세션을 VU 사이에 공유하고 scenario iteration으로 사용자당 1회 신청을 배정하는 기준. 중복 검사는 SharedArray 생성 시 한 번 수행하며 쿠키·JWT를 측정 로그에 출력하지 않는다.
- 정합성 전용 k6·Python 실행기와 짧은 실행의 결과 HTML은 기존 프로젝트 계약에 맞춰 직접 작성했다. 마감/중복의 정확한 업무 code를 검증하며 코드·라이브러리 추가 없이 기존 k6 모듈·Python 표준 라이브러리를 사용한다.

## S1 장애 대응 실행기

- [ramping-arrival-rate](https://grafana.com/docs/k6/latest/using-k6/scenarios/executors/ramping-arrival-rate/), [k6/execution](https://grafana.com/docs/k6/latest/javascript-api/k6-execution/): S2 성장 곡선의 도착률 예약, scenario 시작 시각과 VU metric phase 태그의 공식 동작 참고. 성장 JS는 기존 프로젝트 W1 요청 함수를 재사용하며 새 라이브러리 도입 없음.

- [SSM SendCommand](https://docs.aws.amazon.com/cli/latest/reference/ssm/send-command.html), [ASG 상태 검사](https://docs.aws.amazon.com/autoscaling/ec2/userguide/health-checks-overview.html), [ALB 대상 상태 검사](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/target-group-health-checks.html): 한 노드의 backend 중단, ELB 상태 검사에 따른 교체, 감지·실제 요청 회복·용량 복원의 구분 근거.
- `scripts/load/run_s1.py`·`tests/load/s1-read.js`는 기존 프로젝트 API와 Compose에 맞춰 직접 작성했다. 기존 k6와 Python 표준 라이브러리만 사용하며 새 외부 라이브러리·완성 장애 주입 도구 도입 없음.

## P3 성장·축소 관측

- [AWS target tracking](https://docs.aws.amazon.com/autoscaling/ec2/userguide/as-scaling-target-tracking.html): ALB 대상당 분 단위 처리량 목표, 관리형 경보, 워밍업·점진적 축소·지표 누락의 동작 참고. 실행기는 해당 정책이나 관리형 경보를 수정하지 않는다.
- run_p3_growth.py·scale-in-read.js는 기존 W1 함수를 재사용하는 프로젝트 코드이며 Python 표준 라이브러리와 기존 고정 k6만 사용한다. 대수 SVG/HTML도 외부 스크립트 없이 로컬 생성한다.

## P4 이중화 전환

- [RDS 적용 시점](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ModifyInstance.ApplyImmediately.html), [ElastiCache ModifyReplicationGroup](https://docs.aws.amazon.com/AmazonElastiCache/latest/APIReference/API_ModifyReplicationGroup.html): 즉시 적용 시 기존 pending 수정도 포함되는 동작과 사전 PendingModifiedValues 확인의 근거. P4 plan 코드는 기존 도구 재사용과 Python 표준 라이브러리로 작성했다.

## RDS 전환 실험

- [RDS reboot-db-instance](https://docs.aws.amazon.com/cli/latest/reference/rds/reboot-db-instance.html), [Multi-AZ 장애 전환](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.Failover.html): Multi-AZ 강제 전환, 완료 이벤트·AZ 표시 지연·DNS/재연결 동작의 근거. 실행기·읽기/쓰기 대조·HTML은 기존 프로젝트 API와 Python 표준 라이브러리·고정 k6를 재사용해 작성했다.

## Valkey 전환 실험

- [ElastiCache test-failover](https://docs.aws.amazon.com/cli/latest/reference/elasticache/test-failover.html): 단일 node group 전환 테스트와 완료/복구 이벤트 순서 참고. 프로젝트의 Valkey 실행기·연속성/지표 판정·HTML은 기존 API·Python 표준 라이브러리·고정 k6를 재사용해 작성했다.

## PITR 복구 검증

- [RDS RestoreDBInstanceToPointInTime](https://docs.aws.amazon.com/AmazonRDS/latest/APIReference/API_RestoreDBInstanceToPointInTime.html), [Terraform aws_db_instance](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/db_instance.html): 별도 식별자와 고정 시점으로 복원하는 설정 참고. 복구용 Terraform과 표식/plan 실행기는 기존 프로젝트 모듈·Python 표준 라이브러리로 작성했다.
- [AL2023 PostgreSQL 17 패키지](https://docs.aws.amazon.com/linux/al2023/release-notes/new-AL2023.6-AL2023.7.html): 고정 AMI의 AL2023 저장소에서 postgresql17 클라이언트를 설치하는 근거. SQL 감사는 기존 앱 계정과 verify-full TLS로 실행하며 새 DB 서버 패키지를 EC2에 설치하지 않는다.
- [AWS CLI 출력 인코딩](https://docs.aws.amazon.com/cli/latest/topic/config-vars.html): Windows 로케일과 Python JSON 디코딩 간 불일치를 막기 위한 `AWS_CLI_OUTPUT_ENCODING=UTF-8` 설정 근거. 파일 입력용 `AWS_CLI_FILE_ENCODING`과 구분한다.

## 보고서와 예상 비용

- 월 비용은 AWS의 서울 리전 공개 EC2/RDS/ElastiCache/ELB/VPC 가격 자료와 [Natiffy의 NAT 지역별 표](https://natiffy.com/nat-gateway-pricing/)를 참고했다. URL·SKU·단가·가정·제외 항목은 evidence/report/2026-12-13-cost-model.json에 기록했다. 인증된 계정의 실제 청구 내역을 조회한 값은 아니다.
- Markdown 3.11.4(BSD-3-Clause), Playwright 1.58.0(Apache-2.0)와 설치된 Chrome의 오프라인 headless 출력으로 동일 Markdown의 PDF를 작성했다. 새 앱/인프라 라이브러리는 도입하지 않았다. PDF 검토에는 기존 pypdf·pypdfium2 5.4.0과 시스템 맑은 고딕을 사용했다.
