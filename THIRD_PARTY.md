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

외부 이미지·로고·폰트는 도입하지 않았다. 프론트 라이브러리는 아래 별도 표에 기록한다.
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
