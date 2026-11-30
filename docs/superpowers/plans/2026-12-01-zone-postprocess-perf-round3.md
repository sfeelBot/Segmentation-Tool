# zone 후처리 편집 성능 개선 3차 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 2차(zone-v1.19.3) 이후 남은 20MP 지연(편집 확정·Undo·웜 전환)을 더 줄인다(결과 픽셀·값은 그대로).

**Architecture:** 색칠 룩업을 `cv2.LUT`로, 오버레이 합성을 변경 영역만 증분으로, 존 비율 계산을 마스크 bbox 크롭으로 바꿔 20MP 전체 연산을 줄인다. 저장 형식·UI·스레드 모델은 불변.

**Tech Stack:** Python 3.11+ (실행 환경 3.14: `py -3.14`), PyQt6, numpy, OpenCV, Pillow, pytest (`QT_QPA_PLATFORM=offscreen`).

**Spec:** `docs/superpowers/specs/2026-12-01-zone-postprocess-perf-round3-design.md` (이전 설계 `…-round2-design.md` 참고)

## Global Constraints

작업 폴더·브랜치: `D:\segmentation model-zone-perf`, `perf/zone-postprocess-3-20261201` (base `perf/zone-postprocess-2-20261130`). 이 워크트리에서만 작업한다. main 브랜치·`D:\segmentation model-zone-analysis-tab` 워크트리는 건드리지 않는다.

**스펙 제약**
- 화면 오버레이·존 비율·블랍 통계·엑셀 값은 변경 전과 1픽셀도 달라지면 안 된다(브러시 보정은 검출 결과와 시각적으로 동일).
- 비목표: `.zone.json` 사이드카·체크포인트·엑셀 형식 변경, `class_map` dtype 변경, 새 의존성, UI 흐름·단축키 변경, 스레드/비동기 도입, 해상도를 낮춘 근사 계산, 메모리 예산/캐시 퇴출 정책, `downscale_mask`의 PIL NEAREST를 다른 보간(cv2 등)으로 교체, `_zones_for` 캐시 확대. 합격 기준: 2차 대비 모든 측정 항목이 같거나 빠름 + 결과 동일(절대 목표 수치 없음; 참고: 편집 확정 ≤100ms, 웜 전환 ≤150ms).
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

- 클래스 id가 255를 넘거나 음수·uint8이 아닌 dtype인 class_map: `cv2.LUT` 경로가 틀린 색을 내지 않고 기존 경로로 폴백 (Task 1)
- 증분 합성: 이미지 전환(`orig_np` 교체)·불투명도 변경·타겟 클래스 전환·오버레이 숨김/표시·크기가 다른 이미지 직후 stale 합성 결과를 재사용하지 않음 (Task 2)
- 증분 합성: 변경이 전혀 없거나(같은 입력) 이미지 전체가 바뀌는 경우에도 전체 합성과 비트 동일 (Task 2)
- 존 비율: 마스크가 비어 있거나 존 면적이 0이거나 마스크가 존 경계·이미지 가장자리에 걸치는 경우 반환값(%)이 비트 동일, 숨김 존 처리 불변 (Task 3)
- Undo·브러시·블랍 삭제 연속 편집 후 존 목록 행의 비율·블랍 통계·오버레이가 원본 구현과 동일 (Task 2, 3)

---

### Task 1: `colorize_work_map` LUT 경로를 `cv2.LUT`로

**Files:**
- Modify: `app/core/inference_engine.py` (`colorize_work_map`, 715행 부근)
- Test: `tests/test_zone_overlay_downscale_perf_2026_11_30.py` (2차에서 추가한 LUT 동등성 테스트 확장)

**Interfaces:**
- Produces: `colorize_work_map(class_map_work: np.ndarray, cls_map: dict[int, ClassDef]) -> tuple[np.ndarray, np.ndarray]` 시그니처·반환 불변(`color_img`는 `(h, w, 3) uint8`, `foreground`는 `class_map_work != 0` bool).

