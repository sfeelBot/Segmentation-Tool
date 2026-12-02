# 학습 속도 개선 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 20MP×~100장, Attention U-Net 기준 100 epoch 학습을 GPU 3시간 / CPU 24시간 이내로 줄이고, 같은 학습의 전/후 시간을 같은 하네스로 실측해 보고한다. 학습 결과는 바뀌지 않아야 한다.

**Architecture:** (1) 이미지·마스크를 한 번만 디코딩해 `.npy` memmap 캐시로 두고 패치 영역만 읽는다(기존 PIL 경로와 픽셀 바이트 동일). (2) GPU/CPU 연산 레이아웃 후보는 스파이크로 실측해 순이득이 확인될 때만 채택한다. (3) 마지막에 전/후 벤치와 환산치 대조를 보고한다.

**Tech Stack:** Python 3.11+, PyTorch(설치본 2.11+cu128), numpy(memmap), Pillow, PyQt6(QThread), pytest.

**Spec:** `docs/superpowers/specs/2026-11-30-training-speed-design.md` (승인됨, 2026-11-30)

## 작업 환경

- 작업 폴더: `HEAD`(8047749)에서 만든 별도 워크트리 `D:/segmentation model-speed`, 브랜치 `perf/training-speed-20261130`. `git worktree add "../segmentation model-speed" -b perf/training-speed-20261130 HEAD`. 메인 작업 폴더의 커밋 안 된 변경(continual Step B 일부, `set_to_none`, `_render_mask`)은 **건드리지 않는다**(새 워크트리에는 들어가지 않는다).
- Python: `C:\Users\Feel\anaconda3\python.exe` (torch 2.11+cu128, RTX 5060). 시스템 `python`은 스토어 스텁이라 쓸 수 없다. 테스트: `C:\Users\Feel\anaconda3\python.exe -m pytest tests/...`.
- 기준선 코드 = `HEAD`. 벤치 데이터: `D:\bench_seg\proj`(nok 5장 하드링크 ×100 = 20MP BMP 100장, 이미 생성됨; 재생성은 스크래치 `make_proj.py`).
- 이미 측정된 기준선(HEAD, `num_workers=0`, 512², batch 4, ppi 10~2): GPU epoch당 데이터 0.25s/batch + 학습 0.105s/batch, CPU 학습 3.7s/batch + 데이터 0.27s/batch.

## Global Constraints

스펙 제약:
- 목표: GPU 100 epoch ≤ **3h**, CPU ≤ **24h** (앱 기본 설정: 512×512 패치, batch 4, 이미지당 패치 50, `num_workers=0`, Attention U-Net 프리셋).
- **학습 결과에 영향을 주는 방법 금지**: 해상도·패치 수·패치 크기 축소, 저정밀 연산(bf16 포함) 신규 도입 금지. 사용자 결정(2026-11-30): "결과동일만 유지, bf16 불허, 최선 노력".
- 3h/24h 미달 시 몰래 타협하지 말고 실측치와 함께 먼저 보고한다. 결과영향 방법은 제시만 하고 적용하지 않는다.
- 새 PyPI 의존성 금지, 모델 구조 변경 금지, UI 변경 금지. `torch.compile`은 Triton·C 컴파일러가 없어 사용 불가(조사·실측 완료).
- 캐시 위치 `<프로젝트>/cache/`, 이미지당 약 80MB(100장 ≈ 8GB). 캐시는 커밋하지 않는다. 캐시 생성 실패·디스크 부족 시 기존 경로로 폴백(학습 계속, 경고 로그). `clear_cache()` 헬퍼 제공, UI 버튼은 만들지 않는다. 벤치용 캐시는 작업 종료 후 삭제한다.
- GPU 더블체크 실측(스펙 표): `cudnn.benchmark`·fused Adam·`.item()` 동기화 제거는 효과 없음(채택 금지). fp16 `channels_last`는 BatchNorm 때문에 4.7배 역효과 → 모델 전체에 단독 적용 금지.
- 연산 후보 채택 기준: 같은 시드 배치에서 loss 가 기존과 허용오차(`rtol=1e-3`) 내 일치 + 종단 ms/batch 가 최소 8%(GPU)·5%(CPU) 개선.
- 버전: 호환 성능 개선 → PATCH (`release.ini` 1.13.3 → 1.13.4 예상, 마지막 Task에서 점검).

