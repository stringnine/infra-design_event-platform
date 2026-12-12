# 백엔드 API 계약

현재 백엔드·프론트 MVP의 연동 계약이다.
로컬 주소는 http://localhost:8080이며 AWS에서는 ALB 뒤 Nginx가 같은 출처의 /api를 백엔드로 전달한다.
시각은 UTC ISO 8601로 전송하고 화면은 Asia/Seoul로 표시한다.

## 공통 형식
일반 응답은 success/code/message/data/errors/timestamp를 담는다.
오류는 success=false, data=null이며 errors는 field/reason 배열이다.
HTTP 상태와 code로 분기한다. 204는 본문이 없고 Actuator는 자체 형식이다.

## 로그인·CSRF 순서
1. GET /api/auth/csrf에서 data.headerName과 data.token을 메모리에 보관한다.
2. fetch는 credentials: "include"를 사용한다.
3. 모든 POST에 발급된 이름의 헤더로 token을 그대로 전달한다.
4. 로그인 성공 시 인증 쿠키가 발급된다. JSON 본문에는 JWT를 반환하지 않는다.
5. 로그인·로그아웃 후 CSRF 토큰을 새로 조회한다.
6. GET /api/auth/me로 현재 회원을 확인하고 401이면 로그인 상태를 해제한다.

JSON 토큰은 BREACH 마스킹 값이므로 쿠키 값을 직접 읽어 대신 보내지 않는다.
로그아웃은 인증 쿠키를 삭제한다. 복사된 JWT는 30분 만료 전까지 유효하다.

## 인증
| 메서드 | 경로 | 입력·결과 |
| --- | --- | --- |
| GET | /api/auth/csrf | headerName, token |
| POST | /api/auth/signup | loginId/password/nickname → 201 회원 정보 |
| POST | /api/auth/login | loginId/password → 200 user, expiresAt |
| POST | /api/auth/logout | 204 |
| GET | /api/auth/me | id/loginId/nickname/role |

아이디는 영문·숫자로 시작하는 영문·숫자·밑줄 3~32자이며 소문자로 정규화한다.
비밀번호는 8~64자·UTF-8 72바이트 이하, 닉네임은 공백 제외 1~30자다.
미정의 role/userId 필드는 400으로 거절한다. 가입자는 USER다.

## 행사
| 메서드 | 경로 | 권한·결과 |
| --- | --- | --- |
| GET | /api/events?page=0&size=12 | 공개, 메타데이터 목록 |
| GET | /api/events/{eventId} | 공개, 상세 메타데이터 |
| GET | /api/events/{eventId}/availability | 공개, 최신 정원·상태 |
| GET | /api/admin/events?page=0&size=12 | ADMIN, 메타데이터와 정원 목록 |
| POST | /api/admin/events | ADMIN, 행사 생성 201 |

목록은 items/page/size/totalElements/totalPages다. page는 0부터, size는 1~50이다.
행사 생성·상세 필드는 아래와 같다.

~~~json
{
  "title": "대학 연합 개발자 세미나",
  "category": "SEMINAR",
  "organizer": "가상대학교 A·B 연합",
  "targetAudience": "전국 대학생",
  "startsAt": "2026-12-19T04:00:00Z",
  "endsAt": "2026-12-19T09:00:00Z",
  "venue": "가상대학교 A 학생회관",
  "registrationOpensAt": "2026-12-10T11:00:00Z",
  "registrationClosesAt": "2026-12-18T14:59:00Z",
  "capacity": 100,
  "description": "과제용 가상 행사 소개"
}
~~~

category는 SEMINAR/LECTURE/HACKATHON/FESTIVAL/OTHER다.
행사 시작 < 종료, 신청 시작 < 마감, 신청 마감 <= 행사 시작이어야 한다.
capacity는 1~100000, title은 최대 120자, description은 최대 10000자다.
목록·상세는 정원 카운터와 개인 신청 정보를 포함하지 않는다.

availability 결과는 eventId/capacity/registeredCount/remaining/status/serverTime/registrationOpensAt/registrationClosesAt다.
status는 UPCOMING/OPEN/FULL/CLOSED다. 상세 화면은 5초마다, 신청 후 즉시 재조회한다.
포스터는 프론트가 직접 작성한 카테고리별 그래픽을 사용한다. 무료·개인·1인 1회 신청이다.

## 신청
| 메서드 | 경로 | 권한·결과 |
| --- | --- | --- |
| POST | /api/events/{eventId}/registrations | 로그인, schoolName → 201 |
| GET | /api/registrations/me?page=0&size=12 | 로그인, 본인 신청 목록 |
| GET | /api/registrations/me?eventId={id} | 로그인, 특정 행사 본인 신청 여부 |
| GET | /api/admin/events/{eventId}/registrations | ADMIN, 신청자 목록 |

schoolName은 1~80자이며 신청자는 JWT에서 결정한다.
신청 결과·내 목록 항목은 id/eventId/eventTitle/eventStartsAt/venue/schoolName/registeredAt/status(CONFIRMED)다.
신청자 목록 항목은 registrationId/nickname/schoolName/registeredAt이다.
응답을 받지 못했으면 내 신청으로 결과를 확인한다. 재신청은 ALREADY_REGISTERED로 거절한다.

## 오류
| HTTP | code | 의미 |
| --- | --- | --- |
| 400 | INVALID_REQUEST | 입력 형식·미정의 필드 |
| 400 | INVALID_EVENT_DATES | 일시 순서 오류 |
| 401 | LOGIN_FAILED | 로그인 실패 |
| 401 | UNAUTHENTICATED | 인증 필요·JWT 무효 |
| 403 | INVALID_CSRF_TOKEN | CSRF 재발급 필요 |
| 403 | FORBIDDEN | 권한 부족 |
| 404 | RESOURCE_NOT_FOUND | 행사 등 대상 없음 |
| 409 | LOGIN_ID_DUPLICATED | 아이디 중복 |
| 409 | ALREADY_REGISTERED | 중복 신청 |
| 409 | EVENT_FULL | 정원 마감 |
| 409 | REGISTRATION_NOT_OPEN | 신청 시작 전 |
| 409 | REGISTRATION_CLOSED | 신청 종료 |
| 503 | TEMPORARILY_UNAVAILABLE | 일시적 DB 경합 등 |
| 500 | INTERNAL_ERROR | 시스템 오류 |

변경 요청은 인증 여부와 별개로 CSRF 검사를 먼저 받을 수 있다.
부하 테스트는 예상 409와 실제 5xx·타임아웃·과부하 거절을 별도로 집계해야 한다.
