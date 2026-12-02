# Continual Training (이어서 학습) 스펙 — 2026-11-28

사용자 확정 요구: 학습 탭에서 체크포인트를 선택하고 모드를 고른다.
- **Resume**: 모델·옵티마이저·스케쥴러 state + epoch 복원, N+1 epoch부터 이어서.
- **Fine-tune**: 모델 가중치만 로드, 옵티마이저·스케쥴러·epoch 는 새로 시작 (새 이미지/라벨 추가 후 개선 용도).

코드는 건드리지 않았다. 아래는 코드(`trainer.py`, `training_tab.py`, `config_form.py`,
`inference_engine.py`, `dataset.py`)를 읽고 확인한 사실 기반 설계다.

## 0. 현재 코드 사실 (설계 전제)

- 체크포인트 dict: `epoch, model_state_dict, optimizer_state_dict, scheduler_state_dict(None 가능),
  train_loss, val_loss, metrics, config{image_w,image_h,sample_mode,model_source,scheduler,num_classes}`.
  `config`에 optimizer 종류/lr/epochs 는 **없다**. 파일명: `{prefix}_best.pt`, `{prefix}_epoch_{n:04d}.pt`,
  `{prefix}_training_metrics.json/png` (prefix = 큐 작업 이름 `job.name`, 비면 prefix 없음).
- `_train()` 은 `range(1, cfg.epochs+1)`, `best_iou=-inf`, `history=[]` 로 항상 새로 시작.
  `training_metrics.json` 은 `_train()` 끝에서 메모리 `history` 로 **덮어쓰기** 쓴다.
- train/val 분할은 `_rnd.shuffle`(무시드)로 이미지 인덱스(=`dataset._pairs` 위치)를 셔플 → 실행마다 다르다.
  이미지 추가/삭제 시 위치 자체도 바뀌므로 "인덱스 저장"은 부적합.
- `history` 가 비었는지가 BUG-026(1 epoch도 못 채워도 최소 1개 저장)과 stop 처리 분기(`if stopped_early and history`,
  validation 루프의 `if history and stop`)에 쓰인다 → history 를 seed 하면 이 의미가 깨진다(§3 주의).
- 학습 탭은 큐 작업(`TrainingJob`)을 추가 시점에 `TrainingConfig`+`model_source` 로 저장하고, 시작 시점에
  `_resolve_model_for_job(job, num_classes)` 로 모델을 만든다(프리셋도 현재 `num_classes` 전달 — 2026-11-05 수정).
- 추론 엔진은 `torch.load(map_location=...)` + `load_state_dict(..., strict=False)`(조용히 틀릴 수 있음).
  `list_checkpoints()`, `load_checkpoint_meta()`, `model_source_label()` 은 재사용 가능.
  **`strict=False` 패턴은 재사용 금지** — Resume/Fine-tune 은 strict 로드가 안전장치다.
- `torch.load` 에 `weights_only` 를 지정하는 곳이 코드/문서 어디에도 없다(`SECURITY.md` 는 pickle import 차단만
  언급, 체크포인트 로드 정책 없음). torch>=2.6 기본값 `weights_only=True` 로 동작. 신규 필드는 전부
  내장 타입(list[str]/dict/float/int)이라 호환. **`weights_only=False` 금지**를 SECURITY.md 에 1줄 추가 권고.

## 1. 호환성 검증 (`check_compat`) — 차단 vs 경고