공통 규칙 (모든 서브에이전트):
1. 사용자에게 직접 묻지 않는다. 필요한 질문은 리더에게 돌려준다.
2. 다른 에이전트를 실행하지 않는다. 셸에서 `claude`나 `codex`를 실행하는 것도 금지한다.
3. 작업 지시의 목표, 범위, 완료 기준을 따른다. 하나라도 없으면 작업하지 않고 블로커로 보고한다. 범위 밖의 문제는 고치지 않고 보고한다.
4. 기존 미커밋 변경을 되돌리거나, 지우거나, stash하거나, 커밋에 넣지 않는다. 커밋할 때는 파일 이름을 지정하고 `git add -A`, `git add .`, `git commit -a`는 쓰지 않는다. 고칠 파일에 다른 작업의 변경이 섞여 있으면 블로커로 보고한다.
5. `data/`와 `projects/`의 사용자 데이터를 지우거나 덮어쓰지 않는다.
6. 실행하지 않은 것을 확인했다고 쓰지 않는다. 확인하지 못한 것은 이유와 함께 적는다.
7. 보고 형식(SDD는 SDD 형식): 상태(완료/실패/블로커)와 결과 / 바뀐 파일과 커밋 / 완료 기준별 근거 / 실행한 명령과 결과 / 확인하지 못한 것과 위험 / 리더에게 할 질문.

코딩 규칙:
- Python 3.11+, 타입 힌트 필수. 클래스 `PascalCase` / 함수·변수 `snake_case`.
- QWidget 서브클래스는 `_build_ui()` 에 UI 구성 집중. 비즈니스 로직은 `app/core/` 에 두고 Qt 의존성 없이 작성.
- QThread Worker: `run()` 안에서만 실행, 결과는 `Signal`로만 전달. 외부 상태 변경은 Qt 시그널·슬롯으로만(스레드 안전).
- 파일 저장: 어노테이션 `data/annotations/{image_stem}.json`, 체크포인트 `data/checkpoints/epoch_{n:04d}.pt`, 사용자 모델 `data/user_models/model_{timestamp}.py`.
- 오류 처리: UI 예외는 `QMessageBox.critical()`, `core/` 모듈은 예외를 그대로 raise(UI 가 처리), 학습 중 예외는 `TrainerWorker.training_error` 시그널.
- 커밋 메시지 형식: `feat:` / `fix:` / `perf:` / `docs:` / `refactor:`. 기능 추가·버그 수정·성능 개선 후 즉시 커밋. 로그·`QA.md` 는 파일 전체를 다시 쓰지 말고 `Edit` 로 필요한 부분만 고친다.

## Review Focus

실제 사용자가 마주칠 가능성이 높은 순서. 각 항목의 테스트는 소유 Task에 들어 있다.
1. 학습 도중 앱 종료/크래시로 캐시 파일이 반쯤 써진 상태 → 다음 실행이 손상 캐시를 읽지 않고 재생성한다 (Task 1).
2. 학습 중 라벨링 탭에서 어노테이션/이미지 수정(mtime 변경) → 캐시를 무효화하고 최신 마스크로 재생성한다 (Task 1, Task 2).
3. 이미지가 패치(512)보다 작거나 RGBA/그레이스케일 → 기존과 같은 결과(RGB 변환, resize 폴백)가 나온다 (Task 2).
4. `num_workers>0`에서 여러 워커가 같은 캐시를 동시에 생성 → 파일이 깨지지 않는다 (Task 1).
5. 디스크 부족·읽기 전용 프로젝트 폴더로 캐시 생성 불가 → 학습은 기존 경로로 계속되고 경고만 남는다 (Task 1, Task 2).

---

### Task 1: 이미지·마스크 raw 캐시 모듈

**Files:**
- Create: `app/core/image_cache.py`
- Modify: `app/core/project.py` (`Project.cache_dir` 프로퍼티, 모듈 함수 `cache_dir()`)
- Modify: `.gitignore` (`projects/*/cache/` 추가)
- Test: `tests/test_image_cache.py`

**Interfaces:**
- Consumes: `app.core.project.cache_dir() -> Path`(이 Task에서 추가, `images_dir()` 와 같은 패턴: 프로젝트 없으면 `_fallback() / "cache"`); 마스크 렌더러는 호출자가 인자로 넘긴다(`render_mask: Callable[[Path, int, int], PIL.Image.Image]`, 기존 `dataset._render_mask(ann_path, w, h)` 시그니처).
- Produces:
  - `get_arrays(img_path: Path, ann_path: Path, render_mask: Callable[[Path, int, int], Image.Image], cache_dir: Path | None = None) -> tuple[np.ndarray, np.ndarray]` — `(H×W×3 uint8 RGB, H×W uint8 mask)` 을 `mmap_mode="r"` 로 반환. 캐시 없음/무효 시 디코딩해 생성. **생성·읽기 실패(디스크 부족, 권한 등) 시 `CacheUnavailable` 을 raise** (호출자가 폴백).
  - `class CacheUnavailable(Exception)`
  - `clear_cache(cache_dir: Path | None = None) -> int` — 캐시 폴더의 `*.npy`/`*.meta.json` 삭제, 삭제한 파일 수 반환. `cache_dir` 가 None 이면 `project.cache_dir()`.

