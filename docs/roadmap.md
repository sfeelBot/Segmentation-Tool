# Roadmap — Segmentation Model UI

> 2026-08-28: installer 실행 직후 splash를 먼저 표시하고 핵심 라이브러리·환경·프로젝트
> 화면 준비 단계를 안내하도록 개선. 메인 창 준비가 끝나면 자동으로 닫힌다.

> 2026-08-28: GitHub #23 — 존 분석 전체 이미지 비동기 추론, resize/sliding-window 선택,
> 진행률 표시 및 `F` 원본/오버레이 전환 완료 (`ad4e391`, `7055d13`). 오버레이 불투명도
> 변경 시 배경(클래스 0)은 원본 밝기를 유지하도록 후속 수정 완료. threshold 입력 debounce,
> 원 편집 완료 시 존 재계산, 오버레이 교체 시 줌/팬 유지로 UI 병목 후속 개선 완료.
> 모델 선택 UI 분리는 zone 에디션의 향후 과제로 유지한다.

살아있는 문서. 리더가 상태 변경 시마다 직접 갱신한다(체크박스 토글, 완료 항목 정리) —
append-only가 아니라 최신 상태로 덮어쓴다. 상세 이력은 [docs/CHANGELOG.md](CHANGELOG.md),
[docs/agents/*-log.md](agents/), [QA.md](../QA.md) 참고.

> 2026-08-19 스냅샷: git 커밋 로그·디렉토리 구조 기반 추정이며, 각 항목이 실제로 정상
> 동작하는지는 검증 로그로 확인된 것이 아니다. 필요 시 검증 에이전트가 실행 확인 후 갱신할 것.

## 모델 탭 (`app/tabs/model_tab.py`)
- [x] AST 기반 코드 검증 + 제한적 exec 로딩
- [x] 모델 프리셋 7종(`app/model_presets/`: simple_unet, unet_plusplus, attention_unet, deeplab_resnet, deeplab_mobilenet, fpn_segnet, lraspp_mobilenet) + 선택 팝업(`model_preset_dialog.py`)

## 라벨링 탭 (`app/tabs/labeling_tab.py`)
- [x] 폴리곤 / 브러시 / 지우개 캔버스 (`annotation_canvas.py`)
- [x] 폴리곤 Snap-to-Close (v1.6.0)
- [x] RGB 채널 분리 뷰어 + 픽셀 값 표시 (v1.6.0)
- [x] 자동 라벨링 (`auto_labeler.py`, `auto_label_dialog.py`, `auto_label_preview_dialog.py`)
- [x] 이미지 브라우저 검색/정렬 + 리사이즈 가능 패널(QSplitter)
- [ ] 폴더 그룹핑 — 미지원(단일 평탄 목록). 과거 `[x]` 표시는 오기였음: `_build_folder_tree`
      코드는 있었지만 `reload()`가 비재귀 스캔만 하고 이미지 추가 경로도 전부 평탄 복사라
      실제로는 어떤 사용자 동작으로도 도달 불가능했음(BUG-005, `QA.md` Closed). 2026-08-21
      죽은 코드 제거 완료 — 필요 시 별도 기능 요청으로 재논의
- [x] 다국어(i18n) 지원 (`app/core/i18n.py`)

## 학습 탭 (`app/tabs/training_tab.py`)
- [x] QThread 학습 루프 + 실시간 손실 그래프
- [x] GitHub #23 — 최고 IoU `*_best.pt` 자동 선정 + 모델별 train/val loss·IoU JSON/PNG 저장
- [x] LR 스케줄러 9종
- [x] CUDA 종합 진단 팝업 (`cuda_diag.py`, `cuda_diag_dialog.py`) — 논블로킹
- [ ] 학습 진행 다이얼로그 — 단계별 로그 UI + 느린 시작 구간 조사 + 중지 버그 수정
      (2026-10-28 요청) — 아래 "학습 진행 다이얼로그 — 단계별 로그/느린시작/중지 버그
      (2026-10-28)" 절 참고.

## 학습 진행 다이얼로그 — 단계별 로그/느린시작/중지 버그 (2026-10-28)

사용자 요청 3건: ① 학습 준비 단계(디바이스 선택→데이터셋 구성→DataLoader→
`model.to(device)`→optimizer 생성)가 느릴 때 몇 번째 단계인지 알 수 없음 — "학습 진행
상황" 다이얼로그의 "학습 대기열" 바로 아래에 단계별 로그 요청. ② 그 느린 구간의 원인
조사 + 가능하면 개선. ③ 학습 중지(Stop)가 응답하지 않고 그로 인해 메인 창도 닫히지
않는 버그.
기획 완료: [docs/specs/training-progress-and-stop-fix-2026-10-28.md](specs/training-progress-and-stop-fix-2026-10-28.md).

- **핵심 발견**: CUDA 컨텍스트 초기화는 리더가 지목한 `model.to(device)`가 아니라
  `pick_device()`(`device_info.py`)의 GPU 생존 프로브(`torch.zeros(..., device="cuda")`+
  `synchronize()`)에서 이미 발생함 — `_train()` 맨 앞, 아무 로그도 없는 지점. 중지 버그의
  실제 원인은 `_train()`이 중지 요청 후에도 validation 전체+checkpoint 저장을 항상 끝까지
  완료하는 것(BUG-026 보장을 위한 의도적 설계) — `main_window.py`/`training_tab.py`는
  수정 불필요, 원인이 `trainer.py` 단독.
- [ ] **작업 A(P1, 최우선)** — 중지 버그 수정: 이전 체크포인트가 이미 있으면
      (`history` non-empty) validation/저장을 생략하고 즉시 종료 + validation 루프
      자체에도 stop 체크 추가(epoch 1 케이스 대비, val_loss 분모 수정 필수 동반).
      `trainer.py` 단독 수정.
- [ ] **작업 B(P2)** — 학습 준비 6단계(`device`/`dataset_train`/`dataset_val`/
      `dataloader`/`model_to_device`/`optimizer`) 시작 시점에 신규 시그널
      `stage_changed` emit, 다이얼로그에 `q_box` 바로 아래 컴팩트 로그 뷰어 신설.
      텍스트는 i18n 키로(로거 브리지 직접 재사용은 기각 — 이미 en 전환 완료된 다이얼로그에
      한국어 전용 로그가 섞이는 회귀 방지). `trainer.py`/`training_progress_dialog.py`/
      `training_tab.py`/`i18n.py` 4개 파일.
- [ ] **작업 C(P3)** — 작업 B의 6단계 emit 지점에 `time.perf_counter()` 경과시간 로그를
      함께 추가(별도 라운드 아님, B 구현 시 같이 포함)해 실측 가능하게 만드는 것까지만.
      CUDA 프리워밍 등 알고리즘적 개선은 실측 데이터 없이 지금 결정하지 않음 — **리더
      보고: 작업 B 배포 후 실측 로그 확인 뒤 필요하면 스파이크 에이전트에게 프리워밍
      비용/이득 실측 요청.**
- 실행 순서: **A(단독, 최우선) → B+C(순차, `trainer.py` 공유 파일이라 A 완료·검증 후
  진행)**. 사용자 결정 필요 지점 없음(`docs/decisions-needed.md` 등록 없음).

## Continual training — 이어서 학습 (2026-11-28 기획 완료)

학습 탭에서 체크포인트 선택 + 모드 토글: **Resume**(모델·옵티마이저·스케쥴러·epoch 복원, N+1부터) /
**Fine-tune**(가중치만, 나머지 새로 시작). 스펙: [docs/specs/continual-training-2026-11-28.md](specs/continual-training-2026-11-28.md).
결정 대기 D1~D3(권고안 있음) → [decisions-needed.md](decisions-needed.md). 버전: MINOR(1.13.3 → 1.14.0 예상).
- [ ] Step A — `app/core/continual.py`(호환성 검사·strict 로드·val 분할 상속·이력 seed) + `tests/test_continual.py` (trainer.py 무수정, 즉시 착수 가능)
- [ ] 디자이너 경량 목업 — 선택 위젯 배치·경고 색 위계·큐 배지 (Step A 와 병렬)
- [ ] Step B — `trainer.py` 훅(TrainingConfig 3필드, 체크포인트 신규 optional 키, BUG-026 분기 `run_epochs_done` 수정) — **학습 속도 최적화 라운드 머지 후**(같은 파일 충돌 회피)
- [ ] Step C — `continual_selector.py` + `training_tab.py` 연결 + i18n ko/en + 문서(AI_MODEL/GUI/SECURITY)
- [ ] 검증 — 골든 패스(학습→Resume→Fine-tune→차단 경로→추론) 필수(주요 기능 추가 라운드)

## 추론 탭 (`app/tabs/inference_tab.py`)
- [x] 체크포인트 선택 → 학습 당시 모델 자동 인스턴스화
- [x] 학습 큐 활성 중 이미지·라벨·클래스·프로젝트 변경 및 앱 종료 경고 차단
- [x] 학습/검증 단계별 시간 계측, validation 메모리 경량화, streaming metric,
  실시간 차트·batch signal 상한 적용
- [x] 오버레이 뷰어
- [x] GitHub #23 — 전체 이미지 QThread 일괄 추론, 즉시 진행률, 추론 전 원본 표시
- [x] `F` 단축키로 원본/추론 오버레이 표시 전환
- [x] slider 연속 입력 debounce, opacity blob 재계산 제거, 결과 갱신 시 줌/패닝 유지
- [ ] 향후 과제 — 모델 선택 UI를 추론 탭에서 별도 탭으로 분리(이번 성능 수정 범위 제외)

## 프로젝트 관리 (`app/core/project.py`, `project_start_dialog.py`)
- [x] 프로젝트 단위 images/annotations/checkpoints/user_models 분리 (`projects/<name>/`)
- [x] 내보내기 (`export_dialog.py`)
- [ ] `saige_converter.py` — 용도 미문서화, 확인 필요 (기획/검증 후 이 항목 갱신)

## 성능/버그 개선 (2026-08-19 검증 결과 기반)

검증 에이전트가 `projects/nok/` 실데이터로 전체 앱을 벤치마크해 발견한 8개 항목(버그 1 + 성능 7).
상세 계획: [docs/specs/perf-improvement-plan-2026-08-19.md](specs/perf-improvement-plan-2026-08-19.md).
원본 벤치마크: [docs/agents/verification-log.md](agents/verification-log.md).

- [x] R1 — BUG-002: `annotation_store.rle_encode()` uint8 언더플로우로 brush_mask 전량 유실 (P0) — 구현+독립검증 통과, 커밋 `3ce4dc9`
- [x] R2 — #2: `main.py` 콜드 임포트 지연로딩 (기동 ~3.3초→~1.85초, P1) — 구현+독립검증 통과, 커밋 `eee9b9c`
- [x] R3 — #4 + #7: `annotation_canvas.py` 이미지 캐시(~10~15배) + bbox fallback 스캔 축소(~5배) (P2/P3) — 구현+독립검증 통과, 커밋 `194430b`. 부수 발견: BUG-003(P3, Open)
- [x] R4 — #3: 학습 데이터로더 캐시 + `num_workers` 자동 감지(상한 2) + persistent_workers (P1) — 구현+독립검증 통과, 커밋 `5ed34e9`
- [x] R5 — #5: `inference_engine._colorize_and_blend()` 다운스케일(992ms→194ms, 화면 미리보기만·저장은 원본 유지) (P2) — 구현+독립검증 통과, 커밋 `20bb3d0`
- [x] R6 — #6 + #8: `image_browser` 검색 디바운스+상태캐시 + `auto_labeler` 중복 read 제거(~30~46% 단축, 대규모 합성 프로젝트로 재검증 완료) (P2/P3) — 구현+독립검증 통과, 커밋 `e7066b0`. 부수 발견: BUG-004(P3, Open)

**R1~R6 전체 완료** (2026-08-19). 남은 Open 이슈는 [QA.md](../QA.md)의 BUG-003·BUG-004(둘 다 P3, 정상 사용 흐름에서는 발현되지 않는 경미한 항목) — 별도 라운드 불필요, 후속 작업 시 참고.

## UI/UX 재편 — 학습·추론·라벨링 탭 (2026-08-19 요청, 성능 개선 완료 후 착수)

- 범위: 레이아웃 + 시각 스타일 모두. 대상: `training_tab.py`, `inference_tab.py`,
  `labeling_tab.py`(+ `annotation_canvas.py`, `config_form.py`, `overlay_viewer.py`,
  `class_panel.py`, `inference_engine.py`, `trainer.py` 등 관련 위젯/core).
- 사용자가 짚은 구체적 불편: **"레이아웃별 움직일 수 없고 각종 정보들이 부족"**.
- **성능 개선(R3~R6)과 대상 파일이 겹쳐 순서를 성능 먼저로 결정** — R3~R6 전부 완료·검증
  통과한 뒤 착수한다 (파일 충돌 방지).
- [x] 블로커 해소 — R1~R6 전체 완료·검증 통과 (2026-08-19).
- [x] 기획 완료 — 탭별 상세 스펙 + 실행 순서(라운드 1~3):
      [docs/specs/ui-redesign-plan-2026-08-19.md](specs/ui-redesign-plan-2026-08-19.md).
      결정 대기 4건 등록됨 → [docs/decisions-needed.md](decisions-needed.md).
- [x] 2026-08-20 추가 요청 반영 — 추론 탭 이미지 목록에 검색/정렬 기능 부재 갭을 스펙에
      추가(라운드 2 항목 4). `ImageBrowser` 재사용은 기각(프로젝트 `images_dir` 하드코딩,
      편집 액션·라벨상태 아이콘이 추론 컨텍스트와 불일치, 공유 위젯 회귀 리스크) —
      추론 탭 전용 경량 컴포넌트 신규 구현으로 결정.
- [x] 결정 대기 4건 전부 사용자 확인 완료 (2026-08-20): 리사이즈 상한 **완전 무제한**,
      신뢰도 표시 **통계까지만**, `ClassPanel` 200px 상한 **같이 완화**, 추론 탭 폴더
      그룹핑 **트리형 채택**(현재 썸네일 그리드 포기 — 사용자가 트레이드오프 인지하고 선택).
      `docs/decisions-needed.md` 비움.
- [x] 라운드 1 — 제약값 조정 + 스타일 통일 (목업 불필요, 저리스크) — 구현+독립검증 통과,
      커밋 `6355096`(feat)+`b567336`(docs)
- [x] 라운드 2 목업 완료 (Artifact: https://claude.ai/code/artifact/5df2af11-0642-4e69-8ddc-f545333eebca)
      — 3탭 전체 대상으로 작성됨. **사용자 결정(2026-08-20): 라벨링 탭만 우선 구현**, 학습/
      추론 탭은 보류.
- [x] 라운드 2 — 라벨링 탭: 좌/우 서브스플리터 전환 + `ClassPanel` 200px 상한 제거 — 구현+
      독립검증 통과, 커밋 `f086636`(feat)+`9901681`(docs). [GitHub #1](https://github.com/sfeelBot/Segmentation-Tool/issues/1)
      폴더 정보 표시 요청 중 라벨링 탭 쪽은 **정정(2026-08-21)**: "기존부터 지원"은 오답
      이었음 — 라벨링 탭은 폴더 그룹핑 미지원(단일 평탄 목록), BUG-005 참고.
- [x] 2026-08-20 사용자 재확인 — 학습/추론 탭 라운드 2 재개 확정. 단, 아래 "디자인 톤
      홀리스틱 재검토"를 먼저 거쳐 아이콘 목업과 함께 일관성 있게 다듬은 뒤 구현.
- [ ] 라운드 2 — 학습 탭 큐 영역 서브스플리터 (재개 확정, 디자인 톤 재검토 반영 후 구현)
- [ ] 라운드 2 — 추론 탭 상단↔뷰어 서브스플리터 + 이미지 목록 검색/정렬/트리형 폴더 신규
      (재개 확정, 디자인 톤 재검토 반영 후 구현 — [GitHub #1](https://github.com/sfeelBot/Segmentation-Tool/issues/1)
      폴더 정보 표시 요청과 직결)
- [ ] 라운드 3 — 정보 추가 (디자인 목업 필요, 중~고리스크 — `annotation_canvas.py`,
      `inference_engine.py` 최소 침습 패치 포함, 아직 미착수)
- 다음 단계: 디자인 톤 홀리스틱 재검토(아래 절) → 학습/추론 탭 라운드 2 구현 → 검증.

## GitHub 이슈 VOC (2026-08-20 접수)

- [GitHub #1](https://github.com/sfeelBot/Segmentation-Tool/issues/1) "사용성 정리"
  - ① 라벨링/추론 이미지 탭 폴더 정보 표시 — 위 "UI/UX 재편" 절에서 커버. **정정
    (2026-08-21)**: 라벨링 탭은 폴더 그룹핑 미지원(단일 평탄 목록, BUG-005로 죽은 코드
    제거 완료 — 필요 시 별도 기능 요청), 추론 탭은 라운드 2에서 실제 재귀 스캔 기반
    트리형 폴더 그룹핑 구현 완료(`inference_image_list.py`).
  - ② RTX 4500 Ada GPU인데 CPU 전용 torch 설치됨 — 원인 파악 및 문서 수정 완료
    (`README.md`, `requirements.txt`, `docs/USER_MANUAL.md`). 코드 변경 아님.
- [GitHub #2](https://github.com/sfeelBot/Segmentation-Tool/issues/2) "프로젝트 내보내기 기능"
  — 기획 완료: [docs/specs/voc-github-issues-2026-08-20.md](specs/voc-github-issues-2026-08-20.md)
  - ① **2026-08-20 사용자 재확인으로 요청 정정** — "최근 프로젝트 목록 클릭" 문제가 아니라
    "전용 프로젝트 확장자를 만들어 OS 파일탐색기에서 더블클릭하면 앱이 그 프로젝트로 바로
    열리게 해달라"는 뜻이었음. Windows 파일 연결(레지스트리 등록)은 보통 설치 프로그램이
    처리하므로 아래 "exe 패키징 + Setup Guide" 항목에 하위 요구사항으로 편입 — 별도 라운드
    아님, exe 패키징 착수 시 함께 설계.
  - ② 프로젝트 전체 내보내기/가져오기 — **2026-08-20 사용자 확인 완료: A(export)+B(import)
    모두 이번에 진행.** 라운드 A: `project_export_dialog.py` 신설(zip, `images/`+`annotations/`+
    `classes.json`+`project.json` 항상 포함, `checkpoints/` 기본 미체크/`user_models/` 기본
    체크), `_FolderImportWorker` 패턴 따르는 백그라운드 압축 워커. 라운드 B: zip→프로젝트
    복원, 이름 충돌 시 자동 리네임(덮어쓰기 금지)으로 확정. A 구현·검증 통과 후 곧바로 B로
    이어서 진행(zip 포맷 의존관계). `docs/decisions-needed.md` 비움.
  - [x] 라운드 A(export) — 구현+독립검증 통과, 커밋 `911f85a`(feat)+`d42fe46`(docs).
        `app/core/project_export.py` + `app/widgets/project_export_dialog.py` 신설,
        zip 상대경로 구조 확인(라운드 B 전제조건 충족).
  - [x] 라운드 B(import) — 구현+독립검증 통과, 커밋 `4129f10`(feat)+`03f5e38`(docs).
        신규 `app/widgets/project_import_dialog.py`, zip slip 방어(8종 공격 벡터 차단),
        왕복 sha256 일치, 이름충돌 자동 리네임, 골든패스 UI 확인까지 완료.
  - **GitHub #2 "프로젝트 내보내기 기능" 요청2 전체 완료** (2026-08-20). 요청1은 exe
    패키징 항목으로 편입(위 참고).

## GitHub 이슈 VOC 라운드2 (2026-08-20 접수, #3~#7)

기획 완료: [docs/specs/voc-github-issues-round2-2026-08-20.md](specs/voc-github-issues-round2-2026-08-20.md).
[GitHub #3](https://github.com/sfeelBot/Segmentation-Tool/issues/3)(브러시 크기 조절 UX +
입력창 잘림) — **완료+Closed**, [#4](https://github.com/sfeelBot/Segmentation-Tool/issues/4)
(이미지명 복사 + 오토라벨 patch training 확인) — **완료+Closed**,
[#5](https://github.com/sfeelBot/Segmentation-Tool/issues/5)(모델 탭→학습 탭 "+" 모달 전환,
구조변경) — **사용자 결정으로 보류, Open 유지**(`decisions-needed.md` "보류된 항목"),
[#6](https://github.com/sfeelBot/Segmentation-Tool/issues/6)(annotation 깜빡임 + 어노테이션
개수비례 로딩 지연) — **완료+Closed**, [#7](https://github.com/sfeelBot/Segmentation-Tool/issues/7)
(OK 처리 시 기존 라벨 삭제 확인 팝업) — **완료+Closed**. 2026-08-21 리더가 각 이슈에 해결
내역 코멘트 남기고 GitHub에서 close 처리 완료(#5 제외).

- [x] **#6-B 어노테이션 개수 증가 시 로딩 지연 (최우선, 사용자 명시)** — `labeling_tab.py`
      `_refresh_ann_list()`(매 편집마다 어노테이션 목록 전체 재생성) +
      `annotation_canvas.py` `_rebuild_overlay()`(매 편집·이미지전환마다 오버레이 전체
      재렌더링) 2곳의 O(n) 전체 재구축 패턴이 원인으로 특정됨. **구현 완료**, 커밋
      `574fb33`(perf)+`5f13df4`(docs). `_refresh_ann_list()`는 clear+전체재생성→
      이전 리스트와 diff해 변경분만 갱신. `_OverlayWorker.run()`은 brush_mask를
      이미지 전체 크기로 resize하던 것을 `cv2.boundingRect` 기반 bbox-crop으로 변경
      (첫 시도 `np.where` 방식은 벤치마크에서 3배 역효과 확인 후 폐기, `cv2.boundingRect`로
      교체해 14배 개선). **벤치마크(전→후)**: `_refresh_ann_list` n=500 연속20회 편집
      200.1ms→22.8ms(8.6배), `_OverlayWorker.run()` n=500·5472×3648 이미지
      3396ms→~1600ms(2.1배). 정확성 검증: 원본해상도 렌더링은 기존과 bit-exact,
      다운스케일 분기는 경계 1px 이내 근사(수학적으로 불가피, 저장 데이터엔 무영향).
      **구현+독립검증 통과**(커밋 `41eaf13`) — 실제 `python main.py` 기동 성공(QtSvg
      DLL 이슈 이번엔 재현 안 됨) + `QTest` 실제 이벤트로 30개 assertion 전부 통과
      (폴리곤/브러시/지우개/영역지우개/선택/undo 골든패스, bbox-crop 오버레이 픽셀단위
      위치 정확성, 목록 diff갱신 순번/유령선택 없음, #6-A·BUG-011·BUG-012 회귀 없음,
      대규모(n=200) 체감 성능도 구현자 벤치마크와 스케일 일치). **부수 발견 BUG-014
      (P3, 정보성)**: `_push_undo()`가 매 브러시 스트로크마다 `_annotations` 전체를
      deepcopy — 대형 이미지+brush_mask 수백 개 상태면 메모리 부족 크래시 가능(이번
      라운드 회귀 아님, 별개 함수의 기존 구조). **GitHub 이슈 라운드2(#3~#7) 전체 완료**
      (#5만 사용자 결정으로 보류).
      **2026-08-20 추가 요청 — 실사용 규모 재검증 완료(커밋 `49cca16`, 코드 변경 없음)**:
      사용자가 "500개 이상, 이미지 만개 이상×이미지당 50개 이상" 규모로 재확인 요청.
      **축1(단일 이미지 어노테이션 500+)**: `_refresh_ann_list()` n=8000까지 선형 유지
      (1.33ms→25.29ms, 16배 규모에서도 비례). `_OverlayWorker.run()`도 메모리 압박이
      없으면 선형 유지(n=1000→338.8ms, n=2000→668.7ms) — 단 브러시 비중이 높고(2/3)
      n≈500~750을 넘으면 대형 이미지(5472×3648) 마스크 자체가 각 19MB라 Windows
      커밋/페이지파일 한계에 부딪힘(BUG-014와 같은 근본원인, `_push_undo()`와 무관하게도
      재현 — #6-B 두 함수의 회귀 아님).
      **축2(10,000장 프로젝트, 8,000장×어노테이션 50개)**: 이미지 전환 2.7~22.6ms로
      문제없음, BUG-014(전체 deepcopy)는 이 규모에서 미재현(해상도/마스크개수가 원인이지
      프로젝트 크기가 원인이 아님을 확인). **신규 발견(수정 안 함, 후속 후보로만 기록)**:
      10,000장 브라우저 초기 스캔 41.7초(콜드)→1.9초(웜, OS 디스크캐시 영향, 앱 버그
      아님), 10,000장 규모에서 검색/정렬 1회 호출당 0.3~0.8초(R6가 이미 문서화한
      `QTreeWidgetItem` 재구축 패턴이 10배 규모에서 정량 확인됨 — 사용자가 명시적으로
      불편을 제기한 적 없어 이번 라운드에서 손대지 않음, 필요시 후속 논의). "500MB 메모리
      사용" 의심도 조사해 실제로는 PyTorch/CUDA 임포트 비용(프로젝트 크기 무관)임을
      확인, 프로젝트 자체 기여분은 ~36MB로 반증.
- [x] #6-A annotation 깜빡임(flicker) — 구현 완료, 커밋 `6a823a5`(fix)+`11355e5`(docs).
      `_invalidate_overlay()`에서 즉시 null 처리하던 것 제거(새 오버레이 준비될 때까지
      이전 오버레이 유지) + `load_image()`에서 이미지 전환 시에만 명시적으로 null(다른
      이미지 크기/스케일이라 이전 오버레이를 유지하면 좌표계 불일치 위험 있어 그 경우만
      예외 처리). `#6-B`(성능, `_rebuild_overlay()`의 O(n) 구조 자체)는 범위 밖으로
      건드리지 않음 확인. **검증 대기** — 연속 브러시 스트로크/빠른 이미지 전환/채널
      토글 3개 시나리오 확인 필요.
- [x] #7 OK 처리 시 라벨 존재하면 확인 팝업 — 구현 완료. `_on_toggle_ok()`가 어노테이션
      있을 때 `_on_clear_all()`과 동일한 `QMessageBox.question()` 패턴 재사용, 예→
      `clear_all_annotations()` + 대기 중인 디바운스 저장 즉시 flush 후 OK 처리(경쟁조건
      방지), 아니오/취소→체크 원복.
- [x] #4 라벨링/추론 탭 이미지명 클립보드 복사 — 구현 완료. `settings_dialog.py`의
      `svg_icon("clipboard")`+클립보드 패턴 재사용, 라벨링 탭은 채널 스트립에 파일명
      라벨+복사버튼 신설, 추론 탭은 기존 `_lbl_filename` 옆에 복사버튼 추가. 오토라벨
      patch training 질문은 답변 완료(구현 불필요, 기존 갭으로 문서화만).
- [x] #3(a) 브러시 크기 입력창 잘림 버그 — 구현 완료, `setFixedWidth(60)`→
      `setMinimumWidth(76)`.
- [x] #3(b) 브러시 크기 더블클릭 조절 — 구현 완료. 브러시 계열 도구 활성 시 캔버스
      더블클릭→`QInputDialog.getInt()`(1~200), 신규 시그널 `brush_size_changed`로
      툴바 스핀박스↔캔버스 양방향 동기화.
      **#7/#4/#3 커밋**: `29248fa`(feat)+`12de145`(docs). `annotation_canvas.py`의
      #3(b) 변경분이 동시 작업 중이던 #6-A 커밋(`6a823a5`)에 함께 묶여 들어감 — 두 작업
      다 겹치는 라인 없이 정상 포함된 것 확인됨(구현 에이전트가 `git show`로 교차검증).
      **검증 완료(조건부 통과)** — #3(a)·#4·#6-A·#7 전부 실제 GUI 조작+클립보드/디스크
      JSON 대조까지 통과. #3(b)에서 **BUG-011(P1)** 발견: 더블클릭 다이얼로그를 열 때
      첫 클릭이 이미 stray `[Mask]` 어노테이션을 커밋해버려 매번 원치 않는 라벨이
      남음(OK/Cancel 무관) — **리더가 즉시 수정**(`mouseDoubleClickEvent()`에서 다이얼로그
      열기 전 `self.undo()` 호출, 커밋 `24e93c9`), **재검증 필요**. 부수 발견 **BUG-012
      (P2)** OK "예" 처리 직후 사이드바 아이콘은 정확하나 다른 이미지 갔다오면 stale해짐
      / **BUG-013(P3)** 신규 브러시 크기 다이얼로그 문자열이 i18n 밖 한국어 하드코딩 —
      둘 다 구현 완료, 커밋 `5d551c3`. BUG-012 근본원인 확정: `_on_toggle_ok()` flush의
      옛 비동기 `_do_save()`와 `toggle_ok()`의 동기 저장이 같은 파일에 순서 보장 없이
      경쟁 — `_do_save(sync=True)` 매개변수 추가로 flush를 동기화해 해결. BUG-013은
      `i18n.py`에 `tool.brush_size_dialog.title`/`.label` 키 추가.
      **전체 재검증 완료(2026-08-20, 커밋 `73aec13`)** — BUG-011/012/013 전부 `QTest`
      실제 Qt 이벤트로 재현 시도 후 통과(stray 어노테이션 0건, OK토글 6회 왕복 전부
      정확, en/ko 다이얼로그 문자열 정상), 일반 페인팅·undo·무라벨 OK토글 등 회귀도 없음.
      **#3·#4·#6-A·#7 전부 완료.**
- [x] #5 모델 탭→학습 탭 "+" 모달 전환 — **2026-08-20 사용자 결정: 보류(탭 구조 유지)**.
      `docs/decisions-needed.md` "보류된 항목"으로 이동. 이번 라운드 구현 대상 아님.
- 실행 순서·파일 겹침(홀리스틱 재검토 5단계는 검증 완료·조건부 통과로 갱신됨 — 아래
  "디자인 톤 홀리스틱 재검토" 절 참고. `inference_tab.py`에 Open인 BUG-009(검색 카운터
  표시버그, P3)와 #4 카피 버튼 착수 시 같은 파일이니 유의)은 스펙 문서 "실행 순서 제안" 절 참고.
  **결정 완료 항목(#3 전체·#4·#6-A·#6-B·#7) 전부 구현 착수 가능** — #5만 보류.
- [ ] **구현 착수** — 두 구현 에이전트 병렬 위임: (A) #7 OK확인팝업 + #4 이미지명 복사
      + #3(a)(b) 브러시 스핀박스 폭+더블클릭 조절(`labeling_tab.py`/`inference_tab.py`),
      (B) #6-A 깜빡임 수정(`annotation_canvas.py`의 `_invalidate_overlay()`만, 다른
      에이전트와 파일 겹침 없게 분리). #6-B(성능)는 두 라운드 검증 통과 후 별도 착수
      (같은 함수 영역이라 순서 충돌 방지).

## GitHub 이슈 VOC 라운드3 (2026-08-25 접수, #8~#9)

기획 완료: [docs/specs/voc-github-issues-round3-2026-08-25.md](specs/voc-github-issues-round3-2026-08-25.md).
사용자 지시대로 처리 순서 **#9(버그) 먼저 → #8(신규 기능)**.

- [ ] [GitHub #9](https://github.com/sfeelBot/Segmentation-Tool/issues/9) "줌인/줌아웃 초점
      안 맞음" — 원인 코드로 확정: `annotation_canvas.py`의 좌클릭 패닝 드래그
      (`_pan_active`) 도중 마우스 휠로 줌하면 `mousePressEvent()`가 캡처해둔
      `_pan_start_mouse`/`_pan_start_offset`이 갱신되지 않아, 휠 직후 `mouseMoveEvent()`가
      휠이 방금 계산한 커서-고정 pan을 옛 기준값으로 덮어씀. 정지 상태 휠 줌·Select
      도구 드래그·브러시 스트로크 도중 줌은 이 결함의 영향 없음(패닝 드래그만 해당). 앱
      전체에서 줌 진입점은 `wheelEvent()`(휠 스크롤) 하나뿐임도 확인. 구현 범위는
      `annotation_canvas.py` 단일 파일, 저리스크. 재현조건 재확인용 질문 3건은 스펙 문서에
      정리(결정 대기 등록은 아님 — 구현 진행 막을 필요 없다고 판단).
- [ ] [GitHub #8](https://github.com/sfeelBot/Segmentation-Tool/issues/8) "이미지탭
      다중선택+삭제" — **코드 조사 결과 이미 구현되어 있음**: `image_browser.py`의
      `_tree`가 이미 `ExtendedSelection`(Ctrl/Shift 다중선택)이고, `_on_delete()`가 이미
      다중 선택 전체를 순회해 이미지+대응 어노테이션 JSON을 함께 삭제 + 확인 다이얼로그
      (1개/2개 이상 요약)까지 갖춤. 과거 `unhashable QTreeWidgetItem` 크래시(2026-05-27
      로그)는 그 원인 코드 패턴(`_item_to_path[item]=...`)이 현재 구조에서 완전히
      사라져 재현 불가로 판단(현재는 Path가 dict 키, 아이템→Path는 UserRole 역조회).
      이번 라운드는 **검증 우선**(실제 GUI로 다중선택+삭제+어노테이션 정리 확인) — 문제
      발견 시에만 최소 보강. 저비용 선택 갭 1건(키보드 `Delete` 단축키 없음, 버튼만 가능)
      기록해둠. 결정 대기 없음.

## GitHub 이슈 VOC 라운드4 (2026-08-27 접수, #12·#15·#16·#17)

메인 세션 담당 4건 (`feature/zone-analysis-tab` 관련 2건은 별도 세션 처리, 이 절 범위
밖). 기획 완료: [docs/specs/voc-github-issues-round4-2026-08-27.md](specs/voc-github-issues-round4-2026-08-27.md).
처리 순서: **#16(결정불필요, 즉시 구현) → #15(결정대기 2건 확인 후) → #12(결정대기
1건 확인 후) → #17(결정불필요, 언제든 병렬 가능)**. 4건 전부 서로 다른 파일이라
병렬 구현 가능.

- [x] [GitHub #17](https://github.com/sfeelBot/Segmentation-Tool/issues/17) "이미지
      리스트 다중선택 → Ctrl+C 파일명 복사" — `image_browser.py`의 `_tree`는 이미
      다중선택 가능하나 키보드 단축키 핸들러 자체가 없음(신규 갭). `installEventFilter`
      로 최소 침습 구현 제안, 파일명은 확장자 포함(`_on_delete()` 기존 표시 관례와
      통일). 결정 대기 없음, 바로 구현 가능.
- [x] [GitHub #16](https://github.com/sfeelBot/Segmentation-Tool/issues/16) "내보내기
      실패(PermissionError, WinError 32)" — 사용자 첨부 로그는 `self._pairs` 참조하는
      **구버전 코드**(오늘 커밋 `7dabdb5`로 이미 `self._image_paths`로 리팩터링됨,
      MemoryError 건과 무관)지만, **PermissionError 자체는 현재 HEAD에도 남아있는
      별개 버그**로 확인. 로컬 재현은 실패(OS 파일 잠금 인위 재현 불가), 코드 감사로
      원인 후보 순위화: 1순위 외부 프로세스(백신/탐색기 미리보기/OneDrive 등 클라우드
      동기화, Windows 에러 메시지 자체가 이를 뒷받침), 2순위 내부
      `auto_labeler.py:70`의 비-`with` `Image.open()`(가능성 낮음 — Windows 기본 공유
      모드가 deny-none이라 자기 프로세스 핸들이 자기 자신의 `shutil.copy2`를 막을
      개연성 낮음). `dataset.py`의 학습 캐시는 PIL이 `.convert()` 시점에 exclusive fp를
      이미 닫는 구조라 원인에서 제외 확인. 제안: `export_dialog.py`의
      `shutil.copy2` 호출 3곳(json/yolo/coco)에 retry+backoff 헬퍼 적용(주 수정) +
      `auto_labeler.py` `with` 보강(보조, 위생). 결정 대기 없음, 바로 구현 가능.
- [x] [GitHub #15](https://github.com/sfeelBot/Segmentation-Tool/issues/15) "브러시
      채우기 시 기존 라벨 경계까지 고려" — `_fill_enclosed()`(`annotation_canvas.py`)의
      flood-fill 입력을 근처 기존 **같은 클래스** 어노테이션 마스크까지 OR로 합쳐
      "벽"으로 확장. 커밋되는 새 마스크는 이번 궤적 + flood-fill로 새로 드러난 빈
      공간만(기존 어노테이션 픽셀 흡수 방지), 병합은 기존
      `_consolidate_class_region()`이 자동 처리. 성능은 `_resolve_overlap_and_merge`
      bbox 스코프 패턴 재사용. **사용자 결정 완료(2026-08-27): 벽 범위=같은 클래스만,
      패딩 마진=브러시 반경의 1배.** 결정 대기 없음 — 구현 가능, 설계는
      [voc-github-issues-round4-2026-08-27.md](specs/voc-github-issues-round4-2026-08-27.md)
      "GitHub #15" 절 참고.
- [x] [GitHub #12](https://github.com/sfeelBot/Segmentation-Tool/issues/12) "브러시는
      그리는 도구일 뿐, annotation에서 분류할 필요 없다" — 원인은 어노테이션 목록의
      `[Poly]`/`[Mask]` 타입 태그 노출(`labeling_tab.py` `_refresh_ann_list()`) +
      같은 클래스라도 polygon/brush_mask는 병합 안 됨(`_resolve_overlap_and_merge`가
      brush_mask끼리만 병합). **사용자 결정 완료(2026-08-27): 옵션B(타입 무관 자동
      병합, 고비용)로 확정** — 폴리곤→마스크 변환에 따른 좌표 정밀도 손실, 폴리곤
      편집 워크플로우 충돌 가능성, #15(벽 확장)와의 상호작용을 포함한 **상세 설계
      완료**. 구현 전 최신 코드 대조 검토에서 4-connectivity 접촉 판정과 로컬 bbox
      rasterize가 필수임을 재확인함.

## 라벨링 이미지 다중선택 일괄 양품화 (2026-08-27)

- [x] 이미지 브라우저에서 2장 이상 선택 후 양품화 실행 시 선택 이미지 전체를
      `OK=true`로 처리. 라벨이 있는 이미지는 통합 확인 후 라벨 삭제, 기존 OK는 유지.
- [x] 현재 캔버스 미저장 라벨 동기화, 부분 실패, 필터/정렬 선택 보존, 원자 JSON 저장,
      ko/en 문구 및 자동·독립 검증 완료.

## 아이콘/이모지 → 미니멀 디자인 + i18n(en) 완비 (2026-08-20 요청)

사용자 요청: "아이콘 가시성이 떨어진다 — 남길 아이콘은 깔끔·미니멀하게, 불필요한 건 글자로
바꿔라. 다국어(영어)도 전부 업데이트되게 해달라." 대상: 전체 앱(라벨링 탭 툴바, 이미지
브라우저 상태기호, 프로젝트 다이얼로그, 각종 팝업 등 이모지 문자로 표현된 UI 전반).
**학습/추론 탭 UI 재편(라운드 2)과는 별개 트랙** — 저건 레이아웃, 이건 아이콘/텍스트/i18n.
파일 겹침(`project_start_dialog.py` 등) 있을 수 있어 진행 중인 GitHub #2 라운드 B(가져오기)
완료 후 그 파일은 순서를 조정할 것.
- [x] 1단계 — Explore 조사 완료. 핵심 발견:
      - i18n(`app/core/i18n.py`): ko/en 193키 1:1 완전 대응, 누락 없음. **이모지가 번역
        값 안에 박혀있어** 교체 시 문자열 하나만 고치면 두 언어 동시 반영됨(좋은 소식).
      - **단, 3개 파일이 i18n 체계 밖에서 한국어+이모지를 직접 하드코딩**: `image_browser.py`,
        `training_progress_dialog.py`, `main_window.py` — 이 파일들은 en 버전 자체가 없어
        `t()` 전환 + en 키 추가가 별도로 필요.
      - **"꼭 필요"로 분류된 기능적 아이콘 4그룹**(미니멀 재설계 대상): 라벨링 탭 툴바 7종
        도구(`labeling_tab.py`, 텍스트 없이 이모지 단독+16px), `image_browser.py` 상태기호
        3종(●✓○, 색상 대비 약함), `training_progress_dialog.py` STATUS_ICON 5종,
        `log_panel.py` 로그 레벨 아이콘 3종.
      - 나머지(다이얼로그 제목, 그룹박스 제목, 버튼 접두 이모지, 프리셋 카드 이모지 등,
        `project_start_dialog.py`/`auto_label_dialog.py`/`settings_dialog.py`/
        `model_presets/__init__.py` 등 다수)는 **장식 판정 — 텍스트만 남기고 이모지 제거**.
      - 예외: `settings_dialog.py` 언어 콤보의 국기 이모지(🇰🇷🇺🇸)는 언어 식별에 실질적
        도움 — 유지 후보.
      상세: [docs/agents/design-log.md](agents/design-log.md) 예정 참고(디자인 단계에서 인용).
- [x] 2단계 — 디자인 에이전트가 목업 제안(Artifact) → **2026-08-20 사용자 승인 완료**
      (SVG+QIcon 방식, 3라운드 실행안 채택). 상세: [design-log.md](agents/design-log.md).
- [ ] 3단계 — 구현: 4그룹 아이콘 재설계(완료, 아래 "디자인 톤 홀리스틱 재검토" 1단계 참고)
      + 장식 이모지 제거 + i18n 밖 3개 파일 en 전환 (아래 "디자인 톤 홀리스틱 재검토" 실행
      순서로 이관해 진행 중. `project_start_dialog.py`는 GitHub #2 라운드B와 겹치니 그쪽
      완료 후 순서 조정 — GitHub #2는 이미 완료됐으므로 다음 라운드에 포함 가능)

## 디자인 톤 홀리스틱 재검토 (2026-08-20 요청)

사용자 요청: 아이콘 목업 승인 + 학습/추론 탭 재개와 별개로, **전체 4탭(모델/라벨링/학습/
추론)의 색상·타이포·여백·아이콘 스타일 일관성**을 디자인 에이전트가 한 번에 다시 검토·
개선. 라벨링 탭은 이미 라운드 2 구현이 끝나 있으므로 그 결과와도 어긋나지 않는지 함께 점검.
- [x] 디자인 에이전트 홀리스틱 검토 완료 — `main.py` 전역 스타일시트 + 라벨링 탭 실구현
      코드를 기준선으로 학습/추론/모델 탭 및 보조 위젯 전수 대조.
      **통합 Artifact**(기존 아이콘 목업 `f76ffe60`, 레이아웃 라운드2 `5df2af11` 대체):
      https://claude.ai/code/artifact/7876ed3e-e6ef-4d8b-92cb-cd2fecf2d98a
      상세: [design-log.md](agents/design-log.md) 2026-08-20 홀리스틱 재검토 항목.
- **발견 8건**(높음 2 / 중간 4 / 낮음 2) — 상세 Artifact 2절:
  1. (높음) `model_tab.py` 코드 에디터·로그 패널이 GitHub 다크 테마 계열 독자 팔레트 사용 —
     앱 표준 팔레트와 가장 크게 어긋남
  2. (높음) `loss_chart.py`(matplotlib)가 독자 팔레트 정의 — 주변 톤과 이질적
  3. (중간) 라벨링 탭 툴바에 승인된 SVG 아이콘 7종과 미교체 색이모지 6종이 한 줄에 공존 —
     재설계 이전보다 더 눈에 띄는 불일치 위험
  4. (중간) `main_window.py`/`log_panel.py`/`settings_dialog.py` 텍스트 없는 아이콘 전용
     버튼 5개 — 기존 "장식 이모지 제거(텍스트만 남기기)" 방식 적용 시 버튼이 텅 빔(분류 오류)
  5. (중간) `model_tab.py` 텍스트+이모지 버튼 4개가 1단계 조사의 "장식 이모지 제거" 목록에서
     누락
  6~8. (낮음) `image_browser.py` 상태기호 미구현 재확인 / 보조 텍스트 색상 혼용
     (`#888`·`#ccc` vs `#9ca3af`) / CUDA 배너 팔레트 밖 신규값
- 산출물에 아이콘 확장안(승인 7종+신규 12종, 동일 시각 언어), 학습/추론 탭 Before/After
  목업, 확장 팔레트 참조표, 7단계 실행 순서 포함.
- **2026-08-20 사용자 승인 완료** — 통합안대로 구현 착수 확정. 새 색상 팔레트 도입 없음
  (기존 값 재사용). 7단계 실행 순서(라운드 단위로 구현+검증):
  1. [x] 기능 아이콘 SVG화 확장판(승인 7종 + 신규 12종) — 구현+독립검증 통과, 커밋
        `2ad0165`(feat)+`2f05313`(docs)+`ed99ca5`(검증로그). `app/resources/icons/*.svg`
        22개 + 로더(`app/widgets/icons.py`) 신설. 검증 에이전트가 `python main.py` 실제
        구동으로 19개 지점 전부 육안 확인(브러시 활성 하이라이트, eye 토글 실동작, 클립보드
        복사 실동작, 학습 탭/진행다이얼로그 STATUS_ICON_NAME 리네임 양쪽 정상 등). 버그 없음.
  2. [x] 장식 이모지 제거 — 구현 완료(2세션 이어서 진행: 1차 에이전트 API세션한도로 중단
        → 리더가 안전성 확인(py_compile, diff 일관성) 후 2차 에이전트가 이어받아 마무리),
        커밋 `b33491d`(feat)+`b9a18d6`(docs). `i18n.py` ko/en 약 96곳 + `training_tab.py`
        `⏸️` 3곳 + `image_browser.py` 폴더 트리 아이콘(기능적 표시라 삭제 대신
        `svg_icon("folder", ...)`로 전환) 등 19개+ 파일. 이모지 전용 라벨(`menu.settings`/
        `menu.export`)은 텍스트가 없어 아이콘 버튼으로 전환(`gear.svg`/`export.svg` 신규),
        `main_window.py`의 기존 `svg_icon()` 패턴 재사용. 예외(설정 언어 국기, 로그레벨
        모노톤 기호, model_tab `✓`/`✗`, config_form `⚠`)는 그대로 보존 확인.
        **구현+독립검증 통과** — 검증 에이전트가 `python main.py` 실제 구동으로 4대 탭
        이름, 설정/내보내기 아이콘 버튼 클릭 동작, 이미지브라우저 폴더 아이콘 렌더링,
        학습 탭 상태 라벨까지 확인. 커밋 `de9722a`(검증로그)까지 반영.
        **부수 발견 — BUG-005(P2, `QA.md`)**: `image_browser.py` 폴더 그룹핑 기능이
        `reload()`/`_on_add*()` 설계상 실제로는 어떤 사용자 동작으로도 트리거되지
        않는 죽은 코드임을 확인(이번 라운드가 만든 회귀 아님, 수개월 전부터 존재).
        GitHub #1 VOC "라벨링 탭은 기존부터 폴더 트리 있음" 응답도 정정 필요 —
        `docs/decisions-needed.md`에 처리 방향(지금 고칠지/보류할지) 등록함.
  3. [x] `model_tab.py` 에디터/로그 팔레트를 앱 표준으로 정규화 (발견 1) — 구현+독립검증
        통과, 커밋 `a8ac52d`(refactor)+`f0fc2ef`(docs)+`386b69b`(검증로그). 신택스
        하이라이터 구조는 유지, 색상값만 표준 팔레트로 매핑. 검증 에이전트가 실제
        `ModelTab` 구동으로 검증(Validate)/로드(Load) 골든패스 확인 + WCAG 대비 전수
        계산으로 가독성 저하 없음(오히려 개선/동등) 확인.
        **부수 발견 BUG-006(P2)**: `model_validator`는 허용 목록 밖 import를 경고만
        띄우고 통과시키지만 `model_loader`의 exec 샌드박스는 같은 모듈에 ImportError로
        무조건 실패 — "검증 통과+로드 버튼 활성화"인데 실제 로드는 항상 실패하는 기존
        정책 불일치. 이번 라운드 회귀 아님(수개월 전부터 존재), `QA.md` 등록 완료.
  4. [x] `loss_chart.py` matplotlib 배색을 앱 톤에 맞게 조정 (발견 2) — 구현+독립검증
        통과, 커밋 `e76361a`(refactor)+`eda6455`(docs)+`9c7916c`(검증로그). 검증 에이전트가
        실제 `LossChart` 위젯에 더미 손실데이터로 렌더링해 배경/선색/범례 대비 확인.
        부수 발견 **BUG-007(P3)** — 그리드·epoch경계선이 동일 색으로 통일돼 구분이 안
        되던 것을 리더가 직접 1줄 수정(`_EPOCH`→`#4b5563`)해 즉시 해결, `QA.md` Closed로
        기록.
  5. [ ] 학습 탭 큐 서브스플리터 + 추론 탭 서브스플리터·이미지 트리 — **양쪽 구현 완료**.
        학습 탭: 커밋 `a32a8b5`(feat)+`b51318f`(docs), `_queue_splitter` 세로 QSplitter
        전환 + `_queue_list` 높이 상한 제거 같은 커밋에서 함께 처리.
        추론 탭: 커밋 `b09fb83`(feat)+`2955da7`(docs) — 상단↔뷰어 세로 서브스플리터 +
        체크포인트테이블 120px 상한 제거(같은 커밋), 신규 `app/widgets/inference_image_list.py`
        (`InferenceImageList`: 검색+정렬+`QTreeWidget` 폴더트리, `rglob("*")`로 실제
        재귀 스캔 — BUG-005 재발 방지 확인됨, 2단계 중첩 폴더로 스크립트 테스트 통과).
        **검증 완료** — 검증 에이전트가 `python main.py` 실제 드래그/타이핑 자동화로
        골든패스(학습 큐→실제 학습 실행→체크포인트 생성, 추론 폴더선택→재귀폴더트리→
        검색/정렬→추론 실행→오버레이) 전부 확인, 크래시·데이터 손실 없음.
        발견 3건: **BUG-008(P2)** 스플리터 핸들 끝까지 드래그 시 0px 붕괴 — 리더가
        `setChildrenCollapsible(False)`를 5개 스플리터 전부에 추가해 즉시 수정(커밋
        `7a98760`) → **재검증 통과**(7개 스플리터 전부 양방향 극단 드래그로 최소크기에서
        정확히 멈춤 확인, 일반 리사이즈도 문제없음), `QA.md` Closed. **BUG-009(P2)** 추론 탭 검색
        필터 해제 시 이전/다음 카운터가 갱신 안 되는 표시 버그(데이터 손상 없음) — Open,
        후속 라운드. **BUG-010(P3)** 폴더 트리 펼침 화살표 인디케이터 미표시(더블클릭은
        정상 동작, `image_browser.py` 기존 스타일 상속분) — Open, 저우선.
  6. [x] i18n 밖 3파일(`image_browser.py`/`training_progress_dialog.py`/`main_window.py`)
        en 전환 — **구현+독립검증 통과**, 커밋 `96b829c`(feat). `i18n.py`에 27개 신규
        ko/en 키쌍(`project.status_bar` + `browser.*` 22개 + `train_progress.*` 10개)
        추가, 3파일 전부 `t()` 호출로 이관. 검증 에이전트가 실제 `python main.py`로
        en/ko 양쪽 전환해 검색창·정렬콤보·범례·파일추가다이얼로그·삭제확인·상태바·학습
        진행다이얼로그 전부 정상 렌더링(KeyError·잔존 한국어 없음) 확인.
  7. [x] 팔레트 토큰 정규화(발견 7·8, 저우선) — **구현+독립검증 통과**, 커밋 `8f78f8a`
        (refactor). 발견 6(image_browser 상태기호 색상)은 라운드1에서 이미 해결 확인.
        발견 7: `#888`→`#9ca3af`, `#ccc`→`#e5e7eb` 정상 확인.
        **부수 발견 BUG-015(P2, 검증 중 발견)**: 발견 8(CUDA 배너 좌측 색상보더)이
        선택자 없는 스타일시트가 자식 QLabel까지 전파돼 보더가 두 개 막대로 이중
        렌더링되는 문제 — 리더가 `banner.setObjectName("cudaBanner")`+ID선택자로
        범위를 좁혀 즉시 수정(커밋 `142d251`) → **재검증 완료**(`QWidget.grab()` 픽셀
        스캔으로 단일 3px 보더만 렌더링됨 확인, 성공/실패 두 상태 모두), `QA.md` Closed.
- 각 라운드는 이전 성능개선 R1~R6과 동일하게 구현→독립검증 통과 후 다음 라운드로 진행.
  **7단계 실행안 ①~⑦ 전체 구현+독립검증 통과로 완전히 마무리됨.**

## exe 패키징 + Setup Guide (2026-08-20 요청) — **착수해 대부분 완료, v1.9.0~v1.10.5**

2026-08-20 당시 "추후 착수"로 기록해뒀던 항목이 이후 세션들에서 실제로 착수·구현돼
`docs/CHANGELOG.md` v1.9.0~v1.10.5(2026-08-27~08-28)에 걸쳐 대부분 완료됨. 이 절이
그동안 갱신되지 않아 실제 상태와 어긋나 있던 것을 2026-08-29 캐치업 세션에서 바로잡음.

- [x] **Inno Setup 기반 installer + PyInstaller 계열 EXE 패키징** — `build.spec`/
      `installer/setup.iss` 존재, `release.ini`를 버전·제품정보 단일 기준으로 사용
      (v1.9.0, 커밋 `11a5a84`). 단일 Python 전체 의존성 사전검사, PyQt5/PySide 및
      개발 패키지 제외, Torch 선행 로드 순서 정리(BUG-024) 등 초기 우려했던
      "torch/CUDA 런타임 DLL 번들링" 난제를 실제로 겪고 해결함 — v1.10.1 완료
      (1.815GB 설치본 무인 설치·20초 기동 통과). **정정(2026-08-29)**: 과거 이 항목이
      "CUDA/CPU 빌드 분기"라고 적었던 것은 오기 — `build.bat`은 항상 cu128(CUDA) torch
      단일 빌드만 만들고, 그 wheel이 GPU 없는 머신에서도 CPU로 자동 폴백하는 PyTorch
      표준 동작 덕분에 **installer가 원래부터 하나뿐**이었음(확인:
      [docs/specs/exe-packaging-remaining-2026-08-29.md](specs/exe-packaging-remaining-2026-08-29.md)
      "Setup Guide" 절).
- [x] **설치본 실행 시 시작 splash** — QApplication+준비화면을 먼저 표시하고 로딩
      단계 안내(v1.10.0).
- [x] **Python 3.12 빌드 환경 자동화** — 일반 셸에서 `build.bat`이 잘못된 Python(예:
      WindowsApps 스텁)을 선택하던 문제(GitHub #27, BUG-025) 수정, 최초 빌드 환경·
      의존성 자동 준비, 잘못된 빌드 venv 자동 재생성, 오프라인 installer 빌드 안정화까지
      v1.10.2~v1.10.5에 걸쳐 완료.
- [x] **main/zone 빌드 버전 관리 분리** — main은 `release.ini`의 `vX.Y.Z`, zone
      에디션은 별도 제품 ID+`zone-vX.Y.Z`를 각자 단일 편집 지점으로 사용(커밋
      `11a5a84`/zone `0a56d01`/`019c2f5`).
- [ ] **[GitHub #2](https://github.com/sfeelBot/Segmentation-Tool/issues/2) 요청1 —
      전용 프로젝트 확장자(`.segproj`) 더블클릭 연결 — 설계 완료, 결정 대기 없이 구현
      가능.** 프로젝트 폴더 내부에 얇은 마커 파일(`{project_name}.segproj`, `Project.
      ensure_dirs()`가 신규·기존 프로젝트 모두에 자동 생성)을 두고, `main.py`가
      `sys.argv[1]`로 그 파일 경로를 받으면 부모 디렉터리를 프로젝트로 채택해
      `ProjectStartDialog`를 건너뛰고 바로 `MainWindow`를 여는 방식. installer는
      `[Registry]` 섹션에 `HKA`(관리자 권한 유무에 따라 HKLM/HKCU 자동 매핑 — 현재
      `PrivilegesRequired=lowest`라 필수) 루트로 확장자 연결 등록. 상세 설계·구현
      대상 파일 3개(`main.py`/`app/core/project.py`/`installer/setup.iss`)·검증
      골든패스 7단계:
      [docs/specs/exe-packaging-remaining-2026-08-29.md](specs/exe-packaging-remaining-2026-08-29.md)
      "1. GitHub #2 요청1" 절. (과거 스펙
      [voc-github-issues-2026-08-20.md](specs/voc-github-issues-2026-08-20.md) "요청 1"
      절은 최초 방향 판단 근거로 유지, 이번 문서가 그 설계를 구체화함.)
- [ ] **Setup Guide 문서 — 설계 완료, 결정 대기 없이 바로 작성 가능.** 새 문서
      신설이 아니라 `docs/USER_MANUAL.md`의 기존 "🚀 시작하기" 절을 "A. 설치
      프로그램(exe) 사용자용" / "B. 개발자용(소스 실행 pip)" 두 갈래로 확장(신규
      ~40~60줄). exe 배포판은 GitHub Releases에서 단일 installer(`SegmentationModelUI-
      Setup-X.Y.Z.exe`)를 받아 관리자 권한 없이 설치하는 것뿐 — CPU/CUDA 선택 안내는
      불필요(위 정정 참고). 데이터가 설치 폴더 하위(`{app}\projects`, `{app}\data`)에
      저장되므로 제거 전 백업 권장 문구 필요(BUG-016 연계). 상세:
      [docs/specs/exe-packaging-remaining-2026-08-29.md](specs/exe-packaging-remaining-2026-08-29.md)
      "2. Setup Guide 문서" 절. 단, `.segproj` 안내 문장 1개는 위 요청1 구현·검증
      완료 후에 추가할 것(아직 없는 기능을 먼저 문서화하지 않기).
- 두 항목은 서로 다른 파일(코드 vs 문서)이라 **병렬 구현 가능**.
- 알려진 잔여 이슈: **BUG-016**(P3, Open) — Inno Setup 무인 제거 후 설치 폴더와
  `data\logs\` 하위 런타임 로그가 완전히 삭제되지 않음.

## GitHub #22(신규) + #16 후속 코드리뷰 발견 (2026-08-29 접수)

기획 완료: [docs/specs/github-issue-22-and-16-followup-2026-08-29.md](specs/github-issue-22-and-16-followup-2026-08-29.md).
서로 무관, 파일 겹침 없음 — 병렬 진행 가능.

- [x] [GitHub #22](https://github.com/sfeelBot/Segmentation-Tool/issues/22) "installer로
      설치 시 기존 버전 있는지 체크 필요" — **2026-09-23 재확인(사용자 결정: 옵션2 —
      자동 제거 후 재설치)**: `installer/setup.iss`를 직접 읽어본 결과 `[Code]`
      (`InitializeSetup()`+`GetUninstallRegKey()`)/`[UninstallDelete]`가 **main과
      완전히 동일한 코드로 zone에도 이미 구현되어 있음**(옵션2 흐름 그대로, BUG-016
      통합 포함, `HKA`/`PrivilegesRequired=lowest` 대응 포함). main은 `v1.10.5`로
      이미 출시 + 독립검증 완료(`QA.md`(main) BUG-029/030/031/016). 상세: [docs/specs/github-22-installer-version-check-2026-09-23.md](specs/github-22-installer-version-check-2026-09-23.md).
      **2026-09-23 zone 자체 검증 완료(verifier)**: zone `build.bat`으로 실제
      `SegmentationModelUIZone-Setup-1.4.0.exe` 빌드 + 구버전(1.3.1) 업그레이드/무인
      재설치(BUG-031 재발 없음)/무인 제거(BUG-016 로그 삭제+사용자 데이터 보존)/최초
      설치 회귀 없음/`PrivilegesRequired=lowest` 비관리자 동작/레지스트리 키 문자열
      일치(BUG-030 재발 없음) 전부 실측 확인 — 대화상자 실클릭 캡처만 자동화 셸의
      데스크톱 접근 제약으로 간접 증빙(`reg query` 실측으로 대체). 상세는
      `QA.md`(zone) BUG-034(Closed) 참고.
- [x] GitHub #16 후속 — retry 헬퍼 확장 (오늘 코드리뷰 발견, 별도 이슈 번호 없음) —
      기존 `export_dialog.py` 전용 `_copy_with_retry()`(GitHub #16, 커밋 `6ecee43`)를
      공용 최소 모듈 `app/core/file_io.py`(신설, `retry_on_permission_error`+
      `atomic_write` 2개 제네릭 헬퍼)로 승격해 나머지 4개 무보호 쓰기 경로에 적용:
      `import_dialog.py:79`, `image_browser.py:83,348`(재시도 없음), `annotation_store.save()`
      (가장 빈번한 쓰기 경로, 재시도+원자적 쓰기 둘 다 없었음), `trainer.py:382,389`
      (체크포인트 저장). `image_browser.py:83`의 bare-ish except가 실패 원인을 조용히
      스킵하던 것은 재시도와 별개의 관찰성 버그로 분리해 로그 추가만(동작 변경 없음).
      **2026-09-23 재확인(planner)**: `app/core/file_io.py` 존재 확인 +
      `retry_on_permission_error`/`atomic_write`가 위 5개 파일(`annotation_store.py`/
      `image_browser.py`/`import_dialog.py`/`export_dialog.py`/`trainer.py`) 전부에서
      실제로 쓰이고 있음을 grep으로 확인 — 이미 완료 상태였음이 맞음, 체크박스만 정정.

## 프로젝트 이름 자동 동기화 + 이미지 리스트 순번 표시 (2026-08-31 요청)

기획 완료: [docs/specs/project-name-and-image-numbering-2026-08-31.md](specs/project-name-and-image-numbering-2026-08-31.md).
결정 대기 없음 — 두 요청 모두 바로 구현 가능. 서로 다른 파일이라 병렬 구현 가능.

- [ ] **요청1 — 프로젝트 이름을 폴더명과 항상 일치** — `Project.name`(`app/core/project.py`)이
      `project.json`의 `name` 메타데이터를 우선하던 것을 항상 `self.path.name` 반환으로
      변경(외부에서 폴더 리네임/이동해도 앱 표시가 즉시 따라감). `project.json`의 `name`
      필드 자체는 zip import 시 `_infer_base_name()`(`project_export.py`)이 폴더명 추론에
      계속 쓰므로 유지. 회귀 위험 지점으로 확인된 `project_start_dialog.py`의
      `_populate_recent()`(최근 프로젝트 목록이 `Project`를 안 거치고 독자적으로
      `project.json`을 재파싱해 메타데이터 이름을 우선하던 로직)도 함께 수정해 폴더명
      우선으로 통일 — 이거 빠뜨리면 타이틀바와 최근 목록이 서로 다른 이름을 보여주는
      새 불일치가 생김. 구현 대상 2개 파일, 결정 대기 없음.
- [ ] **요청2 — 라벨링/추론 탭 이미지 리스트 순번 표시** — `ImageBrowser`(`image_browser.py`,
      단일 평탄 목록)와 `InferenceImageList`(`inference_image_list.py`, 검색+정렬+폴더
      트리)에 기존 파일명 텍스트 앞에 `"1. "` 접두어 방식으로 순번 추가(신규 컬럼 아님).
      기준은 "현재 표시 순서(검색/정렬 반영) 1부터"로 확정 — 정렬/필터 바뀔 때마다
      트리를 통째로 재구성하는 기존 `_apply_display()` 구조에 자연스럽게 맞음. 폴더
      그룹핑 모드(`InferenceImageList`만 해당)의 번호는 **전체 통번호**로 확정(폴더별
      리셋 아님). `ImageBrowser`는 `path→번호` 매핑을 저장해 `refresh_item()`류 부분
      갱신 경로에서도 번호 유지, `InferenceImageList`는 트리 완성 후
      `QTreeWidgetItemIterator`로 화면에 보이는 순서 그대로 번호를 매겨 폴더헤더 유무와
      무관하게 항상 정확. 둘 다 O(n) 1회 추가 순회뿐이라 R6 검색 디바운스/상태캐시
      최적화와 충돌 없음. 구현 대상 2개 파일, 결정 대기 없음. **zone 에디션
      (`feature/zone-analysis-tab`)에도 두 파일이 동일 구조로 존재 — 이번 라운드는 main만,
      완료 후 별도 이식 라운드 필요(리더가 후속 판단)**.

## 공유 위젯 추출 — 브러시 툴바 / 뷰어 pan·zoom / 이미지 리스트 (2026-10-27 요청)

사용자 요청(3라운드 확인 완료): 라벨링 탭의 툴바·이미지 뷰어·이미지 리스트를 재사용
가능한 위젯으로 뽑아 추론 탭 + 차후 존분석/R분석 탭(에디션 브랜치
`feature/zone-analysis-tab`, 워크트리 `D:/segmentation model-zone-analysis-tab`)에도
적용. 기획 완료: [docs/specs/shared-widgets-toolbar-viewer-imagelist-2026-10-27.md](specs/shared-widgets-toolbar-viewer-imagelist-2026-10-27.md).
결정 대기 없음(설계 재량 사항은 플래너가 전부 판단해 스펙에 근거와 함께 명시) — 구현
바로 착수 가능.

- [ ] **1단계(이번 라운드, main 브랜치만)**:
  - 신규 `app/widgets/view_transform.py` — `AnnotationCanvas`/`OverlayViewer` 중복된
    pan/zoom 순수 좌표계산 추출(두 클래스 구조·상태필드는 그대로 유지, 전체 재작성
    아님). `wheelEvent`/`_c2i`/`_fit_view`/`mouseMoveEvent` 4곳만 교체, GitHub #9
    수정 블록은 보존.
  - 신규 `app/widgets/brush_toolbar.py`(`BrushToolbar`) — 브러시그리기/지우개/
    영역삭제(flood-eraser·blob-delete 통합 개념, 툴바 계약 수준)/pan/undo/브러시크기
    6종 공유. 1차 도형 도구(폴리곤/원/ROI)·select·bucket-fill·OK·clear·auto·eye·
    fullscreen은 공유 안 함(각 탭 로컬 유지, 추론 탭은 편집 도구 자체가 없어 이
    위젯을 쓰지 않음). `labeling_tab.py` 툴바를 이걸로 교체.
  - `app/widgets/inference_image_list.py`(`InferenceImageList`) 확장 —
    `show_status_icons`/`editable` 2개 생성자 플래그 추가해 `ImageBrowser`(라벨
    상태 아이콘·파일/폴더 추가·다중선택 삭제·Ctrl+C 복사 등) 기능 완전 흡수.
    `app/widgets/image_browser.py` 제거, `labeling_tab.py`가 `InferenceImageList`
    사용으로 전환. `inference_tab.py`는 기본값 호환으로 **무변경**.
  - 리스크: `annotation_canvas.py`/`overlay_viewer.py`는 핵심 편집 로직 파일이라
    diff를 pan/zoom 4개 메서드로 엄격히 제한. `labeling_tab.py`가 가장 많이 바뀌는
    파일이라 툴바/이미지리스트 작업은 병렬보다 순차 진행 권장(스펙 5절).
- [ ] **2단계(다음 단계, 범위 밖 — 이번 라운드 구현 안 함)**: main 1단계 커밋 후
  sync 브랜치+PR로 `feature/zone-analysis-tab`에 반영 → `zone_analysis_tab.py`/
  `r_analysis_tab.py`가 `BrushToolbar` 사용하도록 교체(원/ROI만 로컬 유지), 존분석의
  `set_blob_delete_mode()`를 공유 `tool_changed==TOOL_ERASER_FLOOD` 시그널에 연결해
  flood-eraser/blob-delete 통합을 실질적으로 완성. `ZoneCanvas`/`RRoiCanvas`는
  `OverlayViewer` 상속이라 1단계 `view_transform.py` 추출 이득을 코드 변경 없이 자동
  수혜. 이미지 리스트는 두 탭 다 변경 없음(존분석은 이미 `InferenceImageList`
  사용 중, R분석은 셀 패널 기반이라 계속 제외).
## 존(Zone) 분석 탭 — 배터리 캡 녹 검사 독립 도구 (2026-08-25 요청)

브랜치 `feature/zone-analysis-tab`. 기존 4탭(모델/라벨링/학습/추론)과 완전히 독립된
신규 5번째 탭 — 삼성SDI 원통형 배터리 캡 이미지에서 동심원 구역(존)별 녹 검출 면적
비율(%)을 계산하는 도구. 기획 완료: [docs/specs/zone-analysis-tab-2026-08-25.md](specs/zone-analysis-tab-2026-08-25.md).

- 확정 요구사항(재질문 불필요): ① 프로젝트 시스템 미사용, 이미지/체크포인트 직접 로드 후
  즉석 추론 ② 동심원 자동검출(**2026-08-25 2차 수정**: 1차 수정에서 "Hough 아님, 순수
  컨투어 폐곡선"으로 바꿨던 것을 사용자가 재정정 — 검출 파이프라인은 Canny+findContours를
  유지하되, 마지막에 강건한 원피팅을 추가해 **최종 저장/편집 대상은 다시 원(circle)**)
  + 수동 편집(원 드래그 이동/반지름 조절/추가/삭제, 정점 편집 아님) ③ 존별 클릭 선택 +
  녹 마스크 면적비율(%) ④ 추론 마스크 블랍(connected component) 클릭 삭제 + 재계산 ⑤ main
  병합은 추후 확인.
- 탭 배치: 기존 `QTabWidget` 5번째 탭(별도 진입점 아님) — "독립"은 데이터 모델(프로젝트
  시스템 미사용) 독립을 뜻하는 것으로 판단, core 신규 모듈은 `app.core.project` 미참조로
  보장. 근거 상세는 스펙 문서 "판단 1" 절.
- 핵심 기술 판단: **2026-08-25 2차 수정(최종, 1차 수정을 재정정)** — 데이터 모델은 다시
  `(id, cx, cy, r)` 원(Circle)으로 확정. 사용자가 "자동 검출하더라도 원형을 유지해줘,
  불량 때문에 이상하게 잡으면 안 되니까"로 정정 — 녹(불량)이 에지를 침범해도 검출 결과가
  실제 원형에서 벗어나면 안 된다는 뜻이었음(1차 수정의 "폐곡선 그대로 저장"은 폐기). 다만
  검출 파이프라인은 Hough 단독으로 되돌리지 않고 1차 수정의 조사를 그대로 살려 합침:
  `cv2.Canny`→`cv2.findContours`→원형도(4π·area/perimeter²)+면적 필터로 링 후보 선별→
  **신규: Kasa 대수적 최소자승 원피팅 + 잔차 큰 점 제외 1~2회 재피팅(이상치 강건)**으로
  최종 `(cx,cy,r)` 산출(`scipy` 불필요, `numpy.linalg.lstsq`로 충분). 존 계산은 원 마스크
  (`cv2.circle(thickness=-1)` 또는 벡터화 거리식)의 집합 차집합(`AND NOT`)으로 복귀
  (`fillPoly` 폐기) — 원이 원을 포함하면 하위 원 영역이 항상 자동 제외됨을 명시(반지름
  오름차순 정렬 후 인접쌍 차집합이면 자동 성립). 수동 편집도 원래(1차 수정 이전)의 단순한
  드래그 이동/반지름 핸들 조절/추가삭제로 복귀 — 1차 수정에서 필요하다고 판단했던
  "이미 닫힌 폴리곤 정점 드래그/삽입/삭제 신규 UI 구현"은 데이터 모델이 원으로 돌아오며
  불필요해짐(원 편집이 정점 편집보다 훨씬 단순). 상세는 스펙 "판단 2"(전면 재작성)·
  "존 계산 로직" 절. 체크포인트→모델 재구성(판단 3)과 타겟 클래스 즉석 구성(판단 4)은
  1차·2차 수정 모두와 무관해 변경 없음.
- 신규 파일(예정): `app/tabs/zone_analysis_tab.py`, `app/widgets/zone_canvas.py`,
  `app/core/circle_detector.py`(1차 수정 때 `contour_detector.py`로 개명했던 것을 다시
  `circle_detector.py`로 원복 — 내부 구현은 Canny+findContours+원피팅 파이프라인),
  `app/core/zone_metrics.py`. 기존 파일 최소 수정: `app/core/inference_engine.py`
  (옵션 인자 3곳), `app/main_window.py`(탭 등록), `app/core/i18n.py`(키 추가).
- 실행 순서(라운드 4개, 스펙 "라운드 분할 제안" 절): R1 탭 스켈레톤+파일로드+모델재구성+
  추론실행(원 편집 없음) → R2 원 자동검출/수동편집(**서브스텝 2a: 실제 예시 이미지(특히
  녹 있는 영역)로 Canny/원형도/면적/원피팅 파라미터 스크립트 프로토타입 선행, 강건한
  원피팅이 이상치를 실제로 걸러내는지가 핵심 확인 포인트** → 2b: 위젯 구현, 원 드래그/
  반지름조절/추가/삭제) → R3 존 리스트+퍼센티지 계산 → R4 블랍 클릭 삭제+재계산. 각 라운드
  구현 후 `python main.py` 실제 구동 검증.
- [ ] 결정 대기 1건 등록 — 타겟 클래스 2개 이상 검출 시 v1 범위(단일 드롭다운 vs
      다중 비교표). [docs/decisions-needed.md](decisions-needed.md) 참고.
- [x] R1 (탭 스켈레톤 + 파일 로드 + 모델 재구성 + 추론 실행) — 구현+독립검증 통과,
      커밋 `13f2952`(feat). `ZoneAnalysisTab`/`ZoneCanvas`(순수 뷰어) 신설,
      `inference_engine.run/run_sliding_window/refilter`에 `classes` 옵션 인자 추가
      (기존 4탭 호출부 영향 없음), 타겟(녹) 클래스 즉석 구성(raw_class_map 기반) 반영.
      **검증 완료(2026-08-26, 별도 워크트리 `D:\segmentation model-zone-analysis-tab`)** —
      스크래치 프로젝트로 preset(`lraspp_mobilenet`)/커스텀(`loaded`) 체크포인트 2종을 직접
      학습 생성 후, `python main.py`와 동일한 임포트 순서로 `MainWindow`를 실제 구동해
      `QTest` 실제 클릭/키입력으로 골든패스 31개 항목 전부 통과: 5번째 탭 표시+이름+탭바
      클릭 전환, preset 체크포인트 자동 인스턴스화(코드박스 숨김), 커스텀 체크포인트
      Validate→Load 2단계(코드박스 노출), 타겟 클래스 단일(텍스트필드, 편집 반영)/2개
      이상(드롭다운, 전환 반영) 즉석 구성 양쪽, 오버레이 캔버스 표시. 회귀 확인:
      `inference_tab.py`가 `classes=` 인자를 전혀 넘기지 않는 것을 정적 grep으로 확인 +
      실제 `engine.run()`을 인자 생략 호출로 실행해 `load_classes()` 폴백이 기존과 동일하게
      동작함을 실행 확인. 버그 발견 없음(QA.md 신규 등록 없음).
- [x] R2 (원 자동검출/수동편집, 2a 스크립트 프로토타입 → 2b 위젯 구현) — 구현+독립검증
      통과, 커밋 `1815921`(2a `circle_detector.py`+`scripts/zone_circle_proto.py`),
      `b1f05bc`(2b `zone_canvas.py`+`zone_analysis_tab.py` UI 연결).
      2a: 실제 샘플 5장(`projects/nok/images/7~11번.bmp`)으로 파라미터 튜닝 — 1차
      시도에서 큰 원(케이스 테두리 등)이 글레어/그림자로 인한 에지 끊김 때문에 전혀
      검출 안 되는 문제를 발견해 Canny 직후 모폴로지 CLOSE(15×15, 2회)를 추가해 해결,
      먼지/스크래치발 가짜 원 제거를 위해 `min_area_frac` 상향. 녹 변색이 있는 구간에서도
      피팅된 원이 실제 원형 경계를 벗어나지 않음을 5장 전부 육안 확인(스펙 핵심 확인
      목표 충족). 2b: `ZoneCanvas`에 원 렌더링+편집(중심 드래그 이동/테두리 드래그
      반지름 조절/빈 곳 드래그 생성/Delete·우클릭 삭제) 추가, 탭에 자동 검출 버튼+민감도
      슬라이더+원 목록 사이드 패널 연결.
      **검증 완료(2026-08-26, 별도 워크트리 `D:\segmentation model-zone-analysis-tab`)** —
      스크래치 프로젝트로 `lraspp_mobilenet` preset 체크포인트를 실제 학습 생성 후
      `python main.py`와 동일 임포트 순서로 `MainWindow` 실구동, `QTest` 실제 이벤트로
      37개 assertion 전부 통과: 자동 검출(민감도 50%→2개/90%→4개 원, 배터리 캡 동심원
      구조와 개연성 일치, 원본 5472×3648 스케일 좌표 역산 정확) + 수동 편집 4종(중심
      드래그 이동/테두리 드래그 반지름 조절/빈 곳 드래그 생성/Delete·우클릭 삭제) 전부
      실제 조작으로 확인 + 사이드 패널 반지름 오름차순·양방향 동기화(수정 후) + 라운드1
      회귀 없음. **BUG-018 발견+즉시 수정+재검증 통과**: 캔버스에서 원을 클릭 선택/이동/
      반지름조절/생성해도 `mouseReleaseEvent`가 매번 `circles_changed`를 emit해
      `_refresh_circle_list()`가 리스트를 `clear()`하며 `currentRow`가 -1로 리셋 →
      사이드 패널 하이라이트가 사라지는 버그(원 데이터 자체는 정상). `ZoneCanvas.
      selected_id()` getter 추가 + `_refresh_circle_list()`가 재구성 후 선택을 복원하도록
      수정(공유 함수 1곳 수정으로 모든 경로에 동시 적용). 부수적으로 "추론 전 자동 검출
      클릭 시 캔버스에 아무것도 안 보여 혼란"도 확인돼 `_btn_detect`를 추론 완료 전까지
      비활성화하도록 추가. `QA.md` BUG-018 Closed로 등록. 상세: [implementation-log.md](agents/implementation-log.md)
      2026-08-26 항목, [verification-log.md](agents/verification-log.md) 2026-08-26 항목.
- [x] R3 (존 리스트 + 퍼센티지 계산) — 구현+독립검증 통과, 커밋 `d0fcfd9`(feat).
      `app/core/zone_metrics.py` 신설(`Circle`/`Zone` 데이터클래스, `zones_from_circles()`
      원판 마스크 벡터화 거리식 차집합, `zone_stats()` 존 면적 대비 타겟 클래스 픽셀 비율).
      `zone_canvas.py`에 `zone_clicked` 시그널(원이 아닌 빈 곳 단순 클릭 시 클릭 지점이
      속한 존 인덱스를 기하 조건만으로 계산해 emit) + `set_highlighted_zone()`(원 경로
      짝수-홀수 채우기 규칙으로 반투명 하이라이트, 별도 비트맵 없이 기존 원 렌더링
      좌표변환 재사용) 추가. `zone_analysis_tab.py`에 존 리스트 사이드 패널 추가 — 항상
      전체 존 퍼센티지를 한번에 표시, 리스트 클릭↔캔버스 하이라이트 양방향 동기화, 원
      추가/이동/크기조절/삭제(`circles_changed`) 및 타겟 클래스 전환(`_on_target_changed`)
      시 실시간 재계산.
      **검증 완료(2026-08-26, 별도 워크트리 `D:\segmentation model-zone-analysis-tab`)** —
      `zone_metrics.py` self-check 재확인 통과, `python main.py`와 동일 임포트 순서로
      `MainWindow` 실구동 + `engine.run`/`refilter`를 손계산 가능한 합성 `raw_class_map`
      (반지름 60 디스크)으로 몽키패치해 `QTest` 실제 마우스 드래그로 원 생성/반지름조절/
      이동까지 재현, 존 리스트 표시 퍼센티지를 `zone_metrics`를 거치지 않는 독립 numpy
      오라클과 대조해 완전 일치 확인(원 1개→존 2개 중심부 100%/바깥쪽 4.19% 등), 실시간
      재계산(반지름 변경 시 퍼센티지 즉시 갱신)·타겟 클래스 이름 변경 시 재계산·원 전부
      삭제 시 리스트 비워짐까지 31개 assertion 확인. **BUG-019 발견+즉시 수정+재검증
      통과**: `_recompute_zones()`가 `blockSignals` 없이 `_zone_list.clear()`를 호출해
      원 이동/생성마다(BUG-018과 동일 근본 원인) 캔버스↔리스트 존 하이라이트가 즉시
      사라짐(캔버스 빈 곳 클릭으로 존 선택 자체도 같은 이벤트 틱 안에서 무효화돼 사실상
      전혀 동작하지 않았음) — `ZoneCanvas.highlighted_zone()` getter 추가 +
      `_recompute_zones()`가 재구성 전 하이라이트를 저장, `blockSignals`로 감싼 재구성 후
      복원하도록 수정(BUG-018 수정과 동일 패턴). `QA.md` BUG-019 Closed로 등록. 라운드1·2
      회귀 없음(탭 5개, preset 체크포인트 자동 인스턴스화, 원 생성/조절 정상).
- [x] R4 (블랍 클릭 삭제 + 재계산, 스펙 마지막 라운드) — 구현+독립검증 통과,
      커밋 `80405fd`(feat)+`b288e82`(docs). `zone_metrics.compute_blob_labels()`
      신설 — `cv2.connectedComponentsWithStats(connectivity=8)`를 그대로 노출하는
      작은 헬퍼(`inference_engine._compute_blobs_and_filter()`의 confidence/size
      threshold 필터링은 가져오지 않음 — YAGNI). `ZoneCanvas`에 "블랍 삭제 모드"
      토글(`set_blob_delete_mode`) 추가 — 활성화 시 좌클릭이 원 편집 대신
      화면→이미지 좌표 역변환(`_screen_to_orig` 재사용) 후 라벨맵 조회→삭제
      대상 id 집합(`_removed_blob_ids`)에 추가로 해석됨(원 편집과 클릭 충돌
      방지, 스펙 "UX 흐름 상세 > 블랍 삭제"). 삭제된 블랍은 바운딩박스 반투명
      오버레이로 시각 피드백(ponytail: 정확한 픽셀 형태 아닌 근사 — 필요해지면
      QImage 합성으로 승격). 존 퍼센티지 재계산은 R3의 `zone_stats()`/
      `zones_from_circles()`를 그대로 재사용, 타겟 마스크에서
      `np.isin(labels, removed_ids)` 위치만 제외. **BUG-018/019 재발 방지
      패턴 사전 적용**: `removed_blob_ids()`/`blob_labels()` getter를
      `selected_id()`/`highlighted_zone()`과 동일하게 캔버스를 상태 단일
      출처로 두고, 오버레이 재도색에 `set_pixmap()`(내부적으로 뷰 강제
      리셋)을 쓰지 않고 캔버스 자체 `paintEvent`에 바운딩박스만 덧그리는
      방식을 택해 줌/팬 상태 리셋 위험 자체를 원천 차단.
      **검증 완료(2026-08-26, 별도 워크트리 `D:\segmentation model-zone-analysis-tab`)** —
      `python main.py`와 동일 임포트 순서로 `MainWindow` 실구동, `engine.run`/
      `refilter`를 서로 떨어진 블랍 3개(A/B/C, 손계산 가능한 합성 `raw_class_map`)로
      몽키패치해 `QTest` 실제 마우스 클릭/드래그로 골든패스 확인(총 48개 assertion,
      전부 통과): 블랍 삭제 모드 토글 ON/OFF, 배경(0) 클릭 시 무동작, 블랍 A 클릭 시
      A만 삭제, 같은 블랍 재클릭 시 무동작(idempotent), 블랍 B 추가 삭제 시 A+B
      누적 반영. 삭제 전/A만 삭제 후/A+B 삭제 후 3개 시점 모두 존 퍼센티지를
      `zone_metrics`를 거치지 않는 독립 numpy 오라클과 대조해 소수점 4자리까지
      완전 일치 확인. 줌(2.3배)·팬(11,-7) 상태를 블랍 삭제 조작 전에 강제 설정해두고
      삭제 후에도 완전히 동일하게 유지됨을 확인(`set_pixmap()` 미호출 설계가 실제로
      유효). 원 선택 상태(`selected_id`)·존 하이라이트(`highlighted_zone`)도 블랍
      삭제 조작으로 리셋되지 않음을 확인 — **BUG-018/019 패턴 3번째 재발 없음**.
      중클릭 팬이 블랍 삭제 모드 중에도 정상 동작함을 실측 확인(`super()` 라우팅
      주장 검증됨). 블랍 삭제 모드 OFF 전환 후 원 드래그 이동이 다시 정상 동작함을
      확인(회귀 없음). 타겟 클래스 재선택 시 삭제 이력 초기화+라벨맵 재계산도 확인.
      부가 회귀(별도 스크립트): 자동 검출 버튼 무크래시, non-preset 체크포인트
      코드박스 노출+Validate→Load 커스텀 모델 로드 정상. 라운드 1~3 전체 골든패스
      재확인 결과 회귀 없음. 신규 버그 발견 없음(QA.md 신규 등록 없음). 상세:
      [verification-log.md](agents/verification-log.md) 2026-08-26 라운드4 항목.

**존(Zone) 분석 탭 — 스펙 전체(R1~R4) 완료.** 배터리 캡 녹 검사용 5번째 탭이
프로젝트 시스템과 독립적으로 이미지/체크포인트 직접 로드 → 추론 → 동심원 자동
검출/수동 편집 → 존별 녹 면적 비율 계산 → 오검출 블랍 클릭 삭제 + 재계산까지
전 과정 실 GUI 골든패스로 검증 완료. **2026-08-26 사용자 확정**: 이 브랜치는 main과
독립적으로 계속 유지되는 "에디션" 브랜치로 운영 — main으로 역병합하지 않고, main의
업데이트만 sync 브랜치+PR로 주기적으로 받아온다(CLAUDE.md 8번 규칙 참고). main
병합은 개발이 다 끝나고 사용자가 별도로 결정할 때 재논의.

### 신규 기능 3건 (2026-08-26 요청, R1~R4 완료 이후)

기획 완료: [docs/specs/zone-analysis-tab-features-2026-08-26.md](specs/zone-analysis-tab-features-2026-08-26.md).
사용자 요청 3건 — ① 오프라인 원 검출 테스트 팝업(체크포인트 불필요) ② 폴더 단위 이미지
가져오기 + 일괄 처리(**사용자가 가장 중요하다고 강조**) ③ Threshold(AI 신뢰도/픽셀 크기)
조절. 코드 조사 결과 세 요청 모두 기존 인프라(`circle_detector.DetectParams`,
`inference_engine`의 `classes`/`min_confidence`/`min_pixel_size` 옵션 인자,
`InferenceImageList` 위젯, `export_blobs_to_excel` 패턴)를 그대로 재사용하면 돼 신규
검출/추론 로직이 전혀 필요 없음을 확인 — `inference_engine.py`/`circle_detector.py`는
이번 라운드에서 수정 없음.

- **2026-08-26 UI 디자인 목업 승인**(Artifact `984ea900`) — 메인 탭 좌·중·우 3분할(상단
  툴바[체크포인트/타겟클래스/AI신뢰도 슬라이더/픽셀크기/자동검출/블랍삭제모드/팝업버튼]
  + 좌측 `InferenceImageList` 패널[폴더열기/경로/검색/정렬/상태아이콘+퍼센티지배지 목록/
  배치 컨트롤] + 중앙 `ZoneCanvas` + 우측 원·존 목록) + 팝업(요청1) 구조 확정. 스펙 문서에
  반영 완료 — `InferenceImageList`에 애디티브 API 2건(상태아이콘/배지, 다중선택) 추가
  필요성이 이때 새로 확인됨(기존 "수정 없음" 판단에서 정정, `inference_tab.py` 회귀 없는
  범위로 한정). 상세는 스펙 문서 "승인된 UI 레이아웃" 절.
- **부수 발견(요청 3 관련 숨은 결함)**: `zone_analysis_tab.py`의 `_on_target_changed()`/
  `_current_target_mask()`가 존/블랍 계산에 `InferenceResult.raw_class_map`(threshold
  적용 전)을 쓰고 있어, 지금까지는 threshold가 항상 0 하드코딩이라 문제가 드러나지
  않았지만 스핀박스 UI를 추가하는 순간 "오버레이 화면은 threshold를 반영해 바뀌는데
  존 퍼센티지 숫자는 안 바뀌는" 혼란스러운 버그가 될 것 — `class_map`(threshold 적용
  후)으로 교체하는 root-cause 수정을 요청 3 라운드에 포함.
- 라운드 분할(의존관계 기준, 요청 순서와 다름 — 상세는 스펙 "라운드 분할 제안" 절):
  R-A(요청1, 팝업, 완전 독립) → R-B(요청3, threshold + root-cause 수정, 일괄 처리의
  정확성 전제) → R-C(요청2, 폴더+일괄처리, 최대 스코프, 서브스텝 3a 폴더 UI 배선/3b
  일괄처리+결과표/3c Excel 내보내기로 분할).
- `docs/decisions-needed.md` 갱신 없음 — 위임된 판단(엑셀 내보내기 포함 여부, 개별
  자동검출 결과 확인 UX 등)은 기획 문서에서 YAGNI 기준으로 직접 판단해 명시함.
- [x] R-A — 오프라인 원 검출 팝업(`circle_detect_preview_dialog.py` 신설, `ZoneCanvas`
      재사용, 툴바에 여는 버튼 추가) — 구현+독립검증 통과(2026-08-26, 커밋 `ea28b68`).
      `QTest` 실제 이벤트로 42개 assertion 전부 통과: 완전 독립성(체크포인트/이미지
      미로드 초기 상태에서도 팝업 오픈, 팝업 조작 후에도 메인탭 상태 불변 재확인 +
      메인탭에 체크포인트/이미지/추론결과가 이미 있는 상태에서도 팝업 오픈 후 닫으면
      메인탭 상태 완전 동일 유지), 골든패스(이미지 열기→자동 1차 검출→개수/소요시간
      표시→민감도 조절→다시 검출로 결과 변화→실제 마우스 드래그로 원 이동/반지름
      조절/Delete 삭제 전부 크래시 없이 정상 동작), 재오픈 시 매번 새 인스턴스로 깨끗한
      초기 상태(stale 상태 없음), 하단 닫기/우상단 ✕ 둘 다 정상 종료. R1~R4 회귀 없음
      (체크포인트 로드+추론, 자동검출, 존 리스트, 블랍삭제 모드 토글). 버그 발견 없음.
      **2026-08-30 정정 — 사용자 요청으로 기능 전체 삭제됨** (아래 "오프라인 원 검출
      테스트 기능 삭제(2026-08-30 요청)" 절 참고). `circle_detect_preview_dialog.py`
      파일 자체가 삭제 대상이라 이 항목의 산출물은 더 이상 존재하지 않는다. 이력만 보존.
- [x] R-B — `raw_class_map`→`class_map` root-cause 수정 + Threshold UI(AI신뢰도
      `QSlider`+값라벨, 픽셀크기 `QSpinBox`) 추가 — 구현+독립검증 통과(2026-08-26, 커밋
      `22c9e60`). `_on_target_changed()`/`_current_target_mask()`의 마스크 소스를
      `class_map`으로 교체하고 두 컨트롤을 `_on_target_changed()`에 그대로 연결(새 슬롯
      불필요) — 상세는 `docs/agents/implementation-log.md`. 3-way `QSplitter`/좌측
      `InferenceImageList` 패널 등 나머지 툴바 레이아웃 재편은 R-C 스코프로 남겨둠(이번
      라운드는 기존 `circle_row`에 컨트롤 2개만 승인된 순서로 삽입). **검증(QTest, 합성
      blob 3개+독립 오라클 대조)**: AI신뢰도 0/30/60/100%, 픽셀크기 0/50/250 6가지 조합
      전부 GUI 존 퍼센티지·블랍 목록 개수가 오라클과 정확히 일치(수정 전이었다면 threshold를
      바꿔도 항상 고정값이었을 것) — 버그 수정이 실제로 숫자에 반영됨을 정량 확인. 원
      선택/존 하이라이트 유지(BUG-018/019 재발 없음), 모델 재실행 없음(`engine.run` 호출
      1회 고정, `raw_class_map` object identity 불변), R-A/R1~R4 회귀 없음. 상세는
      `docs/agents/verification-log.md` 해당 항목.
- [x] R-C 레이아웃 뼈대 + 3a — 좌·중·우 3-way `QSplitter` + 상단 툴바 통합(체크포인트/
      추론실행/타겟클래스/AI신뢰도/픽셀크기/민감도+자동검출/블랍삭제모드/오프라인테스트,
      승인된 목업 순서 — Artifact 도구 미제공으로 스펙 문서 서술 기준) + 좌측 패널에
      `InferenceImageList` 조립(폴더 열기/다중 파일 열기/경로 표시, `count()>1`일 때만
      노출) — 구현 완료(커밋 `62187c0`+`285151c`), **실제 GUI 조작 검증 완료(2026-08-26,
      verifier)**. `QTest` 실사용 이벤트로 3-way 스플리터 렌더링/좌우 패널 조립/단일·다중
      이미지 워크플로우/폴더 재귀 스캔/목록 클릭 시 자동추론 미실행/`selected_paths()`
      3가지 케이스/추론 탭 회귀(폴더·검색·정렬·이전다음)/R1~R4·R-A·R-B 골든패스 전부 정상
      동작 확인. 이 라운드에서 발견된 **BUG-020**(3-way 스플리터 `setChildrenCollapsible
      (False)` 누락 — 핸들 드래그 시 좌/우 패널 0px 붕괴)와 **BUG-021**(툴바 위젯 12개
      한 줄 배치로 `minimumSizeHint` 1588px, 기본 창 크기 `1280×800` 무시하고 `1592×800`
      강제 확대) 2건은 리더가 직접 수정(커밋 `9efcd14` — 스플리터에 1줄 추가 +
      툴바를 `toolbar_row1`/`toolbar_row2` 두 줄로 분리)했고 **재검증 완료(2026-08-26,
      verifier)** — `moveSplitter` 양방향 극단 이동 시 180px/160px에서 정확히 멈춤(0px
      붕괴 재현 안 됨), `minimumSizeHint` 982px로 감소 + 실제 `MainWindow()` 크기가 코드
      상 `1280×800` 그대로임을 확인(강제 확대 재현 안 됨), 두 줄 툴바 위젯 전수 존재 +
      `QTest` 실클릭/키입력 3건 정상 동작(회귀 없음) — 둘 다 QA.md Closed로 이동. `Inference
      ImageList` 애디티브 API 2건(`set_item_status`/`clear_status`, `set_multi_select`/
      `selected_paths`) 실사용 확인 — `inference_tab.py` 회귀 없음(SingleSelection 유지),
      다만 `selected_paths()`의 "선택 개수 ≤1이면 전체 반환" 설계는 실제로 "이미지 1장만
      명시적으로 고르기"가 불가능한 것으로 실사용 확인됨(1개만 클릭해도 전체 목록이
      반환됨) — 이번 라운드엔 배치 버튼이 없어 당장 영향은 없으나 3b(배치 처리) 착수
      시 재검토 필요(버그로 등록하진 않음, 구현자가 이미 알고 있던 한계이자 3b 스펙
      단계에서 재논의 대상). 상세는 `docs/agents/verification-log.md` 해당 항목.
- [x] R-C 3b — 일괄 처리 로직(진행률 다이얼로그 + 상태아이콘/배지 반영) + 결과 테이블
      (`zone_batch_result_dialog.py` 신설) — 구현 완료(커밋 `b391075`+`ca83829`),
      **구현+독립검증 통과(2026-08-26, verifier) — BUG-022(P1) 완전 해결 반영**. 최초
      검증(2026-08-26, 조건부 통과) 세부는 아래 그대로, BUG-022는 2차 수정(커밋
      `6695f77`)으로 Closed. `engine.run`/
      `detect_circles`만 몽키패치하고 나머지 프로덕션 코드(`refilter`/
      `_compute_blobs_and_filter`/`zone_metrics`)는 실제 경로 그대로 실행한 채, 합성
      이미지 5장(동일 해상도 4장 + 다른 해상도 1장, threshold 0.4/20px 걸어둠)으로
      96개 assertion 전부 통과: "전체 적용" 체크(기본값) 모드의 이미지별×존별 퍼센티지가
      독립 오라클(`zone_metrics` 직접 호출)과 완전 일치(다른 해상도 이미지는
      `(w_i/w_ref, h_i/h_ref)` 비례 스케일 좌표까지 일치), 체크 해제(개별
      `detect_circles()`) 모드도 이미지마다 다른 원 개수(0~3개)/좌표로 정상 동작 +
      오라클 일치, threshold가 배치 결과에도 실제로 반영됨(`class_map` 기준,
      `raw_class_map` 대조 시 다른 값임을 확인해 R-B 근본원인 수정 재발 없음 재확인),
      좌측 목록 상태아이콘("processing"→"done")+대표 배지 실시간 갱신, 진행률
      다이얼로그 min/max 정확 + 취소 시 이후 이미지 미처리 확인, 특정 이미지 재선택 후
      재계산한 값이 배치 결과와 결정론적으로 일치(캐시 없는 재계산 방식 확인), 배치
      처리 전후 원 선택/존 하이라이트 유지(BUG-018/019 패턴 재발 없음), `inference_tab.py`
      회귀 없음. **Excel 내보내기(3c)는 이번 라운드 범위 밖** — 별도 착수 대기.
      **신규 발견 `BUG-022`(P1, Open)**: Ctrl/Shift 클릭으로 배치 대상 이미지를 2장 이상
      명시적으로 선택하면 그 클릭이 트리 `currentItem`도 바꿔 `_on_list_image_selected()`
      가 발화되고 캔버스 원이 즉시 초기화돼 배치 버튼이 비활성화됨 — "특정 이미지 몇 장만
      골라 일괄 처리"가 실제로는 동작하지 않음(우회법: 선택을 건드리지 않고 "≤1개=전체"
      기본 동작에 의존). 3a에서 이미 알려진 "1개 선택=전체 반환" 한계와는 별개의, 더 심각한
      신규 결함 — 다음 라운드(3c 또는 별도 수정 라운드) 착수 전 리더가 수정 여부 판단 필요.
      **1차 수정 시도 실패(2026-08-26 재검증)**: 구현자가 `_multi_select` 플래그
      가드로 수정(커밋 `9b28987`)했으나 `QTest.mouseClick`(실제 Ctrl/Shift 모디파이어)으로
      재검증한 결과 그대로 재현됨 — 근본 원인은 Qt가 `currentItemChanged`를 선택 커맨드
      적용보다 먼저 동기 발화해 가드의 `selectedItems()` 카운트 검사가 항상 "한 클릭 전"
      상태를 봄.
      **2차 수정으로 완전 해결(2026-08-26, 커밋 `6695f77`+`7d8e406`, 검증 3번째 시도에서
      통과)**: emit 책임을 `currentItemChanged`에서 선택 커맨드 적용 *후* 발화되는
      `itemSelectionChanged` 전용 신규 슬롯(`_on_selection_changed_multi()`)으로 완전히
      이관 — `QTest.mouseClick`(실제 뷰포트 좌표 + 실제 Ctrl/Shift 모디파이어) 독립
      재검증에서 원본 시나리오(이미지1 클릭 → 원 2개 정의 → 이미지2 Ctrl+클릭) 재현 시도
      실패(=버그 재현 안 됨) — 원 유지, 배치 버튼 활성 유지, `selected_paths()` 정확,
      Shift 범위선택도 동일, 선택을 1개로 좁히면 정상 전환+중복 emit 없음까지 확인. **3b
      배치 처리 실제 부분집합 실행(이미지1+이미지2 Ctrl+클릭 후 배치 버튼 실행)을 이번에
      처음으로 끝까지 확인** — `engine.run`이 부분집합에 대해서만 호출되고 결과 테이블도
      정확히 그 부분집합만 포함함을 확인. `inference_tab.py`(`SingleSelection`) 회귀 없음.
      `QA.md` BUG-022 **Closed로 이동**. 상세는 `docs/agents/verification-log.md`
      2026-08-26 BUG-022 2차 수정 검증 항목.
- [x] R-C 3c — Excel 내보내기(`export_zone_percentages_to_excel()` 신설 +
      `ZoneBatchResultDialog`에 버튼 연결) — 구현 완료(2026-08-26, 커밋 `143c518`+`caef517`),
      **구현+독립검증 통과(2026-08-26, verifier)**. `export_blobs_to_excel()`과 동일한
      openpyxl 패턴(헤더 볼드, 시트 1개)을 long format 스키마(이미지파일명/존이름/
      타겟비율%)로 복제, 다이얼로그 버튼은 `inference_tab.py`의 `getSaveFileName`→
      내보내기→완료 메시지박스 패턴 그대로 이식. **검증**: `C:\Users\Feel\anaconda3\python.exe`
      (openpyxl/cv2/PyQt6/torch 전부 정상 임포트 확인 — 구현자가 로컬에서 못 했던 부분)로
      `python main.py`와 동일 경로 실행, 실제 체크포인트 열기→다중 이미지 열기→추론
      실행→캔버스 원 정의→`▶ 선택 이미지 일괄 처리` 버튼(`QTest.mouseClick`) 골든패스로
      `ZoneBatchResultDialog`(8행, 이미지4×존2) 생성 확인, 화면 `QTableWidget` 값이
      numpy 오라클과 정확히 일치, "Excel로 내보내기" 버튼 실클릭 → 저장된 xlsx를
      `openpyxl.load_workbook()`으로 재오픈해 헤더(이미지파일명/존이름/타겟비율(%),
      볼드 확인) + 데이터 8행 전부 테이블 표시값과 1:1 일치(문자열·반올림값 완전 동일)
      확인. 저장 취소(`getSaveFileName`이 빈 문자열 반환) 시 크래시·메시지박스 없이
      조용히 무시 확인. 회귀: R-A(오프라인 팝업 열기/닫기), R-B(신뢰도 슬라이더 변경 시
      재필터링 예외 없음), 원 개수 변경 시 존 리스트 개수 갱신 전부 정상. `python main.py`
      실제 임포트 체인(전처리 → PyQt6 → MainWindow, `ZoneAnalysisTab` 포함)도 별도로
      기동해 크래시 없음 확인(콘솔 cp949 로깅 인코딩 경고만 발생 — 기존 환경 이슈,
      이번 기능과 무관, 버그 등록 안 함). **이로써 신규 기능 3건(요청1 팝업/요청2
      폴더+일괄처리/요청3 threshold) 전체 완료 — 스펙 문서
      (`zone-analysis-tab-features-2026-08-26.md`) 범위 전부 종료.** 상세는
      `docs/agents/verification-log.md` 해당 항목.

### 신규 기능 5건 (2026-08-27 요청, 라운드3)

기획 완료: [docs/specs/zone-analysis-tab-features-round3-2026-08-27.md](specs/zone-analysis-tab-features-round3-2026-08-27.md).
전제: R1~R4·R-A~R-C 전부 구현+검증 통과해 push된 상태. 사용자 요청 5건 — ① Undo(여러 단계
스택, Ctrl+Z+버튼) ② 브러시 지우기(신규 3번째 캔버스 모드, 픽셀 단위 타겟 마스크 정제)
③ 단일 이미지 Excel 내보내기 ④ 일괄 처리 결과 wide format(이미지×존 피벗) 뷰 ⑤ 오프라인
원 검출 팝업 → 메인 탭 라운드트립. 신규 파일 없음 — 기존 5개 파일(`zone_analysis_tab.py`,
`zone_canvas.py`, `circle_detect_preview_dialog.py`, `zone_batch_result_dialog.py`,
`zone_metrics.py`)만 애디티브로 수정.

- **핵심 설계(판단 1)**: Undo는 원편집/블랍삭제/브러시지우기 3종을 **단일 통합 스택**으로
  처리(UX·구현난이도 양쪽에서 분리보다 단순). BUG-014(라벨링 탭이 매 스트로크마다
  `_annotations` 전체를 deepcopy — 대형 이미지+마스크 수백 개면 메모리 부족)가 지적한
  문제를 원천 차단: 브러시 지우기 상태를 원본 해상도 마스크가 아니라 **"지운 스트로크의
  좌표/반지름 목록"**(재계산 가능한 경량 표현, `zone_metrics.disk_mask()`로 재생)으로
  저장 — 원 목록(튜플)/블랍id(정수집합)/지우기좌표(리스트) 전부 가벼워 **캡 없이 무제한
  스택**으로 결정(라벨링 탭의 30개 캡은 "무거운 걸 억지로 담은" 방어책일 뿐, 이 탭엔
  적용 안 됨).
- **판단 2(브러시 지우기)**: `annotation_canvas.py`의 브러시 스탬프 엔진(bbox-crop 벡터화
  원판+선형보간)을 그대로 이식, `zone_metrics._disk_mask()`를 `disk_mask()`로 공개 전환해
  재사용. 3-way 모드(원편집/블랍삭제/브러시지우기)는 `QButtonGroup` 없이 버튼 2개의 상호
  체크해제로 배타 처리. **신규 성능 주의사항**: 원 드래그처럼 매 마우스이동마다 존
  재계산을 트리거하면 브러시 스트로크(스탬프 수십~수백 개)에서 눈에 띄게 느려질 위험 —
  `erase_changed` 시그널을 스트로크 종료 시 1회만 emit하도록 명시(라이브 시각 피드백은
  매 스탬프 리페인트로 저렴하게 유지).
- **판단 3(단일 이미지 Excel)**: 기존 `export_zone_percentages_to_excel()` 그대로 재사용,
  신규 core 함수 불필요. `_compute_zone_percentages()` 공유 헬퍼만 추출.
- **판단 4(wide format)**: `zone_metrics.py`에 순수 함수 `pivot_wide_format()` 신규(존
  이름 합집합을 열로, 없는 셀은 공란) — `ZoneBatchResultDialog`에 `QTabWidget`(Long/Wide
  2탭) + Excel도 같은 파일에 `zones_wide` 시트 추가(시그니처 불변, 기존 호출부 전부 자동
  혜택).
- **판단 5(라운드트립)**: `auto_label_dialog.py`의 "`dialog.exec()` 후 호출부가 getter로
  결과를 읽는" 기존 패턴 재사용 — `CircleDetectPreviewDialog`는 완전 독립 유지("메인 탭에
  적용" 버튼은 `self.accept()`만 함, 실제 반영은 호출부 `ZoneAnalysisTab`이 수행). 해상도가
  다르면 3b(배치 처리)와 동일한 비례 스케일 안전장치를 방향만 반대로 재사용, 메인 탭에
  이미지 없으면 차단, 기존 원 있으면 확인 다이얼로그(#7 패턴 재사용) 후 덮어쓰기.
- 라운드 분할(의존관계 기준, 요청 순서와 다름 — 상세는 스펙 "라운드 분할 제안" 절, 기존
  R1~R4/R-A~R-C와 안 겹치게 R3-1~R3-5 접두사): **R3-1**(요청3, 단일Excel, 완전독립)
  → **R3-2**(요청4, wide format + `disk_mask` 공개전환 선행, 완전독립) → **R3-3**(요청2,
  브러시지우기, undo 없이) → **R3-4**(요청1, Undo 통합 — R3-3 의존) → **R3-5**(요청5,
  라운드트립 — R3-4 이후 권장, 적용 결과가 자동으로 undo 가능해지는 부가 이득).
- `docs/decisions-needed.md` 갱신 없음 — 사용자가 위임한 판단(Undo 스택 통합여부, 브러시
  지우기 undo 표현방식, wide format 컬럼/공란 처리, 라운드트립 해상도 방어)은 전부 스펙
  문서에서 근거와 함께 직접 결정.
- [x] R3-1 — 단일 이미지 Excel 내보내기. 구현+독립검증 통과(커밋 `6bd7226`, 검증
      로그 2026-08-27).
- [x] R3-2 — wide format 뷰 + Excel 시트(+`disk_mask` 공개 전환). 구현+독립검증
      통과(커밋 `6bd7226`, 검증 로그 2026-08-27).
- [x] R3-3 — 브러시 지우기(undo 없이). 구현+독립검증 통과(커밋 `c32139c`, 검증 로그 2026-08-27).
- [x] R3-4 — Undo 통합(원편집+블랍삭제+브러시지우기, Ctrl+Z+버튼). 구현+독립검증
      통과(커밋 `0d74f4e`+`bc48517`, 검증 로그 2026-08-27). `ZoneCanvas._undo_stack`
      통합 스택 + `_push_undo()`/`undo()`/`can_undo()`, 마스크가 아니라 경량 스냅샷(원
      튜플/블랍id 집합/지우기 스트로크 좌표)만 저장 — BUG-014 재발 없음, 캡도 없음.
      검증 에이전트가 독립 QTest 스크립트(실제 마우스/키보드 이벤트)로 원생성·이동·
      반지름조절·삭제/블랍삭제/브러시지우기 각각의 undo, no-op(빈 곳 클릭) 엔트리 미적재,
      LIFO 혼합 순서, Undo 버튼 활성/비활성, `set_blob_data` 스택 리셋, 오프라인 팝업
      Ctrl+Z 부가혜택, R3-1 회귀, `MainWindow` 5탭 부팅까지 전부 재현·통과 확인.
- [x] R3-5 — 오프라인 팝업→메인 탭 라운드트립. 구현+독립검증 통과(커밋
      `ff7dbf8`+`f8868a9`, 검증 로그 2026-08-27). `CircleDetectPreviewDialog`에 "메인 탭에
      적용" 버튼(`self.accept()`) + `result_circles()`/`result_image_size()` getter만
      추가(완전 독립 유지, 상태를 바꾸는 코드는 전부 호출부에 있음).
      `ZoneAnalysisTab._on_open_offline_test()`가 `auto_label_dialog.py`와 동일한
      `if dialog.exec(): ...` 패턴으로 결과를 읽어 `_apply_circles_from_popup()`에서
      해상도 비례 스케일(3b 로직 재사용, 방향 반대) + 이미지 없음 차단 + 기존 원 있으면
      확인 다이얼로그 후 `set_circles()` 호출 — R3-4의 `_push_undo()` 경로를 그대로 타서
      적용도 자동으로 undo 가능함을 검증 에이전트가 실증. 검증 에이전트가 독립 QTest
      스크립트(실제 마우스 클릭/드래그, `QTimer.singleShot`으로 모달 `exec()` 중 팝업
      상호작용)로 이미지 없음 가드/같은 해상도 적용/다른 해상도 비례 스케일(좌표 오라클
      대조)/기존 원 덮어쓰기 확인(예·아니오 둘 다)/Undo LIFO 통합/적용 안 하고 닫기(닫기
      버튼+X 버튼 둘 다) 독립성/선택·하이라이트 리셋(BUG-018~022 재발 없음)/R1~R4·
      R3-1~R3-4 회귀(원편집·모드배타·Undo버튼·단일Excel wide시트·`MainWindow` 5탭 부팅)를
      전부 49개 assertion으로 재현·통과 확인(0 FAIL).
      **신규 기능 라운드3(R3-1~R3-5) 전체 구현+검증 완료.**
      **2026-08-30 정정 — 사용자 요청으로 오프라인 팝업 기능 전체 삭제됨에 따라 이
      라운드트립(`_on_open_offline_test()`/`_apply_circles_from_popup()`)도 함께
      삭제됨** (아래 "오프라인 원 검출 테스트 기능 삭제(2026-08-30 요청)" 절 참고).
      이력만 보존, 산출물은 더 이상 존재하지 않는다.

### GitHub 이슈 #13·#14 (2026-08-27 접수)

기획 완료: [docs/specs/zone-analysis-tab-github-issues-13-14-2026-08-27.md](specs/zone-analysis-tab-github-issues-13-14-2026-08-27.md).
전제: R1~R4·R-A~R-C·R3-1~R3-5 전부 완료. **원문 미확인 유의**: 이번 기획 세션은
`gh` CLI 도구가 지급되지 않아 이슈 원문을 직접 읽지 못함 — 리더가 전달한 요약을
코드 근거로 교차검증해 기획했으나, 특히 #13 요구사항4는 리더가 원문을 다시 확인할
것을 권장.

- **#13** — ① 검출된 원 우클릭 시 삭제뿐 아니라 지름 변경(`QInputDialog`) 추가
  ② 신규 원 추가 시 기존 원(들)과 동일한 중심점 자동 재사용(반지름/지름만 입력·
  드래그) — 원 없으면 기존처럼 클릭 위치가 중심 ③ 위 두 편집 기능은 `ZoneCanvas`
  공유 위젯에 구현하면 메인 탭+오프라인 팝업 양쪽에 자동 적용(신규 배선 불필요,
  확인만) ④ "고정 원 옵션 선택 시 오프라인 원 검출 테스트 이미지와 동일하게" —
  가장 모호한 항목, 코드 대조 결과 두 가지 합리적 해석이 있어 스펙에 해석 A(배치
  처리 "기준원 적용"과 R3-5 팝업→메인탭 적용의 중복된 비례스케일 로직을 공용
  헬퍼로 리팩터링 통합)/해석 B(R3-5가 이미 완료돼 있어 "팝업에서 원 확정→메인탭
  적용→배치처리 기준원으로 사용" 흐름이 코드 변경 없이 이미 가능, 검증만 필요)를
  병기 — **사용자 확인 전 착수 보류**.
- **#14** — ① 이미지 목록에서 이미지 선택 시(추론 전) 원본 이미지를 캔버스에
  미리보기(현재는 아무것도 안 뜸) — `circle_detect_preview_dialog.py`가 이미
  같은 패턴(`set_pixmap()` + 순수 RGB→QPixmap 변환)을 갖고 있어 그대로 이식
  ② "픽셀크기:" 라벨 → "픽셀 threshold:" (①과 같은 라운드에 포함, 별도 라운드
  불필요).
- 라운드 분할(파일 안 겹쳐 병렬 가능): **R13-A**(`zone_canvas.py` 단독 — 지름
  변경 메뉴 + 신규 원 중심 공유, 요구사항3은 부산물로 자동 충족) / **R14-A**
  (`zone_analysis_tab.py` 단독 — 원본 미리보기 + 라벨 텍스트) / **R13-B**(대기,
  #13 요구사항4 — 해석 A/B 확정 후 착수, 확정되면 `zone_analysis_tab.py` 소규모
  수정 또는 검증만).
- `docs/decisions-needed.md`에 2건 등록: (1) 신규 원 대표 중심 산출 규칙(평균 vs
  최근 원 — 평균을 기본값으로 제안), (2) #13 요구사항4 해석 A/B 확정(가능하면
  GitHub 이슈 원문 재확인 권장).
- [x] R13-A — 지름 변경 컨텍스트 메뉴 + 신규 원 중심 공유 — 구현+독립검증 완료, `app/widgets/zone_canvas.py`만
      수정(`zone_analysis_tab.py` 미변경, R14-A와 파일 겹침 없음 확인). `contextMenuEvent()`에
      "지름 변경..." 액션 추가(`QInputDialog.getDouble`로 지름 입력→반지름 환산, 기존
      `_push_undo()`/`circles_changed` 신호 흐름 재사용), `mousePressEvent()`의 빈 곳 클릭
      분기에서 원이 1개 이상이면 신규 원 중심을 기존 원들의 평균 중심으로 강제(판단2 기본값
      채택). 요구사항3(팝업 공유)은 `ZoneCanvas` 공유 위젯 구조상 자동 충족(코드 근거대로
      확인됨). **구현 자체 검증**: `py_compile` 통과 + QTest 유사 실제 이벤트 스크립트로
      (1) 원 0개→클릭위치 중심 (2) 원 2개 존재→신규 원 중심이 평균과 정확히 일치 (3) 우클릭
      지름변경 다이얼로그(모킹)로 지름 80 입력→반지름 40 반영+`circles_changed` emit 1회+
      undo push (4) undo로 반지름 원복까지 전부 assert 통과. 후속 독립 회귀 테스트에서도
      실제 QTest 드래그·지름 변경·Undo와 메인/팝업 공유 위젯 경로를 재확인(통과).
- [x] R14-A — 원본 이미지 미리보기 + 라벨 텍스트 변경 — 구현+독립검증 완료. 이미지 선택
      즉시 원본을 캔버스에 표시하되 긴 변을 2048px 이하로 축소하고 원본 좌표 크기는 유지,
      손상 이미지 선택 시 이전 픽스맵 제거. "픽셀크기:"를 "픽셀 threshold:"로 변경.
- [x] R13-B — #13 요구사항4 — 확정된 해석 A+B 병행 완료. 팝업→메인과 고정 원 배치의
      중복 비례스케일 공식을 `_scale_circles()`로 통합하고 두 단계 연속 스케일 회귀 테스트 통과.
      **2026-08-30 정정** — 통합 당시엔 "팝업→메인 라운드트립"과 "배치 적용
      (`_on_batch_process`)" 두 경로가 `_scale_circles()`를 공유했으나, 오프라인 팝업
      기능 삭제로 라운드트립 경로 자체가 없어짐 — 현재는 배치 적용 한 경로만
      `_scale_circles()`를 사용한다. 헬퍼 자체와 그 테스트(`tests/test_zone_github_13_14.py`)는
      계속 유효하므로 삭제하지 않음.

### 오프라인 원 검출 테스트 기능 삭제(2026-08-30 요청)

기획 완료: [docs/specs/zone-remove-offline-test-and-batch-apply-2026-08-30.md](specs/zone-remove-offline-test-and-batch-apply-2026-08-30.md).
사용자 요청 2건 — ① "지정된 존을 모든 이미지에 일괄 적용할 수 있는 버튼" ② "오프라인
원 검출 인식 기능 삭제".

- **요청1 판단: 신규 기능 아님** — `_chk_apply_all`+`_btn_batch`+`_on_batch_process()`의
  `apply_to_all` 분기가 이미 정확히 "기준 이미지의 원을 나머지 전체에 비례 스케일
  적용"을 수행 중임을 코드로 확인. 이 도구의 존재 이유(존별 결함 % 계산)상 원 배치가
  추론 결과 없이 단독으로 의미를 갖지 못해(퍼센티지를 낼 수 없음) "추론과 무관한 순수
  원 복사" 해석(b)은 채택하지 않음(YAGNI) — `decisions-needed.md` 등록 없이 발견성
  개선(체크박스/버튼 라벨을 사용자 원문 단어로 조정, `QGroupBox`로 시각적 그룹화,
  비활성 사유 상시 노출)만 권장.
- **요청2(오프라인 원 검출 테스트 삭제)**: `app/widgets/circle_detect_preview_dialog.py`
  파일 전체(184줄, 다른 곳에서 import하는 곳 없음 확인) + `zone_analysis_tab.py`의
  `self._btn_offline_test`/`_on_open_offline_test()`/`_apply_circles_from_popup()`
  (R3-5 라운드트립 구현, 유일한 호출부가 삭제 대상 슬롯이라 함께 죽은 코드가 됨)를
  삭제 대상으로 확정. **`_scale_circles()`(비례 스케일 공용 헬퍼, R13-B 산출물)는
  배치 적용 기능이 계속 쓰므로 삭제 금지** — 삭제 범위를 코드 근거로 정확히 구분함
  (스펙 문서 "삭제 범위" 절 참고).
- [x] 완료 — 구현+독립검증 통과(2026-08-30). `circle_detect_preview_dialog.py` 삭제,
      `_btn_offline_test`/`_on_open_offline_test()`/`_apply_circles_from_popup()` 삭제 후
      `app/`/`tests/` 전수 grep 0건 확인. `_chk_apply_all`+`_btn_batch`를
      `QGroupBox("존 일괄 적용")`으로 묶고 안내 라벨(`_lbl_batch_condition`) 추가.
      합성 이미지 2장(해상도 다름) + 더미 체크포인트로 `apply_to_all` 체크/해제 두
      분기 모두 실제 배치 처리 실행까지 재현해 `_scale_circles()` 비례 스케일과
      `ZoneBatchResultDialog` 결과 표시를 확인, 조건 미충족(이미지 1장/원 없음) 시
      버튼 비활성도 확인. `pytest tests/test_zone_github_13_14.py
      tests/test_zone_edit_toolbar.py`(14건) + `tests/` 전체(105건, `--basetemp` 지정
      환경 이슈 우회) 통과.

### 배치 모드 재설계(3모드) + 성능/CPU경고 개선 (2026-08-30 세션 요청)

기획 완료: [docs/specs/zone-analysis-tab-batch-modes-and-perf-2026-08-30.md](specs/zone-analysis-tab-batch-modes-and-perf-2026-08-30.md).
전제: R1~R4·R-A~R-C·R3-1~R3-5·GitHub #13/#14·오프라인 원 검출 삭제까지 전부 완료.
사용자 요청 2건 — 요청A: "Zone 결정 방법" 3모드(①일괄 적용 — 기존 구현 확인만 ②일괄
적용 후 수정 — 신규, 이미지 전환 시 자동 저장 ③장별 적용 — 신규, 이미지별 개별 편집
+ 자동 저장), 요청B: 세션 이슈 3건(①브러시 그리기 성능 병목 ②추론 결과 변경 후
이미지 전환 시 저장 불가 — 요청A로 통합 해결 ③CPU 빌드 추론 시 GPU 경고 누락).
- 코드 대조 결과 로드맵 서술과 실제 코드 일치 확인. 신규 발견: `_on_batch_process()`가
  캐시된 `self._results`를 조회하지 않고 매번 재추론 + 계산 결과를 캐시에 쓰지도
  않는 비효율(요청A 구현의 필수 선행 보강으로 편입).
- **판단(요청A 핵심)**: 신규 무거운 캐시 자료구조 없음 — `ZoneCanvas._push_undo()`가
  이미 쓰는 경량 스냅샷 dict(원 튜플/블랍id 집합/스트로크 좌표)를 그대로 JSON
  직렬화해 **이미지 파일 옆 사이드카**(`{stem}.zone.json`, 예: `7번.bmp` →
  `7번.zone.json`)로 영속화. `ZoneCanvas`에 `get_state()`/`set_state()` 신규 공개
  API만 추가(undo 복원 로직과 통합 리팩터링 권장). `zone_metrics.py`에
  `apply_manual_strokes()` 순수 함수 추출(현재 `ZoneCanvas` 인스턴스 메서드라 다른
  이미지의 캐시 상태엔 적용 불가). 기존 `_chk_apply_all` 체크박스는 3-way
  `QComboBox`로 완전 대체(확장 아님). 신규 파일 1개 `app/core/zone_state_store.py`
  (`annotation_store.py`와 동일한 "core 저장소 모듈" 관례, Qt 의존성 없음).
  자동 저장은 라벨링 탭(`annotation_canvas.py`)과 동일한 500ms 디바운스
  `QTimer` + 이미지 전환 시 동기 flush 패턴 재사용. 저장 실패(읽기 전용 폴더 등)는
  로그 기록 + 세션당 1회만 `QMessageBox`로 표면화(배치 처리 중 실패는 팝업 없이
  로그만, 수십 장 처리 도중 매번 팝업이 뜨는 것을 방지).
- **2026-08-30 사용자 결정 완료**: 저장 범위는 **디스크 영속화**(세션 메모리만으로는
  부족, 앱 재시작 후에도 남아야 함) — 최초 기획의 "세션 메모리 기본안" 제안은
  폐기, [docs/decisions-needed.md](decisions-needed.md)에 반영 완료.
- 라운드 분할(작게 쪼개고 의존관계 고려, 권장 순서 1→2→3):
  - [x] **R-ZONE-1** — 이슈1(성능): `paintEvent()`의 수동 스트로크 전체 재순회를
        rasterize-on-commit `QImage` 캐시로 교체(`annotation_canvas.py` 오버레이 캐시
        원칙 재사용). `app/widgets/zone_canvas.py` 단독. 구현 완료(2026-08-31,
        벤치마크 500스트로크×20스탬프 기준 29.6ms/frame -> 0.175ms/frame, 168.8배,
        픽셀 렌더링 결과 회귀 없음 확인) — `docs/agents/implementation-log.md` 참고.
        **검증 통과(2026-08-31)** — 독립 재측정(300스트로크×15스탬프)에서도
        224.6배 개선 재확인, undo/타겟전환/회귀 전부 정상.
        `docs/agents/verification-log.md` 참고.
  - [x] **R-ZONE-2** — 이슈3(CPU 경고 누락): `prompt_gpu_availability()`를 `_on_run()`/
        `_on_batch_process()`에 추가(추론/학습/오토라벨링과 동일 패턴, 신규 로직 없음).
        `app/tabs/zone_analysis_tab.py` 단독. 구현 완료(2026-08-31),
        `docs/agents/implementation-log.md` 참고. **검증 통과(2026-08-31)** —
        단일 추론/배치처리 둘 다 취소·진행 실동작 확인,
        `docs/agents/verification-log.md` 참고.
  - [x] **R-ZONE-3** — 요청A(3모드+디스크 자동저장) + 이슈2(통합 해결, 최대 스코프):
        신규 `app/core/zone_state_store.py`(사이드카 JSON, `sidecar_path`/`save_state`/
        `load_state`, self-check 포함) + `ZoneCanvas.get_state`/`set_state`(`undo()`를
        `set_state()` 호출로 리팩터링해 복원 로직 중복 제거) +
        `zone_metrics.apply_manual_strokes()` 순수 함수 추출(`ZoneCanvas.apply_manual_strokes()`는
        얇은 래퍼로 변경) + `_chk_apply_all` 체크박스를 3-way `_mode_combo`(일괄 적용/일괄
        적용 후 수정/장별 적용)로 완전 대체 + `_save_timer`(500ms 디바운스)/`_flush_state()`
        (원편집/블랍삭제/브러시스트로크 3개 시그널 전부 배선) + `_on_list_image_selected()`
        보강(전환 전 동기 flush → 이미지 로드 → 타겟클래스 구성 → 사이드카 있으면
        `set_state()`, 없으면 `clear_circles()`). GitHub #32에서 배치 전체를 전용 QThread로
        이동하고 `prepare_inference()` 1회 재사용, 배치 전용 `InferenceResult` 즉시 해제,
        세 모드 모두 원자적 circles 사이드카 저장으로 변경했다. 기존 존이 있으면
        전체 대체/존 없는 이미지만/취소를 선택하며, 기존 수동 편집은 보존한다.
        구현 완료(2026-08-31), `docs/agents/implementation-log.md` 참고.
        `pytest tests/test_zone_github_13_14.py tests/test_zone_edit_toolbar.py
        tests/test_zone_state_persistence.py`(신규, 사이드카 디스크 왕복 + 3모드 분기
        통합 검증) 16건 통과, `zone_state_store.py`/`zone_metrics.py` self-check 통과.
        GitHub #32 및 BUG-027 구현 후 zone 관련 4파일 **19건 통과**.
        **검증 통과(2026-08-31)** — 실제 GUI 이벤트 루프/진행 창/취소 후 재실행,
        20MP 상당 5장 메모리 계측, 세 충돌 선택지, 상태 보존, BUG-027과 전체 회귀를
        검증 에이전트가 독립 확인. `docs/agents/verification-log.md` 참고.

### 블랍 클릭 선택 + 편집 구조 감사 + Excel 확장 (2026-08-31 요청)

기획 완료: [docs/specs/zone-blob-select-and-export-2026-08-31.md](specs/zone-blob-select-and-export-2026-08-31.md).
전제: R1~R4·R-A~R-C·R3-1~R3-5·GitHub #13/14·오프라인 팝업 삭제·배치모드 3종·GitHub #32
전부 완료. 사용자 요청 4건 — ① 추론 탭에서 블랍 클릭 선택 ② Zone 편집 도구가 라벨링
탭과 동등한 수정 가능 구조인지 확인 ③ Excel 내보내기에 zone별 blob 크기+AI score 추가
④ 사람이 수동 편집한 영역은 blob 평균값으로 대체해 내보내기(③④는 같은 파일이라 한
라운드로 묶음). 3개 라운드로 분할, R1/R3는 파일이 겹치지 않아 병렬 구현 가능.

- [ ] **R1 — 추론 탭 블랍 클릭 선택**(`app/widgets/overlay_viewer.py`,
      `app/core/inference_engine.py`, `app/tabs/inference_tab.py`). `OverlayViewer`에
      클릭(드래그와 구분, 4px 이내 이동만 클릭 판정)-vs-팬 구분 + `pixmap_clicked`
      시그널 + `set_highlight_rect()` 신설. `inference_engine.blob_at(result, x, y)`
      순수 함수 신설(filtered class_map을 동일 클래스로 재라벨링 → 로컬 라벨 순서가
      `result.blobs`(같은 class_id 필터) 순서와 1:1 대응함을 이용, 신규 매칭 구조
      불필요). 추론 탭에 클릭→하이라이트+통계 라벨 배선, 이미지전환/재추론/threshold
      변경 시 선택 해제. 범위는 "선택"까지(삭제 등 편집 비연계, 원문 그대로). `Zone
      탭`(`OverlayViewer` 서브클래스인 `ZoneCanvas`)은 원편집 모드에서 `super()`를
      호출하지 않아 회귀 없음을 코드로 확인 완료(검증 라운드에서 실측 재확인 필요).
      **주요 기능 추가로 분류 — 골든패스 검증 필요.**
- [x] **R2 — Zone 편집 도구 = 라벨링 탭과 동등한 구조인지 감사** — **격차 없음,
      구현 불필요.** 배타적 `QToolBar`(Zone 탭은 명시적 `QActionGroup`까지 씀),
      LIFO Undo(redo는 양쪽 다 없음 — 동등), `Ctrl+Z`, 디스크 자동저장(디바운스+전환
      시 flush)까지 구조적으로 동일 패턴임을 코드 대조로 확인. Zone 탭 쪽이 Undo
      캡 없음(경량 스냅샷 설계)·저장 실패 알림이 더 명시적이라는 점에서 사소하게
      더 나은 지점도 있음. 상세 비교표는 스펙 문서 "R2" 절 참고.
- [ ] **R3 — Excel 확장: zone별 blob 크기+AI score, 수동편집 영역은 blob 평균으로
      대체**(`app/core/zone_metrics.py`, `app/tabs/zone_analysis_tab.py`,
      `app/widgets/zone_batch_result_dialog.py`). "blob" 정의는 Zone 탭이 이미 쓰는
      4-connectivity(`compute_blob_labels`, 화면에서 편집하는 blob과 동일 정체성)로
      통일 — `inference_engine.BlobStat`(8-connectivity)은 재사용하지 않음. AI 점수는
      `ai_mask`(모델 예측+threshold+블랍삭제 반영, 수동 스트로크 반영 **전**) 교집합
      픽셀만으로 평균 내고, blob의 "모양"은 `final_mask`(수동 스트로크까지 반영) 기준 —
      사람이 브러시로 새로 그린 픽셀은 자동으로 AI 점수 평균 계산에서 빠지고 그 blob
      전체의 원래 모델 예측 부분 평균이 대표값이 되는 방식으로 "blob 평균값 대체"를
      구현(픽셀별 임의 보간 없음). 100% 수동 blob(원래 모델 예측 픽셀 없음)은 AI
      점수 `N/A`. zone 배정은 blob centroid가 속한 `Zone.mask`로 결정(신규 기하 함수
      불필요, 기존 `Zone` 데이터 재사용). `compute_blob_labels()`가 기존에 버리던
      centroid를 반환하도록 시그니처 확장(3-tuple) — 기존 호출부 2곳(`zone_metrics.py`
      self-check, `zone_analysis_tab.py` `_on_target_changed`/`_ZoneBatchWorker`)
      동시 수정 필요. `export_zone_percentages_to_excel()`에 선택 인자 `blob_rows`
      추가(하위 호환, `None`이면 기존과 완전히 동일한 2-시트 출력) — 신규 3번째 시트
      `"zone_blobs"`. 단일 이미지 export(`_on_export_single`)와 배치 export
      (`_ZoneBatchWorker`→`ZoneBatchResultDialog`) 양쪽 다 적용. 온스크린 미리보기
      Long/Wide 탭에 3번째 blob 탭 추가는 범위 밖(YAGNI, "excel로 내보낼 때"까지가
      요청 범위). **주요 기능 추가로 분류 — xlsx 재오픈 오라클 대조 검증 필요.**

### 편집 도구 UX 개선 6건 + 브러시 버그 조사 (2026-09-01 요청, v1.5.0 예정)

기획 완료: [docs/specs/zone-edit-ux-and-brush-fix-2026-09-01.md](specs/zone-edit-ux-and-brush-fix-2026-09-01.md).
사용자 요청 6건 — ① 브러시 그리기(수동 추가)를 추론 결과와 다른 **파란색**으로 표시
② 브러시 지우기를 라벨링 탭처럼 **연한 회색**으로 표시 + 실제로 추론 블랍을 지움
③ 브러시로 지우기가 브러시로 그린 영역도 지울 수 있어야 함 ④ 블랍(AI+브러시 둘 다)을
클릭으로 선택 ⑤ 도구 버튼 재클릭 시 토글 비활성화(기본=원편집 모드 복귀) ⑥(버그) 자동
검출 이후 브러시로 결과를 조정하지 못함. 코드 대상은 `app/widgets/zone_canvas.py`/
`app/tabs/zone_analysis_tab.py` 둘뿐, 신규 파일 없음.

- **감사 결과 — 요청②③은 이미 완전히 동작**: `zone_metrics.apply_manual_strokes()`가
  last-write-wins로 `final_mask`를 실계산(존 퍼센티지·Excel blob)에 이미 반영 중 —
  색상만 바꾸면 됨.
- [x] R1(①②③) — `zone_canvas.py` 색상 상수 `_COLOR_DRAW`(#60a5fa 파랑, 앱 표준 accent
      재사용)/`_COLOR_ERASE`(#9ca3af 회색, 라벨링 탭 지우개 색 재사용) 신설 + 2개
      사용처(`_rasterize_stroke`/`_paint_erase_preview`) 교체. 최저 리스크. — **2026-10-01
      리더 확인: 코드에 이미 구현돼 있었음**(`zone_canvas.py:55-56`), 체크박스만 누락.
      GitHub #22/#16(2026-09-23)과 동일 패턴 — 존 분석 탭 전면 재설계 기획(계획 에이전트)이
      발견, 상세는 `docs/specs/zone-tab-redesign-2026-10-01.md` 0절.
- [ ] R2(⑤) — `zone_analysis_tab.py` 단독. `_on_edit_tool_changed()`에 "같은 액션
      재클릭 감지"(`self._active_tool_action` 추적) 추가, 기본 모드 = 원편집(circle,
      기존 리셋 관례 3곳과 동일).
- [x] R3(④) — `zone_canvas.py`(신규 시그널 `blob_clicked`+`highlight_blob_bbox()`) +
      `zone_analysis_tab.py`(신규 슬롯, `zone_metrics.compute_blob_labels`/
      `zone_blob_stats`(R3 Excel 라운드에서 이미 구현된 함수) 재사용, 신규 core 함수
      없음). 설계 판단: "선택"과 "삭제"를 분리(클릭=하이라이트+정보표시만, 삭제는
      기존 blob_delete 모드 그대로) — 오늘 이미 구현된 추론 탭 블랍 클릭 패턴과 동일
      철학, blob 정체성은 4-connectivity `final_mask` 기준이라 AI+브러시 블랍이 자동
      으로 둘 다 포함됨. **주요 기능 추가로 분류 — 골든패스 검증 필요.** — **2026-10-01
      리더 확인: 코드에 이미 구현돼 있었음**(`_on_canvas_blob_clicked()`/`blob_clicked`
      시그널 배선, `zone_analysis_tab.py` 492행대), 체크박스만 누락. R1과 동일 발견 경위.
- [ ] R4(⑥ 버그) — **정적 감사로 단일 원인 확정 실패**(실행 도구 미지급, 순수 코드
      추적만 수행). 모드 상태머신/자동검출 부작용/브러시 활성화 조건/스트로크→퍼센티지
      반영 경로 4갈래를 전수 추적했으나 결함 없음. 유일한 후보(확신 낮음): AI가 타겟
      클래스를 0픽셀 검출한 이미지에서 원 자동검출 버튼(`_btn_detect`)은 계속 활성인데
      브러시 3개 액션은 비활성 상태로 남는 표면적 불일치(`_setup_target_classes()`
      `ids` 빈 분기). **구현 착수 전 실제 GUI 재현이 선행 조건** — 재현되면 위 후보
      검증 후 최소 수정, 재현 안 되면 QA.md에 "재현 불가"로 기록하고 종료(억지 수정
      금지).
- 실행 순서: R1(최우선) → R2(R1과 파일 달라 병렬 가능) → R3(R1/R2 이후, 같은 파일들
  손대는 diff 단순화 목적) → R4(독립적으로 아무 때나, 코드수정 필요 여부 자체가
  불확실). **리더 메모**: 실제 구현 착수는 GitHub #32(배치 병목) 검증·push 완료 후로
  순서 조정 예정(같은 두 파일 근처를 동시에 건드리는 작업 충돌 방지).
- 결정 대기 없음 — 설계 판단(요청4 선택-vs-삭제 분리, 요청5 기본모드) 전부 기존 코드
  관례 근거로 직접 결정. 요청6은 "결정"이 아니라 "라이브 재현 필요"라 결정대기 목록
  대상 아님(GitHub #9/#16 라운드와 동일 처리).

### 전면 재설계 — "상/하부 분석" 명칭 변경 + 워크플로우 재편 (2026-10-01 요청)

기획 완료: [docs/specs/zone-tab-redesign-2026-10-01.md](specs/zone-tab-redesign-2026-10-01.md).
사용자 요청 — 탭 명칭을 "상/하부 분석"으로 변경 + 탭 순서를 맨 앞으로 + 체크포인트 자동
선택(추론 탭 선택값 승계) + 추론 방식 sliding window 고정(선택 UI 제거) + 이미지 업로드
append/개별삭제 + 영역(zone) 레시피 저장·불러오기(팝업+최근목록) + 수동 원 편집(방향키
이동/휠 지름조절/정렬버튼) + 추론 결과 보정(라벨링 탭과 동등, 감사 결과 이미 충족
확인) + 결과 분석 테이블(최대 blob 픽셀수 컬럼 + Excel/클립보드) + 체크포인트 파일명에
학습 시작 날짜 포함.

- **코드 조사로 발견한 숨은 결함 1건(번들 수정 대상)**: 단일 이미지 추론 경로
  (`_ZoneInferenceWorker`)만 sliding window 선택을 반영하고, **배치 처리 경로
  (`_ZoneBatchWorker.run()`)는 선택과 무관하게 항상 `engine.run()`(resize 방식)만
  호출**하고 있었음 — sliding window 고정 작업에 함께 수정.
- **활성화 조건 재설계**: 자동 원 검출(`_btn_detect`)이 "추론 완료 후"에만 활성화되던
  기존 UX 제약은 실제 기술적 의존관계가 아님을 코드로 확인(`detect_circles()`는 원본
  이미지만 읽고 추론 결과를 참조하지 않음) — 사용자가 요청한 "영역 설정 → 추론 실행"
  순서와 맞춰 이미지 로드 직후 자동검출/원편집을 활성화하도록 재설계(브러시 계열
  3개 도구는 블랍 마스크에 진짜 의존하므로 추론 후 활성화 유지).
- **레시피 저장**: `data/zone_recipes/{이름}.json`(circles + ref_size, 완전 독립 원칙에
  맞춰 프로젝트 시스템 미사용), "최근" 판정은 파일 mtime 재사용(별도 최근목록 저장
  안 함, YAGNI). 일괄 적용 전용 팝업(`zone_recipe_dialog.py` 신규, 2026-08-30 삭제된
  오프라인 원 검출 팝업과 동일 골격 재사용)에서 원이 없으면 "메인 탭에 적용" 버튼
  자체가 비활성화되어 "영역 미설정 시 진행 불가"를 구현.
- **결과 분석**: 기존 `ZoneBatchResultDialog`/`export_zone_percentages_to_excel()`을
  확장(열 추가 + 클립보드 복사 버튼)하고 단일 이미지 내보내기도 동일 다이얼로그를
  재사용하도록 통합(중복 코드 경로 제거). mm 환산은 사용자가 계수 미제공 상태라
  이번엔 만들지 않음 — `docs/decisions-needed.md` 참고 기록.
- **감사 결과 — 신규 구현 불필요**: "추론 결과 보정(라벨링 탭과 동등한 도구)"은
  2026-08-31 R2 감사("격차 없음")와 이번 재확인으로 이미 완전히 동작 중임을 확인
  (브러시 그리기/지우기 → `apply_manual_strokes()` → 사이드카 자동저장 → 모든 통계가
  최신 보정값 기준). 코드 변경 없음, 검증만 필요.
- 실행 순서(파일 겹침 기준, 스펙 "11. 실행 순서 제안" 절): A(탭순서+탭명+체크포인트
  날짜, 독립) → B(체크포인트 자동선택) → C(sliding window 고정+배치버그수정) →
  D(이미지 리스트 append+삭제) → E(레시피+수동편집, 최대 스코프) → F(결과 분석
  테이블, E 이후 권장). 8(보정 도구)는 검증 전용, 코드 변경 없음.
- [x] 라운드 A — 탭 순서/탭명/체크포인트 날짜(`main_window.py`/`i18n.py`/`trainer.py`)
      — 구현 완료, 커밋 `4477bc3`. **검증 완료(2026-10-01, verifier)** — 탭 순서
      [상/하부 분석, 라벨링, 학습, 추론, 모델] 및 탭명 "상/하부 분석" 실측 확인,
      체크포인트 파일명에 학습 시작일(YYYYMMDD) 포함 실측 확인.
- [x] 라운드 B — 체크포인트 자동 선택(`inference_tab.py`/`zone_analysis_tab.py`/
      `main_window.py`) — 구현 완료, 커밋 `68de90f`. **검증 완료(2026-10-01,
      verifier)** — 추론 탭 선택값이 Zone 탭 전환 시 반영되고, 수동 재선택 후엔
      탭을 오가도 덮어써지지 않는 멱등 동작 실측 확인. 단, 앱 기동 직후(탭
      전환을 한 번도 하지 않은 상태)에는 반영되지 않는 좁은 엣지케이스를 발견해
      QA.md BUG-035(P3)로 등록(탭 전환 1회만 하면 정상 동작, 데이터 손실·크래시
      없음).
- [x] 라운드 C — sliding window 고정 + 배치 처리 숨은 버그 수정(`zone_analysis_tab.py`)
      — 구현 완료, 커밋 `222c40d`. **검증 완료(2026-10-01, verifier)** —
      `engine.run`/`engine.run_sliding_window` 호출을 몽키패치로 추적해 단일
      이미지·배치 처리 둘 다 `run_sliding_window`만 호출하고 `run()`(resize)은
      전혀 호출되지 않음을 실측 확인(배치 숨은 버그 수정 확인). 추론 방식 선택
      UI(resize/sliding window 콤보박스)도 완전히 제거됨 확인.
- [x] 라운드 D — 이미지 리스트 append + 개별 삭제(`inference_image_list.py`/
      `zone_analysis_tab.py`, 추론 탭 회귀 확인) — 구현 완료, 커밋 `00a4c22`.
      **검증 완료(2026-10-01, verifier)** — 폴더 열기 후 이미지 열기로 추가해도
      기존 목록 유지(중복은 자동 제거), 컨텍스트메뉴/선택 기반 "목록에서 제거"가
      파일은 보존한 채 목록에서만 빠짐을 실측 확인. 추론 탭도 동일 위젯 공유라
      회귀 확인(정상).
- [x] 라운드 E — 레시피(팝업+저장/불러오기) + 수동 원 편집(방향키/휠/정렬) — **주요
      기능 추가로 분류, 골든패스 검증 필요**(`zone_canvas.py`, 신규
      `zone_recipe_dialog.py`/`zone_recipe_store.py`, `zone_analysis_tab.py`)
      — 구현 완료, 커밋 `3d363e7`. **독립 검증 완료(2026-10-01, verifier)** —
      이미지 로드 직후(추론 전) 자동검출/원편집 버튼 활성화, 레시피 팝업의
      "메인 탭에 적용" 버튼이 원 0개일 때 비활성(게이트) 확인, 레시피 저장 →
      팝업 재오픈 시 자동 로드 → "메인 탭에 적용" 전체 `dialog.exec()` 라운드트립
      실측 확인. 캔버스에서 원 선택 후 방향키 1px/Shift+방향키 10px 이동, 마우스
      휠 ±5px/Shift+휠 ±20px 반지름(지름) 변경, "정렬(중심맞추기)" 버튼으로 평균
      중심 수렴 전부 실제 `QTest`/합성 이벤트로 확인. 영역 없이 추론 실행 시도 →
      확인 팝업 게이트도 확인.
- [x] 라운드 F — 결과 분석 테이블(최대 blob 픽셀수 + 그룹화 + 필터 바 + 클립보드
      복사, E 이후) (`zone_metrics.py`/`zone_batch_result_dialog.py`/
      `zone_analysis_tab.py`) — 구현 완료, 커밋 `f850e21`, 전체 테스트 153건
      통과. **독립 검증 완료(2026-10-01, verifier)** — 실제 배치 추론 결과(3개
      이미지 x 3개 존, blob 114개)로 Long 탭 이미지명 셀 `setSpan` 그룹화,
      이미지명 검색/존 다중토글 필터+초기화, "클립보드로 복사" TSV 출력, Excel
      내보내기 3시트(`zones`/`zones_wide`/`zone_blobs`) + "최대 blob 픽셀수" 열
      전부 실측 확인.
- A~F 전 라운드 구현 완료 + **독립 검증 전부 통과**(8번 보정 도구 포함 — 브러시
  그리기로 타겟 마스크 변경 → 사이드카 저장 → 이미지 재로드 시 복원까지 실측
  확인). 라벨링 탭 골든패스(이미지 로드→브러시 라벨링→저장) 및 추론 탭의 신규
  "목록에서 제거" 컨텍스트메뉴 회귀도 확인(이상 없음). 발견된 유일한 이슈는
  QA.md BUG-035(P3, 앱 기동 직후 탭 전환 전 체크포인트 미반영) — 상세는 위 라운드
  B 항목 참고. 상세 로그: `docs/agents/verification-log.md` 2026-10-01 항목.
- 결정 대기 없음(레시피 저장위치/영문 탭명은 기획이 저위험 기본값으로 직접 결정,
  mm 환산은 사용자가 이미 방향을 정함 — `decisions-needed.md`에 참고 기록만 추가).
- [x] Artifact 비주얼 조정(2026-10-02, 기능 변경 없는 순수 UI 조정) — 확정 Artifact
  목업과 실제 코드 불일치 9개 항목 조정: 7단계 진행 안내 스텝 인디케이터 신설
  (`zone_step_indicator.py`), 체크포인트 바/편집 툴바 위치/좌측 패널 헤더/우측 존
  비율 바 카드형 Artifact 스타일 적용, 레시피·결과 분석 팝업 스타일 정비,
  배치 진행 팝업 ETA 표시, `InferenceImageList` 상시 삭제(×) 아이콘 추가(추론 탭
  공유). 스펙: `docs/specs/zone-tab-ui-reconciliation-2026-10-02.md`. 구현 커밋
  `59e136b`~`69327ae`. **독립 검증 완료(2026-10-02, verifier)** — 스펙 9개 항목
  전부 코드 대조로 일치 확인, 스텝 인디케이터 `_compute_step_state()`가 원 편집
  (`circles_changed`)을 ③ 영역 설정에만 반영하고 ⑥ 결과 보정(`blob_deleted`/
  `erase_changed`)과 분리돼 있음을 코드·신규 테스트 4건으로 확인, `pytest tests/`
  157건 통과(offscreen), `python main.py` offscreen 기동 정상(시작 로그의 cp949
  `Logging error`는 `app/core/device_info.py` 기존 이슈로 이번 커밋 범위 밖임을
  diff로 확인), `InferenceImageList` 2컬럼 삭제 아이콘 리팩터링이 추론 탭에서도
  회귀 없음(공유 위젯, `inference_tab.py`는 내부 구현에 의존하지 않음) 확인.
  발견된 문제 없음. 상세 로그: `docs/agents/verification-log.md` 2026-10-02 항목.

### 실사용 피드백 8건 (2026-10-03 접수)

기획 완료: [docs/specs/zone-tab-fixes-2026-10-03.md](specs/zone-tab-fixes-2026-10-03.md).
사용자가 2026-10-01/02 전면 재설계·UI 조정 이후 실사용 중 발견한 문제/요청 8건
(1~4번 1차 접수, 5~8번 같은 날 기획 진행 중 추가 접수). 전부 코드 근거로 원인/설계
확정, 결정 대기 없음 — 구현 바로 가능(1번만 재현 전제, 확신은 높음).

- [x] **1(버그, 최우선)** — "일괄 적용" 모드가 전체 이미지에 반영 안 됨. 근본원인
      확정: `_on_batch_image_inferred()`가 사이드카(`zstate`)에는 정상 저장하지만
      `self._results[path] = result`를 빠뜨려, 배치 처리 후 다른 이미지로 전환하면
      `_last_result`가 `None`으로 남아 우측 "존별 비율" 패널과 AI 블랍 오버레이가
      복원되지 않음(원 자체는 사이드카로 정상 복원되지만 퍼센티지/오버레이가 비어
      사용자에게 "현재 이미지만 적용됨"으로 보임). 데이터 손실은 없음(Excel/사이드카는
      전부 정상). "빈 선택=전체" 배치 대상 관례(`InferenceImageList.selected_paths()`)
      자체는 이미 올바르게 동작 중이라 선택 범위 문제는 기각. 수정은 한 줄 추가
      (`self._results[path] = result`).
- [x] **2** — 이미지 목록 상시 삭제(×) 아이콘 되돌리기(2026-10-02 조정분 원복).
      `InferenceImageList`를 2컬럼→1컬럼으로 되돌리고 `_attach_delete_icon()`(+
      호출 4곳) 제거. 우클릭 "목록에서 제거"·Delete 키 단축키는 그대로 유지(이미
      독립 구현돼 있어 영향 없음). 추론 탭과 공유 위젯이라 양쪽 확인 필요.
- [x] **3** — 추론 실행(메인 "▶ 전체 추론 실행") 인라인 진행바에 %/예상시간 없음.
      일괄 처리(`_on_batch_process`)의 모달 진행창은 2026-10-02에 이미 ETA 구현
      완료 상태(회귀 아님) — 사용자가 말한 건 별도 경로인 인라인 `QProgressBar`
      (`_on_run()`). 모달 전환은 과설계로 판단, 기존 배치 경로와 동일한
      `QElapsedTimer` 패턴을 인라인 바 포맷(%p%)+ETA에 재사용하는 경량 수정 제안.
      110px 고정폭 제약으로 ETA를 툴팁으로 둘지 바 폭을 넓힐지는 디자인 확인 필요.
- [x] **4** — 우측 존별 비율 패널에 "최대 blob 픽셀수" 추가. 기존
      `zone_metrics.max_blob_pixels_by_zone()`/`_compute_zone_blob_rows()` 재사용,
      신규 core 함수 불필요. `_make_zone_row_widget()`에 한 줄 추가 + 행
      `sizeHint` 높이 조정(40→약 56, 디자인 최종 확인). "등등" 추가 지표는
      `docs/decisions-needed.md`에 참고 기록만(결정 대기 아님).
- [x] **5** — 레시피 등록 시 존별 이름 사용자 지정. `zone_canvas.py` 원 편집
      우클릭 메뉴("지름 변경..."과 동일 패턴)에 "이름 변경..." 1개만 추가 —
      메인 탭과 레시피 다이얼로그가 같은 `ZoneCanvas`를 임베딩하므로 한 곳
      수정으로 양쪽 다 지원됨(다이얼로그 전용 리스트 UI 불필요). `_CircleItem`/
      `Circle`에 `name: str | None = None` 추가, `get_circles()`/
      `circles_with_ids()`/`get_state()`/`scale_circles()`를 `*rest` 패턴으로
      일반화(기존 3·4요소 호출부 전부 역호환). `zone_recipe_store.py`/
      `zone_state_store.py`는 이미 스키마 비의존이라 **변경 불필요**. "바깥쪽"
      존은 특정 원에 귀속되지 않아 이름 커스터마이즈 범위 밖(YAGNI). 필수 동반
      수정: `pivot_wide_format()`/필터 바의 `set()` 기반 동점 처리가 해시
      랜덤화로 비결정적이던 것을 첫 등장 순서 보존으로 교체(커스텀 이름 2개
      이상이 같은 정렬 버킷에 들어갈 때 드러나는 실제 버그, 기본 케이스 회귀
      없음 확인됨). 중심/바깥쪽 존을 커스텀 이름으로 바꾸면 열 순서가 미관상
      흔들릴 수 있는 점은 알려진 한계로 수용(데이터 정확성에는 무영향).
- [x] **6** — 원 지름 조절을 Alt+휠로, 기본 휠은 항상 줌으로. `zone_canvas.py`
      `wheelEvent()`의 조건이 뒤집혀 있어(원 선택 시 휠=항상 반지름 조절, 줌
      불가) `Qt.KeyboardModifier.AltModifier` 체크 추가로 반전(Alt+휠=조절,
      Alt+Shift+휠=큰걸음, Alt 없으면 항상 줌). 캔버스 헤더에 상시 노출 캡션
      1줄("원 선택 후 휠: 줌 · Alt+휠: 지름 조절") 추가(조건부 표시보다 저비용).
- [x] **7** — 원 목록 패널(`_circle_list`)에서도 삭제 가능하게. 삭제 로직
      (`ZoneCanvas.remove_selected()`)은 이미 공개 메서드로 존재(캔버스
      키보드/우클릭 메뉴에서 이미 사용 중) — 리스트에 우클릭 "삭제" 컨텍스트
      메뉴만 추가해 재사용(2번에서 막 되돌린 "상시 아이콘" 패턴 반복 금지,
      신규 삭제 로직 없음).
- [x] 1~7 구현+실 GUI 골든패스 검증 통과(2026-10-03, verifier) — 재검증 불필요.
- [x] **8.** 결과 분석에서 전체 이미지를 한 번에 보기 + 정렬. 현재 진입점은
      "현재 이미지 1장"/"방금 배치 1회분" 2개뿐 — "전체 결과 보기" 버튼 신설.
      **제약 명시**: `InferenceResult`는 세션 메모리(`self._results`)에만 있고
      디스크에 영구 저장되지 않아, 이번 세션에서 이미 추론한 이미지만 집계
      가능(미추론 이미지는 제외 + 안내 팝업, 자동 재추론 트리거 없음 — YAGNI).
      `_on_batch_image_inferred()`의 zone 계산 핵심을 side-effect 없는 순수
      함수(`_compute_zone_rows()`)로 추출해 배치 처리/전체 보기 공유. 정렬은
      Long 탭(이미지 그룹화 `setSpan()`)과 충돌하므로 **Wide 탭에만**
      `setSortingEnabled(True)` 적용(기본안 a, Long 탭 정렬은 과설계로 보류) —
      사용자가 Long 탭 정렬을 실제로 원했는지는 디자인 확인 필요. 필터는 기존
      `ZoneBatchResultDialog`의 검색+존 토글 바를 그대로 재사용(신규 UI 없음,
      같은 다이얼로그를 재사용하므로 자동 적용됨). **2026-10-03 verifier 발견**:
      비활성 이미지의 사이드카 circles(5-튜플 `(id,cx,cy,r,name)`)를
      `_compute_zone_rows()`(4-튜플 `(cx,cy,r,name)` 기대)에 그대로 넘겨 언패킹이
      어긋나 zone 이름 자리에 float가 들어가고 `zone_name_sort_key()`에서
      `TypeError`로 **다이얼로그 생성 자체가 크래시**했던 BUG-036(P0, Closed) — 비활성 이미지 분기에서 사이드카 circles를 `c[1:]`로 슬라이스해 id를 제거하는 방식으로 **해결됨**(커밋 `e4f4252`, 2026-10-02 독립 재검증 통과, 1~8 전체 라운드 완료).
- 실행 순서: 1(최우선, 독립, 8번이 의존) → 2(병렬 가능) → 6(독립, 작고 쉬움) →
  5(6과 같은 파일 `zone_canvas.py`라 순차) → 3 → 7(5 이후, 사이드패널 영역) →
  4(디자인 확인 후) → 8(마지막, 1·5번에 의존).
  디자인 영향: 2(레이아웃 축소, 저위험)·3(진행바 폭/ETA 표시 방식)·4(패널 행
  높이)·6(휠 힌트 캡션 문구/위치, 저위험)·8(Long 탭 정렬 여부 재확인, 버튼
  위치) — 구현 전 디자인 에이전트 확인 권장(리더 판단).

### 일괄 적용 응답없음 + 이미지 선택 딜레이 (2026-10-07 VOC)

기획 완료: [docs/specs/zone-batch-and-selection-responsiveness-2026-10-07.md](specs/zone-batch-and-selection-responsiveness-2026-10-07.md).
사용자 VOC: "영역 지정 후 일괄 적용 시 응답없음이 간헐적으로 발생하고, 이미지
선택할 때마다 딜레이가 있다." 둘 다 `app/tabs/zone_analysis_tab.py` 안의 서로 다른
함수 영역 문제. 코드(`engine.refilter`/`_compute_blobs_and_filter`/
`compute_blob_labels`) + 기존 실측 스펙(GH#32, R-ZONE-3)을 대조해 근거 확정, 결정
대기 없음(스레딩 안전성은 QA.md BUG-030 전문 재확인으로 직접 판단 — 스파이크
불필요: 라이브러리 선택 문제가 아니라 기존에 이미 격리 실험으로 확정된 트리거
조건의 적용 범위를 코드로 재확인하는 문제).

- [x] **R-PERF-1 (선택 딜레이)** — 검증 PASS(2026-10-07): 캐시 적중 시 refilter와 blob 재계산이 0회로 확인됨. 선택 지연은 2048px 330→164ms, 5472px 1.7→0.92s로 줄었다. 잔여 지연은 QA BUG-040(P3), 캐시 메모리 상한 문제는 BUG-039(P2)로 등록. — 원인: 이미지 재클릭마다
      `_on_target_changed()`가 `engine.refilter()`(내부에서 원본 이미지 디스크
      재디코딩 + cv2 connected-components) + `compute_blob_labels()`(cv2
      connected-components 중복 호출)를 캐시 없이 매번 재계산. **방향: 캐싱**
      (스레딩 아님 — "계산 자체를 없애는 것"이 "비동기로 미루는 것"보다 근본적).
      `(target_cid, min_confidence, min_pixel_size)` 키로 이미지 경로별
      `_target_cache` 추가, 캐시 적중 시 refilter/compute_blob_labels 스킵. 영향:
      `__init__`/`_on_target_changed`/`_on_run`/`_on_images_removed`. 저위험(순수
      추가, 캐시 미스 시 기존 동작과 동일) — 먼저 진행.
- [x] **R-PERF-2 (배치 응답없음)** — 검증 PASS(2026-10-07): 응답없음 해소를 실측으로 확인했다(최대 블로킹 575→124ms). BUG-030 재발 없음. 취소 경로 회귀 BUG-037·BUG-038은 `a736334`로 수정됐고 독립 재검증에서 Closed를 확인했다. 남은 P3: BUG-041(취소 시 pending 리셋 범위 과다), BUG-042(진행 막대 역행). — 원인: `_ZoneBatchWorker`는 이미 BUG-030
      수정으로 CUDA 전용이나, 그 결과를 받는 메인 스레드 슬롯
      `_on_batch_image_inferred()`가 이미지 1장당 cv2 존·블랍 후처리(수백
      ms~1초+)를 동기로 수행해 그 구간만큼 메인 스레드가 블로킹됨. **방향:
      스레딩**(`QTimer.singleShot` 양보 방식은 기각 — 이미지 1장의 cv2 계산
      자체가 이미 단일 블로킹 단위라 사이에서만 양보해도 안의 블로킹은 그대로
      남음). QA.md BUG-030 전문 재확인 결과 트리거는 "CUDA와 cv2가 같은 스레드"일
      때만 발생 — cv2 전용 신규 QThread(`_ZoneBatchPostWorker`, 큐 기반
      producer-consumer)로 분리해도 BUG-030 트리거 조건을 만들지 않음(코드 근거로
      확정). GH#32 수용 기준("GUI 무응답 구간 200ms 이내")을 그대로 승계. 영향:
      신규 `_ZoneBatchPostWorker` 클래스, `_on_batch_process`/
      `_on_batch_image_inferred`→`_on_batch_row_computed`/`_on_batch_finished`.
      중간 위험(스레드 생명주기/취소/순서 보존 신규 검증 필요, BUG-030 재발 여부가
      핵심) — R-PERF-1 완료 후 착수(같은 파일, 병합 편의).
- 같은 파일(`zone_analysis_tab.py`)이라 실제 코드 병렬 작성은 비권장(diff
  충돌 위험) — 순차 진행(R-PERF-1 → R-PERF-2), 리뷰/승인까지는 병렬 가능.
- 검증: 스펙 문서 "검증 시나리오 체크리스트" 20개 항목(소량/대량 이미지,
  대/소 해상도, 배치 3모드 전부, 이미지 재선택 반복, 취소 버튼 타이밍 2종,
  **BUG-030 재발 여부 최우선 재확인**, 사이드카 순서/내용, 메모리 큐 깊이 관찰 등)
  — "여러 가지 테스트를 마친 다음 불편사항이 없도록" 사용자 요청 반영.
- [x] **배치 단순화 + 존 hidden/outer_name + 레시피 확장 + 결과 일괄 저장
      (2026-10-29 요청, zone-v1.11.0)** — 구현+독립검증 통과(골든패스 44/44
      PASS, 버그 없음), 커밋 `c85c947`~`cd6e39a`, 태그 `zone-v1.11.0`(push는
      사용자 확인 대기). 스펙: [docs/specs/zone-analysis-tab-batch-simplify-2026-10-29.md](specs/zone-analysis-tab-batch-simplify-2026-10-29.md).
      변경: ① 민감도 슬라이더+자동검출 버튼 삭제 ② 배치 모드(일괄적용/수정/장별
      개별검출) 3종 → "고정 배치" 하나로 단순화, 배치 적용에서 모델/체크포인트/
      추론 요구사항 완전 제거(`_ZoneBatchWorker` 삭제 → `_ZoneCircleLayoutWorker`),
      배치 완료 다이얼로그는 단순 확인 메시지로 교체 ③ 존별 비율 패널에서 존
      숨기기(비파괴, `drop_hidden()` 필터 — Excel 내보내기에서만 제외) + 이름
      변경(바깥쪽 "바깥쪽" 존 포함, 신규 `outer_name`) ④ 레시피에 `hidden`/
      `outer_name` 저장(이름은 이미 저장되고 있었음을 재확인), 저장 이름 기본값
      `{YYYYMMDD}_recipe`, 구버전 파일 역호환 폴백 ⑤ "결과보기" 버튼 아래
      "결과 이미지 일괄 저장"(세션 중 추론된 전체 이미지 오버레이 PNG 일괄 저장)
      신규.
- [x] **학습 탭 모델/DataLoader 고정 (2026-10-29 요청, zone-v1.12.0)** — 리더가
      직접 구현(소규모 변경, 서브에이전트 없이 처리) + 헤드리스 스모크 확인,
      커밋 완료, 태그 `zone-v1.12.0`. 학습 탭 "모델" 선택을 Attention U-Net
      고정으로 변경(콤보박스 제거, `FIXED_MODEL_SOURCE = "preset:attention_unet"`),
      DataLoader Workers를 0 고정(스핀박스 비활성화)으로 변경. main에는 반영하지
      않음(에디션 전용 고정값).

### "원 설정" 아키텍처 전환 + 레이아웃/성능 개선 (2026-10-30 요청)

기획 완료: [docs/specs/zone-analysis-tab-recipe-architecture-and-layout-2026-10-30.md](specs/zone-analysis-tab-recipe-architecture-and-layout-2026-10-30.md).
사용자 요청 8건(3번이 하위 3항목 포함해 실질 9개 변경 단위) — ① 체크포인트/
AI신뢰도/픽셀threshold/편집툴바 2행→1행 통합(BUG-021 재발 방지 압축 포함)
② 우측 원목록:존비율 패널 stretch 1:1→1:2 + 좌우 패널 폭 상한 완화 ③ 원
편집을 메인 캔버스에서 전부 제거하고 "원(Zone) 설정..." 모달을 유일한
편집 창구로 통합(핵심, 기존 설계 결정 2026-10-01 번복) + 일반 휠/Alt+휠
제거 + 모달 "적용" 시 레시피 저장 확인 팝업 신설 ④ 모달에서 링/중심부
영역을 직접 클릭해 이름변경(경계선만 클릭 가능한 현재 한계 보강) ⑤
"바깥쪽" 존을 화면/Excel/계산 전부에서 완전 제거(기존 설계 결정
2026-10-29 번복) ⑥ "전체 결과 보기"를 QThread 비동기로 전환 ⑦ BUG-040
잔여 지연(462ms) 추가 완화(원본 디코드+썸네일 캐시, detected_ids 캐시)
⑧ "현재 이미지만 추론" 버튼 신규.

- **핵심 발견 1(3번)**: 메인 캔버스의 "원편집(circle) 모드"는 드래그 편집과
  "드래그 없는 클릭 → 존/블랍 조회"를 겸하고 있어, 단순 비활성화가 아니라
  편집/조회 분리가 필요함을 확인(`zone_canvas.py` 마우스 핸들러).
- **핵심 발견 2(3번)**: "원(Zone) 설정..." 모달이 열릴 때 현재 화면의 실제
  원이 아니라 디스크의 최근 레시피를 불러오는 기존 동작이, 메인 캔버스
  편집 제거 후엔 실사용 흐름을 깨뜨림을 확인 — 모달이 현재 이미지의 기존
  원을 초기 상태로 받도록 하는 수정을 3번의 필수 동반 작업으로 포함.
- **핵심 발견(5번)**: `zone_blob_stats()`의 "미분류" 폴백이 기존엔 존들이
  전체 이미지를 파티션해 도달 불가능한 코드였으나, 바깥쪽 존 제거 후엔
  원 밖에 그려진 블랍이 자동으로 이 폴백에 떨어져 신규 로직 없이 자연스럽게
  처리됨을 확인.
- 실행 순서(의존관계): **5(바깥쪽 제거, 데이터모델 선행) → 3(아키텍처
  전환) → 4(직접 네이밍, 3 전제) / 6(비동기 전체보기) / 7(성능 캐싱) →
  1(레이아웃 병합) → 2(패널비율) / 8(현재이미지 버튼)**. 상세 근거는 스펙
  10절.
- [x] 5 — "바깥쪽" 존 완전 제거(`zone_metrics.py` 핵심 + `zone_canvas.py`/
      `zone_recipe_store.py`/`zone_state_store.py`/`zone_recipe_dialog.py`/
      `zone_analysis_tab.py` 호출부 전수) — 구현 완료(2026-10-30), **검증
      에이전트 확인 대기**.
- [x] 3 — 원 설정 아키텍처 전환(`zone_canvas.py` 편집/조회 분리
      `set_editing_enabled()` 역호환 플래그 + Alt+휠 완전 제거,
      `zone_recipe_dialog.py` 초기상태(현재 화면 원 우선, 없으면 최근
      레시피 폴백)+저장확인팝업 3갈래, `zone_analysis_tab.py` 배선 —
      `_act_circle`/`_btn_align` 제거, `_lbl_wheel_hint` 문구 교체) —
      구현 완료(2026-10-30). **주요 기능 추가로 분류, 검증 에이전트의
      실제 앱 구동 골든패스 확인 전까지 완료 아님**.
- [x] 4 — 모달 내 영역 직접 클릭 네이밍(`ZoneCanvas.zone_clicked` ->
      `ZoneRecipeDialog`가 선택 라벨+"이름 변경..." 버튼으로 노출, 기존
      `_prompt_name_change()` 재사용) — 구현 완료(2026-10-30), **검증
      에이전트 확인 대기**.
- [x] 6 — "전체 결과 보기" QThread 비동기화(`zone_analysis_tab.py` 신규
      워커 `_ZoneViewAllWorker` + `QProgressDialog.setMinimumDuration(400)`로
      "짧으면 안 보임" 네이티브 처리, `zone_batch_result_dialog.py`
      Long/Wide 탭 `setUpdatesEnabled(False)` 래핑) — 구현 완료(2026-10-30).
      합성 30장(900×900) 실측: 동기 for문 254.3ms → 워커 `.start()` 메인
      스레드 블로킹 0.0ms(전체 계산 264.0ms는 워커 스레드로 이동). **검증
      에이전트 확인 대기**.
- [x] 7 — BUG-040 잔여 지연 캐싱 2종 추가(`zone_analysis_tab.py`,
      `_preview_cache`/`_detected_ids_cache`) — 구현 완료(2026-10-30). 합성
      5472×3648 실측(해당 두 함수 직접 콜드/웜 비교): 디코드+썸네일
      228.8ms→0.0017ms, `np.unique` 110.1ms→0.0015ms — 두 구간 모두 사실상
      제거. 다만 462ms 중 남은 `_recompute_zones()`(~0.22s)는 범위 밖(스펙
      3번 항목)이라 손대지 않아 **부분 개선**(QA.md BUG-040 Open 유지) —
      **검증 에이전트 확인 대기**.
- [x] 1 — 체크포인트/AI신뢰도/픽셀threshold/편집툴바 1행 통합(BUG-021
      회귀 방지 압축 포함, 텍스트 라벨 전부 툴팁으로 이동, `lbl_ckpt` elide,
      `_lbl_model_info`는 성공 상태에서만 숨기고 상태점(●) 툴팁으로 흡수,
      편집 툴바를 캔버스 헤더에서 ckpt_card로 이전) — 구현 완료(2026-10-30).
      실측: `ZoneAnalysisTab().minimumSizeHint().width()` = 990px(≤1280
      통과, 폴백 압축 불필요). **검증 에이전트 확인 대기**.
- [x] 2 — 우측 패널 1:2 비율(`_zone_list` stretch=2) + 좌우 폭 상한 완화
      (`left`/`side` `setMaximumWidth` 제거, 하한만 유지) — 구현
      완료(2026-10-30). **검증 에이전트 확인 대기**.
- [x] 8 — "현재 이미지만 추론" 버튼 신규(`_btn_run_current`,
      `_run_inference(current_only)` 공유 헬퍼로 `_on_run()`과 동일 경로
      재사용, 재추론 대상 경로만 `_results`/`_target_cache`/
      `_detected_ids_cache`에서 선택적 evict — 다른 이미지 결과 보존 확인
      테스트 포함) — 구현 완료(2026-10-30). **검증 에이전트 확인 대기**.
- `docs/decisions-needed.md`에 1건 등록(메인 캔버스 일반 휠 완전 제거
  여부 — 기본 가정으로 구현 착수 가능, 디자인 검토 중 재확인 가능성).

### 레이아웃 미세조정 + 오버레이 토글 버튼 + 바깥쪽 클릭 선택해제 (2026-11-02 요청)

기획 완료: [docs/specs/zone-analysis-tab-layout-and-overlay-toggle-2026-11-02.md](specs/zone-analysis-tab-layout-and-overlay-toggle-2026-11-02.md).
사용자가 스크린샷 목업으로 제시한 5건 — ① "현재 이미지만 추론" 버튼을 "추론
실행" 옆으로 이동 ② 브러시 도구 툴바를 ckpt_card에서 빼내 캔버스 헤더의
오버레이 불투명도 행과 합침 ③ AI신뢰도/픽셀threshold 라벨 재노출(기존 i18n 키
재사용, 2026-10-30에 툴팁으로만 축소됐던 것 원복) ④ 오버레이 보기/숨기기 토글
버튼 신규(F 단축키는 이미 이중 경로로 동작 중 — 버튼만 추가, `eye.svg` 재사용,
`r_analysis_tab.py`의 동일 선례 패턴 그대로 적용) ⑤ "바깥쪽"(모든 원 밖) 클릭
시 이전 선택 해제(`zone_clicked.emit(-1)` sentinel, 기존 `_on_canvas_zone_clicked`
수정 불필요).

- [x] 5 — `zone_canvas.py` `mouseReleaseEvent()` 두 분기(편집비활성/원생성취소)에
      "원이 있고 zone_idx가 None"일 때 `set_highlighted_zone(None)` +
      `zone_clicked.emit(-1)` 추가, 시그널 docstring 갱신. `zone_analysis_tab.py`
      변경 없음(동작 확인만). 구현 완료(2026-11-02). **검증 에이전트 확인 대기**.
- [x] 1+2+3 — `zone_analysis_tab.py` `_build_ui()` 같은 블록 한 커밋.
      ①버튼 순서 재배치 ②`_edit_toolbar`를 캔버스 헤더(오버레이 불투명도와 같은
      행)로 이동(휠 안내 문구는 디자인 권장안대로 별도 행 유지) ③AI신뢰도/
      픽셀threshold `QLabel` 재추가. BUG-021 통합 측정 완료
      (`minimumSizeHint().width()` = 1191px ≤ 1280, 안전). 
      `tests/test_zone_layout_compact_2026_10_30.py`의
      `test_ckpt_card_is_single_row_no_second_toolbar_layout()` 수정 완료
      (`_edit_toolbar` 새 부모 반영). 구현 완료(2026-11-02).
      **검증 에이전트 확인 대기**.
- [x] 4 — 오버레이 토글 QAction 신규(`zone_analysis_tab.py` 로컬, `BrushToolbar`
      공유 위젯에는 넣지 않음). `_toggle_overlay()`를 반전(`_toggle_overlay`)/
      설정(`_set_overlay_visible`) 로직으로 분리해 버튼↔F키 양방향 동기화
      확보(기존 F키 호출부는 변경 없음). 신규 i18n 키 1쌍(`zone.overlay_visible_tip`)
      추가. 구현 완료(2026-11-02). **검증 에이전트 확인 대기**.
- 결정 대기 없음(4번의 BrushToolbar 편입 여부는 기획이 선례 2건으로 직접
  권장안 결정, 사용자 재확인 불필요).

## GitHub #35 "메모리 이슈" (2026-09-22 접수)

기획 완료: [docs/specs/github-35-memory-issue-2026-09-22.md](specs/github-35-memory-issue-2026-09-22.md).
QA.md BUG-033(P1) 참고. 순수 로그 덤프로 접수된 반복 크래시(`numpy._core._exceptions._ArrayMemoryError`,
대형 이미지 brush_mask RLE 디코딩)를 코드 조사로 원인 2건 확정: ① `annotation_store.rle_decode()`에
메모리 부족 가드가 없어 단일 대형 이미지에서도 앱이 죽을 수 있음(`labeling_tab`/`export_dialog`
양쪽 경로 공통) ② `AnnotationCanvas._undo_stack`이 `load_image()`(이미지 전환)에서 전혀 스코프되지
않아 여러 이미지의 대형 마스크 undo 스냅샷이 누적(메모리 누적 원인) + `undo()`가 다른 이미지
스냅샷을 현재 화면 이미지 파일에 잘못 저장할 잠재적 데이터 손상 위험. 사용자 확정 방향: undo 기록을
"현재 이미지 + 바로 직전 이미지 1개"로 스코프. 작업 중 사용자 추가 요청으로 기존 개수 캡(30)만으로는
대형 이미지에서 불충분함을 확인해 바이트 예산 기반 2차 상한(`_MAX_UNDO_BYTES`, 시작값 200MB/이미지)도
스펙에 포함.

- [ ] `app/widgets/annotation_canvas.py` — undo 스택 이미지 스코프(`_prev_image_path`/
      `_prev_undo_stack` 신설, `load_image()`/`clear()` 수정) + 바이트 예산 상한
      (`_MAX_UNDO_BYTES`, `_push_undo()` 트리밍 조건 확장). 구현 대기.
- [ ] `app/core/annotation_store.py` — `load()`의 `rle_decode()` 호출을
      `try/except MemoryError`로 감싸 실패한 brush_mask 1개만 건너뛰고 나머지 어노테이션은
      정상 로드(BUG-014와 동일 완화 패턴). `export_dialog.py`는 공유 함수 수정만으로 자동
      보호되어 별도 코드 변경 불필요(스펙 Part 3-B 확인 완료). 구현 대기.

## R 분석(R Analysis) 탭 — 신규 탭 추가 (2026-10-26 요청)

존 분석 탭과 나란히 쓰일 새 탭. 핵심 차이는 여러 이미지를 하나의 "셀(cell)" 단위로 묶어
관리하고, 셀 내 이미지 면적 합계를 분자로 한 번만 `R_cell = sum(area)/분모`를 계산해
셀 단위로 합/불 판정을 내는 것 — 이 "셀" 개념은 코드베이스에 전혀 없던 신규 데이터 모델.
기획 완료: [docs/specs/r-analysis-tab-2026-10-26.md](specs/r-analysis-tab-2026-10-26.md).
디자인 완료(Artifact v1~v4 반복, 사용자 최종 승인): 상세는
[design-log.md](agents/design-log.md) 2026-10-26 항목 참고.

- [x] 기획 — Plan 서브에이전트가 재사용 패턴(Zone의 `OverlayViewer`/`ZoneCanvas` 드래그
      state machine/브러시 undo/`zone_batch_result_dialog`/`zone_metrics`)과 신규
      파일 목록·데이터 모델(단일 세션 JSON) 정리, 사용자가 핵심 결정 2건(ROI 일괄 적용
      범위=전역, 셀 합/불 판정=면적 합계 기준 1회 계산) 확정.
- [x] 디자인 — Artifact 4라운드 반복 후 최종 승인: 좌1:중3:우1 비율, 검사 설정은 좌측
      요약 카드+별도 팝업으로 분리, 중앙은 이미지 뷰어+마스크 보정(캔버스 위 역할별
      플로팅 오버레이 3클러스터: 편집도구/검출실행/이미지탐색), 우측은 전체 셀 요약(고정)
      + 선택 셀 종속 결과 블록("셀 R·판정" + "이미지별 면적(참고, 개별 판정 없음)").
- [ ] 구현 — `app/core/r_analysis_metrics.py`/`r_cell_store.py` → `app/widgets/`
      5개 신규 위젯(`r_roi_canvas`/`r_cell_panel`/`r_settings_panel`/`r_step_indicator`/
      `r_batch_result_dialog`) → `app/tabs/r_analysis_tab.py` → `main_window.py`/
      `i18n.py` 등록 순서로 착수 예정. 신규 아이콘(그리기/지우기/pan) 3종 `icons.py`
      추가 필요.
- [ ] 검증 — 골든 패스(폴더 일괄 업로드→셀 생성, ROI 전역 적용+개별 보정, threshold
      조정, 자동 검출(현재 이미지/선택 셀/전체 셀), 마스크 보정, 셀별 결과+Excel export,
      세션 JSON 저장/복원) 실제 `python main.py` 구동 확인 예정.

## R 분석 탭 — ROI 선택+삭제 / 블랍 선택+삭제 (2026-11-10 요청)

사용자 요청: "roi는 선택시 지울 수 있는 기능을 만들어줘. blob을 선택할 수 있는
기능도 만들고 roi도 선택할 수 있게 만들면 좋겟어." Zone 탭의 블랍 삭제(클릭=즉시
삭제, 선택 단계 없음)와 달리 R 탭은 "선택 → 강조 표시 → Delete 키로 삭제" 흐름으로
리더가 재확인·사용자 승인 완료. 기획 완료:
[docs/specs/r-analysis-tab-roi-blob-select-delete-2026-11-10.md](specs/r-analysis-tab-roi-blob-select-delete-2026-11-10.md).

- **핵심 설계 결정**: (1) 신규 캔버스 모드를 추가하지 않고 기존 `"roi"` 모드의
  "드래그가 너무 작아 ROI 생성 취소" 분기(이미 존재하는 클릭-vs-드래그 판정)에
  블랍 히트테스트를 끼워 넣는 방식으로 ROI 생성 드래그의 실시간 미리보기를
  깨지 않음(BUG-050/051 폭 예산 리스크 회피 — 새 툴바 버튼 추가 없음, 삭제는
  Delete/Backspace 키보드만). (2) 블랍 삭제는 Zone처럼 정수 라벨 id 집합이
  아니라 **이미지 좌표 바운딩박스 목록**(`removed_blob_regions`)으로 영속화 —
  R 탭은 `set_detected_mask()`가 threshold/분모/스펙 등 설정 변경마다(Zone의
  타겟 클래스 전환보다 훨씬 고빈도) 호출돼 라벨 id가 전혀 안정적이지 않기
  때문(Zone 패턴을 그대로 복붙하면 삭제 이력이 설정 변경마다 증발하는 회귀가
  생김). (3) `effective_mask()`의 기존 P0 증분 캐시(식별 비교)를 깨지 않도록
  "검출+블랍삭제 반영 기저 마스크"를 별도로 캐시해 삭제 없는 일반 케이스는
  기존 성능/동작 그대로 유지.
- [x] 구현 — `app/widgets/r_roi_canvas.py`(핵심: 선택 상태/블랍 라벨맵/삭제
      영역 데이터모델/마우스·키보드 통합/렌더링) → `app/tabs/r_analysis_tab.py`
      (세션 필드 `removed_blob_regions` 배선 + `blob_deleted` 시그널 연결).
- [x] 검증 — 스펙 체크리스트 12개 QTest 조작 기반 PASS, `zone-v1.16.0` 태그.
      잔여: BUG-052(P3, Open — ROI 삭제 시 재검출 미트리거).

## R 분석 탭 — 리터치 버그 수정 (2026-11-11, zone-v1.16.1)

사용자 신고: R 탭에서 브러시 리터치 후 불투명도·보이기/숨기기가 안 되고 면적에도
포함되지 않음. 원인은 한글 경로에서 `cv2.imread()` 실패.

- [x] BUG-053 한글 경로 이미지에서 리터치 전체 미동작 — `imread_unicode()`로 교체.
- [x] BUG-054 일괄 검출이 삭제한 블랍을 무시 — 워커 job에 `removed_blob_regions` 전달.
- [x] BUG-055 유효 마스크 0px일 때 파랑/회색 스트로크 잔상.
- [x] BUG-056 블랍 삭제 후 재검출 결과가 화면에 반영되지 않음(캐시 무효화 누락).
- [x] 검증 — 실제 탭 + QTest + 한글 경로로 4건 PASS(offscreen, 실제 창 육안 확인은 미실시).
- [x] BUG-057(P3) 삭제 블랍 빨강 bbox 표시 — 사용자 결정 "표시 삭제", zone-v1.17.0에서 제거.
- [ ] 같은 점검에서 나온 Zone(상/하부) 탭 이슈, 미착수:
      (a) AI 신뢰도/최소 픽셀 값을 바꾸면 현재 이미지의 리터치·블랍 삭제가 사라짐,
      (b) 클릭으로 지운 블랍이 오버레이에 색이 남음(수치는 제외됨),
      (c) 타겟 클래스 id가 프로젝트 클래스 목록에 없으면 어둡게 표시됨.
- [ ] 전체 `pytest` 실행 시 `tests/test_zone_view_all_async_2026_10_30.py`에서 Windows
      access violation(이번 변경 전부터 존재, 단독 실행은 통과) — 원인 미조사.

## R 분석 탭 — 삭제 표시 제거·브러시 블랍 선택/삭제 (2026-11-11, zone-v1.17.0)

- [x] 삭제한 블랍의 빨강 bbox 표시 제거(BUG-057).
- [x] 브러시로 그린 영역도 블랍으로 클릭 선택·Delete 삭제(검출분과 맞닿으면 한 블랍).
- [x] ROI 안쪽 무드래그 클릭 지점에 블랍이 있으면 ROI 대신 블랍 선택.
- [x] BUG-058 세션을 연 직후 "선택 셀 일괄 검출"이 "셀 없음"으로 거부되던 문제.
- [x] 검증 — 실제 탭 + QTest, ASCII·한글 경로, 전 항목 PASS(offscreen, 실제 창 육안 확인은 미실시).
- [x] BUG-060(P1) 이미지를 바꾼 뒤 Ctrl+Z가 이전 이미지의 undo 스냅샷을 새 이미지에 적용
      — zone-v1.17.1에서 수정·검증.
- [ ] BUG-059(P2) 디스크에서 사라진 이미지를 선택/로드하면 `ZeroDivisionError`.
- [ ] BUG-063(P2) 블랍 삭제가 bbox 단위라 L자/대각선 블랍의 bbox 안 다른 블랍까지 지움
      — 세션 포맷 결정 필요(`decisions-needed.md`).
- [ ] BUG-061/062/064(P3) 세션 재열기·셀 0개 세션의 화면 동기화 잔여 / 삭제 bbox +1px /
      ROI 안 빈 곳 클릭이 남기는 no-op undo.
- [ ] `docs/specs/r-analysis-tab-roi-blob-select-delete-2026-11-10.md`가 구 설계(검출
      마스크 기준 라벨, 4-원소 영역, 빨강 표시) 그대로 — 미갱신.

## Zone(상/하부) 탭 — 영역 삭제를 R 탭 방식으로 통일 (2026-11-11, zone-v1.18.0)

- [x] 영역 삭제가 최종 마스크(검출 − 삭제 + 브러시)의 연결 성분 단위 — 브러시 영역도 삭제.
- [x] 지운 블랍 빨강 표시 제거, 재브러시 유지, 픽셀 단위 삭제(bbox 아님), 구 사이드카 호환.
- [x] 검증 — 실제 탭 + QTest(offscreen), 화면=배치=전체 결과 보기=엑셀 값 일치.
- [x] BUG-065(P1) 재추론 시 편집 처리 불일치 — 사용자 결정 "편집 초기화": 새 결과를 받은 모든
      이미지의 편집 초기화·사이드카 즉시 반영(zone-v1.19.1, 검증 완료).
- [ ] BUG-068(P3) 추론 중 배치 "영역 적용"과 같은 사이드카 동시 쓰기 경합(드묾) — 2026-11-12
      사용자 결정: 진행하지 않음(Open 유지).
- [x] BUG-069(P3) 타겟 클래스 복귀 — 사용자 확인 "타겟 클래스는 무조건 하나" → 해당 없음, 수정 안 함.

## R·Zone 탭 성능 개선 (2026-11-11~)

- [x] R 탭 코드맵 + 실측 — `docs/specs/perf-2026-11-11-r-codemap.md`, `scripts/bench_r_tab.py`.
- [x] Zone 탭 코드맵 + 실측 — `docs/specs/perf-2026-11-11-zone-codemap.md`, `scripts/bench_zone_tab.py`.
- [x] 새 구조 설계 — `docs/specs/perf-2026-11-11-design.md` (D1~D15, 보류 12건, 목표 26개 조작).
- [x] 설계 검토(R1~R17, 설계 문서 8절).
- [x] 구현(zone-v1.19.0) + 구현 매칭률 96.7 %(검증자 기준, 설계 문서 7절).
- [x] 검증 — 결과 동일, 목표 52/54, 기능 회귀 없음(offscreen, 실제 창 육안 확인은 미실시).
- [ ] Zone AI 신뢰도 변경 0.67 s / 0.96 s — 목표 0.6 / 0.85 s 미달(refilter 블랍 계산).
- [ ] BUG-066(P3) 자동 검출 켠 세션을 새 탭에서 열면 세션 파일 재저장(내용 동일).
- [ ] BUG-067(P3) 표시 중인 원본 파일을 같은 경로로 덮어쓰면 이미지 전환 전까지 옛 원본으로 오버레이.
- [x] 후속 성능 1~3차 — 후처리 편집 성능 개선(zone-v1.19.2~1.19.4, 단일 55단계·다중 클래스 69단계 비트 동일, `zone-v1.19.5` 태그 하나로 묶음).
- [x] BUG-070(타겟 클래스 복원)·BUG-049(테스트 cwd 격리) 수정(zone-v1.19.5).
- [x] R탭 검출 결과 이미지 PNG 일괄 저장 버튼(zone-v1.19.5, 검증 통과).

## 다음 후보
- [x] Zone 분석 VOC 편집 도구화 — 라벨링 스타일 exclusive toolbar(원 편집/브러시
  그리기/지우기/연결 블랍 삭제/팬/Undo), 수동 스트로크 last-write-wins와 혼합 LIFO Undo.
- [x] 기본 파이프라인 통일 — 학습 `random_crop` 유지, 추론·Zone 분석
  `sliding_window` 기본 선택을 `findData()`로 명시하고 회귀 테스트 추가.
- 위 UI/UX 재편·GitHub 이슈 VOC·exe 패키징·존 분석 탭 외 추가 신규 기능 요청 없음. 새
  요청은 [docs/agents/leader-log.md](agents/leader-log.md)에 먼저 기록된 뒤 이 로드맵에
  반영된다.

## 학습 속도 개선 (2026-11-30 완료, v1.13.4 병합·태그됨)

- [x] raw memmap 캐시(`app/core/image_cache.py`, `<프로젝트>/cache/`) + `SegmentationDataset` 연동(패치 바이트 동일)
- [x] 학습 로딩 prefetch 스레드, CPU 튜닝(스레드=논리코어, channels_last, 종료 시 원복)
- [x] 전/후 실측: GPU 100 epoch 환산 약 10.5h → 약 2.94h(목표 3h 달성), CPU 약 139.9h → 약 76.6h(목표 24h **미달**, 개선 1.4~1.8배). 설계서·결과: [docs/superpowers/specs/2026-11-30-training-speed-design.md](superpowers/specs/2026-11-30-training-speed-design.md)
- [x] 미적용(측정상 느림/결과 영향): GPU 하이브리드 NHWC, bf16, 해상도·패치 수 축소 — CPU 24h 에는 결과 영향 방법이 필요(사용자 결정 사항)
- [ ] 향후: 삭제한 이미지의 캐시 파일 정리(이미지당 ≈80MB 잔존, 현재는 cache 폴더 삭제로 해결)

## Continual training — 재설계 진행 중 (2026-12-01)

이전 설계(2026-11-28)는 폐기, 브레인스토밍부터 재시작. 확정: 이미지 추가 후 가중치만 불러와 새 학습(같은 클래스), 검증 분할 방식 B(이전 검증 유지 + 신규 이미지 약 20% 추가), 체크포인트에 학습·검증 이미지 목록 저장, 옛 체크포인트는 누수 경고 후 무작위 분할. 후속: 전체 상태 복원(중단 학습 이어가기). 브랜치 `feat/continual-training-20261201`(origin/main v1.13.4 기준). 진행: designer UI 명세 → 설계서 → 계획.
