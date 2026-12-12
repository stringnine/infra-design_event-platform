# P0 W2 신청 집중 부하

현재 #14 실험 준비 브랜치의 운영자 실행 절차다. W1 조회 결과와 분리해서 기록한다.
첫 W1 200 RPS는 HTTP 실패 0이었지만 iteration 누락 2회로 완전 통과하지 않았으며 그 결과를 보존한다.
사용자는 원인 확인용 재측정을 생략하고 W2로 진행하기로 했다. W2 성공으로 W1 미달을 소급해 통과 처리하지 않는다.

## 1. 목적과 조건

P0 앱 EC2 1대·캐시 없음·RDS Single-AZ를 유지한다. 새 Terraform apply·이미지 배포는 필요 없다.
기존 loadv1 자료의 19번 W2 전용 행사, 정원 1,000명·신청 0건과 USER 500명을 사용한다.
500명은 `loadv1_u00001`~`loadv1_u00500`이며 각 사용자에게 실제 로그인으로 받은 별도 쿠키·CSRF를 준비한다.

| API | 목표 RPS | 10초 요청 수 |
| --- | --- | --- |
| 목록 | 25 | 250 |
| 상세 | 25 | 250 |
| 대상 행사 정원 | 100 | 1,000 |
| 대상 행사 신청 | 50 | **500** |
| 합계 | **200** | **2,000** |

VUs 수와 신청 사용자 수는 다르다. 시나리오 iteration 번호를 준비된 고유 세션에 배정해 사용자당 POST를 1회만 보낸다.
경계 시점의 추가 iteration은 명목 요청 수를 넘겨 보내지 않도록 제한한다. POST 자동 재시도는 없다.
준비 로그인 부하와 실험 시작 전 조회·DB 검사는 별도 구간이며 본 측정에 포함하지 않는다.
W1처럼 2분 조회 워밍업은 실행하지 않으며 로그인 준비로 인한 사전 부하·시간을 기록한다.

## 2. 창 A — DB 검증용 SSM 터널

같은 RDS로 향하는 터널이 이미 열려 있다면 해당 창을 유지한다. 닫혀 있다면 아래로 연다.

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR

powershell.exe -NoProfile -Command "python scripts/data/prepare_lab_data.py tunnel"
```

연결 대기 상태로 열어둔다. 현재 정상 ASG 노드를 조회하며, 이전 준비 노드의 ID를 고정해서 쓰지 않는다.
DB 연결은 event_app 역할·SSM 15432·공식 RDS CA·verify-full TLS이며 master 역할·JWT 서명 키는 읽지 않는다.
SQL은 `BEGIN READ ONLY`로 행 수·고유 사용자·예상 밖 사용자·정원 카운터만 집계한다.

## 3. 창 B — 로그인 준비 후 측정

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR

python scripts/load/run_w2.py prepare --confirm-login
```

P0·초기 자료·DB 빈 상태를 확인한 뒤 동시 2개 작업으로 500명을 실제 로그인시킨다. 준비 진행은 50명마다 표시한다.
준비의 실제 GET/POST 수·시간과 성공 여부를 별도 저장하며 이 단계는 참가 신청을 하지 않는다.
`PASS: 500 distinct USER sessions prepared; no booking requests sent.` 확인 뒤 다음 명령을 실행한다.

```bash
python scripts/load/run_w2.py run --confirm-write
```

이 명령은 로그인 준비 종료로부터 최소 60초가 지나도록 대기해 준비 부하와 서버 지표 구간을 분리한 뒤 실제 가상 신청을 전송한다.
본 부하는 10초이며 프로세스 초기화·사전 확인·DB 검증 시간은 추가된다. 대기한 시간도 started.json에 기록한다.
측정 전에 쿠키 만료·고유 사용자 수·소스/세션 파일 해시·빈 행사 상태를 다시 확인한다.
`started.json`을 먼저 생성하고 동일 준비 폴더의 run 재실행은 거부한다. 세션 만료 시 준비부터 새로 수행한다.
측정 중에는 로그인·CSRF 재발급·추가 회원가입을 하지 않는다.

