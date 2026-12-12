# P0 신청 정합성 검증

W2의 일반 신청 성공 경로 확인 뒤 수행한다. RPS 처리량 실험과 분리해 정원 초과·중복 확정·카운터 일치를 검증한다.
실제 RDS에 추가 가상 신청이 기록되며 기존 W2 행사 19번·500건은 유지한다.

| 케이스 | 대상 | 요청 | 정상 기대값 |
| --- | --- | --- | --- |
| capacity | 빈 행사 20번, 정원 50명 | 고유 사용자 500명·각 1회 | 확정 50, EVENT_FULL 거절 450, DB 50행 |
| duplicate | 빈 행사 18번, 정원 1,000명 | 같은 사용자로 동시 20회 | 확정 1, ALREADY_REGISTERED 거절 19, DB 1행 |

거절의 HTTP 상태 409와 정확한 업무 code를 함께 확인한다. 409 전체를 성공으로 간주하지 않는다.
실제 요청 시작 시각의 분산을 기록하며 나노초 수준의 완전 동시 도착을 주장하지 않는다.
500/20 VU를 각각 한 번 실행하고 POST를 재시도하지 않는다. 지연 통계는 확정·정상 거절을 나눠 기록한다.

## 실행 준비

같은 RDS 터널이 열려 있다면 창 A는 그대로 유지한다. 닫혀 있다면 Git Bash 창 A에서 실행한다.

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR
powershell.exe -NoProfile -Command "python scripts/data/prepare_lab_data.py tunnel"
```

창 B에서 초기 빈 상태·현재 P0·기존 W2의 검증 완료·세션 상태를 준비한다.

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR
python scripts/load/run_consistency.py prepare --case all --confirm-login
```

W2의 로그인 세션이 충분히 유효하면 재사용해 500명 로그인을 반복하지 않는다.
만료가 가까우면 같은 가상 사용자로 로그인만 갱신하며 요청 수·시각을 별도 기록한다.
prepare는 신청을 생성하지 않는다. 이미 대상 행사에 신청이 있으면 자동 초기화하지 않고 중단한다.
PASS 뒤 아래로 두 케이스를 순서대로 실행한다.

```bash
python scripts/load/run_consistency.py run --confirm-write
```

capacity 결과와 DB가 정상일 때 duplicate로 진행한다. 각 DB 검증은 SSM·event_app·verify-full TLS·읽기 전용 SQL이다.
duplicate는 해당 사용자의 내 신청 API까지 확인해 실제 지정 사용자에게 1건만 있는지 확인한다.
정상 기대 로그는 `capacity: DB rows=50 ... checks_passed=true`, `duplicate: DB rows=1 ... checks_passed=true`다.
루트 started.json으로 같은 준비에 대한 run 재실행을 거부하고 등록된 신청을 삭제하지 않는다.

## 결과와 실패 처리

`.local/load-tests/P0-CONSISTENCY-<UTC시각>/`에 다음을 저장한다.

- preparation/: 보호된 세션, 재사용/갱신·시각·요청 수. 세션은 캡처·로그·공유·제출 제외.
- metadata.json: 목표·행사·자료·소스 해시·버전, connection.json: 보호된 접속 참조.
- capacity/, duplicate/: 요청 수·확정/거절·예상 밖 오류·요청 시작 분산, 지연·UTC·k6 종료 코드·발생기 CSV.
- 각 케이스의 result.html: 짧은 실험에도 생성하는 결과 표. 예상 거절과 실패를 구분하는 증빙.
- verification-*.json: 실제 DB 행 수·고유 사용자·중복·정원 카운터·예상 밖 사용자, 동일 사용자 확인.

실험이 짧아 k6 dashboard.html 생성을 건너뛸 수 있다. 이 경우에도 result.json과 result.html은 저장한다.
부하 처리량 성능의 성공/실패 지연을 섞어 해석하지 않는다. 이 실험의 핵심은 정합성이다.
일부 실패·중단 시 run을 반복하지 말고 읽기 전용 상태 확인으로 미확인 결과를 조사한다.

```bash
python scripts/load/run_consistency.py verify
```

일부 케이스만 끝났다면 결과 검토 뒤 남은 빈 케이스만 별도로 prepare할 수 있다. 기존 결과를 지우거나 같은 행사를 재신청하지 않는다.
정합성 실험 후 가상 신청 합계는 정상 기대 기준 W2 500 + capacity 50 + duplicate 1이다.
P1 등 다음 비교 전에 기존 실험 자료 보관·초기 상태 복원은 별도로 검토하며 여기서 DELETE/TRUNCATE/reset을 하지 않는다.

캡처는 실험을 마친 뒤 모아서 해도 된다. result.html·DB 요약의 확정/거절 수·중복 0·카운터 일치가 주요 증빙이다.
로그인 진행과 터널 대기 화면은 캡처하지 않아도 된다. 실제 인증·접속 정보는 공개하지 않는다.