| 항목 | Resume | Fine-tune |
|---|---|---|
| `num_classes` 불일치 | **차단** | 결정 D1 (기본 차단) |
| `model_source` 가 서로 다른 프리셋 (`preset:a` vs `preset:b`) | **차단** | **차단** |
| `model_source` loaded↔preset 혼합, 구 체크포인트(`""`) | 경고 후 진행, strict 로드가 최종 판정 | 동일 |
| `loaded` vs `loaded` | 코드 동일성 검증 불가 → strict 로드가 최종 판정 | 동일 |
| `image_w/h` 불일치 | 경고(정보) — 완전합성곱 모델은 무관, 고정 크기 모델은 strict 로드/forward 에서 실패 | 경고(정보) |
| `sample_mode` 불일치 | 정보 로그만 | 정보 로그만 |
| `load_state_dict(strict=True)` 실패 | **차단**(missing/unexpected 키 앞 N개를 에러 메시지에) | 동일 |
| 체크포인트 파일 손상/로드 실패 | 차단 | 차단 |
| 체크포인트에 `num_classes` 없음(구 체크포인트) | 검사 생략, strict 로드로 판정 | 동일 |

- **strict 항상 True**. 실패는 `training_error` 시그널(Worker 시작 시점)로, UI 에서는 작업 추가 시점에
  메타 기반 사전 검사로 즉시 피드백(권위 있는 검사는 Worker 시작 시점 — 큐 대기 중 파일이 바뀔 수 있음).
- 체크포인트 선택 시 학습 탭 모델 콤보를 체크포인트의 `model_source` 로 **자동 선택+잠금**(프리셋일 때) —
  불일치 가능성을 UI 단에서 제거. `loaded` 이면 현재 로드된 모델 사용.
- 검증 로직은 Qt 무의존 신규 `app/core/continual.py` 에 두고 UI(사전 검사)와 Worker(권위 검사)가 공유.

## 2. Resume 동작 규칙

1. **epochs 의미(결정 D2, 권고: 총 목표 epoch)**: `cfg.epochs` = 도달할 총 epoch. ckpt epoch=30, epochs=100 →
   31~100 실행. `epochs <= ckpt.epoch` 이면 차단("목표 epoch는 N보다 커야 함"). Resume 선택 시 epochs 라벨을
   "목표 총 epoch (현재 N)"으로 바꾸고 기본값을 `max(현재값, N+…)`로 두지 않고 사용자 입력 유지(자동 채움 안 함).
   Fine-tune 은 기존 의미(실행할 epoch 수, 1부터).
2. **옵티마이저/스케쥴러: 체크포인트 state 가 우선**. `optimizer.load_state_dict` 는 param_groups(lr·weight_decay)까지
   덮어쓰므로 UI 의 lr/optimizer/weight_decay/momentum 은 Resume 에서 무시된다 → 폼에 "Resume: 옵티마이저·
   스케쥴러 설정은 체크포인트 값 사용" 안내 표시. LR 을 바꾸고 싶으면 Fine-tune 사용(LR override 는 v1 비범위).
   optimizer 종류가 달라 `load_state_dict` 가 `ValueError` 면 차단 + "Fine-tune 을 사용하세요" 안내
   (구 체크포인트는 config 에 optimizer 이름이 없어 예외 처리로만 판정 — 신규 ckpt 부터 `config.optimizer` 저장).
3. **스케쥴러**: Resume 은 `config.scheduler` 종류를 체크포인트 것으로 강제(`cfg.scheduler` 덮어쓰기)한 뒤
   `_build_scheduler` → `scheduler.load_state_dict`. 스케쥴러 변경은 Fine-tune 으로 유도.
   종류별 주의:
   - `onecycle`: 총 스텝이 state 에 고정. 남은 epoch × `len(train_loader)` > `total_steps - last_epoch` 이면 **차단**
     (이미지 수가 바뀌면 `len(train_loader)` 도 바뀌므로 흔한 경우) — 아니면 진행.
   - `cosine`/`poly`: T_max/total_iters 는 state 값(원래 지평) 사용. 목표 epoch 가 원래 지평을 넘으면 경고
     (cosine 은 지평 이후 LR 이 다시 상승하는 주기식이므로).
   - `warmup_cosine`: LambdaLR 은 람다를 저장하지 않아 UI 의 `epochs`/`sched_warmup_epochs`/`sched_eta_min` 로 재구성
     → 목표 epoch 를 바꾸면 LR 곡선이 달라질 수 있음(경고 문구 1줄).
   - `plateau`: state 에 best/num_bad_epochs 포함, 그대로 복원.
