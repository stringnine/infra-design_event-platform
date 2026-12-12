# P4 이중화 구성

P3의 앱 자동 2~4대를 유지하고 RDS를 Multi-AZ, Valkey를 primary+replica Multi-AZ, NAT를 AZ별 2대로 전환했다. 같은 lab State에서 프로필을 변경했으며 업무 데이터·앱 이미지·배포 번들을 유지했다.

| 변경 요소 | P3 | P4 |
| --- | --- | --- |
| 앱 | 2~4대 자동 | 2~4대 자동 |
| RDS | Single-AZ | Multi-AZ |
| Valkey | 단일 primary | primary+replica·자동 장애 전환 |
| NAT | 1개 | AZ별 2개 |

운영자가 `python scripts/infra/plan_p4.py`로 계획을 만들고 검토·적용했다. 이 도구는 캐시 토큰을 보호된 자식 프로세스 환경으로 전달하며 자동 apply하지 않는다. 실제 입력·State·plan은 제출하지 않는다.

이후 [RDS 전환](RDS_FAILOVER_TEST.md), [Valkey 전환](CACHE_FAILOVER_TEST.md), [PITR 복구](BACKUP_RESTORE_TEST.md)를 수행했다. 기능 회복과 발생기·RPO/RTO의 전체 판정을 구분했다. 실제 결과는 [검증 요약](VALIDATION.md#5-p4-관리형-장애-전환복구)에 있다.

## 남는 제약

Multi-AZ는 단일 리전 장애나 잘못된 앱 릴리스를 해결하지 않는다. RDS writer는 하나이며 신청 잠금·쿼리 병목은 남는다. NAT·대기 DB·캐시 복제본의 비용이 증가하므로 P4를 성능 향상만을 위한 구성으로 해석하지 않는다.
