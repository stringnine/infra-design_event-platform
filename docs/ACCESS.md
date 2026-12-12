# 장소별 웹 접근 허용

현재 HTTP 실험은 ALB 보안그룹의 허용 공인 IPv4 목록을 사용한다. 장소 이동 후 집 IP가 기존 단일 /32에 포함되지 않아 TCP 80 연결이 timeout됐다. 웹 연결과 AWS CLI 계정 인증은 별개다. 당시 표식 context/intent가 없으므로 신청 POST 전에 정원 사전 GET에서 멈춘 상태였다.

기존 카페 IP /32를 보존하고 사용자가 checkip.amazonaws.com으로 저장한 집 공인 IPv4 /32를 `.local/lab.tfvars`의 allowed_ingress_cidrs에 추가했다. 원본 입력의 비공개 백업과 전후 해시·개수 기록을 `.local/`에 보존했다. 실제 IP·tfvars·State·plan은 커밋하지 않는다. 이 파일 수정만으로 AWS 규칙이 변경되지는 않는다.

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR
python scripts/infra/plan_access.py
```

현재 P4를 유지하는 접근 변경 전용 plan이다. 기존 캐시 토큰은 자식 환경으로만 전달하며 웹사이트나 노드에 접속하지 않는다. 웹 접근이 차단된 상태에서도 AWS CLI 권한으로 실행할 수 있다. 출력은 `.local/lab-p4-access.tfplan`, `.local/lab-p4-access-plan.txt`, `.local/lab-p4-access-preparation.json`이다.

현재 입력에서 예상한 실제 자원 변경은 집 IP의 HTTP 80 ingress 규칙 1개 추가이며 기존 카페 규칙·DB·캐시·ASG·이미지·데이터는 유지한다. 다른 변경이 나오면 함께 적용하지 말고 상세 검토한다. saved plan 검토 후 운영자가 별도 apply한다. 계획 생성 자체는 AWS 자원 변경을 수행하지 않는다.

반영 후 집에서 /healthz와 공개 API의 HTTP 200을 확인하고 표식 준비를 이어간다. 카페의 기존 IP는 유지했지만 양쪽 네트워크의 현재 접속 성공을 에이전트가 실제 검증한 것은 아니다. 카페나 집의 공인 IP가 나중에 바뀌면 새 IP 확인과 허용 목록 갱신이 필요하다. 전체 인터넷에 공개하는 방식으로 대체하지 않는다.

접근 변경 plan 캡처는 필수가 아니다. 기존 timeout 로그와 허용 후 HTTP 200, 보안그룹 규칙을 공개용으로 정리하면 허용/거절 검증 자료로 활용할 수 있다. 원본 계정/IP는 제출본에서 가린다. 표식 신청은 실제 전송 전이므로 접속 복구 후 mark를 실행하고 status를 이어간다.
