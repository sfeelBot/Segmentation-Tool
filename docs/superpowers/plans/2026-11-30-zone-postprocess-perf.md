# zone 후처리 편집 성능 개선 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 20MP 이미지에서 zone 탭의 브러시/지우개/블랍 삭제/Undo/threshold 변경/이미지 전환 지연을 줄인다(결과 픽셀은 그대로).

**Architecture:** 편집 시 20MP `class_map` 복사·재색칠을 2048px 축소 도메인 연산으로 바꾸고, 획 재생을 증분·소형 LRU로 줄이며, `refilter`·이미지 전환의 중복 디코딩/합성을 제거한다. 저장 형식·UI·스레드 모델은 불변.

**Tech Stack:** Python 3.11+ (실행 환경 3.14: `py -3.14`), PyQt6, numpy, OpenCV, Pillow, pytest (`QT_QPA_PLATFORM=offscreen`).

**Spec:** `docs/superpowers/specs/2026-11-30-zone-postprocess-perf-design.md`

## Global Constraints

작업 폴더·브랜치: `D:\segmentation model-zone-perf`, `perf/zone-postprocess-20261130` (base `origin/feature/zone-analysis-tab`). 이 워크트리에서만 작업한다. main 브랜치·`D:\segmentation model-zone-analysis-tab` 워크트리는 건드리지 않는다.

**스펙 제약**
- 화면 오버레이·존 비율·블랍 통계·엑셀 값은 변경 전과 1픽셀도 달라지면 안 된다(브러시 보정은 검출 결과와 시각적으로 동일).
- 비목표: `.zone.json` 사이드카·체크포인트·엑셀 형식 변경, `class_map` dtype 변경, 새 의존성, UI 흐름·단축키 변경, 스레드/비동기 도입, `zone_blob_stats` 변경.
- 이전 성능 작업의 캐시(`_layer_cache`/`_overlay_cache`/`_orig_small_cache`/`_masks_cache`)와 BUG-040 `_suppress_recompute` 의미를 보존한다.
- 기존 전체 테스트 통과. 기존 알려진 실패 `tests/test_zone_step_indicator.py::test_steps_complete_in_order_as_ckpt_image_circles_are_set`(테스트 간 `a.zone.json` 오염)는 범위 밖이므로 고치지 않고 "기존 실패"로만 보고한다. 테스트가 남긴 `a.zone.json`은 실행 후 삭제한다.
- 테스트 실행: PowerShell에서 `$env:QT_QPA_PLATFORM='offscreen'; py -3.14 -m pytest <대상> -q -p no:cacheprovider`.

**프로젝트 공통 규칙 (모든 서브에이전트)**
1. 사용자에게 직접 묻지 않는다. 필요한 질문은 리더에게 돌려준다.
2. 다른 에이전트를 실행하지 않는다. 셸에서 `claude`나 `codex`를 실행하는 것도 금지한다.
3. 작업 지시의 목표, 범위, 완료 기준을 따른다. 하나라도 없으면 작업하지 않고 블로커로 보고한다. 범위 밖의 문제는 고치지 않고 보고한다.
4. 기존 미커밋 변경을 되돌리거나, 지우거나, stash하거나, 커밋에 넣지 않는다. 커밋할 때는 파일 이름을 지정하고 `git add -A`, `git add .`, `git commit -a`는 쓰지 않는다. 고칠 파일에 다른 작업의 변경이 섞여 있으면 블로커로 보고한다.
5. `data/`와 `projects/`의 사용자 데이터를 지우거나 덮어쓰지 않는다.
6. 실행하지 않은 것을 확인했다고 쓰지 않는다. 확인하지 못한 것은 이유와 함께 적는다.
7. 보고 형식: 상태(완료/실패/블로커)와 결과, 바뀐 파일과 커밋, 완료 기준별 근거, 실행한 명령과 결과, 확인하지 못한 것과 위험, 리더에게 할 질문. (SDD 에이전트는 SDD 보고 형식을 따른다.)