- [ ] **Step 1: 테스트 확장** — 기존 LUT 동등성 케이스(uint8·int64 0..255·미등록 id·빈 `cls_map`·255 초과/음수/uint16/float 폴백)에 대해 신규 결과가 레거시 클래스별 `==` 루프 결과와 `np.array_equal`임을 유지하고, 추가로 (a) 2048x1365 uint8 랜덤 맵, (b) int64 0..255 맵(변환 경로), (c) `cls_map` 키가 255 초과인 경우를 포함. `color_img` dtype `uint8`, shape `(h, w, 3)`, C-연속(`flags.c_contiguous`)을 단언(후속 `_blend`가 의존).
- [ ] **Step 2: 기준선 측정** — 2048x1365 int64 맵·클래스 3개로 현재 `colorize_work_map` 시간(10회 평균)을 보고서에 기록. 구현 전 테스트는 통과해야 한다(동등성 리팩터링이라 RED 없음).
- [ ] **Step 3: 구현** — 범위 0..255 정수 입력이면 `class_map_work`를 `uint8`로 변환(이미 uint8이면 그대로)하고 `(256,1,3)`이 아닌 OpenCV가 요구하는 형태의 3채널 LUT로 `cv2.LUT`를 한 번 호출해 `color_img`를 얻는다(결과 shape/dtype/연속성은 위 계약과 같아야 함; OpenCV 버전에서 단일 채널 입력+3채널 LUT가 동작하지 않으면 채널별 `cv2.LUT` 3회 후 `np.dstack` 등 동등한 방법을 쓰고 이유를 보고). foreground는 기존 그대로. 범위 밖/비정수/빈 배열은 기존 폴백 유지.
- [ ] **Step 4: 통과 확인 + 후 측정** — `tests/test_zone_*` 통과, 같은 조건에서 후 시간을 보고서에 기록(느려지면 적용하지 말고 보고).
- [ ] **Step 5: 커밋** — `perf: colorize_work_map LUT 경로를 cv2.LUT로`.

### Task 2: `_blend` 증분 합성

**Files:**
- Modify: `app/core/inference_engine.py` (`_blend`, 746행 부근, 새 순수 함수 추가), `app/tabs/zone_analysis_tab.py` (`_reblend_overlay`, 1277행 부근 — 합성 상태 보관·전달)
- Test: `tests/test_zone_blend_incremental_2026_12_01.py` (신규)

**Interfaces:**
- Produces: `blend_incremental(orig_np: np.ndarray, color_img: np.ndarray, foreground: np.ndarray, opacity: float, w: int, h: int, prev: BlendState | None) -> tuple[QImage, BlendState]` (`app/core/inference_engine.py`, Qt 의존은 기존 `_blend`와 같은 `QImage` 반환만). `BlendState`는 직전 합성의 `(orig_np 객체, opacity, color_img, foreground, blended ndarray)`를 담는 불변 컨테이너(`NamedTuple` 권장; 배열은 `setflags(write=False)`). 기존 `_blend(orig_np, color_img, foreground, opacity, w, h) -> QImage`는 시그니처·동작 불변(다른 호출부).
- 계약: `blend_incremental(..., prev)`의 QImage 픽셀은 항상 `_blend(...)`와 바이트 동일. `prev`가 None이거나 `prev.orig_np is not orig_np`, opacity 불일치, shape 불일치면 전체 합성으로 폴백하고 새 `BlendState`를 돌려준다.