4. **best_iou/history 이어받기**: 새 체크포인트에 `history`(list[dict]) 와 `best_iou` 를 함께 저장(자기완결).
   Resume 시 `history` seed = ckpt `history`(없으면 `{src_prefix}training_metrics.json` 에서 `epoch<=ckpt.epoch` 만,
   그것도 없으면 빈 리스트) , `best_iou` = seed history 의 max `mean_iou`(없으면 ckpt `metrics.mean_iou`).
   차트는 N+1 부터 그리고(v1), 학습 종료 시 PNG/JSON 은 seed 포함 전체 이력으로 기록.
5. **출력 파일명(결정 D3, 권고: 새 prefix, 원본 불변)**: 작업 이름(`job.name`)이 새 prefix. 원본 체크포인트는
   절대 덮어쓰지 않는다. 작업 이름 기본값 `{원본 prefix}_resume` / `_ft` 자동 채움, 디스크에
   `{name}_*.pt|training_metrics.*` 가 이미 있으면 **확인 팝업(덮어쓰기)**. (참고: 일반 학습은 현재 같은 이름이면
   조용히 덮어씀 — 이번 범위 밖, 갭으로만 기록.) epoch 번호는 절대 epoch(`epoch % checkpoint_every`).
   `best.pt` 는 seed 한 `best_iou` 를 넘을 때만 갱신 → "이어서 했더니 best 가 나빠짐" 방지.
6. **train/val 분할 재현성**: 체크포인트에 `val_images`(이미지 **파일명** 리스트, `dataset._pairs[i][0].name`)를 저장.
   (인덱스가 아니라 파일명인 이유: 이미지 추가/삭제로 인덱스가 바뀜.)
   - Resume/Fine-tune 둘 다 기본 "이전 검증 이미지 유지": val = 저장된 val_images ∩ 현재 존재 이미지,
     새 이미지·기존 train 이미지는 전부 train. (Fine-tune 도 이미 학습에 쓴 이미지를 val 로 평가하면 오염이므로
     기본 on, 폼에 체크박스 `이전 검증 이미지 유지`; Resume 은 항상 강제.)
   - val_images 가 없는 구 체크포인트: 경고 팝업("검증 누수 가능성, 새로 무작위 분할") 후 진행 — 차단 아님.
   - 유지된 val 이 0장이 되면(전부 삭제) 경고 후 새 무작위 분할. 이때 `val_split` 은 상속 시 무시(새 이미지가
     train 으로만 가므로 val 비율이 줄어듦 — 안내 로그).

## 3. 체크포인트 포맷 / TrainingConfig / TrainerWorker

**포맷**: 기존 키 불변, 신규 키는 전부 **optional 추가**(하위 호환, 버전 키 불필요 — 키 존재로 판별).
- `history`, `best_iou`, `val_images`, `config.optimizer`, `scaler_state_dict`(AMP 사용 시, 없으면 새 scaler),
- `continual`: `{"mode": "resume"|"finetune", "parent": "<파일명>", "parent_epoch": int}` (계보 기록용).
- 구 체크포인트: 키 부재 시 각 규칙의 폴백(§2)으로 동작. 추론 탭은 `.get` 이라 영향 없음.
- 저장 값은 내장 타입으로 캐스팅(`float()`/`int()`/`str()`)해 `weights_only=True` 로드 보장.

