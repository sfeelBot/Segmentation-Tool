# 구현 (Implementation) 로그

## 2026-08-28 — installer 시작 splash

- `main.py`에서 QApplication과 프로그램 방식 splash를 먼저 띄운 뒤 무거운 라이브러리를 로드.
- 단계별 메시지를 즉시 처리하고 프로젝트 선택/메인 창 준비 완료 시 splash 자동 종료.
- 새 이미지·의존성 없이 기존 PyQt6만 사용.
- 스모크에서 발견된 접근 불가 최근 프로젝트 경로는 `recent()`가 안전하게 건너뛰도록 보완.

## 2026-08-28 — GitHub #23 존 분석 UI 병목 후속 개선

- 상태: 완료.
- threshold `valueChanged`의 동기 전체 재계산을 150ms single-shot debounce로 통합했다.
- 원 드래그 중 목록 표시는 유지하고, 원본 해상도 존 계산은 `circles_committed`로 release 시 1회만 수행한다.
- 오버레이/원본 픽스맵 교체는 줌·팬을 보존하고, 20MP 미리보기의 불필요한 전체 RGB 복사(약 59.9MB)를 제거했다.
- 모델 선택 UI 분리는 구현하지 않고 zone 에디션 후속 과제로 문서화했다.

## 2026-08-28 — GitHub #23 존 분석 오버레이 밝기 후속 수정

- 상태: 완료.
- `inference_engine._colorize_and_blend()`에서 배경(클래스 0)은 원본 픽셀을 유지하고 전경에만 opacity를 적용하도록 수정.
- 공통 합성 함수를 사용하는 일반 추론, sliding-window 추론, 재필터링 경로에 함께 적용됨.

## 2026-08-28 — GitHub #23 존 분석

- 원본/오버레이 `F` 토글과 전체 이미지 QThread 추론, resize/sliding-window 선택 구현.

역할 설명은 [README.md](README.md) 참고. append-only — 최신 항목이 아래에 추가된다.

---

## 2026-09-01 — BUG-030 존 분석 배치 처리 하드크래시 수정 (존 분석 탭 에디션 브랜치)

- 상태: 구현 완료 — **검증 에이전트의 실행 확인 필요** (구현자 자체 실행 확인은 아래 참고,
  독립 재검증은 아직 이루어지지 않음).
- 대상 브랜치/경로: `feature/zone-analysis-tab`, 워크트리 `D:\segmentation model-zone-analysis-tab`.
- 배경: 리더가 3개 격리 실험으로 결정적으로 좁힌 근본원인(QA.md BUG-030, 이제 Closed) —
  "①번째 실 CUDA 추론과 다른 스레드에서 2번째 실 CUDA 추론을 수행한 뒤, 같은 스레드 안에서
  곧바로 cv2(`compute_blob_labels`=`cv2.connectedComponentsWithStats`)/numpy 무거운
  후처리를 이어서 실행하는 조합"이 `STATUS_STACK_BUFFER_OVERRUN`(`0xC0000409`) 하드크래시의
  유일한 트리거로 확정됨.
- 수정 내용(`app/tabs/zone_analysis_tab.py`):
  - `_ZoneBatchWorker`를 CUDA 추론 전용으로 축소 — 워커는 `engine.prepare_inference()`/
    `engine.run()`만 수행하고, 이미지별 raw `InferenceResult`를 새 시그널
    `image_inferred(path, result, done, total)`로 메인 스레드에 넘긴다. 구 `completed`
    시그널과 워커 안에서 하던 `compute_blob_labels`/`zones_from_circles`/
    `zone_blob_stats`/`apply_manual_strokes`/`zstate.save_state`/(per_image 모드의)
    `detect_circles` 호출을 전부 제거했다.
  - cv2/numpy 존·블랍 후처리는 `ZoneAnalysisTab._on_batch_image_inferred()`(메인 스레드
    슬롯, 신규)로 그대로 옮겨 `self._batch_rows`/`self._batch_blob_rows`에 누적한다.
    후처리에 필요한 컨텍스트(mode/circles_ref/ref_size/sensitivity/target_cid)는
    `_on_batch_process()`가 워커 생성 직전 `self._batch_*`에 저장해둔다.
  - 배치 완료 판정을 구 `completed` 시그널 대신 `QThread.finished`로 통합 —
    Qt의 크로스스레드 큐드 시그널은 emit 순서를 보존하므로 `finished`가 도착할
    때는 그 전에 posted된 모든 `image_inferred`가 메인 스레드에서 이미 처리된
    뒤임을 활용(`_on_batch_finished`가 진행 다이얼로그를 닫고 결과 다이얼로그를 연다).
  - 구현 중 발견한 부수 버그도 함께 수정: `QProgressDialog.setValue()`가 내부적으로
    `processEvents()`를 호출해 이미 큐잉된 `finished` 이벤트를 재진입(reentrant)
    처리할 수 있어, 마지막 이미지의 `_on_batch_progress()` 실행 도중
    `self._batch_progress`가 `None`으로 바뀌는 경합이 실측으로 확인됨(재현 스크립트로
    `AttributeError` 노출) — `_on_batch_progress()`가 함수 시작 시 `self._batch_progress`를
    로컬 변수(`dlg`)로 스냅샷해 이후 일관되게 사용하도록 수정.
- 테스트(`tests/test_zone_batch_worker.py`) 전면 재작성: (1) 워커는 추론만 하고 cv2/사이드카를
  절대 건드리지 않음을 확인하는 테스트, (2) 메인 스레드 후처리 함수가 3가지 모드(일괄 적용/
  기존 편집 보존/장별 검출)에서 정확히 동작함을 확인하는 테스트(기존 워커-레벨 테스트를
  메인 스레드 슬롯 직접 호출로 전환), (3) 인터럽션 요청 시 워커가 즉시 멈추는 계약 테스트(신규),
  (4) 실 `QThread.start()` + 실 버튼 클릭으로 진행률/에러 뱃지/결과 다이얼로그 오픈까지 확인하는
  골든패스 테스트(신규) — 총 7개 전부 통과.
- 검증(구현자 자체 실행 확인):
  - `pytest tests/test_zone_batch_worker.py tests/test_zone_github_13_14.py
    tests/test_zone_state_persistence.py tests/test_zone_edit_toolbar.py` 20/20 통과.
  - 사용자가 제공한 크래시 재현 스크립트(`repro_batch_real_platform.py`, 실 체크포인트
    `학습1_best.pt` + 실 이미지 2장, `QT_QPA_PLATFORM` 미지정 네이티브 Qt 플랫폼,
    PowerShell `$LASTEXITCODE`로 직접 확인 — git-bash `$?`는 이 크래시 코드를 부정확하게
    보고하므로 배제)를 수정 전/후 각각 실행 — 수정 전엔 재진입 경합으로 인한
    `AttributeError`가 노출됐고(오탐 없이 실측), 수정 후엔 `LASTEXITCODE=0`으로
    스크립트 마지막 줄("CLOSED OK")까지 정상 출력됨을 확인.
  - `python -m py_compile app/tabs/zone_analysis_tab.py tests/test_zone_batch_worker.py` 통과.
- QA.md: BUG-030을 Open Issues에서 제거하고 Closed Issues에 근본원인·수정 내용·검증 방법을
  기재해 이동.
- 커밋: `147ce67d938028f4e5917570bb5e123cea41edc3`
  (`fix: BUG-030 존 분석 배치 처리 하드크래시 — cv2 후처리를 메인 스레드로 이전`).
  **push는 하지 않음** — 리더 지시대로 검증 에이전트의 독립 재확인 이후 리더가 직접 push.
- 남은 작업(검증 에이전트에게 명시): (1) 이 워크트리에서 독립적으로 재현 스크립트를 재실행해
  크래시 소멸을 재확인, (2) 실제 UI로 배치 처리 골든패스(진행률 표시/취소 버튼/에러 처리 포함)를
  한 번 더 QTest로 확인, (3) BUG-029(Open, 원 id 충돌) 등 이번 작업과 무관한 기존 이슈는
  범위 밖임을 인지.

## 2026-09-22 — BUG-032(GitHub #35) 메모리 이슈 수정 — main 독립 적용

`feature/zone-analysis-tab` 브랜치에서 이미 수정·검증 완료한 동일 이슈(그쪽 BUG-033,
`docs/specs/github-35-memory-issue-2026-09-22.md`)를 main에도 적용해달라는 리더 지시.
`app/widgets/annotation_canvas.py`/`app/core/annotation_store.py`/`app/widgets/export_dialog.py`
3개 파일이 두 브랜치에서 완전히 동일함을 `diff`로 먼저 확인한 뒤, 정책(에디션 브랜치 →
main 역병합/cherry-pick 금지)에 따라 `D:\segmentation model`(main 워크트리)에서 **처음부터
다시 구현**하고 별도로 커밋했다(zone 브랜치 커밋 `775b083`과 코드 내용은 동일하나 커밋 자체는
독립).

### 원인
- `AnnotationCanvas._undo_stack`이 이미지별로 스코프되지 않고 앱 세션 내내 누적됨 — 여러
  이미지를 오가며 편집하면 서로 다른 이미지의 전체 해상도 brush_mask 스냅샷이 undo 스택
  하나에 계속 쌓여 메모리가 단조 증가. `undo()`가 다른 이미지의 스냅샷을 현재 이미지 파일에
  잘못 저장할 잠재적 데이터 손상 위험도 있었음.
- `annotation_store.load()`의 `brush_mask` 분기가 `rle_decode()` 실패(MemoryError)를 방어하지
  않아, 손상/과대 RLE 데이터 항목 하나 때문에 해당 이미지의 정상 항목까지 전부 로드 실패.

### 변경
- `app/widgets/annotation_canvas.py`
  - `__init__`에 `_prev_image_path: Path | None`, `_prev_undo_stack: list[list[AnnotationItem]]`
    필드 추가 — "현재 이미지 + 바로 직전 이미지" 1개까지만 undo 스택을 스코프.
  - `load_image(path)`에서 `self._image_path = path` 대입 직전에 스코핑 블록 삽입: 새로
    여는 이미지가 직전 슬롯과 일치하면 그 스택을 복원(A→B→A 왕복 정확 복원), 아니면 새
    스택으로 시작. 순서가 핵심 — 비교를 먼저 하고 그다음 직전 슬롯을 덮어쓴다(A→B→C→A는
    C 진입 시 직전 슬롯이 B로 덮여 A 이력 소실 — 사양, 버그 아님).
  - `clear()`에 `_prev_image_path = None`, `_prev_undo_stack = []` 추가.
  - 모듈 상수 `_MAX_UNDO_STEPS = 30`, `_MAX_UNDO_BYTES = 200 * 1024 * 1024`(200MB) 신설,
    모듈 헬퍼 `_annotations_mask_bytes()` 신설(brush_mask만 `.nbytes` 합산, polygon은 0).
  - `_push_undo()`의 기존 개수 캡(30)을 개수+바이트 이중 조건 `while` 루프로 교체,
    `len() > 1` 가드로 최소 1개(가장 최근 스냅샷)는 예산 초과 시에도 항상 보존. 기존
    `MemoryError` try/except(BUG-014 대응, 스냅샷 생성 자체 실패 시 이번 undo만 건너뜀)는
    그대로 유지.
- `app/core/annotation_store.py`
  - `get_logger`/모듈 로거 `log` 추가.
  - `load()`의 `rle_decode()` 호출을 `try/except MemoryError`로 감싸 실패한 항목만
    `continue`로 건너뛰고 경고 로그(annotation_id/image/크기) 남긴 뒤 나머지 항목은 정상
    로드 계속. `export_dialog.py`는 이 함수를 그대로 재사용하므로 코드 변경 없이 자동 보호.
- `release.ini` 버전은 건드리지 않음 — 기존 관례(BUG-029/030/031 등)상 installer 버전은
  배포 시점에 별도 chore 커밋으로 일괄 처리하므로 이번 라운드에서는 손대지 않았다.

### 검증 (구현자 자체 확인 — scratchpad, 프로젝트에 스크립트 미추가)
- `python -m py_compile app/widgets/annotation_canvas.py app/core/annotation_store.py` 통과.
- `diff`로 두 워크트리 파일 바이트 비교 — annotation_canvas.py는 완전 동일, annotation_store.py는
  줄바꿈(main=LF, zone=CRLF)만 다르고 정규화 후 내용 100% 동일함을 확인.
- scratchpad 스크립트로 로직 단위 검증 4종 모두 통과:
  1. A→B→A 왕복 시 A의 undo 스택 정확히 복원.
  2. A→B→C→A는 A 이력 소실(사양대로).
  3. `clear()` 후 직전 슬롯도 초기화됨.
  4. `_push_undo()` 개수 캡 30개로 정상 트리밍.
  5. 바이트 캡 — 30MB짜리 스냅샷 20개 push 시 200MB 예산 내로 트리밍(6개, 180MB 유지).
  6. 단일 스냅샷이 예산(250MB > 200MB)을 초과해도 최소 1개는 보존(`len()>1` 가드).
  7. `annotation_store.load()`에서 `rle_decode()`가 MemoryError를 던지면 해당 항목만
     건너뛰고 나머지(polygon) 항목은 정상 로드됨을 monkeypatch로 확인.
- 실제 GUI(`python main.py`) 골든 패스 구동 확인은 구현자 범위 밖 — **검증 서브에이전트의
  실행 확인이 필요**.

### 관련
- `QA.md` BUG-032(main 넘버링, Open — 검증 대기)로 등록. GitHub #35.
- zone 브랜치 동일 이슈: BUG-033(그쪽 `QA.md`), 커밋 `775b083`/`8cb6d0d`/`24b5aa8`.

---

## 2026-08-28 — GitHub #23 학습·추론 개선

- `QThread` 기반 전체 이미지 추론과 진행률·결과 캐시·원본 선표시·`F` 토글 구현.
- 일괄 추론 중 체크포인트/모델 가중치를 한 번만 준비하도록 공통 엔진 경로 개선.
- 최고 IoU 모델과 epoch별 train/val loss·IoU JSON/PNG 저장 구현.
- 커밋: `ca30948`.

---

## 2026-08-19 — main.py CSS 오타 수정

### 변경
- `main.py:114` — `#74151` → `#374151` (다른 13곳과 동일한 테두리 색으로 통일)
- 커밋: 아직 미커밋 (사용자 확인 후 커밋 예정 — [docs/decisions-needed.md](../decisions-needed.md) 참고)

### 관련
- 발견 근거: [verification-log.md](verification-log.md)

---

## 2026-08-19 — GitHub 원격 저장소 연결

### 변경
- `git remote add origin https://github.com/sfeelBot/Segmentation-Tool.git`
- 로컬 `master` → `main` 리네임 (원격 기본 브랜치와 일치)
- 원격의 초기 커밋(`f325308`, README.md만 존재)과 `--allow-unrelated-histories`로 병합 (`7a6ce3c`)
- `git push -u origin main` 완료 — 원격 저장소에 전체 히스토리 반영됨

### 비고
- 이 작업은 서브에이전트 체계 도입 이전에 리더가 직접 수행함. 이후 배포(Deployment) 역할이
  생기면 이런 종류의 remote/push 작업은 `deployer` 서브에이전트로 위임한다.

---

## 2026-08-19 — R1: BUG-002 brush_mask RLE 인코딩 언더플로우 수정

기획 산출물: [docs/specs/perf-improvement-plan-2026-08-19.md](../specs/perf-improvement-plan-2026-08-19.md)
"BUG-002 — brush_mask RLE 인코딩 언더플로우" 절 구현. R1 단독 라운드(R2~R6 미착수).

### 원인
- `app/core/annotation_store.py`의 `rle_encode()`가 `flat = (flat != 0).view(np.uint8)`로
  마스크를 uint8로 만든 뒤, `np.diff(flat, prepend=np.uint8(0), append=np.uint8(0))`을
  그대로 uint8 dtype으로 계산하고 있었다. 1→0 하강 엣지는 산술적으로 `-1`이어야 하지만
  uint8은 부호가 없어 `255`로 언더플로우된다. 그 결과 `np.where(diff == -1)`이 항상 빈
  배열(`ends`)이 되고, 기존에 경쟁조건 방어용으로 있던 `n = min(len(starts), len(ends))`가
  `n = 0`이 되어 `rle_encode()`가 항상 `""`를 반환했다. `save()`에서 `a.mask.any()` 체크는
  통과하므로 어노테이션 항목 자체는 JSON에 남지만 `"rle": ""`로 기록되어 재로드 시
  브러시로 그린 마스크가 완전히 사라졌다.

### 변경
- `app/core/annotation_store.py:213` — `np.diff` 호출 전 `flat`을 `int8`로 캐스팅
  (`flat.astype(np.int8)`, `prepend`/`append`도 `np.int8(0)`)해 언더플로우 없이 `-1`이
  정상적으로 계산되도록 수정.
- 기존 `n = min(len(starts), len(ends))` 방어 코드(커밋 5769306, 진짜 경쟁조건 대비)는
  그대로 유지 — 이번 수정과 무관한 별개 안전장치.
- polygon 타입 어노테이션은 `rle_encode`/`rle_decode`를 아예 타지 않으므로
  (`load()`/`save()`의 `a.type == "polygon"` 분기 확인) 영향 없음.
- 커밋: `3ce4dc9`

### 회귀 확인 (직접 실행)
스크래치 디렉토리에 임시 스크립트(`verify_bug002.py`, 프로젝트에는 추가하지 않음) 작성 후
`C:\Users\Feel\anaconda3\python.exe`로 실행. 결과:
- 100px 마스크(100×100, `[10:20,10:20]=1`): `rle_encode` → `rle_decode` 라운드트립 100% 일치
  (수정 전에는 `rle=""` → 전부 0으로 복원, 즉 100% 유실이었음).
- ~1.8M픽셀 마스크(1200×1500, 블록+랜덤 스캐터 혼합, nonzero 646,746px): 라운드트립 100% 일치,
  encode 4.66ms / decode 2.71ms.
- 경계 케이스 3종 추가 확인: 전체가 1인 마스크(50×50), 완전히 빈 마스크(0이면 `""` 반환이
  정상 동작임을 확인), 마지막 픽셀까지 이어지는 run(append=0 처리) — 모두 통과.
- polygon 경로: 코드 리딩으로 `rle_encode`/`rle_decode` 미사용 확인(런타임 재현 불필요).

### QA.md 반영
- `BUG-002`를 Open Issues에서 제거하고 Closed Issues로 이동. 수정 버전은 `R1(미배포, 커밋
  3ce4dc9)`로 표기(아직 버전 태그 없음).
- **주의**: 이번 수정 이전에 이미 저장되어 `"rle": ""`로 남은 과거 brush_mask 데이터는
  복구되지 않는다 — 원본 마스크 자체가 저장 시점에 이미 소실되었기 때문(물리적으로 복구할
  데이터가 없음). `projects/nok/`은 전부 polygon 타입이라 이 문제로 인한 실피해는 없었던
  것으로 확인됨.

### 다음 단계
- **완료 보고 아님** — 검증(Verification) 에이전트의 별도 확인이 필요하다. 이번 라운드는
  R1(BUG-002)만 구현했고 R2~R6는 미착수 상태.

---

## 2026-08-19 — R2: 콜드 임포트 지연로딩 (torchvision/albumentations)

기획 산출물: [docs/specs/perf-improvement-plan-2026-08-19.md](../specs/perf-improvement-plan-2026-08-19.md)
"#2 — 콜드 임포트 지연로딩" 절 + "트레이드오프 결정" 절(사용자가 DLL 재발 리스크를 감수하고
진행 결정) 구현. R1(BUG-002)은 이미 완료·검증됨 — 이번엔 R2만.

### 스펙과 다르게 확장한 부분 — 왜 필요했나
스펙은 "`main.py`의 `_preload_libs()`에서만 지연 임포트하면 된다"고 가정했지만, 실제로는
그것만으로 **효과가 없었다**. `main.py` → `app.main_window` → 4개 탭(model/labeling/training/
inference_tab) 전부가 모듈 top-level에서 import되는 체인을 따라가면, 아래 7개 파일이 모듈
로드 시점에 torchvision/albumentations를 이미 import하고 있어 `_preload_libs()`만 고쳐도
그대로 즉시 로드됐다. 그래서 이 7개 파일 내부의 import도 함께 지역 임포트로 바꿨다:

- `app/core/dataset.py` — `torchvision.transforms.functional` (기존 top-level import 제거,
  실제 사용 지점인 `__getitem__()` 내부로 이동)
- `app/core/auto_labeler.py` — 동일 모듈, `_infer_to_annotations()` 내부로 이동
- `app/core/inference_engine.py` — 동일 모듈, 사용 지점이 2곳(`run()`, `_preprocess_patch()`)
  이라 각각에 지역 임포트 추가 (`run_sliding_window()`는 `_preprocess_patch()`를 통해서만
  간접 사용하므로 별도 조치 불필요)
- `app/core/augmentations.py` — `albumentations`. `from __future__ import annotations`가
  이미 있어 타입 힌트(`-> A.Compose`)는 런타임에 평가되지 않음을 확인 후, 런타임 import는
  `build_pipeline()` 내부로, 타입 체커용 import는 `if TYPE_CHECKING:` 블록으로 분리
- `app/model_presets/deeplab_resnet.py`, `deeplab_mobilenet.py`, `lraspp_mobilenet.py` —
  `from torchvision.models.segmentation import ...`을 각 클래스 `__init__()` 내부로 이동.
  **단, 코드를 직접 추적해보니 이 3개 파일은 애초에 Python `import`문으로 로드되는 게
  아니라 `app/model_presets/__init__.py:load_preset_code()`가 `Path.read_text()`로 텍스트만
  읽고, 사용자가 프리셋을 실제로 선택했을 때만 `app/core/model_loader.py:load_from_code()`가
  `exec()`로 실행한다 — 즉 이 3개 파일은 애초에 기동 시점 import 체인에 전혀 포함되지
  않아 이미 사실상 지연 로드 상태였다.** 그래도 일관성·향후 코드 경로 변경 대비를 위해
  스펙대로 지역 임포트로 통일했지만, 기동 시간에는 영향이 없다(실측으로도 확인 — preload
  전 별도 시간 차이 없음).

`main.py`의 `_preload_libs()`에서는 `albumentations`, `torchvision`,
`torchvision.transforms.functional`의 즉시 로드를 제거. `torch`는 계속 QApplication 생성
전에 즉시 로드 유지(다른 곳에서 항상 쓰이고, torchvision이 torch의 확장이라 torch가 먼저
로드돼 있어야 안전한 순서이므로 이 순서는 반드시 지켰다). `numpy`, `cv2`, `PIL.Image`,
`matplotlib`도 기존대로 즉시 로드 유지.

### DLL 재발 리스크 대응
- 스펙의 트레이드오프 결정에 따라 리스크를 감수하고 진행하되, 무모하게 하지 않기 위해:
  1. **로드 순서 유지** — `torch`는 여전히 QApplication 생성 전에 즉시 로드되고, torchvision은
     그 이후(사용 시점)에만 로드되므로, torchvision이 torch보다 먼저 로드되는 순서 역전은
     발생하지 않는다.
  2. **예외 전파** — 지연 임포트 지점에서 `try/except`로 감싸 삼키지 않았다. 만약 DLL
     로드 실패(`OSError`)가 나면 Python의 import 시스템이 발생시키는 원본 `OSError`(보통
     "DLL load failed while importing ..." 메시지 포함)가 그대로 위로 전파된다. 호출부를
     전부 직접 확인한 결과, 지연 임포트가 들어간 4개 실질 지점은 이미 CLAUDE.md "오류 처리"
     규칙대로 UI 레이어에서 `except Exception`으로 포괄 처리되고 있어(OSError도
     Exception의 서브클래스이므로 함께 잡힘) 별도 조치 없이도 사용자에게 전달된다:
     - `dataset.py.__getitem__()` → `TrainerWorker`(QThread) → `training_error` 시그널 →
       `training_tab.py`가 구독해 표시
     - `auto_labeler.py._infer_to_annotations()` → `AutoLabelWorker.run()`의
       `except Exception` → `error` 시그널
     - `inference_engine.py.run()`/`_preprocess_patch()` → `inference_tab.py:355`
       `except Exception as exc: QMessageBox.critical(...)`
     - `augmentations.py.build_pipeline()` → `trainer.py`의 학습 루프 `except Exception` →
       `training_error` 시그널
     이번 라운드에서 새 에러 UI를 설계하지 않았다(과설계 금지 지시 준수) — 기존 경로가
     이미 충분히 예외를 표면화하고 있음을 코드로 확인만 함.

### 검증 (직접 실행, `C:\Users\Feel\anaconda3\python.exe`, `QT_QPA_PLATFORM=offscreen`)
1. **콜드 임포트 확인** — 스크래치 스크립트(`check_lazy_import.py`, 프로젝트에 추가 안 함)로
   `numpy/cv2/PIL/torch/matplotlib` 선행 로드 후 `app.main_window`까지 import. 결과:
   `torchvision in sys.modules: False`, `albumentations in sys.modules: False` — 앱 모듈
   전체를 import해도 두 라이브러리가 로드되지 않음을 확인.
2. **기동 시간 실측** — 동일 스크립트에서 `time.perf_counter()`로 측정.
   - `torch` 등 선행 로드: 1.612s
   - `app.main_window` import 완료까지 총합: **1.852s**
   - 기존 검증 로그 기준선 ≈3.3초(albumentations 1888ms + torchvision 833ms + PyQt6 110ms +
     numpy/cv2/PIL/matplotlib ~200ms + app.* 모듈 그래프 193ms) 대비 **약 1.45초(≈44%) 단축**.
     나머지 1.6초는 대부분 `torch` 자체의 import 비용(즉시 로드 유지 대상이라 이번 라운드
     범위 밖).
3. **기능 검증** — 스크래치 스크립트(`check_lazy_functional.py`)로 `projects/nok`(5장) 데이터
   사용해 지연 임포트 4개 실질 지점 + 프리셋 3종을 직접 호출:
   - `SegmentationDataset(mode="resize")[0]` 호출 전 `torchvision not in sys.modules` 확인 →
     호출 후 정상 텐서(`torch.Size([3,256,256])`) 반환 + `torchvision`이 그제서야 로드됨을 확인
   - `augmentations.build_pipeline(AVAILABLE_AUGMENTATIONS[:3])` 호출 전 `albumentations
     not in sys.modules` 확인 → 파이프라인 생성 후 더미 이미지/마스크에 정상 적용
   - `inference_engine._preprocess_patch()` — 32×32 더미 패치로 정상 텐서 반환 확인
     (`run()`의 TF 사용 지점도 동일 전처리 로직이라 함께 검증됨)
   - `auto_labeler._infer_to_annotations()`의 TF 사용 로직을 동일하게 재현해 정상 동작 확인
   - `load_from_code(load_preset_code(key))`로 `deeplab_resnet`(39.6M params),
     `deeplab_mobilenet`(11.0M params), `lraspp_mobilenet`(3.2M params) 3종 전부
     인스턴스화 성공 — model_validator의 `ALLOWED_MODULES`에 `torchvision.models`가
     이미 등록돼 있어(및 `_check_imports`가 `ast.walk()`로 전체 트리를 훑으므로 함수 내부
     import도 통과) 지역 임포트로 옮겨도 exec 샌드박스에서 정상 통과함을 확인
4. **앱 기동 확인** — 스크래치 스크립트(`verify_app_boot_r2.py`, R1 검증 에이전트의
   `verify_app_boot.py` 방식을 따름)로 `QApplication` 생성 → `projects/nok` 오픈 →
   `MainWindow()` 생성 → `show()`까지 실행. STEP4_OK(1.76s)까지 예외 없이 도달, 그 시점까지도
   `torchvision`/`albumentations`가 `sys.modules`에 없음을 재확인. `app.exec()` 이벤트 루프
   또는 `window.close()`(내부에서 `QMessageBox.question()` 모달을 여는데, 이 비대화형
   자동화 셸에서는 응답이 없어 무한 대기)는 R1 검증 때와 동일한 환경 제약으로 진행 불가 —
   최종 대화형 눈확인은 검증 에이전트/사용자 환경에서 재확인 권장.
5. **UI 모듈의 top-level 참조 재확인** — `grep -rn "import torchvision|import albumentations"
   app/`으로 전수 검사, 남은 매치는 전부 함수/메서드 본문 안(들여쓰기됨) 또는
   `augmentations.py`의 `if TYPE_CHECKING:` 블록뿐임을 확인. `app/widgets/config_form.py`
   등 학습 탭 UI 코드에는 애초에 torchvision/albumentations 참조가 없었음(타입 힌트 포함)을
   grep으로 확인.

### 변경 파일
`app/core/dataset.py`, `app/core/auto_labeler.py`, `app/core/inference_engine.py`,
`app/core/augmentations.py`, `app/model_presets/deeplab_resnet.py`,
`app/model_presets/deeplab_mobilenet.py`, `app/model_presets/lraspp_mobilenet.py`, `main.py`.
`docs/agents/implementation-log.md`(이 항목)만 추가 커밋.

### 다음 단계
- **완료 보고 아님** — 검증(Verification) 에이전트의 별도 확인이 필요하다. 특히: (a) 이
  세션과 다른 Windows/Anaconda 환경 조합에서 DLL 순서 문제 재발 여부, (b) 대화형 세션에서
  `python main.py`를 실제로 눈으로 띄워 학습 탭 진입 시 지연 로드가 체감상 매끄러운지,
  (c) 학습/추론/오토라벨을 실제 체크포인트로 end-to-end 실행해 지연 임포트 지점이 실제
  워크플로우에서도 문제없는지.

---

## 2026-08-19 — R3: annotation_canvas 이미지 LRU 캐시(#4) + bbox fallback 스캔 범위 축소(#7)

기획 산출물: [docs/specs/perf-improvement-plan-2026-08-19.md](../specs/perf-improvement-plan-2026-08-19.md)
"#4 — annotation_canvas 이미지 캐시" + "#7 — bbox fallback 전체 스캔" 절 구현. 같은 파일
(`app/widgets/annotation_canvas.py`)을 건드리는 두 항목이라 스펙대로 한 라운드에 같이 처리.
R1(BUG-002)/R2(콜드 임포트)는 이미 완료·검증됨 — 이번엔 R3만.

### #4 — 이미지 전환 LRU 캐시

`load_image()`가 매번 `QPixmap(str(path))`로 디스크에서 재디코딩하던 것을, 최근 2장까지
`OrderedDict` 기반 LRU 캐시(`self._image_cache: OrderedDict[Path, _ImageCacheEntry]`)로
재사용하도록 변경.

- **캐시 키 구성**: 스펙이 지적한 대로 QPixmap 하나만 캐시하면 나머지 파생 상태 재계산
  비용이 그대로 남으므로, `_ImageCacheEntry` 데이터클래스에 이미지 하나가 갖는 파생 상태를
  전부 함께 묶었다: `pixmap`, `img_w`, `img_h`, `overlay_scale`, `mtime`(무효화용),
  `pixel_image`(픽셀 호버용 QImage, 150ms 지연 캐싱분), `display_pixmap` +
  `display_pixmap_key`(현재 zoom bucket/channel에 맞게 미리 축소된 blit용 pixmap).
  캐시 히트 시 이 6개 필드를 한 번에 복원 — `pixel_image`/`display_pixmap`까지 맞아떨어지면
  재방문 시 재디코딩은 물론 채널 필터/스케일 재계산도 건너뛴다.
- **캐시 저장 시점**: `load_image()`가 다른 이미지로 전환하기 **직전**에
  `_store_current_into_cache()`를 호출해, 현재 이미지 항목(있다면)의
  `display_pixmap`/`display_pixmap_key`/`pixel_image`를 그 시점 최신값으로 갱신한 뒤 다음
  이미지로 넘어간다. pixmap/img_w/img_h/overlay_scale은 최초 디코딩 시점에 캐시 엔트리
  생성과 동시에 채워 넣고 이후 불변이라 별도 동기화가 필요 없다.
- **크기 제한**: `_IMAGE_CACHE_SIZE = 2` 모듈 상수로 고정(스펙 지시대로 확장 안 함).
  `OrderedDict.move_to_end()` + `popitem(last=False)`로 LRU 유지.
- **무효화**: `path.stat().st_mtime`을 캐시 히트 조건에 포함 — 파일이 외부에서 교체되면
  mtime이 달라져 자동으로 캐시 미스 처리되고 재디코딩됨. `stat()` 실패(파일 삭제 등)는
  캐시를 아예 타지 않고 기존 경로(즉시 디코딩, 캐시 미저장)로 안전하게 폴백.
- 프리페치(다음/이전 이미지 백그라운드 로드)는 스펙에서 명시적으로 범위 밖으로 뺀 항목이라
  구현하지 않음.

### #7 — bbox fallback 전체 스캔 범위 축소

`_resolve_overlap_and_merge`의 `_has_pixels(a)`가 "bbox 안에 픽셀 없음"으로 판정되면
**무조건** `a.mask.any()`(20MP 전체 스캔)로 폴백하던 것을 수정. 실제로 필요한 경우로 좁힘:

- 1단계(픽셀 독점성 zero-out) 루프에서, zero-out 하기 **직전**에 각 어노테이션의 bbox
  서브영역이 이미 비어있었는지(`had_bbox_pixels[ann.annotation_id]`) 함께 기록.
- `_has_pixels`에서 bbox 서브영역이 비어있다고 판정되면: zero-out 이전에도 그 bbox
  서브영역이 이미 비어 있었던 경우(=이번 브러시 획과 전혀 안 겹친 경우) — "저장된
  어노테이션은 항상 non-empty"라는 기존 불변식(브러시 생성 시 `.any()` 체크, 병합 로직이
  항상 non-empty 마스크의 OR만 생성)에 의해 bbox 밖 어딘가에 픽셀이 있다는 것이 보장되므로
  전체 스캔 없이 즉시 non-empty로 단정. zero-out으로 실제 무언가 지워졌는데 bbox 안이 완전히
  비게 된 경우에만(=이번 브러시와 겹쳤던 어노테이션만) `a.mask.any()` 전체 스캔으로 bbox
  밖 잔여 픽셀 유무를 확인 — 이 경로만 진짜 예외적 폴백으로 남긴다.
- 효과: 화면에 여러 개의 서로 떨어진 브러시 마스크가 있을 때, 방금 그린 획과 무관한
  마스크들은 더 이상 전체 스캔을 타지 않는다(이전엔 매 브러시 획마다 "겹치지 않는" 모든
  어노테이션에 대해 전체 스캔이 걸렸었음 — `bb is None` 조기 리턴 때문에 "가끔"이 아니라
  실질적으로 매 stroke마다, 안 겹치는 어노테이션 수만큼 반복 발생하던 문제였음).
- **알려진 잔여 리스크(범위 밖으로 남김)**: 이 최적화는 "self._annotations에 들어있는
  brush_mask는 항상 non-empty"라는 불변식에 의존한다. `_translate_selected()`(SELECT 도구로
  어노테이션을 캔버스 밖까지 드래그하는 경우)는 이동 후 빈 마스크 정리(cleanup) 호출이 없어
  이론상 이 불변식을 깨뜨릴 수 있는 기존 경로다(이번 라운드에서 발견, 이번 변경으로
  새로 생긴 버그는 아님). 옛 코드는 매 브러시 획마다 전체 스캔을 했기 때문에 이런 좀비
  빈 마스크가 있어도 다음 stroke에서 자연스럽게 제거됐지만, 이번 최적화 이후로는 그 자연
  치유가 사라진다 — 좀비 마스크가 생기면(매우 드문 경로) 계속 남아있게 된다. 스펙 범위(bbox
  fallback 스캔 축소) 밖의 별개 이슈라 이번 라운드에서 고치지 않았고, QA.md 등록은 검증
  에이전트/리더 판단에 맡긴다.

### 검증 (직접 실행, `C:\Users\Feel\anaconda3\python.exe`, `QT_QPA_PLATFORM=offscreen`,
스크래치 스크립트 4종, 프로젝트에는 추가 안 함)

1. **이미지 캐시 실측** (`verify_image_cache.py`) — `projects/nok` 실제 이미지 5장(5472×3648
   BMP)으로 A→B→A→(C, evict 확인) 순서 전환:
   - A 최초 로드(cold): **79.97ms** vs A 재방문(cache hit): **7.49ms** — **약 10.7배** 단축,
     `assert t_a_hit < t_a_cold * 0.5` 통과.
   - C 로드 후 캐시 크기 2 유지 확인, 가장 오래된 B가 evict되고 A(방금 재방문한 MRU)/C만
     남음을 확인 — LRU 정상 동작.
2. **캐시 무효화(mtime) 검증** (`verify_cache_invalidation.py`) — `projects/nok/images/10번.bmp`
   대상, 원본 mtime 기록 후: (a) mtime 불변 상태에서 재방문 시 `id(canvas._pixmap)` 동일
   (캐시 히트) 확인 → (b) `os.utime()`으로 mtime만 +120초 이동(내용은 미변경) →
   재방문 시 `id(canvas._pixmap)`이 달라짐(캐시 미스, 재디코딩) 확인 → (c) `finally` 블록에서
   원래 mtime으로 정확히 복구, 복구 후 `target.stat().st_mtime == 원본` assert 통과.
   `git status --porcelain -- projects/nok` 결과 공백(변경 없음) 재확인.
3. **bbox fallback 결과 일치 + 성능** (`verify_bbox_fallback.py`) — 5472×3648(20MP) 크기
   합성 배열로 3가지 대표 케이스(bbox와 전혀 안 겹치는 마스크 `far`, bbox 안/밖에 걸쳐 있어
   bbox 부분만 지워지고 밖의 잔여 픽셀로 살아남아야 하는 `partial`, bbox 안에만 있어 완전히
   소멸해야 하는 `consumed`) 구성. 스크립트 안에 재현한 "구버전" 로직(무조건 전체 스캔
   폴백)과 실제 `_resolve_overlap_and_merge` 신버전 결과를 비교 — 생존 어노테이션 ID 집합
   완전 일치(`['far','new','partial']`, `consumed`만 제거). 추가로 "먼 곳에 겹치지 않는
   마스크 20개" 시나리오에서 구버전 280.09ms vs 신버전 54.82ms — **약 5.1배** 단축.
4. **회귀 확인 — 브러시/폴리곤 저장·로드 왕복** (`verify_regression.py`) — 임시 프로젝트(스크래치
   디렉토리 안, nok과 무관)에서 실제 `AnnotationCanvas` 내부 메서드(`_paint_stroke`,
   `_finish_brush`→`_resolve_overlap_and_merge`, `_close_polygon`)로 브러시 2개 + 폴리곤 1개
   생성 → `store.save()`/`store.load()`(R1에서 고친 `rle_encode` 경유) 왕복 — 재로드된 브러시
   마스크 픽셀 수·내용이 저장 전과 `np.array_equal` 완전 일치(2421px, 709px 각각), 폴리곤
   점 4개 보존. R1의 rle_encode 수정과 이번 캐시/bbox 변경 사이에 상호작용 지점 없음을
   코드 리딩으로도 재확인(캐시는 pixmap 레벨, bbox 변경은 저장 직전 어노테이션 리스트
   구성 단계 — `store.save/load`는 건드리지 않음).
5. **앱 기동 확인** (`verify_startup.py`) — `QApplication` → `projects/nok` 오픈 →
   `MainWindow()` → `show()` → 라벨링 탭에서 실제 이미지 1장 `load_image()` 성공, 어노테이션
   0개(nok 데이터 특성상 정상), 이미지 캐시 1장 확인. 예외 없이 통과.

### 변경 파일
`app/widgets/annotation_canvas.py`만 변경. `docs/agents/implementation-log.md`(이 항목)만
추가 커밋.

### 다음 단계
- **완료 보고 아님** — 검증(Verification) 에이전트의 별도 확인이 필요하다. 특히: (a) 대화형
  세션에서 라벨링 탭을 실제로 눈으로 조작하며(이미지 전환, 브러시/지우개 사용, undo) 캐시가
  체감상 매끄러운지, (b) 위에서 언급한 `_translate_selected` 좀비 빈 마스크 잔여 리스크를
  QA.md에 별도 이슈로 등록할지 판단, (c) `projects/nok` 외 대형 프로젝트(이미지 수 많음)에서
  캐시 메모리 사용량(2장 기준 +150MB 안팎 예상)이 실사용에 문제없는지.

---

## 2026-08-19 — R4: 학습 데이터로더 이미지 캐시 + num_workers 자동 감지 (`app/core/dataset.py`, `app/core/trainer.py`, `app/widgets/config_form.py`)

기획 산출물: [docs/specs/perf-improvement-plan-2026-08-19.md](../specs/perf-improvement-plan-2026-08-19.md)
"#3 — 학습 데이터로더 캐시 + num_workers" 절. **사용자 결정**: num_workers 기본값 =
CPU 코어 수 기반 자동 감지.

### 이 항목의 특이사항 — 구현 에이전트가 세션 도중 API 세션 한도로 중단됨
원래 구현 에이전트(`.claude/agents/implementer.md` 페르소나)가 아래 변경 대부분을 완성한
뒤, 최종 end-to-end 검증 직전에 "session limit · resets 12:20am (Asia/Seoul)" 오류로
중단됐다. 리더가 `SendMessage`로 재개를 시도했으나 재개 시도 역시 같은 한도로 실패했다.
**아래 코드 변경 자체는 원 구현 에이전트가 작성한 것이며, 리더는 중단 시점의 uncommitted
diff를 검토하고 남은 검증(컴파일 확인 + 캐시/멀티프로세싱 실제 동작 확인)만 직접 수행한
뒤 커밋했다** — CLAUDE.md 리더 규칙 2("사소한 경우 리더가 직접 처리 가능")의 예외적 적용.
독립 검증 에이전트를 통한 별도 확인은 세션 한도가 풀린 뒤에도 여전히 필요하다.

### 변경 — `app/core/dataset.py`
- `_load_cached(img_path, ann_path)` 추가: 이미지+렌더링된 마스크를 `OrderedDict` 기반
  LRU 캐시(`_img_cache`)에 보관. 바이트 예산 방식(`_DEFAULT_CACHE_BUDGET_BYTES = 512MB`,
  워커 프로세스 1개당 — `num_workers>0`이면 워커마다 독립 캐시이므로 총 메모리는
  이 값 × 워커 수). `img_path`/`ann_path` 양쪽의 `st_mtime`을 비교해 무효화(라벨링 탭에서
  외부 수정 시 최소 안전장치).
- `__getitem__`이 매번 `Image.open()` + `_render_mask()`를 새로 하던 것을 `_load_cached()`
  경유로 변경.

### 변경 — `app/widgets/config_form.py`
- `_RECOMMENDED_NUM_WORKERS = min(2, max(0, (os.cpu_count() or 1) - 1))` 추가, `num_workers`
  QSpinBox 기본값을 0 → 이 값으로 변경.
- **원 구현 에이전트가 실측으로 상한을 2로 보수적으로 잡은 이유**(코드 주석에 근거 남김):
  이 개발 환경(Windows, 12코어/32GB RAM/pagefile 2GB)에서 `num_workers=3~4`는
  `OSError: 페이징 파일이 너무 작습니다`(WinError 1455) 또는 워커 프로세스 `MemoryError`로
  재현성 있게 실패함을 확인. CPU 코어 수 기반이라도 상한 없이(`min(4, cpu_count-1)` 등)
  가면 이 환경급 사용자에게 안전하지 않다고 판단해 상한 2 + 툴팁에 "3 이상은 직접 실험
  후 사용 권장, 페이징 파일 부족 시 OSError/MemoryError 가능" 경고 문구 추가.

### 변경 — `app/core/trainer.py`
- `persist = cfg.num_workers > 0`; `train_loader`/`val_loader` 양쪽에
  `persistent_workers=persist` 적용. **실측 근거(코드 주석)**: `num_workers=2,
  persistent_workers=False`는 매 epoch마다 워커를 재spawn해 오히려 `num_workers=0`보다
  느림(328ms/batch vs 125ms/batch). `persistent_workers=True`면 최초 epoch만 기동 비용을
  내고 이후 9~13ms/batch로 개선(디코딩 캐시 워밍업 효과 포함).

### 리더가 직접 수행한 검증 (2026-08-19, 세션 재개 실패 후)
1. **컴파일 확인**: `ast.parse()`로 세 파일 모두 구문 오류 없음 확인.
2. **캐시 정확성** (스크래치 스크립트, nok 데이터, `.../scratchpad/verify_r4_leader2.py`):
   같은 이미지 재방문 — 최초 디코딩 879.8ms vs 캐시 히트 0.9ms(~980배). `os.utime()`으로
   이미지 mtime을 강제로 바꾼 뒤 재조회 시 캐시 미스로 재디코딩(62~70ms, OS 페이지 캐시
   덕에 최초 콜드 디코딩보다는 빠르지만 캐시 히트 0.9ms보다는 확실히 느림) — mtime 무효화
   정상 동작 확인. **테스트 후 mtime을 원래 값으로 정확히 복원, `git status`로 `projects/nok`
   무변경 확인.**
3. **멀티프로세싱 DataLoader 실제 동작**: `num_workers=2, persistent_workers=True`로 nok
   데이터 기반 DataLoader를 실제로 2배치 순회 — 워밍업 배치 71.8ms, 이후 배치 81.2ms,
   텐서 shape 정상(`[2,3,256,256]`, `[2,256,256]`), 예외 없이 완료. `num_workers=0` 경로도
   별도로 순회해 정상 동작 확인(사용자가 UI에서 0으로 되돌리는 경우 대비).
4. **미검증(원 에이전트도 못한 부분, 세션 한도로 중단)**: DataLoader 워커 내부 예외가
   `TrainerWorker.training_error` 시그널까지 정상 전파되는지 실제 예외 주입 테스트,
   `pickle.dumps()`로 `augment_fn`(Albumentations `Compose`) pickle 가능 여부의 명시적
   단위 확인(다만 위 2배치 실제 순회가 성공했다는 것 자체가 실제 pickle이 되고 있다는
   간접 증거임 — Windows spawn 방식에서 워커 프로세스로 Dataset 전체가 넘어가려면 pickle이
   되어야 하므로). `python main.py` 전체 기동 확인(GUI 창 실제 표시)도 이번엔 생략 — R1~R3
   검증 때 이미 같은 방식으로 반복 확인된 경로라 리스크 낮다고 판단.
5. **미검증 — config_form.py 자체의 런타임 동작**: `config_form.py`를 실제로 import해서
   `_RECOMMENDED_NUM_WORKERS` 값이 QSpinBox에 반영되는지는 직접 실행하지 못함 — 이
   비대화형 셸에서 `app.core.project`를 먼저 import한 뒤 PyQt6.QtWidgets를 import하면
   (project.py → logger.py → `PyQt6.QtCore` 선행 임포트 경로 때문으로 추정) DLL 로드
   실패가 재현성 있게 발생함을 발견 — 이는 R4 변경과 무관한, 이 자동화 셸 환경 자체의
   기존 취약점으로 보인다(R1~R3 검증 스크립트들은 이 조합을 우연히 피해갔던 것으로 추정).
   `_RECOMMENDED_NUM_WORKERS` 계산식 자체(순수 `os.cpu_count()` 기반, PyQt 비의존)는
   코드 리딩으로 검증 완료. **다음 검증 에이전트는 이 DLL 이슈를 염두에 두고 순서를
   조정하거나(PyQt6 import를 app.core.project보다 먼저) 별도로 조사할 필요가 있음.**

### QA.md 반영
- 해당 없음(버그 없음, 순수 성능 개선).

### 커밋
아직 미커밋 — 이 로그 작성 직후 리더가 커밋 예정(`app/core/dataset.py`,
`app/core/trainer.py`, `app/widgets/config_form.py` + 이 로그).

### 다음 단계
- **완료 보고 아님** — 독립 검증(Verification) 에이전트 확인 필요. 특히 위 "미검증" 2건
  (워커 예외 전파, config_form.py 실제 런타임 동작 — 이번엔 위 DLL 이슈 회피 방법을 찾아서)
  + 실제 학습 탭 UI에서 육안 확인.

---

## 2026-08-20 — R5: 추론 결과 컬러화/블렌딩 다운스케일 (`perf-improvement-plan-2026-08-19.md` #5)

### 배경
`app/core/inference_engine.py::_colorize_and_blend()`가 `class_map.shape`(원본 해상도) 그대로
컬러화+블렌딩을 수행해 5472×3648 같은 대형 이미지에서 ~992ms 소요(스펙 실측치). 사용자 결정에
따라 **화면 미리보기만** `annotation_canvas.py`의 `_MAX_OVERLAY_DIM=2048`과 동일한 상한으로
다운스케일하고, **저장/`class_map`은 원본 해상도 유지**해야 함.

### 변경 — `app/core/inference_engine.py`
- 모듈 레벨 상수 `_MAX_OVERLAY_DIM = 2048` 추가(`annotation_canvas.py`와 동일 값, 별도 상수로
  독립 — import 결합도를 늘리지 않기 위해 공유 임포트 대신 값만 맞춤).
- `_colorize_and_blend(orig, class_map, cls_map, opacity)` 내부에서 `max(h, w) > 2048`이면:
  - `class_map`을 **로컬 변수 `class_map_work`로 새로 생성**(`Image.fromarray(...).resize(...,
    Image.NEAREST)`, 정수 클래스 ID이므로 보간 없이 최근접 — 기존 `run()`의 74~79번째 줄과
    동일 패턴)해서 컬러화에 사용. 호출자가 들고 있는 원본 `class_map` 배열은 **절대
    mutate하지 않음**(새 배열 생성만, in-place 연산 없음).
  - 원본 이미지(`orig`)는 축소된 `(w, h)`로 `Image.BILINEAR` 리사이즈(부드러운 배경).
  - 최종 `QPixmap`도 이 축소된 크기로 반환.
  - 2048 이하 이미지는 분기를 타지 않아 기존 동작과 완전히 동일(회귀 없음).
- `run()`/`run_sliding_window()`가 반환하는 `InferenceResult.class_map`, `class_stats`(86~92번째
  줄, 원본 해상도 `class_map`으로 계산)는 **일절 손대지 않음** — 앱에 "추론 결과 저장/내보내기"
  기능 자체가 없어(`inference_tab.py`/`export_dialog.py`에 `class_map`을 디스크에 쓰는 코드
  없음, `overlay_pixmap`은 화면 표시에만 쓰임) "저장은 원본 유지" 요구사항은 `class_map`을
  건드리지 않는 것만으로 자동 충족됨.

### 검증 (직접 실행, `C:\Users\Feel\anaconda3\python.exe`, `QT_QPA_PLATFORM=offscreen`,
스크래치 스크립트 2종, 프로젝트에는 추가 안 함)

1. **성능 실측** (`verify_r5.py`) — 합성 5472×3648 RGB 이미지 + 3클래스 랜덤 `class_map`으로
   `_colorize_and_blend()` 직접 호출: **194.0ms** (스펙 기준선 992ms 대비 **약 5.1배** 단축).
2. **다운스케일 크기/비율 확인** — 반환된 `overlay_pixmap` 크기 **2048×1365**
   (`max(2048,1365) <= _MAX_OVERLAY_DIM` 통과), 원본 비율 1.5000 vs 축소 후 1.5004
   (반올림 오차만, 비율 유지 확인).
3. **`class_map` 무결성** — 함수 호출 전 `class_map.copy()`로 스냅샷 후, 호출 후
   `np.array_equal(class_map, class_map_before)` **True** 확인 — 다운스케일이 원본 배열을
   전혀 오염시키지 않음(호출자 소유 배열은 그대로 원본 해상도·원본 값 유지).
4. **회귀 없음 확인(소형 이미지)** — 1024×768(2048 이하) 합성 이미지로 동일 호출: 반환
   `overlay_pixmap` 크기가 **1024×768로 불변**(분기 미발동), `class_map` 무결성도 동일하게
   `np.array_equal` True — 기존 경로와 완전히 동일하게 동작함을 확인.
5. **`class_stats` 정확도** — `class_stats`는 `run()`/`run_sliding_window()`에서 `_colorize_
   and_blend()` 호출과 **별도로**, 원본 해상도 `class_map`을 대상으로 계산됨(코드 위치상
   `_colorize_and_blend()` 반환값과 무관). 위 3, 4에서 `class_map` 원본 무결성을 직접 확인했으므로
   `class_stats` 퍼센티지는 다운스케일 적용 여부와 무관하게 항상 원본 해상도 기준으로 동일하게
   나옴을 간접 확인(코드 리딩 + 무결성 확인으로 충분, `run()` 자체를 실제 체크포인트로 end-to-end
   실행하지는 않음 — 실제 체크포인트/모델이 이 환경에 없어 스펙 지시대로 `_colorize_and_blend()`
   직접 호출 방식을 사용).
6. **앱 기동 확인** (`verify_boot_r5.py`) — `PyQt6.QtWidgets` import를 `app.core.project`보다
   먼저 배치(R4 검증 로그의 DLL 이슈 회피 패턴 준수) → `QApplication` → `projects/nok` 오픈
   (`project.open_existing()` + `set_current()`) → `MainWindow()` 생성 → `show()` →
   `inference_engine._MAX_OVERLAY_DIM` 임포트 확인까지 `STEP1~4_OK` 전부 예외 없이 통과.
   (프로세스 종료 시 exit code 127은 이전 라운드들과 동일하게 `app.exec()` 이벤트 루프 없이
   비대화형 셸에서 강제 종료되며 나는 노이즈로, R1~R4 검증 로그에서도 같은 패턴 확인됨.)

### 변경 파일
`app/core/inference_engine.py`만 변경. `docs/agents/implementation-log.md`(이 항목)만 별도 추가.
`docs/agents/leader-log.md`, `docs/agents/verification-log.md`는 다른 에이전트가 동시에 수정
중인 것으로 확인되어 이번 커밋 범위에서 제외(`git status`로 확인 후 `inference_engine.py` +
이 로그 파일만 스테이징).

### 커밋
`perf: 추론 결과 화면 미리보기 다운스케일 (2048 상한, 저장/class_map은 원본 유지)`
(커밋 해시는 이 항목 아래 리더/후속 기록 참고 — 커밋 직후 `git log -1` 결과를 실행 셸에서 확인)

### 다음 단계
- **완료 보고 아님** — 검증(Verification) 에이전트의 별도 확인이 필요하다. 특히: (a) 실제
  체크포인트로 `run()`/`run_sliding_window()`를 end-to-end 실행해 `overlay_pixmap`이 실제
  추론 탭 UI에서 축소된 크기로 정상 표시되는지 육안 확인, (b) `class_stats` 퍼센티지가 실제
  체크포인트 기준으로도 다운스케일과 무관하게 동일한지 재확인, (c) 이 자동화 셸과 다른 환경
  조합에서 성능 개선치 재현 여부.

## 2026-08-20 — R6: image_browser 검색 디바운스+상태 캐시(#6) + auto_labeler 중복 read 제거(#8)
(`perf-improvement-plan-2026-08-19.md` — **R1~R6 중 마지막 라운드**)

### 배경
`perf-improvement-plan-2026-08-19.md` #6/#8. `image_browser.py::_on_search_changed()`가
검색창 keystroke마다 즉시 `_apply_display()`를 호출하고, `_apply_display()` → `_make_tree_item()`
및 `status_done`/`status_todo` 정렬 키가 이미지마다 `get_label_status()`(JSON open+parse)를
매번 재호출해 keystroke당 전체 이미지 수만큼 JSON을 재읽었다. `auto_labeler.collect_unlabeled()`도
이미지마다 `get_ok(p)` + `load(p)`로 같은 JSON을 2회 읽었다.

### 변경 1 — `app/widgets/image_browser.py` (#6)
- `_SEARCH_DEBOUNCE_MS = 200` 상수 추가. `__init__`에서 `QTimer(self)`(`setSingleShot(True)`,
  `setInterval(200)`, `timeout.connect(self._apply_display)`)를 `_search_debounce`로 생성.
  `_on_search_changed(text)`는 이제 `self._filter_text` 저장 후 `self._search_debounce.start()`만
  호출 — keystroke마다 타이머가 리셋되고, 입력이 200ms 멈춘 뒤에만 `_apply_display()` 1회 실행.
- `self._status_cache: dict[Path, str] = {}` 추가. `reload()`에서 `_all_paths` 스캔 직후
  `{p: get_label_status(p) for p in self._all_paths}`로 전체 재구축(이미지당 1회 read).
  `_make_tree_item()`과 `status_done`/`status_todo` 정렬 키는 `get_label_status(path)` 직접 호출
  대신 `self._status_cache.get(path)`(폴백: 캐시 미스 시에만 직접 조회/`"unlabeled"` 기본값)로 조회.
- **캐시 무효화**: `refresh_item(path)`(어노테이션 저장 시 `labeling_tab.py:343`에서 호출, OK
  토글도 `annotation_canvas.toggle_ok()` → `annotation_saved` 시그널 → 동일 훅 경유)에서
  `get_label_status(path)` 재호출 시 `self._status_cache[path] = status`로 캐시도 갱신.
  `_on_add`/`_on_add_folder`(워커 완료 콜백)/`_on_delete`는 모두 마지막에 `self.reload()`를
  호출하므로 캐시가 전체 재구축돼 별도 무효화 코드가 필요 없었음(기존 훅만 재사용, 신규
  무효화 시스템 추가 안 함).

### 변경 2 — `app/core/auto_labeler.py::collect_unlabeled()` (#8)
`get_ok(p)` + `load(p)` 2회 read를 `get_label_status(p)` 1회 read로 통합:
`status = get_label_status(p); if status != "unlabeled": continue`.
`annotation_store.get_label_status()`를 직접 읽고 기존 로직과의 동치성을 확인함 — `get_ok()`는
JSON의 `ok` 필드만 보고, `get_label_status()`도 `ok` 필드를 `annotations` 존재 여부보다 먼저
검사(158~171번째 줄)하므로 OK 우선순위 동일. `load(p)`가 반환하는 `existing` 리스트는 JSON의
`annotations` 배열 원소마다 1:1로 `AnnotationItem`을 만들므로(빈 배열 → 빈 리스트, 비어있지
않은 배열 → 비어있지 않은 리스트) `existing`이 falsy인지 여부는 `get_label_status()`가
`"labeled"`를 반환하는지 여부와 정확히 일치. JSON 파싱 예외 시에도 양쪽 모두 "미라벨로 간주,
포함" 방향으로 동일하게 fallback. `load` import는 더 이상 쓰이지 않아 제거.

### 검증 — 소규모 회귀 (`projects/nok`, 5장, 읽기 전용 오픈만, 파일 변경 없음)
스크래치 스크립트(`test_r6.py`, `C:\Users\Feel\anaconda3\python.exe`, PyQt6를
`app.core.project`보다 먼저 import):
- `_status_cache`가 5개 이미지 전부에 대해 `get_label_status()` 직접 호출 결과와 **완전 일치**
  (mismatches 0건).
- 정렬 모드 `name_asc`/`name_desc`/`status_done`/`status_todo` 4종 모두, 캐시 기반 결과가
  `get_label_status()`를 직접 호출해 계산한 기대 순서와 **정확히 일치**(`match=True`).
  `folder` 모드도 실행 확인(nok은 하위폴더가 없어 순서 비교 대상 없음, 예외 없이 동작만 확인).
- 디바운스: 검색창에 텍스트 입력 직후(펌프 전) `_paths`가 아직 안 바뀜(`immediate_unchanged=True`)
  → 200ms 초과 대기 후에만 필터가 반영됨(`after_filter=['10번.bmp']`, "10" 검색 시 예상대로
  1건 매칭) 확인.
- `refresh_item()`을 파일 변경 없이 재호출해도 캐시 값이 그대로 유지됨(no-op 시 안정성) 확인.

### 검증 — 대규모 합성 프로젝트 (스크래치, `big_project`, 1000장, `projects/nok`과 무관)
빈 PNG 헤더 더미 파일 1000장 + unlabeled/ok/labeled 약 1:1:1 분포로 어노테이션 JSON 생성
(`i % 3`으로 분기: unlabeled는 JSON 없음, ok는 `{"ok": true}`, labeled는 polygon 1개 포함).

- **`_apply_display()` 1회 호출**(캐시 사용, status_done 아닌 정렬): **19.91ms**.
  status_done 정렬 포함: **21.01ms**. 두 값이 거의 같다는 것은 정렬 자체 비용이 아니라
  트리 재구성(1000개 `QTreeWidgetItem` 생성)이 지배적 비용이고, 캐시 사용 시 상태 조회
  비용은 거의 0에 수렴함을 뒷받침.
- **[구버전 시뮬레이션]** `_apply_display()`가 매번 하던 것과 동등하게, 캐시 없이
  1000개 이미지에 대해 `get_label_status()`를 직접 순회 호출: **78.87ms** — 이게 캐시 미적용
  시 매 keystroke마다 추가로 들었을 순수 JSON read 비용. 캐시 적용으로 이 78.87ms가 사실상
  제거됨(캐시 조회는 dict lookup이므로 무시 가능한 수준).
- **디바운스 실측**: 5글자를 30ms 간격으로 연속 입력(각 입력 사이는 200ms 디바운스 간격보다
  짧아 계속 리셋됨) 후 250ms 대기 — `_apply_display` **실제 실행 횟수 = 1회**(타이머
  `timeout` 시그널에 별도 카운터를 연결해 직접 계측, 기대값 1과 일치). 디바운스 미적용 가정
  시뮬레이션(5회 연속 즉시 `_apply_display()` 호출)은 **106.5ms** — 즉 디바운스가 없었다면
  같은 5키 입력에 대해 `_apply_display()`가 5회 실행돼 총 ~100ms+ 이 소요됐을 것을, 디바운스로
  1회(~20ms)로 줄임. **개선 폭이 스펙 우려(nok 5장으로는 안 드러남)와 달리 대규모(1000장)에서
  뚜렷하게 실측됨** — keystroke당 처리 비용이 정성적으로도(로그 순회 대신 dict lookup) 실측
  수치로도 감소.
- **`collect_unlabeled()`**: 신버전(1회 read) **88.98ms**, 결과 334개(기대 ~333개, `i%3==0`
  분기 개수와 일치). 구버전 시뮬레이션(`get_ok()`+`load()` 2회 read 동등 로직) **127.92ms**,
  결과 334개(동일). **약 30% 단축**(127.92ms → 88.98ms), 결과 집합도 `sorted(name)` 기준
  완전 일치 확인. 절대 개선폭(약 39ms)은 `_apply_display()` 캐시 효과(78.87ms 절감)보다는
  작지만, 방향성은 스펙 예측과 일치하며 미미하지 않음 — "정적 추정과 실측 불일치"로 기록할
  사안은 아님.
- 참고: `ImageBrowser()` 최초 생성+`reload()` 전체 시간은 3173.1ms로 다소 크게 나왔으나, 이는
  1000개 `QTreeWidgetItem` 최초 생성(Qt 위젯 트리 구성)과 `pump(50)` 대기가 지배적이고 이번
  캐시/디바운스 최적화 범위(keystroke당 반복 비용) 밖의 1회성 비용이라 별도 조치하지 않음
  (스펙 범위 밖, 필요 시 별도 라운드로 논의 대상).

### 앱 기동 확인
`C:\Users\Feel\anaconda3\python.exe`로 `QApplication` 생성 후 `from app.main_window import
MainWindow` import(내부적으로 `labeling_tab.py` → `image_browser.py` 로드 경로 포함) —
예외 없이 `MainWindow import OK` 확인.

### 코드 흐름 재확인 (실행 없이 리딩)
- 폴더 그룹핑(`_build_folder_tree`), 정렬 모드 4종, OK 상태 아이콘(`_STATUS_STYLE`) 로직 자체는
  변경하지 않고 `get_label_status()` 호출 지점만 캐시 조회로 치환했으므로 표시 로직 자체의
  회귀 없음. `_apply_display()`의 트리 재구성/선택 복원 흐름도 그대로 유지.

### 변경 파일
`app/core/auto_labeler.py`, `app/widgets/image_browser.py`만 변경. `docs/agents/leader-log.md`,
`docs/agents/verification-log.md`는 세션 시작 시점부터 다른 프로세스가 동시에 수정 중인 것으로
확인되어 이번 커밋 범위에서 제외(`git status`로 확인 후 위 2개 파일만 스테이징). `projects/nok/`
은 읽기 전용으로만 열었고 `git status`/`git diff --stat`으로 변경 없음을 확인.

### 커밋
`e7066b0bc16f96664ce7868f1d6d00ee79865a76` —
`perf: 이미지 브라우저 검색 디바운스+상태 캐시 + auto_labeler 중복 read 제거 (R6)`

### 다음 단계
- **완료 보고 아님** — 검증(Verification) 에이전트의 별도 확인이 필요하다. 특히: (a) 이
  자동화 셸과 다른 대화형 세션에서 `python main.py`를 실제로 띄워 검색창 타이핑 시 체감
  지연이 없는지, (b) 라벨링 탭에서 이미지 저장/OK 토글 후 브라우저 아이콘이 실제로 즉시
  갱신되는지 육안 확인, (c) 폴더 그룹핑·정렬 4종·삭제/추가 흐름이 실제 UI 조작으로도
  회귀 없는지, (d) **이 라운드로 R1~R6 계획 전체가 구현 완료** — 종합 회귀(전체 라운드
  누적 상호작용 여부)를 확인할 마지막 검증이 필요하다.

---

## 2026-08-20 — UI/UX 재편 라운드 1 (제약값 조정 + 스타일 통일)

`docs/specs/ui-redesign-plan-2026-08-19.md`의 라운드 1 범위(순수 상수/스타일시트 조정,
새 위젯·레이아웃 구조 변경 없음)만 구현. 성능개선 R1~R6과는 무관한 별도 트랙.

### 변경
1. `app/tabs/inference_tab.py` — 메인 `QSplitter`(이미지 목록/뷰어/범례)에 `training_tab.py`,
   `labeling_tab.py`와 동일한 `QSplitter::handle:hover { background:#60a5fa; }` 스타일 추가
   (`setHandleWidth(5)` 도 함께 맞춤).
2. `app/tabs/training_tab.py` — `side_panel`(메트릭·체크포인트 패널)의 `setMaximumWidth(220)`
   제거. `setMinimumWidth(150)`은 유지 — 사용자 확정: 리사이즈 상한 완전 무제한.
3. `app/tabs/inference_tab.py` — 우측 범례 패널의 `setFixedWidth(190)`을
   `setMinimumWidth(160)`으로 교체(최대값 없음).
4. `app/tabs/inference_tab.py` — 좌측 이미지 목록 패널(`_list_panel`)의
   `setMaximumWidth(180)` 제거. `setMinimumWidth(140)`은 유지.

### 검증 (직접 수행)
- 인터프리터: `C:\Users\Feel\anaconda3\python.exe` (Anaconda, 이 프로젝트의 실제 실행 환경 —
  Bash 툴 기본 `python`은 Windows Store 스텁이라 즉시 종료됨, 주의 필요).
- `QT_QPA_PLATFORM=offscreen` + PyQt6를 `app.core.project`보다 먼저 import하는 순서로
  DLL 로드 함정 회피.
- `TrainingTab`, `InferenceTab`을 오프스크린 `QApplication`에서 직접 인스턴스화해 속성 조회:
  - `side_panel.minimumWidth()=150`, `maximumWidth()=16777215`(QWIDGETSIZE_MAX, 즉 무제한) 확인.
  - `_list_panel.minimumWidth()=140`, `maximumWidth()=16777215` 확인.
  - 범례 위젯 `minimumWidth()=160`, `maximumWidth()=16777215` 확인.
  - 추론 탭 메인 스플리터 `styleSheet()`에 `"hover"` 포함 확인.
- `MainWindow()`를 직접 생성해 `python main.py` 방식 전체 기동(4개 탭 모두 로드) 예외 없이
  성공 확인 (`MainWindow created OK`).
- 코드 흐름 재확인: 4개 지점 모두 상수/스타일 값만 바뀌었고 다른 위젯의 `stretch factor`,
  레이아웃 구조는 그대로 유지 — 다른 회귀 없음.

### 변경 파일
`app/tabs/inference_tab.py`, `app/tabs/training_tab.py`만 변경. 세션 시작 시점에 이미
`git status`에 있던 `app/core/dataset.py`, `app/core/trainer.py`, `app/widgets/config_form.py`,
`docs/agents/leader-log.md`는 다른 작업 범위이므로 이번 커밋에서 제외.

### 커밋
`6355096` — `feat: UI 재편 라운드1 -- 리사이즈 상한 제거 + 스플리터 hover 통일`
(`git push`는 수행하지 않음 — 사용자 명시적 확인 필요)

### 다음 단계
- **완료 보고 아님** — 검증(Verification) 에이전트가 실제 UI 조작(스플리터 핸들 드래그로
  4개 패널이 상한 없이 늘어나는지, hover 시 색이 바뀌는지)까지 확인해야 한다. 이번 라운드는
  라운드 2·3(디자인 목업이 필요한 구조 변경) 범위 밖.

---

## 2026-08-20 — UI/UX 재편 라운드 2 (라벨링 탭만)

`docs/specs/ui-redesign-plan-2026-08-19.md` 라운드 2 대상 중 사용자가 범위를 라벨링 탭으로
명시적으로 좁힌 지시에 따라 구현. 디자인 목업(`docs/agents/design-log.md` 2026-08-20 항목,
Artifact `5df2af11-0642-4e69-8ddc-f545333eebca`)의 라벨링 탭 부분 + "구현 시 참고 — 주의사항"을
전제로 작업. 학습 탭·추론 탭의 라운드 2 항목은 이번에 손대지 않음.

### 무엇을 바꿨나
- `app/tabs/labeling_tab.py`
  - 좌 패널: `ImageBrowser`↔`ClassPanel`을 감싸던 `QVBoxLayout`(stretch 3/2 고정)을
    `QSplitter(Qt.Orientation.Vertical)`(`self._left_splitter`)로 교체. 각 위젯에
    `setMinimumHeight(80)` 부여, `setSizes([300, 200])`로 기존 3:2 비율 재현, 메인 좌우
    스플리터와 동일한 hover 스타일(`QSplitter::handle:hover { background:#60a5fa; }`) 적용.
  - 우 패널: 어노테이션목록 `QGroupBox`↔`LogPanel`을 감싸던 `QVBoxLayout`(stretch 2/3 고정)을
    `QSplitter(Qt.Orientation.Vertical)`(`self._right_splitter`)로 교체. 동일하게
    `setMinimumHeight(80)`, `setSizes([200, 300])`(2:3 재현), hover 스타일 적용.
  - 바깥쪽 좌/우 메인 스플리터(`self._splitter`)와 전체화면 토글(`_on_toggle_fullscreen`)
    로직은 건드리지 않음 — 서브스플리터는 `_left_panel`/`_right_panel` *내부*에만 추가됐고,
    전체화면 토글은 그 바깥쪽 패널 자체를 `setVisible()`로 숨기고 메인 스플리터 크기만
    저장/복원하므로 구조적으로 서로 간섭하지 않음.
- `app/widgets/class_panel.py`: 내부 `QListWidget`의 `setMaximumHeight(200)` 상한 제거.
  design-log 주의사항대로 위 좌 패널 서브스플리터 전환과 **같은 커밋**에 포함.

### 검증 (직접 수행)
- 스크립트: `verify_labeling_tab.py`(스크래치 디렉토리) — `QT_QPA_PLATFORM=offscreen`,
  `PyQt6.QtWidgets`를 `app.core.project`보다 먼저 import(R4 검증 로그의 DLL 함정 회피 패턴
  준수). **주의**: Bash 툴 기본 `python`은 Windows Store 스텁이라 즉시 종료(exit 49,
  출력 "Python"만) — 반드시 `C:\Users\Feel\anaconda3\python.exe` 절대경로로 실행해야 함.
- `LabelingTab`을 오프스크린 `QApplication`에서 직접 생성해 확인:
  - `_left_splitter`/`_right_splitter` 모두 `QSplitter` 인스턴스, `orientation()`이
    `Qt.Orientation.Vertical` 확인.
  - `_left_splitter.sizes()` = `[532, 355]` → 비율 1.499 (목표 3:2=1.5, 오차 무시 가능).
  - `_right_splitter.sizes()` = `[355, 532]` → 비율 0.667 (목표 2:3=0.667, 정확히 일치).
  - `class_panel._list.maximumHeight()` = `16777215`(`QWIDGETSIZE_MAX`, 무제한) 확인 —
    상한 제거 성공.
  - **전체화면 토글 회귀 확인**: `_act_fullscreen.setChecked(True)` → `_left_panel`/
    `_right_panel` 모두 `isVisible()=False`. `setChecked(False)`로 복귀 → 둘 다
    `isVisible()=True`, 바깥쪽 메인 스플리터 `sizes()`가 토글 전후 `[230, 960, 200]`으로
    동일(정상 복원), **좌/우 서브스플리터의 `sizes()`도 토글 전후 완전히 동일**
    (`[532, 355]` / `[355, 532]`) — 서브스플리터가 전체화면 토글에 영향받지 않음을 확인.
- `python main.py` 방식 전체 기동 확인: `MainWindow()`를 오프스크린으로 직접 생성 →
  `MAIN_WINDOW_OK`(예외 없음, 라벨링 탭 포함 4개 탭 모두 로드 성공). 비대화형 셸에서
  `app.exec()` 이벤트 루프 없이 종료되며 발생하는 exit code 127은 R4/R5 검증 로그에서도
  동일하게 관찰된 노이즈로 판단, 실제 stdout 로그(`MAIN_WINDOW_OK`)로 성공 확인.
- 다른 라벨링 탭 기능(이미지 브라우저 검색/정렬, 클래스 추가/삭제, 캔버스 도구, 로그패널,
  단축키)은 코드 흐름상 이번 변경(레이아웃 컨테이너 교체)과 무관 — `_connect_signals()`,
  시그널 배선, `keyPressEvent` 등 로직 코드는 전혀 수정하지 않았으므로 회귀 없음 확인.

### 변경 파일
`app/tabs/labeling_tab.py`, `app/widgets/class_panel.py`만 변경. `git status`로 이 2개
파일 외 다른 변경 없음 확인(세션 시작 시점의 `dataset.py`/`trainer.py`/`config_form.py`/
`leader-log.md`는 이 세션 시작 전 이미 다른 경로로 커밋 완료된 상태였음 — 이번 작업과 무관).

### 커밋
`f086636` — `feat: UI 재편 라운드2 — 라벨링 탭 좌/우 서브스플리터 전환`
(`git push`는 수행하지 않음 — 사용자 명시적 확인 필요)

### 다음 단계
- **완료 보고 아님** — 검증(Verification) 에이전트가 실제 UI 조작(스플리터 핸들 드래그,
  8개 클래스 스크롤 없이 표시 등 목업 대비 육안 확인)까지 확인해야 한다.
- 학습 탭·추론 탭의 라운드 2 항목(큐 박스↔진행상태 서브스플리터, 상단↔메인뷰어 서브스플리터,
  추론 탭 이미지 목록 트리 교체)은 이번 범위 밖 — 별도 라운드로 남아있음.

---

## 2026-08-20 — GitHub #2 라운드 A(프로젝트 전체 내보내기, export)

스펙: [docs/specs/voc-github-issues-2026-08-20.md](../specs/voc-github-issues-2026-08-20.md)
"요청 2 — 라운드 A" 절. 라운드 B(import)는 이번 범위 밖 — A 검증 통과 후 별도 위임.

### 변경
- **신규** `app/core/project_export.py` — Qt 비의존 순수 로직. `collect_export_entries()`가
  `images/`(`.thumbs/` 캐시 디렉토리 제외)·`annotations/`·`classes.json`·`project.json`은
  항상, `checkpoints/`·`user_models/`는 옵션에 따라 (절대경로, zip arcname) 목록을 계산.
  `default_export_filename()`이 `{project_name}_{yyyymmdd}.zip` 생성. zip 루트에 각 폴더가
  그대로 위치하도록 arcname을 구성(추후 라운드 B가 압축 해제 결과를 곧바로 프로젝트 폴더로
  쓸 수 있게).
- **신규** `app/widgets/project_export_dialog.py` — `ProjectExportDialog(QDialog)` +
  `_ProjectExportWorker(QThread)`. 워커는 `image_browser.py`의 `_FolderImportWorker`와
  동일한 패턴(파일 수 기준 `progress(done,total,name)` 시그널, 완료/에러를
  `finished(ok:bool, message:str)` 하나로 통합)을 따름. `zipfile`(표준 라이브러리)만 사용,
  외부 의존성 추가 없음. 체크박스 기본값: `checkpoints/` 미체크·`user_models/` 체크(확정된
  사용자 결정 반영), `user_models/` 옆에 "커스텀 모델 코드는 가져오기 후 모델 탭에서 다시
  로드해야 합니다" 안내 문구 배치. 취소 버튼(진행 중 워커에 cancel 플래그 전달, 부분 zip
  파일 삭제) 및 `closeEvent`에서 실행 중 워커 정리 처리 추가. 프로젝트를 열지 않고도 쓸 수
  있도록 `Project(path)`를 직접 구성(`open_existing()`/`set_current()` 미사용 — 부수효과
  없음).
- `app/widgets/project_start_dialog.py` — 최근 프로젝트 목록에 우클릭 컨텍스트 메뉴
  ("📦 내보내기…") 추가. 존재하지 않는 경로 선택 시 경고 후 목록 갱신.
- `app/core/i18n.py` — `project_export.*` 키 셋(ko/en) 추가.

### 검증(직접 수행, 스크래치 디렉토리 사용)
1. 합성 테스트 프로젝트(`testproj`: 이미지 3장 + `.thumbs` 캐시 1장, annotations 1개,
   classes.json, project.json, 가짜 checkpoint `.pt`, 가짜 `user_models/*.py`) 생성 후
   `collect_export_entries()` 단위 확인 — 기본 옵션(ckpt=False/models=True)에서
   `checkpoints/`는 제외, `user_models/`는 포함, `.thumbs`는 완전히 제외됨을 확인.
   반대 옵션(ckpt=True/models=False)도 확인.
2. `_ProjectExportWorker`를 실제 `QApplication`+이벤트루프로 구동해 zip 생성 →
   `zipfile.ZipFile`로 열어 내용물 검증 — `.thumbs` 미포함, `checkpoints/` 체크 해제 시
   미포함/체크 시 포함, `user_models/` 기본 포함 모두 실측 확인.
3. 대용량 시나리오(빈 파일 500장) — `progress` 시그널 503회 emit 확인, `QTimer`가 워커
   실행 중에도 계속 틱을 쌓아 이벤트 루프가 블로킹되지 않음을 확인, zip 파일 수(503개) 일치.
4. 에러 케이스 2건: (a) 프로젝트 폴더가 사라진 경우 — `finished(False, "프로젝트 폴더를
   찾을 수 없습니다.")`, zip 파일 미생성 확인. (b) 쓰기 권한 없는 경로(`C:\Windows\System32\
   config\`) 저장 시도 — `PermissionError`가 `finished(False, msg)`로 정상 전파, 부분 zip
   미생성 확인.
5. `ProjectExportDialog` 실제 생성 — 체크박스 기본값(`checkpoints`=False, `user_models`=True)
   실측 확인.
6. `python main.py`와 동등한 절차(PyQt6 → `app.core.project` → `app.main_window.MainWindow`
   → `app.widgets.project_start_dialog.ProjectStartDialog` 순 import, 오프스크린 플랫폼)로
   기동 확인 — 예외 없음, 컨텍스트 메뉴 슬롯 연결 확인.
- 검증 스크립트: 스크래치 디렉토리 `verify_export.py`/`verify_export_large.py`(프로젝트
  저장소 밖, 커밋 대상 아님).

### 변경 파일
`app/core/project_export.py`(신규), `app/widgets/project_export_dialog.py`(신규),
`app/widgets/project_start_dialog.py`, `app/core/i18n.py`. `git status`로 이 4개 파일
외 다른 변경 없음 확인.

### 커밋
`911f85a` — `feat: 프로젝트 전체 내보내기(export) 기능 추가 — GitHub #2 라운드A`
(`git push`는 수행하지 않음 — 사용자 명시적 확인 필요)

### 다음 단계
- **완료 보고 아님** — 검증(Verification) 에이전트의 실제 UI 조작(우클릭 메뉴 → 다이얼로그
  → 저장 경로 선택 → 실행 → 진행률/완료 메시지 육안 확인) 확인이 남아있음. "주요 기능 추가"
  라운드이므로 골든 패스 수준 검증 필요.
- 검증 통과 시 스펙에 명시된 대로 라운드 B(프로젝트 가져오기, import)로 곧바로 이어짐.

---

## 2026-08-20 — 프로젝트 가져오기(import) 추가 — GitHub #2 라운드B (요청2 마지막 라운드)

`docs/specs/voc-github-issues-2026-08-20.md` "요청 2 · 라운드 B" 구현. **이 라운드가
GitHub #2 요청2(프로젝트 export/import)의 마지막 라운드다** — 라운드 A(export, 커밋
`911f85a`, 검증 통과 `d42fe46`) 다음 순서로 이어서 진행.

### 변경
- `app/core/project_export.py` (기존 export 로직에 이어 확장, 같은 파일 — export/import가
  같은 zip 포맷을 알아야 하므로 자연스럽게 한 파일에 배치):
  - `ProjectZipError`, `ProjectImportCancelled` 예외, `ProjectImportResult` 데이터클래스 추가.
  - `validate_project_zip(zf)` — `images/`, `annotations/`, `classes.json` 존재 확인
    (`project.json`은 `open_existing()`이 없어도 자동 생성 가능해 필수에서 제외).
  - `resolve_import_dir_name(dest_root, base_name)` — 충돌 시 `_imported`, `_imported_2`…
    순 증가, 기존 폴더 절대 덮어쓰지 않음(사용자 확정 정책 그대로 구현).
  - `_resolve_member_target(dest_dir, arcname)` — zip slip 방지: 절대경로/드라이브 문자/`..`
    상위 이동을 포함한 arcname을 `None`으로 판정해 호출측이 해당 항목만 건너뛰게 함(전체
    거부가 아니라 항목 단위 스킵 — 스펙이 허용한 두 방식 중 항목 스킵을 선택, `skipped` 카운트로
    사용자에게 안내).
  - `collect_import_plan(zf, dest_dir)` — `(ZipInfo, 안전한 해제 대상 경로)` 목록 + skip 개수.
  - `import_project_zip(zip_path, dest_root, progress_cb=None, should_cancel=None) ->
    ProjectImportResult` — `collect_export_entries()`가 만든 zip 구조의 역연산. 손상된
    zip(`BadZipFile`, `testzip()` 실패)과 필수 항목 누락은 `ProjectZipError`로 방어적 처리.
    실패/취소 시 이미 만든 대상 폴더를 `shutil.rmtree`로 롤백.
- `app/core/project.py` — `add_recent(path)` 공개 함수 추가. 기존 `_touch_recent()`와 달리
  `last_project`(마지막 열린 프로젝트, 앱 재시작 시 자동 복원용)는 건드리지 않음 — 가져오기는
  프로젝트를 "연" 것이 아니라 최근 목록에만 반영해야 하므로 부수효과를 분리.
- `app/widgets/project_import_dialog.py` (신규) — `ProjectImportDialog` + `_ProjectImportWorker
  (QThread)`. 라운드 A의 `_ProjectExportWorker`와 동일 패턴(진행률 시그널 + 성공여부 포함
  finished 시그널 하나). export 다이얼로그와 달리 옵션 체크박스가 없어(가져오기는 zip 내용을
  그대로 복원) 구조를 단순화 — 통합하지 않고 별도 파일로 분리(export/import 성격이 다르고
  워커 로직도 다름, 라운드 A와 같은 판단 기준 적용).
- `app/widgets/project_start_dialog.py` — 새 프로젝트/프로젝트 열기 버튼 아래 별도 줄에
  "📥 가져오기…" 버튼 추가. `QFileDialog.getOpenFileName`으로 zip 선택 → `ProjectImportDialog`
  실행 → 성공 시 `proj.add_recent()`로 최근 목록 반영 후 목록 갱신(자동으로 열지는 않음 —
  과설계 방지, 사용자가 필요하면 최근 목록에서 직접 열도록).
- `app/core/i18n.py` — `project_import.*` 키 셋(ko/en) 추가. 버전 호환성 경고 문구
  (`project_import.invalid_zip`, `.skipped_warning`)에 스펙이 요구한 "가져온 프로젝트에
  문제가 있을 수 있습니다" 수준 안내를 그대로 포함.

### 검증(직접 수행, 스크래치 디렉토리 사용)
스크립트: `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\
56a2e70d-4430-40c3-96ed-f10c2f90fcf9\scratchpad\test_import.py` (저장소 밖, 커밋 대상 아님).
1. **왕복(round-trip) 테스트** — 합성 프로젝트(이미지 2장 중 1개는 하위폴더, `.thumbs` 캐시,
   annotations JSON, classes.json, checkpoint, user_models) 생성 → `collect_export_entries()`로
   실제 zip 생성 → 이번에 만든 `import_project_zip()`으로 가져오기. 이미지 바이트(sha256 일치),
   annotations/classes.json 내용 일치, checkpoint/user_models 포함 확인, `.thumbs` 캐시는
   내용이 이관되지 않음(빈 표준 폴더만 `ensure_dirs()`가 새로 생성) 확인. **통과**.
2. **이름 충돌 재현** — 대상 위치에 `CollisionProj` 폴더가 이미 있는 상태에서 같은 zip을 2회
   연속 가져오기 → 1차 `CollisionProj_imported`, 2차 `CollisionProj_imported_2`로 정확히 증가.
   기존 폴더의 sentinel 파일 내용 무변경, `images/` 등 프로젝트 구조가 전혀 생기지 않음(전혀
   건드려지지 않음) 확인. **통과**.
3. **zip slip 공격 재현** — `../../evil_outside.txt`, `../evil2.txt`를 포함한 악의적 zip을
   직접 제작해 가져오기 시도 → 두 항목 모두 skip(2/2), 나머지 정상 3개 항목은 정상 추출,
   대상 디렉토리 밖 어디에도(`scratchpad/`, 그 상위) 파일이 생성되지 않음 확인. **통과**.
4. **손상된 zip 재현** — (a) `images/`·`classes.json` 등 필수 항목이 전혀 없는 zip(무관한
   파일 하나만 포함) → `ProjectZipError`로 명확히 거부. (b) zip 형식이 아닌 순수 바이트 더미
   파일 → `zipfile.BadZipFile` → `ProjectZipError`로 변환되어 크래시 없이 거부. **통과**.
5. `python main.py` 기동 확인 — PyQt6 → `app.core.project` 순서 유지, `ProjectStartDialog`
   생성 시 `_btn_import` 존재 확인, 실제 앱 기동 시 예외 없음(콘솔의 cp949 로깅 인코딩 경고는
   `PYTHONIOENCODING=utf-8`에서는 발생하지 않는 기존 환경 이슈로, 이번 변경과 무관 — 앱 기동
   자체는 두 경우 모두 정상).
6. 라운드 A(export) 재확인 — `ProjectExportDialog`/`_ProjectExportWorker` import 및
   `ProjectStartDialog` 구성 시 export 버튼·컨텍스트 메뉴 정상 연결, 코드 변경 없음(라운드 B는
   같은 파일에 함수만 추가) 확인.

### 변경 파일
`app/core/project_export.py`, `app/core/project.py`, `app/widgets/project_start_dialog.py`,
`app/core/i18n.py`, `app/widgets/project_import_dialog.py`(신규). `git status`로 이 5개 파일
외 다른 변경 없음 확인(세션 시작 시 이미 존재하던 `dataset.py`/`trainer.py`/`config_form.py`/
`leader-log.md` 변경은 이번 작업과 무관 — 커밋에 포함하지 않음).

### 커밋
`4129f10` — `feat: 프로젝트 가져오기(import) 기능 추가 — GitHub #2 라운드B`
(`git push`는 수행하지 않음 — 사용자 명시적 확인 필요)

### 다음 단계
- **완료 보고 아님** — 검증(Verification) 에이전트의 실제 UI 조작(가져오기 버튼 클릭 → zip
  선택 → 다이얼로그 → 진행률/완료 메시지, 라운드 A로 실제 만든 zip으로 골든 패스 확인) 확인이
  남아있음. "주요 기능 추가" 라운드이므로 골든 패스 수준 검증 필요.
- 검증 통과 시 **GitHub #2 요청2(export/import)가 전부 완료** — `docs/roadmap.md` 갱신 필요.

---

## 2026-08-20 — 기능 아이콘 SVG화 확장판 (Artifact `7876ed3e` 실행 순서 1단계)

`docs/agents/design-log.md` "4탭 디자인 톤 홀리스틱 재검토" 항목이 승인한 통합 목업(Artifact
`7876ed3e-e6ef-4d8b-92cb-cd2fecf2d98a`) 7단계 중 1단계 — 기능 아이콘 19종 SVG화. 리더가
지정한 대상(A~E) 전부 처리.

### 변경 내용
- **`app/resources/icons/` 신설** — SVG 22개(`tool_polygon`/`tool_brush`/`tool_bucket`/
  `tool_eraser`/`tool_eraser_flood`/`tool_select`/`tool_pan`/`undo`/`trash`/`eye`/`check`/
  `sparkle`/`fullscreen`/`refresh`/`folder`/`broom`/`clipboard`/`status_dot`/`status_ring`/
  `status_done`/`status_error`/`status_square`). 전부 24×24 뷰박스, 스트로크
  1.6px(체크마크류만 1.8px), `stroke="currentColor"`(또는 `fill="currentColor"`) — 새 색상
  팔레트 도입 없음, 로드 시 문자열 치환으로 앱 표준값을 입힘. 22개 파일이지만 여러 UI
  지점에서 재사용(예: `folder.svg`는 main_window 프로젝트폴더열기 + log_panel 로그폴더열기
  2곳, `check.svg`는 라벨링 OK 버튼 + image_browser "ok" 상태기호 2곳, `status_ring`은
  image_browser "미작업" + training_progress_dialog "waiting" 2곳)해 지시사항의 "19종"
  범위를 커버.
- **`app/widgets/icons.py` (신규)** — `icon(name, color, size)`/`pixmap(name, color, size)`.
  SVG 텍스트에서 `currentColor`를 지정 색으로 치환 후 `QSvgRenderer`로 `QPixmap` 렌더링,
  `functools.lru_cache`로 (이름,색상,크기) 단위 캐시. QIcon을 다루므로 CLAUDE.md 규칙대로
  `app/core/`가 아닌 `app/widgets/`에 배치(Qt 의존 유틸은 widgets 인접 배치가 관례에 부합).
- **A. `labeling_tab.py` 툴바 13개** — `tool_action()`의 이모지 인자를 아이콘 이름으로 변경,
  `QAction(svg_icon(name), "", self)`로 재구성. 나머지 6개(실행취소/전체지우기/
  어노테이션표시/OK/자동라벨링/전체화면)도 동일 패턴. 툴바 스타일시트의 `font-size:16px`
  제거하고 `tb.setIconSize(QSize(20,20))`으로 대체 — 체크 상태 시각 구분(배경 `#1e3a5f`)은
  `main.py`의 기존 `QToolButton:checked` 규칙이 그대로 적용되므로 아이콘 자체 색상 스왑
  로직은 추가하지 않음(불필요한 복잡도 회피).
- **B. 아이콘 전용 버튼 5개** — `main_window.py`(새로고침/폴더열기), `log_panel.py`(정리/
  폴더), `settings_dialog.py`(클립보드) — `QPushButton("이모지")` → `QPushButton()` +
  `setIcon()`/`setIconSize()`. 텍스트가 없어지므로 `font-size` 스타일 제거.
- **C. `image_browser.py` 상태기호 3종** — 기존엔 `f"{sym}  {text}"` 형태로 유니코드 기호를
  텍스트에 직접 붙이던 방식(폰트 렌더링이라 굵기 제어 불가)을 `item.setIcon(0, ...)` +
  `item.setText(0, 텍스트만)`으로 전환해 실제 벡터 스트로크로 "선굵기 확대" 요구를 충족.
  색상도 목표값대로 `#6ddf6d`→`#10b981`(라벨완료), `#5ba8ff`→`#60a5fa`(OK, `check.svg`
  재사용), `#999999`→`#4b5563`(미작업) 교체. 범례 행도 `QLabel` 텍스트 기호 → 아이콘
  픽스맵 + 텍스트 라벨 조합으로 변경. `_tree.setIconSize(QSize(14,14))` 추가.
- **D. `training_progress_dialog.py` STATUS_ICON 5종** — `STATUS_ICON`(이모지 dict) →
  `STATUS_ICON_NAME`(SVG 이름 dict)으로 개명, `update_queue()`가 `QListWidgetItem(icon, text)`
  생성자로 아이콘+텍스트를 함께 넣도록 변경. **사이드이펙트 발견**: `app/tabs/training_tab.py`
  가 같은 모듈에서 `STATUS_ICON`을 직접 import해 자체 학습 큐 리스트(`_refresh_queue_list`)에
  동일 이모지를 쓰고 있었음 — 개명만 하면 `ImportError`가 나므로, "공유 심볼의 모든 호출부를
  먼저 grep한다" 원칙에 따라 `training_tab.py`도 함께 `STATUS_ICON_NAME` + `svg_icon()`으로
  전환(같은 라운드·같은 커밋에서 처리, 절반만 마이그레이션된 상태로 남기지 않음).
- **E. `log_panel.py` CRITICAL** — `LEVEL_ICON["CRITICAL"]`을 `"🚨"` → `"■"`(U+25A0) 텍스트
  문자로 교체. DEBUG/INFO/WARNING/ERROR와 동일하게 이 값은 QListWidgetItem 텍스트 안에 직접
  섞여 들어가는 인라인 문자라서 SVG/QIcon화가 불필요 — 나머지 4개와 같은 "플레인 유니코드
  기호" 방식을 그대로 따르는 것이 더 단순하고 일관적이라 판단(SVG로 만드는 대신 문자 1개
  치환으로 근본 원인인 "컬러 이모지 폰트" 문제 해결).

### 범위 밖 확인 (건드리지 않음)
`i18n.py`의 툴팁 텍스트 안 이모지(예: "📐 폴리곤 [Q]\n...")는 텍스트 문자열이지 버튼 아이콘이
아니므로 유지 — 지시사항의 "텍스트 변경 없음, 아이콘만 교체" 원칙 그대로. `model_tab.py`/
`auto_label_dialog.py`/`export_dialog.py`/`settings_dialog.py`의 탭제목·그룹박스·텍스트있는
버튼 이모지, `image_browser.py`의 폴더 헤더 `📁` 등은 "장식 이모지 제거"(다음 라운드) 대상이라
이번 라운드에서 제외.

### 검증(직접 수행, 스크래치 디렉토리 사용)
스크립트: `C:\Users\Feel\AppData\Local\Temp\claude\d--segmentation-model\
40989d09-9093-4389-bdea-4fb6757d53b9\scratchpad\smoke*.py` (저장소 밖, 커밋 대상 아님).
1. `py_compile`로 변경 파일 8개 전부 구문 오류 없음 확인.
2. `QT_QPA_PLATFORM=offscreen` 헤드리스 환경에서 SVG 22개 전부 `icon()`/`pixmap()`으로 렌더링
   — `isNull()` False 확인(전부 정상 렌더링).
3. 임시 프로젝트 생성 후 `MainWindow`/`ImageBrowser`/`TrainingProgressDialog`/`LogPanel`/
   `SettingsDialog`/`TrainingTab`/`LabelingTab` 전부 생성 — 예외 없이 통과.
4. `TrainingProgressDialog.update_queue()`에 waiting/running/done/error/stopped 5개 상태의
   가짜 Job을 넣어 호출 — 5개 아이템 모두 아이콘 `isNull()` False 확인.
5. 실제 이미지 파일 1개로 `ImageBrowser` 트리 아이템 생성 + `refresh_item()` 재호출 — 아이콘·
   텍스트 정상 갱신 확인.
6. `python main.py`를 통한 실제 GUI 기동/조작(라벨링 탭 툴바 클릭 등)은 미수행 — 검증
   에이전트가 실제 창을 띄워 확인 필요.

### 변경 파일
`app/resources/icons/*.svg`(신규 22개), `app/widgets/icons.py`(신규), `app/main_window.py`,
`app/tabs/labeling_tab.py`, `app/tabs/training_tab.py`, `app/widgets/image_browser.py`,
`app/widgets/log_panel.py`, `app/widgets/settings_dialog.py`,
`app/widgets/training_progress_dialog.py`. `git status`로 이 파일들 외 다른 변경 없음 확인
(세션 시작 시 이미 존재하던 `docs/agents/design-log.md`/`docs/agents/leader-log.md`/
`docs/roadmap.md`의 미커밋 변경은 이번 작업과 무관 — 커밋에 포함하지 않음).

### 커밋
`2ad0165` — `feat: 기능 아이콘 19종 SVG화 — 이모지 대신 QIcon/QSvgRenderer 라인 아이콘`
(`git push`는 수행하지 않음 — 사용자 명시적 확인 필요)

### 다음 단계
- **완료 보고 아님** — 검증 에이전트가 `python main.py`로 실제 창을 띄워 라벨링 탭 툴바 13개
  아이콘의 시각적 형태·체크 상태 배경, `main_window`/`log_panel`/`settings_dialog` 아이콘 전용
  버튼 클릭 동작, `image_browser` 상태기호 색상, 학습 큐(진행 다이얼로그 + 학습 탭 본문 둘 다)
  상태 아이콘, 로그 패널 CRITICAL 로그 표시를 확인해야 함. 이번 라운드는 리더가 "주요 기능
  추가"로 분류하지는 않았으나(순수 시각 교체, 로직 변경 없음) 19개 지점 전부를 실제로 눈으로
  확인하는 것이 안전.
- 통과 시 `docs/roadmap.md`의 "아이콘/이모지 → 미니멀 디자인" 항목 중 1단계 체크 표시, Artifact
  `7876ed3e` 실행 순서 2단계(장식 이모지 제거, `model_tab.py` 포함)로 진행 가능.

---

## 2026-08-20 — 장식 이모지 제거 라운드 마무리 (i18n.py + 폴더 트리 아이콘)

### 배경
이전 구현 에이전트가 "장식 이모지 제거" 라운드(승인된 통합 디자인 목업 7단계 실행안의
2단계, Artifact `7876ed3e`) 작업 중 API 세션 한도로 중단됨. 작업트리에 19개 파일의
미커밋 변경이 남아있었고, 리더가 `py_compile` + diff 검토로 문법 오류 없음·일관된 처리를
이미 확인한 상태에서 이어받음. 해당 19개 파일은 재작업하지 않고 그대로 유지.

### 이어서 수행한 작업
1. **`app/core/i18n.py` 전체** — ko/en 두 언어 딕셔너리(총 487→484줄) 전수 조사(정규식
   유니코드 범위 스캔: `\U0001F300-\U0001FAFF`, `\U00002300-\U000023FF`,
   `\U00002600-\U000027BF`, `\U0001F1E6-\U0001F1FF`, `\uFE0F`)로 96곳의 선행 이모지를
   찾아 제거, 텍스트는 그대로 보존. `▶`/`■`/`↺`/`↶` 같은 도형·화살표 기호는 이미 완료된
   다른 19개 파일에서도 손대지 않은 것을 diff로 확인 후 동일하게 유지(이 프로젝트에서는
   "이모지"로 취급하지 않는 기존 관례).
   - `menu.settings`("⚙️" 단독값)와 `menu.export`("📤" 단독값)는 텍스트가 아니라 버튼의
     유일한 표시 수단이라 단순 삭제 시 빈 버튼이 되는 회귀가 발생 — 두 키를 아예 삭제하고
     `app/main_window.py`의 해당 버튼을 `svg_icon()` 기반 QIcon 버튼으로 전환(기존
     `_btn_switch`/`_btn_open_folder`와 동일 패턴 재사용).
   - 이를 위해 `app/resources/icons/gear.svg`(설정, sliders 스타일), `export.svg`(내보내기,
     upload 스타일) 2개 신규 SVG 추가 — 기존 `icons.py` 로더(`currentColor` stroke 치환)
     그대로 사용.
2. **`app/widgets/image_browser.py` 폴더 트리 헤더 아이콘** — `_make_folder_item()`의
   `📁  {folder_name}  ({count})` 텍스트에서 이모지만 제거하고, 이미 존재하던
   `app/resources/icons/folder.svg`를 `svg_icon("folder", "#60a5fa", _STATUS_ICON_SIZE)`로
   렌더링해 `item.setIcon(0, ...)`로 부착(파일 아이템의 상태 아이콘과 동일한 14px 크기로
   통일). 관련 docstring의 `📁` 언급도 이모지만 제거.
3. **전체 재스캔** — `app/` 전체를 동일 정규식으로 재스캔해 누락분 발견 후 수정:
   - `i18n.py`의 `train.empty_queue_msg`(ko/en) — 문장 중간에 박혀있던 `➕` 리터럴
     2곳(선행 위치가 아니라 자동 스트립 스크립트가 못 잡은 부분, 수작업으로 제거).
   - `training_tab.py`의 학습 중지 상태 라벨 `⏸️` 접두 3곳(505/662/668번 줄) — 같은 파일의
     다른 상태 라벨(🎯/✅ 등)은 이미 이전 에이전트가 제거했는데 이 3곳만 누락됐던 것으로 보임.
   - 재스캔 후 남은 13곳은 전부 라운드 1에서 확정된 예외(로그레벨 기호 `⚠`/`✖`,
     `model_tab.py`의 `✓`/`✗` 검증 결과, `settings_dialog.py`의 국기 이모지·복사 확인 `✓`,
     `config_form.py`의 `⚠` 경고 접두)와 정확히 일치 — 추가 조치 없음.

### 검증(직접 수행)
- `py_compile`로 `app/` 전체 재귀 컴파일 — 오류 0건.
- `QT_QPA_PLATFORM=offscreen` 헤드리스 환경에서 `MainWindow()` 실제 생성 —
  `app/core/i18n.py`, `app/main_window.py`(신규 아이콘 버튼 포함), 4개 탭 전부를
  임포트·구성하며 예외 없이 통과 확인.
- `python main.py`를 통한 실제 GUI 조작(라벨링/학습/추론 탭 골든 패스)은 미수행 —
  검증 에이전트 확인 필요.

### 변경 파일 (총 22개, 커밋 `b33491d`)
`app/core/i18n.py`, `app/main_window.py`, `app/core/inference_engine.py`,
`app/core/logger.py`, `app/model_presets/__init__.py`, `app/tabs/inference_tab.py`,
`app/tabs/model_tab.py`, `app/tabs/training_tab.py`, `app/widgets/auto_label_dialog.py`,
`app/widgets/auto_label_preview_dialog.py`, `app/widgets/config_form.py`,
`app/widgets/export_dialog.py`, `app/widgets/image_browser.py`, `app/widgets/log_panel.py`,
`app/widgets/model_preset_dialog.py`, `app/widgets/project_export_dialog.py`,
`app/widgets/project_import_dialog.py`, `app/widgets/project_start_dialog.py`,
`app/widgets/settings_dialog.py`, `app/widgets/training_progress_dialog.py`(이상 19개는
이전 에이전트가 이미 수정한 것을 그대로 커밋에 포함), `app/resources/icons/gear.svg`(신규),
`app/resources/icons/export.svg`(신규).

### 커밋
`b33491d` — `feat: 장식 이모지 제거 라운드 마무리 — i18n.py 전체 + 폴더 트리 아이콘 SVG화`
(`git push`는 수행하지 않음 — 사용자 명시적 확인 필요)

### 다음 단계
- **완료 보고 아님** — 검증 에이전트가 `python main.py`로 실제 창을 띄워 4개 탭
  (모델/라벨링/학습/추론) 이름, 설정 다이얼로그, 프로젝트 내보내기/가져오기 다이얼로그,
  학습 큐·진행 다이얼로그, 상단 코너의 새 설정/내보내기 아이콘 버튼 클릭 동작,
  이미지 브라우저 폴더 트리 아이콘 표시를 실제로 확인해야 함. 이번 라운드는 순수 텍스트/
  아이콘 교체이나 버튼 2개를 아이콘 전용으로 전환하는 구조 변경이 포함되어 있어 클릭 동작
  실제 확인이 특히 중요.
- 통과 시 Artifact `7876ed3e` 7단계 실행안의 2단계(장식 이모지 제거) 완료 처리,
  `docs/roadmap.md`의 관련 항목 갱신.

---

## 2026-08-20 — model_tab.py 에디터/로그 팔레트 앱 표준화 (Artifact `7876ed3e` 3단계)

`docs/agents/design-log.md` "4탭 디자인 톤 홀리스틱 재검토" 발견 1번(심각도 높음) 대상.
`app/tabs/model_tab.py`의 코드 에디터·로그 패널이 GitHub 다크 테마 계열 별도 팔레트를
쓰던 것을 `main.py` 앱 표준 팔레트로 교체.

### 구조 판단
이 파일은 Python 구문 강조(`_PythonHighlighter`)가 필요해 다른 탭과 구조가 다르다는
정당한 이유가 있음 — 완전히 갈아엎지 않고 "배경/테두리/성공/실패/정보" 구조색은 표준
토큰으로 전량 교체하되, 구문 강조 5종(키워드/문자열/주석/숫자/torch·nn)은 카테고리
구분 기능 자체는 유지한 채 색상 값만 표준 팔레트 계열의 명도 변형으로 재매핑했다
(절충— CLAUDE.md 지시사항의 "표에 없는 세분화된 강조색은 표준 accent/텍스트 톤 범위
안에서 유사값" 허용 범위 활용).

### 색상 매핑표
| 용도 | 기존(GitHub 테마) | 신규(앱 표준) | 근거 |
|---|---|---|---|
| 에디터 배경 | `#0D1117` | `#111418` | 표준 입력창/에디터 배경(가장 어두움) |
| 로그 패널 배경 | `#0A0E14` | `#111418` | 위와 동일 토큰으로 통일(표에 별도 로그 배경 없음) |
| 에디터/로그 기본 텍스트 | `#D4D4D4`/`#C9D1D9` | `#e5e7eb` | 표준 기본 텍스트 |
| 검증/로드 성공 상태·`[OK]` 로그 | `#3fb950` | `#10b981` | 표준 성공색 |
| 검증/로드 실패 상태·`[ERR]` 로그 | `#f85149` | `#f87171` | 표준 에러색 |
| `[WARN]` 로그 | `#d29922` | `#fbbf24` | 표준 경고색 |
| `[INFO]` 로그 | `#79c0ff` | `#60a5fa` | 표준 accent |
| 구문 강조 — 키워드 | `#569CD6` | `#60a5fa` | accent |
| 구문 강조 — 문자열 | `#CE9178` | `#fbbf24` | 경고 톤(표 밖 세분화 — 문자열/경고 모두 amber 계열이라 색맹 접근성 측면 재검토 여지 있음, 급하지 않으면 유지) |
| 구문 강조 — 주석 | `#6A9955` | `#9ca3af` | 보조 텍스트(주석은 원래 저대비가 관례) |
| 구문 강조 — 숫자 | `#B5CEA8` | `#10b981` | 성공 톤 |
| 구문 강조 — torch/nn/F | `#4EC9B0` | `#34d399` | 성공 톤(밝은 명도 변형, `design-log.md` 팔레트 참조표에 이미 등재된 기존 확장 토큰) |

`background:#1e3a5f`(프리셋 버튼)·`background:#065f46`(로드 버튼)는 GitHub 테마가 아니라
`design-log.md` "팔레트 참조표"에 이미 등재된 앱 확장 톤이라 그대로 유지, 손대지 않음.

### 검증
`py -c "import ast; ast.parse(...)"`로 문법 확인 통과. 실제 GUI 렌더링(에디터 신택스
하이라이팅 가독성, 로그 패널 색상 대비 등)은 미확인 — 검증 에이전트가 `python main.py`로
모델 탭을 열어 코드 입력→검증→로드 골든 패스를 실제로 확인해야 함.

### 변경 파일
`app/tabs/model_tab.py`

### 커밋
`a8ac52d` — `refactor: model_tab.py 에디터/로그 팔레트를 앱 표준으로 정규화`
(`git push`는 수행하지 않음 — 사용자 명시적 확인 필요)

### 다음 단계
- **완료 보고 아님** — 검증 에이전트 확인 필요. 통과 시 Artifact `7876ed3e` 7단계

---

## 2026-08-20 — loss_chart.py matplotlib 배색을 앱 표준으로 정규화 (Artifact 4단계)

### 배경
`design-log.md` "4탭 디자인 톤 홀리스틱 재검토" 발견 2번 — `loss_chart.py`가 독자 팔레트
(`#1e1e1e`/`#2d2d2d`/`#4fc3f7`/`#ef9a9a` 등)를 정의해 주변 Qt UI 톤과 이질적이었음.
matplotlib은 Qt 스타일시트를 상속받지 못하므로 색상은 Python 코드에서 직접 지정해야 하는
기술적 한계는 그대로 두고, 하드코딩 값만 앱 표준 팔레트로 교체.

### 색상 매핑표
| 용도 | 기존 | 신규(앱 표준) | 근거 |
|---|---|---|---|
| Figure facecolor | `#1e1e1e` | `#111418` | 표준 배경(가장 어두움) |
| Axes facecolor(패널) | `#2d2d2d` | `#1f2329` | 표준 패널 배경 |
| Train loss 선 | `#4fc3f7` | `#60a5fa` | 표준 accent |
| Val loss 선 | `#ef9a9a` | `#f87171` | 표준 에러 계열 |
| 그리드 | `#3a3a3a` | `#374151` | 표준 테두리 |
| epoch 경계 세로선 | `#555555` | `#374151` | 표준 테두리(그리드와 통일) |
| 스파인(축 테두리) | `#555555` | `#374151` | 표준 테두리 |
| 축 라벨/제목 텍스트 | `#cccccc`/`#eeeeee` | `#e5e7eb` | 표준 기본 텍스트 |
| 눈금(tick) 텍스트 | `#cccccc` | `#9ca3af` | 표준 보조 텍스트로 세분화 |
| 범례 배경/테두리 | `#3a3a3a`(배경만) | 배경 `#1f2329` + 테두리 `#374151` | 패널 배경과 통일, 테두리 명시 추가 |

시리즈가 2개(train/val)뿐이라 `#34d399`/`#fbbf24` 등 확장 참조는 사용하지 않음 — 새 색상
추가 없이 지시된 매핑 범위 안에서만 교체.

### 검증
`ast.parse()`로 문법 확인 통과. 실제 GUI 렌더링(학습 탭 손실 그래프 시각 대비)은 미확인 —
검증 에이전트가 `python main.py`로 학습 탭을 열어 그래프가 실제로 앱 톤과 어울리는지
확인해야 함.

### 변경 파일
`app/widgets/loss_chart.py`

### 커밋
`e76361a` — `refactor: loss_chart.py matplotlib 배색을 앱 표준 팔레트로 정규화`
(`git push`는 수행하지 않음 — 사용자 명시적 확인 필요)

### 다음 단계
- **완료 보고 아님** — 검증 에이전트 확인 필요. 통과 시 Artifact `7876ed3e` 7단계 실행안
  중 5단계 이후로 진행 가능.

---

## 2026-08-20 — 학습 탭 큐 영역 서브스플리터 전환 (Artifact `7876ed3e` 5단계, 학습 탭 부분)

### 배경
`docs/agents/design-log.md` "2026-08-19 — UI/UX 재편 라운드 2 목업"과 "2026-08-20 — 4탭
디자인 톤 홀리스틱 재검토"(실행 순서 5단계: 학습 탭 큐 서브스플리터)에 따라, 사용자가 짚은
"큐 리스트를 레이아웃별로 움직일 수 없고 정보가 부족하다"는 불편을 해소.

### 변경
`app/tabs/training_tab.py` `_build_ui()`:
- 기존: `right_layout`(QVBoxLayout)에 CUDA 배너 → `queue_box`(큐 관리 QGroupBox, 내부
  `_queue_list.setMaximumHeight(140)` 고정) → 진행바 → 상태 행 → `h_splitter`(그래프+사이드
  패널)를 순서대로 addWidget/addLayout — 큐 리스트는 140px로 고정, 사용자가 리사이즈 불가.
- 변경 후: `queue_box`(큐 관리)와 `monitor_panel`(진행바+상태 행+기존 `h_splitter`)을 새
  `self._queue_splitter`(`QSplitter(Qt.Orientation.Vertical)`)의 두 pane으로 분리.
  라벨링 탭 라운드 2 구현(`app/tabs/labeling_tab.py`, 커밋 `f086636`)의 서브스플리터 패턴을
  그대로 재사용 — handle width 5, hover 색상 `#374151`→`#60a5fa`.
- `_queue_list.setMaximumHeight(140)` 제거 (대신 `queue_layout.addWidget(self._queue_list,
  stretch=1)`) — 스플리터 전환과 **같은 커밋**에서 함께 처리해 레이아웃 붕괴 방지.
- 초기 비율: `self._queue_splitter.setSizes([260, 10000])` — 기존 큐 박스의 자연스러운
  높이(약 260px: 이름/모델 추가 행 + 큐 목록 140px + 제어 버튼 행 + ETA 라벨 + 그룹박스
  여백)와 동일한 픽셀 비율로 지정, 나머지는 h_splitter 패턴(`[10000, 180]`)과 동일하게 큰
  값으로 확장 pane 표시. `setStretchFactor(0, 0)` / `setStretchFactor(1, 1)`로 창 리사이즈
  시에도 모니터링 영역이 우선 확장되도록 함(기존 stretch=1 동작 재현).
- `queue_box.setMinimumHeight(120)`, `monitor_panel.setMinimumHeight(150)` 추가 — 완전
  붕괴(0px) 방지.
- CUDA 배너, ETA 라벨, 3열 메트릭 테이블 등은 건드리지 않음 — 진행바/상태 행/`h_splitter`는
  `monitor_panel`이라는 새 컨테이너 QWidget으로 옮겨졌을 뿐 내부 구조·시그널 연결은 그대로.
- **범위 확인**: `app/tabs/inference_tab.py`는 다른 구현 에이전트가 동시 작업 중이라
  건드리지 않음.

### 검증
- `ast.parse()` 문법 확인 통과.
- `QT_QPA_PLATFORM=offscreen`으로 `TrainingTab()` 헤드리스 인스턴스화 성공 — 예외 없음.
  `_queue_splitter.sizes()` → `[120, 355]`(오프스크린 소형 창 기준, `setMinimumHeight`
  제약으로 인한 값), `_queue_list.maximumHeight()` → `16777215`(Qt 기본값, 고정 상한
  제거 확인).
- 실제 GUI에서 사람이 드래그해보는 리사이즈 동작, 실행 시 초기 비율이 이전과 시각적으로
  동일한지는 **미확인** — 검증 에이전트가 `python main.py`로 학습 탭을 열어
  (1) 앱 시작 직후 큐 영역 높이가 이전과 체감상 동일한지, (2) 핸들을 드래그해 큐 리스트를
  더 크게/작게 조절할 수 있는지, (3) 여러 작업을 큐에 추가했을 때 리스트가 확장된 영역에서
  스크롤 없이 더 많이 보이는지 확인 필요.

### 변경 파일
`app/tabs/training_tab.py`

### 커밋
`a32a8b5` — `feat: 학습 탭 큐 영역을 세로 서브스플리터로 전환 — 자유 리사이즈 지원`
(`git push`는 수행하지 않음 — 사용자 명시적 확인 필요)

### 다음 단계
- **완료 보고 아님** — 검증 에이전트의 실제 UI 조작 확인 필요 (리사이즈 동작, 초기 비율).
  통과 시 Artifact `7876ed3e` 5단계의 나머지 부분(추론 탭 서브스플리터·이미지 트리, 별도
  구현 에이전트 작업)과 합쳐 5단계 전체 완료 여부 판단.

---

## 2026-08-20 — 추론 탭 상단↔뷰어 서브스플리터 + 이미지 목록 신규 컴포넌트

Artifact `7876ed3e`(4탭 디자인 톤 홀리스틱 재검토) 5단계 실행안 중 추론 탭 부분 담당.
학습 탭(다른 구현 에이전트, 커밋 `a32a8b5`)과 동시 작업이라 `training_tab.py`는 건드리지
않음.

### 변경
1. **`app/tabs/inference_tab.py`**
   - 상단 영역(파일 컨트롤+추론 방식+체크포인트 테이블)을 `top_widget`으로 묶고, 기존
     가로 스플리터(목록|뷰어|범례)와 함께 `outer_splitter`(세로 `QSplitter`)에 배치.
     hover 색상은 라벨링 탭 서브스플리터(커밋 `f086636`)와 동일한 `#374151`→`#60a5fa`
     패턴(`_SPLITTER_STYLE` 상수로 통일).
   - `self._ckpt_table.setMaximumHeight(120)` 제거 — 서브스플리터 전환과 같은 커밋에서
     함께 처리(분리 시 레이아웃 붕괴 위험, 디자인 로그 "구현 시 참고" 절 지시대로).
   - `outer_splitter.setSizes([300, 10000])` — 라벨링 탭의 "230, 10000, 200" stretch
     트릭과 동일한 방식으로 메인 뷰어 영역이 대부분의 공간을 차지하도록 초기 비율 지정.
   - 기존 `QListWidget` 기반 `_img_list`(검색/정렬/폴더 기능 전무, 64px 썸네일 그리드)를
     `InferenceImageList`로 교체. `_load_paths`/`_on_list_row_changed`/`_make_thumb_icon`
     등 관련 로직을 `_on_select_file`/`_on_select_folder`/`_after_load`/
     `_on_image_selected`/`_update_nav_label`로 재작성, `navigate()` API로 이전/다음
     버튼 위임.
2. **신규 `app/widgets/inference_image_list.py` (`InferenceImageList`)**
   - `image_browser.py`의 `_make_tree_item`/`_make_folder_item` 패턴을 참고(재사용
     아님) — 추론 탭엔 라벨 상태 개념이 없어 상태 아이콘(●/✓/○) 없이 `UserRole`엔
     `Path`만 저장, 텍스트는 파일명만 표시. 미니 썸네일 절충안은 스코프를 최소로 유지하기
     위해 이번 라운드에서 보류(디자인 로그가 "가능한 절충"으로만 언급, 필수 아님).
   - 검색(`QLineEdit` + 200ms 디바운스), 정렬 콤보(파일명↑/파일명↓/최근 수정순/오래된
     수정순/폴더 — image_browser 참고하되 상태 정렬 2종은 대상이 없어 제외, 대신 날짜
     정렬 2종 추가), 폴더 트리(`QTreeWidget`, 접기/펼치기, hover `#1f2937`/선택
     `#1e3a5f` — image_browser와 동일 스타일시트 `_TREE_STYLE`).
   - **`load_folder(root)`**: `root.rglob("*")`로 하위 폴더를 **재귀적으로** 스캔해
     `SUPPORTED_EXTS` 이미지를 모두 수집. 정렬 모드가 "폴더"일 때 `_build_nested_tree()`가
     `path.relative_to(root).parts`의 다단계 구조를 그대로 재현(2단계 이상 중첩 폴더도
     각 레벨이 폴더 헤더 아이템으로 중첩 표시됨) — `image_browser.py`의 기존 폴더
     그룹핑(`reload()`가 `images_dir().glob(pat)` 비재귀 스캔만 하고 폴더 추가 경로도
     평탄 복사라 실제로는 트리거되지 않는 죽은 코드, QA.md BUG-005)과 달리 **실제
     추론 탭이 스캔하는 이미지 디렉터리(사용자가 "폴더 선택…"으로 지정한 임의의 폴더 —
     `project.images_dir()`와 무관)의 진짜 하위 폴더 구조가 트리에 반영됨을 재귀 스캔
     테스트로 직접 검증**(아래 검증 절 참고).
   - `load_files(paths)`: 파일 대화상자로 개별 선택된, 공통 루트가 없는 파일들 — 폴더
     그룹핑은 직속 부모 폴더명 기준 1단계만 적용(`_build_flat_group_tree`).
   - `navigate(step)`/`current_display_index()`/`current_path()`/`count()` 공개 API로
     `image_browser.ImageBrowser`와 유사한 인터페이스 제공, `image_selected` 시그널로
     선택 변경 통지.

### 검증 (구현 에이전트 자체 확인 — 검증 에이전트의 실제 UI 조작 확인 별도 필요)
- `ast.parse()` 문법 확인 통과 (두 파일).
- `QApplication` 하에서 `InferenceTab()`, `MainWindow()` 헤드리스 인스턴스화 성공 —
  예외 없음.
- `tempfile`로 `a.jpg`(루트) / `sub1/b.jpg` / `sub1/sub2/c.jpg`(2단계 중첩) /
  `sub3/d.png`를 만들고 `InferenceImageList.load_folder()` 호출 → 폴더 정렬 모드에서
  트리를 재귀 순회한 결과 `sub1(2)` 아래 `b.jpg`와 `sub2(1)` 아래 `c.jpg`, `sub3(1)`
  아래 `d.png`가 모두 나타남을 확인. `_path_to_item` 키 집합이 `_all_paths` 전체와
  정확히 일치함을 assert로 확인 — **4개 이미지 전부가 실제로 트리에서 도달 가능**
  (BUG-005 재발 없음).
- 검색 필터("app" 입력 시 2개 중 1개만 표시)와 `load_files()`(공통 루트 없는 2개
  파일 → flat-group 모드)와 `navigate(1)`(인덱스 0→1 이동) 각각 별도 스크립트로 확인.

### 검증 에이전트가 추가로 확인해야 할 지점
1. `python main.py`로 추론 탭을 열어 서브스플리터 핸들 드래그(상단↔메인 영역 리사이즈)가
   실제로 동작하는지, 앱 시작 직후 비율이 기존과 체감상 동일한지.
2. "폴더 선택…"으로 하위 폴더가 있는 실제 폴더를 선택 → 정렬 콤보를 "폴더"로 바꿔 트리
   접기/펼치기·이미지 선택이 실제 GUI에서 동작하는지.
3. 검색창에 파일명 일부 입력 시 실시간 필터링, 정렬 콤보 5종 전환, 이전/다음 버튼과
   트리 클릭 선택이 뷰어에 정확히 반영되는지.
4. 이미지 목록 패널 리사이즈(140px 이하로 줄지 않는지, 상한 없이 넓힐 수 있는지).

### 변경 파일
`app/tabs/inference_tab.py`, `app/widgets/inference_image_list.py` (신규)

### 커밋
`b09fb83` — `feat: 추론 탭 상단↔뷰어 서브스플리터 + 이미지 목록 검색/정렬/트리형 폴더`
(`git push`는 수행하지 않음 — 사용자 명시적 확인 필요)

### 다음 단계
- **완료 보고 아님** — 검증 에이전트의 실제 UI 조작 확인 필요. 통과 시 학습 탭 작업
  (커밋 `a32a8b5`)과 합쳐 Artifact `7876ed3e` 5단계 전체 완료 여부 판단.
  실행안의 3단계 완료 처리, `docs/roadmap.md` 갱신.

---

## 2026-08-20 — GitHub #6-A 어노테이션 오버레이 깜빡임(flicker) 수정

참고 스펙: [docs/specs/voc-github-issues-round2-2026-08-20.md](../specs/voc-github-issues-round2-2026-08-20.md)
"#6-A" 절. `#6-B`(개수 비례 지연, `_rebuild_overlay()`/`_refresh_ann_list()`의 O(n)
전체 재구축 구조)는 이번 라운드 범위 밖 — 손대지 않음.

### 원인 (기획 에이전트가 국소화한 대로 확인됨)
`app/widgets/annotation_canvas.py`의 `_invalidate_overlay()`가 오버레이(어노테이션
시각화 `QPixmap`)를 `self._overlay = None`으로 **즉시 동기 비운 뒤**, 실제 재생성은
백그라운드 `QThread`(`_OverlayWorker`)로 **비동기** 처리한다. 워커가 끝나 `_on_overlay_done()`
이 `self._overlay`를 교체하기 전까지의 모든 `paintEvent`는 `self._overlay is not None`
게이트(508행 근방)에 걸려 오버레이를 아예 그리지 않는다 — 이 구간에 발생하는 화면 갱신마다
어노테이션이 순간 사라졌다 다시 나타나는 것이 flicker의 정확한 메커니즘.

### 수정 내용
`app/widgets/annotation_canvas.py` 2곳만 수정:

1. **`_invalidate_overlay()`** — `self._overlay = None` 줄을 제거. 새 오버레이가
   준비될 때까지(`_on_overlay_done()`이 교체할 때까지) **이전(stale) 오버레이를 그대로
   유지**한다. 브러시/폴리곤/지우개/선택/undo 등 같은 이미지 내 편집은 `img_w`/`img_h`/
   `overlay_scale`이 바뀌지 않으므로 이전 프레임의 오버레이를 잠깐 더 보여줘도 좌표계가
   일치해 안전하다.
2. **`load_image()`** — `self._invalidate_overlay()` 호출 직전에 `self._overlay = None`을
   명시적으로 추가. 이미지 전환 시에는 직전 이미지의 오버레이가 **다른 크기/스케일**을
   가지므로(다른 이미지의 `img_w`/`img_h`/`overlay_scale`), 이를 그대로 유지하면
   `paintEvent`의 `drawPixmap` 소스 사각형이 새 오버레이 픽스맵 크기와 어긋나 잘못된
   위치/스케일로 겹쳐 보일 위험이 있어(옛 이미지 어노테이션이 새 이미지 위에 어긋나게 표시)
   이미지 전환 시에는 예외적으로 즉시 비우는 것을 유지했다(대신 flicker가 아니라 "잠깐
   빈 채로 있다가 채워짐" — 원래도 이미지 전환 직후엔 자연스러운 로딩 지연으로 인지되는
   범위).

`_rebuild_overlay()`(1379행, 실제로는 어디서도 호출되지 않는 미사용 함수 — 별도 조사 불필요,
이번 수정과 무관)와 `_OverlayWorker`/`paintEvent`의 오버레이 재구축 로직 자체(#6-B 영역)는
건드리지 않았다.

### 검증 에이전트 재현 시나리오 (스펙이 명시한 3가지 모두 확인 필요)
1. **연속 브러시 스트로크**: 라벨링 탭에서 브러시로 여러 번 연속으로 칠하기(스트로크마다
   `_finish_brush()` → `_invalidate_overlay()` 호출). 수정 전에는 매 스트로크 완료 시
   기존 어노테이션들이 순간 사라졌다 나타났고, 수정 후에는 사라짐 없이 매끄럽게 이어져야 함.
2. **연속 이미지 전환**: 어노테이션이 있는 이미지 여러 장을 빠르게 다음/이전으로 넘기기.
   전환 직후 짧게 빈 상태(오버레이 없음)로 보이는 것은 의도된 동작(위 2번 이유)이지만,
   **이전 이미지의 어노테이션이 새 이미지 위에 어긋나게 겹쳐 보이는 증상이 없어야** 함.
3. **채널 전환 직후 즉시 라벨링**: R/G/B 채널 토글 직후 바로 브러시/폴리곤 등으로 편집 —
   채널 필터 동기 계산(별개 지연 요인, 이번 수정 범위 아님)과 오버레이 재생성이 겹쳐도
   어노테이션이 통째로 사라지는 flicker는 없어야 함.

폴리곤 완성, 지우개, 선택 변경(리스트 패널 클릭 포함), undo, 전체 삭제, 붙여넣기 등
`_invalidate_overlay()`를 호출하는 나머지 15곳 이상도 모두 같은 이미지 내 편집이라 위
1번 시나리오와 동일한 메커니즘으로 개선됨 — 별도 시나리오 불필요.

### 변경 파일
`app/widgets/annotation_canvas.py` (2개 함수: `_invalidate_overlay()`, `load_image()`)

### 커밋
`6a823a5` — `fix: 어노테이션 오버레이 깜빡임 수정 — 재생성 중 이전 오버레이 유지 (GitHub #6-A)`
(`git push`는 수행하지 않음)

### 다음 단계
- **완료 보고 아님** — 검증 에이전트가 위 3가지 재현 시나리오를 실제 `python main.py` 구동으로
  확인해야 함. 동시에 다른 구현 에이전트가 `app/tabs/labeling_tab.py`(OK 팝업, 클립보드 복사,
  브러시 스핀박스 폭 — #7/#4/#3(a))를 작업 중이므로, 그 파일은 이번 커밋에 포함하지 않았음
  (git status 확인 결과 `app/tabs/labeling_tab.py`는 unstaged 변경 상태로 남아있었고 손대지
  않음).

---

## 2026-08-20 — GitHub #7(OK 확인 팝업) + #4(이미지명 클립보드 복사) + #3(a)/(b)(브러시 크기)

라운드2 스펙(`docs/specs/voc-github-issues-round2-2026-08-20.md`) "#3", "#4", "#7" 절 기준
구현. 동시에 다른 구현 에이전트가 `app/widgets/annotation_canvas.py`의
`_invalidate_overlay()`(#6-A 깜빡임 수정)를 작업 중이라는 지시에 따라 그 함수는 건드리지
않았음. `_invalidate_overlay()` 외의 같은 파일 다른 위치(브러시 크기 관련)는 이번 작업
범위상 필요해 수정했음.

### #7 — OK 처리 시 라벨 존재하면 확인 팝업
- `app/tabs/labeling_tab.py` `_on_toggle_ok()`: OK를 **켜는** 순간(끄는 경우는 무확인)이면서
  `self._canvas._annotations`가 비어있지 않으면 `QMessageBox.question()`으로 확인 —
  `_on_clear_all()`이 쓰던 동일 패턴 재사용. Yes → `clear_all_annotations()` 호출 후
  삭제를 즉시 디스크에 flush(`_save_timer` 있으면 `stop()` + `_do_save()` 직접 호출 — 안 그러면
  500ms 디바운스 창 동안 `store.set_ok()`가 아직 라벨이 남아있는 stale JSON을 먼저 읽어
  일시적으로 라벨+OK가 공존하는 상태가 될 수 있어, `load_image()`가 이미 쓰던 "타이머 stop 후
  직접 `_do_save()` 호출" 패턴을 그대로 재사용) → `toggle_ok()`. No/취소 → `_act_ok.setChecked(False)`로
  되돌리고 아무 것도 하지 않음(기존 `_on_toggle_ok`이 "이미지 미선택 시 되돌리기"에 쓰던 패턴과
  동일).
- i18n 키 추가(`app/core/i18n.py`, ko/en): `labeling.ok_clear_title`, `labeling.ok_clear_msg`.

### #4 — 라벨링/추론 탭 이미지명 클립보드 복사
- `app/widgets/settings_dialog.py`의 `svg_icon("clipboard")` + `QApplication.clipboard().setText(...)`
  패턴을 그대로 재사용.
- **라벨링 탭**: 상시 파일명 표시 UI가 없었으므로 스펙 제안대로 채널 토글 스트립
  (`_build_channel_strip()`)의 `addStretch()` 뒤에 파일명 라벨(`_lbl_filename`) + 16×16 플랫
  아이콘 버튼(`_btn_copy_filename`) 신설. `_on_image_selected()`/`_on_image_deleted()`에서
  텍스트 갱신.
- **추론 탭**: 기존 `_lbl_filename` 옆에 같은 패턴의 복사 버튼을 `QHBoxLayout`으로 감싸 추가.
  `_on_image_selected()`가 이미 `path.name`으로 라벨을 갱신하던 구조라 텍스트 갱신 로직은
  변경 없음, 버튼과 슬롯(`_on_copy_filename`)만 추가.
- i18n 키 추가(라벨링 탭만 — 추론 탭은 파일 전체가 i18n 미사용이라 기존 관례대로 하드코딩 유지):
  `labeling.copy_filename`.
- 오토라벨링 patch training 확인 질문은 스펙 문서에 이미 사실관계로 기록 완료 — 구현 불필요.

### #3(a) — 브러시 크기 입력창 잘림
- `app/tabs/labeling_tab.py` `_spin_brush.setFixedWidth(60)` → `setMinimumWidth(76)`로 변경.

### #3(b) — 브러시 크기 더블클릭 조절 (사용자 결정: 더블클릭만)
- `app/widgets/annotation_canvas.py`: 브러시 계열 도구(`TOOL_BRUSH`/`TOOL_BRUSH_FILL`/
  `TOOL_ERASER`/`TOOL_ERASER_FLOOD`)에서 캔버스 더블클릭 시 `QInputDialog.getInt()`로 브러시
  크기(1~200)를 바로 입력받는 가장 단순한 방식 채택 — 팝업 슬라이더 등 커스텀 위젯 없이
  1함수 분기로 처리(과설계 회피). `mouseDoubleClickEvent()`에 `TOOL_POLYGON` 분기 다음
  `elif`로 추가, 폴리곤 닫기 동작과 충돌 없음.
- 새 시그널 `brush_size_changed = pyqtSignal(int)` 추가, `set_brush_size()` 끝에서 emit —
  더블클릭 다이얼로그로 바뀐 크기든 툴바 스핀박스로 바뀐 크기든 값이 실제로 바뀔 때 한 곳에서만
  emit되므로 툴바 스핀박스(`labeling_tab.py`에서 `brush_size_changed.connect(self._spin_brush.setValue)`)와
  캔버스가 항상 동기화됨. `QSpinBox.setValue()`는 값이 같으면 `valueChanged`를 재발생시키지
  않으므로 스핀박스↔캔버스 상호 연결에 의한 무한 루프 없음(수동 확인: 코드 검토로 확정, Qt
  표준 동작).
- **동시성 메모**: 위 `annotation_canvas.py` 변경분은 같은 작업 디렉터리를 공유하던 다른 구현
  에이전트의 #6-A 커밋(`6a823a5`)에 함께 포함되어 커밋됨 — 그 에이전트가 손댄
  `_invalidate_overlay()`/`load_image()`와는 다른 위치(생성자 시그널 선언, `set_brush_size()`,
  `mouseDoubleClickEvent()`)라 코드 충돌은 없고, git diff로 대조해 두 변경이 모두 온전히
  반영됐음을 확인함. 다만 커밋 메시지에는 이 변경이 언급되지 않아 기록 목적상 여기 남김.

### 변경 파일
- `app/tabs/labeling_tab.py`
- `app/tabs/inference_tab.py`
- `app/core/i18n.py`
- `app/widgets/annotation_canvas.py` (커밋은 `6a823a5`에 포함 — 위 동시성 메모 참고)

### 커밋
- `29248fa` — `feat: OK 확인 팝업 + 이미지명 클립보드 복사 + 브러시 스핀박스 잘림 수정 (#7, #4, #3a/b)`
  (`app/tabs/labeling_tab.py`, `app/tabs/inference_tab.py`, `app/core/i18n.py`)
- `6a823a5`(다른 에이전트 커밋에 편입됨) — `app/widgets/annotation_canvas.py`의
  `brush_size_changed` 시그널 + 더블클릭 다이얼로그 부분
- `git push`는 수행하지 않음

### 검증 확인 (구현 단계 자체 스모크 테스트)
- `ast.parse()`로 4개 변경 파일 구문 오류 없음 확인
- `QApplication` 생성 후 `LabelingTab()`/`InferenceTab()` 인스턴스화 성공 확인(임포트·생성자
  예외 없음)
- `icon("clipboard")` 반환 아이콘이 null이 아님 확인

### 다음 단계
- **완료 보고 아님** — 검증 에이전트가 실제 `python main.py` 구동으로 아래를 확인해야 함:
  1. 라벨이 있는 이미지에서 OK 토글 → 확인 팝업 → Yes/No 각각 정상 동작(Yes: 라벨 삭제 후 OK,
     No: 되돌림), 라벨 없는 이미지는 무확인 즉시 OK, 이미 OK인 이미지 재클릭(끄기)도 무확인.
  2. 라벨링 탭 채널 스트립의 파일명 옆 복사 버튼, 추론 탭 파일명 옆 복사 버튼 각각 클립보드에
     정확한 파일명이 복사되는지.
  3. 브러시 크기 스핀박스에 3자리 값(예: 150) 입력 시 잘리지 않고 다 보이는지, 브러시/지우개
     도구에서 캔버스 더블클릭 시 크기 입력 다이얼로그가 뜨고 값 변경이 스핀박스에도 반영되는지.
  4. 동시 작업된 #6-A(flicker) 수정과의 회귀 여부(같은 파일이므로 브러시 스트로크 연속 편집 시
     더블클릭 다이얼로그 도입이 flicker 수정에 영향 없는지 함께 확인 권장).

---

## 2026-08-20 — BUG-012(P2)/BUG-013(P3) 수정

BUG-011(P1, 더블클릭 stray 어노테이션, `mouseDoubleClickEvent()`의 `self.undo()`)은 리더가
이미 수정 완료한 상태였고 이번 작업에서는 건드리지 않음(코드 확인만: `annotation_canvas.py:665`
에 `self.undo()` 존재).

### BUG-013 — 브러시 크기 다이얼로그 i18n 누락
- 근본 원인: `annotation_canvas.py`의 `mouseDoubleClickEvent()`가 `QInputDialog.getInt()`
  제목/라벨을 `t()`를 거치지 않고 한국어로 하드코딩. 같은 파일이 `app.core.i18n`을 아예
  import하지 않고 있었음.
- 수정:
  - `app/core/i18n.py` — ko/en 양쪽에 `tool.brush_size_dialog.title`/
    `tool.brush_size_dialog.label` 키 추가(기존 `tool.brush_size` 네이밍 컨벤션에 맞춤).
  - `app/widgets/annotation_canvas.py` — `from app.core.i18n import t` 추가, 다이얼로그
    호출부를 `t("tool.brush_size_dialog.title")`/`t("tool.brush_size_dialog.label")`로 교체.

### BUG-012 — OK 처리 후 사이드바 아이콘 stale
- 정확한 근본 원인(코드 라인 레벨): `app/tabs/labeling_tab.py`의 `_on_toggle_ok()`가
  "라벨 삭제→즉시 flush→OK 처리" 경로에서 **같은 어노테이션 JSON 파일에 두 개의 독립적인
  동시 writer**를 만듦.
  1. `clear_all_annotations()` 이후 `self._canvas._do_save()`(수정 전, 인자 없음) 호출 —
     `annotation_canvas.py`의 구 `_do_save()`(옛 1324행)가 **매번 새 daemon 스레드**로
     `store.save(path, [], w, h)`를 비동기 실행하고, 스레드 시작 직후 곧바로(스레드 완료를
     기다리지 않고) `annotation_saved.emit()`을 동기 발행.
  2. 그 직후 같은 함수 안에서 `self._canvas.toggle_ok()` 호출 — 이건 메인 스레드에서
     동기적으로 `store.get_ok()` → `store.set_ok()`(같은 JSON 파일 read-modify-write)를
     실행하고 다시 `annotation_saved.emit()`.
  - 두 writer(1의 백그라운드 스레드 vs 2의 메인 스레드)가 같은 파일에 순서 보장 없이 경쟁:
    OS 스레드 스케줄링에 따라 1의 백그라운드 쓰기가 2의 `set_ok()` 쓰기보다 **나중에** 끝나면,
    1이 자신이 스레드 시작 시점에 캡처했던(2의 `ok=True` 쓰기 이전일 수 있는) 상태로 파일을
    덮어써 최종 디스크 상태가 뒤바뀔 수 있음. `image_browser.refresh_item()`은
    `annotation_saved` 시그널을 받을 때만 `get_label_status()`로 디스크를 재조회해
    `_status_cache`에 캐싱하는데(코드 자체는 정상 — 매번 fresh read), 1·2 두 번의 emit 중
    **어느 시점의 디스크 상태를 읽었는지가 스레드 타이밍에 좌우**되어 최종 캐시가 실제
    최종 디스크 상태와 다르게 고정될 수 있음. 이후 다른 이미지로 전환했다가 복귀해도
    `refresh_item()`이 재호출되지 않아(재조회 트리거가 `annotation_saved` 뿐) stale 캐시가
    그대로 남음 — 검증 에이전트가 관찰한 증상(사이드바만 stale, 디스크/툴바는 항상 정확)과
    일치.
  - `image_browser.py`의 `refresh_item()`/`_status_cache` 자체는 디스크를 재조회하므로
    범인이 아님(검증 에이전트의 두 번째 가설은 기각) — 진짜 원인은 `annotation_canvas.py`
    `_do_save()`의 백그라운드 스레드와 `toggle_ok()`의 동기 쓰기가 같은 파일에 대해
    **동기화 없이 경쟁**하는 구조.
- 수정(가장 단순한 방법 — 새 스레드/락 없이 순서만 보장):
  - `app/widgets/annotation_canvas.py`의 `_do_save()`에 `sync: bool = False` 파라미터 추가.
    `sync=True`면 `threading.Thread` 없이 `store.save()`를 직접 동기 호출 — 이 호출이
    끝난 뒤에야 함수가 반환되므로 이어지는 `toggle_ok()`의 파일 접근과 순서가 보장됨.
    `sync=False`(기존 디바운스 저장·`load_image()`의 flush 등 다른 모든 호출부)는 기존과
    동일하게 비동기 유지 — 그쪽은 같은 파일에 대한 즉각적인 2차 writer가 없어 경쟁이 없음.
  - `app/tabs/labeling_tab.py`의 `_on_toggle_ok()`에서 `self._canvas._do_save()` →
    `self._canvas._do_save(sync=True)`로 변경.
  - `load_image()`(`annotation_canvas.py:268`)의 flush 호출은 손대지 않음 — 다른 이미지로
    전환하기 직전 1회성 flush라 동시 2차 writer가 없어 이 버그와 무관.

### 검증
- `python -m py_compile app/widgets/annotation_canvas.py app/tabs/labeling_tab.py app/core/i18n.py`
  통과.
- 커밋: `fix: BUG-012 사이드바 아이콘 stale 경쟁조건 수정 + BUG-013 브러시 크기 다이얼로그 i18n`
  (해시는 커밋 후 리더 보고에 기재)
- `git push`는 수행하지 않음

### 다음 단계 — 완료 보고 아님, 검증 에이전트 확인 필요
1. **BUG-012 재현 시나리오**: `python main.py` → 라벨 있는 이미지에서 OK 토글 → "예" →
   사이드바 체크마크 확인 → 다른 이미지 클릭 → 원래 이미지로 복귀 → 사이드바가 여전히
   체크마크인지(회귀분 빈 원으로 안 바뀌는지) 확인. 이 경쟁 조건은 타이밍 의존적이라 기존
   버그도 100% 매번 재현되진 않았을 수 있음 — 여러 번(5회 이상) 반복 토글/전환해서 확인 권장.
   동시에 `projects/*/annotations/*.json`의 `ok`/`annotations` 필드가 항상 정확한지도 함께
   확인.
2. **BUG-013 재현 시나리오**: 설정에서 언어를 English로 변경 후 재시작 → 라벨링 탭에서
   브러시/지우개 도구로 캔버스 더블클릭 → 다이얼로그 제목이 "Brush Size", 라벨이
   "Brush size (1~200)"로 뜨는지 확인(한국어 잔존 없음). 한국어 설정에서는 기존과 동일한
   한국어 문구인지도 함께 확인.
3. 두 수정 모두 `annotation_canvas.py`를 공유하므로 기존 골든 패스(브러시 페인트, undo,
   OK 토글, 더블클릭 브러시 크기 변경)에 회귀가 없는지 가볍게 스모크 확인 권장.

---

## 2026-08-20 — GitHub #6-B: 어노테이션 개수 증가 시 로딩 지연 최적화 (최우선, 사용자 "반드시 필요")

`docs/specs/voc-github-issues-round2-2026-08-20.md` "#6-B" 절. 원인은 기획 단계에서 이미
코드 레벨로 확정돼 있었음 — `labeling_tab.py::_refresh_ann_list()`와
`annotation_canvas.py::_OverlayWorker.run()`(스펙 문서가 언급한 `_rebuild_overlay()`는
실제로는 **호출되지 않는 죽은 코드**임을 확인 — `_OverlayWorker`가 도입되며 대체된 것으로
보이나 정리되지 않고 남아있음. 이번 라운드에서는 건드리지 않음, 스코프 밖).

### 벤치마크 방법론 (R6 관례 그대로 재사용)
`C:\Users\Feel\anaconda3\python.exe`로 실행하는 스크래치 스크립트
(`bench_6b.py`, projects_root 하위 `bench_6b_tmp` 임시 프로젝트 생성 후 실측, 실제
프로젝트 데이터 무변경). 대형 이미지 5472×3648(nok급) 가정, 어노테이션 n=50/100/200/500개
(약 1/3 polygon, 2/3 brush_mask — brush_mask는 이미지 전체 크기의 (H,W) uint8 배열에 150×150
사각형 스탬프).

1. `_refresh_ann_list`: n_base개가 이미 있는 상태에서 1개씩 20회 연속 추가 시 누적 소요시간
   (구버전 clear+전체재생성 인라인 시뮬레이션 vs 실제 `LabelingTab._refresh_ann_list()` 호출).
2. `_OverlayWorker.run()`: 어노테이션 n개에 대해 `run()` 1회 호출 소요시간(수정 전/후 실제
   함수 직접 호출, QThread.start() 대신 동기 호출로 순수 연산시간만 측정).

### 원인 진단 — 실측으로 확정
- `_refresh_ann_list()`는 매 호출마다 `QListWidget.clear()` 후 n개 `QListWidgetItem`을
  전부 재생성 — 메인 스레드 동기 실행이라 어노테이션이 많을수록 그대로 UI 정지로 체감.
- `_OverlayWorker.run()`은 `_invalidate_overlay()`가 호출될 때마다(편집 1회당 1번, 이미지
  전환 시 1번) 백그라운드 스레드에서 실행되지만, **brush_mask 어노테이션마다 이미지 전체
  크기(20MP급) 배열을 `cv2.resize`+`_draw_mask_on_painter`(np.empty(H,W,4) 할당)로 처리** —
  n=500에서 **3396ms**(패치 전 실측)까지 치솟음. 백그라운드 스레드라 메인 UI를 멈추진
  않지만, 방금 그린 어노테이션이 화면에 반영되기까지 초 단위 지연이 생겨 "느려짐"으로
  체감. 두 지점 다 "1개만 바뀌어도 전체를 처음부터 다시 만든다"는 동일 패턴.

### 수정 1 — `app/tabs/labeling_tab.py::_refresh_ann_list()`
`clear()`+전체 재생성 대신 **위치 기반 diff**로 전환:
1. 매번 새 목표 리스트(`target: list[(ann_id, text, color)]`)를 계산(이 부분 자체는 여전히
   O(n) 순수 Python 연산이지만 Qt 위젯 churn이 없어 매우 저렴).
2. `min(n_old, n_new)`까지 위치별로 기존 `QListWidgetItem`과 비교 — `UserRole` 데이터와
   텍스트가 동일하면 **건드리지 않음**(선택 상태도 그대로 유지됨, 기존 코드는 매번
   `clear()`로 선택 상태를 잃었음 — 부수적 개선), 다르면 `setText`/`setData`/색상만 갱신
   (아이템 재생성 없음).
3. `n_new > n_old`면 초과분만 `addItem()`, `n_old > n_new`면 꼬리부터 `takeItem()`.
4. 어노테이션 삽입/삭제가 리스트 중간에서 일어나면 이후 항목들의 클래스별 순번(`#1`,`#2`…)이
   밀려 텍스트가 달라지므로 그 구간은 여전히 `setText()`로 갱신되지만(번호 매기기 방식 자체의
   근본 특성, 이번 스코프에서 변경하지 않음), **위젯 재생성보다 훨씬 저렴**.

### 수정 2 — `app/widgets/annotation_canvas.py::_OverlayWorker.run()`
brush_mask 렌더링을 **bbox-crop** 방식으로 전환 — 어노테이션이 실제로 차지하는 영역만
잘라 resize/dilate/합성:
- 신규 헬퍼 `_mask_bbox(mask, margin=1)` — `cv2.boundingRect(mask)`로 바운딩 박스 계산 후
  이미지 경계로 클리핑, margin=1은 3×3 dilate(선택 시 테두리)가 원본 프레임 전체에서
  dilate했을 때와 동일한 결과를 내도록 확보.
  - **`np.where(mask != 0)` 대신 `cv2.boundingRect` 채택** — 처음엔 `np.where`로 구현했으나
    벤치마크 결과 **역효과**(n=50 기준 298ms→974ms, 3배 느려짐)를 실측으로 발견.
    별도 마이크로벤치(5472×3648 배열 30회 평균): `np.where` 29.2ms/call vs
    `cv2.boundingRect` 2.1ms/call(약 14배) — OpenCV 구현이 numpy 풀스캔보다 훨씬 빠름을
    확인 후 교체. **"벤치마크 없이 직관대로 구현했으면 성능을 악화시켰을 사례"** — 이번
    라운드에서 실측 우선 원칙이 실제로 버그를 잡은 경우로 기록.
- `ann.mask[y0:y1, x0:x1]`로 자른 `sub` 배열에 대해서만 `cv2.resize`/`_draw_mask_on_painter`
  /`cv2.dilate` 수행, `_draw_mask_on_painter(..., ox=x0, oy=y0)`(기존에도 있던 파라미터,
  브러시 레이어 그리기에서 이미 쓰이던 패턴 재사용)로 올바른 위치에 합성.
- `sc < 0.99`(다운스케일) 분기: crop을 독립적으로 resize하면 전체 프레임을 한 번에 resize할
  때와 경계에서 최대 1px 반올림 차이가 날 수 있음(NEAREST 리샘플링 특성상 crop-local
  인덱스와 global 인덱스의 반올림 지점이 어긋날 수 있어 수학적으로 불가피 — 코드 주석에
  기록). 오버레이는 편집 중 미리보기일 뿐 저장되는 마스크 데이터(RLE, `annotation_store.py`)는
  전혀 건드리지 않으므로 감수하기로 결정.
- 남은 한계는 `_OverlayWorker` 클래스 docstring에 `# ponytail:` 주석으로 명시: bbox 계산
  자체도 배열 1회 스캔(O(전체 이미지 크기))이라 여전히 어노테이션 n개에 비례해 늘어나는
  구조는 남아있음 — 다음 단계는 어노테이션별 렌더링 결과(bbox+ARGB 타일)를 캐싱하고 바뀐
  것만 다시 그리는 방식이나, `annotation_canvas.py`에 mask를 in-place로 수정하는 지점이
  여러 곳(`951`, `1047`, `1290`행 등)이라 캐시 무효화를 하나라도 놓치면 오래된 렌더링이
  조용히 남는 정합성 버그가 될 위험이 있어 이번 라운드에서는 보류(스펙 문서도 이 방향을
  "더 큰 리팩터, 구현 단계에서 저울질" 로 명시).

### 정확성 검증 — 픽셀 비교 self-check
`scratchpad/check_overlay_correctness.py`(PyQt6 `QImage`를 numpy로 변환해 비교):
- 기존(전체 프레임 resize) 렌더링 vs bbox-crop 렌더링을 4가지 마스크 형태(중앙 소형/좌상단
  경계 접촉/우하단 경계 접촉/가늘고 긴 형태) × sc(1.0, 0.374) × selected(False/True) =
  16가지 조합으로 비교.
- **sc=1.0(원본 해상도) 분기: 전 조합 bit-exact 일치**(리샘플링이 없어 crop 후 그대로 옮겨
  그리는 것과 동일해야 함 — 실제로 그렇게 확인됨).
- **sc<0.99(다운스케일) 분기**: 12개 조합 중 8개는 bit-exact, 4개(작은/경계 접촉 도형의
  selected 케이스 위주)는 경계에서 30~117px 차이 — 전부 "1px 팽창해도 서로를 완전히
  포함하는" 경계 1px 이내 근사임을 형태학적 팽창(`cv2.dilate`) 비교로 검증(대형 왜곡/구멍
  없음 확인). 전체 16/16 통과.

### 벤치마크 결과 (전/후)
`_refresh_ann_list` — n_base개 존재 + 1개씩 20회 추가 시 누적 소요:
| n_base | 전(clear+rebuild ×20) | 후(diff ×20) | 배율 |
|---|---|---|---|
| 50  |    9.7ms |   5.2ms | 1.8x |
| 100 |   21.8ms |   7.4ms | 2.9x |
| 200 |   54.6ms |  11.0ms | 4.9x |
| 500 |  200.1ms |  22.8ms | 8.6x |

`_OverlayWorker.run()` — 어노테이션 n개, 이미지 5472×3648:
| n | 전(전체 프레임) | 후(bbox-crop+boundingRect) | 배율 |
|---|---|---|---|
| 50  |  298.5ms |  148.7~156.6ms | ~2.0x |
| 100 |  653.5ms |  279.6~284.9ms | ~2.3x |
| 200 | 1252.0ms |  555.8~572.7ms | ~2.2x |
| 500 | 3396.3ms | 1599.4~1630.1ms | ~2.1x |
(오버레이는 재측정 시 5~10ms 편차 있음 — cold memory access 영향으로 추정, 배율은 실행마다
2.0~2.3x 범위에서 일관됨.)

### 앱 기동 확인 — 부분적, 환경 이슈로 완전 확인은 못함
`C:\Users\Feel\anaconda3\python.exe`에서 `from app.main_window import MainWindow` 단독
스크립트 실행 시 `app/widgets/icons.py`의 `from PyQt6.QtSvg import QSvgRenderer`에서
`ImportError: DLL load failed`(QtSvg DLL 로딩 실패) 발생. **`git stash`로 이번 변경분을
모두 제거한 클린 HEAD에서도 동일하게 재현** — 이번 수정과 무관한 기존 환경 문제로 확인
(원인 미상, 이번 스코프 밖). 반면 `bench_6b.py`(project 모듈을 먼저 import하는 다른 실행
순서)에서는 동일 anaconda 인터프리터로 `LabelingTab()` 인스턴스를 여러 번 실제로 생성해
문제없이 동작함을 여러 차례 확인함 — 실제 수정된 함수(`_refresh_ann_list`,
`_OverlayWorker.run()`)는 실제 클래스 인스턴스를 통해 반복 실행·검증됨. **다음 검증
에이전트는 반드시 실제 `python main.py`(또는 정상 동작하는 인터프리터)로 앱을 띄워
라벨링 탭 골든패스(브러시/폴리곤/지우개 편집, 이미지 전환, undo)를 직접 확인할 것** — 이번
세션은 그 확인을 완료하지 못했음.

### 변경 파일
`app/tabs/labeling_tab.py`, `app/widgets/annotation_canvas.py`만 변경. 같은 파일의 기존
GitHub #6-A(`_invalidate_overlay()` stale-overlay 유지, 커밋 `6a823a5`) 및 BUG-011/012
(`_do_save`/`_on_toggle_ok`, 커밋 `24e93c9`/`5d551c3`) 로직은 그대로 유지 — diff 확인 결과
해당 함수들은 이번 커밋에서 건드리지 않음.

### 커밋
`574fb3390...`(로컬 HEAD) — `perf: 어노테이션 개수 증가 시 로딩 지연 최적화 (GitHub #6-B)`

### 다음 단계 — 완료 보고 아님
검증(Verification) 에이전트 확인 필요:
1. **정상 동작하는 인터프리터로 `python main.py` 실행** — 위 QtSvg DLL 이슈가 재현되는
   환경이면 다른 인터프리터/환경으로 재시도할 것(이번 세션에서 근본 원인 미해결).
2. 라벨링 탭 골든패스: 브러시/폴리곤/지우개/선택 편집 각각 정상 동작·저장 확인, 특히
   브러시로 작은 스트로크 여러 번 연속 추가 시 오버레이가 매번 정확한 위치에 표시되는지
   (bbox-crop 합성 위치 오프셋 버그 없는지) 육안 확인.
3. 이미지 전환 시 어노테이션 목록·오버레이가 올바르게 갱신되는지(diff 로직이 이미지 전환
   케이스에서도 정상 동작하는지 — `_on_image_selected()`가 `_refresh_ann_list()`를 호출하는
   경로는 로직상 동일하게 diff를 타므로 특별 케이스 아님, 그래도 실동작 확인 권장).
4. 대규모 합성 프로젝트(어노테이션 200개 이상)에서 실제 체감 개선 확인 — 이번 벤치마크는
   순수 함수 호출 시간만 측정했고 실제 UI 조작 체감(특히 오버레이 스레드 완료까지의
   지연)은 아직 육안 확인 안 됨.
5. GitHub #6-A(오버레이 flicker) 회귀 없는지 — 같은 `_OverlayWorker.run()` 함수를 수정했으므로
   #6-A 검증 시나리오(연속 브러시 스트로크, 연속 이미지 전환, 채널 전환 직후 즉시 라벨링)
   재확인 권장.

---

## 2026-08-20 — GitHub #6-B 대규모 재검증: 500+/10,000+ 규모 벤치마크 (사용자 요청, 코드 변경 없음)

사용자가 "500개 이상으로 늘려줘. 이미지 개수가 만개 이상 이미지당 50개이상으로 가정하고"로
직전 GitHub #6-B 성능개선(커밋 `574fb33`/`5f13df4`, 검증 통과 `41eaf13`)의 재검증 규모 확대를
요청. 두 축으로 벤치마크만 수행 — **이번 라운드는 코드 변경 없음**(perf 커밋 없음, QA.md
업데이트만 `docs:` 커밋). 스크립트는 전부 스크래치 디렉토리에만 작성(프로젝트 미포함),
실행 후 생성 데이터 전부 삭제, `projects/nok` 등 실제 데이터 무변경 확인
(`git status --porcelain -- projects/nok` 공백).

### 실행 환경
`C:\Users\Feel\anaconda3\python.exe`, `QT_QPA_PLATFORM=offscreen`. 벤치마크 시작 시점
`psutil.virtual_memory()` 기준 가용 RAM 17.65GB/전체 33.95GB. C: 드라이브 여유공간이
20MB로 사실상 바닥(스크립트만 C: scratchpad에 작성, 대용량 합성 데이터는 D:
`\_scratch_axis2`에 생성 후 종료 시 삭제 — D: 여유 0.98GB 확인 후 진행).

### 축1 — 단일 이미지당 어노테이션 개수 500 이상 확장

`bench_axis1.py`(스크래치 전용). `LabelingTab()`을 실제로 생성해 `_refresh_ann_list()`/
`_OverlayWorker.run()`을 직접 호출(#6-B 원 구현/검증 관례와 동일 방식 — 파일 저장 없이
`canvas._annotations`를 직접 조작). 이미지 해상도는 nok급 5472×3648로 고정(실 카메라
파일 없이 크기만 재현), overlay_scale=min(1.0, 2048/5472)≈0.374.

**1a) `_refresh_ann_list()` — polygon-only(마스크 메모리 영향 없어 n을 8000까지 확장 가능),
n_base개 존재 + 1개씩 20회 연속 append 누적 시간:**

| n_base | 20회 누적 | avg/call | n 대비 배율(참고) |
|---|---|---|---|
| 500  |   26.5ms | 1.33ms | 기준 |
| 1000 |   52.0ms | 2.60ms | n 2배 → 시간 1.96배 |
| 2000 |  121.2ms | 6.06ms | n 2배 → 시간 2.33배 |
| 4000 |  236.8ms | 11.84ms | n 2배 → 시간 1.95배 |
| 8000 |  505.9ms | 25.29ms | n 2배 → 시간 2.14배 |

n=8000(#6-B 원 벤치마크 최대치의 16배)까지도 **선형에 준하는 스케일 유지**(2배 n마다
대략 2배 시간, 비선형 급증 없음). 이는 diff 알고리즘 자체가 아니라 매 호출마다
`self._canvas._annotations` 전체를 순회해 `target` 리스트(클래스별 순번 텍스트)를
Python 레벨에서 재계산하는 부분이 원래도 O(n)이기 때문 — diff 최적화(#6-B)는 "Qt
위젯 재생성" 비용만 없앴을 뿐 이 O(n) 자체를 없애지는 않는다는 것을 실측으로 재확인.
n=8000에서도 25ms/call 수준으로 체감상 여전히 즉각적이라 이번 라운드에서 추가 조치는
불필요로 판단(과설계 금지 원칙).

**1b) `_OverlayWorker.run()` — brush 2/3 비중(#6-B 원 벤치마크와 동일 구성, 150×150
스탬프), n을 500 이상으로 확장 시도:**

| n | brush개수 | 결과 |
|---|---|---|
| 500  | 334 | times=[1528.7, 743.3, 731.8]ms, avg≈1001ms (2회차부터 콜드 메모리 영향 빠짐) |
| 750  | 500 | **SKIP** — 예상 메모리 9.8GB, 가용 10.2GB (안전마진 1.6배 미달로 자동 스킵) |
| 1000 | 667 | **SKIP** — 예상 메모리 13.0GB |
| 1250 | 834 | **SKIP** — 예상 메모리 16.3GB |

5472×3648 brush_mask는 개당 dense (H,W) uint8 배열 ≈19MB(RLE는 저장 시에만 씀, 메모리
상주 시엔 항상 dense) — n=750만 돼도 brush 500개 × 19MB ≈9.5GB가 어노테이션 리스트
하나에 필요해, 이 축의 실질 한계는 **함수의 계산 복잡도가 아니라 시스템 메모리**임을
사전 가드(안전마진 1.6배)로 확인. 즉 "20MP 이미지에 브러시 750개 이상"은 이 사양(가용
RAM ~17GB)의 실사용자에게도 애초에 비현실적인 시나리오(다른 프로그램 없이도 앱 혼자
10GB+ 필요) — #6-B가 고친 두 함수의 결함이 아니라 `AnnotationItem.mask`가 항상
전체 해상도 dense 배열이라는 기존 데이터 구조 자체의 한계(QA.md BUG-014와 동일 근본
원인). **이번 라운드 범위 밖으로 판단, 코드 수정 없음** — 아래 QA.md BUG-014에 추가
근거만 기록.

**1c) `_OverlayWorker.run()` — brush 저비중(10%, 80×80 스탬프)으로 메모리 여유를
확보해 순수 루프 오버헤드의 선형성만 별도 확인:**

| n | brush개수 | avg |
|---|---|---|
| 1000 | 100 | 338.8ms |
| 2000 | 200 | 668.7ms (n 2배 → 시간 1.97배, 선형 유지) |
| 4000 | 400 | **크래시** — `numpy._core._exceptions._ArrayMemoryError: Unable to allocate 19.0 MiB`(사전 가드는 통과했으나 실제 할당 중 실패) |

n=4000 크래시는 사전 가드(`psutil.virtual_memory().available >= 예상치×1.6`)가
"통과"라고 판단한 뒤에 발생 — Windows의 커밋/페이징 한도가 `available` 물리 메모리
지표와 별개의 제약으로 작용함을 실측으로 재확인(QA.md BUG-014에 이미 같은 원인이
기록돼 있었고, 이번에 독립적으로 재현). n=1000→2000 구간까지는 순수 루프 오버헤드가
선형임을 확인했으므로 **1b/1c 모두 "함수 자체는 선형, 실제 한계는 메모리"라는 동일
결론**. 크래시 후 시스템 메모리는 정상 회수됨(`psutil` 재확인, 가용 17.43GB로 원복 —
OS/프로세스 손상 없음).

### 축2 — 10,000장 프로젝트, 이미지당 평균 50개 어노테이션

`gen_axis2.py`로 D:`\_scratch_axis2\proj`에 합성 프로젝트 생성(실행 후 삭제): 이미지
10,000장(128×128, 20장만 실제 디코딩 가능한 PNG — 나머지는 0바이트 placeholder, `glob()`
스캔 대상 확인 목적. 이미지 내용 자체는 스케일 테스트에 불필요하다는 사용자 지시에 따름),
그중 8,000장에 어노테이션 JSON(이미지당 50개, polygon 60%/brush_mask 40% 혼합, 실제
`rle_encode()` 사용) — unlabeled 2,000 / labeled 6,000 / ok 2,000. 생성 총 9.8초,
프로젝트 크기 147.4MB(D: 여유 0.98GB 내 충분히 수용).

`bench_axis2.py`(스크래치 전용) 결과:

| 측정 항목 | 결과 |
|---|---|
| `ImageBrowser()` 최초 생성(콜드, 프로세스 최초 실행) | **41,674ms**(약 41.7초) |
| `ImageBrowser()` 최초 생성(재실행, OS 파일캐시 워밍 상태) | **1,891ms** |
| `reload()` 단독 재호출(warm) | 1,932ms |
| 정렬모드 4~5종 각 `_apply_display()` | 450~797ms (표시 10,000개, 트리 재구성이 지배적) |
| 검색 filter='5' 단일 `_apply_display()` | 321~338ms (매치 3,439개) |
| 디바운스(7글자, 30ms 간격 연속입력) | 실제 실행 **1회**(기대값과 일치), 총 경과 658~674ms |
| `_on_image_selected()`(실제 이미지 전환, 어노테이션 50개) | 2.7~9.2ms |
| overlay 완료까지 총 대기시간 | 15.7~22.6ms |
| `_push_undo()`(n=50, 128×128 소형 마스크) | 1.0ms |

**최초 콜드 스캔(41.7초) vs 재실행(1.9초) — 21배 차이 원인 분석**: 같은 데이터를 같은
방식으로 두 번째 프로세스에서 읽었을 뿐인데 21배 차이가 나는 것은 코드 로직이 아니라
**OS 수준 파일 캐시(및/또는 최초 생성 직후 파일에 대한 Windows Defender 온-액세스
검사)**로 설명됨 — 8,000개 JSON(각 ~17KB, 총 136MB)을 프로세스 최초로 열 때 디스크
I/O(및 백신 스캔 가능성)가 지배적이고, 두 번째 실행부터는 OS 페이지 캐시에 이미 있어
거의 순수 CPU 비용(json.loads + status 판정)만 남음. **실사용에서 사용자가 10,000장
프로젝트를 처음 여는 순간 최대 수십 초 대기가 있을 수 있다는 뜻**이지만, 이는 애플리케이션
코드 결함이 아니라 디스크/백신 환경 요인이라 이번 라운드에서 조치하지 않음(원인 규명
이상으로 파고드는 것은 과설계 판단, 확신 없는 부분은 보고만). 재방문(reload)은 1.9초
수준으로 이후 정렬/검색 조작(0.3~0.8초/회)과 비슷한 자릿수.

**정렬/검색 0.3~0.8초/회 — R6가 이미 문서화한 패턴의 스케일 확장 확인**: R6 검증 로그가
"1000개 QTreeWidgetItem 최초 생성이 지배적 비용"이라 기록했던 것과 동일한 병목이
10,000개 규모로 커진 것으로, 디바운스(#6 원래 목표)는 여전히 정상 동작(연속 keystroke →
실행 1회)하지만 그 1회 실행 자체의 절대 비용이 0.5~0.8초로 커져 있음 — "즉각적"이라고
하기엔 사용자가 체감 가능한 지연이다. 다만 이번 사용자 요청 범위는 "#6-B 재검증"이고
이 병목은 `_apply_display()`/`QTreeWidget` 트리 재구성 쪽(#6/R6가 손댄 영역과 인접하지만
다른 함수)이라 **이번 라운드에서 코드 수정하지 않음** — 10,000장급 프로젝트에서 정렬/검색
반응성이 사용자에게 문제로 느껴진다면 별도 라운드(가상화된 트리뷰 또는 지연 렌더링 등)로
논의 필요하다고 보고만 함.

**이미지 전환(2.7~22.6ms)/`_push_undo`(1.0ms)는 10,000장·이미지당 50개 규모에서 전혀
문제없음** — #6-B가 고친 두 함수는 프로젝트 전체 이미지 수(10,000)와 무관하게(현재 열린
이미지 1장의 어노테이션 개수에만 비례) 동작하므로 예상대로 빠름. `_push_undo()`도 이 축
(128×128 소형 이미지, 50개)에서는 BUG-014가 재현되지 않음 — BUG-014는 이미지 해상도×
brush 개수에 좌우되지 큰 이미지 개수와는 무관하다는 것을 재확인(축1에서 별도로 재확인).

### 메모리 — "LabelingTab이 10,000장 프로젝트에서 500MB 쓴다"는 최초 관측을 직접 반증

`bench_axis2.py`에서 `LabelingTab()` 생성 직후 RSS가 562.7MB(기준선 37.8MB 대비 +525MB)로
관측돼 처음엔 "10,000장 프로젝트 메모리 비용이 상당하다"로 오판할 뻔했다. **이 결론이
틀렸다는 것을 단계별 계측(`app/tabs/labeling_tab.py`에 임시 `psutil` RSS 프린트를
삽입해 실행 후 `git checkout`으로 즉시 원복 — 최종 커밋에는 포함 안 됨)으로 직접
반증**:

- `QApplication` 생성 직후: 37.8MB
- `from app.tabs.labeling_tab import LabelingTab` **모듈 import만** (widget 생성 전): **526.6MB**
- `LabelingTab()` 실제 생성(10,000장 스캔+8,000개 JSON 상태캐시 포함): 562.7MB (델타 **+36.1MB**)

즉 500MB 가까운 메모리는 `LabelingTab` 클래스가 `AutoLabelDialog`를 import하고,
`AutoLabelDialog`가 `trainer.py`/`model_loader.py`/`inference_engine.py`/`auto_labeler.py`를
import하면서 각 파일 top-level의 `import torch`(CUDA 런타임 라이브러리 포함)가 트리거되는
**일회성 PyTorch 임포트 비용**이며(직접 `import torch`만 단독 실행해도 33.8MB→517.2MB로
거의 동일한 크기 확인), **프로젝트 이미지 수(10,000장)와는 완전히 무관**하다. 실제
프로젝트 규모(10,000장, status_cache 8,000개)가 순수하게 기여하는 메모리는 **약
36MB**뿐 — `ImageBrowser()` 단독 생성 실측(37.6MB→80.4MB, 약 43MB)과도 자릿수가
일치해 앞뒤가 맞는다. **최종 결론: 10,000장/이미지당 50개 규모에서 메모리 사용량은
문제없음** — 초기 오판(500MB)은 온전히 torch import 타이밍의 착시였다는 것을 실측으로
정정해 기록한다.

부수 발견(조치 안 함, 참고만): `torch`를 PyQt6 `QtSvg` 관련 모듈보다 먼저 명시적으로
import하면 이 환경에서 `ImportError: DLL load failed while importing QtSvg`가 재현성
있게 발생함(반대 순서, 즉 `QtSvg`가 먼저 로드되는 실제 앱의 import 순서에서는 미재현).
R2 구현 로그가 확인한 "torch가 torchvision보다 먼저 로드되면 안전"과는 별개로 "torch가
QtSvg보다 먼저 로드되면 위험할 수 있다"는 새로운 DLL 순서 조합 — 실제 `main.py`/
`labeling_tab.py`의 import 순서(ImageBrowser의 QtSvg 관련 import가 AutoLabelDialog의
torch 관련 import보다 코드상 먼저 옴)에서는 우연히 안전한 순서라 실사용 경로에는
영향 없음. 기존에 이미 문서화된 환경 취약점(#6-B 구현 로그의 QtSvg DLL 이슈)과 같은
계열로 판단, 이번 라운드 범위 밖 — 조치하지 않음.

### QA.md 반영
BUG-014에 이번 라운드의 재확인 근거(deepcopy 없이도 대형 brush_mask를 여러 개 리스트에
쌓기만 해도 동일 크래시 재현, `psutil` 가용 메모리 지표만으로는 예측 불가)를 추가.
새 이슈 등록은 없음(신규 회귀·버그 없음).

### 코드 변경
**없음.** 임시 디버그 프린트(`app/tabs/labeling_tab.py`, 메모리 계측용)는 실행 확인 후
`git checkout`으로 즉시 원복, 최종 `git status --porcelain` 클린 확인. 이번 커밋은
`QA.md`(BUG-014 보강)와 이 로그 항목만 포함.

### 정리
`D:\_scratch_axis2`, 스크래치 내 `axis1_proj` 전부 `rm -rf`로 삭제 완료. `projects/nok`
등 실제 프로젝트 데이터는 이번 라운드에서 전혀 열람하지 않음(생성한 합성 프로젝트만
사용) — `git status --porcelain -- projects/nok` 공백 확인.

### 다음 단계 — 완료 보고 아님
검증(Verification) 에이전트 확인 필요. 이번 라운드는 코드 변경이 없어 "회귀 검증"
대상은 아니지만, 아래는 검증 에이전트가 교차 확인하면 좋을 항목:
1. 축1/축2 벤치마크 수치가 다른 환경에서도 같은 방향(선형 스케일, 메모리가 진짜 한계)으로
   재현되는지.
2. 10,000장 프로젝트 정렬/검색 0.3~0.8초/회가 실사용에서 실제로 거슬리는 수준인지 육안
   판단(별도 개선 라운드 착수 여부는 사용자/리더 판단 필요 — 이번 라운드는 보고만 함).
3. QA.md BUG-014 보강 내용이 기존 기록과 모순 없는지 확인.

---

## 2026-08-21 — 디자인 7단계 실행안 중 ⑥ i18n 밖 3파일 en 전환 + ⑦ 팔레트 토큰 정규화

`docs/agents/design-log.md` "2026-08-20 — 4탭 디자인 톤 홀리스틱 재검토 완료" 항목의
"실행 순서 제안 7단계" 중 마지막 두 단계(6·7) 구현. 라운드 1~5(아이콘 SVG화/장식 이모지
제거/model_tab 팔레트/loss_chart 배색/학습·추론 서브스플리터)는 이미 완료+검증 완료 상태라
재작업하지 않음.

### ⑥ i18n 밖 3파일 en 전환
`app/widgets/image_browser.py`, `app/widgets/training_progress_dialog.py`,
`app/main_window.py` 3개 파일이 `app/core/i18n.py`의 `t()` 체계를 거치지 않고 직접
하드코딩하던 한국어 UI 문자열(버튼/라벨/툴팁/다이얼로그 타이틀·메시지)을 전부 `t()` 호출로
교체. `app/core/i18n.py`에 신규 키 **27개**를 ko/en 양쪽에 추가:
- `project.status_bar` (1개) — 상태바 "프로젝트: {name} ({path})"
- `browser.*` (22개) — 검색창 placeholder, 정렬 라벨·5개 정렬모드 라벨, 범례 3종
  (라벨링됨/OK/미라벨), 파일·폴더 추가 다이얼로그 타이틀, "이미지 없음" 타이틀/메시지,
  복사 중 진행 템플릿, 삭제 확인 타이틀·단일/다중 메시지·"…외 N개" 접미사, 가져오기 완료
  타이틀·메시지·중복 건너뜀 접미사
- `train_progress.*` (10개) — 다이얼로그 타이틀, 현재작업/ETA/큐 그룹박스 타이틀,
  이 작업·전체 큐 ETA 템플릿, 중지(현재/전체)·닫기 버튼, "모든 학습 완료"

`image_browser.py`의 `_SORT_MODES` 리스트(하드코딩 라벨 튜플)는 `_SORT_MODE_KEYS`
문자열 리스트로 바꾸고 `t(f"browser.sort.{mode_key}")`로 런타임 조회하도록 변경 —
`_on_sort_changed`의 인덱스 매핑도 함께 수정.

로그 메시지·주석·docstring 내 한국어는 대상이 아니므로 그대로 둠(각 파일에 grep
`[가-힣]`로 재확인, 남은 매치는 전부 주석/docstring뿐).

### ⑦ 팔레트 토큰 정규화 (발견 7·8, 저우선)
발견 6(`image_browser.py` 상태기호 색상)은 라운드 1에서 이미 `#10b981`/`#60a5fa`/
`#4b5563`로 정규화 완료 확인 — 재작업 없음.
- **발견 7**: `#888` → `#9ca3af` 2곳(`image_browser.py`의 `_lbl_status`,
  `labeling_tab.py`의 `_lbl_sel_hint`), `#ccc` → `#e5e7eb` 1곳
  (`training_progress_dialog.py`의 `_lbl_epoch`). `inference_tab.py`는 grep 결과
  이미 `#9ca3af`만 사용 중이라 변경 없음(확인만). `STATUS_COLOR`/`STATUS_ICON_SIZE`류
  딕셔너리에 남아있는 `#888888`/`#cccccc`(`training_progress_dialog.py`,
  `training_tab.py`)는 라운드 1에서 확정된 상태-범례 색(waiting/fallback grey)이라
  "이미 확정된 다른 라운드의 의도적 값"으로 판단해 건드리지 않음.
- **발견 8**: `training_tab.py`의 CUDA 배너 성공/실패 배경 `#0d1f0d`/`#1f0d0d`(팔레트
  밖 신규값)을 표준 그룹박스 배경 `#1f2329` + 좌측 3px 색상 보더(성공 `#10b981`, 실패
  `#f87171`)로 교체 — 새 색상 도입 없이 최소 침습으로 동일 시각 효과 유지.
  `cuda_diag_dialog.py`의 동일 배경값은 이번 지시 범위(training_tab.py의 CUDA
  배너만) 밖이라 손대지 않음.

### 검증
- `ast.parse()`로 수정한 6개 파일 전부 구문 오류 없음 확인.
- `QT_QPA_PLATFORM=offscreen` 환경에서 `app.core.i18n.t()` 포맷팅 결과(ko/en 양쪽)
  수동 확인, `ImageBrowser`/`TrainingProgressDialog` 실제 인스턴스 생성 + 대표 메서드
  (`set_current_job`/`update_epoch`/`set_done`) 호출까지 예외 없이 통과.
- `MainWindow` 전체 골든 패스(en 설정 시 실제 탭 전환/각 위젯 렌더링)와 CUDA 배너
  성공/실패 두 상태의 실제 시각 확인은 하지 않음 — 검증 에이전트 확인 필요.

### 커밋
- `96b829c` — feat: i18n 밖 3파일 en 전환 (+ image_browser.py `#888` 정규화 포함)
- `8f78f8a` — refactor: 팔레트 토큰 정규화 - 보조텍스트 색상 + CUDA 배너 (발견 7·8)

### 다음 단계 — 완료 보고 아님
검증(Verification) 에이전트가 다음을 확인해야 함:
1. 설정에서 언어를 en으로 바꾼 뒤 앱 재시작 시 `image_browser.py`/
   `training_progress_dialog.py`/`main_window.py` UI 텍스트가 실제로 영문으로
   표시되는지 (플레이스홀더, 정렬 콤보, 범례, 삭제/가져오기 다이얼로그, 학습 진행
   팝업 전부 포함).
2. CUDA 사용 가능/불가 두 상태에서 배너가 좌측 색상 보더로 정상 표시되는지
   (CUDA 미탑재 환경이면 "불가" 상태만이라도 확인).
3. `#888`→`#9ca3af`, `#ccc`→`#e5e7eb` 교체 지점이 다른 라벨(로그 패널 등)과
   시각적으로 부드럽게 어울리는지 육안 확인.

---

## 2026-08-21 — BUG-006 수정: 허용목록 밖 import 검증 오탐(false pass)

### 문제
`model_validator.validate()`가 `ALLOWED_MODULES`에 없는 모듈 import를 `[WARN]`
+ `result.ok=True`로만 처리해 검증 통과(초록 상태) + 로드 버튼 활성화까지
가지만, `model_loader.load_from_code()`의 `exec()` 샌드박스(`_make_safe_import`,
`_ALLOWED_ROOTS`)는 허용목록 밖 모듈이면 무조건 `ImportError`를 던져 로드가
항상 실패. 검증 결과와 로더 실제 동작이 불일치.

### 수정
- `app/core/model_validator.py` `_check_imports()` — `ast.Import`/`ast.ImportFrom`
  두 분기에서 허용목록 밖 모듈에 대해 `result.warnings.append(...)` →
  `result.errors.append(...)`로 변경. 메시지 문구는 그대로 유지.
- 로더 쪽 샌드박스 제약(보안 경계)은 건드리지 않음 — 검증기만 로더 동작에
  맞춤.
- `app/tabs/model_tab.py`는 이미 `result.ok`로 `_btn_load.setEnabled(...)`를
  제어하고 있어 별도 수정 불필요 — `ok=False` 전환만으로 로드 버튼이
  자연히 비활성화됨. 확인만 하고 코드는 변경하지 않음.
- `model_loader.py`의 `_ALLOWED_ROOTS`는 이미 `ALLOWED_MODULES`에서
  파생(`{m.split(".")[0] for m in ALLOWED_MODULES}`)되므로 두 목록이 항상
  동기화됨을 확인.

### 검증 (직접 실행, python 3.14)
`import random` + 유효한 `nn.Module` 서브클래스 코드로 `validate()` 호출:
```
ok= False
errors= ["Line 2: 'random' — 허용 목록에 없는 모듈입니다."]
warnings= []
```
`ok=False`이므로 `model_tab.py`의 `_on_validate()` else 분기(`_btn_load.setEnabled(False)`)를
타는 것을 코드 확인함 — 실제 UI 조작(에디터에 `import random` 입력 → 검증
버튼 클릭 → 로드 버튼 비활성화 + 빨간 "✗ 검증 실패" 라벨 확인)은 하지
않았음.

### 커밋
- `7e95ee0` — fix: 허용목록 밖 import를 WARN이 아닌 ERROR로 처리 (BUG-006)

### 다음 단계 — 완료 보고 아님
검증(Verification) 에이전트가 다음을 확인해야 함:
1. `python main.py` 실행 후 모델 탭에서 `import random`을 포함한 코드를
   붙여넣고 검증 버튼 클릭 시 상태 라벨이 빨간 "✗ 검증 실패"로 뜨고
   로드 버튼이 비활성화 상태를 유지하는지.
2. `import numpy`, `import torch.nn as nn` 등 허용목록 안 모듈만 사용하는
   기존 정상 코드가 여전히 통과(초록 라벨, 로드 버튼 활성화)하는지 —
   회귀 확인.
3. 허용목록 밖 import를 가진 코드로 실제 로드 버튼을 눌러도 이전처럼
   `ImportError`로 실패하던 경로가, 이제는 애초에 로드 버튼이
   비활성화되어 눌리지 않는지 (또는 강제로 활성화 우회 시도 없이 정상
   플로우로 확인).

---

## 2026-08-21 — BUG-009 (추론 탭 검색 필터 해제 시 카운터 미갱신) / BUG-010 (트리 펼침 화살표 미표시) 수정

### 대상 파일
- `app/tabs/inference_tab.py`
- `app/widgets/inference_image_list.py`

병렬 작업 중인 다른 구현 에이전트들이 담당한 `annotation_canvas.py` /
`labeling_tab.py` / `image_browser.py` / `model_validator.py`는 건드리지
않았다.

### BUG-009 — 원인
`InferenceImageList._apply_display()`는 필터/정렬이 바뀌어도 선택된
경로(`new_path`)가 이전(`cur_path`)과 동일하면 `image_selected` 시그널을
재발행하지 않는다. `inference_tab.py`의 `_update_nav_label()` 호출은
`image_selected` 수신 슬롯(`_on_image_selected`)과 `_after_load()` /
`_on_prev()` / `_on_next()`에만 연결돼 있어, "선택 이미지는 그대로인데
전체 개수만 바뀌는" 케이스(검색어 입력 후 지우기 등)를 놓쳐 "N / M"
표시가 갱신되지 않았다.

### BUG-009 — 수정
과설계 방지를 위해 새 getter 대신 시그널 하나만 추가:
- `InferenceImageList`에 `display_changed = pyqtSignal()` 추가.
- `_apply_display()` 마지막(선택 복원 후)에 선택 경로 변경 여부와 무관하게
  항상 `display_changed.emit()` 호출 — 필터/정렬/`load_folder`/
  `load_files`/`clear()` 등 표시 목록이 재구성되는 모든 경로를 한 곳에서
  커버.
- `inference_tab.py`에서 `self._img_list.display_changed.connect(self._update_nav_label)`
  한 줄 연결.

### BUG-010 — 원인
`inference_image_list.py`의 `_TREE_STYLE`(`image_browser.py`의 기존
스타일을 참고해 만든 사본)에 `QTreeWidget::branch { background: #111418; }`
규칙이 있어 Qt의 OS 기본 펼침/접힘 화살표 렌더링을 억제했다. 커스텀
화살표 이미지를 지정하지 않았기 때문에 화살표 자체가 사라진 것.

### BUG-010 — 수정
배경 지정이 다른 시각 효과와 결합돼 있지 않음을 확인 — `QTreeWidget::branch`
규칙 자체를 삭제해 Qt 기본 화살표 렌더링이 복원되도록 함(커스텀 화살표
아이콘 신규 제작 없음, 과설계 회피).

### 검증
- `python -c "import ast; ast.parse(...)"` 로 두 파일 구문 확인 — OK.
- `QApplication` 컨텍스트에서 `InferenceImageList()` 인스턴스화 + `display_changed`
  시그널 존재 확인 — OK.
- 실제 UI 조작(검색어 입력→삭제 후 카운터 확인, 트리에서 화살표 렌더링
  육안 확인)은 하지 않았음 — 검증 에이전트가 `python main.py`로 추론 탭에서
  폴더 로드 → 검색창에 텍스트 입력 → 지우기 → "N / M" 라벨이 즉시
  정정되는지, 하위 폴더가 있는 트리 항목 옆에 펼침/접힘 화살표가 보이는지
  확인해야 함.

### 커밋 — 주의 (git race)
편집 완료 시점에 병렬로 작업 중이던 다른 구현 에이전트가 같은 작업
디렉터리에서 `git commit`(전체 스테이징 포함 방식으로 추정)을 실행하면서,
당시 아직 커밋하지 않고 워킹 트리에 남아 있던 이 작업의 변경분
(`app/tabs/inference_tab.py`, `app/widgets/inference_image_list.py`)이
그 에이전트의 커밋에 함께 쓸려 들어갔다:

- 커밋 `251608e` — "fix: BUG-003/BUG-014 캔버스 유령 어노테이션·undo OOM
  크래시 수정" (다른 에이전트 작업). `git show 251608e -- app/tabs/inference_tab.py
  app/widgets/inference_image_list.py`로 diff를 대조해 BUG-009/BUG-010에
  의도한 변경 내용과 정확히 일치함을 확인했다.

이미 커밋된 내용을 다시 커밋할 수 없고(diff 없음), 병렬로 다른 에이전트가
아직 작업 중인 공유 워킹 트리에서 이 커밋을 amend/rebase하는 것은 더 큰
충돌 위험이 있어 시도하지 않았다. 코드 변경 자체는 완료·반영되어 있으며,
커밋 메시지가 BUG-009/BUG-010을 언급하지 않는 점만 이 로그로 보완한다.
리더는 필요 시 이 사실을 인지하고 커밋 히스토리 정리(예: 이후 별도
`docs:` 커밋으로 참조 남기기) 여부를 판단하면 된다.

### 다음 단계 — 완료 보고 아님
검증 에이전트가 `python main.py`로 추론 탭을 열어:
1. 폴더 로드 → 검색창에 임의 텍스트 입력(필터링 확인) → 지우기 → 하단
   "N / M" 카운터가 "다음" 버튼을 누르지 않아도 즉시 전체 개수로
   정정되는지.
2. 정렬 모드를 "폴더"로 바꿔 하위 폴더가 있는 트리에서 폴더 항목 좌측에
   펼침/접힘 화살표 인디케이터가 보이는지, 클릭으로 펼침/접힘이 되는지
   (더블클릭 없이).
를 실제 UI 조작으로 확인해야 완료로 간주할 수 있다.

---

## 2026-08-21 — BUG-005(P2) 처리: `image_browser.py` 폴더 그룹핑 죽은 코드 제거 + 문서 정정

### 배경
`docs/decisions-needed.md`에 등록돼 있던 BUG-005 처리 방향 3선택지 중, 리더가 "재귀
폴더 스캔 기능을 실제로 만드는 대신, 도달 불가능한 죽은 코드를 제거하고 관련 문서
주장을 정정"하는 방향으로 결정했다는 지시를 받아 진행. 근거: 진짜로 지원하려면
`app/core/dataset.py`의 학습 스캔 로직까지 함께 바꿔야 하는데, 2026-05-27 커밋
`00fd6779`가 `image_browser.py`를 의도적으로 비재귀로 맞춘 이유가 정확히 "학습 시
제외되는 이미지가 브라우저엔 보이는 불일치 방지"였음 — 별도 기능 개발이라 "버그 수정"
범위를 벗어난다고 판단.

### 확인 절차
1. `app/widgets/image_browser.py` 전체를 읽고 `_build_folder_tree`/`_make_folder_item`
   과 정렬모드 "folder"가 정확히 어디까지 걸쳐 있는지 파악.
2. 도달 가능한 다른 경로가 이 함수들에 의존하는지 확인 — `_apply_display()`가
   `self._sort_mode == "folder"`일 때만 `_build_folder_tree()`를 호출하고, 이
   sort_mode는 `_SORT_MODE_KEYS` 콤보에서만 설정 가능함을 확인. `reload()`는
   `images_dir().glob(pat)` 비재귀 스캔만, `_on_add()`/`_on_add_folder()`도 전부
   `images_dir()` 바로 아래로 평탄 복사만 하므로 `images_dir()` 하위에 서브폴더가
   생성될 방법 자체가 없음(BUG-005 원 보고와 동일하게 재확인).
3. **중요 — 별개 구현과의 혼동 방지**: `grep`으로 `_build_folder_tree`/`_make_folder_item`/
   `_get_folder_font`를 전체 검색한 결과 `app/widgets/inference_image_list.py`에도
   동일한 이름의 함수/전역이 존재함을 발견. 이쪽은 **별도 파일의 별도 구현**이며
   `rglob("*")`로 실제 재귀 스캔을 수행해(로드맵 라운드2 step5 로그·BUG-010 기록 확인)
   추론 탭에서 실사용 가능한 살아있는 기능임을 확인 — **image_browser.py 쪽만 삭제,
   inference_image_list.py는 손대지 않음**.
4. `browser.sort.folder` i18n 키(`app/core/i18n.py`)가 `image_browser.py`에서만
   참조됨을 grep으로 확인 후 ko/en 양쪽 삭제.

### 삭제/수정한 범위 (`app/widgets/image_browser.py`)
- `_build_folder_tree()` 메서드 전체 삭제 — `_apply_display()`에서만 호출되던 죽은 코드
- `_make_folder_item()` 메서드 전체 삭제 — `_build_folder_tree()`에서만 호출되던 죽은 코드
- `_get_folder_font()` 함수 + 모듈 전역 `_folder_font` 삭제 — `_make_folder_item()`에서만 사용
- `from collections import defaultdict` import 삭제 — `_build_folder_tree()`에서만 사용
- `from PyQt6.QtGui import QFont` import 삭제 — `_get_folder_font()`에서만 사용
- `_SORT_MODE_KEYS`에서 `"folder"` 제거 (콤보박스 "폴더" 옵션 자동 소멸)
- `_apply_display()`: `elif self._sort_mode == "folder": filtered.sort(...)` 정렬 분기와
  `if self._sort_mode == "folder": self._build_folder_tree(filtered) else: ...` 트리
  분기 삭제, 항상 평탄 렌더링 루프만 실행하도록 단순화
- `_select_by_index()`: `item.parent()`가 접힌 폴더면 자동 펼치던 로직 삭제(폴더 헤더
  자식이 더 이상 생성되지 않으므로 `item.parent()`가 항상 `None`) — 도달 불가능해진
  분기라 함께 정리, docstring도 "접힌 폴더는 자동 펼침" 문구 제거
- `refresh_item()`: `display = path.name if item.parent() is not None else
  self._rel_name(path)` → 항상 `self._rel_name(path)`로 단순화(같은 이유)
- `current_path()`/`navigate()`/`_get_item_path()`/`_on_delete()` docstring·주석에서
  "폴더 헤더" 관련 언급 제거(코드 동작은 변경 없음, 문구만 정정)

### 안전성 판단
- `_get_item_path()` 자체(None 반환 가능성 체크)는 유지 — 이 함수는 `self._tree.currentItem()`
  이 `None`일 수 있는 일반적인 경우를 위한 방어 코드이기도 해서 폴더 헤더 전용 로직이
  아님. 삭제하지 않음.
- `QTreeWidget::branch { background: ... }` 스타일(`_TREE_STYLE`)은 그대로 유지 — 트리
  위젯 자체(평탄 목록 렌더링)는 계속 쓰이므로 살아있는 코드.
- `svg_icon("folder", ...)` 아이콘 리소스 자체(`app/resources/icons/`, `icons.py`)는
  다른 곳(`main_window.py`, `log_panel.py`, `inference_image_list.py`)에서도 쓰이므로
  건드리지 않음 — `image_browser.py`의 `_make_folder_item()`이 사용하던 호출부만 그
  메서드와 함께 사라짐.
- `python -m py_compile app/widgets/image_browser.py app/core/i18n.py` 통과 확인.

### 문서 정정
- `QA.md`: BUG-005를 Open Issues 표에서 삭제하고 Closed Issues 표로 이동(근본원인/
  해결방법 기록), GitHub #1 VOC 응답 행을 "라벨링 탭은 폴더 그룹핑 미지원(단일 평탄
  목록) — 필요 시 별도 기능 요청으로 재논의"로 정정
- `docs/roadmap.md`: 라벨링 탭 "폴더 접기/펼치기 그룹 헤더" `[x]` 완료 표시를 `[ ]`
  미지원으로 정정(오기였음을 명시), 라운드2 로그의 "라벨링 탭 기존부터 지원" 문구와
  "GitHub 이슈 VOC" 절의 동일 문구를 함께 정정
- `docs/decisions-needed.md`: BUG-005 처리 방향 결정 완료로 해당 항목 전체 삭제(선택지
  1/2/3 중 사실상 "지금 별도 라운드로 고친다"의 변형 — 재귀 스캔 구현이 아니라 죽은
  코드 제거로 리더가 판단·확정)

### 커밋
- `5af01ed` — `refactor: BUG-005 처리 — image_browser.py 폴더 그룹핑 죽은 코드 제거 + 문서 정정`
  (`QA.md`, `app/core/i18n.py`, `app/widgets/image_browser.py`, `docs/decisions-needed.md`,
  `docs/roadmap.md` 5개 파일). push는 하지 않음.
- 커밋 시점에 작업 트리에 `app/tabs/inference_tab.py`/`app/widgets/inference_image_list.py`의
  다른 에이전트발 변경사항이 unstaged로 섞여 있었음 — 내 작업과 무관한 파일이라 `git add`
  대상에서 명시적으로 제외하고 위 5개 파일만 스테이징해 커밋. 커밋 직후 확인한 결과
  해당 두 파일은 이미 다른 에이전트가 별도 커밋(`251608e`)으로 반영을 마친 상태였고
  현재 작업 트리는 clean함(`git status --short` 빈 출력) — 파일 유실이나 누락 없음.

### 다음 단계 — 완료 보고 아님
검증 에이전트가 다음을 확인해야 완료로 간주할 수 있다:
1. `python main.py` 실행 → 라벨링 탭 이미지 브라우저 정렬 콤보에 "폴더" 옵션이 더 이상
   없는지(4개 옵션만: 파일명↑/파일명↓/완료↑/미완료↑).
2. 기존 정상 기능(검색, 나머지 3개 정렬 모드, 이미지 추가/삭제, OK/라벨 상태 아이콘,
   키보드 네비게이션) 회귀 없는지.
3. 추론 탭의 폴더 트리(`InferenceImageList`, 정렬모드 "폴더")는 이번 변경과 무관하게
   그대로 정상 동작하는지(회귀 확인 차원).

---

## 2026-08-21 — BUG-003/BUG-014 수정 (annotation_canvas.py)

### 변경
- `app/widgets/annotation_canvas.py`

**BUG-003 — Select 도구 드래그 후 유령 어노테이션**
- `_translate_selected(dx, dy)`: `warpAffine`로 이동을 적용한 직후, `brush_mask`
  타입 어노테이션 중 마스크가 전량 0이 된 것들의 `annotation_id`를 모아
  `self._annotations`에서 제거하고 `self._selected_ids`에서도 함께 제거.
  폴리곤 타입은 마스크가 없어 대상에서 제외(요구사항대로 무관).

**BUG-014 — 브러시 undo 스택 deepcopy OOM 크래시**
- `_push_undo()`의 `copy.deepcopy(self._annotations)` 호출을
  `try/except MemoryError`로 감쌈. 실패 시 `app.core.logger.get_logger(__name__)`로
  경고 로그를 남기고 `return` — 해당 undo 스텝은 스택에 추가하지 않고 건너뛰되,
  호출부(브러시/지우개 페인트 시작 로직)는 그대로 진행되어 사용자의 편집 자체는
  손실 없이 계속됨.
- numpy `_ArrayMemoryError`는 `MemoryError`의 서브클래스임을 실제 설치된 numpy
  2.4.4로 확인(`numpy._core._exceptions._ArrayMemoryError.__mro__`에 `MemoryError`
  포함) — 버전마다 경로가 다른(`numpy.core` vs `numpy._core`) private 모듈을
  별도 import할 필요 없이 표준 `MemoryError` 하나로 두 버전 모두 커버.

### 검증 (스크립트, `python main.py` 미실행 — 순수 로직 단위 검증)
- `_push_undo` 로직을 동일하게 재현해 `copy.deepcopy`를 `MemoryError`로 mock →
  예외가 앱을 죽이지 않고 `return`으로 빠져나가며 undo 스택이 비어있는 그대로
  유지됨을 확인.
- `_translate_selected` 로직을 재현해 마스크가 전량 0이 되도록 큰 폭(-10,-10)
  으로 이동 → 빈 마스크 어노테이션이 리스트와 선택 집합에서 모두 제거됨을 확인.
- `python -m py_compile app/widgets/annotation_canvas.py` 통과.

### 커밋
- `251608e` — `fix: BUG-003/BUG-014 캔버스 유령 어노테이션·undo OOM 크래시 수정`
  (`app/widgets/annotation_canvas.py`)
- **git race 발생·해결 기록**: `git add app/widgets/annotation_canvas.py`로 내 파일만
  스테이징했음에도, `git commit` 실행 시점에 동시 작업 중이던 다른 에이전트가
  거의 같은 순간 `app/tabs/inference_tab.py`/`app/widgets/inference_image_list.py`를
  스테이징해 인덱스에 함께 들어가 있었고, 이 두 파일이 내 커밋(`251608e`)에 의도치
  않게 함께 반영됨. 이후 `git reset --soft`로 되돌리려다 그 사이 또 다른 에이전트가
  `251608e` 위에 쌓은 커밋(`66efeaf`)까지 같이 떨어져 나갈 뻔한 상황을 reflog로
  즉시 발견해 `git reset --soft 66efeaf`로 원상 복구. 이후 해당 두 파일은 git
  히스토리를 재작성(rebase 등)하는 대신 — 지시받은 대로 그 파일들을 직접 건드리지
  않는 범위 내에서 — Edit 도구로 스크래치패드에 백업해둔 원래 WIP 내용과 diff가
  0임을 확인해 아무 손실 없이 원상태로 남겼음을 검증. 그 사이 BUG-009/BUG-010
  구현 에이전트도 같은 race를 독립적으로 발견해 `ba0d487` 커밋으로 "코드는 251608e에
  병합됨"을 기록함 — 두 기록이 서로 일치. 최종적으로 `git status`는 clean이며
  파일 유실 없음.

### 다음 단계 — 완료 보고 아님
검증 에이전트가 다음을 확인해야 완료로 간주할 수 있다:
1. `python main.py` 실행 → 라벨링 탭에서 Select 도구로 brush_mask 어노테이션을
   캔버스 밖까지 완전히 드래그한 뒤, 어노테이션 목록에 렌더링되지 않는 항목이
   남지 않는지(BUG-003 재현 시나리오).
2. (재현이 번거로우면 스킵 가능) 대형 이미지에 brush_mask 어노테이션을 대량으로
   쌓은 뒤 새 브러시 스트로크 시작 시 `MemoryError`가 실제로 발생하는 극단 상황을
   인위적으로 만들기 어려우므로, 코드 리뷰로 `try/except` 범위와 로그 메시지가
   요구사항과 일치하는지 확인.

---

## 2026-08-24 — Windows exe + Inno Setup 인스톨러 빌드 도구 (build.spec / setup.iss / build.bat)

### 배경
앱 기능이 아닌 빌드/배포 툴링 작업. 로컬에 이미 설치된 PyInstaller 6.20(`py -3`),
torch 2.11.0+cu128(CUDA 빌드), Inno Setup 6.7.3(ISCC.exe)을 그대로 사용해
onedir 패키징 + 설치 마법사를 만드는 것이 목표. 실제 빌드 실행/검증은 범위 밖 —
검증 서브에이전트가 별도로 수행.

### 조사 (구현 전 코드 리딩)
- `main.py`의 `_preload_libs()`가 `importlib.import_module()`로 numpy/cv2/PIL.Image/
  torch/matplotlib를 동적 로드 — PyInstaller 정적 분석이 못 잡는 유일한 지점.
- `app/core/dataset.py`, `inference_engine.py`, `auto_labeler.py`의 `torchvision...` 지연
  import와 `app/core/augmentations.py`의 `albumentations` 지연 import는 함수 내부에
  있어도 여전히 정적 `import` 문이라 PyInstaller가 자동 추적함 (importlib 동적 로드와
  달리 안전) — 확인 후 hiddenimports에 안전망으로만 추가, 필수는 아님.
- `pyinstaller-hooks-contrib`(로컬 설치됨, 2026.5)에 torch/torchvision/cv2 전용 hook이
  이미 있음을 확인 — 수동 `collect_dynamic_libs` 등 불필요.
- **`app/model_presets/__init__.py`의 `load_preset_code()`가 프리셋 `.py` 파일을
  `read_text()`로 텍스트로 읽음** — import가 아니라서 PyInstaller가 코드로 인식하지
  못하고, 데이터로도 안 넣으면 frozen 빌드에서 프리셋 드롭다운이 전부 빈 코드로
  나오는 실제 버그가 될 뻔함 → `datas`에 `app/model_presets` 명시적 포함.
- `app/widgets/icons.py`의 `_ICON_DIR`(`app/resources/icons/*.svg`)도 동일한 이유로
  `datas`에 포함.
- **PyInstaller onedir에서 `__file__`이 실제 파일이 없는 합성 경로를 가리키는지
  직접 실험으로 검증**: 스크래치패드에 미니 패키지를 만들어 `py -3 -m PyInstaller
  --onedir`로 빌드해 실행한 결과, frozen 상태에서 서브모듈의 `__file__`은
  `dist/<name>/_internal/pkg/sub.py`처럼 실제 존재하지 않는 경로를 가리키고,
  `Path(__file__).parent.parent...` 체이닝은 결국 실존하는 `_internal` 폴더로
  귀결됨을 확인. `main.py: ensure_data_dirs()`와 `app/core/project.py:
  get_projects_root()`가 이 패턴으로 데이터/프로젝트 루트를 계산하고 있어, 고치지
  않으면 사용자 데이터가 `_internal`(PyInstaller 내부 라이브러리 폴더) 안에
  생성되는 것 자체는 크래시는 아니지만 의미론적으로 잘못됨 — 지시받은 대로
  `getattr(sys, 'frozen', False)` 분기로 `sys.executable` 기준 경로를 쓰도록 최소
  수정. `icons.py`/`model_presets/__init__.py`는 같은 `__file__` 체이닝이지만
  datas 배치 위치와 자연스럽게 일치해 문제 없음을 확인하고 그대로 둠(ponytail).
- `app/core/logger.py`의 `LOG_DIR = Path("data/logs")`, `app/core/i18n.py`의
  `SETTINGS_FILE = Path("data/settings.json")`은 `__file__`이 아니라 CWD 기준이라
  코드 수정 대상은 아니지만, Inno Setup 바로가기에 `WorkingDir: {app}`을 명시해
  CWD가 항상 설치 폴더가 되도록 함으로써 실행 방식(더블클릭/시작 메뉴)에 관계없이
  일관되게 만듦.

### 변경 (코드)
- `main.py`: `ensure_data_dirs()` — frozen 시 `sys.executable` 기준으로 base 계산.
- `app/core/project.py`: `_app_root()` 헬퍼 추가(frozen 분기), `default_projects_root()`
  공개 함수로 분리, `get_projects_root()`가 이를 사용하도록 변경.
- `app/widgets/settings_dialog.py`: `_on_reset_projects_root()`가 `Path(__file__)`
  중복 계산 대신 `project.default_projects_root()`를 호출하도록 교체 (중복 로직
  제거 — 같은 버그를 두 곳에서 고칠 필요 없게 함).

### 신규 파일
- `build.spec` — PyInstaller onedir spec. `name="SegmentationModelUI"`,
  `console=False`(오류는 `data/logs/*.log` 파일 + `logger.py`의 GUI 예외 팝업으로
  추적 가능하므로 콘솔 불필요 확인됨), hiddenimports(위 조사 내용 반영),
  datas(`app/resources/icons`, `app/model_presets`).
- `installer/setup.iss` — Inno Setup 스크립트. `PrivilegesRequired=lowest` 채택
  (이유를 스크립트 내 주석으로 명시: `{autopf}`가 admin 권한 없이 쓰기 가능한
  `{localappdata}\Programs`로 자동 해석되는 Inno 6 "Auto" 상수 동작을 이용 — 앱이
  설치 폴더 밑에 `data/`·`projects/`를 직접 쓰기 때문에 Program Files에 admin
  설치하면 표준 사용자 실행 시 쓰기 권한 문제가 생길 수 있음). 시작 메뉴 바로가기
  기본 + 바탕화면 바로가기 선택적 체크박스, 설치 후 실행 옵션, 언인스톨러는 Inno
  Setup 기본 기능 그대로 사용(추가 코드 없음).
- `build.bat` — `build/`,`dist/` 정리 → `py -3 -m PyInstaller build.spec` →
  `ISCC.exe installer\setup.iss` 순차 실행, 각 단계 `if errorlevel 1 goto :error`로
  즉시 중단. 마지막에 `installer\output\*.exe`를 나열해 버전 번호를 하드코딩하지
  않고도 정확한 산출물 경로를 출력.

### 발견한 환경 이슈 (구현 범위 밖, 검증/사용자 확인 필요)
- **`albumentations`와 `opencv-python-headless`가 로컬 `py -3`/`py -3.12` 환경 어디에도
  설치돼 있지 않음** (`opencv-python`은 설치돼 있어 `cv2` import 자체는 됨).
  `requirements.txt`엔 있지만 실제 pip 환경엔 없는 상태 — 지금 상태로 `build.bat`을
  돌리면 `albumentations` hidden import를 못 찾는다는 경고까지는 나되 빌드 자체는
  계속되지만(hiddenimports 미해결은 경고 수준), 실행 시점에 학습 탭에서 증강
  파이프라인을 사용하면 `ModuleNotFoundError`가 날 가능성이 높음. 설치는 이번
  작업 범위(빌드 도구 3개) 밖이라 손대지 않았고, 검증 단계에서 확인 필요.

### 검증
- `py -3 -m py_compile build.spec` 통과 (문법 검증만 — PyInstaller 런타임 이름
  `Analysis`/`EXE`/`COLLECT` 해석은 실제 빌드 시에만 됨).
- `installer/setup.iss`는 `dist/SegmentationModelUI/`가 실존해야 ISCC 전체 컴파일이
  가능해 이번엔 문법 검토(수동)만 함 — 실제 `py -3 -m PyInstaller build.spec` 및
  `build.bat` 전체 실행은 지시대로 하지 않음.
- 별도 스크래치패드 미니 프로젝트로 PyInstaller onedir의 `__file__` 동작만 실측
  검증(위 조사 항목 참고) — 실제 앱 빌드는 아님.

### 커밋
- `f3c5377` — `feat: Windows exe + Inno Setup 인스톨러 빌드 도구 추가 (build.spec/setup.iss/build.bat)`

### 다음 단계 — 완료 보고 아님
검증 에이전트가 다음을 확인해야 완료로 간주할 수 있다:
1. `albumentations`, `opencv-python-headless` 설치 여부 확인(누락 시 사용자에게
   설치 필요 안내).
2. 프로젝트 루트에서 `build.bat` 실제 실행 → `dist/SegmentationModelUI/` 생성,
   `SegmentationModelUI.exe` 정상 기동(라벨링/학습/추론 탭 스모크 테스트) 확인.
3. `installer\output\SegmentationModelUI-Setup-*.exe` 실행 → 관리자 권한 프롬프트
   없이(설계대로 `PrivilegesRequired=lowest`) 설치되는지, 설치 후 `data/`·`projects/`
   폴더에 정상적으로 쓰기가 되는지(런타임에 이미지 추가·학습 실행 등) 확인.
4. 언인스톨 시 파일이 깨끗이 제거되는지 확인.
3. 기존 Select/브러시/지우개/undo 정상 동작(회귀) 확인.

## 2026-08-24 — "Vertex Frame" 로고 자산화 + 앱 전반 아이콘 적용

### 배경
사용자가 로고 디자인 3안 중 "Vertex Frame"(옵션 B)을 최종 확정. SVG 스펙을
그대로 자산 파일로 만들고 윈도우 아이콘·타이틀바·exe·설치 프로그램에 적용하는
작업.

### 변경 (자산)
- `app/resources/logo.svg` — 지시받은 SVG 그대로 저장 (색상·좌표 변경 없음).
  `app/resources/icons/`가 아니라 `resources/` 바로 아래 배치 — 브랜드 마크는
  `app/widgets/icons.py`의 `currentColor` 재색상 로직 대상이 아니라서 기존
  아이콘 세트와 물리적으로 분리해 혼동을 방지.
- `app/resources/app_icon.ico` — `scripts/gen_icon.py`로 생성한 멀티 해상도
  (16/32/48/256) ICO.

### 변경 (코드)
- `scripts/gen_icon.py` (신규, 1회성 생성 스크립트 — 재사용 스캐폴딩이 아니라
  로고가 바뀌면 재실행할 자산 생성 도구로 유지): `QSvgRenderer`로 256×256
  1장만 투명 배경 렌더링 후 Pillow `Image.save(..., format="ICO", sizes=[...])`
  로 각 크기 다운샘플링 — 처음엔 각 크기를 개별 렌더링해
  `append_images=`로 묶으려 했으나 이 Pillow 버전(12.1.1)에서 16×16 프레임
  1장만 저장되는 문제를 실측으로 확인(ICO 바이너리 헤더 직접 파싱해 entry
  count=1 확인)하고, 표준적인 "최대 해상도 1장 + sizes 다운샘플" 방식으로
  전환해 4개 프레임(count=4) 정상 생성 확인.
- `main.py`: `QApplication` 생성 직후 `app.setWindowIcon(QIcon(str(icon_path)))`
  추가. 경로는 `Path(__file__).resolve().parent / "app" / "resources" /
  "app_icon.ico"` — main.py가 프로젝트 루트에 있으므로 `ensure_data_dirs()`의
  `sys.frozen` 분기와 달리 여기선 `__file__` 체이닝만으로 충분(datas 배치
  위치와 일치 — `icons.py`의 `_ICON_DIR` 패턴과 동일 근거, 이전 라운드에서
  스크래치패드 실측으로 PyInstaller onedir의 `__file__`이 `_internal` 내
  실제 파일로 귀결됨을 확인해둔 것을 재사용). 파일 없을 때는 조용히 스킵
  (개발 환경에서 아이콘 생성 전에도 앱이 죽지 않도록).
  `app/main_window.py`는 건드리지 않음 — `QApplication.setWindowIcon()`이
  자체 아이콘 없는 모든 하위 윈도우의 기본값이 되므로 `MainWindow`에서
  중복 호출할 필요 없음.
- `build.spec`: `datas`에 `("app/resources/app_icon.ico", "app/resources")`
  추가(코드가 아니라 경로로 읽는 리소스라 명시 필요 — `icons.py`/
  `model_presets` 항목과 동일 이유), `EXE(...)` 호출에 `icon="app/resources/
  app_icon.ico"` 추가해 exe 자체 아이콘 지정.
- `installer/setup.iss`: `[Setup]`에 `SetupIconFile={#MyDistDir}\app\resources\
  app_icon.ico` 추가(인스톨러 자체의 아이콘 — `UninstallDisplayIcon`은 기존대로
  exe를 가리키므로 건드리지 않음).

### 검증
- `py -3 -m py_compile main.py app/main_window.py build.spec` 통과(문법 검증).
- ICO 바이너리 헤더를 직접 파싱해 16/32/48/256 4개 프레임이 모두 들어있음을
  확인.
- 지시대로 실제 앱 구동(타이틀바/작업표시줄에 아이콘이 보이는지)까지는
  검증하지 않음 — **별도 검증 서브에이전트 확인 필요**. 특히 실제
  `build.bat` 전체 실행(exe/설치 프로그램 아이콘 반영 여부)은 이번 라운드
  범위 밖.

### 만든/수정한 파일
- 신규: `app/resources/logo.svg`, `app/resources/app_icon.ico`,
  `scripts/gen_icon.py`
- 수정: `main.py`, `build.spec`, `installer/setup.iss`

---

## 2026-08-25 — GitHub #9: 팬 드래그 중 휠 줌 초점 어긋남 수정

### 배경
- 기획 결과: `docs/specs/voc-github-issues-round3-2026-08-25.md`.
- 원인: `AnnotationCanvas.mousePressEvent()`가 팬 드래그 시작 시
  `_pan_start_mouse`/`_pan_start_offset`를 한 번만 캡처하고, 이후
  `mouseMoveEvent()`는 항상 이 절대 기준값으로 `self._pan`을 재계산한다.
  드래그 도중 `wheelEvent()`가 커서 기준으로 `self._zoom`/`self._pan`을
  올바르게 갱신해도, 바로 다음 `mouseMoveEvent()`가 줌 이전 시점의 stale한
  기준값으로 덮어써 초점이 틀어졌다.

### 변경
- `app/widgets/annotation_canvas.py` `wheelEvent()` — `self._pan_active`가
  True일 때 줌 갱신 직후 `_pan_start_mouse`/`_pan_start_offset`도 새
  커서 위치/`self._pan`으로 함께 갱신하도록 3줄 추가. `_pan_active`가
  False일 때(다른 도구)는 기존 로직 그대로 — 회귀 없음.

### 검증
- `py tests/test_canvas_zoom_pan.py` — 신규 회귀 테스트, 통과 확인.
  수정 전 코드로 `git stash`해서 동일 테스트를 돌리면 `AssertionError`로
  실패하는 것도 확인함 (버그 재현 → 수정 후 통과 순서로 검증).
- 브러시/폴리곤/셀렉트 도구는 `_pan_active`가 항상 False라 이번 변경
  분기를 타지 않음 — 코드 레벨로 회귀 없음 확인.
- 실제 GUI 마우스 드래그+휠 조작 실측은 하지 않음 — **검증 서브에이전트
  확인 필요**.

### 만든/수정한 파일
- 수정: `app/widgets/annotation_canvas.py`
- 신규: `tests/test_canvas_zoom_pan.py`

---

## 2026-08-25 — 최신 논문/기업 공개 모델 프리셋 3종 추가 (SegFormer/SegNeXt/PIDNet)

### 배경
- 리더가 웹서치로 기획 조사, 사용자가 최종 확정: SegFormer, SegNeXt, PIDNet.
- 샌드박스 제약(허용 import: torch/torch.nn/torch.nn.functional/torch.nn.init,
  torchvision, numpy, math, typing, collections, functools, itertools 등,
  `einops`/`timm`/`transformers` 등 외부 라이브러리 금지) 안에서 순수
  `torch.nn` 프리미티브로 직접 구현.

### 변경
- `app/model_presets/segformer.py` (신규) — SegFormer (Xie et al., NeurIPS
  2021). MiT 계층적 트랜스포머 인코더 4단계(OverlapPatchEmbed →
  EfficientSelfAttention[SR ratio로 K/V 시퀀스 축소] → Mix-FFN[depthwise
  3x3 conv로 위치 인코딩 대체]) + all-MLP 디코더(각 스테이지를 공통 차원으로
  투영 → 1/4 해상도로 concat → fuse). MiT-B0 스케일을 채널
  [32,64,160,256]/depth [2,2,2,2]로 경량화. ≈3.71M 파라미터.
- `app/model_presets/segnext.py` (신규) — SegNeXt (Guo et al., NeurIPS
  2022). MSCAN 인코더 4단계, 각 블록은 depthwise 5x5 conv →
  1x7+7x1/1x11+11x1/1x21+21x1 스트립 conv 브랜치 합산 → 1x1 conv로
  attention weight 생성 → 입력에 elementwise 곱(MSCA) → conv 기반 FFN.
  원 논문의 Hamburger(행렬분해) 디코더는 구현하지 않고 마지막 3단계
  특징을 공통 채널로 투영·upsample·concat·conv하는 경량 디코더로
  단순화(docstring에 명시). ≈3.40M 파라미터.
- `app/model_presets/pidnet.py` (신규) — PIDNet (Xu et al., CVPR 2023).
  공유 stem(1/8 해상도) → P(Detail, 1/8 유지 residual block)/I(Context,
  1/16→1/32 다운샘플 + PPM)/D(Boundary, 1/8 얕은 conv) 3-브랜치.
  이 앱의 모델 계약이 `forward(x) -> Tensor` 단일 반환만 허용해 원 논문의
  boundary auxiliary loss/멀티 출력은 쓸 수 없으므로, D 브랜치는 최종
  반환값에 포함하지 않고 `sigmoid(D 특징 conv)`를 P/I 융합
  pixel-attention 게이트로만 내부 사용(docstring에 설계 결정 명시).
  ≈0.92M 파라미터.
  - 구현 중 발견: `_PPM`의 bin=1 풀링(출력 1x1) 뒤에 `BatchNorm2d`를 쓰면
    배치 크기 1 학습 시 "Expected more than 1 value per channel" 오류가
    남 (N*H*W=1). 배치/공간 크기에 무관한 `GroupNorm(1, C)`로 교체해 해결.
- `app/model_presets/__init__.py` — `PresetInfo` 3개 등록(기존 프리셋들
  뒤에 추가, key/title/tagline/use_case/params/pros/cons 필드 구성 동일
  패턴 유지). 총 프리셋 10개.

### 검증 (구현 단계 최소 검증 — 스크래치 스크립트, 저장소 미포함)
- 세 파일 모두 `app/core/model_validator.py`의 AST 검증(`validate()`)을
  실제로 통과함 확인 (허용 import만 사용, 금지 호출 없음, forward 있는
  nn.Module 서브클래스 존재).
- `app/core/model_loader.py`의 `load_from_code()`로 실제 로드 —
  마지막에 정의된 클래스(SegFormer/SegNeXt/PIDNet)가 정확히 선택됨
  확인(헬퍼 클래스는 모두 그 이전에 정의).
- `torch.randn(1, 3, 256, 256)` 더미 입력으로 forward pass:
  num_classes=2, 5 각각에서 출력 shape이 정확히
  `(1, num_classes, 256, 256)`임을 확인.
- `loss = out.mean(); loss.backward()`로 그래디언트 확인 — 모든 파라미터
  그래디언트에 NaN 없음, 정상적으로 흐름 확인 (`model.train()` 모드에서
  배치 크기 1로 실행해 PPM 수정 이후 정상 동작 재확인).
- `py -3 -m py_compile`로 4개 파일 문법 검증 통과.
- 커밋: `c9f49e6`

### 실제 파라미터 수 (기본 num_classes=2 기준)
| 모델 | 파라미터 수 |
|---|---|
| SegFormer | 3,714,658 (≈3.7M) |
| SegNeXt | 3,404,098 (≈3.4M) |
| PIDNet | 915,746 (≈0.9M) |

### 관련
- 이번 라운드는 구현만 수행. 모델 탭 드롭다운에서 실제로 선택되는지,
  라벨링→학습→추론 골든패스에서 세 모델이 실제로 학습·추론까지 도는지는
  **검증 서브에이전트 확인 필요** — 아직 완료로 간주하지 않음.

---

## 2026-08-25 — 어노테이션 가져오기(Import) 기능 추가

### 배경
`app/widgets/export_dialog.py`(어노테이션만 내보내기, JSON 포맷)의 짝이 되는
가져오기 기능이 없었음. 프로젝트 전체 zip 백업/복원
(`project_export_dialog.py`/`project_import_dialog.py`)과는 별개 기능.

### 변경
- `app/widgets/import_dialog.py` (신규) — `ImportAnnotationDialog(QDialog)`.
  - 입력 폴더 선택 (`classes.json` + `annotations/` 구조 기대, 없으면
    `import_ann.invalid_dir` 에러).
  - 충돌 정책 라디오: 덮어쓰기 / 기존 유지(건너뛰기). 로컬에 어노테이션이
    없는 이미지는 정책과 무관하게 가져옴.
  - "새 이미지도 함께 가져오기" 체크박스(기본 켜짐) — 켜져 있고
    `images/{파일명}`이 있을 때만 `_project.images_dir()`로 복사.
  - `classes.json` 병합: 로컬에 이미 있는 `class_id`는 유지(이름/색 보존),
    없는 것만 추가 후 `save_classes()`.
  - `annotations/*.json` 순회 — `coords=="relative"`면 polygon 점을
    현재 실제 이미지 크기(`PIL.Image.open`)로 절대화, `brush_mask`는
    RLE 디코드 후 크기가 다르면 `cv2.resize(..., cv2.INTER_NEAREST)`로
    맞춤.
  - 완료 후 결과 요약 메시지박스(가져옴/기존유지/이미지없음/새이미지/새클래스
    카운트), 진행바, `get_logger` 로깅.
- `app/main_window.py` — Export 버튼 옆에 Import 버튼 추가
  (`clipboard` 아이콘 재사용, 새 아이콘 안 만듦). `_on_open_import_ann()`
  슬롯에서 다이얼로그 실행, accept + 실제 변경 있으면
  `self._labeling_tab.reload_after_import()` 호출.
- `app/tabs/labeling_tab.py` — `reload_after_import()` 공개 메서드 추가
  (기존 `_on_auto_label()`의 현재 이미지 재로드 + `_image_browser.reload()`
  패턴 재사용).
- `app/core/i18n.py` — `import_ann.*`, `menu.import_ann.tip` 키를
  한국어/영어 둘 다 추가 (`project_import.*`와 네임스페이스 충돌 없음).

### 검증 (구현 단계)
- 문법 검증: `ast.parse()`로 4개 변경 파일 통과.
- 라운드트립 스크립트(스크래치패드, 저장소 밖)로 실제 실행 검증:
  - 임시 프로젝트 A에서 polygon(class 1) + brush_mask(class 2) 어노테이션
    2장 생성 → `ExportDialog._export_json(relative=True, include_images=True)`
    로 내보냄.
  - 임시 프로젝트 B(이미지 1장은 기존 어노테이션 있음, 이미지 1장은 없음)에
    SKIP 정책으로 가져오기 → 기존 어노테이션 유지 확인, 새 이미지는 복사되고
    brush_mask가 원본과 정확히 일치(`np.array_equal`) 확인, `class_id=2`
    (`extra`)가 새로 추가되고 로컬 `class_id=1`(`object`) 이름은 안 바뀜 확인.
  - 같은 프로젝트에 OVERWRITE 정책으로 재실행 → 기존 어노테이션이 가져온
    polygon 좌표로 정확히 교체됨 확인(절대좌표 역산 오차 1e-6 이내).
  - 새 프로젝트 C에서 export 당시(60×40)와 다른 크기(120×80)의 이미지에
    가져오기 → `cv2.resize` 리사이즈된 mask shape/내용 확인.
  - `ImportAnnotationDialog()`를 여러 번 인스턴스화해도 에러 없음
    (QMessageBox는 모킹해 모달 블로킹 회피, offscreen platform 사용).
- 실제 GUI 클릭(버튼 위치, 다이얼로그 레이아웃, 라벨링 탭 실시간 갱신)은
  검증 서브에이전트가 확인해야 함 — **아직 완료로 간주하지 않음**.

### 커밋
`2837c5c` — `feat: 어노테이션 가져오기(Import) 기능 추가`

### 관련
- YOLO/COCO 포맷 import는 스코프 밖(요청서 명시) — JSON 포맷만 지원.
- 새 SVG 아이콘을 만들지 않고 기존 `clipboard.svg` 재사용.

---

## 2026-08-25 — 추론 결과 AI score/픽셀 크기 threshold 필터 + blob별 Excel 내보내기

### 배경
사용자 요청: 추론할 때 AI 신뢰도 점수와 blob(연결 요소) 픽셀 크기 기준으로 threshold를
걸고, 각 blob별 통계를 Excel로 내보낼 수 있게 해달라. 리더가 사전에 코드를 조사해
설계(InferenceResult에 raw_class_map/confidence_map 보관 → 모델 재실행 없는
refilter()로 재필터링)를 확정해 구현 지시서로 전달.

### 변경
- `app/core/inference_engine.py`
  - 신규 dataclass `BlobStat`(blob_id, class_id, class_name, pixel_count,
    mean/min/max_confidence, centroid_x/y, bbox_x/y/w/h).
  - `InferenceResult`에 `raw_class_map`(필터 전 원본 argmax 클래스맵),
    `confidence_map`(픽셀별 최고 클래스 확률, float32), `blobs: list[BlobStat]` 필드 추가.
  - `run()`: `torch.softmax` + `probs.max(dim=1)`로 confidence까지 계산해 원본
    해상도로 BILINEAR 리사이즈(class_map은 기존대로 NEAREST). `min_confidence`,
    `min_pixel_size` 파라미터 추가.
  - `run_sliding_window()`: 이미 갖고 있던 `acc`/`counts`에서 `probs_avg.max(axis=0)`로
    confidence_map 계산(추가 forward pass 없음). 동일한 threshold 파라미터 추가.
  - 신규 `_compute_blobs_and_filter()`: 클래스별 `cv2.connectedComponentsWithStats`
    (connectivity=8, class_id==0 배경 제외)로 blob 분리, threshold 미달 blob은
    배경으로 되돌리고 blob 리스트에서 제외. blob_id는 이미지 전체 기준 1부터 순차 부여.
    최초 구현은 blob마다 `confidence_map[comp_mask]` 부울 인덱싱(O(H·W) per blob)이라
    blob이 많을 때(500개, 2000×3000 합성 테스트) 872ms까지 걸려 `np.bincount` +
    `np.minimum/maximum.at`로 라벨별 mean/min/max를 픽셀 1회 순회로 계산하도록
    최적화(552ms로 단축, 클래스 수에 비례할 뿐 blob 수와 무관 — 나머지는 cv2/컬러화
    자체 비용으로 스펙에서 명시한 "수백 ms" 범위 내).
  - 신규 `refilter(raw_class_map, confidence_map, image_path_or_pil, min_confidence,
    min_pixel_size, opacity) -> InferenceResult`: 모델 재실행 없이 순수 numpy/cv2/PIL
    연산만으로 필터+오버레이+class_stats 재계산 (코드 리뷰로 torch 참조 0건 확인).
  - 신규 `export_blobs_to_excel(rows, out_path)`: openpyxl로 (이미지파일명, BlobStat)
    목록을 xlsx 1개 시트에 저장, 헤더만 볼드.
- `app/tabs/inference_tab.py`
  - "최소 AI 점수"(QDoubleSpinBox, 0~100%) / "최소 픽셀 크기"(QSpinBox, 0~100000px)
    스핀박스 추가 → `valueChanged` 시 `_on_threshold_changed()`가 `engine.refilter()`
    호출(추론 전이면 no-op, 다음 실행 시 반영). "탐지된 blob 수: N개" 라벨 추가.
  - **기존 `_on_opacity_changed()` 버그 수정**: 기존엔 opacity만 바꿔도 `engine.run()`을
    통째로 재실행해 threshold=0으로 리셋되는 문제가 생길 뻔했음(신규 필터 기능과
    충돌) — `engine.refilter()`로 교체해 forward pass 없이, 현재 threshold를 유지한
    채 재합성하도록 수정. 부수적으로 opacity 슬라이더의 기존 성능 문제도 해결됨.
  - "Excel로 내보내기" 버튼(기존 `export.svg` 아이콘 재사용) 추가. 폴더 모드+이미지
    2장 이상이면 "현재 이미지만" vs "목록 전체 일괄 추론" QMessageBox 커스텀 버튼으로
    질의. 전체 선택 시 `QProgressDialog`(Qt 내장 위젯, 별도 다이얼로그 클래스 신설
    안 함)로 진행률 표시하며 순차 추론(현재 선택 이미지는 캐시된 `_last_result` 재사용).
    `openpyxl` 컬럼: 이미지파일명/blob_id/class_id/클래스명/픽셀수/평균·최소·최대
    신뢰도(%)/중심x·y/bbox_x·y·w·h.
- `app/widgets/inference_image_list.py`: 일괄 내보내기용 `paths()` 접근자 추가
  (현재 필터+정렬된 전체 경로 리스트 반환).
- `requirements.txt`: `openpyxl>=3.1.0` 추가, `py -3 -m pip install openpyxl`로 실제
  설치 확인(이미 3.1.5 설치돼 있었음).

### 검증 (구현 단계)
- `py_compile`로 3개 수정 파일 구문 확인.
- `_compute_blobs_and_filter()` 단위 테스트: 20×20 합성 class_map에 blob 3개(낮은
  신뢰도 1개, 작은 픽셀 1개, 정상 1개) 배치 → threshold 없이 3개 모두 탐지, 신뢰도
  0.5·픽셀 5 threshold 적용 시 정상 blob 1개만 남고 나머지는 배경(0)으로 전환됨을
  확인. 입력 `class_map` 배열이 mutate되지 않음(원본 유지)도 확인.
- 성능: `QApplication` 인스턴스 생성 후(QPixmap 생성에 필요) 2000×3000 합성 이미지 +
  500개 산개 blob(고의적 최악 케이스)로 `refilter()` 552ms, 30개 blob(현실적 케이스)도
  ~520ms — cv2 connectedComponents + bincount/ufunc.at 고정 비용이 클래스 수(3~4개)에
  비례하는 구조라 blob 개수와 무관. 요청서의 "이미지 크기에 따라 수백 ms 수준" 기준
  내에 있음.
- `inspect.getsource(engine.refilter)` AST에서 `torch` 참조 0건으로 forward pass
  없음을 코드 리뷰로 확인.
- `InferenceTab()` 위젯을 QApplication 하에서 직접 생성해 에러 없이 초기화되는지,
  `_on_threshold_changed()`/`_on_opacity_changed()`를 `_last_result=None` 상태로
  호출해도 예외 없이 no-op으로 처리되는지 확인.
- `export_blobs_to_excel()`로 3개 행(2개 이미지) 샘플 데이터를 xlsx로 저장한 뒤
  `openpyxl.load_workbook()`으로 재로드 — 헤더 14개 컬럼·볼드 서식·데이터 값(신뢰도
  0~1 → % 변환 등)이 모두 정확히 일치함을 확인.
- 실제 GUI 클릭(스핀박스 조작, Excel 버튼 클릭 후 다이얼로그 흐름, 폴더 모드 일괄
  추론 진행바)까지는 검증 서브에이전트가 이어서 확인해야 함 — **아직 완료로
  간주하지 않음**.

### 커밋
`b07c1dd` — `feat: 추론 결과 AI score/픽셀 크기 threshold 필터 + blob별 Excel 내보내기 추가`

### 관련
- 리더 사전 설계 지시서 준수: 다중 시트 분리, 커스텀 스타일링, YAML 설정 등 과한
  옵션은 추가하지 않음(ponytail 원칙).

---

## 2026-08-25 — 존(Zone) 분석 탭 라운드 1: 탭 스켈레톤 + 체크포인트 로드 + 추론

### 변경
- `app/tabs/zone_analysis_tab.py` 신설 — `ZoneAnalysisTab(QWidget)`. 이미지/체크포인트
  파일 직접 열기(`QFileDialog`, 프로젝트 시스템 미사용) + `load_checkpoint_meta()`로
  `model_source` 확인 → `preset:*`는 `load_model_from_ckpt()`로 자동 인스턴스화, 그 외는
  탭 안에 모델 코드 입력 박스를 노출해 `model_validator.validate()` +
  `model_loader.load_from_code()`로 Validate → Load 2단계(모델 탭과 동일 패턴). 스펙
  판단 3 지시대로 `model_loader.save_user_code()`는 호출하지 않음(디스크에 저장 안 함,
  세션 메모리에만 유지).
- `app/widgets/zone_canvas.py` 신설 — `ZoneCanvas(OverlayViewer)`. 라운드 1은 순수 뷰어
  (원 검출/편집 UI 없음) — `overlay_viewer.OverlayViewer`의 줌/팬 QPainter 패턴을 그대로
  상속 재사용. 라운드 2에서 원(circle) 오버레이·편집을 추가할 확장 지점으로 남겨둠.
- `app/core/inference_engine.py` — `run()`/`run_sliding_window()`/`refilter()` 3곳에
  `classes: list[ClassDef] | None = None` 선택 인자 추가(각 1~2줄). `None`이면 기존과
  동일하게 `load_classes()` 폴백. `inference_tab.py`(기존 4탭)는 이 인자를 넘기지 않으므로
  동작 변화 없음 — `grep`으로 `engine.run/run_sliding_window/refilter` 호출부가
  `inference_tab.py`와 신규 `zone_analysis_tab.py` 두 곳뿐임을 확인해 회귀 위험 배제.
- 타겟(녹) 클래스 즉석 구성(스펙 판단 4) — `classes=None`으로 1차 `engine.run()` 실행해
  `raw_class_map` 확보 → 배경(0) 제외 고유 클래스 id 집계 → 1개면 자동 선택 + 편집 가능
  `QLineEdit`(기본 이름 `class_1`), 2개 이상이면 `QComboBox` 드롭다운 → 선택/편집 변경 시
  `engine.refilter(classes=[...])`로 재컬러화. 색상은 `annotation_store.DEFAULT_PALETTE`를
  `class_id % len(DEFAULT_PALETTE)`로 인덱싱(`class_panel.py`의 기존 관례와 동일 방식).
- `app/main_window.py` — 5번째 탭으로 `ZoneAnalysisTab` 등록.
- `app/core/i18n.py` — `tab.zone_analysis` ko("존 분석")/en("Zone Analysis") 키 추가.

### 확인
- `py_compile`로 신규/수정 5개 파일 문법 오류 없음 확인.
- `grep`으로 `engine.run/run_sliding_window/refilter` 호출부가 `inference_tab.py`(인자
  미전달, 회귀 없음)와 `zone_analysis_tab.py`뿐임을 확인.
- 실제 `python main.py` GUI 구동(존 분석 탭 preset/커스텀 체크포인트 양쪽 골든패스)은
  아직 수행하지 않음 — 검증 서브에이전트가 이어서 확인해야 함, **아직 완료로 간주하지
  않음**.

### 커밋
- `13f2952` — `feat: 존 분석 탭 라운드 1 — 탭 스켈레톤+체크포인트 로드+추론`
- `2c7e031` — `docs: 존 분석 탭 스펙 2차 정정 반영 + 라운드 1 로드맵 갱신`
  (계획 에이전트가 이미 완료로 기록한 스펙 2차 정정 세션분을 함께 커밋 + `roadmap.md`
  R1 체크박스 완료 갱신)

### 관련
- 스펙: [docs/specs/zone-analysis-tab-2026-08-25.md](../specs/zone-analysis-tab-2026-08-25.md)
  판단 1/3/4, 데이터 흐름, 파일 구조 제안 절.
- 판단 2(원 검출/편집)는 이번 라운드 범위 밖 — `ZoneCanvas`는 원 그리기/편집 UI 없이
  오버레이 표시만 하는 순수 뷰어로 유지.

---

## 2026-08-25 — 어노테이션 삭제/내보내기/가져오기 성능 병목 수정

### 배경
사용자 리포트: "annotation 삭제할 때 속도가 느려. annotation 내보내기와 불러오기 할 때도
느리고 멈추는 듯한 느낌이 든다." 리더가 코드를 직접 조사해 근본 원인 3가지를 확정하고
구체적인 수정 지시를 내림.

### 원인 1 — `app/widgets/annotation_canvas.py::_push_undo()`
- 기존: `copy.deepcopy(self._annotations)`로 undo 스냅샷 생성.
- 변경: `_snapshot_annotations()` 신규 메서드 — `AnnotationItem`을 필드별로 직접
  재구성하며 `points`는 `list(a.points)`(튜플은 불변이라 얕은 복사로 충분), `mask`는
  `a.mask.copy()`(numpy 네이티브 복사)로 처리. `MemoryError` 폴백 로직은 그대로 유지.
- **회귀 확인**: `_apply_eraser`, `_resolve_overlap_and_merge`, `_flood_erase`,
  `_consolidate_class_region/_consolidate_class`, `_translate_selected` 등 `.mask`를
  in-place mutate하는 모든 지점을 grep으로 확인 — 전부 해당 스트로크/드래그 시작 시점의
  `_push_undo()`(mousePressEvent/mouseMoveEvent) 이후에만 실행되므로 스냅샷이 항상
  독립된 배열을 갖고 있어 안전함을 확인. `.points`를 in-place mutate(`points[i]=...`)하는
  코드는 없음(항상 리스트 재할당) — grep으로 확인, 추가 조치 불필요.
  cause 1 스코프 밖 발견 사항 없음(모든 mutate 지점이 push_undo 보호 하에 있었음).
- **벤치마크(사전 조사와 다른 실측 결과 — 반드시 리더에게 보고 필요)**: numpy 1.26+/2.x는
  `ndarray.__deepcopy__`를 C 레벨로 구현하고 있어 `copy.deepcopy`가 이미 memcpy 수준으로
  빠름. 실측(30개 브러시 마스크, 4000×6000): deepcopy 115ms vs 네이티브 스냅샷 99ms
  (~16% 개선). 30개×1000×1000: 5.9ms vs 5.1ms(~16%), 100개×1000×1000: 20.1ms vs
  19.1ms(~5%). 사전 가설("deepcopy가 pickle __reduce__ 경로를 타 numpy .copy()보다
  훨씬 느림")은 이 프로젝트의 numpy 버전(요구사항 `numpy>=1.26.0`)에서는 성립하지 않음 —
  그래도 변경 자체는 안전하고 소폭 빠르며 제네릭 dataclass deepcopy 오버헤드를 제거하므로
  그대로 반영함. 사용자가 체감한 "삭제 시 렉"의 실제 병목은 원인 3(전체 재스캔)이거나
  다른 경로(오버레이 rebuild 등)일 가능성이 높음 — 리더 판단 필요.
- 검증: `undo_selfcheck.py`(스크래치패드) — 브러시 마스크 5개로 삭제→undo 6회 반복,
  매번 `np.array_equal`로 픽셀 단위 완전 복원 확인 + 라이브 마스크 in-place mutate 후에도
  스냅샷이 영향받지 않음(별개 배열 객체) 확인. 전부 통과.

### 원인 2 — `export_dialog.py` / `import_dialog.py` 동기 실행
- `ExportWorker(QThread)` 신설(export_dialog.py) — `_export_json/_export_yolo/_export_coco`
  로직을 그대로(파일 I/O만) 워커로 이동, `self._progress.setValue()`/`self._lbl_status.setText()`
  호출을 `progress.emit(current, total, filename)`으로 교체. `finished(int count)`,
  `error(str message)` 시그널 추가. `ExportDialog._on_run()`은 pairs 빌드(기존 위치 유지)
  후 워커를 생성해 `.start()`만 호출(non-blocking), 진행바/상태라벨/완료 메시지박스는
  시그널 슬롯(`_on_worker_progress/_finished/_error`, 메인 스레드)에서 갱신. 실행 중
  `_btn_run`/`_btn_close` 비활성화.
- `ImportWorker(QThread)` 신설(import_dialog.py) — 이미지별 가져오기 루프를 동일 패턴으로
  이동. 클래스 병합(`_merge_classes()`)은 가벼운 1회성 작업이라 메인 스레드에서 미리
  실행한 뒤 결과(new_classes 개수)만 워커에 넘김(파일 I/O 루프 자체와는 무관, 스펙에
  명시된 "클래스 병합 + 이미지별 가져오기 루프를 워커로" 중 무거운 후자만 이동 —
  전자는 어차피 한 번의 JSON 읽기+쓰기라 블로킹 체감이 없음).
- 취소 기능은 스펙대로 추가하지 않음.
- **PyQt6 시그널 이름 주의사항 확인**: `QThread`의 내장 `finished` 시그널과 동일한 이름의
  커스텀 `pyqtSignal(int)`을 서브클래스에 선언해도(스펙에 명시된 이름 `finished(count)`)
  정상 동작함을 별도 스크립트로 검증(처음엔 이벤트 루프 미처리로 오작동처럼 보였으나
  `processEvents()`/`exec()`로 큐드 커넥션을 처리하면 정상 emit됨 — 오탐 확인).
- 검증: `export_import_selfcheck.py`(스크래치패드) — 임시 프로젝트 40장(라벨링 26장,
  polygon/brush_mask 혼합) 생성 → `ExportWorker`로 JSON 포맷 내보내기(실제 QThread
  `.start()` + `QEventLoop` 처리) → 결과 카운트/파일 수가 기존 동기 로직과 100% 일치
  확인 + 워커 실행 중 5ms 간격 `QTimer`가 7회 tick(메인 스레드가 블로킹되지 않음을 증명)
  → 내보낸 결과를 `ImportWorker`로 새 프로젝트에 가져오기 → imported=26, new_images=26
  일치 확인. YOLO/COCO 포맷은 로직을 그대로(변경 없이) 옮겼으므로 별도 자동 검증은
  생략 — 필요 시 검증 에이전트가 UI 골든패스로 추가 확인 권장.

### 원인 3 — `image_browser.py::_on_delete()`
- 확인 결과: `_on_delete()`가 삭제 후 정말 `reload()`(전체 재스캔, 이미지마다
  `get_label_status()` 디스크 I/O)를 호출하고 있었음 — 삭제 건수와 무관하게 전체
  이미지 수에 비례한 비용.
- 수정: 삭제된 경로만 `self._all_paths`/`self._status_cache`에서 제거한 뒤
  `self._apply_display()`(트리 위젯 갱신, 디스크 I/O 없음)만 호출하도록 변경.
  `image_deleted` 시그널 구독자(`labeling_tab.py::_on_image_deleted`)는 캔버스 상태만
  정리할 뿐 별도 reload를 트리거하지 않음을 grep으로 확인 — 부작용 없음.
- 검증: `browser_delete_selfcheck.py`(스크래치패드) — 20장 프로젝트에서 3장 선택 삭제 시
  `get_label_status` 호출 횟수 0회(패치로 카운팅), 남은 17장이 `_all_paths`/`_status_cache`/
  트리 위젯 모두에서 정확히 일치함을 확인. 통과.

### 파일
- `app/widgets/annotation_canvas.py`
- `app/widgets/export_dialog.py`
- `app/widgets/import_dialog.py`
- `app/widgets/image_browser.py`

### 커밋
- `46eb77b` — `perf: 어노테이션 삭제/내보내기/가져오기 성능 병목 수정`

### 확인 필요 (검증 서브에이전트에게)
- `python main.py` 실제 구동으로 라벨링 탭 골든패스(브러시 그리기→삭제→undo, 여러 장
  삭제) + 내보내기/가져오기 다이얼로그 실제 조작(진행바가 여러 단계로 갱신되는지,
  실행 중 메인 창이 여전히 반응하는지)까지 확인 필요 — 이번 구현 단계에서는 위젯을
  직접 인스턴스화한 스크립트 기반 자동 검증만 수행했고 `python main.py`로 GUI를
  띄워 수동 조작하지는 않았음. **아직 완료로 간주하지 않음**.
- 원인 1의 벤치마크가 사전 가설과 다르게 나온 점(개선폭 5~16%에 불과, 사용자가 체감한
  "삭제 시 렉"의 실제 원인은 다른 곳일 가능성)을 리더가 재검토할 필요가 있음.

---

## 2026-08-27 — GitHub #15 브러시 채우기 시 기존 라벨 경계까지 고려

### 배경
`docs/specs/voc-github-issues-round4-2026-08-27.md`의 "GitHub #15" 절 기획 완료 +
사용자 확정 파라미터 2건(벽 범위=같은 클래스만, 패딩 마진=브러시 반경×1) 반영.

### 변경
- `app/widgets/annotation_canvas.py::_fill_enclosed()` 단독 수정(호출부 `_finish_brush()`,
  `_resolve_overlap_and_merge()`/`_consolidate_class_region()`은 그대로 재사용, 변경 없음).
  - 후보 축소: 같은 `class_id` + `type == "brush_mask"`인 기존 어노테이션 중, 자신의
    bbox(`_mask_bbox`, 기존 헬퍼 재사용)가 "이번 스트로크 bbox를 브러시 반경×1만큼
    padding한 영역"과 겹치는 것만 벽 후보로 남김 — bbox-vs-bbox 비교만 하므로 후보
    개수가 0이면 즉시 기존 폴백(전체 이미지 flood-fill)으로 빠짐(회귀 없음).
  - 로컬 작업 캔버스: "스트로크 bbox ∪ 후보 bbox"를 padding한 로컬 사각형만 잘라
    `walls_local = brush | existing_same_class_or`로 flood-fill(신규 모듈 함수
    `_floodfill_interior()`로 추출 — 기존 알고리즘 그대로, 시드 탐색 실패 시 `None`
    반환). 로컬 사각형 네 모서리가 전부 벽이면 패딩을 2배로 늘려 최대 3회 재시도,
    그래도 실패하면 전체-이미지 방식으로 안전 폴백.
  - 커밋되는 마스크는 `filled_local & ~existing_local`(순증분만) — 기존 어노테이션
    픽셀은 절대 새 annotation_id로 흡수되지 않음(경계 역할만). 이후 병합은 기존
    `_consolidate_class_region()`이 커밋 시점에 자동 처리(수정 없음).
  - 다른 클래스 어노테이션은 벽 후보 필터링 단계에서 원천 제외 → 기존처럼 침범 후
    픽셀 독점성 단계에서 자동 양도되는 동작 그대로 유지.
- `app/widgets/annotation_canvas.py`에 모듈 헬퍼 `_floodfill_interior(walls)` 신규
  추가(`_mask_bbox` 바로 아래) — 기존 `_fill_enclosed()`가 하드코딩하던 "네 모서리
  시드 탐색 + floodFill" 로직을 추출해 전체-이미지 경로/로컬 경로 양쪽에서 재사용.

### 테스트
- `tests/test_fill_enclosed.py` 신규(기존 `tests/test_canvas_zoom_pan.py` 컨벤션 그대로:
  `AnnotationCanvas`를 직접 인스턴스화, `QApplication` 헤드리스 생성). 스펙 문서 "검증
  골든 패스" 1·2·3·4·6번을 코드 레벨로 커버:
  1. 기본 회귀(후보 0개 → 기존 폴백과 동일 결과, `np.array_equal`로 확인)
  2. 같은 클래스 인접 → 폐곡선 내부 채움 + 기존 어노테이션 픽셀 비흡수
  3. 기존 라벨이 스트로크 bbox보다 훨씬 큰 경우 → 먼 부분 픽셀 보존(원본 배열 불변+
     new_region과 겹치지 않음)
  4. 다른 클래스 인접 → 벽 후보에서 제외되어 기존 폴백 결과와 동일
  6. 로컬 사각형 네 모서리가 전부 벽(기존 라벨이 이미지 전체를 덮는 극단 케이스) →
     크래시 없이 전체-이미지 폴백으로 안전 처리
  - 실행: `py -3 tests/test_fill_enclosed.py` → `OK: GitHub #15 fill-enclosed tests passed`
  - 5번(수백 개 어노테이션 성능 벤치마크)은 골든패스 문서상 "대형 프로젝트 실측"
    성격이라 이번 단위 테스트 범위에 넣지 않음 — 검증 에이전트가 실측 필요.
  - 기존 `tests/test_canvas_zoom_pan.py`도 회귀 없음 재확인(통과).

### 커밋
- 아직 없음 — 사용자 지시("커밋은 하지 마라, 검증 통과 후 리더가 커밋")에 따라 보류.

### 확인 필요 (검증 서브에이전트에게)
- `python main.py`로 실제 GUI 골든패스 재현: 라벨링 탭에서 같은 클래스 이어 그리기 →
  폐곡선 채움 + 커밋 후 어노테이션 목록 개수 불변(하나로 합쳐짐) 확인(골든패스 2번).
- 골든패스 5번(대형 프로젝트 스트로크당 소요 시간이 전체 어노테이션 수가 아니라
  근처 후보 수에 비례하는지) 실측 벤치마크 — 이번 라운드에서 단위 테스트로 커버 못함.
- `docs/roadmap.md`의 #15 체크박스는 검증 전이므로 그대로 둠(상태만 "구현 완료,
  검증 대기"로 이 로그에 기록).

### 검증 피드백 반영
- 최초 구현은 후보마다 `_mask_bbox()`를 호출해 먼 마스크도 전체 스캔하는 성능 문제가
  확인됨(512×512, 먼 마스크 600개: 38.102ms). padded stroke query 슬라이스의
  `.any()`로 먼저 거르고 실제 근처 후보만 tight bbox를 계산하도록 수정.
- 채움 결과 기준으로 `_brush_bbox`를 갱신하되, 후속 4-connectivity 병합에서 맞닿은
  기존 마스크를 놓치지 않도록 `_mask_bbox(..., margin=1)`을 사용. margin=0 재검증에서
  어노테이션이 2개로 남는 회귀를 발견해 수정함.
- 최종 재검증: 자동·회귀 6개 통과, 실제 위젯 이벤트 골든패스에서 내부 채움 및
  어노테이션 1개 병합 통과. 먼 마스크 600개 중앙값 1.844ms로 최초 구현 대비 약
  20.7배 개선. 검증 에이전트 커밋 가능 판정.

## 2026-08-27 — GitHub #12 도구 타입 무관 동일 클래스 병합 (옵션 B)

**상태: 구현 완료 / 검증 서브에이전트 확인 대기 / 커밋 없음**

### 구현
- `app/widgets/annotation_canvas.py`
  - 일반 브러시·채우기 커밋 직전에 같은 클래스 폴리곤 후보를 검사하고, 새 마스크와
    실제 픽셀 겹침 또는 상하좌우 1픽셀 접촉이 확인된 폴리곤만 `brush_mask`로 변환.
  - 폴리곤 완료 시에도 같은 기준으로 기존 브러시/폴리곤과의 접촉을 판정해 양방향
    (brush→poly, poly→brush, poly→poly) 병합을 지원.
  - 후보는 polygon bbox와 작업 bbox 교차로 먼저 축소하고 로컬 bbox 배열에서만
    `fillPoly`·접촉 판정. 실제 접촉이 확인된 폴리곤에만 전체 이미지 마스크를 생성.
  - 대각선만 닿는 경우는 제외하고 4-neighbor만 병합. 다른 클래스는 후보에서 제외.
  - `class_id=None`인 기존 지우개 호출은 실제 겹침만 인정해 현행 동작을 보존.
  - `_resolve_overlap_and_merge(..., bbox=None)`로 확장해 폴리곤 완료 경로도 명시적
    로컬 bbox를 사용할 수 있게 했으며, #15의 최종 `margin=1` bbox 계약을 유지.
  - 기존 `_push_undo()` 시점 뒤에 변환·병합이 일어나므로 undo 1회로 병합 전의
    폴리곤/마스크 타입과 annotation_id가 함께 복원됨.

### 테스트
- `tests/test_annotation_type_merge.py` 신규: brush→poly(+undo), poly→brush,
  poly→poly, 대각선 제외, bbox만 겹치는 삼각형 제외, 다른 클래스 제외, 지우개 인접
  비변환을 실제 `AnnotationCanvas` 코드 경로로 검증.
- 실행 결과:
  - `pytest -q tests/test_annotation_type_merge.py tests/test_fill_enclosed.py tests/test_canvas_zoom_pan.py`
    → **11 passed in 0.16s**
  - `py_compile app/widgets/annotation_canvas.py tests/test_annotation_type_merge.py` → 통과

### 확인 필요 (검증 서브에이전트에게)
- 실제 GUI에서 세 방향 병합, 대각선 비병합, 다른 클래스 픽셀 독점성, undo 골든패스.
- 다수 폴리곤 프로젝트에서 스트로크당 후보 축소 효과와 접촉 확정 전 전체 크기 배열
  미생성 여부를 계측하는 성능 검증.

### 검증 피드백 반영
- 최초 독립 검증에서 선택된 기존 폴리곤이 병합으로 제거된 뒤 `_selected_ids`에 사라진
  ID가 남는 회귀 발견. `_resolve_overlap_and_merge()` 종료 시 live annotation ID와
  선택 집합의 교집합만 유지하고, 변경 시 `selection_changed`를 방출하도록 수정.
- 선택 상태 회귀 테스트를 추가해 총 12개 자동 테스트 통과. 실제 이벤트 병합 조합,
  undo, 다른 클래스, 지우개, #15 통합도 통과.
- 2048×2048 이미지 + 먼 같은 클래스 폴리곤 100개 후보 탐색 중앙값 0.702ms,
  p95 0.969ms. 후보 단계 전체 이미지 배열 할당 0회 확인.
- 최종 상태: 검증 에이전트 커밋 가능 판정.
## 2026-08-26 — 존(Zone) 분석 탭 라운드 2: 원(circle) 검출 파이프라인 + 수동 편집

### 배경
- 스펙: `docs/specs/zone-analysis-tab-2026-08-25.md` 판단 2(최종본) — Canny+findContours
  로 링 후보 컨투어를 뽑은 뒤 강건한(outlier-resistant) 원피팅으로 `(cx, cy, r)`을
  확정하는 파이프라인. 폴리곤/컨투어 저장은 폐기, 원(circle)이 정본.
- 리더 지시대로 2개 서브스텝(2a 헤드리스 스크립트 프로토타입 → 2b 위젯 구현) 순서로 진행.

### 2a — 헤드리스 파라미터 튜닝 (Qt 없음, 순수 OpenCV)
- `scripts/zone_circle_proto.py` 작성 — `projects/nok/images/{7~11}번.bmp`(junction 공유,
  읽기 전용) 5장을 `np.fromfile`+`cv2.imdecode`로 로드(Windows 비-ASCII 경로에서
  `cv2.imread`가 실패하는 문제 우회 — 앱 본체에서는 이 문제가 없음, `Image.open()` 이
  이미 유니코드 경로를 정상 처리하기 때문에 `zone_analysis_tab.py`는 PIL로 읽어 BGR로
  변환하는 방식을 씀).
- **1차 시도(파라미터 기본값)로는 원본 케이스 테두리·크림핑(가스켓) 링 등 바깥쪽 큰
  원이 전혀 검출되지 않는 문제 발견** — 디버그 스크립트(스크래치패드)로 원인 조사:
  `cv2.Canny` 출력에서 큰 원들의 에지가 글레어/그림자/미세 스크래치로 국소적으로
  끊겨 있어 `cv2.findContours`가 닫힌 루프가 아니라 여러 개의 열린 호(arc)로 쪼개
  잡음 → `circularity = 4π·area/perimeter²` 계산이 열린 호에 대해 크게 왜곡되어
  필터를 통과 못 함 (`cv2.contourArea`가 호를 직선으로 강제로 닫아 면적을 계산하기
  때문). 안쪽의 작은 원(원판 개구부 등)은 국소 왜곡이 적어 우연히 닫힌 루프로 잡혀
  검출되고 있었음.
- **해결**: Canny 직후, `findContours` 이전에 `cv2.morphologyEx(edges, MORPH_CLOSE,
  kernel, iterations=2)`를 추가해 국소 끊김을 이어붙임 — 커널 크기 9/15/21/25를
  실측 비교한 결과 15×15가 큰 원의 닫힘과 인접한 별개 링끼리의 과도한 병합 사이의
  균형점(21 이상부터 서로 다른 물리적 링이 하나로 뭉개지는 조짐 확인).
- 이 조치 후 5장 전부에서 4~5개의 동심원이 정상 검출됨(케이스 테두리, 크림핑/가스켓
  링, 원판 가장자리, 원판 개구부). 특히 8번/11번/9번 이미지에는 가스켓 링 부근에
  실제 황갈색 변색(녹 의심)이 육안으로 보이는데도, 피팅된 원이 해당 구간에서 실제
  원형 경계를 벗어나지 않음을 오버레이 이미지로 육안 확인 — **이번 2차 스펙 수정의
  핵심 확인 목표 충족**.
- 부수적으로 먼지/스크래치 등 잔 노이즈가 만드는 매우 작은 가짜 원이 1~2개씩 섞여
  나와 `min_area_frac`을 0.0008 → 0.003으로 상향(실측 최소 링도 면적비 4~5% 이상이라
  여유 있게 구분됨)해 제거.
- 9번 이미지는 원판 가장자리 링이 검출되지 않음(해당 구간 에지 손상이 더 심해 모폴로지
  CLOSE로도 못 이음) — v1은 자동 검출 실패 시 수동 추가로 보완하는 것을 전제로 하므로
  허용 범위로 판단, 추가 파라미터 완화는 하지 않음(YAGNI — 5장 중 1장의 1개 링만
  누락, 나머지는 전부 정상).
- **확정 기본 파라미터**(`app/core/circle_detector.py::DetectParams`): `canny_low=40,
  canny_high=120, circularity_min=0.55, circularity_max=1.35, min_area_frac=0.003,
  max_area_frac=0.98, min_contour_points=30, close_kernel_size=15, close_iterations=2,
  outlier_iterations=2, outlier_keep_frac=0.85, max_residual_ratio=0.12,
  merge_center_frac=0.02, merge_radius_frac=0.05`. 민감도 슬라이더(0~1)는
  `_params_for_sensitivity()`에서 `canny_low`(70→20)와 `circularity_min`(0.70→0.40)에만
  매핑 — 나머지는 v1에서 UI 노출하지 않음(스펙 "향후 확장 후보"와 일치).

### 2b — 위젯 구현
- `app/core/circle_detector.py` 신설 — `detect_circles(bgr_np, sensitivity, params=None)
  -> list[(cx,cy,r)]`, Kasa 대수적 최소자승 원피팅 + 잔차 상위 제외 재피팅(1~2회) +
  중복 후보 병합. `_MAX_DETECT_DIM=2048` 다운스케일 후 좌표 역산(`annotation_canvas.py`/
  `inference_engine.py`의 `_MAX_OVERLAY_DIM` 관례 재사용). `demo()` 자가 점검 포함 —
  합성 이미지에 링 둘레 일부만 반지름을 부풀린 "녹 침범" 모사 후 강건 피팅이 원래
  반지름을 복원하는지 assert로 확인(`python app/core/circle_detector.py`로 직접 실행 가능).
- `app/widgets/zone_canvas.py` 확장 — `ZoneCanvas(OverlayViewer)`에 원 렌더링(선택 시
  강조색) + 편집(중심 근처 드래그=이동, 테두리 근처 드래그=반지름 조절, 빈 곳
  드래그=신규 생성, Delete/우클릭 메뉴=삭제) 추가. 원 좌표는 항상 "원본 이미지 픽셀
  좌표"로 저장하고, 오버레이 픽스맵 스케일(`_MAX_OVERLAY_DIM`으로 다운스케일될 수
  있음)과 줌/팬을 모두 거쳐 화면에 투영하는 좌표 변환 헬퍼(`_orig_to_screen`/
  `_screen_to_orig`)를 추가 — 픽스맵 해상도와 원본 해상도가 다를 수 있다는 점을
  놓치지 않도록 명시적으로 분리.
- `app/tabs/zone_analysis_tab.py` — "자동 검출" 버튼 + 민감도 슬라이더(0~100%) +
  반지름 오름차순 원 목록 사이드 패널(`QSplitter`) 연결. 이미지 선택 시 `PIL.Image`로
  원본 크기를 읽어 `ZoneCanvas.set_image_size()`에 전달(체크포인트/추론과 무관하게
  이미지 선택 직후 바로 알 수 있는 값). 자동 검출은 PIL로 이미지를 열어 RGB→BGR
  변환 후 `detect_circles()` 호출(Windows 유니코드 경로 문제 없음). 목록↔캔버스 선택
  양방향 동기화(`circle_selected`/`circles_changed` 시그널, `blockSignals`로 순환 방지).

### 검증
- `python -m py_compile` 통과(`circle_detector.py`, `zone_canvas.py`,
  `zone_analysis_tab.py`, `scripts/zone_circle_proto.py`).
- `python app/core/circle_detector.py` 자가 점검(`demo()`) 통과.
- `QApplication` 하에 `ZoneAnalysisTab`/`ZoneCanvas` 직접 인스턴스화 + `set_circles`/
  `get_circles`/`circles_with_ids`/`select_circle`/`remove_selected` 왕복 스모크 테스트
  통과(스크래치패드 임시 스크립트, 저장소에는 없음).
- **`python main.py` 실제 GUI 구동으로 자동 검출 버튼/민감도 슬라이더 조작 + 원 드래그
  이동·반지름 조절·생성·삭제 왕복은 아직 하지 않았음 — 검증 서브에이전트 확인 필요.**
  특히 실제 이미지 로드 시 `set_image_size()`가 호출되는 시점(이미지 선택 직후)과
  오버레이 픽스맵이 설정되는 시점(추론 실행 후)이 분리되어 있어, 추론 실행 전에
  자동 검출을 누르면 캔버스에 표시할 배경 픽스맵이 없어 원이 그려지지 않는(그러나
  내부 데이터는 정상 보관되는) 상태가 될 수 있음 — 실사용 흐름상 문제 없는지
  실제 조작으로 확인 필요.

### 파일
- `app/core/circle_detector.py` (신규)
- `scripts/zone_circle_proto.py` (신규, 재현 가능한 튜닝 스크립트로 저장소에 유지)
- `app/widgets/zone_canvas.py`
- `app/tabs/zone_analysis_tab.py`

### 커밋
- `1815921` — `feat: 존 분석 원 검출 파이프라인(circle_detector) + 파라미터 튜닝 프로토타입`
- `b1f05bc` — `feat: 존 분석 캔버스에 원 자동 검출/수동 편집 UI 연결`

- 현재 이미지의 저장 대기 중인 캔버스 라벨도 일괄 삭제 확인에 포함하고, 승인 시 저장 타이머를 중지한 뒤 동기 저장을 선행해 라벨 재등장을 방지했다. 일괄 JSON 갱신 실패 시 저장된 라벨과 캔버스는 유지한다.
- 이름 정렬에서는 변경 대상 항목만 상태/아이콘/색상을 갱신하고, 상태 정렬에서만 선택 보존형 트리 재정렬을 수행하도록 제한했다.
- 기존 JSON이 손상됐거나 최상위 객체가 아니면 덮어쓰지 않고 예외를 전달해 일괄 처리의 부분 실패로 집계하도록 강화했다.

## 2026-08-27 — 오토라벨링 원본 해상도 슬라이딩 윈도우 추론

- 상태: 구현 완료 / 검증 대기 / 커밋 없음
- `AutoLabelWorker`의 체크포인트·모델 1회 로드는 유지하고, 이미지별 추론만 전체 resize에서 원본 픽셀 좌표 기반 패치 추론으로 변경했다.
- 학습 입력 크기를 패치 크기로 사용하며 64px 겹침 영역의 softmax 확률을 평균 병합한다. 패치는 최대 4개씩 배치 추론한다.
- 패치보다 작은 이미지는 우측·하단을 edge padding하고 결과를 원본 크기로 crop한다. 모델 출력 해상도가 패치와 다르면 logits를 패치 크기로 보간한다.
- `tests/test_auto_label_sliding.py`에 작은 이미지, 마지막 경계 패치, 겹침 병합·배치 추론, 출력 크기 보정 검증을 추가했다.
- 작은 패치에서 stride가 1px로 축소되지 않도록 겹침을 패치 축 길이의 최대 25%(상한
  64px)로 제한하고, 큰 이미지 한 장을 처리하는 중에도 패치 배치 사이에서 취소 요청을
  반영하도록 보완했다.

## 2026-08-27 — 학습 중 프로젝트 데이터 잠금

- 학습 큐가 활성화된 동안 창 닫기, 프로젝트 전환, 어노테이션 가져오기를 경고 팝업으로 차단했다.
- 라벨링의 이미지 추가/폴더 추가/삭제, 클래스 추가/삭제/색상 변경, 캔버스 편집/삭제/실행 취소/OK/오토라벨링/이전 라벨 복사 진입점에 공통 변경 가드를 연결했다.
- 이미지 탐색, 확대/축소, 패닝, 파일명 복사는 계속 허용한다.
- 학습 시작 직전에 캔버스의 지연 저장을 동기 반영하며, 이미지 폴더 가져오기가 진행 중이면 시작을 보류한다.

## 2026-08-27 — 학습 파이프라인 병목 완화 및 계측

- 상태: 구현 완료 / 검증 완료 / 커밋 없음
- 검증 예측과 정답 전체를 epoch 끝까지 보관하던 방식을 고정 크기 confusion matrix 누적으로 변경하고 기존 `compute_metrics()` 결과 호환성을 유지했다.
- validation DataLoader는 별도 worker를 만들지 않도록 `num_workers=0`, `persistent_workers=False`로 고정하고 CUDA에서는 pinned memory를 사용한다.
- 학습 이미지 캐시 총 512 MiB를 worker 수로 나누고 validation 캐시는 64 MiB로 제한해 다중 worker의 캐시 메모리 증폭을 줄였다.
- epoch 메트릭과 로그에 data/train/validation/metric/total 시간을 기록하며 체크포인트 저장 시간도 로그에 남긴다.
- 배치 loss의 GPU 동기화는 한 번만 수행하고, UI 신호는 최대 0.1초 간격과 epoch 마지막 배치에만 보내도록 제한했다.
- loss 차트의 train point는 최대 2,000개로 유지해 장시간 학습 시 재계산 및 redraw 비용 증가를 제한했다.
- `tests/test_training_performance.py`에 streaming metric의 기존 결과 동등성과 고정 메모리 누적 검증을 추가했다.

- 학습 시작 preflight에서 저장 타이머뿐 아니라 이미 시작된 백그라운드 annotation 저장
  스레드도 완료될 때까지 기다려, 잠금 직전의 지연 저장이 학습 데이터에 뒤늦게 섞이는
  경합을 차단했다.

## 2026-08-27 — 학습 설정 마우스 휠 변경 차단

- 상태: 구현 완료 / 검증 대기 / 커밋 없음
- `ConfigForm`의 모든 숫자 입력과 콤보박스에서 wheel event를 차단해 설정 폼을
  스크롤하다 학습 인자가 우발적으로 바뀌지 않도록 했다.
- 직접 입력, 화살표 버튼 및 프로그램 방식의 값 변경은 그대로 유지했다.

## 2026-08-27 — 학습 큐 중지 응답 개선

- 상태: 구현 완료 / 검증 대기 / 커밋 없음
- 중지 요청 시 현재 GPU batch까지만 안전하게 완료하고 validation·metric·checkpoint로
  진행하지 않은 채 현재 작업을 종료하도록 변경했다.
- validation 도중에도 batch 경계마다 중지 플래그를 확인하며, 중복 중지 요청을 막기 위해
  주 화면 중지 버튼을 즉시 비활성화한다.
- 독립 검증에서 발견된 큐 전환 UI 회귀를 보완해 다음 작업 시작 시 메인 중지 버튼을
  복구하고, 중지 처리 중에는 진행 창의 현재/전체 중지 버튼도 함께 비활성화한다.

### 확인 필요 (검증 서브에이전트에게)
- 위 "검증" 절의 `python main.py` 실제 GUI 골든패스(자동 검출 + 수동 편집 4종 —
  이동/반지름 조절/생성/삭제) 확인 필수 — 구현 단계에서는 미수행.
- 이미지 선택 직후 vs 추론 실행 후 `set_image_size`/픽스맵 설정 시점 분리로 인한
  UX 흐름(추론 전 자동 검출 클릭 시 동작) 실제 확인.

---

## 2026-08-26 — 존(Zone) 분석 탭 라운드 3: 존 리스트 + 퍼센티지 계산

작업 지시: 리더가 `docs/specs/zone-analysis-tab-2026-08-25.md` "판단 2"(원 정렬 규칙)·
"존 계산 로직"(원판 마스크 집합 차집합)·"UX 흐름 상세 > 존 선택 및 네이밍"·"라운드
분할 제안 3번"에 따라 라운드 3 구현을 위임. 워크트리: `D:\segmentation model-zone-analysis-tab`
(브랜치 `feature/zone-analysis-tab`, `main`과 공유 금지).

### 변경
- `app/core/zone_metrics.py` 신설(Qt 의존성 없음, 순수 numpy):
  - `Circle(id, cx, cy, r)` / `Zone(index, name, mask)` 데이터클래스 — `zone_canvas.py`의
    기존 `_CircleItem` 필드 이름을 그대로 따름(일관성).
  - `_disk_mask(cx, cy, r, img_shape)` — `(x-cx)^2+(y-cy)^2<=r^2` 벡터화 거리식(`np.ogrid`)
    으로 원판 마스크 생성. `cv2.circle`/`fillPoly` 모두 아닌, 이미 원 방정식이 있으므로
    numpy만으로 더 단순한 쪽을 선택(스펙이 명시한 두 옵션 중 하나, YAGNI 상 cv2 불필요).
  - `zones_from_circles(circles, img_shape) -> list[Zone]` — 반지름 오름차순 정렬 후
    `Zone_center=mask(C_0)`, `Zone_i=mask(C_{i+1}) AND NOT mask(C_i)`(i=0..N-2),
    `Zone_outside=전체 AND NOT mask(C_{N-1})`. 이름: `중심부`/`링 k`/`바깥쪽`. 원 0개면
    빈 리스트 반환(존 개념 자체가 성립하지 않는 경우를 단순 처리).
  - `zone_stats(zone_mask, target_class_mask) -> float` — 존 면적 대비 (존 AND 타겟)
    픽셀 비율(%). 존 면적 0이면 0.0 반환(0-division 가드).
  - `if __name__ == "__main__"` self-check: 5×5 합성 이미지에 원 1개(cx=2,cy=2,r=1)를
    올려 마스크에 속하는 5개 픽셀 좌표를 직접 손계산 후 `assert`(픽셀 카운트 수작업
    검산 — 스펙의 라운드 3 검증 기준과 정확히 일치하는 형태), 원 2개 중첩 케이스에서
    "존 면적 합 = 전체 픽셀 수, 존끼리 겹침 없음" 파티션 불변식 assert, 원 0개 케이스도
    포함.
- `app/widgets/zone_canvas.py` 확장:
  - `zone_clicked(int)` 시그널 추가 — 기존 `mouseReleaseEvent`가 "빈 곳 클릭 후 드래그
    없이 놓으면(반지름이 `_MIN_CREATE_R_PX` 미만) 생성 취소" 처리를 이미 하고 있던
    지점을 그대로 활용: 그 클릭을 "존 선택 클릭"으로 재해석해 클릭 지점이 속한 존
    인덱스를 계산해 emit한다. 새 위젯/모드 추가 없이 기존 생성 취소 경로 재사용(라더:
    이미 있는 이벤트 흐름 재활용이 새 클릭 모드 구현보다 단순).
  - `_zone_index_at(x, y) -> int` — 원 포함 개수(`contained`)만 세어 `n - contained`로
    존 인덱스 산출(존 마스크 배열 생성 없이 기하 조건만으로 zone_metrics와 동일한
    인덱싱 규칙 재현 — nested 전제도 core 모듈과 동일하게 그대로 둠).
  - `set_highlighted_zone(int | None)` + `_paint_zone_highlight()` — 존 하이라이트를
    `QPainterPath`의 짝수-홀수(OddEven) 채우기 규칙으로 그린다(외부 원 경로 + 내부 원
    경로를 한 path에 추가하면 고리 모양이 자동으로 나옴). numpy 마스크를 QImage로
    변환해 그리는 방식은 채택하지 않음 — 존 경계가 정확히 원 경계이므로 기존 원
    렌더링에 쓰던 `_orig_to_screen()` 좌표 변환을 그대로 재사용하는 쪽이 대용량
    이미지(5472×3648)에서도 비트맵 왕복 없이 더 가볍고 코드도 짧음.
  - 원 목록이 바뀌는 지점(`clear_circles`/`set_circles`/`remove_selected`)마다
    `_highlighted_zone`을 `None`으로 리셋해 존 개수가 바뀐 뒤 stale 인덱스를 참조하지
    않도록 함.
- `app/tabs/zone_analysis_tab.py`:
  - 존 리스트 사이드 패널(`QListWidget`) 추가 — 항상 전체 존의 이름+퍼센티지를 함께
    표시(스펙 "리스트는 항상 전체 존의 퍼센티지를 한번에 보여준다"). 리스트 클릭 →
    `_on_zone_row_selected` → `canvas.set_highlighted_zone()`. 캔버스 빈 곳 클릭 →
    `zone_clicked` 시그널 → `_on_canvas_zone_clicked`가 리스트의 `currentRow`만 동기화
    (양방향, `blockSignals`로 순환 방지 — 라운드 2 원 목록 동기화와 동일 패턴).
  - `_recompute_zones()` — 캔버스의 `circles_with_ids()`(반지름 오름차순, id 포함)를
    `zone_metrics.Circle`로 변환 → `zones_from_circles()` → 각 존과
    `raw_class_map == target_class_id`(판단 4의 즉석 타겟 마스크, 필터링 없는 원본
    argmax) AND → `zone_stats()`로 퍼센티지 산출해 리스트 재구성. 원이 없거나 추론
    결과/타겟 클래스가 아직 없으면 리스트를 비움.
  - `_recompute_zones()` 호출 지점: `circles_changed`(원 추가/이동/크기조절/삭제마다),
    `_on_target_changed()` 끝(타겟 클래스 전환/이름 변경 재필터 후), 클래스가 검출되지
    않은 경우(`_setup_target_classes`의 `not ids` 분기) — 모두 "타겟 마스크 또는 원
    구성이 바뀔 수 있는 지점"이라는 공통 조건으로 한 함수에 모아 회귀 위험을 줄임.
  - `self._target_class_id` 인스턴스 변수 신설 — 기존에는 `_on_target_changed()`
    지역변수로만 있던 현재 타겟 id를 저장해 `_recompute_zones()`에서 재사용(공유
    상태를 signal 콜백 지역변수에서 인스턴스 상태로 승격한 유일한 구조 변경).

### 검증(구현 단계 — self-check + 정적 실행 확인만, GUI 골든패스는 검증 서브에이전트 몫)
- `py -3 app/core/zone_metrics.py` self-check 통과("zone_metrics self-check OK").
- `py -3 -m py_compile` 통과(`zone_metrics.py`, `zone_canvas.py`, `zone_analysis_tab.py`).
- `QApplication` 하 스모크 스크립트(스크래치패드, 저장소에는 없음): `ZoneCanvas`에 원
  2개(동심, r=20/50) 등록 → `_zone_index_at()`(기하 hit-test)와 `zones_from_circles()`
  (마스크 기반)가 3개 지점(중심부/링1/바깥쪽 각 1곳)에서 서로 일치함을 확인, 존별
  `zone_stats()` 산출값 확인, `select_circle`/`remove_selected`/`set_highlighted_zone`
  왕복 확인 — 전부 통과.
- `ZoneAnalysisTab()` 단독 인스턴스화(존 리스트 패널 포함) 성공 확인.
- **`python main.py` 실제 GUI 구동으로 존 리스트 표시/클릭↔캔버스 하이라이트 동기화/
  원 편집 시 실시간 재계산 확인은 아직 하지 않았음 — 검증 서브에이전트 확인 필요.**

### 파일
- `app/core/zone_metrics.py` (신규)
- `app/widgets/zone_canvas.py`
- `app/tabs/zone_analysis_tab.py`
- `docs/roadmap.md` (R3 항목 갱신)

### 커밋
- `d0fcfd9` — `feat: 존 분석 존별 퍼센티지 계산 + 존 리스트 패널 추가 (라운드 3)`

### 확인 필요 (검증 서브에이전트에게)
- `python main.py` 실제 GUI 골든패스: 자동 검출/수동 원 편집 후 존 리스트에 올바른
  개수·이름(중심부/링 N/바깥쪽)·퍼센티지가 표시되는지, 원 추가/이동/반지름조절/삭제
  각각에 실시간 재계산되는지, 타겟 클래스 전환 시 재계산되는지, 캔버스 빈 곳 클릭과
  리스트 클릭 양방향 하이라이트 동기화가 실제로 맞물리는지.
- 스펙이 명시한 "원이 서로 교차하는 비정상 입력"(nested 전제 위반) 케이스는 v1에서
  방지 로직이 없다는 점 — 검증 시 버그로 취급하지 말 것(스펙에 이미 명시된 의도적
  범위 제외, 재확인만 필요).

---

## 2026-08-26 — 존 분석 탭 블랍 클릭 삭제 + 재계산 (라운드 4, 스펙 마지막 라운드)

작업 지시: 리더 → 구현 서브에이전트, 스펙 `docs/specs/zone-analysis-tab-2026-08-25.md`
"UX 흐름 상세 > 블랍 삭제"·"라운드 분할 제안 4번". 워크트리
`D:\segmentation model-zone-analysis-tab`(main과 분리, `feature/zone-analysis-tab` 브랜치).

### 변경
- `app/core/zone_metrics.py` — `compute_blob_labels(mask) -> (labels, stats)` 신설.
  `cv2.connectedComponentsWithStats(connectivity=8)`를 그대로 노출하는 얇은 헬퍼 —
  스펙 지시대로 `inference_engine._compute_blobs_and_filter()`의 confidence/size
  threshold 필터링 로직은 가져오지 않음(YAGNI, 이 탭은 "단일 이진 마스크+클릭 삭제
  전용"). self-check에 서로 떨어진 블랍 2개 합성 마스크 검산 추가.
- `app/widgets/zone_canvas.py`:
  - `blob_deleted(int)` 시그널, `_blob_delete_mode`/`_blob_labels`/`_blob_stats`/
    `_removed_blob_ids` 상태 추가.
  - `set_blob_delete_mode(enabled)` — 토글 활성화 시 좌클릭을 원 편집이 아니라
    블랍 클릭 삭제로 해석(같은 캔버스에서 두 조작 충돌 방지, 스펙 지시대로 토글
    버튼 하나만 추가 — 과한 툴바 시스템 없음).
  - `set_blob_data(labels, stats)` — 타겟 클래스가 바뀔 때마다 라벨맵 교체 +
    이전 삭제 이력 초기화(라벨 id는 마스크에 종속적이므로).
  - `_handle_blob_click()` — 기존 `_screen_to_orig()` 좌표 역변환(줌/팬 반영,
    원 편집에 쓰던 것과 동일 패턴, 스펙이 명시한 `overlay_viewer.py`의 `mc`→`mi`
    변환과 같은 계열) 후 라벨맵 조회 → 배경(0)/이미 삭제된 라벨이 아니면
    `_removed_blob_ids`에 추가 + `blob_deleted` emit.
  - `removed_blob_ids()`/`blob_labels()` getter 추가 — **`selected_id()`/
    `highlighted_zone()`과 동일한 getter 패턴**(사용자 지시로 BUG-018/019 재발
    방지를 사전 점검한 결과, 캔버스를 상태 단일 출처로 유지하는 이 패턴을 그대로
    재사용하는 것이 맞다고 판단).
  - 삭제된 블랍 시각 피드백은 `_paint_removed_blobs()`로 캔버스 자체
    `paintEvent`에 반투명 바운딩박스만 덧그림 — **의도적으로 `engine.refilter()`로
    오버레이 픽스맵을 재생성해 `set_pixmap()`을 다시 호출하는 경로를 쓰지
    않았다**. 이유: `OverlayViewer.set_pixmap()`은 내부적으로 `_fit_view()`를
    호출해 줌/팬을 강제로 리셋하는데, 블랍을 하나씩 클릭할 때마다 이게 발생하면
    "조작할 때마다 뷰가 리셋된다"는 BUG-018/019와 같은 부류의 회귀가 된다.
    ponytail 코멘트로 명시(정확한 블랍 형태 아닌 bounding box 근사, 필요해지면
    QImage 합성으로 승격).
  - `mousePressEvent`/`mouseMoveEvent`/`mouseReleaseEvent`/`keyPressEvent`/
    `contextMenuEvent`에 블랍 삭제 모드 가드 추가 — 좌클릭 외(중클릭 팬)는
    기존 `OverlayViewer` 동작(팬)을 그대로 유지하도록 `super()` 위임.
- `app/tabs/zone_analysis_tab.py`:
  - "블랍 삭제 모드" 체크 가능 토글 버튼 1개 추가(`circle_row`에 배치) —
    `toggled` 시그널을 `ZoneCanvas.set_blob_delete_mode`에 직결.
  - 타겟 클래스가 (재)선택될 때마다(`_on_target_changed`) `compute_blob_labels()`로
    라벨맵을 새로 계산해 `ZoneCanvas.set_blob_data()`에 전달, 토글 버튼 활성화.
    새 이미지 선택/클래스 미검출 시에는 라벨맵 초기화 + 토글 비활성화·해제.
  - `_current_target_mask()` 신설 — 타겟 클래스 마스크에서 `removed_blob_ids`에
    해당하는 라벨 위치를 `np.isin()`으로 배경 처리한 "표시 마스크"(스펙 문구
    그대로) 반환. 삭제 이력·라벨맵 조회는 전부 `ZoneCanvas` getter를 통해서만
    수행(탭이 별도로 상태를 들고 있지 않음 — 단일 출처 원칙 유지).
  - `_recompute_zones()`가 기존 `raw_class_map == target_class_id` 인라인 계산
    대신 `_current_target_mask()`를 사용하도록 1줄 교체 — **R3의 `zone_stats()`/
    `zones_from_circles()`는 그대로 재사용, 신규 계산 로직 추가 없음**(사용자
    지시 그대로).
  - `_on_blob_deleted()` — `blob_deleted` 시그널 수신 시 `_recompute_zones()`
    호출(R3의 `circles_changed` 트리거와 동일한 재계산 경로 재사용).

### BUG-018/019 재발 여부 사전 점검(사용자 명시 지시)
- 이번 라운드가 캔버스에 새 시그널(`blob_deleted`)을 추가하고 기존 재계산 함수
  (`_recompute_zones`)를 다시 타는 구조라 재점검 필수였음. 점검 결과:
  - `_recompute_zones()` 자체는 R3에서 이미 `highlighted_zone()` getter로 하이라이트를
    보존하는 패턴이 적용돼 있어 추가 수정 없이 블랍 삭제 트리거에도 그대로 안전.
  - 새로 추가한 삭제 이력(`removed_blob_ids`)도 같은 getter 패턴으로 캔버스에 유지 —
    탭이 별도 사본을 들고 있지 않아 "리스트 재구성 시 상태 유실" 부류의 버그가 애초에
    발생할 지점이 없음.
  - 오버레이 재도색을 피하고 캔버스 자체에 바운딩박스만 덧그리는 설계 선택 자체가
    "조작 시 상태(줌/팬) 리셋"이라는 근본원인을 원천 차단(위 "변경" 절 참고) — 이번
    라운드에서 새로 발견된 버그는 없음(사전 설계로 회피).

### 검증(구현 단계 — self-check + 정적 실행 확인만, GUI 골든패스는 검증 서브에이전트 몫)
- `zone_metrics.py` self-check 통과("zone_metrics self-check OK", 블랍 라벨 검산 포함).
- `py -3 -m py_compile` 통과(`zone_metrics.py`, `zone_canvas.py`, `zone_analysis_tab.py`).
- **`python main.py` 실제 GUI 구동으로 블랍 삭제 모드 토글/클릭 삭제/존 퍼센티지
  재계산/원 편집·존 하이라이트 회귀 없음 확인은 아직 하지 않았음 — 검증 서브에이전트
  확인 필요.**

### 파일
- `app/core/zone_metrics.py`
- `app/widgets/zone_canvas.py`
- `app/tabs/zone_analysis_tab.py`
- `docs/roadmap.md` (R4 항목 갱신 — 스펙 마지막 라운드, 구현 완료·독립검증 대기로 표기)

### 커밋
- `80405fd` — `feat: 존 분석 탭 블랍 클릭 삭제 + 존 퍼센티지 재계산 (라운드 4)`

### 확인 필요 (검증 서브에이전트에게)
- `python main.py` 실제 GUI 골든패스: 추론 실행 → 타겟 클래스 선택 → "블랍 삭제 모드"
  토글 활성화 → 캔버스에서 블랍(예: 인위적으로 여러 개 만든 합성 마스크) 클릭 시
  해당 블랍만 삭제되고 존 퍼센티지가 정확히 갱신되는지, 같은 블랍을 다시 클릭해도
  아무 일 없는지(idempotent), 토글 비활성화 시 원 편집(이동/반지름조절/생성/삭제)이
  정상 복귀하는지, 블랍 삭제 모드 중 중클릭 팬이 여전히 동작하는지.
- **R2/R3 회귀 여부 특히 주의**: 블랍 삭제 후 원 선택 상태(`selected_id`)나 존
  하이라이트(`highlighted_zone`)가 리셋되지 않는지, 줌/팬이 블랍 클릭 때마다
  리셋되지 않는지(구현 단계에서 설계로 회피했다고 주장한 부분이므로 실사용
  기준으로 반드시 재확인 필요).
- 삭제된 블랍의 시각 표시가 정확한 픽셀 형태가 아니라 바운딩박스 근사라는 점은
  의도된 v1 범위(YAGNI) — 버그로 취급하지 말 것.

---

## 2026-08-26 — R-A: 오프라인 원 검출 테스트 팝업

기획 산출물: [docs/specs/zone-analysis-tab-features-2026-08-26.md](../specs/zone-analysis-tab-features-2026-08-26.md)
"판단 A" 절. 3건 신규 요청 중 R-A(요청 1)만 구현 — R-B(threshold+root-cause 수정)/R-C
(폴더+일괄처리)는 미착수.

### 변경
- 신설 `app/widgets/circle_detect_preview_dialog.py::CircleDetectPreviewDialog(QDialog)`
  — 체크포인트 없이 이미지만으로 `circle_detector.detect_circles()`를 미리보고 민감도를
  튜닝하는 완전 독립 다이얼로그. `app.core.project`/체크포인트/모델 관련 import 전혀 없음.
  - 구조(스펙 승인된 목업 텍스트 설명 그대로): 제목+부제("체크포인트 없이 이미지만으로
    검출 알고리즘을 확인·튜닝합니다")+닫기(✕) → "이미지 열기…"+파일명 → 큰 미리보기
    (`ZoneCanvas` 재사용, 신규 캔버스 작성 없음) → 검출개수/소요시간 라벨 → 민감도
    슬라이더+"다시 검출" 버튼 → 하단 "닫기" 버튼.
  - 이미지 로드: `PIL.Image.open()` → RGB 전체 해상도 배열을 `detect_circles()` 입력용으로
    보관, 표시용은 별도로 `PIL.Image.thumbnail((2048,2048))`로 다운스케일 후
    `QImage(Format_RGB888)` → `QPixmap` 변환하는 ~10줄짜리 로컬 헬퍼(`_rgb_to_qpixmap`,
    `auto_label_preview_dialog._pil_to_qpixmap()`과 동일 패턴)만 작성 — 컬러 블렌딩이
    필요 없어 `inference_engine._colorize_and_blend()`는 애초에 재사용 대상이 아님(클래스맵
    없음). `canvas.set_pixmap(다운스케일 픽스맵)` + `canvas.set_image_size(원본 w, h)`.
  - **검출은 항상 전체 해상도 원본 배열로 수행**(표시용 다운스케일본이 아님) — 기존
    `zone_analysis_tab._on_auto_detect()`와 동일 패턴(전체 배열을 그대로
    `detect_circles()`에 넘기면 함수 내부가 `_MAX_DETECT_DIM=2048` 기준으로 알아서
    다운스케일 후 좌표를 원본 스케일로 역산해 반환) — 별도의 좌표 재스케일 계산을
    직접 하지 않아도 `set_image_size(원본 크기)`와 정확히 맞아떨어짐(스펙이 언급한
    "어긋나도 좌표는 원본 스케일로 정확히 역산되므로 시각적 일치일 뿐" 문제 자체가
    발생하지 않는 더 단순한 경로를 택함).
  - "다시 검출": `time.perf_counter()`로 감싸 `detect_circles(bgr, sensitivity=슬라이더값)`
    호출 → `canvas.set_circles(circles)` + `"검출 개수: N    소요시간: Xms"` 라벨 갱신.
    이미지 로드 직후 1회 자동 실행(로드하자마자 결과가 바로 보이도록).
  - 원 편집(드래그 이동/반지름 조절/추가/Delete·우클릭 삭제)은 `ZoneCanvas`가 이미
    지원하는 것을 그대로 사용 — 추가 구현 없음.
  - `DetectParams` 필드 단위 고급 파라미터 폼, 팝업→메인 탭 라운드트립은 스펙이 명시적으로
    이번 라운드 범위 밖으로 뺀 항목이라 구현하지 않음(YAGNI, 스펙 "향후 확장 후보" 절 참고).
  - 파일명은 처음 `circle_detect_test_dialog.py`로 만들었다가, 스펙 판단 A 절에 구체적
    파일명(`circle_detect_preview_dialog.py`)이 명시돼 있는 것을 확인해 그 이름으로 정정
    (클래스명도 `CircleDetectPreviewDialog`로 통일).
- 수정 `app/tabs/zone_analysis_tab.py` — 기존 `circle_row`(자동검출/민감도/블랍삭제모드가
  있는 행) 끝에 "오프라인 원 검출 테스트…" 버튼 추가, 클릭 시 `CircleDetectPreviewDialog`를
  모달(`exec()`)로 연다. 체크포인트 준비 여부와 무관하게 항상 활성화(별도 `setEnabled`
  조건 없음 — 기본이 활성 상태). 이 탭의 기존 상태(`_image_path`/`_ckpt_path`/
  `_last_result` 등)를 다이얼로그 생성자에 전혀 넘기지 않으므로 팝업에서 연 이미지가
  메인 탭 상태에 영향을 줄 여지가 구조적으로 없음.
  - **주의**: 스펙 문서의 "승인된 UI 레이아웃" 절은 상단 툴바 통합 + 좌·중·우 3분할
    (`QSplitter` 3-way 확장)까지 라운드 1 범위로 제안했지만, 이번 작업 지시는 "R-A만"으로
    명시적으로 좁혀졌다 — 레이아웃 뼈대 변경(3분할, 툴바 통합)은 이번에 하지 않았고
    기존 `circle_row`에 버튼만 추가했다. 3분할/툴바 통합은 R-B/R-C 착수 시 또는 별도
    지시가 있을 때 진행.

### 검증 (구현 단계, 실행 검증 아님)
- `py_compile`로 `circle_detect_preview_dialog.py`/`zone_analysis_tab.py` 문법 확인
  — Python 3.12(`py -3.12`, PyQt6 미설치 환경)와 `C:\Users\Feel\anaconda3\python.exe`
  (프로젝트 실제 실행 환경, PyQt6 설치됨) 양쪽 모두 통과.
- **지시에 따라 `python main.py` 실제 GUI 구동 검증은 수행하지 않음** — 검증
  에이전트 몫으로 남김.

### 관련 문서
- `docs/roadmap.md` "신규 기능 3건" 절 R-A 체크박스를 `[x]`로 갱신(구현 완료, 검증 대기).

### 확인 필요 (검증 서브에이전트에게)
- `python main.py` 실제 GUI 골든패스: 존 분석 탭 → (체크포인트 로드 없이) 툴바의
  "오프라인 원 검출 테스트…" 클릭 → 다이얼로그가 모달로 뜨는지 → "이미지 열기…"로
  임의 이미지 선택 → 미리보기에 원본이 표시되고 자동으로 1차 검출 결과(원 오버레이 +
  검출개수/소요시간)가 나오는지 → 민감도 슬라이더 조절 후 "다시 검출" 클릭 시 결과가
  갱신되는지 → 캔버스에서 원 수동 편집(드래그 이동/반지름 조절/추가/Delete 삭제)이
  정상 동작하는지 → "닫기"(하단 버튼과 우상단 ✕ 둘 다) 클릭 시 다이얼로그가 닫히는지.
- **완전 독립성 재확인**: 팝업에서 이미지를 열고 편집한 뒤 닫았을 때, 메인 탭의
  `_image_path`/`_ckpt_path`/캔버스 상태/원 목록/존 목록 등이 전혀 변하지 않는지
  (특히 메인 탭에서 이미 추론을 실행해 원/존이 표시된 상태에서 팝업을 열었다 닫는
  케이스로 확인 — 팝업이 메인 탭 캔버스를 공유 인스턴스가 아니라 별도로 생성하므로
  구조적으로는 안전하지만 실제 UI 조작으로 재확인 필요).
- BUG-018/019 패턴(캔버스 시그널 emit 시 사이드 패널 상태 부당 리셋) 재발 가능성은
  낮음(이 팝업엔 원/존 목록 같은 사이드 패널이 없어 그 패턴이 성립할 대상 자체가 없음)
  — 검증 시 이 판단이 실제로 맞는지만 가볍게 확인.
- 체크포인트가 이미 로드된 상태/추론이 이미 실행된 상태 등 메인 탭의 다양한 상태에서
  팝업을 열어도 매번 동일하게(빈 상태로) 시작하는지.

---

## 2026-08-26 — 존 분석 탭 R-B: threshold 무시 근본원인 수정 + AI신뢰도/픽셀크기 UI (`22c9e60`)

브랜치 `feature/zone-analysis-tab`, 워크트리 `D:\segmentation model-zone-analysis-tab`.
스펙: `docs/specs/zone-analysis-tab-features-2026-08-26.md` "판단 B". 지시대로 R-B
2가지(근본원인 버그 수정 + Threshold UI)만 구현, R-C(폴더 일괄처리)는 손대지 않음.

### 근본원인 확인 (구현 전 코드 추적)
- `app/core/inference_engine.py`의 `InferenceResult`는 `class_map`(threshold 적용
  후, `refilter()`/`run()`이 `_compute_blobs_and_filter()`로 매번 갱신)과
  `raw_class_map`(threshold 적용 전 원본 argmax, 재필터링용으로만 보존)을 별도
  필드로 갖고 있다.
- `zone_analysis_tab.py`의 `_on_target_changed()`(L388 부근, 타겟 클래스 선택마다
  블랍 라벨맵 재계산)와 `_current_target_mask()`(존 퍼센티지 계산용 마스크 getter)
  둘 다 `raw_class_map`을 마스크 기준으로 쓰고 있었다 — 스펙이 지목한 그대로.
- 지금까지 `_on_target_changed()`가 `refilter(..., min_confidence=0.0,
  min_pixel_size=0, ...)`를 하드코딩 호출해왔기 때문에 `class_map == raw_class_map`이
  항상 성립해 드러나지 않았을 뿐 — threshold UI를 붙이는 순간 "오버레이는 바뀌는데
  숫자는 그대로"인 버그가 됐을 것.

### 변경
- 수정 `app/tabs/zone_analysis_tab.py`(단일 커밋 `22c9e60`, 버그 수정과 UI 추가를
  분리하지 않음 — 두 변경이 같은 두 함수 안에서 맞물려 있어 분리 커밋이 diff만
  복잡해지고 실익이 없다고 판단):
  1. **root-cause 수정(2줄)**: `_on_target_changed()`의
     `target_mask = result.raw_class_map == cid` → `result.class_map == cid`,
     `_current_target_mask()`의 `mask = self._last_result.raw_class_map == ...`
     → `class_map`으로 교체.
  2. **Threshold UI 추가**: 모듈 상단에 `_DEFAULT_MIN_CONFIDENCE = 0.0`/
     `_DEFAULT_MIN_PIXEL_SIZE = 0` 상수 2개(설정 UI 없이 이 상수만으로 초기 고정값
     노출 — YAGNI, 스펙 지시대로). 기존 `circle_row`(자동검출/민감도/블랍삭제모드/
     오프라인테스트 버튼이 있던 행)에 AI 신뢰도 `QSlider`(0~100)+값 `QLabel`,
     픽셀 크기 `QSpinBox`(0~100000, `inference_tab.py`의 `_min_px_spin`과 동일
     range/suffix)를 승인된 순서(타겟클래스 → AI신뢰도 → 픽셀크기 → 자동검출 →
     블랍삭제모드 → 오프라인테스트)대로 자동검출 버튼 **앞**에 삽입.
  3. 두 컨트롤의 `valueChanged`를 새 슬롯 없이 기존 `_on_target_changed()`에 그대로
     연결 — `refilter(min_confidence=self._conf_slider.value()/100.0,
     min_pixel_size=self._min_px_spin.value(), ...)`로 하드코딩된 0.0/0 두 자리만
     교체(스펙이 지시한 그대로, refilter → class_map 갱신 → 블랍 재계산 →
     `_recompute_zones()` 경로가 타겟 클래스 전환 시 하던 일과 완전히 동일).

### 레이아웃 관련 의도적 축소 (범위 밖으로 남긴 것)
- 스펙의 "승인된 UI 레이아웃" 절은 상단 툴바 완전 통합(체크포인트/이미지 버튼까지
  한 줄로) + 좌·중·우 3-way `QSplitter`(좌측 `InferenceImageList` 패널)까지 포함하지만,
  이번 지시는 R-B(threshold 2건)로 명시적으로 좁혀졌고 R-A(직전 라운드)도 동일하게
  레이아웃 리팩터링 없이 최소 삽입만 했다(선례 확인, `docs/agents/implementation-log.md`
  R-A 항목 참고). 이번에도 기존 `circle_row`/`target_row` 행 구조를 유지한 채 새
  컨트롤 2개만 승인된 상대 순서로 삽입했다 — 이미지열기/체크포인트열기 버튼 통합,
  3-way 스플리터, 좌측 `InferenceImageList` 패널은 R-C(폴더 일괄처리, 스펙상 이미
  이 항목들을 담당하는 라운드) 착수 시 한 번에 잡는 것이 재작업이 적다(스펙도
  "레이아웃을 나중에 또 갈아엎는 재작업 방지"를 위해 라운드 1에서 뼈대를 잡으라고
  했으나, 실제로는 R-A/R-B 모두 최소 삽입으로 진행돼 R-C에서 뼈대 작업이 필요함 —
  다음 라운드 착수 에이전트에게 인계).

### 검증 (구현 단계, 실행 검증 아님)
- `py -3 -m py_compile app/tabs/zone_analysis_tab.py` 통과.
- 근본원인 수정 자체를 core 레벨에서 직접 검산하는 1회성 스크립트 작성·실행(스크래치패드,
  커밋 대상 아님) — 합성 `raw_class_map`(9px 고신뢰도 blob + 4px 저신뢰도 blob)에
  `inference_engine._compute_blobs_and_filter()`를 threshold 0%/60%로 각각 호출해
  `class_map`이 13px→9px로 실제로 달라짐을 확인하고, `zone_metrics.zone_stats()`로
  퍼센티지도 함께 달라짐을 assert. 대조군으로 `raw_class_map` 기준 퍼센티지는
  threshold와 무관하게 항상 13px 그대로임을 재확인해, 수정 전 코드가 정확히 이
  증상(오버레이만 바뀌고 숫자는 안 바뀜)이었을 것임을 교차 검증. 전부 통과.
- `py -3 -m app.core.zone_metrics` 기존 self-check도 재실행해 회귀 없음 확인(통과).
- **지시에 따라 `python main.py` 실제 GUI 구동 검증은 수행하지 않음** — 검증
  에이전트 몫으로 남김.

### 관련 문서
- `docs/roadmap.md` "신규 기능 3건" 절 R-B 체크박스를 `[x]`로 갱신(구현 완료, 검증 대기).

### 확인 필요 (검증 서브에이전트에게)
- `python main.py` 실제 GUI 골든패스: 존 분석 탭 → 체크포인트+이미지 로드 → 추론
  실행 → 타겟 클래스 선택 → 원 자동검출/편집 → **AI 신뢰도 슬라이더를 0%→50%→100%로
  움직이며 우측 존 리스트 퍼센티지가 실제로 바뀌는지**(고정된 채면 회귀) + 캔버스
  오버레이도 함께 바뀌는지 → **픽셀 크기 스핀박스**도 동일하게 확인.
- **BUG-018/019 재발 방지 재확인**: threshold 슬라이더/스핀박스를 조작하는 동안
  (a) 우측 원 목록의 현재 선택된 원이 유지되는지, (b) 존 리스트에서 하이라이트된
  존이 유지되는지(개수가 안 바뀌면 유지, threshold 변화로 블랍 구성이 달라져도 존
  개수 자체는 원 개수에만 의존하므로 대부분 유지될 것으로 예상) — `_recompute_zones()`의
  기존 `highlighted` getter+`blockSignals` 패턴을 그대로 타므로 유지될 것으로 예상되나
  실제 조작으로 재확인 필요.
- 블랍 삭제 모드에서 삭제한 블랍이 있는 상태에서 threshold를 바꾸면 삭제 이력이
  초기화되는지(스펙에서 "맞는 동작"으로 이미 판단한 부분 — `ZoneCanvas.set_blob_data`가
  호출될 때마다 초기화되므로 자동으로 그렇게 될 것, 회귀 아님을 확인만).
- R1~R4, R-A 골든패스 회귀 없음(체크포인트 로드+추론, 자동검출, 존 리스트, 블랍삭제,
  오프라인 팝업) — 이번 변경은 `circle_row`에 컨트롤 2개 삽입 + 마스크 소스 교체뿐이라
  회귀 범위가 좁지만 실제 조작으로 확인 권장.

---

## 2026-08-26 — 존 분석 탭 R-C: 좌·중·우 3분할 레이아웃 뼈대 + 좌측 이미지 목록 패널 조립 (3a)

세션 한도 초기화 후 재시작된 라운드 — 이전 지시(레이아웃 뼈대 3분할 + C-1/3a)를 처음부터
그대로 재수행. 워크트리 `D:\segmentation model-zone-analysis-tab`, 브랜치
`feature/zone-analysis-tab`. 스펙: [zone-analysis-tab-features-2026-08-26.md](../specs/zone-analysis-tab-features-2026-08-26.md)
"승인된 UI 레이아웃"/"판단 C > C-1"/"라운드 분할 제안" R1·3a 절.

### 변경
- `app/tabs/zone_analysis_tab.py`
  - 기존 `file_row`/`ckpt_row`/`run_row`/`target_row`/`circle_row` 5개 산발적 행을
    상단 툴바(`toolbar`) 한 줄로 통합: 체크포인트 상태+열기 → ▶ 추론 실행 → 타겟클래스
    → AI신뢰도 슬라이더+값 → 픽셀크기 스핀박스 → 민감도 슬라이더+값(자동검출의 파라미터라
    바로 옆 배치) → 자동 검출 → 블랍 삭제 모드 토글 → (stretch) → 오프라인 원 검출 테스트
    버튼. 이번 세션엔 Artifact 도구가 제공되지 않아 스펙 문서 "승인된 UI 레이아웃" 절
    서술을 그대로 따랐음(코디네이터 지시의 폴백 경로) — 툴바 목록에 명시되지 않았던
    "민감도" 슬라이더는 "자동 검출" 버튼의 필수 파라미터라 제거 시 기존 R2 기능이
    깨지므로 그대로 유지(회귀 방지 우선).
  - `_lbl_model_info`/`_lbl_target_info`는 툴바 아래 별도 줄로 유지(기존 `_lbl_model_info`
    패턴과 동일하게), 커스텀 모델 코드 박스(`_code_box`)는 툴바 바로 아래 조건부 표시
    위치로 이동(로직 변경 없음).
  - `QSplitter(canvas|side)` 2분할 → 좌(이미지 목록 패널)·중(`ZoneCanvas`)·우(원/존 목록)
    3-way로 확장. `setStretchFactor`로 중앙만 flex-grow, 좌/우는 `setMinimumWidth`/
    `setMaximumWidth`로 고정폭 범위 제한.
  - 좌측 패널: "이미지 열기…"(다중 선택, `QFileDialog.getOpenFileNames()`로 변경 —
    기존 단일 선택에서 확장) + "폴더 열기…"(신설, `getExistingDirectory()` →
    `InferenceImageList.load_folder()`) + 현재 경로 `QLabel`(위젯 밖에서 직접 관리) +
    `InferenceImageList` 인스턴스(`set_multi_select(True)` 호출로 다중선택 배선만 해둠,
    배치 버튼 자체는 3b 범위) — `count() > 1`일 때만 목록 표시.
  - `image_selected` 시그널 → `_on_list_image_selected()`(기존 `_on_select_image()`의
    본문을 그대로 재사용 — 캔버스 초기화, 자동검출/블랍삭제 버튼 비활성화, 자동 추론 실행
    없음).
- `app/widgets/inference_image_list.py` — 애디티브 API 2건 추가(기존 `inference_tab.py`
  호출부는 새 API를 호출하지 않아 회귀 없음, R1의 `classes` 옵션 인자 추가와 동일한 안전
  패턴):
  1. `set_item_status(path, status, badge=None)` / `clear_status()` — `image_browser.py`의
     상태아이콘 관례(SVG `status_dot`/`status_ring`)를 재사용해 3단계(`pending`/
     `processing`/`done`)로 확장(`status_ring`/`status_dot`/`status_done`), 완료 시
     배지 텍스트를 파일명 옆에 붙임. `_status: dict[Path, tuple[str, str|None]]`에
     저장해두고 `_apply_display()`(검색/정렬/재로드로 트리 재구성될 때마다) 끝에서
     재적용 — 상태가 재구성 후에도 유지됨.
  2. `set_multi_select(enabled)`(기본 SingleSelection 유지, 켜면 ExtendedSelection) /
     `selected_paths()`(다중 선택 시 선택된 경로, 없으면 `paths()`=전체 반환).
     **구현 중 발견한 설계 이슈(ponytail 주석으로 명시)**: Qt는 `_apply_display()`의
     `setCurrentItem()` 호출 시 currentItem을 selectionModel에도 자동 포함시켜, "선택
     1개"와 "아직 아무것도 안 골랐음"을 구별할 수 없다 — `selected_paths()`를
     "선택 개수 ≤ 1이면 전체 반환"으로 정의해 우회(별도 "explicit selection" 상태
     플래그 없이 해결, 배치 처리는 통상 여러 장을 고르는 용도라 실사용 영향 적음).
- `docs/roadmap.md` — R-C 항목을 레이아웃 뼈대+3a(완료, 검증 대기)와 3b/3c(대기)로 분리.

### 검증 (구현 단계, 실행 검증 아님)
- `py -3 -m py_compile app/tabs/zone_analysis_tab.py app/widgets/inference_image_list.py
  app/tabs/inference_tab.py` 전부 통과.
- 1회성 스크래치 스크립트(오프스크린 QApplication, 커밋 대상 아님)로 자체 점검:
  - `InferenceImageList`: `load_files()` 후 `count()==3`, 기본 `SingleSelection` 유지,
    `set_multi_select(True)` 후 `ExtendedSelection` 전환, 빈 선택 시 `selected_paths()
    == paths()`(전체), `set_item_status()`로 붙인 배지 텍스트가 아이템에 정확히
    반영되고 `clear_status()`로 원상복구, 정렬 변경(`_apply_display()` 재호출)에도
    상태가 유지됨 — 전부 assert 통과.
  - `ZoneAnalysisTab()` 인스턴스 생성 성공, 초기 상태 `_img_list.isHidden()==True`
    (count 0), `_on_list_image_selected()` 호출 시 `_image_path`가 정확히 갱신됨 — 통과.
  - `InferenceTab()` 인스턴스 생성 후 `_img_list`의 `SelectionMode`가 여전히
    `SingleSelection`임을 재확인(공유 위젯 애디티브 변경의 회귀 없음 정적 확인).
- **지시에 따라 `python main.py` 실제 GUI 구동/조작 검증은 수행하지 않음** — 검증
  에이전트 몫으로 남김. 리더가 이번 라운드를 "주요 기능 추가"(레이아웃 변경)로 판단해
  실제 UI 조작 골든패스 검증을 명시적으로 요청할 예정.

### 확인 필요 (검증 서브에이전트에게)
- `python main.py` 실제 GUI: 존 분석 탭 3-way 스플리터 렌더링(좌/중/우 리사이즈 정상,
  핸들 드래그로 폭 조절 가능), 상단 툴바 가로 스크롤/줄바꿈 없이 표시되는지(위젯이 많아
  좁은 창에서 잘릴 수 있음 — 창 크기별 확인 권장).
- 좌측 패널: "이미지 열기…"로 여러 장 선택 시 목록에 표시되고 첫 장이 자동으로 캔버스에
  로드되는지(추론은 자동 실행 안 됨 확인), "폴더 열기…"로 하위 폴더 포함 재귀 스캔되는지,
  목록이 2장 이상일 때만 보이고 1장/0장이면 숨겨지는지, 검색/정렬 정상 동작.
- 다른 이미지 클릭 시 캔버스가 초기화되고(원/블랍 데이터 클리어) 자동 검출/블랍삭제
  버튼이 비활성화되는지(추론 전 상태), 추론 실행 버튼을 눌러야 실제 추론이 도는지
  (BUG-018/019류 "의도치 않은 자동 재계산" 재발 없는지 핵심 확인 포인트).
- R1~R4, R-A, R-B 골든패스 회귀 없음(체크포인트 로드+추론, 타겟클래스, AI신뢰도/픽셀크기
  threshold, 자동검출+민감도, 원 수동편집, 존 리스트, 블랍삭제모드, 오프라인 팝업) —
  이번 변경은 컨테이너 레이아웃 재배치 위주라 로직 회귀 범위는 좁지만, 위젯 위치가 전부
  바뀌어 시그널 연결 누락 가능성이 있으므로 전체 골든패스 실제 조작 재확인 필요.
- `inference_tab.py` 골든패스(폴더 열기/검색/정렬/이전·다음 탐색) — 공유 위젯
  (`InferenceImageList`) 애디티브 변경이 실제로 무해한지 실행 확인.
- **완료 후에도 이 라운드는 "완료"로 보고하지 않음** — 검증 에이전트의 실제 GUI 확인이
  끝나야 R-C 3a가 완결된다.

### 관련 문서
- `docs/roadmap.md` "존(Zone) 분석 탭" 절 R-C 항목을 레이아웃 뼈대+3a(완료, 검증 대기)와
  3b/3c(대기)로 분리 갱신.

---

## 2026-08-26 — 존 분석 탭 R-C 3b: 폴더 일괄 처리 로직 + 결과 테이블

지시: `docs/specs/zone-analysis-tab-features-2026-08-26.md`의 "판단 C > C-2"와
"라운드 분할 제안 > 3b" 절 그대로. 워크트리 `D:\segmentation model-zone-analysis-tab`
(main과 공유하는 `D:\segmentation model`이 아님). 엑셀 내보내기(3c)는 범위 밖.

### 변경
- `app/tabs/zone_analysis_tab.py`:
  - 좌측 패널 하단에 `QCheckBox("1번째 이미지 원을 전체에 적용")`(기본 체크) +
    `QPushButton("▶ 선택 이미지 일괄 처리 (0장)")` 신설. 버튼은
    `_update_batch_button_state()`(목록 2장 이상 + `self._canvas.get_circles()` 1개
    이상)로 활성화 여부를, `_update_batch_button_label()`(`self._img_list
    .selected_paths()` 개수)로 라벨의 N을 갱신 — 각각 `circles_changed`/
    `display_changed`/`selection_changed` 시그널에 연결해 상태 변경마다 자동 갱신.
  - `_on_target_changed()`에 `self._target_classes = classes` 저장 추가 — 배치가 모든
    이미지에 고정으로 재사용하는 타겟 클래스 정의(스펙 그대로, 같은 체크포인트라
    클래스 id 의미가 이미지마다 바뀌지 않는다는 전제).
  - `_on_batch_process()` 신설 — `inference_tab._export_all_images_to_excel()`의
    `QProgressDialog(0, len(targets))` 루프 패턴을 그대로 복제:
    - 현재 캔버스에 표시 중인 이미지는 `self._last_result` 재사용(재추론 생략), 그 외는
      `engine.run(model, path, ckpt_path, classes=고정_classes, min_confidence=,
      min_pixel_size=, opacity=0.5)`.
    - 체크박스 체크(기본) = `self._canvas.get_circles()`(기준 원) 그대로 재사용, 해상도가
      기준 이미지와 다르면 `(w_i/w_ref, h_i/h_ref)` 비율로 좌표 스케일(반지름은 두 축
      평균 스케일) — 정교한 워핑 아닌 최소 안전장치(스펙 명시 YAGNI 선).
    - 체크 해제(개별 자동검출) = `detect_circles(bgr, sensitivity=슬라이더값)`(메인 탭
      "자동 검출"과 동일 호출, core 변경 없음).
    - `zones_from_circles()` + `zone_stats()` — 판단 B/R-B와 동일하게 **`class_map`**
      기준(`raw_class_map` 아님, R-B에서 고친 근본원인 버그 재발 방지 명시적으로 재확인).
    - 처리 중/완료마다 `self._img_list.set_item_status(path, "processing"/"done",
      badge=...)`(완료 배지 = 가장 바깥쪽 존 퍼센티지, `zones_from_circles`가 마지막에
      추가하는 존이므로 `pct_list[-1]`).
    - 블랍 삭제는 배치에 미반영(스펙 v1 명시 제외) — `_current_target_mask()`(제거된
      블랍 반영)가 아니라 `result.class_map == target_cid`를 직접 사용.
    - 결과는 `(image_name, zone_name, pct)` long format 리스트로 누적 후
      `ZoneBatchResultDialog`에 표시.
  - 새 폴더/파일 로드 시(`_on_select_image`/`_on_select_folder`) `self._img_list
    .clear_status()` 호출 추가 — 이전 배치 실행의 상태아이콘/배지 잔존 방지.
  - 배치 버튼 툴팁에 "1장만 선택해도 전체 처리됨" 안내 문구 추가(아래 "재확인" 절 참고).
- `app/widgets/inference_image_list.py`: 애디티브 시그널
  `selection_changed = pyqtSignal()` 추가, `_tree.itemSelectionChanged`에 연결. 기존
  `_apply_display()`는 트리 재구성을 `blockSignals(True)`로 감싸므로 폴더/파일 재로드 시
  이 시그널이 오발화하지 않음(사용자가 실제로 Ctrl/Shift 선택을 바꿀 때만 발생) —
  `inference_tab.py`는 이 시그널을 구독하지 않으므로 회귀 없음.
- 신설 `app/widgets/zone_batch_result_dialog.py::ZoneBatchResultDialog(QDialog)` —
  `QTableWidget(0, 3)`(이미지/존/타겟 비율(%)), long format, "닫기" 버튼만(엑셀 버튼은
  3c에서 추가 예정, 이번 라운드엔 자리도 만들지 않음 — YAGNI, 필요해지면 버튼 1개 추가로
  충분).

### 재확인 (BUG-018/019/020/021 패턴 재발 방지 + selected_paths() 한계 판단)
- 배치 루프는 `self._img_list.set_item_status()`만 호출하고 `self._canvas.set_circles()`/
  `set_pixmap()` 등 캔버스 API는 전혀 호출하지 않는다(스펙 "리스크" 절 지시 그대로) —
  원 선택/존 하이라이트 상태를 리셋시킬 경로 자체가 없음을 코드 리뷰로 확인.
  `set_item_status()`는 내부적으로 트리 아이템의 아이콘/텍스트만 갱신하고 `clear()`로
  트리를 재구성하지 않으므로(`_apply_item_status()` 참고) 선택 상태에도 영향 없음.
- **`selected_paths()`의 "선택 개수 ≤1이면 전체 반환" 판단**: 3a 검증에서 지적된
  "정확히 1장만 선택 → 그 1장만 처리"가 불가능한 한계를 검토함. 결론: **문제 삼지 않고
  안내 문구만 추가**(버튼 툴팁, `ca83829`). 근거 — 배치 처리의 존재 이유 자체가 "여러 장을
  한 번에"이고, 사용자가 정말 이미지 1장만 확인하고 싶다면 그 이미지를 목록에서 클릭해
  기존 단일 이미지 플로우(캔버스에 바로 표시, 우측 존 리스트에서 즉시 확인)를 쓰는 것이
  배치 다이얼로그를 여는 것보다 이미 더 빠르고 자연스러운 경로다 — 배치 버튼이 굳이
  "정확히 1장"을 지원해야 할 이유가 약함. 별도 선택 플래그(진짜 "1개 선택"과 "미선택"을
  구분하는 상태)를 추가하는 것은 이 시나리오의 실익 대비 상태 관리 코드만 늘리는
  과설계로 판단(YAGNI) — 3a 구현자의 원래 판단과 동일 결론 재확인.
- 새 이미지 선택 시 `_on_list_image_selected()`가 `self._canvas.clear_circles()`를
  호출해 `circles_changed`를 emit하므로 `_update_batch_button_state()`가 자동으로
  버튼을 비활성화한다(새 이미지는 원이 없으므로) — 별도 훅 추가 불필요, 기존 시그널
  체인으로 커버됨을 코드 리뷰로 확인.

### 검증 (구현 단계, 실행 검증 아님)
- `py -3 -m py_compile app/tabs/zone_analysis_tab.py app/widgets/inference_image_list.py
  app/widgets/zone_batch_result_dialog.py` 전부 통과(3.14 인터프리터로 구문만 확인,
  프로젝트 venv 미탐지 — import/실행 검증은 아님).
- **지시에 따라 `python main.py` 실제 GUI 구동/조작 검증은 수행하지 않음** — 검증
  에이전트 몫으로 남김.

### 확인 필요 (검증 서브에이전트에게)
- `python main.py` 실제 GUI: 합성 폴더(이미지 3~5장, 크기 동일 1케이스 + 크기 다른
  1케이스)로 체크박스 두 상태(기준 원 재사용 / 이미지별 자동검출) 각각 실행 → 결과
  테이블 값이 numpy 오라클과 일치하는지, 진행률 다이얼로그 취소 동작, 좌측 목록의
  상태아이콘/배지가 처리 진행에 맞춰 실시간 갱신되는지.
- 배치 처리 도중/이후에도 원 선택·존 하이라이트가 부당하게 리셋되지 않는지(코드 리뷰로는
  경로가 없음을 확인했으나 실제 GUI에서 재확인 필요).
- 특정 이미지를 좌측 목록에서 재클릭 → 기존 단일 이미지 플로우로 재계산한 값이 배치 결과와
  100% 일치하는지(캐시 없는 재계산 방식 검증, 결정론적 계산이라는 전제 확인).
- 버튼 활성화/라벨 갱신: 목록 2장 미만이거나 기준 이미지에 원이 없을 때 비활성화 유지,
  Ctrl/Shift 다중 선택 시 라벨의 (N장)이 정확히 갱신되는지, 1장만 클릭 선택 시 안내
  툴팁이 실제로 도움이 되는지(UX 판단).
- `inference_tab.py` 골든패스(폴더 열기/검색/정렬/이전·다음) — `InferenceImageList`에
  추가된 `selection_changed` 시그널이 무해한지(구독자 없음, 정적 확인은 끝냈으나 실행
  확인 권장).
- **완료 후에도 이 라운드는 "완료"로 보고하지 않음** — 검증 에이전트의 실제 GUI 확인이
  끝나야 R-C 3b가 완결된다.

### 관련 문서
- `docs/roadmap.md` "존(Zone) 분석 탭" 절 R-C 3b 항목을 완료(검증 대기)로 갱신, 3c는
  별도 대기 항목으로 분리.
- 커밋: `b391075`(기능), `ca83829`(툴팁 안내).

---

## 2026-08-26 — BUG-022 수정: 다중선택 모드 Ctrl/Shift 클릭 시 기준 이미지 원 소실

### 배경
- `feature/zone-analysis-tab` 브랜치 R-C 3b(일괄 처리) 검증 중 발견된 P1 버그.
  `InferenceImageList.set_multi_select(True)`(존 분석 탭 배치 대상 지정용) 상태에서
  Ctrl/Shift 클릭으로 2번째 이미지를 추가 선택하면, `QTreeWidget`이 해당 클릭에도
  `currentItem`을 바꿔 `currentItemChanged` → `image_selected` 시그널이 함께 발화됨.
  `ZoneAnalysisTab._on_list_image_selected()`가 이를 "새 기준 이미지로 전환"으로
  해석해 `canvas.clear_circles()`를 호출 — 방금 정의해둔 기준 이미지의 원이 전부
  사라지고 배치 버튼이 비활성화됨.

### 근본 원인
- `QTreeWidget`의 `ExtendedSelection`(다중선택) 모드에서는 "현재 항목이 바뀜"(Qt
  내부 포커스 이동)과 "사용자가 새 기준 이미지로 보고 싶어함"(단일 선택 클릭)이
  서로 다른 의도인데, 기존 `_on_current_item_changed()`는 이 둘을 구분하지 않고
  항상 `image_selected`를 emit했음.

### 변경
- `app/widgets/inference_image_list.py`
  - `__init__()`에 `self._multi_select = False` 플래그 추가.
  - `set_multi_select(enabled)`에서 이 플래그를 함께 갱신.
  - `_on_current_item_changed()`(= `currentItemChanged` 슬롯)에 가드 추가: 다중선택
    모드이면서 `self._tree.selectedItems()` 개수가 정확히 1이 아니면(0개 또는
    2개+) `image_selected`를 emit하지 않고 조기 반환.
  - `SingleSelection`(기본값, `inference_tab.py`가 계속 사용 중인 모드)은 선택
    개수가 항상 정확히 1이라 이 가드가 절대 트리거되지 않음 — 순수 애디티브 수정,
    회귀 없음.

### 검증(구현 단계, 정적+헤드리스 스크립트)
- `python -m py_compile`로 `inference_image_list.py`/`zone_analysis_tab.py`/
  `inference_tab.py` 3개 파일 문법 확인 완료.
- `inference_tab.py`가 `set_multi_select()`를 호출하지 않음을 grep으로 재확인
  (기본값 `SingleSelection` 그대로 유지 — 영향 없음).
- 스크래치 헤드리스 PyQt 스크립트로 `_on_current_item_changed()`를 실제
  `selectedItems()` 상태별로 직접 호출해 확인:
  - 다중선택 모드, 2개 선택 상태에서 호출 → `image_selected` 미발화.
  - 다중선택 모드, 0개 선택 상태에서 호출 → 미발화.
  - 다중선택 모드, 1개로 좁힌 상태에서 호출 → 정상 발화(기준 이미지 전환 허용).
  - `selected_paths()`는 이 가드와 무관하게 여전히 실제 다중선택 목록을 정확히
    반환.
  - 기본 `SingleSelection` 모드(= `inference_tab.py` 실사용 조건)에서는 항상
    정상 발화 — 회귀 없음 확인.
- **주의**: `QTest.mouseClick(..., Qt.KeyboardModifier.ControlModifier)`로 실제
  마우스 Ctrl/Shift 클릭 시퀀스를 재현한 것은 아니고, Qt가 내부적으로 만드는
  "다중선택 중 currentItemChanged 발화" 상태를 `setSelected()` + 슬롯 직접 호출로
  재현한 것. 실제 GUI 조작(`QTest.mouseClick` + 모디파이어)으로 재확인은 검증
  에이전트 몫.

### 미완료 / 검증 에이전트에게
- `python main.py` 실제 GUI에서 존 분석 탭 열고 이미지1 클릭(기준 지정, 원
  1개 이상 그리기) → 이미지2 Ctrl+클릭(배치 대상 추가) 후 캔버스 원 유지 +
  배치 버튼 활성화 유지 확인 필요.
- 다중선택 상태에서 다시 이미지 1개로 좁혔을 때(단일 클릭) 기준 이미지가 정상
  전환되는지(원 리셋 포함) 확인 필요.
- `inference_tab.py` 골든패스(폴더 열기/이전·다음/검색)에 회귀가 없는지 실행
  확인 권장.
- **이 라운드는 "완료"로 보고하지 않음** — 검증 에이전트의 실제 GUI 확인 후
  `QA.md` BUG-022를 Closed로 옮기는 것은 검증 에이전트 몫.

### 관련 문서
- `QA.md` BUG-022 상태를 "Open" → "수정함, 검증 필요"로 갱신(Closed로 옮기지
  않음 — 관례대로 검증 에이전트가 재현 안 됨을 확인한 뒤 이동).
- 커밋: `9b28987`(수정), `86f66ac`(QA.md 커밋 해시 기록).

---

## 2026-08-26 — BUG-022 2차 수정: currentItemChanged → itemSelectionChanged 로 다중선택 emit 경로 이관

### 배경 — 1차 수정(`9b28987`)이 왜 실패했는지
검증 에이전트가 `QTest.mouseClick`(실제 마우스 클릭 + Ctrl/Shift 모디파이어)으로
재검증한 결과 원 증상이 그대로 재현됨(`0b7d672`). 1차 수정은
`_on_current_item_changed()`(`currentItemChanged` 시그널) 안에
`len(selectedItems()) != 1` 가드를 추가했지만, `QAbstractItemView`는 마우스 클릭
처리 중 (1) `setCurrentIndex()` → `currentItemChanged` 동기 발화 → (2) 선택 커맨드
(Ctrl 토글/Shift 범위)를 `selectionModel`에 적용, 순서로 동작한다. 즉
`currentItemChanged` 핸들러가 실행되는 시점엔 방금 클릭한 항목이 아직
`selectedItems()`에 반영되지 않아 "이전" 선택 개수(주로 1)가 관측되고, 가드가
"정상 단일 선택"으로 오판해 그대로 `image_selected`를 emit해버린다. 검증
에이전트가 소스에 임시 print를 넣어 실제 순서를 확인:
`currentItemChanged`(오래된 개수, 잘못된 emit) → (Qt 내부 선택 커맨드 적용) →
`itemSelectionChanged`(정확한 개수, 뒤늦게 발화).

### 이번 수정 — 무엇을 다르게 했는지
`app/widgets/inference_image_list.py`:
- `_on_current_item_changed()`: 다중선택 모드(`self._multi_select == True`)일 때는
  **가드 없이 무조건 early return** — 이 경로가 다중선택 모드에서 emit을 아예
  담당하지 않도록 역할을 완전히 분리(1차 수정의 카운트 가드 잔재 제거).
  `SingleSelection`(기본값, `inference_tab.py`)은 `self._multi_select`가 항상
  `False`라 전혀 영향 없음 — 코드 자체를 건드리지 않음.
- 신규 슬롯 `_on_selection_changed_multi()` 추가, 생성자에서
  `self._tree.itemSelectionChanged.connect(self._on_selection_changed_multi)`로
  상시 연결(다중선택 여부는 슬롯 내부에서 체크). `itemSelectionChanged`는 선택
  커맨드가 `selectionModel`에 실제로 적용된 *후* 발화되므로 이 시점의
  `selectedItems()` 개수는 정확함(검증 에이전트가 실측 확인한 사실) — 정확히
  1개일 때만 `image_selected.emit(path)`, 0개/2개 이상은 emit 안 함.
- 두 경로(`currentItemChanged`/`itemSelectionChanged`)가 동시에 emit해 중복
  로드가 생기는 걸 막기 위해 다중선택 모드에서는 emit 책임을 `itemSelectionChanged`
  경로 하나로 완전히 통합(1차 수정처럼 두 경로가 겹치지 않음).

### 직접 검증 — 실제 QTest.mouseClick + 모디파이어 (지시대로 구현 단계에서 직접 확인)
`QT_QPA_PLATFORM=offscreen`, `C:\Users\Feel\anaconda3\python.exe`로 스크래치 스크립트
실행(`QTest.mouseClick(viewport, LeftButton, ControlModifier/ShiftModifier, pos)` —
메서드 직접 호출이나 `selectedItems()` 사전 세팅 없이 실제 뷰포트 좌표에 마우스
이벤트를 주입):
1. `InferenceImageList` + `set_multi_select(True)`, 이미지 4장 로드(첫 장 자동
   선택, 기존 동작).
2. 이미지2(index1) 실제 단일 클릭(모디파이어 없음) → 기준 전환 emit 확인
   (`img_02.png`).
3. 이미지3(index2) 실제 **Ctrl+클릭** → `selectedItems()`가 정확히 2개로 바뀌지만
   `image_selected`는 emit 안 됨(BUG-022 원 증상이 여기서 재현됐었음 — 이제
   재현 안 됨 확인).
4. 이미지4(index3) 실제 **Ctrl+클릭** → 3개로 확장, 여전히 emit 없음 확인.
5. 이미지1(index0) 실제 단일 클릭(모디파이어 없음) → 1개로 좁혀지며 emit 1회
   (`img_01.png`, 중복 없음) 확인.
6. 이미지1 재선택 후 이미지3 **Shift+클릭**(범위선택, 0/1/2 3개) → emit 없음 확인.
7. `SingleSelection`(기본값, `inference_tab.py` 방식) 별도 위젯으로 회귀 없음
   확인 — index1 실제 클릭 시 정상적으로 emit 1회(`img_02.png`).

7개 시나리오 모두 통과(`assert` 전부 통과, 스크립트 종료 코드 0). 스크립트는
세션 스크래치 디렉토리에 작성했고 저장소에는 포함하지 않음(1회성 검증 도구,
ponytail: 반복 회귀 테스트가 필요해지면 `tests/` 아래 pytest-qt 스위트로 승격).

`python -m py_compile app/widgets/inference_image_list.py` 통과.

### 미완료 / 검증 에이전트에게
- 이번엔 구현 단계에서 직접 `QTest.mouseClick` + 실제 모디파이어로 확인했지만,
  `python main.py` 실제 GUI(존 분석 탭)에서의 골든 패스 재확인은 여전히 검증
  에이전트 몫 — 이미지1 클릭(원 그리기) → 이미지2 Ctrl+클릭(배치 대상 추가) 시
  캔버스 원 유지 + 배치 버튼 활성화 유지되는지, `inference_tab.py` 골든패스
  회귀 없는지.
- **이 라운드도 "완료"로 보고하지 않음** — 검증 에이전트의 실제 GUI 확인 후
  `QA.md` BUG-022를 Closed로 옮기는 것은 검증 에이전트 몫.

### 관련 문서
- `QA.md` BUG-022 상태를 "Open — 1차 수정 재현 확인, 수정 실패"에서
  "수정함(2차), 검증 필요"로 갱신(Closed로 옮기지 않음).
- 커밋: `6695f77`(2차 수정)

---

## 2026-08-26 — 존 분석 탭 R-C 3c: 일괄 처리 결과 Excel 내보내기

브랜치 `feature/zone-analysis-tab`, 워크트리 `D:\segmentation model-zone-analysis-tab`.
스펙 [zone-analysis-tab-features-2026-08-26.md](../specs/zone-analysis-tab-features-2026-08-26.md)
"판단 C > C-3", "라운드 분할 제안 > 3c" — 스펙 전체의 마지막 라운드.

### 변경
- `app/core/zone_metrics.py` — `export_zone_percentages_to_excel(rows, out_path)` 추가.
  `inference_engine.py::export_blobs_to_excel()`과 동일한 openpyxl 패턴(헤더 볼드, 시트
  1개)을 그대로 복제, 스키마만 이미지파일명/존이름/타겟비율(%)로 변경. long format 유지
  (wide format으로 바꾸지 않음 — 개별 자동검출 모드에서 이미지마다 존 개수가 다를 수
  있어서, 스펙에 이미 명시된 이유). `Path` import 추가.
- `app/widgets/zone_batch_result_dialog.py` — 하단 버튼 행에 "Excel로 내보내기" 버튼 추가.
  `QFileDialog.getSaveFileName(..., "Excel (*.xlsx)")` → `export_zone_percentages_to_excel()`
  호출 → 완료/오류 `QMessageBox` — `inference_tab.py`의 `_export_current_to_excel()` 패턴
  그대로 이식. 생성자에서 받은 `rows`를 `self._rows`로 저장해 버튼 슬롯에서 재사용.

### 확인
- `python -m py_compile app/core/zone_metrics.py app/widgets/zone_batch_result_dialog.py`
  통과(두 파일 모두 문법 오류 없음). 로컬 셸의 기본 Python에는 `cv2`/`openpyxl`이 설치돼
  있지 않아(다른 인터프리터 경로 문제로 추정, `inference_engine.py`도 같은 방식으로 이
  두 패키지를 import하므로 코드 자체 문제 아님) `zone_metrics.py`의 `__main__` self-check는
  이번 세션에서 직접 실행하지 못함 — 실행 확인은 검증 에이전트가 프로젝트 실제 실행 환경
  에서 수행 필요.
- `python main.py` GUI 구동 검증은 하지 않음(지시에 따라 구현만 수행) — **검증 에이전트의
  실제 확인 필요**.

### 관련 문서
- `docs/roadmap.md` "존(Zone) 분석 탭" 절의 R-C 3c 항목을 미착수([ ])에서 구현 완료([x],
  검증 대기)로 갱신, 완료 시 신규 기능 3건 전체 종료임을 명시.
- 커밋: `143c518`

## 2026-08-27 — 존 분석 탭 라운드3 R3-1(단일 이미지 Excel)+R3-2(wide format 뷰) 구현

브랜치 `feature/zone-analysis-tab`, 워크트리 `D:\segmentation model-zone-analysis-tab`.
스펙: `docs/specs/zone-analysis-tab-features-round3-2026-08-27.md` 판단 3/4(R3-1/R3-2).
범위: R3-1(단일 이미지 Excel 내보내기), R3-2(일괄 처리 결과 wide format 뷰)만. R3-3(브러시
지우기)/R3-4(Undo)/R3-5(팝업 라운드트립)는 범위 밖(다음 라운드).

### 변경 사항 (기존 3개 파일만 애디티브 수정, 신규 파일 없음)

- `app/core/zone_metrics.py`
  - `_disk_mask()` → `disk_mask()` 공개 전환(언더스코어 제거), 내부 호출부
    `zones_from_circles()`도 새 이름으로 갱신. R3-3(브러시 지우기)이 이 공개 함수를
    가져다 쓸 예정이라 미리 준비(스펙 지시).
  - `pivot_wide_format(rows)` 신규 순수 함수 — long rows를
    `(이미지목록, 정렬된 존이름 열목록, {(이미지,존): 퍼센티지} dict)`로 피벗. 열 정렬은
    중심부→링 N(정규식으로 숫자 추출해 오름차순)→바깥쪽 고정, 없는 조합은 dict에 키가
    없음(호출부가 공란 렌더링). Qt 의존 없음(core 규칙 준수).
  - `export_zone_percentages_to_excel()`을 애디티브 확장 — 기존 `zones` 시트(long) 유지,
    `pivot_wide_format()` 기반 `zones_wide` 시트 신규 추가. 시그니처 불변이라 R3-1 단일
    내보내기와 기존 일괄 처리 내보내기 양쪽 다 코드 변경 없이 자동으로 시트 2개짜리 결과를
    얻는다.
  - `__main__` self-check에 `pivot_wide_format()` 검증 추가(이미지 3장, 존 개수 2/2/3개
    섞은 케이스 — 이미지 순서 유지, 열 정렬 순서, 없는 조합이 dict에 없는지 assert).
- `app/tabs/zone_analysis_tab.py`
  - `_compute_zone_percentages()` 헬퍼 추출 — 기존 `_recompute_zones()`의 존 계산 로직을
    순수 추출(동작 변화 없음), 신규 단일 이미지 내보내기와 공유.
  - 우측 존 리스트 패널 아래 "Excel로 내보내기" 버튼(`_btn_export_single`) 추가.
  - `_on_export_single()` 신규 — 현재 화면 존 목록을 `(이미지파일명, 존이름, 퍼센티지)`
    rows로 만들어 기존 `export_zone_percentages_to_excel()`에 그대로 전달(신규 core 함수
    불필요, 스펙 지시 그대로). `QFileDialog.getSaveFileName` + 완료/오류 메시지박스는
    `zone_batch_result_dialog.py`의 기존 패턴과 동일.
- `app/widgets/zone_batch_result_dialog.py`
  - `QTabWidget`으로 "목록별 (Long)"/"이미지별 (Wide)" 2탭 구성(`_build_long_tab`/
    `_build_wide_tab`으로 분리). Wide 탭은 `pivot_wide_format()` 결과로 `QTableWidget`을
    채우고, 상단에 "이미지마다 존 개수가 다르면 같은 열도 다른 위치를 가리킬 수 있다"는
    안내 라벨 추가(스펙의 "알려진 한계, 버그 아님" 문서화 지시).
  - Excel 내보내기 버튼/로직은 변경 없음(이미 `export_zone_percentages_to_excel()` 호출 —
    zone_metrics.py 확장 덕에 자동으로 wide 시트도 포함됨).

### BUG-018~022 패턴(캔버스 단일 출처 + getter 복원) 재확인
이번 변경은 UI 추가(버튼/탭)와 순수 데이터 변환(피벗)만 다뤄 캔버스 시그널 재구성 경로를
건드리지 않는다. `_recompute_zones()`의 기존 하이라이트 복원 로직은 그대로 유지(순수 추출만
수행), 신규 회귀 표면 없음.

### 확인
- `python -m py_compile app/core/zone_metrics.py app/widgets/zone_batch_result_dialog.py app/tabs/zone_analysis_tab.py app/widgets/zone_canvas.py app/widgets/circle_detect_preview_dialog.py`
  전부 통과.
- `python app/core/zone_metrics.py` 직접 실행 — self-check 전부 통과(`zone_metrics
  self-check OK`, `pivot_wide_format` 케이스 포함). 이번 세션엔 `C:\Users\Feel\AppData\Local\Python\bin\python.exe`
  인터프리터로 실행(기본 `python`이 Windows Store 스텁으로 연결돼 있어 우회).
- `git status --short`로 변경 파일이 스펙 "파일 구조 변경 요약"의 3개 파일(zone_metrics.py,
  zone_analysis_tab.py, zone_batch_result_dialog.py)과 정확히 일치함을 확인 — 신규 파일 없음.
- `python main.py` GUI 구동 검증은 하지 않음(지시에 따라 구현만 수행) — **검증 에이전트의
  실제 확인 필요**(실 GUI: 이미지+체크포인트→추론→원 정의→"Excel로 내보내기" 클릭→저장된
  xlsx의 zones/zones_wide 두 시트가 화면 존 리스트와 일치, 배치 처리 후 Long/Wide 탭 전환
  확인).

### 관련 문서
- `docs/roadmap.md` "신규 기능 5건(2026-08-27 요청, 라운드3)" 절의 R3-1/R3-2 체크박스를
  미착수([ ])에서 구현 완료([x], 검증 대기)로 갱신.
- 커밋: `6bd7226`

---

## 2026-08-27 — 존 분석 탭 R3-3(브러시 지우기 모드) 구현

브랜치 `feature/zone-analysis-tab`, 워크트리 `D:\segmentation model-zone-analysis-tab`.
스펙: [docs/specs/zone-analysis-tab-features-round3-2026-08-27.md](../specs/zone-analysis-tab-features-round3-2026-08-27.md)
"판단 2 — 브러시 지우기". R3-1/R3-2는 이미 구현+검증 통과 상태(전제 확인 완료).

### 변경
- `app/widgets/zone_canvas.py`
  - `annotation_canvas.py`의 브러시 스탬프 엔진(`_paint_circle`/`_paint_stroke`,
    bbox-crop 벡터화 원판 비교 + 반지름 40% 간격 선형보간)을 그대로 이식(신규
    엔진 재작성 없음 — 라더 2단계 재사용).
  - `self._blob_delete_mode: bool` 플래그를 `self._mode: str`("circle" |
    "blob_delete" | "brush_erase") 단일 필드로 통합. `set_blob_delete_mode()`는
    하위 호환 시그니처를 유지하는 얕은 래퍼로 리라이트.
  - 신규 공개 API: `set_brush_erase_mode()`, `brush_erase_mode()`,
    `set_erase_brush_size()`(1~200 clamp), `erase_brush_size()`, `erase_mask()`
    (`removed_blob_ids()`/`blob_labels()`와 동일한 "캔버스가 단일 출처" getter
    패턴).
  - 신규 상태: `_erase_strokes`(스트로크별 (cx,cy,r) 스탬프 좌표 목록 —
    마스크가 아니라 재생 가능한 경량 표현, 다음 라운드 R3-4 Undo가 그대로
    재사용하도록 미리 이 형태로 저장), `_erase_mask_np`(원본 해상도 bool,
    undo 대상 아닌 파생 캐시), `_replay_erase_strokes()`(스트로크 좌표로부터
    마스크 재생 — 이번 라운드엔 호출부 없음, R3-4를 위한 선행 준비).
  - `mousePressEvent`/`mouseMoveEvent`/`mouseReleaseEvent`/`keyPressEvent`/
    `contextMenuEvent`에 `brush_erase` 분기 추가, 좌클릭 외(중클릭 팬 등)는
    기존 `blob_delete` 분기와 동일하게 `super()`로 위임.
  - **성능 요구사항**: `erase_changed` 신규 시그널을 스트로크가 끝나는
    `mouseReleaseEvent`에서 1회만 emit — 드래그 중(`mouseMoveEvent`)에는
    지우기 마스크의 bbox 증분 갱신 + `self.update()`(화면 리페인트)만 수행하고
    무거운 존 재계산은 트리거하지 않음.
  - `paintEvent`에 `_paint_erase_preview()` 추가 — 지운 스트로크를 반투명 원으로
    벡터 렌더링(`_paint_removed_blobs()`의 bbox 근사와 동일한 원칙, 원본 해상도
    마스크를 QImage로 합성하지 않아 대형 이미지에서도 가벼움).
  - `set_blob_data()`가 브러시 지우기 상태(`_erase_strokes`/`_erase_mask_np`/
    진행 중 스트로크)도 함께 초기화 — 타겟 클래스가 바뀌면 이전 삭제 이력과
    동일하게 이전 지우기 이력도 무의미해지므로.
- `app/tabs/zone_analysis_tab.py`
  - 툴바 2번째 줄에 "브러시 지우기 모드"(체크 가능 버튼) + "지우개 크기"
    `QSpinBox`(1~200px) 추가.
  - `_on_blob_delete_toggled()`/`_on_brush_erase_toggled()` 신규 — `QButtonGroup`
    없이 버튼 2개가 서로를 끄는 2줄 상호배제로 3-way 모드 배타 구현(스펙 그대로).
  - `_current_target_mask()`에 `erase_mask()` 배경 처리 1줄 추가 — 존 퍼센티지
    즉시 재계산이 추가 배선 없이 자동 만족(`_recompute_zones()`가 이미 이 함수를
    호출).
  - 새 이미지 로드/추론 결과 없음/타겟 클래스 확정 시 등 기존 "블랍 삭제 모드"
    버튼 활성/비활성·체크해제 지점 3곳 모두에 "브러시 지우기 모드" 버튼도 동일하게
    처리(재확인 지시사항 — BUG-018~022류 상태 리셋 누락 재발 방지).

### 검증 (구현자 자체 확인 — 정식 GUI 검증은 검증 에이전트 몫)
- `py_compile app/widgets/zone_canvas.py app/tabs/zone_analysis_tab.py app/core/zone_metrics.py` 통과.
- `python -m app.core.zone_metrics` self-check 통과(회귀 없음).
- 신규 스모크 스크립트(QT_QPA_PLATFORM=offscreen, 실제 `QMouseEvent`를 `ZoneCanvas`에
  주입)로 다음을 실측 확인:
  - press+move 20회(보간 포함) 동안 `erase_changed`가 0회 emit.
  - release 시 정확히 1회만 emit, `_erase_strokes`에 스트로크 1개(스탬프 여러 개 포함) append.
  - 드래그 중에도 `erase_mask()`가 bbox 증분으로 실시간 갱신됨.
  - `set_blob_data()` 재호출 시 `erase_mask()`/`_erase_strokes` 모두 초기화.
  - `set_blob_delete_mode(True)` 호출 시 `brush_erase_mode()`가 자동으로 False로
    전환(단일 `_mode` 필드 공유에 의한 3-way 배타 확인).
- **미검증(다음 검증 에이전트 몫)**: 실제 `python main.py` GUI 구동, 대형 이미지에서
  브러시 드래그 체감 랙 여부, 중클릭 팬이 브러시 지우기 모드 중에도 정상 동작하는지,
  오프라인 팝업(`CircleDetectPreviewDialog`)에서 회귀가 없는지, R1~R4/R-A~R-C/R3-1/R3-2
  전체 골든패스 회귀.

### 관련 문서
- `docs/roadmap.md` "신규 기능 5건(2026-08-27 요청, 라운드3)" 절의 R3-3 체크박스를
  미착수([ ])에서 구현 완료([x], 검증 대기)로 갱신.
- 커밋: `c32139c`

---

## 2026-08-27 — 존 분석 탭 R3-4 (통합 Undo 스택) 구현

`docs/specs/zone-analysis-tab-features-round3-2026-08-27.md` R3-4(판단 1) 구현.
브랜치 `feature/zone-analysis-tab`, 워크트리 `D:\segmentation model-zone-analysis-tab`.

### 변경 파일
- `app/widgets/zone_canvas.py`
  - `self._undo_stack: list[dict]` 신설 — 원편집/블랍삭제/브러시지우기 구분 없는
    통합 스택(스펙 판단 1의 "카테고리별 분리보다 통합이 단순·정확" 결론 그대로 채택).
  - `_push_undo()` — 스냅샷 3필드(`circles` 튜플 리스트, `removed_blob_ids` set 사본,
    `erase_strokes` 리스트 사본)만 저장. **마스크 배열은 절대 저장하지 않음.** 호출
    위치: `set_circles()`(자동검출 반영), `remove_selected()`, `_handle_blob_click()`
    (조기 return 이후), `mousePressEvent`의 원편집 분기(생성/이동/반지름조절 공통
    진입점)와 브러시지우기 분기(스트로크 시작).
  - `undo()`/`can_undo()` 신설 — `undo()`는 팝한 스냅샷으로 `_circles`/
    `_removed_blob_ids`/`_erase_strokes`를 복원하고 `_replay_erase_strokes()`로
    지우기 마스크를 스트로크 좌표에서 재생성(마스크 자체는 스택에 없으므로 필수),
    `_selected_id = None` 리셋 후 기존 `circles_changed`를 재사용해 emit —
    `_refresh_circle_list()`/`_recompute_zones()`의 getter 기반 복원 경로를
    신규 배선 없이 그대로 태워 BUG-018/019류 재발을 방지(스펙 명시 설계).
  - `mouseReleaseEvent`의 "짧은 드래그는 생성 취소" 분기에 `if self._undo_stack:
    self._undo_stack.pop()` 추가 — 투기적으로 push해둔 no-op 엔트리 되무름(스펙
    "주의" 절).
  - `keyPressEvent` 최상단에 `QKeySequence.StandardKey.Undo` 체크 추가(모드 무관
    최우선 — 블랍삭제/브러시지우기 모드 중에도 Ctrl+Z 동작).
  - `set_blob_data()`에 `self._undo_stack = []` 추가 — 클래스 전환 시 스택 전체
    리셋(데이터 정합성 문제, 스펙 명시: 오래된 `removed_blob_ids`가 새 라벨맵과
    어긋나는 조용한 오류 방지).
- `app/tabs/zone_analysis_tab.py`
  - 툴바에 "실행 취소 (Ctrl+Z)" `QPushButton`(`_btn_undo`) 추가, 클릭 시
    `self._canvas.undo()`.
  - `_update_undo_button_state()` 신설 — `circles_changed`/`blob_deleted`/
    `erase_changed` 3개 시그널에 편승해 `_btn_undo.setEnabled(canvas.can_undo())`
    갱신(신규 시그널 미발명, 스펙 명시 방식). `set_blob_data()`가 호출되는 3개
    지점(새 이미지 선택, 타겟클래스 없음, 타겟클래스 (재)선택 성공)에도 명시적으로
    호출 추가 — 이 경로는 위 3개 시그널이 자동으로 발생하지 않아 누락하면 버튼
    상태가 스테일해짐.

### 검증 (구현자 자체 확인 — 정식 GUI 검증은 검증 에이전트 몫)
- `py_compile app/widgets/zone_canvas.py app/tabs/zone_analysis_tab.py` 통과.
- 스모크 스크립트(`QTest.mousePress/mouseMove/mouseRelease/keyClick`로 실제 마우스·
  키보드 이벤트 재현, 직접 메서드 호출로 대체하지 않음 — BUG-022 재발 방지)로
  다음을 실측 확인:
  - 원 생성(press+move+release) → `can_undo()==True` → Ctrl+Z → `get_circles()==[]`.
  - 짧은 드래그(생성 취소 경로) 후 `can_undo()==False`(no-op 엔트리 안 남음).
  - 블랍 클릭삭제(`set_blob_delete_mode(True)` 후 실제 클릭) → Ctrl+Z →
    `removed_blob_ids()`가 삭제 이전 상태로 복원.
  - 브러시 지우기 1스트로크(press+move×2+release) → `erase_mask()`에 True 픽셀
    존재 → Ctrl+Z → `erase_mask() is None`(스트로크 재생 결과 빈 마스크).
  - 원생성→블랍삭제→브러시지우기를 순서대로 실행 후 Ctrl+Z 3회 — 매 단계에서
    "방금 실행한 동작"만 되돌아가고 나머지 두 상태는 그대로인지(LIFO 순서) 확인.
  - `set_blob_data()` 호출 시 이전에 쌓인 undo 스택이 `can_undo()==False`로 리셋.
- **미검증(다음 검증 에이전트 몫)**: 실제 `python main.py` GUI 구동, 툴바 "실행
  취소" 버튼 클릭 동작 및 활성/비활성 갱신 실측, 오프라인 팝업
  (`CircleDetectPreviewDialog`)에서 Ctrl+Z 부가 혜택 확인, 대형 이미지에서 브러시
  스트로크 수십 개 undo 반복 시 체감 지연, R1~R4/R-A~R-C/R3-1~R3-3 전체 골든패스
  회귀.

### 관련 문서
- `docs/roadmap.md`의 R3-4 체크박스를 미착수([ ])에서 구현 완료([x], 검증 대기)로 갱신.
- 커밋: `0d74f4e`

## 2026-08-27 — 존 분석 탭 R3-5(오프라인 팝업→메인 탭 라운드트립) 구현

- 스펙: `docs/specs/zone-analysis-tab-features-round3-2026-08-27.md` 판단 5.
  **신규 기능 라운드3(R3-1~R3-5) 전체의 마지막 라운드.**
- 워크트리 `D:\segmentation model-zone-analysis-tab`, 브랜치
  `feature/zone-analysis-tab`.

### 변경 파일
- `app/widgets/circle_detect_preview_dialog.py`
  - 하단 버튼 행에 "메인 탭에 적용" `QPushButton`(`_btn_apply`) 추가, 클릭 시
    `self.accept()`("닫기"/`✕`는 기존대로 `self.close()`만 — dismiss는 부수효과
    없음, 스펙 명시 구분 유지).
  - 신규 getter 2개: `result_circles()`(내부적으로 `self._canvas.get_circles()`
    위임), `result_image_size()`(`self._orig_size` 반환). 다이얼로그는 여전히
    `app.core.project`/체크포인트/메인 탭 관련 import를 전혀 하지 않는다 —
    실제로 메인 탭 상태를 바꾸는 코드는 전부 호출부(`ZoneAnalysisTab`)에 둠(스펙
    지시 그대로: "이 기능만 예외적으로 메인 탭 상태를 갱신하는 경로").
- `app/tabs/zone_analysis_tab.py`
  - `_on_open_offline_test()`를 `auto_label_dialog.py` L395("if preview.exec():
    ...")와 동일한 패턴으로 리라이트 — `dialog.exec()`가 진실값이면
    `result_circles()`/`result_image_size()`를 읽어 `_apply_circles_from_popup()`
    호출. 신규 시그널·복잡한 상태공유 메커니즘 없음(라더: 이미 있는 패턴 재사용).
  - `_apply_circles_from_popup(circles, pop_w, pop_h)` 신설:
    - 메인 탭에 이미지가 없으면(`self._image_path is None or self._image_size ==
      (0, 0)`) `QMessageBox.warning()` 후 무동작(스펙 명시 제약).
    - 팝업 이미지와 메인 탭 이미지 해상도가 다르면 3b(배치 처리)의 비례 스케일
      로직을 방향만 반대로 재사용: `sx, sy = ref_w/pop_w, ref_h/pop_h`,
      `(cx*sx, cy*sy, r*(sx+sy)/2)`.
    - 메인 탭에 이미 원이 있으면(`self._canvas.get_circles()`) `QMessageBox.
      question()`으로 덮어쓰기 확인(`labeling_tab.py`의 파괴적 동작 전 확인
      패턴 재사용, `Yes`가 아니면 무동작).
    - `self._canvas.set_circles(circles)` 호출 — R3-4에서 이미 `set_circles()`가
      `_push_undo()`를 호출하도록 구현돼 있어 이 적용 동작도 별도 코드 없이
      자동으로 Ctrl+Z 가능(부가 이득, 신규 로직 없음).

### 검증 (구현자 자체 확인 — 정식 GUI 검증은 검증 에이전트 몫)
- `py_compile app/tabs/zone_analysis_tab.py app/widgets/circle_detect_preview_dialog.py`
  통과.
- 독립 QTest 스크립트(실제 `QTest.mouseClick`으로 "메인 탭에 적용" 버튼 클릭 재현,
  직접 메서드 호출로 대체하지 않음)로 다음을 실측 확인:
  - 팝업에서 `set_circles()`로 원을 채운 뒤 "메인 탭에 적용" 버튼을 실제
    클릭하면 `accept()`가 호출되고 `dialog.result() == QDialog.Accepted`,
    `result_circles()`/`result_image_size()`가 캔버스 상태를 정확히 반환.
  - 메인 탭에 이미지가 없을 때 `_apply_circles_from_popup()` 호출 →
    `QMessageBox.warning` 1회 호출, 캔버스 원 목록 불변.
  - 메인 탭 이미지와 팝업 이미지가 같은 해상도 → 원 좌표가 스케일 없이 그대로
    반영.
  - 해상도가 다를 때(예: 참조 800x400, 팝업 400x200 → 2배) 좌표/반지름이
    정확히 비례 스케일됨(오라클 대조).
  - 메인 탭에 기존 원이 있을 때 `QMessageBox.question`이 정확히 1회 호출되고,
    `No` 응답 시 캔버스 불변, `Yes` 응답 시 팝업 원으로 전체 교체.
  - 적용 직후 `can_undo() == True`, `undo()` 호출 시 적용 이전 원 목록으로
    정확히 복원(R3-4 undo 스택과의 통합 확인).
  - `_on_open_offline_test()` 전체 배선을 가짜 다이얼로그(`exec()->1`)로 재현해
    실제 적용 경로가 동작함을 확인, `exec()->0`(닫기/dismiss)이면 메인 탭 캔버스
    상태가 완전히 그대로임을 확인(R-A 완전 독립 회귀 없음 재확인).
- **미검증(다음 검증 에이전트 몫)**: 실제 `python main.py` GUI 구동, 팝업에서
  실제 이미지 열기+검출+수동 편집 후 "메인 탭에 적용" 버튼 클릭이 실제 마우스
  이벤트로 동작하는지, 3가지 시나리오((a) 같은 이미지 (b) 다른 이미지·같은
  해상도 (c) 다른 이미지·다른 해상도) 실 GUI 재현, R1~R4/R-A~R-C/R3-1~R3-4 전체
  골든패스 회귀.

### 관련 문서
- `docs/roadmap.md`의 R3-5 체크박스를 미착수([ ])에서 구현 완료([x], 검증
  대기)로 갱신 — **신규 기능 라운드3(R3-1~R3-5) 전체 구현 완료**를 명시.
- 커밋: `ff7dbf8`
---

## 2026-08-27 — 존 분석 탭 GitHub #14 R14-A + #13 R13-B 구현

- 워크트리/브랜치: `D:\segmentation model-zone-analysis-tab`, `feature/zone-analysis-tab`.
- R14-A: `zone_analysis_tab.py` 이미지 선택 경로가 추론 전에도 RGB 원본 미리보기를
  `ZoneCanvas.set_pixmap()`으로 표시하도록 변경. 원본 좌표계는 `_image_size`에 유지하고
  표시 픽스맵만 긴 변 2048px 이하로 축소해 대형 이미지 메모리 사용을 제한했다. 로드 실패
  시 이전 픽스맵을 `clear()`하며, 툴바 라벨을 "픽셀 threshold:"로 변경했다.
- R13-B: 팝업→메인 적용과 고정 원 배치에 중복돼 있던 비례스케일 공식을 순수 헬퍼
  `_scale_circles(circles, from_size, to_size)`로 통합했다. 동일 크기/잘못된 기준 크기는
  복사본을 반환해 기존 동작을 유지한다.
- 회귀 테스트 `tests/test_zone_github_13_14.py` 추가/보강: R13-A 실제 QTest 드래그,
  지름 변경+Undo, R14 대형 이미지 축소/손상 이미지 초기화, R13-B 연속 스케일 검증.
- 커밋: `6445b0e`(R14-A), `9b7169e`(R13-B).

---

## 2026-08-27 — zone 빌드에 main 반영 기준 명시

- `release.ini`에 마지막 반영 main 기준 `v1.8.0` / `fc9deecab27258adec8bc469a124cb8a0665a064`를 추가했다.
- 빌드 메타데이터 생성기가 기준 태그와 전체 커밋 SHA 형식을 필수 검증하도록 했다.
- Git 메타데이터가 있는 개발 환경에서는 기준 커밋 존재 여부, 현재 HEAD 조상 관계,
  기준 태그 커밋과 기준 커밋의 조상 관계를 추가 검증한다. 소스 ZIP은 형식만 검증한다.
- BUILD/CHANGELOG에 main 동기화 시 갱신 규칙과 zone-v1.0.0의 main 기준을 기록했다.
- 격리 테스트로 존재하지 않는 기준 커밋·태그와 비조상 기준의 실패, `.git` 없는 source ZIP의
  형식 검증 fallback, 저장소 한정 `safe.directory` Git 인자를 고정했다.

---

## 2026-08-27 — zone 빌드 버전·제품 식별 분리

- main의 공통 `release.ini`/메타데이터 생성 구조를 zone 브랜치에 반영.
- zone 최초 독립 버전을 `1.0.0`, 태그 접두사를 `zone-v`로 설정.
- 제품명 `Segmentation Model UI - Zone Analysis`, EXE/slug
  `SegmentationModelUIZone`, 별도 Inno Setup AppId
  `0997E818-6906-483C-BA3A-324FED0BFF97`로 분리.
- `docs/CHANGELOG.md`에 `[zone-v1.0.0]` 최초 이력을 추가하고 BUILD 문서에 main과
  동시 설치 가능한 독립 산출물 규칙을 명시.
- 생성기 성공, 저장소 내부 basetemp를 사용한 빌드 버전 테스트 20개 통과,
  `py_compile`/`diff --check` 통과.

---

## 2026-08-27 — main 다중선택 일괄 양품화 기능 zone 동기화

- sync 브랜치 `sync/main-into-zone-analysis-20260827-r3`에서 `origin/main`을 병합.
- 다중선택 양품화 코드·i18n·테스트·roadmap은 자동 병합됐고, zone 전용 release 설정과
  build 기준 검증기 및 append-only 로그는 zone 쪽을 보존.
- `main_base_commit`을 이번 동기화 대상 `09933fda4be250e3284cccd9742c76be32787fa5`로
  갱신. main 기준 표시는 `v1.8.0 + 19 commits (09933fd)`.
## 2026-08-28 — zone 오프라인 installer 1.2.1 런타임 완전 포함

- main의 단일 빌드 Python 및 전체 런타임 사전검사 변경을 zone에 동기화했다.
- 다른 Qt binding과 Anaconda 개발용 선택 의존성을 제외하고 matplotlib backend를 제한했다.
- frozen Windows에서 CUDA Torch를 PyQt6보다 먼저 초기화해 `c10.dll` WinError 1114를 방지했다.
## 2026-08-28 — GitHub #27 Python 3.12 빌드 탐색 zone 반영

- 일반 PowerShell/CMD에서 `py -3.12`로 시스템 Python을 찾고 WindowsApps 별칭을 제외하는
  main의 `build.bat` 수정을 zone에 동기화했다.

## 2026-08-28 — zone 빌드 전용 환경 자동 준비

- main의 `build\venv` 자동 생성과 cu128/requirements/PyInstaller 최초 설치 흐름을 동기화했다.
- zone 제품 설정을 유지하고 installer/EXE 버전을 1.2.3으로 갱신했다.

## 2026-08-28 — build.bat 전용 환경 자동 준비

- 새 Python 3.12에서 패키지 누락으로 중단되는 경로를 `build\venv` 자동 생성·설치로 변경했다.
- 기존 CUDA installer 구성을 유지하도록 cu128 PyTorch를 먼저 설치하고 나머지 requirements와
  PyInstaller를 같은 빌드 환경에 설치한다.
- installer/EXE 버전을 1.10.3으로 갱신했다.

## 2026-08-28 — 잘못된 기존 build venv 복구

- `build\venv`의 Python 버전과 실행 파일을 패키지 설치 전에 검사하고, 3.12가 아니거나 손상됐으면 삭제·재생성한다.
- 설치 후 검사에도 정확한 3.12 검증을 유지하고 버전을 1.10.4로 갱신했다.
- `tests/test_build_release.py` 24건과 Python 컴파일, `git diff --check`를 통과했다.

## 2026-08-28 — 잘못된 build venv 복구를 zone에 반영

- main `15c2282`의 손상·버전 불일치 venv 자동 재생성과 설치 후 Python 3.12 검증을 동기화했다.
- zone 제품 설정을 유지하고 installer/EXE 버전을 1.2.4로 갱신했다.

## 2026-08-28 — Zone VOC 편집 툴바 및 기본 patch 파이프라인

- Zone 분석의 블랍 삭제/브러시 지우기 텍스트 버튼을 기존 SVG를 재사용한 exclusive
  툴바로 교체하고 원 편집, 브러시 그리기/지우기, 연결 블랍 삭제, 팬, Undo를 제공했다.
- `ZoneCanvas` 수동 스트로크를 시간순으로 저장·적용해 add/erase 마지막 스트로크 우선과
  기존 원/블랍 삭제를 포함한 혼합 LIFO Undo를 구현했다.
- 추론과 Zone 분석의 기본값을 sliding window로 명시하고 학습 random crop 기본값과 함께
  `tests/test_zone_edit_toolbar.py`로 회귀 검증했다.
- 자체 테스트: 신규 테스트 2건 통과. 기존 `test_zone_github_13_14.py`는 환경의 QtTest DLL
  로드 실패로 수집 불가하여 독립 검증 단계에서 재확인이 필요하다.
- 상태: 구현 완료, 독립 검증 대기. 커밋 해시는 커밋 직후 후속 로그에서 기록한다.
- 구현 커밋: `eabd25e` (`feat: 존 VOC 편집 도구와 패치 기본값 통합`).

## 2026-08-28 — Python 3.12 CUDA installer 빌드 복구

- 새 빌드 venv의 `torch 2.11.0+cu128` Python 3.12 wheel에서 `c10.dll` WinError 1114를
  실빌드로 재현했다. 같은 PC의 Python 3.13 wheel과 GPU/VC 런타임은 정상임을 비교 확인했다.
- 공식 Windows cu128 호환 조합인 `torch 2.7.1`/`torchvision 0.22.1`을 고정하고,
  requirements와 CUDA 인덱스를 한 pip 명령에서 해석하도록 단순화했다.
- zone installer/EXE 버전을 1.3.1로 갱신했다.

## 2026-08-30 — 존 일괄 적용 발견성 개선 + 오프라인 원 검출 테스트 기능 삭제

기획 문서 `docs/specs/zone-remove-offline-test-and-batch-apply-2026-08-30.md`(파일별
정확한 삭제 라인 포함) 기준으로 2건 구현. 워크트리 `D:\segmentation model-zone-analysis-tab`
(`feature/zone-analysis-tab`)에서만 작업, main 미접촉.

### 요청1 — 존 일괄 적용 발견성 개선 (로직 변경 없음)
- `app/tabs/zone_analysis_tab.py` 좌측 패널의 `_chk_apply_all`+`_btn_batch`를
  `QGroupBox("존 일괄 적용")`(`self._batch_box`)으로 묶었다.
- 체크박스 라벨 "1번째 이미지 원을 전체에 적용" → "기준 이미지의 존(원)을 전체
  이미지에 일괄 적용"(사용자 원문 단어 반영).
- 버튼 아래 상시 노출 라벨 `self._lbl_batch_condition`("필요 조건: 추론 실행 · 원
  1개 이상 · 이미지 2장 이상") 추가 — 기존엔 툴팁에만 있던 활성화 조건을 화면에
  바로 노출.
- `_on_batch_process()`/`_update_batch_button_state()`/`_scale_circles()` 등 로직은
  전혀 손대지 않음(순수 레이아웃/텍스트).

### 요청2 — 오프라인 원 검출 테스트 기능 완전 삭제
- `app/widgets/circle_detect_preview_dialog.py` 파일 전체 삭제.
- `app/tabs/zone_analysis_tab.py`: import(L50), 버튼 생성 3줄(`_btn_offline_test`
  +tooltip+addWidget, `toolbar_row2.addStretch()`는 유지), `clicked.connect` 연결,
  슬롯 `_on_open_offline_test()`, 메서드 `_apply_circles_from_popup()`을 스펙 그대로
  삭제. 죽은 섹션 헤더 주석("# ── 슬롯 — 오프라인 원 검출 테스트 팝업 (R-A) ──")도
  같이 정리. 부수적으로 `_rgb_to_qpixmap()` 독스트링의 삭제된 모듈 참조 문구도
  정리(코드 동작과 무관, 문서 정확성).
- `_scale_circles()`(모듈 레벨 헬퍼)는 스펙 지시대로 보존 — `_on_batch_process()`의
  `apply_to_all` 분기와 `tests/test_zone_github_13_14.py`가 계속 사용.
- 죽은 코드 전수 확인: `grep -r "CircleDetectPreviewDialog\|circle_detect_preview_dialog\|_on_open_offline_test\|_apply_circles_from_popup\|_btn_offline_test" app/ tests/` → 소스 코드상 매치 0건(신규 테스트의
  의도된 참조만 남음, 캐시된 `.pyc`는 삭제 후 재확인 시 사라짐).

### 검증 (자체 실행, 최종 판정은 검증 에이전트 몫)
- `tests/test_zone_edit_toolbar.py`에 신규 테스트 2건 추가:
  `test_offline_circle_detect_test_feature_fully_removed`(버튼/슬롯/모듈 부재 확인),
  `test_batch_apply_groupbox_present_and_still_gated`(그룹박스 텍스트 + 기존 활성화
  조건 로직 회귀 없음 확인).
- `build/venv/Scripts/python.exe -m pytest tests/test_zone_github_13_14.py
  tests/test_zone_edit_toolbar.py -v` → 14 passed (기존 DLL 충돌 이슈 없음, venv
  인터프리터 사용).
- `QT_QPA_PLATFORM=offscreen python main.py` 부팅 스모크 — 임포트/속성 에러 없이
  정상 기동 로그 확인(GPU 인식까지 정상 출력, timeout으로 강제 종료).
- 직접 인스턴스화해 그룹박스 제목/체크박스 라벨/조건 라벨 한글 텍스트, 버튼 초기
  비활성 상태 육안 확인(UTF-8 강제 출력으로 콘솔 cp949 깨짐과 무관함을 확인).

### 상태
구현 완료, **커밋하지 않음**(사용자 지시 — 검증 통과 후 리더가 커밋). 독립 검증
에이전트의 확인 필요(GUI 실기동 골든패스 3번: 2장 이상 이미지 로드 → 원 정의 →
일괄 처리 클릭 → `ZoneBatchResultDialog` 결과 확인은 자동 테스트로 대체하지 못한
수동 확인 항목으로 남아있음).

## 2026-08-31 — 이미지 리스트 순번 표시 (main 커밋 0d20217 이식)

main에서 설계·구현·검증 완료된 "라벨링/추론 탭 이미지 리스트 'N. ' 순번 접두" 기능을
zone 에디션(`app/widgets/image_browser.py`, `app/widgets/inference_image_list.py`)에
이식. zone 코드가 main과 구조가 갈라져 있어(zone은 폴더 그룹핑이 아예 없는 대신
상태 배지 표시 `set_item_status()`/`clear_status()`가 추가로 존재) main의 diff를
기계적으로 적용하지 않고 설계만 참고해 재구현.

### `image_browser.py`
main과 동일한 설계 그대로 적용 — `_path_to_number: dict[Path, int]` 캐시,
`_numbered_label()` 헬퍼, `_apply_display()`에서 `filtered` 인덱스로 재계산,
`refresh_item()`/`refresh_items()`/`_make_tree_item()` 3곳에서 헬퍼 사용으로 교체.
단건 갱신 경로(`refresh_item`)는 전체 재계산 없이 기존 번호 보존.

### `inference_image_list.py`
main과 달리 이 위젯은 `set_item_status()`(존 분석 탭 일괄 처리 진행 표시 등에서
호출)와 `clear_status()`가 `item.setText(0, path.name)` 형태로 텍스트를 임의
시점에 직접 덮어쓰므로, main처럼 `QTreeWidgetItemIterator`로 텍스트에 번호를
한 번만 접두하는 방식은 상태 갱신 시 번호가 사라지는 회귀를 만든다. 이를 막기
위해 main 설계를 확장:
- `_path_to_number: dict[Path, int]` 캐시 + `_numbered_text(path, base)` 헬퍼(번호를
  텍스트에서 파싱하지 않고 항상 캐시에서 조회) 추가.
- `_number_items()`(main과 동일하게 `QTreeWidgetItemIterator`로 화면 순서 전체
  통번호 부여, 폴더 헤더는 UserRole에 Path 없어 자동 skip)는 번호를 캐시에 저장하고
  캐시 기반으로 텍스트를 설정.
- `_apply_item_status()`/`clear_status()`도 `_numbered_text()`를 거치도록 수정 —
  이후 `set_item_status()` 호출(배치 처리 중 상태 배지 갱신)이 언제 일어나도
  번호가 유지됨.
- `_apply_display()`에서 트리 재구성 직후·상태 복원 루프 이전에 `_number_items()`
  1회 호출.

### 세 번째 이미지 목록 확인
`app/tabs/zone_analysis_tab.py`의 `self._img_list`는 별도 구현이 아니라
`InferenceImageList`를 그대로 재사용하는 인스턴스라 이번 수정으로 자동으로
번호가 적용됨 — 추가 작업 불필요(리더 보고 사항, 별도 코드 변경 없음).

### 검증 (자체 실행)
- 신규 `tests/test_image_list_numbering.py`(5 테스트): `ImageBrowser` 기본 정렬/
  필터 재번호, `refresh_item()` 번호 보존, `InferenceImageList` 폴더 그룹핑 전체
  통번호, `set_item_status()` 이후 번호 유지 확인.
- `build/venv/Scripts/python.exe -m pytest tests/test_image_list_numbering.py -q
  --basetemp=...` → 5 passed.
- `build/venv/Scripts/python.exe -m pytest tests/ -q --basetemp=...` → 111 passed,
  기존 스위트 회귀 없음.

### 상태
구현 완료, **커밋하지 않음**(사용자 지시 — 검증 통과 후 리더가 커밋). 독립 검증
에이전트 확인 필요 — 특히 GUI 실기동으로 검색 디바운스/정렬 전환/폴더 그룹핑/
존 분석 탭 배치 처리 상태 배지 갱신 시 번호가 실제로 유지되는지 육안 확인 권장
(자동 테스트는 위젯 API 레벨 확인까지만 커버).

## 2026-08-31 — R-ZONE-2: 존 분석 탭 CPU 추론 속도 경고 추가

- 워크트리 `D:\segmentation model-zone-work`(브랜치 `leader-work-zone-20260830`)에서 작업,
  스펙 `docs/specs/zone-analysis-tab-batch-modes-and-perf-2026-08-30.md`의 R-ZONE-2 절만
  범위로 구현.
- `app/tabs/zone_analysis_tab.py`에 `from app.core.device_info import
  prompt_gpu_availability` import 추가(기존 미사용 확인).
- `_on_run()` 최상단(모델/체크포인트/이미지 검증 통과 직후, 워커 시작 전)과
  `_on_batch_process()`(원 존재 검증 통과 직후, 배치 루프 시작 전) 두 곳에
  `if not prompt_gpu_availability(self, "존 분석"): return` 추가 — `inference_tab.py`
  454행과 완전히 동일한 패턴, 신규 로직 없음.
- 영향 파일은 스펙대로 `app/tabs/zone_analysis_tab.py` 단독(`zone_canvas.py` 등 다른
  파일은 손대지 않음 — 다른 세션과의 동시 편집 충돌 방지 지시 준수).

### 검증 (자체 실행)
- `python -m py_compile app/tabs/zone_analysis_tab.py` → 통과.
- `QApplication` + `ZoneAnalysisTab()` 실제 인스턴스에 `prompt_gpu_availability`를
  monkeypatch해 실이벤트로 확인: `_on_run()`/`_on_batch_process()` 둘 다 정확히
  context="존 분석"으로 호출됨을 확인. 가짜 함수가 `False`(취소) 반환 시 `_on_run()`은
  `self._worker`를 생성하지 않고 즉시 리턴, `_on_batch_process()`도 진행 다이얼로그 없이
  즉시 리턴(둘 다 예외 없음 — 취소 시 진행 안 됨 확인). `True`(CPU 진행 수락) 반환 시
  `_on_run()`이 가드를 통과해 워커 생성 단계까지 진행함을 확인.
- `python main.py` GUI 수동 조작 검증은 수행하지 않음 — 검증 서브에이전트 확인 필요.

### 상태
구현 완료. 커밋 `2e8aed3`. **검증 서브에이전트의 실제 GUI 확인 전까지 완료로
간주하지 않는다.**

## 2026-08-31 — R-ZONE-1: 존 캔버스 브러시 스트로크 렌더링 성능 개선

- 워크트리 `D:\segmentation model-zone-work`(브랜치 `leader-work-zone-20260830`)에서
  작업, 스펙 `docs/specs/zone-analysis-tab-batch-modes-and-perf-2026-08-30.md`의
  R-ZONE-1 절만 범위로 구현. `app/widgets/zone_canvas.py` 단독 수정(스펙 지정 그대로).

### 원인 재확인
`ZoneCanvas.paintEvent()` → `_paint_erase_preview()`가 매 프레임(마우스 이동마다
`mouseMoveEvent`가 `self.update()` 호출) `self._manual_strokes`(커밋된 그리기/지우기
스트로크 전체 이력)를 처음부터 전부 순회해 `drawEllipse()`를 다시 호출하고 있었다.
`_erase_mask_np`(실제 마스크 계산용 원본 해상도 bool 캐시)는 이 렌더링 경로와 무관함을
재확인 — 마스크 계산 경로는 전혀 건드리지 않았다.

### 구현
1. 신규 필드 `self._stroke_overlay: QImage | None` — pixmap 좌표계(줌/팬 미적용,
   `self._pixmap`과 동일 크기) ARGB32_Premultiplied 캐시.
2. `_ensure_stroke_overlay()` — 없거나 `self._pixmap` 크기와 다르면 새로 만들고
   투명으로 채움(이미지 전환은 항상 `set_blob_data()`를 거쳐 캐시가 먼저 `None`이
   되므로 별도 resize 배선 불필요).
3. `_rasterize_stroke(draw, stroke)` — 스트로크 1개만 캐시에 추가로 그림(스탬프
   개수만큼만 비용 발생, 전체 재순회 아님). `mouseReleaseEvent()`가
   `self._manual_strokes.append(...)` 하는 바로 그 지점에서 호출.
4. `_rebuild_stroke_overlay()` — `self._manual_strokes`를 처음부터 재생. 저빈도
   이벤트(`undo()`, `set_blob_data()`)에서만 호출 — `undo()`는 스냅샷 복원 직후,
   `set_blob_data()`는 `_manual_strokes = []`와 함께 캐시를 바로 `None`으로 리셋.
5. `_paint_erase_preview()` — 캐시가 있으면
   `p.save(); p.translate(pan); p.scale(zoom); p.drawImage(0,0,cache); p.restore()`
   1회로 커밋된 스트로크를 전부 그리고, 진행 중인 `self._current_stroke`(점 개수 적음)
   만 기존 방식대로 매 프레임 직접 그린다.

### 검증 (자체 실행)
- `py_compile app/widgets/zone_canvas.py` → 통과.
- 기존 회귀 테스트 `tests/test_zone_edit_toolbar.py` + `tests/test_zone_github_13_14.py`
  → 14 passed(신규 python 3.14 환경 + pytest 설치 후 실행, torch 미설치 환경에서도
  이 두 테스트는 torch를 import하지 않아 정상 수행됨을 확인).
- 픽셀 단위 회귀 확인: `QT_QPA_PLATFORM=offscreen`에서 500스트로크×20스탬프 데이터로
  기존 방식(전체 재순회, 리팩터 전 로직을 그대로 재현)과 신규 캐시 방식을 각각
  `QImage`에 렌더링해 `QImage.convertToFormat(RGBA8888)` 버퍼를 직접 비교 —
  `img_old == img_new` **완전 동일**(시각적 회귀 없음, undo/브러시 모드 전환 등 기존
  동작은 이 캐시 추가와 무관해 별도 확인 불필요 — 캐시는 렌더링 경로만 바꿈).
- 벤치마크(`QT_QPA_PLATFORM=offscreen`, 500 스트로크 × 스트로크당 20스탬프 =
  총 10,000스탬프, `_paint_erase_preview()` 200프레임 평균 소요시간,
  스크립트: 세션 스크래치패드 `bench_stroke_overlay.py`):
  - 기존 방식(매 프레임 `_manual_strokes` 전체 재순회): **29.621 ms/frame**
  - 신규 방식(rasterize-on-commit 캐시 + `drawImage()` 1회): **0.175 ms/frame**
  - **168.8배 개선**
- `python main.py` GUI 실기동 검증은 수행하지 않음(지시 범위 밖) — 검증
  서브에이전트가 라벨링/브러시 그리기·지우기/undo 등 실제 조작으로 확인 필요.

### 상태
구현 완료, 커밋 `93efb45`. **검증 서브에이전트의 실제 GUI 확인 전까지 완료로
간주하지 않는다.**

## 2026-08-31 — R-ZONE-3: Zone 결정 방법 3모드 + 이미지별 편집 상태 디스크 자동 저장

워크트리 `D:\segmentation model-zone-work`(브랜치 `leader-work-zone-20260830`)에서
작업, 스펙 `docs/specs/zone-analysis-tab-batch-modes-and-perf-2026-08-30.md`의
"요청 A" 절(라인 98~484)을 그대로 구현(재설계 없음). R-ZONE-1/R-ZONE-2는 이미
완료·검증된 상태 위에서 착수.

### 구현 내용 (스펙 그대로)
1. **신규 `app/core/zone_state_store.py`** — `sidecar_path()`(`image_path.with_suffix(".zone.json")`)/
   `save_state()`(빈 상태는 사이드카 삭제)/`load_state()`(없거나 읽기 실패 시 `None`),
   `__main__` self-check 포함(저장/로드/빈상태삭제/파일없음 4케이스) — 스펙 코드 그대로.
2. **`ZoneCanvas.get_state()`/`set_state()` 공개 API 추가** — `_push_undo()`와 동일한
   경량 스냅샷 포맷(원 튜플/블랍id 집합/지우기 스트로크/수동 스트로크). `undo()`를
   `snap = self._undo_stack.pop(); self.set_state(snap)`로 리팩터링해 복원 로직 중복
   제거(동작 동일 — 기존 undo 회귀 테스트 `test_shared_center_and_diameter_undo`,
   `test_manual_strokes_are_last_write_wins_and_undo_is_lifo` 그대로 통과 확인).
3. **`zone_metrics.apply_manual_strokes()` 순수 함수 추출** — `disk_mask()` 재사용,
   `ZoneCanvas.apply_manual_strokes()`는 이 함수를 호출하는 얇은 래퍼로 변경
   (API 이름/시그니처 불변, `zone_analysis_tab._current_target_mask()` 호출부 무변경).
   self-check에 last-write-wins 케이스 추가.
4. **`zone_analysis_tab.py`**:
   - `_chk_apply_all`(체크박스)를 3-way `_mode_combo`(`apply_all`/`apply_all_edit`/
     `per_image`)로 완전 대체, `_batch_box` 제목 "Zone 결정 방법", 툴팁 3줄.
   - `_save_timer`(500ms 디바운스) + `_flush_state()` 추가, `circles_changed`/
     `blob_deleted`/`erase_changed` 3개 시그널 전부 타이머 재시작에 연결.
   - `_on_list_image_selected()` — 전환 전 이전 이미지 동기 flush → 이미지 로드 →
     `_setup_target_classes()`(있으면, `set_blob_data()`로 undo/manual_strokes 초기화)
     → **그 이후에** `zstate.load_state(path)` 확인해 있으면 `set_state()`, 없으면
     `clear_circles()`(순서 스펙 그대로 — set_blob_data가 먼저 초기화한 뒤 사이드카
     복원해야 방금 복원한 상태를 다시 지우는 사고가 안 남).
   - `_on_batch_process()` 보강 — (a) 계산된 `InferenceResult`를 `self._results`에
     반드시 캐시(기존 누락 버그 수정 — 이게 빠지면 배치 후 이미지 재클릭 시 오버레이가
     복원 안 됨), (b) 모드 2/3에서만 원 정보를 사이드카에 기록, (c) 원 계산 후 →
     사이드카 쓰기 전에 기존 사이드카(있으면)의 `removed_blob_ids`/`manual_strokes`를
     조회해 `target_mask`에 먼저 반영, (d) 배치 루프 중 저장 실패는 팝업 없이 로그만.
     `h, w = result.raw_class_map.shape`로 캐시 히트 시 `Image.open()` 재오픈도 제거.
   - 모드→`apply_to_all` 매핑: `apply_to_all = mode != "per_image"`, 기존
     `_scale_circles()`/개별 `detect_circles()` 분기 로직 자체는 무변경.

### 검증 (자체 실행)
- 이 anaconda(`C:\Users\Feel\anaconda3\python.exe`, PyQt6 6.7.1 + torch 설치됨) 환경을
  찾아 사용 — 이 세션 초기 환경(`py -3.12`/`py -3.14`)엔 torch/PyQt6 미설치.
- `py_compile`: `zone_analysis_tab.py`/`zone_canvas.py`/`zone_metrics.py`/
  `zone_state_store.py` 전부 통과.
- `zone_state_store.py`/`zone_metrics.py` `__main__` self-check 둘 다 통과.
- `pytest tests/test_zone_github_13_14.py tests/test_zone_edit_toolbar.py
  tests/test_zone_state_persistence.py` → **16 passed**(신규 통합 테스트
  `test_zone_state_persistence.py` 2건 포함).
  - `test_zone_edit_toolbar.py::test_batch_apply_groupbox_present_and_still_gated`를
    3-way 콤보 기준으로 갱신(체크박스 API 삭제에 따른 의도된 변경).
  - 신규 `tests/test_zone_state_persistence.py`:
    - `test_sidecar_saved_on_switch_and_restored_on_return` — 이미지1에 원 추가 →
      이미지2로 전환 시 이미지1 사이드카(`img1.zone.json`)가 실제 디스크에 생성됨을
      확인, **새 `ZoneAnalysisTab` 인스턴스**(앱 재시작 시뮬레이션)로 이미지1을 다시
      열어 원이 그대로 복원됨을 확인.
    - `test_batch_mode_controls_scaling_vs_detection_and_sidecar_writes` — 3모드
      각각에서 `_on_batch_process()`가 실제로 다른 분기(스케일 적용 vs
      `detect_circles()` 호출)를 타는지, 모드 1은 사이드카를 쓰지 않고 모드 2/3만
      쓰는지, `self._results` 캐시가 채워지는지(판단3) 확인. 모달 `ZoneBatchResultDialog.exec()`
      는 테스트에서 블로킹되므로 no-op으로 대체(실제 다이얼로그 표시 자체는 검증
      대상 아님 — 배치 분기 로직만 검증).
- **환경 이슈(기존에 이미 여러 차례 문서화됨, 이번 변경과 무관)**: `pytest tests/`
  전체를 단일 프로세스로 수집하면 이 anaconda 환경(PyQt5+PyQt6 공존)에서 알파벳
  순서상 먼저 수집되는 다른 파일(zone과 무관한 `test_github_issue_23.py` 등 4개
  포함)에서도 동일하게 `QtSvg` DLL 로드 순서 오류로 collection이 중단됨
  (`docs/agents/verification-log.md`에 2026-08-29부터 반복 기록된 기존 환경 문제,
  과거엔 `build/venv`라는 전용 venv로 우회했으나 이 워크트리엔 없음). zone 관련
  테스트 3개 파일을 함께(정상 순서로) 수집하면 16건 전부 통과함을 확인했으므로
  이번 구현 자체의 회귀는 아님 — 전체 스위트 실행은 검증 에이전트가 적절한
  환경(전용 venv 등)에서 재확인 필요.
- `python main.py` GUI 실기동/실제 UI 조작 검증은 수행하지 않음(지시 범위 밖) —
  검증 서브에이전트가 이미지 편집→전환→사이드카 확인→복귀 복원, 3모드 배치
  실동작을 실제 UI 조작으로 확인 필요.

### 상태
구현 완료, 커밋 `0e675b5`(zone_state_store 신설), `979c52c`(zone_metrics 순수
함수 추출), `b9510b5`(ZoneCanvas get_state/set_state), `3d4182d`(3모드+저장배선+
배치보강+테스트). **검증 서브에이전트의 실제 GUI 확인 전까지 완료로 간주하지
않는다.**

## 2026-08-31 — GitHub #32: Zone 배치 병목 제거 + 기존 Zone 충돌 정책

- `_on_batch_process()`의 메인 GUI 스레드 루프를 `_ZoneBatchWorker`(QThread)로
  이동했다. GUI 스레드는 진행/상태/최종 경량 rows만 받으며 취소는 이미지 경계에서
  `requestInterruption()`으로 처리한다.
- 캐시 미적중 대상이 있으면 `prepare_inference()`를 배치당 한 번 호출하고 모든
  `engine.run(..., prepared=prepared)`에서 재사용한다. 배치가 새로 만든
  `InferenceResult`는 `_results`에 넣지 않고 이미지 처리 직후 해제한다.
- 세 모드 모두 성공 이미지의 circles를 원자적 사이드카로 저장한다. 기존 존이 있으면
  전체 대체/존 없는 이미지만/취소를 표시하고 사전 삭제하지 않는다. 전체 대체도
  circles만 갱신해 기존 블랍삭제/브러시 편집을 보존한다.
- BUG-027: 성공 저장 뒤 `_save_failed_once`를 리셋하지 않아 저장 실패 경고가 앱
  세션 동안 한 번만 표시된다.
- 검증: `py_compile` 통과, zone 관련 pytest 4파일 **19 passed**. 준비 1회/동일
  prepared 재사용/결과 비누적, 세 모드 저장, 편집 보존, 스킵 byte 불변,
  BUG-027 회귀를 포함한다.
- 상태: 구현 완료 / 실제 GUI 응답성·취소·재실행·실데이터 RSS 독립 검증 대기.

## 2026-08-31 — Zone 에디션 사용자 매뉴얼 초안 (실 UI 캡처 기반 HTML)

### 산출물
- `docs/USER_MANUAL_ZONE.html` — 현장 사용자용 한국어 매뉴얼 초안(목차 앵커, 밝은
  테마, 상대경로 `<img>` 참조, base64 인라인 없음).
- `docs/manual_assets_zone/*.png` — **실제 화면 캡처 32장**. 헤드리스/목업이 아니라
  진짜 데스크톱에 앱을 띄우고 `PIL.ImageGrab.grab(bbox=frameGeometry)`로 촬영했다.
  콜아웃 번호는 눈대중이 아니라 `widget.mapToGlobal()`로 얻은 실제 스크린 좌표에
  `PIL.ImageDraw`로 합성했고, 위젯 텍스트를 가리지 않도록 마커를 비켜 찍고
  지시선으로 대상을 가리키는 방식으로 그렸다.

### 다룬 범위 (실사용 순서)
프로젝트 시작 다이얼로그 → 메인 5탭 구조 → 모델 탭(프리셋 팝업/검증/로드) →
라벨링 탭(패널 구성 + 도구 7종 툴바) → 학습 탭(설정·큐·진행창·손실 그래프·
체크포인트) → 추론 탭(체크포인트 선택·실행·결과/범례) → **존 분석 탭 21장**:
이미지·체크포인트 직접 열기, 추론, 타겟 클래스 지정, AI신뢰도/픽셀 threshold,
민감도+원 자동 검출, 원 선택/이동/반지름/우클릭 지름 변경·삭제, 존 목록과
하이라이트, 편집 도구 5모드 배타 툴바 + 브러시 그리기/지우기 + 블랍 삭제 + Undo,
이미지별 사이드카 자동 저장, Zone 결정 방법 3모드, 일괄 처리(기존 존 충돌 팝업),
결과 Long/Wide 뷰, Excel 내보내기.

### 캡처 하네스 (스크래치패드, 저장소 미포함)
`capture_manual.py` — 앱을 실제로 구동한 뒤 실 위젯 API(버튼 click, QAction 토글,
합성 QMouseEvent 드래그)로 조작하며 단계마다 캡처. `QFileDialog` 정적 메서드만
하네스에서 대체해 네이티브 파일창 없이 실제 코드 경로를 그대로 실행했다. 앱 코드는
한 줄도 수정하지 않았다. 데모 데이터는 `projects/nok`(실사용 데이터)를 읽기 전용으로
복사·축소한 `projects/manual_demo`(gitignore 대상)이며, 캡처용 체크포인트는 학습
탭에서 실제로 20 epoch 학습해 만들었다.

### 미해결 / 다음 라운드
- `30_zone_batch_progress`(일괄 처리 진행창)만 캡처하지 못했다 — 캐시된 추론 결과로
  배치가 순식간에 끝나 진행 창이 표시 임계시간을 넘기지 못한다. 해당 자리는 텍스트
  설명으로 대체했다.
- 일괄 처리 결과 다이얼로그는 앱이 `exec()`(모달 중첩 루프)로 띄우기 때문에 하네스의
  `processEvents` 루프가 그 안에서 빠져나오지 못한다. 앱 수정 없이, 워커 시작 직후
  하네스가 `completed` 시그널을 넘겨받아 같은 다이얼로그(실제 위젯·실제 15행 데이터)를
  비모달로 띄워 캡처했다. 앱 사용자 동작에는 영향 없는 자동화 한계.
- 이 문서는 **초안**이다. 검토 피드백 반영 최종본에서 README 링크 추가·push 예정.

### 상태
초안 작성 완료. **검증 서브에이전트의 문서/캡처 검토 전까지 완료로 간주하지 않는다.**

## 2026-08-31 — R1: 추론 탭 블랍 클릭 선택 (`docs/specs/zone-blob-select-and-export-2026-08-31.md` 25~148행)

- 대상 파일(스펙 지정 범위만 수정, R3와 병렬 작업이라 그 외 파일은 건드리지 않음):
  - `app/widgets/overlay_viewer.py` — `_press_pos`, `_CLICK_TOLERANCE_PX = 4.0`,
    `pixmap_clicked = pyqtSignal(QPointF)`, 공개 `pixmap()` getter,
    `set_highlight_rect()`/`_highlight_rect`, `paintEvent`에 노란(`_COLOR_SELECTED =
    QColor(255, 200, 0)`, `zone_canvas.py`와 통일) 하이라이트 사각형 그리기. 기존
    `mousePressEvent`/`mouseReleaseEvent`의 팬 로직은 손대지 않고 애디티브로만 추가.
  - `app/core/inference_engine.py` — `blob_at(result, x, y) -> BlobStat | None` 순수
    함수 신규. filtered `class_map`을 동일 클래스·8-connectivity로 재라벨링해
    `result.blobs`(같은 class_id로 필터링한 순서)와 1:1 대응시킨다.
  - `app/tabs/inference_tab.py` — `pixmap_clicked` 배선, `_selected_blob` 상태,
    `_on_viewer_clicked`/`_update_blob_selection_ui`, 신규 `_lbl_selected_blob`
    라벨(클래스명·면적·AI점수). 선택 해제 지점 3곳: `_on_image_selected`(이미지 전환),
    `_on_run`(새 추론), `_apply_threshold`(재필터링).
- 신규 테스트 `tests/test_inference_blob_at.py` — `blob_at()` 3케이스(떨어진 같은
  클래스 blob 2개 중 정확한 것 반환/배경 클릭 None/범위 밖 좌표 None) 전부 pass.
- 자체 검증(ponytail): `python -m pytest tests/test_inference_blob_at.py
  tests/test_zone_github_13_14.py tests/test_zone_edit_toolbar.py
  tests/test_canvas_zoom_pan.py tests/test_github_issue_23.py` 전부 통과(단
  `tests/test_zone_edit_toolbar.py::test_diagonally_touching_pixels_are_separate_blobs`는
  R3 에이전트가 동시에 수정 중인 `zone_metrics.py`의 미완성 변경 때문에 실패 —
  `git stash`로 확인 결과 R1 diff와 무관, 내 파일이 아니므로 손대지 않음). 전체
  `pytest tests/` 실행 시 다수 `PermissionError`(`pytest-of-Feel` tmp 디렉터리)가
  발생했는데 이는 동시 실행 중인 다른 에이전트와의 tmp 디렉터리 경합으로 재현이
  불안정(같은 명령 재실행 시 통과 개수가 매번 달라짐) — 내 코드 로직과 무관.
  스크래치패드에 QTest 기반 골든패스 스모크 스크립트를 작성해 실제 클릭 이벤트로
  확인: (1) blob 클릭 시 정확한 하이라이트+라벨, (2) 배경 클릭 시 선택 해제,
  (3) 줌/팬 상태에서 클릭해도 정확한 blob 선택, (4) 드래그는 클릭으로 오인되지
  않음(팬 유지), (5) 이미지 전환 시 선택 자동 해제, (6) 재추론 시 선택 자동 해제 —
  전부 통과("ALL OK").
- 커밋: `06dbd6a` — "feat: 추론 탭 오버레이에서 blob 클릭 선택 지원 (R1)"
- push는 하지 않았다(지시에 따름).
- 상태: 구현 완료. **검증 에이전트가 `python main.py` 실구동 + QTest 실이벤트로
  추론 탭 골든패스와 Zone 탭(원편집/블랍삭제/브러시그리기/브러시지우기/팬 5모드)
  회귀 없음을 확인하기 전까지는 완료로 간주하지 않는다** (스펙 145~148행,
  "주요 기능 추가" 분류).

## 2026-08-31 — Zone 탭 R3: Excel 내보내기 zone별 blob 크기 + AI 점수

- 브랜치: `feature/zone-analysis-tab` (워크트리 `D:\segmentation model-zone-analysis-tab`).
- 스펙: `docs/specs/zone-blob-select-and-export-2026-08-31.md` "R3" 절(179~368행)을
  그대로 구현.
- `app/core/zone_metrics.py`:
  - `compute_blob_labels()` 반환값에 centroid 추가(2-tuple -> 3-tuple:
    labels, stats, centroids). 기존 호출부 3곳(자체 `__main__`,
    `zone_analysis_tab.py` `_on_target_changed()`, `_ZoneBatchWorker.run()`) +
    `tests/test_zone_edit_toolbar.py` 1곳까지 총 4곳 수정.
  - 신규 `ZoneBlobStat` dataclass + `zone_blob_stats(zones, ai_mask, final_mask,
    confidence_map)` 순수 함수 — `np.bincount` 벡터화로 blob별 AI 예측 픽셀
    교집합 confidence 평균 산출(교집합 없으면 `ai_score=None`), centroid로 zone
    배정.
  - `export_zone_percentages_to_excel()`에 선택 인자 `blob_rows` 추가(하위 호환)
    — 있을 때만 3번째 시트 `"zone_blobs"` 생성, `ai_score is None`이면 `"N/A"`.
  - `__main__` self-check에 신규 케이스 추가: AI blob 1개 + 순수 수동 blob 1개
    (교집합 없음), zone 2개(중심부/바깥쪽)에 걸친 배정 확인.
- `app/tabs/zone_analysis_tab.py`:
  - `_current_target_mask()`를 `_ai_and_final_masks()`로 분리(기존 동작 100%
    보존하는 리팩터링) + `_current_target_mask()`는 `[1]`을 반환하는 얇은 래퍼로
    유지.
  - 신규 `_compute_zone_blob_rows()` — `_on_export_single()`에서 계산해
    `export_zone_percentages_to_excel()`에 전달.
  - `_ZoneBatchWorker.run()`: `ai_mask`/`final_mask` 분리 보존(removed_blob_ids
    반영 직후를 ai_mask로, apply_manual_strokes 이후를 final_mask로),
    `zone_blob_stats()` 호출해 `blob_rows` 누적, `completed` 시그널을
    `pyqtSignal(object, object)`(rows, blob_rows)로 확장.
  - `_on_batch_completed(self, rows, blob_rows)` 시그니처 변경 +
    `ZoneBatchResultDialog(rows, blob_rows, self)`로 전달.
- `app/widgets/zone_batch_result_dialog.py`: `__init__(self, rows, blob_rows,
  parent=None)`로 변경, Excel 내보내기 호출에 `blob_rows` 세 번째 인자 추가.
  화면 Long/Wide 탭 표시는 스펙 지시대로 이번 라운드에서 건드리지 않음(스코프
  밖).
- `tests/test_zone_batch_worker.py`: `completed` 시그널 2-인자 변경에 맞춰
  `worker.completed.connect(...)` 콜백을 `lambda rows, blob_rows: ...`로 수정.
- 검증:
  - `python -m app.core.zone_metrics` self-check 통과(zone_blob_stats 신규
    케이스 포함).
  - `python -m pytest tests/test_zone_github_13_14.py tests/test_zone_batch_worker.py
    tests/test_zone_state_persistence.py tests/test_zone_edit_toolbar.py` —
    19 passed.
  - 전체 `pytest` 실행 시 `test_build_release.py`/`test_auto_label_sliding.py` 등
    다수가 `PermissionError`/`OSError: [WinError 6]`로 실패·에러 — 이 워크트리
    샌드박스 환경의 subprocess/handle 제약으로 R3 변경과 무관(Zone 관련 테스트는
    전부 통과 확인).
  - GUI 없이 `export_zone_percentages_to_excel()`을 실제로 호출해 xlsx를
    `openpyxl.load_workbook()`으로 재오픈하는 스크립트로 완료 기준 전항목 확인:
    `zone_blobs` 시트 존재, AI blob은 숫자 점수(60%)/순수 수동 blob은 `"N/A"`,
    zone별 blob 픽셀합이 `zone 면적 × 퍼센티지/100`과 일치(반올림 오차 내),
    `zones`/`zones_wide` 시트 회귀 없음.
  - `python main.py` 실기동 골든패스(단일/배치 Excel 내보내기 UI 조작)는
    수행하지 않음 — **검증 에이전트가 별도로 확인 필요**.
- 커밋: `48f844e` (feat). push는 하지 않았다(지시에 따름).
- 상태: 구현 완료. **검증 에이전트가 `python main.py` 실구동으로 단일 이미지
  export + 배치 export 골든패스를 실행해 저장된 xlsx의 `zone_blobs` 시트를
  확인하기 전까지는 완료로 간주하지 않는다**(스펙 364~367행, "주요 기능 추가"
  분류).

## 2026-09-01 — Zone 브러시 그리기/지우기 미리보기 색상 교체 (요청 1·2·3)

- 스펙: `docs/specs/zone-edit-ux-and-brush-fix-2026-09-01.md` "요청 1·2·3" 절
  (22~88행) — 지우기가 AI 블랍/브러시로 그린 영역을 실제로 지우는 로직은 이미
  정상 동작 확인됨(코드 감사 완료, 재해석 불필요)이라 색상 상수 교체만 수행.
- `app/widgets/zone_canvas.py`에 `_COLOR_DRAW = QColor(96, 165, 250, 110)`(파랑,
  accent blue 재사용), `_COLOR_ERASE = QColor(156, 163, 175, 110)`(회색,
  라벨링 탭 지우개 색 재사용) 상수 2개를 `_COLOR_NORMAL` 등 옆에 추가.
- `_rasterize_stroke()`(구 329행)와 `_paint_erase_preview()`(구 596~600행)의
  인라인 `QColor(0, 230, 140, 110)`(초록, 그리기) /
  `QColor(255, 60, 60, 110)`(빨강, 지우기) 리터럴을 각각
  `_COLOR_DRAW`/`_COLOR_ERASE`로 교체. 로직 변경 없음(색상 인자만 치환).
- `_paint_removed_blobs()`(572행)의 `QColor(255, 60, 60, 110)`은 삭제 블랍
  바운딩 박스 표시용으로 스펙 범위 밖이라 손대지 않음.
- `zone_analysis_tab.py`는 다른 에이전트가 동시 작업 중이라 지시대로
  미접촉. `tests/` 전체에서 `230, 140`/`255, 60, 60` 리터럴을 검증하는 테스트
  없음(grep 확인) — 갱신 대상 테스트 없음.
- 검증: `ast.parse()`로 구문 확인. 실제 QApplication 구동(`python main.py`)은
  이 세션에서 수행하지 않음.
- 커밋: `1da6afb` (fix, `feature/zone-analysis-tab` 브랜치). push는 하지 않았다.
- 상태: 구현 완료. **검증 에이전트가 `python main.py` 실구동으로 Zone 탭 →
  추론 → 브러시 그리기(파란색 확인) → 브러시 지우기로 AI 영역 + 방금 그린
  파란 영역 둘 다 지워지는지(회색 표시 + 우측 존별 % 갱신) 확인하기 전까지는
  완료로 간주하지 않는다.**

## 2026-09-01 — 요청 5: 존 분석 탭 도구 버튼 재클릭 시 토글 비활성화(원편집 복귀)

- 대상: `app/tabs/zone_analysis_tab.py` (`feature/zone-analysis-tab` 브랜치).
  스펙 `docs/specs/zone-edit-ux-and-brush-fix-2026-09-01.md` "요청 5"(233~277행)를
  줄 번호까지 그대로 따라 구현 — 재해석 없음.
- `QActionGroup`(`_tool_group`, exclusive)은 이미 체크된 액션을 다시 클릭해도
  `triggered`가 여전히 emit되는 Qt 동작을 이용해, 클릭된 액션을 직접 추적하는
  `self._active_tool_action` 필드를 `_act_circle.setChecked(True)` 직후(초기화부,
  `:321` 부근)에 추가하고 초기값을 `self._act_circle`로 설정.
- `_on_edit_tool_changed()` 최상단에 재클릭 감지 삽입: `action is self._active_tool_action
  and action is not self._act_circle`이면 `_act_circle.setChecked(True)`로 강제 전환 후
  `action = self._act_circle`로 치환, 이하 기존 로직(모드 문자열 분기) 그대로 실행.
  `setChecked()`는 프로그램적 호출이라 `triggered`를 재발생시키지 않아 재귀 없음
  (스펙에서 이미 확인된 Qt 규칙, 코드 변경 없이 그대로 적용).
- `:583-584`, `:764-765`의 기존 `self._act_circle.setChecked(True); self._on_edit_tool_
  changed(self._act_circle)` 호출부는 `action is not self._act_circle` 조건에 걸려
  토글 로직이 개입하지 않고 기존 동작 그대로 유지됨(회귀 없음, 직접 추적으로 확인).
- 검증(구현자 자체 self-check, `build/venv`의 프로젝트 venv + `QT_QPA_PLATFORM=offscreen`
  으로 `ZoneAnalysisTab()`을 직접 생성해 `_on_edit_tool_changed()`를 시뮬레이션):
  브러시그리기 클릭→재클릭 시 `_active_tool_action`이 `_act_circle`로 복귀하고
  체크 상태도 전환됨, 팬→블랍삭제 정상 전환(재클릭 아님) 시 회귀 없음, 원편집
  자체 재클릭 시 상태 불변 — 스펙 완료 기준 4개 항목 모두 어설션으로 통과.
  단, 이 self-check는 캔버스 실제 드래그/생성 동작까지 QTest로 확인한 것은
  아니므로 UI 골든패스 확인은 검증 에이전트 몫으로 남겨둔다.
- `app/tabs/zone_analysis_tab.py`만 수정(요청대로 색상/브러시 활성화 로직 등
  다른 부분은 손대지 않음).
- 커밋: `121ce85` (feat, `feature/zone-analysis-tab` 브랜치). push는 하지 않았다.
- 상태: 구현 완료. **검증 에이전트가 `python main.py` 실구동(또는 QTest)으로
  Zone 탭에서 브러시그리기/브러시지우기/블랍삭제/팬 4개 도구 각각 재클릭 시
  원편집 복귀 + 캔버스 상 원 드래그/생성이 실제로 재개되는지, 도구 A→B 정상
  전환에 회귀가 없는지 확인하기 전까지는 완료로 간주하지 않는다.**

## 2026-09-01 — 요청 6(버그): 자동 검출 이후 브러시로 결과를 조정 못 함

- 대상: `app/tabs/zone_analysis_tab.py` (`feature/zone-analysis-tab` 브랜치).
  스펙 `docs/specs/zone-edit-ux-and-brush-fix-2026-09-01.md` "요청 6"(281~364행)의
  "권장 절차"를 그대로 따름 — planner가 정적 추적만으로는 확정 못 했던 부분을
  실행 도구(Bash + QTest)로 라이브 재현.
- **재현 절차 1 (정상 경로, 실 체크포인트+실 이미지)**: `projects/manual_demo/
  checkpoints/학습1_best.pt` + `projects/manual_demo/images/`의 실 이미지로
  `ZoneAnalysisTab`을 오프스크린(`QT_QPA_PLATFORM=offscreen`) 인스턴스화 →
  `engine.run_sliding_window()`로 실제 추론 → `_setup_target_classes()`(타겟
  클래스 1개 검출, `ids=[1]`) → `_on_auto_detect()`(원 2개 생성) →
  `_act_brush_draw.trigger()`(액션 실제 트리거) → `QTest.mousePress/mouseMove/
  mouseRelease`로 캔버스에 실제 드래그 이벤트 주입. 결과: 브러시 아이콘 체크됨,
  `_erase_brush_spin` 활성화됨, `_manual_strokes`에 스트로크 1개 실제로 추가됨,
  `_current_target_mask()`가 non-None으로 갱신됨, 우측 존 퍼센티지도 재계산됨
  — **재현 불가**(정적 감사 결과와 일치, 이미 정상 동작).
- **재현 절차 2 (엣지케이스 직접 검증)**: planner의 유력 가설(확신도 낮음, 스펙
  308~318행)을 직접 재현 — `InferenceResult.raw_class_map`을 전량 배경(0)으로
  강제해 "AI가 타겟 클래스를 0픽셀 검출" 상황을 합성. `_setup_target_classes()`
  호출 결과: `_btn_detect.isEnabled() == True`인데 `_act_brush_draw/_act_brush_
  erase/_act_blob_delete.isEnabled() == False` 전부 — **가설 그대로 재현 성공**.
  근본 원인: `_setup_target_classes()`(`:752-771`)에서 `_btn_detect.setEnabled(True)`
  가 함수 최상단에서 `ids` 빈 여부와 무관하게 실행되는 반면, 브러시 3개 액션은
  같은 함수의 `ids` 빈 분기에서 이미 `False`로 내려가 있어 두 위젯 그룹의
  활성화 조건이 어긋나 있었음(정상 경로에서는 `_on_target_changed()`가 브러시
  3개를 함께 `True`로 올려 문제 없음).
- **수정**(스펙 344~350행 그대로, 확장 없음): `_setup_target_classes()`의 `ids`
  빈 분기에 `self._btn_detect.setEnabled(False)` 1줄 추가 — 이미 표시 중인
  `_lbl_target_info`("배경 외 클래스가 검출되지 않았습니다") 메시지와 일관되게
  "AI가 아무것도 못 찾았으니 자동 검출이든 브러시든 편집할 대상이 없다"는
  하나의 메시지로 통일. "AI가 못 찾은 걸 브러시로 처음부터 그릴 수 있게"
  해달라는 후속 요청은 별도 스코프(스펙 명시)라 이번 라운드에서 손대지 않음.
  QA.md에 BUG-031(Closed)로 등록.
- 회귀 확인: `tests/test_zone_edit_toolbar.py`/`test_zone_github_13_14.py`/
  `test_zone_state_persistence.py`/`test_zone_batch_worker.py` 4개 파일 22건
  전부 통과. 수정 후 재현 절차 1(정상 경로 골든패스: 자동검출→브러시그리기
  트리거→실제 드래그→존 퍼센티지 갱신)을 재실행해 무회귀 확인. 수정 후
  재현 절차 2(강제 ids 빈 시나리오)를 재실행해 `_btn_detect.isEnabled() ==
  False`로 일관되게 정정됨을 확인.
- `git diff` 최소화 확인 — 다른 동시 진행 라운드(브러시 색상 `zone_canvas.py`,
  도구 토글 `_on_edit_tool_changed` 근처 `zone_analysis_tab.py`)와 겹치는 코드
  영역 없음(`_setup_target_classes()`만 수정, 1줄 diff).
- 커밋: `0841e06` (fix, `feature/zone-analysis-tab` 브랜치). push는 하지 않았다.
- 상태: 구현 완료(스펙 완료 기준 358~363행 충족 — 라이브 재현 로그 남김,
  근본 원인의 최소 수정 + 5모드 골든패스 회귀 확인까지 완료). **검증 에이전트가
  `python main.py` 실구동(또는 QTest)으로 (1) 정상 경로 브러시 골든패스,
  (2) 타겟 클래스 미검출 시 자동 검출 버튼도 함께 비활성화되는지 재확인하기
  전까지는 완료로 간주하지 않는다.**

## 2026-09-01 — Zone 탭 요청4: 블랍 클릭 선택 (AI 블랍 + 브러시 블랍 둘 다)

- 상태: 구현 완료. 스펙(`docs/specs/zone-edit-ux-and-brush-fix-2026-09-01.md` 91~229행)을
  코드 재해석 없이 그대로 따랐다.
- `app/widgets/zone_canvas.py`: 신규 시그널 `blob_clicked = pyqtSignal(int, int)`(원본
  이미지 좌표) 추가. 신규 공개 메서드 `highlight_blob_bbox(x, y, w, h)` —
  `_orig_scale()`로 픽스맵 좌표 변환 후 상속받은 `OverlayViewer.set_highlight_rect()`에
  위임(`ZoneCanvas.paintEvent()`가 최상단에서 `super().paintEvent()`를 호출하므로 하이라이트
  렌더링이 자동 포함됨, 신규 페인트 코드 불필요). `mouseReleaseEvent()`의 기존
  "드래그 없는 단순 클릭" 분기(`circle_selected.emit(None)` 직후, `if self._circles:`
  가드 앞)에 `self.blob_clicked.emit(int(click_x), int(click_y))` 한 줄만 추가 —
  blob_delete/brush_draw/brush_erase/pan 모드는 이 코드 경로에 도달하지 않도록 각
  모드가 최상단에서 조기 return하므로 자동으로 circle 모드 전용이 된다(신규 모드
  분기 불필요).
- `app/tabs/zone_analysis_tab.py`: 우측 패널에 amber(`#fbbf24`, `inference_tab.py`와
  시각 언어 통일) `QLabel _lbl_selected_blob` 추가. `_canvas.blob_clicked`를 신규 슬롯
  `_on_canvas_blob_clicked(x, y)`에 연결 — `_ai_and_final_masks()`로 최신 마스크를 얻고
  `compute_blob_labels(final_mask)`로 클릭 지점 라벨을 조회한 뒤 `zone_blob_stats()`
  (R3에서 이미 구현된 4-connectivity/타겟클래스전용/`final_mask` 기준 — 화면 편집과
  Excel 통계의 블랍 정체성을 항상 일치시키는 기존 원칙 재사용, `blob_at()`/`BlobStat`
  등 추론 탭의 8-connectivity 코드는 재사용하지 않음)로 존/면적/AI점수를 계산해
  `highlight_blob_bbox()` + 라벨 텍스트로 표시한다. 배경/범위밖 클릭이거나 blob이
  이미 삭제됐으면 하이라이트/텍스트를 비운다. 기존 `self._canvas.set_blob_data(...)`
  호출 3곳(새 이미지 로드 실패 시, 타겟 클래스 없음 시, 타겟 클래스 재계산 시) 직후에
  각각 `set_highlight_rect(None)` + `_lbl_selected_blob.setText("")`를 추가해 라벨 id가
  무의미해지는 시점마다 이전 선택 표시를 함께 초기화했다(BUG-018/019류 staleness 방지
  원칙 재사용).
- 신규 함수·클래스 없음 — 전부 R3에서 이미 검증된 `zone_metrics.compute_blob_labels()`/
  `zone_blob_stats()`와 `OverlayViewer.set_highlight_rect()` 재사용. `compute_blob_labels()`가
  클릭당 2회(라벨 조회 1회 + `zone_blob_stats()` 내부 1회) 호출되는 소폭의 중복 연산이
  있으나 클릭 이벤트 빈도가 낮아 무시 가능하다고 판단해 시그니처 변경 없이 단순함을
  택함(스펙에 이미 명시된 판단).
- 검증: `tests/test_zone_edit_toolbar.py`에 신규 회귀 테스트
  `test_blob_clicked_only_in_circle_mode_and_blob_delete_unaffected` 추가 — circle 모드
  클릭 시 `blob_clicked` 1회 emit(좌표 일치 확인), blob_delete 모드에서는 `blob_clicked`
  0회 + 기존 `blob_deleted`(클릭=즉시삭제) 동작이 그대로임을 동시에 확인, brush_draw/
  brush_erase/pan 3개 모드 각각에서 `blob_clicked` 0회 확인. `tests/test_zone_edit_toolbar.py`
  (6건)/`test_zone_github_13_14.py`(8건)/`test_zone_batch_worker.py`/
  `test_zone_state_persistence.py` 전부 통과. `ZoneAnalysisTab()` 인스턴스화 스모크로
  `_lbl_selected_blob`/`_on_canvas_blob_clicked`/`blob_clicked`/`highlight_blob_bbox` 존재
  확인. `tests/` 전체 실행 시 zone과 무관한 61건이 `PermissionError`(Windows 임시 폴더
  `pytest-of-Feel` 접근 거부, 샌드박스 환경 이슈)로 에러났으나 zone 테스트는 전부
  포함돼 통과했고 실패(FAILED)는 0건 — 환경 이슈로 판단, 이번 변경과 무관.
- 커밋: `0589058` (feat, `feature/zone-analysis-tab` 브랜치). push는 하지 않았다.
- 상태: 구현 완료(스펙 완료 기준 217~229행의 5개 항목 중 정적 코드 경로/시그널
  배선/자동 테스트로 확인 가능한 부분은 전부 확인했다). **검증 에이전트가
  `python main.py` 실구동으로 (1) 원편집 모드에서 AI 검출 영역 클릭 시 하이라이트+
  텍스트, (2) 브러시로 그린 영역 클릭 시 "AI 점수 N/A(수동 편집)", (3) 원이 없는
  상태에서도 정상 동작("미분류"), (4) 배경 클릭 시 하이라이트/텍스트 비워짐,
  (5) 타겟 클래스 전환/새 이미지 로드 시 선택 자동 해제까지 실제 UI 조작으로 재확인
  하기 전까지는 완료로 간주하지 않는다.**

## 2026-09-01 — BUG-032 Zone 캔버스 클릭 좌표 오염 수정

- 증상: `ZoneCanvas`에서 원이 1개 이상 존재할 때 원편집 모드로 빈 곳을(드래그 없이) 클릭하면
  `zone_clicked`/`blob_clicked`가 실제 클릭 위치가 아니라 항상 기존 원들의 평균 중심을 emit함.
- 원인: `mousePressEvent()`가 신규 원 생성 시 GitHub #13 동심원 강제 규칙에 따라
  `item.cx/cy`를 기존 원들의 평균 중심으로 치환하는데, `mouseReleaseEvent()`의 "드래그
  없는 단순 클릭" 판정 분기(`click_x, click_y = item.cx, item.cy`)가 이 임시좌표를
  그대로 재사용하고 있었음.
- 수정: `mousePressEvent()`가 press 시점의 실제 원본 이미지 좌표를 `self._press_orig_pt`에
  별도 저장하고, `mouseReleaseEvent()`가 클릭 판정 시 `item.cx/cy` 대신 이 필드를 사용하도록
  변경(`app/widgets/zone_canvas.py`). 원 생성/동심원 강제 로직 자체는 무변경.
- 검증(구현자, 재작업 아님 — verifier의 재확인 필요):
  - verifier가 남긴 재현 스크립트(`verify_r3_blob_click.py`)를 그대로 재실행 — 원 1개 존재
    상태에서 서로 다른 3개 화면 위치 클릭 시 emit 좌표가 각각 다르게 나옴(수정 전엔 항상
    동일한 평균중심)을 확인, 54개 assertion 전부 통과.
  - `zone_clicked`도 별도 스크립트(`verify_zone_clicked.py`)로 원 2개(반경50/150) 상태에서
    중심부/링/바깥쪽 3개 지점 클릭 시 각각 zone_index 0/1/2가 정확히 emit됨을 확인, 동심원
    강제 규칙(신규 원 중심이 기존 평균중심으로 고정) 회귀 없음도 같은 스크립트로 재확인.
  - `pytest tests/test_zone_edit_toolbar.py tests/test_zone_github_13_14.py
    tests/test_zone_state_persistence.py tests/test_zone_batch_worker.py` 23건 전부 통과.
- QA.md BUG-032를 Closed로 이동(원인/수정/검증 기록). 커밋 `a33343c` (push 안 함).
- **검증 서브에이전트의 독립 재확인 필요** — 구현자 본인 확인만으로 완료로 보지 않는다.

## 2026-09-22 — GitHub #35 "메모리 이슈" (BUG-033) 수정

- 대상: `docs/specs/github-35-memory-issue-2026-09-22.md`(planner 작성). 이 워크트리
  (`feature/zone-analysis-tab`)에서만 작업 — main 워크트리(`D:/segmentation model`)는
  별도 라운드에서 독립 적용 예정, 건드리지 않음.
- **Part 1** (`app/widgets/annotation_canvas.py`) — undo 스택 이미지별 스코프: `__init__`에
  `_prev_image_path: Path | None`/`_prev_undo_stack: list[list[AnnotationItem]]`(직전 이미지
  슬롯 1개) 추가. `load_image()`가 `self._finish_brush()` 호출 뒤·`self._image_path = path`
  대입 **직전**에, 새로 여는 경로가 `_prev_image_path`와 일치하는지 **먼저** 확인해
  `restored_stack`을 정하고 **그다음** 현재 `_image_path`/`_undo_stack`을 직전 슬롯으로
  이관하는 순서를 스펙 그대로 지킴(순서를 바꾸면 A→B→A 왕복 복원이 깨짐). `clear()`에도
  `_prev_image_path = None`/`_prev_undo_stack = []` 추가.
- **Part 2** (같은 파일) — 바이트 예산 상한: 모듈 상수 `_MAX_UNDO_STEPS = 30`/
  `_MAX_UNDO_BYTES = 200 * 1024 * 1024`를 `_IMAGE_CACHE_SIZE` 옆에 추가, 모듈 레벨 헬퍼
  `_annotations_mask_bytes(anns)`(`a.mask.nbytes` 합산, `_mask_bbox()` 뒤에 배치)를 신규
  작성. `_push_undo()`의 기존 `if len() > 30: pop(0)`을 `while len() > 1 and (len() >
  _MAX_UNDO_STEPS or sum(bytes) > _MAX_UNDO_BYTES): pop(0)`으로 교체 — `len() > 1` 가드로
  스냅샷 1개(방금 push한 것)조차 예산을 넘는 극단 케이스에서도 최소 1개는 항상 남김.
- **Part 3** (`app/core/annotation_store.py`) — `rle_decode()` 메모리 가드: 파일 상단에
  `from app.core.logger import get_logger` + 모듈 레벨 `log = get_logger(__name__)` 추가.
  `load()`의 `brush_mask` 분기에서 `rle_decode()` 호출을 `try/except MemoryError`로 감싸,
  실패 시 `log.warning()`으로 `annotation_id`/이미지명/크기를 남기고 그 항목만 `continue`
  (나머지 polygon/정상 brush_mask는 그대로 로드). `export_dialog.py`는 스펙 확인대로
  `annotation_store.load()`(alias `load_annotations`)를 그대로 재사용하므로 코드 변경 없음
  (Part 3-B, 손대지 않음).
- 검증(구현자, scratchpad 전용 — 프로젝트에 스크립트 미보존):
  - `python -m py_compile app/widgets/annotation_canvas.py app/core/annotation_store.py` 통과.
  - `annotation_canvas.py`: `store.load`/`store.save`를 in-memory dict로 모킹한 뒤
    `AnnotationCanvas` 인스턴스(offscreen Qt) 하나로 8개 시나리오를 순서대로 재현·assert —
    ① 최초 로드 시 `_prev_image_path`/`_prev_undo_stack` 불변·`_undo_stack=[]`, ② A→B 최초
    전환 시 B는 새 스택·직전 슬롯=A, ③ **A→B→A 왕복 시 `_undo_stack`이 A의 이전 상태와
    정확히 일치**(스펙의 핵심 순서 요구사항), ④ **A→B→C→A 시 A의 이력이 스펙대로 소실**
    (`_undo_stack == []`), ⑤ `clear()` 후 직전 슬롯도 빈 상태로 리셋, ⑥ 개수 캡 — 4×4
    소형 마스크 40회 push 시 최종 스택 길이 30(개수 캡이 먼저 작동), ⑦ 바이트 캡 —
    2000×2000 마스크 3개(스냅샷당 12MB)를 10회 push 시 총 바이트 120,000,000(≤200MB)로
    자동 트리밍(스택 길이 10), ⑧ 최소 1개 가드 — 8000×8000 마스크 4개(스냅샷 1개
    ≈256MB, 예산 초과)를 연속 2회 push해도 `len(_undo_stack) == 1`로 유지(스택이 완전히
    비지 않음). 8개 전부 assert 통과.
  - `annotation_store.py`: `rle_decode`를 모킹해 특정 `rle` 값("fake")일 때만
    `MemoryError`를 던지도록 구성한 JSON(polygon 1개 + 정상 brush_mask 1개 + 실패
    brush_mask 1개)에 `load()`를 실행 — 실패 항목만 결과에서 빠지고(`len(items)==2`)
    `log.warning` 메시지가 `annotation_id=bm_fail`/이미지명/크기를 포함해 정상 출력됨을
    확인. `_ann_path`를 임시 디렉터리로 리다이렉트해 실제 프로젝트 `data/annotations/`는
    건드리지 않음.
  - 기존 회귀 테스트 `tests/test_annotation_type_merge.py tests/test_canvas_zoom_pan.py`
    (offscreen, QT_QPA_PLATFORM=offscreen) 7건 전부 통과 — 무회귀.
- 버전: `release.ini`(zone-v1.4.0, 미태깅) 확인. 과거 유사 버그 수정 커밋들(BUG-031
  `0841e06`, BUG-032 `a33343c`)도 커밋 시점에 release.ini를 개별적으로 올리지 않고
  "chore: zone-v*.*.* 릴리스 버전 갱신" 커밋으로 배포 단계에서 별도 배치 처리해온 이
  저장소 관례(`git log -- release.ini`로 확인)를 그대로 따라, 이번 `fix:` 커밋에서도
  버전 파일은 건드리지 않음 — 필요 시 배포 에이전트가 배치 태깅.
- 커밋 대상: `app/widgets/annotation_canvas.py`, `app/core/annotation_store.py`,
  `QA.md`(BUG-033 Open→Closed 이동), 이 로그. `docs/specs/github-35-memory-issue-2026-09-22.md`
  와 `docs/agents/leader-log.md`/`planning-log.md`/`docs/roadmap.md`는 planner/leader가
  이미 별도로 작성/수정해둔 것으로 이번 구현 커밋 범위 밖 — 손대지 않음.
- **검증 서브에이전트의 독립 재확인 필요** — 구현자 본인 확인만으로 완료로 보지 않는다.
  특히 스펙의 "검증 골든패스 제안"(실제 대형 이미지 A→B→A/A→B→C→A UI 왕복, export
  3포맷 회귀)은 이번 라운드에서 스크립트로만 확인했고 `python main.py` 실구동 UI
  조작으로는 아직 확인되지 않았다.

## 2026-10-01 — 존 분석 탭 전면 재설계("상/하부 분석") 라운드 A/B 구현

- 상태: 라운드 A/B 완료 — **검증 에이전트의 실행/골든패스 확인 필요**.
- 대상 브랜치/경로: `feature/zone-analysis-tab`, 워크트리
  `D:\segmentation model-zone-analysis-tab`. 스펙:
  `docs/specs/zone-tab-redesign-2026-10-01.md`(기획·디자인 사용자 컨펌 완료, 11절
  실행 순서 A→B→C→D→E→F 그대로 따름).
- **라운드 A**(탭 순서+탭명+체크포인트 날짜, 독립 변경 3건, 커밋 `4477bc3`):
  - `app/main_window.py`: `addTab` 호출 순서를 Zone 탭이 맨 앞에 오도록 변경. 탭
    인덱스 하드코딩은 `Grep`으로 전체 확인했고 `main_window.py`에는 없음을 재확인
    (`auto_label_dialog.py`의 `_tabs.currentIndex()`는 별개 다이얼로그 내부 탭이라 무관).
  - `app/core/i18n.py`: `tab.zone_analysis` ko "존 분석" → "상/하부 분석", en
    "Zone Analysis" → "Top/Bottom Analysis"(스펙 12절 — 영문명은 저위험 기본값으로
    기획이 제안, 사용자 미지정).
  - `app/core/trainer.py`: `from datetime import date` 추가, 에폭 루프 진입 전
    `run_date = date.today().strftime("%Y%m%d")` 1회만 계산(자정 넘겨도 날짜 안 바뀜),
    체크포인트 `prefix` 조립에 `run_date` 포함 — 결과 파일명 예:
    `simple_unet_20261001_epoch_0010.pt`. 스펙이 사전 확인한 대로 파일명 포맷에
    의존하는 파싱 로직이 없어(전부 `.pt` glob + 파일 내부 메타 읽기) 하위 호환 영향 없음.
- **라운드 B**(체크포인트 자동 선택, 커밋 `68de90f`):
  - `app/tabs/inference_tab.py`: `selected_checkpoint_path() -> Path | None` 공개
    getter 추가(`_get_selected_ckpt()` 위임).
  - `app/tabs/zone_analysis_tab.py`: `_on_select_checkpoint()` 본문을
    `_apply_checkpoint(self, path: Path) -> None`으로 추출(다이얼로그 로직만
    `_on_select_checkpoint`에 남김). `set_default_checkpoint(path)` 추가 — 이미
    `self._ckpt_path`가 설정돼 있으면 아무 것도 하지 않는 멱등 동작.
  - `app/main_window.py`: `self._tabs.currentChanged.connect(self._on_tab_changed)`
    배선 + `_on_tab_changed(index)`가 `widget(index) is self._zone_tab`일 때
    추론 탭의 `selected_checkpoint_path()`를 Zone 탭에 기본값으로 제안(인덱스
    비의존이라 라운드 A의 탭 순서 변경과 무관하게 동작).
- 검증: 각 라운드 후 `build/venv/Scripts/python.exe -m py_compile`로 변경 파일만
  컴파일 확인 + `PYTHONIOENCODING=utf-8 timeout 8 python main.py`로 8초간 기동해
  예외 없이 GPU 인식 로그까지 정상 출력되고 타임아웃(exit 124, 즉 창이 계속 떠 있는
  상태)으로 종료됨을 확인 — 실제 GUI 탭 클릭/체크포인트 전환까지는 수행하지 않음
  (저위험 라운드로 분류, 스펙 11절 표에도 "저위험"으로 표기됨).
- **검증 서브에이전트 확인 필요 항목**: Zone 탭이 실제로 맨 앞 탭에 표시되는지,
  탭 라벨이 "상/하부 분석"으로 보이는지, 추론 탭에서 체크포인트를 선택한 뒤 Zone
  탭으로 전환하면 자동으로 같은 체크포인트가 채워지는지(또한 Zone 탭에서 수동으로
  다른 체크포인트를 고른 뒤 탭을 왕복해도 덮어써지지 않는지 — 멱등성), 학습 1
  에폭이라도 돌려 체크포인트 파일명에 날짜가 포함되는지. 다음 라운드(C)는
  `run_sliding_window` 시그니처 선확인 후 착수 예정.

## 2026-10-01 — 존 분석 탭 전면 재설계 라운드 C/D/E 구현

- 상태: 라운드 C/D/E 완료 — **검증 에이전트의 독립 실행/골든패스 확인 필요**.
  같은 브랜치/워크트리, 같은 스펙 문서(라운드 A/B는 위 항목 참고).
- **라운드 C**(sliding window 고정 + 배치 처리 숨은 버그 수정, 커밋 `222c40d`):
  - `inference_engine.py:153`에서 `run_sliding_window()` 시그니처를 선확인
    (`run()`과 키워드 인자 전부 동일, `prepared` 포함) — 스펙 사전조사 그대로였음.
  - `zone_analysis_tab.py`: `_infer_mode` 선택 `QComboBox`(resize/sliding window)를
    UI에서 완전히 제거. `_ZoneInferenceWorker.__init__`에서 `mode` 매개변수 제거,
    `run()`이 항상 `engine.run_sliding_window(**kwargs)`만 호출. **숨은 버그
    수정**: `_ZoneBatchWorker.run()`이 지금까지 `engine.run()`(resize 방식)을
    무조건 호출해 배치 처리 경로에는 sliding window 선택이 전혀 반영되지 않고
    있었다 — `engine.run_sliding_window()`로 교체(키워드 인자 동일해 매핑 변경
    불필요). `_on_run()`의 워커 생성 호출에서 `mode` 인자 제거.
  - 기존 테스트 2건이 이 변경과 충돌해 함께 수정: `test_zone_edit_toolbar.py`(이제
    `zone._infer_mode` 자체가 없음을 확인하는 방향으로 전환),
    `test_zone_batch_worker.py`(`module.engine.run` 몽키패치 2곳을
    `module.engine.run_sliding_window`로 교체 — 코드가 실제로 호출하는 함수와
    일치시킴).
- **라운드 D**(이미지 리스트 append + 개별 삭제, 커밋 `00a4c22`):
  - `inference_image_list.py`: `load_folder()`/`load_files()`에 `append: bool =
    False` 매개변수 추가 — 기본값 덕분에 추론 탭 호출부는 변경 없이 회귀 없음.
    `append=True`면 기존 `_all_paths`와 신규 경로를 `set` 합집합으로 합쳐 중복을
    자동 제거. 폴더 로드 중 기존 `_root`와 새 `root`가 다르면(공통 루트 불일치)
    `_root`를 `None`으로 낮춰 평탄 그룹 트리로 폴백. 개별 파일 추가는 항상
    `_root = None`(공통 루트를 보장 못 함).
  - `eventFilter()`(Delete/Backspace로 `_remove_selected()` 호출) +
    `customContextMenuRequested`("목록에서 제거" 메뉴) 신규 추가, 신규 시그널
    `images_removed(list[Path])` — 제거는 목록/상태 캐시에서만 빠지고 원본 파일·
    사이드카는 절대 건드리지 않음(메뉴 문구도 "삭제"가 아니라 "목록에서 제거").
  - `zone_analysis_tab.py`: `_on_select_image()`/`_on_select_folder()`가
    `append=True`로 호출하도록 변경, 기존 `clear_status()` 호출 제거(배치 처리
    상태 배지 보존). `images_removed` 신호에 `_on_images_removed()` 연결 —
    `_results` 캐시에서 제거된 경로를 pop, 현재 로드된 이미지가 삭제 대상이면
    캔버스/도구 활성화 상태/블랍 데이터까지 이미지 로드 실패 시와 동일한 방식으로
    초기화.
  - 공유 위젯이라 추론 탭에도 Delete 키/컨텍스트 메뉴가 동일하게 나타나지만
    의도된 애디티브 확장으로 간주(스펙 판단 그대로).
- **라운드 E**(레시피 관리 + 수동 원 편집, 최대 스코프, 커밋 `3d363e7`):
  - `zone_canvas.py`: `align_centers()`(원 2개 이상일 때만 평균 중심으로 정렬,
    반지름 불변), `wheelEvent()` 오버라이드(원편집 모드 + 선택된 원이 있으면 휠로
    반지름/지름 조절 — 기본 5px, Shift 20px, 없으면 `super().wheelEvent()`로
    기존 줌 유지), `keyPressEvent()`에 방향키 이동 분기(기본 1px, Shift 10px),
    `_begin_edit_gesture()`로 방향키 연타/휠 연속 스크롤을 500ms 디바운스된 "제스처
    1개 = undo 1개"로 묶음(`QTimer` 싱글샷, 연속 입력마다 재시작).
  - **리팩터링**: `zone_analysis_tab.py`에 있던 비공개 `_scale_circles()`를
    `zone_metrics.scale_circles()`(Qt 비의존 순수 함수)로 승격 — `zone_recipe_
    dialog.py`가 같은 함수가 필요해지면서(순환 import 회피 + 중복 제거) 공용
    모듈로 이동. 기존 호출부(`_on_batch_image_inferred`)와 테스트
    (`test_zone_github_13_14.py`의 `_scale_circles` import 경로)도 함께 갱신.
  - `zone_recipe_store.py`(신규): `data/zone_recipes/{안전한 이름}.json` —
    `save_recipe`/`load_recipe`/`list_recipes()`(mtime 내림차순)/`touch_recipe()`.
    "최근" 판정은 파일시스템 mtime 그대로 재사용(별도 "최근 사용 목록" 없음,
    YAGNI). 이름 충돌 시 같은 파일을 덮어쓴다(의도된 동작 — mtime이 "최근"으로
    갱신됨). 모듈 자체에 `__main__` self-check 포함, 단독 실행으로 통과 확인.
  - `zone_recipe_dialog.py`(신규) `ZoneRecipeDialog`: 생성자가
    `(reference_pixmap, ref_size, parent)`를 받아 메인 탭이 이미 들고 있는 미리보기
    픽스맵/원본 크기를 그대로 재사용(새 이미지 로드 없음). 내부 `ZoneCanvas` 1개로
    자동검출(QPixmap→numpy BGR 변환 후 `detect_circles()`, 결과를 `scale_circles()`
    로 픽스맵 스케일→`ref_size`로 보정)/정렬/Undo/레시피 불러오기·저장을 제공.
    "메인 탭에 적용" 버튼은 `circles_changed` 시그널에 연결된 슬롯이
    `len(get_circles()) >= 1`일 때만 활성화 — 원 없이는 이 경로로 빠져나갈 수
    없음(취소는 항상 가능). 오픈 시 `list_recipes()[0]`(최신 mtime)을 자동 로드.
  - `zone_analysis_tab.py`:
    - **활성화 조건 분리(7-2)**: `_on_list_image_selected()`가 이미지 로드에
      성공하면 `_act_circle`과 함께 `_btn_detect`도 즉시 활성화(기존에는 추론
      완료 후에만 활성화됐음 — `detect_circles()`가 원본 이미지만 참조하고
      추론 결과를 전혀 쓰지 않는다는 사실을 스펙 조사에서 재확인했기 때문).
      실패 시(이미지 로드 예외)에만 비활성화. `_setup_target_classes()`에
      남아있던 `_btn_detect.setEnabled(True/False)` 2곳(추론 완료 시 활성화,
      타겟 클래스 없을 때 BUG-031 사유로 비활성화)을 모두 제거 — 더 이상 추론
      결과와 연동되지 않음. 브러시 그리기/지우기/블랍삭제 3종은 기존 그대로
      추론 완료 후에만 활성화(블랍 마스크에 실제로 의존하는 진짜 제약이라 변경
      없음).
    - "원(Zone) 설정..." 버튼을 `_batch_box`(`_mode_combo` 바로 아래)에 추가,
      `_mode_combo.currentIndexChanged`에 `_on_batch_mode_changed()`를 연결해
      "일괄 적용"/"일괄 적용 후 수정" 모드에서만 보이고 "장별 적용"에서는 숨김.
      `_on_open_recipe_dialog()`가 기존 원이 있으면 교체 확인(`QMessageBox.
      question`) 후 `ZoneRecipeDialog`를 열고, 결과를 `scale_circles()`로 현재
      이미지 크기에 맞춰 `self._canvas.set_circles()`에 반영.
    - 우측 원 목록 패널에 "정렬(중심 맞추기)" 버튼 추가, `canvas.align_centers`에
      직접 연결(메인 탭/레시피 팝업 둘 다 같은 `ZoneCanvas` 메서드 재사용).
    - `_on_run()`에 "영역(원) 없음" 확인 가드 추가 — 원이 1개도 없으면
      `QMessageBox.question`으로 진행 여부를 물은 뒤 "예"가 아니면 추론을 중단.
  - **검증**: 변경 파일 전부 `py_compile` 통과. 전체 테스트 스위트(`pytest tests/`,
    `QT_QPA_PLATFORM=offscreen`) **147건 전부 통과**(기존 134건 + 신규
    `tests/test_zone_redesign_2026_10_01.py` 13건) — 신규 테스트는 append/루트
    불일치 폴백/목록 제거(파일 보존 확인)/`align_centers`/휠 지름조절/방향키
    디바운스 undo/레시피 저장·불러오기·스케일/다이얼로그 적용 버튼 게이팅/자동
    로드/활성화 조건 분리/모드별 버튼 가시성까지 커버. **골든패스 1회 수동 실행**
    (ponytail 규칙 — "비trivial 로직은 runnable check를 남긴다"에 따라 offscreen
    스크립트로 구성, `QMessageBox.information/warning/critical`을 no-op으로
    몽키패치해 모달 블로킹 회피): 이미지 열기(append) → `ZoneRecipeDialog` 열기 →
    (빈 PNG라 실제 OpenCV 자동검출은 원을 못 찾아 수동으로 원 2개 세팅,
    "자동검출 호출 자체"는 정상 동작 확인했으나 결과 유무는 이미지 콘텐츠에
    좌우되는 부분이라 수동 대체) → 레시피 저장 → 레시피 목록에서 다시 불러오기
    → "메인 탭에 적용" → 방향키로 원 이동 → "정렬" 버튼 → 가짜 모델/체크포인트 +
    `engine.run_sliding_window` 몽키패치로 추론 실행까지 전 과정 예외 없이 완료.
    `python main.py` 8~10초 기동 확인도 각 라운드마다 반복(예외 없음, GPU 인식
    로그까지 정상 출력).
  - `release.ini` 버전은 지시사항대로 건드리지 않음(배포 단계 일괄 처리 예정).
- **검증 서브에이전트 확인 필요 항목(C/D/E 전체)**: 실제 `python main.py` GUI에서
  수동으로 — 추론 방식 선택 UI가 Zone 탭에서 사라졌는지 + 배치 처리가 sliding
  window로 동작하는지(패치 학습 모델로 실측), 이미지 열기/폴더 열기를 연속으로
  여러 번 실행해 append가 실제로 누적되는지 + Delete 키/우클릭 "목록에서 제거"가
  원본 파일을 지우지 않는지, "원(Zone) 설정..." 팝업에서 실제 자동검출 버튼을
  눌러 진짜 이미지로 원이 검출되는지(이번 라운드는 빈 PNG라 대체 경로로만
  확인), 방향키/휠 조작감이 실제 마우스/키보드로 자연스러운지, "일괄 적용 후
  수정"/"장별 적용" 모드 전환 시 레시피 버튼이 기대대로 숨는지.

## 2026-10-01 — 존 분석 탭 전면 재설계 라운드 F 구현 (A~F 전체 완료)

- 상태: 라운드 F 완료, 이로써 스펙(`docs/specs/zone-tab-redesign-2026-10-01.md`)
  11절 실행 순서 A→B→C→D→E→F 전체 구현 종료 — **검증 에이전트의 독립 확인
  필요**(구현자 자체 확인은 아래 참고). 커밋 `f850e21`.
- `zone_metrics.py`:
  - `max_blob_pixels_by_zone(blob_rows)` 신규(순수 함수) — (이미지파일명, 존이름)
    별 최대 blob 픽셀수 dict. 해당 조합에 blob이 없으면 키 자체가 없음(호출부가
    0으로 렌더링).
  - `export_zone_percentages_to_excel()`의 "zones" 시트에 4번째 열 "최대 blob
    픽셀수" 추가 — `blob_rows is None`(호출부가 애초에 blob 데이터를 안 줌)이면
    공란, `blob_rows`가 주어졌지만 해당 (이미지,존)에 blob이 0개면 `0`으로
    명확히 구분(스펙 명시, 하위 호환을 위해 `None` 분기 유지하되 실제 호출부는
    전부 blob_rows를 넘겨 거의 발생 안 함).
  - `_zone_name_sort_key`를 `zone_name_sort_key()`로 공개 전환(라운드 E의
    `scale_circles` 승격과 동일 패턴) — `zone_batch_result_dialog.py`의 필터
    바(존 토글 버튼 정렬 순서: 중심부→링 N→바깥쪽)가 `pivot_wide_format()`과
    동일한 정렬 기준을 재사용.
- `zone_batch_result_dialog.py` — Long/Wide 두 탭 공통 변경:
  - **그룹화**: Long 탭 렌더링 전에 `rows`를 이미지명 기준으로 정렬(파이썬
    stable sort라 같은 이미지 안의 zone 순서는 원래 순서 유지)한 뒤, 연속된
    같은 이미지 구간을 `QTableWidget.setSpan(start, 0, count, 1)`으로 병합 —
    이미지명 셀은 1회만 표시되지만 zone별 행 자체(원본 데이터)는 그대로 분리
    유지. 사용자(리더)가 디자인 검토 중 추가 요청한 2건 중 1번째, 설계팀 판단
    대로 `QTreeWidget` 전환 대신 `setSpan()` 채택(기존 Excel/클립보드 내보내기가
    이미 플랫 리스트 기반이라 변경 최소화).
  - **필터 바**(2번째 추가 요청): 이미지명 검색 `QLineEdit`(실시간, `textChanged`
    직결 — 디바운스 불필요할 만큼 가벼운 연산) + 존 다중 선택(체크 가능한
    `QPushButton` 토글 그룹 — 존 종류가 적어(보통 2~5개) `QComboBox` 커스텀
    모델보다 단순) + "N / 전체" 카운터 라벨 + 초기화 버튼. `setRowHidden`/
    `setColumnHidden`으로 "표시 행/열"만 걸러내고 `self._rows`/`self._blob_rows`
    (Excel·클립보드 내보내기가 참조하는 원본)는 전혀 건드리지 않음 — 필터는
    "찾아보기" 전용, "내보내기 범위 제한" 아님(스펙·리더 지시 명시, YAGNI로
    비율/픽셀수 임계값 필터는 범위 밖).
  - "클립보드로 복사" 버튼 신규("Excel로 내보내기" 옆) — TSV 포맷(`이미지\t존\t
    타겟 비율(%)\t최대 blob 픽셀수`), 기존 "버튼 1개 = 표 전체 복사" 관례
    (`cuda_diag_dialog.py` 등)를 그대로 따름(셀 범위 선택 등 부분 복사는 범위
    밖).
- `zone_analysis_tab.py`: `_on_export_single()`을 `ZoneBatchResultDialog` 재사용
  으로 단순화 — 기존엔 바로 `QFileDialog.getSaveFileName()`으로 가서 화면에
  아무 것도 안 보여주고 파일부터 저장했는데, 이제 배치 경로와 완전히 동일한
  코드 경로(다이얼로그를 먼저 열어 표로 보여준 뒤 그 안에서 Excel/클립보드
  내보내기)를 탄다 — 단일/배치 중복 로직 제거. 버튼 라벨 "Excel로 내보내기" →
  "결과 분석 보기"(다이얼로그가 Excel+클립보드 둘 다 제공하므로 기존 라벨이
  더 이상 정확하지 않았음). 더 이상 직접 호출하지 않게 된
  `export_zone_percentages_to_excel` import 제거.
- **검증**: 변경 파일 `py_compile` 통과. 전체 테스트 스위트
  (`QT_QPA_PLATFORM=offscreen pytest tests/`) **153건 전부 통과**(라운드 E까지
  147건 + 신규 6건 — `max_blob_pixels_by_zone` 집계, Excel `zones` 시트 4번째
  열 검증(openpyxl로 직접 읽어 셀 값 확인), Long 탭 `setSpan` 그룹화(이미지명
  기준 정렬 후 span 크기 확인), 필터 바 검색/존 토글이 카운터·`isRowHidden`에
  정확히 반영되고 리셋이 원상복구하는지, 클립보드 복사 텍스트에 4번째 열이
  포함되는지, `_on_export_single()`이 실제로 `ZoneBatchResultDialog`를 올바른
  인자로 호출하는지). `python main.py` 8~10초 기동 확인도 예외 없음.
  `release.ini` 버전은 변경하지 않음(배포 단계 일괄 처리 예정).
- **검증 서브에이전트 확인 필요 항목(F)**: 실제 배치 처리/단일 이미지 양쪽에서
  결과 분석 다이얼로그를 열어 — Long 탭에서 같은 이미지의 여러 zone 행이
  실제로 병합돼 보이는지(시각적 확인 필수, 자동 테스트는 `rowSpan()` 값만
  확인했음), 필터 바 체감 반응성(이미지가 많을 때 느려지지 않는지), 클립보드
  복사 결과를 실제로 엑셀/메모장에 붙여넣어 탭 구분이 깨지지 않는지, "결과
  분석 보기" 버튼으로 전환된 단일 이미지 경로가 기존 "Excel로 내보내기"와
  동일한 파일을 생성하는지(회귀 없음 확인).
- 이로써 스펙 11절 표의 A~F 전 라운드(8번 보정 도구는 코드 변경 없는 검증
  전용 항목)가 구현 완료 상태 — `docs/roadmap.md` "전면 재설계" 절 체크박스
  전부 `[x]`로 갱신함. 다음 단계는 검증 에이전트의 독립 재확인(정적 리뷰 +
  실행 확인, 라운드 E/F는 "주요 기능 추가"로 분류돼 골든패스 실 GUI 조작까지
  요청 필요 — CLAUDE.md 검증 수준 기준).

---

## 2026-10-02 — 상/하부 분석 탭 Artifact ↔ 코드 비주얼 조정 (존 분석 탭 에디션 브랜치)

- 상태: 구현 완료 — **검증 에이전트의 독립 확인 필요** (기능 변경 없음, 이번 라운드는
  "주요 기능 추가"가 아니라 순수 비주얼 조정이라 정적 리뷰 + 실행 확인 수준으로 충분,
  리더 지시 그대로).
- 대상 브랜치/경로: `feature/zone-analysis-tab`, 워크트리
  `D:\segmentation model-zone-analysis-tab`. main은 무관.
- 입력 스펙: `docs/specs/zone-tab-ui-reconciliation-2026-10-02.md`(디자인 담당이 실제
  코드를 직접 읽고 파일/줄 번호/코드 스니펫까지 구체적으로 작성) — 9개 항목 + 10절
  작업 순서를 그대로 따랐다.
- 커밋 4개(스펙 10절 순서 그대로, 파일 겹침 적은 순):
  1. `59e136b` — `zone_batch_result_dialog.py`(9번: 1000×700 리사이즈, 중복 "총 N개 행"
     라벨 제거, 필터 바 굵은 라벨, 존 토글 pill 스타일, 탭 라벨 영문 병기, 그룹 경계
     배경색 교대, Long 탭 캡션) + `zone_recipe_dialog.py`(7번: 레시피 영역 `QGroupBox`
     2행 분리 + 캡션, Undo 아이콘 버튼 우측 정렬, 적용 버튼 accent, 하단 활성화 조건
     캡션).
  2. `cf337ad` — `zone_analysis_tab.py`: 체크포인트+추론 바 카드형(`QFrame`)+"자동
     선택됨" 배지+추론방식 고정 안내+Run accent(2번), 편집 툴바를 캔버스 전용 헤더로
     이동 + 정렬 버튼 통합(3번), 좌측 이미지 패널 헤더 "② 이미지 (N)"+아이콘 버튼
     2개(4-a번), "원(Zone) 설정..." 버튼 아이콘+accent(5번), 우측 존 비율을 색상 바
     그래프 커스텀 위젯으로 교체 + "결과 분석 보기" accent(6번), 배치 처리 진행상황
     팝업에 `QElapsedTimer` 기반 ETA + 창 제목(8번).
  3. `46f3def` — `inference_image_list.py`(4-b번, 공유 위젯): 트리 2컬럼화(컬럼0
     Stretch/컬럼1 고정폭 20px) + 상시 보이는 "×" 삭제 아이콘(`mousePressEvent`
     인스턴스 오버라이드로 클릭 감지) — `_remove_selected()`를 `_remove_paths()`로
     리팩터링해 단일/다중 삭제 경로 통합. 추론 탭도 같은 위젯을 쓰므로 함께 영향받음
     (스펙에 "의도된 확장"으로 명시, 추가 결정 불필요).
  4. `d099154` — 신규 `app/widgets/zone_step_indicator.py`(1번, 최우선 — 7단계
     진행 안내, 클릭 전환/잠금 없는 순수 표시용) + `zone_analysis_tab.py` 배선:
     `_ckpt_auto_selected`/`_step6_touched`/`_result_viewed` 상태 플래그, `_compute_step_state()`/
     `_refresh_step_indicator()`/`_mark_step6_touched()` 신규 메서드, 기존 호출부
     (체크포인트 적용/이미지 목록 갱신/원 편집/추론 시작·종료/배치 시작·종료/결과
     분석 팝업 오픈 직전)에 refresh 호출 편승 — 신규 시그널 발명 없음(기존 Undo 버튼
     활성화 패턴과 동일). `tests/test_zone_step_indicator.py` self-check 4개 신규
     추가(초기 상태 current=1/완료 없음, 체크포인트→이미지→원 설정 순서대로 단계가
     올라가는지, 워커 실행 중엔 강제로 5번 강조되는지, 위젯 `set_state()`가 극단값에서
     예외 없이 동작하는지).
- **검증**: 변경 파일 전부 `ast.parse` 구문 통과. 전체 테스트 스위트
  (`QT_QPA_PLATFORM=offscreen pytest tests/`) **157건 전부 통과**(기존 153건 +
  스텝 인디케이터 신규 4건, 회귀 없음). `MainWindow()` 인스턴스화(오프스크린,
  `ZoneAnalysisTab`/`InferenceTab` 포함 전체 탭 생성) 예외 없이 성공 확인.
  `python main.py` 오프스크린 기동도 확인 — 콘솔에 cp949 로케일 관련 `Logging error`
  (이모지/em-dash를 cp949로 인코딩 못 해 `log.info()` 호출이 내부적으로 실패) 다수가
  찍히지만 `app/core/device_info.py`의 기존 로깅 호출(이번 변경과 무관, 환경 콘솔
  codepage 이슈)이 원인이고 logging 모듈이 자체적으로 잡아 앱은 계속 정상 진행한다 —
  이번 라운드가 만든 회귀 아님. `release.ini` 버전은 지시대로 건드리지 않음.
- **검증 서브에이전트 확인 필요 항목**: 실제 GUI로 Zone(상/하부 분석) 탭을 열어
  Artifact 대비 레이아웃이 실제로 맞아떨어지는지 시각 확인(스텝 인디케이터 색상
  전환, 체크포인트 카드, 캔버스 헤더 툴바, 좌측 삭제 아이콘, 우측 색상 바, 레시피/
  결과 분석/진행상황 팝업 3종), 공유 위젯 변경(4-b)이 추론 탭 이미지 목록에서도
  정상 동작하는지(삭제 아이콘 클릭 시 실제로 항목이 빠지는지, 트리 컬럼 폭이
  어색하지 않은지) 가볍게 확인.
- 스펙 11절의 "의도적으로 Artifact와 다르게 둔 것" 3건(썸네일 실제 디코딩 스킵,
  결과 테이블 그룹 경계를 배경색 교대로 구현, 체크포인트 버튼 문구 유지)은 스펙에서
  이미 저위험으로 확정해 그대로 따랐고 추가 확인 요청하지 않음.
- 커밋 해시: `59e136b`, `cf337ad`, `46f3def`, `d099154`. push는 하지 않음(리더가
  검증 확인 후 처리 예정).

## 2026-10-03 — 상/하부 분석 탭 실사용 피드백 8건 수정 (존 분석 탭 에디션 브랜치)

- 상태: 구현 완료 — **검증 에이전트의 확인 필요**(아래는 구현자 자체 확인, 독립
  재검증은 아직 이루어지지 않음).
- 대상 브랜치/경로: `feature/zone-analysis-tab`, 워크트리 `D:\segmentation model-zone-analysis-tab`.
- 스펙: `docs/specs/zone-tab-fixes-2026-10-03.md`(기획·디자인 확인 완료 상태로 전달받음,
  "디자인 확인(2026-10-03)" 하위 절을 최종안으로 그대로 따름). 스펙의 "실행 순서 제안"
  (1→2→6→5→3→7→4→8) 그대로 진행.
- **1번(버그, 최우선)**: `_on_batch_image_inferred()`에 `self._results[path] = result`
  한 줄 추가 — `_on_inference_result()`와 동일하게 캐시해야 배치 처리 후 다른 이미지로
  전환해도 우측 존 비율 패널/AI 블랍 오버레이가 복원된다. 커밋 `0c56634`.
- **2번**: `inference_image_list.py`를 2컬럼(+상시 × 아이콘)에서 1컬럼으로 원복,
  `_attach_delete_icon()`과 호출부 4곳 제거. 우클릭 "목록에서 제거"/Delete 키는 그대로
  유지(손대지 않음). 커밋 `c03f53d`.
- **6번**: `zone_canvas.wheelEvent()`에 `AltModifier` 조건 추가 — Alt+휠만 지름 조절,
  그 외(Shift 단독 포함)는 항상 화면 줌으로 동작을 뒤집었다. 캔버스 헤더에 조작법 안내
  캡션("휠: 화면 줌 · Alt+휠: 선택한 원 지름 조절") 상시 표시 추가. 커밋 `fa3d4c9`.
- **5번**: `zone_canvas._CircleItem`/`zone_metrics.Circle`에 `name: str | None = None`
  필드 추가(역호환 `*rest` 언패킹 — 기존 3/4요소 호출부 전부 그대로 동작). 캔버스
  우클릭 메뉴에 "이름 변경..." 추가(`_prompt_name_change`) — 레시피 다이얼로그와 메인
  탭이 같은 `ZoneCanvas`를 임베딩하므로 한 곳 수정으로 양쪽 다 적용됨.
  `zones_from_circles()`가 지정된 이름을 우선 사용("바깥쪽"은 커스터마이즈 범위 밖,
  스펙 명시). 부수 수정: `pivot_wide_format()`/`zone_batch_result_dialog` 필터 바가
  `set()`으로 존 이름을 모으던 부분을 순서보존 `dict` 기반으로 교체 — 동일 정렬 버킷
  내 동점 처리가 해시 랜덤화에 흔들리던 비결정성 제거. `zone_metrics.py` self-check에
  이름 오버라이드 검증 추가. `get_circles()` 등 튜플 형태가 3→4/4→5요소로 바뀌어
  기존 zone 테스트 다수를 함께 갱신(아래 "테스트 변경" 참고). 커밋 `f48e552`.
- **3번**: `_on_run()`/`_on_inference_result()`에 배치 경로(`_on_batch_progress()`)와
  동일한 `QElapsedTimer` 기반 ETA 계산 패턴 적용 — 디자인 확인(A)안대로 바 폭(110px)은
  그대로 유지하고 퍼센트만 `"%p%"` 포맷으로 상시 표시, 예상 남은 시간은 툴팁으로 노출
  (폭 확장은 타겟클래스 콤보와 겹칠 때 줄바꿈/잘림 위험이 있어 기각됨, 스펙 명시). 커밋
  `12fbe96`.
- **7번**: `_circle_list`에 우클릭 "삭제" 컨텍스트 메뉴 추가 — 2번에서 되돌린 "상시
  아이콘" 패턴을 반복하지 않도록 우클릭만 지원, 신규 삭제 로직 없이 기존
  `ZoneCanvas.remove_selected()` 재사용(선택 동기화 후 호출). 커밋 `af77c53`.
- **4번**: 우측 존 비율 패널에 최대 blob 픽셀수 표시 — 기존 `_compute_zone_blob_rows()`/
  `max_blob_pixels_by_zone()` 재사용(신규 core 함수 없음). 디자인 확인대로 완전히 새
  줄을 추가하지 않고 색상바와 같은 행에 배치, 행 높이 `QSize(0, 48)`. 커밋 `7820b72`.
- **8번(마지막, 1·5번 의존)**: 우측 패널에 "전체 결과 보기" 버튼 신설
  (`_btn_export_single`은 "현재 이미지 결과 보기"로 개명) — 이번 세션에서 추론을 실행한
  이미지만 집계(AI 마스크는 세션 메모리 전용이라 과거 세션/미추론 이미지는 재추론 없이
  복원 불가, 자동 재추론 트리거는 하지 않음 — YAGNI). 버튼 위치는 디자인 확인대로 좌측
  그룹박스가 아니라 우측 패널(`_btn_export_single` 바로 아래)에 배치. `_on_batch_image_inferred()`의
  zone/blob 계산 핵심을 순수 함수 `_compute_zone_rows()`(모듈 레벨)로 추출해 배치
  처리/전체 보기가 공유하도록 리팩터(동작 변화 없음). `ZoneBatchResultDialog` Wide
  탭에만 열 정렬 활성화(Long 탭은 이미지별 그룹화 목적과 상충해 비채택, 디자인 확인
  명시) — 퍼센티지 열이 문자열 사전순이 아니라 크기순 정렬되도록
  `_NumericTableWidgetItem`으로 `__lt__` 재정의. **구현 중 추가로 발견한 버그**: Wide
  탭 정렬을 켜면 행 물리 순서가 바뀌는데 기존 필터 바(`_apply_filter()`)는 생성 시점의
  고정 인덱스(`self._wide_images`)로 행을 숨겼다 — 정렬 후 필터가 엉뚱한 행을 가리킬
  뻔한 문제라, 실제 셀 텍스트를 매번 읽도록 수정. `_compute_zone_rows()` 자체는
  `tests/test_zone_batch_worker.py`에 순수 함수 단위 테스트 2개 추가. 커밋 `10ec15d`.
- **테스트 변경(5번 데이터 모델 변경의 자연스러운 귀결)**: `get_circles()`/
  `circles_with_ids()`/`dialog.result_circles()` 등의 튜플 길이가 늘어나(이름 필드
  추가) 기존 zone 테스트 다수(`test_zone_github_13_14.py`, `test_zone_redesign_2026_10_01.py`,
  `test_zone_state_persistence.py`, `test_zone_batch_worker.py`)의 언패킹/비교 구문을
  갱신. 6번(Alt+휠) 동작 변경에 맞춰 `test_wheel_resizes_selected_circle_and_zooms_when_none_selected`도
  `test_alt_wheel_resizes_selected_circle_plain_wheel_always_zooms`로 재작성(일반 휠=줌,
  Alt+휠=지름 조절 양쪽 다 검증).
- 검증: `QT_QPA_PLATFORM=offscreen build/venv/Scripts/python.exe -m pytest tests/`
  157→159개 전부 통과(5번 커밋 시점 157개, 8번 커밋에서 자가진단 2개 추가해 159개).
  각 커밋 전후로 `python main.py`(offscreen) 기동 확인 — 예외 없이 정상 기동
  (cuDNN/CUDA 정보 로그의 cp949 인코딩 경고는 기존부터 있던 콘솔 인코딩 이슈로 이번
  변경과 무관). 1번 버그의 실제 GUI 재현 체크리스트(이미지 2~3장 → 추론 → 레시피 →
  일괄 처리 → 이미지 전환 → 패널 복원 확인)는 수행하지 않음 — **검증 에이전트가 골든
  패스로 확인 필요**.
- `release.ini` 버전은 건드리지 않음(배포는 이후 별도 라운드). push는 하지 않음
  (리더가 검증 확인 후 처리 예정).
- 커밋 해시(순서대로): `0c56634`, `c03f53d`, `fa3d4c9`, `f48e552`, `12fbe96`, `af77c53`,
  `7820b72`, `10ec15d`.

## 2026-10-03 — BUG-036(P0) "전체 결과 보기" 크래시 수정 (존 분석 탭 에디션 브랜치)

- 상태: 구현 완료 — **검증 에이전트의 독립 재검증 필요**(8번 항목만, 1~7번은 이미
  실 GUI 골든패스 통과 완료로 재검증 불필요하다고 리더가 전달함).
- 대상 브랜치/경로: `feature/zone-analysis-tab`, 워크트리 `D:\segmentation model-zone-analysis-tab`.
- 배경: 검증 에이전트가 8번("전체 결과 보기") 골든패스 검증 중 P0 크래시를 발견해
  `QA.md` BUG-036으로 등록(재현 스크립트 포함). 근본 원인은 검증 에이전트가 이미 정확히
  진단: `_on_view_all_results()`가 비활성 이미지의 원(circle)을 사이드카
  (`zstate.load_state(path)["circles"]`)에서 읽을 때, `ZoneCanvas.get_state()`/
  `_on_batch_image_inferred()`가 저장하는 **id-prefixed 5-튜플**
  `(id, cx, cy, r, name)`을 `_compute_zone_rows()`가 기대하는 **4-튜플**
  `(cx, cy, r, name)`(`self._canvas.get_circles()`와 동일한 활성 이미지 스키마) 그대로
  넘겨 `cx, cy, r, *rest = (id, cx, cy, r, name)`로 잘못 언패킹됐다 — `cx=id`,
  `cy=실제cx`, `r=실제cy`, `name=실제r`(zone 이름 자리에 반지름 float)이 되어
  `zone_name_sort_key()`의 `re.search(r"\d+", name)`이 `TypeError`로 다이얼로그 생성
  자체를 크래시시킴. 2장 이상 처리하는 핵심 시나리오에서 100% 결정적 재현.
- 수정: 검증 에이전트가 제안한 2개 방향 중 **1안(호출부에서 id 슬라이스)** 채택 —
  `_on_view_all_results()`의 비활성 이미지 분기에서 `previous["circles"]`를
  `[c[1:] for c in ...]`로 슬라이스해 id를 제거, `get_circles()`와 동일한 4-튜플로
  맞췄다. `_compute_zone_rows()`/사이드카 스키마 자체는 건드리지 않아 diff 최소.
- **다른 호출부 점검(리더 요청)**: `grep`으로 "circles" 딕셔너리 키를 쓰는 모든
  위치(`zone_canvas.py`/`zone_state_store.py`/`zone_recipe_store.py`/
  `zone_recipe_dialog.py`/`zone_analysis_tab.py`)를 전수 확인 — `_on_batch_image_inferred()`
  등 다른 호출부는 sidecar "circles"를 직접 재사용하지 않고 매번 새 원 목록
  (`scale_circles()`/`detect_circles()` 결과)을 조립해 넘기므로 동일 유형의 id 혼입
  버그가 없음을 확인. `zone_recipe_store.py`(레시피 저장소)는 애초에 id를 저장하지
  않는 별도 스키마(4-튜플)라 혼동 소지가 다름을 재확인. **추가 발견 없음**.
- 회귀 테스트: `tests/test_zone_batch_worker.py::test_view_all_results_with_inactive_image_sidecar_does_not_crash`
  추가 — 비활성 이미지가 섞인 "전체 결과 보기"를 **실제** `ZoneBatchResultDialog`
  (모달 `exec()`만 no-op 서브클래스로 막음, `_build_filter_bar()`가 실행되는 생성
  경로는 그대로 유지)로 끝까지 생성해 재현을 faithful하게 검증. **sanity check**:
  수정 전 코드(`git stash`로 일시 되돌림)로 재실행하면 리더가 보고한 것과 정확히
  동일한 `TypeError: expected string or bytes-like object, got 'float'`가
  `app/widgets/zone_batch_result_dialog.py:107`(`_build_filter_bar`)→
  `app/core/zone_metrics.py:214`(`zone_name_sort_key`)에서 재현됨을 확인 — 양방향
  (고장/정상)으로 테스트의 유효성을 직접 검증했다.
- 검증: `QT_QPA_PLATFORM=offscreen build/venv/Scripts/python.exe -m pytest tests/`
  160개 전부 통과(기존 159 + 회귀 테스트 1). `python main.py`(offscreen) 정상 기동
  확인(예외 없음).
- `release.ini` 버전 미변경. push 안 함(리더 확인 후 처리). `QA.md` BUG-036을
  Open에서 Closed로 이동하고 근본원인/해결방법 기록 완료.

## 2026-10-07 — R-PERF-1: 상/하부 분석 탭 이미지 선택 딜레이 캐시 (검증대기)

- 작업 디렉토리: `D:\segmentation model-zone-analysis-tab`
  (`feature/zone-analysis-tab` 전용 워크트리).
- 스펙: `docs/specs/zone-batch-and-selection-responsiveness-2026-10-07.md` "문제 1 /
  R-PERF-1" 절(R-PERF-2는 이번 라운드 범위 밖, 손대지 않음).
- 원인: `_on_target_changed()`가 캐시된 이미지를 재선택할 때마다
  `engine.refilter()`(디스크 재디코딩 포함)와 `compute_blob_labels()`(cv2
  connected-components)를 매번 처음부터 재계산 — 같은 타겟 클래스/threshold로
  같은 이미지를 재방문해도 동일 계산을 반복.
- 수정(`app/tabs/zone_analysis_tab.py`, 스펙 "설계" 절 코드 스케치 그대로 적용):
  - `__init__`에 `self._target_cache: dict[Path, tuple[tuple, InferenceResult,
    np.ndarray, list]] = {}` 추가 — 키는 이미지 경로, 값은
    `((target_cid, min_confidence, min_pixel_size), 리필터링된 InferenceResult,
    blob_labels, blob_stats)`.
  - `_on_target_changed()` — `cache_key = (cid, min_confidence, min_pixel_size)`
    계산 후 `self._target_cache.get(self._image_path)`로 조회. 캐시 히트
    (`cached[0] == cache_key`) 시 `engine.refilter`/`compute_blob_labels` 호출을
    스킵하고 캐시된 `(result, labels, stats)`를 그대로 재사용, 미스 시 기존처럼
    계산 후 `self._target_cache[self._image_path] = (cache_key, result, labels,
    stats)`로 저장. 이후 `self._last_result = result`, `_show_overlay_state()`,
    `set_blob_data(labels, stats)`, `_recompute_zones()` 등은 변경 없음.
  - 캐시 무효화: `_on_run()`의 `self._results.clear()` 바로 옆에
    `self._target_cache.clear()` 추가(새 추론 세션 시작 시 전체 캐시 폐기).
    `_on_images_removed()`의 `self._results.pop(p, None)` 옆에
    `self._target_cache.pop(p, None)` 추가(이미지 삭제 시 해당 캐시 제거).
  - `self._last_result.raw_class_map`/`.confidence_map`은 캐시 로직이 건드리지
    않음(`_on_list_image_selected()`가 `self._results.get(path)`로 이미 세팅해둔
    raw 결과를 그대로 입력 소스로 사용) — 스펙이 명시한 제약 그대로 준수.
- 검증: `C:\Users\Feel\AppData\Local\Python\bin\python.exe -c "import
  app.tabs.zone_analysis_tab"` 임포트 오류 없음. 관련 zone 테스트 6개 파일
  (`test_zone_batch_worker.py`, `test_zone_edit_toolbar.py`,
  `test_zone_github_13_14.py`, `test_zone_redesign_2026_10_01.py`,
  `test_zone_state_persistence.py`, `test_zone_step_indicator.py`) 전부 49개
  통과(`pytest -q`). 캐시 로직에 대한 전용 단위 테스트는 신규 추가하지 않음 —
  기존 49개 전체 통과로 회귀 없음을 확인했고, 캐시 히트/미스 자체는 스펙의
  검증 시나리오(같은 이미지 재클릭, A→B→A 왕복 등)가 검증 에이전트 몫으로
  명시돼 있어 중복 작성하지 않음(YAGNI) — 다만 비결정적(wall-clock) 체감
  딜레이 측정은 구현 단계에서 확인하지 않았으므로 검증 에이전트가 실측해야 함.
- `release.ini` zone 버전 1.5.1 → 1.5.2(PATCH, 1.5.1은 이미 태깅/릴리즈된 버전)로
  올리고 `docs/CHANGELOG.md`에 `[zone-v1.5.2] 2026-10-07` 항목 추가.
  `scripts/generate_version_info.py` 실행해 메타데이터 생성 확인("Generated
  release metadata for 1.5.2", 오류 없음).
- 커밋: `fix: 상/하부 분석 탭 이미지 재선택 시 refilter/blob 계산 캐싱 (R-PERF-1)`
  (해시는 아래 참고). push 안 함(리더가 사용자 확인 후 처리).
- **상태: 검증대기** — 기능적으로는 캐시 미스 시 동작이 수정 전과 100% 동일함을
  코드 레벨로 확인했으나, 실제 체감 지연 개선 여부·BUG-028/F키 토글 회귀 여부는
  검증 에이전트의 실행 확인이 필요함. R-PERF-2(배치 응답없음, 같은 파일의 다른
  함수 영역)는 이번 라운드에서 전혀 건드리지 않았음.
- 커밋 해시: `e4f4252`(코드+회귀 테스트), `9b87efa`(QA.md Closed 이동).

## 2026-10-07 — R-PERF-2: 상/하부 분석 탭 일괄 처리 응답없음 — 후처리 전용 QThread 분리 (검증대기)

- 작업 디렉토리: `D:\segmentation model-zone-analysis-tab`
  (`feature/zone-analysis-tab` 전용 워크트리).
- 스펙: `docs/specs/zone-batch-and-selection-responsiveness-2026-10-07.md` "문제 2 /
  R-PERF-2" 절. R-PERF-1(이미지 선택 캐시, 커밋 `5c6d1f9`)은 이번 라운드에서
  건드리지 않음 — `__init__`의 `self._target_cache` 및 관련 로직 무변경 확인.
- 원인: `_ZoneBatchWorker`(QThread, CUDA 추론 전용 — BUG-030 수정으로 이미 격리됨)의
  `image_inferred` 시그널을 받는 메인 스레드 슬롯 `_on_batch_image_inferred()`가
  이미지 1장당 cv2/numpy 존·블랍 후처리(`_compute_zone_rows()` =
  `compute_blob_labels`+`zones_from_circles`+`zone_stats`+`zone_blob_stats`)와
  사이드카 저장을 동기(메인 스레드 블로킹)로 수행 — 대형 이미지·다수 블랍이 섞이면
  단일 블로킹 구간이 수백 ms~1초 이상으로 길어져 Windows가 "응답 없음"으로 표시.
- 수정(`app/tabs/zone_analysis_tab.py` 단독, 스펙 "설계" 절 그대로 적용):
  - 신규 클래스 `_ZoneBatchPostWorker(QThread)` 추가(`_ZoneBatchWorker` 바로
    아래) — `queue.Queue` 기반 producer-consumer. `enqueue(path, result, done,
    total)`/`close()`(sentinel `None`)/`run()`(큐에서 꺼내 기존
    `_on_batch_image_inferred()` 본문을 그대로 실행 — per_image 모드 재디코딩+
    `detect_circles`, `zstate.load_state`, `_compute_zone_rows()`,
    `zstate.save_state()`). CUDA(`engine.prepare_inference`/
    `run_sliding_window`)를 절대 호출하지 않음 — BUG-030 트리거("다른 스레드의
    실 CUDA 추론 직후 같은 스레드에서 cv2 후처리")가 성립하려면 같은 스레드에
    CUDA와 cv2가 공존해야 하는데, 이 워커는 CUDA 호출 코드 자체가 없어 그 조합이
    원천적으로 불가능.
  - `_on_batch_process()` — `_ZoneBatchWorker`와 `_ZoneBatchPostWorker` 둘 다
    생성해 둘 다 `.start()`. `_ZoneBatchWorker.image_inferred`는 무거운 계산 대신
    가벼운 중계 슬롯 `_on_batch_image_ready()`(= `self._post_worker.enqueue(...)`
    한 줄, 즉시 반환)에 연결. `_ZoneBatchWorker.finished`는
    `self._post_worker.close`에 연결(CUDA 종료 알림, 큐에 남은 항목은 계속 처리).
  - `_ZoneBatchPostWorker.row_computed`(path, result, rows, blob_rows, done,
    total) → 메인 스레드의 축소판 슬롯 `_on_batch_row_computed()`(기존
    `_on_batch_image_inferred()`에서 UI 갱신 부분만 남김 — `self._results[path]=
    result`, `self._batch_rows.extend(rows)`, `self._img_list.set_item_status`,
    진행률 다이얼로그 갱신). `_ZoneBatchPostWorker.progress`(에러/"원 없음")는
    기존 `_on_batch_progress`를 그대로 재사용(시그니처 동일).
  - `_on_batch_finished()` 트리거를 `_ZoneBatchWorker.finished`가 아니라
    `_ZoneBatchPostWorker.finished`로 변경(CUDA가 먼저 끝나도 cv2 큐가 남아있을
    수 있으므로, 더 늦게 끝나는 쪽 기준으로 최종 결과를 열어야 _batch_rows/
    _batch_blob_rows 누락이 없음).
  - 취소: `QProgressDialog.canceled`를 두 워커의 `requestInterruption` 모두에
    연결(`self._post_worker.requestInterruption` 추가).
  - `__init__`의 `_batch_mode`/`_batch_circles_ref`/`_batch_ref_size`/
    `_batch_sensitivity`/`_batch_target_cid` 필드는 더 이상 메인 스레드 self에
    보관할 필요가 없어졌음(생성자 인자로 `_ZoneBatchPostWorker`에 직접 전달) —
    죽은 상태라 제거(YAGNI). `self._post_worker` 필드 신규 추가, 스텝 인디케이터
    readiness 가드(`_compute_step_state`)에도 `self._post_worker is not None`
    조건 추가.
- BUG-030 재발 가능성 판단(코드 구조 검토 기준, 실측은 검증 에이전트 몫):
  **재발 조건 불성립**. BUG-030의 결정적 트리거는 QA.md에 "다른 스레드의 실
  CUDA 추론 직후 같은 스레드 안에서 cv2 후처리"로 명확히 좁혀져 있고, 이는 "CUDA
  호출과 cv2 호출이 같은 스레드에 있는가"가 조건이다. `_ZoneBatchPostWorker`는
  `engine.prepare_inference`/`run_sliding_window`를 import조차 호출하지 않고
  오직 `detect_circles`/`_compute_zone_rows`/`zstate.*`(순수 cv2/numpy/디스크
  I/O)만 수행하므로, 이 스레드 안에는 CUDA 호출이 전혀 존재하지 않아 트리거 조합
  자체가 성립할 수 없다. 단위 테스트
  `test_post_worker_never_calls_cuda_inference`에서 `engine.prepare_inference`/
  `engine.run_sliding_window`를 호출 즉시 `AssertionError`를 던지도록 바꿔
  `_ZoneBatchPostWorker.run()`을 실행해도 호출되지 않음을 직접 증명했다.
- 테스트: `tests/test_zone_batch_worker.py`를 2-워커 구조에 맞게 전면 갱신 —
  `_batch_tab()` 헬퍼를 `_post_worker()`(`_ZoneBatchPostWorker`를 `.start()` 없이
  직접 생성해 `run()`을 동기 호출)로 교체, `_on_batch_image_inferred()`를 직접
  호출하던 테스트 전부 `_ZoneBatchPostWorker.enqueue()+close()+run()` 패턴으로
  이전. 신규: `test_post_worker_never_calls_cuda_inference`(BUG-030 안전성 증명),
  `test_post_worker_persists_every_mode_and_computes_rows`,
  `test_post_worker_stops_immediately_when_interruption_already_requested`
  (`QThread.requestInterruption()`이 `.start()` 전에는 no-op이라는 Qt 동작을
  확인하고 실제 `.start()`+큐 블로킹 상태에서 interruption을 검증하도록 설계).
  `test_golden_path_button_click_reports_progress_error_and_opens_dialog`는
  CUDA 워커 `wait()` 후 cv2 워커 종료(= `tab._post_worker is None`)를 이벤트
  루프 펌핑(`QTest.qWait`)으로 기다리도록 수정(`post_worker.wait()`를 이벤트
  루프 펌핑 없이 바로 부르면 `batch_worker.finished → post_worker.close()`의
  큐드 크로스스레드 시그널이 전달되지 않아 교착될 수 있음을 확인하고 회피).
  `pytest tests/test_zone_batch_worker.py` 12개 전부 통과. 추가로
  `tests/test_zone_state_persistence.py`/`test_zone_edit_toolbar.py`/
  `test_zone_github_13_14.py`/`test_zone_redesign_2026_10_01.py`/
  `test_zone_step_indicator.py`까지 포함해 `pytest tests/ -k zone` 52개 전부
  통과(deselected 110). `python -c "import app.tabs.zone_analysis_tab"` 임포트
  오류 없음.
- `release.ini` 버전: R-PERF-1이 이미 1.5.2로 올렸고 아직 태그(`zone-v1.5.2`)되지
  않은 미배포 버전이라 같은 버전에 포함(추가 PATCH 상향 불필요) —
  `docs/CHANGELOG.md`의 기존 `[zone-v1.5.2]` 항목에 R-PERF-2 수정 내역을
  append로 추가. `scripts/generate_version_info.py` 실행 확인
  ("Generated release metadata for 1.5.2", 오류 없음).
- 커밋: `fix: 상/하부 분석 탭 일괄 처리 간헐적 응답없음 수정 (R-PERF-2)`
  (해시 `243668e`). push 안 함(리더가 사용자 확인 후 처리).
- **상태: 검증대기** — 코드 레벨로는 BUG-030 트리거 조건(CUDA·cv2 동일 스레드)이
  성립하지 않음을 확인했으나, 실 GPU 환경에서의 크래시 미재현 확인(스펙 검증
  시나리오 16번, `repro_batch_real_platform.py` 활용), 실제 대량(50장+) 배치에서
  최대 블로킹 구간 200ms 이내 실측, 취소 버튼 실제 클릭 타이밍별 동작, 큐 깊이/
  메모리 관찰 등은 검증 에이전트의 실행 확인이 필요함.

## 2026-10-07 — BUG-037/038(취소-재시작 레이스)/BUG-039(_target_cache 상한) 수정

- 범위: 검증 에이전트가 R-PERF-2(`243668e`) 2-워커 분리 직후 실 GPU+실데이터로 발견한
  회귀 2건(BUG-037/038) + R-PERF-1(`5c6d1f9`)이 남긴 메모리 이슈(BUG-039).
- BUG-037: `_on_batch_image_ready()`/`_on_batch_row_computed()`/`_on_batch_progress()`에
  `self.sender()`가 현재 활성 `self._batch_worker`/`self._post_worker`와 같은지 확인하는
  가드를 추가 — 취소 직후 재시작으로 이미 새 워커 인스턴스로 교체됐는데, 아직 살아
  있던 옛 CUDA 워커가 늦게 보내는 지연 신호를 더는 새 배치에 섞지 않는다.
- BUG-038: `ZoneAnalysisTab`에 이번 배치의 대상 목록(`_batch_targets`)과 상태가
  "done"/"error"로 확정된 경로 집합(`_batch_completed`)을 추가하고, `_on_batch_finished()`
  에서 그 차집합(취소 시점까지 "processing"으로 남은 이미지)을 기존 상태값
  `"pending"`으로 리셋 — 새 상태값은 만들지 않음(기존 `inference_image_list.py`
  상태 종류 재사용).
- BUG-039: `_target_cache`를 `dict`에서 `collections.OrderedDict`로 변경 — 캐시 적중
  시 `move_to_end()`, 신규 삽입 시 상한(`_TARGET_CACHE_MAX=20`, 고정값) 초과하면
  `popitem(last=False)`로 가장 오래된 항목 제거(진짜 LRU, 2~3줄 수준).
- **재현→수정 확인**: 검증 에이전트가 scratchpad에 남긴 재현 자산(`harness.py`,
  `s_race.py`, `s_cancel.py`)을 그대로 재사용. `git stash`로 수정을 되돌린 버그 있는
  코드에서 실 GPU(RTX 5060)+실 체크포인트(`학습1_best.pt`)+5472×3648 BMP 15장으로
  `s_race.py b big apply_all` 실행 → 보고된 것과 동일하게 `duplicate(image,zone)=3`
  (이미지 `b_08.bmp` 중복) 재현 확인, `s_cancel.py b big apply_all`로 취소 후 상태를
  조회해 `b_02`~`b_08` 7장이 `processing`으로 영구히 남는 것도 재현 확인. `git stash
  pop`으로 수정 복원 후 동일 시나리오 재실행 → `duplicate=0`, 모든 미완료 대상이
  `pending`으로 리셋됨을 확인. BUG-039는 신규 스크립트(`s_cache_cap.py`)로 60장을
  순회한 뒤 `len(tab._target_cache) == 20`(상한 고정)이고 가장 최근 방문 이미지가
  LRU 끝에 남아있음을 확인.
- **회귀 테스트**: `tests/test_zone_batch_worker.py`에 4건 추가 —
  `test_stale_batch_worker_image_inferred_signal_is_ignored`,
  `test_stale_post_worker_row_computed_signal_is_ignored`,
  `test_cancel_resets_lingering_processing_icons_to_pending`,
  `test_target_cache_is_lru_capped`. `pytest tests/ -k zone` 56개, `pytest tests/`
  전체 166개 전부 통과. `python -m py_compile app/tabs/zone_analysis_tab.py` 통과.
- `release.ini`: `zone-v1.5.2`가 아직 태그되지 않은 미배포 버전이라 같은 버전에
  포함(추가 PATCH 상향 불필요) — `docs/CHANGELOG.md`의 기존 `[zone-v1.5.2]` 항목에
  이번 수정 내역을 append로 추가.
- `QA.md`에서 BUG-037/038/039를 Closed Issues로 전환(근본원인/해결방법/재현 스크립트
  기록), Open Issues 표에서 제거. BUG-040(이미지 선택 딜레이 잔여분)은 이번 범위
  밖이라 Open 유지.
- 커밋: `fix: 일괄 처리 취소/재시작 레이스(BUG-037/038) + _target_cache LRU 상한(BUG-039)`
  (해시 `a736334`). push 안 함(리더가 사용자 확인 후 처리).
- **상태: 검증대기** — 재현 스크립트로 수정 전/후 비교는 직접 확인했으나, 독립
  검증 에이전트가 같은 재현 자산 또는 별도 시나리오로 다시 확인하기 전까지는
  완료로 보지 않는다.

## 2026-10-07 — BUG-040 존 분석 탭 이미지 선택(캐시 적중) 잔여 지연 추가 개선

- 상태: 구현 완료, **검증대기**(leader 요청 — `_target_cache` 적중 상태에서도 느린
  잔여 지연을 verifier가 cProfile로 특정해둔 3가지 원인에 전부 조치).
- 코드 변경 전, `app/tabs/zone_analysis_tab.py`에서 호출 흐름을 먼저 추적:
  `_on_list_image_selected()` → `_setup_target_classes()`(결과 있으면) →
  `_on_target_changed()`(캐시 적중 분기 포함) → `_recompute_zones()` 1회, 그 뒤
  `zstate.load_state(path)`가 사이드카를 찾으면 `self._canvas.set_state(cached)`를
  호출 — `ZoneCanvas.set_state()`가 `circles_changed`/`circles_committed`를 emit하고
  `circles_committed`는 `_recompute_zones`에 connect돼 있어 **같은 선택 흐름에서
  `_recompute_zones()`가 2회** 실행됨을 확인(1차는 복원 전 원 상태 기준이라 결과가
  바로 버려짐). `clear_circles()`(사이드카 없는 경우)도 같은 시그널을 emit.
- 조치 A(중복 호출 제거): `__init__`에 `self._suppress_recompute = False` 추가,
  `_recompute_zones()` 맨 앞에 가드 추가. `_on_list_image_selected()`에서
  `_setup_target_classes()` 호출을 `try/finally`로 감싸 호출 중엔 플래그를 True로
  — 뒤따르는 `set_state()`/`clear_circles()`의 `circles_committed` emit이 트리거하는
  마지막 1회만 실제로 계산된다(최종 표시 결과는 기존과 동일, 중간 1회만 스킵).
- 조치 B(zones_from_circles 공유): 신규 헬퍼 `_current_zones()`(원/추론결과/
  타겟클래스 전제조건 체크 + `zones_from_circles()` 1회 호출)를 추가하고
  `_compute_zone_percentages()`/`_compute_zone_blob_rows()`에 선택적 `zones` 인자를
  추가(기본값 `None`이면 내부에서 `_current_zones()` 호출 — 기존 단독 호출부는
  그대로 동작, 하위호환). `_recompute_zones()`와 `_on_export_single()`(둘 다
  두 함수를 연달아 호출하던 지점) 양쪽에서 `zones = self._current_zones()`를 먼저
  계산해 두 함수에 전달 — 1회 재계산당 `zones_from_circles()` 호출이 2회(함수 2개)
  × 중복 트리거 2회 = 4회였던 것이 1회로 줄어든다.
- 조치 C: `_setup_target_classes()`의
  `set(int(i) for i in result.raw_class_map.ravel().tolist() if i != 0)`를
  `[int(i) for i in np.unique(result.raw_class_map) if i != 0]`로 교체(`np.unique`가
  이미 정렬된 결과를 반환해 `sorted()`도 불필요해짐).
- `_ZoneBatchPostWorker`/`_compute_zone_rows`(배치 처리 경로)는 이번 수정과
  무관하게 그대로 — grep으로 확인한 결과 `_current_zones()`/시그니처가 바뀐
  `_compute_zone_percentages()`/`_compute_zone_blob_rows()`를 호출하지 않고 별도
  모듈 함수 `_compute_zone_rows()`가 `zones_from_circles()`를 직접(이미 1회만)
  호출한다 — 영향 없음을 확인.
- **계측**: 실 체크포인트가 이 워크트리에 없어(`projects/nok/checkpoints` 비어
  있음), 실 GPU 환경에서 verifier가 쓴 것과 동일한 캐시 적중 분기를 합성
  `InferenceResult`(5472×3648, `raw_class_map`/`confidence_map`/`class_map`
  직접 구성)와 사이드카(원 6개)로 재현하는 프로파일링 스크립트를
  (`C:\Users\Feel\AppData\Local\Temp\claude\...\scratchpad\profile_bug040.py`,
  세션 스크래치패드)로 작성 — 1차 선택(cold, 캐시 채움) 후 2차 선택(캐시 적중)만
  `cProfile`/`time.perf_counter`로 측정. `git stash`로 수정 전/후 코드를 전환해
  같은 하드웨어·같은 합성 입력으로 비교:
  - 수정 전: 2차 선택 평균 **1795.7ms**(`_recompute_zones` 2회 모두 실제 계산,
    `zones_from_circles`→`disk_mask` 24회 호출, `_setup_target_classes` 0.939s).
  - 수정 후: 2차 선택 평균 **749.8ms**(`_recompute_zones`는 ncalls=2이지만 실질
    계산은 1회만, `disk_mask` 6회, `_setup_target_classes` 0.107s) — **약 58% 감소**.
  - 남은 약 750ms 중 다수는 `disk_mask`(0.18s)/`zone_stats`+`zone_blob_stats`의
    numpy sum 연산(0.15s대) 자체 비용과 원본 디코드+썸네일(~0.1s, 범위 밖 필수
    비용)이다 — `zones_from_circles`/`zone_stats`/`zone_blob_stats` 내부 알고리즘
    최적화는 이번 범위(공유 호출 제거) 밖이라 손대지 않음(YAGNI, 리더 지시 범위
    준수). 실 GPU/실 체크포인트 기준 수치는 verifier 재검증 시 다시 확인 필요.
- **회귀**: `pytest tests/ -k zone` 56 passed. 전체 `pytest tests/` 166 passed
  (단 `test_build_release.py`는 이번 세션 Bash 환경에서 간헐적
  `OSError: [WinError 6/50]`(subprocess handle 복제 실패)로 플레이키했음 — 재현
  경로가 `git` 서브프로세스 호출(릴리스 메타데이터 검증)이라 이번 코드 변경과
  무관한 환경 이슈로 판단, `--deselect tests/test_build_release.py` 기준으로는
  126 passed 전부 통과 확인). 존 퍼센티지/블랍 집계 결과는 기존 테스트(사이드카
  golden 비교 포함)가 그대로 통과하므로 수정 전/후 값 동일성을 간접 확인.
- `tests/test_zone_redesign_2026_10_01.py`의
  `test_export_single_reuses_batch_result_dialog`가 `_compute_zone_percentages`/
  `_compute_zone_blob_rows`를 인자 없는 lambda로 monkeypatch하고 있어 새 선택적
  `zones` 인자 추가로 깨짐 — `lambda zones=None: ...`로 수정(동작 검증 내용은
  동일, 시그니처만 호환).
- `release.ini`: `zone-v1.5.2`가 아직 태그되지 않은 미배포 버전이라 버전 유지,
  `docs/CHANGELOG.md`의 기존 `[zone-v1.5.2]` 항목에 "### 성능" 절로 이번 수정
  내역 append. `scripts/generate_version_info.py` 재실행해 메타데이터 검증(정상,
  파일 변경 없음).
- `QA.md` BUG-040 행을 "구현 조치(검증 대기)" 내용과 새 실측치로 갱신 — **Open
  유지**(750ms도 여전히 체감 가능한 수준이라 "완전히 해소"로 보지 않음, 추가로
  `zone_metrics.py` 내부 알고리즘을 건드려야 하는 영역은 이번 범위 밖).
- 커밋: `perf: BUG-040 존 분석 탭 이미지 선택(캐시 적중) 잔여 지연 추가 개선`
  (해시 `0f1e995`). push 안 함(리더가 사용자 확인 후 처리).
- **상태: 검증대기** — 이번 세션엔 실 체크포인트가 없어 합성 입력으로 cProfile
  비교를 했다. 실 GPU/실 체크포인트 기준 수치 재확인과 UI 조작(목록 클릭/↓키)
  체감 확인은 검증 에이전트가 별도로 수행해야 완료로 간주할 수 있다.

## 2026-10-26 — R 분석 탭 라운드1: core + widgets 구현 (존 분석 에디션 브랜치)

- 상태: **진행중 — 라운드1 완료, 탭 조립(라운드2) 대기**. 이번 라운드는
  `docs/specs/r-analysis-tab-2026-10-26.md` 확정 스펙에 따라 신규 core 모듈 2개 +
  widgets 5개만 구현했다 — `app/tabs/r_analysis_tab.py` 조립과
  `main_window.py`/`i18n.py` 등록은 다음 라운드(별도 지시) 몫, 이번에는 건드리지 않음.
  대상 브랜치/경로: `feature/zone-analysis-tab`, 워크트리
  `D:\segmentation model-zone-analysis-tab`.
- **`app/core/r_analysis_metrics.py`**: `detect_contour_mask(img, roi, threshold)`(임계값
  이진화 -> `cv2.findContours(RETR_EXTERNAL)` -> 노이즈 최소면적(4px²) 이상 contour 전부를
  합쳐 원본 크기 bool 마스크로 반환 — 단일 최대 contour만 쓰지 않음, 함수 위에 AI 교체
  지점 ponytail 주석) + `contour_area`/`compute_cell_ratio`/`pass_fail`/`cell_rollup`(셀당
  1회 ratio·판정, 요구사항 6)/`export_r_results_to_excel`(openpyxl, "cells"+"images" 시트
  2개). `zone_metrics.disk_mask`/`apply_manual_strokes`는 재구현 없이 그대로 re-export.
  `__main__` self-check(assert 기반) — 합성 사각형 면적(300px) 검출, ROI 밖 무시, 1px
  노이즈 제외, 떨어진 블롭 2개 합산(75px), ratio/판정 산술, Excel 왕복(시트/행 수) 확인.
- **`app/core/r_cell_store.py`**: 단일 세션 JSON 읽기·쓰기(사이드카 아님, 스펙 데이터
  모델 그대로) — `app/core/file_io.atomic_write`(tempfile+os.replace, 재시도 포함) 재사용,
  `annotation_store.py`와 동일 "단일 JSON" 컨벤션. 파일 없음/손상 시 기본 세션으로 안전
  폴백. self-check로 저장/로드/손상 폴백 확인.
- **`app/widgets/r_roi_canvas.py`**(`RRoiCanvas(OverlayViewer)`): `zone_canvas.py`를
  **상속이 아니라 복사 포팅** — 원 특화 기하만 ROI 사각형 1개의 8-handle(모서리4+변4)
  생성/이동/리사이즈 상태머신으로 교체(고정변/이동변 딕셔너리 `_HANDLE_FIXED_MOVABLE`로
  일반화, create는 "se" 핸들 리사이즈로 통일 구현). 브러시 그리기/지우기 스탬프·경량
  undo 스택(`_push_undo`/`undo`/`can_undo`/`get_state`/`set_state`)은 zone_canvas 그대로
  포팅(블랍삭제 모드는 R엔 없는 개념이라 제외). 검출된 마스크(`set_detected_mask`) +
  수동 스트로크를 합친 `effective_mask()`를 numpy->QImage(RGBA8888, `.copy()`로 버퍼 분리)
  변환해 반투명 오버레이로 렌더링 — 임의 블롭 모양 렌더링은 zone_canvas에 없던 신규 로직.
  시그널 `roi_changed`/`roi_committed`/`erase_changed`/`mask_changed` 4종. self-check는
  Qt 위젯 생성 없이 좌표 수학(edges 정규화/뒤집힌 드래그/핸들 고정-이동 매핑)만 검증.
- **`app/widgets/r_cell_panel.py`**(`RCellPanel`): 셀 목록(QListWidget, 판정 dot =
  `icons.status_dot` 색상) + 선택 셀 이미지 목록은 `InferenceImageList` 재사용(검색/정렬/
  Delete 키 제거를 재구현하지 않음). 폴더 일괄 가져오기(바로 아래 하위폴더명=셀 ID,
  `QFileDialog.getExistingDirectory`) + 파일로 셀에 추가(`getOpenFileNames` +
  `QInputDialog.getItem(editable=True)`) 버튼 2개. 시그널 `cell_selected`/`cells_changed`/
  `image_selected`. self-check(offscreen Qt) — set_cells/get_cells 왕복, 셀 선택, 판정
  dot 갱신, 이미지 제거 반영.
- **`app/widgets/r_settings_panel.py`**(`RSettingsPanel(QDialog)`): threshold 슬라이더
  (0-255, `zone_analysis_tab.py`의 confidence 슬라이더와 동일한 150ms singleShot QTimer
  디바운스) + 분모/스펙 상하한 `QDoubleSpinBox` 3개 + ROI "전역 지정"/"이 이미지만 보정"
  버튼 2개(캔버스 접근은 다이얼로그가 하지 않고 `roi_global_requested`/
  `roi_override_requested` 시그널로 탭에 위임). self-check — getter/setter 왕복, 슬라이더
  변경 시 디바운스 타이머 시작(즉시 미발화) 확인, 버튼 클릭 시그널 확인.
- **`app/widgets/r_step_indicator.py`**(`RStepIndicator`): `zone_step_indicator.py`
  구조를 라벨 5개(①이미지/셀 업로드~⑤셀별 결과 확인)로 복제. self-check로 완료/현재/
  대기 3가지 상태 렌더링 분기 확인.
- **`app/widgets/r_batch_result_dialog.py`**(`RBatchResultDialog(QDialog)`):
  `zone_batch_result_dialog.py`의 탭+Excel export 구조를 셀 기준으로 재구성 — "셀"
  탭(cell_id/image_count/sum_area/ratio/pass_fail, PASS/FAIL 배경색 배지) + "이미지별
  (참고)" 탭(cell_id/image_name/area, 이미지별 개별 판정 없음을 캡션으로 명시). self-check
  — 샘플 3셀(PASS/FAIL/미검사)로 행 수·배지 색·Excel 왕복 확인.
- 아이콘: 그리기/지우기/pan 3종은 이미 `app/resources/icons/`에
  `tool_brush`/`tool_eraser`/`tool_pan`으로 존재해 신규 추가 없음(기존 재사용).
- 전 파일 `python -m py_compile` 통과 + 각 파일 `__main__` self-check 전부 통과
  (`build/venv`의 프로젝트 venv, cv2 5.0.0/numpy 2.5.2로 실행 확인). 단, 이 라운드는
  core/widgets 단위 검증까지만이다 — 탭 조립 전이라 `python main.py` 전체 구동이나
  라벨링/학습/추론 탭처럼 실 UI 골든 패스 확인은 **다음 라운드(탭 조립) 이후** 검증
  에이전트가 수행해야 한다.
- git commit은 하지 않았다(리더 지시 — 라운드2까지 끝난 뒤 리더가 한 번에 커밋).

## 2026-10-26 — R 분석 탭 조립(라운드2): `RAnalysisTab` + main_window/i18n 등록

- 상태: 완료 — 검증 대기(리더/검증 에이전트 확인 필요).
- 신규 `app/tabs/r_analysis_tab.py`(`RAnalysisTab`) — 라운드1에서 구현된 core 2개
  (`r_analysis_metrics`/`r_cell_store`) + widgets 5개(`RRoiCanvas`/`RCellPanel`/
  `RSettingsPanel`/`RStepIndicator`/`RBatchResultDialog`)를 조립. 스펙 문서
  (`docs/specs/r-analysis-tab-2026-10-26.md`)의 확정 레이아웃(상단 스텝 배너 + 좌1:중3:우1
  3-way `QSplitter` + 캔버스 위 플로팅 오버레이 3클러스터)을 그대로 구현.
- **레이아웃**: 좌측 `RCellPanel` + "검사 설정 요약" 카드 + "검사 설정 열기/조정..."
  버튼(→ `RSettingsPanel.exec()`). 중앙 `RRoiCanvas` + 하단 썸네일 스트립(`QListWidget`
  IconMode) + 캔버스 자식으로 떠 있는 3클러스터(편집 도구/실행 3버튼/◀파일명▶ 네비게이션,
  `installEventFilter`로 캔버스 Resize 이벤트를 잡아 `move()`로 재배치 — 레이아웃 매니저
  없이 절대 위치). 우측 전체 셀 요약 카드 + 현재 셀 PASS/FAIL 큰 배지 + 이미지별 면적
  (참고) 테이블 + "전체 결과 보기(Excel)" 버튼(→ `RBatchResultDialog`).
- **핵심 동작**:
  - 현재 이미지 상태는 좌측 이미지 목록 클릭/하단 썸네일 클릭/◀▶ 네비게이션 3곳이
    `_set_current_image()` 단일 진입점을 공유하도록 통합. 이를 위해 `RCellPanel`에
    `select_image(path)`, `InferenceImageList`에 `select_path(path)`를 작게 추가했다
    (기존 7개 파일 중 2개에 대한 최소 확장 — 외부에서 "현재 선택"을 맞출 공개 API가
    없어서 3곳 동기화가 불가능했음).
  - ROI는 전역 1개 + 이미지별 override — 사용자가 캔버스에서 자유롭게 드래그한 뒤
    `RSettingsPanel`의 "전역 지정"/"이 이미지만 보정" 버튼을 눌러야만 세션에 커밋된다
    (버튼을 안 누른 드래그는 이미지 전환 시 사라짐 — 스펙 "ROI 버튼은 전용 시그널로
    탭에 위임" 문구를 "커밋 없는 드래그는 비영속"으로 해석, 의도적 단순화).
  - 검출 3단계: 현재 이미지 1장은 동기 함수(`_run_and_display_detection`)로 즉시 캔버스
    반영. 선택 셀 전체/전체 셀은 신규 `_RDetectWorker(QThread)`(cv2 순차 처리, run()
    안에서만 연산 후 `image_done`/`progress` Signal만 전달) + `QProgressDialog`로 처리 —
    스펙 명시대로 Zone 탭의 2-워커 CUDA 분리 구조는 적용하지 않음(AI 추론이 없어 해당
    리스크 자체가 없음).
  - 셀 R·판정은 `cell_rollup()`을 셀당 1번만 호출(이미지별 개별 배지 없음, 요구사항 6
    그대로 유지) — 다만 "이미지 0장" 셀을 core 함수가 ratio=0으로 오판정(스펙 하한이
    0이면 합격 오판)하는 것을 탭에서 `image_count==0 → pass_fail=None("미검사")`로 보정.
    "이미지는 있으나 아직 검출 안 함"까지는 구분 못 함 — 데이터 모델에 `detected` 플래그가
    없어서다(ponytail 주석으로 남김, 필요해지면 추가).
  - 세션 자동저장은 Zone 탭과 동일한 500ms debounce `QTimer`. per-image `manual_strokes`
    만 영속화하고 `erase_strokes`(캔버스의 `erase_mask()` getter 전용 레거시 필드, 현재
    화면 렌더링/면적 계산 어디에도 안 쓰임)는 저장하지 않음 — 의도적 범위 축소.
- main_window.py: import 추가 + `self._r_tab = RAnalysisTab()` + Zone 탭 바로 다음
  탭으로 `addTab(self._r_tab, t("tab.r_analysis"))`.
- i18n.py: ko `"tab.r_analysis": "R 분석"`, en `"tab.r_analysis": "R Analysis"` 추가
  (`tab.zone_analysis` 바로 옆).
- 검증: `python -m py_compile`로 변경된 5개 파일 모두 통과. `QT_QPA_PLATFORM=offscreen`
  으로 (1) `r_cell_panel`/`r_analysis_tab` 자체 self-check, (2) `MainWindow()` 생성 —
  탭 6개(상/하부 분석·R 분석·라벨링·학습·추론·모델) 정상 등록 확인, (3) 합성 PNG 2장으로
  스크래치패드에 작성한 골든 패스 스크립트 — 셀 등록→자동 캔버스 로드→ROI 전역 지정
  커밋→threshold/분모/스펙 설정→선택 셀 QThread 일괄 검출(대기 후 결과 확인)→셀 rollup
  PASS 판정→편집 도구 모드 전환→우측 패널 갱신→◀▶ 네비게이션→세션 저장·재로드 왕복까지
  전부 통과. (스크립트는 스크래치패드 임시 파일이라 저장소에는 없음 — 검증 에이전트가
  필요하면 재현 가능하도록 이 로그에 흐름을 남김.)
- git commit은 하지 않았다(리더 지시 — 검증 통과 후 리더가 커밋).

## 2026-10-26 — BUG-043/BUG-044 수정 (R 분석 탭, feature/zone-analysis-tab)

- 상태: 수정 완료 — 검증 에이전트 재검증 대기 (git commit은 리더가 재검증 통과 후 수행).
- 대상 파일: `app/tabs/r_analysis_tab.py` (두 버그 모두 이 파일, `r_roi_canvas.py`는
  수정 불필요 — 오버레이 클러스터는 탭 쪽에 구현돼 있었음).

### BUG-043 (P0, 데이터 손실)

- 원인: `_on_open_session()`이 `QFileDialog.getSaveFileName()`으로 받은 경로를 파일
  존재 여부와 무관하게 무조건 `_load_session()`에 넘겨, "새로 만들기" 의도로 고른
  아직 없는 경로도 `r_cell_store.load()`의 빈 기본 세션으로 메모리 상태를 덮어썼다.
- 수정: `_on_open_session()`에서 `path.exists()`로 분기. 존재하면 기존대로
  `_load_session(path)`(불러오기). 존재하지 않으면 `self._session_path`만 갱신하고
  라벨 텍스트를 갱신한 뒤 `_do_save()`를 호출해 현재 메모리 상태(셀/ROI/threshold/
  분모/스펙)를 그 새 경로에 즉시 저장 — 메모리를 비우지 않음.
- 검증: `verify_r_tab.py`(검증 에이전트가 남긴 QTest 스크립트) 재실행 — 52건 전부
  PASS. 특히 세션 저장/복원 왕복 구간에서 셀 2개·global_roi·override가 모두 보존됨을
  확인(이전에는 이 경로가 버그를 그대로 재현했을 구간).

### BUG-044 (P1, 클릭 불가)

- 원인: `_position_overlays()`가 세 플로팅 클러스터(편집 도구/실행/네비게이션)를
  `adjustSize()`로만 자연 폭을 구해 배치해, 디자인 스펙 v4("각 클러스터 max-width
  42%/46%")의 폭 제약이 구현에 없었다. 자연 폭 합(~945px)이 캔버스 폭을 넘는 모든
  창 크기(기본 1280×800 포함)에서 편집 도구 클러스터의 Undo 버튼이 실행 클러스터에
  완전히 가려져 마우스로 클릭할 수 없었다.
- 수정: `_position_overlays()`에서 `edit_cluster.setMaximumWidth(w*0.42)`,
  `nav_cluster.setMaximumWidth(w*0.46)`을 먼저 적용해 `adjustSize()`하고, 그 결과로
  남은 폭(캔버스 폭 - edit폭 - nav폭 - margin*4)을 `run_cluster.setMaximumWidth()`로
  제한한 뒤 좌(edit)→중앙 근처(run, edit/nav 사이로 클램프)→우(nav) 순서로 배치해
  어떤 창 크기에서도 세 클러스터의 바운딩 박스가 겹치지 않도록 했다. 캔버스가 아주
  좁아지면 클러스터 내부 버튼이 프레임 경계에 클리핑될 수 있으나(디자인 스펙이
  허용하는 범위), 서로 겹쳐 클릭이 막히는 상태는 더 이상 발생하지 않는다.
- 검증: `verify_r_tab.py`의 1300×850/700×500/500×400 겹침·바운드 체크 전부 PASS.
  검증 에이전트가 남긴 `verify_r_overlay2.py`(실제 `canvas.childAt()` hit-test)로
  1400×900 창에서 edit&run/run&nav 겹침 영역이 없고, Undo 버튼과 "전체 셀 분석"
  버튼 중심점 클릭이 각각 자기 자신에게 정확히 히트함을 재확인.

### 공통

- `D:/segmentation model/build/venv/Scripts/python.exe -m py_compile
  app/tabs/r_analysis_tab.py app/widgets/r_roi_canvas.py` 통과.
- `QA.md`의 BUG-043/BUG-044 상태를 "수정 완료 — 재검증 대기"로 갱신, 수정 내역 추가.
- git commit은 하지 않았다(리더 지시 — 검증 통과 후 리더가 커밋).

## 2026-10-26 — BUG-045(P1) R 분석 탭 배치 검출 재진입 크래시 수정

- 상태: 수정 완료, 재검증 대기(git commit 보류 — 리더 지시, 검증 통과 후 리더가 커밋).
- 대상: `app/tabs/r_analysis_tab.py`.
- 원인: `_run_batch_detect()`에 재진입 가드가 전혀 없어, `_RDetectWorker`가
  `isRunning()==True`인 상태에서 같은(또는 다른) 배치 버튼(현재 이미지/선택 셀 전체/
  전체 셀 분석, 모두 공용 `_run_batch_detect()` 경유)을 다시 누르면 `self._detect_worker`/
  `self._progress`가 새 인스턴스로 덮어써져 기존 워커 참조가 끊기고, 끊긴 워커가 백그라운드에서
  계속 돌아 두 `_RDetectWorker` 스레드가 동시에 같은 이미지들을 처리 — 트레이스백 없는
  크래시가 결정적으로 재현됐다.
- 수정: `_run_batch_detect()` 시작부에
  `if self._detect_worker is not None and self._detect_worker.isRunning(): return` 가드를
  추가해 진행 중일 때는 새 워커를 만들지 않고 즉시 return. 더불어 검출 관련 버튼 3개
  (`_btn_detect_current`/`_btn_detect_cell`/`_btn_detect_all`, 기존엔 지역 변수였던 것을
  인스턴스 속성으로 승격)를 배치 시작 시 `_set_detect_buttons_enabled(False)`로 비활성화하고
  `_on_batch_detect_finished()`에서 다시 활성화 — Zone 분석 탭의 `_btn_batch.setEnabled(False)`
  → 완료 시 재활성화 패턴을 그대로 따랐다.
- 검증 스크립트 재실행: 검증 에이전트가 남긴 `verify_r_race2.py`(단독 탭)/
  `verify_r_race_mw.py`(MainWindow 임베드)는 "재진입 클릭 시 새 워커로 교체됨"을 버그
  증거로 단언하던 체크 1개만 FAIL로 뒤집혔다(가드가 막아 교체가 안 일어나므로 — 수정이
  의도대로 동작한다는 뜻이며 회귀가 아니다). 크래시/행 없음, 두 워커 모두 정상 종료,
  결과값 일관성 등 나머지 체크는 전부 PASS. 대조군 `verify_r_race3.py`(순차 2회 클릭,
  정상 플로우)는 TOTAL 1 PASS 1 FAIL 0 — 회귀 없음.
- `build/venv/Scripts/python.exe -m py_compile app/tabs/r_analysis_tab.py` 통과.
- `QA.md`의 BUG-045 상태를 "수정 완료 — 재검증 대기"로 갱신, 수정 내역 추가.
- git commit은 하지 않았다(리더 지시 — 검증 통과 후 리더가 커밋).

## 2026-10-27 — R 분석 탭 성능 병목 2건 수정(P0 브러시 보정 기하급수적 블로킹, P1 대형 이미지 이중 디코드)

리더 지시(검증 2026-10-27 R 분석 탭 실측 결과, `docs/agents/verification-log.md` 참고)로
브랜치 `feature/zone-analysis-tab`(작업 디렉토리 `D:/segmentation model-zone-analysis-tab`)에서
P0/P1 두 건을 수정. 커밋은 하지 않음(리더가 재검증 통과 후 커밋) — 아래는 작업 디렉토리
변경 내역.

### P0 — 브러시 보정 누적 시 메인스레드 블로킹 기하급수적 증가

- `app/widgets/r_roi_canvas.py` `RRoiCanvas.effective_mask()`: "지금까지 계산된 결과"를
  캐시(`_mask_cache_base`/`_mask_cache_n_strokes`/`_mask_cache_result`)해두고, 새로 커밋된
  스트로크만 그 결과 위에 증분 적용(`zone_metrics.apply_manual_strokes(캐시결과, 신규스트로크만)`).
  캐시 유효성은 `_detected_mask` identity(재검출마다 새 배열이라 식별 비교로 충분) +
  스트로크 개수 비교로 판단, undo/`set_state()`(세션 로드)는 `_invalidate_mask_cache()`로
  무조건 전체 재계산(개수만 보는 휴리스틱을 undo에 믿지 않음 — 안전 우선).
  `zone_metrics.py`의 `apply_manual_strokes()` 시그니처/동작은 변경 없음(순수 호출 패턴만
  캔버스 쪽에서 바꿈).
- 추가로 `app/core/zone_metrics.py` `disk_mask()` 내부를 이미지 전체(H×W) 비교에서 원의
  바운딩박스로 좁혀 계산하도록 최적화(반환 마스크는 수학적으로 동일 — 바운딩박스 밖은
  항상 조건 불만족). 캐싱만으로는 스트로크 1개 커밋당 비용이 350~600ms로 200ms 기준을
  여전히 초과해(브러시 반경 15px인데 포인트마다 4000×3000 전체 배열을 할당하던 기존
  구현 탓) 추가로 적용. 시그니처 불변, Zone 탭(`zone_canvas.py`, `r_analysis_metrics.py`도
  `disk_mask` 재사용)에 영향 없음을 self-check + `ZoneAnalysisTab()` 생성 smoke test로 확인.
- **실측**(4000×3000, 반경15px 브러시, 스트로크당 20pt, 30스트로크 누적 — 검증 때와 동일
  조건, `RRoiCanvas.effective_mask()`를 mouseReleaseEvent와 동일하게 호출):
  | | 수정 전(검증 실측) | 수정 후 |
  |---|---|---|
  | 스트로크 #1 | 369ms | 39.9ms |
  | 스트로크 #10 | 3,779ms | 33.8ms |
  | 스트로크 #30 | 14,465ms | 34.6ms |
  | 30개 누적 총합 | 191.45s | **1.05s** (약 182배 개선, 더 이상 누적될수록 느려지지 않음) |
  - 정합성: 증분 캐시 결과가 `zone_metrics.apply_manual_strokes()` 전체 재생 결과와
    `np.array_equal`로 동일함을 스크립트로 직접 검증(둘 다 일치).

### P1 — 대형 이미지 전환 시 이중 디코드 + 캐시 없음

- `app/tabs/r_analysis_tab.py`: `_load_image()`/`_run_and_display_detection()`이 각자
  `cv2.imread()`를 다시 부르던 것을 `_cv2_imread_cached()`(`OrderedDict` 기반 LRU, 상한
  8장 — `zone_analysis_tab.py`의 R-PERF-1과 동일 관례)로 통일. `_load_image()`는 그
  cv2 결과(BGR numpy)를 `QPixmap(str(path))`로 또 디코드하지 않고 `_bgr_to_qpixmap()`
  (새 함수, `QImage.Format.Format_BGR888`로 RGB 재정렬 없이 1회 변환)으로 재사용.
- **실측**(4000×3000 합성 이미지, 검증 때와 동일 조건):
  | | 수정 전(검증 실측) | 수정 후 |
  |---|---|---|
  | 최초 전환(cold) | 286~538ms(cv2.imread+QPixmap 이중 디코드) | 168.8ms(단일 디코드) |
  | 같은 이미지 재방문(warm) | 동일(캐시 없음, 매번 재디코드) | 27~30ms(LRU 캐시 적중) |
- `_RDetectWorker`(배치, QThread)는 범위 밖으로 판단해 캐시 미적용(메인 스레드 캐시를
  별도 스레드와 공유하는 건 과한 변경, ponytail) — 배치 검출은 이미 QThread라 메인
  스레드 블로킹과 무관.

### 검증

- `build/venv/Scripts/python.exe -m py_compile app/widgets/r_roi_canvas.py
  app/tabs/r_analysis_tab.py app/core/zone_metrics.py` 통과.
- 각 파일 자체 self-check(`python -m app.widgets.r_roi_canvas`,
  `python -m app.tabs.r_analysis_tab`, `python app/core/zone_metrics.py`,
  `python -m app.core.r_analysis_metrics`) 전부 통과.
- Zone 탭 회귀 확인: `ZoneAnalysisTab()` 생성 smoke test 통과(disk_mask 변경 영향 없음).
- R 탭 통합 스모크(스크래치패드 `smoke_r_tab_integration.py`): 이미지 2장 전환 + 브러시
  스트로크 5개 커밋 + 스트로크 있는 이미지로 복귀 시 상태 보존까지 공개 API로 재현 — 통과.
- 벤치마크 스크립트(스크래치패드, 리더 지시대로 기존 스크립트 참고해 실제 수정 경로를
  재현하는 신규 스크립트로 측정): `bench_p0_after.py`, `bench_p1_after.py`.

**상태: 완료 — 검증 에이전트의 독립 재검증 대기.** git commit은 하지 않음(리더가 재검증
통과 후 커밋 예정, 사용자 지시).

**커밋 미수행** — 지시에 따라 커밋하지 않음. 검증 통과 후 리더가 커밋 예정.
**검증 서브에이전트 확인 필요** — 골든패스(폴더 생성→리네임→최근목록/타이틀바 확인,
GitHub #2 export/import 왕복)의 실제 UI 조작 확인이 남아있음.

---

## 2026-08-31 — 이미지 리스트 순번 표시 (요청 2)

### 변경
- `app/widgets/image_browser.py` — 단일 평탄 목록에 "N. 파일명" 순번 접두 표시.
  `_path_to_number: dict[Path, int]` 을 신설해 `_apply_display()`가 `filtered`(현재
  검색·정렬 반영 순서)로 재구축할 때마다 1부터 다시 채움. 신규 헬퍼 `_numbered_label()`이
  번호+`_rel_name()`을 조합. `_make_tree_item()`의 기본 라벨, `refresh_item()`/
  `refresh_items()`의 단건 텍스트 갱신 경로(R6 `_status_cache` 최적화, 전체 재구성 없음)
  3곳 모두 이 헬퍼로 교체 — 단건 갱신 시에도 `_path_to_number`에 남아있는 기존 번호를
  그대로 재사용하므로 다른 항목 번호가 밀리거나 사라지지 않는다.
- `app/widgets/inference_image_list.py` — 검색+정렬+폴더 트리 그룹핑을 지원하는 위젯이라
  평탄 리스트 인덱스를 그대로 쓸 수 없어(폴더 헤더가 화면 순서에 끼어듦), 신규
  `_number_items()`가 트리 완성 후 `QTreeWidgetItemIterator`로 실제 화면 렌더링 순서를
  순회하며 leaf 항목(UserRole에 Path가 있는 항목)에만 전체 통번호를 접두. 폴더 그룹핑
  모드에서도 폴더별로 다시 시작하지 않고 전체 통번호(스펙 확정 사항). `_apply_display()`의
  트리 재구성 분기 직후, 선택 복원 이전에 1줄 호출 추가. `QTreeWidgetItemIterator` import
  1줄 추가.
- 두 파일 모두 `docs/specs/project-name-and-image-numbering-2026-08-31.md`의 "요청 2"
  설계를 그대로 구현 — 결정 대기 없음.

### 검증
- 신규 `tests/test_image_list_numbering.py`(5 케이스, headless `QApplication`):
  - `ImageBrowser` 기본 정렬(name_asc)에서 a/b/c 3개 이미지가 1/2/3으로 번호 매겨짐.
  - `refresh_item()` 단건 갱신 후에도 대상 항목과 형제 항목 번호가 그대로 유지됨.
  - 검색 필터 적용 시 필터링된 결과가 1부터 다시 번호 매겨짐.
  - `InferenceImageList.load_files()`(평탄 모드) 정렬 순서대로 1/2부터 번호 매겨짐.
  - `InferenceImageList` 폴더 그룹핑 모드(정렬 "폴더")에서 서로 다른 하위 폴더의 leaf
    2개가 폴더별로 재시작하지 않고 전체 통번호(1, 2)를 받고, 폴더 헤더 아이템 텍스트는
    숫자로 시작하지 않음을 확인.
- `build/venv/Scripts/python.exe -m pytest tests/ -q` — 97 passed (신규 5건 포함, 기존
  회귀 없음). 환경 특이사항: 기본 pytest 임시 디렉터리(`%TEMP%/pytest-of-Feel`)에 대한
  `PermissionError`가 있어 `--basetemp`를 스크래치패드 경로로 지정해 실행함(환경 문제,
  코드와 무관).

### 참고
같은 작업 디렉토리에 "요청 1"(프로젝트 이름 자동 동기화)의 uncommitted 변경
(`app/core/project.py`, `app/widgets/project_start_dialog.py`, `tests/test_project_recent.py`,
`docs/roadmap.md`, `docs/agents/planning-log.md`)이 이미 존재했으나 이번 작업 범위가 아니라
건드리지 않음.

**커밋 미수행** — 지시에 따라 커밋하지 않음. 검증 통과 후 리더가 커밋 예정.
**검증 서브에이전트 확인 필요** — 실제 GUI 조작(검색/정렬 전환, 폴더 그룹핑 모드,
`refresh_item()` 트리거 경로인 라벨링 OK 토글/저장)으로 번호 표시를 눈으로 재확인 필요.

---

## 2026-10-27 — 공유 위젯 추출: view_transform / inference_image_list / brush_toolbar (시작)

스펙 `docs/specs/shared-widgets-toolbar-viewer-imagelist-2026-10-27.md`를 리더 지시대로
순차 구현 시작(1단계: `view_transform.py` 추출).

- `app/widgets/view_transform.py` 신규: `canvas_to_content`/`wheel_zoom`/`fit_view`/
  `pan_drag` — 상태 없는(stateless) 좌표계산 함수. `MIN_ZOOM=0.05`/`MAX_ZOOM=20.0`.
- `app/widgets/annotation_canvas.py`: `_c2i()`/`wheelEvent()`의 zoom·pan 재계산/
  `_fit_view()`/`mouseMoveEvent()`의 pan 드래그 1줄만 교체, 로컬 `MIN_ZOOM`/`MAX_ZOOM`
  제거 후 import로 대체. GitHub #9 드래그 중 휠 줌 재동기화 블록(`if self._pan_active:
  ...`)은 교체하지 않고 그대로 보존 — `wheel_zoom()` 호출 다음에 이어지는 호스트 쪽
  후처리로 남김.
- `app/widgets/overlay_viewer.py`: 동일 패턴으로 `wheelEvent()`/`mousePressEvent()`+
  `mouseMoveEvent()`의 pan 드래그/`_fit_view()` 교체. 스펙 2.3절의 "드래그 중 휠 줌"
  보강은 선택사항이라 이번 라운드에서는 추가하지 않음(범위 확장 금지).
- 검증: `tests/test_canvas_zoom_pan.py` 통과, `MainWindow()` 생성 스모크(임시 프로젝트로
  `project.set_current()` 후 구성) 성공 — import 에러 없음.
- 커밋: `90a124f` refactor: 캔버스/오버레이뷰어 pan·zoom 좌표계산을 view_transform.py로 추출

다음: 2단계(`inference_image_list.py` 확장 + `image_browser.py` 제거 + `labeling_tab.py`
리스트 호출부 치환), 3단계(`brush_toolbar.py` 신규 + `labeling_tab.py` 툴바 치환) 예정.
검증 에이전트 확인 전까지는 완료로 간주하지 않음.

---

## 2026-10-27 — 공유 위젯 추출: 이미지 리스트 통합 (2단계)

리더 중간 지시(디자인 서브에이전트 피드백)를 반영해 2단계 진행.

- `app/widgets/inference_image_list.py`: `show_status_icons`/`editable` 생성자 플래그
  추가. `editable=True`일 때 `_FolderImportWorker`(포팅), 파일/폴더 추가·삭제 버튼,
  mutation guard, `image_deleted` 시그널 실제 발행. `show_status_icons=True`일 때
  상태 아이콘(●/✓/○)·범례·`status_done`/`status_todo` 정렬모드(총 7종) 추가. 신규
  공개 메서드: `set_mutation_guard`/`has_list_focus`/`selected_paths`/`refresh_item`/
  `refresh_items`/`reload`/`delete_selected`/`is_importing`. Ctrl+C 파일명 복사
  eventFilter는 플래그 무관 항상 설치(추론 탭에도 부작용 없이 적용).
  - 디자인 피드백 반영: (a) 제목 레이블 + 추가/삭제 버튼을 `ImageBrowser`처럼 한 줄에
    병합(기존엔 별도 줄 구상이었음) — 라벨링 탭 좌측 패널(최소폭 150px) 세로 공간
    절약, 제목도 `t("ui.image_browser")` i18n 키 사용(editable=True일 때만;
    기본 추론 탭 경로는 하드코딩 "이미지 목록" 그대로 — 무변경 원칙 유지).
    (b) 트리 아이콘 14px(`_STATUS_ICON_SIZE`)과 범례 아이콘 12px(`_LEGEND_ICON_SIZE`)
    치수를 구분해서 포팅 — 하나로 통일하면 범례가 커 보이는 회귀가 생길 뻔했음.
- `app/widgets/image_browser.py` 삭제. `app/tabs/labeling_tab.py`의
  `self._image_browser.*` 호출부 전체(13곳)를 `self._image_list.*`로 치환하며
  특수 매핑 적용: `_on_delete()`→`delete_selected()`, `_import_worker` 직접 참조→
  `is_importing()`, `_paths[idx-1]`→`paths()[idx-1]`. `InferenceImageList`는
  `__init__`에서 자동 reload하지 않으므로 `_build_ui()` 내부에서 `load_folder(
  _project.images_dir())`를 시그널 연결 전에 명시 호출(BUG-017과 동일한 타이밍
  주의 — 기존 initial_path 동기화 블록 유지).
- `app/widgets/project_export_dialog.py`: 주석의 `image_browser.py` 경로 참조를
  `inference_image_list.py`로 정정(코드 동작 변경 없음).
- `image_browser.py`를 직접 import하던 테스트 3개(`test_image_list_numbering.py`/
  `test_labeling_multi_ok.py`/`test_training_data_lock.py`) — 스펙의 grep 확인은
  app/ 소스만 대상이었고 tests/는 누락돼 있었음(실제로 3개 파일에서 참조 중) —
  `InferenceImageList(show_status_icons=True, editable=True)` 기준으로 갱신.
- 검증: `pytest tests/` 97개 전체 통과. `MainWindow()` + 샘플 이미지 2장으로 라벨링
  탭 이미지 리스트(load_folder/selected_paths/has_list_focus/is_importing) +
  추론 탭 리스트 생성 스모크 성공.
- 커밋: `dc2b987` refactor: 이미지 리스트 라벨링/추론 공용화 — InferenceImageList 확장,
  ImageBrowser 제거

다음: 3단계(`brush_toolbar.py` 신규 + `labeling_tab.py` 툴바 치환). 디자인 피드백에
따라 BrushToolbar는 toolbar.addAction()을 자체 호출하지 않고 QAction/QSpinBox
객체만 생성해 노출 — 호스트가 기존 아이콘 좌→우 순서(폴리곤/브러시/채움/지우개/
영역삭제/select/pan)를 그대로 유지한 채 인터리빙 삽입하도록 설계 예정(Q/W/E/R/D/A/S
단축키 공간 대응 보존).

---

## 2026-10-27 — 공유 위젯 추출: brush_toolbar (3단계, 완료) + v1.11.0

3단계(`app/widgets/brush_toolbar.py` 신규 + `labeling_tab.py` 툴바 치환)로 스펙
`docs/specs/shared-widgets-toolbar-viewer-imagelist-2026-10-27.md`의 main 브랜치
1단계 구현을 마무리.

- `app/widgets/brush_toolbar.py` 신규: `BrushToolbar(QObject)` — `TOOL_BRUSH`/
  `TOOL_ERASER`/`TOOL_ERASER_FLOOD`/`TOOL_PAN` 상수 + `act_brush`/`act_eraser`/
  `act_delete_region`(옵션)/`act_pan`/`act_undo`/`spin_brush_size` 노출,
  `tool_changed`/`brush_size_changed`/`undo_requested` 시그널, `current_tool()`/
  `set_tool()`/`set_brush_size()`.
  **설계상 스펙과 다르게 판단한 지점(디자인 리뷰 피드백 반영, 리더 중간 지시)**:
  스펙 1.2절 문서상으론 생성자가 `toolbar`에 액션을 스스로 꽂아주는 것처럼
  읽히고 1.3절은 "공유 클러스터를 한 덩어리로 묶어 삽입하는 정도의 재배치는
  허용"이라 했지만, 디자인 서브에이전트 피드백이 "기존 아이콘 좌→우 순서
  (폴리곤/브러시/채움/지우개/영역삭제/select/pan)가 Q/W/E/R/D/A/S 단축키와
  1:1 공간 대응이라 절대 바꾸면 안 된다"고 명시해 이 둘이 충돌했다. 기능
  요구사항(순서 불변)이 더 명확하고 우선순위가 높다고 판단해, `BrushToolbar`가
  `toolbar.addAction()`을 자체 호출하지 않고 QAction/QSpinBox 객체만 만들어
  노출하도록 구현 — 호스트(`labeling_tab._build_toolbar()`)가 로컬 액션(폴리곤/
  select/brush_fill)과 정확히 기존 순서로 인터리빙해 `tb.addAction()` 호출.
  `show_delete_region=False`면 `act_delete_region`을 만들지 않음(숨기지 않음,
  2단계 존/R분석 혼동 방지 — 디자인 피드백 3번).
- `app/tabs/labeling_tab.py`: `_build_toolbar()`가 `BrushToolbar(tb,
  show_delete_region=True)`를 생성 직후 로컬 액션 3개(`_act_polygon`/
  `_act_brush_fill`/`_act_select`)와 정확히 기존 시각 순서로 인터리빙해
  `tb.addAction()`. `_set_tool()`은 로컬 3개만 체크 루프 돌고
  `self._brush_tools.set_tool(tool)`로 클러스터 동기화. 양방향 연결:
  `tool_changed→_set_tool`, `undo_requested→canvas.undo`,
  `spin_brush_size.valueChanged→canvas.set_brush_size`,
  `canvas.brush_size_changed→brush_tools.set_brush_size`. 더블클릭 브러시크기
  조절(#3b)은 캔버스 쪽 로직이라 무관, 스핀박스 `setMinimumWidth(76)`(#3a)는
  `BrushToolbar.__init__`에 그대로 유지.
- `app/widgets/annotation_canvas.py`: `TOOL_BRUSH`/`TOOL_ERASER`/
  `TOOL_ERASER_FLOOD`/`TOOL_PAN` 4개 상수를 `brush_toolbar.py`에서 import하도록
  변경(값 불변, `TOOL_POLYGON`/`TOOL_BRUSH_FILL`/`TOOL_SELECT` 3개는 자기
  모듈에 유지) — `labeling_tab.py`의 기존 `from app.widgets.annotation_canvas
  import (... TOOL_BRUSH ...)` 재노출(re-export)으로 계속 동작, import 라인
  변경 불필요.
- 검증: `pytest tests/` 97개 전체 통과. 전용 스모크 스크립트로 (1) 초기 상태
  (폴리곤 체크/클러스터 전체 unchecked), (2) 공유 액션 클릭→로컬 unchecked+
  캔버스 도구 동기화, (3) 로컬 도구 전환→클러스터 unchecked, (4) 브러시크기
  스핀↔캔버스 양방향 동기화(`setMinimumWidth`=76 확인), (5) undo_requested
  와이어링, (6) `show_delete_region` 툴팁 호스트 오버라이드 — 전부 통과.
  `MainWindow()` 전체 생성 스모크도 재확인.
- 커밋:
  - `1aae2c7` refactor: 공유 브러시 툴바 추출 — app/widgets/brush_toolbar.py 신규
  - `2f78444` docs: v1.11.0 — 공유 위젯 추출 릴리즈 노트 (release.ini 1.10.5→1.11.0,
    docs/CHANGELOG.md 갱신, `scripts/generate_version_info.py` 검증 통과)

이번 라운드(main 1단계, 스펙 전체) 구현 완료. 스펙 4절 "2단계"(에디션 브랜치
`feature/zone-analysis-tab` 반영)는 사용자/리더 지시 전까지 착수하지 않음.
**검증 에이전트의 실제 확인(라벨링/추론 탭 골든 패스 — 특히 도구 상호배타
양방향, pan/zoom, 이미지 리스트 상태 아이콘/정렬/추가·삭제/Ctrl+C) 전까지는
완료로 간주하지 않음.**

## 2026-10-28 — 학습 중지(Stop) 응답성 버그 수정 (작업 A만, 스펙 3건 중 1건)

스펙: `docs/specs/training-progress-and-stop-fix-2026-10-28.md`의 "작업 A" 절만
구현 (작업 B/C는 다음 라운드, 같은 파일이라 순차 진행 합의).

- `app/core/trainer.py` `_train()` 단독 수정.
  - **A-1**: 배치 루프 종료 직후(`stopped_early` 로그 다음), validation 블록
    진입 전에 `if stopped_early and history: log.info(...); break` 추가 —
    이전 epoch 체크포인트가 이미 있으면(=BUG-026 보장 충족) 이번 epoch의
    validation/checkpoint를 생략하고 즉시 종료.
  - **A-2**: validation 루프(`for images, masks in val_loader:`)에
    `if history and self._stop.is_set(): break` 체크 추가(조건은 명세대로
    `history and` 선행 — `self._stop.is_set()` 단독이면 epoch 1에서 학습
    배치 중 멈춤 → validation 0배치 체크포인트가 저장되는 회귀가 생기므로
    반드시 `history`가 비어있지 않을 때만 발동). 신규 카운터
    `val_batches_processed` 도입.
  - `val_loss /= len(val_loader)` → `val_batches_processed`(0보다 클 때만
    나누기)로 교체해 조기 종료 시 val_loss 왜곡(과소평가) 방지.
  - `val_batches_processed == 0`이면 `history.append(...)`/checkpoint 저장을
    생략하고 로그만 남긴 뒤 `continue`로 바깥 `for epoch` 루프 다음 반복으로
    진행(그 반복 맨 위 stop 체크가 즉시 종료).
  - validation 섹션 머리 주석도 새 동작(epoch 1은 끝까지, epoch 2+는 이전
    checkpoint 있으면 조기 종료)에 맞게 갱신.
  - `app/main_window.py`/`app/tabs/training_tab.py`는 스펙 확인대로 수정
    불필요(`queue_active`가 정상적으로 False가 되면 `closeEvent()`가
    자연히 통과).
- 확인: `ast.parse`로 문법 검증, `import app.core.trainer` 정상, 실제
  `python main.py` 구동(장치 감지·로그까지 정상 출력, GUI 이벤트 루프 진입
  확인 — Ctrl+C로 중단). 콘솔 cp949 인코딩 경고는 em-dash 로그 문자열
  관련 기존 이슈로 이번 변경과 무관(UTF-8 IO로 재확인 시 정상).
- 커밋: `0be9c31` fix: 학습 중지(Stop) 응답성 버그 수정 — 불필요한
  validation/checkpoint 강제 완주 제거
  - 주의: 이 커밋 메시지에 `Co-Authored-By: Claude Sonnet 5` attribution
    라인을 빠뜨렸음(작성 실수). 아직 push 전이므로 리더가 필요 시 조치
    가능 — 구현 에이전트 본인은 "새 커밋 생성, amend 금지" 원칙을 지키기
    위해 별도 amend를 하지 않고 이 사실만 보고함.

**검증 에이전트 확인 필요** — 특히 스펙의 "검증 체크리스트"(epoch 2+ 중지
응답성, 전체 큐 중지 시 메인 창 close, epoch 1 중지 시 기존 동작 유지,
validation 도중 중지 시 분모/스킵 동작, 정상 완주 플로우 회귀 없음) 실제
UI 조작으로 확인 전까지 완료로 간주하지 않음.

## 2026-10-28 — 학습 준비 단계별 로그 UI + 느린 구간 시간 계측 (작업 B/C)

스펙: `docs/specs/training-progress-and-stop-fix-2026-10-28.md` 작업 B/C.
작업 A(중지 버그 수정)는 이전 라운드(커밋 `0be9c31`/`0d1c834`)에서 이미 완료돼
있어 `app/core/trainer.py`를 먼저 다시 읽고 A의 변경(`stopped_early and history`
분기, validation 루프 내 stop 체크, `val_batches_processed` 분모 수정)이
그대로 반영돼 있음을 확인한 뒤, 그 위에 B/C만 순수 추가했다(A의 로직은 건드리지
않음).

- `app/core/trainer.py`
  - `TrainerWorker`에 신규 시그널 `stage_changed = pyqtSignal(str)` 추가.
  - `_train()` 안, 스펙이 지정한 6개 지점(`pick_device()`, train
    `SegmentationDataset(...)`, val `SegmentationDataset(...)`, `DataLoader`×2,
    `self._model.to(device)`, `_build_optimizer(...)`) **진입 직전**에
    `stage_changed.emit("device"/"dataset_train"/"dataset_val"/"dataloader"/
    "model_to_device"/"optimizer")` 추가(고정 순서 6개, 분기 없음).
  - 각 단계 **종료 시점**에 `time.perf_counter()` 기반 경과시간을
    `log.info(f"[단계 N/6] ...: {elapsed:.2f}s")`로 추가(작업 C — 기존
    "~완료" 로그는 그대로 두고 별도 줄로 추가, 대체 아님).
- `app/widgets/training_progress_dialog.py`
  - 모듈 상수 `_STAGE_ORDER`(6개 key, 고정 순서) 추가.
  - `_build_ui()`에서 `root.addWidget(q_box, stretch=1)` 다음, 버튼 행
    전에 `self._stage_list`(`QListWidget`, `setMaximumHeight(90)`, alternating
    row color, 기존 `_queue_list`와 통일된 작은 스타일) 추가.
  - `set_current_job()`에서 `self._stage_list.clear()` 호출.
  - 신규 공개 메서드 `append_stage(key: str)` — `_STAGE_ORDER.index(key)+1`로
    `"[idx/6] {label}"` 조립(라벨은 `t(f"train_progress.stage.{key}")`로 조회),
    한 줄 append 후 `scrollToBottom()`.
- `app/tabs/training_tab.py`
  - `_run_next_job()`에서 기존 5개 worker 시그널 connect 옆에
    `self._worker.stage_changed.connect(self._on_stage_changed)` 1줄 추가.
  - 신규 슬롯 `_on_stage_changed(key)` — 다이얼로그가 있으면
    `self._dialog.append_stage(key)` 호출.
  - `_retire_trainer()`의 stale-signal 방지 disconnect 목록에도
    `worker.stage_changed` 추가(기존 5개와 동일 패턴).
- `app/core/i18n.py` — `train_progress.stage.device` 등 6개 ko/en 키 쌍
  신규 추가(라벨 텍스트만 번역, `"[idx/6]"` 포맷은 코드에서 조립). 기존
  `trainer.py`의 "~완료" `log.info()` 호출은 전부 그대로 유지(대체하지 않음 —
  `stage_changed`는 완전히 별도의 신규 신호).
- 버전: `release.ini` 1.11.1 → 1.12.0(MINOR, 신규 기능), `docs/CHANGELOG.md`에
  `[v1.12.0]` 절 추가, `scripts/generate_version_info.py`로 메타데이터 검증
  완료(`Generated release metadata for 1.12.0`).
- 확인: `python -m py_compile`로 4개 수정 파일 문법 검증,
  `import app.core.trainer, app.widgets.training_progress_dialog,
  app.tabs.training_tab, app.core.i18n` 정상, `PYTHONIOENCODING=utf-8`로
  `python main.py` 실제 구동해 QApplication 기동·디바이스 감지 로그까지 정상
  출력 확인(timeout으로 중단). cp949 콘솔 인코딩 경고는 기존 이슈로 이번
  변경과 무관.
- 커밋: `1eee61b` feat: 학습 준비 단계별 로그 UI + 느린 구간 시간 계측
  (작업 B/C)

**검증 에이전트 확인 필요** — 스펙의 작업 B/C 검증 체크리스트(큐 시작 직후
"[1/6]"~"[6/6]"가 빈 틈 없이 순서대로 뜨는지, en 전환 시 전부 영어로
표시되는지, 다음 job 시작 시 이전 stage 로그가 clear되는지, 큐 전체 중지/
에러 시 `_retire_trainer()`의 `stage_changed` disconnect로 stale-signal이
새지 않는지, `data/logs/app.log`에 6단계 각각의 소요시간이 초 단위로
남는지 — 특히 job을 2개 이상 큐에 넣어 `device` 단계가 1회성 비용인지
비교) 실제 UI 조작 및 로그 확인 전까지 완료로 간주하지 않음. 또한 A(중지
버그)의 기존 미완료 검증 체크리스트도 여전히 유효.

## 2026-10-28 — 라벨링 탭 툴바 버튼 선택 상태 강조 색 (에디션 요청과 연계, main 독립 적용)

- 배경: `feature/zone-analysis-tab` 에디션 워크트리에서 작업 중 "선택된
  도구가 다크 테마에서 거의 안 보인다"는 요청을 받았고, 동일 패턴
  (`QToolBar QToolButton { ... }` 스타일시트)이 main의 `labeling_tab.py`
  에도 그대로 있어 **이 1개 파일만** 독립적으로 같이 고침(에디션 커밋과는
  완전히 분리).
- `app/tabs/labeling_tab.py`의 `tb.setStyleSheet(...)`(기존
  `min-width/min-height/padding` sizing 규칙)에
  `QToolBar QToolButton:checked { background:#1e3a5f; border:1px solid
  #60a5fa; color:#60a5fa; }` 한 줄을 이어붙임 — 앱 전역에서 이미 쓰는 활성
  강조 색(트리 아이템 선택색)과 동일.
- 테스트: `QT_QPA_PLATFORM=offscreen py -m pytest tests/ -q` 96 passed, 1
  failed(`test_training_performance.py::
  test_stop_mid_second_epoch_preserves_first_epoch_and_halts_before_third`)
  — `git stash push -- app/tabs/labeling_tab.py` 후 재실행해도 동일하게
  실패함을 확인, 이번 변경과 무관한 기존 결함(97개 기대 중 1개는 원래부터
  실패).
- 커밋: `9048714 fix: 라벨링 탭 툴바 버튼 선택 상태 강조 색 추가` (main
  브랜치, `app/tabs/labeling_tab.py` 1개 파일만 — 워크트리에 있던 다른
  세션의 미커밋 변경(`CLAUDE.md`, `docs/agents/design-log.md`)은 건드리지
  않음).
- 상태: 구현 완료. **검증 에이전트 확인 필요** — 라벨링 탭에서 폴리곤/
  브러시/지우개/이동 도구를 바꿔가며 체크된 버튼에 강조색이 실제로
  보이는지 UI로 확인 필요. 기존 `test_training_performance.py` 실패는
  별도 이슈로 트래킹 필요(이번 범위 아님).
---

## 2026-10-27 — sync 머지(공유 위젯 리팩토링) + Zone/R분석 탭 2단계 반영 (에디션 브랜치)

리더가 만든 로컬 전용 sync 브랜치(`sync/main-into-zone-analysis-tab-20261027`,
main의 `view_transform`/`inference_image_list`/`brush_toolbar` 추출 커밋들)를
`feature/zone-analysis-tab`에 `--no-ff` 머지하는 작업과, 스펙
`docs/specs/shared-widgets-toolbar-viewer-imagelist-2026-10-27.md` "4. 2단계 —
에디션 브랜치 반영"을 이어서 위임받음. 작업 위치: 전용 워크트리
`D:\segmentation model-zone-analysis-tab`(main 워크트리는 건드리지 않음).

### 1. 머지 충돌 해결(8개 파일)

- **append-only 문서(`QA.md`/`docs/roadmap.md`/`docs/agents/implementation-log.md`
  /`leader-log.md`/`verification-log.md`)**: AGENTS.md 기존 규칙대로 "양쪽 다 살리기"
  — 두 브랜치 항목 모두 보존, 충돌 마커만 제거. `docs/roadmap.md`의 GitHub #22
  항목은 예외 — zone(HEAD) 쪽이 main의 상태(v1.10.5 출시·BUG-029/030/031/016)까지
  이미 요약해 포함한 상위집합이라 실제로 정보 손실 없이 sync 쪽 중복 문단만
  제거(최종 내용이 머지 전 zone HEAD와 바이트 단위로 동일 — 의도된 결과).
- **`release.ini`**: zone 고유 버전/태그 체계(`version=1.6.2`, `tag_prefix=zone-v`,
  product_name 등) 그대로 유지, `main_base_commit`만 sync 브랜치 최신 커밋
  (`7bd280e3...`)으로 갱신. main 쪽 버전(1.11.0)/product_name은 반영하지 않음
  (AGENTS.md: main/zone 독립 버전 체계).
- **`app/widgets/inference_image_list.py`(실제 코드 충돌, 핵심)**: main의
  `show_status_icons`/`editable` 생성자 플래그(ImageBrowser 흡수, 라벨링 탭용)와
  zone이 독자적으로 쌓아온 기능(통번호 매김 `_path_to_number`/`_numbered_text`,
  배치 처리 상태 아이콘 `set_item_status`/`clear_status`, `set_multi_select`로
  전환하는 다중선택 "0/1개 선택=전체" 관례, 목록 전용 제거 Delete키/우클릭
  메뉴(`_remove_selected`/`_remove_paths`/`images_removed`), `load_folder`/
  `load_files`의 `append` 파라미터, 헤더 stretch) 양쪽을 모두 코드에 살렸다
  (`git show HEAD:...`/`git show sync/...:...`로 양쪽 전체 파일을 먼저 떠서
  diff 비교 후 병합). 두 가지 실제 동작 충돌은 다음처럼 해소:
  - `selected_paths()`: zone은 "0/1개 선택 시 전체 반환"(배치 처리용, BUG-022),
    main은 "정확히 선택된 항목만, 없으면 현재 항목 폴백"(라벨링 탭
    `_mark_selected_ok`가 `len(selected_paths) >= 2`로 판단해야 하므로 zone
    관례를 쓰면 단일 선택 시 전체 이미지가 "선택됨"으로 오판됨 — 실제 회귀
    위험 확인). `self._multi_select`(zone이 `set_multi_select(True)`로만
    켜는 플래그, zone_analysis_tab 전용) 여부로 분기해 두 호출부 모두 기존
    동작 그대로 유지.
  - Delete/Backspace "목록에서만 제거" + 우클릭 메뉴: `_remove_paths`의
    기존 주석("Zone/추론 탭 둘 다 외부 파일을 직접 참조하므로 삭제는 위험")이
    명시하듯 라벨링 탭(`editable=True`)은 이미 확인 다이얼로그가 있는
    `delete_selected()`(실제 파일 삭제)를 쓰므로, 새 기능을 `not self._editable`
    가드로 한정 — 라벨링 탭 동작 변경 없음, zone_analysis_tab/inference_tab은
    기존 그대로.
  - `_apply_display()`: zone의 상태 재적용(`_apply_item_status`)과 main의
    선택 항목 복원(`editable`일 때만) 블록을 순서 무관하게 모두 유지.
- **`tests/test_image_list_numbering.py`**: main이 이미 `ImageBrowser`(삭제됨)
  사용 테스트 3건을 `InferenceImageList(show_status_icons=True, editable=True)`
  기준으로 동등하게 포팅해뒀어서(zone의 구버전과 커버리지 중복) main 버전을
  베이스로 쓰고, zone 고유 테스트 2건(`set_item_status` 번호 유지,
  `_SORT_MODES` 기반 폴더 통번호)을 추가로 유지.
- 해결 커밋: `f7529a3` (`merge: main 공유 위젯 리팩토링(...) 반영`).
- 머지 중 `git add -A`로 이 워크트리에 있던 무관한 untracked 항목
  (`.codex/`, `AGENTS.md`, `data/annotations/`, `graphify-out/` — 어느 브랜치
  에도 없는 순수 로컬 잔존물, `git show <branch>:<path>`로 확인)이 같이 잡혀
  즉시 `git restore --staged`로 제외함(실수 방지 기록).

### 2. 2단계 — Zone/R분석 탭에 공유 BrushToolbar 반영

별도 커밋 `acb7277`. 자세한 내용은 같은 날짜 커밋 메시지 참고(요약):
- `zone_analysis_tab.py`: `QActionGroup` 기반 5-way(원/브러시그리기/브러시지우기/
  블랍삭제/이동)를 `BrushToolbar(show_delete_region=True)` + 호스트 로컬
  `_set_tool()`로 교체(라벨링 탭과 동일한 수동 양방향 동기화 패턴). 원(circle)만
  로컬 유지. `TOOL_ERASER_FLOOD`를 기존 `set_blob_delete_mode()`에 연결해
  flood-eraser/blob-delete 동작 계약 통합 완성(알고리즘 불변). "요청5"(활성
  도구 재클릭→원편집 복귀) 동작 보존 확인.
- `r_analysis_tab.py`: `QActionGroup` 기반 4-way(ROI/브러시그리기/브러시지우기/
  이동)를 `BrushToolbar(show_delete_region=False)` + 동일 패턴으로 교체. ROI만
  로컬 유지. undo를 `QPushButton`에서 공유 `act_undo`(QAction)로 전환.
- `ZoneCanvas`/`RRoiCanvas`는 이미 `OverlayViewer` 상속이라 머지만으로
  `view_transform.py` 추출 이득을 이미 받았음을 확인(추가 작업 불필요).
- 기존 단위 테스트 2개 파일(`test_zone_edit_toolbar.py`/
  `test_zone_redesign_2026_10_01.py`)이 제거된 내부 속성(`_tool_group`,
  `_act_brush_draw` 등)을 참조해 실패 → `_brush_tools.act_*` 참조로 갱신.
  `r_analysis_tab.py`를 대상으로 하는 기존 단위 테스트는 없었음(회귀 테스트
  신설 범위 밖 — 리더 지시에 스크린샷/UI 조작 검증은 별도 검증 에이전트 몫으로
  명시됨).

### 3. 검증(구현자 자체 확인)

- `python -m py_compile`: 머지로 staged된 모든 `.py` + `zone_analysis_tab.py`/
  `r_analysis_tab.py` 전부 통과.
- `pytest tests/ -q`: 머지 커밋 전 168개 중 5개 실패(모두
  `test_build_release.py`의 `main_base_commit must be an ancestor of HEAD` —
  머지 커밋 전 HEAD가 아직 옛 커밋이라 발생하는 일시적 상태임을 확인) → 머지
  커밋 후 재실행 **168 passed**. 툴바 교체 후 재실행도 **168 passed**(회귀 없음).
- 오프스크린 스모크(`QT_QPA_PLATFORM=offscreen`): `MainWindow()` 전체 생성(4탭+
  Zone+R분석) 성공, `ZoneAnalysisTab()`/`RAnalysisTab()` 개별 생성 + `_set_tool()`
  수동 호출로 도구 전환(브러시→pan→undo 등)·요청5(재클릭→circle/roi 복귀) 동작
  확인.
- **push 금지(지시대로 로컬 커밋만), 버전 태깅 안 함(이번 라운드는 배포 단계
  없음).**
- **검증 에이전트의 독립 확인 전까지는 완료로 간주하지 않음** — 특히 이번
  라운드는 리더 지시에 따라 화면 캡처/실제 UI 조작 검증을 구현자가 하지 않았음

## 2026-10-28 — R분석 탭 i18n 적용 (R팀)

- 상태: 완료(코드 교체 범위), **검증 에이전트 확인 전까지 완료로 간주하지 않음**.
- 대상: `docs/specs/zone-r-analysis-i18n-2026-10-28.md`의 R팀 매핑표대로
  `app/tabs/r_analysis_tab.py`(25개), `app/widgets/r_cell_panel.py`(11개),
  `app/widgets/r_settings_panel.py`(10개), `app/widgets/r_batch_result_dialog.py`
  (10개), `app/widgets/r_step_indicator.py`(5개) 총 61개 하드코딩 한국어 UI
  문자열을 `t("키")` 호출로 교체. `app/widgets/r_roi_canvas.py`는 기획 조사대로
  사용자 노출 문자열이 0개임을 재확인하고 그대로 둠(수정 없음).
- `app/core/i18n.py`는 건드리지 않음(Zone팀이 동시에 같은 파일 작업 중이라
  충돌 방지, 리더 지시 준수).
- 모듈 레벨 상수 2곳을 지연 평가로 변경: `r_cell_panel._IMAGE_FILTER`는
  호출부(`_on_add_files`/`_on_add_images_to_current_cell`)에서 `t("r_cell.image_filter")`
  직접 호출로 대체(상수 제거), `r_step_indicator._STEP_LABELS`는 `_step_labels()`
  함수로 바꿔 `__init__` 시점에 평가.
- 플레이스홀더가 있는 키(`r.overall_summary_format`/`r.settings_summary_format`/
  `r.roi_override_suffix`/`r.untested_badge`/`r.cell_title_selected`/
  `r_batch.export_done_msg`)는 전부 `t("키").format(...)` 패턴으로 교체.
- 매핑표에 없던 항목 1건 발견: `_run_batch_detect()`의 `QProgressDialog(label, "취소", ...)`
  두 번째 인자(취소 버튼 텍스트)가 R팀 표에 빠져 있었음 — 새 키를 짓지 않고
  문서의 "용어집" 표에서 이미 확정된 `common.cancel`("취소"→"Cancel")을 그대로
  재사용함. i18n.py는 수정하지 않았으므로 이 재사용도 규칙 위반 아님.
- 검증: `pytest tests/ -q` **168 passed**(R 전용 pytest 파일은 기존에 없고,
  각 위젯의 `__main__` self-check 블록이 유일한 회귀 테스트 — ko 기본 언어에서
  `r_analysis_tab.py`/`r_cell_panel.py`/`r_settings_panel.py`/
  `r_batch_result_dialog.py`/`r_step_indicator.py`/`r_roi_canvas.py` 전부
  `python -m app.xxx` 직접 실행으로 self-check OK 확인, 내부에 "합격 1" 같은
  한국어 문자열을 검사하는 assert가 있어 ko 기본값 유지가 중요함을 확인).
- `QT_QPA_PLATFORM=offscreen`에서 `set_language('en')` 후 `RAnalysisTab`/
  `RCellPanel`/`RSettingsPanel`/`RBatchResultDialog`/`RStepIndicator` 전부
  생성 성공(크래시 없음), 영문 텍스트("Not set — select one to save",
  "Pass 0 · Fail 0 · Untested 0 (total 0 cells)", "Inspection Settings",
  "Cell Batch Analysis Results", 스텝 캡션 5개 영문) 정상 출력 확인.
- 남은 한국어는 전부 주석/docstring/log 메시지/self-check assert 설명 문구뿐
  (스펙 문서가 번역 대상에서 제외한 범위) — grep으로 5개 파일 재확인 완료.
- 커밋: 이 로그 작성 직후 `app/tabs/r_analysis_tab.py`,
  `app/widgets/r_cell_panel.py`, `app/widgets/r_settings_panel.py`,
  `app/widgets/r_batch_result_dialog.py`, `app/widgets/r_step_indicator.py`
  5개 파일만 선별 `git add` 후 커밋(Zone팀이 동시 작업 중인
  `app/core/i18n.py`/`app/tabs/zone_analysis_tab.py`는 스테이징 제외).

## 2026-10-28 — Zone 분석 탭/위젯 i18n 적용 (Zone팀)

- 상태: 완료(구현 범위) — 검증 에이전트 확인 필요.
- 대상: `app/tabs/zone_analysis_tab.py`, `app/widgets/zone_canvas.py`,
  `app/widgets/zone_recipe_dialog.py`, `app/widgets/zone_batch_result_dialog.py`,
  `app/widgets/zone_step_indicator.py`. 스펙 문서
  `docs/specs/zone-r-analysis-i18n-2026-10-28.md`의 매핑표를 그대로 따라
  `t("키")` 호출로 교체(`app/core/i18n.py`는 건드리지 않음 — R팀이 동시에
  같은 파일을 다룰 예정이라 리더 지시대로 미접촉).
- 교체한 문자열 개수(파일별, QLabel/QPushButton/QMessageBox/QInputDialog/
  QFileDialog/setToolTip/setPlaceholderText/addAction/addItem 등 사용자 노출
  문자열 기준): `zone_analysis_tab.py` 약 95곳, `zone_canvas.py` 7곳(스펙
  예상과 일치), `zone_recipe_dialog.py` 약 24곳, `zone_batch_result_dialog.py`
  약 19곳, `zone_step_indicator.py` 7곳(`_STEP_LABELS`).
- `zone_step_indicator.py`의 모듈 레벨 상수 `_STEP_LABELS`는 import 시점에
  1회 평가되던 문제를 `_step_labels()` 함수로 바꿔 위젯 `__init__` 시점에
  평가되도록 수정(스펙 "공통 주의사항" 1번 반영) — R팀의 `r_step_indicator.py`
  와 동일한 패턴.
- 플레이스홀더가 있는 키는 전부 `t("키").format(...)` 패턴으로 교체
  (`zone.eta_minutes`/`zone.eta_seconds`는 호출부에서 `"\n" + t(...)`로
  `\n`을 앞에 붙이는 스펙 지침 그대로 따름).
- 매핑표에 없어서 보류한 문자열: 없음 — 스펙 매핑표에 있는 항목만으로 5개
  파일의 하드코딩 한국어 UI 문자열(QMessageBox 버튼 텍스트 "취소" 포함)을
  전부 커버했다. `_on_batch_process()`의 `QProgressDialog(..., "취소", ...)`
  두 번째 인자(취소 버튼)는 표에 없었지만 용어집의 `common.cancel`
  ("취소"→"Cancel") 기존 키를 그대로 재사용(신규 키 없음, i18n.py 미수정).
- 검증: `QT_QPA_PLATFORM=offscreen py -m pytest tests/ -k zone -q` **56 passed**.
- `QT_QPA_PLATFORM=offscreen`에서 `set_language('en')` 후
  `ZoneAnalysisTab`/`ZoneCanvas`/`ZoneRecipeDialog`/`ZoneBatchResultDialog`/
  `ZoneStepIndicator` 전부 생성 성공(크래시 없음) 확인. `set_language('ko')`
  기본값에서도 `ZoneAnalysisTab` 생성 정상 확인.
- 남은 한국어는 전부 주석/docstring/log 메시지뿐(스펙이 번역 대상에서 제외한
  범위) — grep으로 5개 파일 재확인 완료.
- 커밋: `app/tabs/zone_analysis_tab.py`, `app/widgets/zone_canvas.py`,
  `app/widgets/zone_recipe_dialog.py`, `app/widgets/zone_batch_result_dialog.py`,
  `app/widgets/zone_step_indicator.py` 5개 파일만 선별 `git add` 후 커밋
  (`app/core/i18n.py`는 R팀이 동시 작업 중이라 스테이징 제외) —
  `484ccb8 feat: Zone 분석 탭/위젯 하드코딩 한국어 UI 문자열을 i18n 키로 교체`.
  (별도 검증 에이전트가 main/zone 두 워크트리를 함께 돌며 확인할 몫).

## 2026-10-28 — 존/R분석 탭 오버레이 불투명도 슬라이더 (zone-v1.9.0)

- 작업 위치: `D:/segmentation model-zone-analysis-tab` (브랜치
  `feature/zone-analysis-tab`).
- 배경: 두 탭 모두 검출 오버레이가 고정 불투명도(존=0.5, R=90/255≈35%)라
  라벨링/보정 중 조절이 안 됨 — main 추론 탭의 `OverlayViewerPanel` 슬라이더
  패턴을 그대로 모방.
- `app/core/i18n.py`: `common.overlay_opacity_label`(ko/en) 신규 키 1개 추가
  — Zone/R 두 탭이 동일 키를 공유(prefix는 `zone.*`/`r.*` 대신 `common.*`,
  두 탭이 완전히 같은 문구를 쓰므로 중복 생성 대신 공유).
- `app/tabs/zone_analysis_tab.py`:
  - `_overlay_opacity`(float, 세션 유지) + `_opacity_timer`(75ms 디바운스,
    inference_tab.py의 opacity 디바운스 관례와 동일 간격) 추가.
  - 캔버스 상단 툴바(`toolbar_header`) 바로 아래에 슬라이더(0~100%, 기본
    50%) 행 신규 추가(`opacity_row`).
  - `_show_overlay_state()`가 표시 직전 항상 `_reblend_overlay()`를 거치도록
    통일 — `engine.reblend()`(모델 재실행 없는 numpy/cv2 합성)로 현재
    슬라이더 opacity를 반영한 뒤 캔버스에 그린다. 호출 지점이 3곳
    (`_setup_target_classes`/`_on_target_changed`/`_toggle_overlay`)뿐이라
    매번 재계산해도 비용 문제 없음 — 이미지 전환/재추론 후에도 슬라이더
    값이 0.5로 리셋되지 않고 유지됨(요구사항).
- `app/widgets/r_roi_canvas.py`: `RRoiCanvas`에 `_mask_alpha`(기본 90) +
  `set_mask_opacity()`/`mask_opacity()` 추가, `_rebuild_mask_image()`가
  `_COLOR_MASK`의 고정 alpha 대신 `_mask_alpha`를 사용하도록 변경. 디스크
  I/O·모델 재실행이 없어(메모리의 numpy 마스크 재합성만) 디바운스는 생략
  (ponytail: 불필요한 타이머 추가 안 함, 드래그 중 체감 지연 생기면 추가).
  `if __name__ == "__main__"` self-check에 opacity 클램프(0~255) assert 추가.
- `app/tabs/r_analysis_tab.py`: `_build_opacity_cluster()` 신규 — 기존
  edit/run/nav 3개 플로팅 클러스터와 겹치지 않도록 캔버스 좌측 하단에 별도
  배치(상단 3개는 폭 비례 수평 배치 로직이 이미 꽉 차 있어, 겹침 회피가
  목적인 별도 클러스터가 기존 수평 분배 로직 수정보다 더 단순한 대안으로
  판단). 슬라이더 기본값 35%(90/255에 매칭, 기존 하드코딩 값과 시각적으로
  동일). self-check에 기본값/변경 반영 assert 추가.
- `tests/test_zone_edit_toolbar.py`: `test_zone_overlay_opacity_slider_updates_and_persists`
  신규 — 슬라이더 값 반영 + `_last_result` 없을 때 조기 return + 이미지
  전환 후에도 opacity 유지 확인.
- 검증:
  - `QT_QPA_PLATFORM=offscreen py -m pytest tests/ -q` → **169 passed**
    (기존 168 + 신규 1, 회귀 없음).
  - `py -m app.tabs.r_analysis_tab` / `py -m app.widgets.r_roi_canvas`
    self-check 둘 다 OK.
  - ko/en 두 언어 모두에서 `ZoneAnalysisTab`/`RAnalysisTab` 생성 크래시
    없음 확인, 양쪽 슬라이더를 실제로 `setValue()`해 내부 opacity 상태가
    바뀌는지 확인.
  - 가짜 `InferenceResult`로 `_show_overlay_state()` → `reblend()` 실제
    호출(overlay_image 객체 교체) + 이미지 경로를 바꿔도 슬라이더
    값(0.9)이 유지되는 것을 별도로 수동 검증.
- 버전: `release.ini` 1.8.0 → 1.9.0(MINOR, 신규 기능), `docs/CHANGELOG.md`에
  `[zone-v1.9.0]` 절 추가, `scripts/generate_version_info.py` 재실행으로
  메타데이터 검증(`Generated release metadata for 1.9.0`).
- 커밋: `6729d22 feat: 존/R분석 탭 오버레이 불투명도 슬라이더 추가 (zone-v1.9.0)`
  (관련 7개 파일만 선별 `git add`; `.codex/`, `AGENTS.md`, `data/annotations/`,
  `graphify-out/` 등 무관한 untracked 항목은 스테이징 제외).
- 상태: 구현 완료. **검증 에이전트 확인 필요** — 특히 실제 체크포인트로
  추론을 실행해 슬라이더 드래그 시 오버레이가 실시간으로 바뀌는지, R분석
  탭에서 검출 후 슬라이더로 마스크가 즉시 바뀌는지는 UI 골든패스로
  확인해야 함(이번 세션은 가짜 `InferenceResult`/numpy 마스크로 로직만
  검증했고 실제 모델 forward pass는 거치지 않았음). 태깅(`zone-v1.9.0`)은
  배포 에이전트 범위로 남겨둠.

## 2026-10-28 — 툴바 선택 강조 + R분석 ROI 아이콘 교체 + 검출 오버레이 show/hide

- 요청: (1) 어떤 도구가 선택됐는지 다크 테마에서도 구분되게, (2) R분석 ROI
  툴바 아이콘을 사각형 모양으로, (3) R분석에도 라벨링 탭처럼 검출 결과
  show/hide(눈 아이콘 + F키) 추가.
- 작업 A: `labeling_tab.py`/`zone_analysis_tab.py`의 기존
  `QToolBar QToolButton { ... }` 스타일시트 문자열에
  `QToolBar QToolButton:checked { background:#1e3a5f; border:1px solid
  #60a5fa; color:#60a5fa; }` 한 줄을 이어붙임. `r_analysis_tab.py`의
  `_build_edit_cluster()` 툴바는 기존 스타일시트가 없어 `:checked` 규칙만
  새로 추가.
- 작업 B: `r_analysis_tab.py`의 `self._act_roi` 아이콘을 `tool_select` ->
  `tool_rect`(리더가 미리 만들어둔 아웃라인 사각형 SVG)로 교체.
- 작업 C: `app/widgets/r_roi_canvas.py`에 `overlay_toggle_requested` 시그널
  + `_mask_visible` 플래그(기본 True) + `set_mask_overlay_visible(bool)`
  공개 메서드 추가, `_paint_mask_overlay()` 맨 앞에 가드 추가(화면 표시만
  끔 — `effective_mask()`/마스크 데이터/boundary 편집·면적 계산은 그대로
  동작). `keyPressEvent()`의 Undo 분기보다 먼저 F키를 체크해
  `overlay_toggle_requested`를 emit(Zone의 `zone_canvas.py` F키 처리와
  동일 패턴, 모드와 무관하게 가장 먼저 가로챔). `r_analysis_tab.py`에
  `self._act_overlay_visible`(눈 아이콘, checkable, 기본 체크, 툴팁 `[F]`
  접미사) 추가 — `toggled` 시그널을 `_canvas.set_mask_overlay_visible`에
  직접 연결하고, `_canvas.overlay_toggle_requested`를
  `self._act_overlay_visible.toggle`에 연결(라벨링 탭의 `_act_ann_visible`
  패턴 그대로, Zone의 별도 `_toggle_overlay()` 함수 방식 대신 더 단순한
  경로 채택).
- i18n: `app/core/i18n.py`에 `r.overlay_visible_tip`(ko: "검출 결과
  표시/숨김", en: "Show/hide detection result") 추가.
- self-check: `r_roi_canvas.py`에 `set_mask_overlay_visible()` 플래그 저장 +
  `_paint_mask_overlay()`가 숨김 시 painter를 건드리지 않고 즉시 리턴하는지
  검증하는 `_FakeCanvas2` 블록 추가. `r_analysis_tab.py`에 ROI 아이콘이
  정상 생성되는지, 눈 액션 `toggled` -> 캔버스 플래그 반영, 실제
  `QKeyEvent(Key_F)`를 `_canvas.keyPressEvent()`에 직접 전달해 액션이
  토글되는지까지 검증하는 assert 추가. `py -m app.widgets.r_roi_canvas` /
  `py -m app.tabs.r_analysis_tab` 둘 다 OK.
- 테스트: `QT_QPA_PLATFORM=offscreen py -m pytest tests/ -q` 169 passed(회귀
  없음).
- 버전/CHANGELOG: 아직 배포되지 않은 동일 사용자 요청 단위로 보고 버전은
  `zone-v1.9.0` 그대로 유지, `docs/CHANGELOG.md`의 같은 `[zone-v1.9.0]`
  절에 이번 3개 변경 내용만 추가 bullet로 보강(새 버전 절 생성 안 함).
- 커밋: `bb751f6 feat: 툴바 선택 강조 + R분석 ROI 아이콘 교체 + 검출 오버레이
  show/hide` (`feature/zone-analysis-tab` 브랜치, 관련 7개 파일만 스테이징
  — `.codex/`, `AGENTS.md`, `data/annotations/`, `graphify-out/` 등 무관한
  untracked 항목 제외).
- 참고: main 워크트리(`D:/segmentation model`)의 `app/tabs/labeling_tab.py`
  에도 동일한 `:checked` 스타일 규칙을 **별도 커밋**으로 추가했음(main
  저장소의 `docs/agents/implementation-log.md`에 별도 기록, 커밋
  `9048714`). 두 저장소는 완전히 독립적인 커밋이며 서로 역병합하지 않음.
- 상태: 구현 완료. **검증 에이전트 확인 필요** — 특히 실제 UI로 (1) 라벨링/
  존/R분석 각 탭에서 도구를 바꿔가며 체크 상태 강조색이 실제로 보이는지,
  (2) R분석 ROI 버튼 아이콘이 사각형으로 바뀌었는지 눈으로 확인, (3) R분석
  탭에서 실제 검출 실행 후 눈 아이콘 클릭/F키로 마스크가 화면에서만
  사라지고 ROI·브러시 편집·셀 면적 계산에는 영향이 없는지 골든패스로
  확인 필요(이번 세션은 self-check로 로직만 검증).

## 2026-10-28 — 브러시 보정이 검출 결과와 다른 색으로 덧칠되던 버그 수정 (R분석/존분석)

- 배경: 사용자 핵심 지적 — "결국 검출된 결과물에 브러시로 그 결과물을 수정할 수
  있도록 해주는거야." 브러시는 검출과 별개 레이어가 아니라 같은 객체를 고치는
  도구이므로, 커밋 후 화면은 검출 결과와 완전히 동일해야 한다(별도 색 덧칠 금지).
  데이터(계산) 경로는 전혀 건드리지 않고 화면 표시(렌더링)만 고쳤다.

### R분석 (`app/widgets/r_roi_canvas.py`)
- `_paint_stroke_preview()`를 `_paint_committed_strokes()`(커밋된 전체
  `_stroke_overlay` 래스터)와 `_paint_current_stroke()`(드래그 중인
  `_current_stroke`만)로 분리. `paintEvent()`는 새 헬퍼 `_paint_strokes()`로
  디스패치 로직을 캡슐화해 `_mask_image is None`(검출 전)일 때만 committed
  래스터를 그리고, current stroke는 항상 그린다.
- `_paint_strokes()`를 self-check에서 QPainter 없이 검증 가능하도록 분리한 것 —
  `if __name__ == "__main__"` 블록에 fake-canvas 기반 단위 검증 2케이스 추가
  (마스크 없음→committed+current 둘 다, 마스크 있음→current만).
- `QT_QPA_PLATFORM=offscreen py -m app.widgets.r_roi_canvas` self-check 통과.

### 존분석 (`app/core/inference_engine.py` + `app/widgets/zone_canvas.py` + `app/tabs/zone_analysis_tab.py`)
- `inference_engine.py`: `reblend()` 옆에 신규 공개 함수
  `colorize_class_map(class_map, image_path_or_pil, opacity)` 추가 — 임의의
  class_map 배열을 `InferenceResult` 없이 직접 컬러화(`_colorize_and_blend()`
  재사용, 내부 구현 변경 없음).
- `zone_canvas.py`: `_paint_erase_preview()`를 `_paint_current_stroke()`로
  대체(커밋된 `_stroke_overlay` 그리기는 완전히 제거, 드래그 중 스트로크만
  유지). `_stroke_overlay`/`_rasterize_stroke`/`_rebuild_stroke_overlay`
  캐시 메커니즘 자체는 다른 참조(undo `set_state()`가 호출)가 있어 그대로
  남김. `paintEvent()`의 호출 조건도 `_current_stroke`만 보도록 단순화.
- `zone_analysis_tab.py`:
  - `_reblend_overlay()`를 `_ai_and_final_masks()`로 ai_mask/final_mask를
    구해 둘 다 있으면 `self._last_result.class_map.copy()`(사본!)에
    `corrected[ai_mask & ~final_mask] = 0`(수동 지우기→배경),
    `corrected[final_mask & ~ai_mask] = self._target_class_id`(수동 그리기→
    타겟 색)를 적용한 뒤 `engine.colorize_class_map()`으로 재합성하도록
    변경. 타겟 클래스가 없으면(= `_ai_and_final_masks()`가 `(None, None)`)
    기존 `engine.reblend()` 경로로 그대로 떨어짐(회귀 없음).
  - `_recompute_zones()`(브러시 커밋 `erase_changed`/Undo(`circles_committed`
    경유)/블랍삭제(`_on_blob_deleted`) 공유 funnel) 맨 앞에 `_show_overlay_state()`
    호출을 추가해 세 가지 커밋 경로 모두 overlay 재합성을 자동으로 받도록 함
    (개별 시그널 배선 추가 없이 기존 공유 지점 1곳만 수정 — ponytail 원칙).
  - **중요 순서 버그 발견·수정**: `_on_target_changed()`에서 기존 코드는
    `self._show_overlay_state()`를 `self._canvas.set_blob_data(labels, stats)`
    *이전*에 호출했다. `set_blob_data()`가 `_manual_strokes`/`_removed_blob_ids`를
    리셋하므로, 순서를 안 바꿨다면 새 타겟 클래스로 전환하는 순간
    `_ai_and_final_masks()`가 **이전 타겟 클래스의 stale 수동 스트로크**를
    새 class_map에 잘못 적용해 엉뚱한 위치에 보정 색이 찍히는 신규 버그가
    생길 뻔했다 — `set_blob_data()`를 `_show_overlay_state()` 앞으로 옮겨
    해결. `_setup_target_classes()`의 "검출 클래스 없음" 분기도 동일한 이유로
    `self._target_class_id = None` + `self._canvas.set_blob_data(None, None)`을
    `_show_overlay_state()` 앞으로 옮김(target_class_id=None이면
    `_ai_and_final_masks()`가 즉시 `(None, None)`을 반환해 plain reblend로
    떨어지므로 더 안전).

### `_target_cache` 공유 참조 확인 (지시사항 요구)
- 캐시(`OrderedDict[image_path] = (cache_key, result, labels, stats)`)는
  `cache_key = (cid, min_confidence, min_pixel_size)`별로 **별도의 `result`
  객체**를 만들어 저장한다(캐시 히트가 아닌 최초 `refilter()` 호출 시점마다
  새 객체). `overlay_image` 필드를 매번 새로 덮어써도 다른 `cache_key`(다른
  타겟 클래스/threshold)의 캐시된 객체는 전혀 건드리지 않는다 — 공유 참조
  문제는 **없었다**. 한 가지 기존 설계(이번 변경 전부터 있던 동작, 문서화된
  의도): 같은 타겟 클래스로 다시 전환해 캐시 히트가 나면 `set_blob_data()`가
  `_manual_strokes`를 초기화하므로 "이전에 그 타겟에서 했던 보정"은 재사용되지
  않고 사라진다(스펙 "클래스 전환으로 라벨맵이 바뀌면 이전 삭제 이력은
  의미 없음"과 동일한 정책) — 이번 작업으로 새로 생긴 문제가 아니라 기존
  정책을 그대로 따른 것.
- `result.class_map`/`raw_class_map`/`confidence_map` 등 원본 필드는 어디서도
  mutate하지 않음(`corrected = class_map.copy()`로 사본만 사용, 테스트로
  원본 불변 검증).

### self-check / 검증
- 신규 `tests/test_zone_brush_overlay_sync_2026_10_28.py` 3개:
  1. `_reblend_overlay()`가 지우기→배경(0)/그리기→타겟 id로 보정된
     `class_map` 사본을 `engine.colorize_class_map()`에 넘기는지(모킹으로
     캡처) + 원본 `class_map` 불변 확인.
  2. 타겟 클래스 없을 때 기존 `engine.reblend()` 경로로 떨어지는지(회귀 방지).
  3. `ZoneCanvas`가 커밋된 스트로크를 더 이상 별도로 그리지 않고 드래그 중
     스트로크만 그리는 디스패치 분기 확인.
- `r_roi_canvas.py`의 `__main__` self-check에 R 쪼개기 로직 검증 2케이스 추가.
- `QT_QPA_PLATFORM=offscreen py -m pytest tests/ -q` → **172 passed**
  (기존 169 + 신규 3, 회귀 없음).
- 성능 실측(4000×3000=12MP 합성 이미지, `engine.colorize_class_map` 기준
  `_MAX_OVERLAY_DIM=2048` 다운스케일 적용됨):
  - `class_map.copy()` + 두 boolean mask 대입: 약 15ms.
  - `colorize_class_map()` 자체: 약 266ms.
  - 총합 약 281ms — 기존(변경 전) `engine.reblend()` 단독 호출 약 239ms와
    같은 오더(차이는 신규 `.copy()` + mask 대입 오버헤드 ~40ms뿐). 브러시
    스트로크 커밋/Undo/타겟 전환 시 1회만 발생(매 프레임 아님)이라 체감
    지연 없음 — 기존 opacity 슬라이더 재합성과 동일한 비용 특성.

### 커밋/버전
- 스테이징: `app/core/inference_engine.py`, `app/tabs/zone_analysis_tab.py`,
  `app/widgets/r_roi_canvas.py`, `app/widgets/zone_canvas.py`,
  `docs/CHANGELOG.md`, `tests/test_zone_brush_overlay_sync_2026_10_28.py`만
  (`.codex/`, `AGENTS.md`, `data/annotations/`, `graphify-out/` 등 무관한
  untracked 항목은 제외).
- 버전: 리더 지시대로 동일 미출시 버전 `zone-v1.9.0`에 묶어 `docs/CHANGELOG.md`
  같은 절에 `### 수정` bullet만 추가(새 버전 절 생성 안 함). **단, 로컬에
  이미 `zone-v1.9.0` 태그가 현재 HEAD(`b3e26f9`)를 가리키고 있는 것을
  발견** — 이번 커밋들은 그 태그보다 나중에 생겨 태그 시점 스냅샷에는
  포함되지 않는다. 리더 지시를 그대로 따랐으나, 이미 태그된 버전에 새
  변경을 묶는 것이 맞는지(PATCH로 새 태그가 필요한지)는 리더가 한 번 더
  판단해주길 권장.
- push는 하지 않음(지시대로).

### 상태
- 구현 완료. **검증 에이전트 확인 필요** — 특히 실제 UI 골든 패스로
  (1) R분석: 검출 실행 후 브러시 그리기 1회 커밋 → 화면이 초록 레이어
  하나로만 보이는지(파란/회색 안 남는지), 드래그 중엔 파란/회색 미리보기가
  보이는지, (2) 존분석: 타겟 클래스 지정 후 브러시 지우기/그리기 각 1회
  커밋 → 해당 영역이 배경/타겟 클래스 색과 완전히 같아 보이는지(별도 색
  안 보이는지), Undo 시에도 원래 검출 색으로 정확히 복원되는지 — 이번
  세션은 self-check/pytest + 모킹 기반 유닛 검증까지만 수행(실제 QPainter
  렌더링 픽셀 비교는 하지 않음).

## 2026-10-28 — R분석 탭 "자동 검출" on/off 토글 (ROI 없이 브러시 단독 면적 계산)

- 상태: 완료.
- 사용자 요청: "R 검사 세팅에 자동 검출 on/off 추가, off 시 ROI 지정 없이
  브러시로 그린 영역만 쓸 수 있게." 리더가 코드 확인 후 설계까지 확정해
  전달 — 구현은 그 설계를 그대로 따름.
- 핵심 버그 포인트: 기존엔 ROI/검출 결과가 없으면
  `RRoiCanvas.effective_mask()`가 `None`을 반환했고, `r_analysis_tab.py`의
  면적 계산(`contour_area(eff) if eff is not None else 0`)이 이를 무조건
  0으로 강제 — ROI 없이는 브러시만으로 면적을 절대 만들 수 없었다. 이번
  수정으로 "빈 numpy bool 마스크"(all-False, `None` 아님)를 넘기도록
  통일해 `effective_mask()`가 브러시 단독 결과를 정상 반환하게 됨.
- `app/widgets/r_settings_panel.py`:
  - `QCheckBox` 추가(`_chk_auto_detect`, 기본 `True` — 하위호환). `toggled`를
    디바운스 없이 즉시 `settings_changed.emit()`에 연결(`_on_auto_detect_toggled`)
    — 바이너리 토글이라 다른 슬라이더/스핀박스의 150ms 디바운스 패턴과
    다르게 처리.
  - 꺼지면 threshold 슬라이더/라벨을 `setEnabled(False)`로 비활성화(의미
    없어지므로).
  - 공개 API `auto_detect_enabled()`/`set_auto_detect_enabled()` 추가.
  - `__main__` self-check에 기본값 True, OFF 전환 시 threshold 비활성화 +
    `settings_changed` 즉시 발화(디바운스 없이) 검증 추가.
- `app/tabs/r_analysis_tab.py`:
  - `_default_session()`에 `"auto_detect": True` 추가, `_load_session()`/
    `_on_settings_changed()`에서 세션 ↔ 패널 동기화.
  - 신규 헬퍼 `_compute_detected_mask(path, img) -> np.ndarray`(항상
    `np.zeros((h,w), dtype=bool)` 또는 실제 검출 결과를 반환, `None` 없음)로
    `_load_image()`/`_run_and_display_detection()`의 중복 로직을 통합 —
    자동검출 켜짐+ROI 있음일 때만 실제 `detect_contour_mask()` 호출, 그 외
    (꺼짐, 또는 켜짐인데 ROI 없음)는 빈 마스크.
  - 신규 헬퍼 `_sync_detect_buttons_enabled()`로 검출 버튼 3개
    (`_btn_detect_current`/`_btn_detect_cell`/`_btn_detect_all`)의 평상시
    enabled 상태를 `auto_detect_enabled()`에 동기화 — `__init__`,
    `_load_session()`, `_on_settings_changed()`에서 호출. 배치 검출 진행 중
    임시 비활성화(`_set_detect_buttons_enabled`)는 그대로 두되,
    `_on_batch_detect_finished()`의 복원 호출을 `_sync_detect_buttons_enabled()`
    로 바꿔 자동검출이 배치 도중 꺼졌으면 다시 켜지지 않게 함(일관성).
  - ROI 지정 버튼("전역 지정"/"이 이미지만 보정")은 지시대로 건드리지 않음
    — 꺼도 비활성화 안 함.
  - `_refresh_settings_summary()`에 자동검출 꺼짐 안내 접미사 추가(선택
    사항이었으나 간단해서 포함).
  - `app/core/i18n.py`에 `r_settings.auto_detect_checkbox`/
    `r_settings.auto_detect_off_suffix` 신규 키(ko/en).
  - `__main__` self-check에 신규 시나리오 추가: ROI 미지정 상태에서
    `_compute_detected_mask()`가 OFF/ON(ROI 없음) 양쪽 다 빈 마스크를
    반환하는지, 브러시 스트로크 1개를 캔버스에 직접 커밋한 뒤
    `effective_mask()`가 `None`이 아니고 면적 > 0인지, 체크박스 토글 시
    검출 버튼 3개의 enabled가 `_on_settings_changed()`를 거쳐 정확히
    반영되는지 확인.
- self-check: `py -m app.widgets.r_settings_panel`,
  `py -m app.tabs.r_analysis_tab` 둘 다 "self-check OK" 통과.
- `QT_QPA_PLATFORM=offscreen py -m pytest tests/ -q` → 172 passed, 회귀 없음.
- 버전: 리더 지시대로 동일 미출시 버전 `zone-v1.9.0`에 묶어
  `docs/CHANGELOG.md` `### 추가` 절에 bullet만 추가, `release.ini` 버전은
  변경하지 않음.
- 커밋 함(push는 하지 않음, 지시대로).

### 상태
- 구현 완료. **검증 에이전트 확인 필요** — 특히 실제 UI 골든 패스로:
  (1) 설정 팝업에서 "자동 검출 사용" 체크 해제 → 검출 버튼 3개가 실제로
  회색으로 비활성화되는지, ROI 지정 버튼은 여전히 눌리는지, (2) ROI를
  전혀 지정하지 않은 새 이미지에 브러시로 영역을 그려 커밋 → 우측 패널의
  면적/셀 판정이 0이 아닌 값으로 정상 갱신되는지, (3) 다시 체크박스를
  켠 뒤(ROI 아직 없음) 버튼이 재활성화되고 면적이 다시 0으로(검출 결과
  없음) 돌아가는지, (4) 세션을 저장했다가 다시 열었을 때 자동검출
  on/off 상태가 그대로 복원되는지. 이번 세션은 self-check/pytest +
  모킹 기반 유닛 검증까지만 수행(실제 QPainter 렌더링/마우스 드래그
  브러시 입력은 시뮬레이션하지 않음).

## 2026-10-29 — 존 분석 탭 배치 단순화 + 존 hidden/outer_name + 결과 일괄 저장 (Zone팀)

스펙: `docs/specs/zone-analysis-tab-batch-simplify-2026-10-29.md` (플래너 작성,
사용자 확정 — 배치 완료 다이얼로그는 A안 "단순 확인 메시지"). 작업 디렉토리
`D:/segmentation model-zone-analysis-tab`(worktree, `feature/zone-analysis-tab`).

- **1~3. 배치 단순화**: 민감도 슬라이더/자동검출 버튼(`_sensitivity_slider`/
  `_btn_detect`/`_on_auto_detect`) 완전 삭제. 배치 모드 콤보(`_mode_combo`,
  일괄 적용/일괄 적용 후 수정/장별 적용) 삭제 — "고정 배치" 하나만 남기고
  레시피 버튼(`_btn_recipe`)은 항상 노출. `_on_batch_process()`의 모델/
  체크포인트/추론 결과 게이팅(`_last_result`/`_model`/`_ckpt_path`/
  `_target_class_id`/`_target_classes` 체크)을 전부 제거 — 원 1개 이상 +
  대상 이미지 1장 이상만 있으면 동작.
- **4. 배치 워커 재설계**: CUDA 추론 워커 `_ZoneBatchWorker` 삭제. 2단
  파이프라인(CUDA 추론 + cv2 후처리)이던 `_ZoneBatchPostWorker`를 CUDA를
  전혀 호출하지 않는 단일 워커 `_ZoneCircleLayoutWorker`로 재작성(기준 원을
  각 대상 이미지 크기로 `scale_circles()` + 사이드카 저장만). 배치 완료
  다이얼로그는 퍼센티지 집계 표(`ZoneBatchResultDialog`) 대신 단순 확인
  메시지("N장에 영역 적용 완료…")로 교체 — 비율은 기존 "결과보기" 버튼으로.
  성공 건수는 `완료 - 오류`로 계산(`_batch_errors` 신규 집합).
- **5. 배치 후 개별 수정**: 코드 변경 없음(기존에도 되던 동작, `_on_list_image_
  selected`가 전환마다 편집 도구를 항상 재활성화) — 회귀 없음 확인만.
- **6/7. 존 hidden + 패널에서 이름변경/숨기기**: `ZoneCanvas._CircleItem`에
  `hidden: bool` 필드 추가, `get_circles()`/`circles_with_ids()`/`get_state()`/
  `set_state()` 전부 반영(5~6요소로 확장, 역호환 `*rest` 파싱). `zone_metrics.
  Circle`/`Zone`에도 동일 필드, `zones_from_circles()`에 `outer_name` 파라미터
  추가(바깥쪽 존 전용 이름 — 원에 귀속 안 됨). 숨긴 존을 표시/export 레이어에서
  거르는 공유 헬퍼 `zone_metrics.drop_hidden()` 추가(면적 계산 자체는 무변경).
  캔버스 우클릭 메뉴 + 존별 비율 패널(`_zone_list`) 우클릭 메뉴 양쪽에 "이름
  변경.../숨기기·보이기" 추가 — 패널 메뉴는 캔버스의 `_prompt_name_change()`/
  `_prompt_rename_outer_zone()`/`_toggle_hidden()`을 그대로 재사용(신규 core
  로직 없음). **디자인 검토 반영**: 숨긴 행은 패널에서 사라지지 않고 회색조
  (#6b7280) + "(숨김)" 접미사로 계속 보이며, Excel 내보내기에서만 제외.
- **8. 레시피 확장**: `hidden`은 두 저장소(zone_state_store/zone_recipe_store)
  가 이미 원 튜플을 제네릭 패스스루로 다뤄 코드 수정 없이 자동 영속화.
  `outer_name`만 양쪽에 신규 top-level 키로 추가(구버전 파일 로드 시 `None`
  기본값 폴백 — 자가진단에 레거시 포맷 로드 케이스 추가해 직접 검증).
  `ZoneRecipeDialog` 저장 이름 입력란 기본값을 `{YYYYMMDD}_recipe`로 미리 채움.
- **9. 결과 이미지 일괄 저장**: "결과보기" 버튼 아래 신규 버튼
  (`_btn_save_all_images`) — 세션 중 추론을 실행한 모든 이미지의 최신
  `overlay_image`를 선택한 폴더에 PNG로 한 번에 저장(추론 안 된 이미지 자동
  제외). 동기 루프로 충분(QThread 미사용, YAGNI — 스펙 권장).
- **디자인 검토 2건 반영**: (1) 배치 그룹박스 제목(`zone.batch_mode_group`)을
  "Zone 결정 방법"에서 "배치 처리"로 교체(모드 선택 UI가 없어졌으므로).
  (2) 존 숨김 행을 패널에서 완전히 숨기지 않고 회색조+접미사로 유지(위 6/7 항목).
- **스펙과 다르게 구현한 부분**: 배치 완료 다이얼로그를 단순 메시지로 교체할 때
  "성공 건수"를 `완료-오류`로 집계하도록 `_batch_errors` 집합을 신규 추가했다
  (스펙은 집계 방식을 명시하지 않았음) — 취소된(미완료) 이미지를 성공으로
  잘못 세지 않기 위한 보강.
- 커밋(push 안 함, 버전 태깅/release.ini 변경 안 함 — 지시대로):
  - `031d740` feat: 존 hidden/outer_name 데이터 모델 + 레시피 저장소 확장
  - `a64daa9` feat: 배치 영역적용을 추론/모델과 완전히 분리 + 패널 UI + 결과
    이미지 일괄 저장
  - `367645e` test: 배치 단순화 + 존 hidden/outer_name 데이터모델에 맞춰
    테스트 스위트 갱신
- self-check: `zone_metrics.py`/`zone_state_store.py`/`zone_recipe_store.py`
  `__main__` 자가진단 전부 OK(hidden/outer_name/drop_hidden/레거시 포맷 케이스
  포함). `py_compile` 전체 `app/` 통과.
- pytest(BUG-028 DLL 충돌 회피를 위해 파일 단위 개별 실행, 전부 통과):
  `test_zone_batch_worker.py`(14) / `test_zone_state_persistence.py`(1) /
  `test_zone_redesign_2026_10_01.py`(19) / `test_zone_edit_toolbar.py`(7) /
  `test_zone_github_13_14.py`(9) / `test_zone_step_indicator.py`(4) /
  `test_zone_brush_overlay_sync_2026_10_28.py`(3) — 총 57 passed.
- 헤드리스 스모크: `ZoneAnalysisTab()` 생성 + 캔버스 hidden/outer_name
  round-trip(undo 포함) + `_ZoneCircleLayoutWorker.run()` 스케일/저장 직접
  실행까지 확인. **참고**: `MainWindow()` 전체 생성은 이 샌드박스(offscreen,
  디스플레이 없음)에서 120초 넘게 응답이 없어 백그라운드로 넘어감(이번 라운드
  변경과 무관해 보임 — GPU 프롬프트류 블로킹 다이얼로그 추정, Zone 탭 자체
  생성은 위처럼 별도로 빠르게 확인됨). 검증 에이전트는 실제 디스플레이가 있는
  환경에서 `python main.py`로 골든 패스를 확인할 것.

### 상태
- 구현 완료. **검증 에이전트 확인 필요** — 특히 실제 UI 골든 패스로:
  (1) 모델/체크포인트 미선택 상태에서 배치 "영역 적용" 클릭 → 경고 없이 바로
  진행되고 대상 이미지들에 원이 복사되는지, (2) 배치 완료 후 단순 확인 메시지만
  뜨는지(퍼센티지 표가 뜨지 않는지), (3) 배치 적용 직후 개별 이미지를 열어
  원 드래그/삭제가 여전히 되는지(회귀 없음), (4) 존별 비율 패널에서 우클릭 →
  이름 변경/숨기기 토글 → 숨긴 존이 회색조+"(숨김)"로 패널엔 남고 Excel
  내보내기에는 빠지는지, (5) 바깥쪽 존 이름 변경(패널 우클릭, 원이 없는 행),
  (6) 레시피 저장 다이얼로그 이름 입력란에 날짜 기본값이 채워지는지 + 저장한
  레시피를 다시 불러왔을 때 outer_name/hidden이 복원되는지, (7) "결과 이미지
  일괄 저장" 버튼으로 실제 PNG 파일들이 지정 폴더에 저장되는지.

## 2026-10-30 — "바깥쪽" 존 완전 제거 (Zone 탭, 스펙 5번)

### 배경
`docs/specs/zone-analysis-tab-recipe-architecture-and-layout-2026-10-30.md` 5절 지시대로,
가장 큰 원 밖(이전의 "바깥쪽" 존)을 화면 표시/Excel export/배치 결과표/전체 결과 보기/
비율 계산 분모 전부에서 완전히 제거했다(2026-10-29 "hidden 토글 범위 밖(의도적 유지)"
결정을 명시적으로 번복). 데이터 모델 자체에서 더는 생성하지 않는다 — 단순 화면 숨김이 아님.

### 변경 내역
- `app/core/zone_metrics.py`: `zones_from_circles()`에서 `outer_name` 매개변수와
  맨 바깥 `Zone` append 로직 삭제(원 N개 -> 존 N개, 중심부+링 N-1개). `Zone`/`Circle`
  docstring, 모듈 docstring(파티션 공식)도 갱신. `zone_blob_stats()`의 "미분류" 폴백
  주석을 "이제 실제로 도달 가능"으로 갱신(원 밖 blob이 자동으로 이쪽에 떨어짐,
  신규 로직 불필요 — 스펙이 언급한 "자연스럽게 의미를 갖게 되는" 부분). `__main__`
  self-check 전면 재작성(파티션 불변식을 "원 안쪽만 파티션, 원 밖은 어느 존에도
  없음"으로 재정의, outer_name 케이스 삭제, 바깥쪽 zone 배정 테스트를 미분류 배정
  테스트로 교체). `zone_name_sort_key()`의 "바깥쪽" 리터럴 케이스는 스펙 8번 권고대로
  YAGNI 관점에서 그대로 둠(도달 불가능하지만 무해, 커스텀 이름 "바깥쪽" 대응).
- `app/widgets/zone_canvas.py`: `_outer_name` 필드 + `outer_name()`/`set_outer_name()`/
  `rename_outer_zone()`/`_prompt_rename_outer_zone()` 전부 삭제. `_zone_index_at()`를
  `int | None` 반환으로 변경(가장 큰 원 밖이면 None — 존이 없다는 뜻). `mouseReleaseEvent`
  의 존 클릭 판정에 `zone_idx is not None` 가드 추가(원 밖 클릭 시 `zone_clicked` emit
  안 함). `_paint_zone_highlight()`의 `idx == n`(바깥쪽 하이라이트) 분기 삭제,
  범위 체크를 `0 <= idx < n`으로 좁힘. `_push_undo()`/`get_state()`/`set_state()`에서
  `outer_name` 키 제거(역호환: 구버전 스냅샷에 그 키가 남아있어도 `state.get()`을
  안 쓰므로 그냥 무시됨).
- `app/core/zone_recipe_store.py`: `save_recipe()`/`load_recipe()`의 `outer_name`
  매개변수/키 제거. self-check에 구버전(outer_name 키가 남은) 레시피 파일을 역호환
  로드하는 케이스 추가(키를 무시하고 정상 로드되는지 확인).
- `app/core/zone_state_store.py`: `save_state()`/`load_state()`의 `outer_name` 키 및
  `is_empty` 판정의 `outer_name` 조건 제거. self-check에 구버전 사이드카 역호환
  케이스 추가.
- `app/widgets/zone_recipe_dialog.py`: `__init__`의 `outer_name` 매개변수/
  `_initial_outer_name`, `set_outer_name()` 호출, `result_outer_name()` 전부 삭제.
- `app/tabs/zone_analysis_tab.py`: `_ZoneCircleLayoutWorker`의 `outer_name` 매개변수/
  저장 삭제. `_compute_zone_rows()`의 `outer_name` 매개변수 삭제(모든 `zones_from_circles`
  호출부 인자 정리: `_current_zones()`, `_on_canvas_blob_clicked()`,
  `_on_view_all_results()`). `_on_open_recipe_dialog()`/`_on_batch_process()`의
  `outer_name` 전달 코드 삭제. `_on_zone_list_context_menu()`의 `circle_id is None`
  (바깥쪽) 분기 삭제(이제 모든 `_zone_list` 행이 circle_id를 가지므로 분기 자체가
  불필요 — 단순화). `_recompute_zones()`의 `circle_id = ... if zone_index < n else None`
  분기도 동일하게 단순화.
- `tests/test_zone_batch_worker.py`: `_ZoneCircleLayoutWorker` 생성자 호출 전부에서
  `outer_name` 인자 제거. `test_layout_worker_scales_circles_and_persists_outer_name`
  -> `test_layout_worker_scales_circles`(outer_name 검증 제거), `test_compute_zone_rows_
  matches_batch_path_output`의 기대 존 이름을 `["중심부", "바깥쪽"]` -> `["중심부"]`로
  수정, `test_compute_zone_rows_applies_outer_name_and_drops_hidden` ->
  `test_compute_zone_rows_drops_hidden`(원 2개로 hidden 필터링만 검증하도록 재설계),
  `test_view_all_results_with_inactive_image_sidecar_does_not_crash`의 기대 zone_names를
  `{"중심부","바깥쪽","커스텀","가장자리2"}` -> `{"중심부","커스텀"}`로 갱신.

### 역호환
2026-10-29 포맷으로 저장된 레시피(`data/zone_recipes/*.json`)/사이드카(`*.zone.json`)에
`outer_name` 키가 남아있어도 `load_recipe()`/`load_state()`가 그 키를 그냥 읽지 않고
무시하므로 KeyError 없이 정상 로드된다(역마이그레이션 스크립트 불필요, 스펙 명시 YAGNI).

### 테스트/스모크
- `app/core/zone_metrics.py`/`zone_recipe_store.py`/`zone_state_store.py` 각각
  `__main__` self-check 전부 OK(venv: `build/venv/Scripts/python.exe`).
- `pytest tests/ -k zone` — 58 passed(모든 zone 관련 테스트, 신규/수정 테스트 포함).
- `pytest tests/` 전체 — 169 passed, 1 failed(`test_training_performance.py::
  test_stop_mid_second_epoch_preserves_first_epoch_and_halts_before_third`, 이번
  변경과 무관한 trainer 쪽 기존 실패로 보임 — Zone 탭/`app/core/zone_*`/
  `app/widgets/zone_*`를 전혀 건드리지 않는 테스트).
- 헤드리스 스모크(직접 작성): `ZoneAnalysisTab()` 생성 → 원 2개 설정 →
  `_recompute_zones()` 후 `_zone_list.count() == 2`(바깥쪽 없음) 확인 →
  `_compute_zone_rows()` 결과 이름 목록에 "바깥쪽" 없음 확인 →
  `export_zone_percentages_to_excel()`로 생성한 xlsx 3개 시트(`zones`/`zones_wide`/
  `zone_blobs`) 전부에 "바깥쪽" 행 없음 확인.

### 상태
구현 완료. **검증 에이전트 확인 필요** — 특히:
(1) 원 N개 이미지에서 `_zone_list`/원 목록이 정확히 N개(바깥쪽 없음)인지 실제 UI로
확인, (2) "전체 결과 보기"/단일 Excel export 양쪽 전부에서 "바깥쪽" 행이 없는지,
(3) 2026-10-29 당시 저장된 구버전 레시피/사이드카 파일(outer_name 키 포함)이 있다면
그걸 실제로 로드해 깨지지 않는지, (4) 원 밖에 브러시로 그린 영역이 크래시 없이
"미분류"로 집계되는지, (5) 존별 비율 패널 우클릭 메뉴에서 "바깥쪽" 전용 이름변경
옵션이 더는 뜨지 않고 모든 행이 동일하게 동작하는지.

## 2026-10-30 — BUG-040 후속: 이미지 전환 캐시 2종 (원본 디코드/썸네일 + detected_ids)

스펙: `docs/specs/zone-analysis-tab-recipe-architecture-and-layout-2026-10-30.md`
7번. QA.md BUG-040 cProfile 분해(디코드+썸네일 ~0.1s, `np.unique` ~0.09s, 재계산
~0.22s)의 저위험 캐싱 2건만 범위로 한정(YAGNI, 3번 numpy 연산 자체 최적화는
별도 과제로 범위 밖).

**중요 — 동시 작업 충돌 주의**: 같은 워크트리(`D:/segmentation model-zone-analysis-tab`)
에서 다른 implementer 에이전트가 "원 설정" 아키텍처 전환(스펙 3/4번)을
`app/tabs/zone_analysis_tab.py`/`app/widgets/zone_canvas.py`에서 실시간으로
병행 수정 중이었다. 작업 중 `_on_list_image_selected()` 데코드 블록이 두
작업과 라인 단위로 겹쳐(상대 agent가 `self._act_circle.setEnabled(True)` 제거 +
주변 주석 교체) `git diff`가 혼재된 상태로 나타남을 확인. `git add -A`/파일
단위 스테이징으로는 안전하게 분리할 수 없어, HEAD 스냅샷을 스크래치패드에
복사해 내 변경만 재현한 버전을 만들고 `diff -u`로 격리된 패치를 생성 →
`git apply --check --cached`로 검증 → `git apply --cached`로 인덱스에만 스테이징
(워킹트리는 건드리지 않음) → 커밋하는 방식으로 상대 에이전트의 미완성/진행중
변경(워킹트리에만 존재)을 전혀 건드리지 않고 내 변경만 분리 커밋했다
(`git status`로 다른 에이전트 쪽 변경(`zone_canvas.py`/`zone_recipe_dialog.py`/
`i18n.py` 등)이 여전히 unstaged로 남아있음을 확인).

### 변경
- `app/tabs/zone_analysis_tab.py`:
  - `_preview_cache: OrderedDict[Path, tuple[tuple[int,int], QPixmap]]` 신설
    (LRU cap `_PREVIEW_CACHE_MAX=20`, `_target_cache`/BUG-039와 동일 패턴).
    `_on_list_image_selected()`가 `Image.open`+`convert`+`thumbnail` 대신 캐시
    적중 시 `(image_size, pixmap)`을 바로 복원 — 디스크 재디코딩 스킵. 재추론
    (`_on_run()`)해도 clear하지 않음(원본 픽셀은 추론과 무관).
  - `_detected_ids_cache: OrderedDict[Path, list[int]]` 신설(LRU cap
    `_DETECTED_IDS_CACHE_MAX=20`). `_setup_target_classes()`가 `np.unique
    (raw_class_map)` 전에 `self._image_path` 키로 캐시를 먼저 조회 — 두
    호출부(`_on_list_image_selected`/`_on_inference_result`) 모두 호출 시점에
    `self._image_path`가 해당 `result`와 일치함을 확인하고 그 키로 사용.
    `_on_run()`에서 `self._results.clear()`와 함께 clear(재추론 시 raw_class_map이
    바뀔 수 있으므로 무효화 필요), `_on_images_removed()`에서 함께 evict.
- `tests/test_zone_perf_cache_2026_10_30.py`(신규): 캐시 적중 시
  `Image.open`/`np.unique`가 **호출되지 않는지** `unittest.mock.patch`로 확인
  (`test_preview_cache_skips_decode_on_revisit`,
  `test_detected_ids_cache_skips_np_unique_on_revisit`), LRU eviction
  (`test_preview_cache_lru_evicts_oldest`), `_on_run`/`_on_images_removed` 무효화
  규칙(두 캐시의 생명주기가 다름을 검증하는 2건) — 5건 전부 통과.
- `QA.md` BUG-040 행에 이번 라운드 실측·조치 내용 추가(Open 유지, 부분 개선).
- `docs/roadmap.md` 7번 체크 완료(부분 개선 명시).

### 실측
전체 `_on_list_image_selected()`/`_setup_target_classes()`를 그대로 콜드/웜
비교하면 `_recompute_zones()`/오버레이 재합성 등 범위 밖 비용이 뒤섞여 두
캐시의 순효과가 묻혀버려(예비 측정에서 둘 다 ~700ms로 거의 동일하게 나옴),
QA.md의 cProfile 분해와 같은 단위로 두 targeted 연산만 직접 분리 측정했다
(합성 5472×3648 랜덤 노이즈 PNG, CPU만 사용, 10회 평균):
- 디코드+썸네일(`Image.open`+`convert`+`thumbnail`+`_rgb_to_qpixmap`): 콜드
  228.8ms(min 226.8/max 234.6) → 캐시 적중(dict `get`) 0.0017ms.
- `np.unique(raw_class_map)`: 콜드 110.1ms(min 104.3/max 123.5) → 캐시 적중
  0.0015ms.
- 두 구간 모두 사실상 제거(dict 조회 수준). QA.md가 기록한 cProfile 추정치
  (0.1s/0.09s)와 같은 자릿수로 일치.
- 462ms 중 남은 `_recompute_zones()`(~0.22s, `zone_blob_stats`/`zone_stats`/
  `disk_mask`)는 스펙이 이미 "범위 밖, 실측 후 재판단"으로 명시한 3번 항목이라
  이번에 손대지 않았다 — 따라서 **BUG-040은 완전히 해소되지 않음**(부분
  개선). 실 GPU/실 체크포인트 기준 전체 종단간(end-to-end) 재검증은 verifier
  몫으로 남긴다.

### 테스트
- `pytest tests/test_zone_perf_cache_2026_10_30.py` — 5 passed.
- `pytest tests/ -k zone` — 62 passed, 1 failed
  (`test_alt_wheel_resizes_selected_circle_plain_wheel_always_zooms`,
  `app/widgets/zone_canvas.py`를 건드리지 않았음에도 실패 — 동시 작업 중인
  다른 에이전트의 "원 설정" 전환(Alt+휠 제거, 스펙 3번)으로 인한 **기존
  테스트 쪽 미반영**으로 확인(`git diff`로 `wheelEvent()`의 Alt+휠 분기가
  이미 제거됐음을 확인) — 이번 캐싱 변경과 무관, 내가 수정할 범위 밖(해당
  에이전트가 자신의 커밋에서 테스트도 갱신할 것으로 예상).

### 상태
구현 완료(저위험 캐싱 2건, 범위 한정). **검증 에이전트 확인 필요** —
특히 (1) 실 GPU/실 체크포인트로 같은 이미지 재선택 시 462ms 대비 실제
개선폭(이번 구현은 디코드+np.unique 구간만 격리 측정했으므로 종단간 수치
재확인 필요), (2) `_preview_cache`/`_detected_ids_cache` 적중 시 디스크
재읽기 0회(I/O 모니터링 또는 mock), (3) 재추론(`_on_run`) 후 `_detected_ids_cache`
가 비워지되 `_preview_cache`는 유지되는지, (4) 이미지 제거(`_on_images_removed`)
시 두 캐시 모두 evict되는지. BUG-040은 **부분 개선으로 Open 유지** — 완전
해소는 `_recompute_zones()` 내부 최적화(스펙 3번, 범위 밖)가 필요.

## 2026-10-30 — Zone "원(Zone) 설정" 아키텍처 전환(스펙 3번) + 링/중심부 직접 클릭 네이밍(4번)

- 작업 위치: `D:/segmentation model-zone-analysis-tab` (브랜치 `feature/zone-analysis-tab`).
- 스펙: `docs/specs/zone-analysis-tab-recipe-architecture-and-layout-2026-10-30.md` 3번/4번.
- 커밋: `da25f5f`(feat — 앱 코드), `6729d88`(test — 테스트 갱신/추가).

### 변경 내용
- `app/widgets/zone_canvas.py`: `set_editing_enabled(bool)`(기본 True, 역호환)
  추가. False일 때 `mousePressEvent`/`mouseMoveEvent`/`mouseReleaseEvent`의
  "circle" 모드 분기를 편집(생성/이동/리사이즈)과 조회(드래그 없는 클릭 ->
  `zone_clicked`/`blob_clicked`)로 분리 — 기존 "투기적 원 생성 후 되무르기"
  우회 경로 대신 press/release 화면 좌표 거리만으로 클릭-vs-드래그를 판정하는
  더 단순한 경로를 신설(스펙 3-1 "오히려 코드가 단순해짐"). `contextMenuEvent`
  도 플래그로 가드. **Alt+휠(원 지름 조절) 기능은 플래그와 무관하게 완전히
  제거**(`_WHEEL_STEP_PX`류 상수도 제거) — 일반 휠(화면 줌)은 유지(사용자
  2026-10-30 확정, `docs/decisions-needed.md` 이미 해소됨).
- `app/tabs/zone_analysis_tab.py`: `_act_circle` 툴바 액션 완전 제거(에디트
  툴바는 브러시그리기/지우기/영역삭제/pan 4개만 남음), `_on_list_image_selected`
  의 "원 편집은 추론 결과와 무관하게 이미지만 로드되면 바로 쓸 수 있다"(7-2)
  결정 번복, `ZoneCanvas` 생성 직후 `set_editing_enabled(False)` 호출,
  캔버스 헤더 `_btn_align`/구 `_lbl_wheel_hint` 문구 제거·교체,
  `_on_open_recipe_dialog()`가 `self._canvas.get_circles()`(이미 있던 `existing`
  변수)를 `ZoneRecipeDialog`에 `initial_circles=`/`image_name=`로 전달.
- `app/widgets/zone_recipe_dialog.py`: `__init__`에 `initial_circles`/
  `image_name` 키워드 매개변수 추가 — 있으면 `_load_most_recent()` 대신
  그 값으로 캔버스를 채우고(현재 화면 원 우선, 스펙 3-5), 없으면(새 이미지)
  기존처럼 최근 레시피 자동 로드로 폴백. 창 제목에 이미지명 반영.
  `_on_apply()` 맨 앞에 "저장하고 적용(AcceptRole)/적용만 하기(ActionRole)/
  취소(RejectRole)" 3버튼 QMessageBox 추가(취소 시 모달에 머무름, 저장 선택
  시 기존 `_on_save_recipe()` 재사용). `zone_clicked` 신호를 구독해 선택된
  존 이름(중심부/링 N, `zone_metrics.zones_from_circles()`와 동일 폴백 규칙)
  라벨 + "이름 변경..." 버튼을 노출 — 클릭 시 기존 `ZoneCanvas._prompt_name_change()`
  를 그대로 재사용(신규 UI 신설 없음, 기존 우클릭 메뉴 호출부와 동일 패턴).
- `app/core/i18n.py`: `zone.batch_mode_group`(ko "원(Zone) 설정 & 배치 처리"),
  `zone.recipe_tip`(캔버스는 보기만 가능하다는 문장 추가), `zone.wheel_hint`
  (Alt+휠 문구 제거, "원 설정..." 안내로 교체) 갱신. `zone_recipe.window_title`
  단순화("— 레시피" 접미사 제거), 신규 `zone_recipe.window_title_with_image`/
  `selected_zone_label`/`save_confirm_title`/`save_confirm_msg`/
  `btn_save_and_apply`/`btn_apply_without_save` ko/en 추가.
- `docs/roadmap.md` 3번/4번 체크 완료 — **주의**: 이 편집은 동시 작업 중인
  다른 에이전트(BUG-040 캐싱, 7번)의 커밋 `c5138e9`에 함께 커밋됐다(공용
  워크트리에서 두 에이전트가 같은 파일을 편집 중일 때 `git add -A` 계열
  명령이 서로의 미반영 변경까지 같이 묶어간 것으로 추정) — 내용은 정확하나
  별도 커밋으로 분리되지 않았음을 기록해둔다.

### 테스트
- `tests/test_zone_edit_toolbar.py`/`test_zone_github_13_14.py`/
  `test_zone_redesign_2026_10_01.py` — 번복된 동작(원 편집 제거, Alt+휠 제거)
  에 맞춰 기존 단언 재작성.
- 신규 `tests/test_zone_set_circles_architecture_2026_10_30.py` — 편집
  비활성 상태에서 드래그로 원 생성/이동 불가, 우클릭 메뉴 안 열림(QMenu.exec
  호출 자체가 없음을 단언), 드래그 없는 클릭은 `zone_clicked`/`blob_clicked`
  정상 발생 + `highlighted_zone()` 갱신, 모달 생성자가 `initial_circles`
  전달 시 디스크 최근 레시피 대신 그 값을 우선 로드(없으면 폴백), 창 제목에
  이미지명 반영, 존 클릭 -> 이름변경 버튼 활성화/라벨 텍스트 갱신(+ 실제
  `_prompt_name_change()` 경로로 이름 변경 후 라벨 재갱신 확인), `_on_apply()`
  저장확인 팝업 3갈래(취소=accept 안 됨/적용만 하기=저장 없이 결과 반영) 검증.
- `pytest tests/ -k zone` — 73 passed.
- `pytest tests/` 전체 — 184 passed, 1 failed(`test_training_performance.py::
  test_stop_mid_second_epoch_preserves_first_epoch_and_halts_before_third`,
  `git stash`로 변경분 제거 후에도 동일하게 실패함을 확인 — **내 변경과
  무관한 기존 실패**). `tests/test_zone_edit_toolbar.py::
  test_batch_apply_groupbox_present_and_still_gated`,
  `tests/test_zone_step_indicator.py::
  test_steps_complete_in_order_as_ckpt_image_circles_are_set` 도 전체 스위트
  동시 실행 시 실패하지만 **스택과 무관하게 pre-existing**(동일하게 stash
  제거 후에도 실패) — 테스트 간 전역 상태 누수로 추정, 내 범위 밖이라
  손대지 않음(단독 실행 시에도 재현되므로 순서 의존 문제).
- 헤드리스 스모크(임시 스크립트, 프로젝트 미포함): `ZoneAnalysisTab` 생성 →
  이미지 로드 → 메인 캔버스 드래그로 원 생성/이동 불가 확인 → `_canvas.set_circles()`
  로 원 2개 배치(모달 없이 상태만 구성) → `_on_open_recipe_dialog()`를
  `QMessageBox.question`/`ZoneRecipeDialog.exec` 몽키패치로 통과시켜 모달이
  **현재 화면 원과 동일한 원**으로 시작함을 확인 → 모달 내 존 클릭 ->
  이름변경 버튼 활성화 확인 → 저장확인 팝업에서 "적용만 하기" 선택 -> 메인
  탭 캔버스 원이 그대로(무손실) 반영됨을 확인. `MainWindow()` 생성 시 창
  크기 1280×800 유지(BUG-021 회귀 없음)도 함께 확인.

### 상태
구현 완료. **검증 에이전트가 실제 앱(`python main.py`)을 구동해 골든패스
(이미지 로드 → 메인 캔버스 원 편집 불가 확인 → "원(Zone) 설정" 모달 열기 →
현재 원이 그대로 보이는지 → 원 이동/링 영역 클릭→이름변경 → 적용 → 저장확인
팝업 3갈래 → 레시피 저장 → 메인 화면 반영)을 확인하기 전까지 완료로 간주하지
않음**(AGENTS.md "주요 기능 추가" 분류, 이 작업도 해당). 특히 확인 요청:
(1) 실제 UI 클릭(드래그 vs 클릭 판정이 테스트의 합성 이벤트와 실제 OS 이벤트
간 차이로 다르게 동작하지 않는지), (2) 우클릭 컨텍스트 메뉴가 메인 캔버스에서
정말 아무 반응이 없는지(테스트는 `QContextMenuEvent`를 직접 호출해 확인했지만
실제 우클릭 제스처 경로 재확인 권장), (3) 레이아웃(좌측 "원(Zone) 설정 &
배치 처리" 그룹박스) 폭이 BUG-021 재발 없이 보이는지.

## 2026-10-30 — "전체 결과 보기" QThread 비동기화 (Zone 탭, 스펙 6번)

### 배경
`_on_view_all_results()`(`zone_analysis_tab.py`)가 `self._img_list.paths()`
전체를 메인 스레드 동기 for문으로 순회하며 이미지마다 `_compute_zone_rows()`
(cv2 connected-components 포함)를 호출한 뒤 `ZoneBatchResultDialog(...).exec()`
를 모달로 띄웠다 — 이미지가 많으면 그 루프 동안 GUI가 멈춘다. 스펙
`zone-analysis-tab-recipe-architecture-and-layout-2026-10-30.md` 6절.

### 변경 내용
- `app/tabs/zone_analysis_tab.py`: 신규 `_ZoneViewAllWorker(QThread)` 추가
  — `_compute_zone_rows()`(이미 순수 함수, 변경 없음)를 이미지마다 백그라운드
  스레드에서 호출해 `all_rows`/`all_blob_rows`/`skipped` 누적, `result_ready`
  시그널로 전달. 취소(`requestInterruption()`) 시 결과를 버리고 조용히
  끝남(디스크 쓰기 없는 순수 조회라 잃을 게 없음). `_on_view_all_results()`
  를 "가드(타겟 클래스 확인 + `_flush_state()`) → 워커 생성/시작"으로
  축소하고, 결과 표시는 `_on_view_all_ready()`(not-ready/skipped 안내 팝업 +
  `ZoneBatchResultDialog` 생성)로, 정리는 `_on_view_all_worker_finished()`
  (진행률 다이얼로그 close + 버튼 재활성화)로 분리.
- `QProgressDialog.setMinimumDuration(400)`을 써서 "오래 걸릴 경우에만
  표시"를 네이티브로 처리 — 스펙이 제안한 커스텀 타이머(300~500ms 지연)는
  불필요(Qt 기본 기능이 이미 제공, YAGNI로 생략).
- 취소 버튼은 기존 `_on_batch_process()`의 `QProgressDialog` 패턴을 그대로
  재사용(동일하게 cancelButtonText 전달 + `canceled` → `requestInterruption()`
  연결).
- `app/widgets/zone_batch_result_dialog.py`: `_build_long_tab()`/
  `_build_wide_tab()`의 `QTableWidgetItem` 채우기 루프를
  `table.setUpdatesEnabled(False)`로 감싸 행이 많을 때 메인 스레드 렌더링
  비용을 줄임(가상화/지연로딩 같은 과설계는 하지 않음).
- `app/core/i18n.py`: `zone.view_all_progress_label`/
  `zone.view_all_progress_title` 신규 키 2개(ko/en).

### 테스트
- `tests/test_zone_batch_worker.py::test_view_all_results_with_inactive_image_sidecar_does_not_crash`
  (BUG-036 회귀 테스트) — `_on_view_all_results()`가 비동기화되며 다이얼로그가
  더는 호출 직후 즉시 생성되지 않아 깨졌던 걸, `worker.wait()` + `QTest.qWait()`
  펌핑으로 기존 다른 워커 테스트와 동일한 패턴으로 수정(BUG-036 자체의 회귀
  검증 내용은 그대로 유지).
- 신규 `tests/test_zone_view_all_async_2026_10_30.py`:
  - `_ZoneViewAllWorker`가 직접 `.run()` 호출 시 옛 동기 for문(`_sync_reference`
    로 재현)과 바이트 단위로 동일한 `all_rows`/`all_blob_rows`를 내는지 확인.
  - 추론 결과 없는 이미지가 `skipped`에 들어가는지, 취소 시(`.start()` 후
    실제 실행 중 `requestInterruption()` — `_ZoneCircleLayoutWorker` 테스트와
    동일 전제: `.start()` 전에 걸면 플래그가 리셋돼 무효) `result_ready`가
    emit되지 않는지 확인.
  - `_on_view_all_results()` 호출 자체가 이미지 20장(120×120)에도 0.3초 이내
    즉시 리턴하는지(메인 스레드 블로킹 없음), 워커 완료 후에만 다이얼로그가
    뜨는지 확인.
  - 합성 30장(900×900) 실측: 동기 for문 254.3ms vs 워커 `.start()` 블로킹
    0.0ms(전체 계산 264.0ms는 워커 스레드로 이동) — "메인 스레드 블로킹 시간 <
    동기 버전 전체 계산 시간"을 단언.
- `pytest tests/ -k zone` — 78 passed(기존 73 + 신규 5).
- `pytest tests/` 전체 — 188 passed, 2 failed. 두 실패
  (`test_training_performance.py::test_stop_mid_second_epoch_preserves_first_epoch_and_halts_before_third`,
  `test_zone_step_indicator.py::test_steps_complete_in_order_as_ckpt_image_circles_are_set`)
  모두 `git stash`로 이번 변경분을 제거한 베이스라인에서도 동일하게
  재현됨을 확인 — **내 범위 밖, 다른 implementer의 동시 작업(레이아웃/
  스테퍼) 또는 기존 이슈로 추정, 손대지 않음**.

### 상태
구현 완료. 사소한 성능/비동기화 작업이라 AGENTS.md 기준 "실행 확인" 수준이면
충분하지만, 검증 에이전트가 실제 앱에서 이미지 다수(가능하면 20장 이상)
로드 후 "전체 결과 보기" 클릭 시 UI가 멈추지 않는지, 결과 값이 기존과 동일한지
확인하기 전까지 완료로 간주하지 않음.

## 2026-10-30 — Zone 분석 탭 레이아웃 압축(1행 통합) + 패널 비율 + "현재 이미지만 추론"

스펙: docs/specs/zone-analysis-tab-recipe-architecture-and-layout-2026-10-30.md
(1번/2번/8번) — 다른 implementer가 같은 워크트리에서 동시에 6번("전체 결과
보기" 비동기화)을 작업 중이라, 해당 영역(`_on_view_all_results`/
`ZoneBatchResultDialog`/`_ZoneViewAllWorker`)은 건들지 않았다.

### 변경 내용

- `app/tabs/zone_analysis_tab.py` `_build_ui()`:
  - **1번(레이아웃 1행 통합)**: 기존 `toolbar_row1`/`toolbar_row2` 2행을
    `ckpt_card`의 단일 `QHBoxLayout`(`toolbar_row1`)으로 합침. 순서:
    체크포인트 열기 → 상태점(●) → 파일명(elide) → "자동" 배지 → 진행바 →
    타겟클래스 입력/콤보 → stretch → **"현재 이미지만 추론"**(8번, 신규) →
    AI신뢰도 슬라이더 → 픽셀threshold 스핀 → 편집 툴바(브러시그리기/
    브러시지우기/영역삭제/pan + 브러시크기 스핀 + undo) → 추론 실행 버튼.
  - "AI 신뢰도:"/"픽셀 threshold:"/"타겟(녹) 클래스:"/브러시크기 텍스트
    라벨을 전부 제거하고 위젯 자체의 기존 `setToolTip()`(또는 신규
    `zone.target_class_label` 툴팁)으로 흡수. `lbl_mode`("추론 방식:
    sliding window (고정)") 상시 라벨도 제거하고 `_btn_run.setToolTip()`으로
    이동.
  - `_edit_toolbar`는 원래 캔버스 헤더(`toolbar_header_layout`)에
    배치돼 있었음을 코드 대조로 확인(스펙의 "row2에 있다"는 서술은 실제
    코드와 달랐음) — ckpt_card로 옮기며 캔버스 헤더 쪽의 중복
    `addWidget(self._edit_toolbar)` 호출을 제거(위젯은 레이아웃 1곳에만
    속할 수 있어, 제거하지 않으면 마지막 addWidget이 실제 배치를 덮어씀).
  - `_lbl_ckpt`에 `setMaximumWidth(140)` 추가, `_apply_checkpoint()`에서
    `QFontMetrics.elidedText(..., ElideMiddle, 140)`로 축약 + 풀네임은
    `setToolTip()`.
  - `_lbl_model_info` 중복 제거: `_apply_checkpoint()`의 **성공(초록)**
    분기(프리셋 모델 로드 성공)에서만 `.hide()`하고 같은 문구를
    `_lbl_ckpt_dot.setToolTip()`으로 이동. 에러(빨강)/커스텀코드필요(노랑)
    분기는 `.show()`를 추가해 기존처럼 노출(성공 분기에서 숨긴 뒤 다시
    보여야 하므로 필요한 최소 변경).
  - **2번(패널 비율/확장)**: `side_layout.addWidget(self._zone_list,
    stretch=2)`(기존 1 → 2, `_circle_list`는 1 유지). `left`/`side`
    위젯의 `setMaximumWidth(...)` 호출 삭제(다른 탭과 동일한 "폭 상한
    없음" 원칙), `setMinimumWidth`(180/160)만 유지. `splitter` 초기
    `setSizes`/`setStretchFactor`는 스펙 명시대로 그대로 둠.
  - **8번("현재 이미지만 추론")**: `_btn_run_current` 신규 버튼. `_on_run()`
    본문을 `_run_inference(current_only: bool)` 공유 헬퍼로 추출 —
    `_on_run()`은 `current_only=False`, 신규 `_on_run_current()`는
    `current_only=True`로 각각 호출만 위임(가드/워커 배선 완전히 동일 경로
    재사용). 핵심 회귀 포인트: 기존엔 `_on_run()`이 `self._results`/
    `_target_cache`/`_detected_ids_cache`를 **전체 `.clear()`** 했는데,
    "현재 이미지만 추론"은 이름대로 다른 이미지 결과를 건드리면 안 되므로
    재추론 대상 `paths`(1장 또는 전체)에 대해서만 `.pop(p, None)`으로
    선택적 evict하도록 변경. 전체 추론(`_on_run`)의 `paths`는 항상
    목록 전체라 기존 `.clear()`와 동일한 결과가 나와 회귀 없음.
    `_on_inference_finished()`에 `_btn_run_current.setEnabled(True)` 추가.
- `app/core/i18n.py`: `zone.btn_run_current`/`zone.run_current_tip`
  신규 키 2개(ko/en).

### 테스트

- 신규 `tests/test_zone_layout_compact_2026_10_30.py`:
  - BUG-021 폭 회귀 게이트 — `ZoneAnalysisTab().minimumSizeHint().width()`
    실측 990px(≤1280 통과, 폴백 압축 불필요).
  - ckpt_card 1행 통합 확인(주요 위젯들의 `parentWidget()`이 전부
    `ckpt_card`인지).
  - 패널 stretch 1:2 확인(`side_layout.stretch(circle_idx/zone_idx)`).
  - `left`/`side` `maximumWidth()`가 `QWIDGETSIZE_MAX`(무제한)인지,
    `minimumWidth()`는 180/160 유지되는지.
  - "현재 이미지만 추론" 핵심 회귀: 다른 이미지(`p2`)의 `_results`/
    `_target_cache`/`_detected_ids_cache` 항목이 재추론 후에도 보존되는지
    (동일 객체 identity까지 확인).
  - "현재 이미지만 추론"이 워커에 현재 이미지 1장만(`[p2]`) 전달하는지
    (리스트에 3장 로드된 상태에서 확인).
- `pytest tests/test_zone_layout_compact_2026_10_30.py` — 6 passed.
- `pytest tests/ -k zone` 2회 실행 — 둘 다 내 변경과 무관한 기존 플레이키
  1건(`test_zone_step_indicator.py::test_steps_complete_in_order_as_ckpt_image_circles_are_set`,
  1회차엔 `test_zone_edit_toolbar.py`의 동일 증상도 같이 실패) 외엔 전부
  통과. 원인 조사: 두 테스트 모두 `Path("a.png")` 리터럴(비-tmp_path)을
  재사용하는데, `test_zone_edit_toolbar.py::test_batch_apply_groupbox_present_and_still_gated`
  (106행)가 `zone._canvas.set_circles(...)`로 실제 원을 세팅한 뒤
  `circles_changed`가 디바운스 `_save_timer`(500ms)를 건드리고, 테스트
  종료 후에도 타이머가 나중에(다른 테스트의 이벤트루프 펌핑 중) 발화해
  저장소 경로(repo 루트)에 `a.zone.json`을 비결정적으로 남긴다 —
  `_on_list_image_selected()`가 사이드카를 자동 복원하므로, 같은 리터럴
  경로를 쓰는 `test_zone_step_indicator.py`가 그 잔재를 주워 원이 이미
  있는 것처럼 동작해 스텝 상태가 달라짐. **단독 실행 시 두 테스트 모두
  통과**(격리 확인), 내 변경이 원인이 아님을 확인(`_on_list_image_selected`/
  `_save_timer`/해당 테스트 파일 전부 이번 라운드에서 건드리지 않음) —
  다른 implementer도 같은 날 로그에 동일 증상을 `git stash` 베이스라인
  대조로 재확인함(기존 이슈, 내 범위 밖, 손대지 않음). 테스트 실행 중
  생성된 `a.zone.json`/`b.zone.json` 잔재 파일은 매번 정리(git 미추적
  상태로 복원).

### 상태

구현 완료. 레이아웃/버튼 추가 수준(사소한 변경)이라 AGENTS.md 기준
"실행 확인" 수준이면 충분하나, 검증 에이전트가 실제 앱에서 체크포인트
열기 → 1행 레이아웃 확인 → "현재 이미지만 추론" 클릭 후 다른 이미지
결과가 남아있는지 확인하기 전까지 완료로 간주하지 않음.

## 2026-10-30 — zone 테스트 access violation(QThread 잔류 시그널) 수정

- 상태: 완료(검증 에이전트 확인 전까지 미완료로 간주).
- 재현: `pytest tests/ -k zone -v`를 한 프로세스로 실행하면
  `test_zone_set_circles_architecture_2026_10_30.py::
  test_editing_disabled_blocks_circle_creation_by_drag`의 `_make_canvas`가
  `_APP.processEvents()`를 호출하는 순간 Windows fatal exception:
  access violation으로 pytest 프로세스 자체가 죽음. 단독 실행(해당
  파일만)하면 10개 전부 통과 — 선행 테스트와의 상호작용으로만 재현.
- **범인 특정**: `tests/test_zone_layout_compact_2026_10_30.py::
  test_run_current_only_sends_single_path_to_worker`. `engine.run_sliding_window`를
  모킹하지 않은 채 `tab._on_run_current()`를 호출해 실제
  `_ZoneInferenceWorker`(QThread)를 `.start()`시키고, `tab._model = object()`
  (유효하지 않은 모델)이라 워커가 `run_sliding_window()` 호출 중 예외를
  던져 `failed` 시그널을 emit함. 테스트는 `finally`에서
  `tab._worker.wait(5000)`로 **OS 스레드 종료만** 기다리고, 큐드
  시그널(`failed`/`finished`)을 펌핑하는 `QTest.qWait()`/
  `_APP.processEvents()`를 호출하지 않은 채 바로 `tab.close()`로
  테스트를 끝냈다(바로 위 테스트
  `test_run_current_only_preserves_other_images_results`는 동일 상황에서
  `QTest.qWait(50)`로 정확히 펌핑하고 있어서 대조군이 됨).
- **근본 원인**: `QThread.wait()`는 스레드가 멈추는 것만 보장하고, 그 전에
  이미 포스팅된 큐드 시그널 이벤트가 메인 스레드 이벤트 루프에서
  **삭제·전달되는 것까지는 보장하지 않는다**. 범인 테스트가 끝나고
  `tab`(및 `tab._worker`)이 GC된 뒤에도, 해당 큐드 시그널은 애플리케이션
  이벤트 큐에 그대로 남아있다가, 한참 뒤(다른 테스트 파일) 아무
  관련 없는 `_APP.processEvents()` 호출에 의해 비로소 전달되면서 이미
  해제된 객체를 건드려 access violation을 냈다. 추가로 프로덕션 코드
  점검: `ZoneAnalysisTab`은 `_worker`/`_post_worker`/`_view_all_worker`
  생성 시 `super().__init__()`에 parent를 전달하지 않아 Qt의 부모-자식
  소유권으로도 보호되지 않았고, `closeEvent` 오버라이드가 전혀 없어
  탭/창이 추론 중에 닫히면 실제 앱에서도 동일 패턴의 잠재 실버그가
  있었음(테스트만의 문제가 아니었음).
- **수정**:
  - 테스트(`tests/test_zone_layout_compact_2026_10_30.py`): `worker.wait(5000)`
    뒤에 `QTest.qWait(50)` 추가해 큐드 시그널을 테스트 안에서 즉시
    펌핑(기존 `test_run_current_only_preserves_other_images_results`와
    동일 패턴 재사용, 새 패턴 발명하지 않음).
  - 프로덕션(`app/tabs/zone_analysis_tab.py`): `ZoneAnalysisTab.closeEvent()`를
    `keyPressEvent()` 바로 뒤에 추가 — 닫힐 때 `_worker`/`_post_worker`/
    `_view_all_worker` 중 실행 중인 게 있으면 (취소 가능한 워커는
    `requestInterruption()` 먼저 호출한 뒤) `wait()`로 완전히 끝날 때까지
    기다리고 `super().closeEvent(event)` 호출. 새 스레드 관리 프레임워크
    등 과설계 없이 최소 방어만 추가.
- **재검증**: `pytest tests/ -k zone -v` 4회 연속 실행 — 전부 84 passed,
  크래시 없음. `pytest tests/` 전체 2회 실행 — `test_training_performance.py::
  test_stop_mid_second_epoch_preserves_first_epoch_and_halts_before_third`
  1건만 실패(기존에 알려진 트레이너 관련 무관 flaky, 이번 수정과 무관,
  범위 밖이라 손대지 않음). `test_zone_edit_toolbar.py`/
  `test_zone_step_indicator.py`의 `Path("a.png")` 공유 파일 오염 flaky는
  이번 실행에서 재현되지 않았고, 내 수정이 그 경로를 건드리지 않아
  영향 없음.
- 커밋: `f4e5a36` — "fix: zone QThread 워커 잔류 시그널이 다른 테스트에서
  access violation 유발하는 버그 수정" (`feature/zone-analysis-tab` 브랜치,
  워크트리 `D:/segmentation model-zone-analysis-tab`).
- 참고(향후 비슷한 QThread 테스트 작성 시): `QThread.start()`로 실제
  스레드를 돌리는 테스트는 `.wait()`만으로 끝내지 말고, 큐드 시그널을
  소비할 `QTest.qWait(N)`(또는 동등한 이벤트 루프 펌핑)을 반드시 함께
  호출해야 한다 — 그렇지 않으면 테스트 자체는 통과해도 잔류 시그널이
  프로세스 전역 이벤트 큐에 남아 전혀 무관한 나중 테스트에서 크래시를
  유발할 수 있다.
- 검증 에이전트 확인 필요: 위 재검증은 내가 직접 수행한 것으로, 리더
  지침상 별도 검증 에이전트의 확인 전까지는 "완료"로 보지 않음.

## 2026-10-30 — BUG-047 Zone "원 설정" — 의미 없어진 확인팝업 제거

- 상태: 완료(검증 에이전트 확인 필요).
- 대상: `feature/zone-analysis-tab` 브랜치, 워크트리
  `D:/segmentation model-zone-analysis-tab`.
- 배경: 검증 에이전트가 2026-10-30 레시피 아키텍처 전환 라운드(스펙
  3번, `da25f5f`) 골든패스 검증 중 발견한 P3. `ZoneAnalysisTab.
  _on_open_recipe_dialog()`가 메인 캔버스에 원이 있을 때 "기존 원
  발견 / 기존 원을 레시피로 교체하시겠습니까?"
  (`zone.existing_circles_title`/`_msg`) 확인팝업을 먼저 띄웠는데,
  이 문구는 모달이 디스크의 "최근 레시피"를 자동 로드하던 구
  아키텍처(2026-10-01 라운드 E) 시절 그대로였다. 이번 라운드로 모달이
  항상 `initial_circles=existing`(현재 화면 원)으로 시작하도록
  바뀌면서 "교체" 개념 자체가 없어져, "예"를 눌러도 레시피로 교체되지
  않고 모달이 그냥 현재 원을 보여줄 뿐이었고, "아니오"를 누르면 모달
  자체가 전혀 열리지 않아 스펙에 없는 의미 없는 게이트로 남아있었다.
- 조사: `_on_open_recipe_dialog()` 코드와 `ZoneRecipeDialog` 생성자를
  직접 읽고, 디스크 자동 로드 폴백이 다른 경로로 아직 남아있는지
  grep으로 확인했다 — 모달 내부에 `initial_circles`가 빈 경우에만
  쓰는 최근 레시피 폴백이 있지만, 이는 메인 탭의 "기존 원 있음"
  분기와는 무관(메인 캔버스에 원이 있으면 항상 `existing`을 넘겨
  그 폴백이 작동할 일이 없음). 확인팝업을 되돌릴 근거 있는 용도를
  찾지 못해 YAGNI로 완전 제거를 선택(과설계 금지, 가장 단순한 수정).
- 변경 내역:
  - `app/tabs/zone_analysis_tab.py`: `_on_open_recipe_dialog()`에서
    `QMessageBox.question` 확인 분기 삭제 — 버튼 클릭 시 바로
    `ZoneRecipeDialog`를 연다.
  - `app/core/i18n.py`: 다른 호출부가 없음을 grep으로 재확인 후
    `zone.existing_circles_title`/`zone.existing_circles_msg`(한국어/
    영어 양쪽) 키 삭제.
  - `tests/test_zone_set_circles_architecture_2026_10_30.py`: 회귀
    테스트 `test_open_recipe_dialog_skips_confirm_popup_when_circles_
    exist` 추가 — `QMessageBox.question`이 호출되면 즉시 터지는
    가드를 걸어두고, 캔버스에 원이 있는 상태로 `_on_open_recipe_
    dialog()`를 호출해 팝업 없이 모달이 현재 화면 원(`initial_
    circles`)으로 바로 열리는지 확인.
  - `QA.md`: BUG-047을 Open Issues에서 Closed Issues로 이동, 근본
    원인/수정 내용 기록.
- 검증: `python -m py_compile app/tabs/zone_analysis_tab.py
  app/core/i18n.py` 통과. `pytest tests/test_zone_set_circles_
  architecture_2026_10_30.py -q` 11 passed(신규 회귀 테스트 포함).
  `pytest tests/ -k zone -q` 85개 중 84 passed — 유일한 실패
  `test_zone_step_indicator.py::test_steps_complete_in_order_as_ckpt_
  image_circles_are_set`는 `git stash`로 수정 전 코드를 복원해 동일하게
  재현됨을 직접 확인한 기존 무관 버그(이번 수정과 무관, 손대지 않음).
- 커밋: `8dbcba2` — "fix: Zone "원 설정" 모달 — 의미 없어진 "기존 원
  발견" 확인팝업 제거 (BUG-047)".
- 검증 에이전트 확인 필요: 위 테스트/회귀 확인은 내가 직접 수행한
  것으로, 리더 지침상 별도 검증 에이전트의 확인 전까지는 "완료"로
  보지 않음. push는 하지 않았다 — 리더가 사용자 확인 후 직접 push.

## 2026-11-02 — Zone 분석 탭 레이아웃 미세조정 + 오버레이 토글 + 바깥쪽 클릭 선택해제 (5건)

기획 스펙: `docs/specs/zone-analysis-tab-layout-and-overlay-toggle-2026-11-02.md`.
디자이너와 병행 작업 — 디자이너가 작업 중 캔버스 헤더 배치 권장안(휠 안내 문구는
별도 얇은 행으로 분리 유지, eye 토글은 undo 바로 뒤 구분선 없이)을 전달해 그대로
반영했다(근거: `docs/agents/design-log.md` 2026-11-02 항목, Artifact
https://claude.ai/artifact/QtHRaDD66quSef2PbMpQPW).

- 상태: 구현 완료, **검증 에이전트 확인 대기**.
- 변경 파일:
  - `app/widgets/zone_canvas.py` — req5. `mouseReleaseEvent()`의 두 클릭 분기
    (편집비활성 814~835행대, 원생성취소 836~865행대)에 `zone_idx is None`이고
    `self._circles`가 있을 때 `set_highlighted_zone(None)` +
    `zone_clicked.emit(-1)` 추가. `zone_clicked` 시그널 docstring에 "-1 =
    바깥쪽/선택 해제" 명시.
  - `app/tabs/zone_analysis_tab.py` — req1/2/3/4.
    - req1: `_btn_run_current`를 `_btn_run` 바로 앞으로 이동(두 버튼 인접).
    - req2: `_edit_toolbar`를 `ckpt_card`(1행)에서 빼내 캔버스 헤더의
      `opacity_row`(오버레이 불투명도와 같은 QHBoxLayout)로 이동. `toolbar_header`
      (휠 안내 문구)는 디자인 권장안에 따라 별도 행으로 분리 유지 — 1행 완전
      통합은 창 축소 시 보조설명이 핵심 컨트롤보다 먼저 깨지는 문제로 비권장.
    - req3: `_conf_slider`/`_min_px_spin` 앞에 각각
      `zone.ai_confidence_label`/`zone.pixel_threshold_label` `QLabel` 재추가
      (기존 i18n 키 재사용, 신규 키 없음).
    - req4: `_act_overlay_visible`(체크 가능 눈 아이콘 QAction) 신규 —
      `r_analysis_tab.py` 289~295행 패턴 이식, 디자이너 권장 위치(undo 바로
      뒤, 구분선 없음)에 배치. `_toggle_overlay()`를 반전 로직만 남기고
      `_set_overlay_visible(bool)`(값을 정하는 로직, QAction 체크 상태 동기화
      포함)로 분리해 버튼↔F키(기존 이중 경로 — 캔버스 `overlay_toggle_requested`,
      탭 자신의 `keyPressEvent`) 양방향 동기화 확보. `BrushToolbar` 클래스 자체는
      수정하지 않음(Zone 탭 전용 로컬 액션).
  - `app/core/i18n.py` — req4용 신규 키 1쌍 `zone.overlay_visible_tip`(ko/en).
  - `tests/test_zone_layout_compact_2026_10_30.py` —
    `test_ckpt_card_is_single_row_no_second_toolbar_layout()`을 `_edit_toolbar`의
    새 부모(오버레이 불투명도 슬라이더와 공통 부모) 기준으로 갱신.
  - `tests/test_zone_set_circles_architecture_2026_10_30.py` — req5 회귀 테스트
    `test_editing_disabled_click_outside_all_circles_deselects` 추가(중심부 클릭
    후 바깥쪽 클릭 -> 하이라이트 해제 + `zone_clicked(-1)` 확인).
  - `tests/test_zone_overlay_toggle_2026_11_02.py`(신규) — req4 양방향 동기화
    4종(초기 체크 상태, 캔버스 F키 신호, 버튼 토글, 탭 자신의 keyPressEvent 경로)
    회귀 테스트.
  - `release.ini`(1.12.0 → 1.13.0, MINOR), `docs/CHANGELOG.md`([zone-v1.13.0]
    항목 추가), `docs/roadmap.md`(해당 라운드 체크박스 5/1+2+3/4 완료 처리).
- 검증:
  - `pytest tests/test_zone_set_circles_architecture_2026_10_30.py -q` 12
    passed(신규 포함).
  - `pytest tests/test_zone_layout_compact_2026_10_30.py -q` 6 passed
    (BUG-021 게이트 포함).
  - `pytest tests/test_zone_overlay_toggle_2026_11_02.py -q` 4 passed.
  - `pytest tests/ -k zone -q` 89 passed, 1 failed —
    `test_zone_step_indicator.py::test_steps_complete_in_order_as_ckpt_image_
    circles_are_set`. `git stash`로 이번 변경 전 코드로 되돌려 동일하게
    재현됨을 직접 확인(이번 수정과 무관한 기존 버그, 손대지 않음).
  - BUG-021 실측: `ZoneAnalysisTab().minimumSizeHint().width()` = **1191px**
    (≤ 1280, 안전 — 2번 항목으로 `_edit_toolbar`가 빠지며 생긴 폭 여유가
    3번 라벨 재노출분을 상쇄하고도 충분히 남음).
  - 버튼↔F키 양방향 동기화 수동 재현(스크립트): 캔버스 신호 → 버튼 체크
    해제, 버튼 toggle → 상태 반전, 탭 자신의 `_toggle_overlay()` 직접 호출 →
    버튼도 동기화 — 전부 확인, 무한 재귀 없음.
  - `py -3 scripts/generate_version_info.py` → "Generated release metadata
    for 1.13.0" 확인.
- 커밋(5건, `feature/zone-analysis-tab`):
  - `31a6d28` feat: Zone 캔버스 — 바깥쪽(모든 원 밖) 클릭 시 선택 해제 (req5)
  - `76b2510` feat: Zone 분석 탭 — 상단 툴바 레이아웃 재배치(버튼 인접+라벨
    재노출+브러시툴바 이동)
  - `2647c24` feat: Zone 분석 탭 — 오버레이 보기/숨기기 토글 버튼 추가 (req4,
    F 단축키 양방향 동기화)
  - `43eef5f` docs: zone-v1.13.0 — 레이아웃 미세조정+오버레이 토글+바깥쪽
    클릭 선택해제 라운드 반영
- `docs/agents/design-log.md`/`docs/agents/planning-log.md`는 다른 에이전트가
  병행 작업 중이던 미커밋 변경이라 내 커밋에 포함하지 않음(디자이너/기획
  에이전트가 각자 커밋). `docs/roadmap.md`는 체크박스 토글이 implementer
  책임 범위라 내 커밋(`43eef5f`)에 포함.
- 검증 에이전트 확인 필요: 위는 내가 직접 수행한 pytest/스크립트 확인이며,
  리더 지침상 별도 검증 에이전트의 실제 UI 조작/실행 확인 전까지는 "완료"로

## 2026-11-02 — BUG-048(P2) 수정: Zone 캔버스 헤더 QToolBar 오버플로

- 상태: 완료(코드 측 수정+자동 테스트 확인 — 리더 지침상 사소한 버그 수정은
  별도 검증 에이전트 재호출 없이 리더가 직접 실행 확인하기로 함, 아래 "검증"
  절은 내가 직접 수행한 것).
- 작업 디렉토리: `D:/segmentation model-zone-analysis-tab`(worktree,
  `feature/zone-analysis-tab`).
- 근본 원인: `app/tabs/zone_analysis_tab.py`의 `canvas_panel`(스플리터
  가운데 위젯)에 `setMinimumWidth()`가 전혀 없었다(좌측 `left`는
  `setMinimumWidth(180)` 있음). 좌측 패널을 스플리터로 넓히면 캔버스 패널
  폭에 하한이 없어 제한 없이 좁아지고, 그 안의 `opacity_row`(`_edit_toolbar`
  브러시 도구모음 + 구분선 + 오버레이 불투명도 라벨/슬라이더/%)가 Qt 표준
  QToolBar 오버플로를 일으켜 undo·eye(오버레이 토글) 버튼이 "…" 안에 숨었다.
- 수정: `canvas_panel.setMinimumWidth(780)` 1줄 추가(`splitter.addWidget
  (canvas_panel)` 직전). 780 = 실측(offscreen QPA,
  `opacity_row.sizeHint().width()`) 744px + 여유 36px. 대안(슬라이더
  `QSizePolicy` 축소 우선순위 조정, `QToolBar` 설정 변경)은 검토했으나 지시대로
  1순위(최소폭 지정)로 충분히 해결돼 추가 변경 없음 — 최소 diff 원칙.
- 검증(직접 수행):
  - offscreen QPA에서 `splitter.setSizes([700, 300, 180])` 극단값 재현 →
    수정 전 `canvas_panel.width()`가 300까지 줄어 undo/eye 버튼
    `isVisible()==False`(오버플로 재현) → 수정 후 `canvas_panel.width()`가
    780으로 클램프되고(좌측 434, 우측 160 — 둘 다 각자 최소폭 이상) 두
    버튼 모두 `isVisible()==True`.
  - 기본 스플리터 비율([200, 700, 180], 1400×800 창)에서는 캔버스 패널이
    이미 780px보다 넓어(994px) 영향 없음 재확인.
  - 신규 회귀 테스트 `tests/test_zone_bug048_toolbar_overflow_2026_11_02.py`
    2건(극단값 재현 + 기본 비율 회귀 방지) 추가.
  - `pytest tests/ -k zone -q`: 91 passed, 1 failed
    (`test_zone_step_indicator.py::test_steps_complete_in_order_as_ckpt_image_circles_are_set`
    — 사전 존재하는 BUG-049 플레이키, 이번 수정과 무관함을 격리 재실행으로
    재확인). 실행 중 생성된 `a.zone.json`/`b.zone.json`(BUG-049의 CWD 오염
    증상)은 매 실행 후 삭제, `git status` clean 확인.
  - `py -3 scripts/generate_version_info.py` → "Generated release metadata
    for 1.13.1" 확인.
- 버전: `release.ini` 1.13.0 → 1.13.1(zone-v1.13.1, PATCH — 호환 버그 수정).
  `docs/CHANGELOG.md`에 `[zone-v1.13.1] 2026-11-02` 항목 추가.
- `QA.md`: BUG-048을 Open → Closed로 갱신(근본 원인/수정 내역/검증 결과를
  같은 행에 추가, 기존 BUG-043~045와 동일한 "제자리 갱신" 컨벤션 — 별도
  Closed 테이블로 물리적 이동은 하지 않음, 이 파일의 기존 관례를 따름).
- 커밋(`feature/zone-analysis-tab`): `5cf0777` fix: Zone 캔버스 헤더 —
  canvas_panel 최소폭 지정으로 undo/eye 버튼 오버플로 방지 (BUG-048).
- 검증 에이전트 확인 필요: 리더 지침(AGENTS.md)상 "사소한 버그 수정"은
  리더가 직접 실행 확인하는 것으로 이번 라운드에 합의됐으나, 구현
  에이전트 본인의 확인만으로 최종 "완료"로 간주하지 않는다는 공통 규칙은
  동일하게 적용된다 — 리더의 재현 전/후 실행 확인을 권장.
  보지 않는다. push는 하지 않았다 — 리더가 사용자 확인 후 직접 push.

## 2026-11-10 — R 분석 탭 ROI 선택+삭제 / 블랍 선택+삭제 (존 분석 탭 에디션 브랜치)

- 상태: 구현 완료 — **검증 에이전트의 실제 UI 조작(골든 패스) 확인 필요**
  (사용자 요청 "roi는 선택시 지울 수 있는 기능을 만들어줘. blob을 선택할 수
  있는 기능도 만들고 roi도 선택할 수 있게 만들면 좋겟어" — 주요 기능 추가,
  정적 검토만으로 완료 처리 불가).
- 대상 브랜치/경로: `feature/zone-analysis-tab`, 워크트리
  `D:\segmentation model-zone-analysis-tab`.
- 스펙: `docs/specs/r-analysis-tab-roi-blob-select-delete-2026-11-10.md`(기획
  에이전트 작성, 설계 결정 1~7 + 영향 파일별 변경사항 + 엣지케이스 7건 +
  검증 체크리스트 12건 포함) — 그대로 구현.
- `app/widgets/r_roi_canvas.py`(핵심, 스펙 실행 순서대로 단일 흐름 진행):
  - 데이터 모델: `_roi_selected`, `_selected_blob_id`, `_blob_labels`/
    `_blob_stats`(파생값, 영속화 안 함), `_deleted_blob_regions`(진짜 영속
    데이터 — 라벨 id가 아니라 이미지 좌표 bbox 목록, 설계 결정 3),
    `_blob_delete_mask`(파생 캐시), `_base_mask_cache`/`_base_mask_cache_key`,
    `_press_orig_pt`.
  - `_base_mask()` 신규(설계 결정 4) — 삭제가 없으면 `_detected_mask`를
    identity 그대로 반환해 `effective_mask()`의 기존 P0 증분 캐시가 삭제
    없는 일반 경우 그대로 유지되게 함(성능 회귀 없음). `effective_mask()`의
    `_detected_mask` 참조 3곳을 `_base_mask()`로 교체.
  - 마우스: `mousePressEvent`에서 ROI 핸들/내부 직접 클릭 시 즉시
    `_roi_selected=True`; `mouseReleaseEvent`의 "드래그가 너무 작아 생성
    취소" 분기에 `_press_orig_pt` 기준 블랍 히트테스트를 끼워 넣어 클릭
    위치에 블랍이 있으면 선택, 없으면 전체 선택 해제(기존 클릭-vs-드래그
    판정 재사용, 신규 모드 추가 없음 — 설계 결정 1·2).
  - 키보드: `keyPressEvent`에 `self._mode == "roi"` 가드 + Delete/Backspace
    분기 — 블랍 선택 시 `_delete_selected_blob()`, ROI 선택 시
    `set_roi(None)`(기존 undo 포함 메서드 재사용).
  - 렌더링: `_paint_roi()` 선택 시 `_COLOR_SELECTED`(255,200,0)+펜 두께 3,
    `_paint_deleted_blob_regions()` 신규(`ZoneCanvas._paint_removed_blobs()`
    1:1 포팅, bbox 근사 — ponytail 알려진 한계, 설계 결정 3과 동일 트레이드
    오프), `paintEvent()`에서 strokes 다음/roi 이전에 호출, `_select_blob()`이
    `OverlayViewer.set_highlight_rect()` 재사용.
  - 신규 시그널 `blob_deleted = pyqtSignal(int)`(Zone과 동일 시그니처).
  - `set_detected_mask()`: `_recompute_blob_labels()` 호출 추가 + 선택 상태
    리셋(엣지케이스 2), `_deleted_blob_regions`는 리셋하지 않음(설계
    결정 3의 핵심 보장 — threshold 등 설정 변경마다 호출되는 메서드가 삭제
    이력을 지우면 회귀).
  - `get_state()`/`set_state()`: `removed_blob_regions` 키 추가(역호환
    `state.get(..., [])`), `set_state()`가 선택 상태도 리셋(엣지케이스 4).
  - self-check(실제 `RRoiCanvas` 위젯 생성, `QT_QPA_PLATFORM=offscreen`) 4건
    추가: (1) `_select_blob()`/`_deselect_all()` 상태 전환, (2) 블랍 삭제
    전후 `effective_mask()` 픽셀 수 100 감소 확인, (3) 삭제 후
    `set_detected_mask()` 재호출(threshold 변경 시뮬레이션)해도
    `_deleted_blob_regions` 유지 확인, (4) Delete 키 디스패치 — 블랍
    선택/ROI 선택 각각 분리 삭제 확인 + brush/pan 모드 가드 확인(엣지케이스
    10 겸용).
- `app/tabs/r_analysis_tab.py`: 스펙이 지정한 7개 지점 모두 배선 —
  `_default_image_data()`/`_load_session()`/`_do_save()`/`_load_image()`/
  `_clear_current_image()`/`_on_canvas_edited()`에 `removed_blob_regions` 키
  추가, `_build_center_panel()`에 `blob_deleted` 시그널 2줄 연결(기존
  `erase_changed` 연결과 동일 패턴). 버튼 추가 없음(스펙 설계 결정 1 —
  BUG-050/051 폭 예산 리스크 회피, 키보드 Delete/Backspace만 제공).
  self-check 골든 패스 1건 추가: 실제 이미지(두 개의 분리된 사각 블랍) →
  검출 → 블랍 선택 → Delete → area 감소 확인 → `_do_save()` → 관계없는
  다른 세션으로 전환(이전 삭제 이력이 새어들지 않는지 확인) → 원래 세션
  재로드 → `removed_blob_regions`/area 보존 확인(JSON round-trip 포함).
- `app/core/i18n.py`: `r.tool_roi_tip` ko/en 문구 갱신(새 키 신설 없음) —
  "ROI 편집(생성/이동/리사이즈) · 클릭해 선택 후 Delete로 삭제, 블랍 클릭도
  선택 가능" / 영문 대응.
- `app/core/r_cell_store.py`: 스펙 지시대로 변경 없음(제네릭 passthrough).
- 검증(구현자 자체 실행, `PYTHONPATH`에 워크트리 루트 지정 필요 — `python`
  단독 명령은 이 환경에서 Windows Store stub로 연결돼 별도 Python
  (`C:\Users\Feel\AppData\Local\Python\bin\python.exe`) 사용):
  - `python app/widgets/r_roi_canvas.py` → `r_roi_canvas self-check OK`.
  - `python app/tabs/r_analysis_tab.py` → `r_analysis_tab self-check OK`.
  - `pytest -q`(전체): `213 passed, 1 failed` —
    실패 1건은 `tests/test_zone_step_indicator.py::test_steps_complete_in_order_as_ckpt_image_circles_are_set`
    (사전 존재하는 BUG-049류 플레이키, 리더 지시대로 기준치와 일치 확인 —
    새로운 실패 없음). 실행 중 생성된 `a.zone.json`은 삭제, `git status`로
    의도한 3개 파일(`app/core/i18n.py`, `app/tabs/r_analysis_tab.py`,
    `app/widgets/r_roi_canvas.py`)만 수정됐음을 확인.
  - 구현 과정에서 자체 self-check 작성 중 `r_analysis_tab.py`의
    `_load_session()`이 설정(auto_detect 등) setter를 `_current_image_path`
    리셋보다 먼저 호출해, 세션 전환 시 직전 이미지 기준으로 재검출이 1회
    더 실행되는 기존 동작(이번 기능과 무관, 사전 존재)을 발견 — 이번
    라운드 범위 밖이라 수정하지 않고 self-check 단언만 그 특성에 맞게
    작성(과도하게 엄격한 단언을 피함). 검증 에이전트 참고용으로만 기록.
- 커밋: 하지 않음 — 리더가 검증 이후 직접 커밋.
- 버전/CHANGELOG: 변경하지 않음 — 리더가 검증 완료 후 버전 점검 루틴에
  따라 처리할 것으로 판단(구현 단계에서는 보류).

## 2026-11-11 — R 분석 탭 리터치 버그 3건(BUG-053/054/055) 수정 [진행중]

- 리더 지시: 한글 경로 이미지 리터치 미동작(BUG-053), 일괄 검출이 삭제 블랍 무시(BUG-054),
  유효 마스크 0px 시 스트로크 잔상(BUG-055). 원인 조사는 리더가 완료, 스펙대로 최소 diff 수정 시작.

## 2026-11-11 — R 분석 탭 리터치 버그 3건(BUG-053/054/055) 수정 [구현 완료 — 검증 대기]

- 커밋: `be095d9` (fix, 코드 + release.ini 1.16.1 + CHANGELOG zone-v1.16.1). 태그/푸시/QA.md는
  건드리지 않음(리더·검증 에이전트 몫).
- `app/core/r_analysis_metrics.py`: `imread_unicode()`(np.fromfile + cv2.imdecode, 실패 시
  None) 추가 — BUG-053. `regions_mask(shape, regions)`(삭제 블랍 bbox 래스터화 규칙) 추가 —
  BUG-054. self-check에 한글 폴더/파일명 읽기 + 래스터화 규칙 단언 추가.
- `app/tabs/r_analysis_tab.py`: `_RDetectWorker.run()`/`_cv2_imread_cached()`를
  `imread_unicode()`로 교체. 워커 job을 4-튜플 `(path, roi, manual_strokes,
  removed_blob_regions)`로 바꾸고 스트로크 적용 전에 삭제 영역 제외. `_run_batch_detect()`가
  `removed_blob_regions`를 실어 보냄. self-check: 기존 워커 호출 시그니처 갱신 + 한글 경로
  탭/워커 단언 + "블랍 삭제 후 워커 면적 == 캔버스 effective_mask() 면적" 단언 추가.
- `app/widgets/r_roi_canvas.py`: `_rasterize_deleted_region()`이 `regions_mask()`를 공유
  (규칙 복붙 제거). `_paint_strokes()` 폴백 조건을 `_mask_image is None` →
  `_detected_mask is None`으로 좁힘 — BUG-055. self-check: 그리기+전부 지우기 상태에서
  커밋 스트로크 폴백이 호출되지 않음을 단언.
- 스펙과 다른 점: 리더가 예시로 든 `exclude_regions(mask, regions)` 대신
  `regions_mask(shape, regions)`로 구현 — 캔버스는 "삭제 마스크"를 누적하고 워커는 검출
  마스크에서 빼므로, True 마스크를 돌려주는 형태 하나로 양쪽이 함수 1개를 공유할 수 있음.
- 검증(구현자 자체 실행):
  - self-check 3개 모두 OK(`r_analysis_metrics` / `r_roi_canvas` / `r_analysis_tab`).
  - `scripts/generate_version_info.py` → `Generated release metadata for 1.16.1`.
  - `pytest -q` 전체 실행은 `tests/test_zone_view_all_async_2026_10_30.py::
    test_on_view_all_results_returns_without_blocking_and_dialog_shown_after_worker_finishes`
    에서 `Windows fatal exception: access violation`(exit 139)으로 프로세스가 죽음 —
    변경을 stash한 HEAD(6e76404) 기준에서도 동일하게 재현되고, 해당 파일만 단독 실행하면
    5 passed. 이번 변경과 무관한 사전 존재 문제로 판단(원인은 조사하지 않음).
    그 1건을 `--deselect`하면 `212 passed, 1 failed, 1 deselected` — 실패 1건은 알려진
    `tests/test_zone_step_indicator.py`.
  - 리더 재현 스크립트 2개는 워커를 3-튜플 job으로 불러 원본 그대로는 그 줄에서
    `ValueError`가 남 → scratchpad에 job 튜플만 맞춘 사본으로 실행. 한글 경로 케이스가
    ASCII 경로와 동일 결과(조절됨/숨겨짐/면적>0/워커 결과 있음), `[R-A]` 일치(1681 == 1681),
    `[R-D]` 화면 차이 픽셀 0.
- 범위 밖 발견(수정 안 함, 리더 판단 필요): `RRoiCanvas._base_mask()` 캐시 키가 삭제 건수
  뿐이라, 블랍을 삭제한 뒤 재검출(`set_detected_mask()`, threshold/ROI 변경)하면 캔버스
  `effective_mask()`가 이전 검출 마스크 기준의 낡은 값을 돌려준다(프로브: 삭제 후 100px,
  새 블랍 100px이 추가된 마스크로 재검출해도 100px 유지, 기대 200px). 이 경우 워커(정확)와
  캔버스(낡음)가 다시 어긋난다.
- 상태: 구현 완료. **검증 서브에이전트의 확인 전까지는 완료로 간주하지 않음.**

## 2026-11-11 — R 분석 탭 캔버스 변경 3건(zone-v1.17.0) [진행중]

- 리더 지시: (1) 삭제 블랍 빨강 표시 제거(BUG-057), (2) 브러시 영역도 블랍으로 선택·삭제,
  (3) ROI 안쪽에서도 블랍 클릭 선택. 대상: `app/core/r_analysis_metrics.py`,
  `app/widgets/r_roi_canvas.py`, `app/tabs/r_analysis_tab.py`. Zone 탭 코드는 건드리지 않음.
- 상태: 진행중.

## 2026-11-11 — R 분석 탭 캔버스 변경 3건(zone-v1.17.0) [구현 완료 — 검증 대기]

- 커밋: 이 항목을 포함한 `feat:` 커밋 1개(코드 + release.ini 1.17.0 + CHANGELOG
  zone-v1.17.0 + 이 로그) — 해시는 리더 보고에 기재. 태그/푸시/QA.md는 건드리지 않음.
- 설계: 리더 권장안 그대로.
  - `app/core/r_analysis_metrics.py`: `apply_edits(mask, manual_strokes, removed_regions)`
    추가. 삭제 영역 `(x, y, w, h[, n])`을 스트로크 타임라인의 n번째 지점에서 지운다.
    4-원소는 n=0(이전 버전 계산과 동일), n이 스트로크 수보다 크면 맨 끝에서 적용.
  - `app/widgets/r_roi_canvas.py`:
    - 변경 1: `_paint_deleted_blob_regions()`·호출·`_COLOR_DELETED_BLOB` 삭제.
    - 변경 2: `effective_mask()` 전체 재계산 경로가 `apply_edits()`를 쓴다(증분 캐시는
      유지 — 뒤에 붙은 스트로크만 덧적용). `_base_mask()`, `_base_mask_cache*`,
      `_blob_delete_mask`, `_rasterize_deleted_region()`, `_replay_deleted_blob_regions()`,
      `_recompute_blob_labels()`, 미사용 래퍼 `apply_manual_strokes()` 삭제. 라벨맵은
      `_ensure_blob_labels()`가 클릭 히트테스트 때만, 유효 마스크 배열 identity가 바뀐
      경우에만 다시 계산(dirty 플래그를 따로 관리하지 않음 — 유효 마스크는 내용이 바뀌면
      항상 새 배열). 삭제 시 `(x, y, w, h, len(_manual_strokes))` 저장. 스트로크 커밋 시
      블랍 선택 해제(낡은 bbox로 삭제되는 것 방지).
    - 변경 3: ROI 안쪽("move" 히트) press~release 화면 거리 ≤ `_CLICK_PX`(3px)이고 그
      지점에 블랍이 있으면 블랍 선택 — press의 undo 스냅샷 pop, 손떨림 이동분 원복.
  - `app/tabs/r_analysis_tab.py`: `_RDetectWorker.run()`이 `apply_edits()` 사용(직접
    `regions_mask`/`apply_manual_strokes` 호출 제거). `removed_blob_regions` 전달 경로
    (`_on_canvas_edited`/세션 저장·로드/job 생성)는 값을 그대로 넘기므로 코드 변경 없음.
- 세션 파일: `removed_blob_regions` 항목이 `[x, y, w, h]` → `[x, y, w, h, n]`. 기존
  4-원소/키 없는 세션은 그대로 읽힘(다시 저장해도 4-원소 유지). 새 형식 세션을
  zone-v1.16.x 이하로 열면 삭제 이력이 있는 이미지에서 오류(하위 호환 아님 — CHANGELOG 명시).
- 검증(구현자 자체 실행):
  - self-check 3개 OK(`r_analysis_metrics` / `r_roi_canvas` / `r_analysis_tab`). 추가 단언:
    브러시 전용 블랍 선택→삭제→면적 0→Ctrl+Z 복원→삭제 후 재브러시 복원, 검출+브러시 붙은
    블랍 통째 삭제 + 재검출 후 유지, 지우개로 갈라진 블랍 분리, 4-원소 역호환(캔버스·탭·
    워커), 캔버스 == 워커(삭제·브러시·재브러시·지우개 혼합), 저장→로드 왕복, ROI 안쪽
    블랍 클릭 선택/빈 곳 클릭/드래그 이동.
  - 변이 확인(scratchpad 스크립트, 커밋 안 함): 라벨맵을 검출 마스크로 되돌림 / n을 0으로
    고정 / ROI 안 클릭 선택 제거 / 드래그도 블랍 선택 / undo pop 누락 / 삭제 시 캐시
    무효화 누락 / 스트로크 커밋 시 선택 유지 / 워커가 n 무시 / 워커가 영역 무시 — 9건 모두
    self-check가 실패함을 확인.
  - 프로브(scratchpad): 삭제 후 `grab()` 렌더에서 삭제 자리 픽셀이 순수 배경(빨강 없음),
    4000x3000에서 스트로크 40개 커밋 비용 일정(첫 50ms / 마지막 51ms),
    커밋·불투명도 경로에서 `compute_blob_labels` 호출 0회, 클릭 2회에 1회.
  - `scripts/generate_version_info.py` → `Generated release metadata for 1.17.0`.
  - pytest(알려진 access violation 1건 `--deselect`): `1 failed, 212 passed, 1 deselected`
    — 기준선과 동일(실패는 기존 `tests/test_zone_step_indicator.py`). 실행이 남긴
    `a.zone.json`은 삭제.
- 확인하지 못한 것: 실제 화면(비-offscreen)에서의 마우스 조작감 — 3px 클릭 판정, 고배율
  줌에서의 클릭/드래그 구분. 실 세션 파일(사용자 데이터)로의 역호환 확인은 합성 세션으로만 함.
- 상태: 구현 완료. **검증 서브에이전트의 확인 전까지는 완료로 간주하지 않음.**

## 2026-11-11 — Zone 분석 탭 "영역 삭제"를 R 탭 방식으로 통일(zone-v1.18.0) [진행중]

- 리더 지시(사용자 결정 "zone도 r탭처럼 맞춤"): 영역 삭제가 AI 라벨맵이 아니라 화면에
  보이는 최종 마스크(검출 − 삭제 + 브러시)의 연결 성분을 지우도록 변경, 삭제 후 재브러시
  생존, 빨강 bbox 표시 제거, 계산 경로를 `zone_metrics` 순수 함수 하나로 통일.
  대상: `app/core/zone_metrics.py`, `app/core/zone_state_store.py`,
  `app/widgets/zone_canvas.py`, `app/tabs/zone_analysis_tab.py`. R 탭 코드는 건드리지 않음.
- 상태: 진행중.
- 진행: zone_metrics.apply_edits()+셀프체크, zone_state_store removed_points, zone_canvas(_removed_points/edited_masks/빨강 표시 제거), zone_analysis_tab(_ai_and_final_masks/_compute_zone_rows/_reblend_overlay) 코드 반영 완료(미커밋). 남은 것: 테스트 수정, pytest, offscreen E2E, 성능 측정, 버전/CHANGELOG, 커밋.
- 진행: 테스트 2개 수정(test_zone_edit_toolbar, test_zone_brush_overlay_sync), pytest 213 passed/1 deselected, 실제 탭 offscreen E2E(scratchpad zone_e2e.py) 통과. 남은 것: 성능 측정(after), 버전/CHANGELOG, 종료 항목, 커밋.

## 2026-11-11 — Zone 분석 탭 "영역 삭제"를 R 탭 방식으로 통일(zone-v1.18.0) [구현 완료 — 검증 대기]

- 상태: 구현·자체 확인 완료. **검증 서브에이전트의 확인 전까지는 "완료"가 아니다.**
- 삭제 표현: `removed_points = [(x, y, n)]`(클릭 지점 원본 좌표 + 삭제 시점 스트로크 수).
  `zone_metrics.apply_edits()`가 스트로크 n개까지 적용한 마스크에서 그 지점의 4-연결 성분을
  `cv2.floodFill`로 픽셀 단위 제거(bbox 아님 — 링 안쪽 블랍 보존). 구 `removed_blob_ids`는
  계속 읽어 먼저 적용(이전 공식과 동일 결과).
- 표시: `_reblend_overlay()`가 보정 class_map의 타겟 클래스를 최종 마스크 그대로 채운다
  (삭제 블랍은 배경, 브러시분은 검출과 같은 색). `_paint_removed_blobs()`(빨강 bbox) 제거.
  `set_pixmap(preserve_view=True)` 경로 그대로라 줌/팬 유지.
- 계산 경로: 화면(`ZoneCanvas.edited_masks()` → `_ai_and_final_masks()`)과 배치/"전체 결과
  보기"(`_compute_zone_rows()`)가 같은 `apply_edits()` 호출.
- 변경 파일: `app/core/zone_metrics.py`, `app/core/zone_state_store.py`,
  `app/widgets/zone_canvas.py`, `app/tabs/zone_analysis_tab.py`,
  `tests/test_zone_edit_toolbar.py`, `tests/test_zone_brush_overlay_sync_2026_10_28.py`,
  `release.ini`(1.17.1 → 1.18.0), `docs/CHANGELOG.md`.
- 확인: `zone_metrics`/`zone_state_store` `__main__` 셀프체크 OK, pytest `213 passed, 1 deselected`
  (브리프 기준선의 실패 1건 `test_zone_step_indicator`는 스크래치 `SEG_DATA_DIR` 환경에선 변경 전
  코드에서도 통과 — 환경 의존), 실제 `ZoneAnalysisTab` offscreen QTest E2E 통과(브러시 → 삭제 →
  비율 감소 → Ctrl+Z → 재삭제 → 재브러시 생존, 브러시 전용 영역 삭제, 지우개 분할 조각, 하이라이트
  해제, 사이드카 왕복, 구 사이드카 = 이전 공식, 구버전 리더는 `removed_points` 조용히 무시).
- 성능(4000×3000, 스트로크 30개/957 스탬프, 삭제 3~4건, 전 → 후): 스트로크 커밋 5403 → 5403 ms
  (라벨링 1 → 1회), 불투명도/토글 1954 → 1929 ms(라벨링 0 → 0회), 삭제 클릭 5377 → 7039 ms
  (라벨링 1 → 1회; 클릭 지점 판정용 스트로크 재생 1회 추가분 약 1.7 s).
- 범위 밖 발견(미수정): 스트로크 재생이 스탬프마다 전체 프레임 배열을 만들어 12MP에서 스탬프당
  약 1.75 ms, `_recompute_zones()` 1회에 재생 3회 — 위 절대 시간의 원인(성능 라운드 대상).
  `ZoneCanvas`의 `_blob_stats`, `removed_blob_ids()`, `blob_labels()`, `apply_manual_strokes()` 래퍼는
  탭에서 더는 쓰이지 않음(테스트만 사용). 하이라이트된 블랍을 브러시 지우개로 지우면 하이라이트가
  남는 것은 기존 동작 그대로.
- 커밋: 이 항목을 포함한 `feat:` 커밋 1개(해시는 리더 보고 참조). push·태그 없음.
- 2026-11-12 perf 라운드(perf-2026-11-11-design.md) 단계 0: scripts/check_perf_equivalence.py 신설(구 함수 복사본 고정, 366케이스 통과). 진행중
- 2026-11-12 perf 단계 1 커밋 5c86f0a (D1·D13): 동일성 통과. 부분 벤치 4000 e30 — R undo_brush 2163→105, delete_blob 2043→83, image_switch_list_warm 4087→211, brush_commit 153→62 / Zone brush_commit 5548→345, undo_brush 5907→342, delete_blob 7201→376, image_switch_list_warm 6049→558 ms
- 2026-11-12 perf 단계 2 (D2): app/scripts/tests grep 결과 _erase_mask_np/erase_mask()/_erase_stamp/_replay_erase_strokes와 Zone _stroke_overlay 계열은 정의·자기 호출 외 읽는 곳 없음(벤치 hook 이름·테스트 docstring만) → 삭제. R _stroke_overlay 유지. pytest 211 passed + 2 failed(test_zone_step_indicator, test_zone_edit_toolbar 배치 groupbox — HEAD 0704bd6에서도 동일 실패, 기존 환경 이슈)
- 2026-11-12 perf 단계 3 (D8·D9·D11·D12): D8 canvas.grab() 구 RGBA vs 신 Indexed8 24케이스(3크기×fit/2배×알파 0/90/128/255) 완전 일치(스크래치 perf_impl/d8_grab.py). R 부분 벤치 4000 e30 — opacity_step 79→3.8, brush_commit 153→9, denominator_change 2013→0.7, undo_brush 2163→53, image_switch_list_warm 4087→81, session_open(e0) 631→450 ms. 감시: paint_repaint e30+del3 2.3→3.7(+1.4 ms, 1회 측정)
- 2026-11-12 perf 단계 4 (D10): R 부분 벤치 4000(repeat 1=첫 방문) — cell_switch_to_50img 3922→1027, import_folder 480→147, cell_switch_to_5img 421→21, session_open 631→174 ms
- 2026-11-12 perf 단계 5 (D3·D6·D15): 편집 리비전 증가 지점 grep 확인(set_blob_data·set_state·_handle_blob_click·mouseReleaseEvent 4곳, _blob_labels 대입은 set_blob_data뿐). check_perf_equivalence에 Zone 탭 캐시 시퀀스 120단계 추가(키에서 rev를 빼면 실패함을 확인). Zone 부분 벤치 4000 e30 — zone_click_select 1697→1.4, blob_click_select 1931→22, export_single_open 3500→8.8, delete_blob 7201→305, brush_commit 5548→275, undo_brush 5907→269 ms
- 2026-11-12 perf 단계 6 (D4·D5): _colorize_and_blend → _colorize_layer + _blend 분리(기존 호출부 무변경, 셀프체크 colorize 6케이스 일치). check_perf_equivalence에 Zone 오버레이 72케이스(2크기×타겟 유무×편집×팔레트 2종×opacity, 구 경로 colorize_class_map/reblend와 QImage 바이트 일치, 팔레트만 바꿔도 새 색 반영=R4) 추가. tests/test_zone_brush_overlay_sync_2026_10_28.py 2건 패치 대상 _colorize_layer + _resized_original로 교체(R5, 의도 유지). Zone 부분 벤치 4000 e30 — opacity_step 2071→26, overlay_toggle_on 1891→5, image_switch_list_warm 6049→296(e0 514→276), brush_commit 5548→186, undo_brush 5907→185, delete_blob 7201→214, brush_commit_long(e0) 1926→168 ms
- 2026-11-12 perf 단계 7 (D7·D14): 셀프체크 blobs_filter 180케이스 일치. Zone 부분 벤치 4000 — conf_threshold_change(e0) 1212→673(목표 ≤600 미달 가능 — _compute_blobs_and_filter 479→290 ms, 남은 비용은 np.unique·bincount·CC·isin, 설계 추정 120 ms보다 큼), batch_apply_circles(e30) 568→47, view_all_results(e30) 1875→174 ms
- 2026-11-12 perf 단계 8 (버전·문서): release.ini 1.18.0 → 1.19.0, CHANGELOG `[zone-v1.19.0] 2026-11-12`, generate_version_info.py 정상. 설계 문서 7.1(구현자 칸 15/15 구현)·7.2(목표 51/54 달성, 미달: Zone conf_threshold_change 4000 719/≤600·5472 1015/≤850, R cell_switch_to_50img max_ms 5472 1905/≤1800; 회귀 감시 8건 — D8 프레임 +1~2 ms 4건, 코드 무변경 경로 잡음 추정 4건) 채움.
  확인: check_perf_equivalence.py 0 종료(558케이스), pytest 212 passed + 1 failed(test_zone_step_indicator — 0704bd6에서도 같은 순서 의존 실패: 앞 테스트가 cwd에 a.zone.json을 남김, 반복 실행 시 test_zone_edit_toolbar도 실패), R 셀프체크 5개 OK, R 골든 패스 하니스 verify_1170 94/94, Zone 스모크(perf_impl/zone_smoke.py: 브러시·지우개·영역 삭제·Ctrl+Z·불투명도·존/블랍 조회·F·이미지 전환·복귀 — 매 단계 캐시 마스크=apply_edits, 오버레이=개선 전 경로 바이트 일치) OK, D8 grab 24케이스 일치, D10 썸네일 크기 동일. 상태: 구현 완료 — **검증 에이전트 확인 필요**(완료 아님).
- 2026-11-12 BUG-065 시작 — 사용자 결정 "② 재추론하면 모든 이미지의 편집 초기화". 진행중
- 2026-11-12 BUG-065 완료(구현) — `app/tabs/zone_analysis_tab.py::_on_inference_result`(새 추론 결과 도착 단일 지점)에서: 현재 이미지는 기존 `_setup_target_classes()`→`set_blob_data()`(edit_rev 증가·undo 초기화) 뒤 `_save_timer.stop()`+`_flush_state()`로 사이드카 즉시 반영, 화면 밖 이미지는 사이드카의 manual_strokes/removed_points/removed_blob_ids/erase_strokes만 비워 재저장(원 유지, 원도 없으면 save_state가 파일 삭제). 캐시 재표시(`_on_list_image_selected`)는 이 경로를 타지 않아 무영향. 회귀 테스트 `tests/test_zone_reinfer_resets_edits_bug065.py`(수정 전 실패 확인), 스크래치 스모크 v1180/g3b_bug065.py 5/5, pytest 213 passed + 1 failed(test_zone_step_indicator 기존), check_perf_equivalence exit 0. release.ini 1.19.1, CHANGELOG `[zone-v1.19.1]`. 상태: 구현 완료 — **검증 에이전트 확인 필요**.
- 2026-12-01 R탭 '결과 이미지 저장' 완료(구현) — feature/r-save-result-images. `app/tabs/r_analysis_tab.py`: `render_result_image()`(마스크 색·투명도·ROI는 캔버스 상수 재사용), `_save_result_images()`(면적>0 또는 현재 이미지 캔버스 마스크 있음 → {stem}.png, 중복 stem은 _2 접미, 실패는 log), `_on_save_result_images()`(폴더 선택·WaitCursor·개수/없음 안내), 우측 패널 맨 아래 버튼. i18n ko/en 말미에 r.*save_result* 7키. 테스트 tests/test_r_save_result_images.py 3개(구현 전 실패 확인). pytest 216 passed + 2 failed(test_zone_step_indicator, test_zone_edit_toolbar — 기존 a.zone.json 오염 이슈, R탭 무관). release.ini 미수정(리더 처리). 상태: 구현 완료 — 리뷰·검증 필요.
- 2026-12-01 R탭 '결과 이미지 저장' 리뷰 지적 3건 수정(구현) — `_save_result_images`가 (저장, 실패) 튜플 반환·실패 시 QMessageBox.warning(실패 개수 포함, 저장 0이어도 '없음' 대신 오류 안내), 중복 stem 대소문자 무시, 툴팁/없음 문구에 '녹이 검출된(면적>0) 이미지만 저장' 명시(ko/en, r.save_result_fail_* 2키 추가). 테스트 2개 추가(수정 전 실패 확인), 기존 2개 반환값 단언 갱신. test_r_save_result_images 5 passed, 전체 219 passed + 1 failed(test_zone_step_indicator, 기존 a.zone.json 오염 이슈, R탭 무관). 상태: 구현 완료 — 리뷰·검증 필요.

## 2026-12-01 implementer — zone 테스트 사이드카 오염(cwd a.zone.json) 격리
- tests/conftest.py autouse fixture로 test_zone_*/test_github_issue_23 cwd를 tmp_path로 격리. 상태: 완료(검증 필요)

## 2026-12-01 implementer — BUG-070 다중 클래스 타겟 전환 후 A→B→A 복원 불일치
- 시작: 원인 규명(systematic-debugging) → 회귀 테스트 → 최소 수정. 진행중
- 원인: `_setup_target_classes()`가 이미지 전환마다 콤보를 clear 후 다시 채워 항상 index 0(첫 클래스)로 돌아감. 사이드카에는 타겟 id가 없어 클래스 2 기준 편집이 클래스 1 마스크에 적용됨. 단일 클래스 이미지는 콤보를 안 써 영향 없음.
- 수정 eb6a6ed: `_target_choice`(이미지별 마지막 타겟 id, 세션 메모리)로 콤보 복원, 재추론·목록 제거 시 삭제. 회귀 테스트 tests/test_zone_target_class_restore_bug070.py(수정 전 실패 1==2 확인). pytest 304 passed(신규 포함). golden3 multi: "A restored" 19.27%→26.39%(전환 직전과 일치), single 55단계 수정 전과 동일. release.ini 1.19.5, CHANGELOG `[zone-v1.19.5]`, generate_version_info 정상. 남은 한계: 앱 재시작 후에는 첫 클래스부터(사이드카 스키마 변경 필요). 상태: 구현 완료 — 리뷰와 검증 필요.

## 2026-11-28 — Continual training Step A (core, trainer.py 무수정)

- 시작/종료: 완료(구현). **검증 에이전트 확인 필요** — 아직 UI/Worker 에 연결되지 않은 순수 core 라 앱 구동으로는 확인 불가, 정적 검토 + `tests/test_continual.py` 기준.
- 신규 `app/core/continual.py`(Qt 무의존): `load_checkpoint`(기본 weights_only), `check_compat`(차단/경고/정보, §1), `resume_scheduler_name`, `check_scheduler_horizon`(OneCycle 차단, cosine/poly/warmup_cosine 경고), `load_into(model, optimizer, scheduler, ckpt, mode, scaler=None) -> start_epoch`(model 항상 strict, resume 만 opt/sched/scaler 복원), `seed_history`(ckpt history -> 원본 json -> 빈 리스트, best_iou), `source_prefix`, `pick_val_images`(파일명 기준 상속/폴백), `checkpoint_extras`(신규 키 내장 타입 캐스팅). 차단은 `ContinualError`.
- 설계 메모: Adam 상태를 SGD 에 load_state_dict 하면 torch 가 예외 없이 받아들이므로(param 개수만 검사) `load_into` 가 param_group 키 집합/`config.optimizer` 로 직접 비교해 차단.
- 신규 `tests/test_continual.py` 25 케이스(스케쥴러 8종 연속성 포함). 전체 `py -m pytest tests -x -q` 132 passed(`python` 은 Store 스텁이라 `py` 사용).

### Step B 인계 사항 (trainer.py)
1. `TrainingConfig` 에 추가: `init_mode: str = "none"` ("none"|"resume"|"finetune"), `init_checkpoint: str = ""`, `keep_val_split: bool = True` (resume 은 강제 True).
2. `_train()` 분할부(`_rnd.shuffle` 위): init_mode!=none 이면 `ckpt = continual.load_checkpoint(cfg.init_checkpoint)`, `check_compat(...)` 에러 시 `ContinualError` raise, `names=[p[0].name for p in dataset._pairs]` 로 `pick_val_images(names, ckpt)`; `inherited` 면 val/train idx 사용, 아니면 기존 셔플 + note 로그/경고. (finetune 이고 keep_val_split False 면 기존 경로.)
3. 모델 `.to(device)` 직후/optimizer·scaler·scheduler 생성 직후: Resume 이면 `cfg.scheduler = resume_scheduler_name(ckpt, cfg.scheduler)` 를 `_build_scheduler` 전에 적용, `check_scheduler_horizon(ckpt, cfg.scheduler, cfg.epochs, len(train_loader))`, 이어서 `start_epoch = load_into(model, optimizer, scheduler, ckpt, mode, scaler)`; 이후 `del ckpt`. (model 로드는 optimizer 생성 전에 해도 무방하나 한 번에 호출하려면 scheduler 생성 후.)
4. 에폭 루프 `range(start_epoch + 1, cfg.epochs + 1)`, `training_started` total_epochs=cfg.epochs; `history`=seed 와 별도 변수로 두고(`seed_history`), `best_iou`=seed 값. BUG-026 분기(`if stopped_early and history`, validation `if history and self._stop`)는 `run_epochs_done`(이번 실행 완료 epoch 수) 기준으로 변경.
5. 체크포인트 dict: `checkpoint.update(continual.checkpoint_extras(history=..., best_iou=..., val_images=<val 파일명>, mode=..., parent=<원본 파일명>, parent_epoch=start_epoch, scaler=scaler))` + `config["optimizer"]=cfg.optimizer` 추가. 종료 시 JSON/PNG 는 seed 포함 전체 history. 원본 체크포인트는 쓰지 않음(새 prefix, D3). 일반 학습도 신규 키를 저장(mode=None).