**코딩 규칙**
- Python 3.11+, 타입 힌트 필수. 클래스 `PascalCase`, 함수·변수 `snake_case`.
- QWidget 서브클래스는 `_build_ui()`에 UI 구성 집중. 비즈니스 로직은 `app/core/`에 Qt 의존성 없이 작성.
- QThread Worker는 `run()` 안에서만 실행, 결과는 `Signal`로만 전달. 외부 상태 변경은 Qt 시그널·슬롯을 통해서만(스레드 안전).
- UI 예외는 `QMessageBox.critical()`, `core/` 모듈은 예외를 그대로 raise, 학습 중 예외는 `TrainerWorker.training_error`.
- 파일 저장 경로 규칙: 어노테이션 `data/annotations/{image_stem}.json`, 체크포인트 `data/checkpoints/epoch_{n:04d}.pt`, 사용자 모델 `data/user_models/model_{timestamp}.py`.
- 커밋 메시지 형식 `feat:/fix:/perf:/docs:/refactor:` + 본문 끝에 아래 두 줄:
  `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>` / `Claude-Session: https://claude.ai/code/session_018sw9Ubv9tbhtmcW8iwzcZw`
- push는 하지 않는다(사용자 확인 필요, 리더가 처리).

## Review Focus

- 이미지가 2048px 이하라 축소가 없는 경우: 오버레이가 변경 전과 동일 (Task 1 테스트)
- 가로·세로 비율이 다르고 나누어떨어지지 않는 크기(예: 5472x3648 대신 1001x777 등 축소 대상): NEAREST 샘플 격자가 일치해야 함 (Task 1)
- 획이 0개/Undo로 전부 취소된 상태, Undo 직후 같은 획 재적용: 증분 캐시가 stale 결과를 내면 안 됨 (Task 2)
- 블랍 삭제(`removed_points`)가 섞인 상태에서 획 추가/Undo: 증분 파생 조건 밖이면 전체 경로로 폴백 (Task 2)
- 오버레이 숨김(F키)·불투명도 변경·타겟 클래스 전환 직후 보이는 오버레이가 이전과 동일 (Task 1, 3)
- 배치/추론 탭 등 `refilter`의 다른 호출부가 여전히 오버레이 이미지를 받음 (Task 3)
- 사이드카가 있는 이미지/없는 이미지 전환 시 복원 순서(BUG-040 억제, `set_blob_data` 이후 `set_state`) 불변 (Task 4)

---

### Task 1: 오버레이 보정을 축소 도메인에서 수행

**Files:**
- Modify: `app/core/inference_engine.py` (`_colorize_layer`, 633행 부근)
- Modify: `app/tabs/zone_analysis_tab.py` (`_reblend_overlay` 1262-1307행, `__init__`의 캐시 필드 270-280행)
- Test: `tests/test_zone_overlay_downscale_perf_2026_11_30.py` (신규)

**Interfaces:**
- Produces (모두 `app/core/inference_engine.py`):
  - `downscale_class_map(class_map: np.ndarray) -> np.ndarray` — 현재 `_colorize_layer`의 축소 로직을 그대로 추출. `max(h,w) <= _MAX_OVERLAY_DIM`이면 입력을 그대로 반환, 아니면 PIL NEAREST로 `int64` 축소 사본.
  - `downscale_mask(mask: np.ndarray, shape: tuple[int, int]) -> np.ndarray` — bool 마스크를 `shape=(h, w)`로 PIL NEAREST 축소(같은 샘플 격자). `shape == mask.shape`이면 입력 그대로.
  - `colorize_work_map(class_map_work: np.ndarray, cls_map: dict[int, ClassDef]) -> tuple[np.ndarray, np.ndarray]` — `(color_img, foreground)`. `_colorize_layer`는 이 둘을 호출하도록 리팩터링(반환 시그니처·동작 불변).
- Consumes: 없음.