**TrainingConfig 추가 필드** (기본값으로 기존 동작 유지, 큐 작업에 그대로 직렬화됨):
```
init_mode: str = "none"          # "none" | "resume" | "finetune"
init_checkpoint: str = ""        # 체크포인트 절대경로
keep_val_split: bool = True      # 이전 val_images 유지 (resume 은 강제 True)
```
**TrainerWorker 변경 지점** (생성자 시그니처 불변 — cfg 에서 읽음):
1. `_train()` 모델 `.to(device)` 직후, optimizer 생성 직후: `continual.load_into(model, optimizer, scheduler, ckpt, mode)`
   (모델은 strict 로드, Resume 일 때만 optimizer/scheduler/scaler load). `torch.load(..., map_location="cpu")`, 적용 후 `del ckpt`.
2. 분할 부분: `continual.pick_val_images(...)` 결과로 `val_img_idx/train_img_idx` 결정, 없으면 기존 셔플 경로 그대로.
3. 에폭 루프: `for epoch in range(start_epoch+1, cfg.epochs+1)`. `training_started` 의 `total_epochs` = `cfg.epochs`(총 목표).
4. **주의(BUG-026 회귀 방지)**: `if stopped_early and history`, validation 의 `if history and stop` 는 "이번 실행에서 완료한
   epoch 수"(`run_epochs_done`)로 판정하도록 바꾸고, seed 이력은 별도 변수(`history = seeded + new`)로 둔다. 그렇지 않으면
   Resume 첫 epoch 중 중지 시 새 prefix 에 아무것도 저장되지 않는다.
5. 체크포인트 dict 에 §3 신규 키 추가. 종료 시 JSON/PNG 는 seed 포함 history.
6. 로그: 모드, 원본 파일, 복원 epoch, 복원한 LR, val 이미지 수 상속 여부.

## 4. UI 변경 (training_tab.py + 신규 위젯 1개 + i18n)

- 신규 `app/widgets/continual_selector.py`(`config_form.py` 는 순수 하이퍼파라미터라 분리 권고): 체크박스
  `이어서 학습` → 체크 시 활성화: **체크포인트 콤보**(`list_checkpoints()`, 파일명 + epoch/IoU 요약은 선택 시 1건만
  `load_checkpoint_meta` 로 지연 로드), **라디오 Resume | Fine-tune**, `이전 검증 이미지 유지` 체크박스, 상태/경고 라벨.
  `get_selection() -> (init_mode, path, keep_val)`; `training_tab._on_add_job` 이 `TrainingConfig` 에 주입.
- 비활성/제한 조건: 프로젝트에 체크포인트 없음 → 전체 비활성(툴팁); 선택 체크포인트가 `best.pt` → Resume 시
  "best 시점(epoch N) — 마지막 epoch 아님" 안내; `epochs <= ckpt.epoch` → Resume 라디오 비활성+사유;
  num_classes/프리셋 차단 사유 → "작업 추가" 버튼 비활성+사유 라벨(사전 검사 기준). Resume 선택 시 모델 콤보 잠금.
- 큐 목록 항목에 모드 배지(`Resume ←name@N` / `Fine-tune ←name`), `TrainingJob.epochs_done`/ETA/`progress.setMaximum`
  는 시작 epoch 반영(`epochs_done = start_epoch` — 현재 `job.epochs_done = 0` 으로 리셋 + 카운터 증가식이면 ETA 가
  틀어짐, 구현 시 `_on_epoch_done` 확인).
- 큐 대기 중 체크포인트 파일 삭제/변경은 Worker 시작 시 재검사로 에러(해당 작업 error 처리 후 다음 작업).
- **i18n**: `app/core/i18n.py` 는 ko/en 딕셔너리 1:1 대응 키 체계(`train.*`) + `t(key)`. 신규 키는 두 언어 동시 추가.
  기존 `training_tab.py` 의 한국어 하드코딩 문자열 패턴을 따르지 말고 전부 `t()` 로. 예상 키: `train.continual.*`
  (enable, checkpoint, mode_resume, mode_finetune, keep_val, hint_resume, hint_finetune, err_num_classes,
  err_preset_mismatch, err_epochs_le, warn_image_size, warn_best_pt, warn_no_val_images, confirm_overwrite,
  err_strict_fail, err_onecycle_horizon, badge_resume, badge_finetune).
