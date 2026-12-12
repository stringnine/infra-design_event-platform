# AWS 아키텍처와 설계 근거

AWS 서울(`ap-northeast-2`)의 두 AZ에 Terraform으로 구축하고 2026-12-11~13 P0~P4 실험을 수행했다. 최종 보고서의 [아키텍처·실제 사양](REPORT.md#2-인프라-아키텍처-설계)과 [결과 자료](../evidence/report/2026-12-13-results.json)를 함께 확인한다.

![캠퍼스링크 AWS 아키텍처](../evidence/images/campus%20link-architecture.png)

사용자가 확정한 구성도다. 그림의 설계 시점 표기와 별개로 실제 배포 사양은 아래 표를 기준으로 한다. [draw.io XML](../evidence/images/aws-architecture-target.xml)은 초기 편집 참고 자료이며 최종 PNG와 동일한 원본으로 간주하지 않는다.

## 1. 실제 배치와 사양

| 계층 | 구성 |
| --- | --- |
| 네트워크 | VPC 1개, 2개 AZ, Public/App/Data 각 2개 서브넷 |
| Public | 인터넷 ALB·NAT Gateway, IGW로 인터넷 연결 |
| Private App | Public IP 없는 EC2, AZ별 배치·ASG, 외부 송신은 NAT 경유 |
| Private Data | RDS·ElastiCache, 앱 SG에서만 DB/캐시 포트 접근 |
| EC2 | AL2023 x86_64, t3.small(2 vCPU·2 GiB), 암호화 gp3 20GB, IMDSv2 |
| 앱 | 각 EC2에서 Nginx/React와 Spring Boot를 별도 Docker 컨테이너로 실행 |
| DB | PostgreSQL 17.12, db.t4g.micro, gp3 20GB, 백업 7일, KMS·TLS |
| 캐시 | Valkey 8.0, cache.t4g.micro, TLS·AUTH·KMS, 소개 정보 TTL 60초 |
| 배포물 | 공개 GHCR의 digest 고정 이미지 2개, 비공개 S3의 해시 검증 번들 |
| 접근 | 운영자 집·카페 공인 IPv4 /32 허용, HTTP 80. 도메인·HTTPS 미사용 |

실험 접속 주소는 ALB DNS 이름이다. 인스턴스의 공인 IP로 접속하지 않는다. RDS와 캐시는 브라우저에서 직접 접근할 수 없다. HTTP 쿠키는 이 제한된 실험에서 `Secure=false`이며 인터넷 전송 암호화를 제공하지 않는다.

## 2. 요청 처리 흐름

```text
운영자 브라우저/k6 → ALB:80 → EC2 Nginx
                              ├─ React 정적 파일·SPA
                              └─ /api → Spring Boot
                                         ├─ 목록·소개 정보 → Valkey → miss 시 RDS
                                         └─ 정원·신청·개인 내역 → RDS
```

조회·신청은 실제 서비스 API를 사용한다. 실험 전용 공개 우회 API는 만들지 않았다. 로그인·CSRF를 거친 가상 사용자만 신청하며, 실패한 POST를 자동 재시도하지 않는다.

ALB는 `/healthz/alb`에서 Nginx와 백엔드 liveness를 함께 검사한다. 공유 DB·캐시 장애로 모든 EC2가 교체되지 않도록 이 검사에서 데이터 의존성을 제외했다. 업무 경로는 별도 API probe로 관측한다.

## 3. 배포 흐름과 State 분리

```text
소스 검토 → 로컬/PR 정적 검사 → 이미지 빌드·GHCR 게시(digest 고정)
  → Compose·Nginx·배포 스크립트·이미지 참조를 번들로 묶음
  → 비공개 S3 업로드 → 운영자 plan 검토·apply
  → Launch Template/ASG refresh → EC2 역할로 번들·시크릿 조회
  → SHA-256 확인 → Docker pull/up → ALB·업무 Smoke 확인
```

`bootstrap`은 State S3·로그 저장소·State/데이터용 KMS·공유 ASG 서비스 역할을 관리한다. `lab`은 서비스와 P0~P4 프로필을, `recovery`는 PITR 복원 DB·검증 EC2·제한된 ALB 8081 경로를 관리한다. State를 분리해 lab 변경과 복구 작업이 공유 저장소·암호화 키를 함께 제거하지 않게 했다.

초기 준비 모드는 SSM 노드 1대만 기동한다. 운영자가 DB 전용 계정·시크릿·번들을 준비한 뒤 앱 모드로 전환했다. EC2에 저장소 전체를 clone하거나 로컬 AWS 인증 키를 복사하지 않는다.

## 4. 확장·정합성·캐시

- 앱은 공유 JWT 키와 RDS를 사용해 노드 교체에 로그인 세션 저장소가 필요 없다.
- 정원 조건부 UPDATE와 신청 INSERT를 한 트랜잭션으로 처리하고 사용자·행사 UNIQUE 제약을 적용했다.
- 정원·개인 정보는 캐시하지 않는다. 캐시 장애 시 DB로 우회하며 5초 동안 캐시 재시도를 억제한다.
- P3/P4는 ALB 대상당 분당 요청 3,000건을 목표로 2~4대 확장·축소한다. RPS 단위와 혼동하지 않는다.
- P3 실험에서 정상 앱 대수 2→4→2를 관측했다. 캐시 사용·노드 증가 자체를 지연 개선으로 해석하지 않았다.

## 5. 보안·관측

앱·DB·캐시를 사설 서브넷에 분리하고 SG 참조로 접근을 제한했다. SSH 인바운드와 EC2 Public IP는 사용하지 않는다. 관리 경로는 운영자 IAM·SSM이며 앱 역할은 배포 번들·앱 시크릿·로그에 필요한 권한만 사용한다. RDS master 시크릿은 앱 역할에서 읽지 못한다.

State·artifact·DB·EBS·캐시는 KMS를 사용하고 ALB 로그 수신 버킷은 SSE-S3를 사용한다. S3 SSE-C 차단을 유지했다. 앱 시크릿 값은 Terraform 입력 대신 Secrets Manager에서 공급하며 Valkey AUTH 값이 포함될 수 있는 State/plan은 암호화·접근 제한한다.

CloudWatch 대시보드에서 ALB 요청/5xx/정상 대상, EC2/RDS CPU·DB 연결, 호스트 메모리, 캐시 노드 hit/miss·복제 지연을 관측했다. Docker awslogs·기동 로그·VPC Flow Log와 경보를 구성했다. 외부 알림 수신처는 연결하지 않고 콘솔 경보를 사용했다. 노드 캐시 적중 지표는 앱 캐시 적중률과 구분한다.

## 6. 대안과 트레이드오프

| 선택 | 얻은 점 | 비용·제약 |
| --- | --- | --- |
| EC2의 프론트·백엔드 Compose | 같은 이미지로 로컬·AWS 기동, 교체 흐름 단순 | 정적 프론트도 앱 확장에 함께 증가 |
| 사설 앱 + NAT | 외부 직접 접근 차단, 이미지·패키지 송신 | NAT 시간·처리량 비용, P0~P3는 NAT 단일 장애점 |
| P4 DB/캐시 Multi-AZ | 관리형 장애 전환 | 복제본·대기 DB 비용, 리전 장애는 대응 범위 밖 |
| HTTP + 운영자 IP 제한 | 짧은 실험의 접속·철거 단순화 | TLS가 없고 허용 네트워크 안에서도 도청 위험 존재 |
| 메타데이터 캐시 | DB 읽기 일부 절감 | 작은 데이터·부하에서는 지연 개선이 보장되지 않음 |
| 반응형 자동 확장 | 피크에 앱 대수 증가 | 새 앱 기동 지연, DB writer·잠금 병목은 별도로 남음 |

상용 서비스에는 HTTPS·도메인·WAF/부하 제한, 정적 프론트 S3+CloudFront 분리, 사전 증설, DB 잠금/쿼리 분석, 알림 전달과 복구 시간 단축이 필요하다. 이는 이번 배포에 적용한 기능과 구분한 상용화 대안이다.

## 7. 장애 대응 흐름과 남는 단일 장애점

```text
S1: 백엔드 정지 → ALB 비정상 대상 제외 → 정상 노드가 요청 처리
                → ASG 인스턴스 교체 → 새 앱 정상 검사 → 정상 용량 복원
S2: 20→200 RPS → 요청 추적 정책 → 2→4대 → 20 RPS 복귀 → 4→2대
DB/캐시: 관리형 장애 전환 → DNS/연결 재수립·DB 우회 → 업무 probe/정합성 확인
PITR: 시점·표식 고정 → 별도 DB 복원 → 격리 앱 → SQL·업무 검증 → RPO/RTO 판정
```

P0의 앱 1대·Single-AZ DB, P2/P3의 캐시 1대, P0~P3의 NAT 1대는 의도적인 비교 기준이다. P4는 앱·DB·캐시·NAT의 AZ 단일 장애점을 줄이지만 단일 리전, 단일 DB writer, 공통 배포 결함, 운영자 단말·접속망 위험은 남는다.

## 8. 실험 프로필

| 프로필 | 앱 대수 | 캐시 | RDS | NAT | 검증 목적 |
| --- | --- | --- | --- | --- | --- |
| P0 | 1 | 비활성 | Single-AZ | 1 | 조회·신청 기준, S1 단일 앱 장애 |
| P1 | 2 고정 | 비활성 | Single-AZ | 1 | 앱 이중화 S1 개선·200 RPS |
| P2 | 2 고정 | 단일 노드 | Single-AZ | 1 | 캐시 사용·200 RPS·성장 기준 |
| P3 | 2~4 자동 | 단일 노드 | Single-AZ | 1 | 10배 성장·확장·축소 |
| P4 | 2~4 자동 | primary+replica, Multi-AZ | Multi-AZ | 2 | DB/캐시 전환·PITR 복구 |

같은 lab State의 프로필을 순차 변경했다. 다섯 환경을 동시에 배포한 구조가 아니다.