- [ ] **Step 1: 동등성 테스트 작성** — 레거시 경로(`corrected = class_map.copy(); corrected[corrected==t]=0; corrected[final]=t; _colorize_layer(corrected, cls_map)`)와 신규 경로(`downscale_class_map` → 사본 → `downscale_mask(final, small.shape)`로 같은 보정 → `colorize_work_map`)의 `color_img`·`fg`가 `np.array_equal`임을 검증. 파라미터: (a) 100x80(축소 없음), (b) 3001x2003(축소, 나누어떨어지지 않음), (c) 5472x3648. 클래스 id {0,1,2,3}과 타겟 id 2, `final_mask`는 임의 블랍+타겟 외 영역 포함. 추가 테스트 `test_downscale_mask_matches_class_map_grid`: 타겟 id 마스크를 `downscale_mask`한 것이 `downscale_class_map(class_map) == target`과 같다.
- [ ] **Step 2: 실패 확인** — `py -3.14 -m pytest tests/test_zone_overlay_downscale_perf_2026_11_30.py -q` → 함수 미정의로 FAIL.
- [ ] **Step 3: 엔진 함수 3개 구현** 및 `_colorize_layer` 리팩터링(위 Interfaces). `class_map.astype(np.uint8)` 래핑 동작을 바꾸지 않는다.
- [ ] **Step 4: 통과 확인** + `tests/test_inference_engine*.py`(있는 것 전부) 및 `tests/test_zone_brush_overlay_sync_2026_10_28.py` 통과.
- [ ] **Step 5: 탭 적용** — `_reblend_overlay`의 `has_edit` 경로를 신규 경로로 교체: `self._small_class_map_cache: tuple[int, np.ndarray, np.ndarray] | None`(`id(class_map)`, class_map 참조, 축소본)를 추가해 이미지/결과가 바뀔 때만 `downscale_class_map` 호출. 보정은 축소본 사본에서 수행 후 `colorize_work_map`로 `color_img`/`fg`를 만들고 `self._layer_cache`에는 기존과 같은 `(layer_key, class_map, color_img, fg, (w, h))` 형식으로 저장(`(w,h)` = 축소본 shape 기준). `has_edit`가 False인 경로와 캐시 키(`layer_key`/`full_key`) 의미는 불변.
- [ ] **Step 6: 탭 레벨 동등성 테스트 추가** — 같은 파일에 `test_reblend_overlay_matches_legacy`: 합성 20x20가 아닌 3001x2003 `InferenceResult`와 임시 PNG로 `ZoneAnalysisTab`을 구성해(`tests/test_zone_perf_cache_2026_10_30.py`의 `_fake_result` 패턴 참고) 브러시 획 1개 커밋 후 `tab._last_result.overlay_image`가 레거시 계산(위 레거시 경로 + `engine._blend`)과 픽셀 동일, 불투명도 변경 후에도 동일.
- [ ] **Step 7: 관련 테스트 통과 후 커밋** — `perf: zone 오버레이 보정을 축소 도메인에서 수행(20MP class_map 복사 제거)`.

### Task 2: 편집 마스크 소형 LRU + 증분 획 적용

**Files:**
- Modify: `app/widgets/zone_canvas.py` (getter 추가, 363행 `removed_blob_ids` 근처)
- Modify: `app/tabs/zone_analysis_tab.py` (`_ai_and_final_masks` 1348-1369행, `_masks_cache` 필드 272행)
- Test: `tests/test_zone_masks_incremental_perf_2026_11_30.py` (신규)

**Interfaces:**
- Produces (`ZoneCanvas`): `manual_strokes(self) -> list[tuple[bool, list[tuple[float, float, float]]]]`와 `removed_points(self) -> list[tuple[int, int, int]]` — 각각 내부 리스트의 **얕은 복사**(스트로크 원소 객체의 id는 보존).
- Consumes: `zone_metrics.apply_manual_strokes(mask, strokes)`, `ZoneCanvas.edited_masks(mask)`, `ZoneCanvas.removed_blob_ids()`.

- [ ] **Step 1: 테스트 작성**
  - `test_incremental_equals_full_replay`: 합성 타겟 마스크(예: 600x500)에 획을 1~12개 순차 커밋할 때마다 `tab._ai_and_final_masks()`의 `final`이 `zone_metrics.apply_edits(...)` 전체 재계산 결과와 `np.array_equal`.
  - `test_undo_returns_previous_result`: 획 5개 후 Undo 3회 각각이 해당 시점 전체 재계산과 같고, 같은 획 재적용 후도 같다.
  - `test_blob_delete_then_stroke_falls_back`: `removed_points`가 있는 상태에서 획 추가/Undo 결과가 전체 재계산과 같다.
  - `test_incremental_skips_replay`: `unittest.mock.patch`로 `zone_metrics.apply_manual_strokes` 호출 시 넘겨진 `manual_strokes` 길이를 기록 → 획 N번째 추가 시 전체(N)가 아니라 새 획 1개 분량만 재생되는 호출이 있음(증분 경로 사용 증명).