- **디자이너 호출 필요(경량)**: 선택 위젯 배치(모델 콤보/작업 추가 행 위 vs 별도 그룹박스), 상태 라벨의
  경고/에러 색 위계(기존 팔레트 재사용, 신규 색 금지), 큐 목록 배지. 목업 1장이면 충분(기능 구현은 목업 대기 없이
  core 단계 선행 가능).

## 5. 엣지 케이스 → 테스트 항목

신규 `tests/test_continual.py`(기존 `tests/test_trainer_error_tip.py`·`test_training_performance.py` 스타일:
가짜 소형 모델 + 임시 체크포인트 dir, Qt 헤드리스; `SEG_DATA_DIR`/`project.checkpoints_dir` 임시 경로 패치).
- `check_compat`: num_classes 불일치(Resume 차단), 프리셋 불일치 차단, loaded 혼합 경고, image 크기 경고,
  `num_classes` 키 없는 구 ckpt, 손상 파일.
- `load_into`: strict 실패 시 missing/unexpected 가 메시지에 포함; Resume 후 optimizer `state` 비어있지 않음 +
  `param_groups[0]['lr']` 가 ckpt 값; scheduler `last_epoch` 복원; Fine-tune 시 optimizer state 비어있음·lr=cfg.lr·epoch 1.
- epoch 계산: Resume ckpt.epoch=3, epochs=5 → 4,5 만 실행; epochs<=3 차단.
- history seed/best_iou: seed max 보다 낮은 epoch 에서 `best.pt` 미갱신; JSON 에 seed+신규 병합.
- 분할: val_images 상속(파일명 기준) / 이미지 추가 시 새 이미지는 train / 삭제된 val 무시 / 전부 삭제 시 재분할 폴백 /
  val_images 없는 구 ckpt 폴백.
- 스케쥴러: 종류별(`step`,`cosine`,`plateau`,`onecycle`,`warmup_cosine`) 저장→복원 후 다음 LR 이 연속 학습과 일치(허용오차);
  onecycle 지평 초과 차단.
- BUG-026 회귀: Resume 첫 epoch 중 stop → 새 prefix 에 체크포인트 1개 저장.
- 체크포인트 하위 호환: 구 포맷(신규 키 없음) 로드 OK, 신규 포맷이 `inference_engine.load_checkpoint_meta`/
  `prepare_inference` 에서 정상 로드(`weights_only` 기본값 하).
- 파일명: Resume/Fine-tune 이 원본 파일을 변경하지 않음(해시/mtime), 같은 이름 충돌 시 확인 경로.
- OOM/AMP 토글(ckpt 는 AMP, 재개는 CPU/AMP off) 에도 로드 성공(`map_location="cpu"` 후 이동).

**검증 에이전트 골든 패스(주요 기능 추가 라운드 → UI 조작 포함 필수)**:
1. 라벨링: 이미지 4~6장 + 클래스 2개 라벨 → 2. 학습: 프리셋 소형(simple_unet), epochs=3, checkpoint_every=1 학습 → 체크포인트 생성 확인.
3. Resume: `이어서 학습` 체크 → 3번 epoch ckpt 선택 → Resume, epochs=5 → 4,5 epoch 만 진행, 차트·진행바·ETA 정상,
   원본 ckpt 불변, 새 `*_best.pt`/`training_metrics.json` 에 epoch 1~5 이력.
4. 이미지 1~2장 추가·라벨 → Fine-tune(같은 ckpt, epochs=2) → epoch 1부터, LR=폼 값, val 이미지 유지(로그), 새 이미지 train 포함.
5. 차단 경로: 클래스 3개로 늘린 뒤 Resume 시도 → num_classes 차단 메시지; epochs<=N → 사유 표시.
6. Stop 중단 후 체크포인트 1개 이상 보존 확인, 7. 추론 탭에서 새 체크포인트로 추론 정상, 8. ko/en 전환 시 신규 문구 누락 없음.

