# 사용자 결정 대기 목록

살아있는 목록. 실제 **결정**이 나오면 해당 항목을 즉시 삭제한다(근거는 관련 로그/문서에
이미 남으므로 삭제해도 이력은 보존됨). "추후 논의/보류"라는 답만 받은 경우는 삭제하지 않고
"보류된 항목" 절로 옮겨 계속 유지한다.

## 결정 대기

*(존 분석 탭 "메인 캔버스 일반 마우스 휠(뷰 줌) 제거 여부" 결정 완료 — 2026-10-30
사용자 확정: **일반 휠(화면 줌)은 유지**, 원 편집과 연결된 기능(Alt+휠 반지름 조절)만
제거(원 편집 자체가 메인 캔버스에서 사라지며 자동 소멸). 상세: 에디션 워크트리의
`docs/specs/zone-analysis-tab-recipe-architecture-and-layout-2026-10-30.md`
(`D:/segmentation model-zone-analysis-tab/`) 3-3절.)*

- **R 분석 탭 — 블랍 삭제를 bbox가 아닌 블랍 모양 단위로 바꿀지(BUG-063)** — 2026-11-11
  zone-v1.17.0 검증에서 실측. 지금은 삭제한 블랍의 bbox 사각형을 통째로 지우기 때문에
  L자/대각선 모양 블랍을 지우면 그 사각형 안에 있던 다른 블랍도 같이 사라진다(이전
  버전부터 있었고, 브러시 영역이 삭제 대상이 되면서 만날 경로가 늘었다). 고치려면 세션
  파일의 삭제영역 저장 형식을 바꿔야 한다 — 진행 여부 결정 필요. 상세: `QA.md` BUG-063.
- **(비차단) 성능 개선 중 main 공유 파일 수정분을 main에도 반영할지** — 2026-11-12
  성능 설계(`docs/specs/perf-2026-11-11-design.md`) D4·D7이 `app/core/inference_engine.py`
  (main과 공유)를 고친다: D4 = `_colorize_and_blend`를 두 함수로 나눔(동작 동일),
  D7 = `refilter`의 블랍 min/max 계산을 전체 픽셀 `ufunc.at` 대신 블랍 bbox 국소 계산으로
  (결과 동일, 추론 탭 임계값 슬라이더도 빨라질 수 있음). 에디션에서만 고치면 다음 main→zone
  sync 때 충돌 가능성이 생긴다. ① 에디션에서만 ② main에서 먼저 고친 뒤 sync로 받기
  ③ 에디션에서 고치고 나중에 main에 별도 적용 — 구현 진행은 막지 않음(기본 ①).
  **2026-11-12 충돌 검토(리더)**: 지금 origin/main(`4ae5eae`)을 에디션(`06b0ea9`)에 시험 병합하면
  `inference_engine.py`는 **충돌 없이 자동 병합**된다(main의 유일한 변경 `1101e73`이 에디션에 이미
  같은 내용으로 들어와 있음). 충돌은 `release.ini`·`leader-log.md`·`tests/test_training_performance.py`
  3개뿐이고 이번 성능 작업과 무관(sync 때마다 나던 종류). 앞으로의 위험: main이 `refilter`·
  `_compute_blobs_and_filter`·`_colorize_and_blend`·`reblend`를 다시 고치면 그 함수에서 충돌 —
  이 파일의 main 변경은 최근 10회 중 4회가 이 함수들(오버레이·필터)이었고 마지막 변경은 2026-11-05.
  충돌이 나도 범위는 이 함수들 안이고 에디션 쪽 변경은 동작 동일(결과 비교 스크립트
  `scripts/check_perf_equivalence.py`로 재확인 가능).

- **main 기존 영문 번역 내부 불일치 4건** — 2026-10-28 존/R분석 탭 i18n 라운드에서
  전체 `app/core/i18n.py` 용어 일관성 감사 중 발견(이번 라운드 범위 밖이라 수정 안
  함): 같은 한국어 원문이 키마다 다른 영문으로 번역됨 — ① "선택" → `infer.select_file`
  "Select File…" vs `project_export.choose_path` "Choose save location" (Select/Choose
  혼용), ② "삭제" → `ui.delete` "Delete" vs `train.remove` "Remove", ③ "전체 초기화" →
  `train.clear_queue` "Clear All" vs `train.confirm_clear_title` "Clear Queue", ④
  "이미지 없음" → `infer.no_image_title` "No Image" vs `browser.no_images_title` "No
  Images". main에서 이 영문 문구들을 통일할지(통일 시 어느 쪽을 표준으로 할지) 사용자
  결정 필요. 상세: 에디션 워크트리의
  `docs/specs/zone-r-analysis-i18n-2026-10-28.md`(`D:/segmentation model-zone-analysis-tab/`)
  "리더 최종 감사" 절(별도 저장소 경로라 직접 링크 불가).

