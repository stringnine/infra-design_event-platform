# W1 조회 기준 부하 측정

후속 S2 고정 2대 성장 부하의 실행 명령·판정·캡처 시점은 [GROWTH_TEST.md](GROWTH_TEST.md)를 따른다.

가상 데이터 준비 [#14](https://github.com/stringnine/infra-design_event-platform/issues/14)에 이어 같은 작업 브랜치에서 준비한 첫 측정 절차다.
운영자가 명령을 실행하기 전까지 AWS 성능 결과는 미측정이다.
[전체 실험 계획](VALIDATION.md)의 W1·W2 구분과 [목표 후보](REQUIREMENTS.md)의 지표 정의를 유지한다.

## 1. 이번 실행 범위

P0는 앱 1대·캐시 비활성·RDS Single-AZ의 기준 환경이다.
기존 loadv1 일반 사용자 3,000명·관리자 1명·행사 20개, OPEN·신청 0건을 확인한 뒤 **공개 GET만** 전송한다.
가입·로그인·신청 POST, Terraform apply, 장애 주입은 실행하지 않는다. SSM DB 터널도 필요 없다.
부하는 운영자 PC에서 ALB를 경유하므로 인터넷 경로가 클라이언트 측 지연에 포함된다.

| API | 명목 비율 | 20 RPS | 200 RPS |
| --- | --- | --- | --- |
| 목록 | 25% | 5/초 | 50/초 |
| 상세 | 25% | 5/초 | 50/초 |
| 잔여 정원 | 50% | 10/초 | 100/초 |

k6 constant-arrival-rate 3개 시나리오로 요청 속도를 정한다. VU는 가상 사용자 3,000명과 다른 개념이다.
목록은 12개씩 두 페이지, 상세·정원은 같은 20개 행사에 순차 순환해 키 분포를 고정한다.
시나리오의 시간 경계에서는 API별 요청 수가 명목값보다 1건 정도 더 잡힐 수 있어 실제 API별 개수·비율을 함께 기록한다.

첫 실행은 **20 RPS: 워밍업 120초 + 본 측정 600초**다. 두 단계는 별도 k6 프로세스·결과로 보존한다.
워밍업 후에도 새 측정 프로세스의 연결·VU 초기 비용은 본 측정에 포함된다. 이 조건은 이후 프로필 비교에도 동일하게 유지한다.
실행기를 바꾸거나 다른 앱 버전·데이터·요청 분포를 사용하면 직접적인 성능 개선 배수로 비교하지 않는다.

## 2. 도구와 실행 전 검사

Windows amd64 k6 **2.4.0**을 `.local/tools/k6/k6.exe`에 설치한다.
설치 스크립트는 공식 릴리스 ZIP의 SHA-256과 기존 바이너리 일치를 확인하고 PATH·관리자 설치를 요구하지 않는다.

```bash
cd /c/dev/32204459
powershell.exe -NoProfile -File scripts/load/Install-K6.ps1
```

이번 준비 과정에서 이 설치는 이미 완료했다. 재실행은 동일 파일을 확인하는 용도다.
실행기는 AWS 계정·P0 앱 모드·ASG min/max/desired 1·정상 노드 1대를 재검사한다.
현재 공개 목록이 정확히 20개인지와 각 행사의 OPEN·신청 0건·잔여 정원도 읽기 전용으로 확인한다.
미확인 계정·다른 대상·다중 노드·추가 행사·변경된 신청 상태에서는 부하 시작 전에 중단한다.
사용자가 프로필이나 자료를 바꾸면 검사를 우회하지 말고 실험 조건부터 다시 정한다.

## 3. 첫 P0 실행 명령

다른 부하 도구를 종료하고 노트북 절전·네트워크 변경을 피한다. AWS 인증은 이전 event-lab 프로필을 사용한다.
두 터미널을 사용할 필요 없이 Git Bash 한 창에서 실행한다.

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR

python scripts/load/run_w1.py \
  --rps 20 \
  --warmup-seconds 120 \
  --seconds 600 \
  --confirm-load
```

이 명령부터 실제 배포 앱에 조회 부하를 보낸다. AWS 자원·DB 데이터를 생성하거나 수정하지 않는다.
워밍업 동안 예기치 않은 오류·dropped_iterations·요청 수 목표 검사에 실패하면 본 측정을 시작하지 않고 결과를 보존한다.
본 측정은 목표 미달이어도 중간에 좋은 구간만 남기지 않고 지정 구간을 측정해 실패 상태와 종료 코드를 기록한다.
Ctrl+C로 중단한 경우 부분 로그는 보존하지만 정상 10분 실험으로 간주하지 않는다.

처음 20 RPS 결과를 검토한 뒤 같은 명령의 `--rps`만 50→100→200으로 순서대로 변경한다.
명령은 다음 속도를 자동 실행하지 않는다. 각 단계의 서버·발생기 포화 여부를 보고 진행한다.
주요 비교는 기존 계획대로 같은 조건에서 최소 3회 반복하며, 첫 1회는 기준점 확인으로 구분한다.
시간·반복을 줄이면 실행 전에 계획 버전과 이유를 기록한다.

## 4. 결과 파일과 해석

매 실행의 새 경로는 `.local/load-tests/P0-W1-20rps-<UTC시각>/`이다. 기존 결과를 덮어쓰지 않는다.

| 파일 | 기록 |
| --- | --- |
| metadata.json | 프로필·부하·데이터/스크립트/앱 번들 해시, Git revision·dirty 여부, k6·발생기·LT 버전 |
| warmup/ | 2분 준비 구간의 모든 기록. 본 측정과 합산하지 않음 |
| measurement/result.json | 실제 요청 수·RPS·API별 p50/p95/p99·업무 응답 실패율·dropped_iterations·threshold 결과 |
| measurement/summary.json | k6 집계 원본. 상대적 지연값과 개별 threshold 결과 |
| measurement/dashboard.html | 1초 주기의 독립 HTML 그래프. 실험 후 브라우저에서 로컬 파일 열기 |
| measurement/generator.csv | 약 5초마다 k6 프로세스의 CPU·RSS. CPU는 한 코어 기준·전체 논리 CPU 기준을 별도 기록 |
| measurement/execution.json | 관측 시작/종료 UTC와 k6 실제 종료 코드 |
| measurement/console.log | 진단 원본. 실패 시 사유 확인, 공개 전 마스킹 |
| */input.json | 실제 ALB·행사 ID·실행 조건. 로컬 보관 |

발생기 CPU/RSS 수집 실패는 CSV의 빈 값으로 표시하며 0%로 만들지 않는다.
프로세스 CPU만으로 PC 전체·네트워크가 충분했다고 단정하지 않는다. 필요하면 작업 관리자도 함께 기록한다.
그래프 내보내기를 활성화하고 로컬 웹 대시보드 포트는 비활성화해 브라우저 탭 때문에 실행이 끝나지 않는 상황을 방지한다.
일반 API는 인증이 필요 없어 credentials/users 파일이나 JWT·쿠키를 k6에 전달하지 않는다.

판정 기준은 실행 전에 정한 기존 W1 목표 후보를 사용한다.

- 목록·상세·정원의 **각각 p95 ≤ 300ms**. 세 API 평균이나 전체 p95로 대신하지 않음.
- 예상하지 않은 응답·통신 오류·잘못된 JSON/업무 응답 비율 **1% 미만**. HTTP 200만으로 성공 처리하지 않음.
- dropped_iterations **0**, 명목 요청 수 이상 완료 여부. 누락이 있으면 200 RPS를 보냈다고 주장하지 않음.
- 실제 RPS는 k6가 측정한 전체 실행 시간 기준이며 nominal 목표와 함께 기록. 느린 요청의 종료 대기(gracefulStop) 영향도 포함.

부하 실행 성공과 전체 목표 달성은 다르다. 20 RPS threshold 통과만으로 200 RPS·W2 신청·P0 전체 실험을 완료 처리하지 않는다.
실패 종료 코드·목표 미달·발생기 포화도 실제 기준 결과다. 워밍업의 수치나 여러 실행의 p95를 단순 평균해 대표값으로 만들지 않는다.

## 5. CloudWatch와 캡처

사용자 AWS 콘솔의 CloudWatch → 대시보드에서 **campus-link-lab** 대시보드를 연다.
measurement/execution.json에 기록된 UTC 구간을 기준으로 워밍업 전후까지 포함해 같은 시간대를 선택한다.
KST 화면이면 UTC+9임을 표기하고 데이터 수집 지연을 감안해 그래프가 채워진 뒤 증빙을 보관한다.

- ALB 요청 수·Target 5xx·HealthyHostCount.
- ASG EC2 CPU, RDS CPU·DatabaseConnections.
- CloudWatch Agent 호스트 메모리. 실제 수집 주기에 맞는 해상도를 선택.

t3·t4g 사양 비교에서는 CPU 크레딧 잔량도 함께 기록해 반복 간 조건 차이를 확인한다.

각 위젯의 단위·통계가 다르므로 숫자가 겹친 그래프에서 값의 의미를 확인한다.
ALB 지표를 클라이언트 p95와 같은 수치로 해석하지 않는다.

- **증빙 보관 필요:** 조건·시각·k6 결과·같은 시간대 서버 지표. JSON/HTML/CSV도 증빙이며 모든 명령의 스크린샷이 필요한 것은 아니다.
- **캡처 권장:** 본 측정 완료 요약의 API별 p95·실패율·실제 RPS·drop, HTML 응답 시간/요청률 그래프, 같은 시간대 CloudWatch CPU·DB 연결·ALB 정상 대상.
- **캡처 불필요:** k6 설치·환경 변수·준비 조회 명령과 워밍업 진행 전체.
- 실제 계정 ID·IP·ARN·대상 URL 등 식별 정보는 공개 증빙에서 마스킹. raw input·실제 인증 정보는 Git·리포트에 포함하지 않음.

W1 결과를 검토한 뒤 W2 고유 사용자 500명·10초 신청은 별도 스크립트와 빈 행사 상태를 준비한다.
이번 조회 스크립트에서 신청이나 자료 초기화를 실행하지 않는다.
W2 운영자 명령과 DB 확인은 [BOOKING_TEST.md](BOOKING_TEST.md)를 따른다.

## 6. P1 대표 200 RPS 기준 측정

P0/P1 S1 비교 뒤 다음 캐시 실험의 기준값으로 P1 정상 상태의 대표 속도 200 RPS를 우선 1회 측정한다. 이는 최종 주요 비교의 반복 측정을 완료했다는 의미가 아니다. P0의 20·50·100·200 RPS 전체 탐색을 매 프로필마다 반복하는 절차가 아니다.

P1은 앱 고정 2대·캐시 비활성·RDS Single-AZ·NAT 1개다. W2·정합성에서 만든 신청 합계 551건을 유지한다. 실행기는 기존 P1 S1 context의 행사별 정원 카운터·행사 집합·앱 번들 및 현재 P1 상태를 비교하며 자료를 삭제하거나 reset하지 않는다. 두 ALB 대상 모두 Healthy여야 시작한다. P0 기본 동작은 기존 신청 0건 조건을 계속 요구한다.

P0 첫 W1은 신청 0건이었으므로, P1의 차이를 앱 대수에 의한 성능 향상 배수로 단정하지 않는다. P1·후속 P2 사이에는 동일한 551건·행사·이미지·키 분포·부하 스크립트·측정 시간을 유지해 캐시 효과를 분리한다. 기존 W1 JS와 API 비율·임계값은 변경하지 않는다.

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR

aws login --profile event-lab-login

python scripts/load/run_w1.py \
  --profile P1 \
  --rps 200 \
  --warmup-seconds 120 \
  --seconds 600 \
  --confirm-load
```

2분 워밍업·10분 본 측정을 별도 보존한다. 로그인·신청·장애 주입·Terraform 변경은 없다. 결과 경로는 `.local/load-tests/P1-W1-200rps-UTC/`다. 기존 W1 결과에 더해 event-state-before.json·event-state-after.json·postcheck.json과 초기 신청 합계·상태 해시를 보관한다. 끝난 뒤 행사 카운터·두 정상 노드·노드 집합 유지도 확인한다. 사후 조회에 실패해도 이미 저장한 측정·HTML은 보존한다.

권장 캡처는 본 측정 요약의 API별 p95·실패율·실제 RPS·drop, measurement/dashboard.html의 지연/요청 그래프, 동일 측정 시간대의 EC2 CPU·RDS CPU/연결·ALB 정상 대상이다. 워밍업/환경 변수/준비 명령 전체 캡처는 필요 없다. 최종 보고서는 전체 실험 종료 후 작성하며 CloudWatch·필요 로그는 destroy 전에 확보한다.

## 7. P2 캐시 전환 plan 준비

P1 200 RPS 본 측정·사후 검증을 통과한 뒤 `.local/lab.p2.tfvars`의 profile=P2만 마지막 입력으로 사용한다. 앱 2대·DB Single-AZ·NAT 1개를 유지하고 Valkey 8.0 단일 노드·TLS/AUTH·암호화·로그와 앱의 캐시 연결 설정을 추가하는 계획이다. 캐시 주소 변경은 Launch Template과 앱 교체를 유발할 수 있으므로 plan에서 확인한다.

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR

aws login --profile event-lab-login
python scripts/infra/plan_p2.py
```

이 도구는 현재 계정/앱 모드/P1 및 P1 W1 결과를 확인하고 기존 앱 시크릿의 REDIS_PASSWORD를 조회해 형식을 검사한다. 값은 Terraform 자식 프로세스의 TF_VAR_cache_auth_token에만 전달하며 비밀번호를 인자·tfvars·진단 로그에 넣지 않는다. 기본·배포·앱 모드·P2 override의 4개 파일과 고정 plan 명령만 사용한다. TF_VAR보다 파일 입력이 우선하므로 입력 파일에 cache_auth_token이 따로 있으면 중단한다. 상속된 Terraform 디버그/CLI 추가 옵션은 제거하고, 로그에 동일한 토큰 문자열이 나타나면 마스킹한다.

출력은 `.local/lab-p2.tfplan`, `.local/lab-p2-plan.txt`, `.local/lab-p2-preparation.json`이다. 기존 출력을 덮어쓰지 않으며 재시도가 필요하면 원인을 검토한 후 `--name lab-p2-retry1`처럼 새 이름을 사용한다. AWS 시크릿을 갱신하지 않고 plan까지만 실행하며 apply를 호출하는 경로는 없다. Provider 특성상 saved plan과 State에는 인증 값이 포함될 수 있어 로컬/암호화된 backend에서만 보관한다. 이 파일들과 실제 입력·로그를 공개하지 않는다.

실제 plan을 검토한 뒤에만 P2 apply·기동 확인·cold/warm 캐시 측정을 진행한다. 캐시 실험의 hit/miss/error와 DB 부하 검증은 적용 후 단계이며 이번 plan 준비가 캐시 성능 검증을 대신하지 않는다. 준비 명령 캡처는 필요 없고 plan 요약 캡처는 선택 사항이다.

## 8. P2 연결 확인과 warm 200 RPS 비교

Valkey available·instance refresh Successful와 새 Launch Template의 두 노드/ALB Healthy를 확인한 뒤 `python scripts/load/cache_probe.py`로 실제 연결을 검증한다. SSM은 고정 읽기 전용 Python 진단만 실행한다. 각 노드의 기존 root 전용 runtime 파일에서 캐시 설정만 메모리로 읽어 인증서 검증 TLS·AUTH·PING·INFO를 수행한다. 비밀번호를 명령 인자/출력에 전달하지 않는다. 공개 목록 API 20회와 지정된 단일 캐시 키 GET으로 앱의 쓰기/읽기 경로·공유 캐시 hit 증가·양쪽 처리와 기존 카운터 유지를 확인한다. FLUSH·키 삭제·앱 재시작·시크릿 변경은 없다.

결과는 `.local/p2-cache-check-UTC.json`에 저장한다. 30분 안의 PASS와 같은 두 노드가 부하 실행 조건이다. 현재 세션에서 이미 연결 확인이 끝났다면 다음 명령으로 P1과 같은 요청 분포·속도·시간의 warm 비교를 실행한다.

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR
aws login --profile event-lab-login

python scripts/load/run_w1.py \
  --profile P2 \
  --rps 200 \
  --warmup-seconds 120 \
  --seconds 600 \
  --confirm-load
```

캐시 확인 기록이 오래됐거나 노드가 바뀌어 거부되면 연결 확인 명령만 다시 실행한다. 2분 워밍업·10분 본 측정 결과는 `.local/load-tests/P2-W1-200rps-UTC/`에 보존한다. 비민감 초기 카운터·앱 번들·부하 JS가 P1과 같은지 비교하고 종료 후 노드/자료 상태를 다시 검사한다.

Valkey 단일 서버의 INFO keyspace hit/miss도 워밍업 전·후·본 측정 후 각각 비공개 JSON에 저장한다. 해당 진단은 AUTH/PING/INFO만 사용하고 지표 표본에 cache GET을 추가하지 않는다. **이 값은 노드 전체 카운터이며 앱의 hit/miss/error/bypass나 CACHE-01 목표 달성 판정을 대체하지 않는다.** 앱 메트릭의 별도 수집 여부는 보고서에 구분한다. 연결 확인에서 목록 키를 채웠고 TTL을 이용한 통제된 전체 빈 캐시 조건을 만들지 않았으므로 이번 결과는 warm 캐시 비교이며 완전한 cold benchmark로 표시하지 않는다.

P2는 단계 사이 SSM 지표 조회가 추가되어 짧은 간격이 생긴다. 각 phase의 execution UTC로 실제 측정 창만 비교한다. HTTP 측정과 캐시 표본은 모두 보존하고, 사후 진단이 실패해도 기존 k6 결과를 지우거나 성공으로 바꾸지 않는다. 캡처는 본 측정 요약·HTML·같은 시간대 EC2/RDS/Valkey CloudWatch를 권장한다. 계정·IP·노드 ID를 공개본에서 가리고 destroy 전에 관측 증빙을 확보한다.
