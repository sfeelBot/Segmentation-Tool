# zone 후처리 편집 성능 개선 2차 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 1차(zone-v1.19.2) 이후 남은 20MP 지연(편집 확정·Undo·threshold·웜 전환)을 더 줄인다(결과 픽셀·값은 그대로).

**Architecture:** `set_state` 이중 recompute 제거, `zone_blob_stats` bbox 크롭, 색칠 룩업 테이블, `_orig_small_cache` 3칸 LRU, threshold 변경 시 블랍 표 캐시로 재계산 범위를 줄인다. 저장 형식·UI·스레드 모델은 불변.

**Tech Stack:** Python 3.11+ (실행 환경 3.14: `py -3.14`), PyQt6, numpy, OpenCV, Pillow, pytest (`QT_QPA_PLATFORM=offscreen`).

**Spec:** `docs/superpowers/specs/2026-11-30-zone-postprocess-perf-round2-design.md` (1차 설계 `…-perf-design.md` 참고)

## Global Constraints

작업 폴더·브랜치: `D:\segmentation model-zone-perf`, `perf/zone-postprocess-2-20261130` (base `perf/zone-postprocess-20261130`). 이 워크트리에서만 작업한다. main 브랜치·`D:\segmentation model-zone-analysis-tab` 워크트리는 건드리지 않는다.

**스펙 제약**
- 화면 오버레이·존 비율·블랍 통계·엑셀 값은 변경 전과 1픽셀도 달라지면 안 된다(브러시 보정은 검출 결과와 시각적으로 동일).
- 비목표: `.zone.json` 사이드카·체크포인트·엑셀 형식 변경, `class_map` dtype 변경, 새 의존성, UI 흐름·단축키 변경, 스레드/비동기 도입, 해상도를 낮춘 근사 계산, 메모리 예산/캐시 퇴출 정책. 합격 기준: 1차 대비 모든 측정 항목이 같거나 빠름 + 결과 동일(절대 목표 수치 없음).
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

- 빈 마스크(블랍 0개)·마스크가 이미지 가장자리에 닿는 경우: bbox 크롭이 경계에서 어긋나지 않아야 함 (Task 2)
- 블랍이 여러 개이고 일부는 원 밖("미분류")·일부는 존 경계에 걸린 경우: 존 배정·id·ai_score 동일 (Task 2)
- 클래스 id가 255를 넘거나 음수 같은 비정상 값이 class_map에 있는 경우: LUT 경로가 틀린 색을 내지 않고 폴백 (Task 3)
- Undo/이미지 전환/사이드카 복원에서 recompute가 1번만 돌아도 존 목록·하이라이트·오버레이·Undo 버튼 상태가 이전과 동일 (Task 1)
- A↔B↔C 이미지 순환 전환 후 `_orig_small_cache`가 다른 이미지의 픽셀을 돌려주지 않음 (Task 4)
- threshold를 올렸다 내렸다 해도, 다중 클래스 입력에서도 `blobs`·`class_map`이 기존 구현과 동일하고 confidence 맵/raw 맵이 교체되면 캐시가 무효화됨 (Task 5)

---

### Task 1: `set_state()` 이중 `_recompute_zones` 제거

**Files:**
- Modify: `app/widgets/zone_canvas.py` (`set_state` 415행 부근, `undo` 이후), 필요 시 `app/tabs/zone_analysis_tab.py`의 시그널 연결(`circles_changed`/`circles_committed` 근처 712-735행)
- Test: `tests/test_zone_set_state_single_recompute_2026_11_30.py` (신규)

**Interfaces:**
- Produces: 동작 계약 — `canvas.set_state(state)` 와 `canvas.undo()` 한 번에 탭의 `_recompute_zones`는 **정확히 1번** 실행된다. 공개 시그니처·시그널 이름은 바꾸지 않는다.