- [ ] **Step 1: 동등성 테스트 작성** — `blend_incremental`의 QImage 바이트가 `_blend`와 `==`인 시나리오: (a) prev=None, (b) 같은 입력 재호출(변경 없음), (c) 임의 영역(작은 직사각형·산발 점·이미지 전체)이 바뀐 연속 편집 시퀀스 20회(매번 prev 체인), (d) opacity 변경, (e) `orig_np` 객체 교체(같은 값 다른 객체·다른 값), (f) 크기가 다른 입력, (g) foreground만 바뀌고 color_img는 같은 경우와 그 반대. 시드를 바꿔 반복. 변경 영역이 작은 (c)에서 증분 경로가 실제로 쓰였음을 보여주는 계측용 카운터/spy(예: 내부 전체 계산 호출 횟수를 세는 `monkeypatch`)를 두되, 동등성 단언이 주 검증이다.
- [ ] **Step 2: 실패 확인** — 함수 미정의로 FAIL.
- [ ] **Step 3: 구현** — 직전과 같은 `orig_np` 객체·opacity·shape면 `color_img != prev.color_img`(채널 any)와 `foreground != prev.foreground`로 변경 화소의 bbox를 구하고 그 bbox 안에서만 `_blend`와 동일한 연산(같은 float64 수식, 같은 `clip(0,255).astype(np.uint8)`)을 수행해 직전 blended 사본의 해당 영역을 덮어쓴다. 변경이 없으면 직전 결과 재사용. 이득이 없으면(변경 bbox 면적이 전체의 대부분) 전체 합성으로 폴백. QImage는 기존 `_blend`와 같은 방식으로 생성(`QImage(bytes, w, h, w*3, Format_RGB888)`)하되 바이트 소유권(QImage가 참조하는 buffer 수명)에 주의한다 — 필요하면 기존처럼 `tobytes()` 사본을 만든다.
- [ ] **Step 4: 탭 적용** — `_reblend_overlay`가 `self._blend_state: BlendState | None`을 유지하며 `_blend` 대신 `blend_incremental`을 호출. `_layer_cache`/`_overlay_cache` 키 의미·`has_edit` 경로·BUG-040 억제는 불변. 이미지 전환 시 `orig_np`가 바뀌므로 자동 폴백(별도 초기화도 해도 됨). 탭 레벨 테스트: 브러시 획 여러 개 + Undo + 불투명도 변경 후 `_last_result.overlay_image` 바이트가 변경 전 `_blend` 경로와 동일(레거시 계산을 테스트에서 직접 수행해 비교), 오버레이 숨김/표시·타겟 전환·이미지 A→B→A 전환 후에도 동일.
- [ ] **Step 5: 측정** — `bench_after2.py` 사본 기준 "commit-1stroke"·"undo30" 프로파일의 `_blend`/`_reblend_overlay` 시간 전후를 보고서에 기록. 이득이 거의 없거나 느려지면 탭 적용을 되돌리고(함수·테스트는 유지) 보고한다.
- [ ] **Step 6: 통과 확인 + 커밋** — `tests/test_zone_*` 통과, `perf: zone 오버레이 증분 합성(변경 영역만 재계산)`.

### Task 3: 존 비율 계산 bbox 크롭 + 존 면적 캐시

**Files:**
- Modify: `app/core/zone_metrics.py` (`zone_stats` 193행 부근), `app/tabs/zone_analysis_tab.py` (`_compute_zone_percentages` 1536행 부근, `_zones_for`의 존 객체/면적 보관, 246행의 다른 `zone_stats` 호출)
- Test: `tests/test_zone_stats_crop_2026_12_01.py` (신규)

**Interfaces:**
- Produces: `zone_stats(zone_mask: np.ndarray, target_class_mask: np.ndarray) -> float` 시그니처·반환 불변(기존 호출부·`zone_metrics` 하단 셀프 테스트 포함). 신규 선택 인자 `zone_area: int | None = None` — 주어지면 분모로 사용(그 값은 `np.count_nonzero(zone_mask)`와 같아야 함). 분자는 `target_class_mask`의 bbox로 잘라 `zone_mask`와 AND한 `count_nonzero`로 계산하고, 결과는 `hit / area * 100.0`로 기존과 같은 연산 순서를 유지(비트 동일).

