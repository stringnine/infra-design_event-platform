# 캠퍼스링크 프론트

React 19.3.1, TypeScript 6.0.3, Vite 8.4.2, React Router 7.18.7이다.
Node.js 24, pnpm 10.34.9를 사용하고 직접 의존성과 lockfile을 고정한다.
현재 TypeScript ESLint의 지원 범위에 맞춰 TypeScript 6.0 계열을 선택했다.

## 화면과 흐름

| 경로 | 역할 |
| --- | --- |
| / | 비로그인 공개 행사 목록·페이지 이동 |
| /events/:eventId | 행사 상세·실시간 정원·신청 |
| /auth | 로그인·회원가입, 인증 후 원래 행사 복귀 |
| /my/registrations | 로그인 사용자의 신청 내역 |
| /admin | ADMIN의 행사 생성·신청자 조회 |

이벤터스의 상단 내비게이션·배너·포스터 카드·상세 신청 구성을 참고했다.
키컬러는 #2563EB이며 로고·포스터·배너 그래픽은 직접 작성했다.
외부 이미지·폰트·로고·유료 자산을 복사하거나 요청하지 않는다.

신청 버튼 → 로그인 안내 → 로그인/회원가입 → 원래 상세의 신청 모달 → 학교명 입력 → 완료 순서다.
회원가입 성공 후 별도 로그인 요청으로 인증한다. 가입 후 로그인 실패 시 로그인 화면으로 안내한다.
신청이 완료되면 잔여 정원과 개인 신청 여부를 다시 확인하고 내 신청으로 연결한다.
모바일에서는 상세 신청 버튼을 하단에 고정한다. 정원 마감 시 신청을 비활성화한다.
검색·결제·참가 취소·소셜 로그인·이미지 업로드는 구현하지 않는다.

## 개발 실행

백엔드를 먼저 실행하고 프론트를 별도 터미널에서 실행한다.

~~~powershell
docker compose --profile app up -d --build --wait
pnpm -C app/frontend install --frozen-lockfile
pnpm -C app/frontend dev
~~~

프론트는 http://127.0.0.1:5173, 기본 API 대상은 http://127.0.0.1:8080이다.
다른 로컬 API에 연결할 때만 app/frontend/.env.example을 참고해 API_PROXY_TARGET을 설정한다.
실제 .env와 비밀값은 추적하지 않는다. API_PROXY_TARGET은 개발 서버에서만 사용한다.
API 요청은 브라우저에서 같은 출처의 /api로 전송한다.

~~~powershell
pnpm -C app/frontend check
pnpm -C app/frontend build
~~~

check는 ESLint·Prettier·TypeScript, build는 타입 검사·프로덕션 번들 생성이다.
프론트 .node-version에는 로컬 검증 기준 Node 24.23.0을 기록했다.
호스트의 Node 버전과 CI의 Node 버전이 다르면 Node 24를 선택한 뒤 검사한다.

## 컨테이너 실행

~~~powershell
docker compose --profile app --profile web up -d --build --wait
~~~

http://127.0.0.1:8088에서 정적 프론트를 제공하고 /api는 backend:8080으로 프록시한다.
호스트의 Node·pnpm 설치는 컨테이너 실행에 필요하지 않다.
이미지 빌드 컨텍스트는 저장소 루트이며 실행 이미지는 비루트 nginx 사용자다.
SPA 상세·인증 경로를 직접 열거나 새로고침해도 index.html로 연결한다.
healthz는 프론트 프로세스 상태이며 백엔드·DB 상태를 대신하지 않는다.
AWS에서는 IP 제한 HTTP ALB가 사설 EC2의 Nginx로 전달한다. 인터넷 HTTPS는 사용하지 않으며 DB·캐시는 별도 TLS 연결을 사용한다.

## 연동과 오류 처리

- JWT·비밀번호를 localStorage·sessionStorage에 저장하지 않는다. 인증은 HttpOnly 쿠키를 사용한다.
- CSRF 마스킹 토큰만 메모리에 보관하며 로그인·로그아웃 후 초기화한다.
- 명시적인 INVALID_CSRF_TOKEN 응답에만 토큰 재발급 후 1회 재시도한다.
- 신청 요청의 타임아웃·네트워크·5xx 오류는 자동 재시도하지 않고 내 신청에서 결과를 확인하도록 안내한다.
- 상세 정원은 5초마다 조회하며 탭이 보이지 않으면 중단하고 다시 보이면 갱신한다.
- 최신 정원 조회가 실패하면 이전 정원을 최신 값처럼 확정하지 않고 신청을 막는다.
- 로그인 복귀 주소는 같은 출처의 내부 경로만 허용한다.
- API 장애는 로딩·오류·재시도로 표시하며 가상 목록으로 자동 대체하지 않는다.
- 관리자 시각 입력은 Asia/Seoul 기준으로 UTC ISO 8601로 변환한다.
- 서버의 권한·정원·중복 제약이 최종 판정 기준이다.

## 소스 구성

- src/app: 라우팅.
- src/api: 타입·쿠키/CSRF 요청·오류 처리.
- src/auth: 로그인 상태와 인증 동작.
- src/components: 레이아웃·포스터·모달·공통 상태.
- src/hooks: API 조회·정원 갱신.
- src/lib: 날짜·라벨·내부 복귀 주소.
- src/pages: 합의한 화면.
- src/styles: 기본·반응형 스타일.

실제 검증 결과와 화면은 [프론트 증빙](../evidence/frontend/2026-12-09-validation.md)에 보관했다. AWS 실행·실험 결과는 [보고서](REPORT.md)에 수록했다.