- [ ] **Step 1: 실패하는 테스트 작성** — `tests/test_image_cache.py` (임시 폴더에 작은 PNG·JSON 생성, 렌더러는 `dataset._render_mask` 사용)
  - `test_get_arrays_matches_pil_decode`: 반환 RGB 가 `np.array(Image.open(p).convert("RGB"))` 와, 마스크가 `np.array(_render_mask(ann, w, h))` 와 `np.array_equal`; 반환 배열이 `np.memmap` 인스턴스.
  - `test_second_call_does_not_decode`: 첫 호출 후 `render_mask` 를 호출 횟수 세는 래퍼로 교체해 재호출 → 호출 0회.
  - `test_invalidated_when_annotation_mtime_changes` (Review Focus 2): ann 파일 내용·mtime 변경 후 재호출 → 새 마스크 반영, `render_mask` 1회 호출.
  - `test_invalidated_when_image_changes`: 이미지 교체(크기 다름) 후 재호출 → 새 shape.
  - `test_partial_cache_is_regenerated` (Review Focus 1): 생성된 `.img.npy` 를 절반 크기로 잘라 쓰거나 `.meta.json` 만 삭제한 뒤 재호출 → 예외 없이 올바른 배열, 이후 정상 캐시.
  - `test_concurrent_creation_is_safe` (Review Focus 4): 같은 이미지를 `threading` 4개가 동시에 `get_arrays` → 모두 같은 올바른 배열(`np.array_equal`)을 얻고 예외 없음.
  - `test_unwritable_cache_dir_raises_cache_unavailable` (Review Focus 5): `cache_dir` 로 일반 파일 경로를 넘기면 `CacheUnavailable`.
  - `test_clear_cache_removes_files`: 생성 후 `clear_cache()` 가 0보다 큰 수를 반환하고 폴더에 `.npy` 가 없음.

- [ ] **Step 2: 테스트가 실패함을 확인** — Run: `C:\Users\Feel\anaconda3\python.exe -m pytest tests/test_image_cache.py -v` → Expected: FAIL(`ModuleNotFoundError: app.core.image_cache`).

- [ ] **Step 3: 구현** — `app/core/image_cache.py`, `project.py`, `.gitignore`.
  - 파일명: `<img_path.name>.img.npy`, `<img_path.name>.mask.npy`, `<img_path.name>.meta.json`(한글 파일명 허용). 메타 = `{"img_mtime_ns","img_size","ann_mtime_ns","ann_size","h","w"}`.
  - 유효 판정: 메타 존재 + 현재 stat 과 일치 + 두 `.npy` 의 `np.load(mmap_mode="r")` shape 가 `(h,w,3)`/`(h,w)`. 하나라도 어긋나면 재생성.
  - 생성: `Image.open(...).convert("RGB")` → `np.asarray`, `render_mask(ann, w, h)` → `np.asarray`. 각 배열은 임시 파일(`*.tmp.<pid>.<thread id>`)에 `np.save` 후 `os.replace`, **메타는 마지막에** 같은 방식으로 기록(메타가 있으면 배열이 완전하다는 보장). 동시 생성은 마지막 `os.replace` 승자의 결과가 유효하면 충분(내용이 동일).
  - `OSError`/`ValueError` 는 `CacheUnavailable` 로 감싸 raise. `ponytail:` 주석 — 캐시 락 없음(동일 내용 덮어쓰기라 안전), 이미지 삭제 후 남은 캐시는 `clear_cache()` 로만 정리.

- [ ] **Step 4: 테스트 통과 확인** — Run: `C:\Users\Feel\anaconda3\python.exe -m pytest tests/test_image_cache.py -v` → Expected: 8 passed.

- [ ] **Step 5: 커밋**
```bash
git add app/core/image_cache.py app/core/project.py .gitignore tests/test_image_cache.py
git commit -m "perf: 이미지·마스크 raw memmap 캐시 모듈 (학습 속도 개선 1/5)"
```

---

### Task 2: SegmentationDataset 캐시 연동 + 검증 세트 메모리 캐시

**Files:**
- Modify: `app/core/dataset.py` (`SegmentationDataset.__init__`, `__getitem__`, `_load_cached` 주변)
- Test: `tests/test_dataset_cache.py`

**Interfaces:**
- Consumes: `image_cache.get_arrays(img_path, ann_path, render_mask, cache_dir=None)`, `image_cache.CacheUnavailable`, `dataset._render_mask(ann_path, w, h)` (Task 1).
- Produces: `SegmentationDataset(..., use_cache: bool = True)` — 기본 True. `use_cache=False` 는 기존 PIL 디코딩 경로를 **그대로** 유지(비교 기준·폴백). 출력 계약(`(float tensor 3×H×W, long tensor H×W)`)과 `num_pairs`, `_pairs`, `_patches_per_img` 는 불변.

