# 라벨링 탭 20MP 편집 성능 개선 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 20MP 이미지·라벨 최대 100개에서 라벨링 탭의 폴리곤 닫기·브러시 획 확정·저장 지연을 줄이고 Undo 메모리를 해소한다(저장 파일·화면 결과는 그대로).

**Architecture:** 마스크 배열을 읽기 전용 불변으로 취급하는 copy-on-write로 Undo 스냅샷 복사를 없애고, RLE 인코딩을 마스크의 0이 아닌 행 범위만 처리하며 변경 안 된 마스크의 인코딩을 캐시하고, 오버레이 빌드의 반복 비용(클래스 파일 읽기·마스크 bbox)을 캐시한다. 어노테이션 JSON 형식·UI·스레드 모델은 불변.

**Tech Stack:** Python 3.11+ (실행 환경 3.14: `py -3.14`), PyQt6, numpy, OpenCV, pytest (`QT_QPA_PLATFORM=offscreen`).

**Spec:** `docs/superpowers/specs/2026-12-01-labeling-perf-design.md`

## Global Constraints

작업 폴더·브랜치: `D:\segmentation model-label-perf`, `perf/label-speed-20261201` (base `origin/main` 5ce76cb). 이 워크트리에서만 작업한다. `D:\segmentation model`(다른 세션의 미커밋 변경이 있음)과 다른 워크트리(`segmentation model-zone-*`, `-speed`, `-merge`, `-r-save` 등)는 건드리지 않는다. 학습 쪽 파일(`app/core/dataset.py`, `trainer.py`, `project.py`, `image_cache.py`)은 다른 세션이 수정 중이므로 건드리지 않는다.

**스펙 제약**
- 저장되는 어노테이션 JSON(`data/annotations/{stem}.json`, RLE 문자열 포함)은 같은 입력에서 변경 전과 바이트 단위로 동일해야 한다. Undo/Redo·화면 결과도 변경 전과 동일.
- 비목표: JSON 형식·저장 호환성 변경, 마스크를 bbox 크롭+오프셋으로 저장하는 구조 변경, 새 의존성, UI 흐름·단축키 변경, 스레드/비동기 *도입*(기존 저장·오버레이 스레드는 유지), 이미지 전환 프리페치, zone 에디션 코드 변경.
- 불변식(이 변경의 핵심 계약): 스냅샷(Undo 스택)·저장·인코딩 캐시에 쓰인 마스크 배열은 `setflags(write=False)`로 잠근다. 기존 마스크를 제자리 수정해야 하는 곳은 먼저 `_own_mask()`로 쓰기 가능한 복사본을 받아 `ann.mask`를 교체한다. 잠긴 배열에 대한 제자리 쓰기가 남아 있으면 `ValueError`로 시끄럽게 실패해야 한다(조용한 Undo 오염 금지).
- 합격 기준: 이전 대비 악화 항목 없음 + 결과 동일. 참고 목표(미달이면 수치 보고): 라벨 100개 폴리곤 닫기 ≤ 20ms, 브러시 한 획 ≤ 60ms, 저장 ≤ 1초.
- 기존 전체 테스트 통과. 이 저장소에서 알려진 기존 실패가 있으면 실행 전 `git stash`하지 않고 기준선(수정 전 같은 명령 결과)과 비교해 보고한다.
- 테스트 실행: PowerShell에서 `$env:QT_QPA_PLATFORM='offscreen'; py -3.14 -m pytest <대상> -q -p no:cacheprovider`. 테스트가 저장소 루트에 파일을 남기지 않도록 `tmp_path`를 쓴다.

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

