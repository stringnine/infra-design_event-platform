# P2 고정 2대 성장 부하 실험

P3 완료 결과와 후속 P4 전환 plan 절차는 [P4_TEST.md](P4_TEST.md)를 따른다.

이 절차는 S2 성장 시나리오의 고정 용량 기준선이다. 앱 2대·Valkey·DB·동일 이미지·행사 20개·기존 신청을 유지하고 조회 요청만 10배로 늘렸다가 줄인다. 이후 P3에서 같은 곡선의 자동 확장 효과를 비교한다. 도구 준비와 localhost 검증은 실제 AWS 실험 완료를 뜻하지 않는다.

## 직전 200 RPS 비교

P1 `P1-W1-200rps-20261211T180915145883Z`와 P2 `P2-W1-200rps-20261212T043632679565Z`의 초기 자료·앱 번들·W1 JS 해시는 같았다. 워밍업 120초·본 측정 600초·요청 비율도 같았다.

| 본 측정 | P1 캐시 미사용 | P2 캐시 사용 |
|---|---:|---:|
| 요청 수 | 120,003 | 119,999 |
| 실제 RPS | 200.0031 | 199.9897 |
| 목록 p95 | 16.4784 ms | 17.3052 ms |
| 상세 p95 | 14.6998 ms | 16.43094 ms |
| 잔여 정원 p95 | 14.4740 ms | 17.1531 ms |
| 예상 밖 오류 / dropped_iterations | 0 / 0 | 0 / 0 |
| 원본 threshold / k6 종료 코드 | 통과 / 0 | 실패 / 99 |

P2는 `load_requests count>=120000`에서 1건 부족으로 원본 실패다. API 지연·오류·drop 기준과 전후 자료/노드 검사는 통과했다. 전체 통과로 바꾸지 않는다. 첫 P2 시도의 워밍업 35 dropped·exit 99와 본 측정 미실행 기록도 보존한다.

본 측정 전후 Valkey 노드 INFO 차이는 hit 59,778·miss 220, 적중률 약 99.63%였다. 노드 keyspace 카운터이며 앱 lookup hit/miss/error/bypass 또는 CACHE-01 목표 달성 증빙을 대신하지 않는다. 이번 한 차례 비교에서 지연 개선은 관측되지 않았다. 로컬 인터넷 경로·측정 시간·반복 부족의 한계가 있고 DB CPU나 조회 감소도 이 결과만으로 판단하지 않는다. 독립 성장 시나리오의 준비가 기존 실패를 소급 통과시키지 않는다.

## 조건과 판정

| 구간 | 시간 | 총 요청 속도 |
|---|---:|---:|
| normal | 2분 | 20 RPS |
| ramp_up | 2분 | 20 → 200 RPS 선형 증가 |
| peak | 10분 | 200 RPS |
| ramp_down | 2분 | 200 → 20 RPS 선형 감소 |
| recovery | 2분 | 20 RPS |

총 18분·명목 적분량 151,200건이다. 목록 25%·상세 25%·정원 50%이며 기존 W1 GET/응답 검사를 재사용한다. 처음 2분을 포함한 단일 곡선이며 별도 워밍업은 없다. 각 단계의 세 API 표본·p95≤300ms, 단계별/전체 예상 밖 오류율<1%, 전체 dropped=0을 검사한다. 곡선의 새 커버리지 기준은 **실행 전 정의한 명목 적분량의 99.9% 이상**이다. 경계의 스케줄링/정수 건수 차이를 위한 기준이며 기존 W1의 정확한 요청 수 판정은 변경하지 않는다. 오류/drop을 허용하는 기준으로 사용하지 않는다.

