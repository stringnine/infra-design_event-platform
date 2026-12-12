# P0 W2 신청 집중 부하

10초 동안 메타데이터 50·정원 100·신청 50 RPS로 신청 오픈 부하를 실행했다. 500명의 가상 사용자가 각 1회 신청한다. 로그인·CSRF 준비를 본 측정과 분리하고, 종료 뒤 실제 DB·API로 확정 여부를 검증했다.

## 실제 결과

| 항목 | 값 |
| --- | --- |
| 총 HTTP 요청 | 2,000건 |
| 실제 처리량 | 약 193.30 RPS |
| 신청 201·DB 확정 | 500건 |
| 신청 p95 | 220.34ms |
| DB 중복·정원 초과·카운터 불일치 | 0건 |
| 판정 | 통과 |

명목 10초 실행의 종료·잔여 요청 처리까지 포함한 실제 구간을 분모로 사용한다. 신청 지연 1초는 서비스 비교 기준이며 실행기 원본 threshold와 구분한다. [정제한 결과](../evidence/report/2026-12-13-results.json)와 [보고서](REPORT.md)에 반영했다.

## 재현 명령

사전 데이터 준비·허용 IP·P0 상태·인증이 필요하다. 기존 신청을 지워 결과를 재사용하지 않는다. 창 A에서 DB 검증용 SSM 터널을 유지하고 창 B에서 실행한다.

```bash
# 창 A: 명시적 원격 관리 세션
powershell.exe -NoProfile -Command "python scripts/data/prepare_lab_data.py tunnel"
```

```bash
# 창 B: 인증 환경은 INFRASTRUCTURE.md 참고
python scripts/load/run_w2.py prepare --confirm-login
python scripts/load/run_w2.py run --confirm-write
python scripts/load/run_w2.py verify
```

네트워크 오류나 응답 미확인 시 자동 POST 재시도하지 않는다. 실행을 중단하고 verify로 DB 행·고유 사용자·행사 카운터·내 신청을 대조한다. 결과는 `.local/load-tests/P0-W2-*/`에 보존하며 실패 기록을 새 성공으로 덮어쓰지 않는다.