- [ ] **Step 1: 실패 테스트 작성** — `ZoneAnalysisTab`(임시 PNG + 가짜 `InferenceResult`, `tests/test_zone_perf_cache_2026_10_30.py` 패턴)에서 `_recompute_zones`를 `wraps`로 감싼 `unittest.mock.patch.object`로 호출 횟수를 센다: (a) 획 1개 커밋 후 `canvas.undo()` → 1회, (b) `canvas.set_state(state)` → 1회, (c) 이미지 A→B 전환(사이드카 복원 포함, `_suppress_recompute` 억제 구간 제외 최종) → 1회. 같은 시나리오에서 존 목록 행 텍스트·`highlighted_zone()`·`_last_result.overlay_image` 바이트·Undo 버튼 enabled 상태가 변경 전과 동일함을 고정 기대값 또는 레거시 호출 순서 재현으로 단언.
- [ ] **Step 2: 실패 확인** — 현재 2회라 FAIL.
- [ ] **Step 3: 구현** — 두 시그널 중 `_recompute_zones`에 이르는 경로를 한 번으로. 원 목록 갱신(`_refresh_circle_list`)·배치 버튼·저장 타이머·Undo 버튼 갱신 연결은 그대로 둔다. 방식(한 시그널 연결 제거 vs 같은 입력 중복 호출 판정)은 구현자 판단이되 BUG-018/019/040 주석의 의도(하이라이트 복원, `_suppress_recompute`)를 지킨다.
- [ ] **Step 4: 통과 확인** + `tests/test_zone_*` 전체(기존 실패 제외) 통과.
- [ ] **Step 5: 커밋** — `perf: zone set_state 이중 recompute 제거(Undo·이미지 전환)`.

### Task 2: `zone_blob_stats` bbox 크롭 + float64 전체 변환 제거

**Files:**
- Modify: `app/core/zone_metrics.py` (`zone_blob_stats` 234-291행, `compute_blob_labels` 202행 부근)
- Test: `tests/test_zone_blob_stats_crop_2026_11_30.py` (신규)

**Interfaces:**
- Produces: `zone_blob_stats(zones, ai_mask, final_mask, confidence_map) -> list[ZoneBlobStat]` 시그니처·반환(블랍 id 순서, 좌표, `ai_score`, `zone_name`)은 **불변**. 내부만 최적화.

- [ ] **Step 1: 동등성·회귀 테스트 작성** — 현재 구현을 테스트 파일 안에 `_legacy_zone_blob_stats`로 복사해 신규와 `==` 비교: (a) 빈 마스크, (b) 블랍 여러 개(일부 원 밖 "미분류", 일부 존 경계), (c) 이미지 가장자리에 닿는 블랍, (d) `ai_mask`가 `final_mask`와 일부만 겹치는 경우(수동 그리기 블랍 `ai_score=None`), (e) 1200x900 및 3001x2003 해상도, 무작위 시드 여러 개. 결과 리스트가 모든 필드까지 동일해야 한다. 추가로 `test_no_full_confidence_float64`: `confidence_map` 전체 크기 배열에 대한 `astype(np.float64)`가 호출되지 않음을 단언(레거시는 호출하므로 구현 전 FAIL).
- [ ] **Step 2: 실패 확인** — `test_no_full_confidence_float64`가 FAIL.
- [ ] **Step 3: 구현** — `final_mask | ai_mask`의 bbox로 잘라 `compute_blob_labels`와 bincount를 수행하고, 좌표(centroid, bbox_x/bbox_y)에 오프셋을 더해 원 좌표계로 복원한다. 라벨 번호는 크롭 안에서도 래스터 순서가 같아 동일해야 한다. `confidence_map`은 `ai_mask` 픽셀만 선택한 뒤 float64로 변환한다. 마스크가 비어 있으면 빈 리스트.
- [ ] **Step 4: 통과 확인** + `tests/test_zone_*` 통과.
- [ ] **Step 5: 커밋** — `perf: zone_blob_stats bbox 크롭·float64 전체 변환 제거`.

### Task 3: `colorize_work_map` 룩업 테이블화

**Files:**
- Modify: `app/core/inference_engine.py` (`colorize_work_map`, 674행 부근)
- Test: `tests/test_zone_overlay_downscale_perf_2026_11_30.py` (1차 테스트 파일에 추가)

**Interfaces:**
- Produces: `colorize_work_map(class_map_work: np.ndarray, cls_map: dict[int, ClassDef]) -> tuple[np.ndarray, np.ndarray]` 시그니처·반환 불변.

