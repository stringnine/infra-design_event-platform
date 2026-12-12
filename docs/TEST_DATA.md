# 배포 환경 가상 데이터 준비

이슈 [#14](https://github.com/stringnine/infra-design_event-platform/issues/14)의 운영자 실행 절차다.
자동 prod seed는 켜지 않는다. Terraform·앱 이미지·배포 번들을 변경하지 않는 데이터 준비 작업이다.

## 1. 실행 위치와 반영 대상

로컬 Git Bash에서 Python을 실행하지만 대상은 배포된 RDS의 `event_platform`이다.
로컬 PostgreSQL이나 프론트 파일에 자료를 넣는 작업이 아니다.

1. 배포된 회원가입 API로 가상 관리자·첫 일반 사용자 두 계정 생성 및 로그인 검증.
2. 현재 ASG의 정상 앱 EC2를 새로 조회해 SSM 터널로 Private RDS 연결.
3. 앱 DB 역할 `event_app`으로 지정 가상 관리자만 승격하고 일반 사용자 3,000명까지 일괄 추가.
4. 배포된 관리자 API로 행사 20개 생성. 실제 API 검증·목록 캐시 무효화 경로 사용.
5. DB 계정 수·TLS·표본 사용자 로그인·관리자 권한·행사 상세·잔여 정원 검증과 로컬 기록 저장.

사용자 일괄 생성은 기존 LocalSeedRunner와 같이 하나의 BCrypt 해시를 공유하는 가상 자료 방식이다.
첫 일반 사용자의 실제 API 가입 해시를 DB 내부에서 복사하므로 새 암호화 라이브러리는 필요 없다.
실제 회원가입 성능 검증이나 신청 부하 실험의 측정값으로 계산하지 않는다.
SSM 터널은 `127.0.0.1:15432`를 경유하며 실제 RDS 이름으로 `verify-full` TLS 검증을 유지한다.
DB master·JWT 키는 사용하지 않는다.

## 2. 데이터 구성과 보관

| 구분 | 기본 구성 |
| --- | --- |
| 데이터 식별자 | `loadv1` |
| 일반 사용자 | `loadv1_u00001`~`loadv1_u03000`, 모두 USER |
| 관리자 | `loadv1_admin` 1명, 일반 사용자 3,000명과 별도 |
| 행사 01~18 | 세미나·강연·해커톤·축제·교류 가상 행사, 정원 각각 1,000명 |
| 행사 19 | W2 신청 성공 경로용, 정원 1,000명 |
| 행사 20 | 정원 경쟁 정합성 검증용, 정원 50명 |
| 신청 | 최초 준비 시 0건. 준비 스크립트는 신청을 만들지 않음 |
| 일정 | 최초 준비 시각 기준 신청 마감 7일 뒤, 행사 시작 8일 뒤 |

세미나 등 실제 행사처럼 보이는 제목에도 `[LOAD:loadv1:번호]` 식별자를 붙인다.
W1은 같은 20개 행사를 유지하고 W2·정합성은 별도 실험으로 기록한다.
신청 실험 후 같은 사용자를 같은 행사에 다시 신청시키면 중복 거절되므로 새 행사 준비가 필요하다.
이 스크립트는 기존 신청 삭제·정원 카운터 초기화·행사 일정 변경을 하지 않는다.

모든 실제 생성 파일은 Git·Docker·제출 제외 경로 `.local/load-data/`에 보관한다.

- `settings.json`: 대상 계정·ALB·DB·ASG·시크릿 참조, 자료 식별자·기준 시각.
- `credentials.json`: 가상 관리자 ID/비밀번호, 가상 일반 사용자 공통 비밀번호. 화면 캡처·공유 제외.
- `users.json`: 부하 도구에 전달할 3,000명의 ID·비밀번호. Git·제출·리포트 제외.
- `ssm-parameters.json`: 현재 앱 노드로 터널을 여는 접속 인자. 터널 노드는 실행할 때 재조회.
- `result-*.json`: 생성·검증 시각, 계정 수, 행사 ID·정원·신청 수, TLS·표본 로그인 결과. 인증 값 미포함.

## 3. Git Bash 실행

AWS CLI 인증과 배포 Smoke가 정상이고 기존 공식 RDS CA·준비 메타데이터가 `.local/`에 있어야 한다.
AWS CLI·Python·psql 17·Session Manager Plugin은 앞 단계에서 설치한 것을 사용한다.
두 창은 같은 저장소·AWS 프로필을 사용한다. 예전 준비 EC2의 터널은 재사용하지 않는다.

### 창 A: 로컬 입력 준비와 새 SSM 터널

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR

python scripts/data/prepare_lab_data.py prepare
powershell.exe -NoProfile -Command "python scripts/data/prepare_lab_data.py tunnel"
```

`prepare`는 조회와 로컬 파일 생성만 수행한다. 비밀번호를 터미널에 출력하지 않는다.
`Connection accepted`가 보이거나 세션 대기 상태이면 창 A를 열어둔다.
Windows SSM Plugin 지원 셸에 맞춰 터널만 PowerShell을 통해 시작한다.
기존 로컬 15432 포트가 사용 중이면 먼저 예전 터널 창을 종료한다.

### 창 B: 배포된 DB·관리자 API에 데이터 생성

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR
set -o pipefail

python scripts/data/prepare_lab_data.py seed --confirm-write \
  2>&1 | tee ".local/load-data/seed-$(date +%Y%m%d-%H%M%S).log"
```

`seed --confirm-write`부터 실제 배포 데이터가 변경된다. 자원 생성이나 Terraform apply는 실행하지 않는다.
정상 결과의 기대 형태는 아래와 같으며 실제 실행 전 완료로 기록하지 않는다.

```text
PASS: users=3000, admins=1, events=20; TLS verify-full and sample login passed.
Initial registrations zero: true
```

회원가입·로그인·행사 생성이 포함되지만 자동 POST 재시도는 없다.
도중에 실패하면 중단하고 안전한 오류 표식과 현재 결과를 확인한다. DB 작업은 트랜잭션이지만 API 단계까지 한 트랜잭션은 아니다.
명시적으로 다시 실행하면 같은 계정·행사를 확인해 재사용하며 다른 자료는 지우지 않는다.
계정 신원·비밀번호·역할이나 행사 내용이 예상과 다르면 덮어쓰지 않고 중단한다.
기존 신청이 있으면 `Initial registrations zero: false`로 표시하며 새 신청 실험의 빈 초기 상태로 간주하지 않는다.

### 웹과 증빙 확인

창 B에서 서비스 주소를 확인하고 브라우저에서 새로고침한다.

```bash
SERVICE_URL="$(terraform -chdir=infra/terraform/environments/lab output -raw service_url)"
printf '%s\n' "$SERVICE_URL"
ALLOW_HTTP_DEMO=true bash scripts/deploy/Smoke-Service.sh "$SERVICE_URL"
```

홈에 행사 20개가 페이지를 나눠 표시되고 상세의 잔여 정원을 확인할 수 있어야 한다.
관리자 로그인 정보는 `credentials.json`을 로컬 편집기에서 열어 확인한다. 관리자 화면은 `/admin`이다.
직접 신청하면 초기 신청 0건 조건이 바뀌므로 기준 데이터 준비 뒤 신청은 별도 실험으로 수행한다.
완료 뒤 창 A에서 Ctrl+C로 터널을 종료해도 배포된 앱과 저장된 데이터는 유지된다.

- **캡처 권장:** 창 B의 PASS·계정/행사 수·초기 신청 0건 요약, 실제 홈의 행사 목록과 상세 정원.
- **캡처 불필요:** 환경변수·prepare·SSM 세션 대기 화면과 명령 전체.
- **캡처·공유 제외:** credentials/users 파일, 시크릿·접속 설정 원문. 계정 ID·IP·ARN은 증빙에서 마스킹.

## 4. 검증 상태

로컬 회귀 검사와 격리 PostgreSQL 검증은 ai-log.md에 실제 결과를 기록한다.
운영자의 `seed` 실행 전에는 배포된 RDS에 3,000명·20개가 생성됐다고 판정하지 않는다.
전체 로그인·신청·부하·장애·복구 검증은 데이터 준비 후 별도 실험이다.
