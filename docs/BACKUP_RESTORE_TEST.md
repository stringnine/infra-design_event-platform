# 백업·복구 실험 준비

로컬 조회 결과 원본 RDS는 available·백업 7일·저장 암호화 활성, 자동 스냅샷 available 2개였다. 당시 LatestRestorableTime은 2026-12-12T07:45:59Z였고 Earliest 값은 미반환이었다. 이 조회만으로 복구나 RPO 목표 달성을 주장하지 않는다. 새 준비 명령은 실행 시 현재 값을 다시 읽는다.

## 표식 1건 준비

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR
python scripts/recovery/prepare_backup.py mark --confirm-marker-write
python scripts/recovery/prepare_backup.py status
```

운영자가 실행할 때만 기존 가상 USER u02001로 미사용 16번 행사에 표식 신청 1건을 넣는다. 원본 데이터·다른 행사·백업은 보존하며 AWS 자원 생성·삭제·노드 접속·시크릿 조회는 없다. 새 스냅샷을 만드는 명령도 아니다. 기존 캐시 실험 전체 PASS와 계정/대상·P4·카운터·행사 16번 빈 상태를 먼저 검사한다. 비밀번호·쿠키·요청 본문은 출력/저장하지 않는다.

intent를 배타적으로 저장한 뒤 POST 1회만 수행한다. 응답이 끊겨도 다시 보내지 않고 본인 신청 GET으로 저장 여부를 대조한다. mark를 다시 실행해도 기존 intent가 있으면 status로 넘어간다. 확인되지 않은 신청은 자동 재전송하지 않는다.

status는 최신 백업 로그 시각이 표식 확인 시각보다 30초 이상 뒤인지 검사한다. PASS이면 복구 시점을 별도 파일에 고정하고, WAIT이면 인프라를 변경하지 않고 종료 코드 2를 반환한다. 몇 분 뒤 status만 다시 실행한다. 이는 정상적인 백업 로그 반영 대기다. 실제 복원 데이터가 확인되기 전에는 준비 조건에 불과하다.

`.local/recovery/`의 context.json·marker-intent/response.json·marker-before.json·backup-status-UTC.json·restore-point.json에 대상·원본 카운터·확인된 업무 ID/시각·준비 상태를 비공개 저장한다. 이미 고정한 restore-point는 자동 변경하지 않는다. 후속 복구 계획에서 시점의 신선도와 예상 포함/제외 데이터를 검토한다.

## 격리 복구 plan 준비

표식 준비 PASS 기록에서 실제 표식이 확인됐고 최신 백업 로그가 확인 시각+30초를 포함했다. 이는 복구 준비 성공이며 아직 실제 복원 성공은 아니다.

```bash
python scripts/recovery/plan_recovery.py --confirm-marker-write
```

기존 표식이 오래됐을 수 있으므로 가상 USER u02002로 같은 16번 행사에 최신 표식 1건을 추가한다. intent를 먼저 보존하고 POST는 한 번만 보내며, 응답 불명확 시 본인 신청 GET으로 대조한다. 백업 로그가 새 확인 시각+30초를 포함할 때까지 30초 간격으로 최대 10분 기다린다. 기존 restore-point.json은 보존하고 새 계획의 복구 시점은 별도로 고정한다. 백업 반영만 기다린 경우 같은 명령 재실행 시 이미 확인한 표식은 재신청하지 않는다.

운영자 실행 시 현재 원본 State에서 필요한 ID·네트워크·AMI·번들 SHA·로그 그룹만 추출한다. 전체 State·시크릿 값은 출력하지 않는다. 원본과 분리된 `recovery/<tag>/terraform.tfstate`를 동일 암호화·잠금 S3 backend에 사용한다. 원본 lab State key와 동일하면 중단한다.

- 새 RDS 1대: 고정 시점 PITR, 별도 식별자, private·암호화·기존 SSL 파라미터 그룹. 임시 Single-AZ이며 원본 P4 Multi-AZ는 유지한다.
- 새 private EC2 1대: 동일 AMI·고정 앱 번들·기존 역할/SG, 복원 DB로 연결하고 캐시는 끈다. 새 DB와 EC2 등은 apply 이후 과금 대상이다.
- 기존 ALB에 복구용 8081 listener·target group·attachment와 기존 허용 IPv4 /32별 8081 ingress를 추가한다. 기존 80번 서비스는 유지한다. VPC·NAT·SG·서브넷·KMS는 재사용한다.
- SQL 감사는 복구 노드의 부팅 작업에서만 실행한다. verify-full TLS로 읽기 전용 트랜잭션에서 사용자/행사/신청 수·정원 카운터·중복/고아 행·표식을 확인하고, 기존 암호화 bootstrap 로그에 집계 JSON만 기록한다. 에이전트가 노드에 접속하는 작업은 없다.

생성 파일은 `.local/recovery/backend.hcl`, `inputs-recovery.tfvars.json`, `init-recovery.txt`, `recovery.tfplan`, `recovery-plan.txt`, `recovery-preparation.json`이다. 입력·State·plan 원문은 비공개 유지한다. 계획 로그/입력이 이미 있으면 덮어쓰지 않고 중단한다. 준비 중 실패한 경우 원본 파일을 보존하고 `--name recovery-retry`처럼 새 이름으로 준비한다. 이 명령에는 apply/destroy가 없다.

원본 초기 신청 668건에 준비 표식 2건을 더한 복구 예상치는 670건이다. 실제 판정은 저장된 행사별 기준선과 표식 ID로 진행하며 숫자를 고정해 성공으로 처리하지 않는다.

임시 복원 DB에만 삭제 보호·최종 Snapshot·추가 백업·Enhanced Monitoring/Performance Insights·RDS 로그 export를 생략한다. 기존 monitoring 역할은 원본 DB ARN만 신뢰하므로 수정하지 않는다. statement logging은 원본 파라미터의 비활성 정책을 유지하고 집계 SQL 감사로 대체한다. 이 제한적 Checkov 예외는 원본 DB의 백업 7일·암호화·관측 설정에 영향을 주지 않는다. 복구 환경은 증빙 확보 뒤 lab보다 먼저 삭제해야 공유 listener/SG 의존성이 남지 않는다.

**이 단계 캡처:** plan의 생성/변경/삭제 합계는 선택 사항이다. 실제 복원 후 SQL 집계·표식 포함/제외·앱 읽기/쓰기·RPO/RTO 결과를 캡처한다. 입력/State/plan 상세 원문은 캡처하지 않는다.

## 계획 검토 이후 단계

로컬 saved plan 검토는 7 added·0 changed·0 destroyed, 별도 RDS/EC2·8081 경로·개별 /32 유지·private/암호화·plan/입력/backend 해시 일치를 확인했다. 실제 AWS apply는 운영자가 다음 명령으로 실행한다.

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR
python scripts/recovery/run_recovery.py run --confirm-apply --confirm-marker-write
```