- [ ] **Step 1: 실패하는 테스트 작성** — `tests/test_dataset_cache.py` (`project.set_current` 로 임시 프로젝트, 이미지 3장: 512 이상 2장 + 패치보다 작은 1장 + RGBA 1장, 폴리곤·브러시 어노테이션 포함; 아래 `ds(use_cache)` 는 같은 인자로 두 데이터셋 생성)
  - `test_random_crop_patches_identical_to_legacy`: 모드 `random_crop`, `defect_sample_prob=0.7`; 각 idx 에 대해 `random.seed(k)` 후 `legacy[idx]`, `random.seed(k)` 후 `cached[idx]` → 이미지·마스크 텐서 `torch.equal`. idx 를 두 데이터셋 전체 범위에서 30개 이상.
  - `test_center_crop_and_resize_identical_to_legacy`: `center_crop`, `resize` 모드 각각 모든 idx `torch.equal`.
  - `test_small_image_and_rgba_identical_to_legacy` (Review Focus 3): 패치보다 작은 이미지(resize 폴백)·RGBA 이미지의 출력이 legacy 와 `torch.equal`.
  - `test_augment_fn_receives_same_arrays`: `augment_fn` 이 받는 `image`/`mask` numpy 배열이 legacy 와 같다(`augment_fn` 을 기록용 람다로 교체).
  - `test_resize_mode_is_memoized_per_image`: `resize` 모드에서 같은 idx 를 두 번 읽으면 `image_cache.get_arrays` 호출은 1회(monkeypatch 카운터) — 검증 세트 메모리 캐시. 단 `augment_fn` 이 있으면 메모이즈하지 않는다.
  - `test_cache_unavailable_falls_back_to_legacy` (Review Focus 5): `image_cache.get_arrays` 를 `CacheUnavailable` raise 로 monkeypatch → 출력이 legacy 와 `torch.equal`, 예외 없음, 경고 로그 1회.
  - `test_annotation_edit_during_training_is_picked_up` (Review Focus 2): 어노테이션 파일을 수정(mtime 갱신) 후 같은 idx 를 읽으면 새 마스크가 반영된다(`resize` 메모이즈는 `use_cache` 경로에서 mtime 이 바뀌면 무효화).

- [ ] **Step 2: 테스트가 실패함을 확인** — Run: `C:\Users\Feel\anaconda3\python.exe -m pytest tests/test_dataset_cache.py -v` → Expected: FAIL(`use_cache` 인자 없음).

- [ ] **Step 3: 구현** — `dataset.py`.
  - `__getitem__`: `use_cache` 일 때 `image_cache.get_arrays(...)` 로 `(img_arr, mask_arr)` 를 얻어 PIL 대신 numpy 로 처리. 크롭은 `img_arr[y0:y0+th, x0:x0+tw]` 슬라이싱(좌표 결정 `_crop_pos` 와 RNG 호출 순서는 **절대 바꾸지 않는다**), 이후 `np.ascontiguousarray` 로 복사해 augment·텐서 변환. resize/폴백 경로는 `Image.fromarray(arr)` 후 기존 `.resize(..., Image.BILINEAR / NEAREST)` 호출을 그대로 사용(동일 픽셀).
  - `resize` 모드 + `augment_fn is None` 이면 `{img_path: (mtime_ns 쌍, img_np, mask_np)}` 딕셔너리에 리사이즈 결과 보관(검증 세트용, 이미지 수가 적어 크기 제한 없음 — `ponytail:` 주석: 검증 이미지 수×0.8MB, 수천 장이면 상한 필요).
  - `CacheUnavailable` 은 첫 발생 시 `log.warning` 1회 후 인스턴스 플래그로 이후 legacy 경로 사용.
  - 기존 `_load_cached`, `_cache_budget` 관련 코드는 폴백용으로 유지(삭제 금지).

- [ ] **Step 4: 테스트 통과 확인** — Run: `C:\Users\Feel\anaconda3\python.exe -m pytest tests/test_dataset_cache.py tests/test_image_cache.py tests/test_training_performance.py -v` → Expected: 전부 passed.

- [ ] **Step 5: 속도 확인(스크래치, 커밋 안 함)** — `D:\bench_seg\proj` 에서 `use_cache` True/False 로 `ds[i]` 200회 평균 시간을 출력하는 스크립트를 스크래치에서 실행. Expected: 캐시 생성 후 패치당 시간이 legacy 대비 한 자릿수 ms(숫자는 Task 6 보고에 인용).

