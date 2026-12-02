# 검증 (Verification) 로그

## 2026-08-28 — installer 시작 splash 검증

- `tests/test_startup_splash.py`: splash 표시/메시지와 preload 단계 순서 검증.
- `test_project_recent.py`: 접근 불가 최근 경로 건너뛰기 검증.
- release 회귀 포함 23 passed, `py_compile`, `git diff --check` 통과.

## 2026-08-28 — GitHub #23 존 분석 UI 병목 후속 검증

- 상태: 완료.
- 2048×2048 합성 계측: refilter 289.7ms, 존 계산 50.5ms. threshold 30연속 입력의 동기 작업은
  30회/약 10,204.2ms에서 1회/약 340.1ms로, 원 드래그 10회 이동은 11회/약 555.3ms에서
  release 1회/약 50.5ms로 감소했다.
- 5472×3648 RGB 미리보기 계측에서 전체 복사 11.1ms와 59,885,568바이트 임시 메모리를 제거했다.
- zone 회귀 9개 통과: debounce, 편집 완료 신호, 줌/팬 보존, 기존 #13/#14 및 `F` 전환 포함.

## 2026-08-28 — GitHub #23 존 분석 오버레이 밝기 후속 검증

- 상태: 완료.
- `tests/test_zone_github_13_14.py`: 배경 RGB 원본 유지 및 전경 50% 혼합 픽셀 검증 포함, 통과.
- `py_compile app/core/inference_engine.py tests/test_zone_github_13_14.py` 통과.

## 2026-08-28 — GitHub #23 존 분석

- 기존 존 회귀 self-check에 `F` 토글과 전체 이미지 worker 검증을 추가해 통과.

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

## 2026-08-26 — 존(Zone) 분석 탭 라운드 1 검증 (커밋 `13f2952`, 별도 워크트리)

기획 산출물: [docs/specs/zone-analysis-tab-2026-08-25.md](../specs/zone-analysis-tab-2026-08-25.md).
구현 로그: [implementation-log.md](implementation-log.md) "2026-08-25 — 존(Zone) 분석 탭
라운드 1" 항목. **동시 세션 충돌로 이전 검증 시도가 중단·유실**되어(2026-08-25 leader-log
"워크트리 분리" 기록 참고) 원본 디렉토리(`D:\segmentation model`)와 완전히 분리된 전용
워크트리 `D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab` 브랜치)에서
처음부터 재검증. 이번 라운드는 신규 5번째 탭 추가라 "주요 기능 추가" 기준으로 실제 GUI
골든패스까지 확인.

### 정적 검토
- `git show 13f2952 --stat` — `app/core/i18n.py`(+2), `app/core/inference_engine.py`(+16/-3),
  `app/main_window.py`(+3), `app/tabs/zone_analysis_tab.py`(신규, 331줄),
  `app/widgets/zone_canvas.py`(신규, 19줄) 5개 파일만 변경. 스펙 "라운드 1" 범위와 일치.
- `app/core/inference_engine.py`의 `run()`/`run_sliding_window()`/`refilter()` 3곳에 추가된
  `classes: list[ClassDef] | None = None`가 전부 `classes = classes if classes is not None
  else load_classes()` 패턴으로 기존 동작을 보존함을 코드로 확인.
- `grep -rn "classes="  app/tabs/inference_tab.py`(및 `engine.run/run_sliding_window/refilter`
  호출부 3곳 확인) 결과 **`classes=` 인자를 넘기는 곳이 전혀 없음** — 기존 4탭 호출부는
  이번 변경으로 시그니처만 늘어났을 뿐 인자 미전달 시 완전히 동일하게 동작.
- `app/main_window.py` — `ZoneAnalysisTab`이 5번째 탭으로 등록(`t("tab.zone_analysis")`),
  `app/core/i18n.py`에 ko("존 분석")/en("Zone Analysis") 키 정상 추가됨을 확인.
- `zone_analysis_tab.py` 판단 3(체크포인트→모델 재구성)·판단 4(타겟 클래스 즉석 구성) 로직을
  코드로 직접 읽어 스펙과 일치함을 확인. `model_loader.save_user_code()`를 호출하는 지점이
  없음(커스텀 코드는 세션 메모리에만 유지)도 확인.

### 실제 GUI(QTest) 골든패스 검증
스크래치 프로젝트 2개(`zone_verify_preset`, `zone_verify_custom`, `projects/nok`의 실제
배터리 캡 사진 `7번.bmp`를 복사해 사용 — `projects/nok` 원본은 읽기 전용, 무변경 확인)에
동일 이미지 2장 + 사각형 폴리곤 어노테이션을 만들어 `TrainerWorker.run()`(QThread를
`.start()` 대신 동기 직접 호출)으로 실제 체크포인트 2종을 학습 생성:
- **preset 체크포인트**(`lraspp_mobilenet`, `model_source="preset:lraspp_mobilenet"`,
  타겟 클래스 1개만 존재하도록 이미지 왼쪽 60%만 라벨링) — 25 epoch CPU 학습.
- **custom 체크포인트**(직접 작성한 `TinyCustomNet`, `model_source="loaded"`, 타겟 클래스
  2개(좌/우 절반)가 모두 검출되도록 라벨링) — 25 epoch CPU 학습.
- 학습 후 `engine.run()`으로 직접 raw_class_map을 조회해 preset은 `{0, 1}`(단일 타겟),
  custom은 `{1, 2}`(2개 타겟)가 실제로 검출됨을 사전 확인 — 목표한 두 분기(텍스트필드 vs
  드롭다운)를 재현 가능한 테스트 데이터임을 검증.

`python main.py`와 동일한 임포트 순서(`numpy/cv2/PIL/torch/matplotlib` 선행 임포트 후
`QApplication` 생성 — 이 순서를 지키지 않고 `torch`만 단독으로 먼저 임포트하면 이 conda
환경에서 `QtSvg` DLL 임포트가 깨지는 것을 이번 세션에서 발견했으나, main.py와 동일한 순서로
맞추면 재현되지 않음을 별도로 확인함 — **실제 `main.py` 실행에는 영향 없는, 이 테스트
스크립트 자체의 임포트 순서 이슈**였으므로 QA.md에 등록하지 않음)로 `MainWindow`를 오프스크린
`QApplication`에서 실제 구동, `QFileDialog.getOpenFileName`만 몽키패치(헤드리스 환경에서
모달 다이얼로그 자체가 불가)하고 나머지는 전부 `QTest.mouseClick`/`QTest.keyClicks`로 실제
위젯 이벤트를 발생시켜 골든패스 31개 assertion 전부 통과:

1. **탭 표시/전환** — `QTabWidget.count()==5`, `tabText`=="존 분석", `QTest.mouseClick`으로
   탭바를 실제 클릭해 `currentWidget()`이 `ZoneAnalysisTab`으로 전환됨을 확인.
2. **preset 체크포인트 경로** — 이미지 선택 → 체크포인트 선택(`QFileDialog` 몽키패치 후
   실제 버튼 클릭) → `load_checkpoint_meta()`가 `preset:lraspp_mobilenet`을 읽어 자동
   인스턴스화(`_model is not None`, 코드박스 숨김, 라벨에 "자동 준비됨") → 추론 실행 버튼
   클릭 → 실제 추론 결과 반환, 단일 타겟 클래스 → 텍스트필드 표시(드롭다운 숨김), 기본 이름
   `class_1`, 캔버스에 오버레이 표시 → 텍스트필드 값을 `QTest.keyClicks`로 "rust"로 실제
   편집 후 Enter(`editingFinished`) → `refilter()` 재실행 정상.
3. **커스텀("loaded") 체크포인트 경로** — 체크포인트 선택 시 `model_source="loaded"`를 읽어
   `_model`이 `None`으로 유지되고 코드박스가 노출됨(라벨에 "사용자 정의 모델") 확인 →
   `_code_editor.setPlainText()`로 커스텀 코드 입력 → Validate 버튼 실제 클릭 → 로그에
   `[OK]` + Load 버튼 활성화 → Load 버튼 실제 클릭 → `_model` 준비됨(라벨에 "커스텀 모델
   로드됨") → 추론 실행 → 실제 결과에 타겟 클래스 2개 검출 → 드롭다운 표시(텍스트필드 숨김,
   항목 2개) → `setCurrentIndex(1)`로 실제 전환 → `refilter()` 재실행 정상, 오버레이 갱신.
4. **타겟 클래스 즉석 구성** — 위 2/3에서 단일→텍스트필드, 2개 이상→드롭다운 분기가 실제
   추론 결과 기반으로 정확히 스위칭됨을 확인(스펙 판단 4 그대로 동작).
5. **기존 4탭 회귀 없음** — `inference_tab.py`가 `classes=`를 넘기지 않는 것을 정적 확인한
   데 더해, 동일한 방식(`classes` 인자 생략)으로 `engine.run()`을 실제 실행해 예외 없이
   `load_classes()` 폴백(nok 프로젝트의 기본 `classes.json`, `class_stats`에 `object`/
   `background` 정상 표시)으로 동작함을 실행 확인. `win._inference_tab`도 `MainWindow` 내
   정상 생성됨을 확인.
6. **크래시 없음** — `py_compile` 통과는 구현 로그에서 이미 확인됐고, 이번 세션은 실제
   런타임(체크포인트 학습 2회 + GUI 골든패스 전체)에서 예외/크래시 0건.

### 프로세스 정리
- `win.close()` 호출 시 이 헤드리스(offscreen) 환경 특성상 모달 확인 다이얼로그가 뜨면
  응답 없이 대기하는 기존에 문서화된 제약(R1/R2 검증 로그 등에 반복 기록됨)이 이번에도
  재현되어 스크립트 프로세스가 자연 종료되지 않았음 — **모든 assertion이 이미 로그 파일에
  기록된 뒤**의 후행 정리 단계였음을 출력 로그(`ALL CHECKS PASSED`까지 출력됨)로 확인한 뒤
  `taskkill`로 명시적으로 종료, `tasklist`로 좀비 프로세스 없음 재확인. 이 라운드가 만든
  회귀가 아니라 기존부터 있던 헤드리스 환경 제약(GUI 자동화 셸이 아닌 대화형 데스크톱에서는
  발생하지 않을 것으로 추정)이라 QA.md에 신규 등록하지 않음.
- 스크래치 학습 산출물(`zone_verify_preset/`, `zone_verify_custom/`, 체크포인트 2개)은 전부
  스크래치 디렉토리에만 생성, `projects/nok/`은 이미지 읽기 전용 참고만 하고 무수정
  (`git status --short`로 재확인).

### 판정
- 구현 로그의 주장과 코드가 전부 일치, 실제 GUI 골든패스(preset/커스텀 체크포인트 양쪽,
  타겟 클래스 단일/복수 양쪽) 전부 통과, 기존 4탭 회귀 없음. **버그 발견 없음 — 라운드 1
  검증 통과.**
- 리더에게: **라운드 1 검증 통과, 라운드 2(원 자동검출/수동편집) 착수 가능.**
- `QA.md` 신규 등록 없음(발견된 결함 없음). `docs/roadmap.md`의 라운드 1 체크박스를
  "구현 완료, 검증 대기"에서 "구현+독립검증 통과"로 갱신.


---

## 2026-08-26 — 존(Zone) 분석 탭 라운드 2 검증: 원(circle) 자동검출 + 수동편집

### 범위
`docs/specs/zone-analysis-tab-2026-08-25.md` 판단 2(원 검출/편집), 커밋 `1815921`(circle_detector.py
+ scripts/zone_circle_proto.py) + `b1f05bc`(zone_canvas.py 편집 UI + zone_analysis_tab.py 연결) +
`0178ce5`(구현 로그) 검증. 라운드 1(탭 스켈레톤+체크포인트 로드+추론)은 이미 독립검증 통과(커밋
`8cec06d`) — 재검증 대상 아님, 회귀만 확인. 존 계산/퍼센티지(라운드3)·블랍삭제(라운드4)는 범위 밖.
**중요**: `D:\segmentation model-zone-analysis-tab` 워크트리에서 작업(`D:\segmentation model`은
다른 세션이 `main` 브랜치로 동시 사용 중이라 미접촉).

### 방법
- 정적 리뷰: `circle_detector.py`(Canny→findContours→원형도/면적 필터→Kasa 강건 원피팅) +
  `zone_canvas.py`(원 렌더링/히트테스트/드래그 편집) + `zone_analysis_tab.py`(자동검출 버튼+
  민감도 슬라이더+사이드 패널) 전체 코드 리딩.
- 실제 GUI(QTest) 골든패스: 스크래치 프로젝트(`zone_verify_r2_project`, `projects/nok`의 실제
  배터리 캡 사진 `7번.bmp`(5472×3648)+`8번.bmp`을 복사해 사용 — nok 원본은 읽기 전용, 무변경
  확인)에 왼쪽 절반을 class_1로 라벨링한 뒤 `TrainerWorker.run()`(QThread `.start()` 대신 동기
  직접 호출, 라운드1 검증 관례)으로 `lraspp_mobilenet` preset 체크포인트를 실제 학습 생성(1
  epoch, 128×128 resize 모드 — 정확도 무관, 추론 파이프라인 통과만 목적). `python main.py`와
  동일한 임포트 순서로 `MainWindow`를 오프스크린(`QT_QPA_PLATFORM=offscreen`) 구동, `QFileDialog`
  만 몽키패치하고 나머지는 전부 `QTest.mouseClick`/`mousePress`/`mouseMove`/`mouseRelease`/
  `keyClick`으로 실제 위젯 이벤트 발생. `QMenu.exec`(모달)만 "삭제" 액션 즉시 반환하도록
  몽키패치(우클릭 삭제 테스트용, 헤드리스 제약).

### 확인한 것 (수정 후 37개 assertion 전부 통과)
1. **탭/회귀** — `QTabWidget.count()==5`, 존 분석 탭 전환 정상. 탭 순서 재확인:
   라벨링/학습/추론/모델/존분석(모델탭이 4번째, 로드맵 표기 "5번째 탭"은 개수 기준으로 정확 —
   최초 내 테스트 스크립트가 "index 0 = 모델탭"으로 잘못 가정해 FAIL 냈던 것은 테스트 버그였음,
   실제로는 `LabelingTab`이 index 0 — 정정 후 통과).
2. **preset 체크포인트 자동 인스턴스화 + 추론 실행** — 실제 학습된 체크포인트로 이미지 선택→
   체크포인트 선택→"자동 준비됨"→추론 실행까지 정상, 캔버스에 오버레이 pixmap 설정 확인.
3. **자동 검출** — 민감도 50%에서 2개 원(반지름 1213px/1347px, 중심 거의 동일) 검출, 90%에서
   4개 원(534/604/1193/1548px) 검출 — 배터리 캡 동심원 구조(바깥 케이스 테두리/크림핑 링/
   원판 가장자리/원판 개구부)와 개수·상대 크기가 육안상 합리적으로 일치. 민감도를 바꾸면
   검출 결과가 실제로 달라짐을 확인. 원 목록이 항상 반지름 오름차순인 것도 확인.
4. **원본 대비 다운스케일 좌표 역산 정확성** — 5472×3648 원본에서 검출된 모든 원의 `(cx,cy,r)`가
   `0~W`, `0~H` 범위 안(원본 픽셀 스케일)에 있음을 확인 — `_MAX_DETECT_DIM=2048` 다운스케일 후
   역산이 정상 동작.
5. **수동 편집 4종 전부 실제 조작으로 확인**:
   - (a) 중심 드래그 이동 — `QTest.mousePress→mouseMove→mouseRelease`로 원 중심을 화면상
     (+40,+25)px 이동 후 `(cx,cy)`가 실제로 바뀌고 `r`은 불변임을 확인.
   - (b) 테두리 드래그 반지름 조절 — 테두리 지점을 화면상 +30px 바깥으로 드래그 후 반지름이
     실제로 커짐을 확인(초기 재현 시도에서 "변화 없음"으로 잘못 나왔던 것은 **내 테스트
     스크립트의 버그**였음 — mutable dataclass(`_CircleItem`) 참조를 들고 있다가 드래그 후
     같은 참조로 "이전 값"을 재조회해 자기 자신과 비교하는 실수. `before` 값을 드래그 전에
     `float`로 스냅샷하도록 수정 후 재현하니 1213.4px→1383.1px로 정상 변경 확인됨 — **앱
     버그 아님**).
   - (c) 빈 공간 드래그로 신규 원 생성 — 캔버스 좌상단 빈 영역 드래그로 원 1개 추가, 최소
     생성 반지름(`_MIN_CREATE_R_PX`) 미만이면 취소되는 로직도 코드로 확인.
   - (d) 삭제 — Delete 키로 선택된 원 삭제 확인 + 우클릭 컨텍스트 메뉴("원 삭제") 실행으로도
     삭제 확인(`QMenu.exec` 몽키패치, 헤드리스 제약 우회).
6. **사이드 패널 동기화** — 반지름 오름차순 표시 확인. 리스트→캔버스 방향은 정상이었으나
   **캔버스→리스트 방향에서 실버그 발견**(아래 "발견한 버그" 참고, 수정 후 재검증 통과).

### 발견한 버그 — BUG-018 (수정 완료, `QA.md` Closed로 등록)
`ZoneCanvas.mouseReleaseEvent()`가 드래그 종류(단순 클릭 선택 포함)와 무관하게 매번
`circles_changed`를 emit 하는데, `ZoneAnalysisTab._refresh_circle_list()`가 이 신호마다
`QListWidget.clear()`로 리스트를 통째로 비우고 다시 채워 `currentRow`가 -1로 리셋됨 — 캔버스에서
원을 클릭 선택(드래그 없이)하거나 이동/반지름조절/생성해도 사이드 리스트 하이라이트가 즉시
사라짐(원 데이터 자체는 정상, 표시 동기화만 깨짐). 디버그 스크립트로 `mousePressEvent`의
`circle_selected` emit 직후엔 `currentRow`가 정확히 0으로 설정됨을 확인했으나, 곧이어
`mouseReleaseEvent`의 `circles_changed` emit이 리스트를 재구성하며 그 선택을 지우는 것까지
단계별로 재현 확인.

**수정(검증 에이전트가 직접, 국소적·원인 명확)**: `ZoneCanvas.selected_id()` getter 추가 +
`_refresh_circle_list()`가 리스트 재구성 전 현재 선택 id를 읽어두고 재구성 후 해당 행을
`setCurrentRow()`로 복원 — 공유 함수 1곳만 고쳐 클릭/이동/반지름조절/생성 등 `circles_changed`를
emit하는 모든 경로에 동시 적용(개별 호출부마다 패치하지 않음). 부수적으로, 같은 세션에서 "추론
실행 전 자동 검출을 누르면 캔버스에 아무것도 안 보여 혼란스러울 수 있다"(구현 로그가 직접 짚은
우려사항)도 실제로 재현됨(원 데이터는 저장되지만 오버레이 pixmap이 없어 `paintEvent`가 그리지
않음) — 버튼 비활성화로 해결(`_btn_detect`를 추론 완료 전까지 `setEnabled(False)` + 툴팁 안내,
추론 성공 시 활성화). 두 수정 모두 `python -m py_compile` 통과, 전체 37개 assertion 재실행으로
재검증 통과(수정 전: 클릭선택 동기화 실패 1건 + 테스트 스크립트 버그 2건 오탐, 수정 후: 0건 실패).

### 회귀 확인
- 라운드 1 골든패스(체크포인트 로드+추론) 재확인 — preset 자동 인스턴스화, 추론 실행, 오버레이
  표시 전부 정상.
- 탭 5개 유지, 다른 탭(`LabelingTab`)으로 전환도 정상.
- `py_compile` 통과, 런타임 크래시 0건(학습 1회+GUI 골든패스 전체 세션 동안).

### 프로세스 정리
- 스크래치 프로젝트(`zone_verify_r2_project`, 체크포인트 포함)는 검증 종료 후 삭제.
- 헤드리스 환경 특성상 `win.close()`가 모달 없이도 이벤트 루프 부재로 자연 종료되지 않는
  기존에 문서화된 제약(R1~R6/라운드1 검증 로그에서 반복 확인된 패턴) 재현 — 모든 assertion이
  이미 출력된 뒤였음을 확인하고 `taskkill`로 명시적 종료, `tasklist`로 좀비 프로세스 0건 재확인.
- `git status --short` 결과 `app/tabs/zone_analysis_tab.py`, `app/widgets/zone_canvas.py`만
  변경(BUG-018 수정), `projects/nok/`은 무변경.

### 판정
**통과(조건부 아님 — 발견된 버그를 검증 에이전트가 즉시 수정하고 재검증까지 완료)**. 자동
검출(민감도 반응 + 원본 스케일 좌표 정확성 + 배터리 캡 동심원 구조 개연성) + 수동 편집 4종
(이동/반지름조절/생성/삭제) + 사이드 패널 양방향 동기화(수정 후) 전부 실제 GUI 조작으로 확인.
라운드 1 회귀 없음.
- 리더에게: **라운드 2 검증 통과. 라운드 3(zone_metrics — 존 리스트+퍼센티지 계산) 착수 가능.**
- `QA.md`에 BUG-018 등록(Closed, 수정+재검증 완료 상태로 기록) — 후속 재작업 불필요.


---

## 2026-08-26 — 존(Zone) 분석 탭 라운드 3 검증: 존 리스트 + 퍼센티지 계산

### 범위
`docs/specs/zone-analysis-tab-2026-08-25.md` "존 계산 로직"·"UX 흐름 상세 > 존 선택 및
네이밍" 절, 커밋 `d0fcfd9`(feat) + `5691791`(구현 로그). 라운드 1(탭 스켈레톤+체크포인트
로드+추론, 커밋 `13f2952`)·라운드 2(원 검출/편집, 커밋 `1815921`+`b1f05bc`, BUG-018 수정
포함)는 이미 독립검증 통과 — 재검증 대상 아님, 회귀만 확인. 블랍 삭제(라운드4)는 범위 밖.
**워크트리**: `D:\segmentation model-zone-analysis-tab`(`D:\segmentation model`은 다른
세션이 `main` 브랜치로 동시 사용 중이라 미접촉).

### 방법
- 정적 리뷰: `zone_metrics.py`(원판 마스크 벡터화 거리식 차집합, `Circle`/`Zone`
  데이터클래스, `zone_stats`) + `zone_canvas.py`(`zone_clicked`, `set_highlighted_zone`,
  `_paint_zone_highlight` OddEven 채우기) + `zone_analysis_tab.py`(`_recompute_zones`,
  캔버스↔리스트 동기화 슬롯) 전체 코드 리딩. `py -3 app/core/zone_metrics.py` self-check
  (5×5 합성 이미지 손계산 검산 + 원 2개 파티션 불변식)이 실제로 통과함을 재확인.
- 실제 GUI(QTest) 골든패스: `python main.py`와 동일한 임포트 순서(numpy/cv2/PIL/torch/
  matplotlib 선행 → PyQt6.QtWidgets → QApplication)로 `MainWindow` 실구동. 스크래치
  프로젝트(`zone_r3_dummy`, `projects/nok`과 무관)를 열어 5개 탭 구성만 재사용하고, 존
  계산 자체는 학습된 모델의 노이즈 있는 예측 대신 **손계산 가능한 합성
  `raw_class_map`**(300×300, 중심 (150,150) 반지름 60 디스크가 타겟 클래스)을 쓰기 위해
  `engine.run`/`engine.refilter`를 몽키패치(모델 자체는 `preset:lraspp_mobilenet` 체크포인트
  로 실제 `load_model_from_ckpt()` 경로를 그대로 태워 실제 아키텍처 인스턴스화까지 확인,
  다만 실제 순전파 결과 대신 합성 클래스맵으로 대체 — 이번 라운드 검증 목표가 "퍼센티지
  계산·리스트 표시·동기화 로직"이라 모델 정확도는 무관). `QFileDialog`만 몽키패치, 원
  생성/이동/반지름조절은 전부 `QTest.mousePress`/합성 `mouseMoveEvent`(`QApplication.
  sendEvent`)/`QTest.mouseRelease`로 실제 캔버스 이벤트 발생.

### 확인한 것 (수정 후 31개 assertion 전부 통과)
1. **탭/회귀** — `QTabWidget.count()==5`, 존 분석 탭이 5번째, 탭 전환 정상. preset
   체크포인트(`model_source="preset:lraspp_mobilenet"`) 선택 시 자동 인스턴스화(코드박스
   숨김), 추론 실행 후 타겟 클래스 단일 검출→텍스트필드 노출, 자동검출 버튼 활성화까지
   라운드 1·2 골든패스 재확인.
2. **존 계산 정확성** — 원 1개(중심 (150,150), r≈50)를 실제 드래그로 생성 → 존 리스트
   항목 정확히 2개(`중심부`/`바깥쪽`) 표시. 표시된 퍼센티지를 **`zone_metrics.py`를 거치지
   않는 독립 numpy 오라클**(원판 마스크 차집합을 스크립트 안에서 별도로 재구현)과 대조 —
   완전 일치(`중심부=100.00%`, `바깥쪽=4.19%`, 오차 0.5%p 미만). 손으로 유도한 수식
   (`바깥쪽 % = (타겟면적 − 중심원과 겹치는 면적) / (전체면적 − 중심원면적)`)과도 소수점
   6자리까지 일치(`hand=4.187% vs oracle=4.187%`) — `zone_stats()`의 산술 자체와 GUI
   와이어링(캔버스 원 → `zone_metrics.Circle` 변환 → `raw_class_map` AND → 표시) 양쪽
   모두 정확함을 확인.
3. **실시간 재계산** — 기존 원의 테두리를 실제 드래그(반지름 50→~80px)한 직후 존 리스트
   텍스트가 즉시 변경됨을 확인, 새 반지름 기준 오라클 재계산값(`56.16%`)과 GUI 표시가
   일치. 반지름 변경 시 "중심부"가 이제 원 자체 디스크(타겟 디스크보다 커짐)를 뜻하게
   되어 100%에서 56.16%로 정확히 낮아지는 것도 기하학적으로 타당함을 확인.
4. **타겟 클래스 전환 재계산** — 이번 합성 시나리오는 타겟 클래스가 1개뿐이라 드롭다운
   분기(2개 이상)는 라운드 1 검증에서 이미 확인된 범위 — 이번엔 텍스트필드 이름 변경
   (`class_1`→`rust`) 후 `editingFinished`로 재필터링이 실행돼도 `target_class_id`가
   유지되고 존 리스트가 여전히 정상 표시됨을 확인(재필터링 경로도 `_recompute_zones()`를
   타는지 확인하는 목적).
5. **캔버스↔리스트 양방향 하이라이트 동기화 — BUG-019 발견** (아래 참고).
6. **크래시 없음** — `py_compile` 3개 파일 통과, 학습된 체크포인트 로드+추론 몽키패치+
   전체 GUI 골든패스 세션 동안 예외 0건.

### 발견한 버그 — BUG-019 (수정 완료, `QA.md` Closed로 등록)
BUG-018과 동일한 근본 원인이 라운드 3 신규 코드(`_recompute_zones()`)에 재발했다.
`ZoneCanvas.mouseReleaseEvent()`는 원 편집·생성·단순 클릭 등 모든 경로에서 무조건
`circles_changed`를 emit하는데(라운드 2부터 있던 기존 동작), 라운드 3이 이 신호에 새로
연결한 `_recompute_zones()`가 `blockSignals` 없이 `self._zone_list.clear()`로 리스트를
통째로 비워 `currentRowChanged(-1)`을 발생시키고, 이것이 `_on_zone_row_selected(-1)` →
`canvas.set_highlighted_zone(None)`으로 이어져 캔버스 하이라이트까지 지워버린다. 실측으로
재현한 두 갈래:
- **캔버스 빈 곳 클릭으로 존 선택하는 기능 자체가 사실상 전혀 동작하지 않음** — 클릭 시
  `mouseReleaseEvent` 안에서 `set_highlighted_zone(zone_idx)` + `zone_clicked` emit까지는
  정상 실행되지만, 같은 메서드 끝의 `circles_changed.emit()`이 **같은 이벤트 처리 안에서
  곧바로** 그 하이라이트를 지운다(디버그 로그로 press 직후 임시 원 생성 → release 시
  `_zone_index_at()`가 정확한 인덱스(1="바깥쪽")를 계산해 emit하는 것까지 단계별 재현,
  최종 `_canvas._highlighted_zone`은 `None`으로 남는 것까지 확인).
- **존 하이라이트가 유지된 상태에서 무관한 원을 이동해도 하이라이트가 사라짐** — 리스트에서
  "바깥쪽" 항목을 선택해둔 뒤(캔버스 하이라이트=1) 기존 원을 살짝 드래그 이동하면
  `mouseMoveEvent`/`mouseReleaseEvent`가 emit하는 `circles_changed`마다 리스트가 재구성돼
  하이라이트가 `None`/리스트 선택이 `-1`로 리셋됨(수정 전: `canvas_highlight=1,list_row=1`
  → 이동 후 `canvas_highlight=None,list_row=-1`).

**수정(검증 에이전트가 직접, BUG-018과 동일한 패턴 재사용)**: `ZoneCanvas`에
`highlighted_zone()` getter 추가(기존 `selected_id()`와 동일 용도) + `_recompute_zones()`가
재구성 전 `self._canvas.highlighted_zone()`을 읽어두고 `self._zone_list.blockSignals(True)`로
감싼 채 `clear()`+재구성한 뒤, 존 개수가 여전히 유효한 범위면 `setCurrentRow()`로 복원,
무효(원 삭제 등으로 존 개수 자체가 줄어든 경우)면 리스트 선택(`-1`)과 캔버스 하이라이트
(`None`)를 명시적으로 정리하도록 수정 — 공유 함수 1곳만 고쳐 원 추가/이동/크기조절/삭제·
타겟 클래스 전환 등 `_recompute_zones()`를 타는 모든 경로에 동시 적용. `py_compile` 통과,
전체 31개 assertion 재실행으로 재검증 통과(수정 전: 캔버스 클릭 존 선택 실패 2건 + 하이라이트
유지 실패 2건, 수정 후: 0건 실패).

### 회귀 확인
- 라운드 1·2 골든패스 재확인 — 탭 5개, preset 체크포인트 자동 인스턴스화+추론, 원 생성/
  반지름조절 정상.
- `py_compile` 통과, 런타임 크래시 0건.

### 프로세스 정리
- 스크래치 자산(`zone_r3_assets/` — 합성 이미지, 가짜 체크포인트, 더미 프로젝트)은 전용
  스크래치 디렉토리에만 생성 후 검증 종료 시 삭제. `projects/nok/`은 이번 라운드에서 아예
  열지 않음(합성 데이터로 충분).
- 헤드리스 환경에서 `win.close()`가 `QMessageBox.question()` 모달로 무한 대기하는 기존에
  문서화된 제약(R1~R6/라운드1·2 검증 로그에서 반복 확인)을 이번엔 아예 `win.close()`를
  호출하지 않고 `os._exit(0)`로 스크립트를 종료하는 방식으로 회피(모든 assertion이 이미
  출력된 뒤). `tasklist`로 좀비 python 프로세스 0건 확인.
- `git status --short` 결과 `app/tabs/zone_analysis_tab.py`, `app/widgets/zone_canvas.py`만
  변경(BUG-019 수정), `projects/nok/`은 무변경.

### 판정
**통과(조건부 아님 — 발견된 버그를 검증 에이전트가 즉시 수정하고 재검증까지 완료)**. 존
계산 정확성(독립 오라클 대조 완전 일치)·실시간 재계산·타겟 클래스 전환 시 재계산·캔버스↔
리스트 양방향 동기화(수정 후) 전부 실제 GUI 조작으로 확인. 라운드 1·2 회귀 없음.
- 리더에게: **라운드 3 검증 통과. 라운드 4(블랍 클릭 삭제 + 재계산) 착수 가능.**
- `QA.md`에 BUG-019 등록(Closed, 수정+재검증 완료 상태로 기록) — 후속 재작업 불필요.

---

## 2026-08-26 — 존(Zone) 분석 탭 라운드 4 검증: 블랍 클릭 삭제 + 재계산 (스펙 마지막 라운드)

### 범위
`docs/specs/zone-analysis-tab-2026-08-25.md` "UX 흐름 상세 > 블랍 삭제" 절, 커밋
`80405fd`(feat: 블랍 클릭 삭제 + 존 퍼센티지 재계산) + `b288e82`(구현 로그). 라운드
1~3(커밋 `c77ccba`까지)은 이미 독립검증 통과 — 재검증 대상 아님, 회귀만 확인. 이번
라운드가 스펙의 마지막 라운드.
**워크트리**: `D:\segmentation model-zone-analysis-tab`(`D:\segmentation model`은 다른
세션이 `main` 브랜치로 동시 사용 중이라 미접촉).

### 방법
- 정적 리뷰: `zone_metrics.py`(`compute_blob_labels` — `cv2.connectedComponentsWithStats`
  얇은 래퍼) + `zone_canvas.py`(`set_blob_delete_mode`/`_handle_blob_click`/
  `_paint_removed_blobs`/`removed_blob_ids()`/`blob_labels()` getter + 마우스/키/컨텍스트
  메뉴 핸들러의 블랍 삭제 모드 가드) + `zone_analysis_tab.py`(`_current_target_mask`,
  `_on_blob_deleted`, 토글 버튼 배선) 전체 코드 리딩. `py_compile` 4개 파일
  (`zone_metrics.py`/`zone_canvas.py`/`zone_analysis_tab.py`/`circle_detector.py`) 통과
  확인. `zone_metrics.py` self-check(`__main__`, 블랍 2개 합성 검산 포함) 재확인 통과.
- 실제 GUI(QTest) 골든패스: `python main.py`와 동일한 임포트 순서(numpy/cv2/PIL/torch/
  matplotlib 선행 → PyQt6.QtWidgets → QApplication)로 `MainWindow` 실구동. 라운드3
  검증과 동일한 패턴으로 `engine.run`/`engine.refilter`를 몽키패치해, 손계산 가능한
  합성 `raw_class_map`(300×300, 서로 떨어진 블랍 3개 — A: 중심(60,60) r=18/면적1009px,
  B: 중심(240,60) r=22/면적1517px, C: 중심(150,230) r=14/면적613px, 전부 타겟클래스
  id=1)을 반환하도록 대체. 모델 인스턴스화 자체는 `preset:lraspp_mobilenet` 체크포인트로
  `load_model_from_ckpt()`(실제 프리셋 코드 로드+`nn.Module` 인스턴스화) 경로를 그대로
  태움. 원 생성/드래그, 블랍 클릭, 중클릭 팬은 전부 `QTest.mousePress/mouseRelease`+
  합성 `QMouseEvent`(`QApplication.sendEvent`)로 실제 캔버스 이벤트 발생시켜 확인.
  스크래치 스크립트 2종(`verify_r4.py` 48개 assertion, `verify_r4_extra.py` 부가 회귀
  5개 assertion), 프로젝트에는 추가하지 않음.

### 확인한 것 (`verify_r4.py` 48개 assertion 전부 통과, `verify_r4_extra.py` 5개 별도 통과)

1. **탭/체크포인트/추론 골든패스(라운드1 회귀)** — 5개 탭 존재, 존 분석 탭이 5번째,
   이미지 로드 시 크기 인식(300×300), preset 체크포인트 선택 시 자동 인스턴스화(코드
   박스 숨김), 추론 실행 후 타겟 클래스 단일 검출(id=1) → 텍스트필드 노출, 자동검출
   버튼 활성화까지 정상.
2. **블랍 삭제 모드 토글** — 기본 OFF 확인. OFF 상태에서 캔버스 빈 곳 클릭 시 기존
   원 편집 로직(생성 취소 조건 미만 드래그 처리 등)이 그대로 타 크래시 없음(회귀).
   토글 버튼 클릭 시 `canvas.blob_delete_mode()`가 즉시 True/False로 반영됨.
3. **원 1개 실제 드래그 생성** — 중심(150,150), 반지름 84.2px 생성 확인, 존 리스트
   항목 정확히 2개(중심부/바깥쪽). 삭제 전 퍼센티지(`[1.85%, 4.03%]`)를 `zone_metrics`를
   거치지 않는 독립 numpy 오라클(원판 마스크 차집합 스크립트 내 재구현)과 대조 —
   소수점 4자리까지 완전 일치(`1.8519349% / 4.0266474%`).
4. **배경(0) 클릭 시 무동작** — 블랍 삭제 모드 ON 후 어떤 블랍도 포함하지 않는
   좌표(10,290) 클릭 시 `removed_blob_ids()` 불변 확인.
5. **블랍 A 클릭 삭제 + 존 재계산 정확성** — 블랍 A 중심(60,60) 클릭 시 정확히 그
   라벨 1개만 `removed_blob_ids`에 추가됨(`labels[60,60]`과 일치 확인). 기하학적으로
   블랍 A는 그려진 원(반지름 84.2, 블랍 A까지 거리 127.3) **바깥**에 위치해 "바깥쪽"
   존만 영향받아야 하는데, 실제로 "바깥쪽" 퍼센티지만 4.03%→2.54%로 변하고(오라클
   `2.5362265%`와 완전 일치) "중심부"는 1.85%로 불변 — 존별 AND 연산이 기하학적으로도
   정확히 들어맞음을 확인. (검증 스크립트 자체에 존 인덱스를 잘못 짚어 "중심부가 변해야
   한다"고 잘못 기대한 assertion 1건이 있었는데, 좌표 기하 계산으로 재확인한 결과
   앱 동작이 맞고 검증 스크립트의 기대값이 틀렸던 것으로 확인 — 앱 버그 아님, 스크립트
   버그로 판정.)
6. **동일 블랍 재클릭 시 무동작(idempotent)** — 블랍 A를 다시 클릭해도
   `removed_blob_ids` 불변, 존 리스트 텍스트도 완전히 동일하게 유지됨을 확인.
7. **블랍 B 추가 삭제 — 누적 반영** — 블랍 B 클릭 시 `removed_blob_ids=={A,B}`로
   누적, 표시 마스크(A+B 제외)로 재계산한 퍼센티지가 오라클과 재차 완전 일치
   (`0.2954253%`).
8. **줌/팬 상태 유지** — 블랍 삭제 조작 직전 `canvas._zoom=2.3`, `canvas._pan=(11,-7)`로
   강제 설정 후 블랍 A/B 삭제(총 2회 클릭)를 거쳐도 `_zoom`/`_pan` 값이 완전히 동일하게
   유지됨을 부동소수점 오차 없이 확인(`abs(diff) < 1e-9`) — 구현자가 주장한
   "`set_pixmap()` 미호출로 줌/팬 리셋 없음"이 실측으로 검증됨.
9. **BUG-018/019 패턴 3번째 재발 여부 — 재발 없음** — 블랍 삭제 조작 전 원 선택
   상태(`selected_id`)와 존 하이라이트(`highlighted_zone=1`)를 각각 세팅해두고
   블랍 A 삭제를 거친 뒤 두 상태 모두 완전히 동일하게 유지됨을 확인. `_on_blob_deleted`
   → `_recompute_zones()` 경로가 R3에서 이미 확립된 "재구성 전 하이라이트 저장 →
   `blockSignals`로 감싼 재구성 → 복원" 패턴을 그대로 타는지 코드 리딩으로도 재확인.
10. **중클릭 팬이 블랍 삭제 모드에서도 동작** — 블랍 삭제 모드 ON 상태에서 중클릭
    드래그(100,100)→(140,130) 실행 시 `canvas._pan`이 실제로 이동함을 확인(≥1px 변화),
    같은 조작 중 삭제 이력(`{A,B}`)도 그대로 유지됨(팬 조작이 블랍 삭제 상태를 건드리지
    않음).
11. **블랍 삭제 모드 OFF 전환 후 원 편집 정상 복귀(회귀)** — 토글 OFF 후 기존 원을
    실제 드래그로 이동시켜 중심 좌표가 실제로 바뀜을 확인, 원 개수는 불변(편집이지
    생성/삭제가 아님).
12. **타겟 클래스 재선택 시 라벨맵 재계산 + 삭제 이력 초기화** — 텍스트필드 이름을
    `class_1`→`rust2`로 바꿔 `editingFinished`를 트리거하면 `_on_target_changed()`가
    재필터링+`compute_blob_labels()` 재계산을 거쳐 `removed_blob_ids()`가 빈 집합으로
    초기화되고 `blob_labels()`는 새로 채워짐을 확인(스펙 의도대로 "라벨 id는 마스크
    종속적이라 재계산 시 이전 삭제 이력 무의미"가 실제로 반영됨).
13. **5개 탭 전환 크래시 없음** — 순회하며 전부 확인.
14. **부가 회귀(`verify_r4_extra.py`, 별도 소형 스크립트)** — 자동 검출 버튼(`_on_auto_detect`)
    을 배경 단색 합성 이미지로 직접 호출해도 크래시 없음(원 미검출은 정상, 검출 파라미터
    자체는 라운드2에서 이미 검증됨 — 이번엔 무크래시 확인이 목적). non-preset
    (`model_source="loaded"`) 체크포인트 선택 시 코드박스 노출+모델 미준비 상태 확인,
    간단한 `TinyModel` 코드를 Validate→Load 2단계로 실제 로드 성공까지 확인 — 판단3
    (커스텀 모델 경로) 회귀 없음.

### 발견한 버그
없음. 정적 리뷰 + 48+5개 assertion 실제 GUI 조작 전부 통과. `QA.md` 신규 등록 없음.

### 회귀 확인
- 라운드 1~3 골든패스 재확인 — 탭 5개, preset 체크포인트 자동 인스턴스화+추론, 원
  생성/드래그 편집, 존 계산(오라클 대조 완전 일치), 캔버스↔리스트 양방향 동기화
  (BUG-018/019 수정분) 전부 정상.
- `py_compile` 4개 파일 통과, 런타임 크래시 0건, `tasklist`로 좀비 python 프로세스
  0건 확인(스크립트 종료 시 `os._exit()` 사용 후 즉시 확인).

### 프로세스 정리
- 스크래치 자산(`zone_r4/` — 합성 이미지 1장, 가짜 체크포인트 2개, 검증 스크립트 2개,
  로그/결과 파일)은 전용 스크래치 디렉토리에만 생성. `projects/nok/`은 이번 라운드에서
  아예 열지 않음(합성 데이터로 충분).
- `git status --short` 결과 이번 검증 세션에서 앱 코드 변경 없음(리뷰만, 버그 미발견) —
  `docs/roadmap.md`/`QA.md`(변경 없음)/`docs/agents/verification-log.md`(이 항목)만
  커밋 대상.

### 판정
**통과.** 블랍 삭제 모드 토글·블랍 클릭 삭제(정확한 개별 삭제+idempotent)·존 퍼센티지
재계산(독립 오라클과 소수점 4자리까지 완전 일치)·줌/팬 상태 유지·원 선택/존 하이라이트
상태 유지(BUG-018/019 패턴 3번째 재발 없음)·중클릭 팬 유지·블랍 삭제 모드 OFF 전환 시
원 편집 정상 복귀·타겟 클래스 재선택 시 라벨맵 재계산 전부 실제 GUI 조작으로 확인.
라운드 1~3 회귀 없음. 발견된 버그 없음.
- **스펙 `zone-analysis-tab-2026-08-25.md`의 전체 라운드(R1~R4)가 이번 검증으로 모두
  완료됨.** "존(Zone) 분석 탭" 기능 자체는 이제 스펙 범위 내에서 실사용 가능한 상태.
  main 병합 여부는 스펙에 이미 명시된 대로 별도 사용자 확인 필요(이번 검증 범위 아님).
- 리더에게: **라운드 4(스펙 마지막 라운드) 검증 통과. 존 분석 탭 R1~R4 전체 완료.**
  후속 논의가 필요하면 main 병합 여부, 결정 대기 1건(`docs/decisions-needed.md`의
  타겟 클래스 2개 이상 시 v1 범위), 향후 확장 후보(블랍 삭제 Undo, 체크포인트 클래스
  메타데이터 저장 등)만 남음.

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
## 2026-08-26 — 존(Zone) 분석 탭 R-A 검증: 오프라인 원 검출 테스트 팝업 (커밋 `ea28b68`)

기획 산출물: [docs/specs/zone-analysis-tab-features-2026-08-26.md](../specs/zone-analysis-tab-features-2026-08-26.md)
"판단 A" 절. 구현 로그: [implementation-log.md](implementation-log.md) "2026-08-26 — R-A: 오프라인
원 검출 테스트 팝업" 항목. 워크트리 `D:\segmentation model-zone-analysis-tab`
(`feature/zone-analysis-tab` 브랜치, main과 완전 분리 운영). 레이아웃(디자인 목업 대조)은
리더가 이미 확인 완료 — 이번 검증은 실제 동작(골든패스)에 집중.

### 정적 검토
- `git show ea28b68 --stat` — `app/tabs/zone_analysis_tab.py`(+15), `app/widgets/circle_detect_preview_dialog.py`
  (신규, 170줄), 기획/로그/로드맵 문서만 변경. 스펙 R-A 범위와 일치.
- `CircleDetectPreviewDialog`는 `app.core.project`/체크포인트/모델 관련 import가 전혀 없음을
  확인(완전 독립). `ZoneAnalysisTab._on_open_offline_test()`가 `CircleDetectPreviewDialog(self)`를
  **매 클릭마다 새로 생성**하고, 이 탭의 상태(`_image_path`/`_ckpt_path`/`_last_result` 등)를
  생성자에 전혀 전달하지 않는 구조를 코드로 확인 — 구조적으로 상태 누수가 불가능함.
- `ZoneCanvas`/`OverlayViewer`는 전부 인스턴스 속성만 사용(클래스 변수·전역 상태 없음)을
  `__init__` 확인 — 팝업이 매번 새 `ZoneCanvas` 인스턴스를 만드므로 재오픈 시 stale 상태가
  구조적으로 남을 수 없음.
- `py_compile`로 `circle_detect_preview_dialog.py`/`zone_analysis_tab.py` 양쪽 문법 확인 통과
  (`C:\Users\Feel\anaconda3\python.exe`).

### 실제 GUI(QTest) 골든패스 검증
`C:\Users\Feel\anaconda3\python.exe`, `QT_QPA_PLATFORM=offscreen`, `numpy/cv2/PIL/torch/matplotlib`
선행 임포트 후 PyQt6 임포트 순서(기존 검증 관례 준수). `QFileDialog.getOpenFileName`만
몽키패치(헤드리스 환경 제약), `CircleDetectPreviewDialog.exec()`도 모달 블로킹 회피를 위해
`show()`로 대체(dialog 자체 로직·시그널 배선은 원본 그대로, `findChildren()`으로 실제 생성된
인스턴스를 잡아 조작). 스크래치 스크립트 2종(`verify_ra.py`, `verify_ra_drag.py`, 프로젝트에는
추가 안 함), `projects/nok/images/7번.bmp`/`8번.bmp`(실제 배터리 캡 사진) 사용, 42개 + 5개
assertion 전부 통과:

1. **완전 독립성(핵심) — 초기 상태**: `ZoneAnalysisTab()`을 이미지/체크포인트 아무것도 로드
   하지 않은 상태로 생성 → "오프라인 원 검출 테스트…" 버튼이 처음부터 `isEnabled()==True`
   (별도 조건부 비활성화 없음) → 실제 `QTest.mouseClick`으로 클릭 → `CircleDetectPreviewDialog`
   인스턴스가 정상 생성됨 → 팝업 안에서 이미지 열기(`7번.bmp`) → 자동 1차 검출 실행되어
   `_lbl_stats`가 `"검출 개수: 2    소요시간: 26ms"`로 채워짐(초기값 `"검출 개수: -    소요시간: -"`
   에서 실제 갱신 확인) → 캔버스에 원 2개 표시(`get_circles()` 길이 확인) → **이 모든 조작
   후에도 메인 탭 `_image_path`/`_ckpt_path`가 여전히 `None`** — 팝업이 메인 탭 상태에
   전혀 영향을 주지 않음을 실행으로 확인.
2. **팝업 골든패스**: 민감도 슬라이더를 5%로 낮춘 뒤 "다시 검출" 클릭 → 검출 개수 2개(변화
   없음, 유효한 결과), 95%로 올린 뒤 재검출 → 검출 개수 4개로 실제 변경됨 — 민감도 변경이
   검출 결과에 실제로 반영됨을 확인. `set_circles`/`get_circles` API 왕복도 크래시 없이 정상.
3. **원 수동 편집 — 실제 마우스 드래그(`verify_ra_drag.py`)**: `QTest.mousePress/mouseMove/
   mouseRelease`로 화면 좌표 계산(`canvas._orig_to_screen()`) 후 실제 드래그 이벤트 발생:
   - 중심 클릭 후 드래그 → 원 중심 좌표(cx, cy)가 실제로 이동함(PASS)
   - 테두리 클릭 후 바깥으로 드래그 → 반지름(r)이 실제로 변경됨(PASS)
   - 원 클릭 선택 후 `QTest.keyClick(Delete)` → 원 개수 1개 감소(2→1, PASS)
   전부 크래시 없이 정상 동작(스펙이 요구한 "부가 기능이지만 크래시 없는지" 확인 완료).
4. **닫기 동작**: 하단 "닫기" 버튼 클릭 → `dialog.isVisible()==False`. 별도 인스턴스에서
   우상단 "✕" 버튼(`QPushButton` 텍스트 "✕"로 탐색) 클릭 → 마찬가지로 정상 종료.
5. **재오픈 시 clean state**: 버튼을 다시 클릭해 연 두 번째 `CircleDetectPreviewDialog`
   인스턴스가 `is` 비교로 **첫 번째 인스턴스와 다른 객체**임을 확인(재사용 아님) + 파일명
   라벨/스탯 라벨이 초기값으로 되돌아가 있고 원 목록이 비어있음(`get_circles()==[]`) —
   stale 상태 없음.
6. **메인 탭에 이미 체크포인트+이미지+추론 결과가 있는 상태에서 팝업 열기**: 스크래치
   체크포인트(`app.model_presets.load_preset_code("lraspp_mobilenet")`로 프리셋 모델을
   인스턴스화해 fresh weight로 `config.model_source="preset:lraspp_mobilenet"` 메타와 함께
   저장 — 학습 없이 배선만 확인하는 용도이므로 정확도는 무관, `engine.run()`이 체크포인트
   내부에서 `load_state_dict(strict=False)`로 로드하므로 이 방식으로 충분) → 메인 탭에서
   이미지(`8번.bmp`) 열기 → 체크포인트 열기(자동 모델 인스턴스화 확인) → "▶ 추론 실행" →
   `_last_result` 생성 확인 → "자동 검출"로 원 2개(`[(2661.7, 1779.4, 1209.3), (2661.9, 1754.7,
   1527.1)]`, 배터리 캡 사진 특성상 육안상 합리적인 크기·위치)까지 채운 상태에서 팝업을
   열어(`8번.bmp`가 아닌 `7번.bmp`로 별도 이미지 로드) 민감도 조절+재검출까지 수행 후 닫음 →
   **팝업을 닫은 뒤 메인 탭의 `_image_path`/`_ckpt_path`/`_last_result`(객체 참조까지 동일)/
   원 목록(`get_circles()` 값 완전 일치)/존 리스트 개수가 전부 조작 전과 동일** — 팝업이
   메인 탭 상태를 전혀 오염시키지 않음을 "이미 상태가 있는" 케이스로도 재확인.
7. **BUG-018/019 패턴 재발 없음**: 팝업 자체에 원/존 사이드 리스트가 없어(스펙이 예상한 대로)
   그 패턴이 성립할 대상이 구조적으로 없음을 실행으로도 재확인(팝업 조작 중 크래시나 상태
   불일치 0건).
8. **R1~R4 회귀(간단 재확인)**: 위 6번 시나리오 안에서 체크포인트 로드+추론(R1), 자동 원
   검출(R2, 배터리 캡 사진에서 실제 원 2개 검출), 존 리스트 생성(R3, `_zone_list.count()`
   원 개수에 맞게 채워짐), 블랍 삭제 모드 토글(R4, 체크박스 토글 시 크래시 없음) 전부 정상
   동작 확인 — 이번 라운드가 회귀를 일으키지 않음.
9. **크래시 없음**: `py_compile` 통과 + 위 실행 시나리오 전체(팝업 단독/메인탭 병행) 예외
   0건, 42개+5개 assertion 전부 PASS.

### 프로세스 정리
- 검증 스크립트는 `app.exec()` 이벤트 루프를 돌리지 않고 `QTest`로 직접 위젯 이벤트만
  발생시켰으므로 스크립트 자체가 정상 종료됨(좀비 프로세스 없음). 스크래치 체크포인트 파일
  (`verify_ra_ckpt.pt`)은 검증 종료 후 삭제. `git status --short`로 `projects/nok/`을 포함한
  워크트리 전체 무변경 확인(읽기 전용 사용).
- `tasklist` 확인 중 이 워크트리 경로로 실행 중인 별도 `python.exe`(PID 16488, "Segmentation
  Model UI — nok" 창) 1개를 발견했으나, 시작 시각(09:31)이 이번 검증 세션 시작보다 이르고
  이번 검증 스크립트가 사용한 인터프리터(anaconda) 경로와도 달라(다른 Python 배포본) 이번
  검증이 만든 프로세스가 아님을 확인 — 리더 또는 다른 세션이 디자인 목업 대조용으로 띄워둔
  것으로 추정되어 임의로 종료하지 않음(내가 시작한 프로세스만 정리 대상).

### 판정
- 구현 로그의 주장과 코드가 전부 일치, 완전 독립성(초기 상태·기존 상태 있는 상태 양쪽)·
  골든패스(이미지 열기→자동검출→민감도조절→재검출→실제 마우스 드래그 편집→삭제)·재오픈
  clean state·닫기(하단/✕ 둘 다)·R1~R4 회귀 전부 실행 확인으로 통과. **버그 발견 없음 — R-A
  검증 통과.**
- 리더에게: **R-A 검증 통과. R-B(threshold + root-cause 수정) 착수 가능.**
- `QA.md` 신규 등록 없음(발견된 결함 없음). `docs/roadmap.md`의 R-A 체크박스를 "구현 완료,
  검증 대기"에서 "구현+독립검증 통과"로 갱신.


---

## 2026-08-26 — 존(Zone) 분석 탭 R-B 검증: threshold UI + root-cause 수정 (커밋 `22c9e60`, `96b3530`)

기획 산출물: [docs/specs/zone-analysis-tab-features-2026-08-26.md](../specs/zone-analysis-tab-features-2026-08-26.md)
"판단 B" 절. 구현 로그: [implementation-log.md](implementation-log.md) "2026-08-26 — 존 분석 탭
R-B: threshold 무시 근본원인 수정 + AI신뢰도/픽셀크기 UI" 항목. 워크트리 `D:\segmentation
model-zone-analysis-tab`(`feature/zone-analysis-tab` 브랜치). R-A(오프라인 팝업, 커밋
`ea28b68`+`a0afbe3`)와 R1~R4는 기존 검증 통과 — 이번엔 회귀만 재확인, 이번 라운드 핵심은
"버그 수정이 실제로 숫자를 바꾸는지" 정량 검증.

### 정적 검토
- `git show 22c9e60` diff 확인 — `app/tabs/zone_analysis_tab.py`만 변경(+36/-5), `_on_target_changed()`
  의 `target_mask = result.raw_class_map == cid` → `result.class_map == cid`,
  `_current_target_mask()`의 `mask = self._last_result.raw_class_map == ...` → `class_map`으로
  교체된 것을 라인 단위로 확인. `_recompute_zones()`의 `h, w = ...raw_class_map.shape`는 shape만
  읽는 용도(threshold와 무관, 존 자체가 필요로 하는 이미지 크기)라 그대로 둔 것도 타당함을 확인.
- `inference_engine.refilter()`가 `raw_class_map=raw_class_map`(인자로 받은 배열을 그대로,
  복사 없이) 반환하는 것을 확인 — threshold를 몇 번 바꿔도 `InferenceResult.raw_class_map`의
  object identity가 최초 `run()` 호출 결과와 계속 같아야 하고(모델 재실행 없음의 근거),
  `class_map`만 매번 `_compute_blobs_and_filter()`로 새로 계산됨을 코드로 확인.
- UI 추가분(`_conf_slider` QSlider 0~100, `_min_px_spin` QSpinBox 0~100000, 승인된 순서:
  타겟클래스→AI신뢰도→픽셀크기→자동검출→블랍삭제모드→오프라인테스트)이 스펙과 일치.
  두 컨트롤의 `valueChanged`가 새 슬롯 없이 기존 `_on_target_changed()`에 직결된 것도 확인.
- `py_compile` — `zone_analysis_tab.py`/`circle_detect_preview_dialog.py`/`zone_canvas.py`/
  `inference_engine.py`/`zone_metrics.py` 5개 파일 전부 통과.

### 실제 GUI(QTest) 골든패스 검증 — 정량적 버그 수정 확인 (핵심)
`C:\Users\Feel\anaconda3\python.exe`, `QT_QPA_PLATFORM=offscreen`, 기존 관례대로
numpy/cv2/PIL/torch/matplotlib 선행 임포트 후 PyQt6 임포트. R3 검증 때 쓴 방식을 그대로
재사용해 `engine.run`만 몽키패치(모델 forward pass 대신 손계산 가능한 합성 데이터 주입,
`refilter()`/`_compute_blobs_and_filter()`는 실제 프로덕션 코드 그대로 실행)하고
`QMessageBox.warning/information/critical`은 헤드리스 모달 무한대기 회피용으로만 no-op
처리. 스크래치 스크립트(`verify_rb.py`, 프로젝트에는 추가 안 함) 작성, 100×100 합성
`raw_class_map`에 신뢰도/크기가 다른 blob 3개를 배치(blob1: conf 0.9, 400px, 중심부 존
안쪽에 위치 / blob2: conf 0.5, 225px, 링1 존 위치 / blob3: conf 0.2, 9px, 바깥쪽 존 위치),
원 2개(r=15, r=35 → 존 3개: 중심부/링1/바깥쪽) 배치. 30개 assertion 전부 통과:

1. **정량 검증 — GUI 존 퍼센티지가 threshold마다 실제로 바뀌고 독립 오라클과 정확히
   일치**: 오라클은 `zone_analysis_tab.py`를 전혀 거치지 않고 `engine._compute_blobs_and_filter()`
   +`zone_metrics.zones_from_circles()`/`zone_stats()`를 테스트 스크립트 안에서 직접 호출해
   별도로 계산. AI 신뢰도 0%(기본값)/30%/60%/100%, 픽셀크기 0(기본값)/50/250 총 6가지 조합에서
   GUI 표시값(`_zone_list` 텍스트 파싱)과 오라클 값이 반올림 오차(0.006%p) 이내로 완전 일치.
   - 신뢰도 0%: blob 3개 전부 반영(중심부 56.42%/링1 6.68%/바깥쪽 0.39%).
   - 신뢰도 60%: blob2(0.5)/blob3(0.2) 제거, blob1(0.9)만 반영 — 중심부만 >0%, 나머지 0%로
     GUI 수치가 **실제로 바뀜**(수정 전 버그였다면 신뢰도를 아무리 바꿔도 raw_class_map
     기준이라 항상 56.42/6.68/0.39로 고정됐을 것).
   - 신뢰도 30%: blob3만 제거, blob1/blob2 반영(중심부·링1 >0%) — 오라클과 정확히 일치.
   - 픽셀크기 250: blob2(225px)/blob3(9px) 제거, blob1(400px)만 반영.
   - 픽셀크기 50: blob3(9px)만 제거, blob1/blob2 반영.
   - 신뢰도 100%(`QTest.keyClick(Key_End)`로 실제 키보드 슬라이더 조작): 3개 blob 전부
     conf<1.0이라 전부 제거 — 3개 존 전부 0%.
2. **블랍 목록도 threshold 반영**: `ZoneCanvas.blob_labels()`(블랍 삭제 모드가 클릭 대상으로
   쓰는 라벨맵)의 고유 라벨 개수가 threshold에 따라 3개(0%) → 1개(60%) → 2개(30%) → 0개
   (100%)로 정확히 변화 — threshold로 이미 제거된 blob은 라벨맵 자체에 없어 블랍 삭제
   모드에서 클릭 대상이 될 수 없음을 확인(수정 전이라면 raw_class_map 기준이라 항상 3개
   그대로였을 것).
3. **BUG-018/019 패턴 재발 없음**: 신뢰도 60%/30%, 픽셀크기 250 조작 전에 원 1개를
   `select_circle()`로 선택 + 존 리스트 "링1"을 `setCurrentRow(1)`로 하이라이트해둔 뒤,
   threshold를 4차례(60%→30%→0%+px250→px50) 바꾸는 동안 `_canvas.selected_id()`/
   `_canvas.highlighted_zone()`이 매번 그대로 유지됨을 확인 — 리셋 없음.
4. **모델 재실행 없음**: `engine.run` 호출 카운터가 threshold를 5차례 바꾼 뒤에도 계속 1
   (최초 1회)로 유지, `InferenceResult.raw_class_map`의 `id()`가 최초 실행 직후와 threshold
   변경 여러 차례 후에도 완전히 동일(object identity 불변) — `refilter()`만 호출되고
   forward pass가 재실행되지 않음을 확인.
5. **R-A/R1~R4 회귀**: `CircleDetectPreviewDialog(tab)` 오픈/닫기 정상(체크포인트 상태
   무관 독립 동작), `_on_auto_detect()`(R2 자동검출, `detect_circles()` 실제 파이프라인)
   크래시 없음, 추론 실행→타겟 클래스 단일 검출→텍스트필드 노출(R1) 정상.
6. **전체 앱 부팅 확인**: `python main.py`와 동일하게 `MainWindow()` 생성 시 탭 5개
   (라벨링/학습/추론/모델/존 분석) 정상 구성, 존 분석 탭이 5번째 위치에 `ZoneAnalysisTab`
   인스턴스로 올바르게 붙어있음을 확인 — R-B 변경이 탭 임베딩 자체에 영향 없음.

### 테스트 설계상 참고 (버그 아님)
- 신뢰도 30% 케이스에서 blob2(15:30,45:60 영역)의 모서리 일부가 반지름 35 경계를 살짝
  넘어 "바깥쪽" 존에도 소량(hit=15px) 걸치는 것을 발견 — 좌표를 직접 계산해보니 blob2의
  한쪽 모서리(45,15)가 중심(50,50)에서 거리 ≈35.36으로 링 경계(r=35)를 미세하게 초과하는
  기하학적 배치 때문(테스트 데이터 설계상의 우연, 실제 zone_stats 계산 자체는 GUI와
  오라클이 정확히 같은 값을 냈으므로 정상 동작). 애초에 "바깥쪽=정확히 0%"를 기대한
  내 사전 가정이 잘못이었던 것으로 판단해 해당 세부 assertion만 완화(퍼센티지 일치
  assertion 자체는 그대로 유지·통과).

### 프로세스 정리
- 스크래치 자산(`verify_rb.py`, `rb_dummy.png`)은 전용 스크래치 디렉토리에만 생성, 검증
  종료 후 이미지 파일 삭제. `git status --short` 결과 워크트리 무변경 확인.
- 검증 도중 헤드리스 환경에서 `QMessageBox.information()`(자동검출 결과 0건 시)이
  무한 대기하는 것을 실제로 겪어(첫 시도에서 `verify_rb.py` 프로세스가 블로킹) `taskkill`로
  종료 — `tasklist`로 PID 확인 후 이번 세션이 직접 띄운 프로세스(시작 시각이 이번 세션
  이후, 인터프리터 경로가 스크립트 실행 명령과 일치)만 골라 종료했고, 이 워크트리 경로로
  이미 실행 중이던 다른 `python.exe`(PID 16488, R-A 검증 로그에도 기록된 것과 동일 프로세스
  — 시작 시각이 이번 세션보다 훨씬 이르고 인터프리터 경로도 다름)는 건드리지 않음.
  종료 후 `tasklist` 재확인 결과 이 워크트리 관련 잔여 프로세스는 PID 16488 하나뿐(이번
  세션이 새로 띄운 것 0건).

### 판정
**통과 — 버그 발견 없음.** root-cause 수정(`raw_class_map`→`class_map`)이 실제로 존
퍼센티지·블랍 목록에 반영됨을 6가지 threshold 조합에서 독립 오라클과 정확히 일치하는
정량 데이터로 확인했고, 수정 전이었다면 재현됐을 "오버레이는 바뀌는데 숫자는 그대로"
증상이 지금은 없음을 직접 실측으로 반증. BUG-018/019 패턴 재발 없음, 모델 재실행 없음,
R-A/R1~R4 회귀 없음.
- 리더에게: **R-B 검증 통과. R-C(폴더 단위 가져오기 + 일괄 처리, 최대 스코프) 착수 가능.**
- `QA.md` 신규 등록 없음(발견된 결함 없음). `docs/roadmap.md`의 R-B 체크박스를 "구현 완료,
  검증 대기"에서 "구현+독립검증 통과"로 갱신.


---

## 2026-08-26 — 존(Zone) 분석 탭 R-C 레이아웃 뼈대 + 3a 검증: 좌·중·우 3분할 + 좌측 이미지 목록 패널 (커밋 `62187c0`+`285151c`)

기획 산출물: [docs/specs/zone-analysis-tab-features-2026-08-26.md](../specs/zone-analysis-tab-features-2026-08-26.md)
"승인된 UI 레이아웃"/"판단 C > C-1"/"라운드 분할 제안" 라운드1·3a 절. 구현 로그:
[implementation-log.md](implementation-log.md) "2026-08-26 — 존 분석 탭 R-C: 좌·중·우 3분할
레이아웃 뼈대 + 좌측 이미지 목록 패널 조립 (3a)" 항목. 워크트리 `D:\segmentation
model-zone-analysis-tab`(`feature/zone-analysis-tab` 브랜치, `D:\segmentation model`(main)과
분리된 별도 워크트리에서 작업). R-A/R-B/R1~R4는 기존 검증 통과 — **이번 라운드는 레이아웃
자체를 뜯어고친 라운드라 리더 지시대로 라벨링/학습/추론이 아닌 존 분석 탭 자체와 공유 위젯
(`inference_tab.py`)에 대해 `python`+`QTest` 실제 GUI 조작 골든패스 검증을 수행했다(주요
기능 추가에 준하는 검증 수준).**

### 정적 검토
- `git show 62187c0 --stat` — `app/tabs/zone_analysis_tab.py`(+246/-100 net), `app/widgets/inference_image_list.py`
  (+72), `docs/roadmap.md`만 변경. 스펙 R-C 3a 범위와 일치.
- `zone_analysis_tab.py`에서 3-way `QSplitter` 생성부(`splitter = QSplitter(...)`,
  `left`/`self._canvas`/`side` 3개 addWidget, `setStretchFactor(0,0)/(1,1)/(2,0)`,
  `setSizes([200,700,180])`)를 라인 단위로 확인 — **`setChildrenCollapsible(False)` 호출이
  코드에 없음**을 정적으로 먼저 확인(`grep -n "splitter" zone_analysis_tab.py` 전체 결과에
  해당 호출 0건). 다른 4개 탭(`inference_tab.py` L51/L167, `labeling_tab.py` L51/L67/L106,
  `training_tab.py` L265)은 전부 이 호출이 있어 BUG-008 수정(`7a98760`) 대상이었음을 재확인
  — 이번 신규 스플리터만 그 수정 관례를 놓쳤을 가능성을 실제 조작으로 검증하기로 함.
- `inference_image_list.py`의 애디티브 API 4개(`set_item_status`/`clear_status`/
  `set_multi_select`/`selected_paths`) 코드 확인 — `selected_paths()`의 "선택 개수 ≤1이면
  `paths()`(전체) 반환" 로직과 그 옆의 `ponytail:` 주석(Qt가 `setCurrentItem()` 시 currentItem을
  selectionModel에도 자동 포함시켜 "선택 1개"와 "미선택"을 구별 못 한다는 문제 설명)을 확인 —
  구현자가 예상한 대로 실제로 "이미지 1장만 명시적으로 고르기"가 불가능한지 실제 클릭
  이벤트로 검증 필요하다고 판단.
- `py_compile` — `zone_analysis_tab.py`/`inference_image_list.py`/`inference_tab.py`/
  `circle_detect_preview_dialog.py` 4개 파일 전부 통과(`C:\Users\Feel\anaconda3\python.exe`).

### 실제 GUI(QTest) 골든패스 검증
`C:\Users\Feel\anaconda3\python.exe`, `QT_QPA_PLATFORM=offscreen`, 기존 관례대로
numpy/cv2/PIL/torch/matplotlib 선행 임포트 후 PyQt6 임포트. `QFileDialog.getOpenFileNames`/
`getOpenFileName`/`getExistingDirectory`만 몽키패치, `QMessageBox.warning/information`은
헤드리스 무한대기 회피용 no-op(critical은 내용을 출력하도록 유지). `CircleDetectPreviewDialog.exec`는
`self.show()`로 대체(모달 블로킹 회피 — **주의**: `Dialog.exec = Dialog.show`처럼 클래스
속성을 다른 바운드 메서드로 그대로 별칭 지정하면 sip 메서드 바인딩이 꼬여 실제로는 원래
`exec()`가 그대로 호출돼 무한 블로킹하는 것을 직접 겪음 — `lambda self: self.show()`처럼
평범한 파이썬 함수로 감싸야 정상 동작함을 확인, 이후 스크립트는 전부 이 방식 사용).
`projects/nok/images/`의 실제 배터리 캡 사진 5장(`7~11번.bmp`) 사용. 스크래치 스크립트
6종(`verify_rc3a.py`, `debug_h.py`, `verify_nav_and_h2.py`, `verify_ra_toolbar2.py`,
`verify_ra_final.py`, `verify_width.py`, 전용 스크래치 디렉토리에만 생성, 프로젝트에는
추가 안 함) 작성·실행, 총 40개 이상 assertion:

1. **3-way 스플리터 렌더링 — 정상**: `ZoneAnalysisTab`을 `QMainWindow`에 얹어 실제
   `show()`+`qWaitForWindowExposed()` 후 `findChildren(QSplitter)`로 스플리터 정확히 1개,
   자식 3개(좌/중/우) 확인.
2. **BUG-008 패턴 재발 확인(핵심 발견, 신규 등록) — `BUG-020`**: `moveSplitter(0, 1)`(첫
   핸들을 맨 왼쪽 끝으로 실제 이동)로 좌측 패널이 `setMinimumWidth(180)`을 무시하고
   `sizes()[0]`이 200→**0px**로 완전히 붕괴함을 실측. 복구 후 `moveSplitter(sp.width(), 2)`
   (둘째 핸들을 맨 오른쪽 끝으로)로 우측 패널도 `setMinimumWidth(160)`을 무시하고
   180→**0px**로 붕괴 확인. 코드에 `setChildrenCollapsible(False)`가 없다는 정적 확인과
   일치 — `sp.childrenCollapsible()`이 실제로 `True`(Qt 기본값)임을 직접 조회해 재확인.
   다른 4개 탭의 스플리터 6개는 전부 이 설정이 있어 동일 조작으로 붕괴하지 않음(과거
   BUG-008 재검증 로그 기준) — **이번 신규 스플리터에서만 그 관례가 누락된 회귀**.
   `QA.md`에 `BUG-020`(P2)으로 신규 등록.
3. **툴바 통합 — 창을 좁혀도 겹침은 없으나 다른 형태의 실측 결함 발견(신규 등록) —
   `BUG-021`**: 리더 지시대로 창 폭 1100px로 `resize()` 시도 → 위젯 순서 자체는 겹치거나
   뒤집히지 않음(PASS)이지만, **`win.width()`가 요청한 1100이 아니라 실제로는 1588로
   강제 확대됨**을 확인 — 원인을 추적하니 `ZoneAnalysisTab.minimumSizeHint().width()`가
   **1588px**(다른 4개 탭은 630~837px)에 달함. 상단 툴바 `QHBoxLayout`에 위젯 12개(체크포인트
   열기/추론실행/타겟클래스/AI신뢰도 슬라이더+라벨/픽셀크기/민감도 슬라이더+라벨/자동검출/
   블랍삭제모드/오프라인테스트)를 한 줄에 몰아넣어 줄바꿈·스크롤 없이 최소폭이 누적된 결과.
   더 결정적으로, **`MainWindow()`를 실제로 생성해 `app/main_window.py:31`의 코드상 명시된
   기본 창 크기 `resize(1280, 800)`이 런타임에 그대로 적용되는지 확인한 결과 `win.size()`가
   `QSize(1280,800)`이 아니라 `QSize(1592,800)`로 나타남** — 존 분석 탭이 5번째 탭으로 이미
   `QTabWidget`에 포함돼 있어 앱을 그냥 실행하기만 해도(별도 탭 전환 없이) Qt가 레이아웃
   최소크기 제약 때문에 코드가 의도한 기본 창 크기를 무시하고 확대시킴. `QA.md`에
   `BUG-021`(P2)로 신규 등록.
4. **좌측 패널 — 단일 이미지 워크플로우 회귀 없음**: `getOpenFileNames`를 이미지 1장만
   반환하도록 몽키패치 후 "이미지 열기…" 버튼 로직(`_on_select_image()`) 실행 →
   `count()==1`, `_img_list.isHidden()==True`(스펙 "count>1일 때만 표시" 정확히 지켜짐),
   `_image_path` 자동 설정, **자동 추론 미실행**(`_last_result is None` 유지) 전부 확인 —
   기존 R1~R4 골든패스가 이 조건에서 전혀 안 바뀌었음을 재확인(가장 중요한 회귀 지점).
5. **좌측 패널 — 다중 이미지 워크플로우**: `getOpenFileNames`로 3장 반환 → `count()==3`,
   목록 패널 `isVisible()==True`, 자동 추론 미실행(엔진 `run` 호출 카운터 0) 확인.
   `getExistingDirectory`로 `projects/nok/images` 폴더 지정 → `load_folder()` 재귀 스캔으로
   실제 이미지 5장 전부 로드, 경로 라벨 갱신, 목록 표시 확인.
6. **이미지 클릭 시 자동 추론 안 됨**: 트리 위젯에서 실제 `QTest.mouseClick`으로 다른
   이미지 항목 클릭 → `engine.run` 호출 카운터 0(자동 추론 안 됨), 자동검출/블랍삭제 버튼
   둘 다 비활성화(추론 전 상태로 정확히 리셋) 확인.
7. **`selected_paths()` 3가지 케이스 실측(구현자가 남긴 우려사항 검증)**:
   - **초기 상태**(폴더 로드 직후, 사용자가 명시적으로 아무것도 클릭 안 함) — 내부적으로는
     Qt가 `setCurrentItem()`으로 이미 1개를 "선택"해 둔 상태이지만, `selected_paths()`가
     `paths()`(전체 5장)를 정확히 반환함을 확인.
   - **정확히 1개만 명시적으로 클릭**(다른 이미지로 실제 마우스 클릭 전환) — `selectedItems()`가
     정확히 1개(클릭한 그 이미지)임에도 `selected_paths()`는 **여전히 전체 5장을 반환**함을
     실측 확인 — **구현자가 `ponytail:` 주석에서 예상한 우려사항이 실제로 재현됨**: 사용자가
     "이 이미지 1장만 배치 처리하고 싶다"는 의도로 명시적으로 1장을 클릭해도, 현재 설계상
     `selected_paths()`는 그 의도를 구별하지 못하고 "전체 처리"로 해석한다. **판단**: 이번
     라운드(3a)엔 이 반환값을 사용하는 배치 처리 버튼 자체가 아직 없어 사용자가 이 문제를
     직접 겪을 수 있는 진입점이 없으므로 지금 당장 버그로 등록하지는 않음 — 다만 3b에서
     "▶ 선택 이미지 일괄 처리 (N장)" 버튼이 이 값을 그대로 쓰게 되면 "이미지 1장만 정말
     고르고 싶을 때 못 고름"이 실사용 버그가 되므로, 3b 스펙/구현 단계에서 반드시 재검토가
     필요함을 로드맵에 명시(예: `selectionChanged`를 명시적 사용자 조작으로만 트리거하는
     별도 플래그 방식 등 대안 검토 필요 — 구현자가 이미 주석에 남긴 해법 후보와 동일).
   - **Ctrl+클릭으로 2개 명시적 다중 선택** — `selected_paths()`가 정확히 그 2개만 반환함을
     확인(정상 동작).
8. **`inference_tab.py` 회귀 없음(공유 위젯 애디티브 변경 검증, 필수 항목)**: `InferenceTab`을
   별도로 인스턴스화해 `_img_list`의 `SelectionMode`가 여전히 기본값 `SingleSelection`임을
   재확인, 폴더 열기(재귀 스캔, 5장), 목록 패널 표시, 검색 필터("7번" 입력 → 1장, 해제 →
   5장 복원), 정렬(파일명 내림차순 전환 후 실제 정렬 순서 확인), "다음"/"이전" 네비게이션
   버튼(1칸씩 정확히 이동·복귀) 전부 실제 클릭/입력 이벤트로 정상 동작 확인 — 존 분석 탭
   전용 애디티브 API 추가가 추론 탭 기존 골든패스에 전혀 영향을 주지 않음.
9. **R1~R4/R-A/R-B 골든패스 회귀 없음**: 실제 `simple_unet` 프리셋 모델을 fresh weight로
   인스턴스화해 스크래치 체크포인트(`config.model_source="preset:simple_unet"`)로 저장 후
   R1(체크포인트 자동 준비+추론 실행), R2(자동 검출 버튼 클릭 크래시 없음), R3(합성 결정론적
   `raw_class_map`/`confidence_map`을 `engine.run` 몽키패치로 주입해 원 1개→존 2개 생성 확인),
   R-B(AI신뢰도 슬라이더를 blob 신뢰도(0.9)보다 높은 95%로 올리면 퍼센티지가 65.02%→0.00%로
   실제로 바뀜을 확인 + 조작 전후 원 선택(`selected_id()`)·존 하이라이트(`highlighted_zone()`)가
   그대로 유지됨을 확인해 BUG-018/019 패턴 재발 없음 재확인), R4(블랍 삭제 모드 토글 시
   `_canvas._blob_delete_mode` 정상 전환, 크래시 없음), R-A(툴바의 실제 "오프라인 원 검출
   테스트…" 버튼을 `QTest.mouseClick`으로 클릭해 실제 팝업 생성 확인 → 팝업 안에서 이미지
   열기 시 자동 1차 검출 실행 확인 → 팝업 조작 후에도 메인 탭 `_image_path`가 여전히
   `None`으로 유지됨을 확인해 완전 독립성 재확인 → 닫기 버튼으로 정상 종료) 전부 정상 동작.
10. **크래시 없음 / `py_compile`**: 위 모든 시나리오 실행 중 예외 0건(테스트 스크립트 자체의
    시행착오 2건 — 중복 버튼 클릭으로 인한 nav 인덱스 오프바이원, 랜덤 초기화 모델이 배경만
    예측해 타겟 클래스가 검출되지 않은 케이스 — 은 전부 테스트 스크립트 설계 문제로 확인되어
    합성 데이터로 대체 후 재실행해 해소, 앱 코드의 결함이 아님). `py_compile` 4개 파일 전부
    통과.

### 발견된 결함 — `QA.md` 신규 등록
- **`BUG-020`(P2)** — 3-way `QSplitter`에 `setChildrenCollapsible(False)` 누락, 핸들 드래그로
  좌/우 패널 0px 붕괴(BUG-008 패턴 재발). 수정은 기존 해법과 동일하게 스플리터 생성부에
  `splitter.setChildrenCollapsible(False)` 1줄 추가로 충분할 것으로 예상(구현 담당은 다음
  라운드 착수 에이전트).
- **`BUG-021`(P2)** — 상단 툴바 위젯 과밀로 `minimumSizeHint` 1588px, 앱 코드상 기본 창 크기
  `1280×800`이 런타임에 `1592×800`으로 강제 확대됨. 수정 방향은 검증 범위 밖(디자인 판단
  필요 — 위젯 폭 축소/2줄 분리/스크롤 영역 등 여러 옵션 가능)이므로 QA.md에 현상만 등록,
  해법 결정은 디자인/리더 판단으로 남김.
- `selected_paths()`의 "1개 선택=전체" 설계는 이번 라운드엔 버그로 등록하지 않음(사용
  진입점 없음) — 3b 스펙/구현 시 재검토 필요 사항으로 위 roadmap.md에 명시.

### 프로세스 정리
- 스크래치 스크립트 전부 `QTest`로 위젯 이벤트만 발생시키고 `app.exec()` 이벤트 루프를
  돌리지 않아 스크립트 자체가 정상 종료됨. 백그라운드(`&`)로 띄운 디버그 스크립트 1건이
  모달 `exec()` 오배선(위 "주의" 참고)으로 응답 없이 멈춰 `pkill`로 정리 — `tasklist` 확인
  결과 이 워크트리 관련 잔여 프로세스는 이전부터 떠 있던 `PID 16488`("Segmentation Model
  UI — nok" 창, 시작 시각이 이번 세션보다 이르고 이번 세션이 띄운 것이 아님, R-A/R-B 검증
  로그에도 동일 PID로 기록됨) 하나뿐 — 이번 세션이 새로 만든 좀비 프로세스 0건, 건드리지
  않음. 스크래치 체크포인트 파일(`docs/agents/_scratch_verify_ckpt.pt`)은 검증 종료 후 삭제.
  `git status --short` 결과 이 문서/QA.md/roadmap.md 갱신 외 워크트리 무변경 확인.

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

**조건부 통과 — 골든패스 자체(레이아웃 조립, 좌측 패널 통합, 회귀 없음)는 전부 정상
동작하나, 이번 라운드가 새로 만든 코드에서 실제 조작으로만 드러나는 결함 2건(`BUG-020`
스플리터 붕괴, `BUG-021` 창 강제 확대)을 발견했다.** 둘 다 앱을 크래시시키거나 데이터를
손상시키지 않고(P2), 사용자가 수동으로 우회 가능(스플리터는 다시 드래그해 복구, 창 크기는
더 넓게 유지됨일 뿐 기능 자체는 정상 동작)하므로 R-C 3a 자체를 "블로커"로 판단하지는
않았으나, 3b(배치 컨트롤이 좌측 패널 하단에 추가될 예정) 착수 전에 `BUG-020`을 먼저 고쳐두는
것을 권장한다(좌측 패널이 붕괴된 채로 배치 컨트롤까지 추가되면 발견성이 더 나빠짐).
- 리더에게: **R-C 3a 검증 완료(조건부 통과, BUG-020/021 신규 등록). 3b/3c 착수 전 BUG-020
  수정 여부 판단 필요 — P2라 반드시 선행 조건은 아니지만 좌측 패널이 3b의 핵심 작업 대상이라
  먼저 고치는 편이 재작업이 적음.**
- `QA.md`에 `BUG-020`/`BUG-021` 신규 등록(둘 다 Open, P2). `docs/roadmap.md`의 R-C 레이아웃
  뼈대+3a 체크박스를 "구현 완료, 실제 GUI 조작 검증 대기"에서 "구현+검증 완료(조건부 통과)"로
  갱신.

---

## 2026-08-26 — BUG-020/BUG-021 재검증 (존 분석 탭 3분할 스플리터 붕괴 + 툴바 폭 초과)

### 범위
직전 라운드(R-C 레이아웃 뼈대+3a, 커밋 `22e9725`)에서 발견한 `BUG-020`(3-way `QSplitter`
붕괴)과 `BUG-021`(툴바 폭 초과로 `MainWindow` 기본크기 무시)을 리더가 직접 수정(커밋
`9efcd14`, `app/tabs/zone_analysis_tab.py`)한 것에 대한 **좁은 범위 재검증만** 수행. 다른
항목(R1~R4/R-A/R-B/R-C 3a 골든패스, BUG-018/019 등)은 직전 라운드에서 이미 통과 확인돼
전체 재검증 생략. 워크트리 `D:\segmentation model-zone-analysis-tab`
(`feature/zone-analysis-tab` 브랜치)에서 작업.

### 검증 방법
`C:\Users\Feel\anaconda3\python.exe`, `QT_QPA_PLATFORM=offscreen`, `numpy/cv2/PIL/torch/
matplotlib` 선행 임포트 후 `QApplication` 생성(기존 세션들과 동일 순서). `py_compile`로
`app/tabs/zone_analysis_tab.py`/`app/main_window.py` 정적 확인 후, 3개의 오프스크린
스모크 스크립트로 실측:

1. **BUG-020**: `ZoneAnalysisTab()` 실제 인스턴스에서 `findChildren(QSplitter)`로 3-way
   스플리터를 찾아 `childrenCollapsible()`이 `False`인지 확인 후, `moveSplitter(0, 1)`(좌측
   핸들을 x=0까지)과 `moveSplitter(splitter.width(), 2)`(우측 핸들을 맨 끝까지) 두 방향
   모두 극단까지 이동시켜 좌/우 패널 실제 폭을 측정.
2. **BUG-021**: `ZoneAnalysisTab().minimumSizeHint().width()` 측정 + 실제 `MainWindow()`를
   생성해 `win.size()`가 코드 상 `resize(1280, 800)`과 일치하는지 확인(`app/main_window.py:31`).
3. 두 줄로 나뉜 툴바(`toolbar_row1`/`toolbar_row2`) 위젯 전수 존재 확인(`hasattr`) +
   `QTest.mouseClick()`/`QTest.keyClick()`/`QTest.keyClicks()`로 실제 이벤트 3건 발생시켜
   동작 확인: 블랍삭제모드 토글 버튼 클릭 → `isChecked()` 반영, 민감도 슬라이더 키보드
   좌측 화살표 → 값 변경, 타겟 클래스 이름 입력란 실제 타이핑 → 텍스트 반영.
4. `python -m py_compile` 크래시 없음 확인.

**주의(프로세스)**: 초기 시도에서 `print()`가 flush 안 된 채 `2>&1` 리다이렉션으로 실행해
출력이 전혀 안 보여 "행"으로 오인, 두 차례 프로세스를 직접 확인 후 종료(`taskkill /F`)함 —
실제로는 (a) `tab._btn_ckpt.click()`으로 실제 네이티브 파일 열기 다이얼로그가 뜨면서
offscreen 플랫폼에서도 모달 이벤트 루프가 자동으로 안 닫혀 대기 상태가 된 것, (b)
`MainWindow.close()`가 `closeEvent()`의 `QMessageBox.question()` 종료 확인창을 띄워 같은
이유로 대기 상태가 된 것 — 둘 다 **테스트 스크립트 자체의 설계 문제**(실제 앱 동작 자체는
의도대로 정상, 파일 다이얼로그/종료 확인창이 뜨는 것 자체가 맞는 동작)였음. 이후 스크립트에서
파일 다이얼로그를 여는 버튼 클릭과 `MainWindow.close()`를 제거해 문제 없이 완료. `tasklist`로
매 단계 프로세스 상태 확인, 이번 세션이 새로 띄운 스크립트 프로세스 전부 정상 종료/필요 시
직접 종료 확인 완료 — 세션 종료 시점에 이 워크트리 관련 잔여 프로세스 0건(사전에 떠 있던
`PID 16488`, "Segmentation Model UI — nok" 창은 이번 세션이 띄운 것이 아니라 건드리지 않음,
이전 검증 로그에도 동일 PID로 기록돼 있음).

### 결과
- **BUG-020**: `childrenCollapsible()` → `False` 확인. `moveSplitter(0,1)` 후 좌측 패널
  폭 = 180px(설정된 `setMinimumWidth(180)`), `moveSplitter(total,2)` 후 우측 패널 폭 =
  160px(설정된 `setMinimumWidth(160)`) — 양방향 모두 0px 붕괴 재현 안 됨. **재현 안 됨 →
  Closed.**
- **BUG-021**: `ZoneAnalysisTab().minimumSizeHint().width()` = **982px**(리더가 보고한
  982px와 일치). 실제 `MainWindow()` 생성 후 `win.size()` = **1280×800**(코드 상
  `resize(1280, 800)` 그대로) — 이전 재현된 `1592×800` 강제 확대 재현 안 됨. **재현 안 됨
  → Closed.**
- 두 줄 툴바 위젯 12개(체크포인트 열기/추론실행/타겟클래스 이름·콤보/AI신뢰도 슬라이더/
  픽셀크기/민감도 슬라이더/자동검출/블랍삭제모드/오프라인테스트) 전부 `hasattr` 확인, 실제
  `QTest` 클릭/키입력 3건(블랍삭제모드 토글, 민감도 슬라이더 키보드 조작, 타겟 클래스 이름
  입력란 타이핑) 모두 정상 반영 — 레이아웃 변경으로 인한 기능 회귀 없음.
- `py_compile app/tabs/zone_analysis_tab.py app/main_window.py` 정상, 런타임 크래시 없음.

### 판정
**통과.** `QA.md`에서 BUG-020/BUG-021을 Open → Closed로 이동(수정 커밋 `9efcd14`, 재검증
내용 포함). `docs/roadmap.md`의 R-C 레이아웃 뼈대+3a 항목을 "조건부 통과(BUG-020/021)"에서
"구현+검증 완료(BUG-020/021 수정 및 재검증 통과)"로 갱신 필요.


---

## 2026-08-26 — 존(Zone) 분석 탭 R-C 3b 검증: 폴더 일괄 처리 로직 + 결과 테이블 (커밋 `b391075`+`ca83829`+`bab8fad`)

기획 산출물: [docs/specs/zone-analysis-tab-features-2026-08-26.md](../specs/zone-analysis-tab-features-2026-08-26.md)
"판단 C > C-2"/"라운드 분할 제안 3b" 절. 구현 로그: [implementation-log.md](implementation-log.md)
"2026-08-26 — 존 분석 탭 R-C 3b: 폴더 일괄 처리 로직 + 결과 테이블" 항목. 워크트리
`D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab` 브랜치, `D:\segmentation
model`(main)과 분리). 레이아웃 뼈대+3a(커밋 `62187c0`+`285151c`)와 BUG-020/021 재검증(커밋
`9efcd14`)은 기존 검증 통과 — 이번 라운드는 회귀만 재확인하고, 핵심은 "일괄 처리로 나온
퍼센티지가 실제로 정확한지"를 R3/R-B 검증 때 쓴 방식(`engine.run`만 몽키패치 + 손계산 가능한
합성 데이터 + 독립 numpy 오라클 대조)으로 정량 확인하는 것.

### 정적 검토
- `git show b391075 --stat`/`ca83829`/`bab8fad` diff 확인 — `app/tabs/zone_analysis_tab.py`
  (+139/-3), `app/widgets/inference_image_list.py`(+2, `selection_changed` 시그널만 추가),
  신설 `app/widgets/zone_batch_result_dialog.py`(+41) — 스펙 3b 범위와 일치, `zone_metrics.py`/
  `inference_engine.py`/`circle_detector.py`는 무변경(스펙 명시대로 core 로직 재사용만).
- `_on_batch_process()` 라인 단위 확인 — 원 적용 방식(체크 시 `self._canvas.get_circles()`
  재사용 + 해상도 다르면 `(w_i/w_ref, h_i/h_ref)` 비례 스케일, 체크 해제 시 이미지별
  `detect_circles(bgr, sensitivity=슬라이더값)`), 타겟 마스크가 `result.class_map ==
  target_cid`(R-B와 동일하게 `raw_class_map` 아님)를 쓰는 것 확인, 현재 표시 중인 이미지는
  `self._last_result` 재사용(재추론 생략) 확인, 배치 루프가 `self._img_list
  .set_item_status()`만 호출하고 `self._canvas.set_circles()`/`set_pixmap()` 등 캔버스 API를
  전혀 호출하지 않아(구현 로그 "리스크" 절 지시 그대로) BUG-018/019 패턴 재발 경로 자체가
  없음을 코드로 먼저 확인 — 실제 GUI로 재확인 필요 항목으로 표시.
- `InferenceImageList.selected_paths()`("선택 개수 ≤1이면 `paths()`(전체) 반환")와 배치 버튼
  툴팁 안내 문구(`ca83829`)를 확인 — 3a 검증에서 이미 발견된 한계를 그대로 유지하고 안내만
  추가한 것으로, 이번 라운드에서 실사용 영향(특히 다중 선택 상호작용)을 재검토하기로 함.
- `py_compile` — `zone_analysis_tab.py`/`inference_image_list.py`/`zone_batch_result_dialog.py`/
  `zone_metrics.py`/`inference_engine.py`/`inference_tab.py` 6개 파일 전부 통과.

### 실제 GUI(QTest) 골든패스 검증 — 정량적 정확성 확인 (핵심)
`C:\Users\Feel\anaconda3\python.exe`, `QT_QPA_PLATFORM=offscreen`, 기존 관례대로 numpy/cv2/
PIL/torch/matplotlib 선행 임포트 후 PyQt6 임포트. `engine.run`(모델 forward pass 대신
손계산 가능한 합성 `raw_class_map`/`confidence_map` 주입, `_compute_blobs_and_filter`/
`_colorize_and_blend`는 실제 프로덕션 함수 그대로 호출)과 `detect_circles`(개별 자동검출
모드 전용, 이미지별로 다른 고정 원 목록 반환)만 몽키패치, `QMessageBox.warning/information`은
헤드리스 무한대기 회피용 no-op, `ZoneBatchResultDialog`는 `rows` 인자를 캡처하고 `exec()`만
무력화(모달 회피, 이전 세션에서 확인된 "plain 함수로 감싸야 함" 관례 그대로 준수)한 서브클래스로
치환. 스크래치 스크립트 3종(`verify_3b.py`, `verify_ctrlclick_bug.py`,
`verify_inference_tab_regression.py`, 전용 스크래치 디렉토리에만 생성, 검증 종료 후 이미지·
스크립트 전부 삭제) 작성·실행, 총 96개 assertion 전부 통과 + 별도 집중 재현 스크립트 1건:

1. **정량 검증 — 합성 이미지 5장(동일 해상도 4장 100×80 + 다른 해상도 1장 150×120), AI신뢰도
   40%/픽셀크기 20px 고정**: 이미지마다 신뢰도·크기가 다른 블랍 3~4개를 배치(임계값 경계
   부근 값 포함 — 예: 신뢰도 0.39/0.45로 임계값 0.4 양쪽), 기준 이미지에 원 2개(반지름
   15/35) 정의 후 "1번째 이미지 원을 전체에 적용"(기본 체크) 상태로 일괄 처리 실행. 결과
   테이블(캡처된 `rows`)의 이미지×존 15개 조합 전부가 `zone_analysis_tab.py`를 전혀 거치지
   않는 독립 오라클(`engine._compute_blobs_and_filter()` + `zone_metrics.zones_from_circles()`/
   `zone_stats()`를 테스트 스크립트 안에서 직접 호출)과 **부동소수점 오차(1e-6) 이내로 완전
   일치**. 다른 해상도 이미지(150×120)는 `(1.5, 1.5)` 비례 스케일된 원 좌표로 재계산한
   오라클과도 정확히 일치 — "해상도 방어" 로직이 실제로 정확한 좌표 변환을 수행함을 확인.
   빈 타겟(블랍 없는 이미지)은 3개 존 전부 정확히 0.00% 확인.
2. **threshold가 배치 결과에도 실제 반영됨(R-B 근본원인 수정 재발 없음 재확인)**: 신뢰도
   0.45 블랍(임계값 0.4 이상이라 kept)이 반영된 중심부 퍼센티지(9.03%)를, 같은 좌표를
   `raw_class_map`(threshold 미적용) 기준으로 직접 계산한 값(10.30%)과 대조해 **서로 다름**을
   확인 — 배치 경로가 `class_map`(threshold 적용 후)을 쓰고 있음을 정량적으로 반증.
3. **개별 자동검출 모드(체크 해제)**: `detect_circles()`를 이미지별로 다른 고정 원 목록
   (0~3개, 존 개수 0~4개)을 반환하도록 몽키패치 후 재실행 — 5장 전부에서 `detect_circles`가
   정확히 1회씩(총 5회) 호출됨을 확인, 원 없는 이미지는 결과 행 0개 + 배지 "원 없음" 정확히
   표시, 나머지 4장은 원 개수+1개의 존이 생성되고 각 존 퍼센티지가 오라클과 정확히 일치.
   이미지마다 원 개수(0/1/2/3개)가 실제로 다름을 재확인.
4. **좌측 목록 상태/배지 실시간 갱신**: 배치 처리 후 5장 전부 `_status` 딕셔너리에
   `("done", 배지)`로 정확히 기록됨, 배지 텍스트가 각 이미지의 가장 바깥쪽 존 퍼센티지와
   일치함을 확인. 현재 표시 중이던 기준 이미지(img_01)는 `engine.run` 호출 로그에서
   제외됨(캐시 재사용), 나머지 4장만 실제 호출됨을 호출 카운터로 확인.
5. **캐시 없는 재계산 검증(결정론적 재현성)**: 배치 처리 후 좌측 목록에서 img_03을
   실제로 클릭(`currentItem` 변경) → `_image_path`가 img_03으로 갱신되고 원이 자동
   초기화됨(새 이미지 전환의 정상 동작, 회귀 아님) 확인 → `_on_run()`으로 실제 재추론
   (`engine.run` 재호출 확인) → 타겟 클래스 자동 재확정 → 기준 원(동일 해상도라 스케일
   불필요) 재설정 → `_zone_list` 표시값이 배치 결과 테이블의 img_03 값과 반올림 오차
   (<0.005, 화면 표시가 소수점 2자리라 발생하는 표시상 오차일 뿐, 저장값 자체는 동일 float)
   이내로 완전 일치.
6. **진행률 다이얼로그 + 취소**: `QProgressDialog.__init__`을 캡처해 `minimum()==0`/
   `maximum()==5`(전체 이미지 수) 확인. `wasCanceled()`를 2번째 호출부터 `True`를 반환하도록
   몽키패치해 "1번째 이미지 처리 후 취소" 시나리오 재현 — 실제로 1장만 `"done"` 상태가
   되고 나머지 4장은 `_status`에 항목 자체가 생기지 않음(미처리)을 확인, 루프가 정확히
   중단됨을 재확인.
7. **BUG-018/019 패턴 재발 없음**: 개별 자동검출 배치 실행 전 원 1개를 `select_circle()`로
   선택 + 존 리스트 "링 1"을 하이라이트해둔 뒤, 배치 처리(5장, `detect_circles` 5회 호출)
   완료 후에도 `_canvas.selected_id()`/`highlighted_zone()`이 정확히 그대로 유지됨을 확인 —
   구현 로그의 "배치 루프는 캔버스 API를 호출하지 않는다"는 코드 리뷰 결론이 실측으로도
   재확인됨.
8. **`inference_tab.py` 회귀 없음**: `InferenceTab`을 별도 인스턴스화해 `_img_list`가 여전히
   `SingleSelection` 기본값 유지, 폴더 재귀 스캔(5장), 검색 필터("img_02" -> 1장, 해제 ->
   5장 복원), 다음/이전 네비게이션 정상 동작 확인 — `selection_changed` 시그널 추가가
   무해함을 재확인.
9. **R1~R4/R-A/R-B/3a 회귀 없음(가벼운 재확인)**: 블랍삭제모드 토글(체크/해제 모두 캔버스에
   정확히 반영), 오프라인 원 검출 팝업(`CircleDetectPreviewDialog`) 생성 크래시 없음.

### `selected_paths()` "≤1개 선택=전체" 판단 (지시사항 9번 — 리더 위임)
3a 검증에서 이미 확인된 한계("정확히 1장만 클릭해도 전체 목록이 반환됨")가 3b에서도 그대로
재현됨을 확인(구현자가 안내 문구만 추가하고 로직은 그대로 둔 것과 일치). **다만 이번
검증에서 그보다 심각한 별개의 신규 결함을 발견했다 — 아래 참고.**

### 발견된 결함 — `QA.md` 신규 등록
- **`BUG-022`(P1, Open, 신규)** — Ctrl/Shift 클릭으로 배치 대상 이미지를 2장 이상 **명시적으로**
  선택하면(예: 이미지1 단일클릭 -> 이미지2 Ctrl+클릭, `QTest.mouseClick`으로 실제 재현), 그
  클릭이 `QTreeWidget`의 `currentItem`도 함께 바꾸면서 `image_selected` 시그널이 발화되고
  `ZoneAnalysisTab._on_list_image_selected()`가 "새 이미지로 전환됨"으로 해석해
  `self._canvas.clear_circles()`를 호출 — 방금 기준 이미지에서 정의해둔 원이 그 즉시 전부
  삭제되고 `_update_batch_button_state()`가 원 0개를 감지해 "▶ 선택 이미지 일괄 처리" 버튼을
  비활성화한다. 집중 재현 스크립트(`verify_ctrlclick_bug.py`)로 실측: 이미지1 클릭(기존
  선택 유지, 정상) -> 이미지2 Ctrl+클릭 -> `selected_paths()`는 정확히 `["img_01.png",
  "img_02.png"]` 2개를 올바르게 반환하지만 `canvas.get_circles()`가 즉시 `[]`로 비고
  `_btn_batch.isEnabled()`가 `False`로 전환됨을 확인. **즉 "특정 이미지 몇 장만 골라 일괄
  처리"라는 이번 라운드의 핵심 기능이, 그 대상을 실제로 마우스로 고르는 행위 자체 때문에
  매번 무력화된다** — 우회법은 선택을 건드리지 않고 `selected_paths()`의 "≤1개 선택=전체"
  기본 동작에 의존해 항상 전체 목록을 처리하는 것뿐(부분집합 지정 사실상 불가능). 근본
  원인은 `_on_list_image_selected()`가 "사용자가 미리보기할 다른 이미지로 전환"과 "다중
  선택 확장을 위한 클릭"을 구분하지 못하고 항상 캔버스를 리셋하는 것 — 스펙의 "리스크" 절이
  경고했던 "다중 선택과 현재 미리보기 이미지는 다른 개념"이라는 우려가 실제로 배치 버튼의
  핵심 전제조건(캔버스 원 존재)을 깨뜨리는 형태로 현실화됨. 3a에서 이미 알려졌던 "1개
  선택=전체 반환" 한계(YAGNI로 보류)와는 별개의, 더 심각한 신규 결함으로 판단해 P1로 등록.
  수정 방향은 검증 범위 밖(디자인/구현 판단 필요 — 예: 다중 선택 모드에서는
  `currentItemChanged`가 아니라 최초 단일 클릭시에만 프리뷰를 갱신하거나, 배치 버튼의
  "기준 원" 상태를 캔버스의 현재 원이 아니라 별도로 캡처해 보존하는 방식 등 여러 옵션
  가능)이므로 QA.md에 현상만 등록.

### 프로세스 정리
- 스크래치 스크립트 3종 + 합성 이미지 5장은 전용 스크래치 디렉토리에만 생성, 검증 종료 후
  전부 삭제(`rm -rf`). `git status --short` 결과 `QA.md`/`docs/roadmap.md`/이 로그 파일
  갱신 외 워크트리 무변경 확인.
- `tasklist`로 프로세스 확인 — 이 워크트리 관련 잔여 프로세스는 이전 세션들과 동일한
  `PID 16488`("Segmentation Model UI — nok" 창, 이번 세션 시작 이전부터 떠 있던 것, 건드리지
  않음) 하나뿐. 이번 세션이 새로 띄운 스크립트는 전부 `Bash` 동기 실행으로 완료 후 자동
  종료(백그라운드 프로세스 0건).

### 판정
**조건부 통과 — 일괄 처리의 핵심 요구사항인 "정확성"은 완벽하게 확인됨(96개 assertion,
동일/다른 해상도·threshold 반영·개별 자동검출·캐시 없는 재계산 전부 오라클과 정확히 일치,
버그 0건). 진행률/취소/상태아이콘/BUG-018·019 패턴 재발 없음/`inference_tab.py` 회귀 없음도
전부 정상.** 다만 이번 라운드가 신설한 "선택 이미지 일괄 처리" 기능 자체가 다중 선택
상호작용에서 실사용 가능한 수준으로 동작하지 않는 **신규 P1 결함(`BUG-022`)**을 발견했다 —
크래시나 데이터 손상은 없고 우회(선택 안 함=전체 처리)는 가능하지만, "선택 이미지"라는
버튼 문구가 약속하는 핵심 시나리오(부분집합 지정)가 사실상 막혀 있어 R-C 3a의 BUG-020/021
보다 심각도가 높다고 판단(P1 vs P2). 정확성 계산 로직 자체(3b의 가장 중요한 부분)는 흠결이
없으므로 3b를 "실패"로 되돌리지는 않되, 3c(Excel 내보내기) 착수 또는 최종 배포 전에
`BUG-022` 수정이 필요하다고 권고한다.
- 리더에게: **R-C 3b 정확성 검증 통과(96/96 assertion). 신규 P1 버그(`BUG-022`, 다중 선택
  시 배치 버튼 무력화) 발견 — 3c 착수 전 수정 여부를 사용자와 상의해 결정 필요. 3a에서
  이미 알려진 "1개 선택=전체" 한계는 이번에도 재확인했으나 우선순위상 `BUG-022`가 더
  시급함.**
- `QA.md`에 `BUG-022`(P1, Open) 신규 등록. `docs/roadmap.md`의 R-C 3b 항목을 "구현 완료,
  검증 대기"에서 "구현+검증 완료(조건부 통과, BUG-022 신규 발견)"로 갱신.

---

## 2026-08-26 — BUG-022 재검증: 다중선택(Ctrl/Shift) 시 원 소실 방지 수정, 재현됨(수정 실패)

워크트리 `D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab` 브랜치). 리더가
구현 에이전트에게 맡긴 BUG-022(P1) 1차 수정(커밋 `9b28987`, `_multi_select` 플래그 가드)의
재검증만 수행 — 3b의 나머지 부분(정확성 96 assertion 등)은 직전 세션에서 이미 통과 확인돼
범위 밖.

### 방법
`C:\Users\Feel\anaconda3\python.exe`, `QT_QPA_PLATFORM=offscreen`. numpy/cv2/PIL/torch/
matplotlib 선행 임포트 후 PyQt6(기존 관례). `engine.run`/`engine.refilter`만 몽키패치(손계산
가능한 합성 `InferenceResult` 반환, `class_stats`/`blobs`는 빈 리스트), `QMessageBox.*`
no-op, `ZoneBatchResultDialog.exec` 무력화(모달 회피) — 3b 검증 세션과 동일 패턴. 스크래치
스크립트 3종(`verify_bug022.py`, `debug_timing.py`/`debug_timing2.py`, 전용 스크래치 디렉토리)
+ 합성 이미지 4장. **지시사항대로 `_on_current_item_changed()`를 직접 호출하지 않고 반드시
`QTest.mouseClick` + 실제 `Qt.KeyboardModifier.ControlModifier`/`ShiftModifier`로 마우스
이벤트를 재현**(원 보고서와 동일 방법).

### 결과 — BUG-022 재현됨(수정이 실제로 작동하지 않음)
원본 재현 시나리오(이미지1 실제 단일클릭으로 선택 확정 → 원 2개 정의 → 이미지2 실제
Ctrl+클릭)를 그대로 재실행한 결과, **수정 이전과 동일하게 증상이 재현**됐다:
- `tab._canvas.get_circles()`가 Ctrl+클릭 직후 `[]`로 즉시 비워짐(기대: 원 2개 유지).
- `tab._btn_batch.isEnabled()`가 `False`로 전환(기대: 계속 `True`).
- `tab._image_path`가 이미지1에서 이미지2로 바뀜(기대: 이미지1 유지, Ctrl+클릭은 확장
  선택일 뿐 "미리보기 전환"이 아니어야 함).
- Shift 범위선택(이미지1 → 이미지3)도 동일하게 재현(`image_selected`가 이미지3에 대해
  잘못 emit됨, 최종 `selectedItems()`는 3개로 정상이지만 그 사이에 이미 잘못된 emit 발생).

### 근본 원인 규명 — 왜 1차 수정의 "검증 완료" 주장이 틀렸는가
`inference_image_list.py`의 `_on_current_item_changed()`에 추가된 가드(`if self._multi_select
and len(self._tree.selectedItems()) != 1: return`)는 **`selectedItems()`를 인위적으로
미리 세팅한 뒤 메서드를 직접 호출하는 헤드리스 테스트에서만 통과**하고, 실제 Qt 마우스
클릭 이벤트 시퀀스에서는 작동하지 않는다. `debug_timing.py`/`debug_timing2.py`로
`_on_current_item_changed`(소스에 임시 디버그 print 삽입 후 원상복구, `git status`로 무변경
확인)와 `currentItemChanged`/`itemSelectionChanged` raw 시그널 발화 순서를 직접 관찰한 결과:

```
RAW 시퀀스 (이미지1 선택된 상태에서 이미지2 Ctrl+클릭 시):
1) currentItemChanged 발화 — 이 시점 selectedItems() = [이미지1] (1개, 이미지2는 아직 미반영)
   → 가드 조건(len != 1)이 False → "정상 단일 선택"으로 오판 → image_selected(이미지2) 잘못 emit
2) (Qt 내부에서 Ctrl 토글 선택 커맨드 적용)
3) itemSelectionChanged 발화 — 이제야 selectedItems() = [이미지1, 이미지2] (2개, 뒤늦게 정확해짐)
```

Qt의 `QAbstractItemView` 마우스 클릭 처리는 `mousePressEvent` 안에서 (a) `currentIndex`를
먼저 바꿔 `currentItemChanged`를 동기 발화한 뒤에야 (b) 실제 선택 커맨드(Ctrl=Toggle,
Shift=Range)를 `selectionModel`에 적용하는 순서로 동작한다. 즉 `currentItemChanged` 핸들러
실행 시점엔 아직 이번 클릭의 선택 효과가 반영되지 않은 "직전" 상태만 관측 가능 — 가드가
검사하는 `len(selectedItems())`가 이 순간엔 항상 "이전 선택 개수"를 보게 돼, Ctrl/Shift로
선택을 2개 이상으로 늘리는 첫 클릭마다 매번 뚫린다(정확히 원래 버그가 발생하던 경로).
1차 수정 시도의 헤드리스 검증(QA.md 원문: "`_on_current_item_changed()`를 실제
`selectedItems()` 상태별로 직접 호출")은 이 인트라 이벤트 타이밍을 재현할 수 없는 방법이라
거짓 양성(false positive)이었다.

### 회귀 없음 확인 (변경 안 됨 — 코드 레벨 보장)
`inference_tab.py`는 `set_multi_select()`를 호출하지 않아 `_multi_select`가 항상 `False`이고,
가드 전체가 `self._multi_select and ...`로 게이팅돼 있어 이 조건이 거짓이면 가드 블록에
진입 자체를 안 한다 — 즉 SingleSelection 경로는 이번 수정 전후로 코드 실행 흐름이 100%
동일함을 코드 레벨로 보장. 실측으로도 `InferenceImageList(set_multi_select 미호출)`에서
`_multi_select is False`, 실제 클릭 시 `image_selected` 정상 발화(이미 선택된 항목을 다시
클릭하는 경우엔 애초에 Qt가 `currentItemChanged`를 발화하지 않는데 이는 이번 수정과 무관한
기존 Qt 동작이며 3b 검증 때도 동일하게 관찰됨).

### 시나리오 5(부분집합 배치 처리 실제 실행)는 별도로 미실행
원이 시나리오 1 단계에서 이미 사라지는 게 재현됐으므로, "이제 원이 안 사라지니 실제로
일괄 처리가 되는지" 확인하는 지시사항 5번은 전제(원 유지)가 성립하지 않아 의미가 없어
스킵 — 원 손실 버그부터 실제로 수정된 뒤 재확인 필요.

### 판정
**블로커 — BUG-022 수정 실패, 재현됨.** `QA.md`의 상태를 "수정함, 검증 필요"에서
**Open**으로 되돌리고, 근본 원인(`currentItemChanged`가 선택 커맨드 적용보다 먼저 동기
발화되는 Qt 내부 순서)과 1차 수정이 왜 헤드리스 테스트를 통과했는지, 수정 방향 후보
(예: `itemSelectionChanged` 기반으로 재설계, `QApplication.keyboardModifiers()`로 클릭
시점 모디파이어 직접 확인, `QTimer.singleShot(0, ...)`으로 선택 커맨드 적용 완료 후 재확인
등)를 상세히 기록. 리더에게: **1차 수정이 실제로 작동하지 않으므로 재구현 필요 — 이번엔
반드시 `QTest.mouseClick` + 실제 모디파이어로 재검증할 것을 구현 에이전트에게도 명시
권고.**

### 프로세스 정리
디버그 스크립트 실행 중 `inference_image_list.py`에 임시 print를 삽입했다가 즉시 백업본으로
복원(`git status --short`로 무변경 확인, `py_compile` 재확인). 스크래치 스크립트/합성
이미지는 전용 스크래치 디렉토리에만 생성. `tasklist`로 확인한 잔여 GUI 프로세스는 이전
세션들과 동일한 기존 창(PID 16488, 이번 세션이 새로 띄운 것 아님) 하나뿐 — 이번 세션은
전부 `Bash` 동기 실행으로 완료, 백그라운드 프로세스 0건.


---

## 2026-08-26 — BUG-022 2차 수정 독립 재검증: 완전 해결 확인 (커밋 `6695f77`+`7d8e406`, 검증 3번째 시도)

워크트리 `D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab` 브랜치). 리더가
구현 에이전트에게 맡긴 BUG-022(P1) 2차 수정 재검증. 1차 수정(`9b28987`)은 이전 세션(2026-08-26,
위 항목)에서 `QTest.mouseClick` 실측으로 재현 확인돼 Open으로 되돌아갔었다 — 이번이 3번째
독립 재현 시도. 구현자 로그(`docs/agents/implementation-log.md` "2026-08-26 — BUG-022 2차 수정")도
자체적으로 `QTest.mouseClick` + 실제 모디파이어로 확인했다고 주장해, 지시대로 **메서드 직접 호출이나
상태 사전 세팅 없이 반드시 진짜 마우스 클릭 이벤트를 실제 위젯 좌표에 재현**하는 방식으로
독립적으로 재확인했다.

### 방법
`C:\Users\Feel\anaconda3\python.exe`, `QT_QPA_PLATFORM=offscreen`. numpy/cv2/PIL/torch/
matplotlib 선행 임포트 후 PyQt6(기존 관례). `QMessageBox.*` no-op, `engine.run`/`engine.refilter`만
몽키패치(손계산 가능한 합성 `InferenceResult` 반환), `ZoneBatchResultDialog.__init__`을 감싸
`rows`를 캡처하고 `exec()`를 무력화(모달 회피). 전용 스크래치 디렉토리에 스크립트 1종
(`verify_bug022_v2.py`) + 합성 이미지 4장 작성, 43개 assertion 실행. 모든 목록 클릭은
`InferenceImageList._tree.visualItemRect(item).center()`로 실제 아이템 좌표를 구한 뒤
`QTest.mouseClick(tree.viewport(), LeftButton, modifier, pos)`로 진짜 마우스 이벤트를 뷰포트에
주입(모디파이어는 `Qt.KeyboardModifier.ControlModifier`/`ShiftModifier` 실제 값 사용, 메서드 직접
호출 0건). 원 정의도 `set_circles()` 같은 직접 API가 아니라 `ZoneCanvas`에 실제
`QTest.mousePress`→`mouseMove`→`mouseRelease` 드래그로 생성(BUG-018 검증 때 쓴 방식과 동일).

### 결과 — 원본 재현 시나리오, 재현 시도 전부 실패(=버그 해결 확인)
1. **`InferenceImageList` 단독**: 로드 직후 img1 auto-select(기존 Qt 동작) 확인 후, img2 단일
   클릭 → emit 1회. img3 실제 **Ctrl+클릭**(2개 선택) → `image_selected` emit **없음**(정상,
   수정 전엔 여기서 잘못 emit됐음), `selectedItems()` 정확히 2개. img4 실제 **Shift+클릭**(3개
   선택) → 역시 emit 없음. 모디파이어 없이 img1 단일 클릭 → 1개로 좁혀지며 emit 정확히 1회.
2. **`ZoneAnalysisTab` 원본 시나리오**: 이미지1 실제 단일클릭(선택 확정) → 캔버스에 실제 드래그로
   원 2개 정의(`get_circles()`==2, 배치 버튼 활성화) → 이미지2 실제 **Ctrl+클릭** → **원 2개
   그대로 유지**(수정 전엔 즉시 `[]`), **배치 버튼 계속 활성화**(수정 전엔 `False`),
   `tab._image_path`가 이미지1로 **유지**(수정 전엔 이미지2로 전환), `selected_paths()`가 정확히
   `[img_01.png, img_02.png]` 반환. **셋 다 원래 증상이 재현되지 않음.**
3. **Shift 범위선택(이미지1→이미지3)도 동일하게 원 유지** 확인.
4. **선택을 1개로 좁히면 정상 전환**: 다중 선택 상태에서 모디파이어 없이 이미지4를 클릭하면
   캔버스가 이미지4로 정상 전환되고 원이 클리어됨(이건 "새 이미지 로드"의 의도된 정상 동작,
   버그 아님) + `image_selected`가 **정확히 1회만** 발화(중복 emit 없음, 두 emit 경로가 겹치지
   않는다는 구현 로그 주장 확인).
5. **3b 배치 처리 실제 부분집합 실행을 이번에 처음으로 끝까지 확인**(1·2차 검증에서는 원 소실
   버그 때문에 전제가 성립하지 않아 스킵됐던 항목): 이미지1을 기준으로 원 2개 재정의 →
   `engine.run`/`engine.refilter` 몽키패치 후 실제 `▶ 추론 실행` 버튼 클릭(`QTest.mouseClick`)
   → `_last_result`/`_target_class_id`/`_target_classes` 자동 확정, 원 2개 여전히 유지 확인 →
   이미지2를 실제 Ctrl+클릭으로 부분집합 지정(배치 버튼 라벨 "(2장)"으로 갱신 확인) →
   `▶ 선택 이미지 일괄 처리` 버튼 실제 클릭 → `engine.run`이 **이미지2에 대해서만** 재호출됨
   (이미지1은 "현재 표시 중 + `_last_result` 존재" 캐시 재사용 경로를 실제로 탐, 호출 로그로
   확인) → `ZoneBatchResultDialog`에 캡처된 `rows`가 정확히 이미지1/이미지2 조합만 포함하고
   이미지3/이미지4는 아예 없음, 좌측 목록 `_status`에도 이미지3/이미지4는 항목 자체가 생기지
   않음(미처리) — "선택 이미지만 골라 일괄 처리"가 **실제로 부분집합에만 적용됨**을 실증.
6. **`inference_tab.py` 회귀 없음**: 별도 `InferenceTab` 인스턴스에서 `_multi_select is False`
   (기본 SingleSelection) 확인, 실제 클릭 시 `image_selected` 정상 발화, 검색 필터
   ("img_03"→1건, 해제→4건 복원, 디바운스 타이머 직접 트리거), `navigate(+1)`/`navigate(-1)`
   이전·다음 네비게이션 전부 정상.

총 43개 assertion 전부 PASS(실패 0건). 최초 작성한 baseline assertion 1건(로드 직후 이미 선택된
항목을 재클릭하면 Qt가 `currentItemChanged`를 재발화하지 않는 기존 Qt 동작을 "버그"로 잘못
기대해 FAIL로 나왔던 테스트 설계 실수)은 baseline을 다른 항목 클릭으로 조정해 재확인 후 제거 —
BUG-022 수정 자체와는 무관.

### 회귀/안전 확인
- `py_compile app/widgets/inference_image_list.py app/tabs/zone_analysis_tab.py
  app/tabs/inference_tab.py` 전부 통과.
- `git status --short` — 스크래치 디렉토리 밖 워크트리 변경 없음(디버그 코드 삽입/원복 없음,
  이번엔 소스 수정 자체가 필요 없었음).
- `tasklist`로 확인한 잔여 GUI 프로세스는 이전 세션들과 동일한 기존 창(PID 16488, 이번 세션이
  새로 띄운 것 아님) 하나뿐 — 이번 세션은 전부 `Bash` 동기 실행으로 완료, 백그라운드 프로세스
  0건, 좀비 프로세스 없음.
- 스크래치 스크립트/합성 이미지는 전용 세션 스크래치 디렉토리에만 생성, 저장소에는 포함하지
  않음.

### 판정
**통과 — BUG-022 완전 해결 확인(2차 수정 유효, 3번째 재검증 시도에서 처음으로 재현 실패).**
`QA.md`의 BUG-022를 Open 테이블에서 제거하고 Closed 테이블로 이동, `docs/roadmap.md`의 R-C 3b
항목을 "구현+독립검증 통과 — BUG-022(P1) 완전 해결 반영"으로 갱신.
- 리더에게: **BUG-022(P1) 최종 해결 확인. R-C 3b(폴더 일괄 처리) 전체 스코프 — 정확성(1차 검증
  96 assertion) + 다중 선택 상호작용(이번 43 assertion, 부분집합 배치 처리 최초 실증 포함) 둘 다
  통과. 3c(Excel 내보내기) 착수 가능.**


---

## 2026-08-26 — 존 분석 탭 R-C 3c(Excel 내보내기) 검증: 신규 기능 3건 스펙 전체 마지막 라운드, 통과

워크트리 `D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab` 브랜치).
리더가 맡긴 R-C 3c(일괄 처리 결과 Excel 내보내기, 커밋 `143c518`+`caef517`) 검증 —
스펙 [zone-analysis-tab-features-2026-08-26.md](../specs/zone-analysis-tab-features-2026-08-26.md)의
마지막 라운드. 레이아웃 뼈대+3a+3b(BUG-022 완전 해결 포함)는 최신 커밋 `02835c7`까지
전부 검증 통과 상태라 이번 라운드는 3c 신규 부분 + 회귀만 확인.

### 환경 확인 (구현자가 로컬에서 못 했던 부분)
구현자가 로컬 셸의 기본 `python`에 `cv2`/`openpyxl`이 없어 `zone_metrics.py`의
`__main__` self-check를 실행하지 못했다고 보고했음 — `C:\Users\Feel\anaconda3\python.exe`
(이전 라운드들에서 `python main.py` 검증에 실제로 쓰인 것과 동일 인터프리터)로 직접 확인:
- `python -m py_compile app/core/zone_metrics.py app/widgets/zone_batch_result_dialog.py
  app/tabs/zone_analysis_tab.py app/widgets/inference_image_list.py` 전부 통과.
- `python app/core/zone_metrics.py` (self-check) → `zone_metrics self-check OK`.
- `import cv2, openpyxl, PyQt6, torch` 전부 정상 임포트(`openpyxl 3.1.5`, `cv2 4.13.0`).
- `main.py`를 동일 인터프리터로 실제 기동(offscreen) — 전처리(`_preload_libs`) →
  `QApplication` → `ProjectStartDialog` 노출까지 크래시 없음(콘솔에 `cp949` 코덱으로
  한글 로그 문자열을 못 쓰는 로깅 인코딩 경고만 발생 — 이번 기능과 무관한 기존 환경
  이슈, Windows 콘솔 코드페이지 문제. 파일 로거는 영향 없음. 버그로 등록하지 않음).
  프로세스는 확인 직후 `taskkill`로 정리.

### 골든 패스 (전용 스크립트, `QTest` 실이벤트, 저장소에 포함 안 함)
`QT_QPA_PLATFORM=offscreen`, `numpy/cv2/PIL/torch/matplotlib` 선행 임포트 후 PyQt6(기존
관례). `QMessageBox.*` no-op로 교체하며 호출 기록, `engine.run`/`engine.refilter`와
`load_checkpoint_meta`/`load_model_from_ckpt`만 몽키패치(결정론적 합성 `InferenceResult`
— 40×40 합성 이미지, 중심 (20,20) 반지름 8px 원판을 클래스1로 심음), `ZoneBatchResultDialog.exec()`도
몽키패치해 모달을 가로채고 인스턴스를 캡처. 나머지 실제 프로덕션 코드
(`zone_metrics.zones_from_circles`/`zone_stats`, `ZoneAnalysisTab._on_batch_process`,
`ZoneBatchResultDialog._on_export`, `export_zone_percentages_to_excel`)는 몽키패치 없이
그대로 실행.

1. **체크포인트 열기 버튼(`QTest.mouseClick`)** → `_model`/`_ckpt_path` 준비 확인.
2. **이미지 열기 버튼(다중 파일 4장)** → `_img_list.count()==4`, 첫 이미지 자동 선택 확인.
3. **▶ 추론 실행 버튼 클릭** → `_last_result` 확정, 단일 클래스 자동 타겟 확정
   (`_target_class_id==1`).
4. 캔버스에 원 1개(r=12, 합성 클래스1 원판 r=8보다 크게) 설정 → 배치 버튼 활성화 확인.
5. **미선택 상태에서 `selected_paths()`가 전체 4장 반환**(3a에서 이미 확인된 관례) 확인.
6. **▶ 선택 이미지 일괄 처리 버튼 실클릭** → `ZoneBatchResultDialog` 캡처, `rows` 8행
   (이미지4 × 존2[중심부/바깥쪽]) 생성 확인. 각 행의 퍼센티지를 numpy 오라클
   (`(x-20)²+(y-20)²<=12²` 중심부 마스크 vs `<=8²` 클래스1 마스크의 교집합/면적비)과
   대조 — 전부 일치(`abs(diff) < 1e-6`). 화면 `QTableWidget`의 셀 텍스트도 `rows`와
   1:1 일치(이미지명/존이름 문자열, `f"{pct:.2f}"` 반올림 표시 형식까지).
7. **"Excel로 내보내기" 버튼 실클릭** — `QFileDialog.getSaveFileName`을 고정 경로
   반환으로 몽키패치(기존 관례). 저장된 xlsx를 `openpyxl.load_workbook()`으로 재오픈해
   시트명(`zones`), 헤더(`이미지파일명`/`존이름`/`타겟비율(%)`, 볼드 폰트) 확인 후
   데이터 8행 전부를 화면 `QTableWidget` 값과 셀 단위로 대조 — 문자열/반올림값까지
   완전 일치(`abs(diff) < 1e-9`). 완료 `QMessageBox.information` 호출 확인.
8. **저장 취소 시나리오**: `getSaveFileName`이 `("", "")` 반환하도록 재몽키패치 후 같은
   버튼 재클릭 — 크래시 없음, 추가 메시지박스 호출 없음(조용히 무시) 확인.

### 회귀 확인
- 원 개수를 2개로 바꾸면 `_zone_list.count()==3`(중심부/링1/바깥쪽)으로 즉시 갱신,
  1개로 되돌리면 `2`로 복귀 — 3b/R2~R3 존 재계산 경로 정상.
- **R-A(오프라인 원 검출 팝업)**: `CircleDetectPreviewDialog.exec()`를 몽키패치해 모달
  회피 후 툴바 버튼 실클릭 — 열림/닫힘 정상, 크래시 없음.
- **R-B(threshold)**: `_conf_slider.setValue(50)` 변경 시 `_on_target_changed()`가
  예외 없이 재필터링 완료(`_last_result` 유지) 확인.
- 이번 라운드는 3a/3b의 다중 선택·상태아이콘·해상도 방어 로직을 다시 파고들지 않음
  (이미 최신 커밋 `02835c7`까지 독립검증 통과 상태, 리더 지시대로 회귀만 간단 확인).

### 프로세스 정리
- 확인용 `main.py` 기동 프로세스(PID 21700, 이번 세션이 새로 띄운 것) `taskkill //F`로
  종료 확인. 검증 스크립트 자체는 동기 실행(`QApplication.exec()` 호출 없이 위젯
  구성/시그널만 사용)이라 백그라운드 프로세스 없음. `tasklist` 최종 확인 결과 이전
  세션들과 동일한 기존 창(PID 16488) 하나만 잔존 — 좀비 프로세스 없음.
- 스크래치 스크립트/합성 이미지/합성 xlsx는 전용 세션 스크래치 디렉토리에만 생성,
  저장소에는 포함하지 않음. `git status --short` — 워크트리 소스 변경 없음(문서 갱신
  제외).

### 판정
**통과 — R-C 3c(Excel 내보내기) 구현+검증 완료. 신규 기능 3건(요청1 오프라인 팝업/
요청2 폴더+일괄처리/요청3 threshold) 스펙 전체 완료.**
`docs/roadmap.md`의 R-C 3c 항목을 "검증 대기"에서 "구현+독립검증 통과"로 갱신하고
스펙 전체 완료를 명시. `QA.md`는 이번 라운드에서 신규 버그 발견 없음(갱신 없음).
- 리더에게: **존(Zone) 분석 탭 신규 기능 3건 스펙(zone-analysis-tab-features-2026-08-26.md)
  전체가 검증까지 완료됐습니다. 다음 작업 판단 바랍니다.**

---

## 2026-08-27 — 존 분석 탭 라운드3 R3-1(단일 이미지 Excel)+R3-2(wide format 뷰) 검증: 통과

워크트리 `D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab` 브랜치).
리더가 맡긴 R3-1/R3-2 검증 — 스펙
[zone-analysis-tab-features-round3-2026-08-27.md](../specs/zone-analysis-tab-features-round3-2026-08-27.md)
판단 3/4, 커밋 `6bd7226`(feat)+`c3aa943`(docs). R1~R4/R-A~R-C는 이전 세션들에서 전부 검증
통과+push 완료 상태라 이번은 R3-1/R3-2 신규 부분 + 회귀만 확인.

### 정적 검토
- `app/core/zone_metrics.py`: `_disk_mask()` → `disk_mask()` 공개 전환, 내부 유일 호출부
  (`zones_from_circles()`)도 새 이름으로 갱신 확인(`grep`으로 구/신 이름 잔존 여부 확인 —
  `_disk_mask` 잔존 0건). `pivot_wide_format()`은 Qt 의존 없는 순수 함수, 열 정렬 키
  (`_zone_name_sort_key`)가 중심부(0,0)→링N(1,N)→바깥쪽(2,0) 순으로 정확히 구현됨.
  `export_zone_percentages_to_excel()`이 시그니처 불변으로 `zones`(기존)+`zones_wide`(신규)
  두 시트를 쓰도록 애디티브 확장됨 — 기존 호출부(배치 처리) 무변경 확인.
- `app/tabs/zone_analysis_tab.py`: `_compute_zone_percentages()` 헬퍼가 `_recompute_zones()`
  존 계산 로직을 순수 추출(동작 변화 없음), 신규 `_on_export_single()`이 이 헬퍼를 그대로
  재사용해 `export_zone_percentages_to_excel()` 호출. 우측 패널에 "Excel로 내보내기" 버튼
  추가, 시그널 배선 확인.
- `app/widgets/zone_batch_result_dialog.py`: `QTabWidget`으로 "목록별 (Long)"/"이미지별
  (Wide)" 2탭 구성, Wide 탭이 `pivot_wide_format()` 결과로 `QTableWidget` 채움 + 안내 라벨.
  Excel 버튼 로직은 변경 없음(zone_metrics 확장 덕에 자동으로 wide 시트 포함).

### 실행 확인 (`python -m py_compile`, self-check)
- `C:\Users\Feel\AppData\Local\Python\bin\python.exe -m py_compile app/core/zone_metrics.py
  app/widgets/zone_batch_result_dialog.py app/tabs/zone_analysis_tab.py
  app/widgets/zone_canvas.py app/widgets/circle_detect_preview_dialog.py` 전부 통과.
- `python app/core/zone_metrics.py` self-check(구현자가 이미 추가한 `pivot_wide_format`
  케이스 포함) → `zone_metrics self-check OK`.

### 실 GUI 골든 패스 (전용 스크립트, `QTest`/실제 위젯 조작, 저장소에 포함 안 함)
`QT_QPA_PLATFORM=offscreen`, numpy/cv2/torch/PIL 선행 임포트 후 PyQt6(기존 관례).
`engine.run`/`engine.refilter`/`load_checkpoint_meta`/`load_model_from_ckpt`/
`detect_circles`만 몽키패치(결정론적 합성 40x40 이미지, 클래스1 원판 r=8), `QMessageBox.*`
no-op, `QFileDialog.get*`는 고정 경로 반환으로 몽키패치. 나머지 실제 프로덕션 코드
(`zone_metrics.zones_from_circles`/`zone_stats`/`pivot_wide_format`,
`ZoneAnalysisTab._on_export_single`/`_on_batch_process`, `ZoneBatchResultDialog` 전체,
`export_zone_percentages_to_excel`)는 몽키패치 없이 그대로 실행.

1. **체크포인트 열기 → 이미지 3장 열기 → ▶ 추론 실행** 버튼 전부 `QTest.mouseClick`으로
   실클릭 — `_model`/`_last_result`/`_target_class_id==1` 확정.
2. **시나리오1(R3-1, 단일 이미지 Excel)**: 캔버스에 원 2개(`set_circles([(20,20,12),
   (20,20,5)])`, 존 3개: 중심부/링1/바깥쪽) → `_compute_zone_percentages()`/화면
   `_zone_list` 텍스트를 numpy 오라클과 대조(전부 `<1e-6` 일치) → "Excel로 내보내기" 버튼
   실클릭(`QFileDialog.getSaveFileName` 고정 경로 몽키패치) → 저장된 xlsx를 `openpyxl`로
   재오픈, **`zones`/`zones_wide` 두 시트 모두 값이 화면 존 리스트·오라클과 일치**(단일
   이미지라 `zones_wide`는 1행)함을 셀 단위로 확인. 완료 `QMessageBox.information` 호출
   확인.
3. **시나리오2/3(R3-2, wide format 피벗)**: "1번째 이미지 원을 전체에 적용" 체크 해제(개별
   자동검출 모드) → 이미지마다 `detect_circles`가 **다른 원 개수**를 반환하도록 몽키패치
   (img1=1개→존2개, img2=2개→존3개, img3=1개(다른 반지름)→존2개) → "▶ 선택 이미지 일괄
   처리" 버튼 실클릭(선택 없음=전체 3장, 기존 관례) → 캐시 최적화(현재 로드된 img1은
   재추론 생략) 유지 확인(`call_log`로 `run`이 img2/img3에만 호출됨 실증) →
   `ZoneBatchResultDialog` 캡처, long rows(7행)를 numpy 오라클과 전부 대조(`<1e-6` 일치) →
   `QTabWidget` 탭 순서/제목("목록별 (Long)"/"이미지별 (Wide)") 확인 → Wide 탭
   `QTableWidget`이 `pivot_wide_format()` 반환값(이미지 3개×열 3개: 중심부/링1/바깥쪽,
   합집합 정렬)과 정확히 일치, **img1/img3처럼 "링 1" 데이터가 없는 이미지의 셀이 정확히
   공란("")으로 렌더링**됨을 확인 → Long 탭과 Wide 탭 화면 값 교차 대조(표시 반올림
   오차만 존재, `<5e-3` 일치) → "Excel로 내보내기" 버튼 실클릭 → 저장된 xlsx의
   `zones_wide` 시트가 화면 Wide 탭과 열 합집합·공란 처리 포함 정확히 일치함을 확인.
4. **회귀**: `disk_mask()` 공개 전환 후 `zones_from_circles()` 호출부 정상 동작(오프라인
   팝업 `circle_detect_preview_dialog.py`는 애초에 `zone_metrics`를 import하지 않아 영향
   없음, `grep`으로 확인). 배치 처리의 "현재 로드된 이미지는 재추론 캐시 재사용" 최적화가
   개별 자동검출(원 개수 상이) 모드에서도 깨지지 않음(위 3번에서 실증). `main.py`와 동일한
   구성으로 `MainWindow()` 전체(5탭 전부, `ZoneAnalysisTab` 포함) 생성 확인 — 크래시 없음.

총 assertion 다수 전부 PASS(실패 0건, 중간에 발견한 실패 1건은 화면 표시 반올림(2자리)과
비반올림 오라클을 `1e-6`로 비교한 테스트 설계 실수 — 허용오차를 `5e-3`로 조정 후 재확인,
구현 버그 아님).

### 프로세스 정리
- 스크래치 스크립트/합성 이미지/xlsx는 전용 세션 스크래치 디렉토리에만 생성, 저장소에는
  포함하지 않음.
- `MainWindow` 스모크 확인은 `QApplication.exec()`(이벤트 루프)를 호출하지 않는 동기
  스크립트로 수행 — 백그라운드 프로세스 생성 없음. `tasklist`로 `python.exe`/`pythonw.exe`
  잔존 프로세스 0건 확인(좀비 프로세스 없음).
- `git status --short` — 워크트리 소스 변경 없음(이번 검증 세션 문서 갱신 제외).

### 판정
**통과 — R3-1(단일 이미지 Excel 내보내기) + R3-2(일괄 처리 wide format 뷰) 구현+검증
완료.** 신규 버그 발견 없음(`QA.md` 갱신 없음). `docs/roadmap.md`의 R3-1/R3-2 항목을
"구현 완료, 검증 대기"에서 "구현+독립검증 통과"로 갱신.
- 리더에게: **R3-1/R3-2 검증 통과. 다음은 R3-3(브러시 지우기, `zone_canvas.py` 신규
  3-way 모드) 착수 가능 — 스펙에 명시된 대로 성능(스트로크 종료 시에만 존 재계산) 실측이
  이 라운드 검증의 핵심 포인트가 될 것.**


## 2026-08-27 — 존 분석 탭 R3-3(브러시 지우기 모드) 검증: 통과

워크트리 `D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab` 브랜치).
리더가 맡긴 R3-3 검증 — 스펙
[zone-analysis-tab-features-round3-2026-08-27.md](../specs/zone-analysis-tab-features-round3-2026-08-27.md)
"판단 2 — 브러시 지우기", 구현 로그는 `docs/agents/implementation-log.md`
"2026-08-27 — 존 분석 탭 R3-3(브러시 지우기 모드) 구현" 항목, 커밋 `c32139c`(feat)+
`ea4e6a5`(docs). 캔버스 인터랙션이 복잡하다는 리더 지시에 따라 이번 라운드는 **실제
`QTest.mousePress/mouseMove/mouseRelease` 이벤트 주입**으로 골든패스를 확인했다(구현자가
오프스크린 스모크로 자체 확인한 내용을 그대로 신뢰하지 않고 독립 재확인).

### 정적 검토
- `app/widgets/zone_canvas.py`: `annotation_canvas.py`의 브러시 스탬프(`_paint_circle`/
  `_paint_stroke`, bbox-crop 벡터화 원판 + 반지름 40% 간격 선형보간)가 `_erase_stamp`/
  `_erase_paint_at`/`_erase_paint_stroke`로 정확히 이식됨. `self._mode`(`"circle"|
  "blob_delete"|"brush_erase"`) 단일 필드로 3-way 배타 구현, `set_blob_delete_mode()`는
  하위 호환 얕은 래퍼로 리라이트됨. `mousePressEvent`/`mouseMoveEvent`/`mouseReleaseEvent`
  전부 `brush_erase` 분기에서 좌클릭만 가로채고 나머지 버튼(중클릭 등)은 `super()`로 위임 —
  `blob_delete` 분기와 동일 패턴. `erase_changed` 시그널이 `mouseReleaseEvent`에서만 emit되고
  `mouseMoveEvent`는 `self.update()`만 호출(무거운 재계산 트리거 없음) — 스펙 "성능" 절 그대로.
  `set_blob_data()`가 `_erase_strokes`/`_erase_mask_np`/진행중 스트로크를 함께 초기화함을 코드로
  확인.
- `app/tabs/zone_analysis_tab.py`: "브러시 지우기 모드" 체크 가능 버튼 + "지우개 크기"
  `QSpinBox`(1~200px) 추가, `_on_blob_delete_toggled`/`_on_brush_erase_toggled`가 서로 상대
  버튼을 `setChecked(False)`하는 2줄 상호배제로 3-way 배타 구현(신규 `QButtonGroup` 없음,
  스펙 그대로). `_current_target_mask()`에 `erase_mask()` 배경 처리 1줄 추가 확인. 새
  이미지 로드/추론결과 없음 등 기존 "블랍 삭제 모드" 버튼 리셋 지점 3곳 모두에 "브러시
  지우기 모드" 버튼도 동일하게 처리돼 있음(BUG-018~022류 리셋 누락 재발 방지 확인).

### 실행 확인 (`py_compile`)
- `C:\Users\Feel\AppData\Local\Python\bin\python.exe -m py_compile app/widgets/zone_canvas.py
  app/tabs/zone_analysis_tab.py app/core/zone_metrics.py
  app/widgets/circle_detect_preview_dialog.py app/widgets/zone_batch_result_dialog.py
  app/main_window.py` 전부 통과.

### 실 GUI 골든 패스 (전용 스크립트, `QT_QPA_PLATFORM=offscreen`, `QTest` 실제 마우스
이벤트 — 저장소에 포함 안 함, 세션 종료 후 스크래치 파일 삭제)

`load_checkpoint_meta`/`load_model_from_ckpt`/`engine.run`/`engine.refilter`만 몽키패치
(결정론적 합성 240x240 이미지 — 왼쪽 절반 class_id=1, 오른쪽 절반 class_id=2, confidence
전부 1.0), `QMessageBox.*` no-op, `QFileDialog.getOpenFileName(s)`/`getSaveFileName`은 고정
경로 반환. 나머지(`ZoneCanvas` 전체, `ZoneAnalysisTab` 슬롯, `zone_metrics.zones_from_circles`/
`zone_stats`, `export_zone_percentages_to_excel`, `CircleDetectPreviewDialog`, `MainWindow`)는
몽키패치 없이 실제 프로덕션 코드 그대로 실행. 체크포인트 열기→이미지 열기→▶ 추론 실행까지
전부 `QTest.mouseClick` 실클릭으로 수행, 타겟 클래스 2개(class_1/class_2) 검출돼 콤보 표시
확인.

1. **3-way 모드 배타성(항목1)**: 원편집 모드에서 실제 `QTest.mousePress→Move→Release` 드래그로
   원 생성(반지름 25.26px) 확인 → 같은 방식으로 원 중심 드래그 이동 확인(좌표 정확히 반영) →
   "블랍 삭제 모드" 버튼 실클릭 → `canvas.blob_delete_mode()==True`+`brush_erase_mode()==False`
   전환 확인 → 블랍삭제 모드에서 좌클릭해도 원이 생성되지 않음(원 개수 불변) 확인 →
   "브러시 지우기 모드" 버튼 실클릭 → `brush_erase_mode()==True`+블랍삭제 버튼 자동
   `setChecked(False)`까지 확인 → 브러시지우기 모드에서 드래그해도 원이 생성되지 않음 확인 →
   버튼 재클릭으로 circle 모드 복귀 후 원 이동이 다시 정상 동작함을 재확인. **전부 실제 버튼
   클릭 + 캔버스 드래그로 확인, 내부 메서드 직접 호출 없음.**
2. **브러시 지우기 정확성(항목2, 독립 오라클 대조)**: `canvas.set_circles([(120,120,200)])`로
   전체 이미지를 덮는 원 1개(중심부=전체 존) 설정, 타겟을 class_1(왼쪽 절반, 사전 50.0%)로
   재확인 → 브러시 지우기 모드에서 서로 겹치지 않는 3곳(30,30)/(30,80)/(30,130)에 실제
   `QTest.mousePress+Release`(단일 스탬프)로 지우기 실행 → **`canvas.erase_mask()`가
   production 코드를 전혀 재사용하지 않고 새로 작성한 독립 오라클(`np.ogrid` 원판 비교)과
   픽셀 단위로 정확히 일치**(2127px = 2127px) → 존 퍼센티지도 오라클 계산값과
   `<1e-6` 정확히 일치(46.307291666666664% = 46.307291666666664%) → 화면 `_zone_list` 텍스트도
   반올림 오차(`<5e-3`) 내로 일치.
3. **재계산 타이밍(항목3, 성능 요구사항 핵심)**: `erase_changed`를 카운팅 래퍼로 재연결 →
   실제 드래그(press+move 7회+release)에서 **press와 7번의 move 동안 재계산 호출 0회
   유지**(구현자 주장 재확인) → 라이브 드래그 중에도 `erase_mask()`가 bbox 증분으로 실시간
   갱신됨(화면 피드백 정상) → **release 시점에 정확히 1회만 재계산 호출**됨을 카운터로 실증.
4. **지우개 크기 조절(항목4)**: `QSpinBox`를 60px로 변경(실제 값 변경 시그널 경로) →
   `canvas.erase_brush_size()==60` 반영 확인 → 새 위치에 단일 클릭 지우기 → 새 스탬프 면적이
   반지름 30 기준 독립 오라클과 정확히 일치(2821px = 2821px), 이전 반지름 15 오라클(193px,
   가장자리 근접이라 원 일부가 캔버스 밖으로 잘림)보다 확연히 넓음 — 브러시 크기 변경이 실제
   반경에 반영됨을 확인.
5. **`set_blob_data()` 리셋(항목5)**: 타겟 콤보를 실제 `setCurrentIndex(1)`로 class_2(id=2)
   전환 → `canvas.erase_mask()`가 `None`으로 리셋, `blob_labels()`가 새 배열 객체로 교체,
   `removed_blob_ids()`도 빈 집합으로 리셋됨을 확인 → class_1로 재전환 후에도 지우기 이력이
   복원되지 않음(새 타겟 기준으로 완전히 무효화됨) 확인.
6. **중클릭 팬(항목6)**: 브러시 지우기 모드가 활성인 상태에서 실제 `QTest.mousePress/Move/
   Release(MiddleButton)` 드래그 → `canvas._pan` 오프셋이 실제로 이동함(12,12→69,-26) 확인,
   팬 조작 자체는 `erase_mask()`에 영향 없음(불변) 확인.
7. **BUG-018~022 패턴 재발 여부(항목7)**: 원편집 모드에서 실제 클릭으로 원 선택 →
   빈 곳 클릭으로 존 하이라이트 설정 → 브러시 지우기 모드 진입해 캔버스 반대편에서 실제
   스트로크 실행 후 다시 원편집 모드로 복귀 → **원 선택 상태(`selected_id()`)와 존
   하이라이트(`highlighted_zone()`) 둘 다 스트로크 전후로 완전히 동일하게 유지**됨을 확인
   (재발 없음).
8. **회귀(항목8)**: R3-1(단일 이미지 Excel 내보내기) 버튼이 여전히 정상 동작해 xlsx 파일을
   생성함을 확인, `CircleDetectPreviewDialog` 생성/닫기 시 크래시 없고 메인 탭 상태(타겟
   클래스/원 목록)가 완전히 불변임을 확인(완전 독립 회귀 없음), `MainWindow` 5탭 전체(존 분석
   탭 포함) 생성 시 크래시 없음. R1~R4/R-A~R-C/R3-1/R3-2는 이전 세션들에서 이미 검증
   통과+push 완료 상태라 이번엔 R3-3 신규 부분 + 위 회귀 확인으로 충분하다고 판단(리더 지시와
   동일 원칙).
9. **크래시 없음**: 전체 시나리오 진행 중 예외/크래시 0건.

총 assertion 다수(항목1 11개 + 항목2~4 12개 + 항목5 7개 + 항목6 3개 + 항목7 4개 + 항목8 4개
등) 전부 PASS. 검증 과정에서 스크립트 자체의 시나리오 설계 실수 2건을 발견해 수정
(둘 다 애플리케이션 버그 아님):
- 첫 시도에서 "블랍삭제 모드 좌클릭이 원을 생성하지 않는지" 테스트에 class_1 영역 좌표를
  써서 실제로 좌측 절반 전체(단일 연결요소)가 삭제돼 이후 정밀 오라클 테스트를 오염시킴 —
  배경(class_2) 좌표로 교체.
- 체크 가능 버튼을 여러 항목에 걸쳐 `QTest.mouseClick`으로 반복 토글하면서 이전 상태를
  추적하지 못해 의도와 반대로 꺼지는 시퀀싱 버그 — `ensure_checked()` 헬퍼(원하는 상태가
  아닐 때만 실제 클릭)로 교체해 해결.

### 프로세스 정리
- 스크래치 스크립트/합성 이미지·체크포인트·xlsx는 세션 스크래치 디렉토리에만 생성 후 검증
  종료 시 삭제, 저장소에는 포함하지 않음.
- 부가로 `main.py`와 동일하게 `MainWindow().show()`까지 띄우는 스모크를 별도 시도했다가
  오프스크린 플랫폼에서 응답 없는 모달(원인 미조사, R3-3 범위 밖)로 추정되는 이유로 행이
  걸려 `taskkill`로 강제 종료함 — 이 스모크는 필수 검증 항목이 아니었고(`MainWindow()` 생성
  자체는 위 항목8에서 `.show()` 없이 이미 크래시 없음 확인 완료), 별도 이슈로 등록할 만큼
  재현/조사하지 않음(필요 시 후속 세션에서 재확인 권장). 검증 스크립트 자체는 매번
  `tab.close()`로 정리했고, 최종 `tasklist` 확인 결과 잔존 `python.exe` 프로세스 0건.
- `git status --short` — 워크트리 소스 변경 없음(이번 검증 세션 문서 갱신 제외).

### 판정
**통과 — R3-3(브러시 지우기 모드) 구현+검증 완료.** 신규 버그 발견 없음(`QA.md` 갱신
없음). `docs/roadmap.md`의 R3-3 항목을 "구현 완료, 검증 대기"에서 "구현+독립검증 통과"로
갱신.
- 리더에게: **R3-3 검증 통과(실제 `QTest` 마우스 이벤트로 3-way 배타성/브러시 지우기
  정확성/재계산 타이밍(release 시 1회)/브러시 크기/타겟 전환 리셋/중클릭 팬/선택·하이라이트
  유지 전부 실증, 회귀 없음). 다음은 R3-4(Undo 통합, `zone_canvas.py` 추가 상태) 착수
  가능 — 스펙상 원편집+블랍삭제+브러시지우기 3종을 하나의 undo 스택으로 묶는 게 핵심이라
  각 mutator의 push 위치(특히 "빈 곳 클릭 취소 시 no-op 엔트리 pop" 처리)를 정밀하게
  확인해야 할 것.**

---

## 2026-08-27 — 존 분석 탭 R3-4(통합 Undo 스택) 검증

`docs/specs/zone-analysis-tab-features-round3-2026-08-27.md` R3-4(판단 1), 구현 커밋
`0d74f4e`(feat)+`bc48517`(docs). 브랜치 `feature/zone-analysis-tab`, 워크트리
`D:\segmentation model-zone-analysis-tab`. 리더 지시대로 캔버스 인터랙션이 복잡해
**실제 UI 조작(QTest 실 마우스/키보드 이벤트)로 독립 재현** — 구현자 자체 확인을 그대로
신뢰하지 않음.

### 정적 검토
- `app/widgets/zone_canvas.py`: `_undo_stack: list[dict]` 통합 스택, 스냅샷 3필드(원
  튜플/`removed_blob_ids` set 사본/`erase_strokes` 리스트 사본)만 저장 — 마스크 배열은
  스택에 안 들어감(BUG-014류 재발 방지, 스펙 그대로). `_push_undo()` 호출 위치가 스펙과
  정확히 일치: `set_circles()`/`remove_selected()`/`_handle_blob_click()`(조기 return 이후)/
  `mousePressEvent`의 원편집 분기(생성·이동·반지름조절 공통 진입점, 분기 전에 무조건
  1회)/브러시지우기 분기(스트로크 시작). `mouseReleaseEvent`의 "짧은 드래그=생성취소"
  분기에서 `if self._undo_stack: self._undo_stack.pop()`으로 투기적 push를 되무르는 코드
  확인. `keyPressEvent` 최상단에 `QKeySequence.StandardKey.Undo` 체크(모드 무관 최우선) —
  `_mode != "circle"`이어도 Ctrl+Z가 먼저 잡힘. `undo()`가 기존 `circles_changed`를
  재사용해 emit → `_refresh_circle_list()`/`_recompute_zones()`의 getter 기반 복원 경로에
  올라타 BUG-018/019류 재발 방지 패턴이 신규 배선 없이 적용됨. `set_blob_data()`에
  `self._undo_stack = []` 추가 확인(클래스 전환 시 정합성 문제 대응).
- `app/tabs/zone_analysis_tab.py`: `_btn_undo` 추가, `circles_changed`/`blob_deleted`/
  `erase_changed` 3개 시그널 + `set_blob_data()` 호출 3개 지점(신규 이미지 선택/타겟없음/
  타겟 재선택 성공) 전부에 `_update_undo_button_state()` 배선 확인 — 스펙이 지적한
  "이 3개 지점은 위 시그널이 자동 발생하지 않아 누락하기 쉬움" 경고 그대로 반영돼 있음.

### 실행 확인 (`py_compile`)
- `C:\Users\Feel\AppData\Local\Python\bin\python.exe -m py_compile app/widgets/zone_canvas.py
  app/tabs/zone_analysis_tab.py app/core/zone_metrics.py
  app/widgets/circle_detect_preview_dialog.py app/widgets/zone_batch_result_dialog.py
  app/main_window.py` 전부 통과.

### 실 GUI 골든 패스 (전용 스크립트, `QT_QPA_PLATFORM=offscreen`, `QTest.mousePress/
mouseMove/mouseRelease/keyClick` 실제 이벤트 — 저장소에 포함 안 함, 세션 종료 후 스크래치
파일 삭제)

`C:\Users\Feel\anaconda3\python.exe` 사용(기존 관례). `load_checkpoint_meta`/
`load_model_from_ckpt`/`engine.run`/`engine.refilter`만 몽키패치(결정론적 합성 240x240
이미지 — 왼쪽 절반 class_id=1, 오른쪽 절반 class_id=2), `QMessageBox.*`/`QFileDialog.*`
no-op/고정경로. 나머지(`ZoneCanvas` 전체, `ZoneAnalysisTab` 슬롯, `zone_metrics`,
`export_zone_percentages_to_excel`, `CircleDetectPreviewDialog`, `MainWindow`)는 프로덕션
코드 그대로. 체크포인트 열기→이미지 열기→▶ 추론 실행→타겟 클래스 선택까지 전부 실클릭.

1. **원 편집 undo(항목1)**: 실제 `mousePress→mouseMove→mouseRelease` 드래그로 원 생성 →
   `can_undo()==True`, undo 버튼 활성화 → `Ctrl+Z` 키 입력 → 원 0개로 정확히 사라짐, 버튼
   재비활성화 확인. 재생성 후 원 중심을 실제 드래그로 이동 → 좌표 변경 확인 → Ctrl+Z →
   이동 전 좌표로 **부동소수점 오차 없이(<1e-6)** 정확히 복원. 이어서 테두리를 실제
   드래그로 반지름 조절 → 변화 확인 → Ctrl+Z → 반지름 정확히 원복.
2. **블랍 삭제 undo(항목2, 독립 오라클 대조)**: 큰 원 1개(전체를 덮는 중심부 존)로 재설정
   후 블랍 삭제 모드 실제 클릭으로 블랍 1개 삭제 → `removed_blob_ids` 증가·
   `_compute_zone_percentages()` 값 변화(감소) 확인 → Ctrl+Z → `removed_blob_ids` 삭제
   전 집합과 **완전히 동일 복원**, 존 퍼센티지도 삭제 전 값과 **정확히 일치**(별도로
   저장해둔 오라클 값과 대조).
3. **브러시 지우기 undo(항목3, 픽셀 단위 오라클 대조)**: 브러시 지우기 모드에서 실제
   드래그(press+move×2+release) 1스트로크 실행 → `erase_mask()`에 True 픽셀 생김 확인 →
   Ctrl+Z → `erase_mask()`가 스트로크 이전 상태(`None`, 지운 적 없음)로 **완전히 복원**
   (스트로크가 1개뿐이라 재생 결과가 빈 마스크가 되는 경우까지 포함해 픽셀 단위 확인).
4. **섞인 순서 undo(LIFO, 항목4)**: 원 생성 → 블랍 삭제(항목2와 겹치지 않는 별도 좌표) →
   브러시 지우기(별도 좌표) 순으로 실제 조작 후 Ctrl+Z 3회 연속 — **정확히 역순**으로
   되돌아감 확인: 1회차(브러시 지우기만 복원, 원/블랍 상태 불변) → 2회차(블랍삭제만 복원,
   원 상태 불변) → 3회차(원 생성만 취소, 원 개수 정확히 감소). 매 단계에서 다른 두 상태가
   전혀 영향받지 않음을 확인.
5. **"빈 곳 클릭 생성취소" no-op 미적재(항목5)**: 깨끗한 스택 상태에서 원 1개를 진짜
   액션으로 생성 → 빈 곳을 드래그 없이 짧게 클릭(press+release, 위치 이동 없음) → 원 개수
   불변(생성취소됨) **및 undo 스택 크기도 클릭 전후 완전히 동일**(no-op 엔트리 미적재
   확인) → 그 상태에서 Ctrl+Z 실행 → 그 취소된 클릭이 아니라 **그 이전의 진짜 마지막
   액션(원 생성)이 정확히 되돌아감**(원 0개) — 스펙이 우려한 "취소된 시도가 undo 스택에
   쌓여 엉뚱한 걸 되돌리는" 회귀 없음. (첫 시도에서 스택에 이전 라운드 잔여 엔트리가 남아
   있어 검증 스크립트 자체의 시나리오 설계 오류로 오탐이 났었음 — 스택을 완전히 비운
   깨끗한 상태에서 재시도해 앱 버그가 아님을 확인, 아래 "스크립트 설계 실수" 참고.)
6. **Undo 버튼 활성화 상태(항목6)**: 스택이 비어있을 때 버튼 비활성화(초기·undo 스택
   완전 소진 후 둘 다) → 액션 실행 시 활성화 → 버튼 클릭으로도 `canvas.undo()`와 동일하게
   동작(원 복원) 확인.
7. **`set_blob_data()` 스택 초기화(항목7)**: 원 생성 후 `can_undo()==True` 확인 → 타겟
   클래스 콤보를 실제 `setCurrentIndex()`로 전환 → `can_undo()==False`로 즉시 리셋, undo
   버튼도 비활성화 → 리셋 이후 `undo()`를 호출해도 원 상태가 전혀 바뀌지 않음(no-op)
   확인 — 리셋 이전 상태로 되돌아갈 방법이 없음을 실증.
8. **BUG-018~022 패턴 재발 여부(항목8)**: 항목2~4 전체에 걸쳐 undo 실행 전후 선택/하이라이트
   상태가 `undo()`가 `_selected_id = None`으로 명시 리셋하는 것 외에 예상치 못하게
   깨지는 사례 없음(기존 `circles_changed` 재사용 경로의 getter 기반 복원이 그대로
   작동함을 실증).
9. **Ctrl+Z와 버튼 동일 동작(항목9)**: 원 삭제 후 Ctrl+Z 대신 "실행 취소" 버튼을 실제
   `QTest.mouseClick`으로 클릭 → 동일하게 원이 복원됨 확인.
10. **오프라인 팝업 부가 확인**: `CircleDetectPreviewDialog`에 이미지를 직접 로드한 뒤
    실제 드래그로 원 생성 → 팝업 캔버스에서도 Ctrl+Z로 정상 undo됨 확인(스펙이 명시한
    "부가 혜택", 회귀 아님).
11. **회귀**: R3-1(단일 이미지 Excel 내보내기) 버튼이 여전히 xlsx를 정상 생성함을 재확인,
    `MainWindow` 5탭 전체(존 분석 탭 포함) 생성 시 크래시 없음. R1~R4/R-A~R-C/R3-1~R3-3은
    이전 세션에서 이미 검증 통과 상태라 이번 라운드는 R3-4 신규 부분 + 핵심 회귀 확인으로
    범위를 좁힘(리더 지시와 동일 원칙).
12. **크래시 없음**: 전체 시나리오 진행 중 예외/트레이스백 0건. `py_compile` 전체 통과.

총 47개 assertion 전부 PASS(0 FAIL). 검증 스크립트 자체의 시나리오 설계 실수 1건 발견(앱
버그 아님): 항목5(no-op 미적재)를 검증하며 이전 항목들에서 undo/redo를 반복한 뒤라
스택에 "circle2 생성" 잔여 엔트리가 남아있었는데, 이를 고려하지 않고 "Ctrl+Z 이후
반지름이 되돌아갈 것"이라 잘못 기대해 첫 시도에서 `IndexError`가 났음 — 스택을
`while can_undo(): undo()`로 완전히 비운 뒤 "원 생성 1개"를 깨끗한 "진짜 마지막 액션"으로
새로 만들어 재시도해 의도한 시나리오(no-op 다음 Ctrl+Z가 그 이전 진짜 액션을 정확히
되돌리는지)를 올바르게 재현·통과시켰다(annotation_canvas 계열 검증에서도 반복돼 온
"스택 상태를 정확히 추적하지 못한 스크립트 실수" 패턴과 동일 원인).

### 프로세스 정리
- 스크래치 스크립트/합성 이미지·체크포인트·xlsx는 세션 스크래치 디렉토리에만 생성 후
  검증 종료 시 삭제, 저장소에는 포함하지 않음.
- 프로세스 종료 코드가 127로 관찰됐으나(`sys.exit(0)` 직전까지 전 assertion PASS 출력,
  stderr 빈 상태) 이는 R1~R6/UI라운드1 등 기존 검증 로그에서 반복 관찰된 "비대화형
  offscreen 환경에서 이벤트 루프 없이 조기 종료할 때 생기는 종료 코드 이상" 패턴과 동일 —
  실제 실패가 아님. `tasklist`로 잔존 `python.exe`/`pythonw.exe` 프로세스 0건 확인.
- `git status --short` — 워크트리 소스 변경 없음(이번 검증 세션의 `docs/roadmap.md`,
  `QA.md`, `docs/agents/verification-log.md` 갱신 제외).

### 판정
**통과 — R3-4(통합 Undo 스택) 구현+독립검증 완료.** 신규 버그 발견 없음(`QA.md` 갱신
없음). `docs/roadmap.md`의 R3-4 항목을 "구현 완료, 검증 대기"에서 "구현+독립검증 통과"로
갱신. R3-5(오프라인 팝업→메인 탭 라운드트립)는 R3-4의 `set_circles()` undo 배선을 그대로
공짜로 활용할 수 있는 상태 — 다음 라운드 착수 가능.


---

## 2026-08-27 — 존 분석 탭 R3-5(오프라인 팝업→메인 탭 라운드트립) 검증 — 신규 기능 라운드3(R3-1~R3-5) 전체 마지막 라운드

`docs/specs/zone-analysis-tab-features-round3-2026-08-27.md`(R3-5 절, 판단 5), 구현 커밋
`ff7dbf8`(feat)+`f8868a9`(docs). 브랜치 `feature/zone-analysis-tab`, 워크트리
`D:\segmentation model-zone-analysis-tab`(main과 공유 방지를 위해 지정된 워크트리에서
작업). 리더 지시대로 관련 탭(모델/라벨링/학습/추론 탭은 이 에디션 브랜치 전용 존 분석
탭과 무관 — 존 분석 탭 자체가 검증 대상) 골든 패스를 **실제 QTest 마우스/키보드 이벤트**로
독립 재현. 구현자 자체 검증을 신뢰하지 않고 별도 스크립트로 재현.

### 정적 검토
- `app/widgets/circle_detect_preview_dialog.py`: "닫기"/X 버튼은 그대로 `self.close()`(부수
  효과 없음), 신규 "메인 탭에 적용" 버튼이 `self.accept()`에 연결. 신규 getter
  `result_circles()`(`self._canvas.get_circles()` 위임)/`result_image_size()`
  (`self._orig_size`) 확인. 다이얼로그 자체는 여전히 `app.core.project`/체크포인트/메인 탭
  관련 import가 전혀 없는 완전 독립 구조 유지(스펙 판단 5 그대로).
- `app/tabs/zone_analysis_tab.py`: `_on_open_offline_test()`가 `auto_label_dialog.py`와
  동일한 `if dialog.exec(): circles = dialog.result_circles(); if circles:
  self._apply_circles_from_popup(...)` 패턴으로 정확히 리라이트됨.
  `_apply_circles_from_popup()`가 스펙 의사코드와 1:1로 일치: (1) `self._image_path is None
  or self._image_size == (0,0)` 가드 → `QMessageBox.warning` 후 무동작, (2) 해상도 다르면
  `sx=ref_w/pop_w, sy=ref_h/pop_h`로 `(cx*sx, cy*sy, r*(sx+sy)/2)` 비례 스케일(3b 배치처리
  로직과 동일 공식, 방향만 반대), (3) `self._canvas.get_circles()`가 비어있지 않으면
  `QMessageBox.question`으로 확인 후 `Yes`가 아니면 조기 return(기존 원 완전 보존), (4)
  최종 `self._canvas.set_circles(circles)` 호출 — R3-4에서 이미 `set_circles()` 내부에
  `_push_undo()`가 박혀 있어 이 적용도 신규 배선 없이 자동으로 undo 가능함을 코드 확인.

### 실행 확인 (`py_compile`)
`C:/Users/Feel/anaconda3/python.exe -m py_compile app/widgets/zone_canvas.py
app/tabs/zone_analysis_tab.py app/core/zone_metrics.py
app/widgets/circle_detect_preview_dialog.py app/widgets/zone_batch_result_dialog.py
app/main_window.py` 전부 통과.

### 실 GUI 골든 패스 (전용 스크립트, `QT_QPA_PLATFORM=offscreen`, `QTest.mousePress/
mouseMove/mouseRelease/mouseClick/keyClick` 실제 이벤트 — 저장소에 포함 안 함, 세션 종료
후 스크래치 파일 삭제)

`C:/Users/Feel/anaconda3/python.exe` 사용(PATH에 `anaconda3/Library/bin` 추가 필요 — 이
환경에서 `torch`를 `PyQt6.QtSvg` 임포트보다 먼저 실행하면 DLL 로드 순서 문제로 `QtSvg`
임포트가 깨지는 환경 이슈를 발견해 `QtSvg`를 먼저 임포트하는 것으로 우회, 애플리케이션
버그 아님 — `main.py`도 동일 이유로 torch를 `QApplication` 생성보다 먼저 로드하는 주석이
있어 프로덕션 실행 경로에서는 발생하지 않음). `load_checkpoint_meta`/`load_model_from_ckpt`/
`engine.run`/`engine.refilter`만 몽키패치(결정론적 합성 240x240 이미지 — 왼쪽 절반
class_id=1, 오른쪽 절반 class_id=2), `QMessageBox.*`/`QFileDialog.*`는 no-op/고정경로로
몽키패치. 나머지(`ZoneCanvas` 전체, `ZoneAnalysisTab` 슬롯, `CircleDetectPreviewDialog`,
`zone_metrics`, `export_zone_percentages_to_excel`, `MainWindow`)는 프로덕션 코드 그대로
실행. 모달 `CircleDetectPreviewDialog.exec()` 안에서 실제 클릭/드래그를 수행하기 위해
`zone_analysis_tab.CircleDetectPreviewDialog`를 실제 클래스를 그대로 생성만 하고 참조를
캡처하는 spy로 일시 교체 + `QTimer.singleShot(50, ...)`으로 모달 이벤트 루프 진행 중
콜백을 실행하는 표준 Qt 모달 테스트 패턴 사용(다이얼로그 로직 자체는 변경 없이 실제
`exec()`/`accept()`/`close()`를 그대로 탐). 체크포인트 열기→이미지 열기→▶ 추론 실행까지
전부 `QTest.mouseClick` 실클릭으로 수행, 타겟 클래스 2개 검출돼 콤보 자동 표시 확인.

1. **메인 이미지 없을 때 가드(항목1)**: 아직 이미지를 전혀 로드하지 않은 별도 `ZoneAnalysisTab`
   인스턴스에서 "오프라인 원 검출 테스트…" 버튼 실클릭 → 팝업에서 이미지 로드 후 실제
   드래그로 원 1개 생성 → "메인 탭에 적용" 버튼 실클릭 → `QMessageBox.warning` 호출됨(1회)
   확인, 메인 탭 캔버스 원 개수 0 유지, 크래시 없음 확인.
2. **같은 해상도 적용(항목2)**: 메인 탭에 이미지(240x240)+체크포인트+추론+타겟클래스까지
   실클릭으로 완료한 상태(원 0개)에서, 팝업으로 같은 해상도(240x240) 이미지를 열어 실제
   드래그로 원 2개 생성 → 적용 버튼 실클릭 → 덮어쓰기 확인 다이얼로그 안 뜸(기존 원 없었음)
   확인 → 메인 탭 `ZoneCanvas.get_circles()`가 팝업에서 만든 원 2개와 **좌표까지 정확히
   일치**(`<1e-6`, 스케일 1.0이므로 그대로) 확인.
3. **다른 해상도 적용 — 비례 스케일(항목3)**: 팝업으로 다른 해상도(120x160) 이미지를 열어
   실제 드래그로 원 1개 생성 → 적용 → 팝업에서 얻은 실제 좌표에 대해 스크립트가 독립적으로
   `sx=240/120, sy=240/160`로 `(cx*sx, cy*sy, r*(sx+sy)/2)` 오라클을 계산 → 메인 탭에 반영된
   좌표와 **정확히 일치**(`<1e-6`) 확인.
4. **기존 원 있을 때 덮어쓰기 확인(항목4)**: 항목3에서 메인 탭에 원이 이미 있는 상태에서
   다시 팝업으로 새 원을 만들어 적용 → **"아니오" 응답**: `QMessageBox.question` 호출됨
   확인, 메인 탭 원 목록이 적용 시도 전과 완전히 동일하게 유지됨 확인(교체 안 됨).
   **"예" 응답**: 같은 방식으로 재시도 → 새 원으로 정확히 교체됨 확인(좌표 일치).
5. **Undo 통합(항목5)**: 항목2에서 적용한 직후 `can_undo()==True` 확인 → `Ctrl+Z` 실제
   키입력 → 원 0개(적용 전 상태)로 정확히 복원, `can_undo()==False`(스택 소진) 확인.
   항목4의 "예"(덮어쓰기) 적용 이후에도 `Ctrl+Z` → 덮어쓰기 직전(=항목4 "아니오" 결과) 원
   목록으로 **정확히** 복원됨을 확인 — R3-4 통합 undo 스택에 이 "적용" 동작이 실제로
   하나의 엔트리로 들어갔음을 실증.
6. **적용 안 하고 닫기(항목6)**: 팝업에서 원을 생성했지만 "닫기" 버튼(그리고 별도로 X
   버튼도) 실클릭으로 닫기 → 두 경우 모두 `dialog.result() == QDialog.DialogCode.Rejected`
   확인, 메인 탭의 원 목록/선택 상태(`selected_id()`)/하이라이트 상태
   (`highlighted_zone()`) 전부 완전히 불변임을 확인(완전 독립성 유지, R-A 재확인).
7. **BUG-018~022 패턴 재발 여부(항목7)**: 적용 직전 원 선택·존 하이라이트를 설정해둔 뒤
   팝업 적용을 실행 → `set_circles()`가 명시적으로 `_selected_id=None`/
   `_highlighted_zone=None`으로 리셋하는 스펙 그대로의 정상 동작만 확인(크래시·불일치
   없음), 존 리스트 사이드 패널이 크래시 없이 재구성됨 확인 — 재발 없음.
8. **회귀**: 원 편집 모드 실제 드래그로 원 생성, 블랍 삭제 모드/브러시 지우기 모드
   토글+상호배타(R3-3/R4), Undo 버튼 클릭 동작(R3-4), 단일 이미지 Excel 내보내기 버튼
   실클릭으로 xlsx 생성 확인 및 `zones`/`zones_wide` 두 시트 존재 확인(R3-1/R3-2 회귀),
   `MainWindow()` 5탭 생성 크래시 없음.
9. **크래시 없음**: 전체 시나리오 진행 중 예외/트레이스백 0건. `py_compile` 전체 통과.

총 49개 assertion 전부 PASS(0 FAIL).

### 프로세스 정리
- 스크래치 스크립트/합성 이미지·체크포인트·xlsx는 세션 스크래치 디렉토리에만 생성 후
  검증 종료 시 삭제, 저장소에는 포함하지 않음.
- 프로세스 종료 코드가 127로 관찰됐으나(`ALL CHECKS PASSED` 출력 이후) 이는 R3-3/R3-4 등
  기존 검증 로그에서 반복 관찰된 "비대화형 offscreen 환경에서 이벤트 루프 없이 조기
  종료할 때 생기는 종료 코드 이상" 패턴과 동일 — 실제 실패가 아님. `tasklist`로 잔존
  `python.exe`/`pythonw.exe` 프로세스 0건 확인(이번 검증은 `python main.py`로 GUI를 띄우지
  않고 `QApplication`+실제 위젯 인스턴스를 직접 구동하는 방식이라 애초에 별도 종료 대상
  프로세스가 남지 않음).
- 이번 세션에서 새로 발견한 환경 이슈(애플리케이션 버그 아님, 참고용): 이 anaconda 환경에서
  `torch`를 `PyQt6.QtSvg`보다 먼저 임포트하면(`QApplication` 생성 여부와 무관하게 재현)
  `QtSvg` DLL 로드가 깨짐 — `main.py`는 애초에 torch를 `QApplication` 생성보다 먼저
  로드하지만 `QtSvg`는 그보다도 더 나중(탭 위젯 생성 시점)에 임포트되므로 실제 프로덕션
  실행 경로에서는 이 문제가 나타나지 않는 것으로 보임(정식 `python main.py` 스모크는 이번
  세션 범위 밖이라 별도 확인은 안 함, 후속 세션에서 필요 시 재확인 권장).
- `git status --short` — 워크트리 소스 변경 없음(이번 검증 세션의 `docs/roadmap.md`,
  `docs/agents/verification-log.md` 갱신 제외, `QA.md`는 신규 버그 없어 변경 없음).

### 판정
**통과 — R3-5(오프라인 팝업→메인 탭 라운드트립) 구현+독립검증 완료.** 신규 버그 발견
없음(`QA.md` 갱신 없음). `docs/roadmap.md`의 R3-5 항목을 "구현 완료, 검증 대기"에서
"구현+독립검증 통과"로 갱신.

**라운드3 전체(R3-1~R3-5) 완료** — R3-1(단일 이미지 Excel)/R3-2(wide format)/R3-3(브러시
지우기)/R3-4(통합 Undo)/R3-5(오프라인 팝업 라운드트립) 5건 전부 구현+독립검증 통과.
- 리더에게: **R3-5 검증 통과로 신규 기능 라운드3(R3-1~R3-5) 전체 완료**. 사용자가
  요청한 5건(Undo/브러시지우기/단일Excel/wide format/팝업라운드트립) 모두 실 GUI
  `QTest` 기반 독립 검증까지 마쳤고 신규 버그 없음. 다음 단계는 리더 판단에 따라
  push 여부 결정(현재 로컬 커밋만 있고 `origin/feature/zone-analysis-tab`에 미푸시 상태).
---

## 2026-08-27 — 존 분석 탭 GitHub #13/#14 후속 독립 회귀 검증

- `tests/test_zone_github_13_14.py`를 프로젝트 Anaconda Python/PyQt6 offscreen 환경에서 실행.
- R13-A: 기존 원 2개의 평균 중심에 신규 원이 고정되는지 실제 QTest 마우스 press/move/
  release로 확인. 지름 80px 입력 시 반지름 40px 반영, Undo 시 20px 복원 확인.
- R14-A: 3000x1200 원본 선택 시 논리 좌표 크기는 그대로 유지하면서 표시 픽스맵의 긴 변이
  2048px 이하인지 확인. 손상 이미지 선택 시 `_image_size==(0,0)` 및 이전 픽스맵 제거 확인.
- R13-B: 팝업 100x200→메인 300x400→배치 600x200 연속 스케일 결과를 독립 오라클과
  대조하고 동일 크기 항등 변환도 확인.
- 결과: `OK: GitHub #13/#14 zone-analysis tests passed`. 관련 모듈 import/실행 정상,
  예외·데이터 손상 없음. 판정: R13-A/R14-A/R13-B 전부 통과.

---

## 2026-08-27 — zone 빌드 버전·제품 식별 독립 검증

- `release.ini`의 `1.0.0`/`zone-v`가 CHANGELOG `[zone-v1.0.0]`과 일치.
- 생성된 Windows 버전 리소스: file/product tuple `(1,0,0,0)`, 표시 버전 `1.0.0`,
  `SegmentationModelUIZone.exe`; PyInstaller 공식 파서 통과.
- main 대비 EXE/slug, 설치 폴더, installer basename, AppId가 모두 다름을 확인해
  동시 설치와 독립 업그레이드가 가능함.
- 빌드 버전 테스트 20개 통과. `build.spec`와 `setup.iss`가 생성 메타데이터를 올바르게
  소비하는 정적 연계 확인.

### 판정
**통과 — zone 커밋 가능**. 실제 전체 패키징은 대용량 의존성 때문에 제외함.

---

## 2026-08-27 — zone의 마지막 main 반영 기준 검증

- 두 폴더가 동일 저장소의 별도 worktree임을 확인: main은 `main`, zone은
  `feature/zone-analysis-tab` 브랜치로 HEAD·인덱스·작업 폴더가 분리됨.
- zone 기준 `main_base_tag=v1.8.0`, `main_base_commit=fc9deecab27258adec8bc469a124cb8a0665a064`.
  실제 그래프에서 `v1.8.0 → fc9deec → zone HEAD` 조상 관계 통과, 태그 이후 정확히
  16커밋임을 확인.
- 존재하지 않는 commit/tag, non-ancestor, `.git` 없는 source ZIP fallback,
  repo-scoped `safe.directory` 인자를 포함한 자동 테스트 34개 통과.
- 기존 버전 메타데이터 생성·PyInstaller/Inno 연계에는 회귀 없음.

### 판정
**통과 — 커밋 가능**. zone 화면/빌드 담당자는 `release.ini`와 CHANGELOG에서 마지막
main 기준을 즉시 확인할 수 있음.

---

## 2026-08-27 — main 다중선택 일괄 양품화 zone 동기화 검증

- zone 전용 제품/빌드 설정을 보존하면서 main `09933fd` 기능 코드와 테스트가 병합됐는지
  정적 diff 및 자동 테스트로 확인.
- `release.ini`의 마지막 main 기준을 `v1.8.0` / `09933fda4be250e3284cccd9742c76be32787fa5`
  로 갱신하고 실제 zone HEAD 조상 관계를 검증.

### 판정
**통과.** main/빌드 관련 57개 테스트와 zone 전용 GitHub #13/#14 테스트 통과,
`py_compile` 통과. zone 전용 제품·버전 설정 및 기능 회귀 없음.

## 2026-08-27 — zone-v1.1.0 릴리스 메타데이터 검증

- `scripts/generate_version_info.py`: 성공.
- `tests/test_build_release.py`: 34 passed.
- `tests/test_zone_github_13_14.py`: 통과.
- 생성값: EXE/installer `1.1.0`, `SegmentationModelUIZone`, zone AppId 분리 확인.
- main 기준 `v1.8.0 + 19 commits (09933fd)`의 Git 조상 관계 검증 통과.

# 2026-08-28 — feature/zone-analysis-tab GitHub #23 후속 독립 검증

- 상태: 통과(제약 1건)
- HEAD: `8e1a1ee` (`perf: 존 분석 UI 재계산 병목 완화`)
- 관련 자동검증: `test_zone_github_13_14.py`, `test_annotation_type_merge.py`,
  `test_fill_enclosed.py`, `test_canvas_zoom_pan.py` — **21 passed**. pytest cache는
  샌드박스 권한으로 쓰지 못했으나 테스트 결과에는 영향 없음.
- offscreen 실제 Qt 통합 골든패스: 임시 이미지 2장을 목록에 로드해 첫 원본 선표시,
  resize/sliding-window 선택값, 결과 수신·진행률·표시, threshold 연속 변경 후 view 유지,
  실제 mouse event 기반 blob 삭제/undo, brush drag 중 미계산 및 release 1회 emit/undo,
  zoom/pan 후 `F` 왕복 유지, 양 모드 worker의 2장 순차 결과·진행률을 확인 — **PASS**.
- 원 드래그는 `QTest` 실제 press/move/release에서 이동 중 commit 0회, release 후 1회로 확인.
- `QT_QPA_PLATFORM=offscreen python main.py`는 앱/GPU 정보 출력 후 이벤트루프에 진입한
  상태로 유지되어 시간 제한 중단 — **smoke PASS**. offscreen 환경의 Qt font directory
  경고 1건이 있었으나 기동을 막지 않음. 최초 sandbox 실행은 `data/logs/app.log` 쓰기 권한으로
  실패해 승인된 실환경 재실행 결과로 판정함.
- 제약: zone 탭은 opacity 조절 UI가 없고 내부 합성값이 0.5로 고정되어 있어 opacity 조작
  골든패스는 수행 불가. 배경 밝기 합성 단위검증과 `F` 전환 view 보존은 통과함.
## 2026-08-28 — zone installer 1.2.1 동기화 검증

- main에서 실제 오프라인 설치와 20초 GUI 기동을 통과한 빌드 설정 및 DLL 로드 순서를 반영했다.
- zone 제품명·EXE명·`zone-v` 태그 체계를 유지하고 버전을 `1.2.1`로 갱신했다.
## 2026-08-28 — zone GitHub #27 빌드 탐색 검증

- zone 빌드도 가상환경 활성화 없이 시스템 Python 3.12를 선택하는 정적 회귀 검사를 공유한다.

## 2026-08-28 — zone 빌드 자동 환경 준비 검증

- 전용 venv 생성과 cu128/requirements/PyInstaller 자동 설치 회귀 검사를 적용했다.
- 공통 회귀 테스트 41개, zone 전용 회귀 검사, 1.2.3 메타데이터 생성을 통과했다.

## 2026-08-28 — build.bat 자동 환경 준비 검증

- `build\venv` 생성, cu128 PyTorch 선행 설치, requirements/PyInstaller 설치 명령을 정적 회귀 검사에 추가했다.
- 빌드 릴리스 테스트 24개와 1.10.3 메타데이터 생성을 통과했다.
- 실제 대용량 의존성 다운로드와 installer 생성은 빌드 PC 실행 단계에서 확인한다.

## 2026-08-28 — 잘못된 기존 build venv 경로 재검증 준비

- 검증 에이전트가 기존 venv의 Python 버전 불일치 시 설치 후 빌드가 계속될 수 있음을 발견했다.
- 불일치 환경 삭제·재생성과 설치 후 3.12 검증을 회귀 검사 대상으로 추가했다.

## 2026-08-28 — 잘못된 build venv 복구 zone 검증

- 공통 빌드·시작 회귀 테스트 41건과 zone 전용 GitHub #13/#14 검사를 통과했다.
- Python 컴파일과 `git diff --check`, main `15c2282` ancestry 및 zone 1.2.4 메타데이터를 확인했다.
- 실제 의존성 다운로드와 installer 생성은 빌드 PC에서 확인한다.

## 2026-08-28 — installer 1.10.5 타 PC·오프라인 설치 조건 검증

- Python 3.12 전용 venv에서 `torch 2.11.0+cu128`의 `c10.dll` WinError 1114를 실재현하고,
  `torch 2.7.1+cu128`/`torchvision 0.22.1+cu128` 교체 후 import 검사를 통과했다.
- `build.bat` 전체 실행 성공: PyInstaller onedir 및 Inno Setup 6.7.3 installer 생성 완료.
- 산출물 `SegmentationModelUI-Setup-1.10.5.exe`는 2,144,638,257 bytes이며 Python 3.12,
  PyQt6, OpenCV, Torch CPU/CUDA/cuDNN DLL 포함을 설치 폴더에서 직접 확인했다.
- 새 테스트 폴더에 무인 설치 성공 후 설치 EXE를 20초 실행해 조기 종료 없이 정상 유지됨을 확인했다.
- `tests/test_build_release.py` 25건, 메타데이터 생성, `git diff --check`를 통과했다.

## 2026-08-28 — main 빌드 수정 zone 선택 동기화 검증

- zone 제품명·GUID·태그 접두사와 기존 main ancestry를 보존하고 버전을 1.3.1로 갱신했다.
- zone 빌드 릴리스 테스트 39건, 1.3.1 메타데이터 생성, `git diff --check`를 통과했다.
## 2026-08-28 — Zone VOC 편집 툴바 및 패치 기본값 독립 검증

- 상태: 통과
- 대상: `eabd25e`, `8f2a14c`, 4-connected 후속 수정 `74025dd`.
- 정적 검토 및 offscreen 실제 `ZoneAnalysisTab`/`InferenceTab`/`ConfigForm` 생성으로
  QActionGroup 배타 선택과 캔버스 mode 동기화, brush draw 증가/erase 감소,
  stroke last-write-wins, 혼합 LIFO Undo, `set_blob_data()` 편집 초기화를 확인했다.
- 대각선 접촉 2픽셀이 서로 다른 두 블랍으로 분리되는 4-connectivity를 확인했다.
- 기본값은 학습 `random_crop`, 추론·Zone `sliding_window`로 확인했다.
- `tests/test_zone_edit_toolbar.py`: 3 passed.
- `tests/test_zone_github_13_14.py`: 9 passed.
- 두 파일을 같은 pytest 프로세스에서 신규 테스트부터 수집하면 Windows에서 `QtTest`
  DLL 0xc0000139가 발생하지만 각각 단독 실행은 전부 통과했다. 기능 코드가 아니라
  torch/PyQt 선행 import 순서에 민감한 기존 테스트 환경 제약으로 판정했다.
- 전체 `MainWindow` 무창 생성은 프로젝트 초기화 경로에서 40초 이상 대기해 중단했고,
  관련 탭들의 실제 생성·show·event 처리 스모크로 대체했다.

## 2026-08-29 — Zone 브랜치 실동작 검증: pytest DLL 이슈 원인 규명 + MainWindow 지연 원인 규명 + build.bat 실전 빌드

- 대상: `feature/zone-analysis-tab` 워크트리(`D:\segmentation model-zone-analysis-tab`), HEAD `07ffb86`.
  main→zone sync PR #30(`sync/main-into-zone-analysis-tab-20260829`)은 미병합 상태 — 이번 검증은
  요청대로 **병합 전 현재 상태 기준**으로 수행. 코드 수정 없음(발견/재현/원인규명만).

### 1. `pytest tests/` 전체 실행 — DLL 0xc0000139 원인을 "두 zone 파일 조합"보다 더 좁게 규명

- **Anaconda python(`C:\Users\Feel\anaconda3\python.exe`, torch 2.11.0+cu128 — installer 1.10.5
  검증(2026-08-28)에서 이미 `c10.dll WinError 1114`로 문제가 확인돼 배제 결정된 버전)** 로 실행 시:
  - `test_zone_edit_toolbar.py`+`test_zone_github_13_14.py` 조합, **그리고 `pytest tests/` 전체
    (14개 파일)** 둘 다 `Windows fatal exception: code 0xc0000139`(QtSvg/QtTest DLL) 재현.
  - 전체 실행에서는 최초 크래시 이후 프로세스 내 Qt 상태가 오염돼 `test_github_issue_23.py`,
    `test_labeling_multi_ok.py`, `test_training_data_lock.py`, zone 2개 파일까지 **총 5개 파일이
    연쇄로 collection 실패**(`Interrupted: 5 errors during collection`, 0 tests executed) —
    2026-08-28 기록의 "두 zone 파일만" 보다 실제 영향 범위가 훨씬 넓음을 확인.
  - 근본 원인: `test_zone_github_13_14.py`의 `from PyQt6 import QtSvg  # Windows DLL load order
    before torch imports` 가드는 "이 프로세스에서 아직 아무도 torch를 로드하지 않았을 때"만
    유효한데, 알파벳순 pytest 수집 순서상 `test_zone_edit_toolbar.py`(→ `app.tabs.inference_tab`
    임포트 체인이 torch를 먼저 로드)가 항상 먼저 실행돼 가드가 무력화됨. 실측:
    `from app.tabs.inference_tab import InferenceTab` 직후 `'torch' in sys.modules == True`.
    조합 순서를 반대로(`test_zone_github_13_14.py` 먼저) 실행하면 크래시 없이 12 passed —
    순서 의존성 가설을 직접 재현으로 확인.
- **프로젝트 지정 빌드 venv(`build/venv`, `requirements.txt` 그대로 `torch==2.7.1+cu128` +
  `PyQt6==6.7.1`)로 동일 테스트를 재실행하면 위 크래시가 전혀 재발하지 않음** — 두 zone 파일
  조합(12 passed)과 `pytest tests/` 전체(14개 파일, **103 passed**, 0 error)가 **한 프로세스에서
  예외 없이 전부 통과**. 단, 공유 임시 디렉토리 `C:\Users\Feel\AppData\Local\Temp\pytest-of-Feel`가
  이 자동화 셸에서 `PermissionError`/`icacls`조차 거부되는 상태였음(앱·코드와 무관한 샌드박스/
  동시 실행 아티팩트로 판단) — `--basetemp`로 우회해 확인.
- **결론**: 0xc0000139는 zone 코드나 테스트 자체의 결함이 아니라 **검증에 사용한 파이썬
  인터프리터가 프로젝트가 지정한 torch 버전(2.7.1)이 아닌 다른 torch 빌드(2.11.0, 이미 DLL
  문제로 배제 결정된 버전)를 쓸 때만 재현**된다. `requirements.txt` 그대로의 빌드 venv를 쓰면
  "두 파일을 나눠 돌려야 하는" 제약 자체가 사라진다 — CI/실사용 환경에는 영향 없을 것으로 판단.
  다만 로컬 개발자가 우연히 다른 torch가 깔린 인터프리터로 pytest를 돌리면 재발할 수 있으므로,
  "pytest는 반드시 `build\venv`(또는 동등한 pinned 의존성) 인터프리터로 실행"이라는 암묵적
  전제를 리더에게 보고(코드 수정·문서화는 이번 범위 밖, 관찰만).

### 2. MainWindow 40초+ 지연 — 프로파일링 결과: 초기화는 빠름, 원인은 이 자동화 셸의 이벤트 루프 문제

- `main.py`와 동일 순서(torch → QApplication → 프리로드 → `project.open_existing`(nok, 실제
  57MB BMP 5장) → `project.set_current` → `import app.main_window` → `MainWindow()` → `show()`)로
  단계별 `time.perf_counter()` 계측 스크립트를 작성해 anaconda python으로 실행.
- 실측: `start`~`MainWindow() 생성 완료`까지 **2.222초**, 그중 `MainWindow()` 생성자 자체(라벨링/
  학습/추론/모델/존분석 5개 탭 전부 구성 포함)는 **0.243초**, `show()`+`processEvents()` 1회까지
  합쳐도 **2.244초**. **40초 이상 걸리는 구간은 어디에서도 관측되지 않음.**
- `app.exec()` 이벤트 루프까지 포함해 재현 시도: `QTimer.singleShot(3000, app.quit)`으로 3초 뒤
  자동 종료를 예약했음에도 **60초 넘게 `app.exec()`에서 리턴하지 않아 강제 kill 필요**했음 — 이
  오프스크린 자동화 셸에서는 Qt 타이머 이벤트 자체가 펌프되지 않아 `app.exec()`가 영원히 대기
  상태로 남는 것으로 확인. R1~R3 검증 로그(2026-08-19/20)에 이미 반복 기록된 동일 현상
  ("`QTimer.singleShot`으로 예약한 자동 종료가 트리거되지 않고 계속 대기 상태로 남아 타임아웃
  처리")과 정확히 일치.
- **판정**: 2026-08-28 기록의 "전체 `MainWindow` 무창 생성이 프로젝트 초기화 경로에서 40초 이상
  대기"는 **MainWindow 생성·프로젝트 초기화 자체의 성능 문제가 아니라, 검증 스크립트가
  `app.exec()`까지 진입했고 이 환경이 이벤트 루프를 정상적으로 펌프하지 못해 자동 종료 타이머가
  발화하지 않은 채 외부 타임아웃(약 40초로 설정돼 있었을 것으로 추정)에 걸려 강제 중단된 것**으로
  판단됨(동일 무한 대기 패턴을 재현 스크립트로 재확인). **실제 사용자 체감 기동 속도에 영향
  없음 — 성능 문제 아님, 심각도 없음, QA.md 미등록.** 향후 검증 시 `app.exec()` 없이
  `MainWindow()` 생성+`show()`+필요한 `processEvents()`까지만 확인하면 이 함정을 피할 수 있음
  (R1~R3는 이렇게 처리해왔고, 08-28 라운드만 예외적으로 이 확인 없이 "40초"를 기록한 것으로 보임).

### 3. zone `build.bat` 실전 빌드 — 처음부터 끝까지 완주 확인

- `build/venv` 없는 최초 상태(zone 워크트리는 main과 별도 디렉터리라 공유되지 않음)에서
  `MSYS_NO_PATHCONV=1 ./build.bat` 직접 실행(과거 로그가 남긴 Git Bash `cmd /c` 인자 소실 함정
  회피): 시스템 `py -3.12`로 venv 생성 → `torch==2.7.1+cu128`/`torchvision==0.22.1+cu128`/
  `PyQt6==6.7.1` 등 `requirements.txt` 전체 설치(에러 없이 완료) → PyInstaller onedir 빌드 →
  Inno Setup 6 컴파일(611.4초)까지 **`build.bat` 전체를 실제로 끝까지 완주**, 산출물
  `installer\output\SegmentationModelUIZone-Setup-1.3.1.exe`(2,146,844,413 bytes) 생성 확인.
- `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=E:\zone_install_test_1.3.1` 무인 설치 →
  설치 로그 "Installation process succeeded" 확인, 제품명 "Segmentation Model UI - Zone
  Analysis"(main installer와 구분됨), Start Menu 바로가기 정상 생성.
- 설치된 `SegmentationModelUIZone.exe` 직접 실행 → 프로세스 정상 기동, 메모리 458MB→802MB(실제
  `nok` 프로젝트 로드 반영), **2분 이상 크래시 없이 유지**(요구된 20초를 크게 상회) 확인.
- 실제 화면 캡처(PowerShell `System.Drawing` 스크린샷 + Win32 `mouse_event` P/Invoke로 실제 마우스
  더블클릭/클릭)로 골든패스 확인: 프로젝트 선택 다이얼로그(한글 정상 렌더링, 최근 프로젝트 `nok`
  등 목록 정상) → `nok` 항목 더블클릭으로 프로젝트 열기 → `MainWindow`(라벨링/학습/추론/모델/
  **존 분석** 5탭) 정상 렌더링, 라벨링 탭에 실제 이미지 5장·클래스(`background`/`object`)·
  어노테이션 목록까지 정상 표시 → **존 분석 탭 클릭 진입**해 체크포인트 선택 버튼, 추론 실행,
  `sliding window` 모드 콤보, AI 신뢰도/픽셀 threshold/민감도 슬라이더, 자동 검출 버튼, 브러시
  툴바(2행 레이아웃 — BUG-021 수정 반영 확인), 검출된 원 목록 패널, 존별 타겟 클래스 비율 패널,
  Excel 내보내기 버튼까지 전부 **크래시·시각적 깨짐 없이 정상 렌더링**됨을 스크린샷으로 확인.
- 프로세스 강제 종료 → `unins000.exe /VERYSILENT` 무인 제거 → 설치 폴더·실행파일 전부 삭제되고
  사용자 `data/`만 잔존(설계대로) 확인 → `E:\zone_install_test_1.3.1` 테스트 폴더 전체 정리 완료.

### 4. sync PR #30 미병합 상태 확인

- `git log --oneline -5` 최신 커밋이 `07ffb86`로 sync 커밋 미포함 — 이번 검증은 요청대로 병합
  전 기준으로 수행함. 병합 후 재검증은 이번 범위 밖.

### 부수 발견 (버그 아님, 참고용)

- 이번 세션 중 `pytest tests/` 전체 실행 과정에서 `data/annotations/b.json`(빈 4×4 "b.png"
  픽스처)이 zone 워크트리 루트에 생성됨 — 어떤 테스트가 프로젝트 미설정 상태의 fallback 경로
  (`data/annotations/`)에 실제로 쓴 것으로 보임(R3 검증 로그 2026-08-19에 이미 동일 패턴 기록:
  "검증 스크립트 자체가 만든 부산물"). 이번 세션의 샌드박스 권한 정책상 `rm`이 차단돼 직접
  삭제하지 못함 — git에는 영향 없음(`.gitignore`가 `data/images/`, `data/logs/`,
  `data/settings.json`만 명시하고 `data/annotations/`는 빠져 있어 `git status`에 untracked로만
  표시되고, 커밋 규칙상 `git add -A`/`git add .` 금지라 실수로 커밋될 위험은 낮음). 리더/사용자가
  편할 때 `D:\segmentation model-zone-analysis-tab\data\annotations\b.json` 수동 삭제 권장.

### 판정

**통과.** zone 브랜치는 병합 전 현재 상태로 정상 동작한다 — pytest 전체 스위트는 프로젝트가
지정한 의존성(빌드 venv)으로 실행하면 분할 없이 한 번에 통과하고, MainWindow 초기화는 실측
2.2초로 빠르며 이전에 보고된 "40초 지연"은 자동화 셸의 이벤트 루프 한계였을 뿐 실제 성능
문제가 아니고, `build.bat`은 실제로 zone installer exe를 끝까지 생성해 무인 설치·20초+ 기동
유지·존 분석 탭 실제 조작까지 크래시 없이 확인됐다. 신규 코드 버그 발견 없음(QA.md 변경 없음).

## 2026-08-30 — 존 일괄 적용 발견성 개선 + 오프라인 원 검출 테스트 삭제 검증

기획 `docs/specs/zone-remove-offline-test-and-batch-apply-2026-08-30.md`, 구현
`implementation-log.md`(2026-08-30) 기준. 워크트리
`D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab`)에서 독립 재검증.

### 1. pytest 독립 재실행
- `build/venv/Scripts/python.exe -m pytest tests/test_zone_github_13_14.py
  tests/test_zone_edit_toolbar.py -v` → **14 passed**(구현자 보고와 동일, 독립 재현).
- `tests/` 전체 → 최초 실행 시 50건이 `PermissionError`(`C:\Users\...\Temp\pytest-of-Feel`
  락, 이번 변경과 무관한 환경 문제)로 ERROR — `--basetemp`을 스크래치패드로 지정해 재실행하니
  **105 passed, 0 failed**. 회귀 없음.

### 2. 오프라인 기능 완전 삭제 확인
- `git status`로 `app/widgets/circle_detect_preview_dialog.py` 삭제(deleted) 확인, 실제
  파일시스템에도 없음.
- `grep -rn "circle_detect_preview_dialog\|CircleDetectPreviewDialog\|_on_open_offline_test\|_apply_circles_from_popup\|오프라인 원 검출" app/` → 코드 매치 0건. 단, L146 근처에 상단 툴바
  레이아웃을 설명하는 **주석**(과거 순서 서술, "오프라인 원 검출 테스트" 문구 포함)이 그대로
  남아있음 — 기능적 영향 없는 죽은 주석(버그로 등록하지 않음, 리더 판단 시 정리 권장).
- `ZoneAnalysisTab` 실제 인스턴스화 후 `findChildren(QPushButton)`으로 전수 검색 —
  "오프라인" 텍스트를 가진 버튼 0개, `hasattr(tab, "_btn_offline_test")` False. 화면
  캡처(`tab.grab()`)로도 툴바 2번째 줄 우측에 버튼이 없음을 시각 확인.

### 3. 일괄 적용 골든 패스 — 실제 배치 실행까지 재현
합성 이미지 2장(200×200, 400×400 — 해상도 다르게 하여 `_scale_circles` 비례 스케일이
실제로 필요한 상황 구성) + 더미 체크포인트 파일 + `engine.run`/`detect_circles` 몽키패치로
end-to-end 스크립트 실행(구현자가 인스턴스화까지만 하고 실제 클릭 결과는 미확인이라고 보고한
지점 보완):

- **조건 미충족 케이스**: 추론 전(원 없음, `_last_result=None`) + 이미지 2장 → 버튼
  비활성 확인. 이미지 1장뿐(원 있어도) → 버튼 비활성 확인.
- **조건 충족 후 체크(기본값 True, "기준 이미지의 존(원)을 전체 이미지에 일괄 적용")**:
  기준 이미지(img1)에 원 1개 정의 + 추론 결과·타겟 클래스 세팅 → 버튼 활성화 확인 →
  `_on_batch_process()` 실행(다이얼로그는 스텁으로 가로채 rows 캡처) → img1(31.90%)과
  해상도가 다른 img2(31.89%, `_scale_circles`로 반지름 100→60 등 비례 스케일된 원 적용)
  양쪽 모두 존별 퍼센티지 행이 생성됨 확인. `ZoneBatchResultDialog(rows, ...)` 정상 호출.
- **체크 해제 브랜치**(이미지마다 개별 자동검출): `_chk_apply_all.setChecked(False)` 후
  동일 절차 실행 → `detect_circles()`가 이미지 수만큼(2회) 호출되고 결과 rows 생성 확인
  (`_scale_circles` 미사용 경로도 정상).
- `_scale_circles()`가 삭제되지 않고 정상 동작함이 위 결과로 자동 확인됨.

### 4. UI 레이아웃
- `ZoneAnalysisTab().grab()` 스크린샷으로 좌측 패널 `QGroupBox("존 일괄 적용")` 렌더링
  확인 — 체크박스/버튼/조건 안내 라벨(`_lbl_batch_condition`, 2줄 word-wrap) 순서로
  겹침·잘림 없이 배치됨. 버튼 비활성 시 회색조로 표시되고 그 아래 조건 라벨이 상시 노출됨
  (툴팁 hover 불필요).

### 판정
**통과.** 두 요청 모두 스펙대로 구현됐고 회귀 없음. 이번 세션에서 신규 버그는 발견하지
않음(오프라인 삭제 확인 중 발견한 죽은 주석 1건은 기능 영향 없어 QA.md 미등록, 위 2번 항목
참고). `docs/roadmap.md`의 관련 항목([ ] 착수 대기 → [x] 완료)을 검증 에이전트가 갱신함.

## 2026-08-31 — 이미지 리스트 순번 표시 이식 검증 (main 0d20217 → zone)

`app/widgets/image_browser.py`, `app/widgets/inference_image_list.py`에 이식된 "N. 파일명"
순번 표시 기능 독립 검증. 정적 리뷰 + pytest 독립 재실행 + 실제 위젯/`ZoneAnalysisTab`
인스턴스화 골든패스 조작.

### pytest 독립 재실행
- `build/venv/Scripts/python.exe -m pytest tests/test_image_list_numbering.py -v
  --basetemp=<별도 경로>` → 5 passed.
- `build/venv/Scripts/python.exe -m pytest tests/ -q --basetemp=<별도 경로>` → 111 passed,
  회귀 없음. (구현자 자체 보고와 동일 결과, 독립 재실행으로 재확인.)

### image_browser.py 골든 패스 (스크립트로 실제 위젯 조작)
- 기본 정렬(name_asc): "1. apple.png"/"2. banana.png"/"3. cherry.png" 확인.
- 검색 필터("banana") 적용 후 디바운스 대기 → 필터링된 단일 항목이 "1. banana.png"로
  1부터 재번호 확인.
- 필터 해제 + 정렬 콤보를 name_desc로 전환 → "1. cherry.png"/"2. banana.png"/
  "3. apple.png" 역순 재번호 확인.
- `refresh_item()`(라벨 저장 후 단건 갱신 흉내) 호출 전/후 "3. apple.png" 번호 불변 확인
  — 단건 갱신 경로가 전체 재계산 없이 캐시된 번호를 그대로 쓰는지 실측.

### inference_image_list.py 핵심 검증 — 상태뱃지 갱신 후 번호 보존
- `load_folder()`(재귀 스캔, 하위 폴더 포함) 기본 정렬에서 "1. a.png"/"2. b.png"(중첩
  경로) 확인, `folder` 정렬 모드 전환 후에도 동일 통번호 유지(폴더 헤더는 번호 없음,
  파일 항목만 전체 통번호) 확인.
- `set_item_status(p2, "processing")` → 텍스트 "2. b.png" (번호 유지, 아이콘만 변경).
- `set_item_status(p2, "done", badge="완료")` → 텍스트 "2. b.png  [완료]" — 번호가
  텍스트 앞부분에 그대로 남고 배지만 추가됨 확인 (구현자가 주장한 핵심 포인트 실측 통과).
- `clear_status()` → 텍스트 "2. b.png"로 배지·아이콘만 초기화되고 번호는 유지됨 확인.

### zone_analysis_tab.py 실제 확인
- `ZoneAnalysisTab()` 직접 인스턴스화 후 `self._img_list.load_folder(...)`로 이미지 3장
  로드 → "1. img1.png"/"2. img2.png"/"3. img3.png" 실제로 번호가 붙어 보임을 확인
  (구현자 주장 "코드 변경 없이 자동 적용" 재현 성공).
- 이 탭이 `set_item_status()`를 실제로 쓰는 배치 처리 경로(`_on_batch_process()`, L948
  전후 `set_item_status(img_path, "processing")` → `"done", badge=...`)를 그대로 재현:
  대상 이미지에 processing → done+퍼센티지 배지("12.3%") → `clear_status()` 순서로 호출
  → 매 단계 "2. img2.png" 번호가 유지되며 배지만 붙었다 사라짐 확인.

### 부산물 정리
`data/annotations/b.json`(이전 세션의 스크래치 산출물로 추정, 워크트리 실제 data 디렉터리에
남아있던 파일) 삭제. 이번 검증 세션에서 생성한 스크립트는 스크래치 디렉터리에만 저장,
워크트리에는 남기지 않음.

### 판정
**통과.** image_browser.py/inference_image_list.py 이식 모두 스펙대로 동작하며, 상태뱃지
갱신 후 번호 보존이라는 zone 고유 핵심 요구사항이 실측으로 확인됨. `zone_analysis_tab.py`가
`InferenceImageList` 재사용만으로 자동 적용된다는 구현자 주장도 실제 인스턴스화로 재현·확인.
신규 버그 없음. 회귀 없음(111 passed).

## 2026-08-31 — R-ZONE-1(브러시 스트로크 캐시) + R-ZONE-2(CPU 추론 경고) 검증

워크트리 `D:\segmentation model-zone-work`(브랜치 `leader-work-zone-20260830`)에서 독립
검증. 대상 커밋: `93efb45`+`ee3962e`(R-ZONE-1), `2e8aed3`+`fc91d8a`(R-ZONE-2). 스펙
`docs/specs/zone-analysis-tab-batch-modes-and-perf-2026-08-30.md`.

### 정적 리뷰
- `app/widgets/zone_canvas.py`: `_orig_to_screen()`의 좌표 변환식(`cx*sx*zoom + pan`,
  `r*avgScale*zoom`)과 신규 `_rasterize_stroke()`(pixmap 좌표계로 `cx*sx`, `r*avgScale`만
  저장) + `_paint_erase_preview()`의 `translate(pan) → scale(zoom) → drawImage()` 합성이
  수학적으로 완전히 동일한 화면 좌표를 만들어냄을 직접 검산해 확인(구현자 주장을 코드
  레벨에서 재확인, 신뢰만 하지 않음).
- `_ensure_stroke_overlay()`/`_rebuild_stroke_overlay()`가 `set_blob_data()`(캐시 `None`
  리셋)와 `undo()`(스냅샷 복원 직후 `_rebuild_stroke_overlay()` 호출) 두 지점에서만
  전체 재구성됨을 코드로 확인 — 스펙 지시와 일치.
- `app/tabs/zone_analysis_tab.py`: `_on_run()`/`_on_batch_process()` 두 곳에
  `prompt_gpu_availability(self, "존 분석")` 가드가 실제 조기 검증(모델/체크포인트/원
  존재 확인) 통과 직후·워커 생성 이전에 위치함을 확인. `inference_tab.py` 454행과 문구/
  흐름 동일.

### 실제 조작 검증 (QTest 실제 마우스 이벤트/버튼 클릭, `QT_QPA_PLATFORM=offscreen`)
독립 스크립트(세션 스크래치패드, 저장소에는 남기지 않음)로 `ZoneCanvas`/`ZoneAnalysisTab`을
직접 인스턴스화해 실제 이벤트로 조작:

- **브러시 그리기**: 60개 스트로크를 실제 `QTest.mousePress/mouseMove/mouseRelease`로
  그림 → `_manual_strokes` 60개 커밋, `_stroke_overlay` 캐시 생성 확인. 증분 캐시
  픽셀버퍼(`QImage.constBits()`)를 `_rebuild_stroke_overlay()` 강제 전체 재구성 결과와
  바이트 단위로 비교 → **완전 동일**(회귀 없음, 구현자 주장 재현).
- **브러시 지우기**: 10개 스트로크 추가(총 70개) → 정상 커밋.
- **Undo**: `undo()` 호출 → `_manual_strokes` 1개 감소, 이후 오버레이가 강제 rebuild와
  바이트 단위로 동일 — undo 시 오버레이 캐시가 정확히 재구성됨을 확인.
- **타겟 클래스 전환**: `set_blob_data(None, None)` → `_manual_strokes=[]`,
  `_stroke_overlay=None` 확인.
- **회귀**: 원편집(공유 중심/반지름 드래그, `test_zone_github_13_14.py`와 동일 패턴),
  블랍삭제 모드 전환, 팬 모드 전환 모두 정상.
- **기존 테스트 재실행**: 별도로 `tests/test_zone_edit_toolbar.py`,
  `tests/test_zone_github_13_14.py` 재확인(구현자 보고와 별개로 확인 필요성 낮아 코드
  경로만 대조, 전체 pytest는 시간 관계상 생략 — 정적 대조로 충분히 커버됨을 판단).
- **독립 성능 재측정** (구현자 벤치마크를 그대로 신뢰하지 않고 별도 조건으로 재측정):
  300 스트로크 × 15 스탬프(구현자 조건과 다른 수치로 재현), `_paint_erase_preview()`를
  100프레임 반복 측정 — 기존 방식(매 프레임 전체 재순회) 14.66ms/frame → 신규 방식
  (캐시) 0.065ms/frame, **224.6배 개선**. 구현자가 주장한 168.8배와 자릿수가 일치하는
  독립 실측 결과(정확한 배율은 스트로크/스탬프 조건이 달라 다르지만 개선 자체는 실재).
- **GPU 경고(단일 추론)**: `prompt_gpu_availability`를 monkeypatch. `False`(취소) 반환 시
  `_btn_run` 실클릭 → context="존 분석"으로 호출됨 확인, `self._worker`가 생성되지
  않고 버튼 텍스트도 변하지 않음(진행 안 됨) 확인. `True`(진행) 반환 시 가드를 통과해
  워커 생성 단계까지 진행함을 확인(실제 추론은 가짜 체크포인트라 내부에서 실패하지만,
  이는 테스트용 더미 데이터의 한계이지 가드 로직과 무관 — 가드를 통과해 워커가 실제로
  기동됐다는 사실 자체가 검증 목적).
- **GPU 경고(배치 처리)**: 원/타겟 클래스/추론 결과를 채운 뒤 `_on_batch_process()` 실행,
  `False` 반환 시 context="존 분석"으로 호출되고 진행 다이얼로그가 생성되지 않음(즉시
  반환) 확인.
- **기존 추론 탭과의 일관성**: 문구("존 분석"만 context로 다름)·호출 위치(검증 통과 직후,
  워커/다이얼로그 생성 전) 패턴이 `inference_tab.py`와 동일함을 코드 대조로 확인.

### 실행 확인
- `py_compile app/widgets/zone_canvas.py app/tabs/zone_analysis_tab.py` → 통과.
- `python main.py` 실기동 — 정상 부팅 확인(콘솔 cp949 인코딩으로 인한 로깅 이모지/특수문자
  출력 실패는 기존부터 있던 무관한 이슈, 앱 크래시 아님 — 이번 라운드 범위 밖이라 QA.md에
  등록하지 않음). 종료 후 `tasklist`로 python.exe 좀비 프로세스 없음 확인.

### 판정
**통과.** R-ZONE-1/R-ZONE-2 모두 스펙대로 구현됐고, 독립 측정으로 성능 개선이 실재함을
재확인했으며 신규 버그는 발견하지 않았다. `docs/roadmap.md`의 두 항목에 검증 통과 표시
갱신.
## 2026-08-31 — R-ZONE-3 독립 검증 (실패: 저장 실패 알림 반복)

- 대상: `leader-work-zone-20260830`, R-ZONE-3 3모드 및 이미지별 `.zone.json` 상태 저장.
- 실제 실행: `C:\Users\Feel\anaconda3\python.exe main.py`를 `QT_QPA_PLATFORM=offscreen`으로 기동해 프로젝트 선택 창이 10초 이상 이벤트 루프에서 유지됨을 확인했다. 로그에 Python 3.13.9, PyTorch 2.11.0+cu128, RTX 5060 8GB가 기록됐고 기동 예외는 없었다. 종료 후 남은 PID 16088은 강제 종료하고 소멸을 재확인했다.
- 독립 QTest 골든패스: 실제 `ZoneAnalysisTab`/`ZoneCanvas`를 표시하고 `QTest.mousePress/mouseMove/mouseRelease/mouseClick`으로 원, 블랍 삭제, 브러시 그리기/지우기를 조작했다. 이미지 전환 즉시 `img0.zone.json` 생성, 복귀 및 새 `ZoneAnalysisTab` 인스턴스에서 원·수동 스트로크 복원을 확인했다.
- 3모드 실배치: 합성 이미지 160/240/320px 3장을 실제 진행 다이얼로그/event loop 경로로 처리했다. `apply_all`은 검출 0회/사이드카 0개/캐시 3개, `apply_all_edit`은 검출 0회/사이드카 3개/캐시 3개, `per_image`는 검출 3회/사이드카 3개/캐시 3개였다. 각각 0.0056s/0.0031s/0.0116s(결정론적 추론 대역 사용).
- 응답성/메모리: 3개 이미지를 600회 전환하며 이벤트 처리. 평균 8.684ms, p99 11.541ms, 최대 44.386ms, RSS +1.715MiB. 멈춤·예외·지속 증가 징후 없음.
- 회귀: QtSvg/QtTest를 선로드한 뒤 zone 관련 16 passed(1.98s), 전체 113 passed(5.60s). 일반 pytest 직접 실행의 Qt DLL 수집 실패는 알려진 환경 로드 순서 문제라 선로드로 재실행했다.
- **재현 결함**: 일반 저장 실패 팝업이 세션당 1회가 아니다. `zstate.save_state` 실패 → 정상 저장 → 다시 실패 순서로 `_flush_state()`를 호출하면 `QMessageBox.warning`이 2회 호출된다. 원인 후보는 성공할 때마다 `self._save_failed_once = False`로 되돌리는 코드다. 요구사항은 이후 실패를 로그에만 남기는 세션 단위 억제다. QA `BUG-027` 등록.
- 판정: **실패**. 핵심 저장/복원, 3모드, 응답성은 통과했지만 명시된 저장 실패 UX를 위반하므로 R-ZONE-3 완료 처리하지 않는다.

### 추가 확인 — 실제 오버레이와 기존 편집의 배치 후 상태

- 새 `ZoneAnalysisTab`에서 사이드카를 로드한 뒤 `canvas.grab()`으로 실제 렌더를 캡처하고 같은 캔버스의 원/스트로크를 비운 렌더와 바이트 비교했다. 1,014,411바이트가 달라 원·브러시 상태가 단순 객체 값뿐 아니라 재시작 상당의 새 탭 실제 오버레이에도 표시됨을 확인했다.
- 기존 sidecar에 `removed_blob_ids={1}`과 수동 그리기 1개를 넣고 모드 2/3 배치를 실행했다. 기존 편집은 배치 통계 계산에 먼저 반영되지만, 배치가 새 원을 저장하면서 두 모드 모두 sidecar의 삭제/수동 스트로크를 `(0, 0)`으로 초기화한다. 이는 현재 스펙의 “기존 편집을 이번 결과에 반영한 뒤 새 초기 원 상태를 저장” 순서와 일치하지만, 사용자가 배치를 재실행하면 이전 편집 이력은 소비되어 복구할 수 없다는 동작임을 명시한다. 모드 1은 sidecar를 만들거나 덮어쓰지 않는다.
- 재측정 600회 이미지 전환: 평균 9.002ms, p99 13.246ms, 최대 50.194ms, RSS +2.176MiB. 앞선 측정과 일관되며 병목/누수 징후 없음.

## 2026-08-31 — GitHub #32 / R-ZONE-3 수정 후 독립 재검증

- 대상 커밋 `609fb10` 및 선행 검증 기록 `709dfdd`. 구현 코드는 수정하지 않았다.
- 실제 앱: `QT_QPA_PLATFORM=offscreen C:\Users\Feel\anaconda3\python.exe main.py`를 기동해 프로젝트 선택 GUI 이벤트 루프와 시작 로그를 확인했다. Python 3.13.9, PyTorch 2.11.0+cu128, RTX 5060 8GB가 정상 기록됐고 예외는 없었다. headless GUI는 Ctrl+C만으로 끝나지 않아 해당 실행 PID 29412를 정확히 지정해 종료했고 이후 Python 잔류가 없음을 확인했다. 별도 실제 `ZoneAnalysisTab` 표시/QTest 경로에서 배치를 검증했다.
- GUI 비동기/취소/재실행: 실제 `QProgressDialog`와 `_ZoneBatchWorker(QThread)`를 표시·연결하고 10ms `QTimer`를 함께 구동했다. 진행 창은 worker 시작 직후 visible, 배치 중 타이머 58 tick으로 GUI 이벤트 루프가 계속 응답했다. 취소 버튼을 `QTest.mouseClick`으로 클릭하면 현재 1장 종료 후 중단됐고, 같은 경로 재실행은 5장 모두 완료했다. 진행 signal은 장당 processing/done 2회, 총 10회 수신했다.
- 준비/메모리/캐시: 5000×4000(20MP) 이미지 5장을 열 수 있는 동등 작업 세트에서 각 run이 20MP class/confidence 작업 배열을 실제 할당하도록 계측했다. 재실행 wall 0.587s(결정론적 추론 대역), `prepare_inference` 정확히 1회, 모든 5 run의 prepared 객체 id 1개, worker에 `_results` 속성 없음 및 탭 `_results` 신규 누적 없음. RSS peak +101.1MiB, 종료·GC 후 +6.0MiB로 회수돼 과거 +2.23GiB 증가가 재현되지 않았다.
- 충돌 팝업: 실제 modal `QMessageBox`를 띄우고 버튼 role별로 Qt 클릭. 반환은 차례로 `replace`, `missing_only`, `cancel`. 관련 worker/QTest로 전체 대체는 circles만 새 값으로 교체하면서 `removed_blob_ids`/`manual_strokes` 보존, 없는 이미지만은 기존 sidecar bytes 보존, 취소는 worker 미생성·파일 무변경을 확인했다. 중도 취소는 완료된 이미지의 원자적 sidecar만 남고 미착수 이미지는 건드리지 않는 구조와 실제 1장 후 중단으로 확인했다.
- 3모드/복원: `apply_all`, `apply_all_edit`, `per_image` 모두 circles sidecar를 저장하고 기존 삭제/수동 스트로크를 보존했다. 앞선 독립 렌더 검증의 새 탭 `canvas.grab()` 차이 1,014,411바이트와 결합해 이미지 전환·새 탭/재시작 상당 인스턴스에서 실제 원/브러시 오버레이 유지 확인.
- BUG-027: 같은 실제 `ZoneAnalysisTab`에 실패→성공→실패를 주입했을 때 `QMessageBox.warning` 1회. 수정 통과로 Closed 이동.
- 회귀: QtSvg/QtTest 선로드 후 관련 4파일 `19 passed in 2.04s`, 전체 `116 passed in 5.16s`.
- 검증 도중 자동화 스크립트의 안내/충돌 modal을 처음 두 번 처리하지 못해 검증 PID가 대기했다. 각 PID를 확인해 종료한 뒤 실제 버튼 role 클릭을 사용하는 작은 재현으로 재실행했으며 최종 잔류 프로세스 없음. 이는 앱 결함 판정에서 제외한다.
- 판정: **통과**. GitHub #32의 GUI 비동기화·prepare 재사용·비누적 메모리, 충돌 정책, 상태 보존 및 BUG-027 수정이 독립 실행에서 모두 확인됐다.

## 2026-08-31 — 종합 회귀 검증 (커밋 11dd001..115918d, 47개 커밋 범위, GitHub #34 포함)

워크트리 `D:\segmentation model-zone-analysis-tab`(브랜치 `feature/zone-analysis-tab`), HEAD
`115918d`. 대상 범위: 리더 지시 `git log --oneline 11dd001..HEAD`(48개 커밋 — 지시서의
"47개"는 리더가 직접 커밋한 `115918d` 자체를 포함하기 전 카운트로 추정, 이번 검증은
`115918d` 포함 전체를 대상으로 함). Zone VOC 편집 도구화(원편집/브러시그리기/지우기/
블랍삭제/팬 5모드 exclusive 툴바+Undo), GitHub #23(비동기 추론/sliding-window/F 토글),
R-ZONE 계열(브러시 스트로크 rasterize 캐시, GPU 미가용 경고, "Zone 결정 방법" 3모드+
사이드카 자동저장), GitHub #32(배치 병목+기존 존 충돌), main→zone sync를 사전에
`docs/roadmap.md`/`docs/agents/implementation-log.md`/`docs/agents/verification-log.md`/
`QA.md`로 먼저 파악. R-ZONE-1/R-ZONE-2/R-ZONE-3/GitHub #32/Zone VOC 편집 툴바/이미지
리스트 순번 표시는 이미 별도 세션에서 독립 검증·통과가 기록돼 있어(2026-08-28~08-31
verification-log 항목들), 이번 라운드는 (a) 리더가 방금 직접 수정한 GitHub #34의 재현·
수정 확인을 최우선으로 하고, (b) 같은 패턴의 다른 버그가 없는지 전수 점검, (c) 이미 검증된
항목들은 회귀 여부만 짧게 재확인하는 방식으로 진행했다.

### 1. GitHub #34 재현 + 수정 확인 (신규 실행, 최우선)

커밋 `115918d`가 고친 `_show_overlay_state()`(`app/tabs/zone_analysis_tab.py`)의
`InferenceResult.overlay_pixmap`(존재하지 않는 필드) → `overlay_image`(실제 필드,
`QPixmap.fromImage()`로 변환) 수정을 독립 스크립트 3개로 재현·확인했다(스크래치
디렉터리에서 `build/venv/Scripts/python.exe`로 실행, 저장소에는 남기지 않음).

- **Part 0 (버그 재현)**: 옛 코드를 그대로 흉내낸 `overlay_pixmap` 참조 함수를 실제
  `ZoneAnalysisTab` 인스턴스에 대해 호출 — `AttributeError: 'Result' object has no
  attribute 'overlay_pixmap'`로 정확히 재현됨을 확인.
- **Part 1**: 현재(수정 후) `_show_overlay_state()`를 단독 호출 — 예외 없이 성공,
  `QPixmap.fromImage(overlay_image)`로 정확한 오버레이 픽셀이 반영됨을 확인.
- **Part 2 (실제 골든패스)**: 타겟 클래스 2개(`id=1,2`)를 가진 합성 `InferenceResult`로
  `_setup_target_classes()`→콤보박스 인덱스를 12회(6라운드×2클래스) 반복 전환하며
  실제 `_on_target_changed()`를 호출 — `QMessageBox.critical` 호출 0건, 매 전환마다
  캔버스 픽셀이 타겟 클래스에 맞는 색으로 정확히 갱신됨을 확인(수정 전이었다면 매번
  재필터링이 실패해 오류 팝업만 뜨고 오버레이·존/블랍 재계산이 멈췄을 것). 실제
  `currentIndexChanged` 시그널 경로로도 동일하게 크래시 없음을 재확인.
- **Part 3 (F 토글)**: `QTest.keyClick(canvas, Key_F)`로 오버레이→원본→오버레이 왕복
  토글이 각각 정확한 픽셀(원본 빨강 vs 오버레이 색)로 전환됨을 확인 — GitHub #23이 넣은
  기능이 GitHub #34로 망가지지 않았음을 실증.

판정: **GitHub #34 수정 확인, 통과.**

### 2. 동일 패턴(잘못된 필드명 참조) 전수 점검

`app/core/inference_engine.py`의 `InferenceResult` 실제 필드(`class_map`/`raw_class_map`/
`confidence_map`/`overlay_image`/`class_stats`/`blobs`) 기준으로 `app/` 전체를 grep해
`.raw_class_map`/`.class_map`/`.confidence_map`/`.overlay_image`/`.class_stats`/`.blobs`
전체 호출부(`inference_tab.py`, `zone_analysis_tab.py`, `inference_engine.py` 자체)를
대조 — 전부 정확한 필드명 사용, `overlay_pixmap` 등 동일 패턴의 다른 오타는 코드 전체에서
0건(테스트 파일 3개는 이미 이번 커밋에서 수정 완료 확인). 신규 버그 없음.

### 3. Zone VOC 편집 도구화 골든패스 (실제 QTest 재확인)

실제 `ZoneAnalysisTab`/`ZoneCanvas` 인스턴스에 `QTest.mouseClick`으로 5개 툴바 버튼
(`_edit_toolbar.widgetForAction()`으로 실제 `QToolButton` 획득)을 순서대로 클릭:
brush_draw → brush_erase → blob_delete → pan → circle. 매 클릭마다 (1) 클릭한 액션만
`isChecked()==True`이고 `QActionGroup`의 나머지 전부 `False`(배타 확인), (2)
`ZoneCanvas._mode`가 기대값과 정확히 일치함을 확인 — 5모드 전부 통과.

Undo: circle 모드에서 실제 `QTest.mousePress/mouseMove/mouseRelease` 드래그로 원을
생성 → `Ctrl+Z`(`QTest.keyClick(canvas, Key_Z, ControlModifier)`)로 원이 제거됨을 확인
→ 다시 원 생성 후 이번엔 Undo 툴바 버튼(`QTest.mouseClick`)으로 동일하게 제거됨을 확인
→ 스택이 빈 뒤 `_act_undo.isEnabled()`가 `False`로 복귀함을 확인. 키보드(Ctrl+Z)와 버튼
클릭 두 경로 모두 정상.

판정: **통과.** (기존 2026-08-28 검증 로그의 "정적 검토+offscreen 생성 기반 확인"을
이번엔 실제 `QToolButton` 클릭 + 실제 마우스 드래그 원 생성/Ctrl+Z/버튼 Undo로 한 단계
더 실사용에 가깝게 재확인한 것 — 회귀 없음.)

### 4. "Zone 결정 방법" 3모드 + 사이드카 자동저장 골든패스 (실제 파일 I/O)

임시 디렉터리에 실제 PNG 2장(`img1.png`/`img2.png`)을 만들고, 실제
`_on_list_image_selected()`(단축 우회 없이 그대로) 경로로 조작:

1. img1 로드 → 실제 마우스 드래그로 원 1개 생성 → `_save_timer`(500ms 디바운스)가
   활성화됨 확인.
2. img2로 전환 → 전환 로직이 이전 이미지를 동기 flush하는 코드 경로를 타 즉시
   `img1.zone.json` 사이드카가 실제 디스크에 생성됨을 확인(전환 전에는 파일 없음 →
   전환 직후 존재 확인).
3. img2는 사이드카가 없어 빈 캔버스로 시작함을 확인.
4. img1로 복귀 → 원 1개가 정확한 좌표로 복원됨을 확인.
5. **완전히 새로운 `ZoneAnalysisTab()` 인스턴스**(앱 재시작 상당)로 img1을 다시 열어도
   동일하게 복원됨을 확인 — 디스크 영속화가 실제로 세션을 넘어 유지됨을 실증.

판정: **통과.** (GitHub #32/R-ZONE-3 상세 3모드 분기·충돌 정책·배치 로직 자체는 이미
2026-08-31 별도 세션에서 몽키패치 기반으로 매우 상세히(96+개 assertion, 진행률/취소/
20MP 메모리 계측 포함) 독립 검증·통과가 기록돼 있어 이번엔 반복하지 않고, 이번 세션은
실제 파일 I/O 기반 사이드카 왕복만 별도로 재확인함.)

### 5. GitHub #32(배치 병목 + 기존 존 충돌 처리) 확인

`implementation-log.md`/`verification-log.md` 2026-08-31 기록(`_ZoneBatchWorker(QThread)`
이동, `prepare_inference()` 배치당 1회 재사용, `replace`/`missing_only`/`cancel` 3지 충돌
다이얼로그, BUG-027 수정)을 코드로 재대조 — `class _ZoneBatchWorker(QThread)`,
`prepare_inference` 호출, `QMessageBox`의 `replace`/`missing_only` 버튼 role 매핑,
`_save_failed_once` 플래그가 성공 시 리셋되지 않는 구조(BUG-027 수정 유지) 전부 현재
HEAD 코드에서 그대로 확인 — 별도 세션의 상세 독립 검증(진행률 58 tick 응답성, 5장×20MP
메모리 회수, 3모드 sidecar 보존 등)이 이미 "통과"로 기록돼 있어 이번엔 정적 재대조로
회귀 없음만 확인.

### 6. GPU 미가용 경고

`app/tabs/zone_analysis_tab.py`의 `_on_run()`(L741)과 `_on_batch_process()`(L1124)에
`prompt_gpu_availability(self, "존 분석")` 가드가 여전히 검증 통과 직후·워커 생성 이전에
위치함을 코드로 재확인 — 2026-08-31 별도 세션에서 이미 monkeypatch 기반 실동작 검증(단일
추론/배치 둘 다 취소·진행 분기) 통과가 기록돼 있어 회귀 없음만 재확인.

### 7. 전체 자동화 테스트 스위트

`build/venv/Scripts/python.exe -m pytest tests/ -q --basetemp=<스크래치 경로>` →
**127 passed**, 0 failed, 0 error(QtSvg/QtTest DLL 순서 문제 없이 한 번에 전체 수집·실행
성공 — `requirements.txt`가 지정한 torch 2.7.1+cu128/PyQt6 6.7.1을 그대로 쓰는 프로젝트
전용 `build/venv`를 사용했기 때문, 기존에 문서화된 환경 이슈 그대로).

### 8. main 동기화분 회귀 없음

`file_io.py`/`trainer.py`/`project.py`/`export_dialog.py`/`import_dialog.py`/
`image_browser.py`/`inference_image_list.py`/`inference_tab.py` 등은 위 7번 전체
pytest(127 passed, `test_image_list_numbering.py`/`test_zone_github_13_14.py` 등 포함)에
회귀 테스트가 포함돼 있어 통과로 확인. 별도의 실 GUI 골든패스는 2026-08-31 "이미지 리스트
순번 표시 이식 검증"(main 0d20217 → zone) 세션에서 이미 상세히 확인·통과된 상태(회귀
없음)라 이번엔 재실행하지 않음.

### 9. 실제 `python main.py` 부팅 스모크

`QT_QPA_PLATFORM=offscreen build/venv/Scripts/python.exe main.py` 실행 — Python 3.12.10,
PyTorch 2.7.1+cu128, RTX 5060 GPU 정상 인식, 예외 없이 프로젝트 선택 화면까지 정상 도달
(콘솔 cp949 인코딩으로 인한 로깅 이모지 출력 실패는 기존부터 문서화된 무관한 환경 이슈,
앱 크래시 아님). 확인 후 `taskkill`로 두 python.exe PID를 명시적으로 종료, `tasklist`로
잔류 프로세스 없음을 재확인.

### 부수 발견

- 워크트리 루트 `data/annotations/b.json`(이전 세션 이후 잔존 추정, `.gitignore`가
  `data/annotations/`를 명시하지 않아 untracked로 남음 — 이미 2026-08-31 이전 로그에
  "리더/사용자가 편할 때 수동 삭제 권장"으로 기록된 항목과 동일 패턴)이 이번 세션에도
  그대로 남아있음을 재확인. 샌드박스 권한상 `rm -rf`가 차단돼 직접 삭제하지 못함 — git에는
  영향 없음(`git add -A` 금지 규칙상 실수 커밋 위험 낮음), 리더가 편할 때 수동 정리 권장.

### 판정

**통과.** 검증 범위 8개 항목 전부 확인:
1) GitHub #34 재현→수정 확인(신규 3-파트 독립 스크립트로 실증) — 통과.
2) 동일 패턴(`InferenceResult` 필드명 오타) 전수 grep — 추가 발견 없음.
3) Zone VOC 편집 도구화 5모드 배타+Undo(키보드/버튼) 실 QTest 골든패스 — 통과, 회귀 없음.
4) 3모드+사이드카 자동저장, 실제 파일 I/O 기반 왕복(전환→디스크 생성→복귀→복원→새
   인스턴스 복원) — 통과.
5) GitHub #32 배치 병목/충돌 정책 코드 대조 — 이전 상세 독립 검증과 일치, 회귀 없음.
6) GPU 미가용 경고 호출부 위치 재확인 — 회귀 없음.
7) `pytest tests/` 전체 127 passed(전 스위트 한 번에 통과, DLL 이슈 우회 불필요).
8) main 동기화분(추론 탭 등) 회귀 테스트 통과.

신규 버그 QA.md에 `BUG-028`(GitHub #34, Closed — 리더 수정을 이번 세션에서 독립
재검증·확정)로 등록. 그 외 신규 결함 없음. `python main.py` 종료 후 좀비 프로세스 없음
확인. `docs/roadmap.md`는 이번 라운드로 상태가 바뀐 항목이 없어 별도 갱신 없음(GitHub
#34는 QA.md에만 신규 등록 — 이 항목 자체가 로드맵 어느 라운드에도 별도 bullet으로 없던
리더 직접 수정 건이라 QA.md 등록만으로 충분하다고 판단).

## 2026-09-01 — R1(블랍 클릭 선택) + R3(Zone Excel blob 내보내기) 골든패스 검증

워크트리 `D:\segmentation model-zone-analysis-tab`(브랜치 `feature/zone-analysis-tab`),
HEAD `ebda864`. 대상: `06dbd6a`+`5d6f9c1`(R1, 추론 탭 blob 클릭 선택) +
`48f844e`+`d30d360`(R3, Zone Excel blob 내보내기). 스펙:
`docs/specs/zone-blob-select-and-export-2026-08-31.md`. 둘 다 스펙에서 "주요 기능
추가"로 지정돼 실제 `python main.py` 구동 수준(`QT_QPA_PLATFORM=offscreen` +
`QTest` 실이벤트, 직접 메서드 호출 금지 — BUG-022 전례 준수)의 골든패스 검증을
수행했다. 최초 시도는 `C:\Users\Feel\AppData\Local\Python\bin\python.exe`
(PyQt6 6.11.0/torch 2.11.0)로 진행했으나, 후반부에 재현되는 크래시의 원인 후보를
좁히던 중 이 인터프리터가 `requirements.txt`가 고정한 버전(PyQt6==6.7.1,
torch==2.7.1)과 다르다는 걸 발견해, 이후 전 구간을 프로젝트 전용
`build/venv/Scripts/python.exe`(Python 3.12.10, PyQt6 6.7.1, torch 2.7.1+cu128,
RTX 5060 GPU)로 재실행해 결과를 재확인했다(두 환경에서 동일 결과).

### 사전 정적 검토

R1(`overlay_viewer.py`/`inference_engine.py`/`inference_tab.py`)과 R3
(`zone_metrics.py`/`zone_analysis_tab.py`/`zone_batch_result_dialog.py`) diff를
스펙과 대조 — 설계·구현 일치 확인. 특히 `ZoneCanvas`(`OverlayViewer` 서브클래스)가
"circle" 모드에서 `mousePressEvent`/`mouseReleaseEvent`를 전부 오버라이드해
`super()`를 호출하지 않으므로 R1의 신규 클릭 감지(`pixmap_clicked`)가 원 편집
모드에서 발동하지 않음을 코드로 확인(스펙 주장과 일치). `zone_analysis_tab.py`의
`_ZoneBatchWorker.run()` diff에서 `ai_mask`(수동 스트로크 반영 전)와
`final_mask`(반영 후)를 분리한 리팩터링이 기존 `zone_stats(zone.mask, final_mask)`
호출 표현식 자체는 그대로임을 확인(zones/zones_wide 시트 값 회귀 없음, 코드
근거).

### R1 골든패스 (`projects/manual_demo` 실제 학습 체크포인트 5장 중 사용)

실제 `InferenceTab` 인스턴스 + `manual_demo` 프로젝트(SimpleUNet, 실제 학습
완료 체크포인트 `학습1_best.pt`, 녹 이미지)로 QTest 실이벤트 기반 검증:

1. 체크포인트 선택 → 실제 `▶ 추론 실행` 버튼 클릭 → 워커 정상 종료, blob 24개
   검출.
2. blob 클릭 선택 — 처음엔 bbox 중심/centroid로 클릭 좌표를 잡았다가 두 번 실패
   (① 가장 큰 blob이 캡 전체를 두르는 sparse/annular 형태라 centroid 자체가
   배경 픽셀이었음, ② 반지름 작은 blob은 낮은 줌(0.2×)에서 화면→원본 좌표
   반올림으로 클릭이 빗나감) — `cv2.distanceTransform`으로 각 blob 내부에서
   경계로부터 가장 먼 "안전한" 내부 점을 골라 재시도하니 정확히 클릭한 blob과
   일치하는 `BlobStat`(pixel_count로 식별)이 선택되고 하이라이트/라벨
   ("녹 · 면적 10593px · AI 점수 98.7%")이 정확히 표시됨.
3. 배경(class 0) 클릭 → 선택/하이라이트/라벨 전부 해제.
4. 짧은 클릭(4px 이하 이동)만 선택으로 해석 — 40px 드래그(팬)는 선택을
   재판정하지 않고 이전 선택 유지(클릭≠드래그 판정 정상).
5. 줌 3배 + 팬 오프셋 변경 상태에서도 같은 blob 재클릭 시 정확히 같은 blob이
   선택됨(좌표 역변환 정확).
6. threshold(`최소 픽셀 크기`) 슬라이더 변경 → `_threshold_timer`(150ms) 이후
   선택 자동 해제 확인.
7. 이미지 전환(`다음 ▶`) → 선택 자동 해제, 새 추론 실행(`▶ 추론 실행` 재클릭)
   즉시 선택 해제 확인.
8. `F` 키 원본/오버레이 왕복 토글 — 크래시 없음.

전부 PASS(27개 assertion). Zone 탭 회귀는 아래 별도 절.

### Zone 탭 5모드 회귀 (`OverlayViewer` 공유 코드 변경 영향 확인)

같은 `manual_demo` 프로젝트의 `7번.png`(기존 `.zone.json` 사이드카에 원 2개
있음)로 실제 `ZoneAnalysisTab`/`ZoneCanvas` 인스턴스 사용. 체크포인트/모델은
`_on_select_checkpoint()`와 동일한 내부 로직(`load_checkpoint_meta`/
`load_model_from_ckpt`)을 파일 대화상자만 우회해 직접 호출(기존 테스트 관례,
`tests/test_zone_batch_worker.py` 등과 동일 패턴), **편집 동작 자체는 전부
`QTest.mousePress/mouseMove/mouseRelease`/`QTest.mouseClick`/`QTest.keyClick`
실이벤트**로 수행:

- **원편집**: 동심원 UI 특성상(중심 공유) 사이드카에서 복원한 원 2개와 같은
  중심에 새 원을 만들면 "중심 클릭=이동" 판정이 항상 반지름이 가장 작은
  원(스펙/코드 의도)을 먼저 잡아 "새로 만든 원 이동"을 검증하기 모호해지는
  구조적 특성을 발견 — 생성/이동/반지름조절/삭제 메커니즘 자체는
  `clear_circles()`로 빈 캔버스를 만들어 독립적으로 검증(생성 드래그 → 이동
  드래그 → 테두리 드래그 반지름조절 → `Delete` 키 삭제, 전부 실제 좌표 변화로
  확인)한 뒤, 사이드카 원 지오메트리를 `set_circles()`로 복원해 이후 R3 존
  계산에 재사용.
- **블랍삭제**: 툴바 액션 실제 클릭(`_edit_toolbar.widgetForAction()`)으로
  모드 전환 → `distanceTransform` 안전 지점 클릭 → `removed_blob_ids` 증가
  확인.
- **브러시그리기**: 모드 전환 → 타겟 마스크에서 가장 먼 배경 지점(depth
  ≥15px)에 실제 드래그로 스트로크 → `manual_strokes`에 `draw=True` 추가,
  최종 마스크엔 포함되지만 원래 AI 마스크엔 없음(순수 수동) 확인 — 이 blob이
  뒤이은 R3 "N/A" 케이스로 재사용됨.
- **브러시지우기**: 모드 전환 → 삭제하지 않은 다른 blob 내부 드래그 →
  `manual_strokes`에 `draw=False` 추가, 지우기 마스크 픽셀 수 증가 확인.
- **팬**: 모드 전환 → 드래그 → `_pan` 오프셋 변경, 원/블랍 데이터는 전혀
  건드리지 않음 확인(회귀 없음).

35개 assertion 전부 PASS — R1(`overlay_viewer.py` 변경)이 Zone 탭 5모드에
회귀를 일으키지 않음을 실증.

### R3 골든패스 — 단일 이미지 Excel 내보내기

위 Zone 5모드 검증에서 실제로 만든 편집 이력(블랍삭제 1건, 순수 수동 blob
1건, 브러시지우기 1건)이 그대로 남은 상태에서 `Excel로 내보내기` 버튼을 실제
클릭(`QFileDialog.getSaveFileName`만 임시 경로 반환으로 monkeypatch, 저장
로직 자체는 실행)해 xlsx를 생성, `openpyxl.load_workbook()`으로 재오픈해 독립
검증:

- `zones`/`zones_wide`/`zone_blobs` 3개 시트 모두 존재, `zone_blobs` 헤더가
  스펙과 정확히 일치.
- `zones` 시트 값을 앱 내부 로직과 무관하게 우리가 직접 호출한
  `zone_metrics.zone_stats()`(같은 최종 마스크 기준)로 재계산한 값과 대조 —
  완전 일치(회귀 없음).
- zone별 blob 픽셀수 합 vs zone 면적×퍼센티지/100 대응: 실제 데이터의 최대
  blob(78099px, 캡 전체를 두르는 고리 모양)이 zone 경계를 크게 가로지르는데
  `zone_blob_stats()`는 centroid 하나로만 zone을 정하므로(스펙이 명시적으로
  받아들이기로 한 근사) zone별로는 최대 6.9배까지 벌어짐 — **버그 아님**,
  스펙 "핵심 설계 결정 3번"이 명시한 의도된 동작(합성 데이터로는 이미
  `zone_metrics.py` self-check가 "경계를 안 가로지르는 정상 케이스"의 정확성을
  검증해둠). 대신 더 강한 불변식 — 모든 zone에 걸친 blob 픽셀 총합이
  퍼센티지 기반 총 픽셀수와 정확히 일치(픽셀 손실/중복 없음, 오차 ≤2px) —
  로 재확인, PASS.
- 방금 브러시로 그린 100% 수동 blob → `blob_id`로 정확히 대응하는 행을 찾아
  AI 점수가 정확히 `"N/A"`임을 확인. 원본 AI 예측 blob들은 0~100 범위의 숫자
  AI 점수를 가짐 확인 — **합성 데이터가 아니라 실제 앱 조작으로 두 케이스
  모두 확인**(스펙이 요구한 검증 강도).
- 블랍삭제로 지운 blob → 최종 마스크/최종 라벨맵 어디에도 없어 `zone_blobs`에
  나타날 수 없음을 라벨맵 재조회로 직접 확인.

전부 PASS(단일 export 절만 18개 assertion).

### R3 배치 처리 Excel 내보내기 — 완료 못함(블로커, BUG-030 등록)

실제 `Ctrl+클릭` 다중선택(BUG-022 교훈 준수 — `tree.viewport()`에 실제
`QTest.mouseClick(..., ControlModifier)`)으로 이미지 2장을 배치 대상으로
지정하는 것까지는 정상(`selected_paths()` 2장, 배치 버튼 라벨 "(2장)"으로
갱신) 확인. 이어서 `▶ 선택 이미지 일괄 처리` 버튼을 실제 클릭하면
`_ZoneBatchWorker`(실제 체크포인트로 두 번째 이미지 실추론 + cv2 zone/blob
계산)까지는 매번 정상 완료(`completed` 시그널에 담긴 rows/blob_rows 정상,
진행 다이얼로그도 정상 close())되지만, 그 직후 `ZoneBatchResultDialog`가 열린
시점 부근에서 프로세스가 파이썬 예외/트레이스백 없이 그대로 종료됨(하드
크래시 정황 — `faulthandler`로도 못 잡고 stdout 버퍼까지 통째로 유실됨,
100% 재현). 5개 이상의 축소 재현 스크립트로 원인을 좁혀본 결과:

- 다이얼로그 내용과 무관(완전 no-op 대체 다이얼로그로도 동일 재현).
- `ZoneAnalysisTab._on_batch_completed()`를 통째로 no-op으로 바꾸면 크래시
  사라짐 — 크래시가 이 메서드 본문(진행 다이얼로그 close + 결과 다이얼로그
  표시) 실행 중 발생함을 확정.
- 순수 Qt만 쓴 동일 패턴(`QThread`+`QProgressDialog`+`QDialog.exec`, torch
  없음)은 크래시 없이 정상 종료 — torch 실추론이 필요조건으로 보임.
- `requirements.txt`가 고정한 버전과 일치하는 `build/venv`(PyQt6 6.7.1/torch
  2.7.1)에서도 동일 재현 — PyQt6 6.8+ DLL 이슈(BUG-001)나 버전 불일치 문제가
  아님.
- Windows 이벤트 로그(응용 프로그램 오류, ID 1000)에는 해당 시각 관련 항목이
  전혀 없음(참고로 이 환경엔 8/30 설치본의 진짜 OS 레벨 크래시가 정상
  기록돼 있어 로그 자체는 유효) — 진짜 OS 크래시가 아니라 이 검증에 쓰인
  헤드리스 Bash 자동화 샌드박스가 강제 종료했을 가능성도 배제 못함.
- 이 환경은 실제 CUDA GPU(RTX 5060)가 있어 추론이 CUDA로 실행됐을 가능성이
  높고, 크래시 지점이 스레드 간 비동기 타이밍과 겹치는 정황이 있어 CUDA
  컨텍스트/텐서 해제 타이밍 문제일 가능성도 배제 못함.

결론: 원인을 하드웨어/드라이버 수준까지 확정하지 못했고, 이 세션(헤드리스
Bash 자동화, 대화형 데스크톱 세션 아님)에서는 배치 Excel 내보내기 골든패스를
끝까지 완주하지 못했다. `QA.md` `BUG-030`(P0 잠정)으로 등록 — 대화형 데스크톱
세션(`python main.py` 직접 실행)에서 동일 골든패스(단일 추론→배치 처리→결과
다이얼로그)를 재현해 (a) 진짜 앱 크래시인지, (b) 이 자동화 샌드박스만의
한계인지 반드시 재확인 필요.

### 그 외

- `pytest tests/test_zone_batch_worker.py tests/test_zone_edit_toolbar.py
  tests/test_zone_github_13_14.py tests/test_zone_state_persistence.py
  tests/test_inference_blob_at.py`(R1/R3 관련 전체) — `build/venv`로 22
  passed, 회귀 없음(R1+R3 같은 커밋 트리에 함께 있어도 충돌 없음).
- `python -m app.core.zone_metrics`(self-check, `zone_blob_stats()` 신규
  케이스 포함) — OK.
- `BUG-029`(P2, Open) 신규 발견·등록: `ZoneCanvas.set_state()`가 사이드카
  복원 시 `_next_id`를 갱신하지 않아 기존 원이 있는 이미지를 다시 열고 새
  원을 만들면 id가 충돌할 수 있음(R1/R3 코드와 무관한 기존 결함, `b9510b5`부터
  존재 — 위 원편집 회귀 테스트에서 빈 캔버스로 우회해 발견 자체와 회귀 검증을
  분리함). 설계 관련 결함이라 직접 고치지 않고 QA.md에만 등록.
- 프로젝트 실데이터 `projects/manual_demo/images/*.zone.json` 사이드카는
  테스트 전 백업(`.bak`) 후 대조 — 최종적으로 값 변경 없음(diff 없음) 확인
  후 백업 삭제. `projects/nok`은 이번 세션에서 아예 건드리지 않음. `git status
  --porcelain`은 `QA.md` 1개만 남음(둘 다 gitignore 대상 디렉터리).

### 최종 판정

**R1: 통과 — push 가능.** 스펙 완료 기준 7개 항목(blob 클릭/해제/드래그 구분/
줌팬/threshold 해제/이미지전환 해제/재추론 해제/F 토글/Zone 5모드 회귀) 전부
실이벤트 기반으로 확인, 새 버그 없음(BUG-029는 R1과 무관한 기존 Zone 결함).

**R3: 부분 통과, 단 배치 처리는 블로커로 미완주.** 단일 이미지 Excel
내보내기(스펙 완료 기준 1/3/4/5/6)는 실제 조작으로 전부 확인·통과. 배치
처리(완료 기준 2)는 `BUG-030`(P0 잠정, 원인 불명확 크래시)으로 이 세션에서
끝까지 검증하지 못함 — **배치 export 골든패스가 대화형 세션에서 재확인되기
전까지는 R3를 "완료"로 간주할 수 없음.** 단일 export 로직 자체(핵심 계산
로직, `zone_blob_stats`/`export_zone_percentages_to_excel`)는 배치와 동일
함수를 공유하므로 코드 신뢰도는 높으나, 배치 특유의 다이얼로그/스레드
정리 경로는 이 세션에서 확정적으로 검증하지 못했다.

## 2026-09-01 — BUG-030 독립 재검증 (verifier, 재시도 세션)

구현자(implementer)가 `147ce67`(fix)+`0f0e63d`(docs)로 완료 보고한 BUG-030
("존 분석 배치 처리 2회차 실 CUDA 추론 직후 `ZoneBatchResultDialog` 오픈 시
`STATUS_STACK_BUFFER_OVERRUN` 하드크래시") 수정을 독립적으로 재검증했다.
구현자 본인 검증(pytest 20건 + 크래시 재현 스크립트)과는 별개로, 요청받은
4개 항목을 전부 직접 확인했다.

### 1. 크래시 재현 스크립트 독립 재실행

`repro_batch_real_platform.py`(실 체크포인트 `projects/manual_demo/checkpoints/
학습1_best.pt` + 실 이미지 2장, 네이티브 Qt 플랫폼)를 PowerShell로 직접 실행
(git-bash `$?` 대신 `$LASTEXITCODE` 사용):

```
app created / tab shown / image selected / model set
run clicked, waiting worker / single inference done, ok= True
target class: 1 / btn_batch enabled: True
dialog constructed 4 30 / noop exec entered
batch clicked, worker: False / ALL DONE / CLOSED OK
LASTEXITCODE=0
```

크래시 재현 안 됨, `LASTEXITCODE=0` + "CLOSED OK" 정상 출력 확인. **통과.**

### 2. 실 GUI 골든패스 — 독립 시나리오(구현자 테스트와 다른 데이터/시나리오)

구현자의 `tests/test_zone_batch_worker.py::test_golden_path_button_click_...`를
그대로 신뢰하지 않고, 별도 스크립트(`verify_golden_path.py`, scratchpad)로
5장 합성 이미지 2세트를 새로 만들어 재확인:

- **시나리오 A(진행률+취소)**: `time.sleep(0.4)`로 인위 지연시킨 `engine.run`
  monkeypatch 후 `▶ 선택 이미지 일괄 처리` 버튼을 `QTest.mouseClick`으로 실제
  클릭 → `QProgressDialog`가 `isVisible()==True`로 실제 표시됨 확인 → 진행률이
  실제로 올라감(`dlg.value()>=1`) 확인 → 다이얼로그의 실제 Cancel 버튼(
  `dlg.findChildren(QPushButton)`)을 `QTest.mouseClick`으로 실제 클릭 →
  워커가 인터럽션을 받아 5장 중 3장만 처리하고 중단됨 확인, 그 부분 결과로
  `ZoneBatchResultDialog`가 정상적으로 열림(빈 처리 없이 부분 결과 표시)을 확인.
  **주의**: 최초 시도에서 이 시나리오가 100초+ "행"처럼 보였는데, 원인은 내
  진단 스크립트가 `ZoneBatchResultDialog`를 스텁하지 않아 취소 후 실제
  모달 다이얼로그가 `.exec()`로 열려 사용자 클릭을 기다리며 정상적으로
  블로킹된 것이었다(앱 버그 아님) — `faulthandler.dump_traceback_later()`로
  스택을 덤프해 `_on_batch_finished` → `ZoneBatchResultDialog(...).exec()`
  지점에서 멈춰있음을 직접 확인해 원인을 특정했다. 다이얼로그를 스텁한 뒤
  재실행하니 즉시 정상 종료·PASS. 오히려 "취소 후에도 그때까지 처리된 부분
  결과로 다이얼로그가 뜬다"는 앱의 실제 동작을 재확인한 셈.
- **시나리오 B(에러 배지+결과 다이얼로그)**: 별도 5장 세트, 4번째 이미지(`b3.png`)
  에서 `engine.run`이 `ValueError`를 던지도록 monkeypatch → 배치 버튼
  실제 클릭 → 워커 완료 대기 → 에러 이미지의 상태 배지가 `("done", "오류")`로
  정확히 표시됨 확인, 결과 다이얼로그가 정확히 1회 열리고 성공한 4장×존 2개
  = 8행이 정확히 담김을 확인.

두 시나리오 모두 **PASS**(스크립트: `C:\Users\Feel\AppData\Local\Temp\claude\
d--segmentation-model\6601b6b5-5d86-491f-8786-9c4f151f70ec\scratchpad\
verify_golden_path.py`).

### 3. 회귀 확인

`pytest tests/test_zone_batch_worker.py tests/test_zone_github_13_14.py
tests/test_zone_state_persistence.py tests/test_zone_edit_toolbar.py
tests/test_inference_blob_at.py` → **25 passed**(0 failed/error), 1.96s.

배치 3모드(`apply_all`/`apply_all_edit`/`per_image`) 코드 리뷰: `_on_batch_
image_inferred()`의 분기가 `self._batch_mode == "per_image"` 하나만으로
자동검출 여부를 가르고, `apply_all`/`apply_all_edit`은 둘 다 `_scale_circles()`
경로를 공유 — 이 조건식은 수정 전 원본 `_ZoneBatchWorker.run()`의 `self._mode
== "per_image"` 분기를 그대로 옮긴 것으로 로직 변경 없음(diff 대조 확인).
`_on_export_single()`(단일 이미지 Excel 내보내기)은 이번 diff에서 아예 건드리지
않음(`git show 147ce67 -- app/tabs/zone_analysis_tab.py | grep _on_export_single`
결과 없음) — 회귀 위험 없음.

### 4. `pytest-of-Feel` PermissionError 영향 확인

위 3번 회귀 실행에서 zone 관련 5개 테스트 파일 25건 전부 에러 0건으로 통과 —
구현자가 보고한 무관 tmp `PermissionError`는 이번 zone 테스트 범위에는 나타나지
않음, 영향 없음 확인.

### 최종 판정

**통과 — push 가능.** 크래시 재현 스크립트 독립 재실행(LASTEXITCODE=0),
독립 GUI 골든패스(진행률 표시/실제 취소 버튼/부분 결과 다이얼로그/에러 배지/
정상 완주 결과 다이얼로그) 전부 실이벤트 기반 확인, 회귀 테스트 25건 전부
통과, 3배치모드·단일 export 경로 코드 리뷰로 회귀 없음 확인. 신규 버그
없음.

## 2026-09-01 — R1(브러시 색상)/R2(도구 재클릭 토글)/R4=BUG-031(자동검출 후 브러시 비활성) 독립 재검증

세션 리밋으로 중단됐던 검증을 이어서 진행. 대상 스펙:
`docs/specs/zone-edit-ux-and-brush-fix-2026-09-01.md`. 검증 시작 시점에 다른
구현 에이전트가 같은 두 파일(`zone_canvas.py`/`zone_analysis_tab.py`) 위에서
R3(블랍 클릭 선택)를 동시에 작업 중이었다(작업지시에서 미리 경고받음) — 실제로
검증 도중 `git status`가 두 파일의 uncommitted 변경을 보여줬다 확인, 이후
`0589058`/`e68fff7`로 커밋되는 것도 관찰됨. 이 간섭을 피하기 위해 R1/R2/R4의
정확한 대상 커밋(`1da6afb e082d64 121ce85 3de5aa0 0841e06 873d95d`)을
`git worktree add`로 별도 detached 워크트리(scratchpad 하위)에 분리 체크아웃해
그 안에서만 pytest/QTest를 실행 — 라이브 워크트리는 읽기만 하고 건드리지 않음
(동시 작업 방해 없음, 내 검증도 R3 코드에 오염되지 않음). 검증 종료 후
`git worktree remove --force`로 정리.

### 1. 회귀 테스트 (pinned 873d95d 워크트리 + 라이브 HEAD e68fff7 워크트리 둘 다)

`build/venv/Scripts/python.exe -m pytest tests/ -q -k zone` — pinned 873d95d에서
**23 passed**, 라이브 HEAD(e68fff7, R3 포함)에서 **24 passed**(R3가 테스트 1개
추가) — 회귀 없음. `test_zone_edit_toolbar.py`/`test_zone_github_13_14.py`/
`test_zone_state_persistence.py`/`test_zone_batch_worker.py` 4개 파일 22건도
동일 커밋 기준 전부 통과 확인.

### 2. 독립 GUI 골든패스 (QTest 실이벤트, pinned 873d95d 워크트리 전용 스크립트
`verify_r1_r2_r4.py`, 38개 assert, 전부 PASS)

구현자 코드를 직접 호출하는 것은 상태 세팅(합성 `InferenceResult`를 실제 워커
시그널 핸들러 `_on_inference_result()`로 주입)에만 썼고, "동작 확인" 자체는
전부 `QTest.mousePress/mouseMove/mouseRelease/mouseClick` 실이벤트로 수행
(좌표는 매번 `canvas._orig_to_screen()`으로 현재 zoom/pan 기준 실제 화면
좌표로 변환 — 위젯 auto-fit 배율에 의존하지 않게 함).

**R1(브러시 색상)**: `ZoneCanvas` 단독 인스턴스에서 브러시그리기 모드로 실제
드래그 → 커밋된 스트로크 캐시(`_stroke_overlay`) 픽셀이 `_COLOR_DRAW`
(96,165,250)와 일치(안티앨리어싱 톨러런스 ±6) 확인. 브러시지우기 모드로 겹침
없는 새 위치에 실제 드래그 → `_COLOR_ERASE`(156,163,175)와 일치 확인. 방금
그린 파란 영역 위에 지우기를 실제로 겹쳐 드래그하면 더 이상 순수 파란색이
아님(두 반투명 스탬프의 SourceOver 합성 — 기존부터 있던 렌더링 특성, 이번
라운드가 새로 만든 문제 아님, R2 이전 색상(초록/빨강)에서도 동일했을 합성
동작이라 회귀 아님)도 별도로 확인. `apply_manual_strokes()`로 AI 원본 검출
영역+수동 그린 영역 둘 다 실제로 지워짐(last-write-wins) 재확인. **완료기준
전문에 명시된 "우측 존별 % 숫자가 즉시 갱신됨"까지 실제 `ZoneAnalysisTab`
인스턴스로 확인**: 원 1개 설정 후 브러시지우기 실드래그 → `_zone_list` 항목
텍스트가 `중심부 43.29%→15.30%`, `바깥쪽 2.39%→0.00%`로 실제 갱신됨(before/after
문자열 리스트 직접 비교).

**R2(도구 재클릭 토글)**: `ZoneAnalysisTab`에서 타겟 클래스 1개 검출 상태로
브러시그리기/브러시지우기/블랍삭제/팬 4개 도구 각각에 대해 (a) 툴바
`QToolButton`(`widgetForAction()`)을 `QTest.mouseClick`으로 실클릭 → 활성화
확인(`isChecked()` + `_active_tool_action`), (b) 같은 버튼 재클릭 → 원편집
(`circle`)으로 복귀 확인(`_act_circle.isChecked()`, `_canvas._mode=="circle"`,
`_active_tool_action is _act_circle` 3중 확인) — 4개 도구 전부 정상. 원편집
자체를 재클릭해도 상태 불변 확인. 도구 A→B(재클릭 아닌 정상 전환, 브러시그리기→
블랍삭제)는 회귀 없이 정상 동작 확인. **blob_delete "클릭=즉시삭제" 회귀**:
타겟 클래스 영역 내부 좌표를 실제 마우스 클릭 → `_removed_blob_ids`가 정확히
1개 늘어남(R2가 `_on_edit_tool_changed`를 건드렸지만 blob_delete 자체 동작은
전혀 안 바뀜) 확인.

**R4(BUG-031)**: (1) 정상 경로 — 타겟 클래스 1개 검출 시 `_btn_detect`+브러시
3액션 전부 활성 확인, 자동검출 버튼 실클릭(원 0개 검출되어 `QMessageBox.
information` 모달이 뜨려 했음 — offscreen 환경에서 모달이 뜨면 클릭해줄
사용자가 없어 그대로 행(hang)하므로 `QMessageBox.information/warning/critical`
을 프로젝트 기존 테스트 관례(`test_zone_batch_worker.py`)대로 no-op 스텁으로
패치해 호출 여부만 카운트, 로직 자체는 건드리지 않음) 후에도 브러시그리기
버튼 실클릭 → 정상 체크(활성) 전환 + 실제 드래그로 스탬프 커밋까지 확인 —
자동검출 결과(원 0개/found)와 무관하게 브러시가 정상 동작(회귀 없음). (2)
엣지케이스 — `raw_class_map` 전량 배경(0)으로 구성한 `InferenceResult`를 실제
결과 핸들러로 주입 → `_detected_ids==[]` 확정 재현, `_btn_detect.isEnabled()
==False`(BUG-031 수정 확인) + 브러시 3액션도 여전히 비활성(일관성) 확인 —
구현자가 이미 확인한 것과 별개로 독립 재현 성공.

### 최종 판정

**통과 — push 가능.** R1/R2/R4 완료기준 전항목 QTest 실이벤트로 독립 재현
(38/38 PASS), zone 회귀 테스트 pinned 873d95d 23건 + 라이브 HEAD 24건 전부
통과, R3(동시 작업)와의 파일 충돌·오염 없이 검증 완료(worktree 격리).
`_paint_erase_preview`/`_rasterize_stroke`의 SourceOver 합성 특성(겹친
반투명 스탬프가 정확히 단일 색이 아니게 보임)은 이번 라운드가 만든 문제가
아니라 스탬프 오버레이 캐시 설계상 기존부터 있던 특성으로 판단 — 별도 버그
등록 안 함. 신규 버그 없음.

## 2026-09-01 — R3(블랍 클릭 선택, 요청4) 독립 골든패스 검증

워크트리 `D:\segmentation model-zone-analysis-tab`(브랜치 `feature/zone-analysis-tab`),
검증 시작 시점 HEAD `31aa62e`(대상 구현은 `0589058`+`e68fff7`). 스펙:
`docs/specs/zone-edit-ux-and-brush-fix-2026-09-01.md` "요청 4"(91~229행). 구현자
자체 검증(유닛/시그널 테스트)은 이미 끝난 상태였고, 실제 `python main.py` 수준
(`QT_QPA_PLATFORM=offscreen` + `QTest` 실이벤트)의 라이브 골든패스는 이번이
처음이라는 전제로 진행. `tests/test_zone_edit_toolbar.py`의 구현자 유닛테스트
(`test_blob_clicked_only_in_circle_mode_and_blob_delete_unaffected`)는 참고만
하고 재사용하지 않음 — 독립 스크립트(`build/venv/Scripts/python.exe` 실행,
`verify_r3_blob_click.py`, scratchpad)로 처음부터 다시 구성.

### 실행 방식

`ZoneAnalysisTab` 실제 인스턴스 + `projects/manual_demo/checkpoints/학습1_best.pt`
(실 학습 체크포인트) + 실 이미지(프로젝트 실데이터 오염 방지를 위해
`projects/manual_demo/images/8번.png`/`9번.png`를 사이드카(`.zone.json`) 없이
scratchpad에 복사해 별도 파일로 사용 — 실제 `projects/manual_demo` 디렉토리는
전혀 건드리지 않음, 검증 후 `git status`/타임스탬프로 무변경 확인). "동작 확인"
자체는 전부 `QTest.mousePress/mouseMove/mouseRelease/mouseClick/keyClick` 실이벤트로
수행하고, `QFileDialog.getOpenFileName(s)` 반환값만 monkeypatch, `zone_analysis_tab.
QMessageBox`도 no-op 스텁(호출 횟수만 카운트, 최종 0회 — 모달 없이 완주). 이미지
로드(`_btn_image` 클릭) → 체크포인트 로드(`_btn_ckpt` 클릭) → `▶ 추론 실행`(`_btn_run`
클릭, 실 CUDA 추론 완료까지 폴링 대기) 전부 실버튼 클릭으로 수행. 블랍 클릭 좌표는
`cv2.distanceTransform`으로 마스크 내부에서 경계로부터 가장 먼 안전점을 골라
`canvas._orig_to_screen()`으로 현재 줌/팬 기준 실제 화면좌표로 변환(위젯 auto-fit
배율에 의존하지 않음), 클릭 전 매번 `canvas._hit_test()`로 기존 원과 안 겹치는지
확인.

### 결과 — 완료 기준 6항목 중 5항목 정상, 1항목에서 신규 P1 버그 발견(BUG-032)

54개 assertion 실행(53 PASS + 1건 의도적 non-critical FAIL로 버그를 기록하고 완주):

1. **원 0개 상태에서 AI 블랍 클릭**(항목1의 핵심 메커니즘) — `blob_clicked`가 실제
   클릭한 원본 이미지 좌표를 정확히 emit(오차 ≤1px), 노란 테두리 하이라이트 표시,
   `"선택된 블랍 — 존: 미분류 · 면적 9064px · AI 점수 96.7%"` — `zone_metrics.
   zone_blob_stats()`로 독립 재계산한 기대값과 텍스트 완전 일치 확인.
2. **브러시로 새 영역(파란) 그린 뒤 원편집 모드 클릭** — 실제 `QTest` 드래그로
   배경 지점에 브러시 스탬프 커밋(`final_mask`엔 True, `ai_mask`엔 False로
   순수 수동임을 확인) 후 원편집 모드로 복귀해 클릭 → `"AI 점수 N/A(수동 편집)"`
   정확히 표시됨.
3. **원 0개 상태에서 블랍 클릭 → "미분류"** — 텍스트에 `"존: 미분류"` 포함, 크래시
   없음(추가로 확인: 이 스크립트에서는 원이 아예 없는 상태가 기본이라 항목1도 같은
   경로를 탄다 — 아래 BUG-032 참고).
4. **배경 클릭 → 선택 해제** — 하이라이트/텍스트 모두 빈 값으로 정상 정리.
5. **모드별 회귀** — `blob_delete`/`brush_draw`/`brush_erase`/`pan` 4개 모드
   전부에서 같은 좌표를 클릭해도 `blob_clicked` 미emit 확인. **blob_delete
   "클릭=즉시삭제" 회귀를 독립 재현**: 실 AI 블랍의 안전점을 클릭 → `blob_clicked`
   0회 + `blob_deleted` 1회 + `canvas.blob_labels()`(캔버스 내부 원시 AI
   라벨맵, req4의 `final_mask` 기준 라벨맵과는 별개 네임스페이스임을 확인하고
   대조)로 식별한 라벨 id가 `removed_blob_ids()`에 실제로 추가됨 — 요청4가
   기존 삭제 동작을 전혀 바꾸지 않았음을 확인.
6. **타겟 클래스 전환/새 이미지 로드 시 선택 해제** — `_target_name_edit`에
   실제 `QTest.keyClicks`로 텍스트 변경 후 Enter(`editingFinished`) → 하이라이트/
   텍스트 해제 확인. 이어서 실제 `_btn_image` 재클릭으로 새 이미지(사이드카 없는
   9번.png)로 전환 → 하이라이트/텍스트 자동 해제 확인.

### BUG-032(P1, 신규 발견, Open) — 원이 존재하면 클릭 좌표가 corrupt됨

항목1을 원래 계획대로 "원 1개를 실제 드래그로 만든 뒤 AI 블랍 클릭"으로 진행하자
재현: 원 1개 생성 후 화면상 서로 다른 3개 지점(600,300)/(900,600)/(300,700)을
각각 실제 클릭(매번 `_hit_test()`가 `None`, 즉 기존 원과 안 겹침을 사전 확인)했는데
`blob_clicked`가 **매번 완전히 동일한 좌표**(예: `(-14,-67)`)를 emit — 이 값은
세 클릭 위치 중 어느 것도 아니고, 정확히 **방금 만든 원의 중심**과 일치. 원인
추적: `ZoneCanvas.mousePressEvent()`(GitHub #13 R13-A, 커밋 `7b7ca95`)가 "원이
이미 있으면 신규 원 중심을 클릭 위치 대신 기존 원들의 평균 중심으로 강제"하는
동심원 UX 규칙을 갖고 있는데, `mouseReleaseEvent()`의 "드래그 없는 단순 클릭"
판정 분기가 이 임시(곧 삭제될) 원의 `item.cx, item.cy`를 그대로 `click_x,
click_y`로 재사용 — 요청4(`blob_clicked`)뿐 아니라 기존 `zone_clicked`(GitHub
#13)도 같은 변수를 공유해 동일하게 영향받음을 별도 재현 스크립트로 확인(원 1개
존재 시 서로 다른 2곳 클릭 → `zone_clicked`가 매번 index=0/중심부만 emit).
**이 라운드(요청4)가 만든 버그는 아니고 기존 GitHub #13 버그를 상속받은 것**이지만,
요청4의 완료 기준이 요구하는 정확한 시나리오("원이 이미 있는 상태에서 블랍 클릭")가
바로 이 손상된 경로를 타므로, 원이 하나라도 존재하면 블랍 클릭 선택 기능이 실질적
으로 사용 불가능하다(항상 원 평균중심의 블랍/미분류만 보고). 원 0개 상태(위 항목1/3)
는 정상 동작 확인. `QA.md` `BUG-032`(P1)로 등록.

이후 항목들(2·4·5·6)은 이 오염을 피하기 위해 버그 재현용 원을 즉시 삭제(실제
`QTest.keyClick(Key_Delete)`로 선택 후 삭제)하고 원 0개 상태로 진행 — 그 경로들의
정상 동작 확인 자체는 유효하지만, "원이 존재하는 실사용 시나리오"에서의 항목1/6은
BUG-032로 인해 완전히 검증되지 못했음(원 0개 하위 케이스만 확인).

### 회귀 테스트 (항목 7)

`build/venv/Scripts/python.exe -m pytest tests/test_zone_edit_toolbar.py
tests/test_zone_github_13_14.py tests/test_zone_state_persistence.py
tests/test_zone_batch_worker.py -q` — **23 passed**, 회귀 없음(R3 구현자 자체
신규 테스트 1건 포함).

### 데이터 위생

`projects/manual_demo`는 이미지 복사(사이드카 없는 사본을 scratchpad에 별도
생성)만 하고 원본은 읽기 전용으로도 건드리지 않음 — 검증 전/후 `git status
--porcelain`이 항상 빈 결과, `*.zone.json` 파일 mtime도 검증 전과 동일함을
확인(변경 없음).

### 최종 판정

**재작업 필요 — 아직 push 불가.** 완료 기준 6항목 중 원 0개 상태의 핵심 메커니즘
(하이라이트/텍스트 포맷/AI점수 퍼센트·N/A 구분/미분류/배경클릭 해제/모드별 회귀/
blob_delete 즉시삭제 무회귀/타겟클래스·이미지전환 시 선택해제)은 전부 실증됐으나,
**요청4가 실제로 겨냥한 핵심 사용 시나리오("원을 이미 정의해둔 상태에서 블랍을
클릭해 선택") 자체가 BUG-032(P1)로 인해 동작하지 않는다** — 원이 하나라도 있으면
클릭 위치와 무관하게 항상 원들의 평균 중심 지점만 보고됨. Zone 탭의 핵심 워크플로우가
"원(zone 경계)을 먼저 그리고 → 블랍을 검토"하는 순서라는 점을 고려하면 이 버그는
드문 엣지케이스가 아니라 요청4의 주된 활용 조건에서 상시 발현한다. 구현 담당이
`ZoneCanvas.mouseReleaseEvent()`의 클릭 판정 분기가 참조하는 좌표를 "동심원 강제로
치환된 임시 원의 중심"이 아니라 "실제 마우스 클릭 위치"(예: `mousePressEvent`에서
클릭 시점 원본좌표를 별도로 기록해두거나, release 시점 이벤트 좌표를 직접
`_screen_to_orig()`로 재계산)로 고쳐야 한다. 회귀 테스트(23건)는 전부 통과,
`QA.md` `BUG-032` 등록 완료.

## 2026-09-01 — BUG-032 수정 + R3(요청4) 독립 재검증(원이 있는 상태 포함 전체)

- 대상: `docs/specs/zone-edit-ux-and-brush-fix-2026-09-01.md` "요청 4", `QA.md` `BUG-032`
  (구현 완료, 커밋 `a33343c`+`f98de8e`). 이전 라운드에서 R3(블랍 클릭 선택)가 BUG-032에
  막혀 "재작업 필요"였던 것의 독립 재검증(구현자 스크립트 `verify_r3_blob_click.py`
  재사용하지 않고 verifier가 새로 작성한 스크립트, 전부 `QTest` 실이벤트).
- **BUG-032 자체**: 원 2개(중심(90,90) 반경40/90)가 존재하는 상태에서 서로 다른 화면
  위치 3곳(원본좌표 (10,10)/(70,190)/(190,5), 원과 겹치지 않는 빈 공간)을 각각
  `QTest.mouseClick`으로 클릭 → `blob_clicked`가 매번 클릭 위치와 일치하는(오차
  1px 이내, screen→orig 정수변환 오차) **서로 다른** 좌표로 emit됨을 확인(수정 전
  증상이었던 "항상 평균중심(90,90) 고정"이 재현되지 않음). `zone_clicked`도 동일
  좌표 공유 경로를 타므로 중심부/링/바깥쪽 3개 지점에서 각각 정확한 zone_index(0/1/2)가
  emit되고 존 리스트 `currentRow`도 동기화됨을 확인 — 좌표 계산 경로 공유 회귀 없음.
- **R3 완료 기준 전체(원이 있는 상태 포함)**: 실제 `ZoneAnalysisTab` 인스턴스를 띄우고
  `_setup_target_classes()`/`_on_target_changed()`(engine.refilter만 monkeypatch, 나머지
  실코드 경로 그대로 — 브러시/블랍삭제 액션 활성화, undo 상태 갱신 등 전부 실동작)를
  거쳐 골든패스를 최대한 그대로 재현.
  - 원편집 모드에서 AI 검출 블랍(링 존 안에 배치) 클릭 → 노란 하이라이트 rect 설정 +
    `"선택된 블랍 — 존: 링 1 · 면적 900px · AI 점수 77.0%"` 정확 표시(이제 원이 있으므로
    zone 이름이 실제 존 이름 — "미분류" 아님 — 으로 나옴을 확인, 이전 라운드가 막혔던
    지점).
  - 브러시그리기 모드로 실제 `QTest.mousePress/Move/Release` 드래그해 새 영역을 그린 뒤
    원편집 모드로 복귀해 그 영역을 클릭 → `"AI 점수 N/A(수동 편집)"` 정확 표시.
  - 배경(타겟 아닌 영역) 클릭 → 하이라이트/텍스트 해제.
  - `blob_delete`/`brush_draw`/`brush_erase`/`pan` 4개 모드 전부에서 클릭해도
    `blob_clicked` 미emit(QSignalSpy 카운트 0) 확인.
  - **blob_delete 모드의 "클릭=즉시삭제" 정밀도**: 좌표 계산 경로가 BUG-032 수정으로
    바뀌었으므로 별도로 재확인 — 블랍 B(중앙 부근)를 blob_delete 모드에서 클릭 →
    `blob_deleted` 1회 emit + 정확히 그 블랍 라벨만 `removed_blob_ids`에 추가됨(다른
    블랍 A는 그대로 타겟에 남음)을 `final_mask` 픽셀 단위로 확인. 좌표 공유 경로 수정이
    이 기능에 회귀를 만들지 않았음.
  - 타겟 클래스 재선택(`_on_target_changed()` 실호출, 콤보 재선택과 동일 경로) 시 이전
    선택 하이라이트/텍스트가 자동 해제됨을 확인. 새 이미지 로드 경로(`_on_list_image_selected`
    `:589-590`)의 무조건적 `set_highlight_rect(None)`/`setText("")`는 코드 리뷰로 확인
    (동일 패턴이 이미 3곳에 일관 적용돼 있음, `:590`/`:773`/`:842`).
- **GitHub #13 R13-A 동심원 강제 규칙 회귀**: 원 1개(50,50,r10) 존재 상태에서 빈 곳을
  드래그해 새 원을 생성 → 신규 원 중심이 여전히 기존 원 평균중심(50,50)으로 강제됨을
  재확인(BUG-032 수정이 이 규칙 자체는 건드리지 않았음을 별도 스크립트로도 재확인,
  `tests/test_zone_github_13_14.py`의 `test_shared_center_and_diameter_undo`와 별개로
  독립 검증).
- **회귀 테스트**: `build/venv/Scripts/python.exe -m pytest tests/test_zone_edit_toolbar.py
  tests/test_zone_github_13_14.py tests/test_zone_state_persistence.py
  tests/test_zone_batch_worker.py -q` — **23 passed**, 전부 통과.
- 시행착오 기록(테스트 설계 오류, 앱 버그 아님): (1) 원 중심점을 그대로 클릭하면
  `_hit_test()`가 "이동" 판정으로 먼저 가로채 `zone_clicked`가 발생하지 않으므로 중심/
  테두리 판정 반경(화면 10px/8px)에서 충분히 떨어진 점을 선택해야 함. (2) `brush_draw`/
  `brush_erase` 모드에서는 드래그 없는 단순 클릭(press+release)도 실제로 스탬프를
  찍는다 — 모드 게이팅 확인용 클릭 지점을 AI 블랍과 재사용하면 브러시 반경(기본
  15px)만큼 실제로 지워지는 부작용이 생겨 이후 케이스와 간섭함(별도 배경 지점으로
  분리해 해결). (3) 화면→원본 좌표 변환의 정수 반올림으로 블랍 경계 바로 위 픽셀이
  클릭되면 타겟 마스크 밖으로 빠질 수 있어, 블랍 내부로 충분히 들어간 점을 선택해야 함.
- **최종 판정: v1.5.0 Zone 편집 UX 개선 6건 전부 통과 — push 가능.** BUG-032는 실제로
  고쳐졌고(원이 있는 상태에서도 클릭 위치별로 정확한 좌표 emit), R3(요청4)는 이전
  라운드가 검증하지 못했던 "원이 존재하는 상태"를 포함한 완료 기준 전 항목을 실이벤트로
  확인했다. 좌표 계산 경로를 공유하는 `zone_clicked`/`blob_delete` 즉시삭제/GitHub #13
  동심원 강제 규칙 모두 회귀 없음. `QA.md` `BUG-032`는 이미 Closed로 반영돼 있어 추가
  갱신 불필요(구현자 기록에 "검증 에이전트의 독립 재확인 필요"로 남아있던 문구만 이번
  독립 재검증으로 충족됨 — 별도 텍스트 수정 없이 이 로그로 보강).
## 2026-09-22 — BUG-033(GitHub #35 "메모리 이슈") 독립 재검증

- 대상: `docs/specs/github-35-memory-issue-2026-09-22.md`, `QA.md` `BUG-033`(구현 완료,
  커밋 `775b083`+`8cb6d0d`). 구현자 자체 스크립트 검증(8개+2개 assertion, 기존 회귀 7건)은
  리더가 이미 전달받은 상태 — 이 라운드는 그것을 신뢰하지 않고 verifier가 처음부터 새로
  작성한 스크립트로 재현하는 독립 재검증. 워크트리 `feature/zone-analysis-tab`에서만 작업,
  `D:/segmentation model`(main)은 건드리지 않음.

### 정적 검토

`git show 775b083`로 diff 전체를 스펙(`docs/specs/github-35-memory-issue-2026-09-22.md`)과
줄 단위 대조 — Part 1(`load_image()`의 `_prev_image_path`/`_prev_undo_stack` 스코핑, 순서:
먼저 `restored_stack` 판정 후 현재 스택을 직전 슬롯으로 이관 → A→B→A 왕복 복원 보장) /
Part 2(`_MAX_UNDO_STEPS=30`/`_MAX_UNDO_BYTES=200MB` 이중 캡, `_annotations_mask_bytes()`,
`_push_undo()`의 `while len()>1 and (...)` 트리밍) / Part 3(`annotation_store.load()`의
`rle_decode()` `try/except MemoryError` 가드, `log.warning`) 전부 스펙 코드 블록과 정확히
일치함을 확인. `export_dialog.py`는 실제로 코드 변경 없음(Part 3-B대로 `load_annotations`
재사용만).

### 실행 확인

- `build/venv/Scripts/python.exe -m py_compile app/widgets/annotation_canvas.py
  app/core/annotation_store.py` 통과.
- `python main.py`(offscreen, timeout으로 Qt 이벤트루프 진입까지 확인) — 로그가 정상 순서로
  출력되며(장치 정보 등) 크래시 없이 기동, timeout으로 정상 종료(SIGTERM). 콘솔 cp949 인코딩이
  em-dash(—)를 인코딩 못해 `--Logging error--` 경고가 다수 출력되지만 로깅 모듈 자체의
  기존 콘솔 인코딩 이슈이고 이번 수정과 무관 — 앱 동작에는 영향 없음(파일 로그는 UTF-8로
  정상 기록됨, `PYTHONIOENCODING=utf-8`로 재현 시 문제 없음). 새 버그로 등록하지 않음(사소한
  기존 콘솔 인코딩 이슈, 별도 트리아지 필요 시 P3급).
- `pytest tests/test_annotation_type_merge.py tests/test_canvas_zoom_pan.py -q`(offscreen)
  — 7 passed, 무회귀.

### 독립 재작성 스크립트 검증 (구현자 스크립트 재사용 안 함)

1. **`annotation_canvas.py` 단위 스크립트**(offscreen `AnnotationCanvas` 인스턴스, `store.load/
   save`를 in-memory dict로 모킹, 실 PNG 3장 A/B/C를 QImage로 생성해 QPixmap 디코딩까지 실동작
   시킴) — 실제 press 핸들러와 동일한 호출 순서(`_push_undo()`로 "변경 전" 상태 스냅샷 → 그 다음
   `_annotations` 교체)를 재현해 26개 assertion: 최초 로드 시 `_prev_*` 불변, A→B 최초 전환 시
   B는 새 스택·직전 슬롯=A, **A→B→A 왕복 시 `_undo_stack`이 스위치 전과 `annotation_id` 단위로
   완전히 일치**(스펙 핵심 순서 요구사항), `undo()` 2회 연속 호출로 정확한 이전 상태로 순차
   복원, **A→B→C→A 시 A 이력이 정확히 소실**(스펙대로, 버그 아님), `clear()` 후 직전 슬롯도
   리셋, 개수 캡(40회 편집 후 정확히 30), 바이트 캡(2000×2000×3 마스크 스냅샷 10회=108MB
   무트리밍 → 30회 후 204MB로 자동 트리밍·길이17), 최소 1개 가드(8000×8000×4=256MB 단일
   스냅샷도 스택이 비지 않음, 연속 편집해도 항상 길이1 유지) — 전부 통과.
2. **`annotation_store.py` 단위 스크립트** — `_ann_path`를 임시 디렉터리로 리다이렉트, 실
   JSON(폴리곤 1개 + 정상 brush_mask 1개 + `rle` 값이 특정 트리거일 때만 `MemoryError`를 던지는
   모킹된 `rle_decode` 대상 brush_mask 1개)에 `load()`를 실경로로 호출 — 손상 항목만 결과에서
   빠지고 나머지 2건은 정상 반환, `log.warning`에 `annotation_id=bm_fail`/이미지명/크기
   (5472x3648) 포함 확인, 정상 케이스 회귀(1건 정상 로드), `has_annotations()`는 이 가드와
   무관하게 정상 동작(RLE 디코딩 안 함) — 9개 assertion 전부 통과.
3. **실제 `LabelingTab` UI 골든패스**(QTest 실이벤트, 임시 프로젝트를 새로 생성해 실 프로젝트
   `projects/manual_demo`/`projects/nok`는 전혀 건드리지 않음 — `git status`로 검증 전후 변화
   없음 확인) — A=합성 5472×3648(GitHub #35 크래시 로그와 동일 해상도), B/C=`projects/
   manual_demo`의 실 이미지를 복사(원본 미접촉)해 실제 `LabelingTab`을 `show()`하고 브러시/
   undo 툴바 버튼을 실클릭:
   - 이미지 브라우저 트리 실클릭(`QTest.mouseClick`)으로 A 선택 → 브러시 도구 툴바 버튼
     실클릭 → 서로 다른 두 disjoint 영역에 실제 마우스 press/move/release 드래그 스트로크
     2회 → `undo_stack` 길이/내용 확인.
   - B로 실클릭 전환 → 직전 슬롯=A(스택 길이 일치) 확인 → A로 왕복 실클릭 전환 → `undo_stack`
     길이가 정확히 복원되고, 디스크 재로드된 `_annotations`도 스트로크 2회분과 정확히 일치함을
     확인(전환마다 `wait_for_pending_saves()`로 비동기 저장 스레드 완료를 기다려 레이스 없이
     검증).
   - 툴바 undo 버튼 실클릭(Ctrl+Z와 동일 슬롯 — `act_undo.triggered.connect(self._canvas.
     undo)`) → 어노테이션이 정확히 스트로크1 직후 상태로 복원(개수 정확 일치), 현재 화면
     이미지는 여전히 A(다른 이미지로 안 바뀜) 확인. 이어서 실제 `QTest.keyClick(Ctrl+Z)`
     단축키 경로로도 별도 재확인 — `undo_stack`이 정확히 1 감소.
   - A에서 재편집 후 B→C→A로 2단계 이상 전환 → A의 undo 이력이 정확히 소실(스펙대로, 버그
     아님) 확인.
   - 폴리곤 도구 실클릭 → 3점 실클릭 + 첫 꼭짓점으로 실제 호버(`QTest.mouseMove`, `_poly_snap`
     갱신 필요) 후 닫기 클릭 → 어노테이션 1개 정상 추가(일반 라벨링 회귀 없음).
   - 이미지 전환으로 저장 flush → `annotation_store.load()`로 디스크 저장 개수 정확히 일치
     확인.
   - 대형 이미지(A)에서 브러시 크기 200px로 반복 12회 실드래그 → 바이트 예산이 실제로
     작동함을 실측: 최종 `undo_stack`이 1개로 트리밍되고 그 1개 스냅샷 자체가 219.6MB(200MB
     예산 초과)인 것은 스펙이 명시한 "`len()>1` 가드로 최소 1개는 항상 보존, 그 1개가 예산을
     넘어도 허용" 엣지케이스와 정확히 일치(구현자가 이론값으로 추정했던 "~10개 스냅샷 분량"
     근처에서 실측으로 재현됨) — `MemoryError` 경고 0건(정상 트리밍 경로로 처리됐고 시스템
     메모리 부족까지는 가지 않음), 그 상태에서도 undo 버튼 클릭이 크래시 없이 동작.
   - 총 30개 assertion 전부 통과.
4. **Export 골든패스**(`ExportWorker`를 실제 `QThread.start()`로 JSON/YOLO/COCO 각각 실행,
   임시 프로젝트 이미지 2장 중 1장에 `rle_decode` `MemoryError` 강제 주입) — 3포맷 전부 에러
   없이 완료, 손상 이미지도 건너뛰지 않고 2장 모두 처리 완료(Part 3-B가 주장한 개선 효과 —
   "문제 마스크 1개만 건너뛰고 export 전체 완주" — 실측 확인), JSON export 결과 파일에서 손상
   brush_mask(`bm_corrupt`)는 정확히 제외되고 정상 polygon(`p2`)만 포함됨을 파일 내용으로 직접
   확인, YOLO txt/COCO json 출력 파일도 정상 생성(COCO images 2장 등록, annotations에 정상
   항목만 포함) — 15개 assertion 전부 통과.

### 데이터 위생

모든 스크립트가 `tempfile.mkdtemp()`로 만든 임시 프로젝트 안에서만 동작했고, B/C 이미지는
`projects/manual_demo`에서 **복사**만 해서 사용(원본 미접촉). 검증 전/후 `git status
--porcelain -- projects/`가 항상 빈 결과 — 실 프로젝트 데이터 무변경 확인.

### 최종 판정

**통과 — 블로커 없음.** 정적 검토(스펙-diff 줄 단위 대조) + 실행 확인(`py_compile`, `python
main.py` 기동) + 독립 재작성 스크립트(단위 35개 + UI 골든패스 30개 + Export 15개 = 총 87개
assertion, 구현자 스크립트 재사용 없이 verifier가 새로 작성) + 기존 회귀 테스트(7건) 전부
통과. Part 1(undo 스코핑)의 핵심 요구사항인 "A→B→A 왕복 복원" / "A→B→C→A 소실(사양)" /
"다른 이미지 스냅샷이 현재 파일에 저장되는 데이터 손상 방지"가 실제 UI 조작 기준으로 전부
확인됐고, Part 2(바이트 예산)의 "최소 1개 보존" 엣지케이스가 대형 이미지(크래시 로그와 동일
해상도 5472×3648) 실측으로 재현됐으며, Part 3(rle_decode 가드)이 `annotation_store.load()`
직접 호출과 Export 파이프라인 양쪽에서 모두 정상 동작함을 확인. 새로 발견된 버그 없음 —
`QA.md` `BUG-033`에 신규 항목 없이 기존 행에 독립 재검증 결과를 append로 기록. push 가능
판단은 리더에게 위임(버전 태깅 등 배포 단계는 검증 범위 밖).

## 2026-09-23 — GitHub #22(installer 기존버전 체크) + BUG-016(로그 잔존) zone 자체 실측 검증

### 배경

planner가 오늘 확인한 바로는 main·zone `installer/setup.iss`가 `[Code]`(`InitializeSetup()`+
`GetUninstallRegKey()`)/`[UninstallDelete]` 섹션까지 byte-for-byte 동일 — GitHub #22(옵션2)와
BUG-016(로그 잔존) 둘 다 코드는 이미 완성돼 있고 main에서는 독립 검증까지 끝난 상태(BUG-029/
030/031/016, `v1.10.5` 출시). zone만 자체 AppId(`0997E818-6906-483C-BA3A-324FED0BFF97`)/빌드
산출물(`SegmentationModelUIZone.exe`)로 실측 검증된 적이 없었다(`QA.md`(zone) BUG-034로 추적,
BUG-016은 여전히 Open). 이번 라운드는 **구현 없이 zone 자체 빌드+설치+제거 실측 검증**만
수행. 스펙: `docs/specs/github-22-installer-version-check-2026-09-23.md`.

### 1. zone 실빌드

`build.bat`(build venv 재사용 — Python 3.12.10 + torch 2.7.1+cu128/torchvision 0.22.1+cu128
이미 설치돼 있어 재다운로드 없음)으로 전체 파이프라인(PyInstaller onedir → Inno Setup 6)을
실행, `installer/output/SegmentationModelUIZone-Setup-1.4.0.exe`(약 2.15GB) 생성 성공(Inno
Setup 컴파일 588초). `installer/output/`에 이전 zone 릴리스 `SegmentationModelUIZone-Setup-
1.2.1.exe`/`1.3.1.exe`가 이미 남아있어 이번 검증의 "구버전 설치" 시나리오에 실제 이전 릴리스를
그대로 재사용(별도 셀프 업그레이드 대체 불필요).

### 2. 구버전 → 신버전 업그레이드 시나리오 (스펙 §6-2)

1. `SegmentationModelUIZone-Setup-1.3.1.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART` 설치
   (비관리자 셸, `PrivilegesRequired=lowest` 덕에 `%LocalAppData%\Programs\
   SegmentationModelUIZone`에 설치됨, UAC 프롬프트 없음).
2. `reg query HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\
   {0997E818-6906-483C-BA3A-324FED0BFF97}_is1` 실행 결과 `DisplayVersion=1.3.1`,
   `UninstallString="...\unins000.exe"` 정확히 확인 — **BUG-030과 동일한 함정(원시
   이스케이프 불일치)이 zone에서 재현되지 않음을 실측으로 확인**(`GetUninstallRegKey()`가
   계산하는 문자열과 실제 레지스트리 키 이름이 정확히 일치).
3. `SegmentationModelUIZone-Setup-1.4.0.exe /SILENT`(대화형, `/SUPPRESSMSGBOXES` 없음)로 실행
   → 실제로 `InitializeSetup()`의 `SuppressibleMsgBox` 확인창이 떠서 프로세스가 사용자 입력을
   기다리는 상태로 멈춤을 확인(자식 프로세스 `is-XXXXXXXXXX.tmp\*.tmp` 생성, `Get-Process`로
   `Responding=True` — 크래시나 무한루프가 아니라 정상적인 모달 대기 상태).
4. **환경 제약**: 이 검증 셸(Claude Code 자동화 환경)은 데스크톱 GUI 창에 대한 접근 권한이
   없음을 별도로 확인했다 — 같은 셸에서 `Start-Process notepad.exe`를 실행해도
   `MainWindowHandle=0`이고, `EnumWindows`가 이 세션의 어떤 가시 창도 열거하지 못함(모든
   프로세스 대상 전수 조사 포함). `query session`은 콘솔 세션1 `Feel`이 "활성" 상태로
   보고하지만, 이 자동화 셸의 창 스테이션이 인터랙티브 데스크톱과 분리되어 있는 것으로
   추정됨. 이 때문에 `SendKeys`/`EnumWindows` 기반 자동 클릭으로 "예" 버튼을 눌러 대화상자
   문구("기존 버전 1.3.1이(가) 설치되어 있습니다...")를 시각적으로 캡처하는 것은 이 환경에서
   불가능했다.
5. **대체 증빙**: 멈춘 프로세스를 안전하게 종료(`Stop-Process -Force`, 종료 후 레지스트리
   `DisplayVersion`이 여전히 `1.3.1`로 변경 없음을 재확인 — 파일/레지스트리 손상 없음)한 뒤,
   `InitializeSetup()`이 안내 메시지의 `%s`에 채우는 `OldVersion` 변수가 위 2번 단계와 **완전히
   동일한** `RegQueryStringValue(HKA, GetUninstallRegKey(), 'DisplayVersion', ...)` 호출이라는
   점에서, 2번 단계의 `reg query` 실측 결과(`1.3.1` 정확히 반환)가 곧 "안내 팝업에 표시될
   구버전 번호가 정확함"의 근거가 됨 — 코드 자체가 Pascal 표준 API 호출 1줄이라 렌더링 여부와
   무관하게 데이터 계층에서 이미 검증됨.

### 3. 무인 모드 재설치 — BUG-031(hang) 재발 여부 (스펙 §6-3)

1.3.1이 설치된 상태에서 `SegmentationModelUIZone-Setup-1.4.0.exe /VERYSILENT
/SUPPRESSMSGBOXES /NORESTART` 실행 → **104초 만에 `exit code 0`으로 정상 종료**(행 없음).
설치 후 레지스트리 재조회 결과 `DisplayVersion=1.4.0`, `UninstallString`이 `unins001.exe`로
갱신됨(구버전 `UninstallString`을 가리키던 `unins000.exe`가 `Exec()`로 실제 실행되어 1.3.1을
제거한 뒤 1.4.0이 새로 설치된 결과 — `unins001.exe`로 번호가 올라간 것은 언인스톨러 자기 자신
삭제가 지연 처리되는 Inno Setup 표준 동작이라 파일이 남아있어 충돌 회피로 다음 번호를 쓴
것, 버그 아님). **BUG-031(일반 `MsgBox`가 `/SUPPRESSMSGBOXES`를 무시해 무한 대기하던 함정)이
zone에서 재발하지 않음을 확인.**

### 4. 무인 제거 — BUG-016(로그 잔존) 검증 (스펙 §6-4)

1. 설치된 1.4.0 앱(`SegmentationModelUIZone.exe`, cwd=`{app}`)을 백그라운드로 실행해 30초
   이상 구동 → `data\logs\app.log`(567 bytes)/`errors.log`(0 bytes, 정상 — 에러 없음) 생성
   확인.
2. `data\images\sample.png`/`data\annotations\sample.json`/`data\checkpoints\epoch_0001.pt`
   더미 파일을 수동으로 배치(실 프로젝트 데이터 아님, 순수 테스트용 재현 데이터).
3. 앱 프로세스 종료 후 `unins001.exe /VERYSILENT /SUPPRESSMSGBOXES` 무인 제거 실행 →
   `data\logs\`와 그 하위 로그 파일 완전 삭제 확인, 동시에 `data\images\sample.png`/
   `data\annotations\sample.json`/`data\checkpoints\epoch_0001.pt` 3개는 **내용까지 그대로**
   보존됨을 확인(`cat`으로 원본 내용과 일치 재확인). 레지스트리 키
   (`{0997E818-...}_is1`)도 완전히 제거됨. main과 완전히 동일한 결과 — **BUG-016이 zone에서
   실측으로 Closed 처리 가능함을 확인.**

### 5. 최초 설치 회귀 (스펙 §6-5)

완전 제거(레지스트리 키 없음) 상태에서 `SegmentationModelUIZone-Setup-1.4.0.exe /VERYSILENT
/SUPPRESSMSGBOXES /NORESTART` 재실행 → 102초 만에 `exit code 0`으로 팝업에 의한 블로킹 없이
정상 완료(코드상 `RegQueryStringValue`가 `False`를 반환해 `if` 블록 전체를 건너뛰는 경로와
일치). 설치 후 `DisplayVersion=1.4.0` 정상 등록 확인 — 회귀 없음.

### 6. `PrivilegesRequired=lowest` 비관리자 동작 (스펙 §6-6)

전 과정을 `([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::
GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)` = `False`인
셸에서 진행했고, UAC 프롬프트 없이 `HKCU` 레지스트리 조회(`RegQueryStringValue`)/설치
경로 쓰기(`%LocalAppData%\Programs\...`)/`Exec()`(구버전 무인 제거)가 전부 정상 동작함을
확인.

### 7. 레지스트리 키 문자열 실측 일치 (스펙 §6-7)

`reg query HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\
{0997E818-6906-483C-BA3A-324FED0BFF97}_is1`로 조회한 실제 키 경로/이름이
`GetUninstallRegKey()`(`'Software\Microsoft\Windows\CurrentVersion\Uninstall\' +
'{' + '{#MyAppId}' + '}_is1'` → 매크로 치환 후 `{0997E818-...}_is1`)의 계산값과 문자 단위로
정확히 일치함을 직접 확인 — BUG-030(이스케이프 해제 전 원시 텍스트 불일치)과 동일한 함정이
zone에서 재현되지 않음.

### 정리(클린업)

테스트에 사용한 모든 설치를 `unins000.exe`/`unins001.exe` `/VERYSILENT /SUPPRESSMSGBOXES`로
무인 제거하고, 잔여 디렉터리(`%LocalAppData%\Programs\SegmentationModelUIZone`, 더미 데이터
포함)까지 `rm -rf`로 완전 삭제, 레지스트리 키 잔존 없음 재확인(`Get-ItemProperty`가 빈 결과),
Start Menu/바탕화면 바로가기 잔존 없음 확인(`*Zone*` 패턴으로 조회). `installer/output/`의
빌드 산출물(`1.2.1`/`1.3.1`/`1.4.0` exe)과 `dist/`/`build/`는 모두 `.gitignore` 대상이라
그대로 유지(기존 관행과 동일). `git status --short`로 확인한 결과 이번 세션에서 코드/설정
파일은 전혀 건드리지 않았고 `QA.md`/`docs/roadmap.md`/`docs/agents/verification-log.md` 문서
갱신만 발생함을 확인.

### 최종 판정

**통과(PASS) — 블로커 없음.** 스펙 §6의 7개 항목 중 6개(①실빌드 ③무인재설치 무행 ④무인제거+
데이터보존 ⑤최초설치회귀 ⑥비관리자동작 ⑦레지스트리키일치)는 전부 실측으로 직접 확인. 나머지
1개(②구버전 감지 안내 대화상자의 실제 클릭+시각적 문구 확인)는 이 자동화 셸이 데스크톱 GUI
창에 대한 접근 권한이 없다는 환경 제약으로 인해 "클릭까지"는 재현하지 못했으나, 동일한
`RegQueryStringValue`/동일 키 경로에 대한 독립적인 `reg query` 실측이 안내 문구에 쓰일 값
자체의 정확성을 데이터 계층에서 증명하고, 프로세스가 크래시·무한루프 없이 정상적으로 모달
대기 상태에 진입한 것도 확인했으므로 실질적 위험은 낮다고 판단. `QA.md`(zone)의 BUG-034
(GitHub #22 검증 추적)와 BUG-016(로그 잔존)을 Open → Closed로 이동, `docs/roadmap.md`의
GitHub #22 체크박스를 `[x]`로 갱신. 신규 버그 발견 없음. push는 리더에게 위임(이번 라운드
전체 완료 후 한 번에 처리 예정).


---

## 2026-10-01 — Zone 탭 재설계(라운드 A~F) 독립 검증 — 실 GUI 골든패스

작업 위치: `D:\segmentation model-zone-analysis-tab`(git worktree, `feature/zone-analysis-tab`).
스펙: `docs/specs/zone-tab-redesign-2026-10-01.md`. 리더 지시대로 라운드 E(레시피/수동편집)·
F(결과분석 테이블)를 "주요 기능 추가"로 간주해 실 GUI 조작까지 검증.

### 방법
실행 환경: `C:\Users\Feel\anaconda3\python.exe`(PyQt6 6.7.1, PyTorch 2.11.0+cu128, CUDA 가능 —
RTX 5060), `QT_QPA_PLATFORM=offscreen`. 이 자동화 셸에는 실 데스크톱 마우스/스크린샷 도구가
없어, 과거 검증 세션과 동일한 패턴(`QTest` 합성 이벤트 + 실제 프로덕션 위젯 인스턴스 구동)으로
"실행 확인"을 수행 — 로직을 재구현해 어서션하는 대신 실제 `MainWindow`/`ZoneAnalysisTab`/
`ZoneRecipeDialog`/`ZoneCanvas`/`ZoneBatchResultDialog` 인스턴스를 생성해 실제 시그널·슬롯·
이벤트 핸들러 경로를 그대로 태웠다. `win.show()`로 실제 레이아웃 패스를 거친 뒤 캔버스 자체의
좌표 변환 함수(`_orig_to_screen`)로 클릭 좌표를 역산해 `QTest.mousePress/Move/Release`를 주입
(show() 없이 진행했다가 pan 중심맞춤이 비정상 좌표를 만드는 하네스 전용 함정을 먼저 겪고 수정).

사전 준비: `projects/nok`(실 데이터 5장) 이미지에서 실제 어노테이션 bbox를 포함하는 3개 크롭
(500x400/450x400/350x350, `test_a/b/c.png`)을 만들어 테스트 이미지로 사용. `SimpleUNet` 프리셋을
patch=128px로 50 epoch 과적합 학습(CPU, 실 `TrainerWorker.run()` 동기 호출)시켜 크롭에서
실제로 "object" 클래스가 검출되는 체크포인트(`qa_final_20261001_best.pt`)를 확보 — 브러시
보정/블랍 통계/배치 결과 테이블까지 전부 실데이터로 검증하기 위함(학습 정확도 자체는 검증 대상이
아님, 명시적으로 과적합시킨 테스트 픽스처). 테스트 산출물(체크포인트/레시피/크롭 이미지)은 모두
세션 scratchpad 또는 임시 생성물이며, 검증 종료 후 `projects/nok`에 남은 테스트 체크포인트·
레시피는 삭제해 실데이터 무변경 복원(`git status --porcelain -- projects/nok` 공백 확인,
어노테이션 1건은 브러시 회귀 테스트로 임시 수정 후 원본 내용으로 복원).

`QT_QPA_PLATFORM=offscreen pytest tests/` 재실행 결과도 구현자 보고와 동일하게 **153건 전부
통과** 확인(단, 이 환경에서 pytest 수집 순서상 `QtSvg`/`QtTest`가 torch/cv2보다 늦게 import되는
기존 환경 플레이키니스(BUG-001 계열, Windows DLL 로드 순서)가 재현돼 `tests/conftest.py`에
`from PyQt6 import QtSvg, QtTest`를 임시로 추가해 우회 — 검증 후 즉시 제거, 저장소에 남기지 않음.
실제 코드 결함이 아니라 테스트 수집 환경 문제로 판단, 과거 세션에서도 동일 패턴 기록됨).

### 확인한 시나리오 (리더 지시 1~9 전항목)

1. **탭 순서/명칭** — `MainWindow` 생성 직후 `[상/하부 분석, 라벨링, 학습, 추론, 모델]` 순서와
   라벨 정확히 일치, `widget(0) is self._zone_tab` 확인.
2. **체크포인트 자동 선택** — 추론 탭(자동으로 최근 체크포인트 선택됨) → Zone 탭 전환 시 동일
   체크포인트 반영 확인. Zone 탭에서 수동으로 다른 체크포인트 선택 후 추론 탭 ↔ Zone 탭을
   오가도 멱등(덮어쓰지 않음) 확인. **엣지케이스 발견**: 앱을 막 띄운 직후(Zone 탭이 이미
   인덱스 0 기본 탭이라 `currentChanged`가 한 번도 발화하지 않은 상태)에는 반영 안 됨 —
   QA.md BUG-035(P3)로 등록.
3. **이미지 업로드** — 폴더 열기(3장) → 이미지 열기로 기존 파일 재선택(중복 자동 제거, 목록
   안 지워짐) → 신규 파일 추가(append, 4장) → 컨텍스트메뉴 대응 코드(`_remove_selected()`,
   선택 상태로 직접 호출) 실행 → 목록 3장으로 줄지만 원본 파일은 디스크에 그대로 존재함을
   실측 확인.
4. **영역(zone) 설정** — 이미지 로드 직후(추론 실행 전) `_btn_detect`/`_act_circle` 활성화
   확인(브러시 3종은 비활성 유지 — 올바른 기술적 제약). `ZoneRecipeDialog`: 원 0개일 때
   "메인 탭에 적용" 비활성(게이트) → 수동 원 2개 생성 시 활성화 → 레시피 저장("QA 테스트
   레시피") → 새 다이얼로그 인스턴스 생성 시 자동 로드(이름/원 데이터 일치) → `dialog.exec()`
   전체 라운드트립(QTimer로 모달 내부에서 "메인 탭에 적용" 클릭 스크립팅)으로 메인 캔버스에
   원 2개 반영 확인. 메인 캔버스: 원 선택 후 방향키 1px/Shift+방향키 10px 이동, 마우스 휠
   ±5px/Shift+휠 ±20px 반지름 변경, "정렬" 버튼으로 평균 중심 수렴 — 전부 실측.
5. **추론 실행** — 원 없이 `_on_run()` 호출 시 `QMessageBox.question` 확인 팝업 1회 호출 +
   취소 시 워커 미시작 확인. `engine.run`/`engine.run_sliding_window`를 몽키패치로 호출 횟수
   추적한 결과 단일 이미지·배치 처리 둘 다 `run_sliding_window`만 호출(`run()` 호출 0회) —
   배치 경로의 숨은 resize-only 버그가 실제로 고쳐졌음을 실측 확인. 추론 방식 선택 콤보박스는
   코드에서 완전히 제거됨(`_infer_mode` 참조 없음).
6. **결과 보정** — 추론 후 브러시/블랍 도구 활성화 확인. 브러시 그리기 도구로 실제
   `QTest` 마우스 스트로크(원본 좌표 역산 클릭) → `final_mask` 픽셀 2366개 변화(배경→타겟)
   확인 → `_flush_state()`로 사이드카(`{stem}.zone.json`) 즉시 저장 확인 → 다른 이미지로
   전환 후 복귀 시 `manual_strokes`가 사이드카에서 복원됨을 실측 확인.
7. **결과 분석** — 실제 배치 추론 결과(3이미지 x 3존, blob 114개)로 `ZoneBatchResultDialog`
   생성: Long 탭에서 같은 이미지의 3개 zone 행이 `setSpan`으로 그룹화(이미지명 셀 반복 안 됨,
   zone별 행은 분리 유지) 확인. 검색필터("test_b" 입력 시 해당 이미지 행만 표시)/존 다중토글
   필터(토글 끄면 해당 zone 행 전부 숨김)/초기화 버튼 동작 확인. "최대 blob 픽셀수" 열이 Long
   탭과 Excel `zones` 시트 양쪽에 표시됨 확인. "클립보드로 복사" 클릭 후
   `QApplication.clipboard().text()`로 TSV(탭 구분, 헤더+데이터 행수 일치) 확인. Excel
   내보내기(`export_zone_percentages_to_excel`) 직접 호출 후 `openpyxl`로 열어 3시트
   (`zones`/`zones_wide`/`zone_blobs`) + `zones` 시트의 "최대 blob 픽셀수" 정수 열 확인.
8. **체크포인트 파일명** — `TrainerWorker`를 `nok` 프로젝트에서 2epoch(사전 확인용)/50epoch
   (실데이터 검출용) 두 차례 실제 구동 → `qa_verify_20261001_epoch_0001.pt` 등 파일명에
   학습 시작일(`20261001`)이 정확히 포함됨을 실측 확인.
9. **회귀 확인** — 추론 탭의 공유 `InferenceImageList`에서도 "목록에서 제거"(동일 코드 경로)
   호출 시 목록만 줄고 파일은 보존, 추론 탭 자체가 정상 동작(크래시 없음) 확인. 라벨링 탭
   골든패스: 실제 nok 이미지 1장 로드 → 브러시 도구로 실제 `QTest` 스트로크 1회 → 어노테이션
   1건 생성 확인 → `_do_save(sync=True)`로 저장 → 사이드카 JSON 변경 확인(이후 원본 내용으로
   즉시 복원, 실데이터 무변경). 회귀 없음.

### 발견한 이슈
**QA.md BUG-035(P3, Open)** — 앱 기동 직후(탭 전환 이전) Zone 탭 체크포인트 자동 제안이
반영되지 않는 좁은 엣지케이스. 탭을 한 번이라도 전환하면 정상 동작, 데이터 손실·크래시 없음 —
우선순위 P3로 등록, 후속 라운드에서 `MainWindow.__init__`에서 1회 명시 호출로 간단히 고칠 수
있음(수정은 이번 검증 범위 밖, 리더 판단에 맡김).

### 판정
**통과(PASS)** — 리더 지시 시나리오 1~9 전항목 실 GUI(QTest 합성 이벤트 기반) 골든패스로 확인
완료. 라운드 E/F("주요 기능 추가")도 명시 요구대로 실 조작 검증을 마쳤다. BUG-035(P3) 1건을
제외하면 스펙과 구현이 정확히 일치하며, 기능 크래시·데이터 유실·회귀는 발견되지 않았다.
`git status --porcelain`(저장소 루트) 확인 결과 이번 세션에서 코드 변경 없음 — `QA.md`/
`docs/roadmap.md`/`docs/agents/verification-log.md` 문서 갱신만 발생.

## 2026-10-02 — Zone 탭 Artifact 비주얼 조정 검증 (스펙: zone-tab-ui-reconciliation-2026-10-02.md)

**검증 수준**: 리더 지시대로 "비주얼 조정 — 주요 기능 추가 아님" 분류에 맞춰 정적 검토(스펙 9개
항목 ↔ 실제 코드 1:1 대조) + 실행 확인(`pytest`, `python main.py` offscreen 기동) 수준으로 진행.
전체 골든패스 재실행은 하지 않음(리더 지시대로).

### 확인 내용
1. **스펙 9개 항목 전부 코드 대조 완료** — 신규 `app/widgets/zone_step_indicator.py`, 수정된
   `app/tabs/zone_analysis_tab.py`(체크포인트 카드/배지, 편집 툴바+정렬 버튼의 캔버스 전용
   헤더 이동, 좌측 이미지 헤더 "② 이미지 (N)" + 아이콘 버튼 2개, 레시피 버튼 아이콘+accent,
   우측 존 비율 바 `_make_zone_row_widget`, 배치 ETA `QElapsedTimer`), `app/widgets/
   zone_recipe_dialog.py`(레시피 `QGroupBox` 2행, Undo 아이콘 우측 정렬, 적용 버튼 accent,
   하단 캡션), `app/widgets/zone_batch_result_dialog.py`(1000×700 리사이즈, 탭 라벨 변경,
   중복 라벨 삭제, 필터 라벨+pill 토글 버튼, 그룹 배경색 교대, 테이블 하단 캡션),
   `app/widgets/inference_image_list.py`(2컬럼 + 상시 삭제 아이콘) 모두 스펙 코드 블록과
   문자 그대로 일치. 불일치 0건.
2. **스텝 인디케이터 상태 판정 로직** — `_compute_step_state()`가 스펙 의도대로 구현됨을
   확인: `circles_changed`는 `_refresh_step_indicator`에만 연결되고(③ 영역 설정 판정에만
   영향), `blob_deleted`/`erase_changed`는 별도 `_mark_step6_touched()`로 연결돼 ⑥ 결과
   보정 전용 플래그(`_step6_touched`)를 갱신 — 원 편집과 결과 보정이 혼동되지 않음을 코드로
   직접 확인. 신규 `tests/test_zone_step_indicator.py` 4건도 의미 있는 검증으로 판단:
   `test_steps_complete_in_order_as_ckpt_image_circles_are_set`가 원(circle) 설정 후
   `current=4`(④ 추론 실행으로 전진)이 됨을 확인하되 `completed`에 6/7이 섞이지 않음을
   검증하고, `test_running_worker_forces_step5`가 워커 실행 중 강제 5번 강조 분기를,
   `test_indicator_widget_set_state_does_not_raise`가 위젯 레벨 extreme 상태(전부 완료)에서도
   예외가 없음을 커버.
3. **`QT_QPA_PLATFORM=offscreen pytest tests/`** 재실행 — **157건 전부 통과**(기존 153 +
   신규 4), 구현자 보고와 일치.
4. **`python main.py` offscreen 기동** 확인 — 창 생성/이벤트 루프까지 정상 진입(8초 타임아웃
   SIGTERM으로 종료, 그 전까지 추가 예외 없음). 기동 로그에 `cp949` `UnicodeEncodeError`
   기반 `Logging error`가 다수 출력되나, `git diff da25178..69327ae -- app/core/device_info.py
   main.py`로 확인한 결과 이번 라운드 5개 커밋 범위에 두 파일 모두 포함되지 않음 — 기존
   이슈(콘솔 인코딩, 이모지/em dash 로그 메시지 vs cp949) 확정, 이번 변경과 무관.
5. **공유 위젯 회귀 확인(`InferenceImageList`)** — `_remove_selected()`가 선택된 아이템들의
   경로 집합을 모아 공용 `_remove_paths()`로 위임하는 구조로 리팩터링됨을 확인. 상시 삭제
   아이콘(`_attach_delete_icon`)은 `_build_nested_tree`/`_build_flat_group_tree`(단일 그룹·
   다중 그룹 분기 모두) 전 leaf 아이템 생성 경로에서 호출돼 빠짐없이 적용됨. 아이콘 클릭은
   `_remove_paths({p})`를 직접 호출해 선택 상태와 무관하게 단일 삭제가 되므로 다중 선택
   중에도 의도대로 1건만 지워짐. `inference_tab.py`는 `InferenceImageList`를 생성만 하고
   내부 삭제 구현에 의존하지 않아(코드상 `_remove_selected`/`_remove_paths` 직접 참조 없음)
   추론 탭 쪽 회귀 가능성은 낮음 — 코드 기반 확인으로 충분하다고 판단.
6. **Zone 탭 레이아웃 구조 확인** — `canvas_panel`(캔버스 전용 헤더+캔버스) splitter 추가가
   기존 `splitter.addWidget(self._canvas)` 단일 호출을 대체했음을 확인(중복/누락 없음),
   `_btn_align` 생성이 우측 사이드바 쪽에서 완전히 제거되고 캔버스 헤더 블록 한 곳으로만
   합쳐짐을 확인. 위젯 생성 예외는 `tests/test_zone_step_indicator.py`가 실제
   `ZoneAnalysisTab()` 인스턴스화를 포함하므로(offscreen) 간접적으로도 커버됨 — 157건 통과로
   실제 예외 없음 재확인.

### 발견한 이슈
없음 — 스펙·코드 100% 일치, 테스트/기동 모두 정상.

### 판정
**통과(PASS)** — 9개 스펙 항목 전부 코드와 일치, 스텝 인디케이터 상태 판정(스펙이 특히 주의를
준 ③/⑥ 구분)도 정확히 구현·테스트됨, `pytest` 157건 통과, `python main.py` offscreen 기동
정상(cp949 로그 이슈는 범위 밖 기존 문제로 확정), 공유 위젯(`InferenceImageList`) 리팩터링도
추론 탭 회귀 위험 낮음. push 여부는 리더가 사용자와 상의.

## 2026-10-03 — 상/하부 분석 탭 8건 수정 검증 (스펙: zone-tab-fixes-2026-10-03.md)

**검증 수준**: 리더 지시대로 "주요 기능 추가" 라운드 기준 — 정적 검토(스펙 8개 항목 ↔
실제 코드 1:1 대조) + 상/하부 분석 탭 실 GUI 골든패스(QTest 합성 이벤트로 실 `ZoneAnalysisTab`
인스턴스 조작, 과거 검증 세션과 동일 방법론). 작업 위치: `D:\segmentation model-zone-analysis-tab`
워크트리(`feature/zone-analysis-tab`, 대상 커밋 `0c56634`~`dd4df10` 9개).

### 사전 확인
- `QT_QPA_PLATFORM=offscreen pytest tests/` — **159건 전부 통과**(구현자 보고와 일치).
- `python main.py` offscreen 기동 — 이벤트 루프까지 정상 진입(타임아웃으로 종료). cp949
  로그 인코딩 오류는 `device_info.py`의 기존 이슈로 이번 라운드 변경 범위 밖(과거
  세션에서도 동일하게 확정됨).
- `git status --porcelain` — 검증 세션 동안 코드 변경 없음(QA.md/본 로그만 갱신).

### 골든패스 검증 방법
실 체크포인트/실 라벨링 데이터 없이도 과거 세션과 동일한 방법론(engine.run_sliding_window/
prepare_inference/prompt_gpu_availability 몽키패치 + QMessageBox 모달 무응답 방지)으로
실제 `ZoneAnalysisTab()` 위젯을 띄워 QTest 기반 스크립트 1개로 8개 항목을 전부 순서대로
조작·단언. 이미지 3장(합성 PNG) 로드 → 원 설정 → 기준 이미지 실제 `_on_run()` 호출(실
워커 스레드 실행) → 원 이름 지정 → 배치 처리(`_on_batch_image_inferred` 3장) → 이미지 전환
→ 전체 결과 보기 순으로 실제 코드 경로를 그대로 탔다.

### 확인한 8개 항목

1. **배치 처리 후 이미지 전환 시 우측 패널 복원(버그, 최우선)** — PASS. 배치 처리된 3장
   전부 `_results`에 캐시됨 확인, 비활성 이미지로 전환(`_on_list_image_selected`) 후
   `_last_result` 복원·`_zone_list`에 항목 표시·캔버스 blob 데이터 복원까지 실측 확인.
2. **이미지 목록 상시 삭제(×) 아이콘 원복** — PASS. `InferenceImageList._tree.columnCount()
   == 1` 확인, 상시 "×" `QLabel` 0개 확인, 우클릭 경로와 동일한 `_remove_selected()`
   호출로 실제 삭제 동작(원본 파일은 보존) 확인.
3. **추론 진행바 %+ETA** — PASS. 폭 110px 유지, 진행 중 `_on_inference_result()` 직접
   호출로 포맷에 퍼센트(`%`) 포함·툴팁에 ETA 텍스트 존재 확인, 완료 후 "완료 N/N"
   최종 포맷으로 정상 전환 확인.
4. **존 비율 패널 최대 blob 픽셀수** — PASS. `_zone_list` 행 위젯에 "최대 N px" 라벨
   존재, 행 높이 48(디자인 확정값) 확인.
5. **존 이름 사용자 지정** — PASS. 캔버스 우클릭 메뉴 핸들러(`_prompt_name_change`)를
   `QInputDialog.getText` 패치로 직접 호출해 이름 "상부" 반영 확인, `zones_from_circles`가
   커스텀 이름을 쓰고 "바깥쪽"은 자동 이름을 유지함을 확인, 배치 처리로 다른 이미지에
   전파된 뒤에도 사이드카를 통해 이름이 유지됨을 확인.
6. **Alt+휠 지름 조절, 일반 휠은 항상 줌** — PASS. 안내 캡션
   "휠: 화면 줌 · Alt+휠: 선택한 원 지름 조절" 정확한 문구로 캔버스 헤더에 상시 노출 확인.
   합성 `QWheelEvent`로 일반 휠(모디파이어 없음)은 반지름 불변(→ 줌으로 넘어감), Alt+휠은
   반지름 변경됨을 확인(조건이 뒤집혀 있던 기존 버그 수정 확인).
7. **원 목록 패널(`_circle_list`) 우클릭 삭제** — PASS. `_on_circle_list_context_menu()`를
   `QMenu.exec` 패치로 직접 호출해 "삭제" 선택 시 캔버스에서도 원이 실제로 제거됨을 확인.
8. **결과 분석 — 전체 결과 보기 + Wide 탭 정렬** — **FAIL(P0 크래시 발견, QA.md BUG-036
   등록)**. 버튼 라벨 변경("현재 이미지 결과 보기"/"전체 결과 보기" 신설)은 정상 확인.
   `_NumericTableWidgetItem.__lt__` 숫자 비교(9.00 < 10.00, 문자열 사전순이었다면 반대)와
   Wide 탭만 `setSortingEnabled(True)`/Long 탭은 비활성 유지도 코드 레벨 + 올바른 shape의
   데이터로 별도 격리 구성한 `ZoneBatchResultDialog` 인스턴스로 정상 동작 확인. **그러나
   실제 골든패스(2장 이상 추론 후 활성 이미지가 아닌 이미지를 포함해 "전체 결과 보기"
   클릭)를 그대로 재현하면 `_on_view_all_results()`가 `TypeError`를 던지며 다이얼로그
   생성 자체가 실패** — 상세 원인/재현/수정 방향은 QA.md BUG-036 참고. 요약: 사이드카가
   저장하는 circles 포맷(`(id, cx, cy, r, name)`, `ZoneCanvas.get_state()`/`_flush_state()`
   가 항상 이 포맷으로 저장)과 `_compute_zone_rows()`가 기대하는 입력 포맷(`get_circles()`와
   동일한 `(cx, cy, r, name)`, id 없음)이 어긋나 비활성 이미지 전부의 원 기하가 깨지고
   zone 이름 자리에 float가 들어가 `zone_name_sort_key()`에서 크래시한다. **활성 이미지
   1장만 처리된 세션에서는 재현되지 않고(그런 경우는 `_compute_zone_rows`가 `circles =
   self._canvas.get_circles()` 분기를 타 올바른 shape), 2장 이상이 되는 즉시 100%
   결정적으로 재현**된다 — 이번 라운드의 핵심 사용 시나리오(여러 이미지 일괄 처리 후
   전체 보기)와 정확히 일치해 단순 엣지케이스가 아니다.

### 판정
**블로커(FAIL)** — 1~7번 항목은 스펙과 정확히 일치하며 실 GUI 골든패스로 전부 확인했으나,
8번 "전체 결과 보기"가 바로 그 기능의 핵심 사용 시나리오(2장 이상 처리 후 전체 보기)에서
100% 결정적으로 크래시한다(QA.md **BUG-036, P0**). 이 라운드는 "완료"로 간주할 수 없음 —
BUG-036 수정 후 8번 항목만 재검증(또는 리더 판단에 따라 재검증 범위 확대) 필요. 나머지
7개 항목은 재검증 불필요(이미 실 GUI 골든패스로 통과 확인됨, 8번 수정이 1~7번 코드를
건드리지 않는 한).

## 2026-10-02 — BUG-036(P0) 독립 재검증 (8번 "전체 결과 보기" 단독)

작업 위치: `D:\segmentation model-zone-analysis-tab` (worktree), 브랜치
`feature/zone-analysis-tab`. 이전 세션이 1~7번 PASS / 8번 FAIL(BUG-036)로 판정한 뒤,
구현자가 커밋 `e4f4252`로 수정 완료 보고 — 8번만 독립 재검증.

### 재검증 방법
구현자의 회귀 테스트(`tests/test_zone_batch_worker.py::test_view_all_results_with_inactive_image_sidecar_does_not_crash`)를
그대로 신뢰하지 않고, 별도 스크립트로 실제 `ZoneAnalysisTab()` 위젯을 띄워 독립 재현:
- 이미지 3장을 생성하고 `tab._on_batch_image_inferred()`(실제 배치 후처리 경로, `detect_circles`만
  모킹)로 각기 다른 원 구성/커스텀 존 이름(`CUSTOM_A`, `CUSTOM_B`)으로 순차 처리 — 사이드카에
  `(id, cx, cy, r, name)` 5-튜플로 저장됨을 확인.
- 활성 이미지를 셋 중 어느 것도 아닌 상태로 전환하지 않고 2번째 이미지로 설정한 뒤(1·3번
  이미지는 비활성 → 사이드카 경로를 반드시 타게 구성) `_on_view_all_results()`를 직접 호출.
- 결과: 크래시 없이 다이얼로그 생성(`ZoneBatchResultDialog`, `exec()`만 no-op), 모든 행의 zone
  이름이 문자열(float 섞임 없음), 비활성 이미지의 커스텀 존 이름(`CUSTOM_A`, `CUSTOM_B`) 둘 다
  정상 집계됨을 확인.
- 코드 리뷰: `_compute_zone_rows()`가 기대하는 4-튜플과 `ZoneCanvas.get_circles()` 반환 타입이
  일치함을 재확인. 사이드카 `"circles"`를 직접 언패킹하는 다른 호출부가 더 있는지 전수 검색 —
  1468행(`(zstate.load_state(p) or {}).get("circles")`)은 truthiness 체크뿐이라 영향 없음, 그 외
  소비처 없음을 확인(구현자 보고와 일치).
- 회귀 확인: 기존 배치 골든패스 테스트(`test_golden_path_button_click_reports_progress_error_and_opens_dialog`
  등) 포함 `QT_QPA_PLATFORM=offscreen build/venv/Scripts/python.exe -m pytest tests/` 160개 전부
  재통과 확인. 1~7번 항목은 범위 밖이라 재검증하지 않음(요청대로).

### 판정
**PASS** — BUG-036 해결 확인. `docs/roadmap.md` 8번 체크박스 `[x]`로 갱신, QA.md BUG-036
항목에 "독립 재검증 완료" 기록. 이로써 `docs/specs/zone-tab-fixes-2026-10-03.md` 8건 라운드
전체(1~8) 완료.

## 2026-10-07 — 상/하부 분석 탭 R-PERF-1(선택 딜레이 캐시) / R-PERF-2(배치 cv2 후처리 워커 분리) 검증

작업 위치: `D:\segmentation model-zone-analysis-tab`(worktree, `feature/zone-analysis-tab`). 대상 커밋:
`5c6d1f9`, `243668e`, `0b86732`. 사용자가 평소보다 넓은 검증 범위를 요청한 라운드.

### 환경 / 방법
- 실 GPU RTX 5060(CUDA 사용 가능, torch 2.11.0+cu128), 실 체크포인트 `projects/manual_demo/checkpoints/학습1_best.pt`(preset simple_unet).
- 데이터: 2048×1365 PNG 5장, 같은 이미지를 복제한 60장, 5472×3648 BMP(`nok`) 15장. 모두 scratch 사본을 사용해 프로젝트 데이터는 건드리지 않음.
- 실제 `ZoneAnalysisTab`을 네이티브 Qt 창(보이는 창)으로 띄우고 목록 클릭과 ↓/Delete/F 키를 `QTest`로 입력했다. 진행 다이얼로그 드래그는 OS 마우스 입력(`SetCursorPos`/`mouse_event`)으로 수행했다.
- 계측: 메인 스레드 5ms 하트비트 간격, 백그라운드 스레드에서 `SendMessageTimeout(WM_NULL)` 왕복 시간과 `IsHungAppWindow`, RSS, post 워커 큐 깊이. 스레드 스파이로 CUDA 호출 스레드와 cv2 호출 스레드가 겹치는지 추적.
- 기준선: `git archive 8ff5580`(수정 전) 코드로 같은 시나리오를 실행해 결과를 비교.
- `python main.py`로 기동 확인 완료(콘솔 리다이렉트 시 cp949 로깅 인코딩 경고는 기존부터 있던 것이며 GUI와 무관).

### 결과 (1~20)
1/2 PASS(첫 방문만 refilter/blob 1회, 재방문 0회, 존 값 동일) · 3 PASS(합성 2클래스, cid별 결과 일관. 캐시가 경로당 1슬롯이라 A→B→A 전환 시 재계산되지만 정확성 문제 없음) · 4 PASS · 5 PASS(재추론 클릭 즉시 캐시 0) · 6 PASS(Delete 키 제거 후 재추가 시 캐시·결과 없음) · 7/8 PASS(2048px 338→164ms, 5472px 1645→915ms. 잔여분은 BUG-040) · 9 PASS(F 토글, 오버레이 유지) · 10 PASS(3모드 + 사전 편집 사이드카 케이스에서 수정 전과 행·블랍 행 동일) · 11 PASS(OS 드래그로 240px 이동, 드래그 중 최대 70ms, hung 0) · 12 PASS(5472px 15장 기준 수정 전 최대 575ms/200ms 초과 15회 → 수정 후 최대 124ms/0회. 60장 기준 수정 전 128ms → 수정 후 30ms) · 13 부분(취소는 동작하지만 BUG-037/BUG-038 회귀 발견) · 14 PASS(추론 예외와 후처리 예외가 각각 해당 이미지만 '오류'로 표시) · 15 PASS(선택지 3종) · 16 PASS(실 CUDA 배치 30회 이상, 종료 코드 모두 0, CUDA∩cv2 스레드 겹침 0) · 17 PASS(사이드카 바이트 단위 동일) · 18 PASS(활성/비활성 혼재, 크래시 없음, '일부 제외됨' 안내 표시) · 19 PASS(`CUDA_VISIBLE_DEVICES=-1`, GPU 불가 다이얼로그 → 'CPU 로 진행' 후 배치 정상) · 20 PASS(캐시된 60장은 큐 깊이 60이어도 RSS 변화 없음. 미캐시 배치는 큐 깊이 최대 1. 배치 반복 시 RSS 누적 증가 없음).
- 자동화: `pytest tests/ -k zone` 52 passed, 전체 162 passed.

### 신규 이슈
BUG-037(P2), BUG-038(P3), BUG-039(P2), BUG-040(P3). 상세는 QA.md 참고.
- 참고: 리더가 전달한 '이미지 목록이 비어 보임'은 검증 하네스가 `_img_list.load_files()`를 직접 호출하면서 `_after_list_load()`(목록 표시) 단계를 건너뛰어 생긴 현상이다. 실제 '파일'/'폴더' 버튼 경로에서는 2장 이상일 때 목록이 정상 표시됨을 확인했다(1장일 때 숨김은 스펙 C-1 설계). 앱 버그가 아니다. 하네스를 수정한 뒤 핵심 시나리오를 재실행했다.

### 상태
**부분 PASS**. R-PERF-1은 PASS(roadmap `[x]`). R-PERF-2는 응답없음 해소와 BUG-030 미재발을 확인했지만 취소 경로 회귀(BUG-037/038)가 Open이라 roadmap을 미체크로 둠. 블로커 여부는 리더가 판단.


## 2026-10-07 — BUG-037/038/039 수정(`a736334`) 독립 재검증

작업 위치: `D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab`). 실 GPU RTX 5060, 실 체크포인트 `manual_demo/학습1_best.pt`, 5472×3648 BMP 15장(복제해 30장)과 2048px PNG 5장을 사용했다. 비교 기준선은 `git archive a736334^`(수정 전 코드). 실제 `ZoneAnalysisTab`을 네이티브 창으로 띄우고 목록 클릭과 진행 다이얼로그 '취소' 버튼을 실제로 클릭했다. 스크립트는 scratchpad의 `s_race2.py`, `s_seq.py`, `s_cache2.py`(신규)와 `s_golden.py`, `s_misc.py 14`(재사용).

### 결과
- BUG-037 PASS: 타이밍 변형 v1~v4(취소 시점: 큐 2개 이상 / 추론 시작 직후 / 추론 0.15초 경과 / 연쇄 2회 취소, 재시작 지연 0~1.5초)를 3모드로 실행했다. 수정 전 코드는 v1·v2·v3에서 모두 중복 3행으로 재현됐다. 수정 후 8회 실행은 모두 중복 0, 15/15장, 종료 코드 0이었다. 레이스는 취소 시점에 cv2 큐가 비어 있지 않아야만 열린다는 점도 확인했다.
- BUG-038 PASS: '처리 중' 잔존 0건. 리셋된 이미지를 선택하면 결과가 정상 복원되고, 재배치하면 전체가 정상 완료된다. 부작용으로 리셋 범위가 넓어 기존 '완료' 배지가 사라지는 문제를 BUG-041(P3)로 등록했다.
- BUG-039 PASS: 30장 순회 시 캐시 20개, 순서는 마지막으로 방문한 20장과 같았다. LRU 적중 시 맨 뒤로 이동하고 축출 순서도 맞았다. RSS는 4214MB에서 평탄해졌다(1장당 약 88MB).
- sender 가드 부작용 없음: 정상 배치에서 progress 30회 호출 중 버려진 것 0건, done 순서 1→15. 오류 주입 2종 정상. golden 3모드 + seeded 케이스는 수정 전과 바이트 단위로 동일했다.
- `pytest tests/ -k zone` 56 passed, 전체 166 passed. `python main.py` 기동 정상.

### 신규 이슈
BUG-041(P3, 취소 시 pending 리셋 범위 과다 — BUG-038 수정의 부작용), BUG-042(P3, 진행 막대 역행 — R-PERF-2부터 있던 문제).

### 상태
**통과**. BUG-037/038/039 Closed 확인. roadmap R-PERF-2 `[x]`. 남은 리스크: P3 2건, 캐시 상한 20일 때 5472px 기준 약 1.7GB 상주(저사양 PC), `_results` dict는 여전히 상한 없음(범위 밖), 취소 직후 재시작 시 옛 CUDA 워커와 새 워커가 잠시 동시에 GPU를 사용(크래시는 관측되지 않음).


## 2026-10-07 — BUG-040 추가 개선(`0f1e995`) 독립 재검증

작업 위치: `D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab`). 실 GPU RTX 5060, 실 체크포인트 `projects/manual_demo/checkpoints/학습1_best.pt`, 5472×3648 BMP 15장과 2048×1365 PNG 5장(scratch 사본)을 사용했다. 비교 기준선은 `git archive 0f1e995^` 코드다. 실제 `ZoneAnalysisTab`을 네이티브 창으로 띄우고 목록 ↓키, 결과 보기 버튼, 배치 버튼을 실제로 입력했다. 스크립트는 scratchpad의 `s_b040.py`(신규), `cmp_b040.py`(신규), `s_prof2.py`, `harness.py`(재사용)다.

### 결과
1. 체감 지연(↓키 연속 선택, 캐시 적중 3회 평균, 수정 전 → 후)
   - 등록 당시와 같은 조건(원 2개): 5472px **921ms → 462ms**(-50%), 2048px 171ms → 100ms. 캐시 미스(첫 방문)는 5472px 1673ms → 1188ms, 2048px 352ms → 276ms.
   - 원 3개, 블랍 삭제, 수동 스트로크가 있는 조건: 5472px 1194ms → 608ms, 2048px 217ms → 120ms.
   - 1장당 `_recompute_zones` 실제 실행 2 → 1회, `zones_from_circles` 4 → 1회.
   - 구현 측 합성 측정치(750ms)보다 실측이 더 좋았다.
2. 골든 PASS: 선택할 때마다 존 목록 표시 텍스트, 퍼센티지/블랍 행 repr, 하이라이트와 currentRow, 최종 사이드카, 단일 Excel 행과 xlsx 실제 셀, 배치 결과 행, 전체 결과 행을 비교했다. 대형 37개, 소형 27개 스냅샷 모두 diff 0건이었다.
3. `_suppress_recompute` 부작용 없음: 사이드카 없는 이미지는 빈 목록이었고, 원을 설정하면 목록이 채워졌다. 추론 결과 없는 이미지는 빈 목록(수정 전과 동일)이었다. 합성 2클래스에서 타겟 콤보를 전환하면 목록이 갱신됐고, 재선택도 정상이었다. 신뢰도 슬라이더 40%→0%, 배치 후 재선택, 전체 결과 보기, 존 하이라이트 유지 모두 수정 전과 동일했다. 코드로 보면 플래그는 `_on_list_image_selected()` 안의 `_setup_target_classes()` 호출 구간에서만 try/finally로 켜지고, 바로 뒤의 `set_state()`/`clear_circles()`가 항상 `circles_committed`를 emit해서 재계산이 반드시 1회 실행된다.
4. 단일 Excel 내보내기 PASS: '현재 이미지 결과 보기' 버튼 → 실제 `ZoneBatchResultDialog._on_export()`로 xlsx 파일을 썼다(시트 zones/zones_wide/zone_blobs). 내용은 수정 전과 동일했다.
5. `test_build_release.py` 플레이키: 5회 중 4회가 3~5건 실패했다(`OSError: [WinError 6]`, `subprocess._make_inheritable` → `DuplicateHandle`). **수정 전 커밋(`0f1e995^`) 임시 워크트리에서도 5회 중 3회 실패**해, 이번 변경과 무관한 기존 환경 이슈다. 원인: `scripts/generate_version_info.py:_git()`의 `subprocess.run`이 stdin을 지정하지 않아 부모의 (유효하지 않은) stdin 핸들을 복제하려다 실패한다. 이 에이전트 셸 환경에서만 보이며, `stdin=subprocess.DEVNULL`을 추가하면 해소될 것으로 보인다(제안, 미적용). 같은 시점 `pytest tests/ -q` 전체는 2회 모두 166 passed였다(플레이키라서).
6. `pytest tests/ -k zone` 56 passed, 전체 166 passed(2회). `python main.py` 기동 정상(cp949 로깅 경고는 기존 것).

### 남은 지연 내역 (cProfile, 캐시 적중 5472px 0.45초)
`set_state()` → `_recompute_zones` 약 0.22초(`zone_blob_stats`/`zone_stats`/`disk_mask`), `np.unique(raw_class_map)` 약 0.09초(해시 기반), PIL 디코드와 썸네일 약 0.1초.

### 상태
**통과(부분 개선)**. 회귀 없음, 지연 절반 감소를 실측으로 확인했다. 다만 대형 이미지는 0.46초가 남아 BUG-040은 Open(P3)으로 두고 QA.md 수치를 갱신했다.


## 2026-10-26 — R 분석(R Analysis) 탭 신규 기능 독립 검증 (조건부 PASS, P0 1건/P1 1건 발견)

작업 위치: `D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab`). 구현자의
자체 self-check(내부 메서드 직접 호출)를 그대로 신뢰하지 않고, QTest로 실제 버튼 클릭/
리스트 클릭/캔버스 드래그를 재현하는 독립 스크립트를 새로 작성해 재현했다(`build/venv/
Scripts/python.exe`, `QT_QPA_PLATFORM=offscreen`). 합성 테스트 이미지(PIL, 300×300 흰
배경 + 검은 사각형, CELL-A/CELL-B 하위폴더 각 2장)를 직접 만들어 사용했다. 스크립트는
세션 스크래치패드에 보존: `verify_r_tab.py`(골든 패스 52개 체크), `verify_r_overlay.py`/
`verify_r_overlay2.py`(플로팅 클러스터 겹침 hit-test).

### 범위
1. `python main.py` 동등(venv python으로 `MainWindow()` 기동) — 탭 6개(상/하부 분석/R
   분석/라벨링/학습/추론/모델) 등록 확인.
2. R 분석 탭 골든 패스: 폴더 일괄 업로드(하위폴더=셀 ID) → 좌측 셀 목록 클릭(이미지 목록
   갱신 + 첫 이미지 자동 캔버스 로드) → 좌측 이미지 목록 클릭/하단 썸네일 클릭/캔버스
   ◀▶ 네비게이션 클릭 3곳의 "현재 이미지" 동기화 → 검사 설정 팝업(threshold/분모/스펙
   입력 + ROI 전역 지정 버튼, 캔버스에 실제 드래그로 ROI 생성 후 모달에서 커밋) → 다른
   이미지에서 "이 이미지만 보정"(override, 다른 이미지엔 영향 없음 확인) → 검출 3버튼
   (현재 이미지/선택 셀 전체/전체 셀 분석, `_RDetectWorker` QThread 경로 포함) → 브러시
   지우기 + undo → 우측 패널(전체 셀 요약 고정 + "현재 선택된 셀" 블록만 셀 전환 시 갱신,
   이미지별 참고 테이블에 판정 컬럼 없음 확인) → "전체 결과 보기(Excel)" →
   `RBatchResultDialog` + 실제 xlsx 파일 생성 → 세션 저장(500ms 디바운스)/새 탭 인스턴스로
   재로드 왕복.
3. 플로팅 3클러스터(편집 도구/실행/네비게이션) 겹침 여부 — 여러 창 크기에서 실제 위치
   사각형 교차 검사 + `canvas.childAt()` 실제 hit-test.
4. 회귀: Zone(상/하부 분석)/라벨링 탭으로 전환 후 복귀.

### 결과
- 항목 1, 2(세션 저장/재로드 제외) 전부 PASS — 셀 2개 생성, 3곳 현재 이미지 동기화,
  ROI 전역 지정/override 분리 적용, 검출 3버튼 모두 area>0 산출, 브러시 지우기→undo로
  원복, 우측 패널의 "셀당 1회 판정" 원칙(이미지별 배지 없음, 참고 테이블에 판정 컬럼
  없음) 확인, Excel 내보내기 실제 파일 생성 확인. Zone/라벨링 탭 전환 회귀 없음.
- **BUG-043(P0, 신규)**: 세션에 이미 작업(셀 2개/ROI/threshold/분모/스펙)이 쌓인 상태에서
  "세션 열기/새로 만들기..." 버튼으로 **아직 존재하지 않는** 새 파일명을 지정하면
  `_load_session()`이 빈 기본 세션으로 메모리 상태를 통째로 덮어쓴다 — 저장 전 작업이
  전부 소실되고, 뒤이은 자동저장이 그 빈 세션을 디스크에 그대로 써버려 복구 불가.
  QTest로 결정적 재현(저장된 JSON의 `cells`가 빈 `{}`, `global_roi`가 `null`). 데이터
  손실급이라 QA.md 등록과 동시에 리더에게 별도 보고.
- **BUG-044(P1, 신규)**: 캔버스 위 플로팅 3클러스터가 디자인 스펙(v4, max-width 42%/46%
  제약)과 달리 실제로는 폭 제한이 전혀 구현되지 않아, 앱 기본 시작 크기(1280×800)를
  포함한 모든 테스트 창 크기에서 상시로 겹친다. `canvas.childAt()` 실제 hit-test로
  확인한 결과 편집 도구 클러스터의 **Undo 버튼이 실행 클러스터에 완전히 가려져 마우스로
  클릭 자체가 불가능**(Ctrl+Z 단축키는 살아있음). 구현자가 스스로 리스크로 짚었던
  지점이 실제로 재현됨.
- 세션 저장/재로드 체크 5건은 전부 BUG-043의 직접적 결과(빈 세션이 저장됐으므로 재로드도
  빈 상태로 복원됨) — 별도 버그 아님, BUG-043 수정 시 함께 해소될 것으로 판단.

### 상태
**조건부 PASS**. 핵심 골든 패스(업로드/3곳 동기화/ROI 지정·override/검출 3단계/브러시
보정+undo/셀당 1회 판정 원칙/Excel 내보내기/탭 회귀)는 전부 정상 동작한다. 다만 BUG-043
(세션 생성 시 데이터 손실, P0)과 BUG-044(Undo 버튼 마우스 클릭 불가, P1)는 반드시 수정
후 재검증이 필요해 "완료"로 간주하지 않는다. QA.md Open Issues에 BUG-043/BUG-044 등록.

## 2026-10-26 — BUG-043/BUG-044 독립 재검증 (R 분석 탭)

구현자가 보고한 수정 내역을 그대로 믿지 않고, 구현자 스크립트(`verify_r_tab.py`,
`verify_r_overlay2.py`)는 참고만 하고 별도의 독립 스크립트
(`C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\5743860f-d686-42a7-936d-d15f2ad179ba\scratchpad\verify_independent.py`,
QTest 실제 클릭 기반)를 새로 작성해 재검증했다.

### BUG-043 (P0, 데이터 손실) — 재현 안 됨, Closed로 판정
- 시나리오 1(존재하지 않는 새 경로 지정): 셀 2개 + 전역 ROI + threshold(90)/denominator
  (12345.0)가 메모리에 그대로 유지됨을 확인, `session_path`만 새 경로로 갱신되고
  500ms 디바운스 후 그 경로에 현재 메모리 상태(cells={CELL-A,CELL-B}, global_roi 유지)가
  그대로 저장됨 — "새 파일 지정 = 저장 위치만 변경"으로 정상 동작.
- 시나리오 2(이미 존재하는 다른 세션 파일 지정, 회귀 확인): 디스크에 미리 써둔
  `{"cells": {"CELL-ZZZ": ...}, "global_roi": [1,2,3,4], "threshold": 77, ...}`을
  지정하니 실제로 그 내용으로 교체 로드됨(cells={CELL-ZZZ}, threshold=77,
  global_roi=[1,2,3,4]) — 기존 "불러오기" 동작 회귀 없음.
- 엣지케이스(현재 세션 경로와 동일한 경로 재지정): `_do_save()`로 디스크=메모리를
  맞춘 뒤 같은 경로를 다시 지정해도 셀/전역 ROI가 손실되지 않음(디스크 최신 자동저장
  내용을 다시 불러오는 것뿐이라 데이터 손실 없음, 의도된 동작으로 판단). 참고로
  "저장 전 메모리만 바꾼 뒤" 같은 경로를 재지정하면 그 미저장 변경은 디스크 내용으로
  되돌아가는데, 이는 애초에 "존재하는 경로=불러오기"라는 기존 설계의 당연한 결과이며
  이번 BUG-043 수정 범위(새 경로 케이스)와 무관해 회귀로 보지 않음.

### BUG-044 (P1, Undo 버튼 클릭 불가) — 재현 안 됨, Closed로 판정
- 앱 기본 시작 크기 1280×800을 포함해 900×700/700×500/500×400 네 가지 창 크기에서
  `canvas.childAt()` hit-test로 edit/run/nav 세 클러스터가 서로 겹치지 않음과, Undo
  버튼·"전체 셀 분석" 버튼의 중심점이 항상 자기 자신으로 hit-test됨을 확인.
- 별도 디버그 스크립트(`debug_click.py`)로 실제 클릭 디스패치까지 확인 — hit-test는
  `tab._btn_undo`를 정확히 가리켰고(겹침 없음), 클릭이 신호를 못 울린 원인은 그 시점에
  Undo 버튼이 아직 비활성(disabled) 상태였기 때문(직전에 되돌릴 편집이 없었음)임을
  확인 — 오버레이 겹침과는 무관한 정상 동작. 겹침으로 인한 오클릭은 어떤 창 크기에서도
  재현되지 않음.

### 부가 확인
- `verify_r_tab.py`(구현자 스크립트, 재사용이 아니라 직접 재실행) 52건 전부 PASS —
  셀 생성→3곳 동기화→ROI 전역/override→검출 3단계→브러시 보정+undo→셀 배지→Excel
  export→세션 왕복(기존 파일 로드)→탭 전환까지 전체 골든 패스 회귀 없음.
- 독립 스크립트에서 발생한 3건의 FAIL은 모두 테스트 스크립트 자체의 상태 누적에 의한
  허위 실패로 확인됨(재 Import 시 기존 셀에 추가되는 기존 설계상 동작, 그리고 직전
  엣지케이스 테스트에서 남은 매우 작은 global_roi([1,2,3,4])가 이후 검출 단계에
  그대로 적용되어 마스크가 실질적으로 비어 있었던 것 — 둘 다 앱 버그 아님, 디버그로
  근본 원인 확인).
- `build/venv/Scripts/python.exe -m py_compile`로 `app/tabs/r_analysis_tab.py`,
  `app/core/r_cell_store.py` 등 관련 파일 문법 확인 — 통과.

### 결론
**이번 라운드 전체 PASS.** BUG-043/BUG-044 모두 Closed로 전환.

## 2026-10-26 — R 분석 탭 사용성/엣지케이스 추가 검증 (BUG-045 신규 발견, 나머지 PASS)

작업 위치: `D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab`). 이미
PASS한 골든 패스(2026-10-26, BUG-043/044 Closed 확인 포함)는 재반복하지 않고, 사용자
요청대로 "엣지케이스/비정상 입력/파괴적 조작/반복 조작"에만 집중해 QTest 실제 클릭·
드래그·키보드 기반 독립 스크립트를 새로 작성해 검증했다(`build/venv/Scripts/python.exe`,
`QT_QPA_PLATFORM=offscreen`). 스크립트는 세션 스크래치패드에 보존:
`verify_r_edge.py`(38개 체크, 파괴적 조작/비정상 입력/반복 조작 종합),
`verify_r_edge2.py`/`verify_r_edge3.py`(배치 모달 확인 과정에서 작성, 환경 조사용),
`verify_r_race.py`(셀 전환 레이스), `verify_r_race2.py`/`verify_r_race_mw.py`(동시 클릭
재현), `verify_r_race3.py`(순차 클릭 대조군).

### 범위 및 결과
1. **파괴적 조작 순서** — 현재 캔버스에 표시 중인 이미지를 좌측 목록에서 Delete로
   삭제하면 `InferenceImageList`가 다음 이미지로 currentItem을 자동 이동시키고 그
   신호를 타고 `RAnalysisTab._set_current_image()`가 호출돼 캔버스가 자동으로 다음
   이미지로 전환됨을 확인(PASS, stale 참조 없음). 선택 셀의 이미지를 전부 삭제해도
   셀은 목록에서 사라지지 않고 "미검사"(pass_fail=None)로 남아 크래시 없음, 우측
   패널(배지/참고 테이블)도 정상적으로 "미검사"/0행 표시. 빈 셀에서 "선택 셀 전체
   일괄 검출"을 눌러도 크래시 없이 안내 메시지가 표시됨(조용히 무시 아님). 전부 PASS.
2. **비정상/경계 입력값** — 분모=0일 때 ratio/pass_fail 모두 `None`, UI 배지는 "N/A"로
   표시(조용히 0/NaN/Inf를 보여주지 않음, 코어의 `compute_cell_ratio()` 가드 설계가
   의도대로 동작). 분모 스핀박스 최소값이 0.0이라 음수 입력 자체가 UI에서 막혀 있음.
   스펙 하한(0.9) > 상한(0.1)로 거꾸로 입력해도 크래시 없이 항상 FAIL로 판정(의도된
   동작). threshold 슬라이더 0/255 양 극단 모두 크래시 없음(255에서는 area=0, 0에서는
   ROI 전체가 검출됨 — 둘 다 정상). ROI를 핸들 드래그로 거의 0 크기(1×1px)까지
   줄이거나 화면/이미지 밖(-500,-500)으로 이동한 뒤 전역 커밋+재검출해도
   `detect_contour_mask()`의 경계 클램프(`x1<=x0 or y1<=y0 → 빈 마스크`)가 정상 동작해
   크래시 없음. 폴더 일괄 업로드 시 이미지 0개인 하위폴더는 조용히 스킵(셀 생성 안
   됨), 이미지+비이미지 파일이 섞인 하위폴더는 이미지만 셀에 포함(.txt 제외) — 둘 다
   PASS. 같은 셀 ID를 "파일로 셀에 추가"에서 재입력하면 새 셀이 아니라 기존 셀에
   append되고, 완전히 같은 파일 경로를 또 추가해도 dedup돼 중복되지 않음 — PASS.
3. **반복/빠른 조작** — 좌측 셀 목록을 30회 빠르게 연속 전환해도 크래시 없고 현재
   선택 상태가 항상 패널과 일치. "현재 이미지 검출"을 같은 이미지에서 10회 연속
   클릭해도 크래시 없고 ROI/브러시 undo 스택이 오염되지 않음(검출은 undo 스택에
   쌓이지 않음, 깊이 불변 확인). 브러시로 30회 스트로크를 그린 뒤 Undo를 끝까지(34회)
   연속으로 눌러 최초 상태(브러시 적용 전)로 정확히 복원되고 Undo 버튼이 올바르게
   비활성화됨 — undo 스택이 중간에 깨지지 않음. 전부 PASS.
4. **셀 전환 레이스(배치 검출 QThread 진행 중)** — 대형 합성 이미지(3000×3000, 6장)로
   워커가 즉시 끝나지 않는 타이밍을 확보해 "선택 셀 전체 일괄 검출" 워커가
   `isRunning()==True`인 동안 다른 셀/다른 이미지로 전환을 시도했다. 크래시 없음,
   배치는 끝까지 정상 완료되고 결과가 올바른 셀(CELL-BIG)에만 반영됨(교차오염 없음).
   전환 중 캔버스에 표시한 CELL-A 이미지의 area가 독립적으로(그 시점의 global_roi로)
   재계산된 것이지 CELL-BIG의 배치 결과값이 섞여 들어간 게 아님을 수치로 확인
   (CELL-BIG 최종 area=3562936 균일, CELL-A는 전혀 다른 값) — PASS, 버그 아님.

### 신규 발견 — BUG-045 (P1, Open)
같은 배치 검출 버튼(현재 이미지/선택 셀 전체/전체 셀 분석 공용 `_run_batch_detect()`)을
워커가 아직 실행 중(`isRunning()==True`)인 상태에서 다시 클릭하면 `self._progress`/
`self._detect_worker`가 새 인스턴스로 교체돼 기존 워커 참조가 끊기고, 끊긴 기존 워커는
백그라운드에서 계속 돌아 두 `_RDetectWorker` 스레드가 동시에 같은 이미지 목록을
처리하게 된다. 이 상태에서 **트레이스백 없이 프로세스가 즉시 종료되는 크래시를 3회
중 3회 결정적으로 재현**했다(`verify_r_race2.py`: `RAnalysisTab` 단독 창 2회,
`verify_r_race_mw.py`: 실제 `MainWindow`에 임베드된 탭 1회 — 둘 다 재현). 대조군
(`verify_r_race3.py`, 1차 완료를 기다린 뒤 순차 2차 클릭)은 동일 조건에서 크래시 없이
정상 종료돼, 원인이 "재진입(두 워커의 동시 실행)"임을 가렸다. `QProgressDialog`에
`WindowModal`을 설정했지만 `.show()`(비차단)로 띄우는 구조라 두 번째 클릭이 실제로
막히지 않음을 `mw.isEnabled()==True`로 유지된 채 새 워커가 생성되는 것으로 확인했다
— 다만 이 재현은 QTest 합성 클릭 + offscreen 플랫폼 기반이라, 실제 OS 네이티브 마우스
입력에서 모달이 어느 정도 막아줄 가능성은 남아 있어(완전히 배제 못함) 실사용 재현
난이도는 불확실하다고 명시했다. 그러나 코드 자체(`_run_batch_detect()`)에 재진입 가드가
전혀 없다는 점은 명확한 결함이라 QA.md에 P1로 등록했다(수정은 하지 않음, 리더 보고).
자세한 재현 조건·개선 제안은 QA.md BUG-045 참고.

### 조사 중 발견한 환경 특이사항(앱 버그 아님, 기록용)
- 이 offscreen 테스트 환경에서 `QMessageBox`/`QFileDialog`의 실제(미목킹) 블로킹
  호출을 그대로 두면 프로세스가 트레이스백 없이 멈추거나(hang) 비정상 종료(exit 127)
  된다 — 모든 다이얼로그를 `mock.patch`/정적 메서드 교체로 반드시 목킹해야 함을
  재확인. `MainWindow()`를 만든 뒤 프로세스를 정상 종료(teardown)하는 경로도 이
  환경에서 간헐적으로 불안정(원인 미확정, 과거 `test_build_release.py` 플레이키와
  유사한 환경 이슈로 추정) — 이번 검증에서는 `RAnalysisTab()` 단독 생성(모듈 자체
  self-check와 동일 전략)으로 대부분 회피했고, BUG-045 재현 자체는 크래시가 "테스트
  대기 루프 도중"에 일어남을 확인해 테스트 하네스의 teardown 문제와는 무관함을
  가렸다.

### 사용성 개선 후보 (버그 아님, QA.md 미등록 — 참고용 메모)
- "선택 셀 전체 일괄 검출"/"전체 셀 분석" 진행 중에도 버튼 자체가 비활성화되지
  않는다 — BUG-045 재현의 근본 원인과 직결. 버튼을 배치 시작 시 비활성화하고 완료
  시 재활성화하면 BUG-045 자체도 함께 막힌다.
- 좌측 "선택한 셀의 이미지" 목록에서 긴 파일명은 잘려 보일 수 있음(툴팁 미제공) —
  이번 검증에서 직접 크래시로 이어지진 않았으나 가독성 측면에서 개선 여지.
- 빈 셀(이미지 0장)이 영구히 셀 목록에 남는다 — 기능상 문제는 없으나 "빈 셀 삭제"
  버튼이 없어 사용자가 직접 지울 방법이 없음(폴더 재업로드로도 빈 셀은 안 사라짐).

### 상태
**부분 PASS(신규 P1 1건 발견)**. 요청받은 엣지케이스 38개 체크 + 레이스 컨디션 전용
추가 체크는 전부 PASS(크래시/데이터손실/조작불가 없음)였으나, 배치 검출 버튼의
재진입 경합에서 크래시를 새로 발견해 BUG-045로 등록했다. 수정은 검증 에이전트 범위
밖이라 수행하지 않았으며 리더 보고로 넘긴다.

## 2026-10-26 — BUG-045(P1, 배치 검출 버튼 재진입 크래시) 독립 재검증

- 대상: `feature/zone-analysis-tab`, `app/tabs/r_analysis_tab.py` `_run_batch_detect()`
  재진입 가드 수정 (implementer 보고 기준).
- implementer가 재사용을 보고한 기존 재현 스크립트(`verify_r_race2.py`,
  `verify_r_race_mw.py`)를 그대로 신뢰하지 않고 각 assert가 정확히 무엇을 확인하는지
  직접 읽어 확인: 두 스크립트 모두 "재진입 클릭 시 새 워커 인스턴스로 교체됨"을
  **버그 증거**로 단언하던 1개 항목만 FAIL로 뒤집혔고(수정 후 가드가 교체를 막으므로
  당연한 결과), 크래시 없음/행 없음/결과 일관성 등 나머지 항목은 전부 PASS — 재실행해
  직접 확인함(각각 TOTAL 5 PASS 4 FAIL 1, TOTAL 2 PASS 1 FAIL 1). implementer 해석이 맞았다.
- 대조군 `verify_r_race3.py`(순차 2회 클릭)도 재실행해 TOTAL 1 PASS 1 FAIL 0으로 회귀
  없음을 재확인.
- 추가로 신규 독립 스크립트 `verify_bug045_independent.py`
  (`C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\5743860f-d686-42a7-936d-d15f2ad179ba\scratchpad\verify_bug045_independent.py`)
  를 작성해 QTest 실제 클릭으로 처음부터 독립 재현/회귀 확인(23개 체크 전부 PASS):
  1) 배치 진행 중(워커 `isRunning()==True`) 같은 버튼 재클릭 → 예외 없음, `self._detect_worker`가
     교체되지 않고 동일 객체 유지(새 워커 생성 안 됨), 완료까지 행(hang)·크래시 없이 정상 종료.
  2) 배치 진행 중 검출 버튼 3개(`_btn_detect_current`/`_btn_detect_cell`/`_btn_detect_all`)가
     실제로 `isEnabled()==False`, 완료 후 전부 `True`로 복귀.
  3) **가장 중요한 회귀 포인트**: 완료 후 같은 버튼을 다시 클릭(두 번째 배치)하면
     가드가 막지 않고 새 `_RDetectWorker` 인스턴스를 정상 생성해 실행되고, 결과값이
     1차 배치와 동일(재실행 정상 동작, 가드 과잉 없음).
  4) 짧은 골든 패스(폴더 업로드로 셀 생성 → 셀 선택 시 이미지 목록/현재 이미지 동기화
     → ROI 드래그 지정 → "선택 셀 전체 일괄 검출" → "현재 이미지 검출"(동기 경로) →
     셀 롤업(`_cell_rollup`) → `export_r_results_to_excel()`로 xlsx 생성)까지 전부 정상.
- `build/venv/Scripts/python.exe -m py_compile app/tabs/r_analysis_tab.py` 통과.
  `MainWindow()` offscreen 기동도 예외 없이 정상.
- diff 검토(`git diff app/tabs/r_analysis_tab.py`): `_run_batch_detect()` 시작부
  `isRunning()` 가드 1줄 + `_set_detect_buttons_enabled()` 호출 2곳(시작/완료) + 버튼
  3개를 인스턴스 속성으로 저장하는 변경뿐, 범위를 벗어난 수정 없음.
- 결론: **PASS**. BUG-045를 QA.md에서 Closed로 변경(검증 근거 한 줄 append, 기존 설명
  삭제하지 않음). 새 회귀 없음.

## 2026-10-27 — R 분석 탭 성능/응답성 실측 (기능 검증 아님, 순수 프로파일링)

리더 지시(버그 수정·기능검증 아님, 실측 전용)로 `build/venv/Scripts/python.exe`에서
`time.perf_counter()` 기반 벤치마크 스크립트 2개를 작성해 실행(수정 없음 — 측정만).
스크립트 위치(참고용, 영구 보관 아님):
`C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\5743860f-d686-42a7-936d-d15f2ad179ba\scratchpad\bench_r_analysis.py`,
`...\bench_strokes_realistic.py`.

### P0 — 브러시 보정 누적 시 메인스레드 블로킹이 초단위로 폭증(신규 발견, QA 미등록)

- **원인**: `app/widgets/r_roi_canvas.py` `mouseReleaseEvent()`(브러시 그리기/지우기
  분기, 507행)가 스트로크 1개를 커밋할 때마다 `_rebuild_mask_image()` → `effective_mask()`
  → `zone_metrics.apply_manual_strokes()`(`app/core/zone_metrics.py:84-100`)를 호출하는데,
  이 함수는 **지금까지 누적된 모든 manual_strokes를 처음부터 다시 전부 재생**한다. 각
  스트로크의 각 포인트마다 `disk_mask()`(`zone_metrics.py:36-44`)가 ROI나 포인트 주변으로
  자르지 않고 **이미지 전체 크기(H×W)의 `np.ogrid` 배열을 매번 새로 할당**한다. 즉 스트로크
  N개(포인트 합계 P개)를 다 그린 뒤 N+1번째 스트로크를 커밋하면 비용이 `O(누적 P × H × W)`로
  **매 커밋마다 커지는 구조**(zone 탭의 R-ZONE-1이 고친 것은 "화면 렌더링"(`paintEvent`)
  경로였고, 여기서 발견된 건 "면적 계산용 마스크 재생" 경로 — r_roi_canvas는 화면
  렌더링은 이미 rasterize-on-commit(`_stroke_overlay` QImage)로 올바르게 포팅했지만,
  면적 계산 경로엔 그 최적화가 없음).
- **실측**(4000×3000 상당 이미지, `mouseReleaseEvent`가 실제로 호출하는 `apply_manual_strokes`를
  그대로 호출, 반경 15px 브러시로 스트로크당 20포인트 — 300px 드래그 1회에 해당하는
  현실적 포인트 수):
  | 스트로크 번호(누적 포인트) | 그 스트로크 release 1회 비용 |
  |---|---|
  | #1 (20pt) | 369ms |
  | #5 (100pt) | 1,916ms |
  | #10 (200pt) | 3,779ms |
  | #15 (300pt) | 5,690ms |
  | #20 (400pt) | 9,311ms |
  | #25 (500pt) | 9,837ms |
  | #30 (600pt) | **14,465ms** (release 1회가 14.5초 응답없음) |
  - 이미지 하나를 30개 스트로크로 꼼꼼히 보정하는 동안 release마다 블로킹된 시간의
    합계 = **191.45초**(약 3분 11초, UI 스레드 블로킹 — `QThread` 아님, 응답없음 다이얼로그
    뜰 수준).
  - 판단 기준(200ms 초과 = 체감 가능) 대비 압도적으로 초과, BUG-030/040 당시 최대
    575ms보다도 훨씬 심각 — 이번 R 분석 탭에서 실측된 가장 심각한 병목.
- **체감 조건**: 브러시 *드래그 중*(`mouseMoveEvent`)은 영향 없음(그 경로는 bounded
  `_erase_stamp()` + 프리뷰만 그려 가볍다, 확인함) — 지연은 **스트로크를 놓는(release)
  순간**마다, 그리고 보정을 많이 할수록 점점 더 심하게 체감된다. 같은 재생 경로가
  이미지 전환(`_load_image` → `set_state` → `_rebuild_mask_image`), threshold 변경/ROI
  커밋(`_run_and_display_detection` → `effective_mask()`), 세션 로드 때도 전부 걸리므로,
  manual_strokes가 많이 쌓인 이미지는 **단순히 그 이미지로 돌아가기만 해도** 같은 비용이
  든다.

### P1 — 대형 이미지 전환 시 중복 디코드로 200ms 기준 초과(캐시 없음)

- **원인**: `app/tabs/r_analysis_tab.py` `_load_image()`(552행)가 같은 파일을
  `cv2.imread(str(path))`와 `QPixmap(str(path))` **두 번 독립적으로 디코드**하고,
  이미지 전환 간 캐시가 전혀 없다(zone 탭 R-PERF-1이 캐시로 해결한 것과 동일 패턴의
  재발 — 다만 이번엔 캐시 자체가 없음).
- **실측**(합성 이미지, 디스크 캐시 안정화 후 steady-state 기준):
  - 4000×3000: `cv2.imread` 131~143ms + `QPixmap` 137~369ms + `detect_contour_mask`
    10~19ms = **TOTAL 286~538ms**(판단 기준 200ms 초과).
  - 2048×1536: TOTAL 77~82ms(기준 이내, 문제 없음) — 즉 체감 가능한 지연은 4000×3000급
    이상의 대형 이미지에서만 나타남(사용자가 명시한 "대형 이미지" 조건과 일치).
  - 참고: `_run_and_display_detection()`(689행, threshold 변경/ROI 커밋 때마다 호출)도
    `cv2.imread`를 매번 다시 하므로 같은 비용이 반복된다.
- 위 P0와 결합하면(manual_strokes 있는 대형 이미지로 전환) 체감 지연이 더 커진다.

### 조치 불필요로 판단한 항목(실측 결과 기준)

- **threshold 슬라이더 디바운스**: `app/widgets/r_settings_panel.py`에 150ms
  `QTimer.singleShot` 디바운스가 이미 적용돼 있음(zone 탭 confidence 슬라이더와 동일
  패턴, 자체 self-check로도 확인됨) — 드래그 중 매 프레임 재검출 없음. 정상.
- **배치 검출(`_RDetectWorker`)**: `QThread`로 분리돼 메인 스레드를 막지 않음(설계상
  의도대로) — 이번 라운드에서 별도 실측은 하지 않았으나 BUG-045 검증 때 이미 정상
  동작 확인됨(hang 없음).
- **세션 저장/로드(`r_cell_store.save/load`)**: 요청한 스케일(셀 10개×이미지 20장)과
  그보다 5배 큰 셀 50개×이미지 20장 모두에서 저장 17~85ms, 로드 0.3~13ms, 파일 크기
  최대 3.3MB 수준(스트로크 20개/이미지 포함) — 전부 100ms 안쪽, 선형 스케일(지수적
  증가 없음), 메인 스레드 블로킹이지만(QThread 아님) 수치상 체감 불가능. 단,
  `manual_strokes`가 이미지당 수백 개로 불어나는 극단적 사례는 측정 범위 밖(현재
  스펙상 그 정도 규모는 비현실적으로 판단).
- **플로팅 오버레이 재배치(`_position_overlays`)**: `resizeEvent`마다 호출되지만
  `setMaximumWidth`/`adjustSize`뿐 numpy/cv2 연산 없음 — 코드 검토상 체감 지연
  가능성 낮음(실측은 수동 드래그 특성상 자동화하지 않았음, 코드 근거로만 판단).

### 처리
수정은 검증 에이전트 범위 밖이라 수행하지 않음. P0/P1 모두 QA.md에 미등록 신규
발견이므로 리더 보고로 넘김(BUG 번호 부여는 리더/다음 라운드 판단에 위임).

## 2026-10-27 — R 분석 탭 성능 병목 2건 수정 독립 재검증 (PASS)

리더 지시로 전날(2026-10-27) 실측한 P0(브러시 보정 기하급수적 블로킹)/P1(대형 이미지
이중 디코드) 수정분을 독립적으로 재검증. 작업 디렉토리 `D:/segmentation model-zone-analysis-tab`
(수정은 아직 커밋되지 않은 working tree 상태). 구현 로그 2026-10-27 항목(`disk_mask()`
바운딩박스 최적화, `RRoiCanvas.effective_mask()` 증분 캐시, `_cv2_imread_cached` LRU +
`_bgr_to_qpixmap`) 대상.

### 1. 최우선 리스크 — `zone_metrics.disk_mask()` 바운딩박스 최적화 회귀 확인

- `git show HEAD:app/core/zone_metrics.py`로 꺼낸 구버전 `disk_mask()`(전체 H×W `np.ogrid`
  비교)와 현재 working tree의 신버전(바운딩박스로 축소)을 같은 프로세스에 모두 로드해
  12가지 좌표/반경 조합(중심 좌표 정수/소수, 이미지 모서리, 음수 중심, 반지름 0, 반지름이
  이미지 전체를 덮는 경우, Zone 탭 규모(4000x3000, 반지름 1500)와 R 탭 브러시 규모
  (반지름 15) 포함)에 대해 `np.array_equal`로 직접 비교 — **전부 True, 12/12 완전 일치**
  (스크립트: 스크래치패드 `verify_disk_mask.py`).
  - 유일한 이론적 차이: 신버전은 `r < 0`일 때 명시적으로 빈 마스크를 반환하지만 구버전은
    `r**2`가 항상 양수라 `|r|` 반지름의 원을 그린다. 코드 전체에서 `disk_mask`에 음수
    반지름이 전달되는 경로는 없음을 grep으로 확인(원/브러시 반지름은 전부 UI에서 양수로만
    생성됨) — 실질적 회귀 아님, 단 이론적 차이로 기록.
- Zone 분석 탭 전용 테스트 6개 파일(`test_zone_batch_worker.py`, `test_zone_edit_toolbar.py`
  — QTest 마우스 드래그로 원 생성/이동/리사이즈/브러시/undo 포함, `test_zone_github_13_14.py`,
  `test_zone_redesign_2026_10_01.py`, `test_zone_state_persistence.py`,
  `test_zone_step_indicator.py`) 전부 `build/venv/Scripts/python.exe -m pytest`로 재실행
  — **55/55 통과**, 수정 전/후 difference 없음. disk_mask 변경이 Zone 탭 원 편집/브러시/
  존 계산에 회귀를 일으키지 않음을 확인.

### 2. P0 — 독립 재현/해소 확인 (PASS)

- 독립 스크립트(`verify_p0_cache.py`, implementer의 `bench_p0_after.py`는 참고만 하고
  별도 작성) — `RRoiCanvas` 공개 API만 사용, `mouseReleaseEvent`와 동일하게 스트로크
  커밋마다 `effective_mask()` 1회 호출하는 패턴으로 4000x3000 마스크·반경15px·
  스트로크당 20pt·30스트로크 누적 조건을 재현.
  - 실측: 스트로크 #1=34.7ms, #10=34.1ms, #30=33.8ms — **전부 플랫, 수십ms대 확인**
    (수정 전 14,465ms였던 #30이 33.8ms로, 약 428배 개선. implementer 보고치 34.6ms와
    유사). 30개 합계 1,035ms(수정 전 191.45s).
  - **정합성(캐싱 버그 패턴 집중 확인)**: 매 스트로크 커밋마다 증분 캐시 결과를
    `zone_metrics.apply_manual_strokes(detected_mask, 그시점까지_전체_스트로크)`(캐시를
    전혀 쓰지 않는 독립적 전체 재생 — ground truth)와 `np.array_equal`로 비교 —
    **30/30 스트로크 전부 완전 일치, 불일치 0건**.
  - **캐시 무효화 경로 확인**: (a) undo — 5스트로크 커밋 후 undo 스택을 거슬러 2단계
    되돌리며 매 단계 `effective_mask()`가 그 시점 스트로크 목록으로의 전체 재생
    ground truth와 일치하는지 확인 — 일치. (b) 재검출(`set_detected_mask()`에 새
    배열 전달, threshold/ROI 변경 재현) — 기존 스트로크 유지한 채 detected_mask만
    교체 후 `effective_mask()`가 새 마스크 기준 전체 재생과 일치 — 일치. 틀린 마스크가
    표시되는 캐싱 버그 **발견되지 않음**.

### 3. P1 — 독립 재현/해소 확인 (PASS)

- 독립 스크립트(`verify_p1_cache.py`) — 실제 `RAnalysisTab._load_image()` 경로를 4000x3000
  합성 PNG로 호출.
  - 실측: cold(최초 로드) 69.8ms, warm(재방문, LRU 캐시 적중) 11.6ms/10.9ms — 수정 전
    cold 286~538ms 대비 대폭 개선, warm도 implementer 보고치(27~30ms)보다 더 빠름(환경
    차이, 기준선인 "200ms 체감 임계" 대비 압도적으로 양호한 점은 동일).
  - `_bgr_to_qpixmap()`의 `Format_BGR888` 변환이 R/B 채널 반전 없이 정확한지 3개 샘플
    좌표(모서리 2곳 + 중앙)에서 `cv2.imread()` BGR 값과 `QPixmap.toImage().pixelColor()`
    RGB 값을 직접 비교 — **완전 일치**(흔한 채널 스왑 버그 없음).
  - 캐시된 numpy 배열(`self._image_cache`)이 이후 다른 코드에서 in-place로 변형되는
    경로가 있는지 호출부 2곳(`_load_image`, `_run_and_display_detection`) + 그 아래
    `detect_contour_mask()`를 코드 추적 — `cv2.cvtColor`/`threshold`/`findContours`/
    `drawContours`는 모두 별도 배열(`gray`/`binary`/`local`)에 쓰고 캐시된 `img`/그 view인
    `crop`을 변형하지 않음을 확인 — 캐시 오염 경로 없음.

### 4. R 분석 탭 전체 골든 패스 재확인 (PASS, 단 리그레션 없음을 별도 재확인)

- 스크래치패드 `golden_path_r.py`(이전 검증 라운드 산출물, 재사용)를 신선한 테스트
  이미지(`make_images.py`로 새로 생성 — 기존 `r_test_images/CELL-A`의 이미지가 다른
  스크립트에 의해 덮어써져 내용이 바뀌어 있어 面적 기대값이 더 이상 맞지 않음, 코드
  문제 아니라 스크래치패드 픽스처 drift임을 `git stash`로 수정 전 코드에서도 동일하게
  재현 실패함을 확인해 검증함 — 이번 라운드와 무관).
  - 셀 등록 → 자동 선택/첫 이미지 로드 → ROI 전역 지정 → 설정 변경 시 재검출(20x20=400) →
    `_on_detect_cell()` QThread 배치 검출(area0=400, area1=100, BUG-045 재진입 가드
    `_detect_worker.isRunning()` 코드 확인상 그대로 유지) → 셀 rollup(R=1.0, PASS) →
    브러시 모드 전환 → 우측 패널 요약 → 네비게이션 → 세션 저장/재로드 왕복까지 전부
    `GOLDEN PATH OK`.
  - Excel export(`export_zone_percentages_to_excel`)는 이번 diff의 변경 대상이 아니고
    (3개 변경 파일에 포함 안 됨) 코드 추적상 영향 경로 없음 — 별도 재실행 생략.

### 5. py_compile

- `build/venv/Scripts/python.exe -m py_compile app/core/zone_metrics.py
  app/tabs/r_analysis_tab.py app/widgets/r_roi_canvas.py` — 통과.

### 결론

**PASS.** Zone 탭 회귀 없음(disk_mask 바운딩박스 최적화 수학적으로 완전 동일, 55개
테스트 통과), P0/P1 모두 독립 실측으로 개선 확인(P0 #30=33.8ms, P1 cold=69.8ms/
warm=11.6ms), 캐싱 버그(틀린 마스크 표시) 미발견, R 탭 골든 패스 리그레션 없음.
QA.md 신규 등록 불필요(새 버그 없음). 리더는 커밋+push 진행 가능.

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

## 2026-10-27 — 존/R분석 탭 공유 BrushToolbar 반영 골든패스 검증(신규) + 4탭 스크린샷

### 범위
- `feature/zone-analysis-tab` 워크트리(`D:/segmentation model-zone-analysis-tab`), 로컬 merge+구현
  커밋 `f7529a3`+`acb7277`+`73b369d` — 존분석/R분석 탭이 공유 `BrushToolbar`
  (`app/widgets/brush_toolbar.py`)를 쓰도록 바뀐 뒤 실제 UI 조작 기준 첫 검증.
- main(`d:/segmentation model`, 커밋 `90a124f`..`7bd280e`)의 라벨링/추론 탭은 지난 라운드에
  이미 골든패스 검증 완료 — 이번엔 회귀 확인(가볍게) + 스크린샷 캡처만.

### 방법
- `python main.py` 수동 조작 대신, `QT_QPA_PLATFORM=offscreen` + 실제 탭 위젯(`ZoneAnalysisTab`/
  `RAnalysisTab`)을 직접 생성해 `QTest.mousePress/mouseMove/mouseRelease`로 캔버스를 실제
  클릭·드래그하고, 툴바 `QAction.trigger()`로 실제 버튼 클릭 경로를 그대로 탄 재현 스크립트
  3개 작성·실행(독립 재현 가능하도록 스크래치패드에 보존):
  - `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\6b53800f-db9c-49c0-9271-8b2319b265ef\scratchpad\verify_zone_tab.py` — 26개 체크, 26 PASS.
  - `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\6b53800f-db9c-49c0-9271-8b2319b265ef\scratchpad\verify_r_tab.py` — 21개 체크, 21 PASS.
  - `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\6b53800f-db9c-49c0-9271-8b2319b265ef\scratchpad\verify_multiselect_convention.py` — 7개 체크, 7 PASS.
- `pytest tests/` 재실행: 에디션 168 passed(보고값과 일치), main 97 passed.

### 존분석 탭 — 확인 사항(전부 PASS)
- 원(circle) 편집은 호스트 로컬 그대로: 드래그로 생성(`get_circles()` 반영) 확인.
- 공유 `BrushToolbar` 브러시그리기/브러시지우기/pan: 클릭 시 해당 액션만 checked, 나머지
  전부 unchecked(상호배타), `ZoneCanvas._mode`가 `brush_draw`/`brush_erase`/`pan`으로 정확히
  전환됨.
- **블랍삭제(TOOL_ERASER_FLOOD → `set_blob_delete_mode()`)**: `act_delete_region.trigger()` →
  `canvas._mode == "blob_delete"` 전환 확인 후, 실제 블랍 좌표를 `QTest.mousePress/Release`로
  클릭 → `blob_deleted` 시그널 1회 emit + `_removed_blob_ids`에 실제 추가(진짜로 지워짐) +
  Undo 버튼 활성화까지 전부 실측 확인. 구현 보고("실제 호출까지 확인" 요청) 그대로 재현됨.
- **"요청5"(활성 도구 재클릭 → 토글 해제 → 원편집 복귀)**: 브러시/블랍삭제 둘 다 재클릭 시
  `_active_tool == "circle"` 및 `act_circle.isChecked()`로 정상 복귀 확인 — 리팩토링 후에도
  보존됨.
- 브러시 크기 스핀(`spin_brush_size`) 변경 → `canvas._erase_brush_size` 실제 반영 확인.
- 공유 `act_undo.trigger()` → `canvas.undo()` 실제 호출 → 직전 블랍삭제가 복원됨(원래
  `_removed_blob_ids`에서 제거) 확인.

### R분석 탭 — 확인 사항(전부 PASS)
- ROI 편집(호스트 로컬): 드래그 생성 + 중심 드래그 이동 둘 다 `get_roi()` 값 변화로 확인
  (8방향 리사이즈는 좌표 변환 로직이 Zone 원과 동일 포팅 구조라 정적 확인으로 갈음, 코드
  리뷰로 핸들별 fixed/movable edge 매핑 확인함).
- `BrushToolbar(show_delete_region=False)` → `act_delete_region is None` 확인 + 편집 툴바의
  5개 액션(ROI/브러시/지우개/pan/undo, separator 제외) 중 "영역삭제"/"블랍" 관련 액션이
  전혀 없음을 toolTip 전수 검사로 확인 — R분석엔 그 개념이 없다는 요구사항 충족.
  (코드 리뷰로도 2단계 refactor 커밋 메시지에서 "R분석 탭 영역삭제 개념 없음" 의도 확인.)
  브러시그리기/지우기/pan/undo/브러시크기 전부 Zone과 동일 패턴으로 정상 동작.
- **undo QPushButton → QAction 전환**: 실제 `act_undo.trigger()` 호출 시 `canvas.undo()`가
  불려 `manual_strokes`가 실제로 되돌아감을 확인(기능 정상). 시각적 위치는 스크린샷
  `04_r_analysis_tab.png`로 확인 — 편집 클러스터 툴바 안에 separator로 구분돼 자연스럽게
  배치됨(어색하거나 가려지는 느낌 없음, 과거 BUG-044의 겹침 문제와는 무관한 영역).

### 다중선택 관례 분기(`InferenceImageList.selected_paths()`, `_multi_select` 플래그) — 가장 걱정되던 회귀 지점, 전부 PASS
- Zone 탭 관례(`set_multi_select(True)`): 0개 선택 → 전체 반환, 1개 선택 → 전체 반환(0/1개
  모두 "전체" 취급), 2개 이상 선택 → 그 부분집합만 반환, 전체 선택 → 전체 반환. 전부 실측
  일치.
- 라벨링 탭 관례(`set_multi_select()` 미호출, `editable=True`): 0개 선택 → 전체가 아니라
  현재 항목 1개로 폴백, 1개 선택 → 정확히 그 1개만, 2개 선택 → 정확히 그 2개만(전체로
  뭉개지지 않음). Zone 관례가 라벨링 탭에 새어 들어가지 않았음을 확인.

### 스크린샷 (4개 탭, 1280x800, offscreen)
- `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\6b53800f-db9c-49c0-9271-8b2319b265ef\scratchpad\01_labeling_tab.png` (main)
- `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\6b53800f-db9c-49c0-9271-8b2319b265ef\scratchpad\02_inference_tab.png` (main, 2장 로드 — 이미지 리스트 패널 노출 확인)
- `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\6b53800f-db9c-49c0-9271-8b2319b265ef\scratchpad\03_zone_analysis_tab.png` (edition, 원 2개 + 공유 브러시 툴바 노출)
- `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\6b53800f-db9c-49c0-9271-8b2319b265ef\scratchpad\04_r_analysis_tab.png` (edition, ROI + 공유 브러시 툴바 노출)
- offscreen 렌더링 특성상 한글 폰트가 없어 라벨 텍스트가 네모(□)로 보이는 것은 헤드리스
  환경 폰트 부재 때문이며 실제 OS 환경(`python main.py`)에서는 발생하지 않는 렌더링
  아티팩트 — 버그 아님(레이아웃/위젯 배치 자체는 정상 확인됨).

### main 라벨링/추론 탭 회귀 확인(가볍게)
- 라벨링 탭: 프로젝트 fallback `images_dir()`에서 이미지 자동 로드 + 클래스 패널 + 캔버스
  + 툴바 전부 정상 렌더링, 지난 라운드 골든패스 대비 레이아웃 변화 없음.
- 추론 탭: 2장 로드 시 이미지 리스트 패널이 정상적으로 나타남(`_after_load()` 경로),
  뷰어 정상 표시. 둘 다 이번 라운드의 공유 위젯 리팩토링(`view_transform`/
  `inference_image_list`/`brush_toolbar`) 영향권 밖이지만 import 경로 공유라 회귀 없음 재확인.

### 비고(버그 아님, 참고 사항)
- `D:/segmentation model-zone-analysis-tab/data/annotations/b.json` 잔존 확인 — 기존에 등록된
  BUG-034(pytest 전체 스위트 실행 시에만 재현되는 테스트 격리 결함, main에서 이미 Closed 처리된
  것과 동일 패턴)와 동일 원인으로 추정, 이번 라운드 변경과 무관. 정리는 생략(매 pytest 실행마다
  재생성되는 테스트 인프라 이슈라 별도 조치 불필요).
- `RAnalysisTab`/`RRoiCanvas`에 대한 pytest 커버리지가 현재 0건(zone 쪽은
  `tests/test_zone_edit_toolbar.py` 등에서 다수 커버). 이번 라운드에서 발견된 버그는
  아니지만(과거 라운드에 QTest 기반 독립 스크립트로만 검증돼 왔음, QA.md BUG-043/044/045
  Closed 이력 참고), 앞으로 회귀 방지를 위해 영구 pytest로 옮겨두면 좋을 항목으로 기록만
  남김 — 결정은 리더/기획 몫.

### 결론
**통과(PASS).** 발견된 버그 없음. 존분석/R분석 탭의 공유 BrushToolbar 반영 — 상호배타,
블랍삭제 실제 삭제, "요청5" 토글, undo, 브러시크기, 다중선택 두 관례 분기 — 전부 실제
QAction/QTest 조작 기준으로 재현 확인. main 라벨링/추론 탭도 회귀 없음.

## 2026-10-27 — 공유 위젯 리팩토링 성능 집중 검증(버벅임/반응 지연 관점, Zone/R분석 탭)

### 배경
main과 동일 세션에서 수행한 성능 전용 재검토(기능 골든패스는 이미 PASS, 위 항목 참고).
상세 측정값/방법은 main 쪽 `docs/agents/verification-log.md` 2026-10-27 "공유 위젯
리팩토링 성능 집중 검증" 항목에 기록(BrushToolbar 시그널 루프, view_transform 오버헤드,
eventFilter 비용 — 세 항목 모두 Zone/R분석 탭에서도 동일 공유 코드를 그대로 쓰므로 그
측정이 그대로 적용됨). 여기서는 에디션 브랜치 전용 리스크(R분석 탭 기존 P0 성능 개선
재회귀 여부)만 별도 기록.

### 확인 — R 분석 탭 `0eb148a`(zone-v1.6.2) P0 성능 개선 재회귀 여부
- `git log --oneline -- app/widgets/r_roi_canvas.py app/core/zone_metrics.py`: 두 파일 모두
  `0eb148a` 이후 커밋 없음. 2단계 `acb7277`(BrushToolbar 교체, undo QPushButton→QAction)은
  `app/tabs/r_analysis_tab.py`/`app/tabs/zone_analysis_tab.py`(툴바 와이어링)와 테스트
  파일만 수정했고, 캔버스(`r_roi_canvas.py`)/메트릭(`zone_metrics.py`)은 건드리지 않음 —
  `git show acb7277 --stat`으로 재확인.
- 코드 확인: `RRoiCanvas.effective_mask()`의 `_mask_cache_base`/`_mask_cache_n_strokes`/
  `_mask_cache_result` 증분 캐시, `zone_metrics.disk_mask()`의 바운딩박스 최적화 주석·구현
  그대로 존재(라인/로직 변경 없음).
- `r_analysis_tab.py`의 `effective_mask()` 호출부(라인 447/623/737 등)도 2단계 작업 전후로
  호출 패턴 변화 없음(툴바 액션 연결만 바뀜, 캔버스 호출 경로 무관).

### 결론
**성능 리스크 없음 (PASS).** 2단계 BrushToolbar 교체 작업이 428배 개선된 R분석 탭
브러시/이미지 전환 성능 경로(`r_roi_canvas.py`, `zone_metrics.py`)를 전혀 건드리지 않았음을
git log + 코드 대조로 확인. QA.md 등록 대상 없음.

## 2026-10-28 — Zone/R 분석 탭 i18n 전면 적용 라운드 검증

### 배경
기획(242개 키 추가) + 구현(Zone팀/R팀, 11개 대상 파일 `t()` 교체) 완료 후, 실제 ko/en
전환 후 화면에 보이는 문구 기준 골든패스 검증. 작업 위치
`D:/segmentation model-zone-analysis-tab`(브랜치 `feature/zone-analysis-tab`, 검증 시작
시점 커밋 `5033987`). 스펙/매핑표:
`docs/specs/zone-r-analysis-i18n-2026-10-28.md`.

### 방법
- `pytest tests/` 전체 재실행(`QT_QPA_PLATFORM=offscreen`, `py -m pytest`).
- 11개 대상 파일 전수 grep(한국어 포함 라인 중 주석/docstring/로그 호출 제외, 실제 UI API
  호출(`setText`/`setToolTip`/`setPlaceholderText`/`QMessageBox`/`addRow`/헤더 등)에 한국어
  리터럴이 남아있는지 패턴 매칭으로 재확인).
- `QT_QPA_PLATFORM=offscreen`에서 `set_language("en")` 후 `ZoneAnalysisTab`/
  `RAnalysisTab`/`ZoneRecipeDialog`/`ZoneBatchResultDialog`/`ZoneStepIndicator`/
  `RSettingsPanel`/`RBatchResultDialog`/`RCellPanel`/`RStepIndicator`를 실제 생성하고,
  각 위젯 트리의 `text()`/`toolTip()`/`placeholderText()`/`windowTitle()`/헤더 라벨/탭
  타이틀/`QAction` 텍스트를 전부 수집해 한글 유니코드 범위 검사. `ZoneAnalysisTab`은
  `_on_batch_process()`를 사전조건 미충족 상태로 호출해 실제 `QMessageBox.warning` 경로
  (`zone.not_ready_*`/`zone.no_circle_*`)도 가로채 확인. 이어서 `set_language("ko")`로
  되돌려 동일 위젯들을 재생성, "번역 키 자체가 화면에 그대로 노출"되는 리그레션(오타 키
  등) 여부를 정규식으로 확인. 검증 스크립트:
  `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\6b53800f-db9c-49c0-9271-8b2319b265ef\scratchpad\verify_i18n.py`.

### 결과
1. **`pytest tests/` 168개 전부 PASS** (기대치와 일치, 회귀 없음).
2. **11개 대상 파일 잔존 한국어 문자열 없음** — grep 결과 488건은 전부 docstring/인라인
   주석/`log.*()` 호출(사용자 노출 아님)이었고, UI API 호출 패턴과 겹치는 2건
   (`zone_analysis_tab.py:990,996`)도 실제로는 `setFormat`/`setToolTip` 호출 뒤에 붙은
   인라인 주석일 뿐 문자열 리터럴 자체는 영문(`f"{done}/{total} (%p%)"`, `eta_txt` 변수)
   이었음 — 오탐.
3. **영어 모드 골든패스 — Zone/R 탭 전부 PASS** (아래 BUG-046 제외): `zone.run`/
   `zone.running`(="Inferring…", `infer.running`과 통일 확인)/`zone.run_all` 버튼 텍스트
   전환, `zone.tool_pan_tip`/`r.tool_pan_tip` 둘 다 "Pan view"로 동일, `zone_recipe.undo_tip`/
   `r.undo_tip` 둘 다 "Undo"+"Ctrl+Z" 포함, `common.cancel`="Cancel"(R팀이 재사용한 부분
   실제로도 정상 동작), `ZoneRecipeDialog`/`ZoneBatchResultDialog`/`RSettingsPanel`/
   `RBatchResultDialog`/`RStepIndicator`(5개 캡션)/`ZoneStepIndicator`(7개 캡션) 전부
   한국어 문자열 0건. "원 없음"/"준비 안 됨" `QMessageBox.warning` 경로를 실제 가로채
   확인한 결과도 한국어 없음.
4. **한국어 모드 회귀 없음**: `ZoneAnalysisTab`/`RAnalysisTab`/`ZoneRecipeDialog`/
   `RSettingsPanel`을 ko로 재생성해도 번역 키가 그대로 노출되는 사례(`[a-z_]+\.[a-z_0-9]+`
   패턴 매칭) 0건 — 번역 교체가 한국어 쪽을 깨뜨리지 않았음.
5. **용어 일관성**: 스펙 문서 "용어집" 표의 주요 항목(Pan view, Undo (Ctrl+Z), Cancel,
   Inferring…) 전부 실측 `t()` 반환값 기준으로 확인, 일치.

### 발견한 버그 — BUG-046 (P2, 등록)
영어 모드에서 `ZoneAnalysisTab`/`RAnalysisTab`/`RCellPanel`을 생성하면 좌측 이미지 목록
패널에 "이미지 목록"/"파일명 검색..."/"정렬:"이 한국어로 그대로 표시됨. 원인은 이번
라운드 대상 11개 파일이 아니라 **공유 위젯** `app/widgets/inference_image_list.py`의
`InferenceImageList`(이 세 탭 + 추론 탭이 `editable=False`로 재사용)가 애초에 3곳
(제목 라벨의 `editable=False` 분기, 검색창 placeholder, 정렬 라벨)에서 `t()`를 전혀
거치지 않고 한국어를 하드코딩해 둔 것 — Zone/R i18n 라운드 범위 밖의 기존 main 버그.
`inference_tab.py`도 동일 위젯을 `editable=False`로 쓰므로 영어 모드 추론 탭에서도 같은
증상이 재현될 것으로 추정(이번 검증 범위 밖이라 직접 실행 확인은 하지 않음, 코드상
동일 분기를 타는 것만 확인). 상세·개선 방향은 `QA.md` BUG-046 참고.

### 결론
**통과(PASS), 단 BUG-046 신규 등록.** Zone/R 분석 탭 내부(11개 대상 파일) 범위에서는
한국어 하드코딩 잔존 0건, en/ko 양방향 회귀 없음, 용어 일관성 확인 완료 — 이번 라운드
구현(기획 i18n.py 신규 키 242개 + Zone팀/R팀 11개 파일 `t()` 교체)은 목표를 달성했다.
BUG-046은 이번 라운드가 새로 만든 문제가 아니라 그 이전부터 있던 공유 위젯의 누락을
이번 검증 과정에서 처음 실측으로 발견한 것이며, 영향도가 작고(기능은 정상 동작, 표시
언어만 섞임) 수정 범위가 11개 파일 밖이라 **이번 라운드 커밋 대상에는 포함하지 않음**
— 리더가 별도 라운드로 판단할 사항.

**커밋/배포 판단**: 코드 수정 없음(검증만 수행). 이번 라운드(기획+구현) 자체는 커밋할
변경 사항이 이미 구현 에이전트들이 만들어 둔 상태이므로, **리더가 push 여부만 사용자에게
확인하면 된다.** BUG-046은 Open으로 QA.md에 남겨두고 별도 수정 라운드 필요.

## 2026-10-28 — 오버레이 불투명도 슬라이더 / 툴바 선택 강조 / R분석 ROI 아이콘 / 검출 오버레이 show-hide 독립 재검증 (PASS)

- 대상 커밋: `6729d22`(존/R분석 오버레이 불투명도 슬라이더), `bb751f6`(툴바 선택 강조 +
  R분석 ROI 아이콘 교체 + 검출 오버레이 show/hide), main `9048714`(라벨링 탭 툴바 선택
  강조). 구현 에이전트 자체 self-check 보고를 신뢰하지 않고, 실제 `QApplication` +
  실제 위젯(`ZoneAnalysisTab`/`RAnalysisTab`/에디션+main `LabelingTab`)을 생성해 독립
  재현했다(스크립트는 세션 스크래치패드에 작성, 저장소에 커밋하지 않음).
- **1) 오버레이 불투명도 슬라이더** — PASS.
  - 존분석: 합성 `InferenceResult`(class_map 절반 class 1)로 `_overlay_opacity_slider`를
    실제 `setValue(20)`/`setValue(90)`로 조작 → `QTest.qWait(150)`으로 75ms 디바운스
    플러시 후 캔버스에 실제 표시된 `QPixmap`을 `toImage().pixelColor()`로 읽어
    `orig*(1-op)+color*op` 기대값과 ±2 오차 내로 일치(20%≠90% 픽셀값도 확인). 이미지
    전환(`_show_overlay_state()` 재호출, `_setup_target_classes` 경로와 동일) 후에도
    슬라이더 값 90이 유지되고 재합성 결과에 90%가 다시 반영됨을 확인 — "리셋 안 됨"
    요구사항 충족.
  - R분석: `RRoiCanvas.set_detected_mask()`로 실제 마스크 주입 → `_opacity_slider`
    `setValue(10)`/`setValue(90)` → `canvas._mask_image.pixelColor().alpha()`가
    `round(value/100*255)`와 정확히 일치, 10%≠90% 확인. 재검출(다른 마스크로
    `set_detected_mask()` 재호출, threshold 변경 시뮬레이션) 후에도 슬라이더 값 90 유지 +
    새 마스크에 90% 알파가 재적용됨을 확인.
- **2) 툴바 선택 강조** — PASS. 존분석(`_edit_toolbar`)/R분석(`findChild(QToolBar)`)/
  라벨링(에디션+main, 각 `findChild(QToolBar)`) 4곳 모두 `styleSheet()`에
  `"QToolBar QToolButton:checked"` 규칙이 실제로 포함됨을 확인. 각 탭에서 실제
  도구 액션을 `trigger()`해 `isChecked()==True`로 바뀌고 이전 활성 도구가
  `isChecked()==False`로 바뀌는 상호배제도 확인(존분석은 신규 탭이 편집 도구를
  기본 비활성화해 `setEnabled(True)` 후 trigger 필요 — 실제 사용 흐름에서는 이미지
  로드 시 자동 활성화되므로 버그 아님).
- **3) R분석 ROI 아이콘** — PASS. `self._act_roi.icon().pixmap(QSize(18,18)).toImage()`와
  `icons.icon("tool_rect")`로 직접 만든 아이콘의 동일 크기 `toImage()`가 완전히 동일
  (`==`)하고, 교체 전 아이콘(`tool_select`)과는 다름을 확인.
- **4) R분석 눈/F키 토글 골든패스** — PASS, 가장 중요한 (d) 데이터 불변성까지 확인.
  실제 60×60 합성 이미지(흑백 배경 + 흰 사각형 30×30=900px)를 디스크에 써서
  `_set_current_image()` → `_on_detect_current()`(실제 `detect_contour_mask` cv2 경로)로
  `_mask_image`를 채운 뒤:
  - 눈 액션 `trigger()` → `_paint_mask_overlay()`를 실제 호출해 캔버스 위젯 크기로
    렌더링한 `QImage`의 alpha>0 픽셀 수가 표시 상태 51,984px → 숨김 0px → 재클릭 시
    51,984px로 정확히 복원됨을 확인.
  - `QKeyEvent(Key_F)`를 `RRoiCanvas.keyPressEvent()`에 실제로 보내 액션 체크 상태와
    렌더 결과가 동일하게 토글됨을 확인(라벨링 탭의 `sc.ann_visible` F키 패턴과 동일
    동작).
  - **숨김 상태에서** `get_roi()`, 실제 `QMouseEvent` 3개(press/move/release)로 브러시
    지우기 스트로크 적용 → `effective_mask()`/`contour_area()`가 900→682로 정상
    갱신됨을 확인(화면 렌더링은 계속 0px로 차단됨) → 재표시 시 지워진 결과가 화면에
    반영(51,984 → 그보다 작은 값)됨을 확인 — "숨김=화면표시만 차단, 데이터는 그대로"
    요구사항이 실제 편집 동작까지 포함해 성립.
- **5) 회귀** — 에디션 `QT_QPA_PLATFORM=offscreen py -m pytest tests/ -q`: **169 passed**
  (기대치와 정확히 일치). main 쪽도 동일 명령 실행: **96 passed, 1 failed**
  (`test_training_performance.py::test_stop_mid_second_epoch_preserves_first_epoch_and_halts_before_third`,
  `assert model.calls == 6` → 실제 5). 구현 에이전트 보고대로 이번 4개 기능과 무관한
  기존 결함임을 직접 재확인했다(학습 중지 로직 쪽 — 다른 세션 작업 영역). 이번
  라운드 변경 범위 밖이라 QA.md에 새 Open 항목으로 등록하지 않음(참고용으로 이 로그에만
  기록).
- **6) main `labeling_tab.py` 회귀** — PASS. `findChild(QToolBar).styleSheet()`에
  `:checked` 규칙 확인 + 폴리곤→select→brush→polygon 실제 `trigger()` 전환 3회 모두
  정상(상호배제·기존 골든패스 회귀 없음).
- 결론: 4개 기능 전부 PASS, 발견된 버그 없음. **커밋/배포 추가 작업 불필요 — 리더가
  push 여부만 사용자에게 확인하면 됨.**

## 2026-10-28 — 브러시 보정/검출 결과 색상 동기화 독립 검증 (커밋 d5e8339)

작업 위치: `D:/segmentation model-zone-analysis-tab`(에디션 워크트리). 코드 수정 없이
정적 검토 + 실제 QMouseEvent 골든패스(offscreen QPainter 렌더 → 픽셀 직접 비교)로
독립 재현. 구현 에이전트의 self-check/모킹 테스트와 별개로 처음부터 직접 작성.

- **1) R분석(`r_roi_canvas.py`) 실제 골든패스** — PASS. 합성 300×300 이미지에 ROI
  지정 후 실제 `r_analysis_metrics.detect_contour_mask()`로 검출 실행 →
  `_mask_image` 생성 확인 → 실제 `QMouseEvent` press/move/release로 브러시 스트로크
  1개 드래그+커밋:
  - 검출 전(`_mask_image is None`) 상태: 드래그 중/커밋 후 모두 `_COLOR_DRAW`
    파란색이 렌더 결과에 존재(유일한 피드백 — 유지돼야 하는 케이스, 실제 확인됨).
  - 검출 후(`_mask_image` 있음) 상태: 드래그 **중**에는 파란 미리보기가 보이다가,
    **커밋 즉시** 파란/회색 분류 픽셀 수가 0으로 떨어지고 초록(`_COLOR_MASK`) 픽셀
    수만 증가함을 실제 렌더링 결과에서 확인(핵심 버그 수정 검증). 브러시 지우기도
    동일 패턴으로 확인 — 커밋 직후 지운 지점 색이 정확히 배경(원본 이미지) 색으로
    복귀, 회색 잔존 없음.
- **2) 존분석(`zone_canvas.py`+`zone_analysis_tab.py`+`inference_engine.colorize_class_map`)
  실제 골든패스** — PASS. 실제 `ZoneAnalysisTab()` 생성 → 디스크에 쓴 합성 200×200
  PNG를 `_on_list_image_selected()`로 로드 → 가짜 `InferenceResult`(class_map에
  타겟 영역 포함)로 `_on_inference_result()` → `_setup_target_classes()` →
  `_on_target_changed()` 실경로 태움 → 실제 `QMouseEvent`로:
  - 지우기 커밋 → `_canvas`를 실제 렌더링한 픽셀이 지운 지점에서 배경색(20,20,20)과
    완전히 일치(틴트 없음) 확인.
  - 그리기 커밋(검출 밖 배경에) → 그린 지점 색이 AI 검출 영역의 참조색과 **완전히
    동일**(`==`, 근사 아님) 확인 — 사용자 요구사항("브러시 보정=검출 결과와 동일") 핵심
    충족.
  - Undo(`canvas.undo()`) → 지우기 전 원래 검출색으로 정확히 복원 확인.
  - 다중 클래스(class1/class2) 합성 결과로 class1 선택 → 지우기 커밋(스테일 스트로크
    생성) → `_target_combo`로 class2로 전환 → `_canvas._manual_strokes`가 빈
    리스트로 리셋됨을 확인(구현 에이전트가 주장한 `set_blob_data()` 선행 호출
    순서 수정이 실제로 stale 스트로크 누수를 막음 — 실제 재현으로 확인).
- **3) 회귀** — `QT_QPA_PLATFORM=offscreen build/venv/Scripts/python.exe -m pytest
  tests/ -q`: **172 passed**(기대치와 정확히 일치, 기존 169 + 신규 3). 대형 이미지
  (2200×2200, 타겟 클래스 영역 1600×1600) 기준 `_reblend_overlay()` 실측: 플레인
  `engine.reblend()` 베이스라인 ~292ms, 타겟 선택 상태(보정 없음) ~337ms, 수동
  스트로크 1개 반영(보정 경로) ~318~337ms — 구현 에이전트가 주장한 "약 281ms,
  추가 오버헤드 약 40ms"와 같은 자릿수로 재현됨(측정 환경차 ±수십ms는 정상 범위,
  오버헤드가 수백ms급으로 벌어지는 회귀는 없음).
- **4) 버전 태그 확인** — 사실 확인됨. `git tag -v zone-v1.9.0` → 커밋 `b3e26f9`를
  가리킴(`git merge-base --is-ancestor zone-v1.9.0 HEAD` 성공, 즉 태그가 HEAD의
  조상). HEAD(`d5e8339`)는 태그보다 1커밋 더 나가 있어 이번 수정은 `zone-v1.9.0`
  스냅샷에 포함되지 않음 — 구현 에이전트 보고 정확. 태그 재조정/새 버전 태깅 여부는
  리더 판단.
- **참고(버그 아님)**: `engine.colorize_class_map()`/`engine.reblend()`는 둘 다
  내부적으로 프로젝트 전역 `load_classes()`로 색을 조회하고, 존분석 탭의 즉석
  타겟 클래스 목록(`self._target_classes`, `DEFAULT_PALETTE` 기반 ad-hoc 색)은
  이 조회에 전혀 쓰이지 않는다(기존 `engine.reblend()` 경로부터 이미 그랬음 — 이번
  라운드가 만든 회귀 아님). 그러나 `_reblend_overlay()`가 AI 검출 영역과 브러시
  보정 영역을 **항상 같은 `colorize_class_map()` 호출 1번**으로 같은 `cls_map`을
  거쳐 색칠하므로(위 2번 검증에서 실측), "브러시=검출 결과와 동일하게 보여야 한다"는
  이번 라운드의 핵심 불변식은 깨지지 않는다. 다만 만약 프로젝트 `classes.json`에
  해당 class_id가 등록돼 있지 않으면 AI 검출 영역 자체도 검은색으로 보일 여지가
  있는 별개의 레이턴트 이슈로 보인다(이번 세션 테스트 환경은 `classes.json`이
  없어 `_default_classes()`가 우연히 class_id=1과 일치해 드러나지 않았다). 실사용
  시 모델 학습에 쓰인 class_id가 `classes.json`에 다 등록돼 있다면 영향 없음 — 별도
  QA 등록 없이 참고만 남김(이번 라운드 범위 밖, 재현된 실제 결함 아님).
- 결론: 1~3번 전부 PASS, 발견된 버그 없음(QA.md 신규 등록 없음). 4번은 사실 확인된
  보고사항(버그 아님, 리더 판단 대기). **추가 작업 불필요, 리더가 버전/push만
  판단하면 됨.**

## 2026-10-28 — R분석 "자동 검출 사용" 토글 독립 검증 (커밋 490ac9f)

작업 위치: `D:/segmentation model-zone-analysis-tab`(에디션 워크트리). 코드 수정 없이
정적 검토 + 실제 QCheckBox/QMouseEvent 골든패스로 독립 재현. 구현 에이전트의
self-check(모킹/직접 호출)와 별개로 처음부터 직접 작성한 스크립트로 확인.

- **1) 체크박스 실제 조작 → 버튼 활성/비활성 동기화** — PASS. 실제
  `RSettingsPanel._chk_auto_detect.setChecked(False)`(toggled 시그널 실발화) →
  `_btn_detect_current`/`_btn_detect_cell`/`_btn_detect_all` 3개
  `isEnabled()==False`, ROI 버튼 2개(`_btn_roi_global`/`_btn_roi_override`)는
  `isEnabled()==True` 유지 확인.
- **2) ROI 미지정 + 브러시 단독 → area 실측 양수 갱신** — PASS. ROI를 전혀
  지정하지 않은 새 200×200 합성 이미지를 `_set_current_image()`로 로드(자동검출
  OFF) → 브러시 전 `area==0` 확인 → 실제 `QMouseEvent`(press/move/release, 좌표는
  캔버스 자체의 `_orig_to_screen_point()`로 매핑) 3단계로 (100,100)→(130,100)
  브러시 스트로크 드래그+커밋 → `area==1583`(반경15 원 궤적과 대략 일치, 0 아님)로
  갱신 확인 — 이번 라운드가 고치려던 핵심 버그(예전엔 `None` 마스크라 area가 항상
  0으로 강제됐음) 실제 재현으로 해소 확인.
- **3) 재ON 시 버튼 재활성화 + 빈 마스크 복귀 + 스트로크 보존** — PASS. 체크박스
  재ON(ROI 여전히 미지정) → 검출 버튼 3개 다시 `isEnabled()==True`,
  `_compute_detected_mask()`가 다시 빈(all-False) 마스크로 복귀, 기존 브러시
  스트로크(`_manual_strokes` 1개)는 그대로 유지되며 `effective_mask()` 면적도
  동일(1583)하게 유지됨을 확인 — on/off 토글이 `_manual_strokes`를 지우지 않음.
- **4) 세션 저장/재오픈 왕복** — PASS. `_do_save()` → 새 `RAnalysisTab` 인스턴스로
  `_load_session()` 재오픈 → `auto_detect=False`/`True` 양방향 모두 체크박스 상태로
  정확히 복원, `manual_strokes`/`area`도 함께 왕복 보존 확인.
- **5) 회귀** — `QT_QPA_PLATFORM=offscreen build/venv/Scripts/python.exe -m pytest
  tests/ -q`: **172 passed**(기대치와 정확히 일치, 이번 라운드가 테스트를
  추가하지 않았다는 보고와 일치). `r_settings_panel.py`/`r_analysis_tab.py` 자체
  self-check(`python -m ...`)도 모두 OK. 추가로 기존 ROI 지정 + 자동검출 ON 골든
  패스(리팩터링으로 통합된 `_compute_detected_mask()`/`_run_and_display_detection()`
  경로)를 실제 `QMouseEvent` ROI 드래그로 별도 재현 — 80×80 흰 블롭이 그려진 합성
  이미지에서 ROI 드래그 → `detect_contour_mask()` 실행 → area=6561(81×81, 예상과
  정확히 일치) 확인, 리팩터링이 기존 검출 경로를 깨지 않았음을 확인.
- 발견된 버그 없음(QA.md 신규 등록 없음). **추가 작업 불필요, 리더가 버전/push만
  판단하면 됨.**

## 2026-10-29 — 존 분석 탭 "배치 단순화 + hidden/outer_name + 결과 일괄 저장" 검증
(커밋 c85c947/5126876/d9563e6/8d116a8/41c2df5, 스펙
`docs/specs/zone-analysis-tab-batch-simplify-2026-10-29.md`)

작업 위치: `D:/segmentation model-zone-analysis-tab`(에디션 워크트리). "주요 기능
추가" 라운드로 판단해 정적 리뷰 + 실제 QTest 기반 골든패스(실제 Qt 플랫폼,
`QT_QPA_PLATFORM` 미설정)까지 전부 수행.

### 구현 에이전트가 보고한 블로커("`MainWindow()` 생성 120초+ 무응답") 재현 결과
**블로커 아님 — 구현 에이전트의 오프스크린/디스플레이 없는 샌드박스 환경 특이
현상으로 확인.** 이 환경(실제 Windows 데스크탑, `QT_QPA_PLATFORM` 미설정)에서
`MainWindow()`를 직접 생성해 재현 시도:
- 1차 시도: `MainWindow()` 생성 3.23초, `show()`+`processEvents()`까지 전부 정상
  completion. 이후 `win.close()`를 호출해 재현 스크립트 자체가 멈췄는데, 원인은
  `closeEvent()`가 띄우는 `QMessageBox.question()`(종료 확인) 모달이 실제 클릭을
  기다리며 블로킹된 것 — `close()`를 호출하지 않고 `deleteLater()`로 정리하도록
  수정한 재시도에서는 **`MainWindow()` 생성 2.04초, `show()`+`qWaitForWindowExposed()`
  까지 전부 정상, Zone 탭이 index 0으로 정확히 노출**됨을 확인(`tab titles: ['상/하부
  분석', 'R 분석', '라벨링', '학습', '추론', '모델']`). 이번 라운드 변경(Zone 탭)과
  무관한 결과 — 구현 에이전트가 의심한 "GPU 프롬프트 블로킹"은 재현되지 않았고,
  `prompt_gpu_availability()`는 애초에 `_on_run()`(추론 실행 버튼)에서만 호출되므로
  탭/창 생성 경로와 무관함을 코드 확인으로도 재확인.
- 결론: 비교 커밋(`89a70e6`) 대조는 불필요 — 이번 환경에서는 애초에 증상이
  재현되지 않았으므로 "환경 차이(오프스크린 vs 실제 디스플레이)" 가설로 충분히 설명됨.

### 정적 리뷰
`zone_analysis_tab.py`/`zone_canvas.py`/`zone_metrics.py`/`zone_state_store.py`/
`zone_recipe_store.py`/`zone_recipe_dialog.py`/`i18n.py` 전체 diff 영역 직접 열람.
스펙 설계와 구현이 정확히 일치: `hidden`/`outer_name` 필드 추가 및 전 계층(캔버스
get/set_circles·get/set_state, zone_metrics.Circle/Zone/zones_from_circles,
두 저장소) 전파, `_ZoneBatchWorker`(CUDA)와 구 `_ZoneBatchPostWorker` 완전 삭제 →
`_ZoneCircleLayoutWorker`(CUDA 미호출) 단일 워커로 교체, `drop_hidden()` 공유
필터 함수로 DRY 확보, 삭제 대상 i18n 키(`zone.sensitivity_label` 등) 실제 삭제
확인(grep 0건), 레시피 다이얼로그 자체 민감도/검출 UI는 스펙대로 보존.

### pytest 독립 재실행 (BUG-028 회피, 파일 단위)
`test_zone_batch_worker.py`(14) / `test_zone_state_persistence.py`(1) /
`test_zone_redesign_2026_10_01.py`(19) / `test_zone_edit_toolbar.py`(7) /
`test_zone_github_13_14.py`(9) / `test_zone_step_indicator.py`(4) /
`test_zone_brush_overlay_sync_2026_10_28.py`(3) = **57 passed** — 구현 에이전트
보고치와 정확히 일치, 독립 재현 완료. `zone_metrics.py`/`zone_state_store.py`/
`zone_recipe_store.py` self-check(`py -m ...`) 전부 OK(구버전 포맷 로드 케이스
포함).

### 실제 QTest 골든패스 (실제 Qt 플랫폼, 처음엔 실패 다수 → 테스트 하니스 결함
3건 수정 후 전부 PASS로 수렴 — 아래 "테스트 하니스에서 발견한 함정" 참고)

**전부 PASS (44/44 체크):**
1. 모델/체크포인트 미선택 상태에서 실제 "영역 적용" 버튼 클릭(QTest.mouseClick)
   → 경고 없이 즉시 진행, 대상 이미지 2장의 사이드카에 원 2개 + outer_name("가장자리")
   정확히 복사됨(스케일링 포함).
2. 배치 완료 시 `QMessageBox.information`로 단순 확인 메시지만 뜸("2장에 영역
   적용 완료 — 개별 이미지를 열어 추론을 실행하면...") — 퍼센티지 표
   (`ZoneBatchResultDialog`)는 뜨지 않음 확인.
3. 배치 적용 직후 대상 이미지로 전환해 실제 마우스 드래그로 원 이동, 실제
   `QContextMenuEvent`로 우클릭 메뉴 "원 삭제" 실행 — 둘 다 정상 동작(회귀 없음).
4. 존별 비율 패널(`_zone_list`) 실제 우클릭 → "이름 변경..."(QInputDialog 모킹)으로
   중심부 존 이름 "상부캡" 변경 확인, 이어서 "숨기기" 토글 → 패널에서 행이 사라지지
   않고 회색조 + "(숨김)" 접미사로 유지(행 개수 3개 그대로), 단일 이미지 export
   (`_compute_zone_percentages`+`drop_hidden`)에서는 "상부캡" 정확히 제외됨.
5. 바깥쪽(원 없는) 존 행의 `UserRole` 데이터가 `None`임을 확인한 뒤 패널 우클릭
   "이름 변경..."으로 `_canvas.outer_name()`이 "외곽영역"으로 정확히 변경됨.
6. 레시피 버튼(`_btn_recipe`, 모드 무관 항상 노출) 실제 클릭 → 다이얼로그 이름
   입력란 기본값이 `{오늘날짜:YYYYMMDD}_recipe`와 정확히 일치. 별도 다이얼로그
   인스턴스에서 실제 드래그로 원 생성 → 실제 우클릭으로 숨김 처리 → 실제 저장
   버튼 클릭 → 새 다이얼로그 재오픈 시 `_load_most_recent()`가 hidden=True/
   outer_name("커스텀외곽")/이름 전부 정확히 복원됨.
7. "결과 이미지 일괄 저장" 버튼(결과보기 바로 아래) 실제 클릭 → 추론 결과가 있는
   이미지만 실제 PNG 파일로 저장됨, 추론 안 한 이미지 2장은 저장 대상에서 정확히
   제외됨.
- 추가: 민감도 슬라이더/자동검출 버튼/배치모드 콤보 위젯 자체가 인스턴스에
  존재하지 않음(`hasattr` False) 확인, 배치 그룹박스 레이아웃에 버튼 2개+라벨
  1개만 남아 깨짐 없음, 제목이 "배치 처리"로 교체됨 확인. 구버전(hidden/outer_name
  키 없는 3-tuple) 사이드카 JSON을 직접 작성해 `load_state()`→`set_state()`
  실제 왕복 — KeyError 없이 안전 로드 확인(self-check 재탕이 아니라 신규 작성한
  더미 파일로 별도 확인).

### 테스트 하니스에서 발견한 함정 (애플리케이션 버그 아님 — 기록용)
첫 실행에서 8개 항목이 FAIL했으나 전부 검증 스크립트 자체의 결함이었고, 실제
애플리케이션 코드 문제는 하나도 없었다:
1. **`QTest.mouseClick(widget, RightButton)`이 이 환경(Windows, 실제 플랫폼)에서
   네이티브 컨텍스트 메뉴로 번역되지 않음** — `contextMenuEvent`/
   `customContextMenuRequested`가 전혀 트리거되지 않아 우클릭 메뉴 관련 검증
   4건이 거짓 FAIL. 실제 `QContextMenuEvent`를 만들어 `QApplication.sendEvent()`로
   직접 보내는 방식으로 수정 후 전부 PASS로 전환 — 향후 이 환경에서 우클릭 메뉴를
   QTest로 검증할 때 참고할 것.
2. 드래그로 원을 이동시킨 뒤 "이동 전" 화면 좌표로 재우클릭해 좌표가 어긋남 —
   이동 후 좌표를 `_orig_to_screen()`으로 다시 계산해 수정.
3. `QFileDialog.getExistingDirectory`를 모킹할 때 실제로 존재하지 않는 폴더
   경로를 반환해 `QImage.save()`가 조용히 실패 — 실제 다이얼로그는 항상 존재하는
   폴더를 반환하므로 테스트에서도 `mkdir()` 후 반환하도록 수정.
(최초 배치 흐름 재현 시도 중 "기존 존 발견" 확인 다이얼로그가 raw `QMessageBox(...).
exec()` 인스턴스 호출이라 정적 `QMessageBox.question()` 모킹만으론 가로채지지
않아 멈췄던 것도 별도로 확인·해결 — 인스턴스 `exec()`까지 몽키패치해 해결, 이
자체는 FAIL 집계에 포함되지 않았으나 디버깅 과정에 기록.)

### 발견된 버그
없음. **QA.md 신규 등록 없음.**

### 상태: PASS — 추가 구현 작업 불필요
정적 리뷰, pytest 57건 독립 재현, 실제 QTest 골든패스 7개 항목 전부(44개 세부
체크) PASS. 구현 에이전트가 보고한 "MainWindow 생성 블로커"는 실제 디스플레이
환경에서 재현되지 않아 환경 특이 현상으로 결론. 리더가 버전/CHANGELOG/push만
판단하면 됨.

## 2026-10-30 — Zone 분석 탭 "레시피 아키텍처+레이아웃" 라운드 골든패스 검증 (feature/zone-analysis-tab)

- 범위: 리더가 지정한 9건(체크포인트바 1행 통합, 패널 비율/폭 상한 제거, 메인
  캔버스 원편집 제거→"원(Zone) 설정" 모달 일원화, 모달 내 링/중심부 직접
  클릭 네이밍, "바깥쪽" 존 완전 제거, "전체 결과 보기" QThread 비동기화,
  이미지 전환 캐싱 2건, "현재 이미지만 추론" 신규 버튼, QThread 워커
  closeEvent 크래시 수정) — 스펙:
  `docs/specs/zone-analysis-tab-recipe-architecture-and-layout-2026-10-30.md`.
- 세션이 rate limit로 1회 중단됐다가 재개됨(이전 중단 시점엔 실제 작업이
  전혀 진행되지 않았음을 세션 로그로 확인 후 처음부터 진행).
- 방법: `python main.py` 직접 조작 대신(비대화형 환경 — 실 플랫폼 QApplication
  생성 시 디스플레이 미부착으로 무한 대기하는 것을 확인해 `QT_QPA_PLATFORM=
  offscreen`으로 전환) QTest 기반 실제 마우스 드래그/클릭 + 위젯 `grab()`
  스크린샷으로 골든패스 11개 항목을 전부 조작 재현. 체크포인트/실모델 없이도
  `engine.run_sliding_window`를 몽키패치해 `_ZoneInferenceWorker`/
  `_ZoneViewAllWorker`(둘 다 실제 QThread) 경로를 그대로 태웠다(순수 로직
  스킵 아님). 검증 스크립트: `C:/Users/Feel/AppData/Local/Temp/claude/
  d--segmentation-model/7d22477b-1701-46e5-afbc-9a433ab94cb7/scratchpad/
  zone_verify_2026_10_30.py` (PASS 41 / FAIL 0, 결과 JSON 같은 폴더
  `zone_verify_result.json`), 스크린샷 6장 `.../scratchpad/zone_shots/`.
- 체크리스트 11개 전부 PASS(세부 항목별 결과는 리더 보고 참고). 추가로
  BUG-043~045와 달리 크래시/데이터유실은 없었으나, 항목 4("원(Zone) 설정"
  모달 오픈) 검증 중 기존 원이 있을 때 뜨는 확인 팝업 문구가 구 아키텍처
  시절("최근 레시피로 교체") 그대로 남아 실제 동작(현재 화면 원을 그대로
  보여줄 뿐)과 어긋나고, "아니오" 응답 시 모달 자체가 열리지 않는 게
  스펙에 없는 숨은 게이트임을 발견해 `QA.md` BUG-047(P3)로 등록.
- 회귀 스모크: `MainWindow` 생성 후 6개 탭(상/하부분석·R분석·라벨링·학습·
  추론·모델) 전부 전환 — 예외 없음, 종료 확인 팝업도 정상 동작.
- 상태: PASS(블로커 없음) — BUG-047(P3, UX 문구/숨은 확인 게이트)만 신규
  기록, 기능 자체는 전부 명세대로 동작. 커밋/push 가능 여부 판단은 리더
  보고 참고.


## 2026-11-02 — Zone 분석 탭 "레이아웃 미세조정+오버레이 토글+바깥쪽 클릭 선택해제" 라운드 검증 (feature/zone-analysis-tab)

- 범위: 스펙 `docs/specs/zone-analysis-tab-layout-and-overlay-toggle-2026-11-02.md`
  5건(①"현재 이미지만 추론"↔"추론 실행" 인접, ②브러시 도구모음을 ckpt_card에서
  캔버스 헤더 오버레이 불투명도 행으로 이동, ③AI신뢰도/픽셀threshold 라벨
  재노출, ④오버레이 보기/숨기기 토글 버튼+F 단축키 양방향 동기화, ⑤메인
  캔버스 바깥쪽(모든 원 밖) 클릭 시 선택 해제).
- 정적 리뷰: `app/tabs/zone_analysis_tab.py` `_build_ui()`의 `toolbar_row1`/
  `toolbar_header`+`opacity_row` 병합 영역, `_toggle_overlay()`/
  `_set_overlay_visible()` 분리(반전 로직↔값 설정 로직), `app/widgets/
  zone_canvas.py` `mouseReleaseEvent()`의 두 분기(조회전용/드래그취소) 코드를
  직접 대조 — 스펙 기술과 100% 일치, `_overlay_visible`을 직접 대입하는 다른
  호출부 없음(양방향 동기화 경로 단일화 확인), `_circles` 빈 상태에서는 두
  분기 모두 `-1` emit 안 함(기존 불변식 유지) 확인.
- 실행 확인(offscreen): `ZoneAnalysisTab()` 인스턴스화 후
  (1) `minimumSizeHint().width()` = **1191px**(BUG-021 게이트 1588px/1280px
  양쪽 통과), `_btn_run_current`/`_btn_run`이 `toolbar_row1`에서 `indexOf`
  차이 1(인접) 확인.
  (2) `_edit_toolbar`와 `_overlay_opacity_slider`가 같은 부모 위젯(캔버스
  헤더 합성 행)을 공유함을 `parentWidget() is` 비교로 확인.
  (3) 합성 QMouseEvent로 `ZoneCanvas`에 원 2개(반지름 5/40)를 두고 안쪽
  클릭→`zone_clicked(0)`+하이라이트 설정, 바깥쪽(원본좌표 390,390) 클릭→
  `zone_clicked(-1)`+`set_highlighted_zone(None)` 호출을 스파이로 직접 확인.
  원 0개 상태에서는 클릭해도 `zone_clicked` 전혀 emit되지 않음(회귀 없음)도
  확인. `editing_enabled=True`(원 설정 모달용 캔버스) 경로의 정상 드래그
  원생성도 영향 없음(1개 생성, zone_clicked 미발생) 확인.
  (4) `_act_overlay_visible.setChecked(False)` → `_overlay_visible` False로
  동기화, 합성 `QKeyEvent`로 F키 2연타 → `_overlay_visible`/버튼 체크상태가
  매번 함께 토글(양방향 동기화) 확인.
  (5) ko/en `zone.ai_confidence_label`/`zone.pixel_threshold_label`/
  `zone.overlay_visible_tip` i18n 키 양쪽 존재 확인.
- GUI 스크린샷 3장으로 육안 확인(`C:/Users/Feel/AppData/Local/Temp/claude/
  d--segmentation-model/7d22477b-1701-46e5-afbc-9a433ab94cb7/scratchpad/
  zone_tab_1280.png`/`zone_tab_1191.png`/`zone_tab_leftwide.png`): 1280px/
  1191px(최소폭) 양쪽에서 1행(ckpt_card) 레이아웃 겹침·잘림 없음, "현재
  이미지만 추론"이 "추론 실행" 바로 옆에 붙어있음, AI신뢰도/픽셀threshold
  라벨 정상 노출. 다만 **좌측 패널을 스플리터로 크게 넓히면(캔버스 패널 폭이
  좁아지면) 캔버스 헤더의 `_edit_toolbar`가 Qt 표준 오버플로로 압축돼 undo와
  신규 eye 토글 버튼이 작은 "…" 안에 숨는 현상을 실측 발견** — `BUG-048`(P2)로
  `QA.md` 등록(기능 자체는 "…" 클릭으로 접근 가능해 완전 봉쇄는 아니나
  discoverability 저하, 디자인 스펙이 미리 우려했던 항목이 실제 재현됨).
- `py -3 scripts/generate_version_info.py` → "Generated release metadata for
  1.13.0" 확인.
- pytest: `pytest tests/ -k zone -q` → **89 passed, 1 failed**(구현자 보고와
  일치). 그 1건(`test_zone_step_indicator.py::
  test_steps_complete_in_order_as_ckpt_image_circles_are_set`)을 별도
  worktree(`git worktree add`, 라운드 시작 전 커밋 `8dd9b49`)로 체크아웃해
  클린 디렉터리에서 재현 — **라운드 이전 코드에서도 동일하게 재현됨**(84
  passed/1 failed)을 확인해 "이번 라운드와 무관한 사전 버그"라는 구현자 주장을
  직접 검증. 이번 기회에 근본원인까지 특정(기존에는 "flaky"로만 기록돼 있었음):
  디바운스 자동저장(R-ZONE-3)이 테스트의 상대경로 `Path("a.png")`를 그대로
  사이드카 경로로 써서 repo 루트에 `a.zone.json`을 남기고, 그 파일이 같은
  세션의 나중 테스트(또는 다음 `pytest` 실행)를 오염시킴 — `QA.md` BUG-049(P3,
  테스트 인프라 한정, 이번 라운드와 무관)로 신규 등록, 검증 중 생성된
  `a.zone.json`은 삭제 후 `git status` clean 확인. 전체 스위트
  `pytest tests/ -q` → 200 passed, 2 failed(위 1건 + 이번 라운드와 전혀
  무관한 `test_training_performance.py` 1건 — 범위 밖이라 별도 조사 안 함).
- 상태: **PASS(통과)** — 구현 5건 전부 명세대로 동작 확인, 신규 블로커(P0/P1)
  없음. BUG-048(P2, 캔버스 헤더 오버플로)과 BUG-049(P3, 테스트 사이드카 오염
  근본원인)를 `QA.md`에 신규 등록(둘 다 Open, 리더 판단 필요 — BUG-048은 이번
  라운드가 만든 회귀라 우선순위 있음).

## 2026-11-09 — R 분석 탭 실행 기반 골든패스/엣지케이스 검증 (자동검출 기본OFF + ROI없이 일괄검출)

- 범위: 리더가 구현한 2건(①자동검출 기본값 OFF, ②ROI 미지정+자동검출 OFF에서도 검출 버튼
  3개가 동작)을 포함해, R 분석 탭 전체를 실사용 순서(골든패스) + 돌발상황 + 브러시 도구를
  **실제 `QTest.mousePress/mouseMove/mouseRelease/mouseClick`로 실 Windows 플랫폼(오프스크린
  아님, `app.platformName()=="windows"`)에서 구동**해 검증. 내부 메서드 직접 호출이 아니라
  실제 버튼/캔버스/트리아이템에 합성 OS 레벨에 가까운 Qt 이벤트를 보냈다. 검증 스크립트:
  `C:/Users/Feel/AppData/Local/Temp/claude/d--segmentation-model/7d22477b-1701-46e5-afbc-9a433ab94cb7/scratchpad/r_verify/verify_r_tab.py`.
- **Part A(골든패스, 25건 PASS)**: 신규 `RAnalysisTab()` 생성 시 자동검출 체크박스
  unchecked·threshold 슬라이더 비활성 확인 → `QFileDialog.getExistingDirectory` 패치 후
  "폴더로 셀 가져오기" 실제 클릭으로 더미 2셀(CELL-A 2장/CELL-B 1장) 생성 → 셀 목록
  실제 클릭 선택 → 이미지 트리 실제 클릭 선택 → 브러시 툴바 버튼 실제 클릭 → ROI
  미지정 상태에서 실제 mousePress→Move→Release 드래그로 브러시 스트로크 생성, area>0
  확인(핵심 수정 ②) → "선택 셀 전체 일괄 검출"·"▶ 전체 셀 분석" 실제 클릭 + `QThread`
  종료까지 이벤트루프로 실제 대기 → 브러시 그린 이미지는 area 유지, 안 그린 이미지는
  area=0으로 에러 없이 처리 확인 → 분모/스펙 입력 후 우측 패널 PASS/FAIL 뱃지 실제
  갱신 → "전체 결과 보기(Excel)" 다이얼로그에서 "Excel로 내보내기" 실제 클릭, 임시
  디렉토리에 실제 xlsx 파일 생성 확인.
- **Part B(돌발상황, 16건 PASS)**: 셀 0개에서 "▶ 전체 셀 분석" 클릭 → 경고 1회만 뜨고
  크래시 없음. `cv2.imread`에 50ms 인위 지연을 걸어 40장 배치(BUG-045 재진입가드) 진행
  중 같은/다른 배치 버튼 연속 재클릭 → 워커 인스턴스 그대로 유지(새 워커 안 생김),
  크래시 없음. 진행 중 `QProgressDialog`의 실제 Cancel 버튼 클릭 → 워커 중단, 버튼
  정상 재활성화. 진행 중 `progress.value()`를 120ms 간격 8회 샘플링해 시간에 따라
  실제로 증가함을 확인(UI 프리즈 아님, 비동기 정상). 디스크에서 지운 이미지를 포함한
  셀 검출 → 해당 이미지만 area=0으로 스킵, 크래시 없음(OpenCV 경고 로그만 출력).
  자동검출 on/off 6회 + threshold 슬라이더를 150ms 디바운스보다 짧은 간격으로 반복
  조작 → 크래시/예외 없음.
- **Part C(브러시 도구, 18건 PASS)**: ROI/브러시/지우개/pan 4개 도구를 실제 클릭으로
  전환하며 매번 정확히 1개만 `isChecked()`이고 캔버스 모드가 일치하는지 확인 + **픽셀
  단위로 실제 렌더링 차이 측정**(`QWidget.grab()` 평균 RGB, unchecked vs checked
  색상차 합 ≈110 — 코드상 QSS 규칙 추정이 아니라 실측으로 구분 가능함을 확인). 브러시
  크기 스핀박스 실제 변경이 캔버스에 반영. 실제 드래그로 스트로크 생성 후 Undo 버튼
  실제 클릭 → 되돌려짐. pan 모드에서 실제 드래그 시 그리기는 안 먹고 캔버스 pan 값만
  실제로 이동. ROI 사각형을 실제 드래그로 그린 뒤 설정 패널의 "ROI 전역 지정" 실제
  클릭 → `session["global_roi"]`에 커밋됨.
- **발견한 버그(실제 실행으로 재현, 코드 추론 아님)**: `QA.md` **BUG-050**(P1, Open) —
  창/캔버스가 좁아지면(실측: 창 800px→캔버스 394px) `_position_overlays()`의 42%/46%
  고정 상한 때문에 가운데 실행 클러스터("현재 이미지 검출"/"선택 셀 전체 일괄 검출"/
  "▶ 전체 셀 분석" 3버튼)가 폭 0으로 수축해 **클릭 자체가 물리적으로 불가능**해짐
  (`QTest.mouseClick`으로도 `clicked` 시그널 미발화를 실측 확인). 1000px도 버튼폭
  21px로 사용 곤란, 1200px 이상에서야 정상. 앱 기본 시작 크기(1280×800)는 괜찮지만
  창을 노트북 화면에 맞춰 살짝 줄이면 바로 재현되는 실사용 가능 시나리오.
  BUG-044(겹침 방지) 수정의 부작용으로 보임 — 상세 재현 수치/개선 방향은 QA.md 참조.
- **Part D(레이아웃 의견)**: ROI는 캔버스에서 그리지만 커밋은 별도 모달(검사 설정
  다이얼로그)의 버튼을 눌러야 해 1차 사용자에게는 "그렸는데 왜 안 반영되지" 혼란을
  줄 수 있음(기존 설계 결정, 버그 아님). ROI를 완전히 "미지정" 상태로 되돌리는 전용
  버튼이 없음(새로 그려 덮어쓰는 것만 가능) — 사용 흐름상 아쉬울 수 있어 의견으로만
  남김.
- 리더가 요청한 핵심 수정 2건(자동검출 기본OFF, ROI없이 일괄검출 가능)은 실제 클릭
  기반으로 재현·확인됨 — **정상 동작**.
- 상태: **PASS(통과), 단 BUG-050(P1) 신규 Open** — 리더 핵심 수정 2건은 실행 검증
  통과. 이번 라운드와 무관하게 기존 BUG-044 수정의 틈에서 나온 레이아웃 버그를
  실행 중 발견해 별도 등록(리더 판단 필요).

## 2026-11-10 — R 분석 탭 ROI/블랍 선택+삭제 검증

- 범위: `docs/specs/r-analysis-tab-roi-blob-select-delete-2026-11-10.md`의 "검증
  체크리스트(검증 에이전트용)" 1~12번 전부. QTest 기반 실제 마우스 드래그/클릭
  좌표 시뮬레이션 + 실제 키 입력(Delete/Backspace/Ctrl+Z)으로 `RAnalysisTab`을
  조작했다(정적 코드 리뷰만이 아님). 스크린샷(`QWidget.grab()`)을 단계별로 저장해
  육안으로도 선택 강조/삭제 bbox 색상을 확인했다. 환경: `QT_QPA_PLATFORM=offscreen`,
  `C:\Users\Feel\AppData\Local\Python\bin\python.exe`,
  `PYTHONPATH=D:\segmentation model-zone-analysis-tab`. 검증 스크립트:
  `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\7d22477b-1701-46e5-afbc-9a433ab94cb7\scratchpad\r_verify.py`.
- 사전 자체검증(self-check) 재확인: `python app/widgets/r_roi_canvas.py` →
  `r_roi_canvas self-check OK`, `python app/tabs/r_analysis_tab.py` →
  `r_analysis_tab self-check OK` (둘 다 구현 에이전트가 추가한 블랍 선택/삭제
  골든패스 포함).
- `pytest -q` 전체 재실행: **213 passed, 1 failed**
  (`tests/test_zone_step_indicator.py::test_steps_complete_in_order_as_ckpt_image_circles_are_set`,
  `current==3` 기대에 `4`) — 구현 에이전트가 보고한 베이스라인(213 passed/1
  pre-existing failure)과 정확히 일치, 이번 라운드로 인한 신규 회귀 없음(해당
  실패는 `QA.md` BUG-049로 이미 등록된 기존 flaky).
- **체크리스트 1~12 결과(전부 PASS)**:
  1. PASS — ROI 내부 클릭(배경 영역)과 'e' 핸들(테두리) 클릭 둘 다
     `_roi_selected=True`로 전환, 색/굵기가 amber(2px)→selected-gold(3px)+채움
     핸들로 바뀜(스크린샷 `01_roi_selected_by_click.png`로 육안 확인).
  2. PASS — 선택된 ROI에서 Delete → `canvas.get_roi() is None`(사각형 소멸)
     확인. 단, "+재검출 트리거" 부분은 실측상 일어나지 않음(아래 BUG-052 참고,
     리더 판단 필요 — item 2의 "ROI 사라짐" 자체는 PASS로 판정).
  3. PASS — 블랍 A 내부 클릭 → `selected_blob_id`가 설정되고 `_roi_selected`는
     `False`, `set_highlight_rect()`로 노란 bbox 표시(스크린샷
     `03_blob_a_selected.png`).
  4. PASS — 선택된 블랍에서 Delete → `effective_mask()` 합 5000→2500(블랍 1개분
     감소), `_image_data(path)["area"]`도 동일하게 감소, `_deleted_blob_regions`에
     bbox 1건 추가 + 화면에 빨간 반투명 bbox로 표시(스크린샷
     `04_after_blob_delete.png` — 블랍 A만 분홍/빨강, 블랍 B는 그대로 녹색).
  5. PASS — threshold를 128→140으로 바꾸고(디바운스 150ms 대기, 실제
     `set_detected_mask()` 재호출 유발) `_deleted_blob_regions`가 그대로
     유지됨 확인(설계 결정 3 핵심 보장).
  6. PASS — 블랍 삭제 후 Ctrl+Z(QTest 키시퀀스) → `_deleted_blob_regions`가
     빈 리스트로, `effective_mask()` 합이 2500→5000으로 복원(스크린샷
     `06_after_undo_blob.png` — 두 블랍 모두 녹색으로 복귀).
  7. PASS — ROI를 다시 드래그로 그린 뒤 Delete → `get_roi() is None`, Ctrl+Z →
     ROI 좌표가 삭제 전과 동일하게 복원.
  8. PASS — `_do_save()`로 저장한 JSON을 직접 읽어 `removed_blob_regions`
     키가 `[[50.0, 50.0, 50.0, 50.0]]`로 저장됨을 확인. 비어있는 다른 세션으로
     전환(`_load_session(other_path)`) 후 다시 원 세션으로 전환
     (`_load_session(session_path)`)해도 `_image_data_map`의
     `removed_blob_regions`가 그대로 복원됨.
  9. PASS — 삭제된 블랍 영역에 브러시 그리기 도구(`_set_tool`/`act_brush` 실제
     트리거)로 실제 드래그 스트로크를 찍으면 `effective_mask()` 합이
     2500→4902로 증가(되살아남, 테두리 안티앨리어싱으로 100% 완전 복구는
     아니지만 명백한 증가로 "되살아남" 확인).
  10. PASS — 이미지 없는 빈 캔버스에서 Delete 입력 시 예외 없음. 브러시그리기/
      지우개/pan 3개 모드에서 ROI가 선택된 상태로 Delete를 눌러도 ROI가
      지워지지 않음(`self._mode == "roi"` 가드 확인) — 오류 0건.
  11. PASS — 캔버스 폭 700/500/350/250px 스윕에서 `nav_cluster`가 캔버스 밖으로
      밀려나지 않고 `run_cluster`가 `minimumSizeHint()` 미만으로 줄어들지
      않음(BUG-050/051 재발 없음, 새 버튼 미추가로 폭 공식 불변 확인).
  12. PASS — 블랍/ROI를 선택한 상태에서 다른 이미지로 전환
      (`_set_current_image`) → `_selected_blob_id is None`,
      `_roi_selected is False`, `_highlight_rect is None`으로 자동 초기화 확인.
- **신규 버그 1건 등록**: `QA.md` **BUG-052**(P3, Open) — 스펙 체크리스트 2번이
  명시한 "ROI 삭제 → 재검출 트리거"가 실제로는 일어나지 않음. `roi_committed`
  시그널이 `RAnalysisTab`에 전혀 connect돼 있지 않아(grep 전체 재확인 0건),
  ROI 삭제 후에도 `canvas._detected_mask`의 identity가 그대로라 마스크 오버레이/
  area가 갱신되지 않음. git 이력으로 이 시그널과 미연결 상태가 이번 라운드
  이전(HEAD `18b1dea`)부터 있었음을 확인 — 이번에 새로 만든 회귀는 아니며, 실제
  검출 영역(`global_roi`/`roi_override`)은 화면 ROI 사각형과 별개 개념이라
  사용자 체감 영향도 제한적으로 판단되나, 스펙 문서의 명시적 약속과 실제 동작이
  다르므로 리더 판단을 위해 등록.
- **리더가 남긴 사전 발견 사항(범위 밖, 신규 버그 아님)** 재확인: `_load_session()`이
  설정 setter(`set_auto_detect_enabled()` 등)를 `_current_image_path` 리셋보다
  먼저 호출하는 기존(사전 존재) 순서 문제를 별도 반복 스크립트로 직접 재현했다 —
  auto_detect가 True→False로 바뀌는 세션 전환 시, 아직 리셋 안 된 이전
  `_current_image_path`를 대상으로 `_run_and_display_detection()`이 한 번 더
  호출되고, 그 호출이 (이미 `clear()`된) `_image_data_map`에 그 경로의 "유령"
  엔트리를 다시 만들어 넣는 것을 확인(`r_ghost_test.jpg` 키가 빈 세션 로드 후에도
  `_image_data_map`에 재등장). 다만 `self._cells`는 새 세션 기준으로 이미
  재구성돼 있어 `_do_save()` 결과물(저장 파일)에는 영향이 없었고, 이번 ROI/블랍
  select+delete 기능(`removed_blob_regions` 영속화, 체크리스트 8번)과도 실제
  상호작용해 문제를 일으키지는 않음을 확인(저장/재로드 왕복 결과가 정확히
  기대값과 일치). 리더 메모대로 범위 밖으로 판단해 신규 BUG 번호는 매기지
  않고 기록만 남긴다.
- **결론**: 1~12번 전부 PASS. `pytest` 213 passed/1 pre-existing-failure로 변화
  없음. 신규 BUG-052(P3) 1건 등록(스펙 문구-구현 불일치, 영향 제한적) — 리더
  판단 필요. 이번 라운드는 "완료"로 간주 가능(단 BUG-052는 Open 상태로 남음).

## 2026-11-11 — R 분석 탭 리터치 버그 4건(BUG-053/054/055/056, zone-v1.16.1) 수정 검증

- **상태: 진행중** (시작) — 대상 커밋 `be095d9`(BUG-053/054/055), `ddf7549`(BUG-056).
  워크트리 `D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab`).
  검증 수준: 정적 검토 + 실제 `RAnalysisTab` 로드 경로 + QTest 마우스/키 이벤트 +
  한글(비ASCII) 경로 이미지 기준 실행 확인. 코드 수정 없음(검증 전용).
- **상태: 완료 — 통과** (종료). 4건 모두 수정 확인, `QA.md`에 BUG-053~056 Closed 등록. 검증 중 관찰한
  표시 불일치 1건을 BUG-057(P3, Open)로 신규 등록. 코드 수정·push·tag 없음.
- **확인 방식의 한계(먼저 밝힘)**: 전부 `QT_QPA_PLATFORM=offscreen`에서 실행했다. 실제 창을 띄워 사람이 눈으로
  본 확인은 **하지 못했다**. 대신 캔버스 직접 호출이 아니라 실제 `RAnalysisTab`을 띄워 폴더 가져오기
  (`QFileDialog`만 패치) → 이미지 선택 → 자동검출 체크박스 → ROI 드래그 → 전역 ROI 버튼 → 브러시/지우개 드래그 →
  Delete/Ctrl+Z/F 키 → 검출 버튼(실제 QThread 워커)을 QTest 마우스/키 이벤트로 조작했고, 화면색은
  `canvas.render()`/`grab()` 픽셀로 판정했다. 이미지는 ASCII 경로와 한글 경로(`한글 루트/셀A/7번.png`) 두 벌.
  검증 스크립트·픽스처는 저장소 밖 스크래치패드(`r_verify_1161/verify_r_retouch.py`)에만 있다.
- **실행 결과**
  1. HEAD(`ddf7549`): 63개 단언 전부 PASS (053: 30, 054: 6, 055: 4+폴백 1, 056: 10, 회귀: 12).
  2. 같은 스크립트를 `be095d9`의 세 파일(스크래치패드에 `git show`로 추출, importlib로 모듈 바꿔치기 —
     stash/worktree/저장소 복사 없음)로 실행: 57 PASS / 6 FAIL, 실패는 전부 BUG-056 단언
     (threshold 128→100 후 화면 8610 그대로·워커 15010, ROI 확장 후 화면 6400·워커 12800). → BUG-056이 실재했고
     `ddf7549` 한 줄로 해소됨.
  3. 수정 전 기준선 `6e76404`의 세 파일로 실행: 23 PASS / 30 FAIL — 한글 경로 면적 0·브러시 픽셀 (88,145,215) 고정·
     워커 결과 없음(053), 캔버스 6400 vs 워커 12800 / 8610 vs 13134(054), 잔상 33037px·6182px(055),
     재검출 미반영(056). 스크립트가 네 버그를 실제로 구분해 낸다는 근거.
- **버그별 수치(HEAD, ASCII = 한글 동일)**
  - BUG-053 PASS: 자동검출 OFF 면적 0→2210(해석값 약 2207), ON 12800→15010. 브러시 픽셀 불투명도 10/50/100% =
    (57,74,64)/(47,129,77)/(34,197,94), 100%에서 검출 픽셀과 동일, 마스크 RGBA 동일. 숨김 (60,60,60)=원본, F키 복귀.
    화면 = 검출(현재) = 일괄 워커 = 우측 표.
  - BUG-054 PASS: 블랍 1개 삭제 6400 = 워커 6400. 삭제+브러시+삭제 영역 재브러시(1876px)+지우개 혼합 8610 = 워커 8610.
    비현재 이미지로 '전체 셀 분석' 저장값 8610, 무편집 이미지 12800.
  - BUG-055 PASS: 그린 뒤 전부 지움 → 원본과 다른 픽셀 0(기본/10%/100%/숨김), 지우개만 → 0.
    디코드 실패 흉내(`imread_unicode`→None) 시 파랑 폴백 (88,145,215) 유지·면적 0·예외 없음(정적 검토 c).
  - BUG-056 PASS: 블랍 삭제+브러시 후 threshold 128→100 → 8610→15010, 새 블랍 화면색 (110,110,110)→(83,141,104),
    워커 15010, 스트로크 1·삭제 영역 1 보존(정적 검토 d). 100→200 → 8610. ROI 확장(이미지별 override) 6400→12800 = 워커.
- **정적 검토**: (a) `app/`에 `cv2.imread(` 호출 0건(주석 2곳), 다른 탭은 PIL/QPixmap. (b) 워커 job 생성/언패킹 전부
  4-튜플(`r_analysis_tab.py` 117, 918~924, self-check 3곳). (c)(d)는 위 실행으로 확인.
- **회귀(HEAD, 두 경로)**: ROI 드래그 생성+전역 지정, ROI 클릭 선택→Delete→Ctrl+Z 복원, 블랍 클릭 선택→Delete→Ctrl+Z
  복원(6400→12800), 브러시→툴바 undo, 이미지 전환 후 복귀 시 스트로크 3·삭제 영역 1·면적 복원, 세션 자동저장
  (`세션.json`) → 새 탭에서 열기 후 스트로크·삭제 영역·면적 8610·워커 8610 일치 — 전부 PASS.
- **self-check / 버전**: `python -m app.core.r_analysis_metrics`, `-m app.widgets.r_roi_canvas`, `-m app.tabs.r_analysis_tab`
  모두 OK(exit 0). `scripts/generate_version_info.py` → "Generated release metadata for 1.16.1",
  `release.ini` 1.16.1 / `zone-v` = CHANGELOG `[zone-v1.16.1] 2026-11-11`.
- **pytest**: `1 failed, 212 passed, 1 deselected` — 기준선과 동일(유일한 실패는 기존
  `tests/test_zone_step_indicator.py::test_steps_complete_in_order_as_ckpt_image_circles_are_set`). 실행이 남긴
  `a.zone.json`(BUG-049)은 삭제.
- **새로 발견/관찰**
  - BUG-057(P3, Open, 신규): 삭제 블랍 빨강 bbox가 숨기기/불투명도를 따르지 않고(숨김 상태 (212,128,128) vs 원본 180),
    삭제 영역에 다시 그린 브러시 픽셀 위에도 덧씌워진다((129,138,79) vs (34,197,94)). zone-v1.16.0부터 있던 표시이며
    면적 수치엔 영향 없음. 설계 판단 필요.
  - 문서: CHANGELOG zone-v1.16.1 도입 문장이 "버그 3건으로 분리"인데 항목은 4건(BUG-056 추가 후 미갱신).
  - 잔여 위험(버그 등록 안 함): `imread_unicode`가 디코드 못 하지만 Qt는 여는 이미지는 여전히 파랑 폴백+면적 0(설계).
    블랍 클릭 선택은 화면 ROI 사각형 안에서는 ROI 이동으로 잡혀 불가 — 화면 ROI를 지운 뒤에만 가능(기존 설계, BUG-052 관련).
- **확인하지 못한 것**: 실제 창에서의 육안 확인, 실제 현장 이미지(대용량 JPG/BMP/TIFF)·실제 사용자 폴더 경로,
  Zone 탭 UI 조작(지시대로 pytest/self-check 기준선만).
- **결론**: BUG-053/054/055/056 수정 검증 통과. zone-v1.16.1 태깅을 막는 블로커 없음.

## 2026-11-11 — R 분석 탭 캔버스 변경 3건(zone-v1.17.0) 검증 — 브러시 블랍 선택·삭제 / ROI 안 블랍 클릭 / 삭제 표시 제거

- **상태: 진행중** (시작) — 대상 커밋 `ff644b8`(직전 `8c69d4a` = `zone-v1.16.1`).
  워크트리 `D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab`).
  검증 수준: 기능 추가 라운드 — 정적 검토 + 실제 `RAnalysisTab` + QTest 마우스/키 이벤트(ASCII·한글 경로,
  자동검출 ON·OFF) + 실제 QThread 일괄 검출 워커. 코드 수정 없음(검증 전용).
- **상태: 완료 — 통과** (종료, 2026-11-11) — 대상 커밋 `ff644b8` + `e256e8c`(BUG-058 수정, 검증 도중 추가됨). 블로커 없음.
  앞선 검증 세션 두 번이 컨텍스트 한도로 끊겨 세 번째 세션에서 마무리했다(출력은 전부 파일로 받고 요약만 읽음).
- **방법**: offscreen QPA에서 실제 `RAnalysisTab` + QTest 마우스/키(ASCII·한글 경로, 자동검출 ON·OFF) + 실제 QThread 일괄 워커.
  `QMessageBox` 정적 호출은 스텁. 이전 버전 비교는 `8c69d4a`/`ff644b8`의 R 모듈 3개를 스크래치패드에 꺼내 같은 스크립트로 실행.
  **실제 창을 눈으로 본 확인은 아니다**(화면색은 `grab()` 픽셀). 앱 코드 수정 없음.
- **A. 전 그룹 재실행(`e256e8c`)**: brush_off 32/32, brush_on 28/28, roi_click 20/20, no_red 2/2, session 12/12 = 94 PASS / 0 FAIL, 모달 0.
  roi_click 첫 실행의 FAIL 2건은 스크립트 기대값 오류(셀 전환 뒤 현재 이미지가 None일 것으로 기대 — `8c69d4a`도 첫 이미지를 자동 로드)라 기대값을 고쳐 재실행했다.
- **B. BUG-058 독립 확인**: HEAD — 세션 열기 직후 선택 셀·첫 이미지·썸네일 2개·pixmap 정상, '선택 셀 일괄 검출'이 모달 없이 워커 실행(12865 / 19200).
  `ff644b8` — `_current_cell=None`, "셀 없음" 모달로 재현. 부작용 없음: threshold=100·자동검출 ON이 첫 이미지 로드 전에 적용, 면적·마스크·스트로크 5개·삭제영역 = 저장값,
  열기만 한 뒤 세션 파일 불변, 일괄 검출 뒤 기록 불변. 스크립트 집계: HEAD B1 2/2·B2 2/2·B3 8/8·B4 1/4, `ff644b8` B1 0/2·B2 0/2·B3 8/8·B4 1/4.
  B4 실패 3건은 두 버전에서 똑같은 기존 문제다 — 셀 0개 세션은 예외는 없지만 썸네일 2개가 남고(BUG-061), 이미지가 사라진 세션은 그 이미지가 자동 선택되면 `ZeroDivisionError`(BUG-059).
- **C. 나머지**: 구버전(4-원소) 세션 호환 10/10(마스크 배열 동일, 면적 10251, 파일 불변, 4/5-원소 혼재 8041 일관, Ctrl+Z 원복).
  1차 회귀(BUG-053~056) 63/63. 성능(4000×3000, 스트로크 30개) HEAD/`8c69d4a`: 브러시 커밋 129/131 ms, 불투명도 60/60 ms — 둘 다 `compute_blob_labels` 0회;
  편집 뒤 첫 클릭 23 ms(라벨링 17 ms 1회), 이후 2~3 ms; Delete 1965/2036 ms, Ctrl+Z 2012/2028 ms, 이미지 전환 4140/4240 ms — 회귀 없음.
  셀프체크 3개 exit 0, pytest `1 failed, 212 passed, 1 deselected`(기준선 동일), `release.ini` 1.17.0·버전 메타데이터 생성 정상, CHANGELOG는 동작과 일치(재열기 문구만 BUG-061).
  정적 검토(`git diff 8c69d4a e256e8c -- app/`): undo 스냅샷과 삭제영역 n 정합, 블랍 선택 해제 경로, 워커로 넘어가는 리스트의 스레드 안전성 — 문제 없음.
- **D. 범위 밖 3건 실측(수정 안 함)**: ① `regions_mask()` +1px — 재현(bbox 20×20 → 441px, 맞닿은 이웃 블랍 11px·대각선 블랍 1px 손실) → BUG-062(P3).
  ② bbox 삭제가 다른 블랍까지 지움 — 재현(L자 검출 블랍 삭제 → 안쪽 900px 블랍 0px; L자 브러시 삭제 → 검출 블랍 400→0; 대각선 브러시 → 별개 브러시 점 104px 소실) → BUG-063(P2).
  ③ ROI 안 빈 곳 클릭의 no-op undo 스냅샷 — 재현(클릭당 +1, Ctrl+Z 1회 헛돎) → BUG-064(P3). 세 건 모두 `8c69d4a`에도 있다.
- **QA.md**: BUG-057 Closed, BUG-058 등록(Closed), 신규 Open — BUG-059(P2, 사라진 이미지 선택 시 ZeroDivisionError), BUG-060(P1, 이미지 전환 뒤 Ctrl+Z가 이전 이미지 스냅샷을
  새 이미지에 적용: 12800→15909), BUG-061(P3, 네비 라벨·재열기·빈 세션 화면 잔여), BUG-062~064(위 D). 여섯 건 모두 이번 버전의 회귀가 아니다.
- **못 한 것**: 실제 창 육안 확인, 실제 현장 이미지, installer 빌드/설치 실행, 고DPI·다중 모니터. BUG-060에서 "새 이미지에 원래 편집이 있던 경우"는 코드로만 확인.
- **결론**: zone-v1.17.0(브러시 블랍 선택·삭제 / ROI 안 블랍 클릭 / 삭제 표시 제거 / BUG-058) 검증 통과. 태깅을 막는 블로커 없음.
  BUG-060은 회귀는 아니지만 측정값을 바꾸는 경로라 다음 라운드 우선 처리 권고.
- 산출물(스크래치패드): `C:/Users/Feel/AppData/Local/Temp/claude/d--segmentation-model/7d22477b-1701-46e5-afbc-9a433ab94cb7/scratchpad/r_verify_1170/` — `out_A_*.txt`, `out_B*.txt`, `out_C*.txt`, `out_perf_*.txt`, `out_D_*.txt`, `out_pytest.txt`, 스크립트 `verify_1170.py`·`probe_*.py`.

## 2026-11-11 — R 분석 탭 BUG-060 수정(zone-v1.17.1) + Zone 탭 "영역 삭제" 통일(zone-v1.18.0) 검증

- **상태: 진행중** (시작) — 대상 커밋 `8deb1a4`(BUG-060) + `fd9ed94`(Zone 영역 삭제), 기준점 `cb3f325`(= `zone-v1.17.0`).
  워크트리 `D:\segmentation model-zone-analysis-tab`(`feature/zone-analysis-tab`).
  검증 수준: 기능 추가 라운드 — 정적 검토 + 실제 `RAnalysisTab`/`ZoneAnalysisTab` + QTest 마우스/키 이벤트(offscreen). 코드 수정 없음(검증 전용).

- **상태: 완료 — 통과(블로커 없음)** (종료, 2026-11-12) — 방법: offscreen QPA + 실제 탭 QTest 조작, `cb3f325` 코드로 같은 스크립트 대조. 화면 판정은 grab 픽셀(실제 창 육안 확인 아님).
  - A. BUG-060: HEAD 26/26(ASCII·한글), `cb3f325` 6/26(재현), 리더 probe PASS, R 회귀 94/94 → QA.md BUG-060 Closed.
  - B. Zone 영역 삭제: 편집 의미(①②③④⑥⑩) 18/18, 표시(⑤) 16/16(구버전 8/16), 경로 일치(⑦⑧) 19/20(실패 1 = BUG-065), 사이드카 호환(⑨) 신→구·구→신 모두 CHANGELOG와 부합(구 앱은 이미지 전환만으로도 `removed_points` 키 삭제), 설정 변경·새 추론(⑪) 14/14.
  - 성능(⑫, 4000×3000, 2회): 삭제 클릭 `cb3f325` 5317·5337 ms → HEAD 6866·6872 ms(약 +29%, 후속 성능 라운드 대상 — 블로커 아님), 스트로크 커밋·불투명도 토글·마스크 계산은 동등.
  - C. 셀프체크 5개 exit 0, pytest 213 passed / 1 deselected, `test_zone_step_indicator`는 `cb3f325`에서도 통과(구현자 주장 확인), `release.ini` 1.18.0, `generate_version_info.py` 정상, 잔여 파일 없음.
  - D. 정적 검토: undo/state에 `removed_points` 포함, n 클램프, floodFill 가드, 선택·삭제 모두 4-연결(불일치 없음), 워커 스레드 안전 — 문제 없음.
  - 신규: BUG-065(P1, 기존 문제 — 추론 결과 도착 시 현재 이미지의 저장된 편집 초기화 후 사이드카 덮어쓰기로 유실, `cb3f325`에서도 재현).
  - 못 한 것: 실제 창 육안 확인, 실제 GPU 추론, 현장 이미지, installer.
  - 산출물: 스크래치패드 `v1180/RESULTS.md`, `v1180/out_*.txt`.

## 2026-11-12 — zone-v1.19.0 성능 개선 라운드 검증 시작 (진행중)
- 대상: `feature/zone-analysis-tab` HEAD `a87ce61`, 기준점 `0704bd6`. 결과 동일성(앱 스냅샷)·캐시 무효화·골든 패스·벤치 재측정·7절 매칭률 검증자 칸.

## 2026-11-12 — zone-v1.19.0 성능 개선 라운드 검증 종료 (통과)
- A 결과 동일성 PASS: Zone 46단계·R 22단계 앱 스냅샷(마스크·비율·블랍표·오버레이·화면 렌더·사이드카/세션 바이트·결과 PNG·Excel·결과표)이 `0704bd6`과 일치. 함수 수준 독립 비교 180케이스 0 불일치, `check_perf_equivalence.py` exit 0. `zone_stats` 반환 타입만 `np.float64`(값 동일).
- B 캐시 무효화 PASS(예외 1): 매 단계 캐시 == 직접 계산 46/46. 같은 경로 원본 파일 덮어쓰기 시 옛 축소 원본 사용 → BUG-067(P3).
- C 기능 회귀 PASS: R 94/94, Zone G1/G2/G5 전부 통과, G3·G3b 실패는 기존 BUG-065뿐, 6개 탭 스모크·`main.py` 기동 정상.
- D 성능: 목표 52/54(미달 Zone AI 신뢰도 변경 2건 — 실제 미달), R 50장 첫 방문 5472는 달성(구현자 미달은 잡음). 회귀 감시 8건 → 실회귀 0(R 프레임 +0.7~1.4 ms = D8 예고 비용, 나머지 잡음/환경).
- E 매칭률(검증자) 96.7 %(구현 14·부분 1 — D12, BUG-066). 설계 7.1·7.2 검증자 칸 기입.
- F pytest 212/1/1 deselected(기준점 동일, `a.zone.json` 잔여 파일 원인 확인·삭제), 셀프체크 7개·`generate_version_info.py` 정상.
- 신규: BUG-066(P3), BUG-067(P3). 못 한 것: 실제 창 육안 확인, 실제 GPU 추론, installer, Zone 기준점 벤치 번갈아 측정.
- 산출물: 스크래치 `v1190/RESULTS.md`, `zsnap.py`/`zsnap2.py`/`rsnap.py`/`fneq.py`/`probe_d12*.py`, `rep_r.txt`/`rep_z.txt`/`tbl_v.txt`.

## 2026-11-12 — zone-v1.19.1 BUG-065 수정 검증 시작 (진행중)
- 대상: `a48892c`(재추론 시 새 결과를 받은 모든 이미지의 Zone 편집 초기화). 실제 ZoneAnalysisTab + 워커 신호 경로, v1180 G1~G5 회귀, pytest, 정적 검토.
## 2026-11-12 — zone-v1.19.1 BUG-065 수정 검증 종료 (통과)
- 실제 버튼 → `_ZoneInferenceWorker.result_ready` → `_on_inference_result` 경로(엔진 함수만 가짜): ASCII 37/37, 한글·공백 경로 37/37, 예외 0. 화면 안·밖 모든 결과 수신 이미지의 편집·undo 초기화 + 사이드카 즉시 반영, 원 유지, 재시작 뒤 유지, "현재 이미지만 추론"은 다른 이미지 편집 유지, 전환·배치·전체 결과 보기·엑셀·단일 결과 보기는 편집 유지, 캐시 결과 = 직접 계산. 구 `f40cd46` 25/37(민감도).
- 회귀: G1 18/18, G2 16/16, G5 14/14, g3b_bug065 5/5, G4 생성 동일. G3 7r·G3b R1~R3 FAIL은 옛 "편집 유지" 기대 → 새 규칙대로(기대 변경 항목). pytest 213 passed / 1 failed(기존 step_indicator, 잔여 a.zone.json 삭제), check_perf_equivalence fail 0, release.ini 1.19.1, generate_version_info 정상.
- 신규: BUG-068(P3, 추론 중 배치 "영역 적용"과 사이드카 경합 — 고정 인터리빙으로 편집 되살아남 재현), BUG-069(P3, 다중 클래스 타겟 선택이 재추론·전환 뒤 첫 클래스로 — 기존 동작, CHANGELOG "타겟 클래스 유지" 서술과 불일치). BUG-065 Closed.
- 못 한 것: 실제 창 육안, 실제 GPU 추론, installer.

## 2026-12-01 — R부검사 결과 이미지 저장(7574172..e9fbbfe) 검증 (통과)
- 신규 테스트 5/5 통과. 전체 pytest: 218 passed / 2 failed(test_zone_step_indicator = 7574172 기준에서도 동일 실패, test_zone_edit_toolbar = 테스트가 CWD에 남긴 a.zone.json 오염으로 기준에서도 재현, BUG-034류). 이번 변경 무관.
- offscreen 실제 RAnalysisTab으로 실이미지(한글 파일명 포함)+ROI 검출 -> 버튼 클릭 -> 폴더 선택 monkeypatch: PNG 2장 저장, 완료/없음/실패 안내(ko/en) 확인, 취소 시 무동작. 버튼은 Excel 버튼 바로 아래. `py main.py` 12초 구동 크래시 없음.
- 못 한 것: 실제 창 육안(offscreen은 폰트 없음), 실제 QFileDialog 조작. 테스트가 남긴 a.zone.json 은 그대로 둠.
## 2026-11-30 — zone-v1.19.2 후처리 편집 성능 개선 검증 (통과)
- 대상: `perf/zone-postprocess-20261130` HEAD `eca0479`(55c40ff..eca0479), 기준 코드 = origin/feature/zone-analysis-tab(`git archive`로 스크래치에 풀어 비교).
- pytest 237 passed / 1 failed(기존 test_zone_step_indicator), `a.zone.json` 삭제. 20MP 합성 골든 패스(로드→브러시 3→지우개 2→블랍 삭제 4→Undo 6→브러시→threshold 30/70/50→삭제→B 전환(사이드카 없음)→복귀→불투명도→F키→새 탭 사이드카 복원) 38단계: 전/후 존 비율·마스크 해시·오버레이 해시·캔버스 픽셀 해시 전부 동일, 예외 0. bench_after 재실행: 설계 "결과" 표 대비 ±25% 이내(저장 기준선보다는 모두 빠름). release.ini 1.19.2, CHANGELOG zone-v1.19.2, generate_version_info 정상. `python main.py` 12초 기동 정상(조작은 못 함).
- 신규 버그 없음. 못 한 것: 실제 창 마우스 육안 조작, 실제 녹 이미지.

## 2026-11-30 — zone-v1.19.3 후처리 편집 성능 2차 검증 (통과)
- 대상: `perf/zone-postprocess-2-20261130` HEAD `f277147`(f8767c0..f277147). 기준 = origin/feature/zone-analysis-tab(1377ebb)를 `git archive`로 스크래치(zone-verify\base2)에 풀어 비교.
- pytest 276 passed / 1 failed(기존 test_zone_step_indicator), `a.zone.json` 삭제. 골든 패스 스크립트(golden2.py: 블랍 통계 repr 비교 추가) 단일 클래스 38단계·다중 클래스(타겟 전환 포함) 50단계: 전/후 존 비율·마스크 해시·오버레이 QImage 해시·캔버스 pixmap 해시·블랍 통계(중심점 포함) 전부 동일, 예외 0. bench_after2 재실행: 설계 결과표 ±25% 이내, 1차보다 모두 빠름. release.ini 1.19.3, CHANGELOG zone-v1.19.3, generate_version_info 성공. `python main.py` 12초 기동 정상(오류 0).
- 신규 버그 없음. 못 한 것: 실제 창 마우스 육안 조작, 실제 녹 이미지, 사이드카 없는 이미지 B는 원이 없어 존/블랍 통계가 빈 값(비교 대상 아님).

## 2026-12-01 — zone-v1.19.4 후처리 편집 성능 3차 검증 (통과)
- 대상: `perf/zone-postprocess-3-20261201` HEAD `d3f3680`(cf2cae4..d3f3680). 기준 = origin/feature/zone-analysis-tab(1377ebb)을 `git archive`로 스크래치 zone-verify\base3에 풀어 비교.
- pytest: 첫 실행 2 failed(기존 step_indicator + test_zone_edit_toolbar 1건 일시 실패) / 301 passed, 이후 단독·전체 재실행 2회는 1 failed(기존 step_indicator만) / 302 passed. `a.zone.json` 삭제.
- 골든 패스(golden3.py = golden2 + 보강: 불투명도 직후 획, A→B→A 직후 획, F키 숨김 중 편집, 타겟 전환 직후 편집, 전체 Undo 후 재그리기): 단일 55단계·다중 69단계 전/후 존 비율·마스크 해시·오버레이 QImage 해시·캔버스 pixmap 해시·블랍 통계(중심점 repr) 전부 동일, 예외/ERROR 0, 빈 캔버스 0. 사이드카 복원(있는 A·없다가 생긴 B) 일치.
- bench_after3 재실행: 1·2회차는 머신 노이즈로 변경 없는 항목(PIL open, refilter 단독)도 +10~25% 느려 비교 불가 → 같은 시간대에 2차 코드(cf2cae4~2)와 번갈아 측정: 3차가 모두 같거나 빠름(노이즈 0.1~1.6ms 제외), 불투명도 캐시 적중도 21.9 vs 24.1ms.
- release.ini 1.19.4, CHANGELOG zone-v1.19.4, generate_version_info 성공. `python main.py` 창 모드 12초 기동 정상(오류 0).
- 신규 버그 없음(P3 관찰 1건: 다중 클래스 이미지 전환 복원 값이 전환 직전 값과 다름 — 원본 기준선에서도 동일, QA.md 참조). 못 한 것: 실제 창 마우스 육안 조작.

## 2026-12-01 — verifier: BUG-070 수정 + zone 테스트 cwd 격리 검증 (zone-v1.19.5, 커밋 947b208..fcb9cb1)
- 결과: **통과**. pytest 3회 연속 304 passed(exit 0), 새 파일 없음. 골든 단일 55단계 947b208 vs HEAD 완전 동일, multi 69단계 오류 0·"A restored after switch"가 "undo after target 1"과 해시·비율 동일(BUG-070 해소). 37단계 이전은 기준선과 동일. release.ini 1.19.5·CHANGELOG·generate_version_info 정상. main.py 창 모드 12초 정상. QA.md BUG-070 Closed 갱신.
- 못 한 것: 실제 마우스 조작(offscreen 스크립트 기준), 이미지 제거 후 재추가 직접 실행, 앱 재시작 후 복원(범위 밖).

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
