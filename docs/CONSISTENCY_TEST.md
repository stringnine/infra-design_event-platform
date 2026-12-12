# P0 신청 정합성 검증

쓰기 성능과 별도로 정원 초과·중복 확정·카운터 불일치가 없는지 검증했다. 모든 자료는 가상 사용자·행사이며 조건부 UPDATE와 신청 INSERT의 원자성을 확인한다.

| 실험 | 부하 | 실제 DB 결과 | 판정 |
| --- | --- | --- | --- |
| 정원 경쟁 | 정원 50, 서로 다른 사용자 500명 각 1회 동시 신청 | 50행·고유 50명·카운터 50, 중복·초과 0 | DB 정합성 통과, 예기치 않은 오류 44건(8.8%)으로 전체 false |
| 중복 경쟁 | 같은 사용자 20회 | 확정 1행·카운터 1, 나머지 19건 업무 거절 | 통과 |

정원 경쟁의 `thresholds_passed=false`와 k6 exit 99를 보존했다. DB 정합성이 맞는 것을 근거로 시스템 오류까지 성공으로 바꾸지 않았다. [실제 집계](../evidence/report/2026-12-13-results.json)를 보고서에 수록했다.

## 재현·검증 명령

P0·가상 데이터·로그인 준비와 DB 검증용 터널이 필요하다. 재실행은 기존 신청의 영향을 확인하고 별도 자료로 구성한다.

```bash
# 창 A
powershell.exe -NoProfile -Command "python scripts/data/prepare_lab_data.py tunnel"
```

```bash
# 창 B
python scripts/load/run_consistency.py prepare --case all --confirm-login
python scripts/load/run_consistency.py run --confirm-write
python scripts/load/run_consistency.py verify
```

실패하면 POST를 반복하지 않고 verify로 실제 커밋 여부를 대조한다. 결과는 `.local/load-tests/P0-CONSISTENCY-*/`에 보존한다. 예상 409 거절과 시스템 5xx·timeout을 분리한다.
