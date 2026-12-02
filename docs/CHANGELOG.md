# Changelog — Segmentation Model UI

버전 구분 기준: 사용자 요청 단위로 묶어 릴리즈.  
형식: `[vX.Y.Z] YYYY-MM-DD` — Major.Minor.Patch

---

## [v1.13.6] 2026-12-02

사용자 요청: 학습 속도 개선(v1.13.4) 이월 사항 처리 — 삭제한 이미지의 캐시 파일 정리, 프리페치 스레드 정리 보장.

### 변경
- **삭제된 이미지의 캐시 정리**: `SegmentationDataset` 생성 시 `image_cache.prune_cache()` 가 현재 이미지 목록에 없는 `*.img.npy / *.mask.npy / *.meta.json` 을 지운다(이미지당 ≈80MB 잔존 해소).
- **프리페치 정리 보장**: 학습 중 예외로 빠져나와도 `_train()` 의 `finally` 에서 `_prefetch` 제너레이터를 close() 해 스레드가 멈춘다.
- 저장 형식·학습 결과 변경 없음.

---

## [v1.13.5] 2026-12-01

사용자 요청: "ui 전체적으로 병목이 많아 특히 라벨링과 라벨링 수정 등등을 할때 느리다고 느껴. 개선했으면 해."
— 브러시로 칠할 때, 폴리곤을 닫을 때, 이미지 전환할 때가 느림(20MP 컬러, 라벨 최대 100개).
저장 JSON 형식(RLE 문자열 포함)과 화면·Undo 결과는 변경 없음. v1.13.4(학습 속도 개선)는 이미 main에 반영되어 있고 이번 버전은 그 위에 얹힌다.

### 변경
- **Undo 스냅샷 copy-on-write**: 마스크를 복사하지 않고 읽기 전용으로 잠근 같은 배열을 공유한다. 제자리 수정은 `_own_mask`로 복사본을 받은 뒤에만 수행하며, 빠뜨린 쓰기는 `ValueError`로 즉시 드러난다. Undo 바이트 예산은 공유 배열을 한 번만 세고, 현재 어노테이션과 공유하는 배열은 제외한다.
- **RLE 인코딩**: 0이 아닌 행 범위만 인코딩(바이트 동일 출력)하고, 잠긴 마스크는 약한 참조 캐시로 재인코딩을 생략한다. `rle_decode`는 base 없는 배열을 반환해 디스크에서 로드한 마스크도 캐시 대상이다.
- **오버레이 빌드**: `load_classes` 결과와 마스크 bbox를 캐시한다.

### 실측 전/후 (합성 20MP, 라벨 100개, `scratchpad` 벤치, ms)

| 시나리오 | 전 | 후 |
|---|---|---|
| 브러시 한 획 합계 | 146 | 24 |
| `_push_undo` | 117 | 0.1 |
| 폴리곤 닫기 (빈 영역) | 115 | 1.1 |
| 폴리곤 닫기 (접촉 병합) | 146 | 26 |
| 저장 (최초, 같은 조건 비교) | 2370 | 535 |
| 오버레이 빌드 | 166 | 17 |
| Undo 스냅샷 1개 후 RSS | 2348 MB | 1397 MB |

저장 참고: 변경 없는 마스크 재저장(캐시 적중)은 설계 기준선 3054 ms → 9 ms로, 위 최초 저장 비교와는 다른 시나리오다.

참고 목표 판정: 폴리곤 닫기 ≤ 20ms는 부분 달성(빈 영역 1.1ms 달성 / 같은 클래스 접촉 병합 25.6ms 미달), 브러시 한 획 ≤ 60ms와 저장 ≤ 1초는 달성.

악화 항목 없음. Undo 깊이: 바이트 예산은 현재 상태와 공유하지 않고 스냅샷이 단독으로 붙잡은 배열만 세므로 라벨 100개에서도 1단계로 고정되지 않는다(20MP 100라벨의 실제 깊이는 미측정). 상세는 `docs/superpowers/specs/2026-12-01-labeling-perf-design.md` 결과 절.

---

## [v1.13.4] 2026-11-30

사용자 요청: "train에서 학습속도가 매우 느려. 개선 가능할 수 있는 리서치(논문,github)를
진행 한뒤 현재 구조와 비교 후 변경할 수 있도록 해. 진행 후 같은 학습 시 얼마나
줄었는지 수치로 보고할 수 있도록해줘. 짐작이 아닌 실제 검증 한것으로"
— 병목을 실측으로 찾고, 패치는 바이트 동일, 손실은 부동소수 오차 범위(rtol 1e-3) 내로 동일한 방법만 적용했다.

