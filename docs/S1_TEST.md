# S1 앱 장애 대응 실험

P0 앱 1대에서 백엔드 컨테이너만 중단하고 ALB 감지, 실제 API 회복, ASG의 EC2 교체를 관찰한다. 이후 P1 앱 2대에서도 같은 코드·부하·시간으로 실행해 비교한다. P1 전환은 별도 Terraform plan 검토·apply 단계이며 이 실행기가 변경하지 않는다.

## 실행 조건과 영향

- 현재 배포·가상 자료를 유지한다. 로그인·신청·자료 초기화는 없다.
- 운영자가 `prepare` 결과를 확인한 뒤 `run --confirm-stop-backend`로 한 노드의 백엔드 중단을 승인한다. P0 사이트는 잠시 사용할 수 없으며 ASG가 원래 EC2를 종료하고 새 EC2를 만든다. 공유 RDS·시크릿·번들은 유지한다.
- 기존 DB 포트 전달 창 A는 `Ctrl+C`로 종료한다. 원래 EC2가 교체되므로 기존 터널을 재사용하지 않는다. 이 실험에는 DB 터널이 필요 없다.
- k6 20 RPS(목록 25%·상세 25%·정원 50%)와 별도의 실제 API probe 약 1회/초를 사용한다. k6 요청과 probe를 합쳐 20 RPS라고 표기하지 않는다. 준비·종료 시 행사 정원 API 20개 조회도 별도다.
- 전체 k6 측정은 600초다. k6 setup 준비 표시를 관찰한 뒤 최소 60초 정상 구간을 확보하고 장애를 주입한다. 프로세스 시작과 k6 실제 시작의 차이를 장애 직전 기준 구간에 섞지 않는다.
- 원래 노드의 SSM Online, 고정 P0/P1 용량, ALB 전체 Healthy, `/healthz/alb`, 같은 데이터·소스 해시를 검사한다. 준비 결과는 30분만 유효하다.

## Git Bash 명령

저장소 루트에서 실행한다. 인증이 만료됐을 때만 기존 `aws login --profile event-lab-login`으로 갱신한다.

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR

python scripts/load/run_s1.py prepare --profile P0
```

`READY: P0, 1 healthy app node(s), target app-A`와 새 결과 폴더의 `plan-summary.json`을 확인한다. 이 JSON에는 계정·IP·노드 ID·시크릿을 넣지 않는다. 실제 대상·연결 정보는 Git 제외된 `context.json`에만 둔다. prepare는 AWS 조회·소량 HTTP 조회만 수행하며 장애를 주입하지 않는다.

대상과 영향 확인 후 실행한다.

```bash
python scripts/load/run_s1.py run --confirm-stop-backend
```

`FAULT SENT` 이후 다른 설정을 바꾸거나 수동으로 EC2를 중지하지 않는다. 실행기는 고정 Compose의 `backend` 서비스에만 stop 명령을 보낸다. 원격 출력에서 고정 시각과 Nginx 자체 `/healthz`가 살아 있는지 확인한 결과만 추출하고 환경 변수·컨테이너 설정을 출력하지 않는다.

장애 명령의 AWS SDK 재시도는 끄며, 한 실행 폴더의 시작·명령 시도 표시가 있으면 다시 실행하지 않는다. 전송 응답을 받지 못해도 이미 중단됐을 수 있으므로 재실행 대신 상태를 확인한다.

```bash
python scripts/load/run_s1.py status
```

10분 뒤에도 복구되지 않았거나 관찰이 중단되면 원본을 보존하고 현재 상태·로그를 검토한다. 자동으로 두 번째 장애를 주입하지 않는다. 원래 EC2가 아직 ASG InService로 남아 있어 수동 복구하기로 한 경우에만 다음 명령으로 해당 노드의 backend를 시작할 수 있다. 이미 교체된 다른 노드에는 보내지 않는다. 수동 개입은 자동 복구 성공으로 기록하지 않는다.

```bash
python scripts/load/run_s1.py recover --confirm-start-backend
```

## 자동 저장과 판정

결과는 `.local/load-tests/P0-S1-<UTC>/` 아래에 보관한다. 이 경로는 Git 제외이며 별도 보관이 필요하다. 실행기는 기존 결과를 덮어쓰거나 삭제하지 않는다.

| 파일 | 내용 |
| --- | --- |
| plan-summary.json | 대상 별칭·고정 중단 작업·부하·검사 간격·기동 유예 |
| context.json | 비공개 실제 대상·앱 버전·소스 해시·실험 전 행사별 정원 카운터 |
| measurement/dashboard.html | k6 시간대별 요청·지연·실패 그래프 |
| measurement/result.json·summary.json | 전체 및 예정 기준/장애 구간 수치·실패·누락 |
| measurement/generator.csv | 발생기 CPU 누적 초·RSS. 서버 지표와 구분 |
| probes.jsonl | 실제 시각·상태·응답 시간·처리 인스턴스·앱 버전 |
| aws-states.jsonl | 약 10초 간격 ASG 멤버와 ALB 대상 상태 |
| fault-attempt.json·fault-command.json | 명령 시도/응답의 로컬 UTC 시각·명령 참조 |
| command-states.jsonl·command-states.json | SSM 상태와 원격 중단 전후 시각·frontend 생존 여부 |
| scaling-activities.json | 종료 후 조회한 최근 ASG 활동. 조회 실패 시 다른 원본을 유지 |
| execution.json·verification.json | 실행 완료/중단·오류와 시각별 회복·최종 검증 |
| after-counters.json | 종료 후 20개 행사의 정원 API 재조회 |

probe는 DB를 조회하는 행사 목록 API에 1초 timeout으로 순차 호출한다. 목표 간격은 1초이며 실제 간격은 타임스탬프로 확인한다. 10회 연속 성공의 첫 시각을 `t_service`, 10번째를 `t_stable`로 기록한다. ALB/ASG 상태는 약 10초 간격의 관측값이며 실제 전환 순간과 같다고 단정하지 않는다. 비정상(unhealthy) 상태를 놓친 경우 감지 시각은 null로 남기고 draining·멤버 교체 관측을 별도로 쓴다.

`t0`는 확보된 원격 중단 요청 시각을 우선하며 없으면 로컬 명령 시각이다. 둘 다 보존한다. 서로 다른 컴퓨터의 시계가 동기화됐다는 가정과 관측 간격의 오차가 있다. SSM 명령 성공·frontend 생존, 부하 누락 없음·기준 구간 정상, API 10회 회복·최종 정상, 원래 노드가 빠지고 새 기본 용량이 Healthy이며 실제 API 처리, 앱 버전·정원 카운터 유지를 각각 판정한다.

의도한 장애 중 5xx·timeout은 실패율에 모두 남긴다. 일반 W1의 실패율 1%·p95 목표를 그대로 실험 중단 조건으로 쓰지 않는다. k6 종료 0은 발생기 완전성 기준이며 자동 복구 성공은 `verification.json`으로 별도 확인한다. 오류를 포함한 지연과 성공 응답 지연도 구분한다. 예정된 60초 이후 구간과 실제 원격 장애 시각에 차이가 있으므로 실제 타임라인을 함께 사용한다.

정원 API 카운터 유지는 전체 DB 행·중복 감사와 구분한다. 기존 W2·정합성의 SQL 검증을 대체하지 않는다. 최종 보고서는 사용자 합의대로 전체 실험 이후 작성하며 P0 단일 앱에 앱 2대 이상용 회복 목표를 소급 적용하지 않는다.

## P0 이후 P1 전환 계획

P0 결과와 현재 단일 앱의 정상 상태를 확인한 뒤, `.local/lab.p1.tfvars`에는 `profile = "P1"`만 담는다. 기본 입력·배포 참조·앱 모드 입력은 계속 사용한다. 같은 lab State의 앱 고정 용량을 1대에서 2대로 변경하는 계획이며 DB Single-AZ·캐시 비활성·NAT 1개 조건은 같다.

```bash
set -o pipefail
terraform -chdir=infra/terraform/environments/lab plan \
  -input=false -no-color \
  -var-file=../../../../.local/lab.tfvars \
  -var-file=../../../../.local/lab.deployment.tfvars \
  -var-file=../../../../.local/lab.app-mode.tfvars \
  -var-file=../../../../.local/lab.p1.tfvars \
  -out=../../../../.local/lab-p1.tfplan \
  | tee .local/lab-p1-plan.txt
```

실제 plan을 검토하기 전 apply하지 않는다. 예상 핵심 변경은 ASG min/max 1→2·refresh 최소 정상 비율 0→50%, 정상 대상 부족 경보 기준 1→2다. ASG 관리 EC2의 증가는 Terraform의 독립 `aws_instance` 생성 개수로 표시되지 않을 수 있다. 새 앱은 apply 후 ASG가 기동하므로 2대 모두 ALB Healthy·같은 버전·실제 API 처리를 확인한 뒤 다음 부하/장애 실험을 진행한다.

사용자가 해당 saved plan 검토 후 적용을 승인한 단계에서는 저장소 루트 Git Bash에서 실행한다. saved plan에는 검토한 입력이 포함되므로 추가 var-file 없이 그 파일을 전달한다. AWS 로그인은 기존 로그인 프로필로 갱신하고 실제 작업은 event-lab 프로필로 수행한다.

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR
set -o pipefail

aws login --profile event-lab-login

terraform -chdir=infra/terraform/environments/lab apply \
  -input=false -no-color \
  ../../../../.local/lab-p1.tfplan \
  | tee .local/lab-p1-apply.txt
```