이 명령은 검토 기록과 saved plan·입력·backend 해시, 원본 계정/접속과 행사별 카운터를 확인한다. u02003으로 고정 시점 이후 표식 1건을 원본에 넣고 확인한 뒤 시뮬레이션 장애 t0를 저장한다. 원본을 삭제/중단하지 않는다. 검토한 saved plan을 한 번 apply하고, DB/EC2 생성 완료 시각·apply 로그/종료를 저장한다. 같은 run의 자동 재실행·apply 재시도는 차단한다.

apply 후 최대 10분간 RDS available·복구 대상 ALB healthy·부팅 SQL 감사 로그를 확인한다. 노드 접속·SSM·시크릿 값 조회는 하지 않는다. SQL의 cohort_users는 가상 일반 사용자 3,000명과 관리자 1명을 포함하는 3,001명을 기준으로 검증한다. 전체 사용자 수는 다른 기존 계정이 있을 수 있어 그 이상인지 검사한다. 행사 20개·신청 670행·카운터·중복/초과/고아 행 0과 앞선 두 표식 포함/이후 표식 제외를 확인한다.

자료가 정상일 때만 u02004로 복구 사이트에 신청 1건을 한 번 전송한다. 복구 사이트에서 신청과 정원 갱신을 확인하고, 원본에는 이 신청이 없는지 검사한다. 반대로 원본의 u02003 이후 표식은 복구 사이트에 없어야 한다. 양쪽 신청 합계는 각 671건이지만 업무 ID는 달라야 한다. 원본의 다른 행사·서비스 상태를 유지한다. 복구 사이트 HTML 200도 확인한다.