### 변경
- **raw 이미지 캐시** (`app/core/image_cache.py`): 디코딩된 RGB와 마스크를 `.npy`
  memmap 으로 `projects/<name>/cache/` 에 저장(20MP 이미지당 약 80MB). 첫 epoch 에
  지연 생성하고 이미지·어노테이션 mtime/크기가 바뀌면 무효화한다. 생성 실패
  (디스크 부족·읽기 전용 등) 시 기존 디코딩 경로로 폴백하고 경고 로그만 남긴다.
  `clear_cache()` 로 삭제 가능(폴더를 직접 지워도 됨). `projects/*/cache/` 는 gitignore.
  마스크 렌더링·디코딩 로직이 바뀌면 `CACHE_VERSION` 을 올려 기존 캐시를 무효화한다.
  캐시는 디스크 여유 2 GB 이상을 항상 남기며, 그 이상은 기존 디코딩 경로로 처리한다.
- **데이터 은닉**: `SegmentationDataset` 이 캐시에서 패치를 읽고(결과 패치는
  기존과 바이트 단위로 동일), 학습 루프가 `_prefetch` 스레드로 다음 배치를
  미리 준비해 GPU/CPU 연산과 겹친다.
- **CPU 튜닝** (`trainer._tune_cpu`): CPU 학습 시 스레드 수를 논리 코어 수로,
  모델을 channels_last 로 맞춘다. 학습 종료 후 원래 설정으로 복원한다.
- **미채택(실측 후 기각)**: GPU 하이브리드 레이아웃(측정상 이득 없음/역효과),
  CPU bf16(결과에 영향, 사용자 결정으로 불허), `cudnn.benchmark`·fused Adam·
  `.item()` 동기화 제거(효과 없음), mkldnn 끄기(+83% 역효과), interop_threads·
  flush_denormal(효과 없음). `torch.compile` 은 Triton·C 컴파일러가 없어 사용 불가.

### 실측 전/후 (같은 머신, 합성 100장 x 20MP, workers=0, batch 4, 512^2, `scripts/bench_training.py`)

| 장치 | 설정 | 전 | 후 | 배율 |
|---|---|---|---|---|
| GPU (fp16 AMP) | epoch 당 200 batch | 76.01 s | 21.25 s | 3.58배 |
| GPU (fp16 AMP) | 앱 기본 설정 1000 batch/epoch 실측 | 378.04 s | 105.66 s | 3.58배 |
| CPU | epoch 당 40 batch | 201.45 s | 110.24 s | 약 1.4-1.8배 |

- **100 epoch 환산(환산치이며 완주 실측 아님)**: GPU 약 10.5 h -> 약 2.94 h
  (목표 3 h 달성, 여유 약 2%). CPU 약 139.9 h -> 약 76.6 h.
- **CPU 24 h 목표는 달성하지 못했다(약 3.2배 부족).** 개선 폭은 학습 구간 기준
  약 1.4배, 전체 epoch 기준 약 1.8배로 런 간 편차가 크다(백그라운드 부하·열 영향
  추정, 미확인). 남은 수단(패치 수·해상도·모델 축소, bf16)은 학습 결과에 영향을
  주므로 적용하지 않았고 사용자 결정 사항으로 남긴다.
- GPU 는 학습 스텝 하한(103 ms/batch, 100 epoch 약 2.86 h)에 거의 붙어 있어 모델·정밀도를
  바꾸지 않고는 더 줄일 수 없다.
- 상세 수치와 근거: `docs/superpowers/specs/2026-11-30-training-speed-design.md` 결과 절.

---

## [v1.13.3] 2026-11-06

GitHub issue #41: "학습 취소 에러 발생" — `app/widgets/icons.py`의 아이콘 로더가
SVG 파일이 없으면(설치본 패키징 결함, 바이러스 백신 격리 등) `FileNotFoundError`를
그대로 던져 학습 취소 시 진행 다이얼로그(`training_progress_dialog.py`)가
크래시했다.

### 수정
- `icons.pixmap()`이 아이콘 파일을 못 읽으면(`OSError`) 예외 대신 빈 투명
  아이콘으로 대체하고 경고 로그를 남기도록 변경 — `icon()`/`pixmap()`은
  앱 전역에서 공유하는 단일 진입점이라, 어떤 아이콘이 누락돼도 같은 방식으로
  방어됨.
- `tests/test_icons.py` 추가 — 존재하지 않는 아이콘 이름으로 `pixmap()`/`icon()`을
  호출해도 예외 없이 빈 아이콘을 반환하는지 확인.

---

## [v1.13.2] 2026-11-05

사용자 요청: "상/하부분석 탭에서 체크포인트 새로 열기하면 기존 모델을 사용하는데도
로드 실패 — Attention U-Net 프리셋 로드 실패" 조사·수정.

### 수정
- **근본 원인**: 프리셋 모델(Attention U-Net 등)을 재구성하는 경로
  (`app/core/model_loader.py`의 `load_from_code()`)가 생성자를 항상 `cls()`
  (인자 없음)로 호출해, 프리셋이 공통으로 쓰는 `num_classes: int = 2` 기본값에
  영원히 고정됐다. 학습 작업(`app/tabs/training_tab.py`
  `_resolve_model_for_job()`, `app/widgets/auto_label_dialog.py`
  `_start_quick_train()`)도 실제 라벨 클래스 수(`len(load_classes())`)를
  전달하지 않아, 프로젝트가 2개보다 많은 클래스를 쓰면 모델 출력 채널이
  실제 라벨과 어긋난 채로 학습·저장됐다. 체크포인트 재선택 시
  (`load_model_from_ckpt()`)엔 이 어긋난 아키텍처를 다시 그대로 재구성하거나,
  이후 실제 추론에서 `load_state_dict(strict=False)`가 head 레이어
  shape mismatch로 예외를 던져 "로드 실패"로 보였다.
