# 백업·PITR 복구 검증

원본 RDS를 바꾸지 않고 고정 시점의 별도 DB·검증 EC2·ALB 8081 경로를 Terraform recovery 스택으로 만들었다. 복구 앱의 캐시는 비활성화하고 원본 80 경로와 격리했다. 기존 VPC·보안 경로·역할을 공유하며 recovery State는 분리했다.

## 실제 타임라인과 판정

모두 2026-12-13 KST다.

| 항목 | 기록 |
| --- | --- |
| 복원된 최신 표식 | 00:15:34.992 |
| 고정 복원 시점 | 00:21:02 |
| 장애 선언·apply 직전 t0 | 00:33:34.937 |
| 복원 DB 생성 완료 | 01:13:33.808 |
| apply 완료 | 01:13:48.565, 자원 7개 추가 |
| 최종 업무 검증 | 01:26:51.952 |
| RPO | 1,079.94초, 약 18분 >15분 |
| RTO | 3,197.02초, 53분 17초 >30분 |

사용자 3,001명·행사 20개·신청 670행·카운터 670을 복원했다. 중복·정원 초과·카운터 불일치·고아 참조는 0이다. 복원 시점 이전 표식 2건은 존재하고 이후 표식은 없으며, 복구 환경의 새 신청도 확인했다. **업무·정합성 12검사는 통과했지만 RPO/RTO 목표 미달로 전체 false다.**

RTO에는 실제 생성 약 40분 14초와 이후 기동·로그 대기·Windows CLI 인코딩 오류 수정·수동 재검증 약 13분 3초가 포함된다. 재검증 시 시작 시각을 바꾸지 않았다. RPO는 표식으로 확인한 데이터 공백이며 AWS 일반 로그 지연 수치로 해석하지 않는다.

## 재현 순서와 명령

데이터·P4·HTTP 허용 IP·앱 표식을 확인한 뒤 운영자가 실행한다. `plan_recovery.py` 결과를 별도로 검토하고 run 단계에서 명시적으로 적용한다. 원래 apply가 끝난 뒤 검증만 중단됐으면 apply를 반복하지 않고 verify를 사용한다.

```bash
python scripts/recovery/prepare_backup.py mark --confirm-marker-write
python scripts/recovery/prepare_backup.py status
python scripts/recovery/plan_recovery.py --confirm-marker-write
# 생성한 계획 검토 후 실제 복원
python scripts/recovery/run_recovery.py run --confirm-apply --confirm-marker-write
# 기존 복원 자원에 대한 재검증
python scripts/recovery/run_recovery.py verify --confirm-marker-write
```

응답 미확인 신청은 intent와 API/SQL을 대조하고 자동 POST 재시도하지 않는다. SQL 검증은 `verify-full` TLS를 사용하며 aggregate 결과만 기록한다. 터미널 인코딩 문제는 subprocess 출력을 UTF-8로 해석하도록 수정했다.

근거는 [복구 결과 화면](../evidence/images/exp-10-p4-backup-recovery-html.png)과 [정제한 결과](../evidence/report/2026-12-13-results.json)다. 원본 `.local/recovery/`에는 보호된 입력·plan이 있어 제출하지 않는다. 정리 시 원본 서비스·보존 Snapshot·KMS와 복구용 임시 자원의 삭제 범위를 구분한다.