- [ ] **Step 1: 동등성 테스트 작성** — 레거시 `zone_stats` 복사본과 신규를 `==`(float 정확 일치) 비교: (a) 빈 타겟 마스크, (b) 존 면적 0, (c) 마스크가 존 경계·이미지 가장자리에 걸치는 경우, (d) 존이 이미지 일부만 덮는 경우, (e) 타겟이 존을 완전히 덮는 경우(100.0), (f) 1200x900·3001x2003 랜덤 시드 여러 개, (g) `zone_area` 인자를 준 경우와 안 준 경우 동일, (h) dtype bool 외 입력(정수 0/1 마스크)이 기존에 허용되는지 확인하고 같은 결과.
- [ ] **Step 2: 실패 확인** — 20MP 전체 크기에 대한 `zone_mask & target_class_mask`가 일어나지 않음을 단언하는 테스트(`& `를 spy하거나 `np.logical_and` 호출 크기 기록)가 레거시에서 FAIL하도록 작성.
- [ ] **Step 3: 구현** — `target_class_mask`의 bbox(행/열 any로 구함)가 비어 있으면 hit=0, 아니면 bbox 크롭끼리 AND. `_compute_zone_percentages`는 존 면적을 `_zones_for`가 돌려주는 존 객체 단위로 캐시(예: `zones_cache`에 면적 튜플을 함께 보관하거나 `Zone`과 같은 수명의 dict)해 매 호출 `count_nonzero(zone_mask)`(20MP)를 피한다. 숨긴 존·`zones`가 None인 경로·Excel 내보내기 경로(246행)는 기존 결과와 동일해야 한다.
- [ ] **Step 4: 통과 확인** — `tests/test_zone_*` 통과 + `zone_metrics.py` 셀프 테스트(있다면) 통과.
- [ ] **Step 5: 측정·커밋** — 20MP 3존 기준 `_compute_zone_percentages` 전후 시간을 보고서에 기록. `perf: 존 비율 계산 타겟 bbox 크롭·존 면적 캐시`.

### Task 4: 재측정·문서·버전

**Files:**
- Create (scratchpad, 커밋 안 함): `C:\Users\Feel\AppData\Local\Temp\claude\40ef3acf4413c6be\d434feac-6468-448c-9d52-a46ce52e2270\scratchpad\zone-perf\bench_after3.py` — 같은 폴더 `bench_after2.py`의 사본(`sys.path`는 `D:\segmentation model-zone-perf` 그대로, 3차로 바뀐 필드(`_blend_state` 등) 초기화만 수정).
- Modify: `release.ini`, `docs/CHANGELOG.md`, `docs/superpowers/specs/2026-12-01-zone-postprocess-perf-round3-design.md`(끝에 "결과" 절)

- [ ] **Step 1: 재측정** — 2차 결과(`out200_after2.txt`)와 같은 조건으로 `bench_after3.py 200`을 `C:/Users/Feel/AppData/Local/Python/bin/python.exe`로 실행(`QT_QPA_PLATFORM=offscreen`, `SEG_DATA_DIR`는 그 폴더의 `data`, cwd는 그 폴더) → `out200_after3.txt`.
- [ ] **Step 2: 전후 표** — 설계 문서 "결과" 절에 2차 후(`out200_after2.txt`)와 3차 후를 비교(브러시 한 획 확정, 지우개, 블랍 삭제, Undo, threshold 캐시 미스/적중, 전환 콜드/웜). 합격 기준(모든 항목이 2차보다 같거나 빠름)을 항목별로 판정하고, 악화 항목은 원인 추정과 함께 보고(임의 추가 최적화 금지). 참고 목표(편집 ≤100ms, 웜 ≤150ms) 달성 여부와 남은 최대 비용을 프로파일에서 적는다. Task 2에서 되돌린 항목이 있으면 사실대로 적는다.
- [ ] **Step 3: 전체 테스트** — `py -3.14 -m pytest tests -q -p no:cacheprovider` → 기존 알려진 실패 1개 외 통과. 루트의 `*.zone.json` 삭제(미추적 `data/`는 유지).
- [ ] **Step 4: 버전** — `release.ini` `version`을 `1.19.4`(PATCH)로, `docs/CHANGELOG.md`에 `zone-v1.19.4` 항목 추가(`zone-v1.19.3` 형식 따름, 전후 수치 포함). `py -3.14 scripts/generate_version_info.py` 성공 확인.
- [ ] **Step 5: 커밋** — `docs: zone-v1.19.4 성능 3차 결과·버전`(파일명 지정 add).