- `load_from_code(code, num_classes=...)` — num_classes가 주어지면
  `cls(num_classes=...)`로 생성자에 전달(생성자가 받지 않는 커스텀 코드는
  `TypeError`를 잡아 인자 없이 재시도, 하위 호환 유지).
- `trainer.py` 체크포인트의 `config`에 `num_classes` 저장 — 재오픈 시 "지금"의
  프로젝트 클래스 수가 아니라 "그 체크포인트가 실제로 학습된" 클래스 수를
  쓰도록 해, 학습 이후 클래스 목록이 바뀌어도 어긋나지 않게 함.
  `num_classes`가 없는 구 체크포인트는 현재 프로젝트 클래스 수로 추정(완전한
  보장은 아니지만 하드코딩된 2보다 낫음).
- `load_model_from_ckpt()`가 실패를 조용히 삼키지 않고 `log.error`/
  `log.exception`으로 실제 원인을 남기도록 — 재발 시 로그로 바로 원인 파악
  가능.
- `_resolve_model_for_job()`/`_start_quick_train()`에 실제 num_classes 전달.

### 추가
- `tests/test_preset_num_classes.py` — 프리셋 생성자에 num_classes가
  전달되는지, 생성자가 그 인자를 안 받는 커스텀 코드는 안전하게 폴백하는지,
  체크포인트의 저장된/누락된 num_classes 각각에 대해 `load_model_from_ckpt`가
  올바른 출력 채널 수로 재구성하는지 5개 테스트로 확인.

## [v1.13.1] 2026-11-03

사용자 요청: "버그 수정 요청" — 직전 라운드(`v1.13.0`) 작업 중 발견해 보고한
`test_stop_mid_second_epoch_preserves_first_epoch_and_halts_before_third`
실패 조사·수정.

### 수정
- `tests/test_training_performance.py` — 근본 원인은 프로덕션 코드가 아니라
  **낡은 테스트**였음. `app/core/trainer.py`의 `TrainerWorker._train()`은
  커밋 `0be9c31`(학습 중지 응답성 개선, 2026-10-28)에서 "이전 epoch
  체크포인트가 이미 있는 상태에서 중지 요청이 오면 그 epoch의
  validation/checkpoint 저장을 건너뛰고 즉시 종료"하도록 의도적으로
  동작이 바뀌었는데, 더 이전(BUG-026, `73c6f32`) 커밋에서 작성된 이 테스트는
  갱신되지 않아 옛 동작(2번째 부분 epoch도 저장)을 기대하고 있었음.
  실제 동작(forward 호출 5회, `epoch_0001.pt`만 저장, history는 `[1]`만)에
  맞춰 테스트의 기대값·주석·docstring을 갱신. 프로덕션 코드(`trainer.py`)는
  변경 없음 — `0be9c31`의 의도된 동작이 그대로 맞음을 재확인.

## [v1.13.0] 2026-11-03

사용자 요청: 체크포인트 주기 고정 + 학습 오류 시 batch size 조절 안내.

### 변경
- `app/widgets/config_form.py` — `_ckpt_every` 스핀박스를 `1`로 고정하고
  `setEnabled(False)` 처리(더 이상 사용자가 조절 불가, 매 epoch마다 체크포인트
  저장). 툴팁으로 고정 이유 안내(`cfg.ckpt_every_fixed_tip`).
- `app/core/trainer.py` — `TrainerWorker.run()`의 비-OOM `RuntimeError`/일반
  `Exception` 처리 경로에 `_with_batch_size_tip()` 헬퍼로 batch size 축소 안내
  문구를 추가 emit(`training_error` 시그널 → 기존 `QMessageBox.critical` 팝업에
  그대로 노출). OOM 전용 경로(`format_oom_help`)는 기존 안내에 이미 batch size
  문구가 있어 변경 없음.
- `app/core/i18n.py` — `cfg.ckpt_every_fixed_tip` ko/en 신규.

### 추가
- `tests/test_trainer_error_tip.py` — 비-OOM RuntimeError/일반 Exception/OOM
  3가지 경로 모두 batch size 안내 문구가 포함되는지 확인하는 회귀 테스트.

## [v1.12.0] 2026-10-28

사용자 요청: 학습 진행 다이얼로그의 "멈춘 것처럼 보이는" 준비 구간(디바이스 선택
~ optimizer 구성) 가시화(`docs/specs/training-progress-and-stop-fix-2026-10-28.md`
작업 B/C). 작업 A(중지 버그 수정)는 이전 라운드(v1.11.1 이후 커밋 0be9c31/0d1c834)에서
이미 완료됨.

