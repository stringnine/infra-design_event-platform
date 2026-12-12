# 제출 파일 안내

과제 안내의 제출 항목은 PDF·Markdown 보고서, 전체 소스, 증빙 캡처, AI 활용 기록과 오픈소스 출처다. 본문 10~30쪽은 캡처·부록을 제외한 권장 분량이다. 최종 보고서는 핵심 설명과 결과 표·대표 캡처로 구성했다.

| 제출 요소 | 위치 |
| --- | --- |
| 보고서·직접 참조한 구축 안내 | [REPORT.md](REPORT.md), [REPORT.pdf](REPORT.pdf), [INFRASTRUCTURE.md](INFRASTRUCTURE.md) |
| 소개·구성·주요 수치·실행 방법·공개 저장소 | [루트 README](../README.md) |
| 인프라·예시 입력·provider lockfile | `infra/terraform/` |
| 프론트·백엔드 전체 소스·의존성 lockfile·Gradle Wrapper | `app/` |
| 서버 설정·실행기·테스트·PR CI | `config/`, `scripts/`, `tests/`, `.github/`, `docker-compose.yml` |
| 아키텍처·실험·정적 분석 이미지와 정제한 결과 | [evidence/](../evidence/README.md) |
| 시나리오별 대응·전후 수치·포스트모템 | 보고서 5~6장에 수록. `docs/*TEST.md`는 저장소 참고 문서로만 제공 |
| AI 활용·실제 오류·수정·확인 | [ai-log.md](../ai-log.md) |
| 외부 코드·라이브러리·이미지 출처 | [THIRD_PARTY.md](../THIRD_PARTY.md) |

`scenarios/` 같은 별도 폴더명은 안내서의 구성 예시다. 시나리오 기록은 보고서와 각 실험 문서에 수록했다. 시연 영상은 권장 항목이다.

## ZIP 구성

압축 파일명은 `32204459_지현구_최종과제.zip`을 사용한다. 코드·문서·상대 경로 이미지를 함께 넣어 PDF와 Markdown을 모두 확인할 수 있게 한다. 현재 폴더 전체를 그대로 압축하지 않고 공개 대상 파일만 포함한다.

`docs/`에는 `REPORT.md`, `REPORT.pdf`, 보고서가 직접 링크한 `INFRASTRUCTURE.md`만 넣는다. 나머지 요구사항·실험 실행 안내·캡처 안내 Markdown은 저장소에 보관하고 ZIP에서 제외한다. 제출용 복사본의 README·구축 안내·증빙 문서에서 제외한 안내 문서 링크는 고정 커밋의 GitHub 링크로 연결한다. 보고서 Markdown과 PDF는 저장소 파일 그대로 포함한다.

제외 대상은 `no-push/`, `.local/`, `.git/`, `.terraform/`, `.gradle/`, `node_modules/`, build/dist/cache, 실제 `.env`·tfvars·State·plan·인증 파일·개인 키다. `.env.example`, `.tfvars.example`, provider/의존성 lockfile과 Gradle Wrapper는 포함한다. 공개 캡처에서는 키·계정·IP를 가린다.

PDF에는 이미지가 내장된다. Markdown은 `../evidence/images/` 상대 경로를 사용하므로 해당 이미지도 ZIP에 함께 넣어야 한다. PDF/Markdown의 내용과 그림이 일치하는지 확인하고 LMS 과제 게시물의 마감·업로드 규칙으로 제출한다.
