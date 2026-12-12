# P4 RDS 장애 전환 실험

사용자 저장 apply는 2 added·4 changed·0 destroyed·오류/경고 0이다. RDS available/MultiAZ true/대기 수정 없음, Valkey available/MultiAZ·자동 전환 enabled·다른 AZ primary/replica, NAT available 2개·다른 서브넷을 확인했다. RDS 보조 AZ는 초기 저장 결과 null로 미확인이다. 전환 완료는 AZ 표시만으로 판단하지 않는다.

## 사용자 실행

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR
python scripts/load/run_rds_failover.py run \
  --confirm-db-failover \
  --confirm-write
```

인증 만료 시 먼저 `aws login --profile event-lab-login`을 실행한다. 운영자가 실행할 때만 AWS 호출·실험 신청·RDS 전환이 발생한다. 에이전트는 실행하지 않는다. SSH·SSM·노드 접속·시크릿 조회·앱 재시작은 없다.

현재 P4·RDS Multi-AZ available·대기 수정 없음·앱/ALB 정상 2대·P3 검증 통과·동일 자료를 검사한다. 기존 USER 120개와 관리자로 로그인하며 쿠키·비밀번호·JWT·CSRF·요청 본문은 출력/저장하지 않는다. 로그인 준비 중에는 신청이나 전환이 없다. 미사용 행사 17번 슬롯을 사용하며 기존 신청이 있으면 중단한다.

로그인 준비 후 20 RPS 조회 부하를 총 600초 유지한다. 60초 정상 기준 구간을 확인한 뒤 `reboot-db-instance --force-failover`를 한 번 요청한다. 5초마다 캐시 제외 잔여 정원 GET과 다른 USER의 신청 POST를 한 쌍으로 실행한다. 계정당 신청 1회·전체 최대 120건이며 행사에 남는다. 후속 실험의 자료 기준은 증가분을 반영한다. 전환 intent를 먼저 저장하고 AWS 재시도를 끈다. 불명확한 응답에도 전환이나 신청 POST를 재시도하지 않는다.

## 판정과 한계

- k6 threshold는 명목 요청 커버리지 99.9% 이상·dropped=0의 발생기 완전성만 판단한다. 의도한 장애의 HTTP 실패·높은 지연은 보존하며 이를 정상 서비스 판정으로 사용하지 않는다.
- 별도 검증은 정상 기준 구간, 전환 요청, RDS failover completed 이벤트, available/MultiAZ 유지, 캐시 제외 읽기와 신규 신청 10쌍 연속 회복, 신청/카운터 대조·다른 행사/앱 노드 유지·관측 누락 없음·k6 exit 0을 요구한다.
- HTTP 미확인 신청도 커밋됐을 수 있어 관리자 신청 목록의 실험 표식과 고유 신청 ID·정원 카운터를 대조한다. 이는 API 기반 정합성 대조이며 직접 SQL 행 검증으로 표시하지 않는다.
- 회복 시간은 로컬 전환 명령 전송부터 연속 정상 10쌍의 첫 쌍 완료까지다. 10쌍 확인 완료 시각도 별도 기록한다. 5초 간격·요청 지연의 표본이며 DB 내부의 정확한 회복 순간과 구분한다.
- DB-FAIL-01의 180초는 미확정 목표 후보로 별도 비교하며 실패 판정을 소급 변경하지 않는다. [AWS RDS 문서](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.Failover.html)의 일반 60~120초는 보장이나 실제 측정값이 아니다. 서비스 완료 이벤트와 앱 읽기/쓰기를 함께 확인한다.
- 약 30초마다 RDS/ASG/ALB를 조회한다. k6 조회·보조 GET/POST·인증 준비의 요청 분모를 구분한다. 목록/상세 캐시 적중만으로 DB 회복을 주장하지 않는다. 중단 시 자기 k6 자식만 종료하고 부분 결과를 보존한다.

## 결과와 캡처

`.local/load-tests/P4-RDS-FAILOVER-UTC/`에 load/dashboard.html·수치·발생기 표본, probes.jsonl·states.jsonl, fault-intent/command.json, observation.json, rds-events-UTC.json, event-state-after-UTC.json, verification-UTC.json, recovery-UTC.html을 저장한다. 공개 HTML에는 계정·쿠키·비밀번호·요청 본문·노드 ID를 표시하지 않는다.

응답이 불명확하거나 완료 이벤트가 늦으면 인증 갱신 후 아래 재검증만 실행한다. 새 전환/신청을 보내지 않으며 기존 실패 검증과 HTML을 덮어쓰지 않는다.

```bash
python scripts/load/run_rds_failover.py verify
```

캡처는 삭제 전에 일괄 확보한다. load/dashboard.html의 실패·회복, 최신 recovery-UTC.html의 실제 읽기/신청 회복, verification의 회복 시간·정합성 대조·RDS 완료 이벤트를 남긴다. CloudWatch는 measurement.json·fault-intent.json의 UTC로 같은 창의 RDS 연결/CPU·ALB 실패를 선택한다. Valkey 전환·백업 복구·삭제/재생성은 후속 별도 실험이다.

RDS 결과 검토와 후속 Valkey 전환 명령은 [CACHE_FAILOVER_TEST.md](CACHE_FAILOVER_TEST.md)를 따른다.