### 추가
- `app/core/trainer.py` — `TrainerWorker`에 `stage_changed(str)` 시그널 추가. `_train()`
  준비 단계 6곳(`device`/`dataset_train`/`dataset_val`/`dataloader`/`model_to_device`/
  `optimizer`) 진입 직전 emit, 각 단계 종료 시 `time.perf_counter()` 기반 경과시간을
  `log.info()`로 기록(작업 C — 느린 구간 측정 가능하게 만듦, 알고리즘 개선은 범위 밖).
- `app/widgets/training_progress_dialog.py` — 학습 큐(`q_box`) 바로 아래 준비 단계
  로그용 컴팩트 `QListWidget`(높이 상한 90px) 추가. `set_current_job()` 시 clear,
  신규 `append_stage(key)`로 `"[idx/6] {label}"` 형식 한 줄 append.
- `app/tabs/training_tab.py` — `_run_next_job()`에서 `stage_changed` 연결(신규
  `_on_stage_changed` 슬롯 → 다이얼로그 `append_stage` 호출), `_retire_trainer()`
  disconnect 목록에도 포함(stale-signal 방지).
- `app/core/i18n.py` — `train_progress.stage.*` ko/en 6쌍 신규(라벨만 번역,
  `"[idx/6]"` 포맷은 코드에서 조립).

### 변경
- `app/widgets/config_form.py` — 학습 설정 기본값 변경(사용자 요청). DataLoader
  `num_workers` 기본값을 CPU 코어 기반 자동 감지(상한 2) 대신 `0`(메인
  프로세스만 사용, 워커 기동 비용 없음)으로 고정. LR 스케쥴러 기본 선택을
  "없음" 대신 `ReduceLROnPlateau`(val loss 정체 시 자동 감소)로 변경
  (`findData("plateau")`로 `_SCHEDS` 순서 변경에도 안전하게 조회).

---

## [v1.11.1] 2026-10-28

사용자 요청: 존/R분석 탭 i18n 라운드(에디션 브랜치) 검증 중 발견된 공용
`InferenceImageList` 위젯의 영문 미지원(BUG-033)을 main에도 독립 적용.

### 수정
- `app/widgets/inference_image_list.py` — `editable=False`(추론 탭 기본값)일 때
  제목 라벨/검색창 placeholder/정렬 라벨이 `t()`를 거치지 않고 한국어로
  하드코딩돼 있던 것을 기존 `infer.image_list`/`browser.search_placeholder`/
  `browser.sort_label` 키 재사용으로 수정. 신규 번역 키 추가 없음.

---

## [v1.11.0] 2026-10-27

사용자 요청: 라벨링 탭의 툴바/뷰어(pan·zoom)/이미지 리스트를 재사용 가능한
공유 위젯으로 추출해 추론 탭(+차후 존분석/R분석 탭)에도 적용(`docs/specs/
shared-widgets-toolbar-viewer-imagelist-2026-10-27.md`, main 브랜치 1단계).

### 추가
- `app/widgets/view_transform.py` 신규 — `AnnotationCanvas`/`OverlayViewer`의
  wheel-zoom·fit-view·pan-drag·canvas→image 좌표변환 공식을 상태 없는 공용
  함수로 추출(완전 동일했던 복붙 중복 제거). GitHub #9 드래그 중 휠 줌 보강
  블록은 그대로 보존.
- `app/widgets/brush_toolbar.py` 신규 — 브러시/지우개/영역삭제/pan/undo/
  브러시크기를 라벨링 탭(+차후 존분석/R분석 탭) 공용 컨트롤러로 추출. 기존
  툴바 아이콘 순서(폴리곤/브러시/채움/지우개/영역삭제/select/pan, 단축키
  Q/W/E/R/D/A/S 1:1 공간 대응)는 완전히 그대로 유지.
- `app/widgets/inference_image_list.py`에 `show_status_icons`/`editable`
  생성자 플래그 추가 — 라벨링 탭 이미지 리스트가 상태 아이콘(●/✓/○)·범례·
  파일/폴더 추가·다중삭제·mutation guard·Ctrl+C 파일명 복사를 모두 지원하게
  됨(추론 탭은 기존 기본값 경로라 동작 무변경). 정렬 모드가 `status_done`/
  `status_todo` 포함 총 7종으로 확장.

### 변경
- 라벨링 탭 이미지 리스트가 `images/` 하위 폴더를 재귀 스캔한다(이전엔 최상위
  1단계만 스캔 — BUG-005로 죽어있던 폴더 그룹핑의 개선, 데이터 손실 없음).

### 제거
- `app/widgets/image_browser.py` 제거(`inference_image_list.py`로 완전 통합).

---

## [v1.10.5] 2026-08-28

### 수정
- Python 3.12 빌드 환경에서 최신 CUDA PyTorch wheel의 `c10.dll`이 WinError 1114로
  초기화되지 않아 installer 빌드가 중단되던 문제 수정.
- Windows/Python 3.12/RTX 50 계열을 지원하는 검증 조합인 PyTorch 2.7.1 cu128과
  torchvision 0.22.1로 installer 런타임을 고정.