- [ ] **Step 2: 실패 확인** — 증분 검증 테스트가 FAIL(getter 미정의/전체 재생).
- [ ] **Step 3: `ZoneCanvas.manual_strokes()`, `removed_points()` 구현.**
- [ ] **Step 4: `_ai_and_final_masks` 개편** — `self._masks_cache`를 최대 4항목 LRU(`OrderedDict`)로 바꾼다. 키는 `(id(class_map), target_class_id, frozenset(removed_blob_ids), tuple(removed_points), tuple(id(s) for s in manual_strokes))`이며 값은 `(class_map 참조, ai_mask, final_mask, strokes 리스트 참조)`(참조 보관으로 id 재사용 방지). 미스 시 같은 `(class_map, target, removed ids, removed_points)`를 갖고 stroke-id 튜플이 현재의 **엄격한 접두**인 항목이 있으면 `ai_mask`를 재사용하고 `final = apply_manual_strokes(prev_final, 새 획들)`로 파생, 없으면 기존 `edited_masks` 전체 경로. 반환 마스크는 기존처럼 `setflags(write=False)`. `_mask_key()`와 다른 캐시(`_labels_cache` 등)는 건드리지 않는다.
- [ ] **Step 5: 통과 확인** + `tests/test_zone_*` 전체(기존 실패 제외) 통과.
- [ ] **Step 6: 커밋** — `perf: zone 편집 마스크 LRU·증분 획 적용(Undo/누적 획 재생 제거)`.

### Task 3: `refilter`의 오버레이 합성·디코딩 생략 옵션

**Files:**
- Modify: `app/core/inference_engine.py` (`refilter` 254-297행)
- Modify: `app/tabs/zone_analysis_tab.py` (`_on_target_changed` 1200행 `engine.refilter` 호출)
- Test: `tests/test_zone_refilter_no_overlay_2026_11_30.py` (신규)

**Interfaces:**
- Produces: `refilter(raw_class_map, confidence_map, image_path_or_pil, min_confidence, min_pixel_size, opacity, classes=None, *, build_overlay: bool = True) -> InferenceResult`. `build_overlay=False`면 이미지를 열지도 `_colorize_and_blend`를 호출하지도 않고 `overlay_image`는 `QImage()`(null)로 채운다. 기본값 True면 동작 완전 불변(추론 탭·배치 호출부 무변경).
- Consumes: Task 1 변경과 무관(독립).

- [ ] **Step 1: 테스트 작성** — (a) `build_overlay=True` 결과 `overlay_image`가 변경 전과 동일(작은 PNG), (b) `build_overlay=False`일 때 `Image.open`과 `_colorize_and_blend`가 호출되지 않음(`patch`로 호출 횟수 0), `class_map`/`blobs`/`class_stats`는 (a)와 동일, (c) 탭: 임시 PNG + 가짜 `raw_class_map`/`confidence_map`으로 `_on_target_changed()` 후 `tab._last_result.overlay_image`가 null이 아니고 `_overlay_visible=True`에서 캔버스에 올라간 pixmap이 변경 전 경로(`refilter` 오버레이 + reblend)와 동일 크기·픽셀.
- [ ] **Step 2: 실패 확인.**
- [ ] **Step 3: `refilter` 구현** (위 시그니처). `_on_target_changed`는 `build_overlay=False`로 호출. 이후 `_show_overlay_state()`/`_reblend_overlay()`가 `overlay_image`를 채우는지, `_suppress_recompute` 중(이미지 전환) 이후에도 최종적으로 채워지는지 코드로 확인하고, 채워지지 않는 경로(타겟 없음 등)가 있으면 그 경로에서만 `build_overlay=True`로 호출하도록 분기한다.
- [ ] **Step 4: 통과 확인** + `tests/test_zone_*`, 추론 탭 관련 테스트 통과. `overlay_image`를 직접 읽는 곳(`zone_analysis_tab.py` 1257, 1757행 등)이 null을 만나지 않음을 확인.
- [ ] **Step 5: 커밋** — `perf: zone threshold 변경 시 refilter의 20MP 재디코딩·중복 합성 제거`.

### Task 4: 이미지 전환 디코딩 1회로 축소

**Files:**
- Modify: `app/tabs/zone_analysis_tab.py` (`_on_list_image_selected` 807-872행, `_resized_original` 1310-1318행)
- Test: `tests/test_zone_image_switch_decode_perf_2026_11_30.py` (신규)

**Interfaces:**
- Consumes: `engine.downscale_class_map`가 정한 오버레이 크기 규칙(Task 1). 크기 계산은 `max(h,w) > _MAX_OVERLAY_DIM`일 때 `scale = _MAX_OVERLAY_DIM / max(h,w)`, `w' = max(1, round(w*scale))`, `h'` 동일 — 이 규칙을 새 순수 함수 `overlay_size(shape: tuple[int, int]) -> tuple[int, int]`(`app/core/inference_engine.py`, 반환 `(w, h)`)로 추출하고 `downscale_class_map`/`_colorize_layer`도 이를 사용한다.