- 마스크를 제자리 수정하는 모든 경로(지우개 `_apply_eraser`, 영역 지우기 `_flood_erase`, 겹침 해소 `_resolve_overlap_and_merge`, 그 외 grep으로 찾은 곳)에서 Undo가 수정 전 상태를 정확히 복원하고, 수정 전에 스냅샷이 오염되지 않음 (Task 1)
- Undo 스냅샷 생성이 MemoryError 등으로 건너뛰어진 편집(스냅샷 없음)에서도 편집이 정상 동작하고 잠금 규칙 위반으로 예외가 나지 않음 (Task 1)
- 이미지 전환 LRU 캐시(`_image_cache`, `_prev_undo_stack`)가 보관한 어노테이션/스냅샷이 마스크를 공유할 때 전환·복귀 후 어노테이션이 변경 전과 같고 Undo가 동작함 (Task 1)
- 마스크가 비어 있거나 1픽셀이거나 이미지 행 끝에서 다음 행 시작으로 이어지는 run이 있는 경우 새 `rle_encode`가 기존과 문자열 동일 (Task 2)
- 저장과 동시에 편집(백그라운드 저장 스레드가 읽는 마스크를 메인 스레드가 수정)해도 저장 파일이 일관되고 예외가 없음 (Task 2)
- 오버레이 빌드 캐시가 클래스 색상 변경·마스크 교체 직후 오래된 값을 쓰지 않음 (Task 3)

---

### Task 1: Undo 스냅샷 copy-on-write + 마스크 잠금 불변식

**Files:**
- Modify: `app/widgets/annotation_canvas.py` (`_snapshot_annotations` ~1546행, `_push_undo` ~1566행, `_annotations_mask_bytes` ~2034행, 제자리 쓰기 지점 `_apply_eraser` ~1084행·`_flood_erase` ~1186행·`_resolve_overlap_and_merge` ~1263행 및 grep으로 확인되는 나머지)
- Test: `tests/test_canvas_undo_cow_2026_12_01.py` (신규)

**Interfaces:**
- Produces:
  - `AnnotationCanvas._own_mask(self, ann: AnnotationItem) -> np.ndarray` — `ann.mask`가 쓰기 불가면 `.copy()`로 교체해 쓰기 가능한 배열을 `ann.mask`에 넣고 반환, 이미 쓰기 가능하면 그대로 반환. `ann.mask is None`이면 `ValueError`.
  - `_snapshot_annotations(self) -> list[AnnotationItem]` — 시그니처·반환 불변. `brush_mask`의 `mask`는 복사하지 않고 같은 배열을 공유하며 `setflags(write=False)`로 잠근다(스냅샷 항목과 현재 항목이 같은 배열을 가리킴). polygon `points`는 지금처럼 독립 리스트.
  - `_unique_mask_bytes(snapshots: list[list[AnnotationItem]]) -> int` (모듈 레벨) — 여러 스냅샷이 공유하는 배열을 `id(mask)` 기준 한 번만 센 총 바이트. `_push_undo`의 바이트 예산 판정이 이것을 쓴다(기존 `_annotations_mask_bytes`는 다른 호출부가 없으면 제거 가능).