- 빌드 의존성 설치를 한 번의 해석 과정으로 통합해 torch/torchvision 호환 조합 유지.

### 빌드
- installer 및 EXE 버전을 `1.10.5`로 갱신.

---

## [v1.10.4] 2026-08-28

### 수정
- 기존 `build\venv`가 Python 3.12가 아니거나 Python 실행 파일이 손상된 경우 자동 삭제 후 재생성.
- 의존성 설치 후 최종 검사에서도 Python 3.12를 다시 확인해 잘못된 환경의 빌드 진행 차단.

### 빌드
- installer 및 EXE 버전을 `1.10.4`로 갱신.

---

## [v1.10.3] 2026-08-28

### 수정
- 새 Python 3.12에 PyQt6 등 빌드 패키지가 없어 `build.bat`가 즉시 종료되던 문제 수정.
- 일반 PowerShell/CMD 실행 시 `build\venv`를 자동 생성하고 CUDA PyTorch, 런타임 패키지,
  PyInstaller를 최초 1회 설치한 뒤 이후 빌드에서 재사용.
- 사용자가 conda 또는 venv를 직접 활성화할 필요가 없도록 빌드 환경을 스크립트 내부에서 관리.

### 빌드
- installer 및 EXE 버전을 `1.10.3`으로 갱신.

---

## [v1.10.2] 2026-08-28

### 수정
- GitHub #27: 일반 PowerShell/CMD에서 `build.bat` 실행 시 Microsoft Store용
  `WindowsApps\\python.exe` 별칭을 실제 Python으로 오인하던 문제 수정.
- 가상환경 활성화 없이 `py -3.12`로 등록된 시스템 Python 3.12를 우선 선택하고,
  실패 시에도 `WindowsApps` 별칭은 후보에서 제외.
- 필수 패키지가 없으면 선택된 Python에 실행할 정확한 pip 명령을 안내.

### 빌드
- installer 및 EXE 버전을 `1.10.2`로 갱신.

---

## [v1.10.1] 2026-08-28

### 수정
- `build.bat`이 프로젝트 의존성이 없는 다른 Python을 선택해 설치판에서
  `ModuleNotFoundError: No module named 'PyQt6'`가 발생할 수 있던 문제 수정.
- 선택한 단일 Python에서 PyQt6·PyInstaller를 먼저 검증하고 메타데이터 생성과
  PyInstaller 빌드까지 같은 인터프리터만 사용.
- Anaconda의 간접 의존성이 PyQt5/PySide를 함께 수집하지 않도록 PyQt6 외 Qt 바인딩 제외.
- PyQt6·PyTorch·torchvision·OpenCV·NumPy·Pillow·Albumentations·openpyxl·matplotlib을
  빌드 전에 모두 검사해, 오프라인 설치본에서 필수 패키지가 누락되는 불완전한 빌드를 차단.
- Windows 독립 실행본에서 Qt가 CUDA Torch보다 먼저 초기화되어 `c10.dll` WinError 1114가
  발생하지 않도록 Torch를 PyQt6보다 먼저 로드.

### 빌드
- installer 및 EXE 버전을 `1.10.1`로 갱신.

---

## [v1.10.0] 2026-08-28

### 추가
- GitHub #23 전체 이미지 비동기 추론과 즉시 진행률 표시.
- 최고 IoU Best Model과 epoch별 train/val loss·IoU JSON/PNG 자동 저장.
- 추론 결과 원본/오버레이 `F` 전환.
- 설치판 실행 직후 준비 상태와 현재 로딩 단계를 표시하는 시작 splash 화면.

### 수정 및 성능
- 오버레이 불투명도가 배경 밝기를 바꾸지 않도록 전경에만 혼합 적용.
- 슬라이더 입력 디바운스, 오버레이 재블렌딩, 줌·팬 보존과 대형 결과 메모리 복사 축소.
- 접근할 수 없는 최근 프로젝트 경로 때문에 시작 창이 열리지 않는 문제 수정.

### 빌드
- installer 및 EXE 버전을 `1.10.0`으로 갱신.

---

## [v1.9.0] 2026-08-27

