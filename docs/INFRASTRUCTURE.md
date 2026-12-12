# Terraform·배포 실행 안내

Terraform으로 AWS 서울 리전의 bootstrap·lab·recovery를 구축하고 P0~P4 실험을 완료했다. 실제 사양은 [아키텍처](ARCHITECTURE.md), 결과는 [검증 기록](VALIDATION.md), 제출 범위는 [제출 안내](SUBMISSION.md)를 따른다. 아래 명령은 재현 절차이며 실행 자체가 AWS 자원 변경 승인에 해당하지 않는다.

## 1. 디렉터리와 역할

| 경로 | 역할 |
| --- | --- |
| `infra/terraform/bootstrap` | State S3·로그 버킷·State/데이터 KMS·공유 ASG 서비스 역할. 자체 State는 로컬 보관 |
| `infra/terraform/environments/lab` | VPC·ALB·ASG·RDS·캐시·관측·배포 저장소, P0~P4를 같은 State에서 순차 전환 |
| `infra/terraform/environments/recovery` | 별도 State의 PITR 복원 DB·검증 EC2·ALB 8081 경로 |
| `infra/terraform/modules` | network·security·compute 등 재사용 모듈 |
| `config/compose/aws.yml`, `config/nginx/aws.conf` | AWS용 프론트·백엔드 컨테이너와 같은 출처 API 프록시 |
| `scripts/deploy` | digest 고정 번들·런타임 설정·DB 전용 계정 초기화·기동·Smoke |
| `scripts/infra`, `scripts/load`, `scripts/recovery` | 정적 검사·프로필 plan·부하/장애·복구 실행기 |

공유 State 저장소·암호화 키를 lab과 분리해 실험 스택 변경이 State와 보존 Snapshot의 복호화 수단을 함께 지우지 않도록 했다. bootstrap·lab은 순서가 있는 별도 스택이며 각각 init/plan/apply 대상이다.

## 2. 로컬 인증과 입력

AWS CLI 임시 로그인과 `event-lab` 프로필을 사용한다. 프로필은 사용자 홈의 AWS 설정에서 관리하며 프로젝트 `.env`에 AWS 키를 넣지 않는다. 로그인 캐시는 터미널 간 공유되지만 `AWS_PROFILE` 같은 환경 변수는 새 터미널에서 다시 지정한다.

```bash
cd /c/dev/32204459
aws login --profile event-lab-login
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR
```

실제 입력과 backend 설정은 `.local/`에 보관한다. 저장소에는 `.tfvars.example`·`backend.hcl.example`과 provider lockfile만 제공한다. State·plan에는 민감값이 포함될 수 있으므로 출력·공개·CI artifact 저장을 하지 않는다.

## 3. 구축·배포 순서

1. bootstrap plan을 검토·적용하고 State S3·KMS 출력을 lab backend/입력에 연결한다. 공유 ASG 역할이 존재하면 중복 생성 대신 검토 후 import한다.
2. lab 준비 모드(`provision_only=true`)로 SSM 노드 1대와 DB·네트워크를 생성한다. 앱과 ELB 건강 상태 기반 교체는 사용하지 않는다.
3. 운영자가 Secrets Manager 앱 시크릿, RDS 전용 `event_app` 계정, 공개 GHCR 이미지 두 개와 S3 배포 번들을 준비한다.
4. 앱 모드 override(`provision_only=false`)를 마지막 입력으로 추가해 plan·검토·apply한다. Launch Template/ASG refresh로 앱 노드가 교체된다.
5. ALB와 API·웹 Smoke, 데이터 준비 후 P0~P4 프로필을 순차 검증한다.

```bash
terraform -chdir=infra/terraform/bootstrap init
terraform -chdir=infra/terraform/bootstrap plan \
  -var-file=../../../.local/bootstrap.tfvars \
  -out=../../../.local/bootstrap.tfplan
# 검토한 saved plan만 적용
terraform -chdir=infra/terraform/bootstrap apply ../../../.local/bootstrap.tfplan

terraform -chdir=infra/terraform/environments/lab init \
  -backend-config=../../../../.local/lab.backend.hcl
terraform -chdir=infra/terraform/environments/lab plan \
  -var-file=../../../../.local/lab.tfvars \
  -var-file=../../../../.local/lab.deployment.tfvars \
  -var-file=../../../../.local/lab.app-mode.tfvars \
  -out=../../../../.local/lab-app.tfplan
```

새 계정에서 재현할 때는 예시 입력을 자신의 보호된 입력으로 작성한다. 앱 모드 plan은 DB 계정·시크릿·번들이 준비된 뒤 생성한다. 프로필 전환 plan 실행기는 현재 상태·입력·변경 범위를 검사하고 자동 apply하지 않는다. 코드나 입력이 달라지면 새 plan을 만들어 다시 검토한다.

앱 서브넷 출력은 NAT·라우팅·S3 Endpoint 준비를, 앱 SG·프로필 출력은 송신 규칙·IAM 정책 연결을 기다리도록 했다. artifact/audit의 SSE-C 차단과 `rds.force_ssl=1`의 기존 `pending-reboot` 적용 방식을 명시해 앱 전환 때 불필요한 설정 차이를 제거했다.

## 4. 시크릿·DB·이미지

앱 시크릿 키는 `DB_USERNAME`, `DB_PASSWORD`, `JWT_SECRET_BASE64`, `REDIS_PASSWORD`다. 운영자가 Secrets Manager에 값을 준비하고 Terraform은 ARN을 참조한다. DB 사용자명은 전용 `event_app`, JWT 키는 32바이트 이상 난수의 Base64, DB 비밀번호는 16자 이상, 캐시 AUTH는 16~128자 조건을 검사한다.

