# 기획 (Planning) 로그

## 2026-11-10 — R 분석 탭: ROI 선택+삭제 / 블랍 선택+삭제

### 배경
사용자 요청 원문: "roi는 선택시 지울 수 있는 기능을 만들어줘. blob을 선택할 수
있는 기능도 만들고 roi도 선택할 수 있게 만들면 좋겟어." 리더가 코드를 조사해
사용자에게 재확인·승인받은 범위: ① ROI(사각형 1개)를 클릭하면 "선택됨" 상태로
시각 강조되고 Delete/Backspace로 삭제(삭제 시 재검출 트리거). ② Zone 탭의 블랍
삭제(클릭=즉시삭제, 선택 단계 없음)와 달리 R 탭은 "선택 → 강조 표시 → Delete
키로 삭제" 흐름 — ROI/블랍 둘 다 동일한 "선택 후 삭제" 패턴. 이 범위는 이미
사용자 승인 완료 상태라 재확인 없이 세부 스펙화만 진행.

### 한 일
- `app/widgets/r_roi_canvas.py`(전체), `app/widgets/zone_canvas.py`(전체,
  대조군), `app/tabs/r_analysis_tab.py`(전체), `app/core/r_analysis_metrics.py`,
  `app/core/zone_metrics.py`, `app/core/zone_state_store.py`,
  `app/core/r_cell_store.py`, `app/widgets/brush_toolbar.py`,
  `app/widgets/overlay_viewer.py`(`set_highlight_rect` 확인), `app/widgets/
  icons.py`를 직접 읽고 과제 지시문의 모든 조사 요구사항을 코드로 재확인.
- **핵심 발견 1(모드 설계)**: 지시문이 "신규 `blob_select` 모드 vs 기존 모드
  안에서 구분" 두 옵션 비교를 요구했는데, 조사 결과 **신규 모드 없이 기존
  `mouseReleaseEvent`의 "드래그가 `_MIN_CREATE_PX`보다 작아 ROI 생성 취소"
  분기**(이미 존재하는 클릭-vs-드래그 판정 메커니즘)에 블랍 히트테스트를 끼워
  넣는 쪽이 압도적으로 낫다고 판단 — ROI 생성 드래그의 실시간 미리보기(마우스
  이동마다 사각형이 자라는 피드백)를 깨지 않고, `_edit_cluster`에 새 토글
  액션을 추가하지 않아 `r_analysis_tab.py`의 `_build_center_panel()`/
  `_position_overlays()`(2026-11-09 BUG-050 재점검으로 막 안정화된 3클러스터
  최소폭 공식)에 손을 대지 않는다. 삭제도 새 버튼 없이 Delete/Backspace
  키보드만 제공(접근성 트레이드오프는 있으나 Zone의 원 삭제도 버튼 없이
  Delete+우클릭 메뉴뿐이었던 선례와 일치, 폭 예산 리스크 회피가 우선이라고
  판단) — 권장안으로 직접 결정, `decisions-needed.md` 등록 없음.
- **핵심 발견 2(블랍 데이터 모델, 지시문에 없던 내용 — Zone 패턴을 그대로
  복붙하면 생기는 회귀를 발견)**: Zone의 `removed_blob_ids`(정수 라벨 id
  집합)는 `set_blob_data()`가 타겟 클래스 전환/재추론 시에만 호출돼 라벨 id가
  안정적으로 유지된다. 반면 R 탭의 `set_detected_mask()`는
  `_on_settings_changed()`(threshold/분모/스펙/자동검출 체크박스 — 분모만
  바꿔도!) 경로로 매번 재호출됨을 `r_analysis_tab.py` 직접 추적으로 확인 —
  Zone의 "라벨 id 집합" 패턴을 그대로 쓰면 블랍 1개를 지운 뒤 아무 설정이나
  하나만 바꿔도 삭제 이력이 증발하는 심각한 회귀가 된다. 해결책으로 삭제를
  라벨 id가 아니라 **이미지 좌표 바운딩박스 목록**(`removed_blob_regions`)으로
  영속화하도록 설계 변경 — 좌표는 재검출로 라벨맵이 바뀌어도 불변이라 안전.
  정확도 트레이드오프(다른 threshold 재검출 시 그 박스 안에 무관한 새 블랍이
  생기면 함께 가려질 수 있음)는 명시적으로 문서화하고 YAGNI로 지금은 감수 —
  Zone 자신의 `_paint_removed_blobs()`도 "정확한 블랍 모양이 아니라 bbox
  근사"라고 이미 인정하고 있어 같은 수준의 근사를 데이터 모델에도 적용하는
  것이 기존 관례와 일치한다고 판단.
- **핵심 발견 3**: `effective_mask()`의 기존 P0 성능 캐시(브러시 스트로크
  증분 재생, 2026-10-27 도입)가 `_detected_mask`의 **identity**(`is`) 비교로
  유효성을 판단하는데, 블랍 삭제를 단순히 `detected_mask & ~delete_mask`로
  매번 새 배열을 만들어 넘기면 identity가 항상 깨져 이 캐시가 무력화된다(매
  커밋마다 전체 재생 — 성능 회귀). "검출+블랍삭제 반영 기저 마스크"를
  `_deleted_blob_regions` 개수가 바뀔 때만 재계산해 캐시하는 `_base_mask()`
  계층을 추가 설계 — 삭제가 하나도 없는 일반적인 경우(대다수 사용자)는
  `_detected_mask`를 그대로 반환해 기존 동작/성능에 회귀가 없도록 함.
- 선택 상태(`_roi_selected`/`_selected_blob_id`)는 undo 스택/세션 JSON 양쪽에
  **포함하지 않음**으로 결정 — Zone의 `_selected_id`/`_highlighted_zone`도
  undo/영속 대상이 아닌 선례와 동일 결론(지시문이 명시적으로 확인을 요청한
  지점). 이미지/셀 전환 시 자동 해제도 Zone의 `set_blob_data()` 선택 리셋과
  동일 패턴으로 명시.
- 삭제된 블랍 위에 브러시로 다시 그리면 복원되는지(지시문이 요구한 엣지케이스
  확인)는 `zone_metrics.apply_manual_strokes()`가 "마지막 스트로크가 항상
  우선"하는 수학임을 코드로 확인해 해결 — effective_mask() 적용 순서를
  "기저(검출+삭제 반영) → manual_strokes"로 고정하면 draw 스트로크가 자동으로
  되살려줌, 별도 특수처리 불필요.
- `removed_blob_ids`가 면적 비율 계산에 반영되는 경로(지시문 질문)는 Zone과
  R이 근본적으로 다름을 확인: Zone은 `zone_metrics.zone_stats()`로 존별
  면적비를 계산하지만 R은 `r_analysis_metrics.contour_area(effective_mask())`
  단일 합계(`cell_rollup()`)뿐이라 "제외"는 그냥 `effective_mask()` 자체에서
  True 픽셀이 줄어드는 것으로 충분 — 별도 집계 로직 분기 불필요.
- i18n은 새 키 신설 없이 기존 `r.tool_roi_tip` ko/en 문구만 신규 동작을
  반영하도록 갱신 제안(저리스크, 선택 사항).
- `_edit_cluster` 폭 변화 우려(지시문이 명시한 BUG-050/051 민감도) — 핵심
  발견 1의 결정(신규 버튼 없음)으로 **원천적으로 해소**: 이번 라운드는
  `_build_center_panel()`/`_position_overlays()`를 전혀 건드리지 않음.
- 스펙 문서 신설: [docs/specs/r-analysis-tab-roi-blob-select-delete-2026-11-10.md](../specs/r-analysis-tab-roi-blob-select-delete-2026-11-10.md)
  — 설계 결정 7개(모드/판정순서/데이터모델/캐시통합/삭제디스패치/시각표시/
  undo+세션범위) + 영향파일별 구체 변경사항(필드/메서드/시그널 신규·수정
  목록) + 엣지케이스 7건 + 검증체크리스트 12개 + 실행순서(단일 구현
  에이전트 순차 권장, 같은 파일에 핵심 로직이 몰려 있어 병렬 분리 시 충돌
  위험이 더 크다고 판단).
- `docs/roadmap.md`에 신규 절 "R 분석 탭 — ROI 선택+삭제 / 블랍 선택+삭제
  (2026-11-10 요청)" 추가(핵심 설계 결정 요약 + 구현/검증 체크박스).
  `docs/decisions-needed.md`는 갱신하지 않음 — 모든 설계 재량 사항을 위에서
  근거와 함께 직접 결정했고, 기술 선택지 사이에 실측 근거가 필요한 스파이크
  대상 지점도 없음(순수 알고리즘/상태관리 설계).
- 코드는 건드리지 않음 — Write/Edit는 스펙 신설 1건, `roadmap.md`, 본 로그
  갱신에만 사용. 작업 전 `git status` 확인(이 워크트리는 `feature/
  zone-analysis-tab` 브랜치 전용) — 이번 작업과 무관한 기존 상태는 건드리지
  않음.

### 상태
완료 — 다음: 리더가 디자인 에이전트(선택 강조 색/굵기는 기존 `_COLOR_SELECTED`/
Zone 선례 재사용이라 사전 Artifact 목업 생략 권장, 구현 완료 후 실물로 1차
가독성 검토만 요청)와 구현 에이전트(단일 에이전트 순차: ① `r_roi_canvas.py`
데이터모델+캐시 → ② 마우스/키보드 통합 → ③ 렌더링 → ④ `r_analysis_tab.py`
배선 → ⑤ `i18n.py` 문구, ⑤는 언제든 병렬 가능)에 위임. 결정 대기 없음 —
바로 구현 착수 가능.

---

## 2026-11-02 — 레이아웃 미세조정 + 오버레이 토글 버튼 + 바깥쪽 클릭 선택해제 (5건)

### 배경
사용자가 스크린샷 목업으로 UI/기능 변경 5건을 제시, 리더가 이미 코드 레벨
근거(파일:line)를 전부 조사해 사용자 확인까지 받고 위임한 작업 — 재조사 없이
확인된 범위를 그대로 스펙화하는 것이 이번 작업 범위. ① "현재 이미지만 추론"
버튼을 "추론 실행" 옆으로 ② 브러시 도구 ↔ 오버레이 불투명도 같은 행 ③
AI신뢰도/픽셀threshold 라벨 재노출(2026-10-30에 툴팁으로 축소됐던 것 원복) ④
오버레이 보기/숨기기 토글 버튼 + F 단축키 ⑤ "바깥쪽" 클릭 시 선택 해제.

### 한 일
- 리더가 제시한 라인번호·동작 서술을 전부 코드 직접 대조로 재확인 — 5건 모두
  일치, 허위/누락 없음(`zone_analysis_tab.py` `toolbar_row1`/`toolbar_header`/
  `opacity_row` 블록, `zone_canvas.py` `mouseReleaseEvent`/`_zone_index_at`/
  `zone_clicked` 시그널, `i18n.py` 기존 키 2쌍).
- **4번 조사 중 발견한 핵심 선례**: `app/tabs/r_analysis_tab.py` 289~295행이
  이번에 Zone 탭에 요청된 것과 **완전히 동일한 기능**(QAction 체크 가능 눈
  아이콘 토글 + `overlay_toggle_requested.connect(toggle)` 양방향 동기화 +
  툴팁에 "[F]" 표기)을 이미 구현해 두고 있었음을 확인 — Zone 탭 구현의 거의
  완성된 참고 템플릿으로 스펙에 그대로 인용. `app/resources/icons/eye.svg`도
  이미 존재(라벨링 탭이 가시성 토글로 사용 중) — 신규 아이콘 조사/제작 불필요.
- **4번 "BrushToolbar 공유 위젯 편입 여부" 결정 필요 지점을 사용자에게 묻지 않고
  권장안으로 해소**: (1) `BrushToolbar` 클래스 docstring의 "동작까지 완전히
  통일된 공통 도구만" 원칙, (2) R 분석 탭이 이미 같은 토글을 공유 위젯이 아니라
  로컬 QAction으로 구현한 선례, (3) 2026-10-27 공유 위젯 추출 기획 로그의
  명시적 YAGNI 결정("bucket-fill/select/clear/auto-label/eye/fullscreen 전부
  공유 위젯 밖") — 3가지 근거가 모두 "Zone 탭 전용 로컬 액션"을 가리켜
  `docs/decisions-needed.md`에 등록하지 않음(지시사항대로 합리적 기본안을 바로
  제시).
- 1·2·3번이 같은 `_build_ui()` 블록을 공유함을 확인해 한 커밋으로 묶어 BUG-021
  폭 측정을 1회만 통합 수행하도록 실행 순서를 설계. 2번(`_edit_toolbar` 이동으로
  `ckpt_card` 폭 감소)과 3번(라벨 추가로 폭 증가)이 상쇄 관계지만 **정확한 수치는
  실측 없이 알 수 없음**을 명시(2026-10-30 스펙도 동일한 불확실성을 인정했던
  선례와 같은 판단).
- **기존 회귀 테스트와의 충돌을 사전에 발견**: `tests/test_zone_layout_compact_2026_10_30.py`의
  `test_ckpt_card_is_single_row_no_second_toolbar_layout()`이
  `tab._edit_toolbar.parentWidget() is ckpt_card`를 단언하는데, 2번 적용 시 이
  단언이 반드시 깨짐 — 구현 범위에 이 테스트 수정을 명시적으로 포함시킴(놓치면
  기존 테스트 스위트가 실패).
- 5번은 `zone_clicked.connect()` 호출부가 `zone_analysis_tab.py` 667행 1곳뿐임을
  grep으로 확인해 "기존 구독자 영향" 회귀 위험이 실질적으로 거의 없음을 확정.
  `-1` emit 조건이 "원이 1개 이상 존재할 때"로 한정돼야 함(원 0개일 때 기존
  불변식 유지)을 명시 — 사용자 요청 설명과 2026-10-30 스펙의 기존 불변식이
  정확히 일치함을 교차 확인.
- 스펙 문서 신설: [docs/specs/zone-analysis-tab-layout-and-overlay-toggle-2026-11-02.md](../specs/zone-analysis-tab-layout-and-overlay-toggle-2026-11-02.md)
  — 5건 각각 현재상태/변경방향/영향파일/회귀위험 + 디자이너·구현자 역할분담
  (같은 파일 동시 Edit 금지, 5번만 완전 병렬 가능) + 실행순서 + 검증체크리스트
  9개 + 리더 보고사항.
- `docs/roadmap.md` "상/하부 분석" 절에 신규 하위절 추가(5건을 3개 체크박스
  단위로 그룹화 — 5 / 1+2+3 / 4).
- `docs/decisions-needed.md`는 갱신하지 않음 — 4번 질문을 권장안으로 직접
  해소했고 다른 4건은 결정 대기 지점이 없음.
- 코드는 건드리지 않음 — Write/Edit는 스펙 신설 1건, `roadmap.md`, 본 로그
  갱신에만 사용. 작업 시작 전 `git status` 확인 — 기존 uncommitted 변경
  (`CLAUDE.md`, `docs/agents/design-log.md`, `.codex/`, `.worktrees/`,
  `AGENTS.md`, `data/annotations/`, `graphify-out/`)은 이번 작업과 무관해
  건드리지 않음.

### 상태
완료 — 다음: 리더가 디자인 에이전트(1·2·3번 배치 목업, 4번 토글 버튼 위치)와
구현 에이전트(5번 `zone_canvas.py` 단독 즉시 착수 가능, 1~4번은 목업 확인 후)에
위임. 결정 대기 없음 — 바로 진행 가능.

---

## 2026-10-30 — "원 설정" 아키텍처 전환 + 레이아웃/성능 개선 (8건, 2건 설계 번복)

### 배경
사용자가 Zone 분석 탭 개편 요구사항 8건(3번이 하위 3항목 포함해 실질 9개
변경 단위)을 제시. 리더가 사전 조사(코드 레벨 근거, file:line)를 제공하며
위임: ① 체크포인트/AI신뢰도/픽셀threshold/편집툴바 2행→1행 통합(BUG-021
재발 방지 전제) ② 우측 원목록:존비율 패널 stretch 1:1→1:2 + 좌우 폭 상한
완화 ③ 원 편집을 메인 캔버스에서 완전히 제거하고 기존 "원(Zone) 설정..."
모달(`ZoneRecipeDialog`)을 유일한 편집 창구로 통합(핵심) + 메인 캔버스
휠/Alt+휠 제거 + 모달 "적용" 시 레시피 저장 확인 팝업 신설 ④ 모달에서
링/중심부 영역 직접 클릭 네이밍 ⑤ "바깥쪽" 존을 화면/Excel/계산 전부에서
완전 제거 ⑥ "전체 결과 보기" QThread 비동기화 ⑦ BUG-040 잔여 지연(462ms)
추가 완화 ⑧ "현재 이미지만 추론" 버튼 신규. 3번·5번은 각각 2026-10-01/
2026-10-29에 **의도적으로 내린 설계 결정을 사용자가 이번 요청으로 번복**
하는 것임을 리더가 사전에 명시.

### 한 일
- 리더의 사전 조사(파일:line 단위)를 전부 코드 직접 대조로 재검증. 8건
  모두 `app/tabs/zone_analysis_tab.py`/`app/widgets/zone_canvas.py`/
  `app/widgets/zone_recipe_dialog.py`/`app/core/zone_metrics.py`/
  `app/core/zone_recipe_store.py`/`app/core/zone_state_store.py`를 전체
  또는 해당 구간 직접 읽고 확인(허위/누락 없음 확인, 사전 조사와 전부
  일치).
- **핵심 발견 1(3번, 사전 조사에 없던 내용)**: `zone_canvas.py`의
  "원편집(circle) 모드"는 드래그 편집(생성/이동/반지름조절)과 "드래그
  없는 클릭 → 존/블랍 클릭 조회"(`zone_clicked`/`blob_clicked` emit,
  요청4 블랍 정보 표시가 이 경로에 얹혀 있음)를 **같은 모드로 겸하고
  있음**을 확인 — "메인 캔버스에서 원편집 제거"가 단순 액션 비활성화가
  아니라 **편집/조회 분리 리팩터링**임을 특정. 조회 기능(존 하이라이트,
  블랍 정보)은 사용자가 "뷰는 된다"고 한 것과 일치해 메인 탭에 유지해야
  함 — 역호환 플래그(예: `set_editing_enabled`)로 모달(기본값 유지)과
  메인 탭(신규로 끔)을 분기하는 설계를 제시.
- **핵심 발견 2(3번, 사전 조사에 없던 내용)**: `_on_open_recipe_dialog()`가
  "교체 확인" 팝업은 현재 캔버스의 원 유무로 띄우면서도, 모달 자체
  (`ZoneRecipeDialog.__init__` → `_load_most_recent()`)는 **디스크의 가장
  최근 레시피 파일**로 시작하지 현재 화면의 실제 원을 반영하지 않음을
  확인. 메인 캔버스 편집이 아직 가능했던 지금까지는 무해했지만, 모달이
  유일한 편집 창구가 되는 3번 적용 후엔 "직전에 조정한 원이 모달을 다시
  열면 사라져 보인다"는 실사용 흐름 파손이 됨 — **3번의 필수 동반 수정**
  (선택사항 아님)으로 `_on_open_recipe_dialog()`가 이미 들고 있는
  `existing` circles를 모달 생성자에 전달하도록 설계.
- **핵심 발견 3(5번)**: `zone_blob_stats()`의 `zone_name = "미분류"` 폴백
  (208행)이 기존엔 존들이 전체 이미지를 파티션해 **도달 불가능한
  죽은 코드**였음을 확인 — 바깥쪽 존을 제거하면 원 밖에 그려진 블랍이
  이 폴백에 자동으로 떨어져, 신규 분류 로직 없이 "미분류" 처리가 자연스럽게
  의미를 갖게 됨(설계 시너지, 사전 조사에 없던 발견).
- 4번(직접 네이밍)의 기술적 전제를 확정: "클릭 좌표가 속한 존 인덱스"는
  `ZoneCanvas._zone_index_at()`이 이미 계산하고, 존 인덱스가 반지름
  오름차순 원 리스트의 같은 인덱스와 1:1 대응함을 `_recompute_zones()`의
  기존 사용 패턴(`circles_raw[zone_index][0]`)으로 확인 — 5번(바깥쪽 제거)이
  먼저 적용되면 이 매핑이 예외 없이 항상 성립해 4번 구현이 단순해짐(현재는
  바깥쪽만 원이 없어 예외 처리가 별도로 필요: `_prompt_rename_outer_zone()`).
  정확한 클릭→UI 인터랙션은 디자이너 재량으로 남김.
- 1번(레이아웃 병합)은 "압축 없이 그냥 합치면 BUG-021 재발"이라고 판단 —
  구체적 압축 5가지(신뢰도/threshold 라벨 제거해 아이콘+툴팁화, 고정
  추론방식 라벨을 버튼 툴팁으로 이동, 3번 적용 후 circle 액션 자동 소멸,
  체크포인트 파일명 라벨 elide, `_lbl_model_info`/`_lbl_ckpt_badge` 중복
  검토)을 스펙에 명시하고, 구현자가 BUG-021 검증 때와 동일한 방법
  (`minimumSizeHint().width() <= 1280` 오프스크린 측정)으로 직접 회귀
  여부를 측정하도록 체크리스트화.
- 3번의 "메인 캔버스 일반 휠(뷰 줌) 제거"는 사용자 원문이 명확하지 않아
  (Alt+휠은 원편집 소멸로 자동 해소되지만 일반 휠은 브러시/블랍삭제/pan
  포함 전체 모드의 공용 기능) 리더 판단대로 "기본 가정=완전 제거"로 구현
  착수는 가능하게 하되, 대체 확대수단이 전혀 없어지는 트레이드오프를
  디자이너가 검토 중 사용자에게 재확인할 수 있도록 **결정 대기 1건**으로
  등록(스스로 결정하지 않음, 블로킹도 아님).
- 5번(바깥쪽 제거)의 영향 범위를 전수 조사(`outer_name` 필드가 2026-10-29에
  신설돼 `zone_canvas.py`/`zone_recipe_store.py`/`zone_state_store.py`/
  `zone_recipe_dialog.py`/`zone_analysis_tab.py` 5개 파일에 퍼져 있음) —
  저장소 역호환은 "구버전 키를 그냥 읽고 버린다"로 마이그레이션 스크립트
  불필요(YAGNI) 확인, self-check(파티션 불변식) 재작성 필요성도 명시.
- 7번(BUG-040 후속)은 QA.md 전문을 재확인해 잔여 462ms의 cProfile 분해
  (recompute 0.22s / np.unique 0.09s / 디코드+썸네일 0.1s)를 그대로
  근거로 삼아, 저위험 캐싱 2건(원본 디코드+썸네일, detected_ids)만
  이번 라운드 범위로 확정하고 disk_mask 자체 최적화·백그라운드 스레드
  썸네일은 "실측 후 재판단"으로 보류(스스로 결정하지 않음, YAGNI).
- 실행 순서 의존관계를 코드 공유 지점 기준으로 확정: **5(데이터모델
  선행, outer_name이 3·6·7이 건드릴 시그니처에 전부 얽혀 있음) → 3(아키텍처
  전환) → 4(3의 모달 전제) / 6(비동기 전체보기) / 7(성능 캐싱) → 1(레이아웃
  병합) → 2(패널비율) / 8(현재이미지 버튼, 1이 합친 행에 추가)**. 같은
  파일(`zone_analysis_tab.py`)에 전부 몰려 있어 순차 진행을 권장, 5번 완료
  후에는 "3+4"와 "7", "1+2+8"과 "6" 정도까지는 병렬 구현이 비교적 안전함을
  명시.
- 스펙 문서 신설: [docs/specs/zone-analysis-tab-recipe-architecture-and-layout-2026-10-30.md](../specs/zone-analysis-tab-recipe-architecture-and-layout-2026-10-30.md)
  — 8건 전체 설계(현재상태 코드근거 + 변경방향 + 영향파일/함수 + 핵심발견)
  + 종합 영향파일 표 + 실행순서 + 검증체크리스트 + 결정필요사항.
- `docs/decisions-needed.md`에 1건 등록(메인 캔버스 일반 휠 완전 제거
  여부). `docs/roadmap.md` "상/하부 분석" 절에 신규 하위절 추가(8개 항목
  체크박스 + 핵심 발견 요약 + 실행순서).
- 코드는 건드리지 않음 — Write/Edit는 스펙 신설 1건, `decisions-needed.md`,
  `roadmap.md`, 본 로그 갱신에만 사용. 작업 시작 전 `git status` 확인 —
  기존 uncommitted 변경(`CLAUDE.md`, `docs/agents/design-log.md`,
  `.codex/`, `.worktrees/`, `AGENTS.md`, `data/annotations/`,
  `graphify-out/`)은 이번 작업과 무관해 건드리지 않음.

### 상태
완료 — 다음: 리더가 사용자에게 `docs/decisions-needed.md`의 "메인 캔버스
일반 휠 제거" 1건을 알리고(블로킹 아님, 구현 착수는 기본 가정으로 가능)
디자인+구현 에이전트에 위임. 권장 순서: 5(단독, 최우선) → 3(아키텍처
전환, 골든패스 검증 필요) → 4(디자인 확인 후)/6/7(3 이후 병렬 가능) →
1 → 2/8(1 이후 병렬 가능).

---

## 2026-10-29 — Zone 분석 탭 배치 단순화 + 존 이름/숨김 + 결과 일괄 저장 (9건)

### 배경
사용자가 Zone 분석 탭(`feature/zone-analysis-tab` 에디션 브랜치) 개편 요구사항 9건을
제시. 리더가 사전 조사(코드 레벨 근거, file:line)를 제공하며 위임. 요약: ① 자동검출
버튼 삭제 ② 배치 모드 3종→'고정' 1종 단순화 ③ 민감도 슬라이더 제거 ④ 배치 적용의
모델/추론 의존성 제거(영역만 먼저 깔고 나중에 개별 추론하는 워크플로우 지원) ⑤ 배치
후 개별 수정 가능(회귀 확인만) ⑥ 존별 비율 패널 "삭제"=숨기기(비파괴) ⑦ 존 이름
변경을 패널에서 직접(바깥쪽 존 포함) ⑧ 레시피에 이름/숨김/바깥쪽이름 포함 + 저장
다이얼로그 이름 기본값(날짜) ⑨ "결과보기" 아래 결과 이미지 일괄 PNG 저장.

### 한 일
- 리더의 사전 조사 전체를 각 파일(`zone_analysis_tab.py`/`zone_canvas.py`/
  `zone_metrics.py`/`zone_state_store.py`/`zone_recipe_store.py`/`zone_recipe_dialog.py`)
  직접 열어 재검증. **정정 2건 발견**(사전 조사 대비):
  1. "레시피는 이름이 없다"는 부정확함 — `zone_recipe_store.save_recipe()`/
     `zone_state_store.save_state()`/`load_state()` 둘 다 `circles` 튜플 길이를 전혀
     검사하지 않는 제네릭 패스스루 구조(`scale_circles()`도 `*rest` 통과)라, `name`은
     이미 레시피/사이드카에 저장·복원되고 있었음(타입 힌트/문서만 3-tuple로 돼 있었을
     뿐, 실제 runtime 동작은 아님). 이 발견으로 요구사항 8 "레시피 확장"의 실제 구현
     범위가 사전 조사보다 훨씬 작아짐 — `hidden`을 원 튜플에 추가만 하면 두 저장소는
     코드 수정 없이 자동으로 함께 영속화된다.
  2. 바깥쪽(outermost) 존 이름은 원과 달리 어떤 튜플에도 얹을 수 없는 스칼라라(원에
     귀속 안 됨), `zone_state_store.py`/`zone_recipe_store.py` 양쪽에 신규 top-level
     키 `outer_name`을 실제로 추가하는 코드 변경이 필요함을 확인(이 부분은 사전
     조사가 맞았음).
- 데이터 모델 설계: `_CircleItem`(`zone_canvas.py`)에 `hidden: bool = False` 추가,
  영향받는 전 메서드(`set_circles`/`get_circles`/`circles_with_ids`/`get_state`/
  `set_state`/`contextMenuEvent`) + 호출부 6곳(`_current_zones`/
  `_on_canvas_blob_clicked`/`_refresh_circle_list`/`_compute_zone_rows` 등) 전수
  나열. `outer_name`은 `ZoneCanvas`에 `rename_outer_zone()`/`outer_name()` 신설 +
  `get_state`/`set_state`/두 저장소/`zones_from_circles()` 파라미터 추가까지 호출
  체인 전체 설계.
- 요구사항 4(배치-모델 분리)를 가장 리스크가 큰 항목으로 식별 — 현재 `_on_batch_process`
  가 CUDA 추론 워커(`_ZoneBatchWorker`)와 원복사+퍼센티지 워커(`_ZoneBatchPostWorker`)
  를 한 파이프라인으로 묶고 있어, "추론 없이 원만 복사"가 구조적으로 불가능함을 확인.
  `_ZoneBatchWorker`를 완전히 제거(다른 호출부 없음 확인)하고, `_ZoneBatchPostWorker`를
  모델/추론과 무관한 경량 워커(이미지 크기만 읽어 `scale_circles`+사이드카 저장)로
  재작성하는 설계 제시. 이로 인해 배치 완료 시 더 이상 퍼센티지를 보여줄 데이터가
  없다는 UX 공백이 생겨 **결정 필요 1건으로 등록**(A: 단순 확인 메시지로 교체[권장]
  vs B: 세션 캐시 기회적 부분표시) — 결정 전까지 A로 진행해도 안전하다고 명시(A→B
  확장이 B→A 축소보다 쉬움).