*(GitHub #22 "installer로 설치 시 기존 버전 있는지 체크 필요" — 2026-08-29 사용자 결정
완료: 확인 후 구버전 자동 제거+재설치, BUG-016(무인 제거 후 잔존파일)도 같이 고치기로
결정. 상세: [docs/specs/github-issue-22-and-16-followup-2026-08-29.md](specs/github-issue-22-and-16-followup-2026-08-29.md)
"GitHub #22" 절)*

*(참고 기록 — 결정 대기 아님) 상/하부 분석 탭 실사용 피드백(2026-10-03) 4번 — 우측
존별 비율 패널에 "퍼센티지 + 최대 blob 픽셀수" 2개만 우선 추가한다. 사용자 원문
"등등"이 구체적으로 어떤 추가 지표를 가리키는지 불명확해 임의로 확장하지 않음(YAGNI)
— 추가로 필요한 지표(예: blob 개수, AI 평균 점수 등)가 있으면 알려달라. 상세:
[docs/specs/zone-tab-fixes-2026-10-03.md](specs/zone-tab-fixes-2026-10-03.md) 4절.

*(참고 기록 — 결정 대기 아님) 상/하부 분석 탭 재설계(2026-10-01) "결과 분석 테이블"의
최대 blob 픽셀수 컬럼은 **지금은 픽셀 수만 표시**한다. 사용자가 추후 pixel-to-mm
해상도 계수를 제공하면 그때 mm 환산 컬럼/설정을 추가할 예정 — 계수가 없는 지금
미리 "단위 변환 프레임워크"를 만들지 않음(YAGNI). 상세:
[docs/specs/zone-tab-redesign-2026-10-01.md](specs/zone-tab-redesign-2026-10-01.md) 9절.

*(Zone 분석 탭 배치 모드 3종 저장 범위 결정 완료 — 2026-08-30 사용자 확정: **디스크에
저장돼 앱 재시작 후에도 남아야 함**(세션 메모리만으로는 부족). 사이드카 파일
위치/형식 설계는 후속 기획에서 진행. 상세:
[docs/specs/zone-analysis-tab-batch-modes-and-perf-2026-08-30.md](specs/zone-analysis-tab-batch-modes-and-perf-2026-08-30.md))*

*(GitHub #15/#12 라운드4 결정 2026-08-27 완료 — 아래 "완료된 결정" 절 참고)*

*(GitHub #2 관련 3건은 2026-08-20 사용자 확인 완료. 요청1은 exe 패키징 항목으로
편입, 요청2는 라운드 A+B 함께 진행 확정. 결과는
[docs/specs/voc-github-issues-2026-08-20.md](specs/voc-github-issues-2026-08-20.md)
"사용자 결정 — 전부 완료" 절에 기록됨)*

*(현재 없음 — 아래 2건은 리더가 GitHub 이슈 #13 원문을 직접 재확인해 결정 완료:
1) 신규 원 대표 중심은 "기존 원들의 평균 중심"으로 확정(기획 제안 그대로). 2) 요구사항4는
해석 A+B 병행 — 배치처리/팝업라운드트립의 중복 비례스케일 로직을 공용 헬퍼로 통합(A)
하면서 두 경로가 동일 결과를 내는지 검증(B)까지 함께 진행. 근거는
[docs/specs/zone-analysis-tab-github-issues-13-14-2026-08-27.md](specs/zone-analysis-tab-github-issues-13-14-2026-08-27.md)
"판단 2/4" 절 + `docs/agents/leader-log.md` 참고)*

## 보류된 항목

- **GitHub #5 "모델 탭 변경"** — 2026-08-20 사용자 결정: **보류(탭 구조 유지)**. 모델 탭을
  독립 탭에서 학습 탭 안 "+" 버튼→모달로 바꾸는 요청이었으나, `loaded_model`을 학습/
  라벨링(오토라벨링)/추론 3개 탭이 교차 참조해 파급이 크고 탭 기반 UI 설계 원칙과도
  충돌해 지금은 진행하지 않기로 함. 다른 우선순위 작업 먼저 진행. 상세:
  [docs/specs/voc-github-issues-round2-2026-08-20.md](specs/voc-github-issues-round2-2026-08-20.md)
  "#5" 절.
