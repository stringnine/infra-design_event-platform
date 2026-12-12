# P4 Valkey 장애 전환

P4 캐시 primary에 장애 전환을 요청하고 replica 승격·새 primary의 사용 지표·API 연속성을 검증했다. 앱의 캐시 장애 시 DB 우회 동작과 관리형 전환을 함께 관측했다.

## 실제 결과

2026-12-12 KST 16:34:29~16:44:30에 관측했고 전환 요청은 16:35:29다. k6 12,001건·추가 600회 공개 조회 쌍에서 오류·drop은 0이다. 역할 변경과 새 primary의 8분 CacheHits 합계 4,719를 확인했으며 전체 판정은 통과했다.

읽기 중단을 표본에서 관측하지 않았다는 뜻이며 복구 시간을 0초로 측정한 것이 아니다. 노드 CacheHits는 앱 hit/miss/error/bypass 적중률과 다른 지표다. 역할 변경만으로 앱 재연결을 주장하지 않고 API와 새 primary 사용을 함께 확인했다.

## 재현 명령

P4·정상 캐시·데이터·인증 조건을 검사한 뒤 운영자가 실행한다. 이 명령은 실제 관리형 캐시 전환을 요청한다.

```bash
python scripts/load/run_cache_failover.py run --confirm-cache-failover
python scripts/load/run_cache_failover.py verify
```

지표 반영 대기·검증 중단 시 장애 주입을 반복하지 않고 verify로 추가 확인한다. 근거는 [전환 그래프](../evidence/images/exp-09-p4-valkey-failover-html.png)와 [집계 자료](../evidence/report/2026-12-13-results.json)다.