- [ ] **Step 6: 커밋**
```bash
git add app/core/dataset.py tests/test_dataset_cache.py
git commit -m "perf: SegmentationDataset 이 raw 캐시에서 패치만 읽도록 변경 (학습 속도 개선 2/5)"
```

---

### Task 3: 데이터 로딩 은닉 — 실측 후 결정

Task 2 후 GPU epoch 에서 데이터 대기 비중이 남는지 실측하고, 남으면 학습 스텝과 겹친다. 이 Task 는 **측정 규칙으로 결정**한다.

**Files:**
- Create: `scripts/bench_training.py` (벤치 하네스 — Task 6 에서도 사용)
- Modify: `app/core/trainer.py` (조건부)
- Test: `tests/test_prefetch.py` (조건부)

**Interfaces:**
- Consumes: `TrainerWorker(model, cfg, num_classes, ckpt_prefix, model_source)`, 학습 로그 `epoch N train=… | data=…s train=…s val=…s …` 줄(기존 로그 형식 그대로 파싱).
- Produces: `scripts/bench_training.py` CLI — `python scripts/bench_training.py --project <dir> --device cuda|cpu --patches N --epochs E [--workers W] [--tag T] [--out file.json]` → 에폭별 `data/train/val/total` 초와 batch 수를 JSON 으로 출력. 조건부 산출물: `trainer._prefetch(loader: Iterable, depth: int = 2) -> Iterator` (백그라운드 스레드 큐).

- [ ] **Step 1: 벤치 하네스 작성** — 스크래치 `bench.py`(이미 동작 확인됨: 프로젝트 열기 → `TrainerWorker.run()` 동기 실행 → 로그 파싱 → JSON)를 `scripts/bench_training.py` 로 옮기고 `--project`, `--out` 인자 추가. 프로젝트의 `projects/*/` 데이터를 지우지 않도록 `checkpoint_every` 를 크게 하고 `ckpt_prefix=f"bench_{tag}"` 파일은 종료 시 삭제.

- [ ] **Step 2: Task 2 반영 코드로 GPU 측정** — Run: `C:\Users\Feel\anaconda3\python.exe scripts/bench_training.py --project D:\bench_seg\proj --device cuda --patches 10 --epochs 3 --tag after_cache --out <scratch>/after_cache_gpu.json` (첫 epoch 는 캐시 생성 시간이 섞이므로 epoch 2·3 평균 사용). 출력 표에 epoch 별 `data`, `train`, `val`, `total` 기록. 같은 명령에 `--workers 2 --tag after_cache_w2` 를 추가로 실행해 `workers=0` 과 비교한다(Windows 재spawn·메모리 비용 때문에 기본값 변경은 `total` 이 10% 이상 줄고 오류가 없을 때만 Task 6 에서 보고하며, 이 계획에서는 기본값을 바꾸지 않는다).

- [ ] **Step 3: 결정 규칙 적용** — epoch 2·3 평균에서 `data / total ≥ 5%` 이면 Step 4~6 진행, 미만이면 "은닉 불필요: data 비중 X%" 를 `docs/superpowers/specs/2026-11-30-training-speed-design.md` 결과 절에 남기고 Step 7(커밋: 하네스만)로 이동.

- [ ] **Step 4(조건부): 실패하는 테스트** — `tests/test_prefetch.py`: `test_prefetch_preserves_order_and_items`(리스트 입력 → 같은 순서·같은 항목), `test_prefetch_propagates_exception`(제너레이터가 중간에 예외 → 소비자에게 같은 예외), `test_prefetch_early_stop_releases_thread`(소비자가 중간에 break → 스레드 종료, 5초 내 `threading.active_count()` 원복). Run → FAIL.

- [ ] **Step 5(조건부): 구현** — `trainer._prefetch(loader, depth=2)`: 데몬 스레드가 `iter(loader)` 를 소비해 `queue.Queue(depth)` 에 넣고, 소비자는 센티넬까지 꺼낸다. 예외는 큐로 전달해 재raise, 종료/중단 시 `threading.Event` 로 스레드 정지. `_train` 의 학습 루프 `for batch_idx, (images, masks) in enumerate(train_loader)` 가 `_prefetch(train_loader)` 를 쓰도록 변경(`len(train_loader)` 는 그대로 사용). 중지 요청(`_stop`) 응답성과 BUG-026 분기는 바뀌면 안 된다 — `tests/test_training_performance.py` 의 stop 관련 테스트가 통과해야 한다.

- [ ] **Step 6(조건부): 통과 + 재측정** — Run: `C:\Users\Feel\anaconda3\python.exe -m pytest tests/test_prefetch.py tests/test_training_performance.py tests/test_trainer_error_tip.py -v` → passed. Step 2 와 같은 벤치를 `--tag after_prefetch` 로 재실행해 `total` 이 감소했는지 기록(감소가 3% 미만이면 `_prefetch` 변경을 되돌리고 그 사실을 결과 절에 기록).