saved plan 적용은 별도 yes 확인 없이 진행된다. 새 EC2의 패키지·이미지·앱 준비에는 시간이 필요하므로 `Apply complete!` 이후 아래 조회 도구를 실행한다. 새 plan을 만들거나 이 saved plan을 반복 적용하는 용도로 사용하지 않는다.

```bash
python scripts/load/check_p1.py
terraform -chdir=infra/terraform/environments/lab output -raw service_url
```

확인 도구는 ASG min/desired/max 2/2/2·두 노드 InService/Healthy·ALB healthy 2개·서로 다른 AZ·기존 Launch Template 버전, 실제 40회 익명 조회에서 두 노드 처리·앱 버전·행사 카운터 유지를 확인한다. 읽기 전용이며 `.local/profile-checks/P1-<UTC>.json`에 저장하고 콘솔에는 실제 노드 ID 대신 app-A/B 별칭을 표시한다. 전체 SQL 행 감사나 부하 측정은 아니다. 시작 직후 `WAIT/REVIEW`이면 실패 항목을 보고 기동 중일 때 조회 도구만 잠시 뒤 재실행한다. 기존 S1 status는 저장된 P0 context의 1대 기준이므로 P1의 준비 판정에 사용하지 않는다.

AWS 콘솔에서는 서울 리전 EC2의 Auto Scaling 그룹 인스턴스와 ALB 대상 그룹의 Targets 탭에서 두 노드의 상태를 확인한다. 권장 캡처는 apply 완료 요약, 두 인스턴스 InService/Healthy·AZ, ALB 대상 2개 Healthy다. 실제 계정·IP·노드 ID는 공개 보고서에 넣기 전에 마스킹한다. 전체 출력·시크릿 참조·원본 saved plan은 공개하지 않는다.

P1 적용 및 조회 검증이 PASS인 뒤 동일 조건의 S1을 준비한다. 앞선 관측의 인증 중단을 피하기 위해 시작 직전에 기존 로그인 프로필을 갱신하고 작업 프로필은 event-lab을 유지한다.

```bash
aws login --profile event-lab-login
python scripts/load/run_s1.py prepare --profile P1
```

`READY: P1, 2 healthy app node(s), target app-A`와 새 plan-summary.json을 확인한 뒤 30분 안에 실행한다.

```bash
python scripts/load/run_s1.py run --confirm-stop-backend
```

P0와 같은 20 RPS 조회·별도 약 1초 probe·600초 창·최소 60초 기준 구간·backend 1개 중단이다. 남은 노드의 실제 요청 회복/실패와 ASG의 두 대 정상 용량 복원을 분리해 비교한다. 현재 P1 기존 준비 완료 상태에서 실행하며, 별도 Terraform apply나 이미지 재게시가 필요한 단계는 아니다. P0 결과는 유지하고 새 .local/load-tests/P1-S1-UTC 폴더에 결과를 저장한다. 실험 종료 후 HTML 실패/회복 구간·종료 요약·복구 후 Healthy 2개 화면을 권장 캡처로 보관하며 destroy 전에 관측 증빙을 확보한다.

AWS 관측이 끊겼을 때는 원래 `verification.json`을 덮어써 통과시키지 않는다. 재로그인 후 현재 ASG·ALB·처리 노드를 별도 시각의 증빙으로 저장한다. 그 시점의 정상 상태가 과거의 정확한 용량 회복 시각을 복원해 주지는 않는다. 첫 P0 실행에서는 로컬 명령 시각과 원격 SSM 시각을 섞었을 때 첫 API 실패보다 원격 요청 시각이 늦는 불일치가 있어, 명령→회복 시간은 같은 로컬 시계 기준으로 구분해 보관했다. 다음 긴 관측 실험 직전에 인증과 시계 상태를 확인한다.

## 캡처

- 실행 명령 전체 캡처는 선택 사항이다. `FAULT SENT`와 종료 결과, HTML의 실패·회복 구간을 보관하면 검토에 도움이 된다.
- CloudWatch는 동일 UTC 구간의 ALB RequestCount·5xx·HealthyHostCount, ASG/EC2를 캡처한다. 정상 대상 1 → 0 → 1과 원래/새 노드를 구분한다. 1분 집계는 초 단위 probe와 다르다.
- 결과 HTML·JSON·원본은 자동 저장되므로 화면 캡처는 나중에 모아서 해도 된다. Terraform destroy 전에는 CloudWatch 화면·필요 로그·리소스 식별 관계를 확보한다. 공개 보고서의 계정·IP·인스턴스 ID는 마스킹한다.

공식 동작 근거: [ASG 상태 검사](https://docs.aws.amazon.com/autoscaling/ec2/userguide/health-checks-overview.html), [ALB 대상 상태 검사](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/target-group-health-checks.html), [SSM SendCommand](https://docs.aws.amazon.com/cli/latest/reference/ssm/send-command.html).
