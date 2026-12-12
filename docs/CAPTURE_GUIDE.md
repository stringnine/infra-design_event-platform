# 제출용 이미지와 측정 시간

최종 PNG 12장(아키텍처 1·실험 10·정적 분석 1)을 [evidence/images](../evidence/README.md)에 보관했다. REPORT.md와 PDF가 같은 파일을 참조한다. 화면의 계정 정보는 사용자가 가렸으며, 실제 State·plan·시크릿 원문은 증빙에 포함하지 않는다.

## 이미지 목록

| 파일 | 보고서에서 사용하는 근거 |
| --- | --- |
| [campus link-architecture.png](../evidence/images/campus%20link-architecture.png) | 사용자가 확정한 전체 구성도 |
| [exp-01-p0-s1-html.png](../evidence/images/exp-01-p0-s1-html.png) | P0 장애 중 요청 실패·회복 |
| [exp-02-p1-s1-html.png](../evidence/images/exp-02-p1-s1-html.png) | P1 이중화 후 요청 회복 |
| [exp-03-p1-w1-200rps-cloudwatch.png](../evidence/images/exp-03-p1-w1-200rps-cloudwatch.png) | 캐시 없는 앱 2대의 요청·CPU·DB·메모리 |
| [exp-04-p2-w1-200rps-cloudwatch.png](../evidence/images/exp-04-p2-w1-200rps-cloudwatch.png) | 캐시 사용 시 같은 패널 비교 |
| [exp-05-p2-growth-html.png](../evidence/images/exp-05-p2-growth-html.png) | 고정 2대의 20→200→20 RPS |
| [exp-06-p3-scaling-html.png](../evidence/images/exp-06-p3-scaling-html.png) | Desired/InService/정상 대수 2→4→2 |
| [exp-07-p3-growth-cloudwatch.png](../evidence/images/exp-07-p3-growth-cloudwatch.png) | 성장·축소 중 요청·자원 사용 |
| [exp-08-p4-rds-failover-html.png](../evidence/images/exp-08-p4-rds-failover-html.png) | DB 읽기·쓰기 회복·발생기 실패 구분 |
| [exp-09-p4-valkey-failover-html.png](../evidence/images/exp-09-p4-valkey-failover-html.png) | 캐시 전환 중 읽기 연속성 |
| [exp-10-p4-backup-recovery-html.png](../evidence/images/exp-10-p4-backup-recovery-html.png) | 복구 기능·RPO/RTO·목표 미달 |
| [exp-11-checkov-static.png](../evidence/images/exp-11-checkov-static.png) | 실제 Checkov 집계 결과 |

`aws-architecture-target.xml`은 초기 draw.io 편집 참고 자료다. 최종 PNG와 같은 원본이라고 표시하지 않는다.

## CloudWatch 캡처 시간(KST)

| 이미지 | 절대 시간 창 | 실제 본 측정/관측 |
| --- | --- | --- |
| 03 P1 200 RPS | 2026-12-12 03:11~03:23 | 03:11:20~03:21:26 |
| 04 P2 200 RPS | 2026-12-12 13:38~13:50 | 13:38:46~13:48:51 |
| 07 P3 성장·축소 | 2026-12-12 14:48~15:28 | 공통 부하 14:49:30~15:07:35, 전체 약 15:26:27 종료 |

기존 P1 이미지의 종료 표시가 03:25인 경우에도 성능 분모는 위 실제 본 측정이다. CloudWatch 시간 창 전체를 k6 실행 시간으로 사용하지 않는다. UTC 화면은 KST보다 9시간 이르므로 JSON UTC와 변환해 대조했다.

대시보드의 ALB 요청/5xx/정상 대상, EC2/RDS CPU·DB 연결, 호스트 메모리, 캐시 노드 hit/miss·복제 지연을 사용했다. RequestCount 12,000/분은 약 200 RPS다. ASG 대수는 이미지 06의 로컬 상태 표본으로 확인한다. 노드 hit/miss를 앱 캐시 적중률로 표시하지 않는다.

## HTML 대응 시간(KST)

| 실험 | 관측 구간 |
| --- | --- |
| P0 S1 | 2026-12-12 02:01:43~02:11:44 |
| P1 S1 | 2026-12-12 02:45:41~02:55:48 |
| P2 고정 성장 | 2026-12-12 14:09:08~14:27:13 |
| P4 RDS | 2026-12-12 16:09:57~16:19:58 |
| P4 Valkey | 2026-12-12 16:34:29~16:44:30 |
| PITR 복구 | 2026-12-13 00:33:34~01:26:51 |

로컬 원본 HTML·JSON은 `.local/`에 보관하고 제출에는 캡처와 [정제한 수치](../evidence/report/2026-12-13-results.json)를 포함했다. 실패·누락·목표 초과는 사진과 표에서 그대로 보존했다. 반복 W1·W2·정합성은 수치 표를 사용해 캡처 중복을 줄였다.
