# P4 Valkey 장애 전환 실험

## 직전 RDS 결과의 구분

P4-RDS-FAILOVER-20261212T070957041996Z는 실제 RDS 전환 완료 이벤트·읽기/쓰기 회복·자료 정합성·앱 노드 유지 검사를 통과했다. 로컬 명령 전송 기준 연속 정상 10쌍의 첫 쌍 완료는 30.1112934초, 10쌍 확인은 75.2906047초였다. 신청 120회 중 117행, HTTP 미확인 4회 중 1회가 실제 저장된 것을 확인했으며 중복/카운터 오류는 없었다.

다만 k6는 11,961건·19.9343 RPS·HTTP 실패율 약 2.6168%·dropped 41·exit 99였다. 커버리지와 dropped 기준 실패로 전체 all_checks_passed=false를 보존한다. 장애 중 HTTP 실패는 의도한 증빙이지만 미전송 41건은 발생기 완전성의 한계다. VU 부족 경고는 없어 누락 원인을 단정하지 않는다. RDS를 재실행하거나 과거 판정을 통과로 바꾸지 않는다. 로컬 review JSON과 원본 HTML/수치/이벤트를 보관하며 캡처 창은 한국 시간 12월 12일 16:09~16:21이다.

## 다음 실험과 명령

Valkey primary 장애를 [공식 test-failover API](https://docs.aws.amazon.com/cli/latest/reference/elasticache/test-failover.html)로 한 번 재현하고 승격·서비스 연속성·캐시 재사용을 확인한다. AWS 호출과 실제 전환은 운영자가 아래 명령을 실행할 때만 발생하며 에이전트는 실행하지 않는다. SSH·SSM·노드 직접 접속·시크릿 조회·신청 추가·앱 재시작·캐시 삭제는 없다.

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR
python scripts/load/run_cache_failover.py run --confirm-cache-failover
```

인증 만료 시 먼저 `aws login --profile event-lab-login`으로 갱신한다. 기존 RDS의 기능/자료 검사를 참조하되 발생기 실패는 context에 그대로 기록한다. P4·현재 RDS available/MultiAZ·캐시 available/자동 전환/MultiAZ·다른 AZ의 primary/replica·정상 앱 2대와 RDS 이후 행사 카운터가 같은지 확인한다.

20 RPS W1 GET 부하 600초 중 처음 60초를 기준으로 관측하고 정상인 경우 test-failover를 한 번 요청한다. intent를 먼저 저장하고 AWS 요청을 재시도하지 않는다. 전환 응답이 불명확해도 반복하지 않으며 기존 intent는 재실행을 차단한다. 목록 GET과 캐시 제외 정원 GET을 약 1초마다 추가 관측한다. 실제 간격은 요청 지연에 따라 길어질 수 있고 보조 요청은 k6 요청 수에 포함하지 않는다.

새 실험은 API별 preAllocatedVUs=40/maxVUs=80으로 장애 중 대기 여유를 사전 확보한다. 이를 이전 RDS 발생기 누락 원인의 확정이나 과거 결과 수정으로 표시하지 않는다. k6 기준은 dropped=0·명목 커버리지 99.9% 이상으로 유지한다. 서비스의 실제 실패율/지연은 원본 그대로 저장한다.

## 판정과 기록

전환 요청·기준 구간, primary 식별자 변경·동일 primary endpoint·복제/이중화 준비 복원, 완료 이벤트, 새 primary의 전환 관측 이후 CacheHits, API 연속 정상 10쌍, 데이터 카운터/앱 노드 유지, 전후 RDS available, 발생기 완전성·관측 누락 없음을 검사한다. 표본에 중단이 없으면 연속성 관측으로 기록하고 0초 복구라고 주장하지 않는다. 중단이 있으면 마지막 실패 뒤의 연속 정상 구간을 사용한다.

CloudWatch는 새 primary 역할이 관측된 뒤 다음 분부터 측정 종료 분까지의 CacheHits를 수집한다. 노드 전체 지표로서 앱 hit/miss/error/bypass 또는 CACHE-01 목표를 대신하지 않는다. 역할 변경만으로 앱 캐시 재연결 성공을 주장하지 않으며 새 primary 사용 지표와 API를 함께 본다. 지표 지연이나 복제본 복구가 아직 진행 중이면 원본 미확인/실패를 보존한다.

결과는 `.local/load-tests/P4-CACHE-FAILOVER-UTC/`에 저장한다. load/dashboard.html·원본 수치·발생기 표본, probes.jsonl·states.jsonl·fault-intent/command.json·observation.json·cache-events-UTC.json·event-state-after-UTC.json·verification-UTC.json·recovery-UTC.html을 보존한다. context에 이전 RDS 전체 판정 false와 새 실험 조건 차이를 기록한다. 공개 HTML에는 비밀번호·쿠키·계정·노드 ID를 표시하지 않는다.

전환을 반복하지 않는 재검증 명령은 다음과 같다. 원래 측정 창의 지표와 새 조회 결과를 별도 파일로 저장하며 이전 판정을 덮어쓰지 않는다.

```bash
python scripts/load/run_cache_failover.py verify
```

캡처는 삭제 전에 일괄 확보한다. load/dashboard.html의 실패/지연과 최신 recovery-UTC.html의 목록/DB 조회 연속성, verification의 승격·완료 이벤트·새 primary CacheHits·자료 유지가 핵심이다. CloudWatch는 measurement/fault-intent의 UTC 창을 사용한다. 이후 백업 복구와 삭제/재생성을 별도로 진행한다.
