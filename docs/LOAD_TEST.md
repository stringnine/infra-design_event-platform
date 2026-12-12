# W1 조회 부하 검증

P0 20→50→100→200 RPS, P1·P2 대표 200 RPS를 실제 배포 환경에서 실행했다. [검증 결과 표](VALIDATION.md#2-w1-조회-결과)와 [정제한 원본 수치](../evidence/report/2026-12-13-results.json)를 참고한다.

## 조건·실행 구조

목록 25%·상세 25%·정원 50%의 같은 요청 조합을 사용했다. Python 실행기가 Terraform 출력·프로필·데이터·노드 버전을 검사하고 k6 도착률 기반 실행을 시작한다. 120초 워밍업 후 통과 시 600초 본 측정으로 진행한다. AWS 웹사이트에 테스트 전용 우회 경로를 만들지 않고 실제 공개 조회 API를 사용한다.

재현 명령은 저장소 루트의 Git Bash에서 실행한다. 대상 프로필로의 Terraform 전환은 사전 plan 검토·apply가 필요하다. P2는 실행 직전 캐시 확인 기록을 갱신하며 기록이 오래됐거나 노드가 바뀌면 검사에서 중단한다.

```bash
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR
python scripts/load/run_w1.py --profile P0 --rps 20 \
  --warmup-seconds 120 --seconds 600 --confirm-load
# P1 비교: --profile P1 --rps 200
# P2 비교 전 운영자가 캐시 상태를 명시적으로 확인
python scripts/load/cache_probe.py
python scripts/load/run_w1.py --profile P2 --rps 200 \
  --warmup-seconds 120 --seconds 600 --confirm-load
```

## 판정과 결과

API별 p95 ≤300ms·예기치 않은 실패율 <1%뿐 아니라 drop·최소 요청 수·종료 코드도 확인한다. 워밍업 실패 시 본 측정을 시작하지 않는다.

P1 200 RPS는 120,003건·오류/drop 0으로 통과했다. P2는 119,999건으로 요청 수가 1건 부족해 전체 false다. P2 첫 워밍업의 drop 35건·중단 기록과 P0 200의 drop 2건도 보존했다. 캐시 노드 hit/miss는 약 99.63%였지만 P1 대비 API p95 개선은 나타나지 않았다. 캐시 사용 여부와 지연 효과를 구분했다.

결과는 `.local/load-tests/<프로필>-W1-<RPS>-<시각>/`에 warmup/measurement별 `result.json`, `summary.json`, `dashboard.html` 등으로 저장한다. 원본에는 내부 식별자가 있어 제출에는 [집계 자료](../evidence/report/2026-12-13-results.json)와 [P1](../evidence/images/exp-03-p1-w1-200rps-cloudwatch.png)·[P2](../evidence/images/exp-04-p2-w1-200rps-cloudwatch.png) 캡처를 사용했다.