- [ ] **Step 1: 테스트 작성** — 레거시(클래스별 `==` 마스크 색칠) 복사본과 신규가 `color_img`·`foreground` 모두 `np.array_equal`: (a) 값이 0~255인 맵 + `cls_map` 일부 클래스만 존재, (b) 맵에 `cls_map`에 없는 id가 섞인 경우(검정 유지), (c) 음수·255 초과 값이 있는 int64 맵(폴백 경로), (d) `cls_map`이 빈 dict. 추가로 (a)에서 LUT 경로가 사용되고 (c)에서 폴백이 사용됨을 `mock`/내부 플래그 없이 확인할 수 있는 방법(예: 클래스별 `==` 비교 횟수를 세는 `np.ndarray.__eq__` 대신 결과 동일성 + 실행 시간 상한은 쓰지 말 것)으로 검증하고, 경로 분기를 직접 단언하기 어려우면 (a)(c) 동등성만 필수로 한다.
- [ ] **Step 2: 실패 확인** — 신규 구현 전 (a)~(d)가 레거시와 같아 통과할 수 있으므로, 이 작업은 동등성 테스트가 구현 전후 모두 통과해야 한다. RED 증거 대신 "구현 전 통과, 구현 후에도 통과 + 20MP 크기 속도 측정(전후 ms)"을 보고서에 기록한다.
- [ ] **Step 3: 구현** — `class_map_work`가 정수 dtype이고 최솟값≥0·최댓값≤255이면 `(256,3) uint8` LUT를 만들어 `lut[class_map_work]` 한 번으로 색칠(`cls_map`에 없는 id는 검정), 아니면 기존 반복 경로로 폴백. foreground는 기존과 같이 `class_map_work != 0`.
- [ ] **Step 4: 통과 확인** + `tests/test_zone_*`, 추론 엔진 관련 테스트 통과.
- [ ] **Step 5: 커밋** — `perf: zone 색칠 레이어 룩업 테이블화`.

### Task 4: `_orig_small_cache` 3칸 LRU + 웜 전환 경로 확인

**Files:**
- Modify: `app/tabs/zone_analysis_tab.py` (`_orig_small_cache` 필드 278행 부근, `_resized_original` 1329행 부근, `_on_list_image_selected`의 1차 eager fill 833-841행 부근)
- Test: `tests/test_zone_image_switch_decode_perf_2026_11_30.py` (추가)

**Interfaces:**
- Produces: `_resized_original(path: Path, size: tuple[int, int]) -> np.ndarray` 시그니처·반환(읽기 전용 uint8 배열) 불변. 캐시는 키 `(path, size)` → 배열의 `OrderedDict`, 최대 3칸(상수 `_ORIG_SMALL_CACHE_MAX = 3`).

- [ ] **Step 1: 테스트 작성** — (a) 이미지 A,B,C를 `A→B→A→B→C→A` 순서로 전환할 때 `PIL.Image.open` 호출이 첫 방문당 1회뿐이고 재방문(캐시 3칸 안)에서는 0회, 4번째 이미지로 칸을 넘기면 가장 오래된 항목만 사라짐, (b) 서로 다른 이미지에 대해 `_resized_original`이 다른 이미지의 픽셀을 돌려주지 않음, 배열 `flags.writeable == False`, (c) 웜 전환(결과·`_target_cache` 적중) 시 `engine.refilter` 호출 횟수를 `patch`로 세어 보고한다(0이면 통과, 0이 아니면 원인을 구현 보고서에 적고 `_target_cache` 키 불일치 때문이면 고친다).
- [ ] **Step 2: 실패 확인.**
- [ ] **Step 3: 구현** — `_orig_small_cache`를 `OrderedDict[tuple[Path, tuple[int, int]], np.ndarray]`로, 접근 시 `move_to_end`, 초과 시 가장 오래된 항목 제거. 1차의 eager fill도 같은 자료구조에 넣는다. 이 캐시를 읽는 다른 곳(`grep _orig_small_cache`)을 모두 갱신.
- [ ] **Step 4: 통과 확인** + `tests/test_zone_*` 통과.
- [ ] **Step 5: 커밋** — `perf: zone 축소 원본 캐시 3칸 LRU`.

### Task 5: threshold 변경 시 블랍 표 캐시

**Files:**
- Modify: `app/core/inference_engine.py` (`_compute_blobs_and_filter` 525행 부근, `refilter` 254행)
- Test: `tests/test_zone_blob_table_cache_2026_11_30.py` (신규)

**Interfaces:**
- Produces: `_compute_blobs_and_filter(class_map, confidence_map, classes, min_confidence, min_pixel_size) -> tuple[np.ndarray, list[BlobStat]]` 시그니처·반환 **불변**. 내부에 모듈 레벨 1칸 캐시(키: 두 배열 객체의 `is` 동일성, 값은 두 배열의 강한 참조 + 클래스별 `(labels, stats, centroids, mean_per_label)` 표)를 둔다. 두 객체 중 하나라도 다르면 새로 계산.