RDS master 비밀번호는 AWS가 관리하며 앱 역할은 master 시크릿을 읽지 못한다. 운영자는 SSM 포트 전달과 `psql`을 사용해 전용 계정·schema 권한을 초기화했다. `PGHOST`에는 실제 RDS 이름, `PGHOSTADDR`에는 터널 주소를 사용해 `verify-full` 검증을 유지한다. 비밀번호는 인자·로그에 출력하지 않는다. prod 자동 seed는 비활성화하고 가상 데이터는 [별도 준비 도구](TEST_DATA.md)로 생성했다.

이미지는 x86_64의 공개 GHCR 저장소에서 익명 pull하며 SHA-256 digest로 고정한다. `build_release.py`는 Compose·Nginx·기동 스크립트·이미지 참조를 묶고 Git SHA·번들 SHA-256을 기록한다. 실행 이미지를 번들 안에 넣는 방식은 아니다. EC2 역할로 비공개 S3 번들을 받고 해시 검증·안전한 해제 후 이미지를 내려받는다.

컨테이너 환경 파일은 `/run/event-platform/`의 root 전용 0600 파일이다. 컨테이너는 비루트·읽기 전용 파일 시스템·권한 축소로 실행한다. 운영자 AWS 키를 EC2에 복사하지 않는다. Provider 6.25.0의 캐시 AUTH 인자는 write-only가 아니므로 암호화 State/saved plan 접근도 제한한다.

## 5. 실제 실험 운영

HTTP ALB는 운영자 두 공인 IPv4 /32만 허용한다. 장소 이동 시 [접근 변경 도구](ACCESS.md)로 허용 목록을 갱신한다. 공개 인터넷 전체 허용이나 실험용 인증 우회 경로는 사용하지 않는다.

P3/P4는 대상당 분당 요청 3,000건으로 2~4대를 조절한다. desired capacity는 Terraform `ignore_changes`로 자동 확장 값을 덮어쓰지 않게 했다. 비교 실행기는 기본 2대·캐시·DB·데이터 상태를 확인한다. 각 부하·장애 명령과 결과는 [검증 문서](VALIDATION.md)에 연결한다.

## 6. 정적 검사와 CI

```powershell
.local/tools/infra-venv/Scripts/python.exe scripts/infra/check_static.py
.local/tools/infra-venv/Scripts/python.exe -m unittest discover -s tests/infra -v
./scripts/infra/Check-Infra.ps1 -PythonPath .local/tools/infra-venv/Scripts/python.exe -ShellCheckPath .local/tools/shellcheck/shellcheck.exe
```

로컬/CI의 provider 검사는 backend를 비활성화하고 정적 전용 `TF_DATA_DIR`를 사용한다. bootstrap/lab/recovery의 fmt·validate, 실행기 회귀 검사 135개, Compose config·ShellCheck·Actions 검사 기록을 보존했다. Checkov 최종 결과는 [255 통과·0 실패·41개 자원별 예외](../evidence/report/2026-12-13-checkov.txt)다. [PR CI](CI.md)는 AWS 인증·실제 plan/apply 없이 정적 검사만 자동화한다.

| 보안 예외 | 이유와 범위 |
| --- | --- |
| 로그 버킷 자기 로깅·ALB 로그 SSE-S3 | 순환 로깅 방지와 로그 수신 제약. State/artifact는 별도 로그·KMS |
| 단일 리전 S3·14일 CloudWatch 보관 | 교차 리전 DR·1년 상시 보관은 과제 범위에서 제외 |
| P0~P3 DB·P2/P3 캐시 단일 노드 | 비교 기준이며 P4에서 이중화 |
| DB Performance Insights | Enhanced Monitoring·CloudWatch를 사용하고 PI는 비활성화 |
| HTTP·WAF·내부 HTTP | 가상 자료·운영자 IP 제한 실험. 인터넷/내부 전 구간 TLS와 WAF는 적용하지 않음 |
| 교차 모듈 SG·Flow Log 분석 | 도구 해석 한계를 자원 연결 계약 검사로 보완 |

정적 분석 예외는 남는 제약이며 검사 통과를 보안 위험 0으로 해석하지 않는다. 상세 정책 ID·사유는 해당 Terraform 자원 주석에 있다.

## 7. 관측·정리

CloudWatch에 ALB 요청/5xx/정상 대상, 앱/DB CPU·DB 연결·메모리·캐시 노드 hit/miss·복제 지연을 구성했다. Docker awslogs·기동 로그·VPC Flow Log와 경보를 사용하고 외부 알림 수신처는 연결하지 않았다. 앱 Actuator 메트릭은 ADMIN 경로로 제공하며 앱 적중률을 CloudWatch 노드 지표로 대체하지 않는다.

정리 순서는 증빙·데이터 보관 → recovery/lab 삭제 계획 검토 → 삭제 보호·Snapshot 보존 범위 확인 → 운영자 destroy → 잔여 S3 객체/버전·백업·EBS·IP·로그 확인이다. 이 절차는 실행 방법이며 최종 삭제 완료 기록을 대신하지 않는다.

S3 `force_destroy=false`, bootstrap 공유 자원 `prevent_destroy`로 자동 삭제를 막는다. 보존 State·Snapshot이 필요한 동안 KMS 키를 지우지 않는다. 같은 코드·고정 이미지로 인프라를 생성해도 새 DB의 앱 계정·업무 데이터는 별도 초기화/복원이 필요하다.
