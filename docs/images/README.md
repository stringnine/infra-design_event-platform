# AWS 아키텍처 그림 원본

## 실험 결과 이미지

P0~P4의 최소 촬영 목록·KST 시간대·HTML 링크는 [캡처 안내](../CAPTURE_GUIDE.md)를 따른다. 실험 사진은 이 폴더에 `exp-{번호}-{프로필}-{실험}-{종류}.png`로 저장한다. 기본 목록은 HTML 7장·CloudWatch 3장이다. 사진은 사용자가 촬영하며, 실제 파일 확인 후 보고서에서 상대 경로로 사용한다.

[아키텍처 문서](../ARCHITECTURE.md)의 최종 사용 이미지는 사용자가 확정한 `campus link-architecture.png`다.
기존 `aws-architecture-target.xml`은 편집용 초안이며 최종 PNG와 동일한 원본이라고 간주하지 않는다.
AWS에 실제 배포한 구성이나 성능·장애 실험 결과를 나타내는 그림은 아니다.

| 파일 | 용도 |
| --- | --- |
| [campus link-architecture.png](campus%20link-architecture.png) | 사용자가 확정한 최종 이미지. README·아키텍처 문서·보고서 삽입용 |
| [aws-architecture-target.xml](aws-architecture-target.xml) | 기존 초안의 mxGraphModel. 다이어그램 편집 창에 붙여넣기 |

## draw.io에서 열기

기존 초안 XML로 시작하려면 [draw.io](https://app.diagrams.net/)에서 다음 순서를 따른다.

1. VS Code 등에서 `aws-architecture-target.xml`을 열고 **파일 내용 전체**를 복사한다.
2. draw.io의 새 빈 다이어그램에서 **더 보기(···) → 편집 → 다이어그램 편집...**을 연다. 기본 메뉴 UI에서는 **기타/Extras → 다이어그램 편집/Edit Diagram**에 있다.
3. 입력창의 기존 XML 전체를 교체하고 **적용/Apply**을 누른다. 추가·교체 옵션이 보이면 **기존 그림 교체**를 선택한다.
4. 생성된 그림을 확인하고 `.drawio`로 저장한다. XML을 일반 캔버스에 바로 붙여넣지 않는다.

## 수정·이미지 내보내기

최종 그림을 수정할 때는 사용자가 편집한 draw.io 원본에서 PNG를 다시 내보내 `campus link-architecture.png`를 갱신한다.
기존 초안 XML을 갱신하려면 다이어그램 편집 창의 `mxGraphModel` 내용을 `.xml` 파일에 저장한다.

**파일 → 내보내기 → PNG**에서 라이트·흰 배경을 선택한다. 보고서에서 확대할 필요가 있으면 2×를 사용할 수 있다.
벡터 그림이 필요하면 SVG로 내보낸다. 현재 저장소에는 PNG만 내보내 확인했다.
PDF 생성 후에는 한글·아이콘·연결선이 잘리지 않고 포함됐는지 별도로 확인한다.

`docs/REPORT.md`에서 사용할 상대 경로 예시는 다음과 같다. 실제 보고서는 아직 작성하지 않았다.

```markdown
![AWS 목표 아키텍처](images/campus%20link-architecture.png)
```

## 그림의 해석과 확인 범위

아래 검증 내역은 기존 초안 제작 당시 기록한 것이다.

- 서울 리전, VPC 1개, AZ 2개, Public·Private App·Private Data 서브넷 각각 2개다.
- ALB는 두 Public Subnet에 걸친 **논리 자원 1개**다. NAT Gateway는 AZ별 1개씩 총 2개다.
- EC2는 기본 2대·최대 4대의 ASG다. 그림에는 기본 2대와 각 서버의 프론트·백엔드 컨테이너를 표시했다.
- 두 앱은 같은 RDS Primary와 Valkey Primary를 사용한다. RDS Standby는 읽기 대상이 아니며 장애 전환 뒤 역할이 바뀔 수 있다.
- 오른쪽 운영 서비스 패널은 관련 서비스 목록이며, 서비스 간 연결선을 모두 그린 네트워크 배선도가 아니다.
- `t3.small`은 후보, CIDR·AZ 배치는 예시다. DB·캐시 사양·엔진 patch, TLS·인증서는 배포 전에 확정한다.
- AWS4 도형을 사용하는 XML 원본이다. 공식 mxfile XSD·ID와 연결 참조 검사, 두 XML의 그래프 일치 검사를 통과했다.
- draw.io 편집기에 XML을 적용해 도형 123개·커넥터 16개와 AWS 아이콘 표시를 확인했다. PNG를 실제 내보내 한글·배치·범례를 확인했다.

아이콘 출처와 사용 근거는 [THIRD_PARTY.md](../../THIRD_PARTY.md)에 기록했다.

![AWS 목표 아키텍처](campus%20link-architecture.png)
