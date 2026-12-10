# AWS 인프라 아키텍처

관련 이슈: [#5](https://github.com/stringnine/infra-design_event-platform/issues/5). 작성 기준: 2026-12-09.

이 문서는 사용자와 합의한 목표 설계다. 현재 구현·검증된 것은 프론트·백엔드 MVP와 로컬 컨테이너 환경이다.
Terraform·AWS 실행 설정·정적 검사 코드는 [INFRASTRUCTURE.md](INFRASTRUCTURE.md)에 구현 상태를 기록한다.
AWS 자원, 실제 plan·이미지 게시·배포, AWS 성능·장애·복구 실험은 아직 실행하지 않았다.
아래 그림과 프로필을 현재 배포 상태 또는 성능 달성 증거로 사용하지 않는다.

- 요구사항·수치의 정의: [REQUIREMENTS.md](REQUIREMENTS.md)
- 실험 조건·판정·증빙: [VALIDATION.md](VALIDATION.md)
- 로컬 실행·현재 API: [BACKEND.md](BACKEND.md), [FRONTEND.md](FRONTEND.md), [API.md](API.md)

## 1. 설계 기준과 합의 범위

서비스는 신청 오픈 시점에 요청이 집중되는 대학 연합 행사 예약 플랫폼이다.
1순위는 성능·확장, 2순위는 가용성이다. 보안·비용을 기본 조건으로 두고 개선 효과와 추가 비용을 함께 비교한다.

| 구분 | 설계 결정 | 상태 |
| --- | --- | --- |
| 리전·네트워크 | 서울 ap-northeast-2, 2개 AZ, VPC 1개, 서브넷 6개 | 방향 합의 |
| 접속·컴퓨팅 | 인터넷용 ALB 1개, Private EC2, Launch Template·ASG | 방향 합의 |
| 앱 배치 | 각 EC2에 Nginx·React와 Spring Boot 컨테이너 각각 1개 | 방향 합의 |
| 데이터 | 공유 RDS PostgreSQL, 선택적 ElastiCache Valkey | 방향 합의 |
| 확장·이중화 | 기준 1대 → 앱 2대 → 자동 확장 2~4대, 최종 RDS·캐시 이중화 | 단계별 검증 방향 합의 |
| 외부 통신 | AZ별 Zonal NAT Gateway, 초기 실험은 1개 공유 허용 | 비용·가용성 차이 기록 |
| 운영·검증 | CloudWatch, Systems Manager, k6, S1 장애·S2 성장 | 방향 합의 |
| 구축 | Terraform, 로컬 plan 검토 후 사용자 apply·destroy | 실행 경계 합의 |
| 세부 값 | AZ 이름·사양·엔진 patch·계정·인증·도메인·비용 상한 | 배포 전 확인 |

## 2. 목표 구성도

다음은 최종 가용성 강화 프로필의 논리 구성이다. ALB는 두 Public Subnet에 걸친 하나의 관리형 자원이다.
RDS Primary·Standby와 캐시 Primary·Replica의 AZ 배치는 예시이며 장애 전환 뒤 역할이 바뀔 수 있다.
ASG는 두 Private App Subnet에 걸쳐 인스턴스를 배치한다.

![AWS 목표 아키텍처 — P4, 아직 배포되지 않음](images/campus%20link-architecture.png)

[초안 XML](images/aws-architecture-target.xml) · [그림 파일 안내](images/README.md)

AWS 아이콘 그림은 사용자가 최종 확정한 PNG다. 위 XML은 기존 초안이다. EC2 사양은 후보이며 CIDR·AZ 배치는 예시다.
다음 Mermaid는 같은 설계를 간단히 검토하기 위한 논리 구성도다.

```mermaid
flowchart TB
    client["사용자 브라우저 / k6"]
    registry["GHCR: 버전 고정 앱 이미지"]
    ops["Systems Manager / CloudWatch / Secrets"]
    subgraph vpc["AWS 서울 리전 VPC / 2개 AZ"]
        igw["Internet Gateway"]
        subgraph public["Public Subnet A + Public Subnet B"]
            alb["ALB 1개 / 두 AZ"]
            natA["NAT A / AZ A"]
            natB["NAT B / AZ B"]
        end
        subgraph apps["Private App Subnet A + B / ASG 기본 2대, 최대 4대"]
            appA["EC2 A / Nginx + React / Spring Boot"]
            appB["EC2 B / Nginx + React / Spring Boot"]
        end
        subgraph data["Private Data Subnet A + B"]
            dbA[("RDS Primary")]
            dbB[("RDS Standby")]
            cacheA[("Valkey Primary")]
            cacheB[("Valkey Replica")]
        end
        igw --> alb
        alb --> appA
        alb --> appB
        appA --> dbA
        appB --> dbA
        appA --> cacheA
        appB --> cacheA
        dbA -.->|"동기 복제"| dbB
        cacheA -.->|"복제"| cacheB
        appA -.->|"외부 통신"| natA
        appB -.->|"외부 통신"| natB
        natA -.-> igw
        natB -.-> igw
    end
    client --> igw
    igw -.-> registry
    igw -.-> ops
```

실선은 사용자 요청·앱 데이터 접근, 점선은 복제·외부 운영 통신이다.
모든 운영 통신이 인터넷을 거쳐야 한다는 의미는 아니다. VPC Endpoint를 도입하면 해당 AWS 서비스의 접근 경로를 별도로 변경한다.
Mermaid 렌더링을 지원하지 않는 Markdown·PDF 도구에는 위 PNG를 사용한다.
후속 REPORT.md에서도 같은 이미지 파일을 참조하고, PDF 변환 뒤 그림이 실제 포함됐는지 확인한다.

## 3. 서브넷과 라우팅

| 구역 | AZ A CIDR 예시 | AZ B CIDR 예시 | 배치·라우팅 |
| --- | --- | --- | --- |
| VPC | 10.0.0.0/16 | 같은 VPC | 기존 네트워크·VPN과 충돌 여부 확인 |
| Public | 10.0.1.0/24 | 10.0.2.0/24 | ALB, NAT. 기본 경로는 Internet Gateway |
| Private App | 10.0.11.0/24 | 10.0.12.0/24 | EC2. Public IP 없음. 외부 통신 기본 경로는 NAT |
| Private Data | 10.0.21.0/24 | 10.0.22.0/24 | RDS·캐시 Subnet Group. 인터넷 기본 경로 없음 |

CIDR은 설계 예시다. 실제 AZ 이름·지원 사양·계정의 네트워크 충돌은 적용 전에 확인한다.
Public Subnet이라는 이름 자체가 자원을 공개하지는 않는다. 라우팅·Public IP·보안 그룹을 함께 구성한다.
ALB는 서로 다른 AZ의 서브넷을 최소 2개 사용한다. [AWS ALB 서브넷 기준](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/application-load-balancers.html)

사용자 요청은 ALB에서 Private EC2로 전달된다. NAT는 이 유입 경로에 포함하지 않는다.
Private EC2가 GHCR 이미지, OS 패키지, AWS 운영 API에 접근할 때 별도의 외부 통신 경로가 필요하다.
초기에는 NAT 1개를 공유하고, 최종 프로필은 각 AZ의 NAT를 사용한다.
1개 공유 시 반대 AZ 전송 비용과 NAT가 위치한 AZ의 장애 영향을 기록한다.
[AWS NAT 가용성 기준](https://docs.aws.amazon.com/vpc/latest/userguide/nat-gateway-basics.html)

기존 ALB→EC2→RDS·캐시의 사설 통신은 NAT를 거치지 않는다.
NAT 장애는 신규 이미지 다운로드·인스턴스 준비·운영 통신을 막을 수 있으므로, 기존 요청 처리의 영향과 구분한다.
VPC Endpoint는 NAT의 대안·보완책이며, AWS 서비스별 지원과 AZ별 비용을 확인한 뒤 도입 여부를 정한다.

## 4. 접근 제어와 암호화

| 대상 | 허용할 인바운드 | 제한 |
| --- | --- | --- |
| ALB | 공개 웹 포트 80·443 중 실제 사용하는 리스너 | HTTPS 미구현 상태를 HTTPS로 표시하지 않음 |
| EC2 Nginx | ALB 보안 그룹 → 호스트 80 | 컨테이너 내부 8080으로 전달하는 배포 구성 예정 |
| Spring Boot | 같은 EC2의 Docker 내부 네트워크 8080 | 인터넷·ALB에서 직접 접근하는 포트 개방 없음 |
| RDS | 앱 보안 그룹 → 5432 | Publicly accessible 비활성화 |
| Valkey | 앱 보안 그룹 → 6379 | Private 배치, 지원 인증·TLS 구성 |
| SSH | 기본 허용 없음 | Systems Manager로 관리 |

HTTPS 공개 접속 방식을 배포 전에 선택한다. 개인 도메인·ACM을 이용한 ALB TLS 또는 별도 진입점 구성을 비교한다.
선택한 구조의 인증서·프록시 헤더·쿠키 Secure 설정·전송 구간 암호화를 실제로 확인한다.
ALB DNS의 HTTP만 사용하는 임시 실험은 가상 데이터로 제한하고 TLS 미적용 사실과 정적 분석 예외를 기록한다.
CloudFront를 선택할 경우 캐시 정책·쿠키/CSRF 전달·원본 보안까지 추가 설계하며 자동으로 적용됐다고 간주하지 않는다.

EC2에는 Instance Role을 사용하고 SSM·CloudWatch·필요한 시크릿 조회 권한만 부여한다.
앱은 RDS 관리자 계정과 분리한 DB 계정을 사용한다. DB·캐시 저장 및 전송 암호화 설정은 구현·접속 검사 대상으로 둔다.
CI/CD에서 AWS 접근이 필요하면 GitHub OIDC를 사용하고, 저장소·브랜치·역할 범위를 제한한다.
실제 키·쿠키·JWT·DB 비밀번호는 문서·로그·스크린샷에 남기지 않는다.

## 5. EC2와 앱 실행 단위

```text
EC2 1대
├── Docker 네트워크
│   ├── frontend: Nginx + 빌드된 React
│   └── backend: Spring Boot
├── 기동·재시작 설정
├── SSM Agent
└── CloudWatch Agent

EC2 2대 = 앱 컨테이너 총 4개
PostgreSQL·Valkey 서버는 EC2 컨테이너가 아닌 RDS·ElastiCache 사용
```

현재 로컬 Compose의 PostgreSQL 컨테이너·local 프로필·seed를 AWS에 그대로 복사하지 않는다.
AWS용 Compose·User Data는 이슈 #7에서 작성했으며 DB·캐시 엔드포인트와 prod 설정을 주입한다. 실제 기동은 미검증이다.
검증용 데이터는 별도 승인된 준비 절차로 생성하고 실제 개인정보를 사용하지 않는다.

처음부터 Launch Template·ASG를 사용하되 기준 프로필은 1대로 고정한다.
최종 기본·최소 용량은 2대, 최대는 4대다. 두 AZ 분산·확장·축소와 교체를 실제로 확인한다.
모든 EC2는 동일한 프론트·백엔드 이미지 버전, JWT 서명 설정, 공유 DB·캐시를 사용한다.
JWT·쿠키 기반 요청 처리는 특정 인스턴스에 종속시키지 않으며 ALB 세션 고정을 기본으로 요구하지 않는다.

초기 사양은 기존 제안의 x86_64 t3.small급을 검토한다. 현재 이미지의 CPU 아키텍처와 맞는지 확인한다.
Graviton 전환은 다중 아키텍처 이미지 검증 후 별도 비교 대상으로 둔다.
DB·캐시 사양과 엔진 patch는 서울 리전 지원·요금·호환성 확인 후 확정한다.
현재 DB 풀 기본값은 앱당 10개이므로 최대 4대일 때 앱 연결은 최대 40개다. DB 연결 상한과 운영 여유를 함께 산정한다.

## 6. 요청·캐시·정원 처리

```mermaid
sequenceDiagram
    participant U as 브라우저
    participant L as ALB
    participant N as EC2 Nginx
    participant A as Spring Boot
    participant C as 공유 Valkey
    participant D as 공유 RDS
    U->>L: 화면·API 요청
    L->>N: 정상 앱 대상으로 전달
    N-->>L: React 정적 파일
    L-->>U: 화면 응답
    U->>L: /api 행사 메타데이터 조회
    L->>N: 요청 전달
    N->>A: 같은 Docker 네트워크로 프록시
    A->>C: 캐시 조회
    alt 캐시 적중
        C-->>A: 목록·상세 메타데이터
    else 미적중 또는 캐시 장애
        A->>D: 원본 조회
        D-->>A: 조회 결과
    end
    A-->>N: API 응답
    N-->>L: 응답 전달
    L-->>U: 조회 결과
    U->>L: 쿠키·CSRF 헤더를 포함한 참가 신청
    L->>N: 요청 전달
    N->>A: 참가 신청 API
    A->>D: 기간·정원 조건 확인과 신청 저장 트랜잭션
    D-->>A: 확정 또는 정상 거절
    A-->>N: 신청 결과
    N-->>L: 응답 전달
    L-->>U: 신청 결과
```

캐시는 목록·상세 메타데이터에만 적용한다. 현재 TTL 기본값은 60초, 캐시 장애 재시도 지연은 5초다.
잔여 정원·신청 결과·개인 내역·인증 응답은 Valkey·Nginx·CDN 응답 캐시에 넣지 않는다.
관리자 행사 생성 후 공유 캐시를 무효화하고, 장애 시 DB 대체 조회의 지연·추가 부하도 측정한다.
최종 정원 확보는 RDS의 조건부 UPDATE와 신청 저장을 같은 트랜잭션으로 처리하며 UNIQUE(event_id, user_id)를 유지한다.
전역 도착 순서 대기열이나 Redis 분산 락을 추가하지 않는다. 부하 분산 자체가 신청 정합성을 보장하는 것은 아니다.

캐시 최종 구성은 Cluster Mode Disabled Primary 1개·Replica 1개와 자동 장애 전환을 검토한다.
단일 캐시 프로필의 장애는 DB 대체 조회를 검증하고, 복제 프로필에서는 자동 승격·재연결도 검증한다.
[AWS Valkey Multi-AZ 설명](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/AutoFailover.html)

## 7. 헬스 체크와 확장

현재 Nginx `/healthz`는 자체 UP 응답이며 Spring Boot의 정상 여부를 확인하지 않는다.
AWS 배포용 ALB 체크는 Nginx를 거쳐 backend의 `/actuator/health/liveness`를 확인하는 경로로 별도 연결해야 한다.
이 연결은 `config/nginx/aws.conf`의 `/healthz/alb`에 구현했다. 실제 중단·정상 판정 전환은 AWS에서 추가 검사한다.

공유 DB·캐시 장애는 별도 지표·실제 API로 감시한다. 공유 데이터 장애로 모든 EC2가 반복 교체되는 구성을 피한다.
readiness의 현재 구성도 DB·캐시 전체 검사가 아니므로 용도를 바꾸면 그룹 설정을 명시적으로 변경·검증한다.
ASG의 EC2·ELB 상태 검사, 기동 유예·워밍업, ALB 검사 간격·타임아웃·실패 횟수는 변수화하고 실험으로 조정한다.
예시 검사 간격을 5초·실패 2회로 잡아도 실제 전환 시간이 정확히 10초라고 보장하지 않는다.

자동 확장 기준은 ALB 요청량 또는 CPU의 목표 추적을 비교하고 한 번에 바꾸는 정책을 제한한다.
임계값은 단일·이중화 용량 측정 뒤 설정한다. 기동 시간을 측정하고 신청 오픈 전 사전 증설도 비교한다.
ASG가 조정한 desired 용량을 이후 Terraform apply가 의도치 않게 덮어쓰지 않도록 관리 책임을 구분한다.
프로필 전환으로 의도적으로 용량을 변경하는 절차와 자동 확장 중 상태 보존 절차를 각각 구현한다.

## 8. 실험 프로필

프로필은 같은 실험 스택을 단계적으로 변경하는 설정 묶음이며, 별도 상시 환경을 5개 운영한다는 의미가 아니다.
서브넷 6개와 ALB 구조는 유지하고 다음 항목을 조절한다. 실제 tfvars는 작성하지 않았으며 예시 파일만 추후 추적한다.

| 프로필 ID | 앱 최소/기본/최대 | 자동 확장 | 캐시 노드 | RDS | NAT | 비교 목적 |
| --- | --- | --- | --- | --- | --- | --- |
| P0 baseline | 1/1/1 | 끔 | 없음·앱 캐시 끔 | Single-AZ | 1 | 기준 성능·병목 |
| P1 app-ha | 2/2/2 | 끔 | 없음·앱 캐시 끔 | Single-AZ | 1 | 앱 이중화·부하 분산 |
| P2 cached | 2/2/2 | 끔 | Primary 1 | Single-AZ | 1 | P1 대비 캐시 효과 |
| P3 autoscaling | 2/2/4 | 켬 | Primary 1 | Single-AZ | 1 | P2 대비 확장 효과 |
| P4 resilient | 2/2/4 | 켬 | Primary 1 + Replica 1 | Multi-AZ | 2 | 데이터·외부 통신 가용성 강화 |

P1은 앱 계층만 이중화한 상태다. P0~P3의 DB·단일 NAT, P2~P3의 캐시는 단일 장애점을 남긴다.
P4는 최종 목표이며 실제 적용 여부·유지 시간은 최신 비용과 예산 검토 후 확정한다.
P3→P4는 여러 자원이 바뀌므로 한 가지 변경의 성능 효과로 해석하지 않는다. 필요 시 DB·캐시·NAT를 각각 바꿔 측정한다.

## 9. 운영·배포·Terraform 경계

배포 흐름은 다음을 목표로 한다. Terraform·AWS용 실행 코드·정적 검사 CI는 이슈 #7에서 작성했으며 실제 이미지 게시·AWS 배포는 후속 실행이다.

```mermaid
flowchart LR
    source["소스 변경 / 작업 브랜치"] --> ci["PR: 앱 검사 또는 Terraform 정적 검사"]
    ci --> review["사용자 검토 / main 반영"]
    review --> image["앱 이미지 빌드·GHCR 게시 / 고정 버전"]
    image --> rollout["User Data·SSM / 앱 기동·교체"]
    review --> plan["로컬 Terraform plan 검토"]
    plan --> apply["사용자 승인·실행 / apply"]
    apply --> rollout
    rollout --> smoke["실제 접속·지표·정합성 확인"]
```

인프라 CI는 fmt·validate·Checkov 중심으로 AWS 자격 증명 없이 정적 검사를 수행한다.
Policy as Code는 추가 선택 사항이며 정적 검사 파이프라인만으로도 공식 권장 자동화 항목을 검증할 수 있다.
실제 plan은 로컬에서 확인하고 apply·destroy는 사용자가 검토 후 실행한다. CI 자동 apply·destroy는 구성하지 않는다.
앱 CD는 선택한 추가 범위이며, 과제 필수 실험·증빙보다 우선하지 않는다.

이미지는 latest에 의존하지 않고 커밋·digest로 식별한다. 새 EC2와 기존 EC2가 같은 릴리스를 실행하는지 확인한다.
실험 전후에는 앱 버전을 고정한다. 롤링 교체·종료 대기·graceful shutdown·이전 버전 복귀를 검증한다.
backend 컨테이너 교체 뒤에는 Nginx의 upstream 이름 해석·연결이 새 컨테이너를 바라보는지도 확인한다.
Terraform 자원 변경과 앱 배포의 책임·버전 입력을 분리해 이후 apply가 이전 앱 버전으로 되돌리지 않도록 한다.

Terraform State는 별도 bootstrap으로 만든 비공개 S3에 암호화·버전 관리·접근 제한·잠금을 적용하는 방향이다.
S3 잠금의 `use_lockfile` 지원은 선택한 Terraform 버전으로 확인한다. bootstrap과 실험 스택의 삭제 범위를 구분한다.
실제 State·plan·plan JSON·tfvars는 비밀값을 포함할 수 있으므로 `.local/` 또는 저장소 밖에 두고 공개하지 않는다.
문서의 민감 표시나 Terraform sensitive 플래그만으로 State에서 값이 제거되는 것은 아니다.

CloudWatch는 ALB 정상 대상·5xx·지연, EC2 CPU·메모리, RDS 연결·CPU, 캐시 hit/miss·지연·복제, ASG 활동과 앱 로그를 수집한다.
EC2 메모리는 CloudWatch Agent가 필요하다. 기존 Actuator 지표의 CloudWatch 연동도 자동으로 된 상태가 아니며 수집 경로를 추가 구현한다.
앱 지표 전달은 EMF 로그 또는 명시적인 수집 방식 중 구현 시 선택하고, 전체 인스턴스를 합산한다.
RPS·클라이언트 지연은 k6, 서버·DB 병목은 CloudWatch를 함께 사용한다. 사용자 ID 같은 고유값을 메트릭 차원으로 만들지 않는다.

## 10. DB 가용성·백업·종료

RDS는 PostgreSQL 17 계열을 기준으로 서울 리전의 지원 patch를 확인한다.
최종 구성은 하나의 writer와 다른 AZ의 동기 Standby를 갖는 Multi-AZ DB instance다. 3개 AZ의 Multi-AZ DB cluster와 구분한다.
Standby는 읽기 부하 분산용이 아니다. [AWS RDS Multi-AZ 설명](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZSingleStandby.html)

Multi-AZ 장애 전환·앱 재연결과 백업 복구는 별도 실험이다. Multi-AZ는 논리 삭제나 잘못된 변경을 되돌리는 백업이 아니다.
자동 백업 보존은 초기 7일을 검토하고 PITR·수동 Snapshot 복구를 확인한다.
RDS의 관리형 백업 저장소와 사용자가 만든 S3 버킷을 혼동하지 않는다. State·ALB 로그·필요한 내보내기용 S3는 별도 역할이다.
복구 시 원본 DB를 유지하고 다른 식별자·격리된 연결로 새 DB를 생성해 데이터와 앱 동작을 확인한다.
[RDS PITR 설명](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html)

모든 실험과 증빙 수집 뒤 destroy→apply→서비스 확인으로 재현성을 검증하고 최종 정리를 진행한다.
삭제 전에 복구 필요 데이터·증빙·시연 자료를 로컬에 보관한다. 삭제·재생성은 각각 사용자 plan 검토 후 실행한다.
이후 보고서 작성·제출을 위해 서비스가 상시 실행될 필요는 없다. 단, 과제·LMS의 추가 유지 요구가 생기면 따른다.
스냅샷·복구용 DB·EBS·IP·로그·State 버킷과 이전 버전 등 잔여 자원은 별도 확인한다.
bootstrap 보관 여부·삭제 범위·남는 비용도 최종 기록에 포함하며 EC2 중지만으로 정리가 완료됐다고 판단하지 않는다.

## 11. 대안·남은 장애점·비용

| 선택 | 얻는 점 | 양보·남는 위험 | 대안·확인 |
| --- | --- | --- | --- |
| EC2에 프론트·백엔드 함께 배치 | 기존 컨테이너 재사용·배포 단위 단순화 | 정적 파일도 앱 서버 자원·확장 단위를 공유 | S3+CloudFront 분리와 비교 |
| 2개 AZ·ASG | 인스턴스·일부 AZ 장애 대응 | 단일 리전 전체 장애는 범위 밖 | 다중 리전은 상용화 개선안 |
| 초기 RDS Single-AZ | 비용 절감·기준 비교 | 데이터 계층 SPOF | P4 Multi-AZ 적용·실측 |
| 최종 RDS Multi-AZ | 장애 전환·데이터 이중화 | 비용·동기 복제 지연, writer 병목 유지 | Read Replica는 별도 읽기 확장 대안 |
| 조회 메타데이터 캐시 | DB 조회 감소 | 최신 정원·쓰기 병목은 해결하지 않음 | DB·쿼리·풀·행 잠금 분석 |
| 초기 NAT 1개 | 유지 비용 절감 | AZ 장애 시 외부 통신·새 서버 준비 영향 | AZ별 NAT 또는 Endpoint 비교 |
| 초기 캐시 1개·DB 대체 조회 | 도입 단순화 | 캐시 장애 시 DB 부하 급증 | Replica·Failover 및 부하 제한 검토 |
| 최대 EC2 4대 | 실험 범위·비용 상한 설정 | 그 이상의 부하 처리 보장 없음 | 용량 한계·상용화 증설 비용 기록 |

초기 컨텍스트의 잔여 크레딧 약 94 USD는 현재 잔액·충분성을 확인한 값이 아니다.
3~5일 운영 가능 여부도 견적 확정 전에는 보장하지 않는다. 서울 리전 요금·크레딧 만료·적용 대상·부하 전송량을 확인한다.
실험 비용과 24시간 상시 운영 월 환산 비용을 구분하고, 활성 사용자 수 가정으로 사용자당 비용을 계산한다.
NAT·ALB·RDS·캐시·EBS·Public IPv4·로그·백업·복구 중 중복 자원 시간을 모두 포함한다.
예산 알림은 자동 과금 차단이 아니다. 유료 자원은 필요한 실험 시간에만 유지한다.

## 12. 구현·적용 전에 확인할 값

- AWS 계정·권한·로컬 인증 프로필, 최신 크레딧·허용 지출·실험 유지 시간.
- AZ 이름·CIDR 충돌, EC2·DB·캐시 사양·엔진 버전·가용 용량·계정 한도.
- HTTPS·도메인·인증서·리스너, Cookie Secure·프록시 헤더, DB·캐시 TLS.
- 이미지 저장 위치·공개 여부·digest·CPU 아키텍처, User Data·배포용 Compose.
- SSM·로그·시크릿 조회 경로와 최소 권한, NAT·Endpoint 구성.
- ALB 체크·ASG 워밍업·확장 임계값, DB 풀·연결 재시도·DNS 갱신.
- 복구 시간 목표, 백업 보존·복구 환경·정리 범위, 실제 측정·증빙 보관 방식.

계정·키·실제 엔드포인트·비밀번호는 이 목록에 값으로 채우지 않는다.

## 13. 근거와 참고

공식 과제 안내서 2~7쪽의 우선순위·Terraform·측정·시나리오·제출 기준과 사용자 합의를 따른다.
원본 PDF는 로컬 no-push/에 보관하며 공개 저장소·제출 자료에 복사하지 않는다.
서비스 지원·요금은 변할 수 있으므로 구현·적용 전에 다시 확인한다.

- [AWS ALB](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/application-load-balancers.html)
- [AWS NAT 가용성](https://docs.aws.amazon.com/vpc/latest/userguide/nat-gateway-basics.html)
- [RDS Multi-AZ DB instance](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZSingleStandby.html)
- [RDS 장애 전환](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.Failover.html)
- [RDS PITR](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html)
- [ElastiCache Multi-AZ](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/AutoFailover.html)
- [CloudWatch Agent 수집 지표](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/metrics-collected-by-CloudWatch-agent.html)
- [Terraform S3 backend](https://developer.hashicorp.com/terraform/language/backend/s3)
- [Amazon VPC 요금](https://aws.amazon.com/vpc/pricing/)