## 6. 구현 단계 · 영향 파일 · 머지 순서

**영향 파일**: 신규 `app/core/continual.py`, `app/widgets/continual_selector.py`, `tests/test_continual.py`;
수정 `app/core/trainer.py`, `app/tabs/training_tab.py`, `app/core/i18n.py`, `docs/AI_MODEL.md`(체크포인트 포맷),
`docs/GUI.md`, `docs/SECURITY.md`(torch.load 1줄), `docs/CHANGELOG.md`, `release.ini`. `dataset.py` 는 수정하지 않음
(`dataset._pairs` 를 trainer 가 이미 `_patches_per_img` 처럼 직접 참조하는 관례 사용 — 속도 라운드와의 충돌 회피).

**단계(구현 에이전트 2회 분량)**:
- **Step A (core, trainer.py 무수정, 지금 착수 가능)**: `continual.py`(`inspect_checkpoint`, `check_compat`, `load_into`,
  `pick_val_images`, 이력 seed 헬퍼) + `tests/test_continual.py` 의 순수 함수 테스트.
- **Step B (trainer.py 훅, 속도 라운드 머지 후)**: `TrainingConfig` 필드, `_train()` 훅 5곳, 체크포인트 신규 키, BUG-026
  분기 수정 + Worker 통합 테스트.
- **Step C (UI, 디자이너 목업 후)**: `continual_selector.py`, `training_tab.py` 연결·배지·ETA, i18n 키 ko/en, 문서.
- A→B→C 순차. A 와 디자이너 목업은 병렬. 검증은 C 완료 후 골든 패스.

**머지 순서 의견**: 학습 속도 최적화 라운드(`trainer.py` 루프 내부 — 데이터 로딩/배치/캐시 영역)를 **먼저 머지**하고,
Step B 는 그 위에서 리베이스해 작업한다. 이유: 속도 라운드는 벤치마크 기반 검증이 얹혀 있어 재검증 비용이 크고,
continual 훅은 로직을 `continual.py` 로 빼 `trainer.py` diff 를 ~40줄로 제한하므로 리베이스 충돌이 작다. Step A/C 는
trainer.py 를 건드리지 않아 속도 라운드와 병렬 가능. 속도 라운드가 길어지면 Step B 를 먼저 내는 것도 가능하나
두 라운드가 같은 영역(`_train()` 분할/루프 헤더)을 만지는지 속도 라운드 diff 를 리더가 사전 확인할 것.

## 7. 버전 판단

신규 사용자 기능 → **MINOR**. 현재 `release.ini` version=1.13.3 → 구현·검증 완료 시 **1.14.0**(속도 라운드가 먼저
태깅되면 그 위에서 재산정). `docs/CHANGELOG.md` 에 `v1.14.0` 추가, `scripts/generate_version_info.py` 로 메타 검증.
(main 기준; zone 에디션은 별도 `zone-v*` 체계라 해당 없음.)

## 8. 사용자 결정 대기 (docs/decisions-needed.md 등록)

- **D1** Fine-tune 에서 `num_classes` 가 다를 때(클래스 추가 후 흔한 케이스): 차단 vs 헤드(모양 불일치 키)만 제외하고
  부분 로드(`strict=False`+shape 필터, 경고). 권고: v1 은 차단(안전, 위 strict 원칙 유지), 수요가 있으면 후속 라운드.
- **D2** Resume `epochs` 의미: 총 목표 epoch(권고) vs 추가 epoch 수.
- **D3** Resume 출력 파일: 새 작업 이름 prefix 로 저장·원본 불변(권고) vs 원본 prefix 에 이어쓰기(JSON 연속, 대신
  원본 덮어쓰기 위험).
