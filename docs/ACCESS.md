# 운영자 IP 제한 접속

배포 서비스는 ALB HTTP 80에 집·카페의 공인 IPv4 /32 두 개를 허용한다. EC2·DB·캐시는 직접 공개하지 않았다. AWS CLI 로그인 권한과 웹 TCP 접속 허용은 별개다.

카페에서 집으로 이동했을 때 집 IP가 기존 단일 허용 목록에 없어 웹/API TCP 연결이 timeout됐다. 카페 항목을 보존하고 집 항목을 Terraform 입력에 추가해 plan 검토·apply 후 집에서 HTTP 200과 표식 준비 PASS를 확인했다. 양쪽 네트워크를 같은 시각에 시험한 결과로 확대하지 않는다.

## 변경 방법

공인 IP가 바뀌면 운영자가 새 주소를 확인하고 보호된 `.local/lab.tfvars`의 `allowed_ingress_cidrs`를 갱신한다. 전체 인터넷을 허용하는 CIDR로 대체하지 않는다.

```bash
cd /c/dev/32204459
export AWS_PROFILE=event-lab
export AWS_DEFAULT_REGION=ap-northeast-2
export AWS_PAGER=""
unset TF_DATA_DIR
python scripts/infra/plan_access.py
```

P4를 유지하는 접근 변경 전용 plan이며 자동 apply하지 않는다. `.local/lab-p4-access-plan.txt`에서 지정한 ingress 변경만 있는지 검토한 뒤 운영자가 saved plan을 적용한다. DB·캐시·ASG·이미지·데이터 변경이 섞이면 함께 적용하지 않는다.

실제 IP·원본 tfvars·State·plan은 공개/제출하지 않는다. 캡처는 계정·IP를 가리고, HTTP의 전송 암호화 부재를 IP 제한으로 해결했다고 해석하지 않는다.
