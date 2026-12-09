# 프론트 MVP 검증 — 2026-12-09

관련 이슈: [#3](https://github.com/stringnine/infra-design_event-platform/issues/3).
아래 결과는 에이전트가 실제 실행한 로컬 검사와 브라우저 조작이다.
브라우저 확인을 자동화 테스트 개수나 AWS 성능 측정값으로 해석하지 않는다.

## 환경과 데이터

- Windows, Node.js 24.23.0, pnpm 10.34.9.
- React 19.3.1, TypeScript 6.0.3, Vite 8.4.2.
- 기존 백엔드 이미지와 PostgreSQL을 별도 Compose 프로젝트 `event-platform-frontend-preview`에서 실행.
- 기존 개발 DB 대신 임시 볼륨과 가상 사용자·학교·행사 사용. 실제 개인정보 사용 없음.
- 개발 서버 127.0.0.1:5173, 검증용 API 127.0.0.1:18080, Nginx 정적 프론트 127.0.0.1:8088.
- 로컬 검증용 Compose override와 자격 증명은 제외 경로 `.local/`에만 보관.

일반 개발 실행 명령과 기본 API 포트는 [프론트 안내](../../docs/FRONTEND.md)를 따른다.
위 포트·검증 계정은 제출·배포 환경의 설정이 아니다.

## 설치·정적 검사·빌드

| 검사 | 실제 결과 |
| --- | --- |
| pnpm install --frozen-lockfile | 컨테이너 빌드와 로컬 --offline 고정 lockfile 설치 성공 |
| pnpm -C app/frontend check | ESLint 경고 0개, Prettier 검사, TypeScript 검사 통과 |
| pnpm -C app/frontend build | 타입 검사와 프로덕션 번들 생성 성공 |
| Docker 프론트 이미지 빌드 | Node 빌드 단계와 Nginx 실행 단계 성공 |
| nginx -t | 설정 문법·구성 검사 성공 |
| 실행 사용자·healthcheck | uid 101, healthy 확인 |

최종 로컬 이미지 ID:
`sha256:5800fb055496f5573ec0c8199ff1535b2244c6ef178683dec31f7305d75e45a6`.

검증 명령의 핵심은 다음과 같다. 실행 환경에 따라 검증 프로젝트의 override를 함께 사용했다.

~~~powershell
pnpm -C app/frontend check
pnpm -C app/frontend build
docker build -f app/frontend/Dockerfile -t event-platform-frontend:local .
docker compose --profile app --profile web up -d --build --wait
~~~

백엔드 Java 소스는 변경하지 않았다. 기존 단위 7개·통합 17개 기록은
[백엔드 검증](../backend/2026-12-09-validation.md)에 보존하고, 이번 연동은 실제 HTTP와 화면으로 확인했다.

## 실제 브라우저 흐름

| 흐름 | 실제 확인 내용 |
| --- | --- |
| 공개 탐색 | 로그아웃 상태에서 API의 행사 목록·상세 조회, 잘못된 행사 주소의 안내 화면 확인 |
| 로그인 안내·복귀 | 비로그인 신청 → 안내 모달 → 인증 화면 → 같은 행사의 신청 모달 복귀 확인 |
| 인증 | 잘못된 로그인 오류, 가상 사용자 회원가입·로그인, 새로고침 후 쿠키 인증 유지, 로그아웃 확인 |
| 참가 신청 | 학교명 입력·신청 완료, 상세의 중복 신청 안내와 내 신청의 실제 학교·행사 정보 확인 |
| 권한 | 비로그인 내 신청 접근 시 로그인 안내, USER의 관리자 화면 접근 차단 확인 |
| 관리자 | 행사 목록, 실제 신청자 닉네임·학교 조회, 새 행사 생성 확인 |
| 입력 검증 | 종료가 시작보다 빠른 행사 일시 오류, 수정 후 생성 성공 확인 |
| 정원 마감 | 정원 1명 행사 신청 후 잔여 0명·정원 마감·신청 비활성화 확인 |
| 정원 갱신 | 상세를 열어 둔 상태에서 별도 API 신청 후 새로고침 없이 100 → 99명 갱신 확인 |
| 외부 복귀 주소 | 외부 URL을 redirect에 넣은 로그인 후 외부 이동 없이 홈 복귀 확인 |
| 모바일 | 폭 375px에서 한 열 카드, 가로 넘침 없음, 상세 하단 고정 신청 버튼·모달 확인 |
| 데스크톱 | 폭 1440px에서 세 열 카드·상세 신청 패널·가로 넘침 없음 확인 |
| 실제 API 장애 | 백엔드 중단 시 오류·재시도 화면과 가짜 행사 카드 0개 확인, 복구 후 재시도로 실제 4개 조회 확인 |

정원 갱신은 5초 폴링이며 WebSocket·SSE 구현은 아니다. 정원 확보의 최종 판정은 백엔드 DB가 담당한다.
브라우저 로그에서 Uncaught·ReferenceError·TypeError 등 미처리 실행 오류는 발견하지 않았다.
비로그인 /me의 401, 잘못된 로그인, 의도적으로 중단한 API의 오류 응답은 오류 상태 검증에 사용했다.

## Nginx HTTP 확인

정적 실행 이미지에 다음 10항목을 확인했다.

1. `/` 직접 접근의 HTML 200.
2. `/events/:eventId` 직접 접근의 SPA HTML 200.
3. `/auth` 직접 접근의 SPA HTML 200.
4. `/my/registrations` 직접 접근의 SPA HTML 200.
5. `/admin` 직접 접근의 SPA HTML 200.
6. `/healthz`의 UP 응답.
7. `/api/events`의 실제 API 목록·처리 인스턴스 헤더.
8. 프록시를 통한 쿠키 로그인과 ADMIN 사용자 조회.
9. CSRF 헤더를 포함한 로그아웃 204.
10. 로그아웃 후 /me의 401.

전체 통과. SPA HTML 제공은 권한 승인을 의미하지 않으며 화면과 백엔드 API에서 별도 검사한다.

## 화면 증빙

화면의 학교·사용자·행사는 로컬 가상 자료다. 비밀번호·JWT·쿠키는 화면과 기록에 포함하지 않는다.

- [홈 미리보기](home-preview.jpg)
- [홈 데스크톱 전체](home-desktop.jpg)
- [홈 모바일](home-mobile.jpg)
- [로그인](auth-desktop.jpg)
- [행사 상세](detail-desktop.jpg)
- [실제 API 중단 오류 화면](api-error.jpg)

## Git 제외·비밀값 확인

- Git 추적·신규 추가 대상 145개 파일을 별도 스냅샷으로 검사.
- Gitleaks 8.30.1 기본 규칙, 값 전체 마스킹으로 탐지 0건.
- no-push/·실제 .env·.local/·node_modules/·dist/·Python 캐시의 제외 동작 확인.
- 대상 파일의 PDF·개인 키·Terraform State·실제 입력 파일 경로 0건.
- git diff --check 통과. 시크릿 탐지 결과는 알려지지 않은 모든 비밀값의 부재를 보장하는 검사는 아니다.

## 한계와 후속 검증

- 이번 범위는 프론트 MVP와 로컬 백엔드 연동이다. Terraform·AWS·TLS·부하·장애 복구 수치 측정은 미실행이다.
- 프론트 전용 테스트 러너·영속 브라우저 E2E 스크립트는 추가하지 않았다. 정적 검사·빌드와 실제 브라우저 흐름으로 확인했다.
- GitHub Actions 결과는 해당 PR에서 확인하며 로컬 통과만으로 원격 CI를 완료 표시하지 않는다.
- 사용자 화면 검토와 최종 제출 전 직접 시연은 별도로 필요하다.
