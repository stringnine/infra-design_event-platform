# Terraform·AWS 배포 코드 정적 검증

- 이슈: [#7](https://github.com/stringnine/infra-design_event-platform/issues/7)
- 기준 main: `0763c3d`, 브랜치: `feat/7-aws-terraform-deployment`
- 범위: 코드·로컬 정적 검사. 실제 AWS API 조회·인증·plan/apply/destroy·이미지 게시·배포 미실행.

## 실행 결과

| 검사 | 실제 결과 |
| --- | --- |
| Terraform 1.17.2 fmt -check -recursive | 통과 |
| bootstrap init -backend=false -lockfile=readonly / validate | 통과. 정적 전용 TF_DATA_DIR 사용 |
| lab init -backend=false -lockfile=readonly / validate | 통과. AWS Provider 6.25.0 공식 스키마·Lock File 사용 |
| Python 배포 계약·HCL 검사 | Terraform 33개 파일, P0~P4, SG/Flow Log 연결·비공개 backend·raw env·헬스 체크 계약 통과 |
| 런타임 설정 테스트 | 7개 통과. 비밀번호 특수문자 보존·환경 변수 주입 차단·master DB 역할 거부·digest 필수·JDBC 호스트 검증·JWT 길이·캐시 설정 |
| ShellCheck 0.12.0 | 배포·Smoke·도구 설치 스크립트 및 가상 렌더 User Data 통과 |
| Git Bash 5.2.26 -n | 위 스크립트 3개와 가상 렌더 User Data 통과. 명령 실행 없음 |
| Docker Compose config --quiet | 가상 env·CA 파일로 통과. 컨테이너 기동·이미지 pull 없음 |
| actionlint 1.7.12 | 전체 워크플로 진단 0개. 원격 CI 실행 결과와 구분 |
| Checkov 3.4.14 | 232개 통과·실패 0·명시적 자원 예외 30·파싱 오류 0 |
| 공개 대상·시크릿 검사 | 변경 파일 70개·Markdown 9개·상대 링크 49개 확인. 변경 파일 Gitleaks 탐지 0건 |
| 제외·파일 형식 | 추적·미추적 파일 모두 공백 검사 통과. no-push/·State·실제 tfvars/backend 입력 제외, Provider Lock File 추적 가능 확인 |

대표 실행 명령:

```powershell
$env:TF_PLUGIN_CACHE_DIR = 'C:/dev/32204459/.local/terraform-plugin-cache'
./scripts/infra/Check-Infra.ps1 -PythonPath .local/tools/infra-venv/Scripts/python.exe -ShellCheckPath .local/tools/shellcheck/shellcheck.exe
.local/tools/infra-venv/Scripts/python.exe scripts/infra/check_compose.py
.local/tools/actionlint/actionlint.exe -shellcheck ''
```

Checkov는 정적 전체 정책을 실행하고 soft-fail·전역 skip-check를 사용하지 않았다.
30건의 자원 예외는 [정책별 사유·남는 제한](../../docs/INFRASTRUCTURE.md#9-관측정적-보안-예외)에 연결한다. 예외가 있는 통과를 위험 0건으로 해석하지 않는다.

## 발견·수정

- PowerShell에서 인용하지 않은 `-chdir` 인자가 분리돼 초기 도구 준비가 실패했다. 전체 인자를 인용하고 작업 디렉터리를 지정해 재검증했다.
- Windows 기본 cp949로 Checkov가 한국어 주석을 읽지 못했다. `PYTHONUTF8=1`로 고정했다.
- Checkov Windows `.cmd`가 시스템 Python을 참조했다. 가상환경 Python으로 설치 스크립트를 실행해 해결했다.
- 동일 `hcl2` namespace의 독립 패키지 충돌 가능성을 없애고 Checkov의 `bc-python-hcl2==0.4.5`만 고정했다. 객체 표현 차이를 정적 검사에서 처리했다.
- 초기 준비 ASG 0대 설정으로는 Private DB 초기화의 SSM 경로가 없었다. 앱 미기동·SSM 노드 1대·EC2 health 모드로 수정했다.
- ASG CMK EBS 사용에 필요한 서비스 역할·키 정책과 보존 Snapshot의 키 수명 관리를 보완했다. 공유 역할·데이터 CMK는 삭제 보호된 bootstrap으로 분리했다.
- 로컬 Git Bash의 제한 환경 실행은 출력 없이 실패했으며, 허용된 구문 검사 실행 환경에서 -n 검사를 다시 수행해 통과했다.

## 미실행·한계

- 실제 인증 정보·기존 State·saved plan·시크릿 값에 접근하지 않았다.
- 실제 AWS Provider 구성·가용 사양·IAM·KMS·SSM·TLS·SSM 터널·DB 초기화·CA·앱 기동·이미지 pull·로그 수신·ASG refresh는 미검증이다.
- 실제 이미지 digest와 검토된 clean commit이 아직 없으므로 배포 번들 생성·게시·S3 업로드는 실행하지 않았다.
- Docker Engine이 꺼져 있어 로컬 Nginx 컨테이너 `nginx -t`는 미실행이다. Nginx 경로·헤더·블록 정적 계약을 검사했으며 실행 파일의 구문·실동작 검사는 배포 전 필요하다.
- 앱 Actuator의 캐시 hit/miss 수집·CloudWatch 내보내기, k6·부하·장애·복구 실험과 실제 비용은 후속 작업이다.
- 최초 로컬 검증 당시 원격 CI는 미실행이었다. 이후 PR #8의 실패 원인과 Lock 수정 검증은 아래에 기록한다.

## PR #8 Provider Lock 수정 검증

- 실패 실행: [Infrastructure CI](https://github.com/stringnine/infra-design_event-platform/actions/runs/48594911630/job/149324723614?pr=8).
- 원인: Provider ZIP의 `zh:` 검증값은 있었지만 Windows의 `h1:`만 등록돼 Linux에서 readonly init 뒤 unpacked cache 검증이 실패했다. AWS 인증·리소스 실행 이전의 오류다.
- 수정: 공식 `terraform providers lock -platform=windows_amd64 -platform=linux_amd64`로 두 플랫폼의 서명된 패키지를 확인하고 동일 Provider 제약을 쓰는 bootstrap·lab Lock 파일에 Linux `h1:`을 추가했다.
- Provider 6.25.0·Terraform 1.17.2·CI의 `-lockfile=readonly` 설정은 유지했다.

| 검증 환경 | bootstrap | lab |
| --- | --- | --- |
| Windows amd64, Terraform 1.17.2 | 별도 TF_DATA_DIR의 backend 비활성·readonly init 및 validate 통과 | 동일 조건 통과 |
| 기존 Ubuntu WSL, Linux amd64 Terraform 1.17.2 | 새 Linux cache에서 공식 Provider 설치·readonly init 및 validate 통과 | Linux cache 재사용·별도 TF_DATA_DIR의 동일 조건 통과 |

Linux CLI는 공식 배포 파일의 SHA-256 확인 후 `.local/`에만 준비했다. Linux 검증 전후 두 Lock 파일의 해시 불변을 확인했다.
두 Lock 파일의 일치·두 플랫폼 h1 포함·Terraform fmt 검사를 확인했다. 실제 AWS 인증·API·plan/apply/destroy는 수행하지 않았다.
기존 PR 브랜치에 추가 커밋·푸시하며, 사용자 지시에 따라 이후 원격 CI 결과는 조회·대기하지 않는다.
