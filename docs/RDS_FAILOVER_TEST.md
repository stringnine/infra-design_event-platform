# P4 RDS 장애 전환

Multi-AZ RDS에 장애 전환을 요청하고 20 RPS 조회·5초 목표 간격의 읽기/쓰기 probe·DB 정합성 검사를 병행했다. 각 신청은 고유한 의도로 1회만 전송하고 응답이 불확실하면 DB/API로 확인했다.

## 결과

모두 2026-12-12 KST다. 관측은 16:09:57~16:19:58, 전환 요청은 16:10:57.259다. 읽기/쓰기 첫 안정 쌍은 16:11:27.370으로 **30.11초**, 연속 10회 확인은 16:12:12.549로 **75.29초**다.

고유 신청 120회 중 117건이 커밋됐다. HTTP 201은 116건이며 응답 미확인 1건도 DB에서 확인했다. 중복·카운터 불일치는 0건이다. k6 요청은 11,961건·drop 41건·exit 99로 **전체 false**를 유지했다. DB 전환·업무 회복과 발생기 완전성 실패를 구분한다. 180초는 참고 비교치이며 기존 필수 threshold를 소급 변경하지 않았다.

## 재현 명령

P4·정상 ALB/DB·자료·인증 준비 뒤 운영자가 실행한다. 이 명령은 실제 DB 전환과 업무 쓰기를 수행한다.

```bash
python scripts/load/run_rds_failover.py run --confirm-db-failover --confirm-write
python scripts/load/run_rds_failover.py verify
```

실패 시 장애 주입·POST를 자동 반복하지 않고 verify만 실행한다. 시각·CloudWatch·커밋 결과는 새 검증 기록으로 저장하며 원본 실패를 보존한다. 근거는 [전환 그래프](../evidence/images/exp-08-p4-rds-failover-html.png)와 [집계 자료](../evidence/report/2026-12-13-results.json)다.