### 추가
- 추론 결과에 AI score·픽셀 threshold를 제공하고 blob별 결과를 Excel로 내보내는 기능.
- 라벨링 목록에서 선택한 이미지 파일명을 `Ctrl+C`로 복사하는 기능 (GitHub #17).
- 기존 라벨을 경계로 사용하는 브러시 채우기와 도구 타입과 무관한 동일 클래스 병합
  (GitHub #15, #12).
- 라벨링 탭에서 여러 이미지를 선택해 한 번에 양품화하는 일괄 처리 기능.

### 수정 및 성능
- 첫 이미지 자동 로드 문제(BUG-017), annotation 삭제·가져오기·내보내기 병목과
  내보내기 메모리 부족 문제를 개선.
- 사용 중인 내보내기 파일의 잠금이 풀릴 때까지 재시도하도록 처리 (GitHub #16).

### 빌드
- `release.ini`를 버전·제품 정보의 단일 기준으로 사용하고 Windows EXE 및 installer
  버전 메타데이터를 자동 생성·검증.

---

## [v1.8.0] 2026-08-25

### 사용자 요청
> "v1.7.0 이후 13커밋이 쌓였다. 새 버전으로 태깅하고, exe/installer를 처음부터 다시
> 빌드해서 GitHub Release로 업데이트해줘."

### 추가
- **어노테이션 가져오기(Import)**: 내보내기(export)의 짝 기능. 이미지 목록에서 기존
  어노테이션과 충돌 시 덮어쓰기/기존 유지 정책을 선택해 가져올 수 있음
- **SegFormer / SegNeXt / PIDNet 모델 프리셋**: 모델 탭 프리셋 팝업에 최신 논문·주요
  기업 공개 세그멘테이션 아키텍처 3종 추가

### 수정
- 팬 드래그 중 휠 줌 시 초점이 어긋나던 문제 수정 (GitHub #9)
- 지우개 브러시 실시간 프리뷰 색상을 빨강 대신 중립 회색으로 변경 (칠하기 색과 혼동 방지)
- 브러시 채우기 시 시작·끝점 강제 연결 제거 (의도치 않은 폐곡선 생성 방지)

### 기술
- `installer/setup.iss`: `MyAppVersion "1.8.0"`
- `app/widgets/import_dialog.py`(신규): 가져오기 다이얼로그 (충돌 정책 선택 포함)
- `app/model_presets/`(신규 패키지): `segformer.py` / `segnext.py` / `pidnet.py` 프리셋 정의

---

## [v1.7.0] 2026-08-24

### 사용자 요청
> "github에 installer 빌드된 것까지 포함해서 올려줘."

v1.6.0 이후 161커밋 동안 버전 태깅이 누락된 채 기능 추가·GitHub 이슈 대응·성능
개선·UI 재편이 누적됐다. 이번 릴리즈는 그 전체를 하나의 배포 단위로 묶어 정식
버전을 매기고, 처음으로 Windows 설치 프로그램(exe installer)을 제공한다.

### 추가
- **Windows exe + Inno Setup 인스톨러**: `build.spec`(PyInstaller onedir) +
  `installer/setup.iss`(Inno Setup) + `build.bat` 원클릭 빌드 스크립트. per-user
  설치(관리자 권한 불필요), 앱 로고("Vertex Frame") 아이콘을 exe/설치 프로그램에 적용
- **프로젝트 내보내기/가져오기** (GitHub #2): 프로젝트 전체(이미지·어노테이션·체크포인트·
  classes.json)를 zip으로 내보내고 되가져오기
- **UI 재편**: 라벨링/학습/추론 탭에 자유 리사이즈 서브스플리터 적용, 학습 탭 큐 영역·
  추론 탭 이미지 목록(검색/정렬/트리형 폴더) 개편
- **LR 스케줄러 9종**, **CUDA 종합 진단 팝업**, 단축키 왼손 QWER 재배치, 폴더 접기/펼치기
  그룹 헤더, 앱 종료 전 확인 팝업, RGB 채널별 그레이스케일 뷰어 등 다수 UX 개선
- **디자인 톤 정리**: 장식 이모지 제거 → 기능 아이콘 19종 SVG/QIcon화, i18n 전체 영어
  전환, matplotlib 손실 그래프·모델 탭 에디터 팔레트를 앱 표준 배색으로 정규화

### 수정 (성능)
- 어노테이션 개수 증가 시 로딩 지연 8.6×/2.1× 개선(GitHub #6-B), 오버레이 재생성 중
  깜빡임 제거(#6-A), 학습 데이터로더 이미지 캐시 + `num_workers` 자동 감지,
  추론 결과 미리보기 다운스케일, 이미지 브라우저 검색 디바운스, 앱 기동 시
  torchvision/albumentations 지연 임포트로 콜드 스타트 단축
- `rle_encode` 언더플로우로 인한 데이터 유실(BUG-002), 캔버스 유령 어노테이션·undo
  OOM 크래시(BUG-003/014), 서브스플리터 접힘·아이콘 stale 경쟁조건·브러시 크기
  다이얼로그 stray 어노테이션 등 버그 다수 수정 (BUG-005~015)
- `build.bat` 한글 텍스트 인코딩 깨짐(`chcp 65001`로도 못 잡던 파싱 오류) → ASCII 전환,
  `SetupIconFile` 경로를 dist 레이아웃 대신 소스 저장소 기준으로 고정

### 기술
- `installer/setup.iss`: `MyAppVersion "1.7.0"`, `PrivilegesRequired=lowest`,
  `SetupIconFile=..\app\resources\app_icon.ico`
- `app/resources/app_icon.ico` 신규 자산 (앱/exe/설치 프로그램 공용 아이콘)

---

## [v1.6.0] 2026-05-16

### 사용자 요청
> "첫번째 도구에서 선이 연결되는걸 찾는게 어려워. 적당히 합쳐질 것 같으면 합쳐질 수 있도록 해줘. UI 상에서 원의 테두리가 흰색으로 칠해진다거나 하는 방식으로 구별해줘. RGB를 분리해서 볼 수 있도록 해줘 — 이미지 뷰어 밑에 UI를 분리해서 만들어줘. 마우스가 올라가있는 부분의 pixel 값들도 옆에다가 label로 표시해줘."

### 추가
- **폴리곤 Snap-to-Close**: 첫 꼭짓점 15px 이내 접근 시 흰 원 + 반투명 내부 표시 → 클릭으로 즉시 닫기 (더블클릭 불필요)
- **채널 분리 뷰어**: 캔버스 하단 20px 스트립에 [원본] [R] [G] [B] 토글 버튼
- **픽셀 값 표시**: 마우스 위치의 `x,y  R:255  G:128  B:0` 실시간 표시 (스트립 우측)

### 기술
- `annotation_canvas.py`: `_poly_snap` 상태, `_SNAP_PX=15`, `pixel_hovered` 시그널, `set_channel()`, `_apply_channel_filter()`, `_cache_pixel_image()`
- `labeling_tab.py`: `_build_channel_strip()`, `_on_pixel_hovered()`, `QButtonGroup` 채널 뮤텍스

---

## [v1.5.0] 2026-05-16

### 사용자 요청
> "annotation 있는 이미지를 불러올 때 되게 느려."  
> "annotation 처음 그릴때는 속도가 괜찮은데 하나 그리고 나서부터 되게 느려."

### 수정 (성능)
- **`rle_encode` Python 루프 → numpy 벡터화**: 2000만 픽셀 순회 제거 → `np.diff + np.where` 수 ms
- **저장 백그라운드 스레드**: `_do_save` 에서 `rle_encode` 를 `threading.Thread(daemon=True)` 로 분리
- **오버레이 백그라운드 빌드**: `_OverlayWorker(QThread)` — 이미지 즉시 표시, 오버레이 비동기 교체

---

## [v1.4.0] 2026-05-16

### 사용자 요청
> "이미지 로드할때부터 엄청 느려. 여전히 너무 느려. 어디서 병목이 생기는지 확인할 수 있도록 log 를 만들어줘."  
> "perf log 기반으로 다시 최적화해줘."

### 추가
- **PerfProfiler** (`app/core/perf_logger.py`): 30프레임마다 단계별 avg/max ms 리포트 → `data/logs/perf.log`
- **Bbox 기반 마스크 연산**: `_resolve_overlap_and_merge`, `_consolidate_class_region` — 전체 20MP 대신 칠한 bbox 영역만 처리 (500× 빠름)
- **`_flood_erase` bbox 최적화**: connectedComponents 를 non-zero bbox 로 제한

### 수정 (성능)
- `_apply_eraser`: bbox 단락 평가로 빈 마스크 검사 개선
- `change_selected_class`: 선택 어노테이션 union bbox 기준 통합

---

## [v1.3.0] 2026-05-04

### 사용자 요청
> "라벨링할 때 엄청 버벅이고 있어. 이미지가 20MP 카메라로 찍은 거라 5000×4000 정도야."

### 추가 / 수정 (성능)
- **Display Pixmap 캐시**: zoom 버킷별 pre-scaled pixmap → 25× 작아진 blit 비용
- **Overlay 해상도 캡 (`MAX_OVERLAY_DIM=2048`)**: 80MB ARGB32 → 13MB (6× 감소)
- **Pan/Zoom 30Hz 쓰로틀**: `_schedule_repaint()` — mousemove마다 update() 방지
- **Smooth 백그라운드 스케일** (`_SmoothScaleWorker`): idle 후 고품질 보간을 비블로킹으로

---

## [v1.2.0] 2026-05-04

### 사용자 요청
> "추론에서 무조건 모델을 업로드해야 하는 것 같아. 체크포인트를 선택하면 학습할 때 사용했던 모델로만 돌릴 수 있게 해줘."

### 수정
- 체크포인트 선택 즉시 `config.model_source` 읽어 모델 자동 인스턴스화
- 추론 탭 체크포인트 테이블에 "모델" 컬럼 추가
- 체크포인트 메타에 `model_source` 저장 (trainer)

### 사용자 요청
> "학습할 때 AI 모델을 선택할 수 있도록 변경해줘. AI 모델 프리셋 부분 추가하는 건 따로 팝업을 띄우는 식으로 바꿔줘."

### 추가
- **`ModelPresetDialog`** 팝업: 7종 프리셋 목록 + 설명 + 에디터 불러오기
- **학습 탭 모델 선택**: 큐 작업별 모델 드롭다운 (현재 로드 or 프리셋)

### 사용자 요청
> "학습 창에서 손실 그래프 크기를 키워줘. Y축으로 키우라는 이야기야. EPOCH 메트릭과 체크포인트는 최소한으로 옆에다가 작게 만들거나 삭제해."

### 수정
- 손실 그래프 / 메트릭·체크포인트 수평 분할 (QSplitter)
- 메트릭 3열(Ep/Val/IoU), 10px 소형 폰트

---

## [v1.1.0] 2026-05-04

### 사용자 요청
> "학습할 때 PATCH TRAINING 이면 EPOCH 이랑 다르게 샘플링 이미지는 많아서 LOSS 들이 더 많이 나오지 않아? 이걸 시간 순서대로 TRAIN, VAL LOSS 그래프에 더 실시간으로 그려질 수 있게 하면 좋을 것 같은데."

### 추가
- **배치 레벨 실시간 Train Loss**: `training_started(total_batches)` 시그널 → 분수 epoch 좌표
- **EMA 스무딩** (α=0.08): 노이즈 많은 배치 loss 부드럽게
- **Step 카운터**: `Step N / M · ETA HH:MM` 스텝 기반 정확한 ETA
- **Epoch 경계 점선**: 그래프에 epoch 구분선 자동 추가

### 사용자 요청
> "현재 이미지에서의 라벨링 데이터를 볼 수 있는 리스트창을 하나 추가해주고 그 리스트에서 선택 시 해당 라벨링 데이터가 표시될 수 있게 해줘."  
> "같은 class라도 다른 곳에 있으면 따로 표시해줘."

### 추가
- 어노테이션 목록 패널 (오른쪽 180px): `#순번 [타입] 클래스명 @(cx,cy) · 면적px`
- 목록↔캔버스 양방향 선택 동기화

---

## [v1.0.0] 2026-04-19  (초기 완성 버전)

### 사용자 요청
> "PyTorch 세그멘테이션 모델을 위한 로컬 데스크탑 GUI. 라벨링 → 학습 → 추론 전 과정."

### 구현된 전체 기능

#### 🗂 프로젝트 시스템
- 시작 다이얼로그: 새 프로젝트 / 기존 열기 / 최근 목록
- 프로젝트별 격리: images / annotations / checkpoints / user_models / classes.json
- 전환 버튼 🔄, 폴더 열기 📁, 저장 경로 설정 (설정 탭)

#### 🎨 라벨링 탭
- 도구: 📐폴리곤 / 🖌브러시 / 🪣윤곽채우기 / 🧹지우개 / 🧲연결지우개 / 🔲선택 / ✋이동
- 브러시 픽셀 독점성 + 같은 클래스 연결 자동 병합
- 선택 도구: 단일클릭 / Shift다중 / 드래그범위 / 이동(드래그)
- 이미지 목록: 리스트뷰 ●라벨됨 ✓OK ○미라벨, 다중선택 Del 삭제
- ✅ OK 표시 / N 이전 이미지 어노테이션 복사
- ↑↓ 이미지 이동, Tab 패널 숨김
- 어노테이션 목록 패널 / 로그 패널

#### 🎯 학습 탭
- 다중 작업 큐 (이름 설정, 작업별 모델 선택)
- 실시간 손실 그래프 (배치 레벨 EMA + Epoch Val)
- Step 카운터 + 스텝 기반 ETA
- 진행 팝업 (비모달)
- 자동 patches_per_image 계산 버튼 🔄

#### 🔍 추론 탭
- resize / sliding_window 모드, 오버랩 설정
- 체크포인트 선택 시 모델 자동 결정
- 투명도 슬라이더, 클래스 범례

#### 🧠 모델 탭
- AST 샌드박스 검증 + 제한적 exec
- 📚 프리셋 팝업 (7종: U-Net / U-Net++ / Attention U-Net / DeepLabV3 계열 / FPN-SegNet)

#### ✨ 오토 라벨링
- 빠른 학습 + 오토 라벨링 (고정 30 epochs, 결함 우선 샘플링)
- 미리보기 팝업 → 합치기 확인 후 저장

#### ⚙️ 설정
- 언어 (한국어 / English)
- 단축키 테이블
- 로그 경로 (app.log / errors.log / perf.log)
- 프로젝트 저장 경로

#### 📤 내보내기
- JSON (상대좌표) / YOLO-seg / COCO 포맷

#### 🔧 성능 / 안정성
- GPU 사용 불가 시 팝업 (CPU 진행 여부)
- AMP CC<7.0 자동 비활성화
- Maxwell/Pascal GPU 경고
- 배경 overlay/smooth 스케일 (비블로킹)
- Bbox 기반 마스크 연산

---

## 버전 관리 정책

```
vMAJOR.MINOR.PATCH
  MAJOR: 핵심 아키텍처 변경 (프로젝트 시스템, 학습 파이프라인 등)
  MINOR: 기능 추가 (새 도구, 탭, 다이얼로그)
  PATCH: 버그 수정, 성능 개선, UI 조정
```

### 브랜치 전략 (권장)
```
main        — 안정 버전 (릴리즈 태그)
dev         — 개발 통합
feature/*   — 개별 기능
hotfix/*    — 긴급 수정
```

### 커밋 메시지 형식
```
feat: 새 기능 요약
fix:  버그 수정 요약
perf: 성능 개선
docs: 문서만 변경
refactor: 기능 변경 없는 코드 정리
```