- [ ] **Step 7: 커밋**
```bash
git add scripts/bench_training.py app/core/trainer.py tests/test_prefetch.py docs/superpowers/specs/2026-11-30-training-speed-design.md
git commit -m "perf: 벤치 하네스 추가 및 데이터 로딩 은닉 결정 (학습 속도 개선 3/5)"
```
(조건부 파일이 없으면 해당 경로는 `git add` 에서 제외한다.)

---

### Task 4: GPU 연산 레이아웃 — 스파이크 후 채택 결정

fp16 에서 BatchNorm 이 NHWC 로 13배 느리고 합성곱은 NHWC 가 20~25% 빠르다는 실측(스펙)을 이용해, 합성곱만 NHWC 로 쓰는 하이브리드가 순이득인지 확인한다. **순이득이 없으면 코드를 넣지 않는다.**

**Files:**
- Create(스크래치, 커밋 안 함): `<scratch>/gpu_hybrid.py`
- Create(조건부): `app/core/perf_layout.py`
- Modify(조건부): `app/core/trainer.py` (모델 `.to(device)` 직후 한 곳)
- Test(조건부): `tests/test_perf_layout.py`

**Interfaces:**
- Consumes: 실제 `attention_unet` 프리셋 모델(`load_from_code(load_preset_code("attention_unet"), num_classes=2)`), fp16 AMP + GradScaler 학습 스텝(`trainer._train` 의 스텝과 동일 구성).
- Produces(조건부): `apply_conv_channels_last(model: nn.Module) -> nn.Module` — `Conv2d`/`ConvTranspose2d` 가중치만 `channels_last` 로 바꾸고 `BatchNorm2d` 는 NCHW 를 유지하도록 forward pre/post hook 으로 입력·출력을 `contiguous()`/`channels_last` 로 변환한다. `maybe_apply_gpu_layout(model, device, use_amp, sample_batch: tuple[Tensor, Tensor]) -> bool` — CUDA+AMP 일 때만 NCHW vs 하이브리드를 각 6스텝 실측해 8% 이상 빠르면 적용하고 True, 아니면 원상복구 False. 예외 발생 시 원상복구 후 False.

- [ ] **Step 1: 스파이크 작성·실행** — `gpu_hybrid.py`: 실제 모델·실제 학습 스텝(fp16 autocast + GradScaler + Adam, batch 4, 512²)을 (a) NCHW 현재, (b) `model.to(channels_last)` 전체, (c) 하이브리드(위 hook 방식)로 각 60스텝 측정(`gpu_floor.py` 와 같은 워밍업 12스텝). 추가로 (c) 의 첫 스텝 loss 가 (a) 와 `rtol=1e-3` 내 일치하는지(같은 시드·같은 입력) 출력. Run: `C:\Users\Feel\anaconda3\python.exe <scratch>/gpu_hybrid.py` 후 표를 결과 절에 기록.

- [ ] **Step 2: 결정 규칙** — (c) 가 (a) 대비 ms/batch 8% 이상 개선 **그리고** loss 일치면 Step 3~6 진행. 아니면 "하이브리드 레이아웃 미채택(측정: a=X ms, c=Y ms)" 을 설계서 결과 절에 기록하고 Step 7 로 이동(코드 변경 없음).

- [ ] **Step 3(조건부): 실패하는 테스트** — `tests/test_perf_layout.py` (CPU 에서 가능한 것만, 작은 합성 모델 `Conv2d→BatchNorm2d→ReLU→ConvTranspose2d`): `test_hybrid_output_matches_original`(같은 입력·같은 가중치에서 출력 `torch.allclose(atol=1e-5)`), `test_conv_weights_channels_last_and_bn_stays_contiguous`, `test_maybe_apply_returns_false_on_cpu`(device CPU 면 모델 불변 False), `test_maybe_apply_restores_on_exception`(실측 함수가 예외 → 원래 메모리 포맷으로 복구).

- [ ] **Step 4(조건부): 실패 확인** — `pytest tests/test_perf_layout.py -v` → FAIL.

- [ ] **Step 5(조건부): 구현** — `perf_layout.py`, `trainer._train` 의 `model = self._model.to(device)` 뒤에 `maybe_apply_gpu_layout(...)` 호출(`sample_batch` 는 첫 학습 배치를 쓰지 않고 `torch.randn` 합성 배치 사용 — 데이터 로더 소비 금지). 적용 결과를 `log.info("GPU 레이아웃: …")` 로 기록. 체크포인트 `state_dict` 키/모양은 바뀌지 않아야 한다(저장 후 NCHW 모델에 `load_state_dict(strict=True)` 테스트 추가).