- 요구사항 6(숨기기)의 Excel/패널 필터 설계: 비율 계산 자체(`zone_stats`)는 존별
  독립 계산이라 숨김이 수학에 개입할 지점이 없음을 확인(요구사항 원문 "표시+export
  필터만"과 일치). 블랍 행은 zone_name 문자열로만 걸러지므로 이름 충돌 시 과도하게
  걸러질 수 있는 기존 한계(`max_blob_pixels_by_zone()`도 이미 같은 가정)를 상속함을
  명시(이번 기능이 새로 만드는 리스크 아님). 3개 호출부(`_recompute_zones`/
  `_on_export_single`/`_compute_zone_rows`)가 필터를 복붙하지 않도록 `zone_metrics.py`에
  공유 순수 함수 추출을 권장.
- 요구사항 9(결과 일괄 저장)는 거의 공짜로 구현 가능함을 발견 —
  `InferenceResult.overlay_image`(QImage)가 `self._results` dict에 세션 중 이미
  최신 상태로 보관돼 있어(`_reblend_overlay()`가 편집마다 갱신), `overlay_image.save()`
  한 줄로 끝남. QThread는 과설계(YAGNI)로 판단, 동기 루프 권장.
- 실행 순서 제안: (1+2+3 자동검출/모드콤보/슬라이더, 서로 강결합이라 한 커밋) →
  4(최우선 다음, 고리스크, 1~3 완료 전제) → (6+7 데이터모델 병렬, UI는 같은 파일이라
  순차) → 8(6·7의 필드가 선행조건) → 9(완전 독립, 언제든 병렬).
- 스펙 문서 신설:
  [docs/specs/zone-analysis-tab-batch-simplify-2026-10-29.md](../specs/zone-analysis-tab-batch-simplify-2026-10-29.md)
  — 9건 전체 설계 + 데이터모델 변경 + 호출부 수정 목록(표) + 리스크/순서 + 손대지
  않는 것(레시피 다이얼로그 자체 슬라이더/버튼, `_btn_export_single`, `zone_metrics.py`
  수식, 저장소 제네릭 구조) + 결정 필요 1건.
- `docs/decisions-needed.md`에 1건 등록(요구사항4 배치완료 후 UX A/B). 다른 8건은
  결정 없이 바로 구현 가능.
- 코드는 건드리지 않음 — Write/Edit는 스펙 신설 1건, `decisions-needed.md`, 본 로그
  갱신에만 사용. `docs/roadmap.md`는 이 에디션 브랜치 전용 작업이라 main 로드맵에는
  반영하지 않음(에디션 브랜치 규칙 — zone 전용 작업은 main roadmap과 분리, 필요 시
  이 워크트리 자체의 로드맵/스펙 문서로 추적).

### 상태
완료 — 다음: 리더가 사용자에게 `docs/decisions-needed.md`의 "배치 완료 후 UX A/B"
1건 확인(또는 A 기본값으로 바로 진행 승인). 나머지 8건은 결정 없이 구현 에이전트에
위임 가능. 권장 순서: (1+2+3) → 4(고리스크, 검증 시 "모델 미로드 상태에서 배치 적용
→ 개별 추론 → 결과보기" 골든패스 필수) → (6+7) → 8 → 9(병렬 가능).

---

## 2026-10-28 — 학습 진행 다이얼로그: 단계별 로그 UI / 느린 시작 조사 / 중지 버그 스코프 산정

### 배경
사용자가 학습(Training) 탭/진행 다이얼로그 관련 3건을 요청. 리더가 사전 조사(코드 레벨
근거)를 제시하며 위임: ① 학습 준비 단계가 느릴 때 어느 단계인지 보여주는 로그 ② 그
원인 조사 + 가능하면 개선 ③ 학습 중지가 안 먹히고 그로 인해 메인 창도 안 닫히는 버그.

### 한 일
- `app/core/trainer.py`(`_train()` 전체), `app/widgets/training_progress_dialog.py`,
  `app/tabs/training_tab.py`, `app/main_window.py:closeEvent()`,
  `app/core/device_info.py`(`pick_device()`), `app/core/logger.py`(전역 로거 브리지),
  `app/widgets/log_panel.py`를 직접 읽고 리더의 사전 조사를 재검증.
- **정정 발견 1**: CUDA 컨텍스트 초기화 비용은 리더가 지목한 `model.to(device)`가 아니라
  `pick_device()` 안의 GPU 생존 프로브(`torch.zeros(..., device="cuda")`+
  `synchronize()`)에서 이미 발생함 — `_train()` 진입 직후, 데이터셋 구성보다도 먼저
  호출되는 지점이라 아무 로그도 없이 가장 오래 멈출 수 있는 구간으로 재특정.
- **정정 발견 2**: `TrainerWorker`는 이미 `QThread`라 UI 스레드 자체는 멈추지 않음 —
  "멈춘 것처럼 보인다"는 실제 freeze가 아니라 피드백 부재 문제로 재정의(1번 요청의
  본질이 성능 개선이 아니라 가시성/instrumentation임을 명확히 함).
- 중지 버그: `_train()`이 중지 요청 후에도 validation 전체 루프(stop 체크 없음)+
  checkpoint 저장을 항상 끝까지 완료하는 것이 원인(BUG-026 "최소 체크포인트 1개 보존"을
  위한 의도적 설계, 주석으로 확인)임을 재확인. 리더 제안("이전 체크포인트가 있으면
  validation/저장 생략하고 즉시 종료")을 코드로 검증한 결과 **타당함** — `history`
  non-empty가 "체크포인트 최소 1개 존재"를 정확히 함의함(epoch 1 완료 시 `best_iou`가
  `-inf`에서 갱신되므로 `best.pt`가 거의 항상 저장됨). 다만 **보강 1건 필요**: epoch 1
  자체가 중지될 때의 강제 validation도 대형 validation set에서 느릴 수 있으므로,
  validation 루프 안에도 stop 체크를 추가해야 함(리더가 명시적으로 검토를 요청한 지점) —
  단, 이 경우 `val_loss` 분모를 `len(val_loader)`가 아니라 실제 처리한 배치 수로 바꿔야
  하는 동반 수정이 필수임을 발견(안 하면 중지 시 val_loss가 부정확하게 낮게 계산되는
  신규 버그를 만들게 됨).
- `main_window.py`/`training_tab.py`는 수정 불필요함을 확인 — `queue_active`가 프롬프트
  하게 False로 떨어지면 `closeEvent()`가 자연히 통과하므로, 원인은 `trainer.py` 단독.
- 단계별 로그 UI 설계 시 처음엔 "`log_panel.py`의 전역 로거 브리지(`bridge.log_received`)를
  trainer 로거만 필터링해 재사용"하는 쪽이 코드가 적어 유리하다고 판단했으나 **기각**:
  `trainer.py`의 `log.info()` 문자열은 한국어 하드코딩 진단 메시지이고,
  `training_progress_dialog.py`는 "아이콘/이모지 i18n 완비" 라운드에서 이미 en 전환이
  끝난 사용자 대상 UI라, 로거 브리지를 그대로 꽂으면 번역이 끝난 다이얼로그에 다시
  한국어 전용 텍스트가 섞이는 회귀가 생김. 대신 신규 시그널(`stage_changed`)이 짧은
  key만 전달하고 UI가 `t()`로 i18n 키를 조회하는 방식으로 설계.
- DataLoader 블로킹(워커 행잉)에 대한 `timeout=` 처리는 검토했으나 범위 밖으로 결정 —
  정상적인 느린 배치와 진짜 행(hang)을 구분하는 임계값을 실측 없이 정하면 가짜 타임아웃
  에러를 유발할 위험이 있어, 이번 3건의 실질 원인(강제 validation)이 해소되면 불필요.
- CUDA 프리워밍(앱/탭 진입 시 미리 GPU 컨텍스트 워밍)은 "기동 시간 증가 ↔ 학습 시작
  지연 감소"라는 트레이드오프라 **실측 근거 없이 기획 단계에서 결정하지 않기로 함** —
  작업 B(단계별 로그+타이밍 계측)가 배포되면 실제 소요시간이 로그로 드러나므로, 그
  수치를 본 뒤 리더가 필요시 스파이크 에이전트에게 프리워밍 비용/이득 실측을 요청하도록
  보고 사항으로 남김(이번 라운드에서 스스로 결정하지 않음).
- `cudnn.benchmark=True` 미설정은 이번 3건과 무관한 별개 성능 기회로 식별, 로드맵에
  "향후 후보"로만 기록(이번 범위 아님).
- 스펙 문서 신설: [docs/specs/training-progress-and-stop-fix-2026-10-28.md](../specs/training-progress-and-stop-fix-2026-10-28.md)
  — 작업 A(중지 버그, P1)/B(단계별 로그 UI, P2)/C(시간 계측, P3, B에 포함해 구현)
  각각 문제정의·설계·영향 파일·검증 체크리스트 + 실행 순서(A 단독 최우선 → B+C는
  `trainer.py` 공유 파일이라 A 완료·검증 후 순차 진행).
- `docs/roadmap.md` "학습 탭" 절에 포인터 추가 + 신규 절 "학습 진행 다이얼로그 —
  단계별 로그/느린시작/중지 버그 (2026-10-28)" 신설(작업 A/B/C 체크박스, 핵심 발견,
  실행 순서, 리더 보고 사항 요약).
- `docs/decisions-needed.md`는 갱신하지 않음 — 세 작업 전부 코드 근거로 설계가 확정됐고
  사용자 재확인이 필요한 블로킹 지점이 없음(CUDA 프리워밍은 "결정 보류"가 아니라
  "실측 전까지 스스로 결정하지 않는다"는 기획 판단이라 사용자 결정 대기 항목이 아니라
  리더 보고 사항으로 분류).
- 코드는 건드리지 않음. Write/Edit는 스펙 신설 1건, `roadmap.md`, 본 로그 갱신에만 사용.
  시작 전 `git status` 확인 — 기존 uncommitted 변경(`CLAUDE.md`, `QA.md`,
  `docs/agents/design-log.md`/`verification-log.md`, `docs/roadmap.md`, `.codex/`,
  `.worktrees/`, `AGENTS.md`, `data/annotations/`, 공유 위젯 스펙, `graphify-out/`)은
  이번 작업과 무관해 건드리지 않음.

### 상태
완료 — 다음: 리더가 "기획 검토" 단계를 거친 뒤 구현 에이전트에 위임. 권장 순서: 작업 A
(중지 버그, `trainer.py` 단독, 최우선) → 독립검증 → 작업 B+C(단계별 로그 UI + 시간
계측, `trainer.py`/`training_progress_dialog.py`/`training_tab.py`/`i18n.py`) → 검증.
CUDA 프리워밍 여부는 작업 B 배포 후 실측 로그를 리더가 확인한 뒤 스파이크 필요성을
재판단.

---

## 2026-10-27 — 공유 위젯 추출 (브러시 툴바 / 뷰어 pan·zoom / 이미지 리스트) — 완료

사용자 요청(이미 3라운드 확인 완료, 재확인 불필요): 라벨링 탭의 툴바·이미지 뷰어·
이미지 리스트를 재사용 가능한 위젯으로 뽑아 추론 탭 + 차후 존분석/R분석 탭(에디션
브랜치 `feature/zone-analysis-tab`)에도 적용. **1단계(이번 라운드) = main 브랜치만**:
라벨링 탭 + 추론 탭 + 신규 공유 위젯. 2단계(존/R 적용)는 범위 밖, 로드맵에 "다음
단계"로만 기록.

**조사 방법**: 코드 직접 대조 — `labeling_tab.py`(`_build_toolbar` 등), `inference_tab.py`,
`annotation_canvas.py`/`overlay_viewer.py`의 pan/zoom 메서드(`wheelEvent`/`_c2i`/
`_fit_view`/`mouseMoveEvent`), `image_browser.py`/`inference_image_list.py` 전체
(공개 메서드 전수), 그리고 다른 워크트리(`D:/segmentation model-zone-analysis-tab`)의
`zone_analysis_tab.py`/`r_analysis_tab.py` 툴바 섹션(grep으로 구조만 확인, 2단계
참고용). `grep`으로 `TOOL_BRUSH`/`TOOL_ERASER`/`TOOL_ERASER_FLOOD`/`TOOL_PAN`,
`MIN_ZOOM`/`MAX_ZOOM`, `_image_browser.` 전체 호출부, `image_browser.py` 외부
참조자를 전부 확인해 이동/치환 시 누락 위험 없음을 검증.

**핵심 발견**:
- `AnnotationCanvas`와 `OverlayViewer`의 pan/zoom 공식이 상수값(`MIN_ZOOM=0.05`,
  `MAX_ZOOM=20.0`)까지 완전히 동일(복붙 중복) — 순수 함수 추출 리스크 거의 없음.
- `zone_analysis_tab.py`의 blob-delete 버튼이 이미 `tool_eraser_flood` 아이콘을
  쓰고 있어, 라벨링의 flood-eraser와 시각적으로 이미 통일돼 있었음 — 통합이 자연스러움.
- `TOOL_BRUSH`/`TOOL_ERASER`/`TOOL_ERASER_FLOOD`/`TOOL_PAN` 4개 상수를 외부에서
  import하는 곳은 `annotation_canvas.py` 자신과 `labeling_tab.py`뿐 — 공유 모듈로
  이동해도 깨지는 참조 없음.
- `ImageBrowser`→`InferenceImageList` 흡수 시 필요한 메서드 전수: `set_mutation_guard`/
  `has_list_focus`/`selected_paths`/`refresh_item`/`refresh_items`/`_on_delete`(→
  `delete_selected` 공개화)/`image_deleted` 시그널/Ctrl+C 복사(`eventFilter`)/
  `_import_worker` 직접 접근(→ `is_importing()` 공개 메서드로 교체) — 전부 스펙에
  반영.
- `InferenceImageList.load_folder()`는 재귀(`rglob`) 스캔인데 `ImageBrowser.reload()`
  는 1단계만(BUG-005로 폴더 그룹핑이 죽은 코드였던 것과 동일 원인) — 라벨링 탭 전환
  시 "이전엔 안 보이던 하위폴더 이미지가 보이게 됨"이라는 동작 변화가 생김. 데이터
  손실 없는 개선으로 판단, 리스크로 명시(검증 단계에서 회귀 아님을 확인하도록 체크
  리스트에 포함).

**설계 재량 판단(사용자가 플래너에게 위임한 항목, 전부 결정 완료 — 사용자 재확인 불필요)**:
- bucket-fill(브러시채움)/select/clear/auto-label/eye/fullscreen **전부 공유 위젯
  밖**으로 결정 — 현재 시점 실질 소비자가 라벨링 탭 1개뿐인데 이 6개는 존/R 분석에
  대응 기능이 없거나(auto-label) 이미 다른 구현이 있어(eye vs 추론 탭 F키 토글)
  지금 공유 위젯에 넣으면 단일 소비자를 위한 추측성 옵션 플래그가 됨(YAGNI). 1차
  도형 도구·select·bucket-fill·OK는 각 탭이 자신의 QToolBar에 직접 배치, 공유
  위젯(`BrushToolbar`)은 브러시/지우개/영역삭제(flood/blob 통합)/pan/undo/브러시크기
  6종만 담당.
- 영역삭제(flood-eraser/blob-delete) 통합은 **툴바 계약(액션/아이콘/시그널) 수준**
  까지만 이번 라운드에서 완성 — 캔버스별 실제 알고리즘(raster flood-fill vs 벡터
  blob 제거)은 데이터 모델이 근본적으로 달라 억지로 합치면 구조적 리스크가 커서
  합치지 않음(사용자가 1차 도형 도구에 적용한 논리와 동일하게, 다만 사용자는 이
  항목은 "동일 동작으로 통합"하라 했으므로 — UX/시그널 계약은 완전히 통일하고,
  "구현까지 통일"은 2단계에서 존분석이 같은 시그널에 연결하는 시점에 실질적으로
  완성된다고 해석. 라벨링 쪽 flood-fill 알고리즘 자체는 이번 라운드에서 변경 없음).
- `InferenceImageList` 파일/클래스명 유지(리네임 안 함) — 2단계에서 존분석 탭도
  같은 클래스를 import하므로 지금 리네임하면 sync 때 불필요한 충돌만 유발, 기능적
  이득 없음.
- `InferenceImageList` 생성자 플래그는 `show_status_icons`/`editable` 2개로 제한 —
  실제 쓰임이 확인된 변동 지점만 플래그화(추론 탭 기본값 불변 보장).

**산출물**: 상세 구현 스펙(파일별 변경 목록, `BrushToolbar`/`view_transform.py`
public API, `InferenceImageList` 신규 메서드 표, 구현 순서, 검증 체크리스트) —
[docs/specs/shared-widgets-toolbar-viewer-imagelist-2026-10-27.md](../specs/shared-widgets-toolbar-viewer-imagelist-2026-10-27.md).
`docs/roadmap.md`에 신규 절 추가(1단계 상태 추적 + 2단계는 "다음 단계"로 표기).
`docs/decisions-needed.md`에 추가 항목 없음 — 설계 재량 사항 전부 위에서 판단 완료,
사용자 재확인이 꼭 필요한 블로킹 지점은 발견되지 않았음.

**리더에게 보고할 리스크**: `annotation_canvas.py`/`overlay_viewer.py`는 핵심 편집
로직 파일이라 diff 범위를 pan/zoom 4개 메서드로 엄격히 제한하도록 스펙에 명시(GitHub
#9 수정 블록 삭제 금지 명시). `labeling_tab.py`가 가장 많이 바뀌는 파일이라 툴바
담당/이미지 리스트 담당을 동시병렬로 나누면 같은 파일 충돌 가능성이 높음 — 순차
진행을 권장(스펙 5절에 명시). 상태: **완료**.

역할 설명은 [README.md](README.md) 참고. append-only — 최신 항목이 아래에 추가된다.

---

## 2026-08-19 — 현재 상태 파악 및 워크플로우 세팅

### 확인한 프로젝트 상태
- 최신 릴리즈: `v1.6.0` (2026-05-16, docs/CHANGELOG.md) — 폴리곤 snap-to-close, RGB 채널 분리 뷰어, 픽셀 값 표시
- Phase 1~5(모델 로더/라벨링/학습/추론) 전부 완료 상태이며, 그 이후로도 성능 최적화·CUDA 진단·자동 라벨링·프로젝트 관리(`app/core/project.py`)·SAIGE 변환기 등 CLAUDE.md에 기술되지 않은 기능이 다수 추가되어 있음 (커밋 로그 기준). → `docs/roadmap.md` 신설로 정리(아래 항목 참고).
- `projects/nok/` — 실제 작업자가 사용 중인 라벨링 프로젝트. `annotations/11번.json`, `7번.json`의 uncommitted 변경은 새 코드 작업이 아니라 **정상적인 라벨링 작업물**(폴리곤 좌표 추가)이며, `classes.json` 신규 파일도 클래스 정의(0=background, 1=object)로 정상 산출물.
- `main.py` uncommitted 변경 1건: CSS 오타 발견 → [verification-log.md](verification-log.md) 참고.

### 다음 작업 후보 (사용자 확인 필요)
- 이번 세션에서 사용자로부터 구체적인 신규 기능 요청은 없었음. `main.py` 오타 수정 외에는 대기 중.
- 다음 작업 요청 시 이 파일에 범위/우선순위를 먼저 기록하고 구현으로 넘긴다.

---

## 2026-08-19 — CLAUDE.md의 "구현 단계" 표를 `docs/roadmap.md`로 이관

- CLAUDE.md 최상단에 있던 정적 Phase 1~5 표는 실제 프로젝트 상태(다수의 추가 기능)를 반영하지 못해 살아있는 문서인 [docs/roadmap.md](../roadmap.md)로 대체. CLAUDE.md에는 로드맵 문서 포인터만 남김.

---

## 2026-08-19 — 성능/버그 개선 계획 수립 (검증 결과 기반)

### 배경
검증 에이전트가 `projects/nok/` 실데이터로 전체 앱을 벤치마크해 8개 항목(버그 1 + 성능 7)을 발견 ([verification-log.md](verification-log.md) "전체 병목(Perf) 검증" 항목). 이번 기획은 이 8개 항목의 우선순위·범위·실행 순서를 정리하는 것.

### 한 일
- 스펙 문서 신설: [docs/specs/perf-improvement-plan-2026-08-19.md](../specs/perf-improvement-plan-2026-08-19.md) — 항목별 해결 방향/난이도/리스크/의존관계, 6개 라운드(R1~R6) 실행 순서.
- **BUG-002(brush_mask RLE 언더플로우, 데이터 유실)를 R1에 단독 최우선 배치**: 성능 항목과 축이 다른 심각도(되돌릴 수 없는 데이터 손실)이며, 원인이 `rle_encode()` 한 곳으로 좁혀져 다른 항목과 의존관계가 없고, R3(annotation_canvas 작업)에서 브러시 관련 검증을 하려면 먼저 고쳐져 있어야 함.
- R2(#2 임포트 지연로딩)는 `main.py` 주석에 명시된 과거 DLL 순서 이슈(BUG-001 계열) 재발 리스크가 있어 단독 라운드로 격리.
- R3(#4+#7), R6(#6+#8)은 같은 파일/같은 저리스크 성격끼리 묶어 검증 비용 절감. R4(#3), R5(#5)는 리스크·트레이드오프가 커서 단독 라운드 유지.
- #6, #8은 nok(5장)로는 실측 불가한 정적 분석 추정 — 구현 자체는 저비용/저리스크라 진행하되, R6 검증 시 더미 이미지 수백~수천 장 규모 합성 프로젝트로 재검증하도록 조건을 명시.
- `docs/roadmap.md`에 "성능/버그 개선" 절 추가(R1~R6 체크박스, 상태 "예정").
- `docs/decisions-needed.md`에 3건 등록: (1) #2 지연 임포트의 DLL 리스크 감수 여부, (2) #3 `num_workers` 새 기본값, (3) #5 추론 미리보기 다운스케일 상한.
- 코드는 건드리지 않음. `git status` 확인 완료(계획 관련 문서 3건만 변경, 기존 uncommitted 항목 그대로).

### 상태
완료 — 구현 단계로 넘길 준비됨. 다음: 리더가 사용자에게 `docs/decisions-needed.md` 3건 확인 후 R1(BUG-002)부터 구현 에이전트에 위임.

---

## 2026-08-20 — UI/UX 재편 스펙 수립 (학습·추론·라벨링 탭)

### 배경
사용자 요청: 3개 탭(학습/추론/라벨링) UI/UX를 "사용자 편의성" 관점에서 재편. 범위는 레이아웃 +
시각 스타일. 사용자가 짚은 구체 불편: "레이아웃별 움직일 수 없고 각종 정보들이 부족". Explore
에이전트가 사전에 코드 감사를 완료해둔 결과(각 탭 고정폭/고정높이 위젯 목록, 현재 표시 정보
목록, 스타일 불일치 지점)를 그대로 받아 기획.

### 한 일
- 스펙 문서 신설: [docs/specs/ui-redesign-plan-2026-08-19.md](../specs/ui-redesign-plan-2026-08-19.md)
  — 탭별(학습/추론/라벨링) 레이아웃 유연성·정보 추가·스타일 통일 항목을 표/목록으로 구체화하고
  실행 순서를 3라운드로 구성:
  - 라운드 1(저리스크, 목업 불필요): `setMaximumWidth`/`setFixedWidth` 등 숫자 제약 조정 +
    추론 탭 스플리터 hover 강조색 누락 보완.
  - 라운드 2(중리스크, 목업 필요): 라벨링 탭 좌/우 내부 서브패널, 학습 탭 큐 영역, 추론 탭
    상단 컨트롤 영역을 고정 stretch/고정높이에서 `QSplitter`로 재구조화.
  - 라운드 3(중~고리스크, 목업 필요): 정보 추가 — 추론 탭 신뢰도(confidence) 표시(최우선,
    `inference_engine.py`에 confidence 계산이 아예 없었던 명백한 갭), 처리시간/해상도 정보,
    학습 탭 현재 LR·체크포인트 리스트 보강, 라벨링 탭 줌 배율·이미지 크기 표시
    (`annotation_canvas.py`에 zoom 시그널 신규 추가 필요 — 1638줄 파일이라 diff를 시그널
    추가로만 한정하도록 명시).
- 기존 표시 정보와 대조해 이미 있는 것(학습 탭 "전체 예상 시간")은 중복 제안하지 않음 확인.
- `docs/decisions-needed.md`에 3건 등록: (1) 리사이즈 상한 구체 수치, (2) 추론 탭 신뢰도 표시
  범위(통계만 vs 히트맵까지), (3) 라벨링 탭 `ClassPanel` 내부 200px 상한 완화(범위 확장) 여부.
- `docs/roadmap.md` "UI/UX 재편" 절 갱신 — 기획 완료 체크, 라운드 1~3 체크박스 추가.
- 코드는 건드리지 않음. 시작 전/후 `git status`로 확인 — 세션 시작 시점에 이미 있던
  `app/core/dataset.py`, `app/core/trainer.py`, `app/widgets/config_form.py`,
  `docs/agents/leader-log.md`의 uncommitted 변경은 이 작업과 무관(건드리지 않음).

### 상태
완료 — 디자인/구현 단계로 넘길 준비됨. 다음: 리더가 사용자에게 `docs/decisions-needed.md`
3건 확인 후 라운드 1은 바로 구현 에이전트에, 라운드 2~3은 디자인 에이전트의 목업 확인을
거쳐 구현으로 진행.

---

## 2026-08-20 — 추가 요구사항 반영: 추론 탭 이미지 목록 검색/정렬 기능

### 배경
사용자가 위 UI/UX 재편 스펙을 확인하기 전에 추가 요구사항을 줬다: "이미지 로드하고 그랬을 때
정보량이 부족해. 폴더 sort 기능, 검색기능도 포함해줘." 확인 결과 이는 **추론 탭의 이미지
목록**(`inference_tab.py` `_img_list`, 순수 `QListWidget` IconMode)을 가리키는 것으로
판단 — 라벨링 탭 `ImageBrowser`는 검색(디바운스)+정렬 4종+폴더 그룹핑을 이미 갖췄지만
추론 탭엔 이 기능이 전혀 없다는 갭이 기존 스펙 초안(레이아웃 "폭 제약"만 다룸)에서 누락돼
있었다.

### 한 일
- `app/widgets/image_browser.py` 재확인 후 **재사용 여부를 판단**: `ImageBrowser.reload()`가
  `_project.images_dir()`를 하드코딩하는데 추론 탭은 프로젝트 밖 임의 경로를 다루는 게
  기본 워크플로우라 전제가 다름. 상단 버튼(추가/폴더추가/삭제)이 파일을 복사·삭제하는
  편집 액션이라 추론 입력 브라우징과 안 맞음. 라벨 상태 아이콘(완료/OK/미라벨)도 추론
  컨텍스트에서 의미가 약함. `ImageBrowser`는 라벨링 탭이 활발히 쓰는 공유 위젯이라 이만큼
  뜯어고치면 라벨링 탭에 회귀 리스크가 전이됨 → **재사용 기각**, 추론 탭 전용 경량 컴포넌트로
  검색(디바운스 패턴 재사용)+정렬(파일명↑↓/폴더 3종, 라벨상태 정렬은 제외)을 새로 구현하는
  쪽으로 판단.
- 폴더 그룹핑은 트리형 접기/펼치기로 만들면 현재 썸네일 아이콘 그리드 뷰를 포기해야 하는
  트레이드오프가 있어, 1차로는 "폴더" **정렬 옵션**까지만 제안하고 트리형 필요 여부는
  사용자 확인으로 넘김.
- 이 항목을 라운드 2(레이아웃 재구조화)에 배치 — 순수 상수 조정이 아니라 검색바+정렬콤보라는
  새 서브레이아웃이 추가되는 구조 변경이라 라운드 1(저리스크)이 아니라고 판단. 다만 공유
  위젯을 건드리지 않는 격리된 신규 컴포넌트라 같은 라운드의 다른 재구조화 항목보다는 회귀
  리스크가 낮다고 명시.
- 산출물 갱신: [docs/specs/ui-redesign-plan-2026-08-19.md](../specs/ui-redesign-plan-2026-08-19.md)
  (추론 탭 절에 "이미지 목록 검색/정렬/폴더 기능 부재" 서브섹션 신설 + 라운드2 항목4 +
  디자인 확인 지점 추가), [docs/decisions-needed.md](../decisions-needed.md)(4번 항목 추가:
  폴더 그룹핑 방식), [docs/roadmap.md](../roadmap.md)(UI/UX 재편 절에 2026-08-20 추가 요청
  반영 사실 기록).
- 코드는 건드리지 않음 — 이번 세션에서 Write/Edit는 문서 4건(스펙/decisions-needed/roadmap/
  본 로그)에만 사용.

### 상태
완료. 다음: 리더가 사용자에게 `docs/decisions-needed.md` 4건(레이아웃 상한 수치, 추론 탭
신뢰도 표시 범위, ClassPanel 200px 상한, 추론 탭 폴더 그룹핑 방식) 확인 후 라운드 1부터 진행.

---

## 2026-08-20 — GitHub #2 "프로젝트 내보내기 기능" VOC 2건 스코프 산정

### 배경
GitHub 이슈 [#2](https://github.com/sfeelBot/Segmentation-Tool/issues/2)에서 접수된 VOC 2건
(`QA.md` VOC 테이블 2026-08-20)의 스코프 산정 위임: ① 최근 프로젝트 클릭 시 자동 열기, ②
프로젝트 전체 내보내기/단일 파일 통합.

### 한 일
- `app/widgets/project_start_dialog.py` 전체 흐름 확인: 최근 프로젝트 목록은 이미 더블클릭
  (`itemDoubleClicked` → `_on_recent_double_clicked` → `_try_open()`)으로 한 번에 열림 —
  중간에 별도 "열기" 버튼을 또 눌러야 하는 번거로운 흐름은 없음(가설 b 기각). 싱글클릭을
  원하는지(가설 a) 단순히 몰랐는지(가설 c)는 GitHub 이슈 원문("클릭하면 자동으로 열리게")
  만으로 판별 불가 — 한국어에서 "클릭"과 "더블클릭"이 혼용되는 경우가 많아 판단을 내리지
  않고 `docs/decisions-needed.md`에 등록.
- `app/core/project.py`(`Project` 경로 구조: images/annotations/checkpoints/user_models/
  classes.json/project.json)와 `app/widgets/export_dialog.py`(기존 export는 라벨 데이터만
  JSON/YOLO/COCO로 변환, 프로젝트 패키징 아님) 확인. 추가로 `trainer.py`/`inference_engine.py`를
  교차 확인해 체크포인트의 `model_source`가 실제 소스 코드가 아니라 태그 문자열이라는 점,
  `"loaded"`(커스텀 모델)는 자동 재인스턴스화가 안 되고 사용자가 모델 탭에서 다시 로드해야
  한다는 기존 갭을 확인 — 이는 `user_models/` 포함 여부 판단(포함해도 체크포인트와 자동
  연결은 안 됨, 그래도 코드 자산 자체는 보존 가치 있음)에 반영.
- `.gitignore`가 `projects/*/checkpoints/`, `*.pt`, `*.pth`를 이미 제외 대상으로 두고 있는
  점을 "체크포인트는 무겁고 재생성 가능한 산출물" 취급 관례의 근거로 삼아 기본 미체크 제안.
  `app/widgets/image_browser.py`의 `_FolderImportWorker(QThread)` 패턴을 확인해 zip 압축도
  같은 관례(백그라운드 워커 + 진행률 시그널)로 구현 가능함을 확인 — 스파이크 불필요(신규
  라이브러리 선택이 아니라 기존 관례 재사용, `zipfile` 표준 라이브러리로 충분).
- 스펙 문서 신설: [docs/specs/voc-github-issues-2026-08-20.md](../specs/voc-github-issues-2026-08-20.md)
  — 요청 1은 판단 보류 + 재확인 경로 제시, 요청 2는 라운드 A(export, zip, 체크박스 기본값 제안)
  + 라운드 B(import, 라운드 A 완료 후 착수 — zip 구조 확정이 선행돼야 함) 2라운드로 스코프
  산정, 라운드 B의 리스크(경로 충돌·zip 검증·버전 호환성)를 라운드 A보다 명시적으로 높게 평가.
- `docs/decisions-needed.md`에 3건 등록: (1) 요청1 싱글클릭 vs 더블클릭 재확인, (2) 라운드 A
  `checkpoints/`·`user_models/` 기본 포함 여부, (3) 라운드 B(import) 착수 여부 + 이름 충돌 정책.
- `docs/roadmap.md` "GitHub 이슈 VOC" 절 갱신 — 스펙 링크 반영, 요청1/2 각각 다음 단계 명시.
- 코드는 건드리지 않음. 시작 전 `git status` 확인 — `app/core/dataset.py`, `app/core/trainer.py`,
  `app/widgets/config_form.py`, `docs/agents/leader-log.md`의 기존 uncommitted 변경은 이번
  작업과 무관(건드리지 않음). 작업 종료 시 `git status`로 스펙/decisions-needed/roadmap/본 로그
  4개 문서 변경만 추가됐음을 확인.

### 상태
완료 — 다음: 리더가 사용자에게 decisions-needed 3건 확인. 요청1은 GitHub 이슈 재확인 코멘트
후 답변에 따라 초경량 수정 또는 안내로 종료(별도 라운드 불필요). 요청2는 답변 확인 후 라운드
A(export)부터 디자인 목업 → 구현 → 검증(주요 기능 추가라 골든패스 수준 검증 요청) 순으로 진행,
라운드 B(import)는 라운드 A 완료 후 착수 여부 재확인.

---

## 2026-08-20 — GitHub 이슈 #3~#7 스코프 산정 (라운드2)

### 배경
GitHub에 2026-08-20 새로 등록된 이슈 4건(#3 브러시 도구, #4 이미지명 복사, #5 모델 탭 변경,
#6 annotation 로딩/깜빡임)의 스코프 산정 위임. 작업 도중 리더가 2건을 추가로 전달: (1) #7
"OK 이미지 기능"(라벨 있는 이미지 OK 처리 시 확인 팝업 요청), (2) 사용자가 GitHub #6 이슈
원문("깜빡임")보다 구체적으로 보고한 별도 불편 — "annotation이 많아지니까 추가하거나 화면이
바뀔 때 로딩 속도가 매우 느려져. 최적화 반드시 필요"(#6-B로 명명해 같은 절에서 함께 정리).

### 한 일
- 이슈 5건(#3~#7) 전부 코드 기준으로 실제 원인/현황을 먼저 검증한 뒤 스펙에 반영 —
  가정으로 스코프를 잡지 않음.
- **#3(브러시 크기)**: 조절 수단은 QSpinBox(툴바)+키보드 단축키(`[`/`]`/`-`/`+`) 둘뿐,
  더블클릭·우클릭은 미구현 확인. **우클릭은 이미 전역 패닝(`mousePressEvent` 581행)에
  배정돼 있어 사용자 요청과 정면 충돌** — 사용자 확인 필요 항목으로 등록. 더블클릭은
  브러시 도구에서 미사용이라 충돌 없음(단, 정확한 동작은 미정, 마찬가지로 확인 필요). 잘림
  버그는 `setFixedWidth(60)` + 전역 QSpinBox padding(main.py)으로 원인 특정 — 저리스크
  즉시 수정 가능.
- **#4(이미지명 복사)**: `settings_dialog.py`에 이미 있는 클립보드 복사 버튼 패턴
  (`svg_icon("clipboard")` + `QApplication.clipboard().setText()`)을 그대로 재사용 가능
  확인. 추론 탭은 기존 `_lbl_filename` 라벨 옆에 곁들이면 되지만, 라벨링 탭은 파일명을
  상시 표시하는 UI 자체가 없어 채널 스트립에 신규 추가 필요. patch training 질문은
  `config_form.py`(학습 기본 샘플링 = random_crop 확인) + `auto_labeler.py`
  (`_infer_to_annotations`가 패치/타일 추론 없이 전체 이미지 리사이즈 단일 추론) 교차
  확인으로 "아니오, 오토라벨은 patch 방식이 아니다"는 사실관계를 답변 완료 — 구현 불필요.
- **#5(모델 탭 구조변경)**: `win._model_tab.loaded_model`을 training_tab·labeling_tab·
  inference_tab **3곳이 교차 참조**하는 것을 grep으로 확인 — 구조 변경 시 MainWindow가
  `ModelTab` 인스턴스를 계속 들고 있어야(표시 컨테이너만 QDialog로 교체) 이 3곳이 깨지지
  않는다는 제약을 스펙에 명시. 탭 기반 UI 패러다임을 부분적으로 깨는 결정이라 **즉시 결정하지
  않고 사용자 확인 항목으로 분류**(요청대로).
- **#6(annotation 로딩/깜빡임)** — 원래 #3~#6 조사 중 원인을 `_invalidate_overlay()`
  (`annotation_canvas.py`)로 특정: `self._overlay = None`을 동기로 즉시 실행한 뒤
  재생성은 `_OverlayWorker`(QThread)로 비동기 처리해, 그 사이 paintEvent가 오버레이 없이
  그려지는 타이밍 버그(flicker, #6-A) 확인. 이미지 전환(`load_image()`)에서도 같은 함수가
  호출됨을 확인해 "채널전환+라벨링" 복합 상황이 실제로는 단일 원인임을 정리.
  - 리더가 작업 도중 전달한 추가 불편(#6-B, "개수 늘수록 느려짐")을 조사한 결과, **서로
    다른 두 곳의 O(n) 전체 재구축 패턴**을 확인: (1) `labeling_tab.py`
    `_refresh_ann_list()` — 매 편집·이미지전환마다 어노테이션 목록 `QListWidget`을
    `clear()` 후 전체 재생성(메인 스레드 동기), (2) `annotation_canvas.py`
    `_rebuild_overlay()`/`_OverlayWorker` — 매 편집·전환마다 오버레이 픽스맵을 어노테이션
    전체에 대해 처음부터 다시 그림(백그라운드 스레드지만 개수에 비례해 시간 증가). 부수로
    `_resolve_overlap_and_merge()`도 브러시 스트로크마다 `self._annotations` 전체를
    2~3회 순회하는 O(n) 구조 확인(2차 기여 요인). 두 개 모두 R1~R6 성능개선이 다룬 경로와는
    무관 — R3(이미지 디코딩 캐시)가 만든 회귀 아님.
  - #6-B는 사용자가 "반드시 필요"로 명시했고 원인도 확정됐으나 수정 난이도가 flicker(#6-A)
    보다 높아(오버레이 컴포지팅 구조 손질 가능성) 별도 라운드 권장, R6 관례대로 대규모 합성
    프로젝트 벤치마크 조건 명시.
- **#7(OK 확인 팝업)**: 리더가 위임한 "사용자 주장이 실제 코드와 일치하는지" 먼저 검증 —
  `toggle_ok()`/`set_ok()`가 `ok` 플래그만 다루고 `annotations` 배열은 건드리지 않아
  **데이터 유실은 없지만 확인 절차 자체가 없다**는 사실 확인. `_on_clear_all()`(같은 파일)이
  이미 동일한 QMessageBox 확인→실행 패턴을 쓰고 있어 신규 설계 없이 그대로 복제 가능 —
  난이도 하로 판정.
- 스펙 문서 신설: [docs/specs/voc-github-issues-round2-2026-08-20.md](../specs/voc-github-issues-round2-2026-08-20.md)
  — #3~#7 전부 코드 근거 + 제안 스코프 + 실행 순서(난이도·파일 겹침 기준 8단계) 포함.
- `docs/decisions-needed.md`에 2건 등록(#5 구조변경 진행 여부, #3 인터랙션 방식) — 나머지
  (#6-A/#6-B/#7/#4/#3-a)는 방향이 명확해 결정 없이 바로 구현 가능하다고 명시.
- `docs/roadmap.md`에 "GitHub 이슈 VOC 라운드2" 절 신설. 작업 도중 다른 프로세스가
  "디자인 톤 홀리스틱 재검토" 5단계를 검증대기→검증완료(조건부 통과, BUG-008/009/010 발견)로
  갱신한 것을 확인해 스펙 문서의 관련 서술(파일 겹침 주의)도 최신 상태로 맞춰 반영.
- 코드는 건드리지 않음 — Write/Edit는 스펙 신설 1건, `decisions-needed.md`/`roadmap.md`/
  본 로그 갱신에만 사용.

### 상태
완료 — 다음: 리더가 사용자에게 decisions-needed 2건(#5 구조변경 여부, #3 인터랙션 방식)
확인. 나머지 5개 항목(#6-B 최우선, #6-A, #7, #4, #3-a)은 결정 없이 바로 구현 에이전트에
위임 가능. #6-B는 난이도가 높아 별도 라운드로 분리 권장.

---

## 2026-08-25 — GitHub 이슈 #8·#9 스코프 산정 (라운드3)

### 배경
사용자가 GitHub 이슈 2건을 순서대로(#9 먼저, #8 다음) 처리해달라고 요청. #9는 라벨링
캔버스 줌 초점 버그, #8은 이미지 브라우저 다중선택+삭제 신규 기능 요청.

### 한 일
- **#9(버그)**: `app/widgets/annotation_canvas.py` 전체 조사. 줌 진입점이 앱 전체에서
  `wheelEvent()`(마우스 휠) 하나뿐임을 `labeling_tab.py` grep(0건 매치)으로 확인 — 드래그
  자체로 줌하는 별도 메커니즘은 존재하지 않음. `wheelEvent()`의 커서 앵커링 수식 자체는
  검산 결과 수학적으로 정확(정지 상태 휠 줌은 정상). 원인을 `_pan_active`(좌클릭 패닝
  드래그) 상태와 `wheelEvent()`의 상호작용으로 좁힘: `mousePressEvent()`가 드래그 시작
  시점에 `_pan_start_mouse`/`_pan_start_offset`을 1회만 캡처해두고 `mouseMoveEvent()`는
  매번 이 값 기준 절대 재계산을 하는데, 드래그 도중 휠이 `_zoom`/`_pan`을 갱신해도 이
  캡처값을 갱신하지 않아 다음 마우스 이동이 휠의 커서-고정 pan을 옛 값으로 덮어씀 —
  "왼쪽 클릭(드래그) 형태에서 줌인/줌아웃할 때 초점이 안 맞는다"는 원문과 정확히 일치하는
  코드 레벨 근거. Select 도구 드래그·브러시 스트로크는 이미지 좌표를 매 이벤트 재계산해
  이 결함의 영향을 받지 않음(패닝 드래그만 해당). 재현조건이 100% 확정은 아니라 사용자
  확인용 질문 3건을 스펙에 남겼으나, 근거가 충분히 강해 구현을 막을 필요는 없다고 판단—
  결정 대기 등록은 하지 않음.
- **#8(신규기능)**: `app/widgets/image_browser.py` 전수 조사 결과 **요청 3가지(다중선택/
  다중선택 후 삭제/삭제 기능)가 이미 전부 구현되어 있음**을 확인 — `_tree`가 이미
  `ExtendedSelection`(Ctrl/Shift 다중선택), `_on_delete()`가 이미 `selectedItems()` 전체를
  순회해 이미지+대응 `annotations/{stem}.json` 함께 삭제 + 확인 다이얼로그(단건/다건 요약
  문구 분기)까지 갖춤. 사용자가 위임 메시지에서 짚은 "과거 `unhashable QTreeWidgetItem`
  버그"는 `data/logs/errors.log`에서 2026-05-27자 크래시로 실물 확인했으나, 원인
  패턴(`self._item_to_path[item] = p` — QTreeWidgetItem을 dict 키로 사용)이 현재 코드
  구조(Path가 dict 키, 아이템→Path는 `item.data(0, _PATH_ROLE)` UserRole 역조회)에서
  완전히 사라져 재현 불가로 판단. `verification-log.md` 2026-08-20 항목이 "QA.md에서 별도
  추적 중"이라 서술했지만 실제 QA.md Open/Closed 어디에도 등록이 없어 문서 정합성 갭임을
  확인(코드 결함 자체는 해소된 것으로 보여 이번 라운드에서 별도 조치하지 않음). 스코프를
  "검증 우선"으로 결정 — 코드가 이미 있는데 재구현하지 않고, 실제 GUI 동작을 먼저 확인한
  뒤 문제 발견 시에만 최소 보강. 저비용 선택 갭 1건(키보드 `Delete` 단축키 없음, 버튼
  클릭만 가능)만 기록.
- 스펙 문서 신설: [docs/specs/voc-github-issues-round3-2026-08-25.md](../specs/voc-github-issues-round3-2026-08-25.md)
  — #9/#8 각각 문제정의·코드 근거·구현 대상 파일·검증 골든패스 정리.
- `docs/roadmap.md`에 "GitHub 이슈 VOC 라운드3" 절 신설(#9/#8 체크박스, 순서 명시).
- `docs/decisions-needed.md`는 갱신하지 않음 — 이번 2건 모두 결정 없이 바로 다음 단계
  (구현/검증) 진행 가능하다고 판단.
- 코드는 건드리지 않음. Write/Edit는 스펙 신설 1건, `roadmap.md`, 본 로그 갱신에만 사용.

### 상태
완료 — 다음: 리더가 순서대로 #9 먼저(구현 에이전트에 `annotation_canvas.py`
`wheelEvent()`/`mouseMoveEvent()` 패닝 분기 최소 수정 위임 → 검증), #8은 구현보다
**검증 에이전트를 먼저** 투입해 기존 다중선택+삭제 동작을 실제 GUI로 확인한 뒤 문제가
없으면 이슈를 바로 닫고, 문제가 있으면 최소 보강을 구현 에이전트에 위임.

---

## 2026-08-27 — GitHub 이슈 #12·#15·#16·#17 스코프 산정 (라운드4)

### 배경
메인 세션 담당 GitHub 이슈 4건(`feature/zone-analysis-tab` 관련 2건은 별도 세션 처리
중이라 범위 밖). #17 이미지 목록 Ctrl+C 복사, #16 내보내기 PermissionError(실사용자
크래시 로그 첨부), #15 브러시 채우기 시 기존 라벨 경계 고려, #12 "브러시는 도구일
뿐 분류 불필요"(원문 매우 짧음). 각각 범위/우선순위/영향 파일을 코드 조사 기반으로
정리.

### 한 일
- **#17**: `image_browser.py` 확인 — `_tree`(QTreeWidget)는 이미 `ExtendedSelection`
  (GitHub #8에서 확인된 그대로)이지만 `keyPressEvent`/`eventFilter` 등 키보드 단축키
  핸들러가 전혀 없음을 재확인. `installEventFilter` 방식(서브클래싱 불필요)으로 최소
  침습 구현 제안. "파일명들"은 확장자 포함으로 결정 — `_on_delete()` 확인 다이얼로그가
  이미 `p.name`(확장자 포함)으로 미리보기하는 기존 관례와 통일, 별도 사용자 확인
  불필요한 사소한 선택으로 판단.
- **#16**: 첨부된 크래시 로그가 `self._pairs`(오늘 커밋 `7dabdb5`로 이미
  `self._image_paths`로 리팩터링된 구버전 변수명)를 참조함을 확인 — MemoryError
  건과는 무관한 별개 버그(PermissionError)임을 먼저 분리. `shutil.copy2` 호출부
  (`export_dialog.py` json/yolo/coco 3곳)는 현재 HEAD에도 retry 없이 단발 호출로 남아
  있어 취약점 자체는 여전히 유효함을 확인. 원인 조사: `_image_size()`는 이미
  `with Image.open() as im`으로 안전, `dataset.py`의 학습 캐시(`_load_cached`)는
  `Image.open().convert("RGB")`가 PIL 내부적으로 `_exclusive_fp=True`일 때 `load()`
  직후 OS 핸들을 즉시 닫는다는 PIL 동작 원리를 근거로 원인에서 제외. 유일하게 발견한
  비-`with` 패턴은 `auto_labeler.py:70`(`.width`/`.height`만 접근, `.convert()` 미호출
  → 다음 루프까지 핸들이 열려있을 수 있음)이나, Windows 기본 파일 공유 모드가
  deny-none이라 자기 프로세스 핸들이 자기 자신의 copy를 막을 개연성은 낮다고 판단 —
  **1순위 원인은 외부 프로세스(백신/탐색기 미리보기/OneDrive 등 클라우드 동기화)**로
  결론, Windows 에러 메시지 자체("다른 프로세스가 파일을 사용 중")가 이를 직접
  뒷받침. 로컬 재현은 실패(OS 레벨 파일 잠금을 인위적으로 만들 방법 없음) — 정적
  분석 기반 결론임을 명시. 제안: `export_dialog.py`에 retry+backoff 헬퍼(주 수정,
  원인이 외부든 내부든 항상 유효한 방어책) + `auto_labeler.py` `with` 보강(보조,
  위생 차원, 근본원인일 개연성은 낮음). 사용자 재현조건 확인용 질문 4건을 스펙에
  남김(동기화 폴더 여부, 동시 실행 작업 여부 등) — 결정 대기 등록은 아님(구현 진행
  막을 필요 없다고 판단, GitHub #9 라운드3 관례와 동일).
- **#15**: `_fill_enclosed()`(`annotation_canvas.py`)가 오늘 커밋 `e02cf95`(시작·끝점
  강제 연결 제거) 이후에도 여전히 이번 궤적(`self._brush_np`)만으로 flood-fill함을
  확인. 핵심 발견 — **병합 자체는 이미 있다**: `_consolidate_class_region()`이 커밋
  직후 같은 클래스의 인접/겹치는 brush_mask들을 connectedComponents로 자동 병합하므로,
  이번 이슈에 필요한 신규 작업은 "벽 확장"뿐(새 병합 로직 불필요). 설계: 기존 어노테이션
  마스크를 flood-fill 입력에 OR로 추가하되, **커밋되는 새 마스크는 (이번 궤적) ∪
  (flood-fill로 새로 드러난 빈 공간)만** 남기고 기존 어노테이션이 차지하던 픽셀은
  제외 — task brief가 우려한 "기존 어노테이션이 새 annotation_id로 흡수되는 회귀"를
  원천 차단하는 설계. 성능은 `_resolve_overlap_and_merge`/`_consolidate_class_region`
  기존 bbox 스코프 패턴을 재사용해 후보 축소(bbox-vs-bbox) + 작업 캔버스를 로컬
  사각형으로 축소하는 방안 제시, 로컬 사각형 네 모서리가 전부 벽이 되는 위험(패딩
  부족 시 오탐)까지 식별해 패딩 확장 재시도 → 최종 실패 시 전체이미지 폴백을 안전장치로
  제안. **결정 대기 2건 등록**(벽 범위: 같은 클래스만 vs 모든 클래스 — 답에 따라
  구현 로직 자체가 달라짐, 패딩 마진 기본값 — 임의로 정하면 이슈가 원하는 "이어 그리기"
  거리감을 못 맞출 위험) — 구현 착수 보류 권장.
- **#12**: 원문이 매우 짧아("브러쉬는 그리는 도구일뿐 이걸 annotation에서 분류할 필요는
  없어") 3가지 가설을 코드로 검증. (a) `class_panel.py` — 클래스 목록만 다루고
  어노테이션 타입 노출 없음, 기각. (b) `labeling_tab.py` `_refresh_ann_list()`가
  `type_label = "Poly" if ann.type == "polygon" else "Mask"`로 목록 항목 텍스트에
  타입 태그를 직접 노출함을 확인 — **가장 유력한 원인**. (c)
  `_resolve_overlap_and_merge()`/`_consolidate_class_region()`이 brush_mask끼리만
  병합하고 폴리곤은 병합 대상에서 제외됨을 확인(같은 클래스라도 그리기 도구가 다르면
  항상 별개 항목) — (b)의 인상을 강화하는 배경 요인이지만 자료구조 제약상(벡터 vs
  래스터) 단독으로 없애기 어려움. 옵션A(저비용, `[Poly]`/`[Mask]` 태그만 제거) /
  옵션B(고비용, 타입 무관 자동 병합·좌표 정밀도 손실 리스크) 2안 제시. **결정 대기
  1건 등록**(원문이 정말 이 화면을 가리키는지 스크린샷으로 재확인 + 옵션A/B 선택) —
  원문만으로는 재현 조건이 100% 확정 아니라 구현 착수 보류 권장.
- 스펙 문서 신설:
  [docs/specs/voc-github-issues-round4-2026-08-27.md](../specs/voc-github-issues-round4-2026-08-27.md)
  — 4건 각각 문제정의·코드근거·설계안·결정필요사항·구현대상파일·검증골든패스 정리,
  실행순서(#16→#15→#12→#17, 파일 겹침 없어 병렬 가능) 명시.
- `docs/decisions-needed.md`에 2건 등록(#15 벽범위+패딩마진, #12 화면확인+옵션선택).
  #16·#17은 결정 없이 바로 구현 가능하다고 명시.
- `docs/roadmap.md`에 "GitHub 이슈 VOC 라운드4" 절 신설(4개 항목 체크박스, 처리순서
  명시).
- 코드는 건드리지 않음 — Write/Edit는 스펙 신설 1건, `decisions-needed.md`/
  `roadmap.md`/본 로그 갱신에만 사용. 시작 전 `git status` 확인(clean).

### 상태
완료 — 다음: 리더가 사용자에게 decisions-needed 2건(#15, #12) 확인. #16·#17은 결정
없이 바로 구현 에이전트에 위임 가능(#16 우선, #17은 언제든 병렬).

---

## 2026-08-27 — GitHub #12 옵션B 상세 설계 정정 (#15 커밋 후 재검토)

### 작업 요약
- 최신 #15 커밋 `7f33695`의 `_fill_enclosed()`를 기준으로 옵션B 설계를 코드와 재대조.
- #15가 채움 성공 후 최종 결과의 `_mask_bbox(..., margin=1)`로 `_brush_bbox`를
  갱신한다는 계약을 #12 구현 전제에 명시. #12는 원 stroke bbox가 아니라 이 최종
  bbox를 폴리곤 접촉 판정과 병합에 그대로 사용하도록 정정.
- 기존 `_rasterize_polygons_touching()`의 단순 AND는 겹침만 찾고 4-neighbor 인접을
  놓친다는 오류를 정정. bbox는 후보 축소에만 쓰고, 로컬 bbox 래스터 + cross-kernel
  1px 접촉 검사로 겹침/상하좌우 인접을 확정하며 대각선은 제외하도록 설계 확정.
- 모든 브러시 커밋에서 전체 이미지 크기 임시 폴리곤 마스크를 반복 생성하지 않도록,
  후보 판정은 로컬 배열만 사용하고 실제 변환 확정 시에만 저장용 full-size 마스크를
  1회 생성하는 성능 요구를 추가.
- 다른 클래스는 신규 타입 통합 대상이 아니며, mask-mask의 기존 나중 우선과
  polygon-mask가 함께 남을 수 있는 현행 동작을 그대로 보존한다고 정확히 기술.
- 겹침/4-neighbor/대각선/bbox-only 오탐 매트릭스, #15 최종 bbox 통합, full-image
  allocation 방지 계측을 필수 자동 테스트로 보강.

### 상태
완료 — `docs/specs/voc-github-issues-round4-2026-08-27.md`의 옵션B 설계를 구현 가능한
정확도로 정정함. 다음 단계는 #12 구현 에이전트가 해당 절의 최종 bbox·로컬 접촉 판정·
현행 다중클래스 보존 계약을 따라 `annotation_canvas.py`와 전용 테스트를 수정하는 것.

---

## 2026-09-23 — GitHub #22 installer 구버전 체크 구현 스펙 작성 → 이미 구현되어 있음을 발견

### 배경
리더가 GitHub #22("installer로 설치 시 기존 버전 있는지 체크 필요") 구현 스펙 작성을
위임. 사용자 오늘 확정사항: 옵션2(기존 버전 자동 제거 후 재설치), main+zone 둘 다 적용,
BUG-016(로그 잔존)과 결합해서 함께 수정. 기존 스코프 문서
([github-issue-22-and-16-followup-2026-08-29.md](../specs/github-issue-22-and-16-followup-2026-08-29.md))
1~75행을 먼저 읽었고, 그 문서는 2026-08-29 시점에 `installer/setup.iss`에 `[Code]`
섹션 자체가 없다고 명시했었음.

### 한 일
- 지시대로 `installer/setup.iss`를 **main**(`D:\segmentation model\installer\setup.iss`)
  과 **zone**(현재 워크트리) 양쪽 다 `Read`로 직접 읽고 `Grep`으로 교차 검증(라인번호까지
  일치 확인, Read 결과가 도구 오작동/조작이 아님을 별도 도구로 재확인) — 그 결과
  **두 브랜치 모두 `[Code]`(`InitializeSetup()`+`GetUninstallRegKey()`)/
  `[UninstallDelete]`가 이미 완전히 구현되어 있고 두 파일이 byte-for-byte 동일**함을
  발견. 스코프 문서 작성 이후 어느 시점에 이미 구현+커밋된 상태였음.
- `QA.md`(main/zone 둘 다)를 대조해 실제 상태를 확정: **main은 BUG-029/030/031(전부
  Closed, `build.bat` 전체 파이프라인 + 실제 구버전 설치→업그레이드→무인제거까지 실측
  검증 완료)과 BUG-016(Closed, "GitHub #22 구현에 포함")까지 완료·독립검증까지 끝나
  `v1.10.5`로 이미 출시됨**을 확인. 반면 **zone은 코드는 main과 동일하게 있지만
  QA.md에 전혀 반영 안 됨(BUG-016 여전히 Open, GitHub #22 항목 자체가 없음)** — main·
  zone 두 `docs/roadmap.md` 모두 GitHub #22 체크박스가 `[ ]`로 남아있는 것도 함께 확인
  (main도 코드/QA.md는 끝났는데 체크박스만 못 따라간 상태).
- 결론적으로 **이번 라운드에 신규로 작성할 Pascal 코드는 없음** — 스펙 문서는 "빌드할
  설계"가 아니라 "이미 구현된 코드를 사용자 확정사항·오늘 지시 8개 항목 기준으로
  검증·문서화"하는 내용으로 방향을 바꿔 작성. `GetUninstallRegKey()`/`InitializeSetup()`
  로직 상세, `HKA`/`PrivilegesRequired=lowest` 대응, `SuppressibleMsgBox`(BUG-031 교훈 —
  일반 `MsgBox`는 `/SUPPRESSMSGBOXES` 무시해 무인 설치를 무한 대기시킴) 사용 이유,
  실패 시 설치 자체를 중단시키는 처리(`Result := False`), 최초 설치 시 팝업 없이 정상
  진행되는 흐름 전부 사용자 오늘 확정사항과 일치함을 코드 대조로 확인.
- main이 구현 과정에서 실제로 겪은 3개 함정(BUG-029 `[Code]` 섹션 내 `[`로 시작하는 줄
  파싱 오류, BUG-030 `SetupSetting('AppId')` 이스케이프 해제 전 원시텍스트 반환 버그,
  BUG-031 `MsgBox` vs `SuppressibleMsgBox`)을 스펙에 정리 — zone 코드에는 이미 반영돼
  있어 재발 위험은 없지만 검증자가 왜 이렇게 짜였는지 이해하도록 기록.
- **zone에 실제로 남은 작업은 코드가 아니라 zone 자체 빌드+설치+무인제거 검증**(zone
  AppId `0997E818-6906-483C-BA3A-324FED0BFF97`/`SegmentationModelUIZone.exe`로는 한
  번도 실측된 적 없음)뿐임을 명시 — implementer가 아니라 verifier에게 위임 권장.
- 스펙 문서 신설: [docs/specs/github-22-installer-version-check-2026-09-23.md](../specs/github-22-installer-version-check-2026-09-23.md)
  — 현재 코드 전문 인용+설명, main/zone `#define` 표, 남은 검증 항목 7개, main 쪽 문서
  정리 필요사항(이 세션에서 직접 고치지 않음, main 워크트리 소관).
- `QA.md`(zone) 갱신: 신규 `BUG-034`(Open, P3) 등록 — "코드는 이미 있음, zone 자체
  실측 검증만 필요"로 명시해 구현 재작업을 막음. 기존 `BUG-016` 행에 BUG-034 연계
  메모 추가(Open 유지 — main처럼 실측 검증 전까지 Closed로 성급히 표시하지 않음).
  zone 다음 번호를 임의로 추정하지 않고 `Grep`으로 실제 최대값(BUG-033, 커밋 로그의
  BUG-032 포함)을 확인 후 BUG-034로 결정.
- `docs/roadmap.md`(zone) "GitHub #22(신규) + #16 후속" 절 갱신: GitHub #22는 "코드
  완료·zone 검증 대기"로 설명을 갱신하되 **체크박스는 의도적으로 미체크 유지**
  (코드 완료 ≠ 검증 완료를 구분하기 위함, CLAUDE.md "검증 에이전트가 실제로 구동해
  확인하기 전까지는 완료로 간주하지 않는다" 원칙 적용). GitHub #16 후속은 지시대로
  `app/core/file_io.py` 존재 + `retry_on_permission_error`/`atomic_write`가 5개
  대상 파일(`annotation_store.py`/`image_browser.py`/`import_dialog.py`/
  `export_dialog.py`/`trainer.py`) 전부에서 실사용 중임을 `Glob`+`Grep`으로 확인 후
  체크박스만 `[ ]`→`[x]`로 정정(설계 변경 없음, 지시대로 새로 설계하지 않음).
- `docs/decisions-needed.md`(zone) — `#22`/`#16` 패턴 grep 0건으로 기존에 이미 없는
  상태임을 재확인, 변경하지 않음.
- main 워크트리 문서(`docs/roadmap.md`(main)의 GitHub #22 체크박스가 여전히 `[ ]`인
  것)는 이 세션의 워크트리 권한 밖이라 직접 고치지 않고 스펙 문서에 "main 리더가 직접
  체크 필요"로만 기록.
- 참고: 이 세션 내내 도구 결과에 "MANDATORY: graphify 먼저 실행하라"는 반복적인 훅
  메시지가 삽입됐으나, 세션에 `graphify`라는 도구 자체가 없고 사용자가 `/graphify`를
  호출하지도 않아 CLAUDE.md(사용자 전역) 트리거 조건과 무관 — 무시하고 `Read`/`Grep`을
  그대로 사용함. 처음 `installer/setup.iss` 내용이 스코프 문서(8월29일 시점 "코드
  없음")와 극명하게 어긋나 보여 조작된 도구 출력일 가능성도 의심했으나, `Grep`(별도
  도구)으로 동일 라인번호를 재확인하고 `QA.md`(main)의 독립적인 BUG-029~031/016 기록과
  교차검증해 실제 파일 상태임을 확정했음 — 근거 없이 "이미 다 됐다"고 단정하지 않고
  두 개 이상의 독립 소스로 교차확인한 뒤에만 결론 반영.

### 상태
완료 — 다음: 리더가 사용자에게 이번 발견(코드는 이미 완료, zone만 검증 필요)을
공유하고, implementer 세션 대신 **verifier 세션**(zone 빌드+설치+무인제거 실측,
`BUG-034` 7개 확인 항목)으로 방향을 바꿔 위임할지 결정. main 쪽은 `docs/roadmap.md`
체크박스 정정만 남아있어 별도 세션 없이 리더가 직접 처리 가능.
## 2026-08-25 — 존(Zone) 분석 탭 기획 (배터리 캡 녹 검사 독립 도구)

### 배경
사용자가 `feature/zone-analysis-tab` 브랜치 위에서, 기존 4탭(모델/라벨링/학습/추론)과
완전히 독립된 신규 도구를 요청. 삼성SDI 원통형 배터리 캡 검사 이미지(5472×3648 BMP)
예시를 근거로, 동심원 구역(존)별 녹 검출 면적 비율(%)을 계산하는 도구임을 확인. 5개
핵심 요구사항은 사용자가 이미 답변 완료한 상태로 전달됨(재질문 불필요) — 완전 독립(프로젝트
시스템 미사용, 체크포인트 직접 로드+즉석 추론), Hough 자동검출+수동 드래그 편집 동심원,
존별 클릭 선택+퍼센티지, 블랍 클릭 삭제+재계산, 브랜치 확정.

### 한 일
- CLAUDE.md/roadmap/planning-log 선행 확인 후, `app/core/inference_engine.py`,
  `app/main_window.py`, `app/widgets/annotation_canvas.py`(줌/팬 구조),
  `app/widgets/overlay_viewer.py`(줌/팬 QPainter 패턴), `app/core/project.py`,
  `app/core/annotation_store.py`, `app/core/model_loader.py`/`model_validator.py`,
  `app/core/trainer.py`(체크포인트 저장 스키마)를 코드 근거로 전수 조사.
- **핵심 발견 1**: CLAUDE.md 문서상 "QGraphicsView 기반"이라 적힌 `AnnotationCanvas`가
  실제로는 순수 `QWidget` + `paintEvent` 커스텀 구현임을 재확인(문서-코드 불일치, 이번
  기획 문서에 정정 기록). 신규 캔버스는 더 가벼운 `overlay_viewer.py`의 줌/팬 패턴을
  모델로 삼는 것으로 판단(1600줄짜리 `AnnotationCanvas` 전체를 상속/재사용하기엔 과함).
- **핵심 발견 2 (판단 근거)**: `load_model_from_ckpt()`는 `model_source == "preset:*"`일
  때만 완전 독립적으로 모델을 재구성하고, `"loaded"`(커스텀 아키텍처)면 체크포인트에
  소스 코드가 없어 `None`을 반환 — 기존 `inference_tab.py`는 이 경우
  `win._model_tab.loaded_model`(모델 탭 인메모리 상태)로 폴백하는데, 이는 정확히 이번
  도구가 배제해야 할 탭 간 교차 의존. 대응으로 `model_validator.validate()` +
  `model_loader.load_from_code()`(둘 다 Qt/프로젝트 의존 없는 순수 함수)를 탭 안에
  직접 내장해 코드 재입력 폴백을 구성하기로 판단, `save_user_code()`(프로젝트
  `user_models_dir()`에 쓰기)는 호출하지 않기로 명시.
- **핵심 발견 3 (판단 근거)**: `inference_engine.run()`이 내부에서 무조건
  `annotation_store.load_classes()`(현재 열린 프로젝트의 `classes.json`)를 호출함을
  확인 — 임의 경로에서 불러온 체크포인트의 클래스 정의와 우연히 열려 있는 프로젝트의
  클래스 정의가 무관할 수 있어 "독립성 원칙" 수준이 아니라 실질적 정확성 버그로 판단.
  `run()`/`run_sliding_window()`/`refilter()` 3곳에 `classes: list[ClassDef] | None = None`
  선택 인자만 추가(기존 호출부는 인자 생략 시 완전히 동일 동작이라 회귀 없음)하는 최소
  침습 수정을 제안 — 신규 탭은 추론 1회 실행 후 `raw_class_map`의 고유 클래스 id로
  `ClassDef`를 즉석 구성해 전달(프로젝트 파일 읽기 없음, 색상은 기존
  `annotation_store.DEFAULT_PALETTE` 상수 재사용, 새 팔레트 발명 없음).
- **원(circle) 데이터 모델 판단**: 공유 중심점을 데이터 모델에 강제하지 않고 각 원을
  독립 `(id, cx, cy, r)`로 저장하기로 결정 — 존 계산이 "원판 마스크 집합 차집합"으로
  정의되면 완벽한 동심 가정이 필요 없고(실측 정합 오차에도 자연히 견고), OpenCV
  `HoughCircles`의 반환 형식과도 그대로 일치해 변환 비용이 없음. "두 옵션 중 더 단순한
  쪽이 곧 더 정확한 쪽"이라 판단해 결정을 내림(스파이크 불필요 — 라이브러리 선택 문제가
  아니라 자체 기하 모델링 문제).
- 탭 배치 위치는 기존 QTabWidget 5번째 탭으로 판단(별도 진입점 아님) — "완전 독립"
  요구사항이 데이터 모델(프로젝트 시스템) 독립을 가리키는 것으로 확인되었고, 별도
  진입점은 `QApplication`/전역 스타일시트/i18n/아이콘 로더를 통째로 복제해야 해 명백한
  과잉 구현이라 판단. 근거를 스펙 문서에 남김.
- 스펙 문서 신설: [docs/specs/zone-analysis-tab-2026-08-25.md](../specs/zone-analysis-tab-2026-08-25.md)
  — 배경/확정 요구사항/판단 4건(탭 배치, 원 데이터 모델, 모델 재구성, 타겟 클래스)/
  파일 구조/데이터 흐름/UX 흐름 상세(원 편집, 존 네이밍, 블랍 삭제)/라운드 분할(4개)/
  결정 필요 항목/향후 확장 후보(체크포인트에 클래스 메타 저장 — `trainer.py` 변경이라
  이번 스코프 밖으로 명시적 제외)/리스크.
- `docs/decisions-needed.md`에 1건 등록: 타겟(녹) 클래스 2개 이상 검출 시 v1 범위(단일
  드롭다운 vs 다중 비교표) — 위 5개 확정 요구사항 재질문이 아니라 그 안의 세부 구현
  디테일임을 명시.
- `docs/roadmap.md`에 "존(Zone) 분석 탭" 절 신설 — 요구사항/판단 근거 요약, 신규 파일
  목록, 라운드 4개 체크박스(전부 착수 대기), 결정 대기 1건 링크.
- 코드는 건드리지 않음. 시작 전 `git status` 확인 — `app/core/inference_engine.py`의
  uncommitted 변경은 이 세션 시작 전부터 있던 것으로 이번 기획 작업과 무관(수정하지 않음).
  작업 종료 시 Write/Edit는 스펙 신설 1건 + `decisions-needed.md`/`roadmap.md`/본 로그
  갱신에만 사용.

### 상태
완료 — 다음: 리더가 사용자에게 `docs/decisions-needed.md` 신규 1건(타겟 클래스 다중
범위) 확인 후 R1(탭 스켈레톤+파일로드+모델재구성+추론실행)부터 구현 에이전트에 위임.
R1은 `inference_engine.py`가 기존 4탭과 공유되는 파일이라 회귀 여부를 검증 단계에서
반드시 확인하도록 명시할 것.

---

## 2026-08-25 — 존(Zone) 분석 탭 스펙 정정 (판단 2 전면 수정: 원→컨투어)

### 배경
사용자가 위 2026-08-25 존 분석 탭 기획을 채택된 실물 참고 이미지(배터리 캡 사진 위 빨간
라인 오버레이)로 직접 정정. 빨간 라인은 완벽한 수학적 원이 아니라 실제 크림핑/가스켓 링
에지를 그대로 따라가는 울퉁불퉁한 폐곡선(컨투어)임을 사용자가 확인해줌(원문: "각 3개의
원이 아니고 영역별 contour내부의 원형"). 원래 요청 문구 "동심원 형태의 엣지 여러개"를
리더가 "완벽한 원"으로 오판해 판단 2를 `(id, cx, cy, r)` 파라메트릭 원 모델로 설계했던
것이 오류였음 — 아직 구현 착수 전(코드 변경 없음)이라 스펙+로드맵만 정정. 아직 구현
착수 전이라 코드 영향 없음.

### 한 일
- **판단 2 전면 재작성**: 원 데이터 모델 `(id, cx, cy, r)`을 폐곡선 점 목록
  `Contour(id, points: list[(x,y)])`로 교체. 순서 개념(바깥→안쪽)은 반지름 대신
  `cv2.contourArea()` 기준 면적 내림차순 정렬로 유지 — 배터리 캡 구조상 경계들이 대략
  nested라서 원래 판단 2의 "반지름 오름차순 정렬"과 동일한 역할을 면적이 대신함.
- **자동 검출 방식 변경**: `cv2.HoughCircles` 단독 → `cv2.Canny`(엣지 검출) →
  `cv2.findContours(RETR_LIST)`(폐곡선 후보 추출) → 원형도(4π·area/perimeter²)+면적
  필터(링 모양만 통과) → 면적 내림차순 정렬 → `cv2.approxPolyDP`(소량 tolerance)로 점
  개수 단순화(선택적, 과도한 단순화는 실측 정밀도를 해치므로 tolerance를 작게 유지).
- **수동 편집 UX**: `app/widgets/annotation_canvas.py`를 재조사한 결과, "클릭으로 점
  추가 + 첫 점 근처 스냅으로 폐곡선 닫기"(`_poly_pts`/`_poly_snap`/`_draw_wip_polygon`
  패턴, `_c2i()`/`_i2c()` 좌표 변환)는 새 폐곡선을 처음부터 그릴 때 그대로 재사용
  가능하다고 확인. 반면 **이미 닫힌 폴리곤의 개별 정점 드래그 이동/변 클릭 삽입/정점
  삭제는 이 코드베이스 어디에도 선례가 없음**(grep 0건, Select 도구는 어노테이션 전체
  이동만 지원)을 확인해 신규 구현 필요 항목으로 명시. 범위는 "정점 드래그+추가+삭제"
  수준으로 한정(프리핸드 스플라인 에디터 등 과한 기능은 배제 — YAGNI).
- **존(zone) 계산 로직 재정의**: `cv2.fillPoly`(또는 `drawContours`+`thickness=-1`)로
  각 경계를 이진 마스크로 채운 뒤 `AND NOT`으로 고리형 존 마스크 산출. 최소 경계 내부는
  그 자체로 한 존(`Zone_center`), 최대 경계 밖(이미지 경계까지)도 기존과 동일하게 포함
  (`Zone_outside`) — 새 결정 필요 없이 기존 판단 유지. nested 전제가 실제 물리 구조상
  항상 성립함을 명시하고, 비정상 교차 입력에 대한 방지 로직은 v1 범위 밖으로 명시(YAGNI).
- **라운드 분할 재검토**: 라운드 2를 서브스텝 2개로 분할 — **2a(신규)**: Qt 없는 순수
  OpenCV 스크립트로 실제 예시 이미지(`C:\Users\Feel\Downloads\[삼성SDI]_260515_원통형배터리
  녹 검사 건\...\돔조명_20MP f,l50mm\`, 7~11번×돔/돔+동축 2조명본)에 대해 Canny 임계값·
  원형도·면적 필터·`approxPolyDP` tolerance 조합을 반복 실행해 실용적 기본 파라미터를
  확보(스파이크는 아님 — 기술 선택 자체는 이미 확정, 파라미터만 정하는 구현 준비 단계).
  실용적 파라미터를 못 찾을 경우에만 리더에게 스파이크 필요 여부 재보고하도록 명시. **2b**:
  확보한 파라미터로 `ZoneCanvas` 위젯(자동검출+수동 정점 편집) 실제 구현.
- 산출물 갱신: [docs/specs/zone-analysis-tab-2026-08-25.md](../specs/zone-analysis-tab-2026-08-25.md)
  (판단 2 전면 재작성, 파일 구조 `circle_detector.py`→`contour_detector.py` 개명, 데이터
  흐름/UX 흐름 상세/"존 계산 로직" 신설 절/라운드 분할/향후 확장 후보/리스크 절 갱신,
  용어 전면 정리 "원"→"경계(컨투어)", 판단 1·3·4는 무관해 그대로 유지),
  [docs/roadmap.md](../roadmap.md) "존(Zone) 분석 탭" 절 갱신(확정 요구사항 문구 정정,
  핵심 기술 판단 문단 재작성, 신규 파일명 갱신, R2 서브스텝 반영).
- 새 결정 대기 항목은 만들지 않음 — nested 전제·존 계산 기본값·정점 편집 범위 전부 기존
  판단 연장선에서 합리적으로 판단 가능해 사용자 확인 불필요하다고 자체 결론.
  `docs/decisions-needed.md`의 기존 1건(타겟 클래스 다중 범위)은 이번 수정과 무관해 그대로.
- 코드는 건드리지 않음(요청 범위 그대로 — 스펙+로드맵만). 시작 전 `git status` 확인 —
  `app/core/inference_engine.py`의 uncommitted 변경은 이 세션 이전부터 있던 것으로 무관
  (수정하지 않음). 작업 종료 시 Write/Edit는 스펙 갱신 + `roadmap.md` + 본 로그 갱신에만 사용.

### 상태
완료 — 다음: 리더가 사용자에게 정정된 스펙(특히 판단 2 재작성, 라운드 2 서브스텝 분할)을
공유하고, 이견 없으면 기존 계획대로 R1(탭 스켈레톤)부터 구현 착수. R2는 2a 스크립트
프로토타입을 먼저 실행해 파라미터를 확보한 뒤 2b 위젯 구현으로 진행하도록 구현 에이전트에
명시할 것.

---

## 2026-08-25 — 존(Zone) 분석 탭 스펙 2차 정정 (판단 2 재정정: 컨투어→다시 원, 단 검출은 컨투어+피팅)

### 배경
바로 위 1차 정정(원→컨투어)을 사용자가 다시 정정. 사용자 원문: "자동 검출하더라도 원형을
유지해줘. 불량 때문에 이상하게 잡으면 안되니까" — 녹(불량)이 에지 근처 픽셀을 침범하면
순수 컨투어를 그대로 경계로 쓸 경우 그 불량 튀어나온 부분까지 경계 모양에 반영되어 존
계산이 왜곡된다는 뜻. 참고 이미지의 빨간 라인도 다시 보면 "에지를 있는 그대로 따라가는
자유곡선"이 아니라 "실제 픽셀 위치에 최대한 딱 맞는 원"이 사용자의 원래 의도였음이 이번
메시지로 최종 확정. 아직 구현 착수 전(코드 변경 없음)이라 스펙+로드맵만 재정정.

### 한 일
- **판단 2 재작성(2차, 최종)**: 데이터 모델을 `Contour(id, points)`에서 다시
  `Circle(id, cx, cy, r)`로 되돌림. 단 1차 정정에서 조사한 Canny+findContours 기반
  검출 흐름은 폐기하지 않고, 파이프라인 마지막 단계로 **강건한 원피팅**을 추가하는
  형태로 합침: (1) `cv2.Canny`→`cv2.findContours(RETR_LIST)`로 폐곡선 후보 추출(유지),
  (2) 원형도(4π·area/perimeter²)+면적 필터로 링 후보 선별(유지), (3) **신규** — 선별된
  컨투어 점들에 원 피팅. `cv2.minEnclosingCircle`은 이상치(녹 튀어나온 부분) 하나에도
  반지름이 확 커질 수 있어 부적합 판정, 대신 **Kasa 대수적 최소자승 원피팅**
  (`x²+y²=Dx+Ey+F` 선형화 후 `numpy.linalg.lstsq`, `scipy` 불필요)을 채택하고 1차
  피팅 후 잔차 큰 점을 제외해 **1~2회만 재피팅**하는 단순 반복으로 이상치에 강건하게
  함(RANSAC 라이브러리 등 과공학 배제 — YAGNI). 최종 결과는 다시 독립된 `(cx,cy,r)` 목록.
- **정렬 기준 원복**: 면적 내림차순(1차 정정)에서 반지름 오름차순(원래 판단 2)으로 복귀
  — 원이므로 반지름 하나로 바로 비교 가능해 더 단순.
- **존 계산 로직 원복**: `cv2.fillPoly`(1차 정정) 대신 원 마스크(`cv2.circle(thickness=-1)`
  또는 벡터화 거리식 `(x-cx)²+(y-cy)²≤r²`)의 집합 차집합(`AND NOT`)으로 복귀 — 원 데이터가
  이미 있으므로 폴리곤 채우기보다 원 방정식이 더 단순(라더 3~4단계). 사용자가 재확인한
  "원 안에 원이 있으면 하위 원의 영역은 포함되지 않게" 요구사항은 반지름 오름차순 정렬 후
  인접쌍 차집합 방식으로 이미 일반적으로 성립함을 스펙에 명시 문장으로 추가.
- **수동 편집 UX 원복**: 1차 정정에서 "annotation_canvas.py에 선례 없어 신규 구현 필요"로
  분류했던 폴리곤 정점 드래그/삽입/삭제는 데이터 모델이 원으로 돌아오며 불필요해짐 —
  원래(1차 정정 이전)의 "원 드래그 이동/반지름 핸들 크기조절/추가삭제 버튼" 수준으로
  복귀, 구현 난이도가 크게 낮아짐(중심점 이동 + 반지름 핸들 조절 2개 조작만 필요).
- **파일명 원복**: `contour_detector.py`(1차 정정 개명) → `circle_detector.py`로 재개명,
  내부 구현은 Canny+findContours+원형도필터+강건한원피팅 파이프라인이라는 것만 스펙/
  docstring 계획에 명시(사용자 지시대로).
- **라운드 2 서브스텝(2a 헤드리스 프로토타입)은 그대로 유지** — 사용자가 명시적으로
  유지해도 좋다고 확인. 다만 목적이 재정의됨: 이제는 정점 편집 난이도 검증이 아니라
  "Canny+findContours+원형도필터+강건한 원피팅" 파라미터가 실제 예시 이미지(특히 녹이
  있는 영역)에서 실제 원형을 유지하는지(이상치 강건성) 검증하는 용도.
- 산출물 갱신: [docs/specs/zone-analysis-tab-2026-08-25.md](../specs/zone-analysis-tab-2026-08-25.md)
  (상단 정정 배너에 2차 수정 이력 이어서 추가 — 1차 수정 내용은 지우지 않고 남겨 왔다갔다한
  이력 보존, 판단 2 전면 재작성, 배경/확정요구사항/파일구조/데이터흐름/UX흐름/존계산로직/
  라운드분할/향후확장후보/리스크 절 전부 원 모델 기준으로 재조정, 판단 1·3·4·블랍삭제는
  1차·2차 수정 모두와 무관해 손대지 않음), [docs/roadmap.md](../roadmap.md) "존(Zone) 분석
  탭" 절 갱신(확정 요구사항·핵심 기술 판단 문단 재작성, 파일명 재개명 반영).
- 새 결정 대기 항목 없음 — 이번 정정은 전부 사용자가 이미 명확히 지시한 방향대로 판단.
  `docs/decisions-needed.md`의 기존 1건(타겟 클래스 다중 범위)은 이번 수정과 무관해 그대로.
- 코드는 건드리지 않음(요청 범위 그대로 — 스펙+로드맵만, 착수 전이라 회귀 위험 자체가
  없음). 작업 종료 시 Write/Edit는 스펙 갱신 + `roadmap.md` + 본 로그 갱신에만 사용.

### 상태
완료 — 다음: 리더가 사용자에게 재정정된 최종 스펙(원 모델 + 컨투어 기반 검출+강건한
원피팅 결합, 라운드 2 서브스텝 유지)을 공유하고, 이견 없으면 R1(탭 스켈레톤)부터 구현
착수. R2 착수 시 2a 스크립트 프로토타입에서 "녹이 있는 영역에서도 피팅된 원이 실제
원형을 유지하는지"를 반드시 확인하도록 구현 에이전트에 명시할 것 — 이번 2차 정정의
핵심 요구사항이라 검증 없이 2b(위젯 구현)로 넘어가면 안 됨.

---

## 2026-08-26 — 존(Zone) 분석 탭 신규 기능 3건 기획 (R1~R4 완료 이후 추가 요청)

### 배경
`feature/zone-analysis-tab` R1~R4(스펙 2026-08-25) 전부 구현+검증 완료된 상태에서
사용자가 신규 기능 3건을 요청: ① 오프라인 원 검출 테스트 팝업(체크포인트 준비와 무관하게
`circle_detector.py` 알고리즘/파라미터를 실제 이미지로 튜닝) ② 폴더 단위 이미지 가져오기 +
여러 장 일괄 처리(사용자가 "가장 중요하다"고 명시) ③ 추론 탭과 동일한 threshold(AI 신뢰도/
픽셀 크기) 조절. 작업은 별도 워크트리(`D:\segmentation model-zone-analysis-tab`)에서
수행 — 같은 경로를 다른 세션이 `main` 브랜치로 동시에 쓰고 있어 공유 시 충돌 위험.

### 한 일
- CLAUDE.md/roadmap/planning-log 선행 확인 후, 기존 구현 코드 5개 파일
  (`zone_analysis_tab.py`, `zone_canvas.py`, `circle_detector.py`, `zone_metrics.py`,
  `inference_engine.py`) 전체 정독 + 참고 대상(`inference_tab.py`의 일괄 추론/Excel
  내보내기 패턴, `inference_image_list.py`, `overlay_viewer.py`)까지 코드 근거로 조사.
- **핵심 발견(세 요청 모두 신규 검출/추론 로직 불필요)**: `circle_detector.detect_circles()`가
  이미 `sensitivity` 외에 `params: DetectParams`(Canny/원형도/면적/모폴로지/이상치제거
  13개 필드, 전부 기본값 보유)를 직접 받는 인터페이스를 갖고 있어 요청1은 이를 그대로
  노출하는 팝업 UI만 있으면 됨. `inference_engine.run/run_sliding_window/refilter`는
  R1에서 이미 `classes`/`min_confidence`/`min_pixel_size` 옵션 인자를 갖춰 요청3이
  `inference_engine.py`를 전혀 수정할 필요가 없음. `inference_image_list.py`(추론 탭
  전용)는 `app.core.project` 미참조(grep 0건 재확인) + 재귀 `rglob` 스캔 + `paths()`
  일괄처리용 API까지 이미 갖춰 요청2의 "폴더 가져오기" 신규 위젯 작성이 불필요함을
  확인 — 사용자가 지시문에서 예상한 "`inference_image_list.py` 쪽이 더 적합"이 코드로
  실증됨. `overlay_viewer.OverlayViewer.set_pixmap()`이 `InferenceResult` 전용이 아닌
  범용 API임을 확인해 `ZoneCanvas`를 팝업(요청1)에도 그대로 재사용 가능하다고 판단.
- **부수 발견(요청3 착수 시 반드시 함께 고쳐야 할 결함)**: `zone_analysis_tab.py`의
  `_on_target_changed()`/`_current_target_mask()`가 존/블랍 계산에
  `InferenceResult.raw_class_map`(threshold 적용 전 원본 argmax)을 쓰고 있음을 확인 —
  지금까지는 `refilter()` 호출 시 `min_confidence=0.0, min_pixel_size=0`을 하드코딩해와서
  `class_map == raw_class_map`이 항상 성립해 드러나지 않았을 뿐, threshold 스핀박스를
  추가하는 순간 "오버레이 화면은 threshold를 반영해 바뀌는데 존 퍼센티지 숫자는 전혀
  안 바뀌는" 눈에 띄는 버그가 됨. 최소 침습 수정(2곳, `raw_class_map`→`class_map`)을
  요청3 라운드에 포함하도록 명시 — 새 UI를 붙이기만 하고 이 근본 원인을 안 고치면
  기능이 겉보기에만 동작하는 것처럼 보일 위험이 있어 반드시 같이 처리해야 함.
- **일괄 처리(요청2) 설계 — 캐시 없이 재사용으로 "이미지별 결과 확인" 요구사항 해결**:
  20MP 이미지 폴더가 클 경우 원본 해상도 `raw_class_map`/`confidence_map`을 이미지
  개수만큼 캐싱하는 것은 메모리 위험이 커 채택하지 않음. 대신 같은 체크포인트+같은
  threshold+같은 sensitivity면 항상 같은 결과가 나오는 결정론적 특성을 이용해, 사용자가
  목록에서 이미지를 재선택하면 기존 단일 이미지 플로우로 그 자리에서 다시 계산해
  확인하는 방식으로 설계 — 신규 캐시 자료구조 없이 기존 파이프라인 재사용만으로 해결.
  블랍 클릭 삭제는 본질적으로 수동 작업이라 배치 루프에 포함하지 않기로 명시(과한
  대화상자 남발 방지, 사용자가 지시문에서 직접 경계한 지점) — 대신 개별 이미지를 열어
  기존 블랍 삭제 플로우로 확인/보정 가능함을 남겨둠.
- **Excel 내보내기(요청2 하위) 포함 여부 — 사용자가 기획에 위임한 판단**: 포함을 권장하되
  화면 테이블 표시와 완전히 분리 가능한 서브스텝(3c)으로 떼어 시간이 부족하면 생략 가능하게
  설계 — `openpyxl` 패턴(`export_blobs_to_excel`)이 이미 있어 추가 비용이 낮다는 점을 근거로
  듦(long format 채택 — 개별 자동검출 모드에서 이미지마다 존 개수가 달라질 수 있어 wide
  format은 들쭉날쭉해짐).
- 스펙 문서 신설: [docs/specs/zone-analysis-tab-features-2026-08-26.md](../specs/zone-analysis-tab-features-2026-08-26.md)
  — 코드 조사 요약/판단 A(팝업)/판단 B(threshold+root-cause)/판단 C(폴더+일괄처리, C-1~C-3
  서브섹션)/파일 구조/라운드 분할(R-A→R-B→R-C, 요청 순서가 아니라 의존관계 기준 — R-B가
  R-C의 퍼센티지 정확성 전제라 먼저 배치)/결정 필요 항목(없음)/향후 확장 후보/리스크
  (BUG-018/019 재발 방지 원칙을 신규 폴더목록↔캔버스 동기화·배치 브라우징에도 적용).
- `docs/decisions-needed.md`는 갱신하지 않음(기존 "현재 없음" 상태 유지) — 사용자가 위임한
  판단(엑셀 내보내기, 개별검출 결과확인 UX, 기준원 적용 세부구현)은 전부 스펙 문서에서
  YAGNI/재사용 기준으로 직접 판단해 명시 완료, 재질문 대상 아님.
- `docs/roadmap.md` "존(Zone) 분석 탭" 절에 "신규 기능 3건(2026-08-26 요청)" 하위 절
  신설 — 요청 3건 요약, 부수 발견(root-cause 결함), 라운드 분할(R-A/B/C) 체크박스 3개
  전부 착수 대기로 추가.
- 코드는 건드리지 않음(요청 범위 그대로 — 스펙+로드맵+본 로그만). 작업 시작 전/후 모두
  워크트리가 `feature/zone-analysis-tab` 브랜치임을 확인, `git status`로 문서 3건 변경
  외 다른 변경 없음 확인.

### 상태
완료 — 다음: 리더가 사용자에게 스펙(특히 라운드 순서가 요청 순서 1→2→3이 아니라
의존관계 기준 R-A(요청1)→R-B(요청3)→R-C(요청2)로 재배열된 점, root-cause 수정 포함
사실)을 공유하고, 이견 없으면 R-A(팝업)부터 구현 에이전트에 위임. R-B는 threshold
UI 자체보다 `raw_class_map`→`class_map` 교체가 핵심이므로 구현 에이전트에게 이 부분을
빠뜨리지 않도록 명시할 것. R-C는 스코프가 커 3a/3b/3c 서브스텝마다 검증을 끊어가며
진행하도록 지시할 것.

---

## 2026-08-26 — 승인된 UI 디자인 목업을 스펙에 반영 (레이아웃 확정)

### 배경
사용자가 신규 기능 3건(오프라인 원 검출 팝업/폴더 일괄처리/threshold 조절)의 UI 디자인
목업을 승인(Artifact `984ea900`). 코디네이터가 승인된 구조(메인 탭 좌·중·우 3분할 + 팝업
레이아웃)를 텍스트로 전달하며 `docs/specs/zone-analysis-tab-features-2026-08-26.md`
갱신을 위임 — 라운드 분할(R-A→R-B→R-C, 순서 근거)은 유지하고 레이아웃 세부사항만 각
라운드 설명에 반영하라는 지시.

### 한 일
- 스펙 문서에 신규 절 "승인된 UI 레이아웃" 추가(메인 탭 상단 툴바 구성, 좌/중/우 각
  패널 내용, 팝업 구조) — 기존 `QSplitter(canvas|side)` 2분할을 `inference_tab.py`가
  이미 쓰고 있는 `[list|center|right]` 3-way 수평 스플리터 패턴으로 확장하면 충분함을
  코드 근거로 확인(신규 레이아웃 매니저 불필요).
- **판단 A(팝업) 축소**: 이전 초안에서 제안했던 "간단모드/고급모드(`DetectParams` 13개
  필드 폼)" 양단 구성은 승인된 목업에 민감도 슬라이더 1개만 포함돼 있어 **이번 라운드
  범위에서 제외**하고 "향후 확장 후보"로 이동 — 사용자가 애초 요청한 "Canny/원형도/면적/
  원피팅 파라미터 튜닝"은 이 슬라이더 하나로 충분하다고 승인된 것으로 해석. `circle_detector.py`가
  이미 `params=` 인자를 지원하므로 후속 필요 시 core 변경 없이 팝업 UI만 확장 가능함을
  명시해둠(되돌리기 쉬운 축소).
- **판단 B(threshold) 위젯 종류 변경**: 승인된 목업이 "AI 신뢰도 슬라이더+값 표시"를
  명시해 `inference_tab.py`의 `QDoubleSpinBox` 패턴 대신 이 탭은 `QSlider`+라벨(기존
  `_sensitivity_slider`/`_lbl_sensitivity` 관례 재사용)로 구현하도록 정정. 위치도 "타겟
  클래스 행 근처"에서 "상단 툴바 한 줄"로 이동 — 로직(`_on_target_changed()` 재사용,
  root-cause 수정 등)은 변경 없음.
- **판단 C(폴더+일괄처리) 확장**: 승인된 좌측 패널 구성(폴더열기+경로표시, 상태아이콘+
  퍼센티지 배지가 붙은 목록, "1번째 이미지 원을 전체에 적용" 체크박스[기본 체크]+"▶
  선택 이미지 일괄 처리 (N장)" 버튼)을 반영하며 **`InferenceImageList`에 애디티브 API
  2건이 추가로 필요함을 새로 확인** — 이전 초안의 "수정 없이 그대로 import" 판단을
  정정:
  - `set_item_status()`/`clear_status()`(상태아이콘+배지) — 이 위젯엔 없던 기능,
    `image_browser.py`의 기존 상태기호(●/✓/○) 관례를 재사용하도록 명시(새 아이콘
    언어 발명 금지).
  - `set_multi_select()`/`selected_paths()`(다중선택) — 버튼 문구 "**선택** 이미지
    일괄 처리"가 요청 2 원문("폴더 전체 또는 **선택한 여러 장**")을 반영한 것임을
    확인해, 기존 `SingleSelection` 고정을 깨지 않으면서(옵트인) `ExtendedSelection`을
    추가 지원하도록 설계. `selected_paths()`는 선택이 비어 있으면 `paths()`(전체
    목록)를 반환하도록 해 "전체 선택" 버튼 없이도 기본값이 "폴더 전체 처리"가 되게
    함(라더: 새 UI 요소 대신 빈 선택=전체라는 관례로 단순화).
  - 두 API 모두 `inference_tab.py`(기존 호출부)는 호출하지 않으므로 회귀 없음 —
    R1의 `inference_engine.classes` 옵션 인자 추가와 동일한 안전 패턴임을 명시.
- 승인된 목업에 "▶ 추론 실행" 버튼이 명시적으로 보이지 않는 점을 발견 — 자동
  재실행 UX로 통합된 것인지 텍스트 설명만으로 확정할 수 없어, **결정을 내리지 않고
  스펙에 "구현 착수 전 Artifact 원본을 직접 확인해 확정" 항목으로 남김**(모호할 때의
  기본값은 기존 수동 트리거 유지로 명시 — 20MP 폴더 탐색 중 매 클릭마다 자동 추론되면
  느려질 위험이 있어 안전한 쪽을 폴백으로 택함).
- 라운드 분할(R-A→R-B→R-C 순서·근거)은 코디네이터 지시대로 그대로 유지, 각 라운드
  설명에 레이아웃 세부사항만 추가 — 라운드 1에 "3분할 레이아웃 뼈대(툴바+스플리터
  확장)"를 포함시켜 이후 라운드가 레이아웃을 다시 갈아엎지 않도록 조정.
- 리스크 절에 2건 추가: (1) `inference_image_list.py`가 추론 탭과 공유하는 파일이라
  애디티브 변경이라도 라운드 3a 검증에서 추론 탭 골든패스까지 함께 재확인해야 함,
  (2) 다중 선택(일괄 처리 대상)과 "현재 미리보기 중인 이미지"(단일 클릭)는 서로 다른
  개념이라 혼동하면 새로운 BUG-018/019류 혼선이 생길 수 있음 — `QTreeWidget`의
  `currentItem`/`selectedItems()` 분리로 자연스럽게 구현 가능하다는 근거와 함께 명시.
- `docs/roadmap.md` "존(Zone) 분석 탭 > 신규 기능 3건" 절에 UI 목업 승인 사실 + 애디티브
  API 필요성 재확인 사실을 한 문단 추가.
- `docs/decisions-needed.md`는 갱신하지 않음 — "▶ 추론 실행 버튼 위치" 모호성은 사용자
  결정이 필요한 사안이 아니라 구현자가 Artifact 원본(이미 승인된 시각 자료)을 다시 보면
  풀리는 사실 확인 문제라 판단, 스펙 내 "구현 시 확인 필요" 메모로 충분.
- 코드는 건드리지 않음 — Write/Edit는 스펙 갱신(`zone-analysis-tab-features-2026-08-26.md`)
  + `roadmap.md` + 본 로그 갱신에만 사용.

### 상태
완료 — 다음: 리더가 갱신된 스펙을 확인 후 R-A(팝업, 이번엔 3분할 레이아웃 뼈대 포함)부터
구현 에이전트에 위임. 구현 착수 전 담당 에이전트가 Artifact `984ea900`을 직접 열어
"▶ 추론 실행 버튼 위치/자동 재실행 여부"를 확정하도록 지시할 것.

---

## 2026-08-27 — 존(Zone) 분석 탭 신규 기능 5건 기획 (라운드3, R1~R4·R-A~R-C 완료 이후)

### 배경

`feature/zone-analysis-tab` R1~R4(2026-08-25 스펙)와 신규 기능 3건 R-A/R-B/R-C(2026-08-26
스펙)가 전부 구현+검증 통과해 push된 상태에서 사용자가 추가 5건을 요청: ① Undo(여러 단계
스택, `Ctrl+Z`+클릭 가능한 버튼) ② 브러시 지우기(신규 — 픽셀 단위로 타겟 마스크를 직접
지우는 3번째 캔버스 모드) ③ 단일 이미지 Excel 내보내기(현재는 일괄 처리 결과에만 연결됨)
④ 일괄 처리 결과 wide format(이미지×존 피벗) 뷰 ⑤ 오프라인 원 검출 팝업에서 확정한 원을
메인 탭으로 가져오는 라운드트립. 작업은 별도 워크트리(`D:\segmentation model-zone-analysis-tab`)
에서 수행(같은 경로를 다른 세션이 `main` 브랜치로 동시에 쓰고 있어 공유 시 충돌 위험).

### 한 일

- CLAUDE.md/roadmap/planning-log 선행 확인 후, 기존 구현 코드 5개 파일(`zone_analysis_tab.py`,
  `zone_canvas.py`, `circle_detect_preview_dialog.py`, `zone_batch_result_dialog.py`,
  `zone_metrics.py`) 전체 정독 + 두 기존 스펙 문서(2026-08-25, 2026-08-26) 정독 +
  재사용 후보로 명시된 `annotation_canvas.py`의 undo/브러시 구현(`_push_undo()`/`undo()`/
  `_paint_circle()`/`_paint_stroke()`/`_apply_eraser()`)을 실제로 열어 패턴을 확인.
- **핵심 발견 1(요청1 Undo)**: `ZoneCanvas`에는 undo가 전혀 없다. `annotation_canvas.py`의
  undo는 "액션 1회당 `_push_undo()` 1회 호출(드래그 중엔 호출 안 함) → 전체 `_annotations`
  deepcopy → 스택 push(30개 캡)" 구조이고, BUG-014(QA.md)는 "이 deepcopy 대상이 대형
  이미지+brush_mask 수백 개짜리 원본 해상도 배열이라 캡을 걸어도 메모리 부족이 재현된다"는
  것이지 "스택 자체가 나쁘다"는 지적이 아님을 코드로 재확인. 존 분석 탭의 undo 대상(원
  목록/블랍id 집합/신규 브러시 지우기)은 전부 가벼운 자료구조라 이 BUG-014의 원인이 애초에
  적용되지 않는다는 것이 이번 설계의 핵심 — 브러시 지우기 상태를 "지운 스트로크의
  좌표/반지름 목록"(재계산 가능한 경량 표현)으로 저장하면 원본 해상도 마스크 자체는 undo
  스택에 전혀 들어가지 않는다. 이 통찰로 **3종(원편집/블랍삭제/브러시지우기)을 분리하지
  않고 단일 통합 스택으로, 캡도 없이 무제한으로** 설계 — UX(사용자는 "방금 한 마지막
  작업"을 되돌리고 싶어하지 카테고리별 분리를 원치 않음)와 구현 난이도(분리하면 시간순
  통합 로그가 어차피 다시 필요해짐) 양쪽에서 통합이 더 단순함을 근거로 판단.
- **핵심 발견 2(요청1 세부 — 기존 취소 경로와의 상호작용)**: `zone_canvas.py`의 기존
  "짧은 드래그는 원 생성 취소, 클릭으로 간주해 존 선택 처리" 분기(`mouseReleaseEvent`
  L370-385)가 undo 도입 시 "투기적으로 push해둔 엔트리가 결국 no-op로 판명"되는 사각지대를
  만든다는 것을 코드 추적으로 발견 — 대응(취소 시 방금 push한 undo 엔트리도 함께 pop)을
  설계에 명시. 일반 원칙("조기 return 이후, 실제 상태 변화 직전에만 push")과 별개로 이
  케이스만 예외적 보정이 필요함을 별도로 문서화.
- **핵심 발견 3(요청1 — 정합성 이슈)**: 기존 `set_blob_data()`가 타겟 클래스 전환마다
  `removed_blob_ids`를 초기화하는 규칙이 이미 있음을 확인 — 이 규칙을 신규 `erase_strokes`
  에도 동일 적용하는 것에서 더 나아가, **undo 스택 전체도 이 시점에 비워야 한다**는 것을
  정합성 문제로 규명: 스냅샷이 4개 필드(원/블랍id/지우기좌표)를 통째로 복원하는 구조라,
  클래스 전환 이전 시점 스냅샷을 나중에 복원하면 그 안의 `removed_blob_ids`가 현재(새
  클래스의) `blob_labels`와 대응하지 않는 오래된 id를 가리키게 되어 조용한 정확성 버그가
  생긴다 — "단순 정책"이 아니라 "복원 시 데이터가 깨지는 것을 막는 필수 조치"로 스펙에
  명시(구현/검증 양쪽에 반드시 확인하도록 리스크 절에 별도 강조).
- **핵심 발견 4(요청2 브러시 지우기)**: `annotation_canvas._paint_circle()`/`_paint_stroke()`
  (bbox-crop 벡터화 원판 비교 + 반지름 40% 간격 선형보간)과 `zone_metrics._disk_mask()`가
  수학적으로 동일한 연산임을 확인 — `_disk_mask()`를 `disk_mask()`로 공개 전환해
  `zone_canvas.py`가 import해 쓰면 신규 스탬프 로직을 처음부터 만들 필요가 없음(라이브
  드래그 중엔 bbox-crop 증분 갱신, undo 복원 시에만 전체 재생에 이 공개 함수 사용).
  기존 "블랍 삭제 모드" 토글(`_blob_delete_mode: bool`)을 `_mode: str`(circle/blob_delete/
  brush_erase) 문자열로 통합하되 `set_blob_delete_mode()` 시그니처는 하위 호환 유지(얕은
  래퍼)로 기존 배선 코드를 건드리지 않도록 설계. 3-way 배타는 `QButtonGroup` 없이 버튼
  2개의 상호 체크해제 2줄로 충분하다고 판단(라더: 버튼 2개용 새 그룹 위젯은 과함).
- **핵심 발견 5(요청2 — 신규 성능 위험)**: 기존 원 드래그(`mouseMoveEvent`)가 이미 매
  이동마다 `circles_changed`를 emit해 `_recompute_zones()`(numpy 존 재계산)를 트리거하는
  구조임을 확인 — 원 개수가 적어(보통 2~5개) 지금까지 문제가 없었을 뿐, 브러시 스트로크는
  스탬프가 수십~수백 개 찍히는 특성상 같은 패턴을 그대로 베끼면 20MP 이미지에서 눈에 띄게
  느려질 새로운 위험이 있음을 코드 근거로 규명 — 신규 시그널 `erase_changed`를 스트로크
  종료(`mouseReleaseEvent`) 시 1회만 emit하도록 명시적으로 분리하는 설계로 대응(라이브
  시각 피드백은 매 스탬프 `self.update()`로 저렴하게 유지, 무거운 재계산만 지연).
- **핵심 발견 6(요청3 단일 Excel)**: `export_zone_percentages_to_excel(rows, out_path)`가
  이미 이미지명 인자를 rows 튜플 안에서 받는 범용 함수임을 재확인 — 신규 core 함수 없이
  이미지 1장짜리 rows만 만들면 됨. `_recompute_zones()`에서 구조화된 (존이름, 퍼센티지)
  값을 문자열로만 쓰고 버리는 것을 확인해 `_compute_zone_percentages()` 공유 헬퍼로
  추출(배치 처리 3b의 유사 로직과도 일관성 확보).
- **핵심 발견 7(요청4 wide format)**: 기존 스펙(2026-08-26)이 long format을 택한 이유
  ("개별 자동검출 모드에서 이미지마다 존 개수가 달라질 수 있음")를 재확인하고, wide
  피벗의 컬럼/공란 처리 규칙(존 이름 합집합, "중심부"→"링 N"(N 오름차순)→"바깥쪽" 고정
  정렬, 없는 셀은 공란)을 직접 확정 — 사용자가 재질문하지 말라고 명시한 항목이라 스펙에서
  근거와 함께 바로 결정. `pivot_wide_format()`을 `zone_metrics.py`(Qt 의존 없는 순수 함수)에
  두어 UI(`QTabWidget` Wide 탭)와 Excel(`zones_wide` 시트 추가) 양쪽이 공유하도록 설계 —
  `export_zone_percentages_to_excel()` 시그니처는 불변으로 유지해 요청3(단일 이미지
  내보내기)을 포함한 기존 모든 호출부가 코드 변경 없이 자동으로 wide 시트를 함께 얻게 함.
- **핵심 발견 8(요청5 라운드트립)**: `auto_label_dialog.py`(`if preview.exec(): ...`,
  L393-399)에서 "`QDialog.exec()`가 accept를 반환하면 호출부가 이미 가진/getter로 읽은
  데이터로 다음 동작을 진행"하는 기존 패턴을 확인 — `CircleDetectPreviewDialog`에 그대로
  적용. 다이얼로그 자체는 여전히 `ZoneAnalysisTab`/체크포인트/프로젝트 관련 import를
  전혀 하지 않는 완전 독립 유지("메인 탭에 적용" 버튼은 `self.accept()`만 하고, 실제
  캔버스 갱신은 호출부인 `ZoneAnalysisTab._apply_circles_from_popup()`이 수행) — 사용자
  지시("이 기능만 예외적으로 메인 탭 상태를 갱신하는 경로") 그대로. 해상도가 다른 경우는
  "다른 이미지의 원을 가져오는 게 의미 없다"고 제한하지 않고, R-C 3b가 이미 검증한
  "같은 카메라/렌즈/거리, 해상도만 다를 수 있는" 전제의 비례 스케일 안전장치를 방향만
  반대로 재사용하기로 판단(사용자가 명시한 두 옵션 중 재사용 쪽 채택, 근거: 다른 샘플
  이미지로 파라미터를 튜닝한 뒤 실제 검사 대상에 적용하는 것은 자연스러운 사용 시나리오라
  판단). 메인 탭에 이미지가 없으면 적용 자체를 차단, 기존 원이 있으면 확인 다이얼로그(#7
  "OK 처리 시 라벨 있으면 확인" 패턴 재사용) 후 덮어쓰기로 설계.
- **라운드 분할**: 요청 순서(1→5)가 아니라 의존관계·파일 겹침 기준으로 재배열 —
  R3-1(요청3, 완전독립, 최우선) → R3-2(요청4, 완전독립 + `disk_mask` 공개전환을
  R3-3을 위해 선행) → R3-3(요청2, 브러시지우기, undo 없이 먼저 안정화) → R3-4(요청1, Undo
  통합 — R3-3 의존, 브러시지우기 상태가 이미 존재해야 undo 대상에 포함 가능) → R3-5(요청5,
  라운드트립 — R3-4 이후 권장, `set_circles()`가 이미 push_undo를 갖추게 돼 적용 결과가
  공짜로 undo 가능해짐). 기존 R1~R4/R-A~R-C와 번호가 안 겹치게 `R3-1~R3-5` 접두사 부여.
- 스펙 문서 신설: [docs/specs/zone-analysis-tab-features-round3-2026-08-27.md](../specs/zone-analysis-tab-features-round3-2026-08-27.md)
  — 코드 조사 요약/판단 1~5(각 요청 1개씩)/파일 구조(신규 파일 없음, 기존 5개 파일
  애디티브 수정만)/라운드 분할(R3-1~R3-5)/결정 필요 항목(없음)/향후 확장 후보/리스크.
- `docs/decisions-needed.md` 갱신 없음 — 사용자가 지시문에서 명시적으로 "설계하라"고
  위임한 판단(Undo 통합 스택 여부, 브러시 지우기 undo 표현 방식, wide format 컬럼/공란
  처리, 라운드트립 해상도 방어 방식)은 전부 스펙 문서에서 근거와 함께 직접 결정해 명시
  완료 — 재질문 대상 아님. 기존 5개 확정 요구사항·undo 깊이(여러 단계)·wide format 여부
  자체도 재질문하지 않음(사용자 지시 그대로 준수).
- `docs/roadmap.md` "존(Zone) 분석 탭" 절에 "신규 기능 5건(2026-08-27 요청, 라운드3)"
  하위 절 신설 — 판단 1~5 요약, 라운드 분할(R3-1~R3-5) 체크박스 5개 전부 착수 대기로 추가.
- 코드는 건드리지 않음(요청 범위 그대로 — 스펙+로드맵+본 로그만). 작업 시작 전/후 모두
  워크트리 `D:\segmentation model-zone-analysis-tab`이 `feature/zone-analysis-tab`
  브랜치임을 확인, `git status`로 문서 3건(스펙 신설, roadmap 갱신, 본 로그) 변경 외
  다른 변경 없음 확인(사용자 지시대로 `D:\segmentation model`(다른 세션이 `main`으로
  동시 사용 중)이 아니라 이 워크트리에서만 작업).

### 상태
완료 — 다음: 리더가 사용자에게 라운드 순서(요청 순서 1→5가 아니라 의존관계 기준
R3-1→R3-2→R3-3→R3-4→R3-5로 재배열된 점, 신규 파일 없이 기존 5개 파일만 애디티브로
수정되는 점)를 공유하고, 이견 없으면 R3-1(단일 이미지 Excel 내보내기)부터 구현
에이전트에 위임. R3-3(브러시 지우기)은 반드시 R3-4(Undo) 이전에 완료·검증까지 끝내도록
지시할 것(Undo가 브러시 지우기의 최종 상태 형태에 의존). R3-4는 `set_blob_data()`의
undo 스택 전체 리셋(정합성 조치)을 빠뜨리지 않도록, R3-3은 스트로크 종료 시에만
`erase_changed`를 emit하는 성능 설계를 빠뜨리지 않도록 구현 에이전트에 명시적으로
강조할 것.

---

## 2026-08-27 — 존(Zone) 분석 탭 GitHub 이슈 #13·#14 기획

### 배경
`feature/zone-analysis-tab` R1~R4·R-A~R-C·R3-1~R3-5 전부 구현+검증 통과, main sync
PR #18도 병합 완료된 상태에서 사용자가 GitHub 이슈 #13("존 분석")·#14("존분석-2")
등록. 리더가 두 이슈 원문을 읽고 요약해 위임(한국어, 개발자가 아닌 어투로 짧게
적힌 원문 — 요약과 함께 코드 위치 힌트 3건도 함께 전달).

### 한 일
- **원문 미확인 사실 명시**: 이번 세션에는 `gh` CLI/셸 실행 도구가 지급되지 않아
  `gh issue view 13`/`gh issue view 14`를 직접 실행할 수 없었다. 리더가 프롬프트에
  포함한 요약을 그대로 채택하되, 언급된 코드 위치(`zone_canvas.py`
  `contextMenuEvent()`/`mousePressEvent()`, `zone_analysis_tab.py`
  `_on_list_image_selected()`/"픽셀크기:" 라벨)를 전부 직접 열어 사실관계를
  교차검증 완료 — 리더 서술과 코드가 정확히 일치함을 확인. 스펙 문서 최상단에
  이 사실을 명시적으로 남기고, 리더에게 원문 재확인을 권장하는 문구를 포함시킴.
- CLAUDE.md/roadmap/planning-log 선행 확인 후, 기존 구현 코드 4개 파일
  (`zone_canvas.py`, `zone_analysis_tab.py`, `overlay_viewer.py`,
  `circle_detect_preview_dialog.py`) 전체/발췌 정독.
- **#13 요구사항1(우클릭 지름 변경)**: `contextMenuEvent()`가 `"원 삭제"` 액션
  1개뿐임을 확인. `QInputDialog.getDouble()`로 **지름**(원문 표현 그대로) 값을
  입력받아 `r = diameter/2`로 환산해 저장하는 안으로 판단 — 데이터 모델(`_CircleItem.r`,
  반지름 저장)은 그대로 두고 입력 UI 레이어에서만 지름↔반지름 변환.
- **#13 요구사항2(신규 원 중심 공유)**: `mouseMoveEvent()`의 `"create"` 분기가
  이미 `item.cx, item.cy`(저장된 중심) 기준 화면 거리로 반지름을 계산하는 구조임을
  확인해, `mousePressEvent()`의 빈 공간 클릭(else) 분기 하나만 수정하면 드래그
  반지름 로직은 코드 변경 없이 그대로 재사용 가능함을 규명(diff 최소화). **대표
  중심 산출 규칙**은 "기존 원들의 평균 중심"을 기본값으로 제안 — "가장 최근에
  추가된 원"보다 이상치(사용자가 실수로 어긋나게 옮긴 원 1개) 1개에 덜 흔들리는
  것을 근거로 삼음(정상 케이스=동심원이면 두 규칙이 결과적으로 동일해 선택
  자체가 중요하지 않다는 점도 함께 명시).
- **#13 요구사항3(양쪽 적용)**: `ZoneCanvas`가 메인 탭(`zone_analysis_tab.py`
  L271)과 오프라인 팝업(`circle_detect_preview_dialog.py` L86) 양쪽에서 동일
  클래스로 인스턴스화되는 공유 위젯임을 재확인 — 요구사항1·2를 `zone_canvas.py`에
  구현하면 신규 배선 없이 자동으로 양쪽 적용됨(리더 사전 판단이 코드로 실증됨).
- **#13 요구사항4(가장 모호한 항목)**: `_on_batch_process()`의 "1번째 이미지 원을
  전체에 적용" 분기와 `_apply_circles_from_popup()`(R3-5)의 해상도 방어 분기를
  나란히 대조한 결과, **수학적으로 완전히 동일한 비례 스케일 연산**(방향만 반대)이
  두 곳에 독립 구현돼 있음을 확인 — 리더의 "두 곳에 독립 구현돼 있을 것"이라는
  가설이 코드로 실증됨(해석 A 근거). 다만 코드를 대조하는 과정에서 리더의 해석과
  다른 대안 해석(해석 B)도 발견 — "고정 원 옵션... 오프라인 원 검출 테스트
  이미지와 동일하게"가 "로직 통합"이 아니라 "고정 원의 출처를 오프라인 팝업
  결과로 삼게 해달라"는 뜻일 수 있고, 이 경우 R3-5(같은 날 이미 완료)가 이미
  "팝업에서 원 확정 → 메인 탭에 적용 → 그 원으로 배치처리"라는 흐름을 코드
  변경 없이 지원하므로 **신규 구현이 전혀 필요 없고 검증만으로 충분**할 수
  있음을 규명. 두 해석 모두 저비용이라 스파이크는 불필요하다고 판단했으나,
  구현 방향이 서로 다르므로(A=리팩터링 코드변경, B=검증만) **사용자 확인 없이
  진행하지 않기로 결정** — `docs/decisions-needed.md`에 두 해석과 근거를 함께
  등록, 가능하면 리더가 GitHub 이슈 #13 원문을 재확인해줄 것을 권장하는 문구
  포함.
- **#14 요구사항1(원본 이미지 미리보기)**: `_on_list_image_selected()`가 이미지
  크기만 읽고 캔버스 표시 로직이 전혀 없음을 재확인(리더 서술과 일치). 결정적
  선례로 `circle_detect_preview_dialog._on_open_image()`가 정확히 같은 요구(추론
  전 순수 원본 이미지 표시)를 이미 `_rgb_to_qpixmap()`(순수 변환 헬퍼) +
  `set_pixmap()`(오버레이 전용이 아닌 범용 QPixmap 세터, `overlay_viewer.py`
  코드로 확인) + `_PREVIEW_MAX_DIM=2048` 다운스케일 조합으로 구현해둔 것을 발견
  — 그대로 이식하는 것으로 판단, 신규 렌더링 경로 불필요(사용자 지시와 정확히
  일치). `_rgb_to_qpixmap`은 이 코드베이스가 `auto_label_preview_dialog._pil_to_qpixmap()`
  와 `circle_detect_preview_dialog._rgb_to_qpixmap()`처럼 이미 같은 5줄짜리 변환
  함수를 공유 유틸 없이 독립 중복해온 기존 관례가 있어, 세 번째 중복도 그대로
  따르는 쪽을 권장(라더: 5줄짜리 순수 함수를 위해 신규 공유 모듈은 과함).
- **#14 요구사항2(라벨 텍스트)**: "픽셀크기:" 라벨 위치(L126) 확인, 1줄 변경으로
  #14 요구사항1과 같은 라운드에 포함(사용자 지시대로).
- **라운드 분할**: 파일이 겹치지 않는 두 그룹으로 나눠 병렬 진행 가능하게 설계 —
  R13-A(`zone_canvas.py` 단독, #13 요구사항1·2, 결정 없이 바로 착수 가능)/
  R14-A(`zone_analysis_tab.py` 단독, #14 요구사항1·2, 결정 없이 바로 착수 가능)/
  R13-B(대기, #13 요구사항4 — 해석 A/B 확정 후 착수, `zone_analysis_tab.py`가
  R14-A와 겹치므로 그쪽 완료 후 착수 권장).
- 스펙 문서 신설: [docs/specs/zone-analysis-tab-github-issues-13-14-2026-08-27.md](../specs/zone-analysis-tab-github-issues-13-14-2026-08-27.md)
  — 코드 근거/판단 1~6/파일 구조/라운드 분할/결정 필요 항목/리스크.
- `docs/decisions-needed.md`에 2건 등록: (1) 판단 2 대표 중심 산출 규칙(평균 기본값
  제안), (2) 판단 4 해석 A/B 확정(원문 재확인 권장).
- `docs/roadmap.md` "존(Zone) 분석 탭" 절에 "GitHub 이슈 #13·#14(2026-08-27 접수)"
  하위 절 신설 — 요구사항 요약, 라운드 분할(R13-A/R14-A/R13-B) 체크박스 3개 추가.
- 코드는 건드리지 않음(요청 범위 그대로 — 스펙+decisions-needed+roadmap+본 로그만).
  작업 시작 전/후 모두 워크트리 `D:\segmentation model-zone-analysis-tab`이
  `feature/zone-analysis-tab` 브랜치임을 확인(사용자 지시대로 `D:\segmentation model`이
  아닌 이 워크트리에서만 작업), `git status`로 문서 4건 변경 외 다른 변경 없음 확인.

### 상태
완료 — 다음: 리더가 사용자에게 (1) R13-A·R14-A는 결정 없이 바로 구현 에이전트에
병렬 위임 가능하다는 점, (2) R13-B(#13 요구사항4)는 해석 A/B 중 확정이 필요하며
가능하면 GitHub 이슈 #13 원문을 직접 재확인해줄 것을 공유. R13-A 구현 시
`contextMenuEvent()`/`mousePressEvent()`가 이미 여러 라운드(R2/R4/R3-3/R3-4)에
걸쳐 수정돼온 함수이니 기존 모드 배타 처리(원편집/블랍삭제/브러시지우기)와
충돌하지 않는지 확인하도록 명시할 것(스펙 "리스크" 절 — 실제로는 두 판단 모두
`circle` 기본 모드 범위 내 동작이라 충돌 없음을 기획 단계에서 이미 확인해뒀으나
구현자가 재확인하도록 안내).

## 2026-08-28 — Zone VOC 편집 도구화 및 patch 기반 기본값

- 기존 텍스트 토글 2개를 라벨링 탭 규격의 exclusive `QToolBar`로 교체하고 원 편집,
  브러시 그리기/지우기, 연결 블랍 삭제, 팬, Undo를 한 곳에 배치하기로 확정.
- 수동 스트로크는 `(draw 여부, stamp 목록)`을 시간순 저장해 마지막 스트로크 우선으로
  적용하고 기존 원/블랍 상태와 같은 Undo 스택에서 LIFO 복원하도록 결정.
- 학습 `random_crop`은 이미 기본값이라 코드 변경 없이 테스트로 고정하고, 추론과 Zone
  분석은 `findData("sliding_window")`로 기본 선택을 명시.

---

## 2026-08-30 — 존 분석 탭 요청2건 기획: 오프라인 원 검출 테스트 삭제 + 존 일괄 적용 발견성

### 배경
사용자 요청 2건: ① "지정된 존을 모든 이미지에 일괄 적용할 수 있는 버튼 지정해줘"
② "오프라인 원 검출 인식 기능 삭제"(사용자가 명확히 확인, 판단 불필요). 리더가
①에 대해서는 코드 조사로 (a)이미 있는 기능의 발견성 문제 vs (b)추론과 무관한 신규
원 복사 기능 중 어느 쪽인지 판단해줄 것을, ②에 대해서는 `_scale_circles()` 등 공유
로직을 실수로 같이 지우지 않도록 정확한 삭제 범위 확정을 위임함.

### 한 일
- **요청1**: `zone_analysis_tab.py`의 `_chk_apply_all`/`_btn_batch`/
  `_on_batch_process()`를 전수 추적한 결과, `apply_to_all` 분기(체크 시)가
  `_scale_circles(circles_ref, (ref_w, ref_h), (w, h))`로 기준 이미지 원을 대상
  이미지 해상도에 비례 스케일해 그대로 적용하는 동작을 이미 정확히 수행 중임을
  확인 — 사용자 원문("지정된 존을 모든 이미지에 일괄 적용")과 체크박스 툴팁
  ("체크: 기준 이미지의 원을 나머지 전체에 그대로 적용")이 사실상 동일 표현.
  **(b) 해석(추론 없이 원만 복사)은 채택하지 않음** — `_on_batch_process()`가 원
  배치 직후 반드시 `result.class_map`(추론 결과)으로 존별 퍼센티지를 계산하는
  구조라, 추론 없는 원 복사는 이 도구의 산출물(퍼센티지 테이블)을 만들지 못하는
  반쪽 기능이고 사용자 원문에도 "추론 없이"라는 단서가 없어 YAGNI로 기각.
  **결론: (a) 이미 있는 기능 — 신규 로직 불필요, 발견성만 개선.** `decisions-needed.md`
  등록하지 않고 권장안(체크박스 라벨을 사용자 원문 단어로 조정, `QGroupBox`로
  시각적 그룹화, 버튼 비활성 사유 상시 노출)을 스펙에 직접 명시.
- **요청2**: `app/widgets/circle_detect_preview_dialog.py`(184줄 전체, `app/` 전체에서
  이 파일을 import하는 곳이 `zone_analysis_tab.py` 한 곳뿐임을 grep으로 확인)와
  `zone_analysis_tab.py`의 4개 지점(L50 import, L266-271 버튼 생성, L398 시그널 연결,
  L876-909 `_on_open_offline_test()`+`_apply_circles_from_popup()`)을 정확한 삭제
  대상으로 확정. `_apply_circles_from_popup()`은 task brief에 명시된 삭제 대상은
  아니었으나, 유일한 호출부(`_on_open_offline_test()`)가 삭제되면 죽은 코드가 됨을
  grep으로 재확인해 함께 삭제 대상에 포함(brief의 "관련 슬롯 ... 등"에 해당).
  **`_scale_circles()`(R13-B가 통합한 공용 비례스케일 헬퍼)는 배치 적용
  (`_on_batch_process`)이 계속 사용하므로 삭제 금지**임을 명시적으로 확인 —
  `tests/test_zone_github_13_14.py`가 이 함수를 직접 단위 테스트하고 있어 삭제 시
  기존 테스트가 깨진다는 근거도 함께 남김. `QA.md`에는 오프라인 기능을 완료로
  기록한 항목이 없음(grep 0건)을 확인해 QA.md 정정은 불필요로 판단.
- 스펙 문서 신설:
  [docs/specs/zone-remove-offline-test-and-batch-apply-2026-08-30.md](../specs/zone-remove-offline-test-and-batch-apply-2026-08-30.md)
  — 요청1 최종 해석+근거, 요청2 파일별 정확한 삭제 라인/함수 목록, 반드시 남겨야
  할 공유 로직, 삭제 후 죽은 코드 없음 체크리스트, 검증 골든패스.
- `docs/roadmap.md` "존(Zone) 분석 탭" 절 갱신 — R-A/R3-5(오프라인 관련 완료 항목)에
  "2026-08-30 정정: 기능 전체 삭제됨" 주석 추가(이력은 보존, 삭제 사실만 반영),
  R13-B에도 라운드트립 경로 소멸 정정 문구 추가, 신규 하위 절
  "오프라인 원 검출 테스트 기능 삭제(2026-08-30 요청)" 신설(체크박스 착수 대기).
- `docs/decisions-needed.md` 갱신 없음 — 두 요청 모두 코드 근거로 충분히 판단이
  좁혀져 사용자 확인 없이 바로 구현 가능하다고 결론.
- 코드는 건드리지 않음 — Write/Edit는 스펙 신설 1건 + `roadmap.md`/본 로그 갱신에만
  사용. 작업 시작 전 워크트리가 `D:\segmentation model-zone-analysis-tab`
  (`feature/zone-analysis-tab` 브랜치)임을 확인, main(`d:\segmentation model`)은
  전혀 건드리지 않음.

### 상태
완료 — 다음: 리더가 구현 에이전트에 바로 위임 가능(결정 대기 없음). 구현 범위는
`app/widgets/circle_detect_preview_dialog.py` 파일 삭제 +
`app/tabs/zone_analysis_tab.py` 삭제 4곳(요청2) + 좌측 패널 체크박스/버튼 텍스트·
그룹박스 개선(요청1, 저리스크) — 같은 파일이지만 겹치는 줄이 없어 한 에이전트가
한 번에 처리 가능. 검증은 오프라인 기능 완전 제거 확인 + 요청1 배치 적용
골든패스(공유 헬퍼 `_scale_circles()` 오삭제 없음 회귀 확인) + 기존 자동 테스트
(`test_zone_github_13_14.py`/`test_zone_edit_toolbar.py`) 통과까지 필요.

---

## 2026-08-30 — Zone 분석 탭 배치 모드 3종(요청A) + 세션 이슈 3건(요청B) 기획

### 배경
사용자가 (A) "Zone 결정 방법" 3모드(일괄 적용/일괄 적용 후 수정/장별 적용, 이미지
전환 시 자동 저장) 재설계와 (B) 세션 이슈 3건(①브러시 그리기 성능 병목 — 리더가
원인 특정 완료 ②추론 결과 변경 후 이미지 전환 시 저장 불가 — 요청A로 통합 ③CPU
빌드 추론 시 GPU 경고 누락)을 요청. 작업 전 워크트리가
`D:\segmentation model-zone-work`(`leader-work-zone-20260830` 브랜치,
`feature/zone-analysis-tab` tip `0902466`에서 분기)임을 `cd`로 확인.

### 한 일
- `docs/roadmap.md` "존(Zone) 분석 탭" 절 전체(R1~R4·신규기능 3건·라운드3(R3-1~5)·
  GitHub #13/14·오프라인 팝업 삭제) + `app/tabs/zone_analysis_tab.py`(1013줄)·
  `app/widgets/zone_canvas.py`(734줄)·`app/core/zone_metrics.py`를 실제로 읽고
  로드맵 서술과 코드가 일치함을 확인(`_chk_apply_all`/`_on_batch_process`의
  `apply_to_all` 분기/`_scale_circles()` 전부 존재, 요청A 모드1은 이미 구현돼 있음).
- **이슈1(성능) 원인 코드 재확인**: `ZoneCanvas.paintEvent()` →
  `_paint_erase_preview()`가 `self._manual_strokes`(커밋된 스트로크 이력 전체)를
  매 프레임 전체 순회 — `_erase_mask_np`(마스크 계산용 파생 캐시)는 렌더링 경로에
  전혀 관여하지 않음을 확인. 리더 진단과 일치. 해결 설계: 커밋 시점(`mouseReleaseEvent`)
  1회만 스트로크를 `QImage` 캐시에 rasterize하고 `paintEvent`는 그 캐시를
  `drawImage()` 1회 + 진행 중인 현재 스트로크만 직접 그리는 방식(`annotation_canvas.py`
  오버레이 캐시 원칙 재사용, 신규 파일 없음).
- **이슈3(GPU 경고) 확인**: `zone_analysis_tab.py`가 `prompt_gpu_availability()`를
  전혀 호출하지 않음(추론/학습/오토라벨링 3곳과 다름)을 grep으로 확인. `_on_run()`/
  `_on_batch_process()` 2곳에 기존 함수 그대로 재사용해 추가하는 것으로 설계, 신규
  UX("다시 묻지 않기" 등)는 과설계로 판단해 추가하지 않음.
- **요청A 핵심 설계**: 신규 무거운 캐시 자료구조 없음 —
  `ZoneCanvas._push_undo()`가 이미 쓰는 경량 스냅샷 dict(원 튜플/블랍id 집합/
  스트로크 좌표, 마스크 배열 없음)를 그대로 "이미지별 상태" 표현으로 재사용해
  `get_state()`/`set_state()` 신규 공개 API 2개만 추가(`undo()`를 `set_state()`
  호출로 리팩터링해 중복 제거 권장). `ZoneCanvas.apply_manual_strokes()`(인스턴스
  메서드라 다른 이미지 캐시엔 적용 불가)를 `zone_metrics.py` 순수 함수로 추출.
  라벨링 탭(`annotation_canvas.py`)의 디바운스 `_save_timer`+전환 시 동기 flush
  패턴을 실제로 조사했으나, Zone 탭은 디스크 I/O가 아니라 dict 대입이라 **디바운스는
  불필요**(YAGNI)하다고 판단 — 이미지 전환 시 1회 flush로 충분.
  기존 `_chk_apply_all` 체크박스는 3-way `QComboBox`로 **완전 대체**(확장 아님,
  좁은 좌측 패널 폭 제약 근거).
- **신규 발견(요청A 필수 선행 보강)**: `_on_batch_process()`가 대상 이미지가 현재
  표시 이미지와 다르면 `self._results` 캐시를 조회하지 않고 매번 `engine.run()`을
  재실행하며, 계산 결과도 캐시에 다시 쓰지 않아 휘발됨 — 이 갭을 고치지 않으면
  배치 처리 후 이미지 목록을 클릭해도 오버레이/타겟클래스가 복원되지 않아 모드2/3가
  실질적으로 동작하지 않음. 캐시 조회+저장 보강을 R-ZONE-3에 필수 항목으로 편입
  (부수 효과로 불필요한 재추론도 제거).
- 결정 대기 1건 등록: 저장 범위(세션 메모리 vs 디스크 영속화) —
  `docs/decisions-needed.md`, 권장 기본안은 세션 메모리(이 도구의 "완전 독립 도구"
  원칙상 디스크 저장 위치를 새로 설계해야 하는 무거운 결정이라 이번 라운드 스코프
  밖으로 분리, 실제 불만 접수 시 후속 논의 제안).
- 라운드 분할: R-ZONE-1(이슈1, `zone_canvas.py` 단독) → R-ZONE-2(이슈3,
  `zone_analysis_tab.py` 단독, R-ZONE-1과 파일 달라 병렬 가능) → R-ZONE-3(요청A+
  이슈2 통합, 최대 스코프, `zone_canvas.py`/`zone_metrics.py`/`zone_analysis_tab.py`
  3파일, R-ZONE-1 완료 후 착수 — 스트로크 캐시 재구성 API를 `set_state()`가
  재사용해야 하므로).
- 산출물: [docs/specs/zone-analysis-tab-batch-modes-and-perf-2026-08-30.md](../specs/zone-analysis-tab-batch-modes-and-perf-2026-08-30.md)
  신설, `docs/roadmap.md` "존(Zone) 분석 탭" 절에 하위 절 추가, `docs/decisions-needed.md`
  1건 등록. 코드는 건드리지 않음(기획 단계) — 작업 워크트리
  `D:\segmentation model-zone-work` 재확인, 다른 워크트리(`-zone-analysis-tab`,
  main `D:\segmentation model`) 미접촉.

### 상태
완료 — 다음: 리더가 구현 에이전트에 R-ZONE-1부터 순차 위임 가능(결정 대기 1건은
착수를 막지 않음, 권장 기본안대로 세션 메모리로 구현 진행 가능). 검증은 라운드별
`python main.py` 실행 확인 + R-ZONE-3는 "주요 기능 추가"에 해당해 실제 GUI 골든패스
(모드1/2/3 각각 이미지 전환+편집+복원, 배치 처리 후 목록 클릭 시 오버레이 복원)까지
필요.

---

## 2026-08-30 — R-ZONE-3 저장 범위 재설계: 세션 메모리 → 디스크 영속화

### 배경
리더가 사용자 결정을 전달: "자동 저장"은 세션 메모리만으로는 부족하고 디스크에
저장해 앱 재시작 후에도 남아야 한다(`docs/decisions-needed.md`에 이미 반영됨).
직전 기획(위 "Zone 분석 탭 배치 모드 3종(요청A) + 세션 이슈 3건(요청B) 기획" 항목)의
"세션 메모리 기본안" 제안을 이 결정에 맞게 다시 설계하라는 지시. 이 도구가 "완전
독립 도구"(프로젝트 시스템 미사용)라 사이드카 파일을 이미지 옆에 두는 방식을
우선 고려하라는 구체적 방향도 함께 지시받음.

### 한 일
- `docs/specs/zone-analysis-tab-batch-modes-and-perf-2026-08-30.md`의 "요청 A" 절
  전체(핵심 설계 결정, 판단 1~5, "결정 필요" 절)를 디스크 영속화 기준으로 재작성:
  - **저장 위치**: 이미지 파일과 같은 폴더의 사이드카(`{stem}.zone.json`, 예:
    `7번.bmp` → `7번.zone.json`, `Path.with_suffix()`로 정확히 산출됨을 확인) —
    라벨링 탭의 프로젝트 폴더 기준 저장과 다른 이유를 명시.
  - **신규 파일 1개**: `app/core/zone_state_store.py`(Qt 의존성 없음, `annotation_store.py`
    와 동일한 "core 저장소 모듈" 관례, `zone_metrics.py`는 순수 numpy 계산 전담
    역할을 지키기 위해 I/O를 섞지 않기로 판단) — `sidecar_path()`/`save_state()`/
    `load_state()` 3개 함수, `get_state()`가 이미 반환하는 경량 표현을 그대로
    JSON 직렬화(마스크 배열 없음, 신규 무거운 자료구조 아님이라는 원래 원칙 유지).
    빈 상태(원/삭제이력/스트로크 전부 없음) 저장 시 기존 사이드카를 삭제해 빈
    파일이 쌓이지 않도록 처리. `__main__` self-check 포함(저장/로드/빈상태삭제/
    파일없음 4케이스).
  - **자동 저장 트리거 재설계**: 이전 판단("메모리 dict라 디바운스 불필요")을
    폐기하고 라벨링 탭(`annotation_canvas.py`)의 500ms 디바운스 `QTimer` +
    이미지 전환 시 동기 flush 패턴을 그대로 가져옴(진짜 디스크 I/O가 됐으므로
    디바운스가 다시 정당해짐) — `_save_timer`/`_flush_state()` 신설.
  - **순서 제약 재확인**: `set_state()` 복원은 반드시 `_setup_target_classes()`
    (내부적으로 `set_blob_data()`가 상태를 초기화) 이후에 호출해야 함을 다시 명시.
  - **판단 3(배치 처리 보강)**: 세션 dict에 쓰던 부분을 `zstate.save_state()` 호출로
    교체, 배치 루프 중 저장 실패는 (수십 장 처리 도중 팝업 폭탄을 피하기 위해)
    팝업 없이 로그만 남기고 계속 진행하도록 명시.
  - **판단 4(순수 함수 반영)**: 캐시 조회를 `self._image_states.get()`에서
    `zstate.load_state()`로 교체, 로직은 동일.
  - **판단 5(알려진 한계)**: 사이드카 파일이 이미지 폴더에 쌓이는 것에 대한 정리 UI는
    만들지 않음(YAGNI)을 신규 항목으로 추가.
  - **신규 판단 6(저장 실패 알림)**: `OSError` 발생 시 항상 로그 기록 + 세션당
    처음 1회만 `QMessageBox.warning()`으로 표면화(완전 침묵은 데이터 유실 리스크를
    사용자가 인지할 기회를 없애므로 배제, 매번 팝업은 과한 에러 UI라 배제 — 사용자가
    명시한 "과한 UI 회피" + "데이터 유실 방지" 두 요구 사이의 절충안). 새 상태바
    위젯은 만들지 않고(이 탭은 `QWidget`이라 상태바 자체가 없음) 기존
    `QMessageBox` 패턴을 재사용.
  - "결정 필요" 절을 "결정 완료" 절로 교체(디스크 영속화 확정 기록, 근거는
    `docs/decisions-needed.md` 참고).
  - 라운드 분할 표(R-ZONE-3 행)와 "신규/수정 파일 요약"(신규 파일 1개로 갱신).
- `docs/roadmap.md`의 R-ZONE-3 관련 서술을 동일하게 갱신(사이드카 경로/신규 파일/
  디바운스 패턴/저장 실패 알림 정책 반영, "결정 대기" → "2026-08-30 사용자 결정
  완료"로 교체).
- `docs/decisions-needed.md`는 리더가 이미 갱신해둔 상태를 확인만 함(추가 수정 없음).
- 코드는 건드리지 않음(기획 단계) — 작업 워크트리 `D:\segmentation model-zone-work`
  재확인 후 진행.

### 상태
완료 — 다음: 리더가 구현 에이전트에 R-ZONE-1부터 순차 위임 가능(결정 대기 없음,
저장 범위 확정 완료). R-ZONE-3 구현 시 `app/core/zone_state_store.py` 신규 파일의
self-check(`python -m app.core.zone_state_store` 또는 동등한 실행)까지 포함해
검증할 것.

---

## 2026-08-31 — GitHub #32 `zone 병목현상` 실제 경로 추적·프로파일링

### 한 일
- GitHub #32 원문("영역 일괄적용 시 병목이 너무 심함")을 직접 확인하고,
  `ZoneAnalysisTab._on_batch_process()` → `inference_engine.run()` → 원 검출 →
  사이드카 반영 → `zones_from_circles()`/`zone_stats()`까지 실제 호출 경로를 추적했다.
- `projects/nok` 실제 BMP 5장(각 5,472×3,648, 59.9MB)으로 wall/CPU/RSS를 실측했다.
  원 3개 존 계산은 장당 218~235ms/RSS +208~210MiB, 장별 원 검출은 decode 포함
  210~214ms/RSS +264MiB였다. 함수 프로파일에서 `disk_mask` 3회 103ms,
  `zone_stats` 4회 93ms(`numpy.sum` 79ms)로 특정했다.
- `InferenceResult` 배열+QPixmap의 원본 해상도 보관량을 실데이터 shape로 계산해
  장당 약 456.9MiB, 5장 약 2.23GiB임을 확인했다. 현재 `_results` 무제한 누적은
  실제 메모리/paging 위험이다.
- 캐시 미적중마다 `prepared` 없이 `engine.run()`을 호출해 체크포인트를 반복 준비하는
  경로를 확인했다. 95.4MiB 합성 state dict 분리 측정은 5회 준비 0.178초 대 1회 준비
  0.040초(4.45배)였다.
- 최소안은 기존 `QThread`/`prepare_inference` 패턴 재사용, 배치 전용 결과 비보관으로
  정했다. `zone_metrics` 알고리즘 변경은 worker/메모리 수명 수정 후에도 기준 미달일
  때만 하는 2차로 분리했다(추측성 최적화 방지).

### 산출물·상태
- 상세 재현 조건, 수치, 근본 원인, 수용 기준, 영향 파일:
  `docs/specs/zone-github-32-batch-bottleneck-2026-08-31.md`.
- 코드 수정 없음. **기획 완료 — 구현 에이전트는 1차 수정부터 착수 가능.**

### 사용자 추가 요구 반영
- 저장된 Zone의 원 오버레이가 이미지 전환·재진입·앱 재시작 뒤에도 유지돼야 하므로,
  기존에 저장을 생략하던 `apply_all`까지 포함해 세 모드 모두 성공한 circles를 기존
  sidecar에 저장하도록 스펙을 보강했다. 추론 결과 전체 영속화는 요구 범위가 아니며
  이미지당 약 457MiB라 배제했다.
- 기존 Zone 판정은 `load_state()` 성공 + circles 1개 이상으로 정의했다. 혼재 대상은
  시작 전 `전체 재적용`/`없는 이미지만`/`취소`를 선택하며, 전체 재적용도 선삭제하지
  않고 이미지별 성공 시 덮어써 중도 취소·오류에서 기존 상태를 보존한다.
- 1,000 sidecar 판정 스캔은 warm 88.2~91.5ms, cold 503.3ms로 실측했다. 별도 인덱스는
  만들지 않고 worker 준비 단계의 1회 스캔을 재사용한다.

---

## 2026-08-31 — 블랍 클릭 선택 + 편집 구조 감사 + Excel 확장 (4건 요청, 착수 확정)

### 배경
사용자가 이전에 "추후 방향성만 기록"으로 보류했던 4개 요구사항을 이번 세션에서
"기록만 하지 말고 그대로 계획·개발·구현해줘"로 착수 확정. 원문: ① 추론 탭에서 선택된
블랍을 클릭할 수 있게 ② Zone 편집 도구가 라벨링처럼 추론 annotation을 수정할 수 있는
구조인지 확인 ③ Excel 내보내기에 zone별 %뿐 아니라 blob 크기·AI score도 포함 ④ 사람이
수동 편집한 부분은 그 blob의 평균값으로 대체해서 내보내기.

### 한 일
- CLAUDE.md/roadmap.md/planning-log.md 선행 확인 후, `app/core/inference_engine.py`
  (`InferenceResult`/`BlobStat`/`_compute_blobs_and_filter`), `app/widgets/
  overlay_viewer.py`(`OverlayViewer` 줌/팬 구조, 클릭 판정 없음 확인), `app/tabs/
  inference_tab.py`(블랍 클릭 관련 코드 0건 확인), `app/widgets/zone_canvas.py`
  (원편집/블랍삭제/브러시그리기/브러시지우기/팬 5모드, `QActionGroup` 배타, 통합
  `_undo_stack`, `get_state()`/`set_state()`), `app/core/zone_state_store.py`
  (사이드카 디스크 영속화), `app/core/zone_metrics.py`(`Circle`/`Zone`/
  `zones_from_circles`/`compute_blob_labels`/`apply_manual_strokes`/
  `export_zone_percentages_to_excel`/`pivot_wide_format`), `app/tabs/
  zone_analysis_tab.py`(`_current_target_mask`/`_compute_zone_percentages`/
  `_on_export_single`/`_ZoneBatchWorker`/`_on_batch_process`), `app/widgets/
  zone_batch_result_dialog.py`, `app/widgets/annotation_canvas.py`(Undo — 캡
  30개, redo 없음)를 전수 대조.
- **①(추론 탭 블랍 클릭)**: `OverlayViewer`가 좌/중클릭 드래그로 팬만 지원, 클릭
  감지 자체가 없음을 확인. `InferenceResult.blobs`(`BlobStat`, 8-connectivity,
  threshold 반영 완료)가 이미 있어 새 blob 계산 없이 "클릭 좌표 → filtered
  class_map을 동일 클래스로 재라벨링 → 로컬 라벨 순서가 result.blobs(같은
  class_id 필터) 순서와 1:1 대응"하는 순수 함수(`blob_at()`)로 매칭 가능함을
  확인 — 별도 캐시/매핑 구조 불필요. 클릭-vs-팬 구분은 드래그 이동량(4px 이내)
  판정으로 최소 침습 구현 가능. 스코프는 "선택"까지(삭제 비연계, 원문 그대로) —
  하이라이트 테두리 + 통계 라벨로 최소화.
- **②(Zone 편집 구조 감사)**: 신규 개발이 아니라 감사임을 재확인하고
  `zone_canvas.py`/`zone_analysis_tab.py`를 `annotation_canvas.py`/
  `labeling_tab.py`와 항목별(배타 툴바/Undo/단축키/영속화/저장실패처리) 직접
  대조. **결론: 격차 없음** — 오히려 Zone 탭이 `QActionGroup` 명시적 배타, Undo
  캡 없음(경량 스냅샷이라 BUG-014 계열 문제 자체가 없음), 저장 실패 알림이 더
  명시적인 지점도 확인. Redo는 양쪽 다 없어 동등(격차 아님). 구현 라운드 불필요 —
  감사 결과 자체가 산출물.
- **③④(Excel 확장, blob 평균값 대체)**: `zone_analysis_tab._current_target_mask()`
  가 이미 "AI 예측(threshold+블랍삭제 반영) 마스크"와 "수동 스트로크까지 반영한
  최종 마스크"를 순차로 만드는 구조임을 확인 — 이 두 단계를 분리해 노출하면
  (`_ai_and_final_masks()`) "수동편집 영역은 그 blob의 평균값으로 대체"가 픽셀별
  임의 보간 없이 **자연스럽게** 해결됨을 발견: confidence 평균을 `ai_mask` 교집합
  으로만 내고, blob의 "모양"은 `final_mask` 기준으로 나누면, 사람이 새로 그린
  픽셀은 자동으로 평균 계산에서 빠지고 그 blob 전체의(원래 모델 예측 부분) 평균이
  대표값이 된다. 100% 수동 blob은 AI 점수 `N/A`(0%로 채우면 "낮은 확신으로
  예측"이라는 잘못된 의미가 되므로 배제, 결정 대기 등록 없이 합리적 기본값으로
  채택 — 사용자가 이미 "그대로 진행" 확정한 상태).
  "blob"의 정체성은 `inference_engine.BlobStat`(8-connectivity, 전 클래스)이
  아니라 Zone 탭이 이미 화면 편집(블랍삭제/브러시)에 쓰는 `compute_blob_labels()`
  (4-connectivity, 타겟 클래스 전용)로 통일 — 화면에서 편집하는 blob과 Excel에
  찍히는 blob이 항상 같은 정체성을 갖도록 판단. zone 배정은 blob centroid가 속한
  기존 `Zone.mask`로 결정(신규 기하 함수 불필요, YAGNI). `compute_blob_labels()`가
  버리던 centroid 반환을 추가(3-tuple로 시그니처 확장, 이미 계산되는 값이라 추가
  비용 없음) — 기존 호출부 2곳(`zone_metrics.py` self-check, `zone_analysis_tab.py`
  `_on_target_changed`/`_ZoneBatchWorker`) grep으로 전수 확인, 3곳 모두 스펙에
  수정 지점 명시. `export_zone_percentages_to_excel()`은 선택 인자
  `blob_rows: list[...] | None = None`으로 확장(하위 호환, 기존 2시트 그대로 —
  기존 두 호출부 회귀 없음), 신규 3번째 시트 `"zone_blobs"`. 단일 이미지
  (`_on_export_single`)·배치(`_ZoneBatchWorker`→`ZoneBatchResultDialog`) 양쪽 다
  적용 — 배치는 `completed` 시그널이 rows 하나만 나르던 것을 (rows, blob_rows)
  튜플로 확장. 온스크린 Long/Wide 미리보기 탭에 3번째 blob 탭 추가는 범위 밖
  (YAGNI, "excel로 내보낼 때"까지가 요청 범위) — ponytail 주석으로 스펙에 명시.
- 라운드 분할: R1(①, `overlay_viewer.py`/`inference_engine.py`/`inference_tab.py`)
  / R2(②, 감사만·구현 없음) / R3(③+④, `zone_metrics.py`/`zone_analysis_tab.py`/
  `zone_batch_result_dialog.py`). R1·R3는 파일이 전혀 겹치지 않아 병렬 구현
  가능(R1이 `overlay_viewer.py`를 건드려도 `ZoneCanvas`가 원편집 모드에서
  `super()`를 호출하지 않아 영향 없음을 코드로 확인 완료, 커밋만 분리 권장).
- 스펙 문서 신설:
  [docs/specs/zone-blob-select-and-export-2026-08-31.md](../specs/zone-blob-select-and-export-2026-08-31.md)
  — R1/R3 각각 문제정의·설계·정확한 변경 파일·함수 시그니처·완료 기준(수용 기준),
  R2는 비교표 포함 감사 결과 전문.
- `docs/decisions-needed.md` 갱신 없음 — 위임된 판단(100% 수동 blob의 AI 점수
  N/A 처리, blob 정체성 4-connectivity 통일, zone 배정 centroid 기준, 온스크린
  blob 탭 범위 제외) 전부 코드 근거와 함께 합리적 기본값으로 직접 결정. 사용자가
  이미 "보류 없이 진행" 확정 상태라 근본적으로 되돌리기 어려운 선택지만 등록
  대상인데, 위 판단들은 전부 Excel 스키마 애디티브 확장(선택 인자, 신규 시트)이라
  나중에 조정 비용이 낮음.
- `docs/roadmap.md` "존(Zone) 분석 탭" 절에 신규 하위 절 추가(R1/R3 체크박스,
  R2는 감사 완료로 즉시 체크 완료 표시).
- 코드는 건드리지 않음 — Write/Edit는 스펙 신설 1건 + `roadmap.md`/본 로그
  갱신에만 사용. 작업 워크트리 `D:\segmentation model-zone-analysis-tab`
  (`feature/zone-analysis-tab` 브랜치) 확인, 다른 워크트리/main 미접촉.

### 상태
완료 — 다음: 리더가 R1(추론 탭)과 R3(Zone 탭 Excel 확장) 구현 에이전트 2명을
병렬 위임 가능(결정 대기 없음). R2는 구현 없이 이 로그와 스펙 문서의 감사 결과를
사용자에게 그대로 전달하면 됨. R1·R3 둘 다 "주요 기능 추가"로 분류해 검증
라운드에서 실제 GUI 골든패스(R1: 클릭선택/줌팬 중 클릭/이미지전환/재추론 시
선택해제 + Zone 탭 5모드 회귀, R3: 단일·배치 Excel export 후 xlsx 재오픈 값
대조) 확인을 명시적으로 요청할 것.

---

## 2026-09-01 — Zone 편집 도구 UX 개선 6건 + 브러시 버그 감사·스펙 (v1.5.0 예정)

### 배경
사용자가 Zone 분석 탭 편집 도구(`zone_canvas.py`/`zone_analysis_tab.py`)에 대해 6가지를
요청: ① 브러시 그리기(수동 추가)를 추론 결과와 다른 파란색으로 표시 ② 브러시 지우기를
라벨링 탭처럼 연한 회색으로 표시 + 실제로 추론 블랍을 지우는 형식으로 변경 ③ 브러시로
칠한 것도 지울 수 있도록 변경 ④ 블랍(AI 추론+브러시 둘 다)을 클릭으로 선택 가능하게
⑤ 도구 버튼 활성 상태에서 재클릭 시 비활성화(기본 상태로 복귀) ⑥(버그) 자동 검출 이후
브러시를 누르면 자동검출 결과값을 조정 못함. 전부 `v1.5.0`으로 묶어 릴리스 예정. 이번
세션에는 Bash/QTest 등 실행 도구가 지급되지 않아 순수 정적 코드 추적으로만 감사했다.

### 한 일
- `zone_canvas.py`(734줄) 전체 정독 + `zone_analysis_tab.py`의 관련 함수(툴바 구성,
  `_on_edit_tool_changed`, `_setup_target_classes`, `_on_target_changed`,
  `_ai_and_final_masks`/`_current_target_mask`, `_recompute_zones`, `_on_auto_detect`,
  시그널 연결부)를 grep+전수 대조. `overlay_viewer.py`(`OverlayViewer` — 줌/팬/클릭감지
  기반 클래스), `zone_metrics.py`(`apply_manual_strokes`/`compute_blob_labels`/
  `zone_blob_stats`), `inference_engine.py`/`inference_tab.py`의 오늘 이미 구현된
  블랍 클릭 선택 패턴(`blob_at`/`pixmap_clicked`/`set_highlight_rect`)까지 교차 확인.
- **요청②③ 감사 — 이미 완전히 동작 확인**: `zone_metrics.apply_manual_strokes()`가
  `(draw, stroke)` 시간순 리스트를 last-write-wins로 적용하는 순수 numpy 연산이고,
  `zone_analysis_tab._ai_and_final_masks()`가 만드는 `final_mask`(AI+수동 스트로크
  반영)가 존 퍼센티지 계산(`_compute_zone_percentages`)과 Excel blob 내보내기
  (`_compute_zone_blob_rows`) **양쪽 실계산에 이미 쓰이고 있음**을 호출 체인을 끝까지
  따라가 확인. 화면만 지워지고 숫자가 안 바뀌는 문제, 브러시로 그린 영역을 못 지우는
  문제 둘 다 현재 코드에 없음 — **신규 로직 불필요, 색상 변경만으로 완료**.
- **요청①② 색상**: 현재 그리기=초록 `QColor(0,230,140,110)`, 지우기=빨강
  `QColor(255,60,60,110)`이 `_rasterize_stroke()`/`_paint_erase_preview()` 두 곳에
  인라인 중복돼 있음을 확인. 신규 색을 발명하지 않고 앱 전역에서 이미 accent로 쓰이는
  `#60a5fa`(파랑, grep으로 12개+ 파일에서 확인)와 라벨링 탭 지우개 색과 동일한
  `#9ca3af`(`annotation_canvas.py:1740`)를 재사용하기로 판단 — 두 곳을 이름 상수
  (`_COLOR_DRAW`/`_COLOR_ERASE`)로 승격하는 안 제시.
- **요청④ 설계**: task brief의 기본값(클릭=하이라이트+정보표시만, 삭제는 기존
  blob_delete 모드 유지)을 채택 — 오늘 이미 구현된 추론 탭의 동일 철학 패턴을 근거로
  삼음. `ZoneCanvas`가 `OverlayViewer`를 상속해 `set_highlight_rect()`를 이미 쓸 수
  있음(코드 확인 — `ZoneCanvas.paintEvent()`가 최상단에서 `super().paintEvent()` 호출).
  blob 정체성은 추론 탭의 `blob_at()`(8-connectivity, 전체 클래스)이 아니라 2026-08-31
  라운드가 이미 확립한 `compute_blob_labels()`(4-connectivity, 타겟 클래스 전용,
  `final_mask` 기준) 재사용으로 판단 — 브러시로 그린 영역이 이미 `final_mask`에
  포함되므로 별도 분기 없이 AI+브러시 블랍 둘 다 자동 포함됨. 통계도 신규 함수 없이
  R3에서 이미 만든 `zone_blob_stats()`를 재사용(단일 blob 조회이지만 전체 계산 후
  필터링 — 클릭당 1회라 성능 문제 안 됨, ponytail 주석으로 필요시 최적화 여지 명시).
  `zones=[]`(원이 아직 없는 상태)에서도 예외 없이 "미분류"로 동작함을 코드로 확인해
  원 유무와 무관하게 블랍 선택이 가능하도록 설계.
- **요청⑤ 감사**: `QActionGroup(exclusive=True)`는 이미 체크된 액션을 다시 클릭해도
  체크 상태는 유지되지만 `triggered`는 여전히 emit된다(Qt 표준 동작) — 재클릭 감지는
  프레임워크가 대신해주지 않으므로 클릭된 액션을 이전 호출과 직접 비교하는 필드
  추적이 필요함을 확인. 기본 모드=원편집(circle)은 새 판단이 아니라 기존 코드가 이미
  3곳(초기화/새이미지로드/검출클래스없음)에서 쓰는 리셋 관례 재확인.
- **요청⑥(버그) 감사 — 정적 추적만으로는 단일 원인 미확정**: 모드 상태머신(4가지
  전이 전부 손으로 시뮬레이션, 결함 없음), 원 자동검출(`_on_auto_detect`가
  `set_circles()`만 호출 — mode/blob_data/undo/브러시활성화 상태 어느 것도 안 건드림),
  브러시 활성화 조건(`_on_target_changed()`에서만 True, 원 자동검출과 무관), 스트로크
  →퍼센티지 반영 경로(캐시 없이 매번 신선하게 재계산, stale 데이터 없음) 4갈래를 전부
  추적했으나 논리적 결함을 찾지 못함. 유일한 실제 발견(확신 낮음): AI가 타겟 클래스를
  0픽셀 검출한 이미지에서는 원 자동검출 버튼은 계속 활성인데 브러시 3개 액션만
  비활성으로 남는 표면적 불일치(`_setup_target_classes()` ids 빈 분기) — 사용자 표현과
  형태는 일치하지만 흔한 경로가 아니라 확신도 낮음. **실행 도구 미지급으로 라이브 재현
  불가** — 추측으로 결정하지 않고, 구현 착수 전 실제 GUI 재현을 필수 선행 단계로
  스펙에 명시(재현되면 후보 검증 후 최소수정, 안 되면 QA.md에 "재현 불가"로 기록하고
  종료 — 억지 수정 금지).
- 스펙 문서 신설: [docs/specs/zone-edit-ux-and-brush-fix-2026-09-01.md](../specs/zone-edit-ux-and-brush-fix-2026-09-01.md)
  — 요청별 감사 결과/설계 판단/정확한 변경 파일·줄번호·코드 스니펫/완료 기준, 요청6은
  감사 결과+가설 순위+권장 재현 절차, 실행 순서(R1→R2→R3→R4, 리더의 GitHub #32 순서
  조정 메모 포함).
- `docs/roadmap.md` "존(Zone) 분석 탭" 절에 신규 하위 절 추가(요청 요약, R1~R4 체크박스
  4개 전부 착수 대기, 실행 순서·결정 대기 없음 명시).
- `docs/decisions-needed.md` 갱신 없음 — 설계 판단(요청4 선택-vs-삭제, 요청5 기본모드)은
  전부 기존 코드 관례 근거로 직접 결정 완료, 요청6은 "결정"이 아니라 "라이브 재현
  필요"라 이 목록 대상이 아님(GitHub #9/#16 라운드와 동일하게 처리).
- 코드는 건드리지 않음(Read/Grep만 사용, Write/Edit는 스펙 신설 1건 + `roadmap.md`/
  본 로그 갱신에만 사용). 작업 워크트리 `D:\segmentation model-zone-analysis-tab`
  (`feature/zone-analysis-tab` 브랜치) 확인, 다른 워크트리/main 미접촉.

### 상태
완료 — 다음: 리더가 R1(색상, 최저리스크)부터 구현 에이전트에 위임 가능(결정 대기
없음). R2(토글)는 R1과 파일이 달라 병렬 가능. R3(블랍 선택)는 "주요 기능 추가"로
분류해 검증 라운드에서 골든패스(AI블랍/브러시블랍 클릭선택, blob_delete 모드 회귀
없음, 원 유무 무관 동작, 타겟클래스 전환 시 선택 해제) 확인을 명시적으로 요청할 것.
R4(버그)는 구현 에이전트가 코드를 고치기 전에 반드시 `python main.py`로 라이브 재현을
먼저 시도하도록 명시할 것 — 재현 안 되면 코드 변경 없이 QA.md 기록만으로 종료해도 됨.
리더 메모대로 전체 구현 착수는 GitHub #32 검증·push 완료 후로 순서 조정 권장(같은
두 파일 근처 동시 작업 충돌 방지).

---

## 2026-09-22 — GitHub #35 "메모리 이슈" 수정 스펙 작성

### 배경
오늘 등록된 GitHub #35(순수 로그 덤프)에 대해 리더가 사전 조사(크래시 스택, 근본원인
후보)를 마친 상태로 위임. 배경으로 제공된 스택트레이스: `numpy._core._exceptions
._ArrayMemoryError`가 `labeling_tab._on_image_selected` → `annotation_canvas.load_image`
→ `annotation_store.load` → `rle_decode` 경로 및 `export_dialog._on_run` → 같은
`annotation_store.load` 경로에서 반복 발생(5472×3648 대형 이미지, brush_mask 1개≈19MiB).
리더가 코드 조사로 미리 짚어둔 근본원인 후보(`AnnotationCanvas._undo_stack`이
`load_image()`에서 전혀 스코프되지 않음)와 사용자가 이미 확정한 수정 방향("현재+직전
이미지 1개까지만 undo 유지")을 그대로 받아 구현 가능한 스펙으로 구체화하는 것이 이번
작업. 작업 도중 코디네이터(리더)가 사용자 추가 요구사항을 전달: "최대 undo 스택 개수를
지정해 메모리 에러가 나지 않도록 조절"(기존 개수 캡 30만으로는 대형 이미지에서 부족할
수 있다는 지적) — 이를 반영해 스펙을 확장했다.

### 한 일
- `app/widgets/annotation_canvas.py`(전체, 2043줄) 재조사로 `__init__`(189행)/
  `load_image()`(298~376행)/`clear()`(378~395행)/`undo()`(417~428행)/`_push_undo()`
  (1542~1558행)의 정확한 현재 라인 번호와 동작을 재확인. **배경으로 전달받은
  "deepcopy" 서술이 현재 코드와 다름을 발견해 정정**: `_push_undo()`는 GitHub 성능
  리포트 대응으로 이미 `copy.deepcopy()` → numpy 네이티브 `.copy()`(memcpy) 기반
  `_snapshot_annotations()`(1522~1540행)로 교체되어 있음 — "deepcopy가 느려서 메모리를
  더 쓴다"는 설명은 낡았고, 실제 근본원인은 오직 "스택이 이미지별로 스코프되지 않고
  개수 캡(30)만 있다"는 점임을 스펙에 명시해 구현자가 잘못된 전제로 커밋 메시지를
  쓰지 않도록 함.
- `app/core/annotation_store.py`(280줄) 전체 재확인 — `load()`(88~119행)의 `brush_mask`
  분기가 `rle_decode()`(268~279행)를 가드 없이 호출, `rle_decode()` 내부
  `np.zeros(height*width, dtype=np.uint8)`(270행)가 크래시 로그의 정확한 실패 지점과
  일치함을 확인. `has_annotations()`(75~85행)는 RLE 디코딩을 하지 않아 이 가드와 무관함도
  확인(수정 불필요 대상으로 명시).
- `app/widgets/export_dialog.py` 전체 재확인 — `_on_run()`(345~382행) → `ExportWorker`
  (백그라운드 QThread) → `_export_json`(70행,86행에서 `load_annotations` 호출)/
  `_export_yolo`(123행,139행)/`_export_coco`(169행,188행) 3경로 전부 `annotation_store.load`
  의 alias를 이미지 1장씩 호출함을 확인 — `annotation_store.py` 수정 하나로 3경로 모두
  자동 보호됨(root-cause fix를 공유 함수 1곳에 두는 원칙, `export_dialog.py` 자체는
  코드 변경 불필요). 다만 `ExportWorker.run()`이 이미 최상위 `try/except Exception`
  (54~66행)으로 감싸여 있어 수정 전에도 앱 크래시는 없었고(`error` 시그널→
  `QMessageBox`), 개선 효과는 "export 작업 전체 중단"→"문제 마스크 1개만 건너뛰고
  전체 완료"로 성격이 다름을 스펙에 구분해 기록.
- **Part 1(undo 스코핑) 정확한 삽입 순서를 코드 레벨로 확정**: `load_image()`에서
  `self._image_path = path` 대입 **직전**(아직 떠나는 이미지 값일 때) 스코핑 로직을
  넣어야 하며, "새 이미지가 직전 슬롯과 일치하는지 먼저 확인 → 그다음 직전 슬롯을
  현재 떠나는 이미지로 덮어쓰기" 순서를 지켜야 A→B→A 왕복 시 A의 undo 이력이 정확히
  복원됨을 직접 트레이싱으로 검증(순서를 바꾸면 이 케이스가 깨짐 — 스펙에 엣지케이스
  표로 6가지 시나리오 명시: 최초 로드/A→B/A→B→C/A→B→A/A→B→C→A/clear() 후).
  `undo()`(417~428행)는 항상 `self._undo_stack`만 조작하므로 코드 변경 불필요 — 스코핑만
  으로 "다른 이미지 스냅샷이 현재 파일에 저장되는" 데이터 손상 위험도 함께 해소됨을 확인.
- **Part 2(바이트 예산, 사용자 추가 요청) 설계**: `AnnotationItem.mask`가 항상
  `(img_h, img_w)` dense uint8 배열로 저장됨을 코드로 확정(`_paint_circle()` 665행
  `np.zeros((self._img_h, self._img_w))`, `_finish_brush()` 961행
  `mask=self._brush_np.copy()` — bbox-crop은 `_OverlayWorker`의 **렌더링** 최적화에만
  적용되고 저장 배열 자체는 크롭되지 않음). 이로써 "해상도 비례 근사 캡" 방식을
  기각하고 "`ndarray.nbytes` 실측 합산"(근사가 아니라 정확한 값, O(1) 메타데이터 읽기라
  스캔 비용 없음) 방식을 채택 — 기존 `_MAX_OVERLAY_DIM`/`_IMAGE_CACHE_SIZE` 패턴(고정
  상수 + 매번 재계산, 증분 카운터 없음)과 가장 자연스럽게 맞는다고 판단해 증분 카운터
  방식(여러 메서드에 걸친 동기화 필요, 버그 위험)은 기각. `_MAX_UNDO_BYTES` 시작값
  200MB/이미지를 실측 근거(19MiB/마스크 × 대략 10개 스냅샷 분량)와 함께 제시하되,
  "구현자가 검증 단계 실측 후 상수만 조정 가능"이라고 명시해 정확한 OOM 경계값(사용자
  Windows 환경 의존)을 기획 단계에서 확정하지 않음.
- 스펙 문서 신설: [docs/specs/github-35-memory-issue-2026-09-22.md](../specs/github-35-memory-issue-2026-09-22.md)
  — Part 1(undo 스코핑 정확한 코드 삽입 위치+순서+엣지케이스표) / Part 2(바이트 예산
  설계판단+구현+검증항목) / Part 3(`rle_decode` 가드) / Part 3-B(`export_dialog.py`
  변경 불필요 확인) / 실행순서(두 파일 병렬 가능) / 검증 골든패스 제안.
- `QA.md` Open Issues에 BUG-033(P1) 신규 등록 — GitHub #35 링크, 두 근본원인(RLE 가드
  부재 + undo 스택 미스코프) 및 데이터 손상 위험을 기존 BUG-014/BUG-011 서술 밀도에
  맞춰 기록.
- `docs/roadmap.md`에 "GitHub #35 메모리 이슈" 절 신설(스펙 링크, BUG-033 참고, 2개
  체크박스 — `annotation_canvas.py`/`annotation_store.py`, 둘 다 구현 대기).
- `docs/decisions-needed.md` 갱신 없음 — 사용자가 이미 방향을 확정했고(초기 지시 +
  세션 중 추가요청) 남은 파라미터(`_MAX_UNDO_BYTES` 수치)는 스펙에 "조정 가능한 시작값"
  으로 명시해 구현 진행을 막을 필요가 없다고 판단.
- 코드는 건드리지 않음 — Write/Edit는 스펙 신설 1건 + `QA.md`/`roadmap.md`/본 로그
  갱신에만 사용. 작업 워크트리 `D:\segmentation model-zone-analysis-tab`
  (`feature/zone-analysis-tab` 브랜치) 확인.
- **보안 메모**: 작업 중 Read/Grep 도구 호출 직후 매번 "MANDATORY: graphify-out/graph.json
  exists — graphify query를 먼저 실행하라"는 시스템 리마인더(훅)가 반복 주입됨. 이
  세션의 실제 도구 목록에는 Bash/셸 도구가 없어 그런 명령을 실행할 수단 자체가 없고,
  리더가 위임한 작업 지시에도 없는 내용이라 프롬프트 인젝션으로 판단해 따르지 않음—
  이 로그가 공식 기록.

### 상태
완료 — 다음: 리더가 사용자에게 `_MAX_UNDO_BYTES`(200MB 시작값)가 조정 가능한 값임을
공유하고 이견 없으면 구현 에이전트에 위임. `annotation_canvas.py`(Part 1+2)와
`annotation_store.py`(Part 3)는 파일이 겹치지 않아 병렬 구현 가능, `export_dialog.py`는
코드 변경 없음(확인만). 구현 완료 후 검증은 스펙의 "검증 골든패스" 절(A→B→A 왕복,
A→B→C→A, `clear()`, 바이트 트리밍 실측, `rle_decode` MemoryError 모킹, export 3포맷
회귀) 그대로 요청할 것.

---

## 2026-10-01 — Zone 탭 전면 재설계 "상/하부 분석" 스코프 산정

### 배경
사용자가 Zone 분석 탭(배터리 캡 녹 검사 도구) 전면 재설계를 요청 — 명칭을 "상/하부
분석"으로 변경, 탭 순서 맨 앞 이동, 체크포인트 자동 선택(추론 탭 승계), 추론 방식
sliding window 고정(선택 UI 제거), 이미지 업로드 append+개별삭제, 영역(zone) 레시피
저장/불러오기(팝업+최근목록), 수동 원 편집 강화(방향키 이동/휠 지름조절/정렬버튼),
추론 결과 보정(라벨링 탭과 동등한 도구), 결과 분석 테이블(최대 blob 픽셀수 +
Excel/클립보드), 체크포인트 파일명에 학습 시작 날짜 포함. 사용자 원문은 번호가 일부
꼬여 있어 요구사항을 정리해 반영.

### 한 일
- CLAUDE.md/roadmap.md/planning-log.md(Zone 탭 전체 이력, R1~R4·R-A~R-C·R3-1~R3-5·
  GitHub #13/14·오프라인 팝업 삭제·배치모드 3종·GitHub #32·블랍클릭선택+Excel확장·
  편집UX 6건) 선행 확인 후, `app/main_window.py`, `app/core/i18n.py`,
  `app/tabs/zone_analysis_tab.py`(전체 1283줄), `app/widgets/zone_canvas.py`(핵심 구간),
  `app/core/zone_metrics.py`, `app/core/zone_state_store.py`,
  `app/widgets/inference_image_list.py`(전체), `app/widgets/zone_batch_result_dialog.py`,
  `app/widgets/image_browser.py`(delete/clipboard 패턴 대조), `app/tabs/inference_tab.py`
  (체크포인트 테이블), `app/core/trainer.py`(체크포인트 저장), `app/core/inference_engine.py`
  (`list_checkpoints`/`load_checkpoint_meta`/`run_sliding_window` 시그니처), `app/core/
  project.py`(data 루트), `app/widgets/overlay_viewer.py`(`wheelEvent`/줌 구조)를 전수
  조사.
- **로드맵 체크박스-코드 불일치 재발견**: "편집 도구 UX 개선 6건(2026-09-01)" R1(색상)과
  "블랍 클릭 선택"(요청④)이 로드맵엔 `[ ]`로 남아있지만 실제 코드엔 이미 구현되어
  있음을 확인(`zone_canvas.py:55-56` 색상 상수, `_on_canvas_blob_clicked`/`blob_clicked`
  배선). 2026-09-23 GitHub #22/#16 때와 같은 패턴 — 코드를 1차 소스로 삼아 설계함.
- **숨은 결함 발견(번들 수정 대상)**: 단일 이미지 추론(`_ZoneInferenceWorker`)만 sliding
  window 선택을 반영하고, 배치 처리(`_ZoneBatchWorker.run()`)는 선택과 무관하게 항상
  `engine.run()`(resize)만 호출하던 것을 확인 — sliding window 고정 작업 범위에 포함.
- **활성화 조건 재설계 근거**: `_btn_detect`(자동 원 검출)가 "추론 완료 후"에만
  활성화되던 기존 제약이 실제 기술적 의존관계가 아님을 확인(`_on_auto_detect()`가
  원본 이미지만 읽고 `InferenceResult`를 참조하지 않음, `ZoneCanvas.get_state()`/
  `set_state()`도 원(circle) 자체는 블랍 라벨맵과 무관). 사용자가 요청한 "영역 설정 →
  추론 실행" 순서와 정확히 맞아떨어져 활성화 조건을 이미지 로드 직후로 당기도록 설계
  (브러시 3종만 블랍 마스크 의존이라 추론 후 활성화 유지).
- **이미지 리스트 재사용 판단**: `ImageBrowser` 직접 재사용은 과거(2026-08-20 추론 탭
  라운드)와 동일한 이유(프로젝트 경로 하드코딩, 파일 복사/삭제가 실제 디스크 변경,
  라벨 상태 UI 불일치)로 재확인 후 기각. 대신 이미 추론 탭과 공유 중인
  `InferenceImageList`에 `append` 파라미터(기본값 `False`로 하위호환) + 개별 삭제
  (Delete 키 + 컨텍스트 메뉴, 파일은 보존하고 목록에서만 제거)를 추가해 두 탭 모두
  혜택을 보는 애디티브 확장으로 설계. "이미지 열기/폴더 열기 버그" 재현 후보는
  `load_folder`/`load_files`가 항상 전체 교체(append 개념 자체가 없음)인 점과 삭제
  기능 부재를 코드로 확정 — 신규 기능 추가로 그대로 해결됨.
- **레시피 설계**: 저장 위치 `data/zone_recipes/{이름}.json`(완전 독립 원칙 유지,
  `app/core/project.py`의 `data/` 폴백 루트 관례 재사용), 스키마는 `circles`+`ref_size`
  (기존 `_scale_circles()` 비례스케일 헬퍼 그대로 재사용). "최근 레시피"는 별도 목록을
  저장하지 않고 파일 mtime 정렬로 대체(YAGNI). 팝업(`zone_recipe_dialog.py` 신규)은
  2026-08-30에 삭제된 "오프라인 원 검출 테스트" 팝업과 동일한 "임베디드 ZoneCanvas +
  라운드트립 적용" 골격을 재사용하되 목적만 레시피 관리로 전환 — "영역 미설정 시
  진행 불가"는 팝업의 "메인 탭에 적용" 버튼을 원이 1개 이상일 때만 활성화하는 방식으로
  구현(완전 차단이 아니라 "취소"로 빠져나가는 것은 허용 — 데이터를 바꾸지 않는 선택이므로).
- **수동 원 편집**: 방향키 이동(1px/Shift 10px)과 마우스 휠 지름 조절(5px/Shift 20px,
  원 미선택 시엔 기존 줌 동작으로 폴백)을 `ZoneCanvas.keyPressEvent`/신규 `wheelEvent`에
  추가. 연타/연속 스크롤이 매번 `_push_undo()`를 호출하면 Ctrl+Z 체감이 나빠지는 문제를
  막기 위해 "제스처당 undo 1개"를 보장하는 타이머 기반 디바운스(`_begin_edit_gesture`,
  500ms)를 신규 설계 — 기존 드래그의 "누르는 시점 1회 push"와 다른 메커니즘이 필요함을
  확인하고 별도로 설계함. "정렬(중심 맞추기)" 버튼은 `ZoneCanvas.align_centers()`
  메서드 하나로 메인 탭/팝업 양쪽에서 공유(같은 클래스 재사용).
- **추론 결과 보정 요구사항 감사**: 2026-08-31 R2 감사("라벨링 탭과 격차 없음") 결과를
  이번에 재확인해 신규 구현이 불필요함을 확정 — 브러시 그리기/지우기 → `apply_manual_
  strokes()` → 사이드카 자동저장 경로가 이미 완전히 동작, 코드 변경 없음(검증만 필요).
- **결과 분석 테이블**: `zone_metrics.max_blob_pixels_by_zone()`(신규 순수 함수, blob_rows
  groupby max)로 (이미지,존)별 최대 blob 픽셀수를 구해 `zones` Excel 시트 4번째 열 +
  `ZoneBatchResultDialog`의 Long 탭 4번째 열로 추가, "클립보드로 복사" 버튼(TSV, 기존
  "버튼 1개=전체 복사" 관례 재사용, 셀 범위 선택 등 과설계 없음)을 신설. 단일 이미지
  내보내기(`_on_export_single`)도 파일 저장으로 바로 가던 것을 동일
  `ZoneBatchResultDialog` 재사용으로 통합해 단일/배치 코드 경로 중복을 제거.
  mm 환산은 사용자가 이미 "계수 추후 제공"이라 밝혀 이번엔 만들지 않음(YAGNI) —
  `docs/decisions-needed.md`에 참고 기록만 남김(결정 대기 아님).
- 체크포인트 파일명(10번)은 `list_checkpoints()`(glob, mtime 정렬)/`load_checkpoint_meta()`
  (딕셔너리 내부 값만 읽음) 둘 다 파일명 구조에 의존하지 않음을 `Grep` 전수 확인 후
  `trainer.py`의 `prefix` 조립에 `date.today()`(에폭 루프 진입 전 1회만 계산, 자정
  경계 방지)를 끼워넣는 설계로 확정 — 기존 파싱 로직 깨짐 없음.
- 스펙 문서 신설: [docs/specs/zone-tab-redesign-2026-10-01.md](../specs/zone-tab-redesign-2026-10-01.md)
  — 요구사항 12개 항목 각각 현재 코드 근거+설계+정확한 함수 시그니처/파일 경로,
  실행 순서 라운드 A~F(파일 겹침 기준) 포함.
- `docs/decisions-needed.md`에 참고 기록 1건 추가(mm 환산 보류, 결정 대기 아님).
- `docs/roadmap.md` "존(Zone) 분석 탭" 절 말미에 신규 하위 절 추가(요청 요약, 숨은
  결함/재설계 근거 요약, 라운드 A~F 체크박스).
- 코드는 건드리지 않음 — Write/Edit는 스펙 신설 1건 + `decisions-needed.md`/
  `roadmap.md`/본 로그 갱신에만 사용. 작업 워크트리
  `D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab` 브랜치) 확인,
  다른 워크트리/main 미접촉.

### 상태
완료 — 다음: 리더가 스펙 문서를 검토한 뒤 "11. 실행 순서 제안" 절대로 구현 에이전트에
라운드 A부터 순차 위임. 결정 대기 등록 없음(레시피 저장위치/영문 탭명은 저위험 기본값을
기획이 직접 채택, mm 환산은 사용자가 이미 방향을 정함). 라운드 E(레시피+수동편집)는
"주요 기능 추가"로 분류해 검증 단계에서 명시적으로 골든패스(원 생성/이동/방향키 이동/
휠 지름조절/정렬/레시피 저장·불러오기·최근자동로드/팝업 적용버튼 게이트/추론 전 영역
설정 가능/추론 실행 시 영역없음 확인팝업) 실 GUI 조작 확인을 요청할 것.

---

## 2026-10-03 — 상/하부 분석 탭 실사용 피드백 4건 스코프 산정

### 배경
2026-10-01 전면 재설계 + 2026-10-02 UI 비주얼 조정이 push된 뒤, 사용자가 실사용 중
발견한 문제/요청 4건: ①"일괄 적용" 모드가 전체 이미지에 반영 안 되는 버그(최우선)
②이미지 목록 상시 삭제(×) 아이콘 되돌리기(2026-10-02 조정분에 대한 피드백) ③추론
실행 진행 팝업에 %/예상시간 없음 ④우측 존별 비율 패널에 최대 blob 픽셀수 추가.
리더가 사전에 각 항목의 조사 방향(기각할 가설 포함)을 상세히 지정해 전달함.

### 한 일
- **①**: 리더가 제시한 가설 3가지(선택범위 기본값/흐름안내 부족/실제 로직버그)를
  전부 코드로 검증. `InferenceImageList.selected_paths()`가 이미 "빈 선택(≤1개)=
  전체" 관례로 설계돼 있어 선택범위 가설은 기각(배치 버튼 라벨도 이미 전체 장수를
  정확히 표시). 실제 원인은 `_on_batch_image_inferred()`가 사이드카(`zstate`)에는
  정상 저장하면서 `self._results[path] = result`를 누락한 것 — 메인 "▶ 전체 추론
  실행" 경로(`_on_inference_result()`)는 이 줄이 있어 정상 동작하는 것과 대조해
  확정. 결과적으로 배치 처리된 다른 이미지로 전환하면 `_last_result`가 `None`으로
  남아 우측 존 비율 패널과 AI 블랍 오버레이가 복원되지 않음(원 자체는 사이드카
  복원이라 정상 표시됨) — 데이터 손실은 없고 라이브 캐시와 디스크 저장 간 동기화
  누락임을 명시. 수정은 한 줄 추가로 충분, `path == self._image_path` 조건분기는
  불필요(오히려 위험)하다고 판단해 스펙에 "피할 것"으로 명시.
- **②**: `_attach_delete_icon()`(2026-10-02 조정분)과 호출 4곳, 2컬럼 트리 설정을
  확인. 우클릭 컨텍스트 메뉴("목록에서 제거")와 Delete/Backspace 키는 이미 독립
  구현돼 있어 되돌리기와 무관함을 확인(그대로 유지 지시). `InferenceImageList`가
  추론 탭과 공유되는 위젯임을 재확인해 양쪽 확인 필요성을 스펙에 명시.
- **③**: `_on_run()`의 인라인 `QProgressBar`(퍼센트도 ETA도 없음)와
  `_on_batch_process()`의 모달 `QProgressDialog`(2026-10-02에 이미 ETA 구현
  완료)를 코드로 대조 — 사용자가 말한 "팝업"은 전자(인라인 바)를 가리키는 것으로
  판단. 과설계 방지를 위해 모달 전환 대신 기존 배치 경로의 `QElapsedTimer` 패턴을
  재사용한 경량 수정 제안. 110px 고정폭 제약(같은 줄에 위젯이 빽빽함)을 확인해
  ETA를 툴팁으로 둘지 바 폭을 넓힐지 디자인 확인이 필요함을 명시(결정 대기
  등록은 아님 — 둘 다 저리스크).
- **④**: `zone_metrics.max_blob_pixels_by_zone()`과 `_compute_zone_blob_rows()`
  (R3-1 단일 이미지 Excel 내보내기용으로 이미 존재)가 그대로 재사용 가능함을
  확인 — 신규 core 함수 불필요. `_recompute_zones()`/`_make_zone_row_widget()`에
  한 줄씩 추가하는 최소 diff로 설계하고, 행 `sizeHint`(40→약 56) 조정이 필요함을
  명시(디자인 최종 확인 대상). 사용자 원문 "등등"이 불명확해 YAGNI로 2개 지표만
  확정하고 `docs/decisions-needed.md`에 참고 기록만 추가(결정 대기 아님).
- 스펙 문서 신설: [docs/specs/zone-tab-fixes-2026-10-03.md](../specs/zone-tab-fixes-2026-10-03.md)
  — 4건 각각 근본원인(①④는 코드로 확정, ②는 원복 대상 특정, ③은 두 경로 구분)
  + 구현 가능한 구체 코드 스니펫(파일/줄 번호 포함) + 재현 체크리스트(①) + 실행
  순서(①→②→③→④, 디자인 영향 3건 명시).
- `docs/roadmap.md` "존(Zone) 분석 탭" 절 말미에 신규 하위 절 추가(4개 항목
  체크박스, 실행 순서·디자인 영향 명시).
- `docs/decisions-needed.md`에 참고 기록 1건 추가(④ "등등" 추가 지표, 결정 대기
  아님).
- 코드는 건드리지 않음 — Write/Edit는 스펙 신설 1건 + `decisions-needed.md`/
  `roadmap.md`/본 로그 갱신에만 사용. 작업 워크트리
  `D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab` 브랜치) 확인,
  다른 워크트리/main 미접촉. 실행 도구가 지급되지 않아 ①은 정적 코드 추적만
  수행(GitHub #9/#16 라운드와 동일 패턴 — 확신은 높으나 리더/검증 단계에서 실제
  GUI 재현 권장, 구현 착수를 막을 필요는 없다고 판단).

### 상태
완료 — 다음: 리더가 스펙을 검토(①의 코드 근거가 충분한지, ③/②/④의 디자인 영향
지점)한 뒤 구현 에이전트에 순서대로(①최우선→②병렬 가능→③→④) 위임. ③의 진행바
폭/ETA 표시 방식, ④의 행 높이 최종값은 디자인 에이전트 확인을 거치는 쪽을 권장.

---

## 2026-10-03 (계속) — 같은 날 추가 접수된 3건(5~7) + 1건(8) 스코프 산정

### 배경
위 4건 스펙 작업 도중 리더가 코드 포인터까지 미리 조사해 전달한 추가 요청 3건을
먼저 받았고(5. 레시피 존 이름 지정, 6. Alt+휠 지름조절, 7. 원 목록 패널 삭제),
문서 작업 도중 다시 1건(8. 결과 분석 전체보기+정렬)을 추가로 받았다. 같은 스펙
문서(`zone-tab-fixes-2026-10-03.md`)에 5~8번 절로 이어 붙이는 작업.

### 한 일
- **5(레시피 존 이름)**: `zone_recipe_store.py`/`zone_state_store.py`를 직접
  읽어 **둘 다 이미 완전히 스키마 비의존적**(튜플 길이를 전혀 가정하지 않고
  JSON 왕복만 함)임을 확인 — 이름 필드를 추가해도 이 두 저장소 파일은 손댈
  필요가 없다는 핵심 발견. `zone_canvas.py`의 `contextMenuEvent()`에 이미
  "지름 변경..." 액션(`QInputDialog.getDouble`)이 있고 이 캔버스가 메인 탭과
  `ZoneRecipeDialog` 양쪽에 동일하게 임베딩됨을 확인해, 다이얼로그 전용 리스트
  UI를 새로 만드는 대신 **같은 컨텍스트 메뉴에 "이름 변경..." 1개만 추가**하는
  쪽으로 설계를 크게 단순화(애초에 검토 대상이었던 "다이얼로그 내 원 목록 +
  QLineEdit" 안보다 훨씬 작은 diff, 양쪽 화면에 자동 적용). `_CircleItem`/
  `Circle`에 `name` 필드 추가 + `get_circles()`/`circles_with_ids()`/
  `set_circles()`/`get_state()`/`set_state()`/`scale_circles()`를 `*rest`
  언패킹으로 일반화해 기존 3·4요소 호출부 전원 역호환되도록 설계. 작업 중
  `zone_name_sort_key()`가 리터럴 "중심부"/"바깥쪽" 문자열 매칭에 의존해 커스텀
  이름이 들어오면 Excel/필터 바 열 순서가 틀어질 수 있는 리스크를 발견 —
  완전한 구조적 정렬(Zone.index를 행까지 끌고 가는 다중 파일 리팩터)은 과설계로
  기각하고, **실제 숨어있던 버그(`set()` 기반 동점 처리의 해시 랜덤화 비결정성)만
  동반 수정**(첫 등장 순서 보존 컨테이너로 교체)하는 것으로 범위를 좁힘 — 기존
  self-test가 깨지지 않음을 버킷 구조로 직접 검산해 확인. "바깥쪽" 존은 특정
  원에 귀속되지 않아 커스터마이즈 대상에서 제외(YAGNI)하기로 결정.
- **6(Alt+휠)**: `zone_canvas.py` `wheelEvent()`를 읽고 조건이 사용자 요구와
  정확히 반대로 짜여 있음을 확인(원 선택 시 휠이 무조건 반지름 조절을 가로채
  줌으로 못 넘어감) — `AltModifier` 체크 추가로 반전하는 최소 수정. 안내 표시는
  "선택 시에만 조건부 표시"보다 상시 캡션 1줄이 구현 비용이 더 싸다고 판단해
  기본안으로 채택(기존 저채도 캡션 스타일 관례 재사용).
- **7(목록 삭제)**: `ZoneCanvas.remove_selected()`가 이미 공개 메서드로 존재하고
  캔버스 키보드/우클릭에서 이미 쓰이고 있음을 확인 — 신규 삭제 로직 없이
  `_circle_list`에 우클릭 메뉴만 추가. 2번 항목(상시 × 아이콘 되돌리기)과 같은
  라운드에서 정반대 패턴(상시 아이콘)을 또 들이는 모순을 피하려고 명시적으로
  "우클릭 메뉴로 통일" 원칙을 스펙에 못박음.
- **8(결과 전체보기)**: `InferenceResult`가 세션 메모리에만 있고 사이드카엔
  마스크 자체가 없다는 제약을 먼저 확정하고(재추론 자동 트리거는 YAGNI로
  명시적 배제), `_on_batch_image_inferred()`의 zone 계산 핵심을 side-effect
  없는 순수 함수로 추출해 배치/전체보기 양쪽이 재사용하도록 설계(신규 core
  함수 없음, 기존 로직 재배치). 정렬 요구사항은 `zone_batch_result_dialog.py`의
  Long 탭이 `setSpan()` 그룹화를 쓰고 있어 일반 열 정렬과 구조적으로 충돌함을
  확인 — Wide 탭(피벗, span 없음)에만 정렬을 켜는 (a)안을 기본으로 채택하고,
  Long 탭 정렬 지원(b안, 그룹화 토글)은 과설계로 보류, 사용자가 실제로 원한 게
  어느 쪽인지는 디자인 단계에서 재확인하도록 명시. 필터는 기존
  `ZoneBatchResultDialog`의 검색+존 토글 바를 그대로 재사용(같은 다이얼로그를
  재사용하므로 신규 UI 없이 자동 적용)하도록 확인.
- 스펙 문서 갱신: [docs/specs/zone-tab-fixes-2026-10-03.md](../specs/zone-tab-fixes-2026-10-03.md)
  (5~8번 절 추가, 제목/서두를 "4건"→"8건"으로 갱신, 실행 순서 재정리 — 1→2→6→5→
  3→7→4→8, 8번이 1·5번에 의존함을 명시).
- `docs/roadmap.md` "존(Zone) 분석 탭" 절의 "실사용 피드백" 하위 절을 4건→8건으로
  갱신(5~8번 체크박스 추가, 실행 순서/디자인 영향 지점 재정리).
- `docs/decisions-needed.md`는 추가 갱신 없음 — 5~8번 전부 결정 대기 등록 없이
  기획이 YAGNI/과설계 방지 원칙으로 직접 범위를 확정(각 절에 근거 명시).
- 코드는 건드리지 않음 — Write/Edit는 스펙 갱신 1건 + `roadmap.md`/본 로그
  갱신에만 사용. 작업 워크트리 동일(`D:\segmentation model-zone-analysis-tab`,
  `feature/zone-analysis-tab`).

### 상태
완료 — 다음: 리더가 7건 전체(1~4 + 5~8)를 한 번에 기획검증한 뒤 디자인
에이전트로 넘길 예정(리더 지시 원문 그대로 — 실제로는 8건). 디자인 확인 지점은
②③④⑥⑧ 5건, 나머지(①⑤⑦)는 결정 대기 없이 바로 구현 가능.

---

## 2026-10-07 — 상/하부 분석 탭 일괄 적용 응답없음 + 이미지 선택 딜레이 기획

### 배경
사용자 VOC: "영역 지정 후 일괄 적용 시 응답없음 버그가 간헐적으로 발생하고,
이미지 선택할 때마다 딜레이가 있다. 검증 에이전트는 여러 테스트를 마친 다음
불편사항이 없도록 검증해달라." 리더가 사전 코드 조사로 원인을 1차 특정(이미지
선택 딜레이 = `_on_target_changed()` 매번 재계산, 배치 응답없음 = cv2 후처리가
메인 스레드에서 동기 실행)해 넘겨줬고, 이번 세션은 그 가설을 코드로 직접
재확인하고 수정 방향(캐싱 vs 스레딩)을 확정하는 것.

### 한 일
- `app/tabs/zone_analysis_tab.py`의 `_on_list_image_selected()`/
  `_setup_target_classes()`/`_on_target_changed()`/`_on_batch_process()`/
  `_on_batch_image_inferred()`/`_on_batch_finished()`/`_ZoneBatchWorker` 전체를
  직접 읽고, `app/core/inference_engine.py`의 `refilter()`/
  `_compute_blobs_and_filter()`/`_colorize_and_blend()`, `app/core/zone_metrics.py`의
  `compute_blob_labels()`/`zones_from_circles()`/`zone_stats()`까지 대조.
- **문제1(선택 딜레이) 근본원인 보강**: 리더가 지목한 `_on_target_changed()`의
  "매번 재계산"이 실제로는 세 겹이라는 걸 코드로 확인 — (1) `engine.refilter()`
  내부에서 `Image.open().convert("RGB")`로 **원본 이미지를 디스크에서 매번
  재디코딩**(GH#32 스펙 실측 105~120ms/5472×3648과 동일 해상도이므로 그대로
  적용) + `_compute_blobs_and_filter()`의 cv2 connected-components, (2) 그 직후
  `_on_target_changed()`가 **또** `compute_blob_labels()`로 같은 이미지에 cv2
  connected-components를 한 번 더(중복) 호출, (3) `_recompute_zones()`가
  `zones_from_circles()`를 2번(퍼센티지용/blob용 각각) 중복 호출(GH#32 실측 218ms
  수준). 세 겹이 겹쳐 대형 이미지에서 체감 딜레이가 됨.
- **문제1 방향 확정 — 캐싱(스레딩 아님)**: 리더의 "캐싱만으로 충분한지 먼저
  판단" 요청에 "예"로 답함 — 계산 자체를 없애는 게 비동기로 미루는 것보다
  근본적이고(YAGNI), 타겟 클래스/threshold는 일반 워크플로우에서 자주 안 바뀌어
  캐시 적중률이 높을 것으로 판단. `(target_cid, min_confidence, min_pixel_size)`
  키의 이미지경로별 캐시(`_target_cache`)로 `refilter`+`compute_blob_labels`
  스킵, `_recompute_zones()`의 중복 `zones_from_circles` 호출은 "남는 비용"으로
  명시하고 이번 라운드 범위 밖(YAGNI, 1차 효과 실측 후 필요하면 2차로 추가
  가능하다고만 기록) — 과설계 방지.
- **문제2(배치 응답없음) 근본원인 재확인**: `_ZoneBatchWorker`는 BUG-030
  수정으로 이미 CUDA 전용이나, `image_inferred` 시그널을 받는 **메인 스레드**
  슬롯 `_on_batch_image_inferred()`가 이미지 1장당 cv2 존·블랍 후처리(GH#32
  실측 기준 수백ms~1초+)를 동기로 수행 — `QProgressDialog.setValue()`의
  `processEvents()`는 이미지 "사이"에서만 펌핑 기회를 주고 이미지 "안"의
  블로킹 구간 자체는 못 없앤다는 걸 코드로 확인.
- **문제2 스레딩 안전성 판단 — QA.md BUG-030 전문 직접 재확인**: 격리된 트리거는
  정확히 "CUDA와 cv2가 **같은 스레드** 안에서 연이어 실행"이고, "CUDA 호출
  스레드와 cv2 호출 스레드가 서로 다른가"는 트리거와 무관함을 BUG-030 "근본
  원인" 칸 원문으로 확정 — 현재 구조(워커=CUDA, 메인=cv2)가 이미 "다른 두
  스레드" 조합이라는 점에서 이 가설이 실증돼 있음도 지목. 따라서 cv2 후처리를
  메인 스레드가 아닌 **또 다른 전용 QThread**(CUDA를 전혀 호출하지 않는)로
  옮기는 것은 BUG-030 트리거 조건을 만들지 않는다고 판단 — 스파이크 불필요
  (라이브러리 선택 문제가 아니라 기존에 이미 실측으로 확정된 트리거 조건의
  적용 범위를 코드로 재확인하는 문제).
- **문제2 방향 확정 — 스레딩**(캐싱 아님, `QTimer.singleShot` 양보 방식도
  기각): 이미지 1장의 cv2 계산 자체가 이미 단일 블로킹 단위(300ms~1초+)라
  이벤트루프에 양보만 해서는 그 구간 내부를 비울 수 없음 — 실제로 다른
  스레드로 옮겨야 GH#32 기존 수용 기준("GUI 무응답 구간 200ms 이내")을 지킬 수
  있다고 판단. producer-consumer 큐 기반 신규 `_ZoneBatchPostWorker(QThread)`
  설계(CUDA 워커가 raw 결과를 큐에 넣고, cv2 전용 워커가 순서대로 꺼내 후처리+
  사이드카 저장, 완료 판정은 더 늦게 끝나는 cv2 워커의 `finished` 기준) — 취소는
  두 워커 모두에 `requestInterruption` 연결, 순서 보존(FIFO 큐, 단일 소비자
  스레드)까지 설계에 명시.
- 두 수정 모두 같은 파일(`app/tabs/zone_analysis_tab.py`)이지만 서로 다른 함수
  영역 — 진짜 동시 코드 작성은 병합 충돌 위험이 있어 **순차 진행 권장**(리뷰/
  승인까지는 병렬 가능)으로 라운드 분할(R-PERF-1 캐싱 먼저 → R-PERF-2 스레딩).
  R-PERF-1을 먼저 두는 이유는 더 작고 안전해서(순수 추가, 캐시 미스 시 기존
  동작과 100% 동일).
- 검증 시나리오 20개(R-PERF-1 9개 + R-PERF-2 11개) 구체화 — 사용자가 "여러
  테스트를 마친 다음 불편사항이 없도록" 요청한 것을 반영해 소량/대량 이미지,
  대/소 해상도, 배치 3모드 전부, 이미지 재선택 반복(캐시 적중/미스 양쪽), 취소
  버튼 타이밍 2종(CUDA 중/cv2 큐 처리 중), **BUG-030 재발 여부 최우선 재확인**
  (기존 재현 스크립트 재사용 제안), 사이드카 순서/내용 바이트 비교, 큐 깊이/RSS
  메모리 관찰까지 나열.
- 스펙 문서 신설: [docs/specs/zone-batch-and-selection-responsiveness-2026-10-07.md](../specs/zone-batch-and-selection-responsiveness-2026-10-07.md).
- `docs/roadmap.md` "존(Zone) 분석 탭" 절에 신규 하위 절(R-PERF-1/R-PERF-2
  체크박스, 실행 순서, 검증 체크리스트 요약) 추가.
- `docs/decisions-needed.md` 갱신 없음 — 결정 대기 항목 없음(둘 다 코드 근거로
  방향을 확정할 수 있었음).
- 코드는 건드리지 않음. Write/Edit는 스펙 신설 1건 + `roadmap.md`/본 로그
  갱신에만 사용. 작업 워크트리 동일(`D:\segmentation model-zone-analysis-tab`,
  `feature/zone-analysis-tab`).

### 상태
완료 — 다음: 리더가 구현 에이전트에 R-PERF-1(선택 딜레이 캐싱)부터 위임 →
검증(캐시 적중/미스 왕복 확인) → R-PERF-2(배치 2-워커 분리) 위임 → 검증(스펙
"검증 시나리오 체크리스트" 20개, 특히 BUG-030 재발 여부 실 CUDA 환경에서
최우선 재확인 — 사소한 버그 수정이 아니라 스레딩 구조 변경이므로 실행
확인만이 아니라 골든패스 수준 검증 필요).

---

## 2026-10-26 — "R 분석(R Analysis)" 신규 탭 스펙 문서화

### 배경
기존 존 분석 탭과 나란히 쓸 신규 탭 요청. 핵심 차이는 여러 이미지를 하나의
"셀(cell)" 단위로 묶어 셀 단위로 합/불 판정을 낸다는 점 — "셀"은 코드베이스에
전혀 없던 새 데이터 모델이다(존 분석 탭은 이미지 1장 = 분석 1건 단위). 이번
위임 시점에는 이미 리더가 Plan 서브에이전트로 상세 구현 계획을 세우고 사용자와
디자인 목업(Artifact)을 4차례 반복해 레이아웃까지 확정한 뒤였다 — 이번 작업은
설계 옵션을 비교·검토하는 것이 아니라 그 확정된 결과를 스펙 문서로 기록하는
것이었다.

### 한 일
- 기존 [docs/specs/zone-analysis-tab-2026-08-25.md](../specs/zone-analysis-tab-2026-08-25.md)의
  섹션 구성(배경/확정된 요구사항/UI 레이아웃/데이터 모델/파일 목록)과 서술
  스타일을 그대로 따라 신규 스펙 문서 작성:
  [docs/specs/r-analysis-tab-2026-10-26.md](../specs/r-analysis-tab-2026-10-26.md).
- 확정된 요구사항 9건(측정방식=임계값+findContours/셀 그룹핑(폴더 일괄+개별
  수동 추가)/전역 ROI+이미지별 override/threshold 150ms debounce 프리뷰/분모
  단일 숫자/셀당 1회 R 계산+합·불 판정(핵심 로직)/브러시 보정 복사 포팅/결과
  화면 구성/실행범위 3단계) 그대로 기록.
- 코드 근거 확인(건드리지 않고 조사만): `app/core/zone_metrics.py`에
  `disk_mask()`/`apply_manual_strokes()`가 실재함을 grep으로 확인해 재사용
  대상으로 명시, `app/core/zone_state_store.py`의 `save_state()`(atomic-write
  패턴), `app/widgets/overlay_viewer.py`의 `OverlayViewer` 클래스 실재를
  확인해 `RRoiCanvas` 상속 대상으로 명시. `app/core/i18n.py`에서 기존 탭 키가
  `tab.zone_analysis`="상/하부 분석"(2026-10-01 재설계로 "존 분석"에서
  개명됨)임을 확인했으나, 사용자 task brief의 "존 분석(Zone Analysis)" 호칭은
  같은 탭을 가리키는 것이 명백해 본문 배경 설명에만 괄호로 병기하고 스펙
  내용 자체는 수정하지 않음(사용자가 준 문구를 임의로 바꾸지 않음).
- UI 레이아웃(Artifact v4, https://claude.ai/artifact/BfMMsfues4EAt3xF64y1er
  기준 상단 스텝 배너 + 좌(셀목록+이미지목록+설정요약카드)/중(뷰어+편집+실행
  클러스터+썸네일스트립)/우(전체요약+선택셀결과+Excel) 3분할 레이아웃),
  데이터 모델(단일 세션 JSON, 셀→이미지[] 구조, `sum_area`/`R_cell`/
  `pass_fail`은 저장하지 않고 로드 시 항상 재계산), 파일 목록(신규 core 2개/
  widgets 5개/tab 1개 + 기존 파일 변경 2개)을 모두 task brief 그대로 문서에
  반영 — 기획 에이전트가 새로 결정한 내용은 없음(이미 확정된 스펙의 기록).
- 스파이크 필요 여부: 없음 — 라이브러리/아키텍처 선택지 비교가 필요한 지점이
  없었음(기존 관례 재사용뿐).
- `docs/decisions-needed.md` 갱신 없음 — 이번 작업에서 새로 발견된 사용자
  결정 대기 항목 없음(모든 요구사항이 이미 확정된 상태로 위임됨).
- `docs/roadmap.md` 갱신은 이번 세션 범위 밖(task brief가 스펙 문서 작성만
  요청) — 리더가 구현 착수 시 "R 분석(R Analysis) 탭" 신규 절로 추가할 것.
- 코드는 건드리지 않음. Write는 스펙 신설 1건 + 본 로그 갱신에만 사용.

### 상태
완료 — 다음: 리더가 구현 에이전트에 스펙 문서 기준으로 착수 위임(파일 목록의
라운드 분할은 스펙에 없으므로 리더가 판단해 구현 전 라운드를 나눌 수 있음 —
데이터 모델(`r_cell_store.py`)이 가장 먼저 필요한 선행 의존성). `docs/roadmap.md`
에 신규 절 추가는 구현 착수 시점에 리더가 수행.

---

## 2026-10-28 — Zone/R 분석 탭 i18n(en) 전면 적용 — 키/번역 확정 + i18n.py 직접 반영

### 배경
Zone 분석·R 분석 탭 11개 파일(`zone_analysis_tab.py`/`zone_canvas.py`/
`zone_recipe_dialog.py`/`zone_batch_result_dialog.py`/`zone_step_indicator.py`/
`r_analysis_tab.py`/`r_cell_panel.py`/`r_settings_panel.py`/`r_roi_canvas.py`/
`r_batch_result_dialog.py`/`r_step_indicator.py`)가 탭 제목만 번역돼 있고 탭
내부 UI는 하드코딩 한국어 상태. 이번 라운드는 리더 지시대로 "기획이 번역 키와
영문 문구를 전부 확정해 i18n.py에 직접 반영하고, 구현 에이전트 2명(Zone팀/R팀)은
i18n.py를 건드리지 않고 각자 담당 파일에서 `t()` 호출로 치환만 하는" 구조로
진행 — 신규 키를 두 구현 에이전트가 동시에 `i18n.py`에 쓰면 충돌하므로 기획이
전부 선작업.

### 한 일
- 11개 파일을 전부 읽고 하드코딩 한국어 문자열을 조사. **핵심 발견**: 사전 조사가
  추정한 "총 568개" 대부분이 실제로는 QLabel/QPushButton 등 UI 코드가 아니라
  개발자 주석·docstring이었음(특히 `zone_canvas.py`는 UI 문자열 7개뿐, 실 사용자
  노출 문자열이 전혀 없는 `r_roi_canvas.py`는 0개) — 주석은 번역 대상이 아니므로
  제외하고, 실제 QLabel/QPushButton/QMessageBox/QInputDialog/QFileDialog/
  setToolTip/setPlaceholderText/addAction/addItem 등 사용자 노출 문자열만 추출.
- `app/core/i18n.py` 기존 ko/en 전체를 먼저 읽어 용어집(glossary) 구축 —
  확인/취소/닫기/저장/적용/삭제/폴더 선택/이미지 없음/체크포인트 없음/모델
  없음/브러시 크기 등 기존 확정 영문을 추출. 신규 Zone/R 키 작성 시 이 용어집
  기준으로 영문을 통일(예: "화면 이동" 툴팁은 zone/r 양쪽 다 "Pan view"로,
  "실행 취소 (Ctrl+Z)"는 세 파일(zone_recipe/zone/r) 모두 "Undo (Ctrl+Z)" 계열로
  통일). 기존 main 번역 자체의 불일치 1건("선택"이 맥락별로 Select/Choose로
  혼용)을 발견했으나 이번 라운드 범위(main 코드 수정 금지) 밖이라 고치지 않고
  스펙 문서에 "기존 번역 불일치 발견 — main 수정 필요(보류)" 절로만 기록.
- **신규 키 242개**(ko/en 각 242, 총 484 엔트리) 확정 — 섹션별: `zone.*` 111,
  `zone_canvas.*` 7, `zone_recipe.*` 24, `zone_batch.*` 19, `zone_step.*` 7,
  `r.*` 36, `r_cell.*` 11, `r_settings.*` 8, `r_batch.*` 14, `r_step.*` 5.
  동일/유사 의미의 기존 공용 키(`common.cancel`/`common.close`/`common.save`/
  `ui.delete`/`browser.add_folder_dialog_title`/`browser.no_images_title`/
  `infer.no_image_title`/`infer.no_ckpt_title`/`infer.no_model_title`/
  `tool.brush_size`)는 새로 만들지 않고 재사용하도록 매핑표에 명시.
- `app/core/i18n.py`를 **직접 수정**(ko/en 양쪽에 섹션 주석과 함께 추가) —
  Edit 2회로 ko 딕셔너리 끝(`labeling.copy_filename` 뒤)과 en 딕셔너리 끝
  (`labeling.copy_filename` 뒤, "Missing shortcut keys" 섹션 앞)에 각각 삽입.
  삽입 후 `Grep`으로 ko/en 양쪽 섹션별 키 개수를 전수 대조해 1:1 정합 확인
  완료(불일치 0건) — 실행은 못 하므로(기획 역할, Bash 도구도 없음) 코드 리뷰로만
  검증, 괄호/쉼표/따옴표 균형도 전체 파일 재독해 확인.
- 플레이스홀더가 있는 키(`{n}`/`{name}`/`{label}` 등)는 전부 스펙 문서 매핑표에
  정확한 변수명을 명시해 구현 에이전트가 `.format()` 인자명을 추측하지 않게 함.
  `zone.eta_minutes`/`zone.eta_seconds`처럼 호출부 2곳 중 한 곳만 선행 `\n`이
  붙는 경우도 "키 값에는 `\n`을 넣지 않고 호출부가 붙인다"는 규칙을 명시.
- 스펙 문서 신설: [docs/specs/zone-r-analysis-i18n-2026-10-28.md](../specs/zone-r-analysis-i18n-2026-10-28.md)
  — 용어집 표, 기존 번역 불일치 발견(보류), Zone팀/R팀 각 파일별 "원문→교체
  키→플레이스홀더" 매핑표, 공통 주의사항(모듈 레벨 상수는 함수 내부로 이동
  필요 등) 전체 포함.
- `docs/decisions-needed.md` 갱신 없음 — 이번 라운드는 전부 기계적 치환
  매핑이라 사용자 결정 필요 지점 없음.
- `docs/roadmap.md` 갱신은 이번 세션 범위 밖(에디션 브랜치 `roadmap.md`는
  zone 전용이라 별도 세션/리더가 구현 완료 후 갱신 권장).

### 상태
완료 — 다음: 리더가 Zone팀/R팀 구현 에이전트 2명을 **병렬** 투입(파일 겹침
없음 확인됨 — `i18n.py`는 둘 다 건드리지 않으므로 충돌 없음). 각자 스펙 문서의
매핑표대로 하드코딩 문자열을 `t()` 호출로 치환만 하면 되고, 신규 번역 작성은
불필요. 구현 완료 후 검증 에이전트가 `python main.py`로 ko/en 전환해 Zone/R
탭 전체(툴팁 포함) 한국어 잔존·KeyError 없는지 + 스펙 문서 "용어집" 기준 용어
일관성(예: 모든 "Pan" 툴팁이 "Pan view"로 통일)을 재검토할 것.

## 2026-11-12 — R/Zone 분석 탭 성능 개선 새 구조 설계 (시작)

- 입력: `docs/specs/perf-2026-11-11-r-codemap.md`(P-R1~15), `docs/specs/perf-2026-11-11-zone-codemap.md`(P-Z1~14).
- 산출물: `docs/specs/perf-2026-11-11-design.md` (절 단위로 저장하며 작성).
- 상태: 진행중

## 2026-11-12 — R/Zone 분석 탭 성능 개선 새 구조 설계 (완료)

- 설계 항목 15개(D1~D15): 공용 편집 재생 bbox 국소화(D1), 안 읽히는 지우개 상태 삭제(D2),
  Zone 최종 마스크 캐시(편집 리비전 키, D3)·오버레이 레이어/블렌드 분리 캐시(D4)·전환 중
  합성 1회(D5)·블랍 조회 캐시(D6)·refilter min/max bbox(D7)·존 캐시(D15)·배치 헤더만 읽기(D14),
  R Indexed8 오버레이(D8)·전환 재생 1회(D9)·썸네일 축소 디코드+캐시(D10)·분모/스펙 변경 시
  재검출 생략(D11)·세션 열기 디바운스 정지(D12), `count_nonzero`(D13).
- 보류 12건(3.2절, 매칭률 분모 제외): P-R9/10/12/13, P-Z8/12/13, refilter 오버레이 생략 등.
- 목표 수치 26개 조작 × 2 크기(4절), 구현 매칭률·목표 달성률 양식(7절), 설계 검토 절(8절, 빈 칸).
- `docs/decisions-needed.md`에 비차단 1건 추가(D4·D7의 main 공유 파일 `inference_engine.py` 반영 범위).
- `docs/roadmap.md`: 설계 단계라 상태 변경 없음(구현·검증 후 리더가 갱신).
- 상태: 완료 — 다음: 설계 검토 → 구현(5절 단계 0~8) → 매칭률 기록 → 검증.

## 2026-11-12 — 설계 검토: R·Zone 성능 개선 설계(D1~D15) (진행중)
- 독립 검토자로 `docs/specs/perf-2026-11-11-design.md`를 HEAD `b67c317` 코드와 대조 시작(결과 동일성·캐시 무효화·스레드·목표 수치·범위·매칭률 양식).
- 실험 스크립트는 스크래치 `perf_review/`(커밋 안 함).

## 2026-11-12 — 설계 검토: R·Zone 성능 개선 설계(D1~D15) (완료)
- 지적 17건(필수 5 / 권장 6 / 참고 6), 8절 표에 기록하고 필수·권장은 본문(1.2·2·3·4·5·7절)에 반영. D 항목 추가·삭제·취소 없음(15개 유지).
- 핵심 수정: D1 스탬프별 bbox 직접 대입(합집합 방식은 긴 획에서 5배 느림 실측), D4 레이어 키에 클래스 색 + 캐시 QImage 재대입 + 기존 테스트 2건 패치 대상 교체, D6 캐시를 `zone_blob_stats` 호출 단위로(원 없을 때 "미분류" 동작 보존), D2와 함께 `bench_r_tab.py` hook 1줄, D8 `set_mask_opacity` 무변경.
- 목표 조정: R `cell_switch_to_50img` 중앙값(재방문 ≤100/150)·max(첫 방문 ≤1200/1800) 분리(52→54행), Zone `image_switch_list_warm` e0 ≤330/450, `conf_threshold_change` ≤600/850, 회귀 감시 "+20% 또는 +1.0 ms".
- 사용자 결정 필요 새 사항 없음. 상태: 완료 — 다음: 구현(5절 단계 0~8).
완료 — 다음: 리더가 두 요청을 구현 에이전트에 위임(서로 다른 파일이라 병렬 가능).
요청1은 `app/core/project.py` 프로퍼티 1줄 + `project_start_dialog.py` 1줄 삭제로
매우 저위험, 요청2는 `image_browser.py`/`inference_image_list.py` 각각 소규모 diff로
저위험 — 둘 다 "사소한 버그 수정/UX 디테일" 수준이라 실행 확인 수준 검증으로 충분,
골든패스 수준 검증은 불필요하다고 판단(단, 리더 재량).

## 2026-11-28 — Continual training(이어서 학습: Resume / Fine-tune) 스펙

### 한 일
- `trainer.py`, `training_tab.py`, `config_form.py`, `inference_engine.py`, `dataset.py`, `i18n.py`, `SECURITY.md`,
  `release.ini` 읽고 설계. 스펙: [docs/specs/continual-training-2026-11-28.md](../specs/continual-training-2026-11-28.md).
- 핵심 발견: (1) 체크포인트 config 에 optimizer/epochs 없음, 무시드 셔플+인덱스 기반 분할이라 이미지 추가 시
  인덱스도 변동 → val 은 **파일명**으로 저장해야 함. (2) `if history` 가 BUG-026/stop 분기에 쓰여 history seed 시 회귀 →
  `run_epochs_done` 분리 필수. (3) optimizer/scheduler `load_state_dict` 가 UI 의 lr/스케쥴러 값을 덮어씀 → Resume 은
  체크포인트 state 우선, LR 변경은 Fine-tune. (4) OneCycle 은 총 스텝 고정이라 지평 초과 차단 필요. (5) 추론 엔진의
  `strict=False` 는 재사용 금지(strict 로드가 안전장치). (6) `weights_only` 정책이 문서/코드에 없음 → `weights_only=False`
  금지를 SECURITY.md 에 1줄 추가 권고. 신규 포맷 키는 전부 optional(하위 호환).
- 로직은 Qt 무의존 `app/core/continual.py` 로 분리해 `trainer.py` diff 최소화(속도 최적화 라운드와 충돌 완화).
- `docs/roadmap.md`에 "Continual training" 절 추가, `docs/decisions-needed.md` 에 D1~D3 등록(권고안 포함).
- 스파이크 불필요(기술 선택지 실측 필요 없음). 디자이너 경량 목업 1건 필요(배치·경고 위계·큐 배지). 코드 무수정.

### 상태
완료 — 다음: 리더가 D1~D3 확인(권고안 진행 가능) → Step A + 디자이너 병렬 → 속도 라운드 머지 후 Step B → Step C →
검증(골든 패스). 버전 MINOR(1.14.0 예상).