[k6 ramping-arrival-rate](https://grafana.com/docs/k6/latest/using-k6/scenarios/executors/ramping-arrival-rate/)로 최대 200 RPS·구간/시간을 고정한다. 단계 rate는 요청 시작 시점 태그별 건수를 해당 단계 명목 초로 나눈 값이다. 증가 구간의 평균을 최종 목표와 혼동하지 않는다. 전체 평균은 약 140 RPS이므로 peak는 별도로 평가한다.

## 사용자 실행

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR

# 인증이 만료됐다면 갱신
aws login --profile event-lab-login

# 실행 직전에 30분 유효 준비 기록 갱신: PASS 확인 후 다음 명령 실행
python scripts/load/cache_probe.py
python scripts/load/run_growth.py --profile P2 --confirm-load
```

부하를 중복 실행하지 않는다. 직전 상수 부하의 실패는 metadata에 보존하며 HTTP 오류/drop 0·자료 검사 통과를 독립 시나리오의 실행 조건으로 사용한다. 준비 확인이 오래됐거나 노드가 바뀌면 중단한다. `cache_probe.py`는 운영자가 실행할 때만 기존 SSM 읽기 진단을 수행한다. 성장 실행기는 노드에 접속하지 않고 ASG/ALB를 약 30초 간격으로 조회한다. 에이전트는 사용자 생성 로컬 결과만 사후 검토한다.

ASG 정책/원하는 대수 변경·업무 데이터 쓰기/삭제·장애 주입은 없다. 데이터·앱 번들·같은 두 노드 유지, 관측 누락 없음, 표본의 min/desired/max=2/2/2·ALB Healthy 2개도 검증한다. 표본 사이의 짧은 변화를 관측했다고 주장하지 않는다. 실패/중단 시 원본을 보존하며 자동 재실행하지 않는다.

## 저장 결과와 캡처

`.local/load-tests/P2-GROWTH-UTC/`에 다음 파일을 자동 보존한다.

- `growth/dashboard.html`: 전체 요청률 곡선과 peak 지연/실패 그래프.
- `growth/result.json`, `summary.json`, `execution.json`, `console.log`, `generator.csv`: 구간별 수치·판정·UTC·생성기 자원.
- `metadata.json`, `event-state-before/after.json`: 부하/이미지/자료 해시와 카운터 유지.
- `asg-states.jsonl`, `observation.json`, `verification.json`: 고정 대수/ALB 표본·관측 누락·최종 검증.

**지금 비교 캡처:** P1/P2의 `measurement/dashboard.html`에서 같은 지연·오류 그래프를 남긴다. P2 1건 부족/원본 실패를 함께 기록한다. P1 본 측정은 서울 시각 12월 12일 03:11:20~03:21:26, P2는 13:38:46~13:48:51이다. 정확한 UTC는 각각 `measurement/execution.json`이다.

**시작 4~14분 peak 구간:** AWS 콘솔 → CloudWatch → 실험 dashboard의 `ALB requests, target 5xx and healthy hosts`, `ASG CPU and DB connections`, 캐시 hit/miss 패널을 같은 시간축으로 캡처한다. RequestCount와 HealthyHostCount의 축 크기가 다르므로 대상 수 2개가 보이도록 범례에서 해당 지표만 선택한 화면도 남긴다. 기간/축/범례가 보이게 하고 1분 단위를 사용한다. 지표 반영이 늦으면 종료 후 해당 시간대를 다시 선택한다. 지연은 k6의 API별 p95로 확인한다. 현재 dashboard에는 ALB 응답 시간과 ASG 대수 그래프가 없다.

고정 두 대 화면은 **EC2 → Auto Scaling 그룹 → 해당 그룹의 세부 정보(원하는/최소/최대 2/2/2)와 인스턴스 관리(InService 2개)**에서 캡처한다. ALB Healthy 2개는 EC2 → 대상 그룹 → 대상에서도 확인할 수 있다. 실행기의 30초 상태 표본은 전체 기간의 고정 용량 검증을 보완한다. 없는 ASG CloudWatch 지표를 위해 수집 설정을 변경할 필요는 없다.

**종료 후 캡처:** HTML의 전체 18분 요청률 곡선·peak API 지연/오류, 터미널의 요청 수·오류/drop·판정 요약, 두 대 유지 검증을 남긴다. HTML은 자동 생성되지만 CloudWatch 캡처/내보내기는 별도다. 인증/준비 명령 전체 화면은 불필요하다. 공개본의 계정/IP/노드 식별자는 가리고 시크릿·쿠키·State를 캡처하지 않는다. destroy 전에 관측 증빙을 확보하며 보고서 본문은 전체 실험 후 작성한다.

## P3 전환 plan 준비

P2 고정 성장 실행 P2-GROWTH-20261212T050908176028Z는 1,080초·151,197건, 전체 오류/drop 0, peak 600초 120,000건(200 RPS), peak 목록/상세/정원 p95 19.43586/18.74062/19.52172ms였다. 명목 151,200건의 99.998%로 사전 정의한 99.9% 기준을 통과했다. k6 exit 0·검증 전체 pass·ASG/ALB 32개 상태 표본의 고정 2대/healthy 2개·관측 오류 0·자료/노드 유지·HTML 등 파일 생성을 로컬 결과로 확인했다. 한국 시간 측정 창은 12월 12일 14:09:08~14:27:13이다. 실제 AWS를 다시 조회하지 않았다.

다음 P3는 캐시를 유지하고 ASG 범위를 2~4대로 바꾼다. 기존 CPU 60% 기준은 이번 낮은 CPU에서 확장을 유발하지 않을 수 있어, 명시적 ALB 목표 3,000 requests/target/min을 새 입력에 고정한다. 정상 20 RPS의 2대당 600/분과 peak 200 RPS의 2대당 6,000/분 사이의 목표다. 서버 2대가 이미 200 RPS를 처리했으므로 이번 비교는 자동 확장/축소 동작과 비용의 검증이며 지연 개선을 보장하지 않는다.

```bash
python scripts/infra/plan_p3.py
```

명령은 운영자가 실행한다. 현재 P2·통과한 P2 성장 기준선·P3 전용 입력을 검사하고 기존 캐시 토큰을 자식 환경으로만 전달해 plan만 생성한다. 기존 P2 입력/실패 결과는 변경하지 않는다. 결과는 `.local/lab-p3-plan.txt`, `.local/lab-p3.tfplan`, `.local/lab-p3-preparation.json`이며 상세 검토 후 별도 apply 단계로 진행한다. 예상 범위는 ASG 최대 4대와 목표 추적 정책 추가이며 DB·캐시·네트워크·앱 버전 변경은 필요 없다. 자동 생성 경보도 이후 관측 대상이다. P3 부하 실행과 축소 관측은 적용 후 별도로 진행한다. 지금 캡처는 불필요하며 P2 그래프는 삭제 전에 위 시간대로 일괄 확보한다.

## P3 자동 확장·축소 성장 부하

사용자 생성 apply 로그는 1 added·1 changed·0 destroyed·오류/경고 0, profile P3였다. p3-asg.json은 최소/원하는/최대 2/2/4·ELB 상태 검사·InService/Healthy 2개, 정책은 ALBRequestCountPerTarget·목표 3000·축소 활성화, 대상 2개 healthy였다. 에이전트는 이 로컬 파일만 확인했으며 AWS를 다시 조회하지 않았다.

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR
python scripts/load/run_p3_growth.py --confirm-load
```

기존 P2와 같은 growth-read.js·W1 GET·요청 비율·20→200→20 RPS의 공통 18분을 재사용한다. 실제 부하 전 현재 P3와 정책·두 AZ의 두 정상 노드, P2와 같은 시작 노드/템플릿·행사 자료·앱 번들·부하 JS를 확인한다. P2 성장 PASS를 참조하고 새로운 SSM/노드 접속이나 캐시 초기화를 수행하지 않는다. 과거 W1/P2의 실패 원본은 변경하지 않는다.

공통 구간 뒤 20 RPS를 2분 단위로 유지하며 최대 20분 동안 자동 축소를 관측한다. 공통 구간 종료 이후 두 연속 표본에서 원하는 대수 2·실제 노드 2·정상 서비스 2대가 확인되면 조기 종료한다. 총 약 20~38분이며 준비/조회 시간이 추가될 수 있다. 확장·축소를 수동 명령으로 만들어내지 않는다. [AWS 목표 추적 설명](https://docs.aws.amazon.com/autoscaling/ec2/userguide/as-scaling-target-tracking.html)의 워밍업/점진적인 축소 특성과 지표 평가 대기를 고려한 관측이다. 관리형 경보나 정책은 수정하지 않는다.

비교 성능은 공통 `growth/` 18분만 사용한다. 추가 `scale-in-01/` 등의 20 RPS 구간은 축소 확인용이며 P2 공통 구간과 합산 비교하지 않는다. 추가 구간도 오류율<1%·p95≤300ms·drop 0·명목 요청 99.9% 이상을 사전에 정의하며 원본 W1 기준은 변경하지 않는다. 전체 실행기가 AWS ASG/ALB 읽기 조회와 공개 HTTP를 수행하는 것은 운영자가 위 명령을 실행할 때뿐이다. 에이전트는 실행하지 않는다.

약 30초마다 ASG/ALB를 관측하고 공개 목록 GET 1회로 처리 노드/앱 버전을 확인한다. 이 소량의 보조 요청은 k6 요청 수에 포함되지 않으며 metadata와 api-probes.jsonl에 별도 기록한다. P2에는 없는 보조 트래픽이므로 완전히 같은 전체 HTTP 건수라고 주장하지 않는다. 노드별 첫 관측 응답 시각은 실제 첫 요청 시각의 상한이며 30초 표본 간격·호출 지연의 한계가 있다. ASG/ALB 표본도 전이의 정확한 순간을 뜻하지 않는다.

판정은 공통/추가 부하 threshold·자료 유지·관측 누락 없음, 범위 2~4 유지·표본에서 정상 용량 2대 이상, 공통 구간 중 원하는 대수와 정상 용량 증가, 이후 정상 2대 복귀, 새 노드의 실제 공개 API 응답·관측 앱 버전 일치를 포함한다. 원하는 대수만 증가한 것을 준비 완료로 처리하지 않는다. 확장이 없거나 제한 시간 내 축소가 없으면 그대로 실패/미확인 증빙을 남기고 수동 대수 변경이나 자동 재실행으로 통과를 만들지 않는다.

결과는 `.local/load-tests/P3-GROWTH-UTC/`에 저장한다. `growth/dashboard.html`·result/summary/execution, 구간별 `scale-in-XX/`, `asg-states.jsonl`, `api-probes.jsonl`, `observation.json`, `scaling-activities.json`, 자료 전후 JSON, `verification.json`을 보존한다. `scaling.html`은 전체 실행의 Desired/InService/ASG+ALB 정상 대수 그래프이며 노드 ID를 표시하지 않는다. 비용은 공통/추가 관측 시간을 구분해 해석한다.

캡처는 삭제 전에 일괄 진행한다. 공통 HTML의 요청률/지연/오류와 `scaling.html`의 대수 증가·복귀, 최종 판정 요약을 확보한다. CloudWatch는 저장된 execution UTC로 동일한 공통 구간과 전체 관측 구간을 구분해 선택한다. 콘솔의 일시적인 현재 상태를 원하면 증가 시점에 별도 캡처할 수 있지만 대수 변화는 로컬 그래프로도 보존된다. 종료 시 목표 미달이나 부분 결과를 숨기지 않는다.
