# zone 후처리 편집 성능 개선 — 설계

- 브랜치: `perf/zone-postprocess-20261130` (base: `origin/feature/zone-analysis-tab`, PR 대상도 zone 브랜치)
- 요청 원문: "ui 전체적으로 병목이 많아 … 라벨링 수정할 때 느리다 … 존 브랜치의 후처리 기능에서 추론 결과 수정 시 느림" → 계측 후 zone부터 진행 승인(2026-11-30)
- 계측 스크립트(재사용): `C:\Users\Feel\AppData\Local\Temp\claude\40ef3acf4413c6be\d434feac-6468-448c-9d52-a46ce52e2270\scratchpad\zone-perf\bench.py` (20MP 합성 이미지, offscreen, 블랍 200/800개)

## 의도 / Why
20MP 컬러 이미지에서 추론 결과를 브러시·지우개·블랍 삭제·Undo로 고칠 때 한 번에 0.3~0.46초, threshold 변경 약 1초,
이미지 전환 1.3~1.5초가 걸려 작업 흐름이 끊긴다. 원인은 편집 한 번마다 20MP 전체(int64 class_map)를 복사·재색칠·재필터하는 것.

## 계측 기준선 (ms, 중앙값)
| 작업 | 현재 | 목표 |
|---|---|---|
| 브러시/지우개 한 획 커밋 | 290~330 (30획 누적 시 483) | ≤ 100 |
| 블랍 삭제 클릭 | 330~375 | ≤ 100 |
| Undo (획 누적) | 460 | ≤ 100 |
| threshold 변경 | 1016 | ≤ 300 |
| 이미지 전환 (콜드 / 전 캐시 적중) | 1285~1510 / 470 | ≤ 800 / ≤ 150 |
목표 수치는 계측 기반 추정이다. 미달해도 "기준선 대비 개선 + 아래 불변 조건 유지"면 합격으로 보고, 실측치를 보고한다.

## 목표 / 비목표 / 반(反)목표
- 목표: 위 표의 편집·threshold·이미지 전환 지연 감소.
- 비목표: 저장 형식(`.zone.json` 사이드카 스키마, 체크포인트, 엑셀 출력) 변경, `class_map` dtype 변경(int64→uint8), 새 의존성, UI 흐름·단축키 변경, 비동기/스레드 도입, main 브랜치 변경.
- 반목표(성공해도 실패): 화면에 보이는 오버레이·존 비율·블랍 통계·엑셀 값이 현재와 1픽셀이라도 달라지는 것. 브러시 보정은 검출 결과와 시각적으로 완전히 동일해야 한다(기존 사용자 요구).

## 제약
- Python 3.11+, 타입 힌트, 비즈니스 로직은 `app/core/`에 Qt 없이. 외부 상태 변경은 시그널·슬롯.
- 기존 테스트 전부 통과(기존 알려진 실패 `test_zone_step_indicator` 제외 — 테스트 간 `a.zone.json` 오염, 이번 범위 밖).
- 이전 성능 작업(perf D1~D4 캐시, `_layer_cache`/`_overlay_cache`/`_orig_small_cache`)과 BUG-040 `_suppress_recompute` 동작을 보존.

## 접근 후보
- **A. 같은 구조에서 중복·전체 해상도 연산만 제거 (선택)**: 오버레이를 2048px 축소 도메인에서 합성하고, 획 재생을 증분화하고, 중복 디코딩·합성을 제거한다. 저장 형식·동작 불변, 위험 낮음, 목표 대부분 달성 가능.
- B. 편집 결과(`final_mask`)를 dirty-rect 단위로 전 파이프라인에 증분 유지: 가장 빠르나 캐시 키·Undo·배치 경로 전반을 바꿔 회귀 위험 큼. A 후 부족하면 재검토.
- C. 메트릭·오버레이를 백그라운드 스레드로: 체감은 좋아지나 상태 경합·스레드 안전 규칙 위반 위험, UI 동작이 바뀜(결과 지연 반영). 제외.
선택: A (사용자 승인 대기).

## 설계 (A) — 두 작업 묶음
### 묶음 1 — 편집 커밋/Undo (`zone_analysis_tab._reblend_overlay`, `zone_metrics.apply_manual_strokes`, `zone_canvas.edited_masks`)
1. `_reblend_overlay`의 `corrected = class_map.copy(); corrected[corrected==target]=0; corrected[final_mask]=target` (20MP, 약 150ms)를 없앤다.
   NEAREST 축소는 점별 연산과 교환 가능하므로, `class_map`을 오버레이 크기(2048px)로 1회 축소해 캐시하고(키: `id(class_map)`) `final_mask`도 같은 격자로 NEAREST 축소해 축소 도메인에서 보정한다. 결과는 현재와 픽셀 동일해야 한다(동등성 테스트로 강제).
2. `apply_manual_strokes`의 매번 전체 재생(`mask.copy()` + 누적 전 획 재생)을 증분화: 직전 결과와 획 리스트의 접두 일치 시 새 획만 덧칠. 불일치(Undo·상태 복원)면 기존 경로로 폴백. `disk_mask()`와의 경계 픽셀 일치 규칙(bbox·비교식)을 유지한다.
3. `zone_blob_stats`(약 65ms)는 이번에 건드리지 않는다(동작 불변 우선). 묶음 1 후에도 목표 미달이면 결과 보고에 남기고 사용자에게 묻는다.