- [ ] **Step 1: 기준 구현 보존 + 동등성 테스트 작성** — 테스트 파일에 현재 `_snapshot_annotations`(복사 방식)를 `_legacy_snapshot`으로 복사해 기준으로 삼는다. 작은 이미지(예: 400x300)와 라벨 여러 개로 `AnnotationCanvas`(`QT_QPA_PLATFORM=offscreen`, `tests/test_fill_enclosed.py`·`tests/test_canvas_zoom_pan.py`의 구성 패턴 참고)를 만든 뒤 편집 시퀀스를 코드로 수행: 브러시 획, 폴리곤 닫기, 지우개 획(마스크 일부 삭제), flood erase, 같은 클래스 병합·겹침 해소, 선택 이동, 붙여넣기, 클래스 변경, 삭제. 매 편집 직후 `canvas._undo_stack`에 쌓인 스냅샷 각각이, 편집 직전에 `_legacy_snapshot`으로 따로 찍어 둔 기준과 항목별(`annotation_id`, `class_id`, `type`, `order`, `points`, `mask` 바이트, `width`, `height`)로 일치함을 단언. 그리고 `canvas.undo()`를 스택이 빌 때까지 호출하며 매 단계 `canvas._annotations`가 해당 기준과 일치함을 단언.
- [ ] **Step 2: 불변식 테스트 추가** — (a) `_snapshot_annotations()` 직후 `brush_mask`의 `mask`가 현재 `_annotations`의 같은 배열(`is`)이고 `flags.writeable == False`, (b) 스냅샷 후 편집(지우개)이 스냅샷의 마스크 바이트를 바꾸지 않음, (c) 잠긴 마스크에 대한 직접 제자리 쓰기(`ann.mask[0,0] = 1`)가 `ValueError`, (d) `_own_mask`가 잠긴 배열이면 새 배열을 돌려주고 `ann.mask`가 교체되며 원래 배열은 그대로, 쓰기 가능하면 같은 배열, (e) `_unique_mask_bytes`가 공유 배열을 한 번만 센다, (f) 스냅샷 생성을 `MemoryError`로 실패시켜(`monkeypatch`) 건너뛴 편집에서도 예외 없이 편집이 적용됨, (g) 겹침이 없는 마스크는 편집(다른 곳에 새 브러시 획·지우개)에서 복사되지 않음(`ann.mask is` 이전 배열) — 헛복사 방지.
- [ ] **Step 3: 실패 확인** — `_own_mask`·`_unique_mask_bytes` 미정의 및 복사 방식 때문에 FAIL. 기준 동등성 테스트는 구현 전에는 통과해야 한다(리팩터링 동등성).
- [ ] **Step 4: 구현** — 위 Interfaces대로 구현. 제자리 쓰기 지점은 `grep -n "mask\[.*\].*=\|\.mask *|=\|\.mask *&=\|sub\[.*\] *=" app/widgets/annotation_canvas.py`로 **전수 확인**하고(`_apply_eraser`·`_flood_erase`·`_resolve_overlap_and_merge`의 `sub[new_bool] = 0`가 알려진 지점), 각 지점은 실제로 바뀌는 경우(겹침/교차가 있음)에만 `_own_mask(ann)`를 호출해 얻은 배열에 쓴다. `_resolve_overlap_and_merge`는 지금 모든 brush 어노테이션에 `sub[new_bool]=0`을 하므로, `(sub & new_bool).any()`로 겹침이 있을 때만 `_own_mask` 후 쓰게 한다(결과는 동일). 병합(`new_mask |= a.mask`)은 새 배열(`.copy()`) 위에서만 일어나는지 확인. 위 grep 결과 외의 쓰기 지점을 발견하면 보고서에 목록으로 적는다.
- [ ] **Step 5: 통과 확인** — 신규 테스트 + 기존 `tests/` 전체 통과. 변경 전과 같은 명령의 기준선 결과와 비교해 보고.
- [ ] **Step 6: 측정** — `scratchpad\main-perf\bench.py`의 사본(`bench_after.py`, `sys.path`만 `D:\segmentation model-label-perf`로 변경)을 라벨 0/10/50/100으로 실행해 `_push_undo`·폴리곤 닫기·브러시 한 획의 전후(기준선은 설계 문서 표)와 RSS를 보고서에 기록. 설계 표의 단위·조건과 같게 맞춘다.
- [ ] **Step 7: 커밋** — `perf: 라벨링 Undo 스냅샷 copy-on-write(마스크 잠금 불변식)`.

### Task 2: 저장 경로 — 행 범위 RLE 인코딩 + 인코딩 캐시

**Files:**
- Modify: `app/core/annotation_store.py` (`rle_encode` 256행 부근, `save` 133행 부근), `app/widgets/annotation_canvas.py` (`_do_save` ~1602행)
- Test: `tests/test_annotation_rle_rows_2026_12_01.py` (신규)

**Interfaces:**
- Produces: `rle_encode(mask: np.ndarray) -> str` 시그니처·반환(문자열) **불변** — 같은 마스크에 대해 기존 구현과 완전히 같은 문자열. 내부에서 마스크의 0이 아닌 행 범위만 평탄화·인코딩하고 시작 인덱스에 `row0 * width`를 더한다. 읽기 전용(잠금) 마스크 배열에 한해 `id(mask)` 키 + 배열 강한 참조의 소형 LRU 캐시(최대 64개 항목)로 인코딩 결과를 재사용한다. 쓰기 가능한 마스크는 캐시하지 않는다.
- `_do_save`: 백그라운드 스레드에 넘기는 `anns_snap`의 `brush_mask` 마스크를 메인 스레드에서 `setflags(write=False)`로 잠근 뒤 넘긴다(Task 1의 `_own_mask` 규칙이 이후 편집을 보호).

