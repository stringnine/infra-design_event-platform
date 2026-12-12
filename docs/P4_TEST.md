# P4 이중화 전환 준비

## P3 완료 결과

사용자 실행 `P3-GROWTH-20261212T054929997857Z`의 저장 파일만 검토했다. 공통 18분은 151,197건·오류/drop 0·exit 0, peak 120,000건/600초=200 RPS였다. peak 목록/상세/정원 p95는 23.07572/21.93663/22.4664ms다. 추가 축소 관측 9개 구간도 모두 통과했다.

관측 65표본·AWS 관측 오류 0, 보조 공개 API 64회·실패 0, 최대 원하는 대수/정상 용량 4, 이후 2대 복귀·자료/앱 버전 유지·새 노드 실제 응답·최종 검증 전체 통과였다. HTML·수치·확장 활동·자료 전후 파일을 확인했다. P2보다 지연이 개선됐다고 주장하지 않으며 자동 확장/축소 동작과 여유 용량·시간·비용을 구분한다.

| 관측 | 12월 12일 한국 시간 |
|---|---|
| 공통 부하 시작 | 14:49:30 |
| 원하는 대수 4 첫 관측 | 14:57:47 |
| 정상 용량 4 첫 관측 | 15:01:20 |
| 공통 부하 종료 | 15:07:35 |
| 정상 용량 2 복귀 첫 관측 | 15:22:55 |
| 전체 검증 종료 | 15:26:27 |

표본 간격·호출 지연이 있는 관측 시각이며 정확한 전이 순간으로 표시하지 않는다. 캡처는 삭제 전에 공통/전체 구간을 구분해 일괄 확보한다. 전체 조회 범위는 한국 시간 14:49~15:27이며 공통 성능 비교는 growth/execution.json의 창만 사용한다.

## 다음 단계와 계획 범위

P4는 기존 ASG 2~4대·ALB 요청량 목표 3000·앱 이미지·자료를 유지하며 RDS Multi-AZ, Valkey 복제본 1개·자동 전환·Multi-AZ, AZ별 NAT 2개를 준비한다. 여러 요소가 동시에 바뀌므로 개별 요소의 성능 효과로 해석하지 않는다. 전환 적용 후 RDS 장애 전환과 Valkey 장애 전환을 각각 별도 실행한다. 백업 복구와 삭제/재생성은 후속 단계다.

DB/캐시의 apply_immediately를 명시적으로 선택하는 bool 입력을 추가했다. 기본 false로 P0~P3 동작을 유지하고 비공개 P4 입력에서만 true로 선택한다. [RDS 적용 시점](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ModifyInstance.ApplyImmediately.html)과 [ElastiCache API](https://docs.aws.amazon.com/AmazonElastiCache/latest/APIReference/API_ModifyReplicationGroup.html)에 따라 기존 대기 수정도 함께 적용될 수 있어, plan 도구는 서비스 available·기존 PendingModifiedValues 없음부터 확인한다. 다른 대기 수정이 있으면 이를 취소하거나 강제로 적용하지 않고 검토하도록 중단한다. 즉시 적용은 완료 시간이 0이라는 의미가 아니며 apply 후 실제 이중화 완료를 확인해야 한다.

## Git Bash 명령

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR

# 인증 만료 시 먼저 실행
# aws login --profile event-lab-login

python scripts/infra/plan_p4.py
```

명령은 운영자가 실행한다. 현재 P3·통과한 P3 성장 결과·P4 전용 입력과 기존 대기 수정 유무를 검사하고 기존 캐시 토큰을 Terraform 자식 환경으로만 전달한다. 에이전트는 AWS/API/노드에 접속하지 않는다. 시크릿 값을 로그나 tfvars에 쓰지 않으며 saved plan은 민감 정보를 포함할 수 있으므로 비공개 보관한다.

`.local/lab-p4-plan.txt`, `.local/lab-p4.tfplan`, `.local/lab-p4-preparation.json`을 생성한다. 기존 출력은 덮어쓰지 않으며 재생성 시 `--name lab-p4-retry` 같은 새 이름을 선택한다. 먼저 생성·변경·교체/삭제 범위와 실제 서비스 설정을 검토하고 별도 apply로 진행한다. 이번 준비 명령만으로 자원을 변경하거나 장애를 주입하지 않는다. plan 캡처는 선택 사항이며 실제 이중화/전환 결과를 대신하지 않는다.

P4 적용 후 RDS 실험의 실행 명령·판정·캡처는 [RDS_FAILOVER_TEST.md](RDS_FAILOVER_TEST.md)를 따른다.