### 묶음 2 — threshold·이미지 전환 (`inference_engine.refilter`, `zone_analysis_tab._on_target_changed/_on_list_image_selected`)
1. `refilter`가 20MP JPEG을 다시 디코딩하는 것(약 88ms)을 호출부가 이미 가진 PIL/축소 원본을 넘기도록 바꾼다(`image_path_or_pil` 파라미터는 이미 PIL 허용).
2. `refilter` 안의 `_colorize_and_blend`와 탭의 `_reblend_overlay` 중복 합성 제거(한 쪽만 수행).
3. 이미지 전환 시 20MP 디코딩을 최대 3회 → 1회로(프리뷰·refilter·`_resized_original` 공유).
4. `set_blob_data`가 `_edit_rev`를 올려 전 캐시를 무효화하는 문제: 같은 이미지·같은 target·같은 blob 데이터면 재사용하도록 키 정리(캐시 적중 시 약 470ms 단축 목표).

## 검증
- 각 묶음마다 구현 전 계측 스크립트로 기준선, 후 같은 시나리오 재측정 → 전후 표를 보고서에 포함.
- 동등성 테스트(신규): 보정 오버레이 픽셀이 변경 전 구현과 동일, `apply_manual_strokes` 증분 결과가 전체 재생 결과와 동일(획 수 여러 가지, Undo 후 포함), 존 비율·블랍 통계 불변.
- 기존 전체 테스트 + verifier가 zone 탭을 실제 구동해 골든 패스(추론 결과 로드 → 브러시/지우개/블랍 삭제/Undo → threshold → 이미지 전환) 확인.

## 빌더에게 맡기는 것
캐시 구조의 구체적 필드 이름, 증분 판정 방식(접두 비교 vs 리비전 카운터), 테스트 파일 구성.

## 열린 위험
- 20MP 합성 JPEG·타원 블랍 기준 계측이라 실제 녹 형상에서 `zone_blob_stats` 등 시간이 다를 수 있다.
- 메모리(이미지당 700MB+, `_TARGET_CACHE_MAX=20`)는 이번 범위 밖이며 별도 항목으로 남긴다.

## 결과 (2026-11-30, 구현 Task 1~4 후 재측정)
같은 `bench.py`(20MP 합성 JPEG, offscreen, 블랍 200개, 중앙값 ms)의 사본 `bench_after.py`로 측정. 사본 차이는 경로(`sys.path`)와 캐시 무효화 한 줄(`_masks_cache`가 LRU `OrderedDict`가 되어 `= None` 대신 `.clear()`)뿐이다. 원본 출력: `scratchpad/zone-perf/out200.txt`(전) / `out200_after.txt`(후).

| 작업 | 전 | 후 | 목표 | 판정 |
|---|---|---|---|---|
| 브러시 한 획 커밋 (brush=30 / 100) | 288 / 326 | 188 / 190 | ≤ 100 | 개선, 목표 미달 |
| 지우개 한 획 커밋 | 330 | 203 | ≤ 100 | 개선, 목표 미달 |
| 브러시 누적 30번째 획 | 483 | 219 | ≤ 100 | 개선, 목표 미달 |
| 블랍 삭제 클릭 (누적 1..7 / 8..20) | 326 / 375 | 229 / 293 | ≤ 100 | 개선, 목표 미달 |
| Undo (획 30개 누적에서 연속) | 462 | 194 | ≤ 100 | 개선, 목표 미달 |
| threshold 변경 (캐시 미스 / 적중) | 1016 / 221 | 710 / 188 | ≤ 300 | 개선, 목표 미달 |
| 이미지 전환 콜드 | 1285 | 960 | ≤ 800 | 개선, 목표 미달 |
| 이미지 전환 웜(전 캐시 적중) | 485 | 407 | ≤ 150 | 개선, 목표 미달 |

설계 문서의 "목표 미달이라도 기준선 대비 개선 + 불변 조건 유지면 합격" 기준으로는 전 항목 개선이다. 목표치 자체는 어느 항목도 달성하지 못했다.

### 미달 원인 추정 (프로파일 근거, 추가 최적화는 하지 않음)
- 편집 한 번(약 190ms)의 남은 비용: `_recompute_zones` 안의 `zone_blob_stats` 약 56~65ms(이번 범위에서 제외했던 항목), 오버레이 `colorize_work_map` 약 50ms + `astype` 약 37ms + `_blend` 약 35ms(2048px 축소 도메인이어도 int64→uint8 변환·색칠이 남음), 캔버스 repaint 약 55ms(40회 호출). 설계 3항의 예고대로 `zone_blob_stats` 개선이 다음 후보다.
- threshold: `refilter` 안 `_compute_blobs_and_filter` 약 340ms(`np.unique` 약 110ms, 자체 시간 약 136ms, `connectedComponentsWithStats`)가 지배적이다. 이번 묶음은 디코딩·중복 합성만 줄였고 블랍 검출 자체는 건드리지 않았다. 이어서 오버레이 재합성이 2회(약 118ms) 남아 있다.
- 이미지 전환 웜: 407ms 웜 행에는 `refilter`가 없다(프로파일한 웜 루프가 threshold 변경 직후 `_target_cache`를 비운 뒤 돌았기 때문에 그 경로가 보였을 뿐이다). 남은 원인은 추정(미검증): (1) 1칸짜리 `_orig_small_cache` — 프리뷰 캐시가 적중하면 eager 채움을 건너뛰어 `_resized_original`이 20MP 원본을 다시 디코딩한다, (2) 의도적으로 제외한 명세 2.4 — `set_blob_data`가 `_edit_rev`를 올려 마스크·레이어·오버레이 캐시를 무효화한다.
- 이미지 전환 시 첫 결과 보유 이미지는 오버레이 크기 원본을 같은 디코드에서 즉시(eager) 리사이즈한다.
- 20MP 합성·타원 블랍 기준이라 실제 녹 이미지에서는 다를 수 있다(설계 "열린 위험" 그대로).