- [ ] **Step 6(조건부): 통과 + 종단 재측정** — `pytest tests/test_perf_layout.py tests/test_training_performance.py -v` passed, 그리고 Task 3 Step 2 와 같은 GPU 벤치를 `--tag after_layout` 로 실행해 `train` 시간 감소를 기록. 감소가 8% 미만이면 되돌리고 미채택으로 기록.

- [ ] **Step 7: 커밋**
```bash
git add docs/superpowers/specs/2026-11-30-training-speed-design.md app/core/perf_layout.py app/core/trainer.py tests/test_perf_layout.py
git commit -m "perf: GPU 합성곱 레이아웃 실측 결과 반영 (학습 속도 개선 4/5)"
```
(미채택이면 설계서 결과 절만 커밋: `docs: GPU 하이브리드 레이아웃 미채택 실측 기록`.)

---

### Task 5: CPU 연산 후보 — 스파이크 후 채택 결정

CPU 는 연산 한계(학습 93%)라 24시간 목표(4.6배)는 어렵다. 결과 동일 후보를 실측해 채택 기준(5%)을 넘는 것만 넣는다.

**Files:**
- Create(스크래치, 커밋 안 함): `<scratch>/cpu_cands.py`
- Modify(조건부): `app/core/trainer.py` (CPU 분기 한 곳)
- Test(조건부): `tests/test_cpu_tuning.py`

**Interfaces:**
- Consumes: 실제 `attention_unet` 모델·fp32 학습 스텝(CPU 에서는 AMP 비활성, `should_use_amp` 가 False), batch 4, 512².
- Produces(조건부): 채택된 설정만 반영하는 `trainer` 내부 함수 `_tune_cpu(model: nn.Module, device: torch.device) -> None` (CPU 일 때만 동작; 스레드 수·메모리 포맷 등).

- [ ] **Step 1: 스파이크 실행** — `cpu_cands.py` 가 같은 모델·같은 입력으로 학습 스텝 6회(워밍업 2회 제외)를 다음 후보별로 측정해 표로 출력한다: (a) 현재(`torch.get_num_threads()` 기본), (b) `torch.set_num_threads(n)` n ∈ {6, 8, 10, 12}, (c) 모델·입력 `channels_last`, (d) (b)의 최선 + (c). 각 후보의 첫 스텝 loss 가 (a) 와 `rtol=1e-3` 일치하는지도 출력. (`torch.compile`·IPEX·bf16 은 대상 아님 — 사용 불가/규칙 위반.)

- [ ] **Step 2: 결정 규칙** — (a) 대비 5% 이상 빠르고 loss 가 일치하는 후보만 채택. 없으면 "CPU 결과동일 후보 미채택(측정표)" 를 결과 절에 기록하고 Step 5 로 이동.

- [ ] **Step 3(조건부): 실패하는 테스트** — `tests/test_cpu_tuning.py`: `test_tune_cpu_is_noop_on_cuda`(device cuda 객체 → 모델·스레드 수 불변), `test_tune_cpu_applies_selected_setting`(채택된 설정이 반영: 예 스레드 수 또는 메모리 포맷), `test_tune_cpu_preserves_state_dict_shapes`.

- [ ] **Step 4(조건부): 구현·통과** — `_tune_cpu` 를 `_train` 의 모델 디바이스 이동 직후에 호출. Run: `pytest tests/test_cpu_tuning.py tests/test_training_performance.py -v` → passed. 이후 `--device cpu --patches 2 --epochs 2 --tag after_cpu` 로 재측정해 `train` 시간 감소를 기록.

- [ ] **Step 5: 커밋**
```bash
git add docs/superpowers/specs/2026-11-30-training-speed-design.md app/core/trainer.py tests/test_cpu_tuning.py
git commit -m "perf: CPU 연산 후보 실측 결과 반영 (학습 속도 개선 5/5)"
```
(조건부 파일이 없으면 제외, 미채택이면 `docs:` 커밋.)

---

### Task 6: 전/후 최종 벤치와 보고

**Files:**
- Modify: `docs/superpowers/specs/2026-11-30-training-speed-design.md` (결과 절 추가)
- Test: 없음(측정 Task)

**Interfaces:**
- Consumes: `scripts/bench_training.py`(Task 3), 기준선 코드 = `HEAD` 8047749 스냅샷(`git archive HEAD app` 로 스크래치에 풀어 `--src` 로 사용하거나 `git stash`/체크아웃 없이 별도 워크트리 사용), 신규 코드 = 이 브랜치.
- Produces: 결과 절의 최종 표(아래 완료 기준).