- [ ] **Step 1: 동등성 테스트 작성** — 현재 `rle_encode`를 테스트 안에 `_legacy_rle_encode`로 복사해 새 구현과 문자열 `==` 비교: (a) 빈 마스크(`""`), (b) 1픽셀, (c) 마지막 행 끝 픽셀과 다음 행 첫 픽셀이 이어지는 run(행 경계를 넘는 run), (d) 첫 행/마지막 행에 걸친 마스크, (e) 이미지 전체가 1, (f) 무작위 blob·산발 점 마스크(여러 시드), (g) 비연속 뷰·bool/uint8/int64 dtype(기존이 허용하는 입력), (h) 폭이 1인 마스크, (i) 5472x3648 크기 무작위 blob(시간 측정용 포함). 추가로 `store.save`→`store.load` 왕복이 변경 전과 같은 마스크를 복원하고, 같은 어노테이션 입력으로 `save`가 쓴 JSON 파일 바이트가 레거시 `rle_encode`를 쓴 경우와 같음(레거시 함수를 monkeypatch로 끼워 비교).
- [ ] **Step 2: 캐시 테스트** — 잠긴 마스크로 `rle_encode`를 두 번 호출하면 두 번째는 인코딩 연산을 하지 않는다(내부 인코딩 함수 호출 횟수를 `monkeypatch`로 센다), 쓰기 가능한 마스크는 호출마다 재계산(캐시 안 함), 마스크를 `_own_mask`로 교체한 새 배열은 캐시 미스, 캐시가 64개를 넘으면 가장 오래된 항목만 제거.
- [ ] **Step 3: 실패 확인** — 캐시 테스트와 행 범위 구현 관련 테스트가 FAIL(동등성 테스트는 구현 전 통과).
- [ ] **Step 4: 구현** — 위 Interfaces대로. 행 범위 계산은 `mask.any(axis=1)`로 하고 그 결과의 첫/마지막 `True` 행을 쓴다. `(flat != 0)`·`int8` diff·`np.where` 알고리즘과 BUG-002(부호 없는 정수 언더플로) 주석은 유지. 캐시는 `threading.Lock`으로 보호(저장 스레드와 메인 스레드가 접근).
- [ ] **Step 5: 통과 확인** — 신규 테스트 + 기존 `tests/` 전체 통과.
- [ ] **Step 6: 측정** — Task 1과 같은 방식으로 `store.save`(라벨 10/50/100, 변경 없는 재저장 포함)와 `rle_encode` 마스크 1개의 전후 시간을 보고서에 기록.
- [ ] **Step 7: 커밋** — `perf: 라벨링 저장 RLE 행 범위 인코딩·인코딩 캐시`.

### Task 3: 오버레이 빌드 반복 비용 캐시 (계측 확인 후 적용)

**Files:**
- Modify: `app/widgets/annotation_canvas.py` (`_OverlayWorker.run` 57행 부근, `_start_overlay_worker` ~1671행, `_mask_bbox` ~2016행), `app/core/annotation_store.py`(`load_classes` 50행 부근, 필요 시)
- Test: `tests/test_canvas_overlay_cache_2026_12_01.py` (신규)

**Interfaces:**
- Produces: 동작 계약 — 오버레이 이미지(`QImage`)는 변경 전과 픽셀 동일. `load_classes()`는 클래스 파일(`classes.json`)의 mtime이 같으면 파싱을 재사용하고 저장(`save_classes`) 시 무효화한다. `_mask_bbox`는 잠긴 마스크 배열에 대해서만 `id(mask)` 키 + 강한 참조의 소형 캐시(최대 128개)를 쓴다.