`.local/recovery/`에 incident.json·marker-after/marker-write intent와 확인 기록·recovery-apply.txt·apply-result.json·boot-observation-*.json·verification-*.json·backup-recovery-report.html을 저장한다. SQL 실패 시 후속 업무 쓰기 검사를 실행하지 않는다. 자료 검증 실패나 대기 시 원본 기록을 보존하며 자동 삭제·장애 재주입·plan 갱신은 없다.

apply 완료 뒤 로그 반영 대기나 인증 만료 등으로 검증만 중단됐다면 필요한 재로그인을 마친 뒤 다음 명령으로 검사한다. apply는 반복하지 않는다. 기존 intent가 있으면 신청을 다시 POST하지 않고 GET으로 대조하며, 아직 시작하지 않은 복구용 쓰기 검사만 명시적 flag로 허용한다.

```bash
python scripts/recovery/run_recovery.py verify --confirm-marker-write
```

Windows AWS CLI의 JSON 출력도 UTF-8로 고정한다. 공통 AWS 호출과 Terraform 자식 프로세스 환경에 `AWS_CLI_OUTPUT_ENCODING=UTF-8`을 적용했다. Python의 UTF-8 디코딩과 CLI의 Windows 기본 인코딩이 다르면 CloudWatch 로그에 비 ASCII 문자가 나타날 때 UnicodeDecodeError가 날 수 있다. 이 오류로 검증이 중단돼도 완료한 apply를 다시 실행하지 않는다. 필요하면 Git Bash에서 `export AWS_CLI_OUTPUT_ENCODING=UTF-8` 후 위 verify 명령만 실행한다.

각 재검증은 새 JSON을 저장하고 HTML은 최신 검증으로 갱신한다. 원래 JSON은 보존한다. 재검증이 늦어지면 RTO에는 그 수동 대기도 포함된다. 기능/정합성 통과와 RPO/RTO 목표 후보 통과는 구분한다. 목표를 초과하면 전체 판정 false·종료 코드 2로 보존하고, 실제 복구 자체의 성공까지 실패로 바꾸지는 않는다.

**실행 후 캡처:** apply의 `Apply complete!` 합계, HTML의 업무/정합성·RPO/RTO 결과와 시각, 출력된 8081 주소의 행사 목록/상세 화면을 확보한다. 필요 시 AWS 콘솔의 복구 DB available과 복구 target healthy도 확보한다. 기존 CloudWatch 실험 화면은 lab 삭제/재생성 전에 일괄 캡처한다.

표식이 백업 범위에 들어간 뒤 별도 Terraform recovery 환경의 DB·복구 전용 앱과 검증 도구를 준비한다. 원본을 유지하고 다른 식별자/접속으로 복구한다. plan 검토 후 apply, 실제 표식·사용자·행사·신청/정원·읽기/쓰기를 확인한다. 실제 복구 데이터와 선언한 장애 기준 시각으로 RPO를, 서비스 검증 완료까지의 실제 단계별 시간으로 RTO를 계산한다. 준비·사람의 조작·자원 기동 시간은 분리해 기록한다. 오래된 Snapshot과 최신 PITR의 차이를 숨기지 않는다.

RPO는 복원 DB에서 실제 확인된 최신 업무 표식과 선언한 장애 기준 시각으로 계산한다. plan 전에 고정한 복구 시점 이후 별도 표식을 원본에 기록하고 복구본에는 앞선 표식만 포함되는지도 검증한다. plan 준비를 마친 뒤 시작하는 사전 준비된 복구 절차이며, RTO에는 검토된 apply 직전 t0 이후 자원 기동·자료/앱 검증·사람의 지연을 포함한다. 준비 시간은 별도 표시한다. 오래된 시점 또는 긴 수동 대기로 목표를 넘으면 그대로 실패/한계로 기록한다. 실행기는 준비했으며 에이전트는 실제 실행하지 않았다.

후속 복원 완료·자료 검증·정량 결과를 확보하고, 기존 CloudWatch 증빙은 삭제/재생성 전에 일괄 캡처한다. 이 단계는 실제 복원 자원을 생성하거나 복구 성공을 판정하지 않는다.
