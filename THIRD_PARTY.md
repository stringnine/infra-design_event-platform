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

외부 이미지·로고·폰트·프론트 라이브러리는 아직 도입하지 않았다.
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

프론트 CI의 기준 런타임은 Node.js 24다. pnpm 버전은 프론트 앱 구현 시 package.json의
packageManager에 고정하며, 현재는 프론트 패키지를 설치하지 않았다.
actionlint는 공식 릴리스 체크섬을 대조해 .local에 보관하며 Git에는 포함하지 않는다.