- [ ] **Step 1: 같은 조건으로 전/후 측정** — GPU: `--patches 10 --epochs 3`(epoch 2·3 평균), CPU: `--patches 2 --epochs 2`, 기준선(HEAD)·신규 각각 실행. 전/후 모두 `num_workers=0`(앱 기본).
- [ ] **Step 2: GPU 실제 설정 1 epoch 실측** — 신규 코드로 `--patches 50 --epochs 2`(epoch 2 사용, 캐시 이미 생성 상태). 기준선도 동일 설정 1 epoch(`--epochs 1`, 약 6분 예상)을 실측해 환산치(Task 6 Step 1 의 `ms/batch × 1000`)와 오차를 기록.
- [ ] **Step 3: 100 epoch 환산 표 작성** — `epoch당 시간 × 100` 으로 계산하고 "환산치"임을 명시. 표 열: 구간(data/train/val), epoch당(초), 100 epoch(시간), 목표, 달성 여부. CPU 는 4.6배 개선 대비 실제 배율을 쓴다.
- [ ] **Step 4: 패치 동일성·테스트 재확인** — Run: `C:\Users\Feel\anaconda3\python.exe -m pytest tests -x -q` → 전체 통과(알려진 BUG-049류 오염이 있으면 격리 실행 결과를 함께 기록).
- [ ] **Step 5: 미달 시 보고 문안** — 목표 미달이면 어떤 결과영향 방법이 남았는지(해상도·패치 수·bf16 등)를 수치 근거와 함께 "제시만" 하고 적용하지 않는다.
- [ ] **Step 6: 벤치 캐시 삭제** — `D:\bench_seg\proj\cache` 를 `clear_cache()` 또는 폴더 삭제로 제거하고, 필요하면 `D:\bench_seg` 전체 삭제는 **리더에게 확인 후** 한다. `projects/nok` 의 사용자 데이터에는 캐시를 만들지 않았음을 확인.
- [ ] **Step 7: 커밋** — `git add docs/superpowers/specs/2026-11-30-training-speed-design.md && git commit -m "docs: 학습 속도 개선 전/후 실측 결과"`.

---

### Task 7: 버전 점검·문서

**Files:**
- Modify: `release.ini`, `docs/CHANGELOG.md`, `docs/AI_MODEL.md`(캐시 폴더 설명 한 단락), `docs/roadmap.md`(학습 속도 항목 상태 갱신)
- Test: `scripts/generate_version_info.py` 로 메타데이터 검증

**Interfaces:**
- Consumes: 앞 Task 결과(채택/미채택 목록).

- [ ] **Step 1: 버전 점검** — 호환 성능 개선 → PATCH. 아직 릴리스되지 않은 같은 버전에 포함되지 않았다면 `release.ini` 의 `version` 을 1.13.3 → 1.13.4 로 올린다.
- [ ] **Step 2: CHANGELOG** — `docs/CHANGELOG.md` 에 `v1.13.4` 제목으로 요청 원문("train 속도 개선, 같은 학습 전/후 수치 보고"), 구현 내용(raw 캐시, 채택/미채택 연산 후보), 실측 전/후 표(결과 절 인용)를 기록.
- [ ] **Step 3: 메타데이터 검증** — Run: `C:\Users\Feel\anaconda3\python.exe scripts/generate_version_info.py` → 오류 없이 종료, 출력 버전이 1.13.4.
- [ ] **Step 4: 문서** — `docs/AI_MODEL.md` 에 `projects/<name>/cache/` 설명(용도·크기·삭제 방법: 폴더 삭제 또는 `image_cache.clear_cache()`)을 추가, `docs/roadmap.md` 의 속도 항목을 `Edit` 로 갱신.
- [ ] **Step 5: 커밋** — `git add release.ini docs/CHANGELOG.md docs/AI_MODEL.md docs/roadmap.md && git commit -m "docs: v1.13.4 학습 속도 개선 버전·문서 갱신"`. 태그(`git tag -a v1.13.4`)와 push 는 **verifier 통과 후 리더가** 사용자 확인을 받아 진행한다.

---

## Self-Review 기록

- 스펙 커버리지: 캐시(Task 1·2), 검증 세트 캐시(Task 2), 데이터 은닉·workers(Task 3 — workers>0 비교는 Task 3 Step 2 벤치에 `--workers` 인자로 가능, 기본값 변경은 이 Task 의 측정에서 이득이 확인될 때만), GPU 연산(Task 4), CPU 연산(Task 5), 전/후 보고·환산 대조·캐시 삭제(Task 6), 버전(Task 7). 폴백/가드레일은 Task 1·2.
- 타입 일관성: `get_arrays`/`CacheUnavailable`/`clear_cache`(Task 1)와 Task 2 사용처 시그니처 일치. `maybe_apply_gpu_layout`/`apply_conv_channels_last`/`_tune_cpu` 는 해당 Task 안에서만 정의·사용.
- 열린 점(구현자 판단): 캐시 파일명 세부, 스레드/큐 구현 세부, hook 구현 세부.