- [ ] **Step 1: 동등성 테스트 작성** — 현재 구현을 `_legacy_compute_blobs_and_filter`로 테스트에 복사해 신규와 비교(반환 `class_map` `np.array_equal`, `blobs` 전체 필드 동일): (a) 다중 클래스(2~3개) 합성 맵 600x500, (b) `min_confidence`를 0.0→0.9→0.3→0.0으로 바꿔 같은 배열 객체로 연속 호출, (c) `min_pixel_size` 변화, (d) 블랍이 전혀 없는 클래스·빈 맵, (e) 배열 객체를 교체(같은 값, 새 객체)하면 재계산되고 결과 동일, (f) 호출자가 넘긴 `class_map`을 mutate하지 않음, (g) 같은 객체를 호출 사이에 in-place 수정하는 사용은 지원하지 않음을 모듈 주석으로 명시하고, zone 탭·추론 탭이 결과 배열을 in-place 수정하지 않음을 `grep`으로 확인해 보고서에 적는다.
- [ ] **Step 2: 실패 확인** — `cv2.connectedComponentsWithStats` 호출 횟수를 세는 `test_second_call_skips_connected_components`(같은 배열로 threshold만 바꾼 두 번째 호출에서 0회)가 먼저 FAIL.
- [ ] **Step 3: 구현** — 표 계산(클래스별 CC·`bincount` 평균 신뢰도, 존재 클래스 탐색은 `np.bincount`로 가능하면 사용하되 음수/큰 값이면 `np.unique` 폴백)과 threshold 판정(거부 라벨 결정 → 필터된 `class_map` 생성, `BlobStat` 생성, blob_id 부여 순서)을 분리한다. 필터된 맵은 기존처럼 reject가 있을 때만 복사한다.
- [ ] **Step 4: 통과 확인** + `tests/test_zone_*`, 추론 엔진·추론 탭 관련 테스트 통과(`refilter` 다른 호출부 불변).
- [ ] **Step 5: 커밋** — `perf: threshold 변경 시 블랍 표 캐시로 연결요소 재계산 제거`.

### Task 6: 재측정·문서·버전

**Files:**
- Create (scratchpad, 커밋 안 함): `C:\Users\Feel\AppData\Local\Temp\claude\40ef3acf4413c6be\d434feac-6468-448c-9d52-a46ce52e2270\scratchpad\zone-perf\bench_after2.py` — 같은 폴더 `bench_after.py`의 사본(`sys.path`는 `D:\segmentation model-zone-perf` 그대로, 2차에서 바뀐 캐시 필드 초기화 코드만 수정).
- Modify: `release.ini`, `docs/CHANGELOG.md`, `docs/superpowers/specs/2026-11-30-zone-postprocess-perf-round2-design.md`(끝에 "결과" 절)

- [ ] **Step 1: 재측정** — 1차 결과(`out200_after.txt`)와 같은 조건으로 `bench_after2.py 200`을 `C:/Users/Feel/AppData/Local/Python/bin/python.exe`로 실행(`QT_QPA_PLATFORM=offscreen`, `SEG_DATA_DIR`는 그 폴더의 `data`, cwd는 그 폴더) → `out200_after2.txt`.
- [ ] **Step 2: 전후 표** — 설계 문서 "결과" 절에 1차 후(`out200_after.txt`)와 2차 후를 비교(브러시 한 획 확정, 지우개, 블랍 삭제, Undo, threshold, 전환 콜드/웜). 합격 기준(모든 항목이 1차보다 같거나 빠름)을 항목별로 판정하고, 악화 항목은 원인 추정과 함께 보고(임의 추가 최적화 금지).
- [ ] **Step 3: 전체 테스트** — `py -3.14 -m pytest tests -q -p no:cacheprovider` → 기존 알려진 실패 1개 외 통과. 루트의 `a.zone.json` 삭제.
- [ ] **Step 4: 버전** — `release.ini` `version`을 `1.19.3`(PATCH)으로, `docs/CHANGELOG.md`에 `zone-v1.19.3` 항목 추가(1차 `zone-v1.19.2` 형식 따름, 전후 수치 포함). `py -3.14 scripts/generate_version_info.py` 성공 확인.
- [ ] **Step 5: 커밋** — `docs: zone-v1.19.3 성능 2차 결과·버전`(파일명 지정 add).
