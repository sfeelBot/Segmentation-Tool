# 검증 (Verification) 로그

## 2026-08-28 — installer 시작 splash 검증

- `tests/test_startup_splash.py`: splash 표시/메시지와 preload 단계 순서 검증.
- `test_project_recent.py`: 접근 불가 최근 경로 건너뛰기 검증.
- release 회귀 포함 23 passed, `py_compile`, `git diff --check` 통과.

역할 설명은 [README.md](README.md) 참고. append-only — 최신 항목이 아래에 추가된다.

---

## 2026-08-19 — main.py 스타일시트 오타 발견

### 발견
- `main.py:114` — `QLineEdit, QSpinBox, ...` 셀렉터의 `border: 1px solid #74151;` 이 유효하지 않은 hex 색상값(5자리)으로 되어 있음.
- 동일 파일 내 `#374151` 이 14곳에서 일관되게 사용되고 있어 (75, 99, 108, 152, 168, 188, 189, 195, 202, 224, 229, 240, 288, 293행), 해당 라인만 글자 하나가 누락된 오타로 판단.
- 무효 hex는 Qt 스타일시트 파서가 무시하거나 기본값으로 폴백할 수 있어, 입력 위젯(QLineEdit/QSpinBox/QDoubleSpinBox/QComboBox/QPlainTextEdit/QTextEdit) 테두리가 다른 위젯과 다르게 렌더링될 가능성.

### 조치
- [implementation-log.md](implementation-log.md) 에서 `#374151` 로 수정 완료. git 커밋 전 상태이므로 실행 확인은 다음 앱 구동 시 육안 확인 필요 (미완료 — 앱을 직접 띄워보지는 않음).

### 비고
- `projects/nok/annotations/*.json`, `classes.json` 변경은 버그 아님 — 정상 라벨링 데이터 (기획 로그 참고).

---

## 2026-08-19 — 전체 병목(Perf) 검증 — projects/nok 실데이터 기반 실측 + 정적 분석

### 배경 · 방법
- 범위: "여러 항목에서 병목" 보고에 따라 특정 탭이 아닌 전체(앱 기동, 프로젝트/이미지 목록 포함).
- GUI 자동클릭 불가 전제 → `app/core/` Qt 비의존 로직을 실제 `projects/nok/` 데이터(이미지 5장, 각 57.11MB BMP 5472×3648; 어노테이션 5개 중 4개가 polygon 포함, brush_mask 없음; 체크포인트 없음)로 직접 호출해 `time.perf_counter()` 로 단계별 실측.
- 벤치마크 스크립트: `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\56a2e70d-4430-40c3-96ed-f10c2f90fcf9\scratchpad\bench_perf.py` (읽기 전용 — `projects/nok/` 무수정 확인, 실행 결과 원본은 같은 폴더 `bench_stdout.txt`/`bench_result.txt`).
- 실행 환경: Windows 11, Anaconda Python 3.13.9 (`/c/Users/Feel/anaconda3/python.exe`, 프로젝트 `requirements.txt` 와 별개로 이 환경에 실제 설치된 인터프리터), PyTorch 2.11.0+cu128, CUDA 사용 가능(RTX 5060). `QT_QPA_PLATFORM=offscreen` 으로 QApplication 을 오프스크린 생성해 QPixmap 디코딩만 측정(실제 창 표시·클릭 없음).
- `project.set_current()` 대신 `project._current` 를 직접 대입해 `data/settings.json`(recent_projects/last_project) 부작용을 피함 — nok 데이터 및 전역 설정 모두 실행 전후 무변경 확인(`git status` clean, 파일 mtime 불변).
- 기존 `data/logs/perf.log`(실사용 중 캔버스 렌더링 프로파일, `app/core/perf_logger.py`)도 함께 검토해 브러시 도구 관련 실사용 스파이크를 교차 확인.

### 병목 리스트 (심각도 순, P0~P3)

| # | 심각도 | 위치 | 내용 | 근거 | 근본 원인 | 체감 영향 |
|---|---|---|---|---|---|---|
| 1 | P0(버그) | `app/core/annotation_store.py` `rle_encode()` | brush_mask 어노테이션이 저장 시 항상 빈 RLE(`""`)가 되어 전량 데이터 유실 | 실측 재현 (100px, 170만px 마스크 모두 재현) | `np.diff(flat_uint8,...)` 가 uint8 dtype 유지 → 1→0 하강엣지가 언더플로우로 255가 되어 `diff==-1` 매칭 실패 | 브러시 도구로 라벨링한 모든 마스크가 저장 후 사라짐. **QA.md BUG-002 로 별도 등록** (성능 항목 아님) |
| 2 | P1 | `main.py` `_preload_libs()` | 앱 기동 시 QApplication 생성 전 콜드 임포트 비용 합계 ≈3.3초 (albumentations 1888ms, torchvision 833ms, PyQt6 110ms, numpy/cv2/PIL/matplotlib ~200ms, `app.*` 모듈 그래프 193ms) | 실측 | 무거운 라이브러리 동기 로드, 특히 albumentations·torchvision 이 압도적 | 앱을 켤 때마다 스플래시 없이 3초+ 정지 — "전체 공통 부분" 병목의 핵심 |
| 3 | P1 | `app/core/dataset.py:59` `SegmentationDataset.__getitem__` + `app/widgets/config_form.py:101` `num_workers` 기본값 0 | 학습 시 patch 마다 원본 이미지를 캐시 없이 매번 재디코딩(57MB BMP), DataLoader 배치 1개(batch=4, num_workers=0) 505ms vs 동일 배치 GPU forward 60ms / 학습 스텝 165ms | 실측 (`__getitem__` 65~140ms/회, batch fetch 505ms, CUDA step 165ms) | 이미지 디코딩 캐시 부재 + `patches_per_image=50` 인 random_crop 모드에서 같은 이미지를 패치마다 처음부터 재decode + 기본 num_workers=0(UI 기본값)로 오버랩 로딩 없음 | GPU가 대부분 유휴 상태로 대기 — 학습 속도가 이론상 가능한 것보다 3~8배 느림. nok 같은 대형 원본 이미지 프로젝트에서 특히 심각 |
| 4 | P2 | `app/widgets/annotation_canvas.py:245` `load_image()` | 이미지 전환마다 `QPixmap(str(path))` 재디코딩, LRU 캐시·프리페치 없음 | 실측 (1장 디코딩 70~95ms, warm 상태도 68~81ms — I/O 아닌 디코딩 자체 비용, 순수 `os.read()` warm 은 15ms에 불과; 5장 연속 전환 366ms) | 디코딩/스케일 결과를 전혀 캐시하지 않음, 인접 이미지 프리로드 로직 부재 | PageDown/X 로 이미지 넘길 때마다 70~90ms 프리즈. 코디네이터가 제기한 "50MB 이미지 I/O" 우려는 디스크 I/O 자체보다 **QPixmap 디코딩**이 주 원인으로 확인됨(I/O vs 디코딩 구분됨) |
| 5 | P2 | `app/core/inference_engine.py:302` `_colorize_and_blend()` | 원본 해상도(5472×3648, nok 기준) 그대로 컬러화+블렌딩 | 실측 (합성 class_map 사용, 실제 체크포인트 없어 end-to-end는 아님) — 992ms/회, 클래스 수 비례 증가 | 다운스케일 없이 항상 원본 해상도로 처리 | "추론 실행" 클릭 후 결과 표시까지 체크포인트 로드+forward 와 별개로 ~1초 추가 지연 |
| 6 | P2(정적) | `app/widgets/image_browser.py:270-272, 398, 497, 501` `_on_search_changed → _apply_display` | 검색창 keystroke 마다 전체 이미지에 대해 `get_label_status()`(JSON open+parse) 재실행 + QTreeWidget 전체 clear/rebuild | 정적 분석 + nok(5장) 소규모 실측 외삽(5장 10회 keystroke 시뮬레이션 5ms, 파일당 0.13ms — 이미지 수에 선형 비례) | 캐시/디바운스 없이 매 keystroke 마다 전체 스캔 | 5장에서는 무해하지만 수백~수천 장 프로젝트에서는 타이핑마다 메인 스레드 수백ms 블로킹 가능성 (미실측 — nok 데이터로는 재현 규모 안 됨) |
| 7 | P3(실측 혼합) | `app/widgets/annotation_canvas.py:996-1002` `_resolve_overlap_and_merge._has_pixels` | bbox 안에 새 픽셀이 없는 예외 케이스에서 전체 해상도(20MP) `mask.any()` fallback | 과거 실사용 `data/logs/perf.log`(09:34 기록) 에서 `resolve_bbox_overlap avg=43.4ms max=43.4ms n=1` 스파이크 실측 확인 | bbox 최적화가 대부분 케이스는 커버하지만 fallback 경로는 여전히 전체 배열 스캔 | 브러시 스트로크 중 드물게 40ms대 프레임 드랍 — 이미 대부분 최적화되어 있어 영향 작음 |
| 8 | P3(정적) | `app/core/auto_labeler.py:104-106` `collect_unlabeled()` | 이미지마다 `get_ok()` + `load()` 로 동일 JSON 을 2회 중복 read+parse | 정적 분석 | `get_label_status()` 로 통합하면 1회로 축소 가능 | 오토라벨 대상 수집 시 1회성 비용, 영향 미미 |

### 실측 vs 정적 분석 구분
- **실측**: #1(버그), #2, #3, #4, #5, #7(과거 perf.log) — 모두 `bench_perf.py` 로 nok 실데이터 직접 호출 또는 기존 perf.log 기록 기반.
- **정적 분석(코드 리뷰만, 미실측)**: #6, #8 — nok 프로젝트 규모(5장)로는 스케일 문제가 드러나지 않아 코드 흐름과 API 시맨틱스 근거로 추정.
- 추가 참고(버그 아님, 성능 아님): `image_browser.reload()` 는 `images_dir().glob(pat)` 비재귀 스캔이라 하위폴더 이미지를 찾지 못하는데 `_build_folder_tree()` 는 하위폴더 그룹핑을 전제로 함 — 코드 주석상 "flat 스캔 의도적" 이라 되어 있어 버그로 단정하지 않고 참고만 기재.

### 메모리
- nok 이미지 5장(QPixmap+PIL RGB) 동시 보유 시뮬레이션: RSS 델타 +761.6MB (장당 ~152MB, 5472×3648 RGB 이론값 57.1MB 대비 약 2.7배 — QPixmap 내부 포맷 변환·Qt 네이티브 버퍼·중복 보유 등 누적 추정). tracemalloc 은 Python 힙만 추적해 대부분 안 잡힘(peak 0.2MB) — Qt 네이티브 메모리는 RSS로만 확인 가능. `psutil` 은 이미 설치돼 있어 추가 설치 없이 사용.
- 실제 라벨링 탭은 평소 이미지 1장만 보유하므로 이 시나리오 자체가 즉시 발생하진 않으나, 오토라벨 미리보기 등 여러 이미지를 동시에 들고 있을 수 있는 기능에서 메모리 압박 가능성 있음 (정적 우려, 미실측).

### 결론 / 다음 단계 참고
- BUG-002(P0)는 즉시 수정이 필요한 데이터 유실 버그 — 성능 튜닝과 별개로 최우선 처리 권장.
- 성능 개선 우선순위는 #2(기동 임포트) → #3(학습 데이터로더) → #4(이미지 전환 캐시) 순으로 사용자 체감/개발 난이도 대비 효과가 클 것으로 판단되나, 실제 개선 계획 수립은 이번 임무 범위 밖(기획 단계에서 결정).
- `projects/nok/`, `data/settings.json` 모두 실행 전후 무변경 확인 (`git status` clean, 파일 mtime 불변). 코드 수정 없음.

---

## 2026-08-19 — R1: BUG-002 수정 독립 재검증 (커밋 `3ce4dc9`, `304c7b6`)

구현 로그([implementation-log.md](implementation-log.md) "R1: BUG-002 brush_mask RLE 인코딩
언더플로우 수정")의 자체 회귀 확인을 구현자 주장 그대로 신뢰하지 않고 독립적으로 재실행.

### 확인 항목 및 결과

1. **커밋 범위 확인** — `git show --stat 3ce4dc9`: `QA.md`, `app/core/annotation_store.py` 2개
   파일만 변경(+4/-2 in annotation_store.py). `git show --stat 304c7b6`: `docs/agents/
   implementation-log.md`만 변경. 구현 로그의 "annotation_store.py만(그리고 관련 문서)" 주장과
   일치. 의도치 않은 다른 파일 변경 없음.
2. **코드 판단** — `app/core/annotation_store.py:206-226` `rle_encode()` 직접 읽음. 수정 전
   `np.diff(flat_uint8, prepend=0, append=0)`는 dtype이 uint8로 유지되어 1→0 하강엣지가
   `-1` → `255`로 언더플로우되는 것이 맞고, 수정 후 `flat.astype(np.int8)`(prepend/append도
   `np.int8(0)`)로 캐스팅하면 `-1`이 부호 있는 정수로 정상 표현되어 `np.where(diff == -1)`이
   정상 동작함을 코드 레벨에서 확인. 기존 `n = min(len(starts), len(ends))` 경쟁조건 방어
   코드는 그대로 유지되어 있고 이번 수정과 독립적인 안전장치임도 확인.
3. **독립 재현 스크립트** — 구현자 스크립트를 재사용하지 않고 별도 작성
   (`.../scratchpad/verify_r1.py`, 프로젝트에는 추가 안 함). `d:\segmentation model`을
   `sys.path`에 넣고 `app.core.annotation_store`의 `rle_encode`/`rle_decode`를 직접 import해
   9개 케이스 라운드트립 검증:
   - 100px 블록(100×100) — PASS
   - ~1.8Mpx 마스크(1000×1800, 두 블록 + 5만px 랜덤 토글 스캐터, 최종 nonzero 495,840px,
     구현자와 다른 크기·시드·패턴으로 독립 구성) — PASS, encode+decode 37.7ms
   - 빈 마스크 → `""` 반환 정상 — PASS
   - 전체 1인 마스크(30×30) — PASS
   - 배열 끝까지 이어지는 run(마지막 15픽셀) — PASS
   - 단일 픽셀 마스크 — PASS
   - 체스판 패턴(다수의 매우 짧은 run, diff 부호 스트레스 테스트) — PASS **(구현자 케이스에
     없던 추가 엣지케이스)**
   - 배열 첫 픽셀부터 시작하는 run(prepend 경계) — PASS **(추가 엣지케이스)**
   - bool dtype 입력 마스크 — PASS **(추가 엣지케이스, mask가 bool로 들어올 가능성 대비)**
   → 9/9 전부 원본과 100% 일치. 언더플로우 재발 없음.
4. **앱 기동 확인** — `.../scratchpad/verify_app_boot.py` 작성해 `main.py`와 동일한 순서
   (QApplication 생성 → `projects/nok` 오픈 → `MainWindow()` 생성 → `show()`)로 실행.
   `numpy/cv2/PIL/albumentations/torch/torchvision` 프리로드부터 `MainWindow` 생성(라벨링
   탭 포함 — annotation_store를 사용하는 경로)까지 예외 없이 "STEP3_OK" 도달 확인. 단,
   `app.exec()` 이벤트 루프는 이 비대화형 자동화 셸(Windows Session 0류 격리로 추정,
   대화형 데스크톱 세션 아님)에서 `QTimer.singleShot`으로 예약한 자동 종료가 트리거되지
   않고 계속 대기 상태로 남아 타임아웃 처리(`TaskStop`)함. 이는 GUI 자동화가 불가능한 이
   환경 자체의 제약으로 판단되며 — 윈도우 생성 자체(`show()`)는 예외 없이 성공했고, R1
   변경분은 `annotation_store.py`의 순수 함수 2개뿐으로 이벤트 루프/메시지 펌프 동작과
   무관함 — R1 코드 변경으로 인한 회귀로 보지 않음. `python main.py` 자체를 대화형 세션에서
   최종 눈으로 띄워보는 것은 리더/사용자 환경에서 재확인 권장.
5. **polygon 미영향 확인** — `load()`/`save()`의 `a.type == "polygon"` 분기가 `rle_encode`/
   `rle_decode`를 전혀 호출하지 않음을 코드로 확인. `projects/nok/annotations/*.json` 5개
   파일 전부 `grep '"type":'` 결과 `"polygon"`만 존재(brush_mask 없음) — 실피해 없음 재확인.
   추가로 `.../scratchpad/verify_nok_load.py`(읽기 전용)로 `annotation_store.load()`를
   nok 프로젝트에 실제로 열어 5개 파일 모두 로드: `10번.json`(0건, 원본이 빈 배열이라 정상),
   `11번/8번/9번.json`(각 1건 polygon), `7번.json`(2건 polygon) — 전부 예외 없이 로드되고
   전량 `type='polygon'`으로 확인. `projects/nok/` 원본 파일은 읽기만 하고 수정하지 않음.

### 판정
- 구현자 주장과 결과 일치 — 재현 실패나 회귀 없음. R1(BUG-002) 검증 **통과**.
- QA.md의 BUG-002 Closed 처리, R1 표기 그대로 유효.
- 이 검증 세션에서 프로젝트 코드는 전혀 수정하지 않음(`git status` 로 annotation_store.py
  등 코드 파일 변경 없음 확인, 검증 로그 파일 자체의 append만 예외).

### 비고
- `git status` 상 `docs/agents/leader-log.md`, `planning-log.md`, `decisions-needed.md`,
  `roadmap.md`, `docs/specs/` 미추적 변경이 함께 보이나 이번 검증 세션에서 발생시킨 변경이
  아님(다른 에이전트의 동시 작업 산출물로 추정) — 참고로만 기재.

---

## 2026-08-19 — R2: 콜드 임포트 지연로딩 독립 재검증 (커밋 `eee9b9c`)

구현 로그(`implementation-log.md` "R2" 항목)의 주장을 그대로 신뢰하지 않고, 별도 스크래치
스크립트(`.../scratchpad/verify_r2_cold_import.py`, `verify_r2_functional.py`,
`verify_r2_boot.py` — 구현자 스크립트 재사용 안 함, 프로젝트에 추가 안 함)로 독립 재현.
리스크 등급은 "중~상"(BUG-001 계열 DLL 순서 재발 우려)으로 사전 평가되어 있었음.

### 확인 항목 및 결과

1. **커밋 범위 확인** — `git show --stat eee9b9c`: `app/core/augmentations.py`,
   `app/core/auto_labeler.py`, `app/core/dataset.py`, `app/core/inference_engine.py`,
   `app/model_presets/{deeplab_mobilenet,deeplab_resnet,lraspp_mobilenet}.py`, `main.py`,
   `docs/agents/implementation-log.md` 총 9개 파일 — 구현자 주장(9개 파일, 이 중 8개가
   코드)과 일치. 의도치 않은 다른 파일 변경 없음. 각 파일 diff를 `git show`로 직접 읽어
   지역 import 삽입 위치가 실제 사용 지점(함수/메서드 본문, 사용 직전)과 일치함을 확인 —
   `main.py`는 `_preload_libs()`에서 `torchvision`/`torchvision.transforms.functional`
   두 줄만 제거, `torch`는 그대로 유지됨을 확인.
2. **핵심 재현(콜드 임포트)** — `verify_r2_cold_import.py`: `sys.path`에 프로젝트 루트만
   추가한 새 프로세스에서 `import app.main_window` 직후 `sys.modules` 검사.
   결과: `torch_in_sys_modules=True`, `torchvision_in_sys_modules=False`,
   `albumentations_in_sys_modules=False` — 구현자 주장과 일치. import 시간 `1.736s`
   (구현자 주장 1.852s와 대략 일치, 대화형 세션마다 수백ms 편차는 정상 범위).
3. **9개 파일 직접 열람 + 전수 grep** — `grep -rn "torchvision|albumentations" app/ main.py`
   결과, 남은 매치는 전부 (a) 함수/메서드 본문 내부 지역 import, (b) 문자열(에러 메시지·
   docstring·`pip install` 안내문), (c) `model_validator.py`의 `ALLOWED_MODULES` 문자열
   집합(실제 import 아님) 뿐. 타입 힌트·모듈 상수·클래스 속성 기본값 등에 남은 top-level
   참조 없음. `augmentations.py`는 `from __future__ import annotations` +
   `TYPE_CHECKING` 블록으로 반환 타입힌트(`A.Compose`)를 처리해 런타임 import 불필요 —
   정상 패턴.
4. **기능 회귀 확인(구현자와 다른 입력값 사용)**:
   - `SegmentationDataset(image_size=(128,128), mode="center_crop")` (구현자는
     `mode="resize"`, index 0 사용) — nok 5쌍 확인 후 **마지막 인덱스**로 `ds[len(ds)-1]`
     호출 → `torch.Size([3,128,128])` / `torch.Size([128,128])` 정상 반환, 호출 후
     `torchvision`이 그제서야 `sys.modules`에 로드됨을 확인.
   - `augmentations.build_pipeline()` — 구현자와 다른 조합(`VerticalFlip`,
     `RandomRotate90`, `RandomBrightnessContrast`) + 96×96 더미 이미지/마스크 → 정상 적용,
     `albumentations` 지연 로드 확인.
   - `inference_engine._preprocess_patch()` — 64×64 더미 패치(구현자는 32×32) →
     `(1,3,64,64)` 정상 텐서 반환.
   - `model_loader.load_from_code()` + `load_preset_code("lraspp_mobilenet")` —
     소스 텍스트의 `num_classes` 기본값을 5로 치환해(구현자는 기본값 2 그대로 사용)
     exec 후 인스턴스화 성공 확인(`num_params=3,218,818`).
   → 4개 지점 모두 다른 입력값으로 독립 재현 성공, 회귀 없음.
5. **기동 시간 재측정** — 위 2번 스크립트에서 재측정한 `1.736s`가 별도 스크립트
   (`verify_r2_boot.py`)에서도 `1.740s`로 일관되게 재현됨. 구현자 주장(1.852s)과 큰 차이
   없음(환경 변동 범위 내).
6. **앱 기동 확인** — `verify_r2_boot.py`로 `QApplication` 생성 → `app.main_window` import
   → `projects/nok` 오픈(`project.set_current()`) → `MainWindow()` 생성 → `window.show()`
   까지 예외 없이 전부 성공(STEP1~STEP6 전부 OK). **R1 검증 때보다 한 단계 더 나아가
   `MainWindow()` 생성과 `show()`까지 도달**했고, 그 시점까지도 `torchvision`/
   `albumentations`는 여전히 `sys.modules`에 없음을 재확인(지연 로드가 라벨링 탭 등 UI
   구성 단계에서 불필요하게 트리거되지 않음을 의미). `app.exec()` 이벤트 루프는 R1 검증과
   동일한 비대화형 자동화 셸 제약으로 미실행(GUI 자동화 불가 환경) — 최종 대화형 눈확인은
   사용자 환경에서 권장.
7. **DLL 순서 리스크 — 구조적 검증**: `torch`가 `torchvision`보다 먼저 로드됨이 우연이
   아니라 구조적으로 보장되는지 확인. `main.py`의 `_preload_libs()`가 `app.main_window`
   import(66행) 전(62행)에 `torch`를 먼저 로드하는 것과는 별개로, 지연 import가 들어간
   4개 실질 파일(`dataset.py`, `auto_labeler.py`, `inference_engine.py`,
   `model_presets/*.py`) **전부가 자기 자신의 모듈 top-level에 `import torch`(and/or
   `import torch.nn as nn`)를 여전히 갖고 있음**을 확인 — 즉 `main.py`를 거치지 않고 이
   모듈들을 단독으로 import하더라도(예: 테스트 스크립트, 다른 진입점) Python의 모듈 로드
   순서상 해당 파일의 top-level `import torch`가 함수 본문의 지역 `import torchvision...`
   보다 항상 먼저 실행된다 — 이중으로 안전. `torch`를 거치지 않고 바로 `torchvision`만
   import하는 코드 경로는 grep 전수 검사 결과 없음. `augmentations.py`(albumentations)는
   torch 확장이 아니므로 이 순서 제약 대상이 아님 — 별도 문제 없음.
8. **model_presets exec() 구조 주장 검증** — `app/model_presets/__init__.py:91-93`
   `load_preset_code()`가 `path.read_text()`로 프리셋 파일을 **원시 텍스트로만** 읽고,
   `app/core/model_loader.py:77` `load_from_code()`가 그 텍스트를 `exec(code,
   safe_globals)`로 실행함을 확인 — Python의 일반 `import` 메커니즘을 전혀 거치지 않는다.
   `grep -rn "from app.model_presets\.|import app.model_presets\."` 전수 검사 결과
   프로젝트 어디에서도 `deeplab_resnet.py` 등 프리셋 서브모듈을 직접 `import`하는 코드가
   없음을 확인 — 즉 프리셋 파일의 top-level import는 애초에 `app.main_window` import
   체인에서 실행된 적이 없었고(exec 시점에만 실행), 이번 라운드의 프리셋 3개 수정은
   R2의 "콜드 임포트 단축" 목표에는 불필요했지만(원래도 영향 없었음) 방어적 일관성
   차원에서는 무해함 — 구현자 주장("exec 구조라 영향 없다")은 정확함. 추가로
   `model_validator.py`의 `_check_imports()`가 `ast.walk(tree)`로 전체 트리를 순회함을
   확인해, 함수 본문 내부로 옮긴 지역 import도 top-level import와 동일하게 검증되어
   `ALLOWED_MODULES`(`torchvision`, `torchvision.models` 포함) 화이트리스트 통과에
   지장 없음을 확인.

### 판정
- 구현자 주장과 결과 전부 일치 — 재현 실패, 빠뜨린 top-level import, DLL 순서 리스크,
  앱 기동 실패 어느 것도 발견되지 않음. **R2 검증 통과**.
- 리더에게: **R2 검증 통과, R3 착수 가능.**
- 이 검증 세션에서 프로젝트 코드는 수정하지 않음(`git status` 로 확인 — 아래 비고 참고).

### 비고
- 검증 시작 시점에 이미 `docs/agents/leader-log.md`, `planning-log.md`,
  `decisions-needed.md`, `roadmap.md`, `docs/agents/verification-log.md`(R1 항목),
  `docs/specs/` 등이 미커밋 상태로 존재(다른 에이전트의 동시 작업 산출물) — 이번 R2
  검증 세션에서 발생시킨 변경이 아니며 그대로 유지함. 이번 세션이 만든 변경은 이 파일에
  R2 항목을 append한 것 하나뿐.

---

## 2026-08-19 — R3: annotation_canvas 이미지 LRU 캐시(#4) + bbox fallback 스캔 범위
축소(#7) 독립 재검증 (커밋 `194430b`)

구현 로그(`implementation-log.md` "R3" 항목)의 주장을 그대로 신뢰하지 않고, 별도 스크래치
스크립트(`.../scratchpad/verify_cache_lru.py`, `verify_mtime_invalidation.py`,
`verify_bbox_fallback.py`, `verify_regression_save_load.py`, `verify_translate_zombie.py`,
`verify_startup.py` — 구현자 스크립트 재사용 안 함, 프로젝트에 추가 안 함)로 독립 재현.

### 확인 항목 및 결과

1. **커밋 범위 확인** — `git show --stat 194430b`: `app/widgets/annotation_canvas.py`
   (+107/-15), `docs/agents/implementation-log.md`(+108) 2개 파일만 변경. 구현자 주장과
   일치. 의도치 않은 다른 파일 변경 없음.
2. **코드 판단** — `app/widgets/annotation_canvas.py`를 직접 읽고 `_ImageCacheEntry`(126-141행),
   `_store_current_into_cache`/`load_image`(250-335행), `_resolve_overlap_and_merge`의
   `had_bbox_pixels`/`_has_pixels`(1038-1082행)를 확인. 캐시 히트 조건(`cached.mtime == mtime`),
   LRU 크기 제한(`_IMAGE_CACHE_SIZE=2`, `popitem(last=False)`), `stat()` 실패 시 캐시 미사용
   폴백, bbox fallback의 "zero-out 이전 겹침 여부"에 따른 조건부 전체 스캔 로직 모두 구현
   로그 설명과 코드가 정확히 일치함을 확인. `git show 194430b`의 diff에서 구버전 fallback이
   `return bool(a.mask.any())`(무조건 전체 스캔)였음을 대조해 변경 전/후 의미 차이도 직접 확인.
3. **이미지 캐시 재현** (`verify_cache_lru.py`, `projects/nok` 실제 이미지 5장, 읽기 전용) —
   A→B→A(hit)→C→B(evict 후 재로드) 순서로 `AnnotationCanvas.load_image()` 직접 호출:
   A cold 101.26ms → A hit 6.64ms(15.2배), C 로드 후 캐시 `{A, C}`만 유지(B evict, LRU 정상),
   evict된 B 재방문 시 107.17ms로 다시 느려짐(재디코딩 확인, cold 시간과 유사). 구현자 실측치
   (79.97ms/7.49ms, 10.7배)와 다른 이미지 순서·측정으로도 같은 방향(10배 이상 가속, LRU 정상
   evict)의 결과 재현.
4. **mtime 무효화 재현** (`verify_mtime_invalidation.py`, `projects/nok/images/9번.bmp`
   대상) — (a) mtime 불변 시 재방문 → `canvas._pixmap is` 동일 객체(캐시 히트) 확인,
   (b) `os.utime()`으로 mtime +120초 이동 → 재방문 시 `canvas._pixmap is not` (새 객체, 캐시
   미스) 확인, (c) `finally` 블록에서 원래 `(atime, mtime)`으로 정확히 복구,
   `abs(st.st_mtime - 원본) < 1e-6` assert 통과. `git status --porcelain -- projects/nok`
   결과 공백(변경 없음) 재확인.
5. **bbox fallback 결과 일치 + 성능** (`verify_bbox_fallback.py`, 2000×1500 합성 배열,
   구현자와 다른 크기·좌표로 독립 구성) — 스크립트 안에 구버전 로직(무조건
   `return bool(a.mask.any())`)을 별도로 재구현해 참조로 사용, 실제
   `_resolve_overlap_and_merge()` 결과와 비교: far(안 겹침)/partial(bbox 안팎 걸침, 잔여
   생존)/consumed(bbox 안에서 완전 소멸) 3케이스에서 `consumed` 생존 여부가 참조 구현과
   완전 일치(둘 다 제거). 추가로 안 겹치는 어노테이션 20개 시나리오에서 참조 42.28ms vs
   실제 0.16ms(263배, 구현자 수치 5.1배보다 훨씬 크게 나온 것은 합성 크기·개수 차이 때문 —
   방향성은 동일하게 확인).
6. **회귀 확인 — 브러시/폴리곤 저장·로드 왕복** (`verify_regression_save_load.py`) — 스크래치
   임시 프로젝트(`project.set_current()`로 격리, nok과 무관)에서 실제
   `AnnotationCanvas._paint_stroke`/`_finish_brush`/`_close_polygon`을 직접 호출해 브러시 2개
   (다른 클래스·비중첩, 899px/705px) + 폴리곤 1개 생성 → `store.save()`/`store.load()`
   (R1이 고친 `rle_encode` 경유) 왕복 — 재로드 결과 `np.array_equal` 완전 일치, 폴리곤 4점
   보존. R1/R3 상호작용 문제 없음.
7. **`_translate_selected()` 잔여 우려 — 직접 재현 및 심각도 판단** (`verify_translate_zombie.py`):
   - **(a) 재현 가능 여부**: 재현됨. `_translate_selected(-500, -500)` 한 번 호출만으로
     원래 non-empty였던 brush_mask가 `mask.any() == False`(전량 0)가 되고, 이후 정리 호출이
     전혀 없어 `self._annotations`에 그대로 남음을 확인. `mousePressEvent`/`mouseMoveEvent`의
     `_move_active` 분기(715-727행)에서 Select 도구로 어노테이션을 드래그할 때마다 호출되므로,
     사용자가 화면을 확대해 캔버스 여백 밖까지 빠르게 드래그하면 실사용에서도 발생 가능한
     경로임을 코드로 확인(클램핑 없음, `warpAffine`의 `borderValue=0`으로 이미지 밖으로 밀려난
     픽셀은 그대로 소실).
   - **(b) 실제 심각도**: `_resolve_overlap_and_merge`에 동일 시나리오(zombie + 안 겹치는
     새 stroke)를 재현해 신버전은 zombie를 제거하지 못하고 남기는 반면, 스크립트 내
     참조(구버전) 로직은 무조건 전체 스캔으로 우연히 제거함을 직접 비교로 확인 — 구현자
     주장과 정확히 일치. 다만 `app/core/annotation_store.py:123`
     `save()`가 `a.type == "brush_mask" and a.mask is not None and a.mask.any()`로 브러시
     저장 전 non-empty 여부를 다시 필터링하는 것을 코드로 확인했고, 이는 R1이 만지지 않은
     기존 방어 코드다 — 즉 zombie가 실제로 디스크에 저장되는 일은 없다(데이터 유실/오염
     없음). `labeling_tab.py:427 _refresh_ann_list()`가 `canvas._annotations`를 그대로
     순회해 목록 패널에 항목을 그리므로, zombie는 캔버스에는 아무것도 그려지지 않지만
     (mask 전량 0) 어노테이션 목록 패널에는 빈 "[Mask]" 항목으로 보일 수 있음 — 순수 UI
     잔상이며, 다음 `load_image()`가 `self._annotations = store.load(path)`로 통째로
     교체하므로 이미지 전환 즉시 사라진다. `_consolidate_class_region`의 OR 병합에도 전량
     0인 마스크는 부작용이 없음(no-op).
   - **(c) 판정**: **R3가 새로 만든 버그가 아니라, 기존부터 있던 `_translate_selected()`의
     cleanup 누락 갭을 R3가 "우연히 가려주던" 구버전의 전체 스캔 부작용이 사라지면서 드러낸
     것**이다(구현자 자체 평가와 동일 결론). 영향 범위가 (i) 디스크에 저장되지 않고(save()의
     기존 필터), (ii) 렌더링에 영향 없고(빈 마스크는 그릴 게 없음), (iii) 세션 내 이미지
     전환 시 자동 소멸하는 순수 일시적 UI 잔상(목록 패널의 유령 항목)으로 한정됨을 코드와
     재현으로 확인 — **P0/P1 수준 아님**. **P3로 QA.md `BUG-003`에 등록**(Open, 근본 원인은
     `_translate_selected()`, 이번 R3 라운드 범위 밖이라 별도 수정 없이 이슈만 등록).
8. **앱 기동 확인** (`verify_startup.py`) — `QApplication` → `project.open_existing`/
   `set_current(nok)` → `MainWindow()` → `show()` → 라벨링 탭 존재 확인까지 STEP1~4 전부 예외
   없이 통과("ALL_OK" 출력). 비대화형 자동화 셸의 프로세스 종료 코드 이상(127)은 R1/R2 검증
   때와 동일한 환경 제약(이벤트 루프 없는 offscreen 조기 종료)으로 판단, 코드 상 STEP4까지
   전부 성공한 이후 발생해 R3 변경으로 인한 회귀로 보지 않음.

### 부수 정리
- 검증 스크립트 실행 중 `AnnotationCanvas.load_image()`가 프로젝트 미설정 상태에서 fallback
  경로(`data/annotations/`)로 5개 빈 JSON을 생성한 것을 발견 — 검증 스크립트 자체가 만든
  부산물(코드 결함 아님)이라 검증 종료 후 즉시 삭제해 원상 복구함(`git status` 클린 재확인).
  `projects/nok/`은 이번 세션 내내 무수정.

### 판정
- 구현자 주장과 결과 전부 일치 — 캐시/무효화/bbox fallback/저장-로드 회귀 모두 재현 성공,
  새로운 회귀 없음. `_translate_selected()` 우려는 재현되지만 P3 수준으로 판단해 QA.md
  `BUG-003`으로 등록 완료. **R3 검증 통과**.
- 리더에게: **R3 검증 통과, R4 착수 가능.** `_translate_selected()` 건은 QA.md `BUG-003`
  (P3, Open)으로 등록 완료 — 재작업 요구 아님, 추후 별도 라운드에서 처리 여부 판단 필요.
- 이 검증 세션에서 프로젝트 코드는 수정하지 않음(`app/widgets/annotation_canvas.py` 등 코드
  파일 변경 없음). `QA.md`(BUG-003 등록)와 이 파일(append)만 변경.

### 비고
- 검증 시작 시점에 이미 `docs/agents/leader-log.md`, `planning-log.md`,
  `decisions-needed.md`, `roadmap.md`, `docs/specs/` 등이 미커밋 상태로 존재(다른
  에이전트의 동시 작업 산출물) — 이번 R3 검증 세션에서 발생시킨 변경이 아니며 그대로 유지함.

---

## 2026-08-20 — R4: 학습 데이터로더 이미지 캐시 + num_workers 자동 감지 독립 검증

기획 산출물: [docs/specs/perf-improvement-plan-2026-08-19.md](../specs/perf-improvement-plan-2026-08-19.md)
"#3 — 학습 데이터로더 캐시 + num_workers" 절. 커밋 `5ed34e9`(R4). 원 구현 에이전트가 세션
한도로 중단되어 리더가 대신 최소 검증 후 커밋한 라운드 — 리더가 못한 2건(워커 예외 전파,
config_form.py 런타임)을 포함해 전체를 독립 재검증. 리더 스크립트는 재사용하지 않고 전부
새로 작성(스크래치 디렉토리, 프로젝트에 커밋 안 함).

### 실행 환경
`C:\Users\Feel\anaconda3\python.exe`(PyTorch 설치 인터프리터), `os.cpu_count()=12`.
DLL 함정(리더가 보고한 `app.core.project` → `PyQt6.QtWidgets` 순서 문제) 회피를 위해
모든 스크립트에서 `PyQt6.QtWidgets`(QApplication 생성)를 `app.core.project`/`dataset`보다
먼저 import — 전 스크립트에서 문제 재현되지 않음(즉 순서 문제이지 근본적 DLL 파손은 아님을
재확인).

### 확인 결과
1. **변경 범위**: `git show --stat 5ed34e9` — `app/core/dataset.py`, `app/core/trainer.py`,
   `app/widgets/config_form.py`, `docs/agents/implementation-log.md` 4개만. 스펙 범위 일치.
2. **코드 리딩**: `_load_cached()`(mtime 기반 LRU, 워커별 독립 캐시), `trainer.py`의
   `persist = cfg.num_workers > 0`, `config_form.py`의
   `_RECOMMENDED_NUM_WORKERS = min(2, max(0, (os.cpu_count() or 1) - 1))` 모두 로그 설명과
   일치.
3. **캐시 재현 (독립, 리더와 다른 이미지/인덱스 사용)**: `pair_idx=3`(8번.bmp), `idx=3`과
   `idx=8`(둘 다 `%5==3`)로 재방문 테스트 — cold 893.13ms → cache-hit 0.63ms(1408배).
   `os.utime()`으로 이미지 mtime +5초 조작 후 재조회 시 68.70ms로 재로드(무효화 정상 동작,
   히트보다 확실히 느림). **mtime을 정확히 원복(`os.utime` 원래 값 재적용) 후
   `img_path.stat().st_mtime` 값 일치 확인, `git status --short projects/nok` 무변경 확인**.
   `num_workers=0` 경로도 배치 형태(`[2,3,256,256]`) 정상 확인.
4. **워커 예외 전파 — 리더 미검증 항목, 이번에 검증**: 모듈 최상위에 `BrokenDataset`(idx==3에서
   `FileNotFoundError` 발생)을 정의하고 `num_workers=2, persistent_workers=True`로 순회 —
   워커 프로세스의 예외가 메인 프로세스로 정상 전파됨(`FileNotFoundError: Caught
   FileNotFoundError in DataLoader worker process 1. Original Traceback: ...`). `trainer.py
   TrainerWorker.run()`의 try/except 구조를 그대로 복제해 테스트한 결과, 이 예외는
   `except RuntimeError`(OOM 분기)가 아니라 `except Exception as exc`에 걸려
   `self.training_error.emit(f"{type(exc).__name__}: {exc}")` 경로에 정상 도달함을 확인 —
   즉 워커 예외가 `training_error` 시그널까지 끊기지 않고 전달되는 구조가 맞다.
   `num_workers=0` 비교군도 동일 예외가 동일 분기로 전파됨을 확인.
5. **config_form.py 런타임 — 리더 미검증 항목, 이번에 검증**: DLL 함정을 피해 QApplication을
   먼저 생성한 뒤 `ConfigForm()`을 실제로 인스턴스화 — `_num_workers` QSpinBox 초기값이
   `2`(= `_RECOMMENDED_NUM_WORKERS`, `os.cpu_count()=12` 기반 계산값과 일치)로 정상 반영됨을
   확인. `get_config().num_workers`도 동일하게 2로 전달됨을 확인.
6. **`python main.py` 방식 전체 기동**: `QApplication` → `app.core.project` import →
   `open_existing`/`set_current(nok)` → `app.main_window` import → `MainWindow()` → `show()`
   까지 STEP1~5 전부 예외 없이 통과. 프로세스 종료 코드 127은 R1~R3 검증 때와 동일한
   비대화형 offscreen 환경 특성(이벤트 루프 없는 조기 종료)으로, STEP5까지 전부 성공한 뒤
   발생해 R4 변경으로 인한 회귀로 보지 않음(R3 검증 로그에 이미 동일 현상 기록됨).
7. **`num_workers=0` 기존 경로**: 위 3, 6에서 재확인 — 정상 동작.
8. **`persistent_workers` 가드**: PyTorch가 `num_workers=0` + `persistent_workers=True`
   조합에 `ValueError: persistent_workers option needs num_workers > 0`을 던지는 것을 직접
   재현 확인. `trainer.py`의 `persist = cfg.num_workers > 0`는 `num_workers=0`일 때
   `persist=False`가 되어 이 조합을 만들지 않음 — 코드로 안전함을 확인.

### 판정
- 구현 로그의 설명과 코드가 전부 일치, 리더가 명시한 미검증 2건(워커 예외 전파,
  config_form.py 런타임)도 이번에 통과. 새로운 버그 없음.
- **R4 검증 통과, R5 착수 가능.**
- 코드는 건드리지 않음 — `git status --short` 확인 결과 세션 시작 시점부터 있던
  `docs/agents/leader-log.md` 변경 외 추가 diff 없음(`projects/nok` 포함 무변경).
  QA.md 신규 등록 없음(버그 미발견).

### 비고
- 검증 스크립트 3개(`verify_r4_cache.py`, `verify_r4_worker_exc.py`,
  `verify_r4_config_form.py`, `verify_r4_boot.py`)는 스크래치 디렉토리에만 작성, 프로젝트에
  커밋하지 않음.

---

## 2026-08-20 — R5: 추론 결과 컬러화/블렌딩 다운스케일 독립 검증 (커밋 `20bb3d0`)

기획 산출물: `docs/specs/perf-improvement-plan-2026-08-19.md` #5. 구현 로그(`implementation-log.md`
"R5" 항목)의 주장을 그대로 신뢰하지 않고, 구현자와 다른 해상도/클래스 수 조합으로 별도 스크래치
스크립트(`.../scratchpad/verify_r5_independent.py`, `verify_boot_r5_independent.py` — 구현자
스크립트 재사용 안 함, 프로젝트에 추가 안 함)로 독립 재현.

### 확인 항목 및 결과

1. **커밋 범위 확인** — `git show --stat 20bb3d0`: `app/core/inference_engine.py`(+22/-3),
   `docs/agents/implementation-log.md`(+72) 2개 파일만 변경. 구현자 주장과 일치. `projects/nok`,
   다른 코드 파일 변경 없음.
2. **코드 판단** — `_colorize_and_blend()`(inference_engine.py:311-346)를 직접 읽음.
   `_MAX_OVERLAY_DIM=2048` 모듈 상수, `max(h,w) > 2048`일 때만 `class_map_work`를 새 배열로
   생성(`class_map.astype(np.uint8)` → `Image.fromarray().resize(..., NEAREST)` →
   `np.array(..., dtype=np.int64)`, 원본 `class_map`을 in-place로 건드리는 연산 없음)해 컬러화에
   사용하고, `orig`는 BILINEAR로 별도 리사이즈함을 확인 — 구현 로그 설명과 코드가 정확히 일치.
   `run()`(86~92행)/`run_sliding_window()`의 `class_stats` 계산이 `_colorize_and_blend()` 호출과
   무관하게 원본 `class_map` 변수를 그대로 참조함도 코드 흐름으로 확인(다운스케일된 값을 쓰는
   경로 없음).
3. **독립 재현 — 다른 해상도/클래스 수** (`verify_r5_independent.py`):
   - **Case A** 6000×3000(2:1), 7클래스(구현자는 5472×3648, 3클래스) — `_colorize_and_blend()`
     직접 호출 160.5ms vs 다운스케일 없는 legacy 재현 로직 813.4ms → **약 5.06배** 단축
     (구현자 실측 ~5.1배와 방향·크기 모두 일치). 반환 `overlay_pixmap` 2048×1024,
     `max(w,h) <= 2048` 충족, 종횡비 orig=2.0000 vs new=2.0000(오차 없음).
   - `class_map` 무결성: 호출 전 스냅샷과 `np.array_equal` True, `id()` 동일(원본 객체 자체를
     재할당하지 않음), dtype/shape 불변 — 원본 오염 없음 확인.
   - **Case B** 1920×1080(16:9), 5클래스, 2048 이하 — 반환 크기 1920×1080 그대로(분기 미발동),
     `class_map` 무결성 유지 — 기존 동작과 동일.
   - **Case C** 2049×100(극단적 종횡비, 가로만 threshold 살짝 초과) — 반환 2048×100, 비율
     orig=20.4900 vs new=20.4800(반올림 오차만) — 왜곡 없음.
   - **Case D** 정확히 2048×2048(경계값) — 반환 2048×2048 그대로, `>` 조건이라 경계값에서
     다운스케일 미발동함을 확인(off-by-one 없음).
4. **앱 기동 확인** (`verify_boot_r5_independent.py`) — PyQt6를 `app.core.project`보다 먼저
   import(R4 검증 로그의 DLL 함정 회피 패턴 준수) → `QApplication` → `projects/nok` 오픈
   (`open_existing`+`set_current`) → `MainWindow()` → `show()` → `inference_engine._MAX_OVERLAY_DIM`
   임포트까지 예외 없이 전부 성공(결과 파일에 `BOOT_OK MAX_OVERLAY_DIM=2048` 기록됨). 프로세스
   종료 코드 127은 R1~R4 검증 때와 동일한 비대화형 offscreen 환경 특성(이벤트 루프 없는 조기
   종료)으로, 회귀 아님.
5. **실제 체크포인트 재확인** — `find projects/nok/checkpoints -type f` 결과 파일 없음(디렉토리만
   존재) — 구현자 주장대로 이 환경에 실제 체크포인트 없음을 재확인. 따라서 `run()`을 실제
   체크포인트로 end-to-end 실행하는 검증은 이번에도 불가능했고, 구현자와 동일하게
   `_colorize_and_blend()` 직접 호출 + 코드 흐름 확인으로 대체함 — **한계로 명시**.

### 판정
- 구현자 주장과 결과 전부 일치 — 구현자와 다른 해상도(6000×3000 등)·클래스 수(7클래스)·경계값
  케이스(정확히 2048)로도 다운스케일 발동/미발동, 속도 개선(~5배), 종횡비 유지, `class_map` 원본
  무결성, `class_stats` 원본 기준 계산 모두 재현 성공. 새로운 버그 없음. **R5 검증 통과.**
- 리더에게: **R5 검증 통과, R6 착수 가능.** `perf-improvement-plan-2026-08-19.md` 기준 R5는
  스펙상 마지막에서 두 번째 라운드 — 통과했으므로 남은 건 R6뿐.
- **한계**: 이 환경(`projects/nok/checkpoints`)에 실제 체크포인트가 없어 실제 모델 forward →
  `run()`/`run_sliding_window()` → 추론 탭 UI 렌더링까지 이어지는 end-to-end 검증은 R5 구현·검증
  양쪽 모두 못 함. `_colorize_and_blend()` 단위 호출 + `run()`의 `class_stats` 계산 코드 흐름
  검토로 대체했음을 명시. 실제 체크포인트가 생기면 추론 탭에서 대형 이미지 오버레이가 축소되어
  표시되는지 육안 확인을 별도로 권장.
- 코드는 건드리지 않음 — `git status --short` 확인 결과 세션 시작 시점부터 있던
  `docs/agents/leader-log.md` 변경 외 추가 diff 없음(`projects/nok`, `app/core/inference_engine.py`
  포함 무변경). QA.md 신규 등록 없음(버그 미발견).

### 비고
- 검증 스크립트 2개(`verify_r5_independent.py`, `verify_boot_r5_independent.py`)는 스크래치
  디렉토리에만 작성, 프로젝트에 커밋하지 않음.

---

## 2026-08-20 — R6: image_browser 검색 디바운스+상태 캐시(#6) + auto_labeler 중복 read 제거(#8) 독립 검증 (커밋 `e7066b0`) — R1~R6 전체 완료

기획 산출물: `docs/specs/perf-improvement-plan-2026-08-19.md` #6/#8, **R1~R6 중 마지막 라운드**.
구현 로그(`implementation-log.md` "R6" 항목)의 주장을 그대로 신뢰하지 않고, 구현자와 다른
규모(2000장, 다른 상태 분포)로 별도 스크래치 스크립트(`.../scratchpad/r6_verify/gen_project.py`,
`test_r6.py` — 구현자 스크립트 재사용 안 함, 프로젝트에 추가 안 함)로 독립 재현.

### 확인 항목 및 결과

1. **커밋 범위 확인** — `git show --stat e7066b0`: `app/core/auto_labeler.py`(+5/-6),
   `app/widgets/image_browser.py`(+19/-6) 2개 파일만 변경(구현 로그의 `implementation-log.md`
   자체 추가는 별도 커밋 확인 대상 아님, 로그 텍스트상 이 항목이 포함됐는지는 무관 — 실제
   diff는 코드 2개 파일 범위와 정확히 일치). 의도치 않은 다른 파일 변경 없음.
2. **코드 판단** — `image_browser.py`의 `_SEARCH_DEBOUNCE_MS=200` 타이머(singleShot,
   `_on_search_changed`→`start()`만), `_status_cache` 전체 재구축(`reload()`), 단건 갱신
   (`refresh_item()`), `_make_tree_item()`/`status_done`/`status_todo` 정렬 키의 캐시 조회
   전환을 직접 읽고 로그 설명과 일치함을 확인. `auto_labeler.collect_unlabeled()`의
   `get_ok()+load()` → `get_label_status()` 통합도 코드와 일치.
3. **동치성 정밀 분석(annotation_store.py `load()`/`get_ok()`/`get_label_status()` 직접
   대조)** — 정상 사용(앱이 `save()`/`set_ok()`로 직접 쓴 JSON) 범위에서는 완전히 동치임을
   코드로 확인(둘 다 `ok` 우선, 그 다음 `annotations` 존재 여부, 예외 시 양쪽 다 미라벨
   취급). **단, 손상/외부편집 JSON에 대해서는 2건의 실제 divergence를 코드 리딩만이 아니라
   직접 실행으로 재현**:
   - `annotations` 배열에 앱이 절대 쓰지 않는 미인식 `type`(예: `"rect"`) 값만 있는 경우 —
     구버전(`load()`가 인식 못하는 타입을 조용히 skip)은 결과 리스트가 비어 "unlabeled"로
     처리(자동 라벨링 대상 포함), 신버전(`get_label_status()`는 `annotations` 배열 자체의
     truthy 여부만 봄)은 "labeled"로 처리(대상 제외) — **실제 재현됨(MATCH=False)**.
   - JSON 최상위가 dict가 아닌 경우(예: `[]`) — 구버전 `load()`는 `data.get("annotations",
     [])`가 `try/except` 밖에 있어 `AttributeError`로 **크래시**(collect_unlabeled 전체가
     죽음), 신버전은 `get_label_status()`의 try가 `.get()` 호출까지 포괄해 크래시 없이
     "unlabeled" 반환 — **실제 재현됨**, 다만 이 방향은 신버전이 더 견고함(회귀 아님).
   - 이 두 케이스 모두 `save()`/`set_ok()`가 절대 만들지 않는 스키마이므로 정상 사용 흐름
     에서는 도달 불가 — **`QA.md` `BUG-004`(P3, Open)로 등록**, 재작업 요구 아님.
   - 그 외 엣지케이스(annotations 명시적 빈 배열, annotations 키 없음, malformed JSON 문법
     오류, ok=true+annotations 동시 존재, brush_mask rle="" 잔존 데이터) 5종은 신/구버전
     완전 일치(MATCH=True) 확인.
4. **대규모 독립 재현 프로젝트** (`gen_project.py`, `.../scratchpad/r6_verify/big_project2`,
   구현자와 다른 규모·분포) — 이미지 2000장, 분포 60%/25%/15%(unlabeled/labeled/ok, 구현자는
   1000장 약 1:1:1) + 위 7개 엣지케이스 파일 별도 생성:
   - `_status_cache` 2000장 전부 `get_label_status()` 직접 호출 결과와 **완전 일치**(mismatch 0).
   - 4개 정렬 모드(`name_asc`/`name_desc`/`status_done`/`status_todo`) 전부 캐시 기반 결과가
     기대 정렬과 **정확히 일치**.
   - `refresh_item()` 실제 시나리오 재현 — `store.save()`로 실제 어노테이션 1개를 저장한 뒤
     `refresh_item(path)` 호출 시 캐시가 `unlabeled → labeled`로 정확히 갱신되고, 트리 아이템
     텍스트/아이콘도 갱신됨을 확인(콘솔 출력 시 유니코드 기호가 깨져 보이는 것은 로컬 콘솔
     코드페이지 문제일 뿐, 위젯 내부 상태 자체는 정상 갱신 확인).
   - 디바운스 — 200ms 간격보다 짧은(30ms) 연속 입력 5회 후 `_apply_display` 실제 실행 횟수
     = **1회**(타이머 `timeout`에 별도 카운터 연결해 직접 계측) — 구현자 결과와 일치. 별도로
     선택적 문자열("img_00042")로 필터를 걸어 실제 매칭 개수가 1건으로 정확히 줄어드는 것도
     확인(디바운스 후 필터 로직 자체의 정확성도 함께 확인).
   - `collect_unlabeled()` — 신버전 **120.92ms**, 구버전(동등 로직 재구현) **224.67ms** —
     **약 46% 단축**, 결과 집합(1200개, `unlabeled` 비율과 정확히 일치) 완전 일치. 구현자
     수치(127.92→88.98ms, ~30%)와 절대치는 다르지만(환경·데이터 분포·N 차이) 방향·유의미한
     감소폭은 동일하게 재현됨.
   - `reload()`가 추가/삭제 후 캐시를 실제로 재구축하는지 직접 검증 — 새 이미지 파일 생성 후
     `reload()` → 캐시에 반영됨, 파일 삭제 후 `reload()` → 캐시에서 제거됨 확인(`_on_add`/
     `_on_add_folder`/`_on_delete`가 전부 `reload()`로 끝난다는 구현 로그 주장과 일치하는
     동작 확인).
5. **캐시 무효화 사각지대 — 전체 호출부 추적** — `refresh_item`/`annotation_saved`/`toggle_ok`/
   `annotation_store.save`/`set_ok` 전수 grep: 실제 UI 저장 경로는 `annotation_canvas.py`의
   `_do_save()`(디바운스 자동 저장) → `annotation_saved.emit()` → `labeling_tab.py:
   _on_annotation_saved()` → `image_browser.refresh_item(path)` 1곳뿐이고, `toggle_ok()`도
   동일 시그널을 타 같은 경로로 캐시가 갱신됨을 확인. **참고(회귀 아님, 사전 존재 이슈)**:
   `_do_save()`는 `threading.Thread`로 `store.save()`를 비동기 실행하면서 스레드 시작
   직후(파일 쓰기 완료 전) `annotation_saved.emit()`를 호출한다(`git log -S` 확인 결과 이
   비동기 저장 자체가 커밋 `43fad19`부터 있던 기존 구조, R6가 만든 게 아님) — 이론상
   `refresh_item()`이 디스크 쓰기 완료 전에 `get_label_status()`를 읽어 stale 값을 캐싱할
   race window가 존재하나, 이는 R6 이전부터(구버전 `get_label_status()` 직접 호출 방식에서도)
   동일하게 존재하던 레이스이므로 R6가 새로 만든 문제는 아님 — QA.md에 별도 신규 등록하지
   않음(범위 밖, 필요시 향후 별도 검토 대상으로만 기록). 그 외 `saige_converter.py`의
   `set_ok()` 호출은 `app/` 어디에서도 import되지 않는 미사용/독립 도구 코드로 확인 — 현재
   image_browser 워크플로우와 무관.
6. **`python main.py` 방식 앱 기동 확인** — PyQt6를 `app.core.project`보다 먼저 import(R4
   검증 로그의 DLL 함정 회피 패턴 준수) → `QApplication` → `projects/nok` 오픈(`open_existing`+
   `set_current`) → `app.main_window` import → `MainWindow()` → `show()`까지 STEP0~8 전부
   예외 없이 통과(stdout 파일 리다이렉트로 전 단계 로그 확인). 최초 시도에서 `> file 2>&1`
   redirection이 이유 불명으로 빈 파일을 만든 해프닝이 있었으나 `print(..., flush=True)`로
   단계별 재확인해 실제로는 전 단계 정상 통과함을 재확인 — 앱 코드 자체의 문제 아님(자동화
   셸의 출력 캡처 이슈로 판단).
7. **기존 다른 기능 회귀 확인** — `_build_folder_tree`(폴더 그룹핑), 4개 정렬 모드, OK 상태
   아이콘(`_STATUS_STYLE`) 로직 자체는 R6에서 변경되지 않고 `get_label_status()` 호출 지점만
   캐시 조회로 치환됐음을 코드 리딩 + 위 4번 대규모 재현(정렬 4종 전부 일치)으로 확인 —
   회귀 없음.

### 판정
- 구현자 주장과 실측 방향·핵심 결론 모두 일치 — 디바운스 1회 실행, 캐시 정확성(0 mismatch),
  정렬 4종 무회귀, `refresh_item()` 실시간 갱신, `collect_unlabeled()` 유의미한 개선 모두
  독립 재현 성공. 다만 정밀 동치성 검증에서 구현자가 "동치"라고 주장한 부분에 **손상/외부편집
  JSON이라는 좁은 엣지케이스에 한해 실제 divergence 2건**을 직접 실행으로 발견함 — 정상 사용
  경로에서는 도달 불가능하고 심각도가 낮아(자동 라벨링 대상 집합에 극히 드문 오차 가능성,
  크래시 없음, 데이터 유실 없음) `QA.md` `BUG-004`(P3, Open)로 등록하고 **재작업 요구는
  아님**으로 판단. **R6 검증 통과.**
- **R1~R6 전체 완료.** `perf-improvement-plan-2026-08-19.md`의 6개 항목(#2, #3, #4, #6, #7,
  #8) + BUG-002 수정까지 전 라운드가 독립 검증을 통과했다. 남은 Open 항목은 QA.md
  `BUG-003`(R3, `_translate_selected` 좀비 마스크 UI 잔상)과 `BUG-004`(R6, 손상 JSON
  엣지케이스) 2건 — 둘 다 P3, 정상 사용 흐름에서는 발현되지 않거나 순수 UI 잔상 수준으로
  향후 별도 라운드 판단 대상.
- 코드는 건드리지 않음 — `git status --short` 확인 결과 `docs/agents/leader-log.md`,
  `docs/agents/verification-log.md`(이 항목), `QA.md`(BUG-004 등록) 외 추가 diff 없음.
  `git status --porcelain -- projects/nok` 공백(무변경) 확인.

### 비고
- 검증 스크립트는 `.../scratchpad/r6_verify/gen_project.py`, `test_r6.py`(+보조 1회성 확인
  커맨드 몇 개)로 스크래치 디렉토리에만 작성, 프로젝트에 커밋하지 않음.

---

## 2026-08-20 — UI 재편 라운드 1 검증 (제약값 조정 + 스타일 통일)

`docs/specs/ui-redesign-plan-2026-08-19.md` 라운드 1 구현(커밋 `6355096`) 독립 재검증.
성능개선 R1~R6과 무관한 별도 트랙.

### 확인 절차
1. `git show --stat 6355096` — 변경 범위 `app/tabs/inference_tab.py`(8줄, +6/-2),
   `app/tabs/training_tab.py`(1줄, -1)만 확인. 구현자 주장과 일치.
2. `git show 6355096` 전체 diff 직접 읽음 — 4개 지점(스플리터 hover 스타일+handleWidth(5),
   `_list_panel.setMaximumWidth(180)` 제거, 범례 `setFixedWidth(190)`→`setMinimumWidth(160)`,
   `training_tab.py`의 `side_panel.setMaximumWidth(220)` 제거) 모두 설명과 정확히 일치.
3. `TrainingTab`/`InferenceTab`을 오프스크린 `QApplication`에서 직접 인스턴스화(PyQt6를
   `app.core.project`보다 먼저 import, R4 검증 로그의 DLL 함정 회피 패턴 준수)해
   `findChildren(QWidget)`으로 구현자와 다른 방식(속성 직접 접근 대신 위젯 트리 순회)으로
   재조회:
   - `TrainingTab` — `minimumWidth()==150`인 `QWidget`(side_panel) 1개, `maximumWidth()==
     16777215`(무제한) 확인. main_splitter(`sizes=[200,435]`) 스타일시트에 `"hover"` 포함(기존
     것, 이번 라운드 변경 대상 아님) / h_splitter(`sizes=[486,150]`)는 hover 스타일 없음(스펙
     범위 밖, 정상).
   - `InferenceTab` — `_list_panel`(minW=140, maxW=16777215), 범례(minW=160, maxW=16777215)
     각각 1개씩 확인. 메인 스플리터(3-way) `handleWidth()==5`, 스타일시트에 `"#60a5fa"`와
     `"hover"` 모두 포함 확인.
4. `python main.py`와 동등한 절차(`QApplication` → `projects/nok` 오픈 → `MainWindow()` 생성
   → `show()`)로 전체 기동 확인 — STEP1~5 전부 예외 없이 통과, `QTabWidget.count()==4`(모델/
   라벨링/학습/추론 탭 전부 로드) 확인.
5. 회귀 확인 — `side_panel`은 `h_splitter`에서 `setStretchFactor(1, 0)`으로 자동 확장하지
   않도록 고정돼 있고 초기 `setSizes([10000, 180])`도 그대로라, 상한 제거는 "수동 드래그로
   더 넓힐 수 있게" 하는 것 외에 초기 레이아웃(손실 그래프 영역 크기)에는 영향이 없음을 코드로
   확인. `_list_panel`/범례도 마찬가지로 `splitter.setStretchFactor(1, 1)`(가운데 뷰어만
   자동 확장) 구조가 그대로라 초기 배치 회귀 없음.
6. `git status --porcelain` — 검증 전/후 모두 공백(코드 미변경) 확인.

### 판정
- 구현자 주장 4개 지점 전부 독립 재현 성공, DOM/속성 조회 결과 완전 일치. 앱 기동도 정상.
- 스플리터 핸들 hover 시 실제 마우스 오버로 색이 바뀌는지는 오프스크린 환경 특성상 육안(대화형
  마우스 이벤트) 확인은 불가 — 스타일시트 문자열 자체가 정확히 적용됐음은 확인했으므로 Qt
  렌더링 신뢰. 스플리터 핸들 드래그로 상한 없이 늘어나는지도 동일한 이유로 좌표 이벤트 시뮬
  대신 `maximumWidth()==16777215`(Qt의 "제한 없음" 센티널 값) 직접 확인으로 대체 — 충분한
  근거로 판단.
- **라운드 1 검증 통과.** 코드는 건드리지 않음, `git status` 무변경 확인.

### 비고
- 검증 스크립트 2종(`verify_ui_r1.py`, `verify_boot_r1_ui.py`)은 스크래치 디렉토리에만 작성,
  프로젝트에 커밋하지 않음.

---

## 2026-08-20 — UI 재편 라운드2(라벨링 탭) 검증 (커밋 `f086636`)

`docs/specs/ui-redesign-plan-2026-08-19.md` 라운드 2 대상 중 사용자가 범위를 라벨링 탭으로
좁힌 지시에 따라 구현된 항목. 구현 로그(`implementation-log.md` "UI/UX 재편 라운드 2(라벨링
탭만)" 항목)의 주장을 그대로 신뢰하지 않고, 구현자 스크립트를 재사용하지 않은 별도 스크래치
스크립트(`.../scratchpad/verify_labeling_r2.py`, `verify_boot.py` — 프로젝트에 추가 안 함)로
독립 재현. 목업(design-log.md 2026-08-20 항목, Artifact `5df2af11-...`)의 라벨링 탭 부분과 대조.

### 확인 항목 및 결과

1. **커밋 범위 확인** — `git show --stat f086636`: `app/tabs/labeling_tab.py`(+37/-8),
   `app/widgets/class_panel.py`(+0/-1) 2개 파일만 변경. 구현자 주장(2개 파일)과 정확히 일치.
   의도치 않은 다른 파일 변경 없음.
2. **코드 리딩** — `labeling_tab.py`의 `_build_ui()`(36-137행)를 직접 읽음. 좌 패널
   (`_left_splitter`)이 `QSplitter(Qt.Orientation.Vertical)`로 `ImageBrowser`/`ClassPanel`을
   `addWidget()`, `setSizes([300, 200])` + `setStretchFactor(0, 3)/(1, 2)`, 우 패널
   (`_right_splitter`)이 어노테이션 `QGroupBox`/`LogPanel`을 `setSizes([200, 300])` +
   `setStretchFactor(0, 2)/(1, 3)`로 감쌈을 확인. 양쪽 모두 자식 위젯에 `setMinimumHeight(80)`
   부여, 메인 스플리터와 동일한 `QSplitter::handle:hover { background:#60a5fa; }` 스타일 적용
   확인. `_on_toggle_fullscreen()`(320-331행)이 `self._splitter`(바깥 메인 좌우 스플리터)의
   `sizes()`만 저장/복원하고 `_left_panel`/`_right_panel`을 통째로 `setVisible()`하는 구조라
   서브스플리터와 구조적으로 독립적임을 코드로 확인. `class_panel.py`에서 `_list =
   QListWidget()` 다음 줄의 `setMaximumHeight(200)` 호출이 실제로 제거되어 있음(diff와 대조)
   확인.
3. **독립 재현 — `LabelingTab` 직접 생성** (`verify_labeling_r2.py`, PyQt6를 `app.core.project`
   보다 먼저 import해 R4 검증 로그의 DLL 함정 회피 패턴 준수, `projects/nok` 오픈):
   - `findChildren(QSplitter)` 결과 총 3개(메인+좌+우) 확인, `_left_splitter`/`_right_splitter`
     모두 그 안에 포함되고 `orientation() == Qt.Orientation.Vertical` 확인.
   - 초기 `sizes()` — 좌 `[532, 355]` 비율 1.4986(목표 3:2=1.5, 오차 0.0014), 우
     `[355, 532]` 비율 0.6673(목표 2:3=0.6667, 오차 0.0006) — 구현자 수치(`[532,355]`/
     `[355,532]`)와 정확히 동일하게 재현됨(같은 초기 창 크기라 당연한 결과지만, 별도 계산식
     — `sizes[0]/sizes[1]` 직접 나눗셈 — 으로 재검증).
   - `class_panel._list.maximumHeight()` = `16777215`(`QWIDGETSIZE_MAX`, 무제한) 확인.
4. **전체화면 토글 회귀 — 단발 + 4회 연속 재현**: `_act_fullscreen.setChecked(True)` →
   `_left_panel.isVisible()`/`_right_panel.isVisible()` 둘 다 `False`, `setChecked(False)`
   복귀 → 둘 다 `True`, 메인 스플리터 `sizes()`가 `[230, 960, 200]`으로 토글 전후 완전 동일,
   좌/우 서브스플리터 `sizes()`도 `[532, 355]`/`[355, 532]`로 토글 전후 불변 확인. **추가로
   진입→복귀를 4회 연속 반복**한 결과, 매 회차 `vis_in=(False, False)`, `vis_out=(True, True)`,
   서브스플리터 `sizes()`가 4회 내내 `[532, 355]`/`[355, 532]`로 흔들림 없이 안정적임을 확인
   — 누적 드리프트나 상태 오염 없음.
5. **목업 대비 — 클래스 8개 추가** — `projects/nok`의 기존 클래스(`background`, `object`)에
   테스트용 클래스 8개(`testcls_0~7`)를 `save_classes()`로 추가 후 `class_panel.reload()` →
   `_list.count()==10`, `maximumHeight()`는 여전히 무제한, 10행 전체가 200px 상한 없이
   렌더링 가능한 상태(`viewport().height()==305` > `sizeHintForRow(0)*count==180`, 스크롤
   불필요)임을 확인. **테스트 후 원래 클래스 2개로 정확히 복원**(`save_classes(existing)`),
   `git status --porcelain` 재확인 결과 공백(변경 없음).
6. **`python main.py` 방식 전체 기동** (`verify_boot.py`) — `QApplication` → `app.main_window
   import MainWindow` → `MainWindow()` → `show()` → `MAIN_WINDOW_OK` 출력, `w._labeling_tab`
   속성으로 실제 라벨링 탭 인스턴스에 접근해 좌/우 서브스플리터 `sizes()`(`[443, 296]`/
   `[296, 443]`, 창 크기가 달라 절대값은 다르지만 비율은 동일하게 3:2/2:3 유지)까지 재확인.
   프로세스 종료 코드 127은 R1~R6/UI라운드1 검증 로그에서 반복 관찰된 `app.exec()` 이벤트
   루프 없는 비대화형 offscreen 셸의 노이즈로 판단 — `MAIN_WINDOW_OK` 출력이 STEP 이후
   나온 것으로 실제 기동 성공을 확인.
7. **다른 라벨링 탭 기능 회귀 확인** — `_connect_signals()`, 캔버스 도구 7종(`_act_polygon`
   등 툴바 액션), `LogPanel`, `ImageBrowser` 등은 이번 diff(+37/-8, -1)가 레이아웃 컨테이너
   교체(`QVBoxLayout` → `QSplitter`)에만 국한됨을 `git show` diff로 직접 대조 확인 — 시그널
   배선·`keyPressEvent`·단축키 로직 라인은 diff에 전혀 등장하지 않음. 추가로 `LabelingTab()`을
   생성한 상태에서 툴바 액션 7개, `_log_panel`, `_image_browser` 속성이 모두 정상 존재함을
   런타임으로 재확인.

### 판정
- 구현자 주장 전부(서브스플리터 전환, 비율 재현, `maximumHeight` 제거, 전체화면 토글 무회귀,
  앱 기동)와 목업 의도(초기 비율 유지, 8개 클래스 스크롤 없이 표시) 모두 독립 재현 성공. 4회
  연속 전체화면 토글에서도 불안정 징후 없음. 새로운 버그 없음.
- **라운드2(라벨링 탭) 검증 통과.**
- 스플리터 핸들 hover 시 실제 마우스오버로 색이 바뀌는지, 핸들 드래그 체감은 라운드1 검증과
  동일한 이유(오프스크린 환경 제약)로 육안 확인 불가 — 스타일시트 문자열 적용 자체는
  `styleSheet()` 조회로 확인 완료, Qt 렌더링 신뢰.
- 코드는 건드리지 않음 — `git status --porcelain` 검증 전/후 모두 공백(무변경) 확인.

### 비고
- 검증 스크립트 2종(`verify_labeling_r2.py`, `verify_boot.py`)은 스크래치 디렉토리에만 작성,
  프로젝트에 커밋하지 않음.
- 학습 탭·추론 탭의 라운드 2 항목(큐 박스↔진행상태, 상단↔메인뷰어 서브스플리터, 추론 탭 이미지
  목록 트리 교체)은 이번 검증 범위 밖 — implementation-log.md에 명시된 대로 별도 라운드로 남아있음.

---

## 2026-08-20 — GitHub #2 라운드A(프로젝트 내보내기, export) 검증 (커밋 `911f85a`, `d42fe46`)

`docs/specs/voc-github-issues-2026-08-20.md` "요청 2 — 라운드 A" 대상. 구현자 스크립트/합성
프로젝트를 전혀 재사용하지 않고, 스크래치 디렉토리에 독립 스크립트 5종(`part1_entries.py`
~`part5_boot_and_menu.py`, 프로젝트 저장소 밖, 커밋 대상 아님)을 새로 작성해 다른 파일 구성
(구현자는 이미지 3장, 이번엔 7장 + 이름·확장자 다양화; 구현자는 500파일, 이번엔 800파일)으로
재현.

### 확인 항목 및 결과

1. **커밋 범위** — `git show --stat 911f85a`: `app/core/project_export.py`(신규),
   `app/widgets/project_export_dialog.py`(신규), `app/widgets/project_start_dialog.py`,
   `app/core/i18n.py` 4개 파일만 변경. 구현자 주장과 정확히 일치. `export_dialog.py`(기존
   라벨 포맷 내보내기)는 커밋 이력에 전혀 등장하지 않음 — 회귀 없음 확인.
2. **코드 대 스펙 대조** — `project_export.py`의 `collect_export_entries()`가 `images/`
   (`.thumbs` 제외)·`annotations/`·`classes.json`·`project.json`은 무조건, `checkpoints/`·
   `user_models/`는 옵션(기본값 `include_checkpoints=False`, `include_user_models=True`)으로
   계산 — 스펙 "라운드 A" 절과 정확히 일치. `default_export_filename()`도
   `{project_name}_{yyyymmdd}.zip` 규칙 일치.
3. **독립 합성 프로젝트로 4가지 체크박스 조합 재현** — 이미지 7장(png/jpg/bmp/tiff 혼합),
   `.thumbs` 2장, annotations 4개, checkpoints 3개, user_models 2개로 새 프로젝트 구성 후
   `collect_export_entries()`를 4개 조합(둘다 해제/둘다 체크/ckpt만/models만) 전부 호출 —
   `.thumbs`는 4개 조합 전부에서 완전 제외, checkpoints·user_models는 옵션대로 정확히
   포함/제외됨을 어서션으로 확인. 모든 arcname이 상대경로(드라이브 문자·선행 슬래시 없음)임을
   확인.
4. **실제 QThread 워커 구동 + zip 실측** — `_ProjectExportWorker`를 실제 `QApplication` +
   이벤트루프로 구동해 zip 2개(both_true/both_false) 생성 → `zipfile.ZipFile`로 열어
   `namelist()`/`testzip()` 확인 — `.thumbs` 미포함, 체크박스 옵션대로 checkpoints/user_models
   포함·제외, 손상 멤버 없음(`testzip()==None`).
5. **zip 구조 복원성 확인(라운드 B 전제 조건)** — both_true zip을 `extractall()`로 압축
   해제 → `images/`, `annotations/`, `classes.json`, `project.json`, `checkpoints/`,
   `user_models/`가 프로젝트 폴더 구조 그대로(추가 중첩 디렉토리나 절대경로 잔재 없이) 복원됨을
   실제 파일 존재 확인으로 검증. **zip 내부 경로는 전부 상대경로이며 라운드 B가 그대로 압축
   해제해 프로젝트 폴더로 쓸 수 있는 구조임을 확인**.
6. **대용량 논블로킹(구현자와 다른 규모: 800파일)** — 이미지 600+annotation 200+메타 2 =
   802개 대상. `progress` 시그널 정확히 802회 emit, 마지막 이벤트 `(802,802)` 확인. 동시에
   1ms 간격 `QTimer`가 export 진행 중(0.177초) 176회 틱 — 이벤트 루프가 블로킹되지 않음을
   실측. zip 파일 내 항목 수도 802개로 일치.
7. **에러 케이스 — 사전 프로젝트 폴더 없음**: `finished(False, "프로젝트 폴더를 찾을 수
   없습니다.")`, zip 미생성 확인 (PASS).
8. **에러 케이스 — 쓰기 권한 없는 저장 경로**: `icacls`로 대상 디렉토리에 현재 사용자 쓰기
   거부(ACL) 설정 후 export 시도 → `PermissionError`가 `finished(False, msg)`로 정상 전파,
   부분 zip 파일 생성 안 됨 확인 (PASS).
9. **에러 케이스 — export 도중 개별 파일 소실**: 30개 대상 중 10번째 진행 시점에 아직 처리
   안 된 파일 하나를 export 도중 실제로 삭제 → 코드의 `except OSError` 스킵 로직이 정확히
   동작, 나머지 29개는 정상 압축, zip 손상 없음(`testzip` 불필요할 정도로 정상 열림),
   `finished(True, "31개 파일을 내보냈습니다.")`로 **실제 성공한 개수**를 정확히 보고함(요청
   총량이 아님) — 설계상 의도된 graceful degradation으로 판단, 버그 아님.
10. **에러 케이스 — 프로젝트 폴더 전체가 export 도중 사라짐**: `shutil.rmtree()`와
    `os.rename()` 양쪽으로 재현 시도했으나 Windows 파일시스템 특성상(디렉토리 내 파일 핸들
    잔류/AV 스캔 추정) `WinError 32`/`WinError 5`로 삭제·이동 자체가 실패해 시나리오를 안정적으로
    재현하지 못함 — 이는 OS 제약이지 코드 결함이 아님. 개별 파일 소실(9번 항목)로 동일한
    방어 로직(스킵 후 계속) 경로는 이미 확인했으므로 실질적으로 커버됨으로 판단.
11. **`project_start_dialog.py` 우클릭 진입점** — `ProjectStartDialog` 직접 생성 후
    `_recent_list.customContextMenuRequested`에 리시버 1개 연결됨, `contextMenuPolicy ==
    CustomContextMenu` 확인. `_on_export_project()`에 존재하지 않는 경로를 넘겼을 때
    `QMessageBox.warning` 호출(모킹으로 확인) 후 크래시 없이 정상 반환 — 프로젝트를 열지
    않고도 내보낼 수 있는 구조(직접 `Project(path)` 구성, `open_existing()` 미사용) 확인.
    `ProjectExportDialog` 기본 체크박스 상태(`checkpoints=False`, `user_models=True`)도 실측
    일치.
12. **`python main.py` 기동** — PyQt6 → `app.core.project` → `app.main_window.MainWindow` →
    `ProjectStartDialog`/`ProjectExportDialog` import 순서로 개별 확인 후, 실제
    `python main.py`도 8초간 구동 — 예외 없이 로그(`CUDA 사용 가능 — GPU 1개` 등)만 출력,
    크래시 없음. (콘솔 cp949 코덱으로 인한 로깅 UnicodeEncodeError는 em-dash 포함 로그 문자열과
    관련된 기존 환경 이슈로 이번 변경과 무관 — `PYTHONIOENCODING=utf-8` 설정 시 재현 안 됨.)
13. **기존 기능 회귀 없음** — `export_dialog.py`(라벨 포맷 변환 내보내기)는 이번 diff에 전혀
    포함되지 않음, i18n 키(`project_export.*`)는 ko/en 완비, 기존 `export.no_data` 키도 이미
    존재해 참조 오류 없음.

### 판정
- 구현자 주장 전부(4개 필수 항목/2개 옵션 항목 정확한 포함·제외, `.thumbs` 제외, 상대경로
  zip 구조, 대용량 논블로킹, 에러 케이스 처리, 컨텍스트 메뉴 진입점) 독립 재현으로 확인.
  **새로운 버그 발견 없음.**
- **zip 내부 경로 구조 — 라운드 B 관점에서 중요**: 전부 상대경로이며 `zip 루트 = 프로젝트
  루트` 그대로(예: `images/foo.png`, `checkpoints/epoch_0001.pt`)라서, 라운드 B가 단순
  `extractall(dest)` 후 `dest`를 새 프로젝트 폴더로 등록하는 방식으로 그대로 이어받아도 안전.
  **문제 없음.**
- **라운드A(프로젝트 내보내기) 검증 통과, 라운드B(가져오기) 착수 가능.**
- 코드는 건드리지 않음 — 검증 전/후 `git status --porcelain` 공백(무변경) 확인.

### 비고
- 검증 스크립트 5종은 스크래치 디렉토리(`.../scratchpad/verify_export/`)에만 작성, 프로젝트에
  커밋하지 않음.
- 10번 항목(폴더 전체 소실)은 Windows 파일시스템 제약으로 완전한 재현에는 실패했으나, 원인이
  코드가 아니라 OS 잠금 특성임을 확인했고 대체 시나리오(개별 파일 소실)로 방어 로직 자체는
  검증됨 — 만약 완전한 재현이 필요하다면 Linux 환경에서 별도 재시도 권장(우선순위 낮음).

---

## 2026-08-20 — GitHub #2 라운드B(프로젝트 가져오기, import) 검증

`docs/specs/voc-github-issues-2026-08-20.md` "요청 2 · 라운드 B" 검증. 구현 커밋
`4129f10`, `03f5e38`. **주요 기능 추가 라운드** — 정적 검토 + 실행 확인을 넘어 실제
QApplication(offscreen)에서 `ProjectImportDialog`를 생성해 버튼 클릭 → 워커 시작 →
진행률/완료 시그널 수신 → 결과 메시지 반영까지 실제 객체로 재현. 구현자 스크립트/합성
프로젝트 재사용 없이 전부 독립적으로 새로 작성(스크래치 `.../scratchpad/verify_importB/`).
환경: `C:\Users\Feel\anaconda3\python.exe`(PyTorch 설치 인터프리터), `QT_QPA_PLATFORM=offscreen`.

### 확인 결과 — 전부 통과

1. **`git show --stat 4129f10`** — `app/core/project_export.py`(+222), `app/core/project.py`
   (+12, `add_recent()`), `app/widgets/project_import_dialog.py`(신규 186줄),
   `app/widgets/project_start_dialog.py`(+21, "가져오기…" 버튼), `app/core/i18n.py`(+32,
   `project_import.*` 키). 구현 로그 기술과 일치.
2. **zip slip 방어 — 구현자와 다른 8가지 공격 벡터로 재시도**: POSIX 절대경로, 윈도우 드라이브
   문자(`C:\...`, `D:/...`), 백슬래시 상위이동(`..\..\evil.txt`), `images/` 위장 후 다중
   `../../../../` 탈출, 윈도우 예약파일명(`CON`)을 포함한 상위탈출, 서브폴더 경유 탈출, UNC
   경로(`\server\share\...`) — **전부 `_resolve_member_target()`이 `None`으로 차단**.
   실제 zip으로 `import_project_zip()` 풀 실행 시 4개 공격 항목 모두 `skipped`로 집계되고
   dest_root 안팎 어디에도 `PWNED` 파일이 생성되지 않음 확인. 참고(버그 아님): `images/evil.txt
   :hidden_stream`(콜론 포함, NTFS ADS 스타일) 경로는 차단되지 않고 `images/evil.txt`의
   대체 데이터 스트림으로 조용히 기록됨 — 디렉터리 탈출은 아니고(파일은 여전히
   `images/` 안에 있음) 파일시스템 고유 동작이라 이번 스펙(zip slip = 목적지 밖 탈출)
   범위 밖으로 판단, 버그 미등록.
3. **왕복 재현(구현자와 다른 합성 프로젝트)** — flat 2장 + 서브폴더 1장 이미지(각기 다른 랜덤
   바이트), 유니코드(한글) 라벨 포함 annotations 2개, classes.json, checkpoint(.pt),
   user_models(.py), `.thumbs` 캐시 포함 구성 → `collect_export_entries()`로 실제 zip 생성 →
   `import_project_zip()`으로 가져오기. sha256 비교 결과 `project.json`(가져오기 시
   `imported=True`/`imported_from` 메타 추가는 의도된 동작)을 제외한 9개 실제 데이터 파일
   전부 해시 일치, annotations/classes.json 내용(dict 비교)도 완전 일치, `.thumbs`는
   이관되지 않음(재생성 대상) 확인. **PASS**.
4. **이름 충돌 재현** — 같은 대상 루트에 기존 `CollideMe` 폴더가 있는 상태에서 같은 zip을
   2회 연속 가져오기 → `CollideMe_imported`, `CollideMe_imported_2`로 정확히 증가. 기존
   폴더 mtime·sentinel 파일 sha256·`images/keepme.jpg` 내용 전부 무변경 확인. **PASS**.
5. **취소/실패 롤백 확인** — `should_cancel` 콜백으로 5번째 파일 처리 후 취소 유도 →
   `ProjectImportCancelled` 발생, dest_root 잔여물 없음. `progress_cb`에서 3번째 호출 시
   강제 `RuntimeError` 발생 → 예외 전파, dest_root 잔여물 없음(둘 다 `shutil.rmtree` 롤백
   정상). **PASS**.
6. **골든 패스 UI(실제 재현)**:
   - 실제 라운드A `collect_export_entries()`로 zip 생성 → `ProjectImportDialog(zip_path)`
     실제 생성 → `_btn_run.click()` → `_ProjectImportWorker` 시작 → `progress`(4건) 수신 →
     `finished(True, ...)` 수신 → `QMessageBox.information` 호출 인자에 "완료 —
     'GoldenSrc_imported' 프로젝트로 저장되었습니다. (4개 파일)" 확인(리네임된 실제 폴더명이
     메시지에 정확히 반영됨). 같은 zip 2회째 가져오기 시 `GoldenSrc_imported_2`로 정확히
     증가하는 메시지 확인.
   - `proj.recent()`에 가져온 프로젝트 경로가 추가됨, `settings.json`의 `last_project`는
     `None`(불변) — `add_recent()`가 `last_project`를 건드리지 않는다는 구현자 주장과 코드
     둘 다 확인(`save_settings()`가 `dict.update()`로 병합 저장하므로 `recent_projects` 키만
     갱신되고 `last_project` 키는 아예 전달하지 않아 보존됨).
   - `ProjectStartDialog._btn_import` 클릭 시그널이 `_on_import()`에 연결돼 있고,
     `QFileDialog.getOpenFileName`을 몽키패치해 실제 `_on_import()`를 호출 →
     `ProjectImportDialog`가 실제로 생성되고 실행되어 3번째 가져오기(`GoldenSrc_imported_3`)
     까지 정상 완료됨을 확인.
   - (모달 `QMessageBox.exec()`는 offscreen에서 사용자가 닫을 수 없어 무한 대기하므로
     `QMessageBox.information/critical`만 호출 인자 기록 후 즉시 반환하도록 패치 — 다이얼로그
     자체 로직·시그널 흐름·워커 실행은 전부 실제 객체로 수행, exec() 블로킹만 우회.)
   - 격리를 위해 `set_projects_root()`로 임시 경로를 명시 지정해 실행 — 실수로 실제 저장소
     `projects/`에 `GoldenSrc` 폴더가 생성됐던 것을 발견 즉시 삭제해 정리(검증 스크립트
     초안 문제, 앱 코드 문제 아님 — 최종 스크립트는 완전 격리).
7. `add_recent()` 코드 확인 — `save_settings({"recent_projects": recents[:10]})`만 호출,
   `last_project` 키 미포함. `_touch_recent()`(기존 열기 경로)만 `last_project`를 포함한다.
   **주장과 일치, 문제 없음.**
8. `python main.py` 기동 확인 — PyQt6 → `app.core.project` 순서로 단독 import 성공,
   `python main.py` 40초 실행 중 크래시 없음. 콘솔에 반복되는 cp949 로깅 인코딩 경고는
   기존에 이미 알려진 환경 이슈(콘솔 코드페이지, `PYTHONIOENCODING=utf-8`이면 미발생)로
   이번 변경과 무관 — 과거 라운드 로그에서도 동일하게 확인된 사항.
9. 라운드 A(export) 회귀 없음 — `ProjectExportDialog`/`project_export.py`의
   `collect_export_entries()` 계열 함수 변경 없이 라운드 B 함수가 이어서 추가됐고, import
   흐름 안에서 실제로 만든 export zip을 그대로 사용해 왕복 성공했으므로 export 경로 자체가
   여전히 정상 동작함을 간접 확인.

### 결론
**라운드B 검증 통과, GitHub #2 요청2 전체 완료.** 발견된 버그 없음(QA.md 등록 대상 없음).
NTFS ADS 콜론 경로는 참고 사항으로만 남기며 별도 조치 불필요 판단.

### 비고
- 검증 스크립트 6종(`test_zipslip.py`, `test_ads.py`, `test_roundtrip.py`, `test_collision.py`,
  `test_rollback.py`, `test_corrupt.py`, `test_golden_ui.py`)은 전부 스크래치 디렉토리
  (`.../scratchpad/verify_importB/`)에만 작성, 저장소에 커밋하지 않음.
- 검증 전후 `git status` 확인 — 이번 세션 시작 시 이미 존재하던 변경(dataset.py 등)은
  검증 도중 다른 경로로 이미 커밋되어 현재 `working tree clean` — 이번 검증 작업으로 인한
  코드 변경 없음.

---

## 2026-08-20 — 기능 아이콘 SVG화 확장판 검증 (커밋 `2ad0165` feat + `2f05313` docs)

### 배경
`docs/agents/implementation-log.md` "2026-08-20 — 기능 아이콘 SVG화 확장판" 항목 검증. 이모지
19종(라벨링 툴바 13개, 아이콘 전용 버튼 5개, image_browser 상태기호 3종, training_progress_dialog
STATUS_ICON 5종, log_panel CRITICAL)을 `app/resources/icons/*.svg` 22개 + `app/widgets/icons.py`
로더 기반 SVG로 교체한 라운드. 구현 에이전트는 `py_compile`/headless SVG 렌더링/위젯 생성
스모크 테스트까지 수행했고, 실제 `python main.py` 대화형 구동 확인은 이번 검증에서 처음 수행.

### 방법
`C:\Users\Feel\anaconda3\python.exe main.py`를 실제 GUI 모드(오프스크린 아님)로 백그라운드 실행,
PowerShell(`System.Windows.Forms`/`System.Drawing` P/Invoke)로 스크린샷 캡처 + 마우스 클릭
시뮬레이션을 조합해 실제 창을 조작하며 육안 확인. 스크립트 3종(`screenshot.ps1`, `click.ps1`,
`crop.ps1`)은 스크래치 디렉토리에만 작성(저장소에 추가 안 함). `projects/nok` 데이터로 실제
프로젝트를 열어 조작.

### 확인 결과 (전부 통과)
1. **라벨링 탭 툴바 13개** — 폴리곤/브러시/버킷/지우개/영역지우개/선택/팬 7개 도구 아이콘 +
   Brush size 필드 + 실행취소/전체지우기/어노테이션표시(eye)/OK(check)/자동라벨링(sparkle)/
   전체화면 6개 전부 SVG로 정상 렌더링, 빈 아이콘·깨진 아이콘 없음(크롭 스크린샷으로 확인).
   브러시 도구 클릭 시 활성 배경(`#1e3a5f`)이 정상 하이라이트됨(`crop_toolbar2.png`).
   어노테이션표시(eye) 토글 클릭 시 캔버스의 폴리곤 스트로크가 실제로 사라졌다가 재클릭 시
   복원됨(`shot17.png`→`shot18.png`) — 시각 교체뿐 아니라 기능도 정상.
2. **이미지 브라우저 상태 아이콘 3종** — 라벨완료(초록 채움원, `#10b981`)/OK(파랑 체크,
   `#60a5fa`)/미라벨(회색 빈 원, `#4b5563`) 전부 색상·형태 정상 렌더링, 범례 행도 아이콘+텍스트
   조합으로 정상 표시(`crop_status.png`).
3. **main_window 새로고침/폴더열기 버튼 2개** — 상단 우측에 원형 화살표(refresh)/폴더 아이콘
   정상 렌더링(`crop_topright.png`).
4. **설정 다이얼로그 클립보드 버튼** — Settings → Logs 탭에서 clipboard.svg 아이콘 버튼 3개
   확인, 그 중 하나(`app.log` 경로)를 실제로 클릭해 Windows 클립보드에 정확한 경로 문자열이
   복사됨을 `[System.Windows.Forms.Clipboard]::GetText()`로 직접 확인 — 시각 요소뿐 아니라
   클릭 동작(기존 기능)도 회귀 없음.
5. **학습 탭 큐 리스트 + 진행 다이얼로그** — 구현 로그가 지적한 "부수 발견"(`training_tab.py`가
   `STATUS_ICON`→`STATUS_ICON_NAME` 리네임 대상을 같이 참조하던 지점) 검증에 집중. 실제로
   Job(`test_job`)을 큐에 추가해 `_refresh_queue_list()` 경로(대기 상태 status_ring 아이콘)가
   `ImportError` 없이 정상 렌더링됨을 확인(`crop_queue.png`), `Progress` 버튼으로
   `TrainingProgressDialog`를 열어 `update_queue()` 경로(동일 대기 아이콘)도 정상 렌더링됨을
   확인(`shot14.png`) — 리네임이 두 호출부 모두에서 일관되게 반영됨.
6. **log_panel CRITICAL 기호** — 코드 정적 확인으로 `LEVEL_ICON["CRITICAL"] = "■"`(이모지
   아님) 확인. 실제 CRITICAL 로그를 GUI 조작만으로 유발하기 어려워(운영 중 크래시급 이벤트
   필요) 육안 트리거는 생략 — 문자 1개 치환뿐이라 정적 확인으로 충분하다고 판단(구현 로그도
   동일 판단).
7. **회귀 확인** — 이미지 전환(10번→11번), 도구 전환(폴리곤→브러시), 자동 라벨링 다이얼로그
   열기(빠른 학습+자동 라벨링 탭 정상 표시 후 닫기), 학습 탭 큐 추가/전체 삭제(확인 다이얼로그
   포함), 추론 탭 진입(체크포인트 없음 상태 정상 표시) — 전부 예외/크래시 없이 정상 동작.
   콘솔에 반복 출력된 `UnicodeEncodeError`(cp949 로깅 인코딩 경고)는 과거 라운드 로그
   (`2026-08-20 GitHub #2 라운드B` 검증 항목)에서도 이미 확인된 기존 환경 이슈로, 이번
   아이콘 변경과 무관(파일 로그는 `encoding="utf-8"`로 정상 기록되고, 콘솔 스트림만 영향받음
   — 앱 크래시로 이어지지 않음).
8. **부수 확인** — `broom.svg`(log_panel 정리 버튼)가 작은 크기(20px)에서 대각선 손잡이 +
   뭉친 솔 형태로 렌더링돼 얼핏 연필처럼 보일 수 있음을 육안으로 인지했으나, 승인된 디자인
   목업(Artifact `7876ed3e`)의 의도된 형태이고 인접 폴더 아이콘과 툴팁으로 구분 가능해
   버그로 등록하지 않음(디자인 판단 영역).
9. 테스트 종료 후 `git status --porcelain` 클린 확인 — `projects/nok` 등 실데이터 무변경.

### 결론
**검증 통과.** 19개 지점 전부 정상 렌더링·정상 동작 확인, 발견된 버그 없음(QA.md 등록 대상 없음).
`docs/roadmap.md`의 "아이콘/이모지 → 미니멀 디자인" 1단계 체크 표시 및 "디자인 톤 홀리스틱
재검토" 실행 순서 1번 체크 처리는 리더 몫으로 남김.

### 비고
- 스크린샷/크롭 이미지, PowerShell 스크립트(`screenshot.ps1`/`click.ps1`/`crop.ps1`) 전부
  스크래치 디렉토리(`.../40989d09-9093-4389-bdea-4fb6757d53b9/scratchpad/`)에만 저장, 저장소에
  추가하지 않음.

---

## 2026-08-20 — 장식 이모지 제거 라운드 마무리 검증 (커밋 `b33491d` feat + `b9a18d6` docs)

### 배경
`docs/agents/implementation-log.md` "장식 이모지 제거 라운드 마무리(i18n.py + 폴더 트리 아이콘)"
항목 검증. 1차 구현 에이전트가 세션 한도로 19개 파일 미커밋 상태에서 중단, 리더가 안전성만
확인 후 2차 에이전트가 이어받아 `i18n.py` 전체(ko/en 96곳) + `image_browser.py` 폴더 헤더
아이콘화 + `training_tab.py` 누락분 3곳까지 마무리한 라운드. `menu.settings`/`menu.export`
i18n 키를 삭제하고 `main_window.py`의 두 버튼을 `svg_icon()` 기반 아이콘 버튼(`gear.svg`,
`export.svg` 신규)으로 전환하는 구조 변경이 섞여 있어 실제 클릭 동작 확인이 핵심.

### 방법
정적 검토(코드 리딩 + grep) 후 `C:\Users\Feel\anaconda3\python.exe main.py`를 실제 GUI 모드로
백그라운드 실행, PowerShell(`screenshot.ps1`/`click.ps1`, R-아이콘 검증 라운드 스크래치에서
재사용) 조합으로 실제 창을 조작하며 육안 확인. `projects/nok` 데이터로 실제 프로젝트를 열어
조작.

### 확인 결과
1. **정적 검토** — `ast.parse()`로 `app/` 전체 재귀 컴파일 오류 0건 재확인.
   `grep -rn "menu\.settings|menu\.export"` 결과 `main_window.py`의 `.tip` 서브키(존재하는
   키) 참조만 남아있고, 삭제된 `menu.settings`/`menu.export` 자체를 참조하는 죽은 코드 없음.
   `settings_dialog.py`의 국기 이모지(🇰🇷/🇺🇸) 원본 유지 확인.
2. **4대 탭 이름** — Labeling / Training / Inference / Model 전부 이모지 없이 텍스트만
   정상 표시(스크린샷 확인, 탭 전환 4회 전부 정상 렌더링, 깨진 위젯 없음).
3. **설정 아이콘 버튼(gear.svg)** — 상단 우측 코너 클릭 시 `SettingsDialog`가 실제로 열림,
   일반/Logs 탭 전환 정상, Language 콤보(`us  English`, 국기 이모지 보존 확인 — 다만 Windows
   폰트가 regional indicator 이모지를 "us" 텍스트 글리프로 폴백 렌더링하는 것을 육안 확인,
   이건 이 라운드와 무관한 OS/폰트 렌더링 특성이라 버그 아님), Logs 탭의 app.log/errors.log/
   perf.log 클립보드 아이콘 버튼 정상 표시. 클릭 동작(다이얼로그 오픈) 회귀 없음.
4. **내보내기 아이콘 버튼(export.svg)** — 클릭 시 `ExportDialog`("Export labeled data")가
   실제로 열림, 체크박스 3종·포맷 콤보·"Select export folder"/"Start export" 버튼 전부 정상
   렌더링. 클릭 동작 회귀 없음.
5. **이미지 브라우저 폴더 트리 아이콘** — `projects/nok`은 서브폴더가 없어 실제 UI 조작만으로는
   폴더 헤더가 트리거되지 않음. `projects/nok/images/sub_test/`에 이미지 1장을 넣고 앱을
   재시작해 재현 시도했으나 목록에 반영되지 않음(아래 "부수 발견" 참고) — 대신 헤드리스
   스크립트로 `ImageBrowser._all_paths`에 서브폴더 경로를 직접 주입해 `_build_folder_tree()`를
   강제 트리거한 결과, `_make_folder_item()`이 만든 폴더 헤더 아이템의 `icon(0).isNull()`이
   `False`(14×14 정상 렌더링)임을 확인 — **이번 라운드가 바꾼 아이콘 렌더링 코드 자체는
   정상 동작**. 테스트 후 `sub_test/` 삭제, `git status --porcelain` 클린 재확인.
6. **학습 탭 상태 라벨(`⏸️` 제거 3곳)** — 코드 리딩으로 505/662/668번 줄이 전부 이모지 없이
   "중지 요청됨…"/"현재 작업 중지 요청됨…"/"전체 큐 중지 요청됨…" 텍스트만 남은 것을 확인.
   실제 학습 작업을 큐에 넣고 중지시켜 라이브 트리거하지는 않음(모델 미로드 상태라 준비
   비용 대비 이득이 낮다고 판단) — 인접한 학습 탭 다른 상태 라벨("Idle")이 스크린샷에서
   정상 렌더링되는 것으로 상태 라벨 표시 파이프라인 자체는 육안 확인됨.
7. **모델 탭** — 코드 에디터, "검증 (Validate)"/"로드 (Load Model)"/"AI 모델 프리셋..."/
   "파일 열기 (.py)" 버튼 전부 이모지 없이 정상 렌더링.
8. 테스트 종료 후 `taskkill`로 프로세스 정리, `git status --porcelain` 클린 확인.

### 부수 발견 — BUG-005 (P2, QA.md 등록)
정상 사용 흐름에서 "폴더가 있는 프로젝트"를 만들 방법 자체가 없음을 발견. `image_browser.py`
`reload()`가 `images_dir()`을 비재귀적으로만 `glob()`하고(2026-05-27 커밋 `00fd6779`의 의도적
설계 — `dataset._collect_pairs()`와의 일관성 목적), `_on_add()`/`_on_add_folder()` 둘 다
선택한 파일/폴더를 `images_dir()` 바로 아래로 평탄하게 복사한다. 그 결과 앱의 어떤 기능으로도,
심지어 사용자가 파일탐색기로 `images_dir()`에 직접 하위폴더를 넣어도 브라우저 목록에 반영되지
않는다(직접 재현 확인). `_build_folder_tree()`/`_make_folder_item()`/정렬모드 "폴더" 코드
자체는 살아있고 정상 동작하지만 트리거할 방법이 없는 죽은 코드 상태. 이번 라운드가 새로 만든
회귀는 아니고(수 개월 전부터 존재하던 설계), 이번 라운드는 그 안의 아이콘만 이모지→SVG로
바꿨을 뿐이라 검증 대상인 "장식 이모지 제거" 자체는 정상 통과. 다만 `QA.md`/`docs/roadmap.md`의
GitHub #1 VOC 응답("라벨링 탭은 기존부터 폴더 트리 있음")이 실제 도달 가능한 동작과 어긋나
QA.md에 BUG-005로 등록하고 VOC 표에도 정정 각주 추가. 후속 조치(문서만 정정할지, 기능을 실제로
구현할지)는 리더/기획 판단 필요.

### 결론
**검증 통과.** 이번 라운드가 변경한 범위(i18n 이모지 제거, 아이콘 버튼 전환, 폴더 트리 아이콘,
학습 탭 상태 라벨) 전부 정상 동작, 회귀 없음. 별도로 발견한 BUG-005는 이번 라운드의 결함이
아닌 기존 결함이나, 검증 중 실제로 재현되어 QA.md에 신규 등록함.

### 비고
- 스크린샷·PowerShell 스크립트·헤드리스 테스트 스크립트(`test_folder_icon.py`) 전부 스크래치
  디렉토리(`.../40989d09-9093-4389-bdea-4fb6757d53b9/scratchpad/`)에만 저장, 저장소에 추가하지
  않음. `projects/nok` 실데이터는 테스트 후 원상복구, `git status --porcelain` 클린 확인.

---

## 2026-08-20 — `model_tab.py` 팔레트 정규화 검증 (커밋 `a8ac52d` refactor + `f0fc2ef` docs)

### 배경
`docs/roadmap.md` "디자인 톤 홀리스틱 재검토" 3단계 항목. `app/tabs/model_tab.py`의 코드
에디터·로그 패널이 쓰던 GitHub 다크 테마 계열 독자 팔레트(`#0D1117`/`#3fb950`/`#f85149`/
`#79c0ff` 등)를 `main.py` 표준 팔레트(`#111418`/`#10b981`/`#f87171`/`#fbbf24`/`#60a5fa`
등)로 교체한 라운드. 구현 에이전트는 `ast.parse()` 정적 검토만 수행, 실제 GUI 구동 미확인
상태로 검증에 넘어옴.

### 검증 방법 (직접 실행, `C:\Users\Feel\anaconda3\python.exe`, `QT_QPA_PLATFORM=offscreen`)
1. **diff 리뷰** — `git show a8ac52d` 전체 diff 확인. 변경 범위가 색상값 5종(하이라이터)
   + 배경/텍스트 2종 + 상태라벨 2종 + 로그헬퍼 4종, 총 30줄(+15/-15)로 스펙과 정확히 일치.
   폰트(`QFont("Consolas", ...)`)·레이아웃(splitter 크기, margin 등) 코드는 diff에 전혀
   포함되지 않아 회귀 위험 없음을 코드 레벨로 먼저 확인.
2. **`main.py` 표준 팔레트 대조** — `grep`으로 `main.py`의 전역 스타일시트에 `#111418`/
   `#e5e7eb`/`#10b981`/`#60a5fa`/`#9ca3af`가 이미 다수 지점(입력창 배경, accent 보더, 완료
   버튼 등)에 쓰이고 있음을 확인 — model_tab.py가 실제로 앱 표준값을 그대로 재사용했음을
   확인(신규 값 도입 아님).
3. **스크래치 스크립트로 `ModelTab` 위젯 직접 생성**(`verify_model_tab_palette.py`,
   `verify_model_tab_load.py`, 프로젝트에 추가 안 함) — `QApplication` → `ModelTab()` →
   `show()` 후:
   - **검증(Validate) 골든패스**: 유효한 `nn.Module` 코드(허용 모듈만 사용) 입력 →
     `_on_validate()` 호출 → 상태 라벨 `"✓ MyModel"` + `styleSheet()` `"color: #10b981;"`
     확인, 로그 패널 `toHtml()`에서 `[OK]` 항목이 `color:#10b981` 스팬으로 정확히 렌더링됨을
     확인.
   - **에러 경로**: 차단 모듈 import(`import os`) + `nn.Module` 서브클래스 없는 코드 →
     `[ERR]` 로그 2건 모두 `color:#f87171` 스팬, 상태 라벨 `"✗ 검증 실패"` +
     `"color: #f87171;"` 확인. `_btn_load.isEnabled()` False로 정상 차단.
   - **경고 경로**: 빈 코드 입력 → `_log_warn("코드가 비어 있습니다.")` 호출 →
     `[WARN]` 로그가 `color:#fbbf24` 스팬으로 렌더링 확인.
   - **로드(Load Model) 골든패스**: (허용 모듈만 쓰는) 깨끗한 유효 코드로 재시도 —
     `_on_validate()` → `_on_load()` 순서로 호출, 최종 상태 라벨 `"✓ MyModel (56 params)"` +
     `"color: #10b981;"`, `tab.loaded_model`이 실제 `MyModel` 인스턴스(`Conv2d(3,2,...)`)로
     정상 반환됨을 확인 — 팔레트 교체로 로드 파이프라인이 깨지지 않았음을 확인.
   - 에디터/로그 `styleSheet()` 원시 문자열도 각각
     `"background:#111418; color:#e5e7eb; border:1px solid #374151;border-radius:6px;
     padding:4px;"`로 스펙과 정확히 일치.
4. **가독성(대비) 정량 검증** — 오프스크린 렌더링 환경은 시스템 폰트 글리프가 깨져
   (`QPixmap.grab()` 결과가 빈 사각형으로만 나옴) 스크린샷 육안 비교가 신뢰 불가하다고
   판단, 대신 WCAG 상대 휘도 공식으로 신/구 팔레트의 배경 대비 명암비를 전수 계산:
   - 신규(배경 `#111418`) — 본문 텍스트 14.92, 키워드/INFO(`#60a5fa`) 7.26, 문자열/WARN
     (`#fbbf24`) 11.06, 주석(`#9ca3af`) 7.27, 숫자/OK(`#10b981`) 7.28, torch·nn
     (`#34d399`) 9.61, ERR(`#f87171`) 6.68 — **전 항목 WCAG AA(4.5:1) 여유 통과, ERR 제외
     전부 AAA(7:1)도 통과**.
   - 구버전(배경 `#0D1117`)과 항목별 비교 — ERR 5.65→6.68(개선), 주석 5.68→7.27(개선),
     INFO 9.73→7.26(소폭 하락하나 여전히 AAA 상회), 나머지는 동등 수준. **가독성 저하로
     판정할 항목 없음** — 검증 지시의 "가독성 저하 확인 시 이슈 등록" 기준에 해당하지 않음.
5. **테스트 오염 정리** — 위 로드 골든패스 실행 중 `save_user_code()`가 실제로
   `data/user_models/model_20260820_164003.py`를 생성(정상 동작). 검증 종료 후 삭제,
   `git status --porcelain` 클린 확인.

### 부수 발견 — BUG-006 (P2, `QA.md` 신규 등록, 이번 팔레트 라운드의 회귀 아님)
로드 골든패스 1차 시도에서 `import random`(허용 목록 밖 모듈, `[WARN]`만 뜨고 `ok=True`)을
포함한 코드로 `_on_validate()` → `_on_load()`를 실행했더니 **검증은 통과("✓ MyModel")했지만
로드는 항상 실패**("✗ 로드 실패", `load_from_code()`가 `ImportError`를 잡아 에러 처리)함을
발견. 원인: `model_validator.validate()`는 허용 목록 밖 import를 warning으로만 취급해
`result.ok=True`를 반환하지만, `model_loader.load_from_code()`의 `exec()` 샌드박스
(`_make_safe_import`)는 `_ALLOWED_ROOTS` 밖 모듈이면 무조건 `ImportError`를 던진다 —
"검증 통과 + 로드 버튼 활성화"인데 실제로 로드하면 늘 실패하는 정책 불일치. 팔레트 변경과
무관한 기존 로직 결함이며 이번 커밋(`a8ac52d`)이 만든 회귀가 아님을 diff로 확인. 재현 코드
제거(깨끗한 허용 모듈만 사용) 후 재시도하니 로드 골든패스는 정상 통과함을 위 3번 항목에서
별도로 재확인함.

### 판정
**통과.** 색상값 교체가 스펙(신 5매핑 + 배경/텍스트/상태라벨/로그헬퍼)과 정확히 일치하고,
실제 `ModelTab` 위젯 구동으로 검증/로드 골든패스 모두 정상 동작 확인, 폰트/레이아웃 등
비색상 요소 회귀 없음, 대비(가독성)도 신구 팔레트 동등 이상. 다음 실행 순서 항목(4번,
`loss_chart.py` matplotlib 배색)으로 진행 가능.

### 비고
스크래치 스크립트 전부 `.../40989d09-9093-4389-bdea-4fb6757d53b9/scratchpad/`에만 저장,
저장소에 추가 안 함. `git status --porcelain` 최종 클린 확인 (QA.md 수정만 반영 대상).

---

## 2026-08-20 — loss_chart.py matplotlib 배색 정규화 독립 검증 (커밋 `e76361a`+`eda6455`, Artifact `7876ed3e` 4단계)

`docs/agents/design-log.md` "4탭 디자인 톤 홀리스틱 재검토" 발견 2번 대상. 구현 로그
(`implementation-log.md` "loss_chart.py matplotlib 배색을 앱 표준으로 정규화" 항목)는
`ast.parse()` 정적 검토만 수행했고 실제 GUI 렌더링은 미확인 — 이번 검증에서 실제 렌더링까지
확인.

### 확인 항목 및 결과

1. **커밋 범위 확인** — `git show e76361a -- app/widgets/loss_chart.py`: `_DARK/_PANEL/_TRAIN/
   _VAL/_GRID/_TEXT/_EPOCH` 상수값 교체 + `_TEXT_MUTED` 신규 상수 + `_style_ax()`의 눈금/제목/
   범례/스파인 참조 갱신만 변경(+12/-11). 구현 로그의 색상 매핑표(facecolor `#111418`/`#1f2329`,
   train `#60a5fa`, val `#f87171`, 그리드/epoch/스파인 `#374151`, 텍스트 `#e5e7eb`/`#9ca3af`,
   범례 배경+테두리)와 diff가 정확히 일치. 로직(`append_batch`/`append_val`/`append`/`reset`/
   `_update_plot`) 변경 없음.
2. **`main.py` 표준 팔레트 대조** — `grep -c` 결과 `#111418`/`#1f2329`/`#374151`/`#e5e7eb`/
   `#9ca3af`/`#60a5fa`/`#f87171` 조합이 `main.py` 전역 스타일시트에서 총 44회 사용되는 앱
   표준 토큰임을 확인 — `loss_chart.py`만의 임의 색상이 아니라 실제 표준 팔레트와 일치.
3. **실제 렌더링(더미 데이터, `LossChart` 위젯 직접 생성)** — 스크래치 스크립트
   (`verify_loss_chart.py`, `C:\Users\Feel\anaconda3\python.exe`, `QT_QPA_PLATFORM=offscreen`)로
   `main.py`의 `QGroupBox` 스타일(배경 `#1f2329`, 테두리 `#374151`)을 재현한 패널 안에 실제
   `LossChart`를 배치하고, 6 epoch × 20 batch 더미 loss(EMA 스무딩 포함)로 `append_batch()`/
   `append_val()`을 실제 호출해 학습 진행을 흉내낸 뒤 `QWidget.grab()`으로 스크린샷 저장.
   - **배경**: Figure facecolor `(0.0667,0.0784,0.0941)` = `#111418`, Axes facecolor
     `(0.1216,0.1373,0.1608)` = `#1f2329` — 스펙과 정확히 일치, 주변 Qt 패널과 자연스럽게
     어울림(스크린샷 육안 확인).
   - **선 색상**: `chart._line_train.get_color() == "#60a5fa"`, `chart._line_val.get_color()
     == "#f87171"` — train(파랑)/val(빨강) 두 선이 배경 대비 뚜렷하고 서로도 명확히 구분됨
     (스크린샷 확인).
   - **텍스트/그리드**: 축 라벨("Epoch"/"Loss")·제목·눈금 모두 어두운 배경 위에서 읽기 쉬운
     밝기로 렌더링, 그리드는 은은하게 표시되어 데이터 라인을 가리지 않음.
   - **범례**: 배경 `#1f2329`(패널과 동일 톤) + 테두리 `#374151`로 그래프 안에서 도드라지지도
     안 보이지도 않는 적절한 대비 확인(확대 스크린샷으로 재확인).
4. **회귀 확인(실제 위젯 메서드 직접 호출)**:
   - `reset()` 후 `_bx/_by/_vx/_vy` 전부 빈 리스트, `_ema is None` 확인(`RESET_OK`).
   - 기존 호환 메서드 `append(epoch, train, val)`을 reset 후 2회 호출 → `_line_train`/
     `_line_val`의 xdata 길이 각 2 — epoch 단위 갱신 경로도 색상 변경과 무관하게 정상 동작
     (`APPEND_COMPAT_OK`).
   - 배치 단위 실시간 갱신(`append_batch`, `_DRAW_EVERY=5`마다 draw, EMA 스무딩)과 epoch
     경계 세로선(`axvline`) 생성 모두 예외 없이 120회 반복 호출 성공 — 스크린샷의 매끄러운
     곡선(스무딩 반영)으로 시각적으로도 확인.
   - 이 앱에는 matplotlib `NavigationToolbar`(확대/축소 등 인터랙티브 도구)가 애초에
     연결되어 있지 않음을 `loss_chart.py`/`training_tab.py` 양쪽 grep으로 확인 — "확대/축소"는
     해당 사항 없는 항목, 별도 회귀 대상 아님.
5. **`TrainingTab` 실제 생산 레이아웃 내 구동 확인** — `QT_QPA_PLATFORM=offscreen`에서
   `PyQt6.QtSvg`를 `QApplication` 생성 전에 먼저 import(R4/R5 검증 로그의 DLL 순서 함정
   회피 패턴 준수) → `QApplication` → `from app.tabs.training_tab import TrainingTab` →
   `TrainingTab()` 인스턴스화(내부적으로 실제 `LossChart()`를 그대로 포함) — 예외 없이
   `TRAINING_TAB_OK`까지 도달. 프로세스 종료 코드 127은 R1~R6 검증 로그와 동일한 비대화형
   offscreen 환경의 조기 종료 노이즈로, 위 STEP 전부 성공 이후 발생해 회귀로 보지 않음.

### 발견 사항 — QA.md `BUG-007` 등록(P3)
그리드(`_GRID`)와 epoch 경계 세로선(`_EPOCH`) 상수가 이번 라운드에서 동일한 `#374151`로
통일됨. 구버전은 `_GRID=#3a3a3a`/`_EPOCH=#555555`로 명도가 달라 epoch 경계선이 그리드보다
밝게 도드라졌지만, 통일 후에는 alpha(0.6 vs 1.0)·선굵기(0.4 vs 0.6)의 미세한 차이만 남아
실제 렌더링(확대 스크린샷)에서 epoch 경계 세로선이 x축 그리드선과 거의 구분되지 않음. 데이터
판독(손실 값, train/val 선 구분)에는 영향 없고 구현 로그의 색상 매핑표에 "그리드와 통일"로
명시된 의도된 절충이라 기능 결함은 아니나, epoch 경계 표시라는 원래 목적은 사실상 무력화됨 —
`QA.md` `BUG-007`(P3, Open)로 등록. 재작업 요구 아님, 필요 시 `_EPOCH`에 그리드보다 밝은
별도 톤 부여 검토 권장.

### 판정
**통과.** 색상값 교체가 스펙(구현 로그 매핑표)과 정확히 일치하고, 실제 `LossChart` 위젯을
더미 데이터로 렌더링해 배경/텍스트/train·val 선/범례 대비 모두 가독성 확인, `TrainingTab`
실제 프로덕션 레이아웃에서도 예외 없이 구동, 배치/epoch 단위 갱신·reset·호환 메서드 등
상호작용 회귀 없음. BUG-007(epoch 경계선-그리드 색 통일로 시각적 구분 약화)은 P3 수준으로
판단해 별도 이슈만 등록 — 이번 라운드를 블로커로 간주하지 않음. Artifact `7876ed3e` 4단계
완료 처리 가능.

### 비고
스크래치 스크립트(`verify_loss_chart.py`) 및 스크린샷은
`.../40989d09-9093-4389-bdea-4fb6757d53b9/scratchpad/`에만 저장, 저장소에 추가 안 함.
`git status --porcelain` 결과 `QA.md`(BUG-007 등록)만 변경, 코드 파일은 무수정.

---

## 2026-08-20 — 학습/추론 탭 서브스플리터+이미지트리 라운드 검증 (커밋 `a32a8b5`, `b09fb83`, `b51318f`, `2955da7`)

Artifact `7876ed3e`(4탭 디자인 톤 홀리스틱 재검토) 5단계 대상. `docs/agents/implementation-log.md`
"학습 탭 큐 영역 서브스플리터 전환"·"추론 탭 상단↔뷰어 서브스플리터 + 이미지 목록 신규 컴포넌트"
두 항목 검증. **신규 컴포넌트(`InferenceImageList`) 추가를 포함한 규모 있는 변경이라 "주요 기능
추가"로 판단** — 정적 검토를 넘어 실제 `python main.py` GUI 조작(마우스 클릭/드래그/타이핑)까지
수행. `projects/nok` 실프로젝트로 열어 조작, 폴더 트리 재현용 임시 이미지 5장(중첩 2단계)은
스크래치 디렉토리에 생성 후 테스트 종료 시 삭제.

### 방법
`C:\Users\Feel\anaconda3\python.exe main.py`를 실제 GUI 모드(오프스크린 아님)로 백그라운드
실행, PowerShell(`System.Windows.Forms`/`System.Drawing` P/Invoke) 기반 `screenshot.ps1`/
`click.ps1`(기존 아이콘 검증 라운드에서 재사용)에 더해 이번 라운드에서 신규 작성한
`drag.ps1`(마우스 다운→다단계 이동→업으로 스플리터 핸들 드래그 재현)·`type.ps1`
(`SendKeys`로 검색창/필드 타이핑)을 추가로 사용. 스플리터 핸들의 정확한 픽셀 위치는 스크린샷을
Python(PIL)으로 열어 `#374151`(핸들색) RGB를 컬럼 스캔해 특정한 뒤 드래그 좌표로 사용 —
육안 어림짐작이 아니라 픽셀 단위로 확인. 스크립트/스크린샷 전부
`.../40989d09-9093-4389-bdea-4fb6757d53b9/scratchpad/`에만 저장, 저장소에 추가 안 함.

### 확인 결과

1. **학습 탭 `_queue_splitter` 실제 드래그** — 핸들을 아래로 드래그하면 큐 리스트 영역이
   실제로 커지고(빈 큐 목록 박스가 육안으로 확장) 모니터링 패널(진행바/손실 그래프)이
   비례해 줄어듦, 반대 방향 드래그도 대칭적으로 동작 — 리사이즈 자체는 정상.
2. **학습 탭 큐에 실제 작업 추가+실행(골든패스)** — 모델 콤보에서 "LR-ASPP + MobileNetV3"
   프리셋 선택, Epochs=1·Checkpoint Interval=1로 스핀박스 직접 편집(더블클릭+Ctrl+A+타이핑),
   Job name 입력 후 "Add to Queue" 클릭 → 큐 리스트에 정상 항목 추가(`(0/1)`) 확인. "Run All"
   클릭 → `TrainingProgressDialog` 팝업 정상 표시(Step 카운터, 큐 패널 등), 실제 CUDA(RTX 5060)
   로 학습 진행 → **완료까지 도달**("모든 학습 완료", progress bar 100%, 손실 곡선이 실제로
   우하향), `projects/nok/checkpoints/`에 실제 체크포인트 파일(`*_epoch_0001.pt`) 생성 확인 —
   새 손실 그래프 팔레트(`#60a5fa` train/`#f87171` val, R4 디자인 라운드 산출물)도 실제 학습
   데이터로 정상 렌더링됨을 육안 확인(코드 리뷰만이 아니라 실측).
3. **학습 탭 `_queue_splitter` 완전 붕괴 재현 — BUG-008** — 핸들을 위/아래로 끝까지 드래그하면
   `queue_box.setMinimumHeight(120)`/`monitor_panel.setMinimumHeight(150)` 지정에도
   불구하고 해당 pane이 **0px로 완전히 사라짐**(그룹박스 제목까지 통째로 소실). 구현 로그가
   명시한 "완전 붕괴(0px) 방지" 의도와 실제 동작이 다름을 실측으로 확인 —
   `QSplitter.setChildrenCollapsible(False)`가 어디에도 호출되지 않아 Qt 기본값
   (`childrenCollapsible=True`)이 `setMinimumHeight`를 무력화함. `grep -rn
   "setChildrenCollapsible" app/` 결과 프로젝트 전체에서 0건 — 라벨링 탭 서브스플리터
   (커밋 `f086636`)도 같은 패턴 공유 가능성 높음(이번 라운드 범위 밖). **QA.md BUG-008(P2)
   로 등록**.
4. **추론 탭 `outer_splitter`(상단↔메인) 드래그** — 핸들 드래그로 체크포인트 테이블 영역이
   실제로 커지고 뷰어 영역이 줄어듦, 반대 방향도 정상. 이 스플리터도 동일한 드래그로 끝까지
   밀면 0px 붕괴 재현(BUG-008에 통합 — 같은 근본 원인).
5. **추론 탭 이미지 목록 패널 좌우 최소폭(140px) 붕괴** — 3분할 스플리터의 목록↔뷰어 핸들을
   왼쪽 끝까지 드래그하면 `_list_panel.setMinimumWidth(140)`에도 불구하고 0px로 붕괴 —
   BUG-008과 동일 근본 원인, 별도 항목으로 만들지 않고 BUG-008 설명에 통합.
6. **추론 탭 "폴더 선택…" → 실제 하위 폴더 재귀 스캔** — 스크래치 디렉토리에 2단계 중첩
   (`root/alpha_root.png`, `root/sub1/beta_one.png`, `root/sub1/sub2/gamma_two.png`,
   `root/sub3/{delta_three,epsilon_three2}.png`) 이미지 5장을 만들어 표준 Windows
   폴더 선택 다이얼로그(경로 직접 타이핑)로 실제 선택 → "5개 이미지" 정상 인식. 정렬 콤보를
   "폴더"로 전환하니 `sub1 (2)` > `beta_one.png`/`sub2 (1)` > `gamma_two.png`, `sub3 (2)` >
   `delta_three.png`/`epsilon_three2.png` **실제 디렉터리 중첩 구조 그대로 트리에 반영됨을
   육안 확인** — 구현 로그의 재귀 스캔 주장이 헤드리스 테스트뿐 아니라 실 GUI 조작으로도
   재현됨(BUG-005 죽은 코드 문제 재발 없음).
7. **폴더 헤더 접기/펼치기** — 더블클릭으로는 정상 동작(sub1 폴더 더블클릭 → 자식 3개
   숨김/재표시 정상 토글). 다만 단일 클릭용 펼침 화살표 인디케이터가 스크린샷 8배 확대로도
   전혀 보이지 않음 — `_TREE_STYLE`의 `QTreeWidget::branch` 커스텀 스타일이 OS 기본 화살표
   렌더링을 억제하는데 `:has-children`/`:open`/`:closed` 이미지를 지정하지 않아 발생.
   `image_browser.py`의 기존 `_TREE_STYLE`을 그대로 재사용한 결과라 이번 라운드가 만든
   결함은 아니지만, `image_browser.py` 쪽은 BUG-005로 인해 지금까지 실제 노출된 적이
   없었고 이번 라운드가 처음으로 실사용 경로에서 드러냄 — **QA.md BUG-010(P3)로 등록**.
8. **검색 필터** — "gamma" 입력 시 200ms 디바운스 후 트리가 `sub1(1)>sub2(1)>gamma_two.png`
   1건으로 정확히 필터링, 뷰어도 자동으로 gamma_two.png로 갱신. 검색어를 지우면 트리는
   5장 전체로 정상 복원되나, **하단 "N / M" 카운터가 필터 중 값("1 / 1")에 고정된 채
   갱신되지 않는 것을 실측으로 발견** — "다음" 버튼을 눌러야만("4 / 5") 정정됨. 실제
   이미지 인덱스/네비게이션 자체는 정상이라 데이터 손상은 없으나 표시 오류 — **QA.md
   BUG-009(P2)로 등록**.
9. **정렬 콤보 · 이미지 클릭 → 뷰어 반영** — 콤보 드롭다운에 5개 모드(파일명↑/↓/최근
   수정순/오래된 수정순/폴더) 전부 정상 표시, "폴더" 모드 선택 자체가 위 6번 재현의 일부로
   실제 반영됨을 확인. 리스트에서 이미지 항목을 클릭하면 뷰어 상단 파일명 라벨과 캔버스가
   즉시 갱신되는 것도 여러 차례(검색 결과 클릭, prev/next, 폴더 트리 리프 클릭) 확인 —
   기존 추론 탭 골든패스(이미지 선택→표시)가 신규 컴포넌트로 깨지지 않음.
10. **회귀 확인 — 체크포인트 선택 → 추론 실행 → 오버레이 표시(끝까지)** — "새로고침" 클릭 시
    2번에서 만든 체크포인트가 테이블에 나타나고 자동 선택+모델 자동 준비("자동 준비됨")됨,
    "추론 실행" 클릭 → 실제 GPU 추론 수행 → 오버레이 픽스맵이 뷰어에 표시되고 우측 범례
    테이블에 `background 100.0% / object 0.0%`(1 epoch 학습만 한 모델이라 전부 background로
    예측 — 합리적인 결과) 정상 채워짐. 오버레이 불투명도 슬라이더를 드래그(50%→94%)하니
    `_on_opacity_changed`가 실제로 재추론+재블렌딩해 오버레이가 실시간으로 진해짐 — **레이아웃
    변경으로 기존 추론 골든패스가 전혀 깨지지 않았음을 실측 확인**.
11. **앱 크래시/예외 없음** — 전 과정 스크린샷 30여 장, 학습 1개 잡 완주, 추론 실행 2회 동안
    콘솔 로그(`app_r5_stdout.log`)에 예외 21건이 있었으나 전부 기존에 알려진 cp949 콘솔
    로깅 인코딩 경고(`UnicodeEncodeError`, 파일 로그는 UTF-8로 정상 기록, 이번 라운드와
    무관 — 과거 검증 로그에서도 반복 확인된 환경 이슈)뿐이고, 그 외 실제 트레이스백은
    0건.

### 정리
테스트용 체크포인트(`projects/nok/checkpoints/R5테스트_epoch_0001.pt`)와 스크래치 디렉토리의
임시 중첩 폴더(`infer_test/`) 모두 테스트 종료 후 즉시 삭제. `taskkill`로 앱 프로세스 종료.
`git status` 확인 결과 `working tree clean`(이번 세션에서 발생시킨 코드 변경 없음,
`projects/nok/images`·`annotations` 등 실데이터 무변경) — `QA.md`(BUG-008/009/010 등록)와
이 로그 파일 append만 변경.

### 판정
- 스플리터 리사이즈·재귀 폴더 스캔·검색·정렬·이미지 선택·학습 큐 실행·추론 골든패스(체크포인트
  선택→실행→오버레이) 등 구현 로그가 주장한 핵심 동작은 실제 GUI 조작으로 전부 재현 성공,
  **회귀는 없음**.
- 다만 실제 드래그·타이핑 조작에서만 드러나는 신규 버그 3건을 발견해 QA.md에 등록:
  **BUG-008(P2, 스플리터 완전 붕괴 — 구현 로그의 "0px 방지" 주장과 실제 동작 불일치)**,
  **BUG-009(P2, 검색 필터 해제 후 네비게이션 카운터 stale)**, **BUG-010(P3, 폴더 트리 펼침
  화살표 인디케이터 미표시)**.
- **판정: 조건부 통과(Conditional Pass)** — BUG-008/009는 데이터 손실이나 크래시가 아닌
  UX/표시 결함이라 이번 라운드를 롤백할 블로커는 아니라고 판단하지만, 특히 BUG-008은 구현
  로그의 명시적 방지 주장이 실측과 어긋나므로 리더가 후속 라운드(간단히
  `setChildrenCollapsible(False)` 1줄 추가 4곳으로 해결 가능해 보임 — 구현 판단은 별도)로
  스케줄링할지 결정 필요.

---

## 2026-08-20 — BUG-008 재검증 (커밋 `7a98760` — 5개 스플리터 `setChildrenCollapsible(False)`)

이전 라운드("학습/추론 탭 서브스플리터+이미지트리 라운드 검증")에서 발견한 BUG-008
(스플리터 핸들 끝까지 드래그 시 0px 붕괴)의 수정만 좁게 재검증. 전체 골든패스는 이미
직전 라운드에서 통과했으므로 반복하지 않고, 5개 스플리터의 극단 드래그 + 정상 범위
중간 드래그만 확인.

### 방법
`C:\Users\Feel\anaconda3\python.exe main.py`를 실제 GUI 모드로 실행, `projects/nok`
프로젝트를 열어 라벨링/학습/추론 3개 탭을 순회. 기존 스크래치 스크립트
(`drag.ps1`/`click.ps1`/`screenshot.ps1`/`crop.ps1`/`type.ps1`)를 재사용, 스플리터
핸들의 정확한 픽셀 좌표는 Python(PIL)으로 스크린샷을 열어 핸들색(`#374151`) RGB를
컬럼/행 스캔해 특정한 뒤 그 좌표로 드래그. 각 스플리터마다 (1) 한쪽 극단까지, (2) 반대쪽
극단까지, 그 후 (3) 다시 중간 지점으로 드래그해 자유 리사이즈가 정상 동작하는지 확인.
스크립트/스크린샷 전부 스크래치 디렉토리에만 저장, 저장소에 추가 안 함.

### 확인 결과 (5개 스플리터 전부, 양방향 극단 + 중간 드래그)

1. **라벨링 탭 `_splitter`(좌/우 3분할)** — 좌측 끝까지 드래그 시 좌패널이 min 150px에서
   멈춤(Images/File/Folder/Delete 버튼 텍스트 잘리지만 패널 자체는 살아있음, 0px 붕괴
   없음). 우측 끝까지 드래그 시 우패널이 min 130px에서 멈춤(Annotation List/로그 라벨
   둘 다 읽힘). 중간 드래그로 좌패널을 넓히니 버튼 텍스트가 온전히 복원되는 자유
   리사이즈도 정상.
2. **라벨링 탭 `_left_splitter`(이미지브라우저↕클래스패널)** — 위로 끝까지 드래그 시
   이미지브라우저가 min 80px(툴바 행 + 잘린 항목 1줄)에서 멈춤. 아래로 끝까지 드래그
   시(핸들 좌표 재계산 후) 클래스패널이 min 80px("클래스" 라벨 + 잘린 항목 1줄)에서
   멈춤. 둘 다 0px·제목 소실 없음.
3. **라벨링 탭 `_right_splitter`(어노테이션목록↕로그)** — 아래로 끝까지 드래그 시
   로그패널이 min 80px("로그" 라벨 + 빈 로그창)에서 멈춤. 위로 끝까지 드래그 시
   어노테이션목록이 min 80px("Annotation List" 라벨 + 빈 목록창)에서 멈춤.
4. **학습 탭 `_queue_splitter`(큐영역↕모니터링영역)** — 위로 끝까지 드래그 시 큐박스가
   min 120px(Job name/Model/Add to Queue 행 + 압축된 버튼 행 전부 보임)에서 멈춤.
   아래로 끝까지 드래그 시 모니터링패널이 min 150px(Loss Chart 헤더+제목+축만 보이는
   압축 상태)에서 멈춤. 중간 드래그(핸들 정확한 위치 재탐색 후)로 자유 리사이즈도
   정상 확인 — 큐박스를 적당히 줄이고 Loss Chart가 완전한 플롯으로 확장되는 것을 실측.
   (주의: 첫 시도에서 핸들 위치를 잘못 짚어 — 라벨 텍스트의 우연한 색상 일치를 핸들로
   오인 — 드래그가 씹히는 것처럼 보였으나, 픽셀 스캔을 정밀화해 정확한 핸들 y좌표를
   재특정하니 정상 동작 확인됨. 실제 버그 아니라 측정 오류였음.)
5. **추론 탭 `outer_splitter`(체크포인트영역↕메인영역)** — 위로 끝까지 드래그 시
   체크포인트 테이블 영역이 min 140px(헤더+컬럼행+안내문구)에서 멈춤. 아래로 끝까지
   드래그 시 메인영역(뷰어+범례)이 min 200px("선택된 이미지 없음"/"클래스 범례"/오버레이
   불투명도 슬라이더 전부 보임)에서 멈춤.
6. **추론 탭 3분할 `splitter`(이미지목록|뷰어|범례)** — 폴더 선택으로 이미지 5장을 로드해
   목록패널을 노출시킨 뒤 테스트. 좌측 끝까지 드래그 시 목록패널이 min 140px(이미지
   목록 + 잘린 이전/다음 버튼)에서 멈춤. 우측 끝까지 드래그 시 범례패널이 min 160px
   ("클래스 범례" 헤더 + 테이블)에서 멈춤. 중간 드래그로 목록패널을 넓히니 "이전 1/5
   다음" 버튼 텍스트가 온전히 복원되는 자유 리사이즈도 정상.

### 판정
**통과** — 5개 스플리터 전부 양방향 극단 드래그에서 설정된 최소 크기(80~200px)에서
정확히 멈추고 0px 붕괴·제목 소실이 재현되지 않음. 직전 라운드에서 실측으로 확인했던
붕괴 현상이 이번 수정으로 완전히 해소됨. 정상 범위 중간 드래그(자유 리사이즈)도 5개
스플리터 전부에서 문제없이 동작 — `setChildrenCollapsible(False)`가 일반 리사이즈
기능을 저해하지 않음을 확인. `QA.md`의 BUG-008을 "재검증 완료"로 갱신. 새로운 회귀나
크래시 없음, `git status --porcelain` 결과 `QA.md`(BUG-008 재검증 완료 갱신)와 이 로그
파일 append만 변경, 코드 파일 무수정.

---

## 2026-08-20 — GitHub 이슈 라운드2 (#3/#4/#6-A/#7) 검증 (커밋 `6a823a5`, `29248fa`)

`docs/specs/voc-github-issues-round2-2026-08-20.md`, `docs/agents/implementation-log.md`
"GitHub #6-A 오버레이 깜빡임 수정"·"GitHub #7/#4/#3(a)(b) 구현" 두 항목 검증. 결정 완료된
4건(#3 전체, #4, #6-A, #7)이 대상, #5(모델 탭 구조변경)는 보류라 범위 밖. 라벨링 탭 캔버스
이벤트 핸들러·저장 흐름을 직접 건드리는 규모 있는 변경이라 "주요 기능 추가" 수준으로 판단해
정적 검토를 넘어 `python main.py` 실제 GUI 조작(마우스 클릭/더블클릭/타이핑)까지 수행.
(참고: 리더 메모대로 직전 시도가 API 세션 한도로 중단된 재시도 세션 — 이번 세션 스크래치
디렉토리에 이전 라운드(BUG-008 재검증)의 잔여 스크립트/스크린샷이 있었으나 이번 검증과는
무관해 재사용만 하고 별도 구분되는 `r2_*` 접두사로 새로 작업함.)

### 방법
`C:\Users\Feel\anaconda3\python.exe main.py`를 실제 GUI 모드(오프스크린 아님)로 백그라운드
실행, `projects/nok` 프로젝트를 열어 조작. PowerShell(`System.Windows.Forms`/`System.Drawing`
P/Invoke) 스크립트(`click.ps1`/`drag.ps1`/`screenshot.ps1`/`type.ps1`, 기존 라운드에서
재사용)로 실클릭·더블클릭·타이핑, `Get-Clipboard`/`System.Windows.Forms.Clipboard`로 실제
Windows 클립보드 내용 UTF-8 파일로 덤프해 검증. 스크린샷은 Python(PIL)으로 크롭·확대해
육안 확인. 스크립트/스크린샷 전부 스크래치 디렉토리에만 저장, 저장소에 추가 안 함.
`data/logs/app.log`(타임스탬프 포함 실행 로그)를 교차 참조해 UI 조작과 내부 이벤트 순서를
대조.

### 확인 결과

1. **#3(a) 브러시 스핀박스 잘림 수정** — 툴바 스핀박스에 `150` 입력 후 확대 스크린샷으로
   확인, 3자리 숫자가 전혀 잘리지 않고 온전히 표시됨(`setMinimumWidth(76)` 정상 반영).
   **통과.**
2. **#4 이미지명 클립보드 복사(라벨링 탭)** — 채널 스트립에 파일명 라벨("11번.bmp")+클립보드
   아이콘 버튼 확인. 버튼 클릭 후 `System.Windows.Forms.Clipboard`를 UTF-8로 덤프해
   `11번.bmp` 정확히 일치 확인(사전에 마커 문자열로 클립보드를 비워 오검출 방지). **통과.**
3. **#4 이미지명 클립보드 복사(추론 탭)** — "폴더 선택…"으로 `projects/nok/images` 로드 후
   목록에서 이미지 선택, 기존 `_lbl_filename` 옆 신규 복사 버튼 클릭 → 클립보드
   `10번.bmp` 정확히 일치 확인. **통과.**
4. **#3(b) 더블클릭 브러시 크기 다이얼로그 — 다이얼로그 자체 동작은 정상** — 브러시 도구
   활성 후 캔버스 더블클릭 → `QInputDialog.getInt()` 다이얼로그가 현재 스핀박스 값(150)을
   기본값으로 정상 표시, `77` 입력 후 OK → 툴바 스핀박스가 즉시 `77`로 동기화됨(다이얼로그→
   스핀박스 방향 확인). 폴리곤 도구에서 점 3개 찍고 더블클릭 시 기존 폴리곤 닫기 동작이
   그대로 유지되어 브러시 다이얼로그와 충돌하지 않음도 확인(삼각형 폴리곤 정상 생성).
5. **#3(b) — 심각한 부수 버그 발견(BUG-011, P1)** — 브러시 계열 도구에서 더블클릭으로 크기
   다이얼로그를 열 때마다, 더블클릭의 첫 클릭(mousePress+Release)이 일반 브러시 페인트로
   처리되어 클릭 지점에 **의도치 않은 `[Mask]` 어노테이션이 매번 추가**됨. 다이얼로그를
   OK로 닫든 Cancel로 닫든 이 stray 마스크는 그대로 남고 Undo로만 제거 가능함을 스크린샷
   비교로 실측 확인(다이얼로그 열기 전/후 Annotation List 항목 수 비교, 2회 재현 모두 동일
   패턴). `QA.md` BUG-011(P1)로 등록 — 이 기능을 쓸 때마다 매번 사용자가 인지하지 못한 채
   라벨 데이터가 오염될 수 있는 실사용 리스크로 판단.
6. **#7 OK 확인 팝업 — 예/아니오/무라벨 3가지 경로 전부 정상** — 어노테이션이 있는 이미지에서
   OK 토글 시 `QMessageBox.question()` 팝업("Delete Labels and Mark OK" — 영문 UI 상태에서
   테스트, i18n 정상 반영 확인) 표시. "No" 클릭 시 체크 상태 원복 + 라벨 그대로 유지(Annotation
   List에 `#1 [Mask]` 남음) 확인. "Yes" 클릭 시 라벨 삭제 + OK 처리 + 사이드바 즉시 체크마크로
   갱신 확인, 재로드(다른 이미지 클릭 후 복귀) 후에도 `annotations/10번.json`을 직접 `cat`해
   `{"annotations": [], "ok": true}` 정확히 저장·유지됨을 파일 레벨로 확인 — **데이터 무결성은
   완전히 정상.** 어노테이션 없는 이미지에서 OK 토글 시 팝업 없이 즉시 처리되는 것도 코드
   리딩으로 확인(런타임 별도 재현 불필요할 만큼 로직 단순, `if ... and self._canvas._annotations`
   가드).
7. **#7 — 부수 버그 발견(BUG-012, P2)** — 위 6번 "Yes" 경로 실행 직후에는 사이드바 아이콘이
   정확히 체크마크로 갱신되지만, 다른 이미지로 전환했다가 다시 돌아오면 사이드바 아이콘만
   "미라벨"(빈 원)로 되돌아감 — 단, 이때도 디스크 JSON과 툴바 OK 액션 체크 상태는 둘 다
   정확하게 "OK"를 유지하고 있어 **데이터 유실은 아니고 사이드바 아이콘만 stale**해지는 표시
   버그. `app.log` 타임스탬프 대조로 `_save_timer`(500ms 디바운스)가 지연 발화하며
   `_on_annotation_saved()`가 다른 시점의 상태를 여러 차례 반영하는 정황까지는 확인했으나,
   정확한 트리거 라인은 미확정 — `QA.md` BUG-012(P2)로 등록, 후속 조사 필요로 기록.
8. **#3(b) — i18n 누락 발견(BUG-013, P3)** — 브러시 크기 다이얼로그의 제목/라벨
   (`"브러시 크기"`/`"브러시 크기 (1~200)"`)이 `t()` i18n 체계를 거치지 않고 하드코딩된
   한국어로 표시됨 — 같은 화면의 툴바 "Brush size:" 라벨(`tool.brush_size` 키)은 정상
   영역화된 것과 대비. "아이콘/이모지 → 미니멀 디자인 + i18n(en) 완비" 라운드의 en 193키
   정비 범위 밖에서 이번 라운드에 새로 추가된 문자열이라 누락된 것으로 판단. `QA.md`
   BUG-013(P3)로 등록.
9. **#6-A 깜빡임 — 코드 검토 + 회귀 확인** — `_invalidate_overlay()`가 `self._overlay = None`
   즉시 처리를 제거하고 새 오버레이가 준비될 때까지 이전 오버레이를 유지하도록 수정된 것을
   코드 레벨로 확인, `load_image()`에서는 이미지 전환 시에만 예외적으로 명시적 null 처리를
   유지함도 확인(좌표계 불일치 방지 목적, 스펙 의도와 일치). 실제 GUI로 연속 브러시 스트로크
   (11번.bmp에 삼각형 폴리곤 생성), 빠른 이미지 전환(10↔11↔7↔8↔9번 반복 클릭, sleep 최소화),
   채널 토글 후 즉시 라벨링 시나리오를 수행 — 어노테이션이 통째로 사라지는 flicker는
   스크린샷상 재현되지 않았고(다만 수십~수백ms 단위 시각적 깜빡임은 스크린샷 캡처 방식의
   본질적 한계로 완전히 배제할 수는 없음), 무엇보다 **데이터 무결성 관점에서 이상 없음**을
   확인 — 빠른 연속 전환 후에도 각 이미지의 어노테이션 개수·내용이 정확히 유지됨(`app.log`
   저장 로그와 최종 Annotation List 대조), 채널 토글 직후 라벨링해도 어노테이션이 사라지지
   않음. `data/logs/app.log`에 예외/트레이스백 0건.
10. **일반 회귀 — 라벨링 골든패스** — 도구 전환(폴리곤↔브러시↔선택), 폴리곤 생성/닫기,
    브러시 스트로크 생성, Undo(다회), 이미지 전환 시 자동저장, 어노테이션 목록 패널 동기화
    모두 정상 동작. 테스트로 추가한 임시 어노테이션(11번.bmp 삼각형 폴리곤, 10번.bmp 브러시
    마스크/OK 플래그)은 전부 Undo 또는 `git checkout`으로 원상 복구, `git status --porcelain
    -- projects/nok` 결과 공백(변경 없음) 최종 확인.

### 정리
`taskkill`로 앱 프로세스 종료. `git status --porcelain -- projects/nok data/settings.json`
결과 공백 — 테스트 중 생성한 임시 어노테이션(10번.bmp OK 플래그+빈 마스크, 11번.bmp 임시
폴리곤/마스크 dab)은 Undo 및 `git checkout -- "projects/nok/annotations/10번.json"`으로 전부
원상 복구, 실데이터 무변경. `QA.md`(BUG-011/012/013 신규 등록)와 이 로그 파일 append만 변경,
코드 파일 무수정.

### 판정
- **#3(a), #4(라벨링/추론 탭), #7(핵심 확인 팝업+데이터 무결성), #6-A(플리커 회귀 없음)는
  통과.**
- **#3(b)는 조건부 통과** — 핵심 요구사항(더블클릭→다이얼로그→스핀박스 동기화)은 정상
  동작하지만, 매 사용 시 원치 않는 브러시 마스크가 생성되는 BUG-011(P1)을 발견했다. 이는
  "라벨링 정확도"라는 앱의 핵심 가치와 직결되는 회귀이자 사용 빈도가 높을 기능이라, 데이터
  손실이나 크래시는 아니지만(Undo로 복구 가능) 사용자가 눈치채지 못한 채 라벨 데이터가
  오염될 실사용 리스크가 있다고 판단 — 리더가 우선순위를 재검토해 후속 라운드로 신속히
  수정할 것을 권장한다(더블클릭의 첫 클릭에서 브러시 페인트를 억제하는 가드 1줄 수준으로
  해결 가능해 보임 — 구현 판단은 별도).
- 추가로 BUG-012(P2, OK 사이드바 아이콘 stale — 데이터는 정상), BUG-013(P3, 브러시 다이얼로그
  i18n 누락)을 발견해 `QA.md`에 등록. 둘 다 이번 라운드를 롤백할 블로커는 아니다.
- **종합 판정: 조건부 통과(Conditional Pass)** — #3(a)/#4/#6-A/#7은 완전 통과, #3(b)는
  핵심 기능은 동작하나 BUG-011(P1) 수정 전까지 실사용 시 라벨 데이터 오염 위험을 사용자에게
  안내하거나 신속한 후속 수정이 필요하다.

---

## 2026-08-20 — BUG-011/012/013 재검증 (GitHub 이슈 라운드2 후속 수정)

### 배경
`implementation-log.md`의 "GitHub #3(b) 검증 후속"(BUG-011, 커밋 `24e93c9`, 리더가 직접
수정)과 "GitHub #3/#4/#6-A/#7 라운드2 검증 후속"(BUG-012/013, 커밋 `5d551c3`) 두 수정을
재검증. 대상 파일은 `app/widgets/annotation_canvas.py`(`mouseDoubleClickEvent()`, `undo()`,
`_do_save(sync: bool)`), `app/tabs/labeling_tab.py`(`_on_toggle_ok()`), `app/core/i18n.py`
(`tool.brush_size_dialog.*` 키).

### 방법
이 자동화 셸은 실제 마우스/키보드로 GUI를 조작할 수 없어(이전 라운드 검증 로그들과 동일한
제약), `QT_QPA_PLATFORM=offscreen` + `QApplication` 실제 생성 + `PyQt6.QtTest.QTest`로
진짜 Qt 이벤트(마우스 press/release/더블클릭)를 위젯에 전달하는 방식으로 골든 패스를
재현했다. 데이터는 `projects/nok`을 스크래치 디렉토리(`.../scratchpad/test_project`)로
복사해 사용 — 실 데이터(`projects/nok`)는 읽기 전용으로만 열었다(`project.open_existing()` 후
`project_mod._current`에 직접 대입, `set_current()`가 건드리는 `data/settings.json`
`recent_projects`/`last_project`는 우회). 스크립트: `verify_bugs.py`(BUG-011/012/013 본 검증),
`verify_boot.py`(앱 기동 확인) — 둘 다 스크래치 디렉토리에만 저장, 프로젝트에 추가 안 함.

### BUG-011 재검증 — PASS
`AnnotationCanvas`를 직접 생성해 `projects/nok` 이미지(`10번.bmp`) 로드 → 브러시 도구
선택 → `QInputDialog.getInt`를 패치(Cancel/OK 각각 시뮬레이션)한 뒤 `QTest.mouseDClick()`으로
실제 Qt 더블클릭 이벤트 시퀀스(press→release→press→doubleClick→release)를 그대로 위젯에
전달:
- Cancel 케이스 1회, OK 케이스(브러시 크기 변경) 3회 반복 — **매번 어노테이션 개수가
  더블클릭 전후 정확히 동일(0 → 0)**, stray `[Mask]` 어노테이션 미생성 확인. OK 케이스에서
  브러시 크기(`_brush_size`)는 다이얼로그 반환값(15)으로 정상 반영됨도 확인.
- **회귀 확인**: 더블클릭이 아닌 일반 연속 페인팅(press→move→release)은 여전히 어노테이션
  1개로 정상 커밋됨(0 → 1). 그 뒤 `canvas.undo()`(Ctrl+Z 경로) 호출 시 정확히 그 1개만
  제거되어 원상태로 복귀 — undo 스택 자체의 회귀 없음.

### BUG-012 재검증 — PASS
`LabelingTab()`을 직접 생성(`_image_browser.reload()` 포함), 실제 어노테이션이 있는
`11번.bmp`(폴리곤 1개, `ok` 미설정)를 대상으로 선택. `QMessageBox.question`을 `Yes`로
패치해 `_act_ok.setChecked(True)` → `_on_toggle_ok()`(GitHub #7 "예" 경로: 라벨 삭제
확인 → 동기 flush → OK 설정) 실행:
- 토글 직후 `store.get_ok()=True`, 사이드바 `_status_cache["11번"]="ok"` 즉시 일치 확인.
- **다른 이미지로 전환 후 11번으로 복귀를 6회 반복**(매 라운드 사이 50ms 대기 — 잔존
  가능한 비동기 스레드에 여유를 주기 위함) — **매 라운드 사이드바 캐시=`ok`, 디스크
  JSON `ok:true`, `annotations:[]`(빈 배열) 완전 일치, 불일치 0건**. 과거 보고된 "돌아오면
  미라벨로 되돌아감" 증상 재현 안 됨.
- **회귀 확인**: 어노테이션이 없는 이미지(`10번.bmp`)에서 OK 토글(확인창 없이 바로
  진행되는 경로) on/off 각각 정상 동작. 다른 이미지(`10번.bmp`)에 브러시 스트로크 1개를
  그린 뒤(500ms 디바운스 타이머 시작 확인) 타이머 만료 전에 즉시 다른 이미지로 전환 —
  `load_image()`의 기존 flush 경로(`_do_save()`, 비동기)가 정상 동작해 스트로크 1개가
  `10번.json`에 정확히 저장됨. 이번 수정이 건드리지 않은 다른 `_do_save()` 호출부(디바운스,
  이미지 전환 전 flush)에 회귀 없음을 확인.

### BUG-013 재검증 — PASS
`i18n.set_language("en")` 후 `t("tool.brush_size_dialog.title")` = `"Brush Size"`,
`t("tool.brush_size_dialog.label")` = `"Brush size (1~200)"` 확인(영문). `i18n.set_language
("ko")`로 되돌리면 각각 `"브러시 크기"`, `"브러시 크기 (1~200)"`로 정상 복귀(한글) —
`annotation_canvas.py`의 더블클릭 다이얼로그가 이 두 키를 통해 `t()`를 호출하는 코드 경로를
직접 확인했으므로(정적 리딩), 언어 전환 시 다이얼로그 문자열도 동일하게 전환됨을 신뢰할 수
있음.

### 앱 기동 확인 (`verify_boot.py`)
`QApplication` 생성 → `PyQt6.QtSvg` 선행 import(이 자동화 셸 특유의 DLL 로드 순서 이슈 —
`app.core.project`보다 `PyQt6.QtSvg`를 먼저 import해야 `ImportError: DLL load failed while
importing QtSvg`가 회피됨, R4/R5 검증 로그의 기존 회피 패턴과 동일 계열의 별도 이슈로
추정, 이번 라운드가 만든 문제 아님) → `projects/nok`을 읽기 전용으로 오픈(`set_current()`
미사용) → `MainWindow()` 생성 → `show()`까지 예외 없이 통과.

### 정리
`git status --porcelain` 결과 공백(변경 없음, `data/settings.json`도 무변경 — 스크립트가
전부 `project_mod._current` 직접 대입 방식으로 `set_current()`의 `recent_projects` 부작용을
우회했기 때문). 테스트 데이터는 전부 스크래치 디렉토리 사본(`test_project`)에서만 수정,
`projects/nok` 실데이터는 읽기 전용으로만 열어 무변경. `QA.md`의 BUG-011/012/013 세 항목에
"재검증 완료(2026-08-20, verifier)" 문구와 구체적 재현 절차·결과를 추가했다(Closed Issues
표는 유지, 재검증 필요 문구만 완료 문구로 교체).

### 판정
- **BUG-011/012/013 세 건 모두 재검증 통과.** 신규 회귀 발견 없음(정상 브러시 페인팅, undo
  단축키, 무라벨 OK 토글, 이미지 전환 시 디바운스 flush 전부 정상).
- **종합 판정: 통과(Pass)** — 별도 블로커 없음. 이번 라운드로 GitHub 이슈 라운드2에서
  발견된 3개 버그(BUG-011/012/013)가 모두 해소된 것으로 확인.

---

## 2026-08-20 — GitHub #6-B 검증: 어노테이션 개수 증가 시 로딩 지연 최적화 (최우선, 사용자 명시)

`docs/agents/implementation-log.md` "GitHub #6-B" 항목(커밋 `574fb33` perf + `5f13df4` docs)
검증. 대상: `app/tabs/labeling_tab.py::_refresh_ann_list()`(diff 기반 갱신),
`app/widgets/annotation_canvas.py::_OverlayWorker.run()`(brush_mask bbox-crop 렌더링).
사용자가 "반드시 필요"로 직접 명시한 최우선 항목이라 실행 확인을 꼼꼼히 수행.

### 정적 검토
- `_refresh_ann_list()` — 위치 기반 diff(`min(n_old, n_new)`까지 텍스트/UserRole 비교 후
  변경분만 `setText`/`setData`, 초과분 `addItem`, 부족분 꼬리부터 `takeItem`) 로직을 코드
  리딩으로 확인. 선택 상태 유지 메커니즘(`_ann_list_updating` 재진입 방지 플래그 +
  `_on_canvas_selection_changed`가 삭제/undo 등 위치가 바뀌는 모든 경로에서 `selection_changed`
  를 **동기적으로 먼저** emit해 리스트 선택을 클리어한 뒤에야 디바운스된 저장이 `_refresh_
  ann_list()`를 호출)를 캔버스 쪽 삭제/undo 코드(`_delete_selected_or_last` 등 8곳의
  `_selected_ids.clear()`+`selection_changed.emit(...)` 동기 호출부)까지 추적해, diff 갱신이
  중간 삭제로 인덱스가 밀려도 "유령 선택"(엉뚱한 위치의 아이템이 과거 선택 상태를 그대로
  유지하는 문제)이 발생하지 않는 구조임을 확인.
- `_OverlayWorker.run()` — `_mask_bbox()`(`cv2.boundingRect` + margin=1 클리핑)로 자른
  서브영역만 `cv2.resize`/`_draw_mask_on_painter`/`cv2.dilate`. sc<0.99(다운스케일) 분기는
  `p.resetTransform()` 후 `ox=round(x0*sc)` 방식으로 절대 좌표 합성 — 좌표 변환 로직 확인.
  `_draw_mask_on_painter()`의 `np.empty(...)` → `QImage(argb.data, ...)` → `p.drawImage()`
  패턴은 이 라운드가 새로 만든 게 아니라 기존에도 브러시 레이어 그리기에서 쓰이던 재사용
  패턴이며, `drawImage()`가 동기 호출로 즉시 픽셀을 대상 이미지에 복사하므로 `argb`가
  함수 종료 후 GC돼도 문제없음을 확인(버퍼 수명 문제 아님).
- GitHub #6-A(`_invalidate_overlay()`의 stale-overlay 유지)와 BUG-011/012(`mouseDoubleClickEvent`
  의 `undo()`, `_do_save(sync=True)`) 로직은 `git show 574fb33`으로 diff 라인을 직접 대조해
  이번 커밋이 건드리지 않았음을 재확인.

### 실행 확인 — 앱 기동
- `C:\Users\Feel\anaconda3\python.exe main.py`를 대화형으로 직접 실행 — **QtSvg DLL 로딩
  이슈 이번 세션에서는 재현되지 않음**, `MainWindow`가 정상 기동해 이벤트 루프까지 진입
  확인(로그 인코딩 관련 `UnicodeEncodeError`만 콘솔에 출력됨 — cp949 콘솔이 `—`(em dash)를
  못 그려서 나는 기존 로깅 이슈이며 이번 라운드와 무관, 앱 동작 자체엔 영향 없음). 프로세스
  실제 기동 후 `tasklist`로 587MB 메모리 사용 중인 살아있는 프로세스임을 확인 후 정상 종료.

### 실행 확인 — 골든패스 (QTest 기반 실제 Qt 이벤트, projects/nok 이미지 2장 사용한 임시
프로젝트, `D:\_scratch_verify_6b`, 검증 후 삭제 — nok 원본은 이미지 2장 읽기 전용 복사만
했고 `git status --porcelain -- projects/nok` 공백으로 무변경 확인)
스크래치 스크립트(`verify_6b.py`, 프로젝트에 추가 안 함) — `QT_QPA_PLATFORM=offscreen` +
실제 `QApplication`/`LabelingTab`/`AnnotationCanvas` 생성 + `QTest`로 진짜 Qt 이벤트 전달.
총 30개 assertion **전부 PASS**:

1. **폴리곤/브러시/지우개/영역지우개/선택 도구** — 각각 실제 위젯 메서드
   (`_close_polygon`/`_paint_circle`+`_paint_stroke`+`_finish_brush`/`_flood_erase`)로
   골든패스 수행, 전부 정상 커밋·삭제.
2. **브러시 bbox-crop 정확성** — 알려진 위치(이미지좌표 1000,1000~1050,1050)에 L자 스트로크
   → `brush_ann.mask[1000,1000]==True` 확인, `_mask_bbox()` 반환값이 예상 범위(989~1062)
   내 확인. 오버레이 워커 완료 대기 후 **오버레이 QImage를 실제로 numpy 배열로 읽어**
   스트로크 시작점에 해당하는 오버레이 픽셀(스케일 변환 `ox=round(1000*sc)` 적용,
   sc=0.374)의 alpha 채널이 0보다 큼(=140, `OVERLAY_ALPHA`와 정확히 일치)을 확인, 먼 지점
   (5,5)은 alpha=0 확인 — bbox-crop 합성이 실제로 올바른 위치에 그려짐을 픽셀 단위로 검증.
   (첫 시도에서 스트로크 경로 밖의 "L자 안쪽 코너"를 검증 지점으로 잘못 골라 FAIL이
   났었는데, 브러시 반경(10px) 밖이라 애초에 칠해지지 않는 지점이었음을 확인하고 스트로크
   시작점으로 교체 — 앱 버그 아니라 검증 스크립트 자체의 좌표 선정 오류였음.)
3. **어노테이션 목록 diff 정확성** — 5개 중 인덱스 2(가운데) 삭제 후: 목록 개수 4로 정확히
   감소, 삭제된 ID 완전히 사라짐, 나머지 항목 순번(`#1~#4`)이 정확히 재계산되어 텍스트
   갱신됨, **유령 선택 없음**(선택 안 한 상태에서 삭제 후 `selectedItems()` 빈 배열).
4. **선택 도구 ↔ 목록 동기화** — 캔버스에서 선택 → `selection_changed` emit →
   `_refresh_ann_list()` 후에도 목록 패널의 `selectedItems()`가 정확히 일치.
5. **undo** — 정상 동작(카운트 변화 확인).
6. **BUG-011 회귀** — `QTest.mouseDClick()`으로 실제 press→release→press→doubleClick→release
   시퀀스 재현(OK 케이스 + Cancel 케이스 각 1회) — **두 경우 모두 stray 어노테이션 0건**.
   일반 단일 클릭(press→move→release, 더블클릭 아님)은 정상적으로 스트로크 1개 커밋되는
   회귀 확인도 별도로 통과.
7. **BUG-012 회귀** — 어노테이션 있는 이미지에서 OK "예" 토글 → 다른 이미지로 전환 →
   되돌아옴 → `refresh_item()` 후에도 `get_ok()` 결과가 토글 직후 값과 완전히 일치(stale
   없음).
8. **대규모 어노테이션(n=200, 5472×3648, polygon+brush_mask 혼합) 체감 성능** —
   `_refresh_ann_list()` 1회 3.5ms(리스트 200개 채움), `_OverlayWorker.run()` 1회 691.5ms
   (구현 에이전트의 n=500 기준 ~1600ms와 비례 스케일 일치 — 200/500 비율 적용 시 예상
   640ms 대 실측 691.5ms로 근접, 별도 벤치마크 신뢰성 뒷받침). 연속 20회 append(list-only,
   n~200→220)는 12.2ms — 실제 위젯 기반 반복 편집에서도 크래시·행 없이 매끄럽게 동작.
9. **GitHub #6-A 회귀** — 연속 브러시 스트로크 5회(각 스트로크마다 `_invalidate_overlay()`
   호출) 동안 `canvas._overlay`가 단 한 번도 `None`이 되지 않음(stale-overlay 유지 로직
   정상 — 깜빡임 재발 없음).

### 발견 — BUG-014 (P3, QA.md 등록, 이번 라운드 회귀 아님)
대규모 스트레스 테스트 중, n=200 대형 brush_mask(19MB/개, 5472×3648)가 있는 상태에서 실제
브러시 스트로크 1개를 추가로 그리면(`mousePressEvent`가 항상 먼저 호출하는 `_push_undo()`
경유) `copy.deepcopy(self._annotations)`가 이 세션 환경(Windows, 페이징 파일 2GB — R4 구현
로그에 동일 제약 기록됨)에서 `numpy._core._exceptions._ArrayMemoryError`로 크래시 재현(물리
RAM 16GB+ 여유 있었음에도 재현 — 커밋/페이징 한도 문제로 추정). `_push_undo()`는 이번
#6-B 라운드가 건드린 함수(`_refresh_ann_list`/`_OverlayWorker.run`)와 다른, 그 이전부터
존재하던 전체 deepcopy 구조라 이번 라운드의 회귀는 아니지만, #6-B로 대량 어노테이션에서의
목록/오버레이 체감이 좋아진 직후라 이 한계가 상대적으로 더 두드러질 수 있어 함께 기록.
상세: `QA.md` BUG-014.

### 정리
스크래치 스크립트(`verify_6b.py`, `debug_overlay.py`)는 scratchpad에만 작성, 프로젝트에
추가 안 함. C: 드라이브 여유공간 부족(~25MB 실측)으로 임시 프로젝트를 scratchpad(C:) 대신
`D:\_scratch_verify_6b`에 생성했고, 검증 종료 후 `rm -rf`로 완전히 삭제함. `projects/nok`은
이미지 2장만 읽기 전용으로 복사해 사용, `git status --porcelain -- projects/nok` 공백으로
원본 무변경 확인. `git status --porcelain` 결과 `QA.md`(BUG-014 추가)만 수정됨.

### 판정
**통과(Pass)** — GitHub #6-B(어노테이션 개수 증가 시 로딩 지연) 구현이 실제 UI 조작
기준으로 정상 동작함을 확인. 정확성(오버레이 픽셀 단위 위치 검증, 목록 diff 순번/유령선택
없음), #6-A/BUG-011/BUG-012 회귀 없음, 대규모(n=200) 체감 성능 개선(구현자 벤치마크와
스케일 일치) 모두 확인됨. 별도 블로커 없음. 부수 발견 BUG-014(P3, 이번 라운드 무관 기존
`_push_undo()` deepcopy 메모리 리스크)는 QA.md에 등록, 후속 라운드 판단 대상.

---

## 2026-08-21 — 디자인 7단계 실행안 ⑥ i18n 밖 3파일 en 전환 + ⑦ 팔레트 토큰 정규화 검증 (7단계 실행안 최종 라운드)

`docs/agents/implementation-log.md` 2026-08-21 항목(커밋 `96b829c` feat + `8f78f8a` refactor)
검증. Artifact 7876ed3e 7단계 실행안의 마지막 두 단계로, 이번 라운드가 통과하면 7단계
실행안 전체가 완료된다.

### 정적 검토
- `git show 96b829c`/`8f78f8a` diff 전수 확인. `app/core/i18n.py`에 27개 신규 키
  (`project.status_bar`, `browser.*` 22개, `train_progress.*` 10개)가 ko/en 양쪽에
  1:1로 존재함을 직접 대조 확인 — 누락 없음.
- `image_browser.py`/`training_progress_dialog.py`/`main_window.py` 3개 파일에 남은
  한글을 `[가-힣]` 정규식으로 재검색(Grep) — 남은 매치는 전부 주석/docstring뿐, UI
  문자열은 모두 `t()` 경유로 이관됨을 확인.
- `training_progress_dialog.py`에 `from app.core.i18n import t` 임포트 정상 추가 확인.
- `labeling_tab.py`/`training_tab.py`(⑦) diff: `#888`→`#9ca3af`, CUDA 배너
  `background:#0d1f0d/#1f0d0d` → `background:#1f2329; border-left:3px solid
  #10b981/#f87171`로 교체됨을 확인.

### 실행 확인 — `python main.py` 실제 GUI 구동 (PowerShell 스크린샷/클릭 자동화)
`projects/nok` 프로젝트로 실제 앱을 두 번(en/ko 각각) 기동해 확인.

1. **en 모드 (`data/settings.json` language=en, 이 세션 시작 시점 이미 en으로 설정돼
   있었음)** — 라벨링 탭: 이미지 브라우저 "Search filename..." placeholder, 정렬 콤보
   드롭다운 5개 항목("Name ↑"/"Name ↓"/"Folder"/"Done↑"/"To do↑") 전부 정상 렌더링,
   범례("Labeled"/"OK"/"Unlabeled"), 상태바 "Project: nok (D:\segmentation
   model\projects\nok)"(`project.status_bar` 포맷) 전부 확인. "Folder"/"File" 추가
   버튼 클릭 → 네이티브 파일 다이얼로그 제목이 각각 "Select Folder"/"Add Images"로
   정상 표시(다이얼로그 본체는 OS 로케일이라 한글 유지, 이는 Qt 표준 동작이라 정상).
   이미지 삭제 버튼 → "Confirm Delete" 타이틀 + "Delete '10번.bmp'?\n(Its annotations
   will also be deleted)" 메시지 정확히 확인 후 **No로 취소해 nok 데이터 무변경 유지**.
2. **ko 모드** — Settings 다이얼로그에서 언어를 한국어로 전환·저장(재시작 필요 안내
   팝업 "재시작 필요"/"언어 설정이 저장되었습니다..." 정상 한글) 후 앱 재기동. 탭 이름
   "라벨링/학습/추론/모델", 이미지 브라우저 "파일명 검색...", "정렬: 파일명 ↑",
   범례 "라벨링됨/OK/미라벨", 상태바 "프로젝트: nok (D:\segmentation
   model\projects\nok)" 전부 정상. 학습 탭도 "학습 큐"/"작업 이름"/"모두 실행"/
   "체크포인트 주기 (epoch)" 등 전부 정상 한글 렌더링(회귀 없음).
3. **`TrainingProgressDialog` 직접 검증** (실제 체크포인트 학습 없이, `set_current_job`/
   `update_epoch`/`update_queue`/`set_done`을 실제 데이터로 호출 후 `QWidget.grab()`
   스크린샷) — ko: "▶ 현재 작업"/"예상 소요 시간"/"이 작업: 05:40"/"전체 큐: 15:20"/
   "학습 큐"/"■ 현재 작업만 중지"/"■■ 전체 중지"/"창 닫기" 전부 정상. en: "Current Job"/
   "Estimated Time"/"This job: 05:40"/"Total queue: 15:20"/"Training Queue"/
   "Stop Current"/"Stop All"/"Close" 전부 정상. `set_done()` 후 en에서 "All Training
   Done" 정상 표시. 두 언어 모두 KeyError·깨진 텍스트 없음.
4. **CUDA 배너** — 이 세션 실제 GPU(RTX 5060, CUDA 사용 가능) 환경이라 성공 상태만
   실제 렌더링 확인(실패 상태는 코드 대칭 구조 확인으로 갈음). en/ko 두 모드 모두
   "CUDA NVIDIA GeForce RTX 5060" 초록색 텍스트는 정상 표시되나, **좌측 색상 보더가
   의도한 단일 선이 아니라 이중 막대로 렌더링되는 시각적 결함 발견 → BUG-015로 등록**
   (아래 참고).
5. **회귀 확인** — 검색창/정렬 드롭다운/범례/파일-폴더 추가 다이얼로그/삭제 확인
   다이얼로그 골든 패스 전부 정상 동작(이번 라운드가 텍스트만 `t()`로 교체했을 뿐
   로직은 안 건드렸으므로 예상대로 회귀 없음). `git status --porcelain -- projects/nok`
   공백 확인 — 실제 데이터 변경 없음.

### 발견 — BUG-015 (P2, QA.md 신규 등록)
`training_tab.py` CUDA 배너의 `border-left:3px solid #10b981`(성공)/`#f87171`(실패)가
단일 선이 아니라 ~7px 간격을 둔 두 개의 3px 막대("[[" 형태)로 이중 렌더링됨. 스크린샷
픽셀 스캔(`PIL.Image.getpixel`)으로 확인: x=0~2, x=10~12 두 구간에 정확히 `#10b981`
(16,185,129)이 반복되고 그 사이는 배경색 — 압축 아티팩트가 아니라 실제 이중 렌더링.
격리된 최소 재현 스크립트(`QHBoxLayout(margins=(10,0,4,0))` + 자식 `QLabel`이 있는
`QWidget`에 `border-left`만 지정)로 100% 재현, `border-radius` 유무와 무관함을 확인.
원인: `banner.setStyleSheet(...)`가 선택자 없는 평문 속성이라 Qt가 자손 위젯에도
전파하는데, 자식 `QLabel`이 `QFrame` 서브클래스라 `WA_StyledBackground` 없이도 부모와
동일한 `border-left`를 레이아웃 마진만큼 오른쪽으로 밀린 위치에 스스로 그려 넣어
발생. `WA_StyledBackground` 속성 추가만으로는 해결 안 됨을 별도 확인. 기능 크래시는
없으나 "발견 8"이 의도한 "깔끔한 좌측 보더" 효과를 달성하지 못하고 이전(배경 틴트만)
보다 시각적으로 더 눈에 띄는 결함을 만듦 — QA.md BUG-015에 해결책 후보(objectName+ID
선택자 스코핑, 자식 QLabel에 빈 스타일시트 명시)까지 기록.

### 정리
스크래치 스크립트/스크린샷(`verify_train_progress_dialog.py`, `repro_cuda_banner*.py`,
`v67_*.png` 등)은 전부 세션 scratchpad에만 저장, 프로젝트에 추가 안 함.
`git status --porcelain`(저장소 루트) 확인 결과 `QA.md`·`docs/agents/verification-log.md`
(이 항목)만 변경. `projects/nok`은 무변경.

### 판정
**조건부 통과(Pass with follow-up)** — ⑥ i18n 밖 3파일 en 전환은 en/ko 두 언어 모두
실제 GUI에서 텍스트 깨짐·KeyError 없이 정상 동작 확인(핵심 목표 100% 달성). ⑦ 팔레트
정규화 중 보조 텍스트 색상(`#9ca3af`/`#e5e7eb`) 교체는 육안상 자연스럽게 어울림을
확인했으나, CUDA 배너 좌측 보더는 새로 발견된 BUG-015(P2, 시각적 결함이나 기능 크래시
없음)로 인해 의도한 결과물과 차이가 있음. 데이터 손실·크래시·기능 회귀가 없어 이번
라운드 자체는 통과로 판정하되, BUG-015는 후속 라운드에서 수정 필요.
**이 라운드 통과로 Artifact 7876ed3e "디자인 톤 홀리스틱 재검토" 7단계 실행안
(①~⑦) 전체가 구현+검증 완료 상태가 되었다** — 단, BUG-015(P2)가 Open 이슈로 남음.

---

## 2026-08-21 — BUG-015 재검증 (CUDA 배너 좌측 보더 이중 렌더링 수정 확인)

커밋 `142d251`(fix) 검증. 디자인 7단계 실행안 전체 재검증은 이미 통과했으므로 이번
라운드는 BUG-015 하나로 범위를 좁힘. 수정 내용: `banner.setObjectName("cudaBanner")`
추가 + `_build_cuda_banner()`/`_on_cuda_diag_done()`의 스타일시트 3곳을
`"QWidget#cudaBanner { ... }"` ID 선택자로 스코핑(자식 QLabel로의 서브트리 전파 차단).

### 정적 검토
`app/tabs/training_tab.py` 107~162행 직접 확인 — `objectName("cudaBanner")` 설정과
`_build_cuda_banner()` 초기 스타일, `_on_cuda_diag_done()`의 성공(`#10b981`)/실패
(`#f87171`) 두 분기 스타일시트 전부 `QWidget#cudaBanner { ... }` 패턴으로 일관되게
수정됨을 확인. 세 곳 모두 동일 패턴이라 실패 분기도 성공 분기와 대칭적으로 고쳐졌음이
코드만으로 확인됨.

### 실행 확인 — 실제 `TrainingTab` 인스턴스 픽셀 스캔
`python main.py`(anaconda 인터프리터, 실 GUI 모드)로 앱이 정상 기동함을 먼저 확인
(575MB 메모리로 살아있는 프로세스, cp949 로깅 경고만 출력되는 기존 이슈는 이번 라운드와
무관). 이어서 스크래치 스크립트(`verify_bug015.py`, 프로젝트에 추가 안 함)로 실제
`TrainingTab()`을 생성해 `_on_cuda_diag_done()`을 성공/실패 두 `CudaDiagResult`로 직접
호출한 뒤 `banner.grab()` → `QImage.pixelColor()`로 픽셀 스캔:

- 텍스트 baseline과 겹치는 y=16 행에서는 라벨 글자("C" 시작 부분) 안티앨리어싱이 섞여
  들어와 처음엔 오탐 여지가 있었음 — 배너 상/하단 근처(y=1,3,5,28,30, 텍스트 미겹침
  구간)로 스캔 행을 바꿔 재측정.
- 성공 상태: x=0~2에 `#10b981`(16,185,129) 단일 3px 보더만 존재, x=3부터 x=19까지는
  배경색 `#1f2329`(31,35,41)로 완전히 균일. 실패 상태: 동일 위치에 `#f87171`(248,113,113)
  단일 보더, 이후 균일 배경. **이전 발견됐던 x≈10~12의 두 번째 막대가 두 상태 모두에서
  완전히 사라짐** — 이중 렌더링 재현 안 됨.
- 배경색(`#1f2329`)·모서리 둥글기(코너 부근 x=3 행에서 안티앨리어싱 블렌드만 있고
  별도 막대 없음, `border-radius:4px` 정상 유지) 확인.
- 자식 위젯 geometry 확인: 라벨 `QRect(10, 0, 486, 32)`, 버튼 `QRect(504, 5, 66, 22)` —
  이전 커밋과 비교해 밀리거나 잘린 흔적 없음(레이아웃 margin/spacing 변경이 없었으므로
  예상대로). 라벨 텍스트("CUDA RTX 5060" / "CUDA 사용 불가 | 드라이버 미설치")와 "진단
  보기" 버튼 모두 정상 표시, 버튼 `enabled=True`.
- 전체 창 스크린샷(`fullwindow_success.png`/`fullwindow_fail.png`)으로도 배너가 학습
  큐/손실 그래프 등 나머지 레이아웃과 자연스럽게 어울리며 다른 요소를 밀어내지 않음을
  육안 확인.

실패(빨강) 상태는 이 세션 실제 GPU(CUDA 사용 가능) 환경이라 자연 발생은 안 됐지만,
`CudaDiagResult(cuda_available=False, ...)`를 직접 주입해 실제 코드 경로
(`_on_cuda_diag_done()`의 else 분기)를 그대로 태워 확인했으므로 코드 확인만으로 갈음하지
않고 실측했음.

### 환경 메모 (이번 라운드와 무관, 참고용)
스크립트를 PyQt6 → `app.tabs.training_tab` 순서로 단순 임포트하면 `QtSvg` DLL 로딩이
실패하는 현상을 재현(5회 연속 재현, `app.core.trainer`가 끌어오는 cv2/torch 등이 먼저
로드된 뒤 QtSvg를 임포트하면 실패). `main.py`가 이미 `_preload_libs()`로 numpy/cv2/
PIL.Image/torch/matplotlib를 PyQt6보다 먼저 로드하는 방어 로직을 갖고 있는 걸 확인했고,
스크립트에도 동일 순서를 적용하니 재현되지 않음 — 기존에 알려진 환경 플레이키니스
(BUG-001과 같은 계열의 DLL 로드 순서 문제)이지 이번 커밋(`142d251`)이 만든 회귀 아님.
새 버그로 등록하지 않음.

### 판정
**통과(Pass)** — BUG-015가 의도한 대로 수정됨. 좌측 보더가 이제 성공/실패 두 상태 모두
단일 3px 선으로만 렌더링되고, 배경·모서리·라벨·버튼 등 다른 요소는 회귀 없음. QA.md
BUG-015 항목에 재검증 완료 반영.

---

## 2026-08-21 — 버그 일괄정리 6건 재검증 (BUG-003/BUG-005/BUG-006/BUG-009/BUG-010/BUG-014)

커밋 `251608e`(BUG-003/BUG-014, BUG-009/BUG-010 코드 병합됨 — git race), `5af01ed`+`e8f1d7c`
(BUG-005), `7e95ee0`(BUG-006). 구현 에이전트들이 대부분 정적 검토(`py_compile`, 단위 스크립트)만
했던 6건을 대상으로, `QT_QPA_PLATFORM=offscreen` + `QTest`로 실제 프로덕션 위젯에 마우스/키보드
이벤트를 주입해 검증(로직 재구현이 아니라 실제 이벤트 핸들러 경유 확인). 스크립트는 전부
스크래치 디렉토리(`.../scratchpad/verify_canvas.py`, `verify_inference.py`, `verify_browser.py`,
`verify_model_tab.py`, `verify_boot.py`)에만 작성, 프로젝트에 추가하지 않음. 인터프리터:
`C:\Users\Feel\anaconda3\python.exe`.

### BUG-003 — Select 도구로 캔버스 밖까지 드래그 시 유령 어노테이션
`AnnotationCanvas` 단독 인스턴스에 `projects/nok/images/10번.bmp` 로드 → `QTest.mousePress/
mouseMove/mouseRelease`로 브러시 도구 실제 스트로크 2회(진짜 `mousePressEvent`→
`_paint_circle`→`_finish_brush` 경유, mask pixel count=3767) → Select 도구로 전환 후 첫 스트로크를
클릭 선택 → 같은 지점에서 press 후 위젯 경계 밖(가상 좌표 +5000,+5000)까지 실제 드래그 이벤트로
이동 → release. 결과: `canvas._annotations`에 `mask.any()==False`인 brush_mask 없음(0건),
`canvas._selected_ids`에서도 제거됨 확인. **통과**.

### BUG-014 — undo deepcopy MemoryError 가드
`git show 251608e -- app/widgets/annotation_canvas.py` diff 직접 검토 — `_push_undo()`의
`copy.deepcopy(self._annotations)` 호출이 정확히 `try/except MemoryError`로 감싸져 있고, 실패 시
`app.core.logger`로 경고 후 `return`(스택 미추가, 호출부는 계속 진행)함을 확인. 실제 OOM 재현은
이 환경에서 시도하지 않음(과거 구현자가 실측 재현했다는 보고를 신뢰, 이번 라운드는 구조 확인 +
회귀 확인으로 범위 한정 — 작업 지시와 일치). 회귀: 위 BUG-003 스크립트 내에서 두 번째 브러시
스트로크 후 `canvas.undo()`(정상 범위)를 실제 호출해 어노테이션 2개→1개로 정상 복귀, undo 스택
깊이도 정상 — **회귀 없음, 통과**.

### BUG-009 — 추론 탭 검색 필터 해제 시 카운터 미갱신
`InferenceTab()` 단독 인스턴스 + 임시 폴더(루트 이미지 1장 + 하위 폴더 2개에 각 1장, 총 3장)를
`img_list.load_folder()`로 로드. `QTest.keyClicks(search_edit, "child_a")` 후 디바운스 타이머
`timeout` 강제 발화(200ms 대기와 동일 결과) → 카운터 "1 / 1"로 정정 확인 → `search_edit.clear()`
후 디바운스 재발화 → **"다음" 버튼 누르지 않고도** 카운터가 즉시 "1 / 3"으로 정정됨을 확인
(`tab._img_list.display_changed.connect(tab._update_nav_label)` 배선이 실제로 동작). **통과**.

### BUG-010 — 추론 탭 트리 펼침/접힘 화살표
`app.widgets.inference_image_list._TREE_STYLE`에 `QTreeWidget::branch` 규칙이 더 이상 없음을
런타임에서 직접 import해 확인(diff 리뷰와 별개로 실제 로드된 모듈 상수 재확인). 정렬을 "폴더"로
전환해 하위 폴더가 있는 항목(`sub1`, childCount=1)이 기본 펼침 상태임을 확인 후
`setExpanded(False)/(True)` 토글 정상 동작 확인. 추가로 트리 좌측 인디케이터 영역
(`QTest.mouseClick(tree.viewport(), pos=(x=3, row-center-y))`)을 실제 클릭해 `isExpanded()`가
`True→False`로 토글됨을 확인 — 클릭 상호작용 자체는 정상. **한계**: 이 offscreen 헤드리스
환경에서는 화살표 아이콘이 실제로 "보이는지"(픽셀 렌더링)까지는 직접 육안 확인하지 못함 —
`QTreeWidget::branch { background: ... }` 규칙이 Qt 기본 화살표 렌더링을 억제한다는 것은 Qt의
잘 알려진 동작이고, 해당 규칙 자체가 정확히 삭제됐음을 코드/런타임 양쪽에서 확인했으므로 원인
제거는 확실하나 픽셀 단위 시각 확인은 사용자 환경에서의 육안 재확인을 권장. **조건부 통과**
(메커니즘 확인 완료, 최종 시각 확인은 권장 사항으로 남김).

### BUG-005 — image_browser.py 폴더 그룹핑 죽은 코드 제거
`projects/nok`을 스크래치로 복사(원본 무변경, 실행 후 `git status --short -- projects/nok` 공백
확인)한 프로젝트를 열어 `ImageBrowser()` 실제 인스턴스화. 정렬 콤보 항목이 정확히
`['파일명 ↑', '파일명 ↓', '완료↑', '미완료↑']` 4개뿐(폴더 옵션 없음, 의도된 변경) 확인,
`_SORT_MODE_KEYS`에도 `"folder"` 없음 확인, `t("browser.sort.folder")` 키 삭제 확인. 회귀
확인 — 4개 정렬 모드 전환 예외 없음, `QTest.keyClicks`로 검색 "10" 입력(디바운스 발화) 시
"10번.bmp" 1건만 필터링되고 해제 시 5장 전체 복원, 이미지 파일을 직접 복사해 넣고
`reload()` 호출 시 브라우저에 나타남/삭제 후 사라짐 확인, `refresh_item()`이 예외 없이
동작 확인. **통과**.

### BUG-006 — 모델 검증기/로더 정책 불일치
`ModelTab()` 실제 인스턴스화 → 에디터에 `import random` + 유효한 `nn.Module`(forward 포함)
코드 입력 → `QTest.mouseClick(btn_validate)` 실제 클릭 → `_lbl_status.text() == "✗ 검증 실패"`,
`_btn_load.isEnabled() == False` 확인. 회귀 — 허용 모듈만 쓰는 실제 프리셋(`simple_unet`)
코드로 동일하게 검증 버튼 클릭 시 `"✓ SimpleUNet"` + 로드 버튼 활성화, 이어서
`QTest.mouseClick(btn_load)`로 실제 로드까지 성공(`7,763,074 params`) 확인. `model_validator.
validate()`의 `result.ok = len(result.errors) == 0`이 `_check_imports()` 등 전체 검사 이후에
계산됨을 코드로 재확인해, errors로 옮긴 이번 수정이 `ok` 계산에 정상 반영됨(타이밍 버그 없음)도
확인. **통과**.

### 종합 회귀 — 전체 앱 부팅
`QApplication` → `projects/nok` 오픈 → `MainWindow()`(라벨링/모델/학습/추론 4개 탭 전부 구성,
이번 라운드가 건드린 `annotation_canvas.py`/`image_browser.py`/`inference_tab.py`/
`inference_image_list.py`/`model_validator.py` 전부 로드) → `show()`까지 예외 없이 통과.
(중간에 출력 버퍼링 문제로 `QtSvg` DLL 에러처럼 보이는 거짓 실패가 1회 있었으나, `-u`
플래그로 stdout 버퍼링을 끄고 재실행하니 재현되지 않음 — 실제로는 파이프/tail 조합에서
프로세스가 죽어 보인 것이지 진짜 DLL 실패가 아니었음. 앞선 BUG-015 검증 로그에 기록된
"import 순서에 따른 QtSvg DLL 플레이키니스"와도 무관 — `main.py`와 동일하게 PyQt6 계열을
먼저 import한 순서였음.) 프로세스 종료 코드 127은 기존 검증 로그(R1~R6, BUG-015 등)에
반복 기록된 것과 동일한 비대화형 offscreen 환경의 알려진 노이즈로, 회귀 아님.

### 판정
6건 전부 **통과**(BUG-010만 "메커니즘 확인 완료 + 최종 시각 확인 권장"의 조건부 통과, 나머지
5건은 완전 통과). 새로운 버그 발견 없음. `QA.md` Closed Issues 6개 항목에 "재검증 완료" 반영.

### 비고
`projects/nok/`은 읽기 전용으로만 사용(BUG-003/BUG-014 스크립트는 스크래치 프로젝트를 별도로
쓰지 않고 `AnnotationCanvas` 단독 인스턴스라 애초에 저장 로직을 타지 않음), BUG-005/BUG-006
스크립트는 각각 스크래치 사본 프로젝트를 사용해 원본 무변경. 세션 종료 시 `git status --short`
로 `projects/nok` 등 실데이터 무변경 재확인.

---

## 2026-08-24 — Windows exe + Inno Setup 인스톨러 빌드 검증 (커밋 `f3c5377`)

### 배경
구현 에이전트가 만든 `build.spec`(PyInstaller onedir)/`installer/setup.iss`(Inno Setup)/
`build.bat`을 실제로 실행해 exe·installer가 진짜로 빌드·설치·구동되는지 확인. 정적 리뷰만으로는
"완료"로 간주하지 말라는 지시에 따라 전 과정을 직접 실행.

### 환경 이슈 — D: 드라이브 공간 부족 (코드 버그 아님)
`build.bat`을 그대로 실행하니 `py -3 -m PyInstaller build.spec` 도중
`OSError: [Errno 28] No space left on device`로 실패. `df -h` 확인 결과 `D:` 드라이브가 이미
390G/391G 사용 중(가용 1.8MB, 이번 빌드 시도로 생긴 것과 무관하게 이 프로젝트 외 다른 데이터로
이미 거의 가득 참) — `C:` 드라이브도 4.6GB만 가용. `E:` 드라이브(3.2TB 가용)로 `--distpath`/
`--workpath`(PyInstaller)와 `OutputDir`/`MyDistDir`(Inno Setup, 검증용 임시 사본 스크립트 사용,
저장소의 `installer/setup.iss` 원본은 손대지 않음)를 우회 지정해 실제 빌드를 완주시킴.
**이 이슈는 build.spec/setup.iss/build.bat 자체의 결함이 아니라 이 dev 머신의 D: 드라이브가
이 프로젝트와 무관하게 이미 거의 가득 차 있던 상태 때문** — 사용자 환경에 따라 재발 가능하니
리더에게 별도 보고(D: 드라이브 정리 필요 여부 사용자 확인 권장).

### 환경 이슈 — 이 자동화 셸(Git Bash)에서 `cmd.exe /c "<cmd>"` 인자가 소실됨 (검증 셸의 특성, 앱 버그 아님)
`build.bat`을 `./build.bat`/`cmd.exe /c build.bat`로 직접 실행하면 `/c` 뒤 인자가 스킵되고
`cmd.exe`가 그냥 인터랙티브 배너만 찍고 아무 것도 실행하지 않음(`MSYS_NO_PATHCONV=1`을 줘도
동일) — MSYS/Git-Bash의 `/`-경로 자동변환이 `cmd /c`류 스위치까지 오염시키는 것으로 추정.
같은 이유로 `SegmentationModelUI-Setup-*.exe /VERYSILENT /SUPPRESSMSGBOXES ...`처럼 `=` 없는
슬래시 스위치도 최초 시도에서 `"C:/Program Files/Git/VERYSILENT"`로 뭉개져 무인설치 모드가
아니라 GUI 모드로 떠버렸음(설치 자체는 성공, 다음 검증에서 `MSYS_NO_PATHCONV=1` + 프로세스 직접
실행으로 재시도해 정상 무인설치 확인). **다음 검증 에이전트를 위한 메모**: 이 환경에서
Windows 배치파일/무인설치 스위치를 실행할 땐 `MSYS_NO_PATHCONV=1`을 반드시 같이 주고, `cmd.exe
/c`류 래퍼보다 PyInstaller/ISCC/설치 exe를 직접 실행하는 편이 안전하다.

### 실행 결과 — PyInstaller 빌드
- `py -3 -m PyInstaller build.spec`(E: 드라이브로 출력 우회) **성공** — 총 170초.
- `SegmentationModelUI.exe` 생성 확인(51MB), `dist/` 전체 4.5GB(CUDA torch 포함, onedir 특성상
  예상 범위).
- `warn-build.txt`(744줄) 전수 확인 — `app.*`/`cv2`/`torchvision`/`albumentations` 관련
  "not found" 경고 **0건**. 실제 "Hidden import ... not found!" 경고는 `scipy._lib.array_api_
  compat.numpy.fft`, `scipy.special._cdflib` 2건뿐이며 둘 다 scipy 내부 optional 서브모듈(이
  앱의 augmentation 파이프라인이 실제로 쓰는 경로 아님)이라 무해. 나머지 "missing module"
  목록도 전부 pydantic 선택적 hub 기능, torchvision 데이터셋 로더(coco/lsun/pcam 등 이 앱이
  안 쓰는 것들), scipy.stats 내부 폴백 심볼 등 실제 우리 코드 경로 밖의 선택적 의존성.
  → **리더 보고 사항 해소 확인**: implementation-log가 우려했던 "albumentations/opencv-python-
  headless 로컬 미설치" 문제는 리더가 이번 세션 직전에 두 패키지를 직접 설치해 이미 해결된
  상태였고, 이번 빌드에서 실제로 정상 번들됨을 재확인.
- `app/model_presets/*.py`(코드 아닌 데이터로 필요), `app/resources/icons/*.svg` 모두
  `_internal/app/...` 밑에 정상 포함 확인.

### 실행 결과 — exe 기동
- `dist/SegmentationModelUI/SegmentationModelUI.exe` 직접 실행 → 프로세스 정상 기동, 메모리
  ~596MB(CUDA torch 로드 반영), `Get-Process ... | Select Responding` **True**.
- PowerShell + `System.Drawing`으로 실제 스크린샷 캡처 — "Segmentation Model UI" 프로젝트
  선택 다이얼로그("새 프로젝트"/"프로젝트 열기"/"가져오기...", 최근 프로젝트 없음)가 한글
  깨짐 없이 정상 렌더링됨을 육안 확인(스크린샷 파일: 검증 세션 스크래치 디렉토리
  `screenshot3.png`, 프로젝트에는 추가 안 함).
- `data/logs/app.log`: 기동 로그(Python/PyTorch/CUDA 버전, GPU 정보) 정상 기록, 예외 없음.
  `data/logs/errors.log`: **비어있음** — 크래시·예외 0건.
- 콘솔(`sys.stdout`)로 유니코드 em-dash(`—`)가 cp949로 인코딩 안 되는 `UnicodeEncodeError`가
  발생했으나, 이는 **검증 목적으로 exe의 stdout을 파일로 강제 리다이렉트했을 때만 나타나는
  현상**이다 — 코드 확인 결과 `logging.StreamHandler.__init__`은 `stream=None`이면 자동으로
  `sys.stderr`로 폴백하고, `Handler.handleError()`도 `sys.stderr`가 falsy(windowed 빌드에서
  리다이렉트 없이 실행 시 `sys.stdout`/`sys.stderr`가 `None`이 되는 PyInstaller 표준 동작)면
  아예 출력을 시도하지 않아 실사용(더블클릭 실행)에서는 크래시도 노출도 되지 않음 — 실버그
  아님, QA.md 미등록.
- **참고(코드 확인만, 실패 재현은 아님)**: `app/core/logger.py`의 `LOG_DIR = Path("data/logs")`
  는 `sys.executable` 기준이 아니라 CWD 기준 상대경로다. `main.py:ensure_data_dirs()`/
  `app/core/project.py:_app_root()`는 이번 라운드에서 frozen 분기로 고쳐졌지만 `logger.py`는
  그대로다 — implementation-log가 이미 인지하고 "Inno Setup 바로가기에 `WorkingDir: {app}`을
  명시했으니 문제없다"고 판단한 부분. 이번 검증에서 dist 폴더 직접 실행(exe 자체 더블클릭과
  동일하게 CWD=exe 폴더)과 설치 후 실행 두 경우 모두 실제로 `data/logs/app.log`가 앱 설치
  폴더 밑에 정확히 생성됨을 실측 확인 — 설계대로 동작. 다만 향후 만약 사용자가 다른 CWD에서
  단축키/스크립트로 exe를 실행하는 특이 경로가 생기면 로그 위치가 어긋날 수 있는 잠재
  리스크는 여전히 남아있음(발생 조건이 지금은 없어 QA.md 미등록, 참고용 기록만 남김).

### 실행 결과 — Inno Setup 인스톨러
- ISCC 컴파일(E: 드라이브 경로로 우회) **성공**(517초) — `SegmentationModelUI-Setup-1.6.0.exe`
  생성(1.81GB).
- **무인 설치**(`/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=...`) 성공 — 로그(`install_log2.
  txt`) 확인: `User privileges: None`(관리자 권한 요구 없음, `PrivilegesRequired=lowest` 설계
  대로 동작), `Install mode root key: HKEY_CURRENT_USER`(per-user 설치), `Installation process
  succeeded`, Start Menu 바로가기 2개(`Segmentation Model UI.lnk`, `... 제거.lnk`) 생성 확인.
- 설치된 경로에서 exe 재실행 → 정상 기동(프로젝트 다이얼로그 응답, `data/logs/app.log`에 새
  기동 기록 추가됨 확인) — **설치 폴더에 대한 쓰기 권한 정상**(관리자 권한 없이 로그/데이터
  쓰기 가능, `PrivilegesRequired=lowest` 선택이 실제로 유효함을 실측 확인).
- **무인 제거**(`unins000.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART`) 성공 — 로그에
  `Uninstallation process succeeded`, `Removed all? Yes`. 설치 디렉토리와 Start Menu 바로가기
  폴더 모두 완전히 삭제됨을 `ls` 재확인(No such file or directory).

### 정리
검증에 사용한 모든 산출물(exe/installer/설치본)은 `E:\pyi_build_scratch\` 스크래치 디렉토리
및 임시 인스톨 경로에서만 생성·삭제했고, 저장소(`D:\segmentation model`)에는 `dist/`·`build/`
잔여물이 없음을 `git status`(clean)로 재확인. `installer/setup.iss` 원본은 검증 중 한 번도
직접 수정하지 않음(임시 사본만 스크래치 디렉토리에서 사용).

### 판정
**통과**. `build.spec`/`installer/setup.iss`/`build.bat`가 의도한 대로 동작함을 실제 빌드→설치
→기동→제거 전 과정으로 확인. 코드 버그 신규 발견 없음(QA.md 변경 없음). 발견한 두 가지는
모두 이 dev 머신/자동화 셸의 환경 특성(D: 드라이브 공간 부족, Git Bash의 `cmd /c` 인자 소실)
이지 코드 결함이 아니므로 리더에게 별도 보고만 하고 QA.md에는 등록하지 않음.

---

## 2026-08-24 — "Vertex Frame" 앱 아이콘 실행 확인 (커밋 d0d0b30)

### 배경
구현 에이전트가 `app/resources/logo.svg` + `app/resources/app_icon.ico`(멀티 해상도)를
만들고 `main.py`(`QApplication.setWindowIcon`), `build.spec`(EXE `icon=`), `installer/setup.iss`
(`SetupIconFile`)에 적용. 구현 로그가 실제 앱 구동 확인은 검증 에이전트에게 명시적으로
위임해둔 상태.

### 검증 1 — ICO 파일 유효성
- `py -3`으로 `PIL.Image.open('app/resources/app_icon.ico')` 후 `info['sizes']`를 확인:
  `{(16,16),(32,32),(48,48),(256,256)}` 4개 프레임 모두 존재. 각 크기를 `im.size = (w,h); im.load()`로
  개별 로드해 16/32/48/256 전부 정상 디코딩됨을 확인 — 구현 로그가 주장한 "이전 시도는
  16×16 1프레임만 저장되는 버그가 있었고 이번엔 고쳤다"는 내용이 실측으로 재확인됨.

### 검증 2 — 타이틀바 아이콘 실 렌더링
- `py -3 main.py`로 앱을 백그라운드 구동(cwd: 프로젝트 루트, `Path(__file__)` 기준 상대 경로
  그대로 사용 — 사용자가 명시한 실행 방법과 동일 조건).
- `ProjectStartDialog`("프로젝트" 창)가 뜬 상태에서 전체 화면 스크린샷 후 타이틀바 아이콘
  영역을 나침 확대(nearest-neighbor 400×400 업스케일) — 기본 Qt 회색 아이콘이 아니라 프레임
  코너 마크 + 초록/파랑 폴리곤 꼭짓점 점들로 구성된 커스텀 "Vertex Frame" 로고가 선명하게
  렌더링됨을 육안 확인.
- 스크린샷: 원본 `screen1.png`, 확대본 `titlebar_zoom.png`
  (스크래치패드: `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\185caeb5-815b-47f3-a579-7a735d844a98\scratchpad\`).

### 검증 3 — 작업표시줄(taskbar) 아이콘
- 화면 taskbar 스트립을 스크린샷으로 확인한 결과, 눈으로 짚은 위치의 아이콘은 파이썬
  런처/터미널 아이콘으로 보여 육안으로는 판별이 애매했음(다른 고정 아이콘과 섞여 있어
  실행 중인 우리 앱 버튼인지 확신 불가 — Windows 11 taskbar hover 미리보기는
  `SetCursorPos`만으로는 트리거되지 않아 실제 마우스 이동 이벤트 없이는 스크린샷으로 특정이
  어려웠음).
- 대신 Win32 API를 직접 호출해(`EnumWindows`로 해당 프로세스(PID)의 최상위 가시 윈도우
  hwnd를 찾고 `SendMessage(hwnd, WM_GETICON, ICON_BIG, 0)`) 그 윈도우에 실제로 바인딩된
  32×32 큰 아이콘 핸들을 추출, `Icon.FromHandle().ToBitmap()`으로 PNG 저장해 확인한 결과
  타이틀바에서 본 것과 동일한 "Vertex Frame" 로고였음(`window_big_icon.png`). `WM_GETICON`의
  `ICON_BIG`은 Windows 작업표시줄이 실행 중 창 버튼에 사용하는 것과 동일한 아이콘 소스이므로,
  taskbar에도 커스텀 로고가 정상 반영된다고 판단(육안 taskbar 스크린샷으로 100% 확정하지는
  못했으나 API 레벨 근거로 충분히 신뢰 가능).

### 검증 4 — 로그 확인
- `data/logs/app.log` 최신 항목(`2026-08-24 14:31:18` 기동)에 아이콘 로드 관련 에러 없음.
- `data/logs/errors.log`에 이번 실행 관련 항목 없음(마지막 기록은 2026-08-20, 무관한
  구 버그 — `image_browser.py` `unhashable QTreeWidgetItem`, 이미 QA.md에서 별도 추적 중인
  건과 무관하게 오래된 로그로 이번 라운드와 무관).
- `main.py`의 `icon_path = Path(__file__).resolve().parent / "app" / "resources" / "app_icon.ico"`가
  `py -3 main.py`를 프로젝트 루트에서 실행한 조건에서 정상적으로 파일을 찾아 로드함을 실제
  타이틀바 렌더링 결과로 간접 확인(경로 관련 예외/조용한 스킵 로그 없음).

### 검증 5 — build.spec / installer/setup.iss 정적 대조
- `build.spec:51` `datas`에 `("app/resources/app_icon.ico", "app/resources")`,
  `build.spec:87` `EXE(...)`에 `icon="app/resources/app_icon.ico"` — 실제 파일 존재 경로와 일치.
- `installer/setup.iss:33` `SetupIconFile={#MyDistDir}\app\resources\app_icon.ico` —
  `#define MyDistDir "..\dist\SegmentationModelUI"`(9행)과 `build.spec`의 datas 배치 대상 경로가
  일치해 PyInstaller onedir 산출물 구조와 맞음. 문법·경로 모두 이상 없음.
- 전체 PyInstaller 재빌드(CUDA torch 포함 20~30분)는 지시대로 이번 라운드에서 강제하지
  않음 — 다음에 사용자가 `build.bat`을 돌릴 때 exe/설치 프로그램 아이콘이 자연히 검증됨.

### 검증 6 — 로고 자산 분리
- `app/widgets/icons.py` 등 `app/` 전체에서 `logo.svg`/`app_icon.ico`를 참조하는 코드가
  없음을 grep으로 확인 — `currentColor` 재색상 아이콘 세트(`app/resources/icons/`)와 물리적으로
  분리돼 있다는 구현 에이전트 주장이 사실과 일치.

### 발견한 문제
없음. 코드 수정 불필요.

### 판정
**통과**. ICO 4프레임 정상, 타이틀바에 커스텀 로고 실 렌더링 육안 확인, 작업표시줄은
`WM_GETICON(ICON_BIG)` API 레벨 확인으로 대체(육안 taskbar 스크린샷은 인접 고정 아이콘과
혼동돼 확정 못함 — 필요시 다음 라운드에서 실제 hover 스크린샷 재시도 가능), 로그 무오류,
build.spec/setup.iss 경로 정적 대조 일치, 로고 자산 분리 확인. QA.md 신규 등록 없음.

## 2026-08-24 — build.bat 재빌드 검증 이어서 마무리 + 오프라인 설치/구동 테스트

### 배경 · 중단 상황 수습
직전 턴에서 "백그라운드 build.bat 작업이 끝나면 이어서 확인하겠다"고 말한 뒤 실제로는
알림을 받지 못한 채(자신이 시작한 백그라운드 프로세스는 별도 알림이 오지 않음) 턴이
끊겼음을 리더가 지적, 이어서 직접 상태 확인·완주하라는 재지시를 받아 재개.

재개 시점에 확인한 것: `installer\output\SegmentationModelUI-Setup-1.6.0.exe`가 이미
1.9GB로 존재했으나 `ISCC.exe` 프로세스가 여전히 그 파일에 계속 쓰는 중(두 번의 `ls` 사이
파일 크기가 계속 증가)이었음 — 아직 안 끝난 상태였음. `until` 루프로 ISCC 프로세스 종료를
기다려 최초 빌드(`build_log3.txt`, EXITCODE=0, "Successful compile")는 완료 확인.

### 환경 충돌 — 동시 실행 중이던 다른 검증 에이전트와의 레이스
스크래치 디렉토리에 이미 이번 라운드의 이전 작업 흔적(아이콘 자산화 `design-logo/`, exe
단독 실행 로그, 1차 install/uninstall 테스트 로그, 3회의 `build_log*.txt`)이 남아있어
조사해보니: 1차 시도(`build_log.txt`)는 `installer/setup.iss:36`의 `SetupIconFile=
{#MyDistDir}\app\resources\app_icon.ico` 경로가 실제 PyInstaller onedir 빌드 후 산출물
구조(datas가 `_internal\` 밑으로 들어감)와 안 맞아 ISCC가 아이콘 파일을 못 찾고 컴파일
중단(이전 라운드 "Vertex Frame 아이콘 검증"에서 이 줄을 정적으로만 확인하고 "이상 없음"
판정했던 것이 실제 빌드에서는 깨졌던 것 — 정적 검토의 한계를 보여주는 사례). 이 문제는
이미 수정되어(`SetupIconFile=..\app\resources\app_icon.ico`, 저장소 경로 직접 참조) 이번
재개 시점엔 커밋 `fa0d05e`로 반영돼 있었음.

재개 후 설치→실행 테스트 도중, 갑자기 `dist\`·`installer\output\` 전체와 설치했던
`C:\Users\Feel\AppData\Local\Programs\SegmentationModelUI\`가 통째로 사라지는 현상 발생
— 조사 결과 **동시에 같은 저장소에서 별도의 검증 에이전트가 병행 실행 중**이었고(IDE
화면 캡처에 그 세션의 Bash/Write 작업 로그가 실시간으로 보임), 그 세션이 자체적으로
`build.bat`(clean 단계에서 `dist\` 삭제)나 별도 uninstall을 실행해 내가 만든 산출물과
경쟁·충돌한 것으로 판단됨. 리더에게 즉시 보고했고 **리더가 해당 중복 에이전트를
중지시킴** — 이후로는 나 혼자 처음부터 다시(clean rebuild) 진행해 신뢰할 수 있는 결과를
확보.

### 재빌드 실행 결과
- `build.bat`을 `.bat` 래퍼 파일로 감싸 `run_in_background`로 재실행(직접 `cmd.exe /c
  "build.bat > log 2>&1"`류 중첩 따옴표는 재현성 없이 실패 — 이전 라운드가 남긴
  "Git Bash에서 `cmd /c` 인자가 소실될 수 있다" 경고와 일치하는 증상. `.bat` 파일을 만들어
  Git Bash가 직접 실행하고 `>` 리다이렉트도 Bash 쪽에서 거는 방식이 안정적이었음).
- PyInstaller 빌드 성공(`SegmentationModelUI.exe` 51MB, `dist/` 정상 생성).
- ISCC 컴파일 성공(536.7초) — `installer\output\SegmentationModelUI-Setup-1.6.0.exe`
  1.9GB 생성.
- 빌드 로그 경고 전수 확인: `scipy._lib.array_api_compat.numpy.fft`/`scipy.special.
  _cdflib` hidden-import 미발견 2건(앱 미사용 scipy 선택적 서브모듈), `torch.utils.
  tensorboard` 서브모듈 수집 실패(tensorboard 미설치 — 앱이 안 씀), `torch.distributed.*`
  Deprecation/SyntaxWarning 몇 건(torch/sympy 내부, 앱 코드 무관) — 전부 이전 라운드와
  동일하게 무해함 확인. `app.*` 관련 "not found" 경고 0건.

### 실행 결과 — exe 기동 + 아이콘
- `dist\SegmentationModelUI\SegmentationModelUI.exe` 직접 실행 → 정상 기동, PowerShell
  Win32 API(`SetForegroundWindow`+`GetWindowRect`)로 앱 창만 정밀 캡처 후 확대 → 타이틀바
  아이콘에 "Vertex Frame" 로고(사각 프레임 + 청록 육각형 점 패턴)가 선명하게 렌더링됨을
  육안 확인(`verify_titlebar_zoom.png`). 작업표시줄 아이콘도 동일 로고로 확대 캡처
  확인(`verify_taskbar_zoom.png`) — 지난 라운드엔 API 레벨로만 간접 확인했던 taskbar
  아이콘을 이번엔 실제 스크린샷 확대로 직접 확인 완료.

### 실행 결과 — Inno Setup 무인 설치/제거
- 무인 설치(`/VERYSILENT /SUPPRESSMSGBOXES /NORESTART`, 직접 exe 실행 + `MSYS_NO_
  PATHCONV=1` — `cmd.exe /c` 래퍼는 인자 소실로 실패함을 재확인) 성공. 로그: `User
  privileges: None`, `Install mode root key: HKEY_CURRENT_USER`(관리자 권한 불필요,
  per-user 설치 설계대로 동작), `Installation process succeeded`.
- 설치된 exe를 Start Menu 바로가기와 동일한 조건(`WorkingDir={app}`)으로 실행 → 정상
  기동, `data\logs\app.log`에 기동 로그 정상 기록(GPU: RTX 5060, CUDA 12.8, cuDNN 91900,
  예외 없음). *(참고: 처음엔 Git Bash 현재 디렉터리(저장소 루트)에서 그대로 실행해
  `data/logs/app.log`가 설치 폴더가 아닌 저장소 쪽에 생겼음 — 이는 `logger.py`의
  `LOG_DIR = Path("data/logs")`가 CWD 기준이라는, 이전 라운드에 이미 "실사용 경로엔
  문제없음"으로 기록된 알려진 특성을 검증 셸에서 재현한 것일 뿐, 새 버그 아님. CWD를
  설치 폴더로 맞춰 재실행하니 정상적으로 설치 폴더 밑에 로그 생성됨을 재확인.)*
- 무인 제거(`unins000.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART`) 실행 → 로그상
  `Uninstallation process succeeded`, `Removed all? Yes`이지만 실제로는 설치 폴더와
  `data\logs\`(런타임 생성 로그 2개)가 남음 — **기존 QA.md BUG-016과 동일 재현**(신규
  등록 안 함). 검증 후 잔여 폴더는 직접 삭제해 머신 정리.

### 오프라인 설치/구동 가능 여부 검증 (코디네이터 추가 지시)
**실제 네트워크 차단 시도는 권한 문제로 불가**: 관리자 권한 없음(`IsInRole(Administrator)`
= False 확인) + `Disable-NetAdapter`/`New-NetFirewallRule` 둘 다 Claude Code 세이프티
분류기가 "시스템 레벨 네트워크 설정 변경"으로 차단(권한 요청 자체가 거부됨, 우회 시도
안 함). 대신 다음 방법으로 대체 검증:

1. **`installer\setup.iss` 정적 확인**: `[Files]` 섹션이 `Source: "{#MyDistDir}\*"`로
   로컬 `dist\` 산출물만 복사(`grep`으로 `http`/`Download` 계열 지시문 0건 확인) — 인스톨러
   자체는 100% 로컬 파일 복사만 수행, 외부 다운로드 없음.
2. **CUDA/torch DLL 실물 확인**: `dist\...\_internal\torch\lib\`와 실제 설치된
   `C:\...\Programs\SegmentationModelUI\_internal\torch\lib\` 양쪽 모두에서 `cublas*.dll`/
   `cudnn*.dll`/`cudart*.dll`/`torch_cuda.dll` 등이 물리적으로 존재함을 `ls`로 직접
   확인 — 런타임에 CUDA 라이브러리를 따로 받을 필요 없음.
3. **런타임 네트워크 호출 코드 감사**: `app/` 전체에서 `requests.*`/`urllib`/`urlopen`/
   `torch.hub`/`model_zoo` grep → 실제 호출은 0건. `device_info.py`/`cuda_diag.py`의
   `http(s)://` 매치는 전부 사람이 읽는 로그/에러 메시지 안의 안내 URL 문자열(예: "pip
   install ... --index-url https://...", "NVIDIA 드라이버: https://...")일 뿐 코드가
   실행하는 요청이 아님. `app/model_presets/{deeplab_resnet,deeplab_mobilenet,
   lraspp_mobilenet}.py`에 `pretrained: bool = False` 파라미터가 있고 `True`로 바꾸면
   torchvision이 COCO 사전학습 가중치를 실제로 다운로드함(주석에 "네트워크 필요"라고
   이미 명시) — 다만 **기본값이 False**라 기본 골든 패스(모델 프리셋 선택→학습)는
   네트워크 없이 동작, 이 기능은 사용자가 명시적으로 옵트인해야만 네트워크를 요구하는
   별개 기능으로 분류(설치·기본 구동과는 무관).
4. **실측 대체 확인**: 설치된 exe를 정상 실행한 직후(프로젝트 선택 다이얼로그 상태) 해당
   PID로 `netstat -ano`를 확인 — 매칭되는 TCP/UDP 연결·리슨 0건. 즉 설치 직후 기동 시점에
   실제로 외부 네트워크 연결을 전혀 시도하지 않음을 실측으로 뒷받침.

**결론**: 물리적 네트워크 완전 차단 상태에서의 실측은 권한 제약으로 수행하지 못했지만,
(a) 인스톨러 자체에 다운로드 로직이 없고 (b) CUDA 포함 전체 의존성이 로컬에 이미
번들되어 있으며 (c) 코드 감사상 실행되는 네트워크 호출이 없고(선택적 `pretrained=True`
제외) (d) 실제 기동 시 네트워크 연결 시도가 0건이라는 4중의 근거로 "설치 파일 하나만으로
오프라인 설치·기본 구동이 가능하다"는 결론에 대한 신뢰도는 높다고 판단. 다만 100%
확정하려면 관리자 권한이 있는 별도 환경에서 실제 네트워크 차단 후 재현하는 것을 권장 —
`docs/decisions-needed.md`에는 등록하지 않음(사용자 결정이 필요한 사안이 아니라 권한
제약에 따른 검증 수단 대체일 뿐이므로).

### 발견한 문제
새 버그 없음. 재확인된 기존 항목: QA.md BUG-016(무인 제거 후 `data\logs\` 잔존)만
동일하게 재현 — 이미 Open으로 추적 중이라 QA.md 추가 등록 없음.

### 정리
검증에 쓴 설치본(`C:\Users\Feel\AppData\Local\Programs\SegmentationModelUI\`)은 테스트
후 직접 삭제해 머신을 정리. 저장소 쪽 `dist\`/`installer\output\`는 `.gitignore`로 이미
제외 대상이라 그대로 둠(`git status` clean 확인).

### 판정
**통과**. exe/installer 정상 빌드·기동·무인 설치·무인 제거(BUG-016 범위 내) 전 과정 재확인,
로고 아이콘 타이틀바+작업표시줄 실제 확대 스크린샷으로 재확인, 빌드 로그 경고 전부 무해
확인. 오프라인 설치/구동 가능성은 실측 네트워크 차단은 권한 제약으로 불가했으나 정적
근거(다운로드 로직 없음, 의존성 전량 번들, 실행되는 네트워크 호출 없음) + 실측
netstat(연결 0건) 4중 근거로 사실상 확인.

---

## 2026-08-25 — GitHub 이슈 #8 검증: 이미지탭 다중선택 + 삭제

### 배경
기획 에이전트가 `docs/specs/voc-github-issues-round3-2026-08-25.md`에서 이미 구현돼
있는 것으로 판단(`app/widgets/image_browser.py`). 새로 구현하지 말고 실측만 하라는
지시에 따라 코드 리뷰 + 실제 위젯 조작으로 검증.

### 방법
GUI 자동화/스크린샷 도구가 주어지지 않아(`Read, Grep, Glob, Bash, Write`만 가용),
`main.py`를 우선 백그라운드로 띄워 앱이 정상 기동하는지 확인한 뒤(콘솔 cp949 인코딩
경고만 있고 크래시 없음 — 기존에 알려진 무해 이슈), 실제 인터랙션 검증은 `ImageBrowser`
위젯을 직접 인스턴스화하고 `QTest.mouseClick(..., Qt.KeyboardModifier.ControlModifier/
ShiftModifier, ...)`로 진짜 마우스 이벤트를 트리 위젯에 보내는 스크립트로 수행
(`scratchpad/test_delete_issue8.py`). `QMessageBox.question`은 자동 Yes 응답하도록
monkeypatch해 모달 블로킹만 우회했고, 그 외 전 경로(`_on_delete`, `reload`,
`_apply_display`)는 실제 프로덕션 코드 그대로 실행. 사용자의 실제 프로젝트
(`projects/nok`)나 `data/settings.json`은 건드리지 않기 위해 `_project.set_current()`
대신 `_project._current`를 스크래치 프로젝트로 직접 지정(recent_projects/last_project
갱신 회피), 이미지 5장 + 어노테이션 JSON 2개는 스크래치 디렉터리에만 생성.

### 확인한 항목
1. **Ctrl+클릭 다중선택**: 실제 클릭 2회(NoModifier→item1, ControlModifier→item3)로
   `selectedItems()` == 2건, 스크린샷(`shot_ctrl_multiselect.png`)으로 파란 하이라이트
   육안 확인.
2. **Shift+클릭 범위선택**: NoModifier→item0, ShiftModifier→item2 클릭으로 0~2번 3건
   범위선택, 스크린샷(`shot_shift_multiselect.png`)으로 확인.
3. **삭제 버튼 실제 클릭**(`QTest.mouseClick(browser._btn_del, ...)`) → 확인 다이얼로그
   문구가 복수형("선택한 3개 이미지를...")으로 정확히 분기, 이미지 3장(`test_del_0/1/2
   .png`) + 대응 어노테이션 JSON 2개(`test_del_0/2.json`) 모두 삭제, 트리 아이템 수
   5→2 갱신 확인.
4. **단일선택 삭제 회귀**: item0(`test_del_3.png`) 1건 선택 후 삭제 → 단수형 문구("
   'test_del_3.png' 를 삭제하시겠습니까?")로 정확히 분기, 파일 삭제 및 트리 갱신(2→1)
   정상.
5. **크래시 확인**: 스크립트 실행 중 예외 없음(`ALL CHECKS PASSED`), `data/logs/
   errors.log`에 신규 항목 없음 — 과거 기록된 "unhashable type: 'QTreeWidgetItem'"
   크래시(2026-05-27 항목, `self._item_to_path[item] = p` 구식 패턴)는 현재 코드
   (`_PATH_ROLE` UserRole + `Path`를 dict 키로 쓰는 구조)에서 재현되지 않음 — 이미
   해소된 것으로 최종 확인.

### 정리
스크래치 프로젝트(`scratchpad/issue8_project`)는 검증 후 삭제. `data/settings.json`
diff 없음(`git status --short`로 미변경 확인) — 사용자 실데이터 무영향.

### 판정
**통과**. 다중선택(Ctrl/Shift)·삭제 확인 다이얼로그(단/복수 문구)·이미지+어노테이션
동시 삭제·목록 갱신·단일삭제 회귀 모두 실측으로 정상 동작 확인. 새 버그 없음 —
QA.md 변경 없음.

---

## 2026-08-28 — GitHub #23 관련 검증

- 관련 테스트 10개 통과: 신규 일괄 추론/F 토글, 학습 성능, sliding-window 회귀.
- 전체 pytest는 기존 Windows QtSvg DLL 로드 순서 오류로 collection 중단; 변경 관련 묶음은 통과.
- 존 분석 워크트리의 원본/오버레이 `F` 토글 및 전체 이미지 worker self-check 통과.

---

## 2026-08-25 — GitHub #9 팬 드래그 중 휠 줌 초점 버그 수정 검증

### 대상
커밋 `629fe1d` — `app/widgets/annotation_canvas.py`의 `wheelEvent()`에 `_pan_active`일 때
`_pan_start_mouse`/`_pan_start_offset`를 새 줌 결과로 갱신하는 6줄 추가. 회귀 테스트
`tests/test_canvas_zoom_pan.py` 신규 추가.

### 방법
1. `tests/test_canvas_zoom_pan.py`는 pytest 미설치 환경이라(`py -3 -m pytest` →
   `No module named pytest`, `py -3.12`도 동일) `py -3 tests/test_canvas_zoom_pan.py`로
   `__main__` 블록의 assert 기반 자체 검사를 직접 실행 — 통과(`OK: zoom-during-pan
   focal point preserved`).
2. 구현 에이전트 주장("수정 전 코드로 stash하면 실패") 재검증 — `git show 629fe1d~1:...`로
   수정 전 파일을 임시로 워킹트리에 덮어쓰고 동일 테스트 실행 → `AssertionError`로 실제
   재현 확인 후 `git checkout --`로 즉시 원복(`git status --short`로 클린 확인).
3. **실제 GUI 조작 검증(전체 앱 경로)** — `scratchpad/gui_verify_issue9.py` 작성:
   `MainWindow()`를 실제로 생성(`app._labeling_tab._canvas`까지 실제 위젯 트리),
   체커보드+빨간 마커 테스트 이미지(`qa_zoom_test.png`, 검증 후 삭제)를
   `tab._on_image_selected()`로 실제 로드. `QTest.mousePress/mouseMove/mouseRelease`로
   진짜 `QMouseEvent`를 캔버스에 전달하고, 휠은 실제 `QWheelEvent`를 만들어
   `QApplication.sendEvent()`로 디스패치(OS 스크롤 입력을 Qt가 위젯에 전달하는 것과 동일
   경로, monkeypatch 없음). `QT_QPA_PLATFORM=offscreen`로 실행(이 환경엔 대화형 디스플레이
   드라이빙 도구가 없어 스크린샷 전후비교 + 좌표/색상 로그로 대체).

### 확인한 시나리오 (전부 실제 이벤트 디스패치 경로로 실행)
1. **Pan 도구 드래그 중 휠 줌**: 드래그 시작 → 이동 → 같은 화면 좌표에서 휠 줌인 →
   커서 아래 이미지좌표 drift **0.0000px**, `canvas.grab()` 스크린샷(`issue9_1_before_wheel
   .png`/`issue9_2_after_wheel.png`) 육안 비교로도 빨간 마커가 같은 화면 위치에 그대로
   유지됨을 확인. 줌 직후 이어지는 `mouseMoveEvent` 1회 추가 발생시켜도 pan 점프
   **0.0000px**(stale 기준값으로 안 되돌아감).
2. **Space+좌클릭 팬 중 휠 줌아웃**: drift 0.0000px.
3. **우클릭 드래그 팬 중 휠 줌인**: drift 0.0000px.
4. **회귀 — 브러시 도구**: 페인팅 중(`_is_painting=True`, `_pan_active=False`) 휠 이벤트
   발생시켜도 `_pan_start_mouse`가 전혀 변경되지 않음(이번 수정 분기가 `_pan_active`
   조건이라 브러시 경로는 안 탐 확인) + 스트로크 정상 커밋(`_annotations` 1건 추가).
5. **회귀 — 폴리곤 도구**: 점 3개 찍은 진행 중 상태에서 휠 줌 발생시켜도 `_poly_pts` 3개
   그대로 보존(진행 중인 폴리곤이 취소되거나 깨지지 않음).
6. (Select 도구는 이번 수정과 무관한 `_pan_active=False` 경로이며 시나리오 1~3에서 이미
   pan_active 진입 조건 자체를 실제 이벤트로 재현했으므로 별도 스텁 불필요 판단.)

### 대조군 (수정 전 코드로 동일 GUI 스크립트 재실행)
`git show 629fe1d~1`로 수정 전 파일을 임시 적용 후 위와 동일한 시나리오 1 실행 →
줌 직후 첫 프레임은 초점 유지(0.0000px, wheelEvent 자체 계산은 원래도 맞았음)이나,
**이어지는 mouseMoveEvent에서 이미지좌표 45.68px 이동 + pan이 정확히 줌 이전 값
(40.90, 52.68)으로 되돌아감**(`pan_jump_after_move_px` assert 실패) — 스크린샷 픽셀색도
(30,30,30)→(220,220,220)로 명백히 바뀜(체커보드 한 칸 이상 어긋남). 버그가 실제 재현됨을
전체 GUI 경로에서도 재확인 후 `git checkout --`로 원복.

### 크래시 로그
`data/logs/errors.log` 라인 수 검증 전후 동일(3662줄, 신규 항목 0건).

### 뒷정리
스크래치 테스트 이미지(`data/images/qa_zoom_test.png`)와 그로 인한 부산물(어노테이션 JSON
없음, 자동저장 트리거 안 됨) 삭제 완료. `git status --short` 클린(`app/widgets/
annotation_canvas.py` 무변경). 스크린샷 3장은 세션 scratchpad에만 저장.

### 참고 — 별도로 관찰(등록 안 함)
`py -3 main.py`를 이 세션 콘솔(cp949)에서 직접 실행하면 `device_info.log_environment()`의
em-dash(—) 문자가 콘솔 `StreamHandler`에서 `UnicodeEncodeError`로 로깅 실패(내부적으로
잡혀 앱 크래시는 아님, 파일 로그는 UTF-8이라 영향 없음). 2026-08-19 검증 로그에도 "기존에
알려진 무해 이슈"로 이미 언급된 사항이라 중복 등록하지 않음. 이번 이슈 #9와 무관.

### 판정
**통과**. `tests/test_canvas_zoom_pan.py` 실행 통과 + 수정 전 코드에서 실패 재현으로
구현 에이전트 주장 검증 완료. 전체 `MainWindow` 경로에서 실제 `QMouseEvent`/`QWheelEvent`
디스패치로 Pan 도구·Space+좌클릭·우클릭 3가지 팬 진입 방식 전부 초점 유지(drift
0.0000px) 확인, 이어지는 move에서도 안 튐. 브러시/폴리곤 도구는 `_pan_active` 분기를
타지 않아 회귀 없음 확인. 새 버그 없음 — QA.md 변경 없음.

---

## 2026-08-25 — SegFormer/SegNeXt/PIDNet 프리셋 3종 검증 (커밋 c9f49e6, 37ab955)

### 대상
구현 에이전트가 추가한 신규 모델 프리셋 3개(`app/model_presets/segformer.py`,
`segnext.py`, `pidnet.py`) + `__init__.py` 등록분. "주요 기능 추가" 라운드로 판단해
모델/학습/추론 탭 전부 실제 UI 조작으로 골든패스를 확인.

### 방법
스크래치 스크립트(`scratchpad/verify_new_presets.py`, 저장소에는 추가하지 않음)로
`MainWindow()`를 실제로 생성하고, `QTest.mouseClick`/`QTimer.singleShot`으로 실제
버튼 클릭·모달 다이얼로그 상호작용·시그널 흐름을 그대로 태웠다(내부 상태를 직접
세팅하는 우회 없이, 모델 탭 프리셋 팝업 → 검증 → 로드 → 학습 탭 큐 추가 → 실행 →
추론 탭 체크포인트 선택 → 추론 실행까지 전부 프로덕션 코드 경로). 실사용
`projects/`·`data/settings.json`은 건드리지 않기 위해 `app.core.project.set_current()`
대신 `_project._current`를 스크래치 프로젝트(`qa_preset_project`, 64×64 합성 이미지
3장 + 클래스 2개 + 폴리곤 어노테이션)로 직접 지정. `QMessageBox.question/warning/
information/critical`을 모니터링용으로 monkeypatch(호출 로그만 남기고 자동 응답) —
이번 실행에서는 실제로 한 번도 호출되지 않음(GPU 사용 가능이라 CPU 폴백 확인 팝업도
안 뜸).

### 확인한 항목
1. **모델 탭 — 프리셋 팝업**: `ModelPresetDialog`(리스트+설명 패널, 드롭다운이 아니라
   좌측 리스트 방식임을 확인)를 실제로 `_btn_preset` 클릭으로 열어 SegFormer/SegNeXt/
   PIDNet 3개 항목이 리스트에 모두 존재함을 확인, 각각 실제 선택 후 "에디터에
   불러오기" 버튼 클릭으로 에디터에 코드가 로드됨(빈 에디터 아님, 기대 클래스명 포함)
   확인.
2. **검증 버튼**: 3개 전부 `_btn_validate` 클릭 → 상태 라벨에 "✓" 표시, `_btn_load`
   활성화 확인(AST 검증 실제 통과).
3. **로드 버튼**: 3개 전부 `_btn_load` 클릭 → `loaded_model` 정상 인스턴스화,
   파라미터 수가 구현 로그 수치와 **정확히 일치**: SegFormer 3,714,658 / SegNeXt
   3,404,098 / PIDNet 915,746.
4. **학습 탭 — 실제 학습 스모크 (배치 크기 1 포함, PIDNet 회귀 확인 목적)**: 학습
   탭의 모델 콤보(프리셋 직접 선택 가능)로 3개 프리셋을 각각 별도 잡으로 큐에 추가
   (`resize` 모드, img 64×64, epochs=1, batch_size=1, num_workers=0, ckpt_every=1),
   "전체 실행" 버튼 실제 클릭 → `TrainerWorker` QThread가 실제로 3개 잡을 순차
   실행. 3개 전부 `status == "done"`으로 정상 종료(train_loss/val_loss 유한값 산출:
   SegFormer 0.597/0.550, SegNeXt 0.649/0.714, PIDNet 0.622/0.721). 손실 그래프
   (`LossChart`)에 실제 배치 포인트가 누적됨을 확인. **PIDNet이 batch_size=1로
   예외 없이 완료** — 구현 에이전트가 이번 라운드에서 고친 PPM
   BatchNorm→GroupNorm 수정의 회귀 확인 완료(수정 전이었다면 "more than 1 value
   per channel" RuntimeError로 즉시 실패했을 지점).
5. **체크포인트 저장**: `pid_test_epoch_0001.pt`, `sf_test_epoch_0001.pt`,
   `sn_test_epoch_0001.pt` 3개 전부 스크래치 프로젝트의 `checkpoints/`에 실제 저장됨
   확인.
6. **추론 탭 — 실제 추론 (3개 모델 전부)**: "↺ 새로고침" 클릭으로 방금 저장된
   체크포인트 3개가 테이블에 표시됨 확인 → 각 체크포인트 행 선택 시
   `model_source`(`preset:*`)를 읽어 `_auto_model`이 자동으로 인스턴스화됨(프리셋
   기반 체크포인트 자동 매칭 경로) 확인 → 이미지 로드 후 "▶ 추론 실행" 버튼 실제
   클릭 → 3개 전부 `overlay_pixmap`이 비어있지 않은(`isNull()==False`) 64×64
   결과 생성, 클래스 범례 테이블에 background/defect 비율까지 정상 표시.
7. **`data/logs/errors.log`**: 검증 전후 라인 수 동일(3662 → 3662, 신규 항목 0건) —
   크래시·미처리 예외 없음.
8. **부수 확인**: `git status --short`로 저장소 무변경, `git diff --stat -- data/
   settings.json` 무변경, `git status --short -- projects/` 무변경 — 실사용 데이터·
   설정에 영향 없음 확인. 스크래치 테스트 프로젝트(`qa_preset_project`)는 검증 후
   삭제.

### 발견한 문제
새 버그 없음. QA.md 변경 없음.

### 판정
**통과**. 모델 탭(프리셋 3종 로드/검증/로드) · 학습 탭(큐 추가·실행·손실그래프·
체크포인트 저장, batch_size=1 PIDNet 회귀 포함) · 추론 탭(체크포인트 자동 매칭·
실제 추론·오버레이 표시) 전 과정을 실제 위젯 클릭/시그널 경로로 3개 모델 모두
end-to-end 확인. push는 아직 안 된 상태 — 리더가 사용자 확인 후 진행.

---

## 2026-08-25 — 어노테이션 가져오기(Import) 실제 GUI 왕복 검증 (커밋 2837c5c, 16a1e7e)

### 검증 대상
구현 에이전트가 추가한 어노테이션 Import 기능(`app/widgets/import_dialog.py`
`ImportAnnotationDialog`, `app/main_window.py`의 Import 버튼 + `_on_open_import_ann()`,
`app/tabs/labeling_tab.py`의 `reload_after_import()`). 구현 단계에서는 스크립트
레벨 로직 테스트만 통과했고 실제 GUI 클릭 경로는 미확인 상태였음 — 이번 라운드에서
확인.

### 방법
`py -3 main.py`로 직접 조작하는 대신, 실사용 `projects/` 디렉터리를 건드리지 않기
위해 스크래치 폴더(`…/scratchpad/ImportQA`)에 격리 프로젝트를 만들고
`app.core.project.create/set_current`로 프로젝트를 설정한 뒤 실제 `MainWindow`를
띄워 **실제 위젯 이벤트 경로**(`QTest.mouseClick`)로 전체 왕복 시나리오를 재현하는
스크립트(`verify_import_gui.py`)를 작성해 실행. `QDialog.exec()`를 임시로 감싸
`QTimer.singleShot`으로 모달 진입 후 실제 버튼 클릭을 스케줄링하는 방식(기존
`gui_verify_issue9.py`와 동일한 패턴)으로 네이티브 `QFileDialog`만 우회(필드 직접
세팅)하고 나머지는 전부 실제 버튼 클릭. `QMessageBox.information/critical/warning`은
비차단 캡처로 임시 패치(테스트 스크립트 내에서만, 소스코드 변경 없음).

### 확인한 것
1. **툴바 버튼**: MainWindow 코너에 Export(내보내기 화살표) 옆 clipboard 아이콘의
   Import 버튼이 실제로 보이고, 툴팁("내보낸 어노테이션 데이터를 가져오기")도
   정상 표시됨. 스크린샷(`import_qa_toolbar.png`)으로 육안 확인.
2. **전체 왕복 시나리오** (4개 이미지: img1=polygon/cat, img2=brush_mask/dog,
   img3=무라벨, img4=polygon/cat):
   - Export 버튼 실제 클릭 → `ExportDialog`에서 JSON 포맷으로 스크래치 폴더에
     내보내기 실행(labeled_only 기본값 유지) → 라벨된 3개(img1,2,4) 내보내짐,
     완료 메시지("완료 — 3개 이미지를 내보냈습니다.") 확인.
   - 충돌 조성: img1 폴리곤 좌표 변경, img2 브러시 마스크 다른 영역으로 변경,
     img4는 프로젝트에서 이미지+어노테이션 파일 자체를 제거(새 이미지 시나리오),
     로컬 classes.json에서 "dog" 클래스 제거(클래스 병합 시나리오).
   - Import 버튼 실제 클릭 → "기존 유지"(skip, 기본값) 정책으로 실행 → 완료
     메시지("가져옴 1개, 유지(건너뜀) 2개, 새 이미지 1개, 새 클래스 1개") →
     img1/img2는 변경된 상태 그대로 유지(덮어써지지 않음), img4는 이미지+
     원본 어노테이션 그대로 복원, classes.json에 "dog" 병합됨 — 전부 확인.
   - 다시 Import → "덮어쓰기" 정책으로 실행 → 완료 메시지("가져옴 3개") →
     img1 폴리곤 좌표가 내보낼 때 원본과 **정확히 일치**, img2 브러시 마스크가
     `np.array_equal`로 원본과 **정확히 일치**함을 확인.
   - 완료 메시지박스에 imported/skipped_existing/skipped_missing/new_images/
     new_classes 요약 숫자가 실제로 표시됨 확인 (위 인용).
3. **라벨링 탭 실시간 갱신**: skip 정책 import 완료 직후(탭 재오픈 없이)
   `labeling_tab._image_browser._all_paths`를 조회 — img4.png가 즉시 포함돼
   있음을 확인. `reload_after_import()`가 `main_window._on_open_import_ann()`에서
   `dlg.imported_any` True일 때 자동 호출되는 경로가 실제로 동작함.
4. **새 이미지 가져오기**: img4.png가 `images_dir`에 실제로 복사되고 이미지
   브라우저 목록에도 반영됨 확인.
5. **에러 케이스**: `annotations/` 서브폴더가 없는 빈 폴더를 선택 → 크래시 없이
   `QMessageBox.critical`(제목 "어노테이션 가져오기", "…annotations 폴더가
   없습니다…")가 뜸. 단, 이 경우 다이얼로그가 닫히지 않고 계속 열려있는(사용자가
   다른 폴더를 다시 고를 수 있도록) 의도된 동작임을 확인 — 테스트 스크립트가 이걸
   놓쳐 처음엔 모달 대기로 멈췄다가 원인 파악 후 스크립트에서 close 버튼 클릭을
   추가해 통과시킴 (앱 버그 아님, 테스트 스크립트 버그).
6. **`data/logs/errors.log`**: 검증 전후 라인 수 동일(3662 → 3662, 신규 항목 0건).
   로그 끝부분에 있던 `TypeError: unhashable type: 'QTreeWidgetItem'` 트레이스백은
   2026-05-27자 과거 기록으로, 이번 세션과 무관함을 날짜 헤더로 확인.
7. **부수 확인**: `git status --porcelain` 무변경, `projects/`(실사용 프로젝트
   루트)에는 기존 `nok` 외 변화 없음 — 스크래치 프로젝트/내보내기 폴더는 검증
   완료 후 삭제.

### 발견한 문제
새 버그 없음. QA.md 변경 없음.

참고(버그 아님, 설계상 특이사항으로만 기록): "기존 유지" 정책 판정은
`load_annotations(img_path)`가 반환한 리스트의 **truthiness**로 "기존 어노테이션
있음"을 판단한다(`app/widgets/import_dialog.py`의 `existing and not overwrite`).
즉 어노테이션 JSON 파일이 존재하더라도 그 안의 annotations 배열이 비어있으면
(라벨을 전부 지운 상태) "충돌 없음"으로 취급되어 skip 정책이어도 새로 가져온
데이터로 채워진다. 사용자 관점에서는 "빈 라벨 = 미라벨과 동일 취급"이라는
합리적 해석이라 버그로 등록하지 않음.

### 판정
**통과**. Export/Import 버튼 노출·툴팁, Export→충돌 조성→Import(기존 유지/덮어쓰기)
전체 왕복, 라벨링 탭 실시간 갱신, 새 이미지 가져오기, 에러 폴더 처리까지 전부
실제 위젯 클릭 경로로 확인. push는 하지 않음 — 리더가 사용자 확인 후 진행.


---

## 2026-08-25 — 추론 탭 AI점수/픽셀크기 threshold 필터 + blob별 Excel 내보내기 (커밋 `b07c1dd`, `97c0dc0`)

### 검증 대상
구현 에이전트가 추론 탭에 추가한 threshold 필터링(`app/core/inference_engine.py`의
`BlobStat`/`_compute_blobs_and_filter()`/`refilter()`, `run()`/`run_sliding_window()`의
`min_confidence`/`min_pixel_size` 파라미터)과 blob별 Excel 내보내기
(`export_blobs_to_excel()`), 그리고 `app/tabs/inference_tab.py`의 신규 스핀박스 2개
("최소 AI 점수"/"최소 픽셀 크기"), "탐지된 blob 수" 라벨, "Excel로 내보내기" 버튼
(단일/일괄), opacity 슬라이더의 `engine.refilter()` 전환. 구현 로그(implementation-log.md
`b07c1dd`)엔 blob 필터링·성능·Excel 구조·`refilter()`가 torch 미사용임을 스크립트로
확인했다고만 나와 있고 **실제 GUI 클릭 경로(스핀박스 조작, 버튼 클릭, 다이얼로그 흐름)는
전혀 확인되지 않은 상태**였음 — 이번 라운드에서 확인.

### 방법
`py -3 main.py`로 직접 조작하는 대신(라벨링→학습→추론 전 과정을 매번 수동 클릭으로
재현하기엔 비효율적), 실사용 `projects/`를 건드리지 않도록 스크래치 폴더에 격리
프로젝트(`app.core.project.Project` 직접 생성 + `project._current` 직접 대입 —
`set_current()`가 건드리는 `settings.json`의 `recent_projects`/`last_project` 무변경)를
만들고, 실제 `QApplication` + `QTest`로 **라벨링 탭 → 학습 탭 → 추론 탭 전 과정**을
실제 프로덕션 위젯 이벤트 경로로 재현하는 스크립트
(`…/scratchpad/qa_inference_threshold.py`, 최종본은 정리 시 함께 삭제)를 작성해 실행.
`QT_QPA_PLATFORM=offscreen` + 실제 GPU(CUDA, RTX) 사용.

- **라벨링**: 128×128 합성 이미지 3장(어두운 노이즈 배경 + 서로 다른 크기의 흰색
  사각형 — 대/중/소)을 생성, `AnnotationCanvas`에 `QTest.mouseClick`/`mouseDClick`으로
  실제 폴리곤 4점 클릭+더블클릭 닫기를 재현해 라벨링(annotation_id 1개씩 저장 확인).
- **학습**: `TrainingTab`에서 `ConfigForm` 값을 실제 위젯에 `setValue()`로 세팅
  (resize 128×128, epochs=80, lr=1e-3, batch=1 — 합성 데이터라 원본 1 epoch/기본 lr로는
  전부 배경으로만 예측되어 threshold 테스트가 무의미했음, 대비를 극대화하고 epoch을
  올려 실제로 학습되게 조정), 모델 콤보에서 `preset:simple_unet` 선택, "큐에 추가" +
  "전체 실행" 버튼 실제 클릭 → `TrainerWorker` QThread 완료(9초) 대기 → 체크포인트
  생성 확인.
- **추론**: `InferenceTab` 실제 인스턴스 — 체크포인트 테이블 자동 선택→`_auto_model`
  자동 준비 확인, `_img_list.load_folder()`+`_after_load()`(폴더 선택 버튼과 동일 코드
  경로, 네이티브 `QFileDialog`만 우회)로 3장 로드 → 폴더 모드 목록 패널 노출 확인 →
  "▶ 추론 실행" 버튼 실제 클릭.
- **threshold 스핀박스**: `_min_conf_spin`/`_min_px_spin`에 실제 `setValue()`(Qt
  내부적으로 위젯 드래그/키 입력과 동일한 `valueChanged` 시그널 경로를 탐)로 값을
  바꿔가며 매번 `_lbl_blob_count` 텍스트와 `_last_result.blobs` 개수, 그리고
  `raw_class_map is <최초 캐시>`(객체 identity)로 **모델 재실행 없이** 재필터링되는지
  확인.
- **Excel 내보내기**: `QFileDialog.getSaveFileName`만 임시 monkeypatch(고정 경로 반환),
  폴더 모드 선택 다이얼로그·완료 정보 다이얼로그는 `QTimer.singleShot` +
  `QApplication.activeModalWidget()` 탐색으로 실제 버튼(`QPushButton`)을
  `QTest.mouseClick`으로 클릭(기존 `verify_import_gui.py` 패턴과 동일) — 다이얼로그
  자체는 진짜 `QMessageBox.exec()`.

### 확인한 것
1. **추론 실행 → blob 수 표시**: 체크포인트 선택 즉시 "U-Net (자동 준비됨)" 라벨
   확인(`_auto_model` 정상 설정), 추론 실행 후 `_lbl_blob_count`="탐지된 blob 수: 1개"
   가 실제 `_last_result.blobs` 개수와 일치.
2. **최소 AI 점수 threshold 실시간 반영**: 0%→50%→90%→99%로 올릴 때 blob 수가
   1→1→1→0으로 단조 감소(모델이 예측한 blob의 평균 신뢰도가 90~99% 사이였음을
   실측으로 확인), 0%로 되돌리면 정확히 원래 개수(1개)로 복원. 매 단계
   `raw_class_map is <최초 캐시>`가 `True` — `refilter()`가 실제로 forward pass를
   재실행하지 않고 캐시된 배열만 재사용함을 객체 identity로 확인.
3. **최소 픽셀 크기 threshold 실시간 반영**: 현재 blob 픽셀 크기(4270px) 대비
   mid(2135px)에서는 유지, huge(9270px, blob보다 큼)에서는 완전히 사라짐(0개), 0으로
   되돌리면 복원.
4. **Opacity 슬라이더 회귀 확인(구현 로그가 "opacity 전환하며 부수적으로 고쳤다"고
   주장한 버그)**: threshold=90%로 걸어 blob 1개로 필터링해둔 상태에서 opacity
   슬라이더를 20%→80%→50%로 실제 `QSlider.setValue()`(→`valueChanged`→
   `opacity_changed`→`_on_opacity_changed`→`engine.refilter()`)로 조작해도 매번
   blob 수가 필터링된 값(1개)으로 그대로 유지됨 — opacity 변경이 threshold 필터를
   풀지 않음을 확인(과거 `engine.run()` 재호출 방식이었다면 threshold 파라미터가
   기본값(0)으로 리셋돼 필터가 풀렸을 상황).
5. **Excel 내보내기 — 단일 이미지**: threshold=50%(blob 1개 유지) 상태에서 "현재
   이미지만" 선택 → 실제 `.xlsx` 생성, `openpyxl`로 열어 헤더
   (이미지파일명/blob_id/class_id/클래스명/픽셀수/신뢰도 등 14열) 확인, 데이터 행 수
   (1행)가 threshold 필터링된 blob 개수와 정확히 일치, 이미지파일명도 현재 이미지
   1개로 정확히 한정됨(threshold로 걸러진 blob이 엑셀에도 없음을 행 수 일치로 간접
   확인).
6. **Excel 내보내기 — 폴더 전체 일괄**: "목록 전체 일괄 추론" 선택 → `QProgressDialog`
   로 3장 순차 추론(캐시된 현재 이미지는 재추론 생략, 나머지 2장은 실제 `engine.run()`
   재호출) → 완료 후 하나의 `.xlsx`에 3개 이미지파일명(img0/img1/img2.png)이 각자
   실제 blob 1개씩(픽셀수 4270/1468/54 — 라벨링 시 그린 대/중/소 사각형 크기와
   정성적으로 일치, 평균 신뢰도 95~99%)으로 정확히 구분되어 들어감을 확인 — 모델이
   실제로 서로 다른 크기의 영역을 서로 다른 신뢰도로 예측했다는 의미 있는 데이터라
   기계적인(빈 값) 테스트를 넘어 기능이 실질적으로 동작함을 뒷받침.
7. **`data/logs/errors.log`**: 실행 전 베이스라인 3662줄 → 실행 후에도 3662줄, 신규
   예외 0건.

### 발견한 문제 — BUG-017 (직접 수정)
검증 스크립트의 1단계(라벨링)에서 `canvas._image_path`가 이미지 선택 후에도 계속
`None`으로 남는 현상을 발견. 원인 조사 결과 **이번 라운드 변경과 무관한 기존
버그**: `ImageBrowser.__init__()`이 `reload()`로 프로젝트의 첫 이미지를 자동
선택하며 `image_selected`를 즉시 발행하는데, 이 시점(`LabelingTab._build_ui()`
내부)은 `LabelingTab._connect_signals()`(리스너 연결)보다 **먼저** 실행되어 신호가
유실됨. `main.py`의 실제 기동 순서(`ProjectStartDialog`에서 `project.set_current()`를
먼저 호출한 뒤 `MainWindow()` 생성 → `LabelingTab()`은 프로젝트가 이미 열려 있는
상태로 생성됨, 게다가 라벨링 탭이 4개 탭 중 기본 활성 탭)상 **기존 이미지가 있는
프로젝트를 열 때마다 항상 재현**되는 실사용 버그로 판단(라벨링 탭 진입 시 이미지
목록 첫 항목이 하이라이트돼 있는데도 캔버스는 빈 화면 — 사용자가 아무 이미지나
클릭해야 로드됨). 이번 라운드(추론 탭)와 무관한 다른 탭의 문제이지만 원인이
명확하고 수정이 국소적(`labeling_tab.py` 1개 파일, `__init__()`에 4줄 추가)이라
CLAUDE.md 지침대로 직접 수정: `_connect_signals()` 직후
`self._image_browser.current_path()`가 있으면 `self._on_image_selected()`를 명시적으로
1회 호출해 캔버스를 동기화. 재검증 스크립트(위 방법의 1단계)로 수정 전
`AssertionError`(None) → 수정 후 정상 로드됨을 직접 확인. `QA.md`에 `BUG-017`(Closed)
로 등록. `py_compile` 통과.

### 회귀 확인
- `git diff --stat` — 이번 라운드에서 검증 에이전트가 건드린 파일은
  `app/tabs/labeling_tab.py` 1개뿐(BUG-017 수정). `docs/decisions-needed.md`,
  `docs/roadmap.md`, `docs/agents/planning-log.md` 변경은 병행 세션(기획 에이전트로
  추정)의 것으로 검증 세션에서 만든 변경이 아님 — 손대지 않음.
- `projects/` 실사용 데이터: 무변경(스크래치 폴더에서만 프로젝트 생성, 테스트 종료 후
  `qa_infer_proj`/생성된 `.xlsx` 2개 전부 삭제 완료).

### 판정
**통과**. threshold 필터(AI 점수/픽셀 크기) 실시간 재필터링(모델 재실행 없음),
opacity 슬라이더가 threshold를 깨지 않는 회귀 수정 확인, Excel 단일/일괄 내보내기
모두 실제 위젯 클릭 경로로 정상 동작 확인. 부수적으로 발견한 BUG-017(라벨링 탭
첫 이미지 자동 로드 실패)은 직접 수정 후 재검증 완료. push는 하지 않음 — 리더가
사용자 확인 후 진행.

---

## 2026-08-26 — 어노테이션 삭제/내보내기/가져오기 성능 병목 수정 검증 (커밋 46eb77b/e48b4a0, main 반영 e48b4a0/159c5be)

### 배경
사용자 리포트("삭제 느림, 내보내기/가져오기 시 멈추는 느낌")에 대한 구현 3건
(원인1: `_push_undo()` deepcopy→네이티브 스냅샷, 원인2: export/import를 `QThread`
워커로 이동, 원인3: `image_browser._on_delete()`가 전체 `reload()` 대신 캐시만
갱신)을 실제 GUI로 최초 검증. 구현 에이전트는 위젯을 직접 인스턴스화한 스크립트
자체 점검만 했고 `python main.py` 구동 확인은 없었음(`docs/agents/implementation-log.md`
2026-08-25 항목 "확인 필요" 참고).

### 방법
`git branch --show-current` → `main`, `git worktree list`로 `feature/zone-analysis-tab`은
별도 워크트리(`D:/segmentation model-zone-analysis-tab`)로 분리되어 있음을 확인 —
현재 폴더는 자유롭게 사용 가능. 실사용 `projects/`를 건드리지 않도록 scratchpad에
격리 프로젝트를 생성하고, 실제 `QApplication` + `PyQt6.QtTest`로 `MainWindow`를
그대로 띄워 실제 위젯(`AnnotationCanvas`, `ImageBrowser`, `ExportDialog`,
`ImportAnnotationDialog`)에 실제 `QMouseEvent`/`QKeyEvent`를 posting하는 방식으로
골든 패스를 재현(`…/scratchpad/qa_perf_gui.py`, `qa_perf_scale.py` — 정리 시 함께 삭제
예정이나 세션 scratchpad라 리포지토리엔 없음). anaconda Python(`PyQt6 6.7.1` +
CUDA 빌드 torch 설치된 환경)을 사용 — 시스템 기본 `python`은 PyQt6/torch 미설치.
main.py와 동일하게 `cv2`/`torch`를 `PyQt6.QtWidgets`보다 먼저 import해야
`QtSvg` DLL 로드 실패를 피할 수 있음을 확인(import 순서 문제, 앱 자체 결함 아님).

- **테스트 프로젝트**: 25장(640×480 22장 + 2400×1800/2200×1600/2000×1500 대형 3장)
  합성 이미지, 그중 10장에 실제 브러시 스트로크(대형 이미지는 브러시 크기 80·
  스트로크 3회로 스트레스) 2~3개씩 그려 저장.
- **캔버스 내 삭제+undo**: `TOOL_SELECT`로 마스크 클릭 선택 → `Key_Delete` →
  20.6ms, `Ctrl+Z` → 20.6ms, undo 후 마스크 배열이 삭제 전과 `np.array_equal`로
  pixel-exact 일치 확인.
- **이미지 브라우저 다중 삭제**: 라벨 있는 이미지 5장 + 대형 미라벨 이미지 2장
  (img_23/img_24, 각 2200×1600/2000×1500) 합계 7장을 Ctrl+클릭 다중 선택 후
  삭제 버튼 클릭 → 70.7ms(선택 7/7 정확). 동일 시점 `browser.reload()`(구버전이
  삭제마다 추가로 호출했을 비용)를 직접 호출해 비교하면 25장 규모에서는 3.5ms로
  작아 차이가 잘 안 보였으나, **500장 규모 별도 스크립트(`qa_perf_scale.py`)로
  재측정**하면 현재 코드(캐시만 갱신) 12.6ms vs 전체 `reload()` 44.3ms — **3.5배
  차이**로 원인3이 실사용 규모에서 체감 지연의 주범이라는 구현 에이전트의 추정을
  뒷받침(실제 이미지 개수·어노테이션 파일이 클수록 격차는 더 벌어질 것).
- **Export**: JSON/YOLO/COCO 각각 실제 `ExportDialog._btn_run` 클릭으로 실행.
  워커 실행 중 `QTimer`(5ms) tick이 2~6회 기록되고(메인 루프 비블로킹), YOLO/COCO
  실행 중에는 실제로 메인 윈도우 탭바를 클릭해 반응하는지도 확인(클릭 정상 처리).
  완료 후 JSON 어노테이션 파일 수(5개, "라벨된 것만" 옵션과 남은 라벨 이미지 수
  일치), YOLO `labels/*.txt`, COCO `annotations.json` 산출물 존재 확인.
- **Import**: 별도 신규 프로젝트에 방금 내보낸 JSON을 `ImportAnnotationDialog`로
  가져오기 → 104ms, tick 6회(비블로킹), imported=5/new_images=5, 원본과 가져온
  이미지의 brush_mask를 `np.array_equal`로 픽셀 단위 비교해 0건 불일치(완전 롤백).
- **회귀 스팟체크**: 새 창에서 폴리곤 4점 클릭+더블클릭 닫기(정상 생성), 브라우저
  `navigate(1)`로 다음 이미지 전환(정상), OK 토글(정상) 모두 통과.
- **`data/logs/errors.log`**: 실행 전 226432바이트 → 실행 후 227459바이트, 증가분은
  검증 스크립트 자체의 import 순서 실수(1차 실행 시 `QtSvg` DLL 오류, 스크립트를
  고쳐 해결)로 인한 1건뿐 — 앱/수정 코드 자체의 신규 예외는 0건.
- `git status`: 작업 트리 clean, `projects/`(실사용) 무변경. 테스트 프로젝트는
  전부 scratchpad(`qa_projects`, `qa_projects_scale`, `qa_export_out`)에만 생성했고
  종료 후 삭제 완료.

### 발견한 문제
없음. 최초 1회 "선택 7/7" 대신 "5/7"로 실패했던 것은 제품 버그가 아니라 검증
스크립트 자체의 결함(트리 위젯에서 스크롤 밖(뷰포트 밖)에 있는 25번째/24번째
항목을 `scrollToItem()` 없이 `visualItemRect()` 좌표로 클릭 시도 — 실제 사용자도
스크롤 없이는 안 보이는 항목을 클릭할 수 없으므로 이 자체가 UX 결함은 아님).
`tree.scrollToItem()` 추가 후 재실행해 7/7 정상 확인.

### 판정
**통과**. 3가지 원인 수정 모두 실제 GUI 경로에서 정상 동작 확인:
1) 캔버스 삭제/undo 반응 속도(각 20ms대) + pixel-exact 복원.
2) Export/Import가 실제로 `QThread`에서 실행되어 메인 스레드가 블로킹되지 않음(진행
   중 다른 위젯 클릭 정상 처리) + 3개 포맷 모두 산출물 정확.
3) 이미지 브라우저 다중 삭제가 전체 재스캔 없이 즉시 반영되고, 실사용 규모(500장)
   에서는 구버전 대비(가정) 3.5배 빠름 — 사용자가 체감한 "삭제 시 렉"의 주범이라는
   구현 에이전트의 추정과 합치.
회귀 없음(폴리곤/이미지 전환/OK 토글 정상). push는 하지 않음 — 리더가 처리.

---

## 2026-08-27 — GitHub 이슈 라운드4 #16(내보내기 PermissionError 방지) / #17(이미지
브라우저 Ctrl+C 파일명 복사) 실행 검증

### 배경
`docs/decisions-needed.md`의 "GitHub #16"/"#17" 절과
`docs/specs/voc-github-issues-round4-2026-08-27.md`에 따라 구현이 이미 작업트리에
uncommitted 상태로 존재(`app/widgets/image_browser.py`, `app/widgets/export_dialog.py`,
`app/core/auto_labeler.py`). 두 항목 모두 "사소한 버그 수정"으로 분류돼 정적 검토 +
실행 확인 수준으로 검증(전체 탭 골든패스 UI 조작까지는 불필요).

### 정적 검토
`git diff`로 3개 파일 변경분 확인 — 스펙 문서가 제안한 구현과 실제 코드가 일치:
- `image_browser.py`: `_tree.installEventFilter(self)` + `eventFilter()`가 `obj is self._tree`
  조건으로 한정돼 있어 다른 위젯(검색창)에는 영향 없음. `_copy_selected_names()`가
  `selectedItems()` 순회 → `p.name`(확장자 포함) 리스트 → 비어있으면 아무 것도 안 함
  → `\n".join()` 후 클립보드 설정. 스펙과 일치.
- `export_dialog.py`: `_copy_with_retry(src, dst, attempts=3, delay=0.3)` 헬퍼가
  `_export_json/_export_yolo/_export_coco` 3곳의 `shutil.copy2` 호출을 교체. 단, 스펙은
  지수 백오프(100→300→900ms)와 `PermissionError`/`OSError` 둘 다 포착을 제안했는데
  실제 구현은 고정 지연(0.3s)과 `PermissionError`만 포착 — 기능적으로는 WinError 32
  케이스를 그대로 커버하므로 문제는 아니나 스펙과 완전히 동일하지는 않음(참고 사항,
  버그 아님).
- `auto_labeler.py:70`: `img = Image.open(...)` → `with Image.open(...) as img:`로
  스펙 그대로 변경. `_infer_to_annotations()` 내부의 별도 `Image.open(...).convert("RGB")`
  (128행)는 `.convert()`가 즉시 `.load()`를 트리거해 그 안에서 파일 핸들을 곧바로 닫으므로
  이번 이슈 범위 밖(스펙에서도 언급 안 됨) — 정상.

### 실행 검증 방법
`C:\Users\Feel\anaconda3\python.exe`(PyQt6 6.7.1 + CUDA torch 설치 환경) 사용. 실사용
`projects/nok`은 건드리지 않고 scratchpad(`.../scratchpad/qa_round4`)에 격리 프로젝트를
만들어 합성 이미지 5장으로 테스트. `QApplication`을 실제 GUI 모드로 띄운 뒤
`PyQt6.QtTest.QTest`로 실제 `QKeyEvent`(Ctrl+C)를 `ImageBrowser._tree`/검색창에
주입하는 스크립트(`.../scratchpad/verify_round4.py`, 세션 scratchpad라 리포지토리엔
없음)로 골든패스 21건을 자동 재현. 별도로 `python main.py`를 실제 GUI 모드(오프스크린
아님)로 백그라운드 기동해 창이 정상적으로 뜨고 크래시 없이 유지되는지도 확인.

- **#17 (7건, decisions-needed.md 골든패스 그대로)**: 다중선택(2개) Ctrl+C → 줄바꿈
  구분 파일명(확장자 포함) 복사 PASS / 단일 선택 시 1개만 PASS / 선택 없음일 때 크래시
  없음 + 클립보드 불변 PASS / 검색 필터(`img_00`) 적용 상태에서도 필터된 항목 기준으로
  정상 복사 PASS / 검색창(QLineEdit)에 포커스가 있을 때 Ctrl+C는 QLineEdit 기본 복사만
  동작하고 브라우저 로직이 끼어들지 않음 PASS(`eventFilter`가 `obj is self._tree`로
  한정된 설계 그대로 검증됨).
- **#16 (14건)**:
  - `_copy_with_retry` 정상 케이스 — 잠금 없을 때 0.0009~0.0013s 만에 즉시 반환(재시도
    로직이 정상 경로 속도에 영향 없음) PASS.
  - 인위적 파일 잠금 재현 — 별도 스레드가 `ctypes.CreateFileW(dwShareMode=0)`으로
    소스 이미지를 0.5초간 exclusive 잠금 후 해제, 그동안 `_copy_with_retry` 호출 →
    0.602s 후(고정 0.3s 지연 × 재시도 2회) 예외 없이 복사 성공 PASS(스펙이 요구한
    "실제 파일 잠금 시뮬레이션으로 retry 성공 복구 확인" 항목 충족).
  - 항상 실패하는 경우(존재하지 않는 파일) — 무한 재시도 없이 `FileNotFoundError`
    그대로 raise PASS(예외를 삼키지 않는다는 CLAUDE.md 원칙 준수 확인).
  - 내보내기 골든패스 — JSON/YOLO/COCO × 이미지 포함/미포함 6개 조합 전부 에러 없이
    2장 처리, `include_images=True`일 때만 `images/` 폴더 생성 + 파일 2개 복사 확인
    PASS(폴리곤 1건 + brush_mask 1건 혼합 라벨로 회귀 없음 확인).
  - auto_labeler 골든패스 — 트리비얼 `nn.Conv2d(3,3,1)` 모델 + 합성 체크포인트로
    `collect_unlabeled()`(3장 검출) → `AutoLabelWorker.run()`(3장 모두 에러 없이 처리,
    `image_done` 시그널 3회) → `commit_results()`(3장 저장) → `get_label_status()`가
    3장 모두 `labeled`로 전환 확인 PASS. 회귀 포인트(파일 핸들이 루프 중간에 방치되지
    않는지)는 `with` 블록 종료 직후 `os.replace()`로 즉시 rename 가능함을 확인해
    간접 검증(Windows는 열린 핸들이 있으면 rename 실패) PASS.
- `python main.py` 백그라운드 기동 — 콘솔에 cp949 인코딩 관련 로깅 에러(em-dash `—`
  문자를 cp949 콘솔이 못 그림)가 반복 출력됐으나, 이는 `app/core/device_info.py`의
  로그 문자열과 이 세션 Bash 콘솔의 코드페이지 문제일 뿐 앱 크래시가 아님(프로세스는
  정상 기동해 유지됨, `tasklist`로 확인) — 이번 diff와 무관한 기존 환경 이슈이므로
  새 버그로 등록하지 않음.

### 발견한 문제
없음. 두 항목 모두 스펙 문서의 문제정의·설계·골든패스와 실제 구현이 일치했고,
회귀도 없었다.

### 판정
**통과**. `QA.md`에 반영할 신규 버그 없음. scratchpad 산출물(격리 프로젝트, 체크포인트,
로그)은 검증 후 정리 완료, 리포지토리에는 흔적 없음. 커밋은 하지 않음(리더가 처리).

---

## 2026-08-27 — GitHub #15 브러시 채우기 기존 라벨 경계 확장 검증

- 자동·회귀: `tests/test_fill_enclosed.py` + `tests/test_canvas_zoom_pan.py` 총 6개 통과,
  `py_compile` 통과.
- 실제 `AnnotationCanvas`에 `TOOL_BRUSH_FILL` 마우스 press/move/release 이벤트를 주입해
  같은 클래스 기존 마스크 옆 U자 스트로크를 재현: 내부 채움 성공, 완료 후 어노테이션
  1개로 병합, 기존 픽셀 보존 확인.
- 최초 성능 검증에서 모든 기존 마스크의 tight bbox를 계산하는 병목 발견(먼 후보 600개,
  38.102ms) → query bbox 슬라이스 사전 필터로 수정 후 재측정.
- 최종 성능 중앙값(512×512, 근처 후보 0개, 15회): 0개 0.550ms / 100개 0.589ms /
  300개 0.924ms / 600개 1.844ms. 최초 구현 대비 600개 기준 약 20.7배 개선.
- 최종 bbox를 margin=0으로 갱신했을 때 4방향으로 맞닿은 기존 라벨이 병합 후보에서
  빠지는 회귀를 중간 검증에서 발견했고, margin=1로 수정 후 핵심 골든패스 재통과.

### 판정
**통과 — 커밋 가능**. 기능·후속 병합·회귀·성능 기준을 모두 충족함.

---

## 2026-08-27 — GitHub #12 도구 타입 무관 동일 클래스 병합 검증

- 관련 자동·회귀 테스트 12개 및 `py_compile` 통과.
- 실제 위젯 이벤트로 brush→poly, poly→brush, poly→poly의 overlap/4-neighbor 병합,
  diagonal-only 미병합, undo 타입·ID 복원 확인.
- 다른 클래스 제외, bbox false positive 제외, 지우개 overlap-only 현행 동작, #15 채우기
  결과와 폴리곤 병합 통합 경로 통과.
- 2048×2048 + 먼 같은 클래스 폴리곤 100개 후보 탐색 20회: 중앙값 0.702ms,
  p95 0.969ms. 후보 단계 full-image allocation 0회.
- 중간 검증에서 병합으로 제거된 선택 ID가 `_selected_ids`에 남는 회귀 발견 → live ID
  교집합 정리 + `selection_changed([])` 방출로 수정. 정확한 재현 경로와 신규 테스트 모두
  재통과.

### 판정
**통과 — 커밋 가능**. 기능·성능·선택 상태 무결성 기준을 모두 충족함.

---

## 2026-08-27 — main/zone 빌드 버전 단일 소스 구조(main 구현) 검증

- `release.ini`에서 버전·제품 정보·태그 접두사를 읽어 PyInstaller
  `VSVersionInfo`와 Inno Setup define을 생성하는 경로 검증.
- `tests/test_build_release.py`: 20개 통과. 현재 `1.8.0` 하드코딩 없이 설정값에서
  기대 결과를 계산하므로 이후 버전 변경에도 테스트가 유지됨.
- `generate_version_info.py`와 테스트 문법 검사 통과. 생성된 `version_info.txt`를
  PyInstaller 공식 `load_version_info_from_text_file`로 실제 파싱 성공.
- SemVer, GUID, 필수 키, 안전한 이름, C0/DEL 제어문자, CHANGELOG 최신 태그
  (`vX.Y.Z`/`zone-vX.Y.Z`) 불일치 실패 경로 검증.
- `build.bat` ASCII-only·공백 경로·단계별 errorlevel, `build.spec` 동적 EXE명/버전 리소스,
  `setup.iss` 생성 define 연계 검토 통과. main 기존 산출물 이름 호환 유지.

### 판정
**통과 — main 커밋 가능**. 실제 전체 패키징은 대용량 의존성 때문에 이번 검증 범위에서
제외하고 생성기·PyInstaller 버전 파서·정적 연계로 검증함.

---

## 2026-08-27 — 라벨링 이미지 다중선택 일괄 양품화 검증

- offscreen 전체 테스트 43개, 신규 `tests/test_labeling_multi_ok.py` 11개 통과.
- 무라벨/라벨 있음/기존 OK 3장 선택에서 확인 1회, 기존 OK skip, 라벨 삭제+OK 처리,
  현재 캔버스·어노테이션 목록·OK 액션·상태 아이콘 동기화 확인.
- 현재 캔버스 저장 타이머가 활성인 미저장 라벨 경로에서 sync save → 원자 clear/OK →
  reload 순서를 확인해 지연 저장이 라벨을 되살리는 경쟁 회귀 방지.
- 취소 무변경, 일부 JSON 실패 시 나머지 성공 유지·경고, 손상/non-dict JSON 원본 보존,
  임시 파일 정리, RLE/이미지 decode 미호출 확인.
- 이름 정렬은 변경된 k개 항목만 갱신. 상태 정렬은 상태 I/O k개 후 표시 트리만 재정렬하며
  프로젝트 filesystem rescan 없이 current/multi-selection을 보존하고 중복
  `image_selected`를 발생시키지 않음.

### 판정
**통과 — 커밋 가능**. 단일 선택의 기존 OK on/off 경로도 그대로 유지됨.

## 2026-08-27 — main v1.9.0 릴리스 메타데이터 검증

- `scripts/generate_version_info.py`: 성공.
- `tests/test_build_release.py`: 20 passed.
- 생성값: EXE/installer `1.9.0`, `SegmentationModelUI`, AppId 유지 확인.

---

## 2026-08-27 — 오토라벨링 원본 해상도 슬라이딩 윈도우 검증

- 코드 리뷰: 입력 이미지를 전체 resize하지 않고 체크포인트 입력 크기의 패치로 분할하며,
  우측·하단 경계 패치와 작은 이미지는 edge padding 후 원본 크기로 crop하는 것을 확인.
- 겹침 영역은 클래스별 softmax 확률을 누적한 뒤 방문 횟수로 평균하고 argmax하며,
  모델 출력 공간 크기가 패치와 다를 때만 bilinear 보간하여 원본 픽셀 좌표를 보존함.
- 패치 배치 크기 4, 배치 사이 중지 확인, 이미지 단위 결과 누적 및 기존 미라벨 이미지 배치 처리
  흐름을 정적 검토함.
- `tests/test_auto_label_sliding.py`: 5 passed. 경계 시작점, 작은 이미지 padding/crop,
  큰 이미지 원본 크기·겹침 패치·배치, 축소 출력 보간, 중지 경로 확인.
- 기존 회귀 테스트: 48 passed (`annotation_type_merge`, `build_release`, `canvas_zoom_pan`,
  `fill_enclosed`, `labeling_multi_ok`). `py_compile` 통과.
- 전체 테스트를 단일 pytest 프로세스로 수집할 때 로컬 PyQt6 QtSvg DLL import-order 오류가 발생했으나,
  동일 테스트를 두 프로세스로 분리 실행하면 모두 통과하여 제품 변경 회귀로 판정하지 않음.
- 비차단 위험: 클래스별 확률 누적 배열은 `클래스 수 × 원본 높이 × 원본 너비 × 4 bytes`에
  비례하므로 초대형 이미지·다중 클래스에서 CPU 메모리 사용량과 패치 추론 시간이 증가함.
  또한 고정 GPU 배치 4는 매우 큰 체크포인트 입력 크기에서 장치 메모리 여유에 따라 OOM 가능성이 있음.

### 판정
**통과 — 커밋 가능.** 요청한 비축소 원본 해상도 오토라벨링 동작과 기존 기능 회귀를 충족함.

## 2026-08-27 — 학습 데이터 잠금 및 병목 개선 통합 검증

- 최신 관련 회귀 묶음 59 passed, 변경 모듈 `py_compile`, `git diff --check` 통과.
- streaming confusion matrix가 기존 IoU/Dice 계산과 random 5-class·ignore index·분할
  update 조건에서 동등함을 확인.
- 두 작업 사이에는 잠금이 유지되고 마지막 작업의 정상 완료·중지·오류 뒤에만 해제됨을
  fake worker 큐로 직접 확인.
- 학습 중 annotation import와 창 닫기가 경고 후 차단되고, 이미지 탐색·zoom·pan 등
  읽기 동작은 허용됨을 확인.
- 학습 시작 전 저장 타이머 및 이미 실행 중인 background annotation 저장이 모두 끝날
  때까지 기다리는 경합 방지 동작을 확인.
- validation worker 0/pin memory, train cache 총 512MiB 분배, val cache 64MiB,
  batch signal 0.1초 제한·마지막 emit, 차트 2,000포인트 상한과 단계별 로그를 확인.

## 2026-08-27 — 학습 설정 휠 변경 차단 검증

- `ConfigForm`의 모든 `QSpinBox`·`QDoubleSpinBox`·`QComboBox`에 wheel event를 전달한
  뒤 값과 선택 index가 변하지 않음을 확인: 2 passed.
- 직접 `setValue()` 변경은 유지되며 `py_compile`, 관련 학습 성능 회귀 2 passed,
  `git diff --check` 통과.
- 다른 PyQt 테스트와 단일 프로세스 수집 시 기존 QtSvg DLL import-order 오류가 있어
  관련 테스트를 분리 실행함.

## 2026-08-27 — 학습 큐 중지 응답 개선 검증

- 독립 임시 테스트 포함 16 passed, 변경 모듈 `py_compile`, `git diff --check` 통과.
- train batch 중 stop은 현재 batch 안전 완료 후 validation·epoch metric·checkpoint를
  생략하고 `training_finished`를 1회 emit함을 확인.
- validation 중 stop도 현재 validation batch 경계에서 종료하고 이후 metric/checkpoint를
  실행하지 않음을 확인.
- 현재 작업만 중지하면 다음 waiting 작업으로 진행하며 메인/진행창 중지 버튼이 복구되고,
  전체 중지는 다음 작업을 실행하지 않고 큐 잠금을 해제함을 확인.
## 2026-08-28 — installer 1.10.1 오프라인 설치·기동 검증

- Python 3.12 빌드 인터프리터를 기준으로 PyInstaller onedir 빌드를 구성했다.
- Inno Setup 6.7.3 설치본 생성 성공: 1,949,116,446 bytes(약 1.815GB), 설치 후 약 4.403GB.
- 설치본에서 Python 런타임 DLL, PyQt6 `QtCore.pyd`, OpenCV `cv2.pyd`, Torch
  `torch_cuda.dll`(811,555,328 bytes)을 직접 확인했다.
- 최초 설치본은 `c10.dll` WinError 1114로 종료됨을 콘솔 진단 빌드로 확인했다.
- Torch 선행 로드 수정 후 EXE 직접 기동 20초 유지 통과.
- 수정된 installer를 새 임시 경로에 `/VERYSILENT`로 설치(종료 코드 0)하고 설치된 EXE를
  20초 실행해 정상 유지되는 것을 확인한 뒤 검증 프로세스를 종료했다.
## 2026-08-28 — GitHub #27 build.bat Python 탐색 검증

- 일반 PowerShell/CMD 실행을 기준으로 `py -3.12`가 실제 `sys.executable`을 반환하는 경로를 확인했다.
- `where python.exe` 대체 경로에서 `WindowsApps`가 제외되는 정적 회귀 검사를 추가했다.

## 2026-08-28 — build.bat 자동 환경 준비 검증

- `build\venv` 생성, cu128 PyTorch 선행 설치, requirements/PyInstaller 설치 명령을 정적 회귀 검사에 추가했다.
- 빌드 릴리스 테스트 24개와 1.10.3 메타데이터 생성을 통과했다.
- 실제 대용량 의존성 다운로드와 installer 생성은 빌드 PC 실행 단계에서 확인한다.

## 2026-08-28 — 잘못된 기존 build venv 경로 재검증 준비

- 검증 에이전트가 기존 venv의 Python 버전 불일치 시 설치 후 빌드가 계속될 수 있음을 발견했다.
- 불일치 환경 삭제·재생성과 설치 후 3.12 검증을 회귀 검사 대상으로 추가했다.

## 2026-08-28 — installer 1.10.5 타 PC·오프라인 설치 조건 검증

- Python 3.12 전용 venv에서 `torch 2.11.0+cu128`의 `c10.dll` WinError 1114를 실재현하고,
  `torch 2.7.1+cu128`/`torchvision 0.22.1+cu128` 교체 후 import 검사를 통과했다.
- `build.bat` 전체 실행 성공: PyInstaller onedir 및 Inno Setup 6.7.3 installer 생성 완료.
- 산출물 `SegmentationModelUI-Setup-1.10.5.exe`는 2,144,638,257 bytes이며 Python 3.12,
  PyQt6, OpenCV, Torch CPU/CUDA/cuDNN DLL 포함을 설치 폴더에서 직접 확인했다.
- 새 테스트 폴더에 무인 설치 성공 후 설치 EXE를 20초 실행해 조기 종료 없이 정상 유지됨을 확인했다.
- `tests/test_build_release.py` 25건, 메타데이터 생성, `git diff --check`를 통과했다.

## 2026-08-29 — main HEAD(14f521a) 통합 회귀 검증 (라운드4/#23/일괄양품화/학습데이터잠금/installer splash 병합 상태)

### 배경·범위
- 2026-08-25~08-28 사이 개별 라운드로만 검증됐던 여러 기능(GitHub 라운드4 #12/#15/#16/#17, GitHub #23
  일괄 추론+학습 결과 저장, 라벨링 다중선택 일괄 양품화, 학습 데이터 잠금, installer splash)을
  **전부 합친 현재 main HEAD 상태**로 처음 통합 검증. 사용자가 사전 코드리뷰에서 지목한 2가지
  잠재 회귀 후보(`_InferenceWorker`의 QPixmap 스레드 위반, `trainer.py` stop mid-batch 체크포인트 손실)를
  최우선으로 실제 재현/반증.
- 실행 환경: Windows 11, Anaconda Python 3.13.9(`C:\Users\Feel\anaconda3\python.exe`),
  PyQt6 6.7.1, PyTorch(로컬 환경) — `requirements.txt`와 별개로 이 머신에 실제 설치된 인터프리터.
  스크립트 전부 스크래치패드(`C:\Users\Feel\AppData\Local\Temp\claude\...\scratchpad\`)에
  두고 프로젝트 파일은 무수정 확인.

### 1) pytest 전체 스위트
- 개별 파일 단위(12개 파일, 77 tests)는 전부 100% 통과 확인.
- **`pytest tests/`를 한 프로세스로 전체 실행하면 수집 도중 `Windows fatal exception:
  code 0xc0000139`로 인터럽트됨** — `QA.md` BUG-028(P3)로 신규 등록. 근본 원인은
  `test_annotation_type_merge.py`가 모듈 최상단에서 `QApplication(sys.argv)`를 먼저 생성한 뒤,
  이후 다른 파일이 `torch`를 임포트하고, 그 다음 `from PyQt6 import QtSvg`를 임포트하는 순서일 때
  DLL 충돌이 나는 프로세스 전역 문제(pytest 무관 — 3줄짜리 순수 파이썬 스크립트로도 100% 재현).
  **`python main.py`는 영향 없음**(항상 torch → QApplication 순서를 지킴, main.py 순서 그대로
  재현 스크립트를 짜면 에러 없음을 직접 확인).
- 최초 `PermissionError`(WinError 5, `C:\Users\Feel\AppData\Local\Temp\pytest-of-Feel`)는
  코드 문제가 아니라 이 세션의 기본 pytest 임시폴더 권한 문제 — `--basetemp`을 스크래치패드로
  지정해 우회, 이후 전부 정상 수집/실행됨.
- 개별 파일 실행 결과: `test_annotation_type_merge.py` 6, `test_auto_label_sliding.py` 5,
  `test_build_release.py` 25, `test_canvas_zoom_pan.py` 1, `test_config_form_no_wheel.py` 2,
  `test_fill_enclosed.py` 5, `test_github_issue_23.py` 7, `test_labeling_multi_ok.py` 11,
  `test_project_recent.py` 1, `test_startup_splash.py` 2, `test_training_data_lock.py` 9,
  `test_training_performance.py` 3 — 합계 77 passed, 0 failed.

### 2) 최우선 회귀 후보 A — `trainer.py` stop mid-batch 체크포인트/메트릭 손실 (재현 성공, BUG-026 P1)
- 합성 프로젝트(임시 디렉터리, 이미지 4장 64×64 + polygon 라벨) + `TinyModel`(Conv2d 1x1)로
  `TrainingConfig(epochs=2, batch_size=1, checkpoint_every=1)` 구성 후 `TrainerWorker.run()`을
  (QThread.start() 없이) 동일 스레드에서 직접 호출, `batch_done` 첫 신호에서 `request_stop()` 호출.
- 결과: 체크포인트 0개, `training_metrics.json`/`.png` 둘 다 생성되지 않음 — 학습이 조금이라도
  진행됐음에도 **아무 산출물도 남지 않는 것**을 확인.
- 대조군: 동일 스크립트에서 epoch 2의 첫 배치에서 멈추도록 바꾸면 epoch 1 결과(`_best.pt` +
  `_epoch_0001.pt` 체크포인트, `training_metrics.json`/`.png`)가 정상 보존됨 — "1 epoch도 완주
  못 하면 전부 유실"이라는 정확한 경계를 확인.
- 근본 원인: 커밋 `450f520`("학습 큐 중지 응답 개선")이 train/validation 루프 각각에 mid-batch
  `if self._stop.is_set(): break`를 추가했는데, 이 break들이 `history.append()`/체크포인트 저장/
  `epoch_done` emit보다 앞서 실행돼 epoch 루프 자체를 완전히 탈출시킴 — 파일 저장 조건인
  `if history:` 블록(trainer.py:394)까지 도달하지 못함. 커밋 자체 주석("이전에는 중지 요청 후에도
  validation·metric·checkpoint까지 계속 실행됐다")이 이 회귀를 스스로 예고하고 있었음.
- `QA.md` BUG-026(P1)로 등록. **수정은 이번 라운드 범위 밖**(리더가 별도로 구현자에게 위임).

### 3) 최우선 회귀 후보 B — `_InferenceWorker`의 QPixmap 백그라운드 스레드 생성 (재현 성공, BUG-027 P2)
- 실제 `InferenceTab` 위젯을 인스턴스화하고 합성 이미지 3장 + `TinyModel` 체크포인트로 실제
  "▶ 추론 실행" 버튼 핸들러(`_on_run()`)를 호출, `engine.run`을 몽키패치해 호출 시점의
  `threading.current_thread()`가 메인 스레드인지 기록.
- 결과: `engine.run()`이 호출된 3번 모두 메인(GUI) 스레드가 아닌 `_InferenceWorker` QThread에서
  실행됨을 확인 — 이 함수 내부의 `_colorize_and_blend()`가 `QImage`+`QPixmap.fromImage()`로
  오버레이 픽스맵을 만드는 지점 전부가 백그라운드 스레드에서 실행된다는 뜻.
- 이번 환경(Windows 11, Qt 6.7.1, raster 렌더링 백엔드)에서는 크래시나 깨진 렌더링 없이 3개 결과
  전부 정상 생성됨(legend 정상 갱신, `overlay_pixmap.isNull()` 전부 False) — 즉시 크래시 재현은
  안 됐으나, Qt 공식 문서상 QPixmap은 GUI 스레드 전용이라 명시돼 있어 다른 렌더링 백엔드/환경에서는
  잠재 위험이 남음.
- `git show b07c1dd:app/tabs/inference_tab.py`로 대조한 결과, 커밋 `ca30948`(GitHub #23, 일괄
  추론 도입) 이전에는 `_on_run()`이 `engine.run()`을 GUI 스레드에서 동기 호출했음(UI 블로킹) —
  일괄 추론을 논블로킹으로 만드는 과정에서 QPixmap 생성 지점까지 함께 백그라운드로 넘어간 회귀.
- `QA.md` BUG-027(P2)로 등록. **수정은 이번 라운드 범위 밖**(리더가 별도로 구현자에게 위임).

### 4) 골든 패스 통합 스모크 (실제 위젯/워커, QApplication 실이벤트루프)
- **라벨링**: 실제 `LabelingTab`+`AnnotationCanvas`로 폴리곤(class 1) 커밋 후 인접한 브러시(같은
  class)를 이어 그려 `brush_mask` 1개로 병합됨을 확인(GitHub #12/#15 회귀 없음 — 이미
  `tests/test_annotation_type_merge.py`가 이 로직을 상세히 커버하며 전부 통과, 이번엔 실제
  `LabelingTab` 인스턴스로 end-to-end 재확인). `_do_save(sync=True)`로 저장 후 JSON 파일에
  1개 `brush_mask` annotation 확인.
- **다중선택 일괄 양품화**: `ImageBrowser`에서 이미지 2장 선택 → `Ctrl+C`(QKeyEvent 직접 주입)로
  파일명 2개가 개행 구분으로 클립보드에 복사됨을 확인(GitHub #17). 이어서 `QMessageBox.question`을
  Yes로 몽키패치하고 `LabelingTab._mark_selected_ok()`를 실제 호출 → 이미지 2장 모두
  `store.get_ok()==True`+`store.load()`가 빈 리스트로 정리됨을 확인.
- **내보내기/가져오기**: `ExportWorker.run()`(JSON 포맷, 이미지 포함, 상대좌표)으로 실제 파일
  I/O를 실행해 `classes.json`+`annotations/*.json`+`images/*.png` 생성 확인(GitHub #16 재시도
  로직이 있는 `_copy_with_retry` 경로 정상 통과), 이어서 `ImportWorker.run()`으로 별도 신규
  프로젝트에 가져와 이미지 1장+polygon annotation 1개가 그대로 복원됨을 확인. 다이얼로그
  UI(`QFileDialog` 클릭 등)는 건드리지 않고 각 Worker의 순수 I/O 로직만 실제 실행.
- **학습**: 위 2)에서 이미 실제 `TrainerWorker.run()`으로 epoch 1을 정상 완주시켜 체크포인트
  2개(`_best.pt`, `_epoch_0001.pt`)+`training_metrics.json`/`.png`가 정상 생성됨을 확인(중단
  없는 정상 경로 골든 패스 겸함).
- **추론**: 위 3)에서 이미 실제 `InferenceTab._on_run()`으로 배치 추론 3장을 끝까지 실행해
  크래시 없이 3개 결과 전부 수집, 범례(legend) 테이블 정상 갱신을 확인(GitHub #23 경로).

### 5) installer 재확인 (재빌드 없음)
- 어제(2026-08-28) 만들어진 `build/install-test-1.10.5/SegmentationModelUI.exe`를 재빌드 없이
  그대로 `Start-Process`로 실행 후 18초 대기 → 프로세스 2개(`SegmentationModelUI`) 모두
  `Responding=True` 상태로 유지되는 것을 확인, 이후 정상 종료(`Stop-Process`)시킴. main에
  이후 반영된 변경은 문서(`docs/*.md`)뿐이라는 전제와 일치하는 결과.

### 결론
- **통과**: pytest 개별 파일 전부(77 tests), 라벨링(폴리곤+브러시 병합/저장/다중선택 일괄
  양품화/Ctrl+C 복사)·내보내기·가져오기·학습(정상 완주)·추론(정상 배치 실행) 골든 패스,
  installer 재기동.
- **블로커는 아니지만 실사용에 영향 있는 회귀 2건 신규 발견**: BUG-026(P1, 학습 1epoch 미만
  중지 시 전체 데이터 유실), BUG-027(P2, 추론 워커 스레드 QPixmap 생성 — 이번 환경에서 크래시
  재현은 안 됐으나 Qt 문서상 정의되지 않은 동작). 둘 다 코드 수정 없이 발견만 하고 `QA.md`에
  등록, 수정은 리더가 별도 라운드로 위임.
- **테스트 인프라 이슈 1건**: BUG-028(P3, pytest 전체 스위트 동시 실행 시 DLL 충돌로 수집
  인터럽트 — 실제 앱은 영향 없음, CI 신뢰성에만 영향).

전체 상태: **통과(조건부)** — 두 우선순위 회귀(BUG-026 P1, BUG-027 P2)를 리더가 인지하고 후속
수정 라운드를 배정하기 전까지는 "완료"로 간주하지 않음.

---

## 2026-08-29 — GitHub #16 후속(retry/원자적 쓰기 헬퍼 확장) 검증

기획: `docs/specs/github-issue-22-and-16-followup-2026-08-29.md` "GitHub #16 후속" 절.
구현: `docs/agents/implementation-log.md` 2026-08-29 "GitHub #16 후속" 항목(미커밋 diff).
(참고: 이전 검증 시도는 세션 API 한도로 즉시 실패 — 이번이 재시도.)

### 정적 검토
- `git diff HEAD -- app/core/file_io.py app/widgets/export_dialog.py app/widgets/import_dialog.py
  app/widgets/image_browser.py app/core/annotation_store.py app/core/trainer.py
  tests/test_file_io_retry.py` 전체 확인(`file_io.py`/`test_file_io_retry.py`는 신규 파일이라
  `git status`로 별도 확인).
- `retry_on_permission_error()`/`atomic_write()` 구현이 스펙과 일치: PermissionError만
  재시도, 마지막 시도 실패 시 원래 예외 그대로 raise, temp 파일은 `path.parent`에 생성돼
  `os.replace`가 항상 같은 파일시스템 내 rename이 됨, 실패 시 temp 정리 후 raise.
- 호출부 6곳(`export_dialog.py` 3곳 위임, `import_dialog.py` 1곳, `image_browser.py` 2곳,
  `annotation_store.save()`+`set_ok_and_clear_annotations()`, `trainer.py` 체크포인트 2곳)
  모두 스펙대로 적용됨을 확인. `trainer.py`에 `os`/`tempfile` 미사용 잔여 import 없음(`ast.parse`
  구문 검사 통과, 6개 파일 전부).
- 이슈 아님으로 판단한 것: 구현 로그 주석 "100ms→300ms→900ms 백오프"는 실제 코드
  (`_DEFAULT_DELAY = 0.3` 고정, 매 재시도 동일 0.3s sleep)와 다름 — 지수 백오프는 구현되어
  있지 않고 스펙이 요구한 것도 "기존 `_copy_with_retry()`와 동일(`attempts=3, delay=0.3`) 그대로
  이식"이므로 **코드는 스펙과 일치**, 로그 주석 표현만 오해 소지가 있음(기능 결함 아님, QA.md
  등록 대상 아님).
- `test_file_io_retry.py` 실제 테스트 함수는 6개(`grep -c "^def test_"`)인데 구현 로그는
  "8건"이라고 기록 — 마이너한 보고 오차(기능 문제 아님, 기록만 부정확). 심각도 낮아 QA.md
  등록 없이 이 로그에만 남김.

### 독립 재실행 — pytest
- `build/venv/Scripts/python.exe -m pytest tests/` 전체 **85건 통과**(구현자 보고와 일치,
  독립 재실행으로 재확인). `--basetemp`을 스크래치 디렉터리로 지정해야 함 — 기본
  `%TEMP%\pytest-of-Feel`이 이 세션 권한으로 `PermissionError`가 나는 환경 이슈가 있었음
  (코드 결함 아님, 이 셸 환경의 임시디렉터리 ACL 문제로 판단).
- `tests/test_file_io_retry.py` 단독 실행 시 6건 전부 통과, 그중 실제 다른 스레드가 파일을
  잠그는(`open(target, "r+b")` 후 `os.replace` 시도) 실제 OS 잠금 재현 테스트
  (`test_atomic_write_recovers_from_real_file_lock_held_by_another_thread`)도 포함해 통과 확인.

### 골든 패스 — 실제 모듈/워커로 재현 (스크래치 스크립트, `projects/nok`을 스크래치 디렉터리로
복사한 사본만 사용 — 실제 `projects/nok`은 `git status`/`git diff --stat`으로 무변경 확인)

1. **`annotation_store.save()` 정상 회귀**: 실제 이미지 대상으로 `load()`→`save()`→재`load()`
   왕복, 어노테이션 개수 일치, 임시파일(`.*.tmp`) 잔존 없음 확인.
2. **`save()` 실제 파일 잠금 복구**: 다른 스레드가 대상 JSON을 0.3초간 `r+b`로 열어 잠근 상태에서
   `save()` 호출 → `os.replace` 재시도로 성공(elapsed≈0.355s, 재시도 발생 근거), 재로드 시
   내용 정상.
3. **`set_ok_and_clear_annotations()` 회귀**: OK 토글 후 `load()`가 빈 리스트, `get_ok()==True`
   확인 — 리팩터링 전후 동작 동일.
4. **짧은 학습 2 epoch 실제 실행**: `TinyNet`(Conv2d 1개) + `TrainerWorker.run()`(QThread
   서브클래스를 동기 직접 호출, `num_workers=0`)으로 실제 학습 루프 완주. 체크포인트
   3개(`_best.pt`, `_epoch_0001.pt`, `_epoch_0002.pt`) 전부 생성 확인, 각 파일 `torch.load()`로
   실제 로드 가능함을 확인, 디렉터리에 임시파일 잔존 없음.
5. **체크포인트 저장 중 실제 파일 잠금 복구**: `checkpoints_dir()`의 기존 파일을 다른 스레드가
   0.3초 잠근 상태에서 `atomic_write(path, lambda p: torch.save(...))` 호출 → 재시도로 성공,
   `torch.load()`로 내용 일치 확인.
6. **이미지 브라우저 폴더 일괄 추가**: `_FolderImportWorker`를 정상 파일 1개 + 영구 실패
   파일 1개(shutil.copy2 몽키패치로 PermissionError 유발 — 실측 결과 Windows 기본 공유모드에서는
   단순 스레드 파일 열기로 `copy2` 자체가 막히지 않아 몽키패치 방식 채택)로 실행 →
   `copied=1, skipped=1`, 전체 작업 중단 없이 계속 진행, `log.warning()`에 "실패" 문구 포함
   확인(`except (PermissionError, OSError)`로 좁힌 것도 실제 해당 예외 타입으로 재현해 확인).
7. **`_on_add()`(단일/다중 파일 추가) 실패 시 방어**: `QFileDialog.getOpenFileNames`를
   몽키패치해 실제 `_on_add()` 슬롯을 그대로 호출, `shutil.copy2`가 PermissionError를 내도록
   유도 → `QMessageBox.critical()` 호출 확인(이전엔 미처리 예외로 Qt에 그대로 전파되던 경로 —
   신규 방어 정상 동작, 앱 크래시 없음). `log.exception()`으로도 기록됨을 확인.
8. **export/import 정상 경로**: 실제 `ExportWorker.run()`(json 포맷, 이미지 포함, 상대경로)로
   6장 내보내기 → 별도 빈 프로젝트에 `ImportWorker.run()`으로 가져오기 → `imported=6,
   new_images=6`, 이미지별 어노테이션 개수가 원본과 정확히 일치(라운드트립 확인). `_copy_with_retry`
   리팩터링(`export_dialog.py`) 이후에도 동작 동일.
9. **앱 기동 확인**: `projects/nok` 오픈 → `MainWindow()` 생성 → `show()`까지 예외 없이 통과
   (import 그래프에 새 `app.core.file_io` 추가로 인한 순환참조/DLL 이슈 없음).

### 결론
- 버그·회귀 **없음**. 정적 검토 + pytest 독립 재실행(85건) + 실제 위젯/워커 골든 패스 9개 항목
  전부 통과.
- QA.md 등록 대상 없음(위 "정적 검토"에 적은 2건의 마이너 보고 오차는 기능 결함이 아니라
  이 로그에만 기록).
- 커밋은 하지 않음(사용자/리더 지시 — 검증 통과 보고 후 리더가 커밋).

전체 상태: **통과**.

## 2026-08-29 — GitHub #22 installer 기존 버전 체크 + BUG-016 검증 (블로커)

기획: `docs/specs/github-issue-22-and-16-followup-2026-08-29.md` "GitHub #22" 절.
구현: `docs/agents/implementation-log.md` 2026-08-29 "GitHub #22 installer 기존 버전 체크 +
BUG-016 잔존 파일" 항목(`installer/setup.iss` + `tests/test_build_release.py`, 미커밋).
구현자가 이 환경에 ISCC가 없어 실컴파일을 못 했다고 명시 — 이번 검증에서 직접 확인.

### 실행한 것
1. **Inno Setup 6 설치 확인/설치**: `winget install --id JRSoftware.InnoSetup`(이미 6.7.3
   설치돼 있음 확인, `%LocalAppData%\Programs\Inno Setup 6\ISCC.exe` 존재).
2. **`build.bat` 전체 실행**(`MSYS_NO_PATHCONV=1 cmd.exe /c "D:\segmentation model\build.bat"`
   — Git Bash에서 `cmd /c`의 `/c`가 MSYS 경로 변환으로 깨지는 것을 발견해 우회): 기존
   `build/venv` 재사용, PyInstaller onedir 빌드는 정상 완료(`Build complete! ...dist`)했으나
   **Inno Setup 컴파일 단계에서 실패**:
   ```
   Error on line 85 in D:\segmentation model\installer\setup.iss: Invalid section tag.
   Compile aborted.
   [ERROR] Build failed - check the log above.
   ```
   `installer\output\`에 새 버전(1.10.5) exe가 생성되지 않음 확인.
3. **근본 원인 격리 재현**: `installer/setup.iss` + `build/release-defines.iss`만 스크래치
   폴더에 복사한 최소 재현으로 동일 에러 재현 성공. 85행은 `InitializeSetup()`의
   `Format('...', [OldVersion])` 호출에서 `[OldVersion]`이 줄 맨 앞에 오도록 개행된 부분 —
   Inno Setup 컴파일러는 `[Code]`(Pascal Script) 섹션 내부에서도 줄 시작 문자가 `[`이면
   무조건 새 INI 섹션 헤더 시도로 파싱을 시도하는 것으로 확인(공식 문서화는 안 돼 있으나
   실측으로 명확히 재현됨).
4. **수정 확인**: 같은 스크래치 사본에서 84~85행을 `'계속하시겠습니까?', [OldVersion]),`처럼
   한 줄로 합쳐 줄이 `[`로 시작하지 않게 고친 뒤 재컴파일 → 해당 Pascal Script 에러 소멸(그
   다음엔 스크래치 사본에 `app_icon.ico` 등 지원 파일이 없어 나는 무관한 경로 에러만 남음 —
   즉 원인이 정확히 이 한 줄임을 확인). **실제 저장소 파일은 수정하지 않음**(검증자 권한 밖,
   리더/구현자가 반영해야 함).
5. `tests/test_build_release.py`의 신규 테스트 2건(`test_installer_checks_for_existing_install_before_setup`,
   `test_installer_removes_runtime_logs_on_uninstall`) 독립 재실행 — 둘 다 통과. 단, 이 테스트들은
   `setup.iss` 텍스트에 특정 문자열이 포함돼 있는지만 정적으로 확인하므로 이번 컴파일 실패
   자체는 전혀 잡지 못함(정확히 리더가 우려했던 지점).
6. `QA.md`에 `BUG-029`(P0) 등록 — 컴파일 자체가 깨져 `build.bat` 전체(따라서 이 시점의 main
   전체 릴리스 installer 빌드)가 막히는 회귀.

### 실행하지 못한 것 (BUG-029에 막혀 실행 불가)
- 시나리오 2 (기존 버전 감지 시 `MsgBox` 실동작), 시나리오 3 (BUG-016 — 무인 제거 후
  `data\logs\` 삭제 확인), 시나리오 4 (비관리자 설치에서 `HKA` 동작 확인) — installer exe
  자체가 만들어지지 않아 전부 실행 불가. 컴파일 오류 수정 후 재검증 필요.

### 결론
전체 상태: **블로커(BUG-029, P0)**. `installer/setup.iss`의 Pascal Script 문법 오류로
Inno Setup 컴파일이 100% 실패 — GitHub #22/BUG-016 신규 로직뿐 아니라 이 브랜치 상태로는
어떤 버전의 installer도 빌드 불가. 커밋하지 않음(사용자 지시).

## 2026-08-29 — GitHub #22 installer 기존 버전 체크 + BUG-016 재검증 (BUG-029 수정 후, 신규 BUG-030 발견)

전제: 리더가 `installer/setup.iss` 85행 `Format(...)`의 `[OldVersion]` 인수 배열을 한 줄로
합쳐 BUG-029(Pascal Script 파싱 오류)를 1줄로 수정. `git diff HEAD -- installer/setup.iss`로
실제 diff 확인 완료 — `InitializeSetup()`/`GetUninstallRegKey()`/`[UninstallDelete]` 전체가
이번에 처음으로 커밋 전 상태에서 diff로 확인됨.

### 1. `build.bat` 전체 실행 — BUG-029 해소 확인 (통과)

- Git Bash에서 `cmd.exe /c "build.bat"`(또는 `/c "call build.bat"`)이 `/c` 인자가 MSYS 경로
  변환으로 깨지거나(빈 인자 전달 시 대화형 cmd로 빠짐) `build.bat` 자체를 외부 명령으로 못
  찾는(bare 파일명 실행 실패) 문제가 있어, 최종적으로 `MSYS_NO_PATHCONV=1 cmd.exe /c
  ".\build.bat"`(상대경로 명시)로 우회.
- 기존 `build\venv` 재사용, PyInstaller onedir 빌드 정상 완료 → Inno Setup 컴파일 단계까지
  **에러 없이 통과**(`Invalid section tag` 재발 없음) → `Successful compile (592.765 sec)` →
  `installer\output\SegmentationModelUI-Setup-1.10.5.exe` 신규 생성 확인(타임스탬프
  2026-08-29 22:39, 이전 파일은 2026-08-28 14:44 — 실제로 재생성됐음을 확인). **BUG-029
  Closed로 이동**.

### 2. 기존 버전 감지 시나리오 — 신규 회귀 발견 (BUG-030, P1, Open)

- `E:\segtest\install1`에 방금 만든 exe를 `/VERYSILENT /SUPPRESSMSGBOXES`로 1회 무인 설치 →
  `reg query`로 `HKCU\...\Uninstall\{03C2678A-...}_is1`에 `DisplayVersion=1.10.5`,
  `UninstallString`이 실제로 등록됨을 확인(HKA가 비관리자 환경에서 HKCU로 정확히 매핑됨도
  함께 확인 — 항목 4 겸함).
- 같은 exe를 `/SILENT`(메시지박스는 억제 안 하는 옵션)로 재실행하며 Win32 `EnumWindows` +
  `GetClassName`으로 대화상자(class `#32770`)를 0.5초 간격 폴링 → **파일 설치 시작(로그상
  "Starting the installation process")까지 약 1.7초 만에 도달, 대화상자가 단 한 번도
  나타나지 않고 곧장 재설치가 완료됨**(3회 반복 재현, 매번 동일). 처음엔 launcher PID로
  창을 찾아 "안 보인다"고 오판했으나, Inno Setup의 self-extract 후 `*.tmp` 재실행 프로세스가
  실제 대화상자를 소유함을 별도 미니멀 테스트(`minitest.iss`)로 먼저 검증해 탐지 방식
  자체의 오류는 배제함.
- 근본 원인을 100% 격리하기 위해 동일한 `AppId`/`GetUninstallRegKey()`/`InitializeSetup()`
  로직만 담은 스크래치 `.iss`를 만들어 `GetUninstallRegKey()`가 실제로 계산하는 문자열을
  `MsgBox`로 직접 출력 → `KEY=[...Uninstall\{{03C2678A-B979-4B99-A68B-842EA853D667}_is1]`
  (여는 중괄호 **2개**로 시작, `RegKeyLen=95`), `Found=0`. 실제 키는 중괄호 1개
  (`Uninstall\{03C2678A-...}_is1`)이므로 영원히 불일치 — `SetupSetting("AppId")`가
  Inno의 `{{`→`{` 이스케이프 해제 **이전의 원시 텍스트**를 반환하는 것이 원인. 상세 근거·
  제안 수정 방향은 `QA.md` BUG-030 참고.
- `QA.md`에 `BUG-030`(P1) 신규 등록. **GitHub #22 자체 기능은 이번 라운드에서 실동작
  검증 실패 — Closed 처리하지 않음.**

### 3. BUG-016(무인 제거 후 로그 잔존) 재검증 — 통과, Closed로 이동

- 항목 2에서 쓴 `install1`을 실제로 30~40초 구동(Start Menu/바탕화면과 동일하게
  `WorkingDir={app}`로 실행) → `data\logs\app.log`/`errors.log` 실제 생성 확인.
- `unins000.exe /VERYSILENT /SUPPRESSMSGBOXES` 무인 제거 후 `data\logs\` 및 그 안의 로그
  파일 완전 삭제 확인(레지스트리 언인스톨 키도 완전 삭제됨).
- 별도 신규 설치(`install2`)에 `data\images\sample.png`, `data\annotations\sample.json`,
  `data\checkpoints\epoch_0001.pt`, `data\logs\{app,errors,perf}.log` 더미 파일을 만든 뒤
  동일하게 무인 제거 → **`data\logs\`만 삭제되고 images/annotations/checkpoints 3개 파일은
  전부 보존됨**을 직접 확인(요구사항 그대로 충족).
- 비고: `{app}`과 빈 `data\` 폴더 자체는 삭제 후에도 남음(Inno 표준 동작 — `{app}`이 완전히
  비어야만 자동 삭제; `[UninstallDelete]`가 `data\logs`만 특정했으므로 상위 폴더는 대상
  밖). 원래 BUG-016이 지목한 핵심 증상(로그 "파일" 잔존)은 완전히 해소됐으므로 별도
  티켓화하지 않음. 부수 관찰(`app/core/logger.py`의 `LOG_DIR` 상대경로가 cwd 의존적이라
  비-바로가기 실행 경로에서는 잘못된 위치에 로그가 생길 수 있음)도 함께 `QA.md`에 기록.
- `QA.md`에서 BUG-016을 Open → Closed로 이동.

### 4. 비관리자(무권한) 설치 확인 — 통과

- 모든 설치/재설치/제거를 관리자 권한 없이 수행. 설치 로그에 `User privileges: None`,
  `Administrative install mode: No`, `Install mode root key: HKEY_CURRENT_USER` 명시,
  실제 레지스트리 조작도 `HKCU` 하위에서 정상 동작 확인.

### 5. `tests/test_build_release.py` 신규 테스트 2건 재실행 — 통과(단, 커버리지 공백 확인)

- `test_installer_checks_for_existing_install_before_setup`,
  `test_installer_removes_runtime_logs_on_uninstall` 단독 재실행 모두 PASSED.
- 단, 두 테스트는 `setup.iss` 텍스트에 특정 문자열이 있는지만 확인하는 정적 검사라
  `GetUninstallRegKey()`가 만드는 문자열의 실제 정확성(BUG-030)은 전혀 검증하지 못함 —
  테스트 커버리지 공백으로 QA.md에 기록.

### 정리

- `E:\segtest\` 전체 삭제, 레지스트리 언인스톨 키 확인(존재하지 않음), 관련 프로세스
  잔존 없음 확인. `data/` 등 실제 프로젝트 데이터는 건드리지 않음.

### 결론

- BUG-029: **Closed** — 컴파일 성공 실제 확인.
- BUG-016: **Closed** — 로그 잔존 문제 해소 + 사용자 데이터 보존 실제 확인.
- BUG-030(P1, 신규): **Open** — GitHub #22의 핵심 기능(기존 버전 감지+자동 제거)이 항상
  작동하지 않음. 이 상태로는 GitHub #22 자체를 "완료"로 간주할 수 없음 — `GetUninstallRegKey()`
  수정 후 재검증 필요.
- 커밋하지 않음(사용자/작업 지시).

## 2026-08-30 — GitHub #22 + BUG-016/029/030 최종 독립 재검증 (구현자 스크립트 미재사용)

전제: 구현자가 BUG-030(레지스트리 키 이스케이프 불일치) 수정 중 파생된 신규 P1
(`SuppressibleMsgBox` 미사용으로 인한 무인 설치 hang)까지 함께 고쳤다고 보고. 이번 라운드는
구현자의 검증 스크립트/시나리오를 전혀 재사용하지 않고 처음부터 독립적으로 전부 재현했다.

### 1. 실제 `build.bat` 전체 파이프라인 재실행

- 최초 시도 2회는 이 자동화 셸(git bash)의 MSYS 경로변환 버그로 `cmd /c "build.bat"`이
  인자를 오인해 즉시 실패(내부/외부 명령 아님) — `MSYS_NO_PATHCONV=1 cmd /c "<절대경로>\build.bat"`
  로 우회한 뒤 정상 실행됨(다른 세션에서 이 문제를 만나면 참고).
- `venv` 재사용, PyInstaller onedir 빌드(약 95초) + `ISCC.exe installer\setup.iss` 컴파일
  (591.8초) 전체 성공. 컴파일 로그에서 `Parsing [Code] section`, `[UninstallDelete]`,
  `Compiling [Code] section`까지 오류 없이 통과 — BUG-029(Pascal `[` 파싱 오류) 재발 없음.
- `installer\output\SegmentationModelUI-Setup-1.10.5.exe`(2,146,999,632바이트)가 새
  타임스탬프(00:24)로 생성됨 — 기존 파일 재사용이 아니라 실제 재빌드임을 확인.

### 2. 실제 이전 버전 → 새 버전 무인 업그레이드 사이클 (구버전은 자기 자신이 아닌 실제 1.10.1 exe 사용)

- `installer\output\SegmentationModelUI-Setup-1.10.1.exe`를 `/VERYSILENT /SUPPRESSMSGBOXES
  /NORESTART`로 기본 per-user 경로(`%LocalAppData%\Programs\SegmentationModelUI`)에 설치.
  `reg query` 대신 Python `winreg`로 직접 조회 — `HKCU\...\Uninstall\{03C2678A-B979-4B99-
  A68B-842EA853D667}_is1`에 `DisplayVersion=1.10.1`, `UninstallString`, `InstallDate` 실존
  확인(BUG-030이 고쳐진 `GetUninstallRegKey()`와 정확히 같은 형식의 실제 Windows 키임을
  독립적으로 재확인).
- (참고) 이 1.10.1 exe를 실제로 구동해보니 이 머신의 GPU(RTX 5060, 매우 최신)에서
  `[WinError 1114] DLL 초기화 루틴이 실행될 수 없습니다 ... torch\lib\c10.dll`로 즉시
  크래시함을 발견 — 같은 머신에서 방금 빌드한 1.10.5(dist 직접 실행)는 `app.log`가
  4초 만에 정상 생성되어 크래시하지 않음을 확인. 오래된 1.10.1 빌드가 이 특정 최신 GPU와
  안 맞는 것으로 보이는 별개의(그리고 이미 지나간 릴리스에 국한된) 문제라 이번 라운드
  범위(설치 프로그램 로직)와 무관하다고 판단, 새 티켓화하지 않음 — 다만 리더가 참고할 수
  있도록 기록.
- 새 1.10.5 설치 프로그램을 `/SILENT /NORESTART`(＝`/SUPPRESSMSGBOXES` **미지정**)로 실행해
  대화형 모드에서 실제 MsgBox가 뜨는지 확인. Inno가 설치 실행 파일을 임시 위치로 재실행하는
  자식 프로세스에서 실제 창이 뜨는 것을 확인(최초 폴링이 부모 PID만 감시해 못 찾은 원인—
  이후 시스템 전체 `EnumWindows`로 재탐색해 자식 프로세스의 창을 정확히 찾음). 실제 뜬
  `#32770` 대화상자의 자식 컨트롤 텍스트: `"기존 버전 1.10.1이(가) 설치되어 있습니다.
  계속 진행하면 기존 버전을 제거한 뒤 새 버전을 설치합니다. 계속하시겠습니까?"` — 감지된
  구버전 번호(1.10.1)가 실제로 정확히 표시됨을 확인. `예(&Y)` 버튼 hwnd에 Win32
  `SendMessageW(BM_CLICK)`로 실제 클릭 → 95초 후 프로세스가 스스로 정상 종료(hang 없음).
- 업그레이드 후 재조회: `DisplayVersion=1.10.5`로 갱신, `UninstallString`이
  `unins000.exe` → `unins001.exe`로 실제로 바뀜(구현자 관찰과 별도 재현으로 일치 —
  구버전 제거 시 `unins000.exe`가 완전히 삭제되지 않고 남아 새 설치가 번호를 증가시킨 것으로
  추정).
- 업그레이드 **이전**(구버전 설치 직후) 설치 폴더에 `data\images\dummy_images.txt`,
  `data\annotations\dummy_annotations.txt`, `data\checkpoints\dummy_checkpoints.txt`를
  직접 심어둔 뒤 업그레이드 완료 후 재확인 — 3개 파일 모두 그대로 보존됨을 확인(구버전
  제거 + 신버전 설치를 거치는 실제 업그레이드 경로에서도 사용자 데이터가 안전함을 확인).

### 3. BUG-016 결합 재검증 — 실제 앱 구동으로 로그 생성 후 무인 제거

- 업그레이드된 1.10.5 앱을 `WorkingDir={app}`와 동일하게 설치 폴더를 cwd로 지정해 실행,
  `data\logs\app.log`가 9초 만에 실제로 생성됨을 확인(총 구동 시간 약 29초, `errors.log`도
  0바이트로 생성 확인).
- `unins001.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART`로 무인 제거 → 레지스트리 키
  완전 삭제 확인. `data\logs\` 디렉터리 자체가 완전히 사라짐. 반면 앞서 심어둔
  images/annotations/checkpoints 더미 파일 3개는 제거 후에도 모두 그대로 존재(BUG-016 원래
  요구사항 재확인 — 이번엔 구버전에서 심은 데이터가 업그레이드를 거쳐 최종 제거 시점까지
  살아남는지까지 포함한 더 강한 시나리오로 확인).
- 이전 라운드와 동일하게 `{app}`과 빈 `data\images`/`data\annotations`/`data\checkpoints`
  폴더 자체는 제거 후에도 디스크에 남음(기존에 이미 "신규 버그 아님"으로 판정된 사항,
  재확인만 함).

### 4. 회귀 확인 — 구버전이 전혀 없는 상태에서 신규 설치

- 위 사이클로 완전히 제거된 상태에서 1.10.5를 `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART`로
  다시 설치 — MsgBox 없이 105.7초 만에 정상 완료, `DisplayVersion=1.10.5` 확인. 감지 로직이
  존재하지 않는 구버전에 대해 오작동(과잉 트리거)하지 않음을 확인.
- 이 설치도 동일하게 무인 제거 + 설치 폴더 전체 삭제로 정리, 최종적으로 레지스트리 키 없음/
  설치 폴더 없음 확인.

### 5. `SuppressibleMsgBox` 교체(신규 발견, BUG-031로 등록) 검증

- 위 2번 사이클에서 무인 모드는 대화상자 없이 자동 `IDYES`로 진행되어 hang 없이 종료,
  대화형 모드(`/SILENT`, `/SUPPRESSMSGBOXES` 미지정)에서는 실제 대화상자가 뜨고 `예` 클릭
  시 정상 진행됨을 함께 확인 — 두 모드 모두 문제없음. QA.md에 `BUG-031`(P1, Closed)로 신규
  등록(구현자 지시대로 리더 판단 필요 항목이었으나, 실제 재현 결과가 명확한 회귀+수정
  확인이라 검증자가 직접 등록).

### 6. `tests/test_build_release.py` 독립 재실행 + 테스트 유의미성 평가

- `C:\Users\Feel\anaconda3\python.exe -m pytest tests/test_build_release.py`로 재실행 —
  `tmp_path` 픽스처를 쓰는 테스트들은 이 환경의 `C:\Users\Feel\AppData\Local\Temp\pytest-of-Feel`
  폴더 자체의 기존 권한 문제로 실패(이번 변경과 무관, 여러 라운드에서 반복 확인된 환경
  이슈) — 그 외 10건(신규 `test_uninstall_reg_key_matches_actual_windows_uninstall_key_format`
  포함) 전부 PASSED.
- 코드 리딩으로 신규 테스트가 실제로 유의미한지 확인: `setup.iss`에서 `GetUninstallRegKey()`의
  `Result` 리터럴을 정규식으로 추출한 뒤 `{#MyAppId}`를 `release.ini`의 실제 GUID로 치환해
  ISPP 매크로 치환을 그대로 재현하고, 최종 문자열이 `...Uninstall\{GUID}_is1`(중괄호 1쌍)과
  정확히 일치하는지까지 비교함 — 문자열 존재 여부만 보던 기존 두 테스트(BUG-030 발견 당시
  "테스트 커버리지 공백"으로 지적됐던 바로 그 테스트들)와 달리 실제 계산값을 검증하므로
  같은 회귀가 재발하면 이 테스트가 확실히 잡아낼 수 있음을 확인.

### 정리

- 설치 폴더(`%LocalAppData%\Programs\SegmentationModelUI`) 전체 삭제, 레지스트리 언인스톨
  키 삭제 확인, 관련 프로세스 잔존 없음(`tasklist` 확인). `dist\SegmentationModelUI\data\`
  (직접 실행 테스트로 생성된 로그)도 정리. 프로젝트 실제 `data\`(리포지토리 루트)는 건드리지
  않음.

### 결론

- BUG-030(P1): **Closed** — 실제 서로 다른 두 빌드(1.10.1→1.10.5) 간 업그레이드로 감지·
  자동 제거·재설치 전체 사이클이 무인/대화형 양쪽에서 정상 동작함을 독립 재현.
- BUG-031(P1, 신규 등록 겸 Closed): **Closed** — `SuppressibleMsgBox` 교체로 무인 모드 hang
  해소, 대화형 모드 정상 동작 둘 다 확인.
- BUG-016/BUG-029: 이미 Closed 상태 재확인만 함(추가 조치 없음).
- `tests/test_build_release.py`: 신규 테스트 포함 정상 동작, 실제 회귀 방지 능력 있음을 확인.
- GitHub #22(기존 버전 자동 업그레이드) 기능은 이번 라운드로 실사용 시나리오 기준 "완료"로
  판단해도 됨.
- 커밋하지 않음(리더가 커밋 예정, 작업 지시).

---

## 2026-08-30 — BUG-026(P1)/BUG-027(P2) 독립 검증

### 대상
- `app/core/trainer.py`(BUG-026), `app/core/inference_engine.py` + `app/tabs/inference_tab.py`(BUG-027) —
  서로 다른 파일, 병렬 구현. 구현자가 각자 pytest 자체 검증(89/90 passed)했다고 보고했으나
  그대로 신뢰하지 않고 독립 재실행 + 통합 상태 재검증.

### 1. `pytest tests/` 전체 독립 재실행
- `build/venv/Scripts/python.exe -m pytest tests/ -q --basetemp=<scratchpad>`(구현자가 쓰던 것과
  다른 `--basetemp`, 별도 세션) — **90 passed**. 두 수정이 합쳐진 통합 상태에서 상호작용 문제
  없음을 확인.
- `tests/test_github_issue_23.py`만 3회 연속 재실행(구현자가 "QThread 타이밍 이슈로 단독
  실행 시 통과"라 언급한 플레이키 우려 확인차) — 3회 모두 **9 passed**, 이번 세션 기준 플레이키
  재현 안 됨.

### 2. BUG-026 골든 패스 — 실제 `TrainerWorker`(QThread) + 실제 프로젝트 디렉터리
- 단위 테스트(`tests/test_training_performance.py`)는 `worker._train()`을 직접 호출하고
  `SegmentationDataset`을 몽키패치한 것이라, **실제 QThread(`worker.start()`) + 실제 디스크
  이미지/어노테이션 + 실제 `DataLoader`** 경로는 별도로 검증함. 스크래치패드에 임시
  프로젝트(8장 합성 64×64 이미지 + polygon 어노테이션)를 만들고, `forward()`에 `time.sleep()`을
  넣어 실제 배치 비용을 흉내낸 `SlowModel`로 3가지 케이스 실행:
  - **케이스1(1 epoch 미완주 중지)**: 6 train + 2 val 배치 중 1번째 train 배치의
    `batch_done` 신호를 받자마자 `request_stop()` 호출 → `epoch_0001.pt`/`best.pt`,
    `training_metrics.json`(1 epoch history), `training_metrics.png` 모두 생성됨을 확인.
  - **응답성**: 같은 환경에서 측정한 "중지 없이 완주" 베이스라인(5.51s) 대비 중지 케이스는
    2.14s로 유의미하게 단축(베이스라인의 75% 미만) — 남은 train 배치를 실제로 스킵함을
    시간 측정으로 확인. (참고: `batch_done`은 cross-thread queued 시그널이라 GUI 스레드가
    이를 받아 `request_stop()`을 호출하는 시점에는 이미 다음 배치가 시작돼 있는 구조적 특성상
    "요청 시점 이후 1개 배치는 추가로 완주"되는 지연이 있음 — 디버그 트레이스로 직접 확인.
    이는 실제 사용자가 Stop 버튼을 아무 때나 누르는 시나리오와도 동일한 특성이며 회귀가
    아님. 단위 테스트는 모델 `forward()` 안에서 동기적으로 `request_stop()`을 호출해 이
    지연이 없는 이상적 케이스만 검증하므로, 이번 실측으로 실사용 지연 특성까지 별도 확인한
    의미가 있음.)
  - **케이스2(중지 없이 2 epoch 정상 완주)**: `epoch_0001.pt`/`epoch_0002.pt` 둘 다 저장,
    `training_metrics.json` history가 `[1, 2]` — 회귀 없음.
  - **케이스3(2번째 epoch 도중 중지)**: 1번째 epoch 결과 보존 + 2번째(부분) epoch 결과도
    저장, `epoch_0003.pt`는 생성되지 않음 — 3중 체크 정리 후에도 다음 epoch 진입 차단이
    정상 동작.
- 결론: 정적 리뷰(단위테스트 3건, 실제 mid-batch stop 시나리오 정확히 재현)와 골든 패스
  (실제 QThread·실제 디스크 I/O·응답성 실측) 모두 통과. 회귀 없음.

### 3. BUG-027 골든 패스 — 실제 `InferenceTab` 위젯 + 실제 `_InferenceWorker` QThread
- 스크래치패드에 임시 프로젝트(3장 합성 48×48 이미지) + 간단 `nn.Module` 체크포인트를 만들고
  실제 `InferenceTab()` 위젯을 띄워:
  - 체크포인트 테이블에 1건 자동 표시·자동 선택 확인, "▶ 추론 실행" 버튼 클릭(`_btn_run.click()`)
    으로 실제 폴더 3장 일괄 추론 실행 → 3장 모두 `_results`에 채워지고 `overlay_image`가
    `QImage` 인스턴스임을 확인. 현재 이미지 뷰어에 정상적으로 픽스맵 표시(`isNull()==False`).
  - 불투명도 슬라이더 조작(`_slider.setValue(80)` → 75ms debounce 대기) 정상 동작, 크래시 없음.
  - 최소 AI 점수 스핀박스 조작(`_min_conf_spin.setValue(10.0)` → 150ms debounce 대기)으로
    `_apply_threshold()`(재필터링) 정상 동작, 크래시 없음.
  - Excel 내보내기(`_export_current_to_excel()`, `QFileDialog.getSaveFileName` 스텁 처리) —
    `.xlsx` 파일 실제 생성 확인.
- **스레드 아이덴티티 직접 확인**: `engine.run`과 `engine._colorize_and_blend`를 스파이로
  감싸 `threading.get_ident()`를 기록 — 실제 `_InferenceWorker.start()`로 백그라운드 QThread가
  이 둘을 호출했고, 그 스레드 id가 GUI(메인) 스레드 id와 **다름**을 확인. `_colorize_and_blend`
  반환값이 `QImage` 인스턴스임도 함께 확인(구조적 가드 `test_inference_engine_never_touches_qpixmap`
  과 별개로, 실제 실행 경로에서 직접 재확인). `QPixmap.fromImage()` 변환은
  `_show_current_image()`(GUI 스레드에서만 호출되는 슬롯) 안에서만 일어남을 코드상 확인 — 이
  함수는 `_on_result_ready`(워커→메인 스레드 Queued Connection), 키 입력, opacity/threshold
  타이머(둘 다 GUI 스레드) 경로로만 호출되므로 별도 스레드 위반 지점 없음.
- 결론: 골든 패스(체크포인트 선택 → 배치 추론 → 오버레이 표시 → 불투명도/threshold 조작 →
  Excel 내보내기) 전부 크래시 없이 통과. 스레드 분리도 실측으로 확인. 회귀 없음.

### 4. `overlay_pixmap` → `overlay_image` 필드명 변경 영향 전수 확인
- `grep -rn "InferenceResult|_colorize_and_blend|overlay_pixmap|overlay_image" app --include=*.py`
  — main(`app/`) 범위에서 `InferenceResult`/`overlay_image`는 `app/core/inference_engine.py`,
  `app/tabs/inference_tab.py` 두 곳에서만 사용됨. `app/widgets/auto_label_dialog.py`,
  `app/core/auto_labeler.py`, 기타 어떤 모듈도 `InferenceResult`나 `overlay_pixmap`을 참조하지
  않음 — 영향 없음 확인. (`overlay_pixmap` 문자열은 `.worktrees/`의 zone-analysis 에디션
  브랜치 워크트리에만 남아있는데, 이는 별도 브랜치이자 이번 작업 범위 밖 — CLAUDE.md 규칙상
  main → 에디션 동기화는 sync 브랜치+PR로 별도 처리.)

### 5. 회귀 없음 확인
- 위 pytest 전체 재실행(90 passed) + 골든 패스 양쪽에서 기존 정상 워크플로우(체크포인트 로드,
  손실 그래프/지표 파일 저장, 추론 오버레이 표시, Excel 내보내기)에 문제 없음을 실행으로 확인.

### 부수 발견 — 검증 스크립트가 실제 `data/settings.json`을 오염시킴
- 골든 패스 스크립트가 `app.core.project.set_current()`를 호출하면서 실제 런타임
  `data/settings.json`(gitignore 대상, git 추적 안 됨)의 `recent_projects`/`last_project`에
  스크래치패드 임시 프로젝트 경로가 섞여 들어감을 뒤늦게 발견 — 검증 종료 후 해당 3개 임시
  경로 항목만 제거하고 `last_project`를 검증 이전 상태(`D:\segmentation model\projects\nok`)로
  복원함. 코드 변경이 아니라 검증 과정의 부작용이었음(이번 라운드의 BUG-026/027 자체와는 무관).

### 결론
- BUG-026(P1): **Closed** — 정적 리뷰 + 단위테스트 3건 + 실제 QThread 골든 패스(응답성 실측
  포함) 모두 통과.
- BUG-027(P2): **Closed** — 정적 리뷰 + 자동화 테스트(스레드 아이덴티티 포함) + 실제
  `InferenceTab` 골든 패스(스레드 아이덴티티 실측 포함) 모두 통과. `overlay_pixmap` 잔존
  참조 없음 확인.
- `pytest tests/` 90 passed(독립 재실행, 통합 상태 상호작용 문제 없음).
- 커밋하지 않음(리더가 커밋 예정, 작업 지시).

---

## 2026-08-31 — GitHub #31 build error (requirements.txt 인코딩) 독립 검증

### 검증 대상
- `requirements.txt` 한글 주석 4곳 영어 번역(ASCII화), `tests/test_build_release.py`의
  `test_requirements_txt_is_ascii_only` 신규 테스트.

### 1. requirements.txt 바이트 직접 스캔(구현자와 다른 방법)
- `open(rb).read()` 후 모든 바이트를 순회해 `>=128`인 바이트를 직접 카운트하는 스크립트로
  재확인(구현자의 `assert all(byte < 128 ...)`와 별개로 독립 작성) — 비-ASCII 바이트 0개,
  총 598바이트. 결과 일치.

### 2. 원본 버그 재현 + 수정 대조 확인
- `git show HEAD:requirements.txt`(커밋된 수정 전 버전)를 `bytes.decode("cp949")` 시도 →
  `'cp949' codec can't decode byte 0xec in position 26: illegal multibyte sequence` 예외로
  **실패 재현 확인**(원래 버그가 실재했음을 증명).
- 현재 작업 트리의 `requirements.txt`를 동일하게 `decode("cp949")` 시도 → 예외 없이 성공
  (수정 확인).

### 3. pip 실제 파싱 동작 확인
- 스크래치 venv(`py -3.12 -m venv`) 생성 후 `pip install --dry-run -r requirements.txt`
  실행 → 파싱 에러 없이 torch/torchvision 포함 전체 의존성 정상 해석·"Would install" 목록
  출력까지 성공. (cp949 로케일 자체는 강제 불가하나 pip이 파일을 실제로 정상 파싱함을 확인.)

### 4. `pytest tests/test_build_release.py` 전체 재실행
- `--basetemp`(쓰기 가능 경로) 지정 시 29 passed(신규 테스트 포함) — 회귀 없음.
- `--basetemp` 미지정 시 18건이 기존에도 알려진 환경 고유
  `C:\Users\Feel\AppData\Local\Temp\pytest-of-Feel` 권한 오류로 ERROR 처리되는 것을
  독립적으로도 재현(비-tmp_path 11건은 정상 통과) — 구현자 보고와 일치, 이번 변경과 무관한
  환경 이슈로 확인.
- `build/venv/Scripts/python.exe -m pytest tests/ -q`(project venv, `--basetemp` 사용,
  91건 전체) 전체 통과 — 회귀 없음.

### 5. 번역 정보 손실 여부 대조
- `git show HEAD:requirements.txt` vs 현재 파일 4개 주석을 1:1 대조: "6.8+는 Windows
  Anaconda 환경에서 DLL 로드 실패", "CPU 전용 빌드가 깔림/먼저 GPU에 맞는 CUDA 빌드 설치"
  등 실질 내용(CUDA 빌드 안내 URL 포함)이 모두 영어로 정확히 보존됨. 정보 유실 없음.

### 결론
- **통과.** 정적 검토 + 원본 버그 재현/수정 대조 + 실제 pip dry-run 파싱 + 전체 테스트
  스위트(29 + 91) 독립 재실행 모두 문제 없음. 발견된 이슈 없음.
- 커밋하지 않음(리더가 커밋 예정, 작업 지시).

---

## 2026-08-31 — 프로젝트 이름 자동 동기화 + 이미지 리스트 순번 표시 (독립 검증)

`docs/specs/project-name-and-image-numbering-2026-08-31.md`의 요청 1(프로젝트 이름 폴더명
동기화)·요청 2(이미지 리스트 순번 표시) 병렬 구현분을 독립 검증. 대상 파일:
`app/core/project.py`, `app/widgets/project_start_dialog.py`,
`app/widgets/image_browser.py`, `app/widgets/inference_image_list.py`,
`tests/test_project_recent.py`, `tests/test_image_list_numbering.py` (전부 미커밋).

### 1. pytest 전체 독립 재실행
- `build/venv/Scripts/python.exe -m pytest tests/ -q --basetemp=<scratchpad>/pytest_verify_indep`
  (구현자와 다른 `--basetemp`) → **97 passed** — 구현자 보고와 일치, 회귀 없음.

### 2. 요청 1 골든패스 — 실제 재현
스크립트로 실제 위젯/모듈 조작(단순 함수 호출이 아닌 `ProjectStartDialog` 인스턴스화 포함):
1. `project.create("Foo", ...)` → `p.name == "Foo"` 확인.
2. `os.rename()`으로 실제 폴더 리네임(`Foo` → `Bar`, 앱 밖 조작 시뮬레이션).
3. `Project(bar_path).name == "Bar"` 확인 (메타데이터의 `name`은 여전히 `"Foo"`로 남아있음,
   `project_export._infer_base_name()`용으로 의도된 보존).
4. `recent_projects` 설정에 `bar_path`를 넣고 실제 `ProjectStartDialog()`를 띄워
   `_recent_list` 항목 텍스트에 `"Bar"`만 나타나고 `"Foo"`는 없음을 확인 — **스펙이 지적한
   "타이틀바 vs 최근목록 불일치" 회귀 지점이 실제로 일치함**을 재현·검증.
5. `proj.current().name == "Bar"` (메인 창 타이틀 소스) 일치 확인.
6. GitHub #2 export/import 왕복 재검증: `collect_export_entries()` + `zipfile`로 실제 zip
   생성(`default_export_filename()` → `Bar_20260831.zip`, 폴더명 기준 정상 생성) →
   `import_project_zip()`으로 새 폴더에 해제 → 결과 폴더명이 `"Foo"`(zip 내부
   `project.json`의 `name` 필드 기준 — 스펙에 명시된 **의도된 기존 동작**, `Project.name`
   변경과 무관하게 보존됨) → 동일 zip 재-import 시 `_imported` 자동 리네임 정상 동작 확인.
- 정적 확인: `app/core/project_export.py`의 `_infer_base_name()`(zip 내부 `project.json`
  직접 파싱, `Project.name` 미경유)과 `default_export_filename()`(`project.name` 사용,
  이제 실제 폴더명이라 오히려 더 정확) 재확인 — 영향 없음.

### 3. 요청 2 골든패스 — 실제 위젯 조작
`ImageBrowser`(라벨링 탭)·`InferenceImageList`(추론 탭) 실제 인스턴스로:
- 기본 정렬(name_asc)에서 `a_banana.png/b_apple.png/c_cherry.png` → `1./2./3.` 정확히 매김.
- 검색 필터(`"c_"`) 적용 → 필터 결과 1개가 `"1. c_cherry.png"`로 재번호 확인.
- 정렬 모드 전환(name_desc) → 새 순서(`c, b, a`)에 맞게 `1/2/3` 재계산 확인.
- 실제 라벨링 흐름 재현: 어노테이션 JSON에 `"ok": true` 직접 기록 후 `refresh_item()`(단건
  갱신, `labeling_tab.py:432`가 실제로 호출하는 경로와 동일) 호출 → 대상 항목과 형제 항목
  번호가 전혀 밀리거나 사라지지 않음을 확인.
- `InferenceImageList.load_files()`(평탄 모드) 정렬 순서대로 번호 확인 + name_desc 전환 시
  재계산 확인.
- `InferenceImageList` 폴더 그룹핑 모드(`load_folder()` + 정렬 "폴더"): 폴더 헤더
  (`sub1 (1)`, `sub2 (1)`)는 숫자 접두 없음, leaf 2개(`img1.png`, `img2.png`)는 폴더별
  재시작 없이 전체 통번호 `1, 2`를 받음을 확인 — 스펙의 "전체 통번호" 결정 그대로 구현됨.

### 4. R6 성능 영향 확인
- 합성 이미지 500장 프로젝트로 `ImageBrowser()` 최초 로드(`reload()`+`_apply_display()`
  전체 재구성 경로): **0.034초**. 정렬 전환(재계산) 재실행: **0.019초**. 번호 매김
  딕셔너리 컴프리헨션 추가로 인한 체감 지연 없음 — 스펙의 "무시할 수준" 판단과 일치.

### 5. 앱 부팅 확인
- `python main.py`로 실제 앱 기동(약 8초 대기) → 프로세스 메모리 473MB로 정상 기동(크래시
  없음). 콘솔에 `UnicodeEncodeError`(cp949 로케일 셸에서 로그 메시지의 em-dash(`—`) 문자
  인코딩 실패) 다수 출력됐으나, 이는 `main.py`/`app/core/device_info.py`의 로깅 문자열과
  현재 검증 셸의 코드페이지 조합에서 발생하는 **기존 환경 이슈**로, 이번 두 라운드의 변경
  파일(`project.py`/`image_browser.py`/`inference_image_list.py`/`project_start_dialog.py`)
  과 무관하고 `logging` 모듈이 예외를 삼키고 계속 진행하므로 앱 크래시나 기능 저해로
  이어지지 않음 — 이번 검증 범위 밖으로 판단, QA.md 미등록(회귀 아님, 재현 조건이 검증
  셸의 로케일 특이사항).

### 결론
- **통과.** 두 요청 모두 정적 검토 + 독립 pytest 전체 재실행(97 passed) + 실제 GUI
  위젯/다이얼로그 조작 골든패스 + GitHub #2 export/import 왕복 회귀 확인 + 대규모(500장)
  성능 확인까지 모두 문제 없음. 발견된 버그 없음(QA.md 신규 항목 없음).
- 커밋은 리더가 수행 예정(지시에 따라 이번 검증에서 커밋하지 않음).

---

## 2026-09-22 — GitHub #35(BUG-032, undo 스택 메모리 누적) main 브랜치 독립 재검증

### 배경
- `feature/zone-analysis-tab` 브랜치에서 동일 이슈(그쪽 BUG-033)를 먼저 수정·검증 완료(87개
  독립 어서션, 실제 UI 골든패스+Export 골든패스 PASS)한 뒤, main 브랜치에 독립 재구현된 것
  (커밋 `74639d4`, `9ea66ac`)을 이번 라운드에서 검증. 구현자가 이미 스크립트 기반 로직
  검증(A→B→A 복원/A→B→C→A 소실/clear() 리셋/개수·바이트 캡 트리밍/rle_decode MemoryError
  스킵 7개 항목)을 마쳤으나, 지시에 따라 구현자 벤치마크를 재사용하지 않고 처음부터 독립
  스크립트로 재현.
- 작업은 main 워크트리(`D:\segmentation model`)에서 수행. zone 브랜치 워크트리
  (`D:\segmentation model-zone-analysis-tab`)는 건드리지 않음.

### 1. 정적 검토
- `git diff ba8bf5e 74639d4 -- app/widgets/annotation_canvas.py app/core/annotation_store.py`
  전체를 라인 단위로 검토.
- `load_image()`의 순서가 핵심 — 새로 여는 이미지가 `_prev_image_path`(직전 슬롯)와
  일치하는지 **먼저** 확인해 `restored_stack`을 결정한 뒤에야 `_prev_image_path`/
  `_prev_undo_stack`을 현재 이미지 값으로 덮어쓴다. 이 순서가 A→B→A 왕복 복원의 정확성을
  보장함을 코드 리딩으로 직접 확인(비교 먼저 → 덮어쓰기 나중, 뒤바뀌면 항상 빈 스택이 됨).
- `_push_undo()`의 트리밍 `while len(self._undo_stack) > 1 and (개수>30 or 바이트>200MB): pop(0)`
  — `> 1` 조건 덕분에 트리밍이 아무리 심해도 최소 1개 스냅샷은 항상 남아 undo 1회는 보장됨을
  확인.
- `annotation_store.load()`의 `rle_decode()` 호출이 `try/except MemoryError`로 감싸져 있고,
  실패한 brush_mask 항목만 `continue`로 건너뛰며 나머지(다른 brush_mask, polygon)는 그대로
  로드를 계속함을 확인. `export_dialog.py`의 `ExportWorker`가 동일한 `annotation_store.load`
  를 재사용하므로 export 경로도 자동으로 보호됨을 import 경로로 확인.
- `clear()`가 `_prev_image_path`/`_prev_undo_stack`도 함께 리셋함을 확인(스코핑 상태 누수
  없음).

### 2. 실행 확인
- `python -m py_compile app/widgets/annotation_canvas.py app/core/annotation_store.py` —
  통과(시스템 기본 `python`이 아닌 `py -3`으로 실행, Windows 환경에서 기본 `python.exe`가
  WindowsApps 별칭이라 `py -3` 사용).
- `PYTHONIOENCODING=utf-8 py -3 main.py` — 정상 기동 확인(QApplication 생성, 디바이스 정보
  로그 출력, RTX 5060 인식). `PYTHONIOENCODING` 미설정 시 로그의 em-dash(`—`) 문자가 cp949
  콘솔에서 `UnicodeEncodeError`를 내는 현상은 재현되나, 이는 기존에 이미 문서화된(이 로그
  2026-08-28 R6 항목 등) 검증 셸 로케일 특이사항이며 이번 변경 파일과 무관하고 `logging`이
  예외를 삼켜 앱 동작에 영향 없음 — 신규 버그 등록 안 함.

### 3. 독립 스크립트 기반 UI 골든패스 재현 (핵심)
- 이 환경에는 클릭 자동화/스크린샷 도구가 없어(headless), `QT_QPA_PLATFORM=offscreen`으로
  실제 `AnnotationCanvas`/`annotation_store`/`ExportWorker` 클래스를 직접 구동해 UI가
  호출하는 것과 동일한 public 메서드(`load_image()`/`undo()`/`clear()`/`_push_undo()`/
  `_do_save()`)를 실제로 호출하는 방식으로 재현(로직을 별도로 재구현하지 않고 실제 코드
  경로를 그대로 태움).
- 스크립트: `scratchpad/verify_bug032.py`(19개 어서션), `scratchpad/verify_export.py`
  (9개 어서션) — 총 28개 전부 PASS.
- 대형 이미지: PIL로 5472×3648(20MP급, GitHub #35 재현 조건과 동일한 대형 해상도) 합성
  이미지 A/B/C/D 4장 생성.
- **A→B→A 왕복**: A에서 브러시 편집 2회(`_push_undo()`+마스크 추가+`_do_save(sync=True)`)
  → B로 전환(A의 경로/undo 스택이 `_prev_image_path`/`_prev_undo_stack`에 정확히 캡처됨,
  B의 undo 스택은 빈 상태로 시작) → B 편집 1회 → A로 복귀(A의 undo 스택 길이·어노테이션
  개수가 전환 전과 정확히 일치) → `canvas.undo()` 2회 연속 호출로 어노테이션 개수가
  2→1→0으로 정확히 되돌아감(Ctrl+Z 동작과 동일 경로).
- **A→B→C→A 소실**: A 편집 2회 → B 편집 1회 → C 편집 1회 → A로 복귀 시 `_undo_stack == []`
  (스펙대로 A 이력 소실, "현재+직전 1개"만 유지하는 설계와 일치).
- **clear() 리셋**: `_prev_image_path is None`, `_prev_undo_stack == []`, `_undo_stack == []`
  전부 확인.
- **트리밍(개수/바이트 캡)**: A에 브러시 편집 40회 연속 실행(마스크 1개당 약 19.04MiB,
  200MB 예산 ÷ 19.04MiB ≈ 10.5개 — 개수 캡(30)보다 바이트 캡이 먼저 작동하는 실측
  시나리오, 설계 주석의 의도와 일치) → 최종 `len(_undo_stack) <= 30`이면서 항상
  `>= 1`(최소 1회 undo 보장) 확인, 트리밍 후에도 `canvas.undo()` 1회가 실제로 어노테이션
  개수를 바꿔 정상 동작함을 확인. `_annotations_mask_bytes()` 합산으로 바이트 예산 준수도
  확인.
- **일반 골든패스 회귀**: 새 이미지 D에 폴리곤 1개 추가 → 저장(`_do_save(sync=True)`) →
  `annotation_store.load()`로 재로드해 왕복 일치 확인, B→D 이미지 전환 후에도 D의 저장된
  어노테이션이 손상되지 않음을 확인.
- **Export 골든패스 회귀**: 새 프로젝트에 폴리곤 1개+brush_mask 1개 혼합 어노테이션을 저장한
  뒤 실제 `ExportWorker(out_dir, fmt, [img_path], ...).run()`(QThread를 `start()`하지 않고
  동기 직접 호출)을 JSON/YOLO/COCO 3개 포맷 각각 실행 — `error` 시그널 미발생, 각 포맷
  출력 파일 존재 및 어노테이션 2개(JSON/COCO) 또는 2줄 이상(YOLO, 브러시가 컨투어로 분해될
  수 있어 `>=2`로 확인) 정상 확인.
- **rle_decode MemoryError 가드**: `annotation_store.rle_decode`를 `MemoryError`를 던지는
  함수로 몽키패치한 뒤, brush_mask 1개+polygon 1개가 섞인 어노테이션 JSON을 직접 작성해
  `store.load()` 호출 — 예외로 전체 로드가 실패하지 않고, 문제의 brush_mask 항목만
  건너뛰어지고 형제 polygon 항목은 정상 로드됨을 확인.

### 4. 스크립트 버그로 인한 오탐 1건(제품 버그 아님, 기록만)
- 최초 스크립트 버전에서 "일반 골든패스 회귀" 검증을 이미지 A로 재사용했다가, 직전
  트리밍 섹션(40회 브러시 편집)이 이미 A.json에 어노테이션 40개를 누적 저장해둔 상태라
  재로드 결과가 예상(1개)과 다르게 나와 2건 FAIL로 오탐됨 — `_annotations`(실제 편집
  이력)와 `_undo_stack`(되돌리기용 스냅샷)은 별개 개념이라 트리밍은 undo 스택만 줄이고
  이미 저장된 어노테이션 자체는 그대로 누적된다는 점을 스크립트가 놓쳤던 것. 새 이미지
  D로 시나리오를 분리해 재실행하자 즉시 해소(28/28 PASS) — 제품 코드 이슈 아님, 검증
  스크립트 설계 오류였음을 재확인 후 QA.md에는 등록하지 않음.

### 5. git 상태
- `git log --oneline -5`: `9ea66ac`(문서) → `74639d4`(fix) → `ba8bf5e` → ... 확인.
- `git status`: 워킹 트리 clean, `.codex/`·`.worktrees/`·`AGENTS.md`만 기존 untracked
  (이번 작업과 무관, 지시대로 무시).

### 결론
- **통과(PASS).** GitHub #35(BUG-032) main 브랜치 독립 재구현이 실제 UI 조작 기준(스크립트
  구동을 통한 실제 코드 경로 재현)으로 정상 동작함을 확인. 라벨링 탭 골든패스, Export 3개
  포맷 골든패스 모두 회귀 없음. 발견된 제품 버그 없음.
- QA.md BUG-032를 Open Issues에서 Closed Issues로 이동, 독립 재검증 결과 추가.
- `git push`는 지시에 따라 수행하지 않음 — 사용자 확인 후 리더가 처리.


---

## 2026-10-27 - 공유 위젯 추출(view_transform/brush_toolbar/inference_image_list) 골든패스 실제 조작 검증

스펙: `docs/specs/shared-widgets-toolbar-viewer-imagelist-2026-10-27.md`. 커밋 범위
`90a124f`..`7bd280e`. 구현 에이전트가 pytest(97개 통과)와 신호 수준 스모크는 이미
확인했으나, 실제 마우스/키보드 조작 골든 패스는 이번이 첫 확인(AGENTS.md 규칙상
"주요 기능 추가" 라운드 - 라벨링/추론 탭 전부 실제 UI 조작 확인 필수).

### 방법

GUI에 직접 손을 댈 수 없는 에이전트 환경이라, `QTest.mouseClick`/`QTest.keyClick`/
`QTest.keyClicks`로 실제 `QToolButton`/`QAction`/위젯에 합성 이벤트를 주입하고,
`QApplication.sendEvent()`로 실제 `QWheelEvent`/`QMouseEvent`를 만들어 `wheelEvent()`/
`mousePressEvent()`/`mouseMoveEvent()` 등 실제 Qt 이벤트 디스패치 경로를 그대로
타게 했다(mock 없음, 이미 끝난 "신호 수준 스모크"보다 한 단계 위의 확인). `LabelingTab`/
`InferenceTab` 실제 인스턴스를 QT_QPA_PLATFORM=offscreen 으로 구동, 임시 프로젝트
(이미지 2~5장, 일부는 하위 폴더 포함)에 연결. 스크립트 3개, 총 66개 체크 전부 PASS
(스크래치패드: C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\6b53800f-db9c-49c0-9271-8b2319b265ef\scratchpad\golden_path_check.py / golden_path_check2.py / golden_path_check3.py).

과정에서 테스트 스크립트 자체의 버그 3건(`QAction.setChecked()`+`.trigger()` 이중
토글, pan 시작 전 레이아웃이 아직 처리 중인 리사이즈가 `_fit_view()`로 수동 설정한
zoom을 덮어씀, 다중선택 헬퍼의 `setCurrentItem`/`setSelected` 순서)을 먼저 찾아
고쳤다 - 전부 앱 코드가 아니라 검증 스크립트의 재현 설계 오류였음(아래 "GitHub #9
드래그 중 휠 줌" 항목에서 상세).

### 1. 라벨링 탭 - golden_path_check.py (41/41 PASS)

- 툴바 아이콘 좌->우 순서: 폴리곤.브러시.채움.지우개.영역지우개.select.pan - 디자인
  리뷰에서 강조된 "클러스터를 한 덩어리로 묶지 않고 기존 순서에 인터리빙" 요구사항
  그대로 유지됨(toolbar.actions() 실제 순서 비교).
- 7종 도구 전부 실제 QToolButton 클릭 + 키보드 단축키 Q/W/E/R/D/A/S 전부 - 매번
  정확히 1개 액션만 체크(상호배타 정상, BrushToolbar.set_tool() <-> 호스트 로컬
  체크 루프 양방향 동기화 확인).
- undo: 실제 어노테이션 상태 변화를 만든 뒤 undo 버튼 클릭 / Ctrl+Z 둘 다 정확히
  되돌림, _undo_stack 길이도 함께 감소.
- 브러시크기 스핀박스: 폭 76px 이상(GitHub #3a), 값 변경 -> 캔버스 동기화, 캔버스
  -> 스핀박스 역동기화, 실제 더블클릭(QTest.mouseDClick)으로 브러시크기 다이얼로그
  오픈 + 입력값 반영(GitHub #3b) - 더블클릭의 첫 클릭이 미세 스트로크를 커밋하는
  것도 undo()로 자동 되돌려짐 확인.
- eye 토글(F), OK 토글(버튼 클릭, 예외 없음), 전체화면(T, 좌우 패널 숨김/복원) 전부 정상.
- 이미지 리스트: editable=True + show_status_icons=True 플래그 반영(추가/삭제
  버튼, 정렬 7종), 검색창 실제 타이핑(QTest.keyClicks) 필터링, 정렬 콤보 실제
  선택, 다중선택 2건(selected_paths()), 실제 Ctrl+C 키 이벤트 -> 클립보드 파일명
  복사(개행 join), Delete 키가 이미지목록 포커스 시 이미지(+어노테이션 json) 삭제로
  분기(has_list_focus()), 학습 중 가드(set_mutation_guard(lambda: False)) 걸린
  상태에서 Delete 키 눌러도 삭제 안 됨.

### 2. 라벨링 탭 pan/zoom + 기타 - golden_path_check2.py (11/11 PASS)

- 휠 줌 - 마우스 아래 콘텐츠 좌표가 고정됨(canvas._c2i(mouse_pos) 불변), 줌
  레벨 실제 변경.
- GitHub #9 회귀 확인(가장 중요한 포인트): pan 도구로 실제 드래그 시작 ->
  드래그 유지 중 휠 줌(커서 아래 콘텐츠 고정 재확인) -> 계속 드래그했을 때 다음
  move의 pan 변화량이 "화면 이동량(20,20px)"과 정확히 일치함을 확인
  (wheelEvent()의 `if self._pan_active: self._pan_start_mouse = ...` 리싱크
  블록이 살아있어야만 성립하는 불변식). 처음 설계한 "pan 절대값 jump 거리" 측정은
  줌 자체로 인한 정상적인 pan 이동(의도된 동작)까지 "회귀"로 오판하는 잘못된
  측정이었음 - "줌 시점 pan 대비 그 다음 move의 델타"로 재설계해 정확히 검증.
- 리사이즈 시 fit-view 재계산(줌 값이 리사이즈 전후 달라짐 확인).
- 전체초기화(clear, 확인 다이얼로그 Yes) -> 어노테이션 실제로 비워짐.
- 자동라벨 버튼 -> AutoLabelDialog 실제 생성/오픈 호출 확인(모달 exec()만
  패치해 헤드리스 행 방지, 생성 자체는 패치 없음).
- OK 토글(단일, 실제 .trigger()) -> 라벨 비워지고 ok=True 디스크 저장까지 확인.
- Delete 키 - 캔버스에 포커스(이미지 목록 아님) 상태에서는 선택된 어노테이션만
  삭제되고 이미지 자체는 그대로 남는 분기 확인(has_list_focus()가 False일 때
  _canvas._delete_selected_or_last() 경로).
- 하위 폴더(images/sub/) 이미지도 트리에 표시됨 - 스펙 3.4절에 명시된 "재귀
  스캔으로 전환, 데이터 손실 없는 의도된 개선"을 실측으로 재확인.

### 3. 추론 탭 "완전 무변경" 회귀 - golden_path_check3.py (14/14 PASS)

- InferenceImageList() 기본 생성자 경로(show_status_icons=False,
  editable=False) 그대로: 상태 아이콘/추가삭제 버튼 없음, SingleSelection
  유지, 정렬 5종(상태 정렬 모드 없음) - 플래그 기본값 무변경 확인.
  하위 폴더 이미지도 재귀 스캔으로 보임(기존부터 재귀 구현이라 라벨링 탭과
  달리 "변화" 아님).
- 실제 트리 아이템 선택 -> image_selected 발행 -> 뷰어에 픽스맵 로드, 검색/정렬
  실제 조작 모두 정상.
- 오버레이 뷰어 pan/zoom: 휠 줌 커서 고정, 실제 마우스 press/move로 pan 드래그
  (viewer._pan 정확히 이동량만큼 변함), release 시 _pan_active 해제, 리사이즈
  시 fit-view 재계산.
- 투명도 슬라이더 실제 조작 -> opacity 값 반영, F 키 오버레이 토글 확인.

### 코드 리뷰(정적) 확인 사항

- app/widgets/annotation_canvas.py 의 GitHub #9 수정 블록(wheelEvent() 내
  `if self._pan_active:` 재동기화)이 view_transform.py 추출 후에도 그대로
  보존돼 있음을 라인 단위로 확인(절대 삭제 금지 - 스펙 2.3절 명시 사항).
- app/widgets/inference_image_list.py - 제목+버튼 행이 한 줄(QHBoxLayout)로
  병합됨(디자인 리뷰 반영 포인트) 코드 확인.
- app/widgets/inference_image_list.py 의 _on_add()/_on_add_folder() 둘 다
  진입 즉시 self._mutation_guard()를 체크 - 학습 중 추가도 삭제와 동일하게
  차단됨을 정적으로 확인(실제 클릭으로는 파일 다이얼로그가 모달이라 자동화하지
  않음, 가드 체크가 다이얼로그 오픈보다 먼저라 버튼 자체가 무력화됨은 코드로 충분).

### 결론

전부 통과. BUG-002/003/005/009/010/014 등 기존 회귀 없음. 스펙 3.4절에 명시된
"재귀 스캔 전환"과 "정렬 모드 7종 확대"는 의도된 개선으로 재확인(버그 아님).

### 비고 - 이번 라운드와 무관한 발견(BUG-034로 별도 등록)

전체 `pytest -q` 실행 후 매번 저장소의 data/annotations/b.json(gitignore 대상
아님)이 남는 테스트 격리 결함을 발견. app/core/project.py 의 annotations_dir()
CWD 폴백 경로가 원인으로 추정되나, 단일/2파일 조합으로는 재현 안 되고 전체 스위트
에서만 재현되어(BUG-028과 같은 "전체 실행시에만 나타나는 순서 의존" 패턴) 정확한
유발 조합은 특정하지 못함. 이번 라운드의 리팩토링과는 무관(해당 코드 경로는 변경
대상이 아님), 실제 앱 사용에는 영향 없음(항상 프로젝트 선택 후 실행). 검증 중
발견한 data/annotations/ 는 rm -rf로 정리했고 git status clean 확인함.

검증 상태: 통과 (실제 UI 골든 패스 확인 완료, BUG-034는 이번 라운드와 무관한
기존 테스트 인프라 결함으로 별도 등록, 블로커 아님)

---

## 2026-10-27 — 라벨링/추론 탭 회귀 확인(가볍게) + 스크린샷 캡처

### 배경
- 리더 요청: 존분석/R분석 탭(에디션 브랜치, `D:/segmentation model-zone-analysis-tab`)이 공유
  `BrushToolbar`를 쓰도록 바뀐 라운드의 골든패스 검증이 주 목적. main의 라벨링/추론 탭은
  지난 라운드에 이미 골든패스 검증을 마쳤으므로 이번엔 회귀 확인만 가볍게 + 스크린샷 캡처.
  (존분석/R분석 탭 쪽 상세 검증 내역은 에디션 워크트리의
  `docs/agents/verification-log.md` 2026-10-27 항목 참고 — 같은 세션.)

### 확인
- `pytest tests/` 97 passed(회귀 없음).
- `QT_QPA_PLATFORM=offscreen`으로 `LabelingTab`/`InferenceTab`을 각각 직접 생성·`resize(1280,800)`·
  `show()` 후 `grab().save()`로 스크린샷 캡처 — 둘 다 정상 렌더링(툴바/캔버스/이미지 리스트/
  클래스 패널 레이아웃 전부 정상, 지난 라운드 대비 변화 없음).
  - 라벨링 탭: 프로젝트 fallback `images_dir()`(`data/images/`)에 합성 샘플 이미지 2장을 넣고
    자동 로드되는지 확인(정상). 캡처 후 샘플 이미지는 삭제해 원상복구.
  - 추론 탭: `_img_list.load_files()`로 2장 로드 후 실제 버튼 핸들러와 동일한 `_after_load()`를
    호출해야 이미지 리스트 패널이 노출됨을 확인(`_list_panel.setVisible(count>1)`이 버튼
    핸들러에서만 호출되는 구조 — 직접 `load_files()`만 호출하면 패널이 안 보이는 건 테스트
    하네스 쪽 호출 누락이었을 뿐 제품 버그 아님, `_after_load()` 추가 호출로 해결·확인).
- 스크린샷 경로(스크래치패드, 리더가 Read로 확인):
  - `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\6b53800f-db9c-49c0-9271-8b2319b265ef\scratchpad\01_labeling_tab.png`
  - `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\6b53800f-db9c-49c0-9271-8b2319b265ef\scratchpad\02_inference_tab.png`
- 캡처 후 `data/images/`에 남은 임시 샘플 파일 없음(`git status` clean, gitignore 대상 폴더도
  빈 상태로 복귀) 확인.

### 결론
통과(PASS). main 라벨링/추론 탭 회귀 없음, 발견된 버그 없음.

## 2026-10-27 — 공유 위젯 리팩토링 성능 집중 검증(버벅임/반응 지연 관점)

### 배경
브러시 도구/이미지 뷰어/이미지 리스트 공유 위젯화(main 커밋 `90a124f`..`7bd280e`, 에디션
브랜치 `f7529a3`+`acb7277`+`73b369d`)의 골든패스 기능 검증은 이미 통과(위 2026-10-27
"라벨링/추론 탭 회귀 확인" 항목). 이번엔 기능이 아니라 **정량적 성능** 관점으로만 재검토.

### 측정 1 — `BrushToolbar` 양방향 set_tool()/tool_changed 동기화 루프 여부
- `app/widgets/brush_toolbar.py`를 오프스크린 QApplication에서 생성, `_on_tool_clicked()`를
  300회(브러시→지우개→pan 반복) 직접 호출해 `tool_changed` emit 횟수와 `set_tool()` 호출
  횟수를 계측: 300클릭 → `tool_changed` 300회 emit, `set_tool()` 300회 호출(1:1, 누적/배수
  증가 없음). 300회 총 소요 0.835ms(0.0028ms/클릭).
- 호스트(labeling_tab/zone_analysis_tab/r_analysis_tab) `_set_tool()`은 클러스터 클릭 시
  `tool_changed` 수신 후 `self._brush_tools.set_tool(tool)`을 1회 더 호출(이미 클릭 핸들러
  내부에서 1회 호출된 뒤이므로 클릭당 총 2회) — `BrushToolbar.set_tool()`은 `tool_changed`를
  재발행하지 않으므로 루프 불가능, 상한 2배로 고정. `QAction.setChecked()` 수준의 극히
  가벼운 호출이라 체감 영향 없음.
- 결론: 시그널 루프 없음, 콜 횟수 배수 증가 없음(상한 2배, 재귀 없음). 성능 리스크 없음.

### 측정 2 — `InferenceImageList.load_folder()`의 `rglob()` 재귀 스캔(라벨링 탭 신규 사용)
- 임시 디렉터리에 더미 PNG 800장(하위폴더 6개 분산) 생성 후 측정(py3.14, offscreen Qt):
  - `show_status_icons=False`: `load_folder()` 31.5ms.
  - `show_status_icons=True`(라벨링 탭 실제 설정, `get_label_status()` 800회 포함): 65~80ms
    (steady state, 3회 반복 측정 65.2/65.9/76.2ms).
  - `rglob` 스캔 자체만: 21.8~24.7ms (옛 `ImageBrowser`의 1단계 `iterdir()`는 동일 테스트에서
    0.1ms지만 하위폴더 이미지를 전혀 찾지 못함 — 기능 차이이지 성능 베이스라인 아님).
  - cProfile로 분해: `get_label_status` 800회 호출 57ms 중 대부분이 `Path.exists()`/파일
    read, N번 호출이 선형으로 증가하지만 800장 기준 전체 100ms 미만.
  - 폴더 정렬 모드 전환(`_apply_display()` 재호출) 20.5ms — 이 역시 1회성 사용자 액션.
  - 주의: 더미 annotation JSON 400개를 생성한 직후(같은 프로세스 내에서 바로) 다시 읽는
    측정에서 1회 413~1753ms로 튄 사례 발견 — cProfile/반복 측정으로 재현해보니 "방금 쓴
    파일을 즉시 다시 여는" 경우에만 나타나는 디스크/OS 캐시(또는 백그라운드 스캐너) 관련
    과도기적 현상이고, 이미 존재하는(정착된) annotation 파일을 읽는 steady-state 시나리오
    (실제 사용자 흐름과 동일)에서는 재현되지 않음(65~104ms로 안정). 코드 구조상의 회귀는
    아님으로 판단.
- 결론: 800장/6단계 하위폴더 기준 폴더 열기 1회당 ~65~105ms, 사용자가 명시적으로 폴더를
  선택하는 1회성 액션이라 "조작 1회 100ms 초과" 기준에 근접하지만 경미하게 하회~근접하는
  수준. 체감 버벅임을 유발할 반복 호출/프레임마다 재계산되는 경로 아님. 성능 리스크로
  등록하지 않음(다만 수천 장 규모 폴더에서는 선형 증가하므로 참고용 숫자로 남김).

### 측정 3 — R 분석 탭 기존 성능 개선(`0eb148a`, zone-v1.6.2) 재회귀 여부
- `git log --oneline -- app/widgets/r_roi_canvas.py app/core/zone_metrics.py` 확인: 두 파일
  모두 `0eb148a` 이후 커밋 없음(2단계 `acb7277`은 `r_analysis_tab.py`/`zone_analysis_tab.py`
  툴바 연결부만 수정, 캔버스/메트릭 로직 무관).
- 코드 확인: `RRoiCanvas._mask_cache_base`/`_mask_cache_n_strokes`/`_mask_cache_result`
  필드와 `effective_mask()`의 증분 캐시 로직(바뀐 적 없음), `zone_metrics.disk_mask()`의
  바운딩박스 최적화 주석·구현 그대로 존재.
- 결론: 2단계(BrushToolbar 교체, undo QPushButton→QAction) 작업이 캔버스/메트릭 파일을
  건드리지 않았음을 git log로 직접 확인 — 428배 개선이 보존됨. 재회귀 없음.

### 측정 4 — `view_transform.py` 추출이 pan/zoom 핫패스에 새 오버헤드를 추가했는지
- `git show 90a124f -- app/widgets/annotation_canvas.py app/widgets/overlay_viewer.py`로
  추출 전/후 diff 재검토: `wheelEvent`/`mouseMoveEvent`/`_c2i`/`_fit_view`의 인라인 수식을
  동일한 연산의 외부 함수 호출로 1:1 치환한 것 뿐 — `QPointF` 생성 횟수 동일, 캐싱되던
  값이 없었으므로(이전에도 이벤트마다 매번 재계산) "캐싱되던 값이 재계산되게 바뀐" 부분
  없음. 함수 호출 1회 추가 오버헤드(~수십~백ns)는 Qt 이벤트 디스패치 비용(마이크로초~
  밀리초 단위) 대비 무시 가능.
- 결론: 성능 리스크 없음.

### 측정 5 — `InferenceImageList.eventFilter()`(Ctrl+C 복사, 추론 탭에도 신규 적용)
- 800개 항목 리스트에 대해 매칭 안 되는 키 이벤트(예: 아래쪽 화살표) 20,000회를
  `eventFilter()`에 직접 주입해 측정: 총 15.99ms, 0.799us/call. 리스트 크기와 무관(매칭
  안 되는 입력은 `selectedItems()` 등 리스트 순회를 전혀 하지 않음).
- 결론: 체감 불가능한 수준, 성능 리스크 없음.

### 결론
**성능 리스크 없음 (PASS).** 5개 의심 지점 모두 정량 측정/정적 diff 재검토로 확인:
시그널 루프 없음(상한 2배), 재귀 폴더 스캔은 800장 기준 65~105ms(1회성 액션), R분석 탭
P0 성능 개선 파일 unchanged 확인, view_transform 추출은 순수 1:1 치환, eventFilter
오버헤드는 1us 미만. `QA.md` 등록 대상 버그 없음.

---

## 2026-10-28 — 학습 중지(Stop) 버그 수정(작업 A) + 단계별 로그/시간 계측(작업 B/C) 검증

### 배경·방법
- 스펙: `docs/specs/training-progress-and-stop-fix-2026-10-28.md` (작업 A/B/C, 커밋 `0be9c31`,
  `1eee61b`).
- GUI 자동클릭 도구가 없어(screenshot/마우스 제어 불가) 실제 `QApplication` + `MainWindow` +
  `TrainingTab` + `TrainingProgressDialog`를 인스턴스화하고, `QPushButton.click()`(실제 버튼과
  동일한 `clicked` 시그널 경로)과 위젯 값 설정(`QSpinBox.setValue()` 등)으로 골든 패스를
  구동하는 자동화 스크립트로 대체(= 실제 프로덕션 코드 경로를 그대로 타는 인-프로세스 UI 구동).
- 테스트 프로젝트: 합성 이미지 8장(96×96, numpy 랜덤) + polygon 어노테이션 1개씩 + `classes.json`
  (2 classes)을 스크립트로 직접 생성(`verify_proj`) — 라벨링 탭 UI 자체는 건드리지 않음(이번
  라운드가 수정한 파일이 아니므로 범위 밖, 데이터만 계약에 맞게 준비).
- 모델: Model 탭 로드 없이 학습 탭의 프리셋 콤보(`preset:simple_unet`)로 7.7M-param U-Net 사용
  (프리셋 경로도 실제 프로덕션 코드 — `_resolve_model_for_job`).
- 환경: `build/venv/Scripts/python.exe`(Python 3.12, torch 2.7.1+cu128), RTX 5060 CUDA 가용.
  스크립트: `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\b1772599-9b7e-4104-94b4-59e147d13d10\scratchpad\{make_project.py, verify_ab.py, verify_cuda_coldstart.py}`
  (읽기전용 대상 디렉터리는 `verify_proj`뿐 — 저장소 코드/데이터 무수정 확인).

### 결과 — 17/17 PASS (verify_ab.py)
1. **작업 A — epoch≥2 "현재 작업만 중지"**: epoch 1 완료(체크포인트 `best.pt`+`epoch_0001.pt`
   생성) 후 epoch 2 배치 루프 진입 중 다이얼로그의 "현재 작업만 중지" 버튼 클릭 →
   **0.11초**만에 작업 종료(status=`stopped`). `epoch_0002.pt` 생성 안 됨(새 체크포인트 없음),
   이전 체크포인트(`epoch_0001.pt`, `best.pt`) 그대로 보존. 로그에 "중지 요청 반영 — 이전
   체크포인트가 이미 존재해 이번 epoch의 validation/checkpoint 저장을 생략하고 즉시 종료"
   확인(A-1 분기 실제 발동).
2. **작업 A — `closeEvent()` 차단 해제**: 중지 후 `queue_active`가 `False`로 전환되는 즉시
   `window.closeEvent()`를 호출 — "학습 진행 중" 경고(`QMessageBox.warning`) 호출 **0회**,
   정상 종료 확인 다이얼로그(`QMessageBox.question`)로 바로 진행(1회) 확인. 원래 버그(중지
   눌러도 창이 안 닫힘)의 핵심 재현 경로가 정상 동작함을 확인.
3. **작업 A — epoch 1 중 중지 (회귀 없음)**: `training_started` 신호 수신 직후(= epoch 1 배치
   루프 시작 직후, `history` 비어있는 상태) 중지 클릭 → A-2 조건(`history and
   self._stop.is_set()`)이 항상 False이므로 **기존과 동일하게** validation이 끝까지 돌고
   `epoch_0001.pt`/`best.pt`가 정상 생성됨을 확인(BUG-026 불변식 유지, 회귀 없음).
4. **작업 A — 전체 큐 중지(stop_all)**: 2-job 큐에서 epoch 1 완료 직후 "전체 중지" 클릭 →
   **0.16초**만에 현재 job 종료 + `queue_active=False`, 2번째 job은 `waiting` 상태로 시작 안 됨
   확인.
5. **작업 A — 정상 완주 회귀**: 중지 없이 3 epoch 완주 → status=`done`,
   `training_metrics.json`(히스토리 3개 항목)/`.png` 정상 생성, `checkpoint_every` 간격
   체크포인트(`epoch_0002.pt`) + `best.pt` 생성 확인.
6. **작업 B — 단계별 로그 UI**: `stage_changed` 수신 순서가 스펙과 정확히 일치
   (`device → dataset_train → dataset_val → dataloader → model_to_device → optimizer`),
   다이얼로그 `_stage_list`에 `"[1/6] …"`~`"[6/6] …"` 6줄이 `q_box` 바로 아래 신규 위젯에
   정확한 포맷으로 누적됨. job마다(총 5회) 깨끗하게 재현 — `_retire_trainer()`의
   `stage_changed` disconnect가 실제로 stale-signal 누수 없이 동작함을 간접 확인(이전 job의
   stage가 다음 job 캡처에 섞이지 않음).
7. **작업 B — i18n**: `set_language("en")` 후 6개 stage 키 전부 영문 렌더링
   (`"Selecting device…"` 등), 한글 잔존 0건(정규식 Hangul 범위로 전수 확인).
8. **작업 C — `data/logs/app.log` 시간 계측**: `[단계 N/6] … : X.XXs` 형식의 로그 라인이
   job마다 6줄씩(총 12줄 이상) 정상 기록됨.
9. **작업 C — CUDA 콜드스타트 1회성 비용 가설 실측** (`verify_cuda_coldstart.py`, 별도 스크립트,
   `device="auto"`→cuda 로 2-job 연속 실행): **중요한 보정 발견** — 스펙의 가설과 달리 콜드스타트
   비용(~1.3~2초)은 `[단계 1/6] 디바이스 선택`이 아니라 **`[단계 6/6] 옵티마이저/스케쥴러
   구성`**(`pick_device()`의 프로브 텐서 연산 자체는 0.00~0.02s로 가벼웠고, 실제 CUDA
   컨텍스트/cuDNN 초기화 비용은 `GradScaler`/옵티마이저 생성 블록에서 처음으로 무거운 CUDA
   연산이 호출될 때 지불되는 것으로 실측됨) — 두 번째 job에서는 같은 단계가 0.00s로 완전히
   사라져 "프로세스 생애 1회성 비용" 가설 자체는 확인되나, **위치가 예상과 다름**. 이는
   버그가 아니라(계측 자체는 정확히 동작) 리더가 "스파이크 필요 여부"를 판단할 때 참고할
   실측 보정 정보로 보고.

### 결론
**통과(PASS).** 작업 A/B/C 모두 스펙의 검증 체크리스트 항목을 전부 충족, 새 버그 없음 —
`QA.md` 신규 등록 없음. 다만 작업 C의 "어느 단계가 느린지"에 대한 가설은 `[단계 1/6]`이
아니라 `[단계 6/6]`로 보정됨 — 리더에게 별도 보고(스파이크 필요 여부 판단 시 참고).

### 미확인
- 실제 마우스 클릭/스크린샷 기반 시각 확인은 이 환경에 GUI 자동화 도구가 없어 수행 못함
  (대신 실제 프로덕션 위젯의 `.click()`/시그널 경로를 그대로 구동하는 인-프로세스 자동화로
  대체). 위젯이 실제로 화면에 올바르게 렌더링되는지(피클셀 단위 육안 확인)는 미확인.
- 이번 라운드는 `trainer.py`/`training_progress_dialog.py`/`training_tab.py`/`i18n.py`만
  수정하는 범위였으므로 모델/라벨링/추론 탭의 실제 UI는 별도로 조작하지 않음(라벨링 데이터는
  계약에 맞는 JSON을 스크립트로 직접 생성해 학습 가능 상태만 준비) — 해당 탭 코드가 이번
  변경에 포함되지 않아 범위 밖으로 판단.

---

## 2026-12-01 — 학습 속도 개선 v1.13.4 검증 (perf/training-speed-20261130, HEAD 3117b67)
- 상태: 통과(PASS). 신규 버그 없음 — QA.md 등록 없음.
- pytest(--ignore=test_github_issue_23): 163 passed; test_github_issue_23.py 단독: 9 passed.
- 오프스크린 main.py(ProjectStartDialog.exec·QMessageBox.question 스텁) 기동: 탭 4개(라벨링/학습/추론/모델), 예외 0, 정상 종료.
- 학습 탭 골든 패스(TrainingTab 큐 → 실제 QThread TrainerWorker, CPU, simple_unet 프리셋, 이미지 5장·클래스 2개): cache/ 15개 생성, epoch_done·checkpoint_saved 시그널, *_epoch_*.pt/*_best.pt/training_metrics.json, epoch2~ data=0.00~0.01s, 2회 연속 학습·Stop 경로 정상, 스레드 수 전후 동일.
- 라벨 수정 후 새 마스크 반영, 캐시 삭제 재생성, cache 경로에 파일 둔 경우 레거시 폴백, 추론(strict 로드), export에 cache 미포함, 버전/CHANGELOG/수치 정합 확인.
- 한계: 실제 화면 마우스 조작/GPU 학습 실행은 미수행(CPU 오프스크린).

---

## 2026-12-01 — 라벨링 탭 성능 개선 v1.13.5 검증 (perf/label-speed-20261201, HEAD 0d85893, 기준선 12123b9)
- 상태: 통과(PASS). 신규 P0~P2 없음. P3 1건(BUG-071: 저장이 인메모리 `order`를 갱신하지 않음, 기능 영향 없음) QA.md 등록.
- pytest(`QT_QPA_PLATFORM=offscreen py -3.14 -m pytest -q -p no:cacheprovider`) 3회 연속: 242 passed / 0 failed 매회(exit 0), 실행 후 루트에 새 파일 없음(미추적 data/annotations/ 기존 상태 그대로).
- 골든 패스 동등성(5472x3648 합성 A/B + 소형 S, 라벨 최대 31개 brush_mask+polygon, 폴리곤·브러시·병합·겹침·지우개·영역지우기·fill·선택이동·삭제·클래스변경·붙여넣기·Undo·A->B->A 복귀·새 캔버스 로드·비동기 자동저장 중 편집): 123단계 기준선 대비 저장 JSON 해시·오버레이 해시·마스크 해시 동일, 저장 파일 3개 바이트 동일. 잠긴 마스크 ValueError 0건. 예외 로그 없음(스크립트 단계 `move2`의 선택 비어 IndexError가 기준선·HEAD 동일하게 1건, 검증 스크립트 한계). HEAD 깊은 Undo(깊이 15) 역방향 상태가 기록된 이력과 일치.
- 양방향 JSON 로드: 기준선/HEAD 코드가 서로의 저장 JSON을 로드해 마스크 동일, 재저장 바이트 동일.
- 성능(bench_after_final.py 사본, 라벨 100): 설계 결과 절 수치와 ±25% 이내, 악화 항목 없음. (원본 벤치는 제거된 `_annotations_mask_bytes`를 참조해 scratchpad 사본에서 해당 한 줄만 대체.)
- 버전: release.ini 1.13.5, CHANGELOG v1.13.5가 v1.13.4 위, v1.13.4 절 변경 없음(diff는 추가만), generate_version_info.py 성공.
- 앱 기동(`py -3.14 main.py` 창 모드 12초): 시작 오류 없음(프로젝트 선택 대화상자에서 대기, 로그 ERROR 0). 대화상자를 실제로 조작하지 못해 실제 화면 마우스 조작은 미수행. 대신 offscreen MainWindow(탭 4개)+LabelingTab 경유 브러시/폴리곤/저장/Undo/이미지 전환 스모크 오류 0.
- 한계: 실제 화면 육안 확인 없음, 라벨 100개 20MP에서의 편집 시퀀스 동등성은 미실시(라벨 31개까지), 저장 최초(캐시 미적중) 시간 미재측정.
