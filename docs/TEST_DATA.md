# 배포 환경 가상 데이터

로컬 Python 실행기에서 배포된 API·SSM DB 터널을 사용해 AWS RDS에 자료를 생성했다. 프론트 파일이나 로컬 PostgreSQL에 넣는 방식이 아니다. prod 자동 seed는 사용하지 않고, 관리자 승격·일괄 계정과 행사 생성은 운영자 도구로 분리했다.

## 생성 방식과 실제 수량

1. 배포 API로 가상 관리자·첫 일반 사용자를 가입시키고 로그인을 확인했다.
2. 현재 정상 앱 노드를 경유한 SSM 터널로 비공개 RDS에 연결했다.
3. 전용 `event_app` 역할로 지정 관리자만 승격하고 일반 사용자를 일괄 추가했다.
4. 관리자 API로 행사 20개를 생성하고 캐시 무효화·상세·정원을 확인했다.

일반 사용자 3,000명과 관리자 1명, 행사 20개다. `loadv1` 식별자를 붙여 가상 자료를 구분했다. 행사 1~18은 조회·중복 검증, 19는 W2(정원 1,000), 20은 정원 경쟁(정원 50)에 사용했다. 준비 직후 신청은 0건이며 도구가 기존 신청을 삭제하거나 카운터를 초기화하지 않는다.

가상 사용자의 BCrypt 해시는 첫 API 가입 결과를 DB 안에서 복사했다. 이는 회원가입 성능 측정이 아니다. 터널은 로컬 15432를 사용하지만 서버 이름은 실제 RDS 주소로 유지해 `verify-full` TLS를 적용했다. DB master·JWT 키를 데이터 도구에 전달하지 않는다.

W2·정합성 뒤 신청은 551건, RDS 전환 뒤 668건이었다. 복구 표식 반영 후 원본은 671건이다. PITR은 시점상 670건을 복원했고 별도 복구 쓰기 1건을 확인했다. 원본과 복구 DB의 같은 최종 건수를 동일 데이터라는 뜻으로 해석하지 않는다.

## 재현 명령

AWS 인증·허용 IP·정상 앱·DB 역할 준비 뒤 저장소 루트 Git Bash에서 실행한다.

```bash
# 창 A: 설정 준비와 DB 터널
python scripts/data/prepare_lab_data.py prepare
powershell.exe -NoProfile -Command "python scripts/data/prepare_lab_data.py tunnel"
```

```bash
# 창 B: 실제 API·DB 쓰기
python scripts/data/prepare_lab_data.py seed --confirm-write
```

터널 창은 DB 작업 중 유지하고 끝나면 Ctrl+C로 종료한다. 재실행은 기존 자료의 신원·권한·내용을 대조하며 임의 덮어쓰기나 자동 POST 재시도하지 않는다. 기존 신청이 있으면 빈 상태로 간주하지 않는다. 결과·가상 계정 비밀번호는 `.local/load-data/`에만 보관하고 제출에는 [수량·검증 집계](../evidence/report/2026-12-13-results.json)를 사용한다.
