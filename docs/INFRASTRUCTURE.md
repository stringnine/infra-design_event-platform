# Terraform·AWS 배포 기반

관련 이슈: [#7](https://github.com/stringnine/infra-design_event-platform/issues/7). 설계: [ARCHITECTURE.md](ARCHITECTURE.md), 실험: [VALIDATION.md](VALIDATION.md).

현재는 코드·정적 검사 단계다. AWS 자원·실제 인증·State·시크릿·plan에 접근하지 않았고 실제 plan/apply/destroy·이미지 게시·배포·AWS 실험은 수행하지 않았다.
아래 AWS 명령은 이후 사용자가 실제 입력·예산·변경 계획을 확인한 뒤 실행하는 절차다.

## 1. 코드 구성과 버전

| 위치 | 책임 |
| --- | --- |
| [bootstrap](../infra/terraform/bootstrap/main.tf) | State S3·접근 로그, State·데이터 KMS 키, ASG 서비스 연결 역할의 별도 수명 관리 |
| [lab](../infra/terraform/environments/lab/main.tf) | 단일 실험 스택과 P0~P4 전환, 입력·출력·비공개 배포 번들 버킷 |
| [modules](../infra/terraform/modules/) | network·security·compute·database·cache·observability |
| [AWS Compose](../config/compose/aws.yml) | EC2별 frontend·backend 두 컨테이너. DB·캐시는 관리형 서비스 |
| [AWS Nginx](../config/nginx/aws.conf) | SPA·동일 출처 API·백엔드 liveness·프록시 헤더·컨테이너 DNS 갱신 |
| [deploy scripts](../scripts/deploy/) | 고정 이미지의 번들 생성, 런타임 설정, 운영자 DB 초기화, 기동·Smoke |
| [정적 검사](../scripts/infra/Check-Infra.ps1) | AWS 연결 없는 Terraform·보안·배포 설정 검사 |

Terraform 1.17.2, AWS Provider 6.25.0, Checkov 3.4.14, ShellCheck 0.12.0, Compose 2.40.3을 고정했다.
AWS Provider는 공식 2025-12-04 릴리스이며 latest 자동 선택을 사용하지 않는다. 두 실행 루트의 `.terraform.lock.hcl`을 추적한다.
Lock 파일을 갱신할 때는 Windows 개발 환경과 Linux CI의 검증값을 함께 등록한다. CI의 `-lockfile=readonly`는 유지한다.

```powershell
terraform '-chdir=infra/terraform/bootstrap' providers lock -platform=windows_amd64 -platform=linux_amd64
terraform '-chdir=infra/terraform/environments/lab' providers lock -platform=windows_amd64 -platform=linux_amd64
```

위 명령은 공식 Registry의 Provider 패키지·서명을 확인하는 작업이며 AWS 계정 인증·자원 조회가 필요하지 않다.
갱신 뒤에는 각 OS에서 별도 `TF_DATA_DIR`로 `init -backend=false -lockfile=readonly`와 `validate`를 확인한다.
EC2는 검토·고정한 AL2023 x86_64 AMI와 그 AMI의 repository snapshot을 사용한다. t3.small·DB·캐시 사양은 후보이며 서울 지원·비용은 실제 plan 전에 확인한다.

## 2. AWS 인증은 언제 필요한가

| 작업 | AWS 인증 |
| --- | --- |
| 코드·문서 작성, fmt, init -backend=false, validate, Checkov | 불필요. Registry·PyPI 등의 도구 다운로드 인터넷만 필요 |
| bootstrap의 실제 plan과 apply | 필요. 계정·권한·비용·plan 검토 후 실행 |
| 실제 S3 backend init·State 읽기·잠금 | 필요. bootstrap 완료 후 실행 |
| lab plan/apply/destroy, 시크릿 준비, SSM·배포·실험 | 필요. 각 작업에 맞는 최소 권한 사용 |
| GHCR 이미지 게시 | GitHub 인증이 별도로 필요. AWS 키와 무관 |

권장 로컬 인증 경로는 조직에서 제공하는 IAM Identity Center/임시 자격 증명과 AWS CLI profile이다.
사용자는 로컬에서 로그인하고 `AWS_PROFILE`을 선택한다. 계정 ID는 식별자이고 access key·secret key·session token은 인증 정보다.
실제 키·토큰·인증 파일을 채팅·저장소·Terraform 입력 예시에 복사하지 않는다.
EC2는 Instance Role로 앱 시크릿·번들·로그에만 접근하며 사용자의 로컬 AWS 키를 주입하지 않는다.

## 3. 프로필과 초기 준비 모드

`profile`은 같은 lab State에 P0~P4 중 하나를 적용한다. 별도 환경 다섯 개를 동시에 생성하는 방식이 아니다.
기본 자원은 VPC 1개·AZ 2개·서브넷 6개·ALB 1개이며 NAT·캐시·DB 이중화·앱 대수는 [설계 프로필](ARCHITECTURE.md#8-실험-프로필)을 따른다.

`provision_only=true`는 **SSM 준비 노드 1대·EC2 상태 검사·앱 미기동·자동 확장 비활성** 모드다.
Private DB의 운영자 초기화를 위해 SSM 터널 경로가 필요하므로 ASG를 0대로 두지 않는다.
백엔드 liveness 대상은 아직 비정상이며 정상 대상 부족 알림 동작은 비활성화한다. 준비 노드도 EC2 비용이 발생한다.
준비 완료 뒤 `provision_only=false`로 바꾸면 Launch Template 교체·ASG refresh를 통해 프로필의 앱 대수·ELB 검사로 전환한다.
실험 중에 준비 모드를 켜서 정지시키는 용도로 사용하지 않는다.

EC2 최초 기동은 서브넷·인스턴스 프로필의 존재 외에도 외부 통신 경로와 권한 준비에 의존한다.
`network.app_subnet_ids` 출력은 인터넷·NAT 경로, 서브넷 라우팅 연결, S3 Gateway Endpoint가 준비된 뒤 소비하도록 연결한다.
`security.app_security_group_id` 출력은 HTTPS 송신 규칙을, `security.instance_profile_name` 출력은 앱 런타임 정책과 SSM 정책 연결을 기다린다.
이 출력들을 사용하는 Launch Template·ASG가 준비 완료 순서를 따르며, 전체 모듈에 대한 광범위한 `depends_on`은 추가하지 않는다.
이는 Terraform 생성 순서 보장이다. 패키지 설치·IAM 권한 전파·SSM 등록·앱 정상 기동은 실제 적용 뒤 별도로 확인한다.

ASG의 desired capacity는 자동 확장 중 Terraform이 덮어쓰지 않도록 ignore_changes 처리했다.
프로필 변경은 min/max를 변경하며 범위 안의 현재 desired는 유지한다. P3/P4 반복 비교 전에 기본 2대로 되돌릴 때는 승인된 운영 명령으로 desired를 명시적으로 조정하고 기록한다.
요청량 확장의 목표값은 **대상당 분당 요청 수**이며 RPS가 아니다. 기본 CPU 60%와 요청 목표 300/분은 측정 후 검토할 초안이다.

## 4. 로컬 정적 검사

Windows PowerShell 예시:

```powershell
python -m venv .local/tools/infra-venv
.local/tools/infra-venv/Scripts/python.exe -m pip install -r scripts/infra/requirements.txt
./scripts/infra/Check-Infra.ps1 -PythonPath .local/tools/infra-venv/Scripts/python.exe -ShellCheckPath .local/tools/shellcheck/shellcheck.exe
.local/tools/infra-venv/Scripts/python.exe scripts/infra/check_compose.py
```

ShellCheck 0.12.0은 공식 Windows ZIP을 `.local/`에 풀어 준비한다. Linux CI는 [Install-Tools.sh](../scripts/infra/Install-Tools.sh)의 공식 SHA-256 확인 후 설치한다.
Checkov는 Windows에서 Python UTF-8 모드로 실행하며 `.cmd` 파일 연결 대신 가상환경 Python으로 설치된 checkov 스크립트를 실행한다.
정적 검사용 `TF_DATA_DIR`는 `.local/terraform-static/`에 분리해 향후 실제 S3 backend 설정과 섞이지 않게 한다.
Provider 설치는 고정 Lock File을 재사용하고 backend를 비활성화한다. 이 절차에는 AWS login·plan·apply가 없다.
Compose 검사는 가상 파일로 `docker compose config --quiet`만 실행하며 컨테이너를 기동하거나 이미지를 받지 않는다.

main 대상 [Infrastructure CI](../.github/workflows/infra-ci.yml)는 fmt·backend 비활성 init/validate·배포 계약·ShellCheck·Compose·Checkov를 실행한다.
AWS 자격 증명·OIDC·plan/apply/destroy와 이미지 게시 단계는 없다. 실제 원격 CI 실행 결과는 PR에서만 확인하며 별도 요청 없이 기다리지 않는다.

## 5. 실제 적용 전 준비·검토

1. AWS 로컬 로그인·권한·대상 계정과 최신 크레딧·지출 상한·실험 유지 시간 확인.
2. AZ·AMI(AL2023 x86_64)·PostgreSQL 17 patch·DB/Valkey 사양·엔진 지원·계정 한도 확인.
3. HTTPS를 사용할 경우 서울 ACM 인증서·일치하는 도메인·DNS 레코드 준비. Terraform은 인증서나 DNS를 자동 발급하지 않는다.
4. 가상 자료에 한한 HTTP 시연은 `allow_http_demo=true`, 인증서·도메인 null, 운영자 IP /32 등 제한된 CIDR을 명시. Secure 쿠키가 비활성화되는 제한 기록.
5. 이미지 두 개를 x86_64로 빌드·검사·GHCR 게시하고 digest 확보. 현재 EC2는 **공개 GHCR 이미지의 익명 pull**을 기준으로 하며 비공개 레지스트리 인증은 별도 설계 필요.
6. 실제 입력·backend 설정·plan은 `.local/` 아래에 보관. `.tfvars.example`은 예시이며 계정 ID·AMI·ARN·해시의 placeholder를 그대로 적용하지 않는다.

GitHub·AWS 인증이 준비돼도 이 구현 요청 자체가 실제 자원 생성·유료 호출 승인을 뜻하지 않는다.

## 6. State bootstrap과 실험 스택 준비

bootstrap은 처음에는 로컬 State를 사용한다. 실행 전 `TF_DATA_DIR`를 정적 검사 경로에서 해제하고, bootstrap State 파일 자체도 중요 자료로 안전하게 보관한다.
bootstrap 예시 입력을 `.local/bootstrap.tfvars`로 복사·수정한 뒤 사용자가 검토한 plan만 적용한다.
실행 전 account-shared `AWSServiceRoleForAutoScaling`이 이미 존재하는지 확인한다. 존재하면 bootstrap 자원으로 승인된 import를 먼저 수행하고 중복 생성하지 않는다.
기존 공유 역할은 삭제 대상으로 간주하지 않는다.

```powershell
terraform '-chdir=infra/terraform/bootstrap' init
terraform '-chdir=infra/terraform/bootstrap' plan -var-file=../../../.local/bootstrap.tfvars -out=../../../.local/bootstrap.tfplan
# plan 검토·별도 승인 이후에만 실행
terraform '-chdir=infra/terraform/bootstrap' apply ../../../.local/bootstrap.tfplan
```

bootstrap 출력의 버킷·State CMK를 `backend.hcl.example`의 복사본 `.local/lab.backend.hcl`에 반영한다.
데이터 CMK·ASG 서비스 역할 ARN은 `.local/lab.tfvars`에 반영한다. bootstrap `name`은 lab `name`과 같아야 한다.
State와 데이터 CMK를 분리하고 둘 다 bootstrap에서 보존해 lab 재생성이나 최종 DB Snapshot이 사용하는 키를 함께 삭제하지 않는다.

```powershell
terraform '-chdir=infra/terraform/environments/lab' init -backend-config=../../../../.local/lab.backend.hcl
terraform '-chdir=infra/terraform/environments/lab' plan -var-file=../../../../.local/lab.tfvars -var-file=../../../../.local/lab.deployment.tfvars -out=../../../../.local/lab.tfplan
# 사용자 검토·승인 후에만 해당 plan apply
terraform '-chdir=infra/terraform/environments/lab' apply ../../../../.local/lab.tfplan
```

S3 backend의 State·`.tflock` 경로에 필요한 ListBucket/GetObject/PutObject와 잠금 파일 DeleteObject, State CMK 권한을 운영자에게 제한적으로 부여한다.
권한을 통과시키려고 AdministratorAccess를 앱 역할에 붙이지 않는다.
실제 State·plan JSON을 출력·커밋·CI artifact로 올리지 않는다. `sensitive` 표시 자체가 State에서 비밀값을 없애지는 않는다.

위 plan 예시는 기본 사양·접근 제한을 `.local/lab.tfvars`, 시크릿 ARN·번들 키·SHA-256을 `.local/lab.deployment.tfvars`에 분리한 로컬 준비 흐름이다.
기동 순서 등 코드를 수정하면 기존 saved plan을 적용하지 않고, 두 입력 파일로 새 이름의 plan을 생성해 다시 검토한다.

DB 초기화·번들 업로드를 마친 뒤 앱 모드 전환은 `provision_only=false`만 담은 `.local/lab.app-mode.tfvars`를 마지막 `-var-file`로 추가해 plan을 생성한다.
기본 준비 입력을 보존하는 override 방식이므로 이후 앱 모드 plan에도 이 파일을 함께 사용한다. 적용 전에 기존 데이터 자원의 생성·교체·삭제와 앱 전환 외의 설정 변경을 검토한다.
lab의 artifact·audit 버킷은 `blocked_encryption_types=["SSE-C"]`를 명시해 AWS가 적용한 고객 제공 키 암호화 차단을 유지한다. artifact는 기존 SSE-KMS·Bucket Key 활성화, audit는 ALB 로그용 SSE-S3·Bucket Key 비활성화를 유지한다.
`rds.force_ssl=1`은 기존 `apply_method=pending-reboot`를 명시해 앱 전환 시 적용 방식만 바뀌는 차이를 방지한다. 이 설정 명시만으로 DB 재부팅 명령을 실행하지 않는다.

## 7. 앱 시크릿·DB 초기화

앱 시크릿은 운영자가 별도 승인된 절차로 Secrets Manager에 준비한다. Terraform은 값이 아닌 **기존 시크릿 ARN**만 참조한다.
JSON 키는 다음과 같으며 실제 값은 이 문서나 예시 파일에 쓰지 않는다.

| 키 | 조건 |
| --- | --- |
| DB_USERNAME | 전용 역할 `event_app`. RDS master 계정 사용 금지 |
| DB_PASSWORD | 16자 이상·줄바꿈 없음 |
| JWT_SECRET_BASE64 | 안전한 난수 32바이트 이상의 Base64. 모든 앱 노드가 공유 |
| REDIS_PASSWORD | P2~P4의 16~128자 AUTH 토큰. Terraform 입력과 일치 |

RDS master 비밀번호는 RDS가 생성·관리한다. 앱 Instance Role에는 master 시크릿 조회 권한이 없다.
운영자는 로컬 IAM 권한으로 master·앱 시크릿을 조회하고, SSM 준비 노드를 경유한 DB 터널 또는 승인된 VPC 접속 환경에서 초기화한다.
SSM 세션에는 문서 `AWS-StartPortForwardingSessionToRemoteHost`, RDS host·5432·로컬 15432 등의 파라미터를 사용한다.
로컬에는 AWS CLI·Session Manager Plugin·psql 17·공식 RDS CA 파일이 필요하다.

```powershell
# SSM 터널이 이미 열린 상태의 운영자 로컬 실행 예시. 실제 ARN·호스트는 보호된 입력으로 전달.
python scripts/deploy/initialize_database.py --db-host <RDS-host> --master-secret-arn <master-ARN> --app-secret-arn <app-ARN> --ca-file <local-RDS-CA-file> --hostaddr 127.0.0.1 --port 15432 --confirm-initialize
```

연결 시 `PGHOST`는 실제 RDS 이름으로 유지하고 `PGHOSTADDR`만 터널 주소로 지정해 `verify-full` 검증을 유지한다.
초기화 스크립트는 비밀번호를 인자·stdout에 쓰지 않고 전용 역할·public schema의 CREATE/USAGE만 준비한다. 앱 Flyway가 그 역할로 테이블을 생성한다.
RDS의 관리자 역할은 PostgreSQL SUPERUSER가 아니므로 `ALTER ROLE`로 SUPERUSER·REPLICATION 속성을 변경하지 않는다.
새 역할은 안전한 기본 속성으로 생성하고 기존 역할의 SUPERUSER·CREATEDB·CREATEROLE·REPLICATION·BYPASSRLS 속성을 검사한다. 높은 권한이 있으면 트랜잭션을 중단하며, 정상 역할에 대해서만 로그인·비밀번호·필요한 접근 권한을 설정한다.
실패 시 `DB_INIT_ERROR`에 초기화 단계·고정된 오류 종류·SQLSTATE만 표시한다. DB가 반환한 원문·SQL·비밀번호·호스트명은 출력하지 않는다.
DB Statement logging은 비밀번호·요청 내용을 남기지 않도록 설정한다. 운영자 단말·psql 환경·RDS 로깅 정책도 실제 적용 전에 검토한다.
prod seed는 항상 비활성화한다. 시연용 관리자는 가상 사용자 가입 후 운영자가 해당 계정만 검토·승격하는 별도 자료 준비 절차로 만든다.
앱 모드 기동·웹/DB Smoke 확인 뒤의 사용자 3,000명·관리자 1명·행사 20개 준비는 [배포 환경 가상 데이터 절차](TEST_DATA.md)를 따른다.
로컬 스크립트가 SSM 터널의 RDS와 배포된 API에 반영하며, 앱 자동 seed·이미지·Terraform 설정은 변경하지 않는다.

고정 AWS Provider 6.25.0의 Valkey AUTH 인자는 write-only가 아니므로 **cache_auth_token은 암호화된 Terraform State·saved plan에도 포함될 수 있다**.
P2~P4 plan 시 `TF_VAR_cache_auth_token` 같은 보호된 입력으로 전달하고, 공유·출력 없이 세션 종료 시 해제한다. 앱 시크릿과 같은 값을 사용하며 회전은 별도 작업으로 다룬다.

## 8. 배포 번들·앱 기동·업데이트

검토·커밋된 소스와 고정 이미지 digest로만 번들을 만든다. 이 스크립트는 이미지 빌드·게시·S3 업로드를 자동 실행하지 않는다.

```powershell
python scripts/deploy/build_release.py --backend-image ghcr.io/<owner>/<backend>@sha256:<64-hex> --frontend-image ghcr.io/<owner>/<frontend>@sha256:<64-hex>
```

출력은 `.local/releases/<Git-SHA>/bundle.tar.gz`, S3 key와 SHA-256이다. 번들에는 allowlist의 설정·스크립트 네 개와 비민감 release.json만 포함한다.
운영자가 검토 후 비공개 artifact 버킷에 KMS 암호화로 업로드하고 `.local/lab.tfvars`의 bundle_key·bundle_sha256을 갱신한다.
같은 key의 객체를 덮어쓰지 않는다. 같은 Git SHA를 다른 이미지 digest로 재게시하지 않는다.
DB 준비와 업로드 뒤 `provision_only=false`의 새 plan을 검토·적용한다.

EC2 기동은 Docker·SSM·CloudWatch Agent 준비 → 번들 SHA 검증·안전한 경로 해제 → RDS CA 준비 → 시크릿 조회 → Compose pull/up → backend liveness 순서다.
앱 환경 파일은 `/run/event-platform/`의 root 전용 0600 파일이며 Compose raw env_file로 `$`·따옴표를 보존한다.
컨테이너는 비루트·읽기 전용 파일 시스템·권한 축소로 실행한다. 호스트 root/Docker 관리자는 컨테이너 환경을 볼 수 있으므로 EC2 접근 권한·EBS 암호화도 함께 유지해야 한다.
이미지는 변경 가능한 latest 태그를 받지 않는다. 앱 교체 시 Docker DNS를 재조회하도록 Nginx upstream을 구성했다.

ALB는 `/healthz/alb`로 **Nginx와 backend liveness**를 확인한다. `/healthz` 자체 응답만으로 정상 판정하지 않는다.
DB·캐시 공유 장애를 이유로 모든 EC2를 교체하지 않도록 ALB liveness에는 데이터 의존성을 넣지 않는다. 실제 DB 경로는 별도 Smoke로 확인한다.

```bash
bash scripts/deploy/Smoke-Service.sh https://events.example.com
```

새 릴리스도 두 이미지 digest·새 번들·Launch Template 변경을 기준으로 전체 ASG refresh한다. 단일 노드 Deploy-App.sh 수동 실행만으로 전체 노드 배포를 완료 처리하지 않는다.
문제 시 검증된 이전 번들·해시로 plan을 검토해 복귀한다. refresh·자동 rollback·종료 대기·새 노드의 버전 일치는 실제 AWS에서 아직 검증하지 않았다.

## 9. 관측·정적 보안 예외

ALB·ASG CPU·RDS 연결/CPU·Valkey CacheHits/Misses/복제 지연·호스트 메모리 대시보드와 ALB 5xx·정상 대상 부족·DB CPU 경보를 준비했다.
앱 컨테이너 로그는 Docker awslogs, 초기화 로그·메모리는 CloudWatch Agent, VPC 흐름 로그는 별도 역할로 전송한다.
알림 ARN 목록이 비어 있으면 경보 상태·대시보드만 생성되며 외부 알림 발송은 구성되지 않는다.
Valkey 노드 hit/miss는 애플리케이션의 캐시 hit/(hit+miss)와 다른 지표다. 보호된 Actuator 앱 메트릭의 실험 수집·CloudWatch 내보내기는 추가 연결이 필요하며 AWS 노드 지표로 대체해 목표 달성을 주장하지 않는다.

Checkov는 전체 Terraform 정책을 실행하며 전역 체크 해제·soft-fail을 사용하지 않는다. 아래 예외만 해당 자원에 사유를 명시한다.

| 정책 | 범위·근거·남는 제한 |
| --- | --- |
| CKV_AWS_18 | 로그 수신 버킷의 자기 로깅 제외. State·artifact 버킷은 로그 버킷으로 전송 |
| CKV_AWS_145 | ALB/S3 access log 수신 버킷만 SSE-S3. State·artifact·DB·EBS는 KMS |
| CKV_AWS_144 | 단일 서울 리전 과제, S3 교차 리전 DR은 미구현. 버전 관리는 활성화 |
| CKV2_AWS_62 | S3 객체 이벤트 소비자 없음. 버전 관리·접근 로그·명시적 배포 사용 |
| CKV_AWS_338 | 과제 로그 14일 보관, 1년 상시 보관은 범위 밖. 증빙 별도 정제·보존 |
| CKV_AWS_157 / CKV2_AWS_50 | P0~P3 DB·P2/P3 캐시의 단일 노드 기준 실험. P4에서 이중화 |
| CKV_AWS_353 | DB Performance Insights 사양·지원·비용 미확정. Enhanced Monitoring·CloudWatch 사용 |
| CKV2_AWS_28 | WAF는 미구현, 상용화 강화 대상으로 보존 |
| CKV_AWS_2 / CKV_AWS_260 | 기본 80은 HTTPS 리다이렉트. HTTP 시연은 명시적 opt-in·IP 제한·가상 자료 조건 |
| CKV_AWS_378 | ALB→EC2는 private HTTP. 인터넷 HTTPS와 내부 전 구간 TLS를 구분, 내부 TLS는 미구현 |
| CKV2_AWS_5 / CKV2_AWS_11 | Checkov 교차 모듈 참조 분석 한계. SG 소비자·VPC Flow Log의 root 연결을 정적 검토, 실제 연결은 apply 후 확인 |

정적 통과는 위 예외와 잔존 위험을 없애지 않으며 AWS 배포·보안·성능 검증 완료를 의미하지 않는다.

## 10. 정리·재생성·한계

실험 증빙·필요한 데이터·복구 결과를 보관한 뒤 실제 destroy plan을 검토한다.
ALB·RDS 삭제 보호는 기본 true다. 삭제가 필요하면 별도 plan으로 해제하고 최종 Snapshot 식별자·보존 대상부터 확인한다.
S3 `force_destroy=false`이므로 객체·버전이 있는 버킷은 자동으로 비우지 않는다. artifact·로그·Snapshot·보존된 자동 백업의 삭제 범위는 별도 검토한다.
bootstrap의 State 버킷·로그 버킷·두 KMS 키·공유 ASG 서비스 역할은 prevent_destroy로 실험 스택과 분리해 보호한다.
이들은 lab destroy 후에도 남고 비용이 발생할 수 있다. 마지막 Snapshot·State를 더 이상 쓸 필요가 없는지 확인한 뒤 보호 해제·삭제 계획을 따로 검토한다.
공유 역할이 다른 스택에서 쓰이면 삭제하지 않는다. KMS 키를 삭제 대기 상태로 바꾸면 암호 작업이 불가능해지므로 보존 Snapshot의 키를 먼저 삭제하지 않는다.

동일 코드·고정 이미지·번들로 재생성하되 새 RDS에는 기존 앱 계정·업무 데이터가 자동 복원되지 않는다. DB 초기화·백업 복원을 별도로 수행한다.
자동 확장·장애 전환·DNS 갱신·SSM·IAM·TLS·RDS 준비·이미지 pull·앱 기동·부하·실제 비용은 이번 정적 검사 범위에서 미검증이다.