- [ ] **Step 1: 테스트 작성** — 결과(`InferenceResult`)가 이미 있는 이미지로 처음 전환(프리뷰 캐시·`_orig_small_cache` 미스)할 때 `PIL.Image.open` 호출 횟수가 **1회** 이하(`patch`로 카운트; 변경 전은 2회 이상), 전환 후 `_resized_original(path, size)` 결과가 변경 전 구현(`Image.open().convert("RGB").resize(size, BILINEAR)`)과 `np.array_equal`. `overlay_size` 단위 테스트(2048 이하/초과/비정방형).
- [ ] **Step 2: 실패 확인.**
- [ ] **Step 3: 구현** — 프리뷰 미스 분기에서 이미 디코딩한 `rgb_im`으로 `_orig_small_cache`도 채운다: 결과가 있으면 `overlay_size(result.class_map.shape)` 크기로 BILINEAR 리사이즈(썸네일이 아니라 **원본 `rgb_im`**에서 리사이즈해 픽셀 동일성 유지; `thumbnail`은 in-place 변형이므로 리사이즈를 먼저 한다). 결과가 없는 이미지는 기존 동작(캐시 채우지 않음). `_resized_original`은 캐시 적중 시 그대로 반환.
- [ ] **Step 4: 통과 확인** + `tests/test_zone_perf_cache_2026_10_30.py`, `tests/test_zone_state_persistence.py`, `tests/test_zone_reinfer_resets_edits_bug065.py` 통과(BUG-040 복원 순서 불변).
- [ ] **Step 5: 커밋** — `perf: zone 이미지 전환 시 20MP 디코딩 중복 제거`.

### Task 5: 재측정·문서·버전

**Files:**
- Create (scratchpad, 커밋 안 함): `C:\Users\Feel\AppData\Local\Temp\claude\40ef3acf4413c6be\d434feac-6468-448c-9d52-a46ce52e2270\scratchpad\zone-perf\bench_after.py` — 같은 폴더 `bench.py`의 사본으로 6행 `sys.path.insert(0, ...)`만 `D:\segmentation model-zone-perf`로 변경.
- Modify: `release.ini`, `docs/CHANGELOG.md`, `docs/roadmap.md`(해당 항목 있으면), `QA.md`(verifier가 처리하므로 건드리지 않음)
- Test: 기존 전체 테스트

- [ ] **Step 1: 재측정** — 기준선과 같은 조건으로 `bench_after.py 200` 실행(같은 폴더에서 `C:/Users/Feel/AppData/Local/Python/bin/python.exe bench_after.py 200`, `QT_QPA_PLATFORM=offscreen`, `SEG_DATA_DIR`는 scratchpad의 `data`). 결과를 `out200_after.txt`로 저장.
- [ ] **Step 2: 전후 표 작성** — 설계 문서 표의 6개 항목(브러시 커밋, 블랍 삭제, Undo, threshold, 이미지 전환 콜드/적중) 기준선 vs 신규를 `docs/superpowers/specs/2026-11-30-zone-postprocess-perf-design.md` 끝에 "결과" 절로 추가. 목표 미달 항목은 수치와 원인 추정을 적고 임의로 추가 최적화(예: `zone_blob_stats`)하지 말고 보고한다.
- [ ] **Step 3: 전체 테스트** — `py -3.14 -m pytest tests -q -p no:cacheprovider` → 기존 실패 1개 외 전부 통과. 오염 파일 `a.zone.json` 삭제.
- [ ] **Step 4: 버전 점검** — 성능 개선은 호환 변경이므로 `release.ini`의 `version`을 `1.19.1` → `1.19.2`(PATCH)로, `docs/CHANGELOG.md`에 `zone-v1.19.2` 항목(요청·구현 요약, 전후 수치) 추가. `py -3.14 scripts/generate_version_info.py` 실행해 installer/EXE 메타데이터 검증이 통과하는지 확인하고 출력 요약을 보고한다(생성물이 추적 파일이면 diff 확인 후 필요한 것만 커밋).
- [ ] **Step 5: 커밋** — `docs: zone-v1.19.2 성능 개선 결과·버전` (파일명 지정 add).