정상 기대값은 500건의 201 확정과 DB 신청 행 500·고유 사용자 500·정원 카운터 500·중복/예상 밖 사용자 0이다.
따라서 웹에서 19번 행사 잔여 정원이 500명으로 바뀐다. 기존 신청은 자동 삭제하거나 초기화하지 않는다.

## 4. 실패·결과 미확인 처리

오류·타임아웃·중단 뒤 `run`을 반복하지 않는다. 응답이 없다는 사실만으로 DB 미반영을 단정하지 않는다.
DB 연결이 끊겼다면 창 A에서 현재 정상 노드로 터널을 다시 열고 창 B에서 **조회만** 실행한다.

```bash
python scripts/load/run_w2.py verify
```

summary 파일이 없어도 DB 집계와 검증 불가 항목을 새 verification 파일에 남긴다.
응답 유실 뒤 지연된 커밋 가능성이 있으므로 조회로 상태를 다시 확인하며 POST를 대신 재시도하지 않는다.
원본·실패·부분 성공을 보존한 뒤 해당 행사에 대한 후속 조치를 별도 검토한다.

W2가 남긴 신청으로 W1의 초기 신청 0건 조건은 바뀐다. 다음 구성 비교 전에 실험 신청의 보관·정리와 동일 초기 상태 복원을 별도로 안내한다.
이 스크립트는 DELETE·TRUNCATE·정원 reset을 실행하지 않는다.

## 5. 결과·판정·증빙

새 `.local/load-tests/P0-W2-200rps-<UTC시각>/` 경로를 사용한다.

- metadata.json: P0·W2 조건, 코드·자료·앱 번들 해시, 고유 사용자 수·버전.
- preparation/result.json: 실제 로그인 준비 요청 수·시간·500명 준비 여부. 측정값과 합산하지 않음.
- preparation/sessions.json: **JWT·CSRF·쿠키가 포함된 보호된 실행 입력**. 캡처·로그·Git·제출 제외.
- connection.json: 실제 접속 참조. Git·제출 제외.
- measurement/: 본 측정 result/summary JSON·HTML 그래프·진단 로그·UTC·종료 코드와 발생기 CSV.
- verification-*.json: 실제 DB 행 수·중복·정원 카운터·TLS와 HTTP 결과를 연결한 판정. 원본 유지.

측정 기준은 예기치 않은 응답 오류 1% 미만·누락 0·요청 수 정확·500명 확정·DB 정합성이다.
409 마감/중복은 이번 성공 경로에서 예상하지 않은 실패이며 401/403·응답 유실도 별도 집계한다.
신청 p95 1초 이하는 기존 제안이므로 참고 달성 여부만 기록한다. 미확정 목표를 필수 통과 기준으로 새로 확정하지 않는다.
10초의 본 측정과 로그인 준비의 성능을 혼합하지 않으며 10분 지속 신청 성능으로 해석하지 않는다.
발생기 CPU/RSS는 약 0.5초마다 기록하고 서버 CloudWatch의 1분 집계와 해상도가 다름을 명시한다.

캡처는 전체 실험 뒤 모아서 해도 된다. 원본과 필요한 CloudWatch 증빙은 destroy 전에 보관한다.
권장 화면은 본 측정 요약·verification의 500명/중복 0·신청 p95 그래프와 같은 시간대 서버 CPU·DB 연결·ALB 지표다.
실시간 터널·500명 로그인 진행 전체는 캡처하지 않아도 된다. 세션 파일과 인증 값은 공개하지 않는다.
완료 후 창 A의 Ctrl+C는 터널만 닫으며 저장된 신청을 제거하지 않는다.
W2 정상 검토 후 별도 빈 행사에서 수행할 정원 경쟁·동일 사용자 중복은 [CONSISTENCY_TEST.md](CONSISTENCY_TEST.md)를 따른다.
