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
최종 제출 시 전이 의존성 및 실제 배포 이미지까지 전체 라이선스·출처를 다시 점검한다.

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
- Node·Nginx 컨테이너 태그는 docker-library/official-images의 현재 등록 태그를 확인했다. 실제 배포 이미지의 전체 OS·전이 의존성 고지는 제출 단계에서 확인한다.

## AWS 설계·검증 계획 참고

2026-12-09 설계 문서의 기술 근거다. 앱에 새로운 라이브러리는 도입하지 않았다.
Terraform·AWS Provider·Checkov·k6의 도입 버전과 라이선스는 실제 구현 때 고정·확인한다.
Mermaid 구성도는 직접 작성한 검토용 코드다. 초안 XML과 사용자 최종 PNG의 아이콘 출처는 아래에 기록하며 최종 보고서 PDF는 후속 작업이다.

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

## AWS 아키텍처 그림

2026-12-09 작성. [그림 원본·사용 방법](docs/images/README.md).

- [AWS Architecture Icons](https://aws.amazon.com/architecture/icons/): 아키텍처 문서·다이어그램에 사용하는 AWS 서비스 아이콘의 공식 출처·사용 안내. AWS 상표·아이콘은 AWS에 귀속된다.
- [draw.io AWS4 라이브러리](https://github.com/jgraph/drawio/blob/dev/src/main/webapp/js/diagramly/sidebar/Sidebar-AWS4.js), [AWS4 추가 도형](https://github.com/jgraph/drawio/blob/dev/src/main/webapp/js/diagramly/sidebar/Sidebar-AWS4b.js): 서비스 도형 이름·색상 확인. `mxgraph.aws4` 내장 도형을 참조했으며 라이브러리 구현 코드를 프로젝트에 복사하지 않았다.
- [draw.io 다이어그램 생성 형식](https://www.drawio.com/docs/reference/diagram-generation/), [스타일 참조](https://www.drawio.com/docs/reference/diagram-generation/style-reference/), [mxfile XSD](https://www.drawio.com/mxfile.xsd): 편집 가능한 XML·도형·연결·그룹 형식과 파일 구조 검증 기준.
- [draw.io 원본 XML 편집 안내](https://www.drawio.com/docs/manual/advanced/diagram-source-edit/), [내보내기 안내](https://www.drawio.com/docs/manual/export/): XML 붙여넣기와 PNG 내보내기 방법.
- 자원 배치·서브넷·연결선·한국어 설명은 본 프로젝트 설계에 맞게 작성했다. GHCR 표시는 로고 파일을 가져오지 않고 텍스트 상자로 작성했다. 생성형 이미지 도구·외부 폰트 파일은 사용하지 않았다.
- 보관 중인 `aws-architecture-target.xml`은 내장 도형을 참조한 초안이다. 최종 표시 이미지는 사용자가 draw.io에서 편집·확정한 `campus link-architecture.png`이며 초안 XML과 구분한다. AWS 아이콘을 프로젝트 자체의 상표나 로고로 사용하지 않는다.

## Terraform·배포·정적 검사 구성요소

이슈 #7, 2026-12-11 기준. 도구는 로컬 `.local/`과 CI에서만 설치하며 앱 의존성은 추가하지 않았다.

| 구성요소 | 고정 버전 | 라이선스·공식 출처 |
| --- | --- | --- |
| Terraform CLI | 1.17.2 | BUSL-1.1, [HashiCorp](https://github.com/hashicorp/terraform) |
| AWS Provider | 6.25.0 | MPL-2.0, [고정 릴리스](https://github.com/hashicorp/terraform-provider-aws/releases/tag/v6.25.0). 공식 Registry 설치 체크섬은 두 `.terraform.lock.hcl`에 기록 |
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
