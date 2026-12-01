# Task 2 report — 행 범위 RLE 인코딩 + 인코딩 캐시

Status: DONE_WITH_CONCERNS

## 구현
- `app/core/annotation_store.py`: `_encode_rows(mask)` (mask.any(axis=1)로 첫/마지막 non-zero 행만 평탄화, `(flat!=0)`·int8 diff(BUG-002 주석 유지)·np.where 그대로, 시작 인덱스에 `row0*width` 가산). `rle_encode(mask)->str` 시그니처 불변; 쓰기 불가(잠금) 배열만 `OrderedDict` LRU(max 64, `id(mask)` 키 + 배열 강한 참조 + `is` 확인, `threading.Lock`)에 캐시. `_rle_cache_clear()` 테스트용 헬퍼.
- `save()`: 별도 `a.mask.any()`(20MP 전체 스캔, 마스크당 ~7ms) 제거 -> `rle = rle_encode(a.mask); if not rle: continue`. 빈 마스크 <=> rle=="" 이므로 출력 동일. (브리프 범위 내 `save` 수정; 이게 없으면 재저장이 ~370ms 남음)
- `app/widgets/annotation_canvas.py::_do_save`: 스레드에 넘기기 전 메인 스레드에서 `self._lock_masks()`.
- 테스트 `tests/test_annotation_rle_rows_2026_12_01.py` 신규 38개.

## TDD
RED (구현 전, `QT_QPA_PLATFORM=offscreen py -3.14 -m pytest tests/test_annotation_rle_rows_2026_12_01.py`):
`2 failed, 32 passed, 4 errors` — 동등성 테스트는 통과(예상), 실패: test_save_bytes_identical_and_roundtrip(`_rle_cache_clear` 없음), test_canvas_do_save_locks_masks(`assert not True`), ERROR: 캐시 4개(`_encode_rows` 없음).
GREEN: `38 passed in 0.31s`; 전체 `155 passed in 5.90s` (기존 117 + 신규 38).
동등성 케이스: 빈/1픽셀/행경계 run/첫·마지막 행/전체 1/폭1/폭>높이1행/비연속 뷰(T, 슬라이스)/bool/int64/255/blob·speckle 8시드/5472x3648 blob(새 15ms vs 레거시 41ms), save JSON 바이트 동일(레거시 monkeypatch 비교)·load 왕복.

## 측정 (bench.py 복사본, 20MP, N=라벨 수(절반이 brush), 중앙값 아닌 rep별)
| N | save 첫 저장 전 -> 후 | save 변경 없는 재저장 전 -> 후 |
|---|---|---|
| 10 | 247 -> 59 ms | 255 -> 7 ms |
| 50 | 1190 -> 267 ms | 1184 -> 8 ms |
| 100 | 2370 -> 535 ms | 2383 -> 9 ms |
rle_encode 마스크 1개(콜드): 40 ms -> 13 ms; 캐시 히트 ~0 ms.
(`save_first/save_resave`는 bench에 rep 구분 기록을 추가한 복사본 `bench_t2_before/after.py`; 전은 `git archive HEAD`본.)

## 변경 파일
app/core/annotation_store.py, app/widgets/annotation_canvas.py, tests/test_annotation_rle_rows_2026_12_01.py

## 자체 검토 / 우려
- 캐시는 "읽기 전용 플래그"만으로 판단: 읽기 전용 *뷰*의 base가 쓰기 가능이면 base 변경이 캐시에 안 보임. 현재 코드는 `_lock_masks`가 소유 배열만 잠그고 편집은 `_own_mask`로 복사하므로 무해하나, 외부에서 잠긴 뷰를 만들면 위험.
- 캐시가 마스크 64개(최대 ~1.3GB@20MP)를 강한 참조로 붙든다(undo 스냅샷이 이미 공유 중이라 보통 추가 비용 낮음, 단 편집으로 교체된 옛 배열이 LRU에 남을 수 있음).
- 첫 저장 535ms@100: 남은 비용은 `any(axis=1)` 스캔(마스크당 ~10ms). 더 줄이려면 bbox 캐시 필요(범위 밖).
- data/annotations/ 는 커밋하지 않음.

## Fix round (review findings IMPORTANT 1, MINOR 1/3/4)

Changed:
- annotation_store.py: cache stores `weakref.ref(mask, _drop)` instead of the array; hit requires `ref() is mask`; `_drop` removes the key only if the stored ref is the same object; lock is now an RLock (GC callbacks can re-enter on the thread holding it). `_cacheable()` skips caching when mask is writable or its base is writable (MINOR 1). Encoder output and the 64-entry bound unchanged.
- tests: dropped the wall-clock `t_new < t_old` assertion (MINOR 3); added test_dropped_mask_not_kept_alive, test_readonly_view_of_writable_base_not_cached, test_id_reuse_after_free_misses (bounded loop, best-effort id reuse) and test_stale_entry_with_reused_id_guarded (fabricated stale entry; deterministic) (MINOR 4).

RED (new tests, old code), `$env:QT_QPA_PLATFORM='offscreen'; py -3.14 -m pytest tests/test_annotation_rle_rows_2026_12_01.py -q -p no:cacheprovider`:
FAILED test_dropped_mask_not_kept_alive, FAILED test_readonly_view_of_writable_base_not_cached; "2 failed, 40 passed".

GREEN: same command -> "42 passed in 0.32s".
Full suite: `py -3.14 -m pytest tests -q -p no:cacheprovider` -> "159 passed in 5.95s" (baseline 155 + 4 new).

## Fix round 2 (rle_decode owns its data)
- Change: `rle_decode` allocates `m = np.zeros((h, w), uint8)`, writes via `flat = m.reshape(-1)`, returns `m` (base is None). Same values/dtype/shape; empty-RLE and odd-input paths unchanged (same code flow as 5ce76cb). Callers (annotation_store.load, dataset.py, import_dialog.py) only read the result; none rely on the view.
- Tests added: test_decoded_locked_mask_is_cacheable (decode -> lock -> _cacheable True, second encode is a cache hit), test_decode_encode_roundtrip[empty/full/rand0/rand1] (also asserts base is None).
- RED (old rle_decode, via git stash of the source): `5 failed, 42 passed` (cacheable test + 4 roundtrip). GREEN: `py -3.14 -m pytest tests/test_annotation_rle_rows_2026_12_01.py` all pass.
- Full suite: `$env:QT_QPA_PLATFORM='offscreen'; py -3.14 -m pytest tests -q -p no:cacheprovider` -> `164 passed in 6.30s` (was 159).