- [ ] **Step 1: 측정 먼저** — 라벨 100개에서 `_OverlayWorker.run()` 시간의 구성(클래스 로드, `_mask_bbox`, `cv2.resize`, `_draw_mask_on_painter`)을 프로파일해 어느 부분이 지배적인지 보고서에 적는다. `load_classes`+`_mask_bbox` 합이 전체의 20% 미만이면 이 작업의 구현을 하지 않고(코드 변경 없음) 이유와 수치를 보고하고 종료한다.
- [ ] **Step 2: 동등성 테스트 작성** — 라벨(brush+polygon, 선택 상태 포함) 여러 개로 `_OverlayWorker.run()`을 직접 호출해 변경 전 구현(복사본)과 `QImage` 바이트 동일, 클래스 색 변경(`save_classes`) 직후 오버레이가 새 색을 반영, 마스크 교체(`_own_mask`) 직후 bbox가 새 마스크 기준.
- [ ] **Step 3: 실패 확인 + 구현** — 캐시 호출 횟수 테스트(`load_classes` 파싱 횟수, `cv2.boundingRect` 호출 횟수)가 먼저 FAIL, 이후 구현.
- [ ] **Step 4: 통과 확인** + 기존 `tests/` 전체 통과.
- [ ] **Step 5: 측정·커밋** — 전후 시간을 보고서에 기록. `perf: 라벨링 오버레이 클래스·bbox 캐시`.

### Task 4: 재측정·문서·버전

**Files:**
- Create (scratchpad, 커밋 안 함): `C:\Users\Feel\AppData\Local\Temp\claude\40ef3acf4413c6be\d434feac-6468-448c-9d52-a46ce52e2270\scratchpad\main-perf\bench_after_final.py` (`bench.py` 사본, `sys.path`는 `D:\segmentation model-label-perf`)
- Modify: `release.ini`, `docs/CHANGELOG.md`, `docs/superpowers/specs/2026-12-01-labeling-perf-design.md`(끝에 "결과" 절)

- [ ] **Step 1: 재측정** — 설계 문서 기준선과 같은 조건(합성 20MP JPEG 3장, 라벨 0/10/50/100)으로 `bench_after_final.py`를 `py -3.14`로 실행(`QT_QPA_PLATFORM=offscreen`, `SEG_DATA_DIR`는 scratchpad의 `main-perf\run\data`, cwd는 그 `run` 폴더) → 결과 JSON을 scratchpad에 저장. RSS(스냅샷 직후·피크)도 기록.
- [ ] **Step 2: 전후 표** — 설계 문서 끝에 "결과" 절을 추가해 기준선(설계 표)과 후를 시나리오×라벨 수로 비교(브러시 한 획, `_push_undo`, 폴리곤 닫기 빈 영역/접촉, 저장, 오버레이 빌드, 이미지 전환, Undo, 전체 선택 이동). 합격 기준(악화 항목 없음)을 항목별로 판정하고, 참고 목표 달성 여부와 남은 최대 비용을 적는다. 악화 항목은 숨기지 말고 원인 추정과 함께 적는다(임의 추가 최적화 금지).
- [ ] **Step 3: 전체 테스트** — `py -3.14 -m pytest tests -q -p no:cacheprovider` → 기준선과 비교, 신규 실패 없음. 저장소 루트에 남은 파일 삭제.
- [ ] **Step 4: 버전** — 성능 개선은 호환 변경이므로 `release.ini`의 `version`을 `1.13.3` → `1.13.5`로 올린다(다른 브랜치 `perf/training-speed-20261130`이 1.13.4를 쓰는 중이므로 건너뛴 번호임을 CHANGELOG에 한 줄 적는다). `docs/CHANGELOG.md`에 `v1.13.5` 절 추가(기존 `v1.13.3` 형식 따름, 전후 수치 포함). `py -3.14 scripts/generate_version_info.py` 성공 확인.
- [ ] **Step 5: 커밋** — `docs: v1.13.5 라벨링 성능 개선 결과·버전`(파일명 지정 add).
