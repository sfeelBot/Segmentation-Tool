# Segmentation Model UI — 프로젝트 개요

PyTorch 세그멘테이션 모델을 위한 로컬 데스크탑 GUI.
사용자가 임의의 `nn.Module` 아키텍처 코드를 붙여넣으면
라벨링 → 학습 → 추론 전 과정을 단일 앱에서 수행한다.

---

## 기술 스택

| 역할 | 라이브러리 |
|------|------------|
| GUI | PyQt6 |
| 딥러닝 | PyTorch 2.3+, torchvision |
| 손실 그래프 | matplotlib (FigureCanvasQTAgg) |
| 이미지 처리 | Pillow, OpenCV, numpy |
| 데이터 증강 | Albumentations |
| 코드 검증 | Python `ast` 모듈 (내장) |

---

## 디렉토리 구조

```
segmentation model/
├── main.py               # 진입점 — QApplication 생성, data/ 디렉토리 초기화
├── requirements.txt
├── AGENTS.md             # 이 파일
├── QA.md                 # 버그·VOC 추적
│
├── app/
│   ├── main_window.py    # QMainWindow + QTabWidget (4개 탭)
│   ├── tabs/
│   │   ├── model_tab.py      # 모델 코드 입력·검증·로드
│   │   ├── labeling_tab.py   # 이미지 + 어노테이션 캔버스
│   │   ├── training_tab.py   # 하이퍼파라미터 + 학습 제어 + 손실 그래프
│   │   └── inference_tab.py  # 체크포인트 선택 + 추론 결과 뷰어
│   ├── widgets/
│   │   ├── annotation_canvas.py  # QGraphicsView — 폴리곤·브러시·지우개
│   │   ├── class_panel.py        # 클래스 목록·색상
│   │   ├── image_browser.py      # 썸네일 브라우저
│   │   ├── loss_chart.py         # 실시간 손실 그래프
│   │   ├── config_form.py        # 하이퍼파라미터 폼
│   │   └── overlay_viewer.py     # 추론 결과 오버레이
│   └── core/
│       ├── model_validator.py    # AST 기반 코드 검사
│       ├── model_loader.py       # 제한적 exec + nn.Module 탐색
│       ├── dataset.py            # SegmentationDataset
│       ├── trainer.py            # QThread 학습 루프
│       ├── metrics.py            # IoU, Dice
│       ├── augmentations.py      # Albumentations 파이프라인 빌더
│       ├── inference_engine.py   # 추론 + 마스크 컬러화
│       └── annotation_store.py   # JSON 어노테이션 읽기·쓰기
│
├── data/                 # 런타임 데이터 (gitignore)
│   ├── images/
│   ├── annotations/
│   ├── checkpoints/
│   └── user_models/
│
├── docs/
│   ├── AI_MODEL.md
│   ├── GUI.md
│   ├── PROCESS.md
│   ├── SECURITY.md
│   ├── ANNOTATION_FORMAT.md
│   ├── CHANGELOG.md
│   ├── roadmap.md          # 탭/기능별 진행 상태 (살아있는 문서)
│   ├── decisions-needed.md # 사용자 결정 대기 목록 (살아있는 문서)
│   └── agents/              # 역할별 append-only 작업 로그 (leader/planning/design/implementation/verification-log.md)
│
└── .claude/
    └── agents/               # 서브에이전트 정의 (designer/implementer/verifier/deployer.md)
```

---

## 운영 방식: Harness Engineering

이 프로젝트는 리더(메인 세션) + 서브에이전트 체계로 운영한다. 리더는 사용자와의 대화 창구이자
오케스트레이터이며, 실제 작업은 서브에이전트에 위임하는 것을 원칙으로 한다.

### 리더 규칙

1. 사용자가 요구사항을 말하면, **먼저 이해한 내용을 요약해 사용자에게 확인받은 뒤에만** 서브에이전트에 작업을 분배한다. 새 기능이나 동작 변경은 `superpowers:brainstorming`의 설계 승인이 이 확인을 대신한다.
2. 기획은 리더가 superpowers로 직접 하고, 구현과 검증은 서브에이전트에 맡긴다. 1~2줄의 사소한 수정, 문서 정정, 질문 답변은 리더가 직접 처리해도 된다. 코드를 고쳤다면 관련 테스트와 앱을 실행해 확인한다.
3. 세션 시작 시 `git fetch`로 `origin/main` 변경 여부를 확인한다. 새 커밋이 있으면 사용자에게 알리고 pull 여부를 확인한다.
4. `git push` 등 외부로 나가는 액션은 사용자의 명시적 확인 후에만 진행한다 (자동 push 금지). 커밋 자체는 아래 "Git 커밋 규칙"대로 즉시 수행한다.
5. 리더도 서브에이전트와 동일하게 `docs/agents/leader-log.md`에 로그를 남긴다. 기록 대상은 서브에이전트 산출물 자체가 아니라 **오케스트레이션 흐름**이다: 사용자 요청 → 어떤 서브에이전트에 무엇을 언제·왜 맡겼는지 → 결과 → 커밋/푸시 등 외부 액션. `leader-log.md` 맨 위 "현재 상황 요약" 절은 append가 아니라 매번 덮어쓰는 살아있는 요약이다 — 그 아래 날짜별 로그는 append-only.
6. 사용자 결정이 필요한 지점을 발견하면 `docs/decisions-needed.md`에 추가한다. 실제 결정이 나면 즉시 삭제한다(근거는 관련 문서·`leader-log.md`에 남으므로 이력은 보존). "추후 논의"로만 답한 경우는 삭제하지 않고 "보류된 항목" 절로 옮긴다.
7. `docs/roadmap.md`(탭/기능별 진행 상태)는 `decisions-needed.md`와 같은 살아있는 문서다 — 상태가 바뀔 때마다 리더가 직접 갱신한다(체크박스 토글, 완료 항목 정리). append-only가 아니므로 과거 상태를 지우고 최신으로 덮어써도 된다 — 상세 이력은 `docs/agents/*-log.md`, `QA.md`, `docs/CHANGELOG.md`에 이미 남는다.

### 우선순위

사용자 지시 → 이 문서 → superpowers → ponytail 순으로 따른다. graphify와 Understand-Anything은 정보를 얻는 도구이며, 작업 방식을 정하지 않는다.

### 사용하는 도구

| 도구 | 용도 | 규칙 |
|---|---|---|
| **superpowers** | 설계, 계획, 구현 분배, TDD, 디버깅, 리뷰, 완료 검증 | 개발 방식은 이것만 사용한다. `executing-plans`와 `dispatching-parallel-agents`는 쓰지 않는다. |
| **ponytail** | 코드 변경을 작게 유지 | 해결 방법의 크기만 정한다. 테스트, 디버깅, 리뷰, 검증 단계는 줄이지 않는다. 리뷰에 `/ponytail-review`를 쓰지 않는다. |
| **graphify** | 에이전트의 코드 구조 파악 | 코드를 넓게 찾기 전에 `graphify query`, `path`, `explain`을 쓴다. 결과는 반드시 원본 코드로 확인한다. |
| **Understand-Anything** | 사용자에게 코드 설명 | 사용자가 설명, 대시보드, 온보딩을 요청할 때만 쓴다. 설계, 구현, 리뷰의 근거로 쓰지 않는다. |

- 위 표에 없는 플러그인의 개발 스킬은 사용자가 이름을 지정해 요청할 때만 쓴다.
- **graphify**: 그래프가 없거나 코드 커밋 후에는 리더가 메인 작업 폴더에서 `graphify update .`를 실행한다(LLM 사용 없음). 워크트리에서는 `--graph "<메인 작업 폴더>/graphify-out/graph.json"`을 붙인다. 이 그래프에는 워크트리의 새 변경이 없다. `graphify-out/`은 커밋하지 않는다.
- **Understand-Anything**: `/understand`는 분석 에이전트를 여러 개 실행한다. 처음 만들거나 `--full`로 다시 만들 때는 토큰 사용이 크다고 알리고 확인받는다. 그다음 `/understand-explain`(파일·함수), `/understand-chat`(질문), `/understand-dashboard`(시각화), `/understand-onboard`(온보딩)를 쓴다. `--auto-update`는 쓰지 않고, 사용자 요청 없이 생성된 파일을 커밋하지 않는다.

### 작업 경로

| 작업 | 경로 |
|---|---|
| 질문 | 리더가 graphify와 원본 코드로 확인해 답한다. |
| 코드 설명·온보딩 요청 | 리더가 Understand-Anything을 사용한다. |
| 사소한 수정 | 리더가 수정하고 테스트와 앱 실행으로 확인한다(문서만 고쳤다면 제외). |
| 버그 | implementer(`systematic-debugging`) → 코드 리뷰 → verifier |
| 작업 1개로 끝나는 기능 | `brainstorming` → 설계 승인 → implementer → 코드 리뷰 → verifier |
| 여러 작업이 필요한 기능 | `brainstorming` → 설계 승인 → `writing-plans` → 계획 승인 → `subagent-driven-development`(SDD) → verifier → `finishing-a-development-branch` |
| 태그 | verifier 통과 → deployer |

- **코드 리뷰**: 리더가 `superpowers:requesting-code-review`로 리뷰 에이전트를 실행한다. SDD에는 리뷰가 포함되어 있으므로 따로 실행하지 않는다.
- **화면 변경**: 설계 승인 전에 designer가 UI 명세를 만들고, 설계 문서에서 그 명세를 링크한다.
- **실측이 필요한 기술 선택**: 설계 단계에서 리더가 제품 코드와 분리된 폴더에서 비교하고, 사용자가 결정한다.
- **verifier가 실패로 판정하면** implementer가 고치고, 코드 리뷰와 verifier를 다시 거친다. 같은 문제로 두 번 실패하면 멈추고 사용자에게 보고한다.

### SDD 규칙

1. **시작 전**: `git status --short`를 확인한다. 새 워크트리에는 커밋하지 않은 변경이 들어가지 않는다. 이번 작업에 필요한 변경이 있으면 멈추고 사용자에게 묻는다. 기존 변경을 임의로 커밋하거나 stash하지 않는다. 워크트리를 만들면서 `.gitignore`를 바꿔야 할 때도 먼저 묻는다.
2. **계획 제목**: 계획을 한국어로 써도 작업 제목은 `### Task 1: 제목`처럼 영어 `Task`로 시작한다. 다른 형식이면 SDD 스크립트가 작업을 찾지 못한다.
3. **계획의 `Global Constraints`**: 아래 "공통 규칙"과 "코딩 규칙" 전체를 넣는다. SDD의 구현 에이전트는 `.claude/agents/implementer.md`를 읽지 않는다.
4. **마지막 Task**: 버전 점검 루틴을 넣는다. 버전이 바뀌면 `release.ini`와 `docs/CHANGELOG.md`를 고치고 메타데이터를 검증한다.
5. **사용자에게 물을 것**: SDD의 중단 조건과 함께 아래 결정이 필요할 때도 멈추고 묻는다.
   - 저장 형식이나 기존 데이터 호환성 변경
   - 승인받지 않은 UI 흐름이나 단축키 변경
   - 새 의존성 추가 또는 MAJOR 버전 변경
   - 승인받은 설계의 범위나 완료 기준 변경
6. **마무리**: SDD 최종 리뷰가 끝나면 같은 워크트리에서 verifier를 실행한다. **통과한 뒤에만** `finishing-a-development-branch`를 실행한다. 에디션 브랜치에서는 main에 병합하는 선택지를 고르지 않는다.

### 공통 규칙 (모든 서브에이전트)

1. 사용자에게 직접 묻지 않는다. 필요한 질문은 리더에게 돌려준다.
2. 다른 에이전트를 실행하지 않는다. 셸에서 `claude`나 `codex`를 실행하는 것도 금지한다.
3. 작업 지시의 목표, 범위, 완료 기준을 따른다. 하나라도 없으면 작업하지 않고 블로커로 보고한다. 범위 밖의 문제는 고치지 않고 보고한다.
4. 기존 미커밋 변경을 되돌리거나, 지우거나, stash하거나, 커밋에 넣지 않는다. 커밋할 때는 파일 이름을 지정하고 `git add -A`, `git add .`, `git commit -a`는 쓰지 않는다. 고칠 파일에 다른 작업의 변경이 섞여 있으면 블로커로 보고한다.
5. `data/`와 `projects/`의 사용자 데이터를 지우거나 덮어쓰지 않는다.
6. 실행하지 않은 것을 확인했다고 쓰지 않는다. 확인하지 못한 것은 이유와 함께 적는다.
7. 다음 형식으로 보고한다. SDD 에이전트는 SDD의 보고 형식을 따른다.
   - 상태(완료/실패/블로커)와 결과
   - 바뀐 파일과 커밋
   - 완료 기준별 근거
   - 실행한 명령과 결과
   - 확인하지 못한 것과 위험
   - 리더에게 할 질문

### 작업 지시서 (리더 → implementer, designer, verifier, deployer)

서브에이전트는 사용자와의 대화를 볼 수 없으므로 아래 항목을 모두 채운다. SDD 에이전트에는 SDD의 지시 양식을 쓴다.

```
목표 / 배경(사용자 요청 원문):
작업 폴더, 브랜치, 건드리면 안 되는 기존 변경:
범위 / 제외할 것:
입력(설계, 계획, UI 명세, 커밋 범위, BUG 번호):
완료 기준(예/아니오로 확인할 수 있게):
검증 수준(기본 / 골든 패스와 대상 탭):
승인된 외부 작업(없음 / 정확한 브랜치와 태그):
```

### 완료 기준과 검증 수준

- **verifier가 앱을 구동해 확인하기 전까지는 "완료"로 간주하지 않는다.** 리더가 직접 처리한 사소한 수정만 예외다.
- **기본**: 테스트를 실행하고, 앱에서 바뀐 기능을 확인한다.
- **골든 패스**: 리더가 "주요 기능 추가"로 판단하면 모델, 라벨링, 학습, 추론 탭 중 관련된 탭을 작업 지시서에 적고 실제로 조작해 확인한다.

### 로그 규칙 (리더 + 서브에이전트)

각 서브에이전트는 작업 시작/종료 시 `docs/agents/<role>-log.md`에 날짜, 작업 요약, 상태(진행중/완료/실패/블로커)를 **추가**한다 — append-only, 기존 내용은 삭제하지 않는다. 로그와 `QA.md`는 파일 전체를 다시 쓰지 말고 `Edit`으로 필요한 부분만 고친다. 리더도 같은 규칙으로 `docs/agents/leader-log.md`에 오케스트레이션 흐름을 기록한다. SDD의 구현·리뷰 에이전트는 역할별 로그를 쓰지 않으며, 리더가 결과, 커밋 범위, 중요한 판단을 `leader-log.md`에 남긴다. 로그와 문서는 리더가 커밋한다. SDD 설계·계획 문서는 superpowers 절차를 따른다.

| 역할 | 정의 파일 | 로그 파일 | 산출물 위치 |
|---|---|---|---|
| 리더 (Leader, 기획 포함) | (메인 세션, 정의 파일 없음) | `docs/agents/leader-log.md` | `docs/superpowers/specs/`, `docs/superpowers/plans/`, `docs/roadmap.md` |
| SDD 구현·리뷰 | (superpowers 프롬프트) | `leader-log.md`에 리더가 기록 | (코드) |
| 디자인 (Design) | `.claude/agents/designer.md` | `docs/agents/design-log.md` | UI 목업 / Artifact |
| 구현 (Implementation) | `.claude/agents/implementer.md` | `docs/agents/implementation-log.md` | (코드) |
| 검증 (Verification) | `.claude/agents/verifier.md` | `docs/agents/verification-log.md` | `QA.md` |
| 배포 (Deployment) | `.claude/agents/deployer.md` | `docs/agents/deployment-log.md` (필요 시 생성) | `docs/CHANGELOG.md`, git tag |

---

## Git / GitHub 연동

- 원격 저장소: `https://github.com/sfeelBot/Segmentation-Tool.git` (public, 기본 브랜치 `main`)
- 커밋은 의미 단위로 나눈다.
- **push는 사용자가 명시적으로 요청할 때만** 수행한다.
- 검증 단계 범위: 현재는 체크리스트 기반 수동 검증(`QA.md`). CI 자동화는 프로젝트가 안정화된 뒤 추가한다.
- 배포 에이전트 범위: 버전 정보 확인과 태깅까지만 담당. `release.ini`와 CHANGELOG는 구현 단계에서 고치고 verifier가 확인한다. PyInstaller 등 실행파일 패키징/배포는 범위 밖 (별도 논의).

### 에디션 브랜치 (feature/*, edition/*, variant/*)

일부 기능(예: 존 분석 탭 — 배터리 캡 녹 검사 전용 도구)은 범용 세그멘테이션 툴이 아닌
특정 용도 전용이라, main에 병합하지 않고 **별도로 계속 유지되는 브랜치**(에디션 브랜치)로
관리한다. 2026-08-25 `feature/zone-analysis-tab` 운영 중 확정된 규칙:

1. **에디션 브랜치 → main 역병합 금지.** main은 범용 기능만 유지한다.
2. **main → 에디션 브랜치 동기화는 전용 sync 브랜치 + PR로만 한다** (main을 PR head로 직접
   쓰지 않는다):
   ```
   git fetch origin
   git branch sync/main-into-<에디션명>-<날짜> origin/main
   git push -u origin sync/main-into-<에디션명>-<날짜>
   gh pr create --base <에디션 브랜치> --head sync/main-into-<에디션명>-<날짜> \
     --title "sync: main 업데이트 반영"
   ```
   main에 의미 있는 개선(버그 수정, 공통 기능 추가 등)이 쌓일 때마다 반복한다.
3. 같은 워킹 디렉토리를 여러 세션이 공유하면 `git checkout` 충돌이 생기므로, 에디션 브랜치
   작업은 `git worktree add <경로> <브랜치>`로 **별도 워크트리를 분리**해서 진행한다.
4. `docs/agents/*.md`, `docs/roadmap.md`, `QA.md` 는 append-only라 sync 시 자주 충돌하는데,
   기본 해법은 "양쪽 다 살리기"(두 항목 다 보존)다 — 내용을 버리지 않는다.
5. 버전 태그는 main의 `vX.Y.Z`와 구분되는 별도 체계를 쓴다 (예: `zone-vX.Y.Z`). 빌드도
   `build.spec`/`installer/setup.iss`의 앱 이름을 달리해 별도 installer로 만든다.
6. main 병합은 사용자가 명시적으로 결정하기 전까진 하지 않는다 — 기본은 "영구 분리".

## Git 커밋 규칙

> **코드 수정이 있을 때마다 반드시 커밋한다.**

### 버전 점검 루틴

- 기능 추가·버그 수정 완료 시 커밋 전에 `release.ini`의 installer/EXE 버전을 확인한다.
- 아직 릴리스되지 않은 동일 버전에 포함된 작업이 아니라면 SemVer에 따라 기능은 MINOR,
  호환 버그 수정은 PATCH, 호환성 파괴 변경은 MAJOR를 올린다.
- 버전을 변경하면 `docs/CHANGELOG.md`에 같은 태그 제목을 추가하고
  `scripts/generate_version_info.py`로 installer/EXE 메타데이터를 검증한다.
- main과 zone은 각 브랜치의 `tag_prefix` 및 제품 버전을 독립적으로 점검한다.

- 기능 추가, 버그 수정, 성능 개선 등 **모든 코드 변경** 후 즉시 `git commit`
- 커밋 메시지 형식:
  ```
  feat: 새 기능 요약
  fix:  버그 수정 요약
  perf: 성능 개선
  docs: 문서만 변경
  refactor: 기능 변경 없는 코드 정리
  ```
- 버전 태그: 사용자 요청 단위 완료 시 `git tag -a vX.Y.Z`
- CHANGELOG 갱신: `docs/CHANGELOG.md` 에 버전·요청·구현 내용 기록

---

## 코딩 규칙

### Python
- Python 3.11+, 타입 힌트 필수
- 클래스: `PascalCase` / 함수·변수: `snake_case`
- QWidget 서브클래스는 `_build_ui()` 메서드에 UI 구성 집중
- 비즈니스 로직은 `app/core/`에 위치 — Qt 의존성 없이 작성
- QThread Worker: `run()` 안에서만 실행, 결과는 `Signal`로만 전달
- 외부 상태 변경은 Qt 시그널·슬롯을 통해서만 수행 (스레드 안전)

### 파일 저장
- 어노테이션: `data/annotations/{image_stem}.json` (1 이미지 = 1 JSON)
- 체크포인트: `data/checkpoints/epoch_{n:04d}.pt`
- 사용자 모델 코드: `data/user_models/model_{timestamp}.py`

### 오류 처리
- UI에서 발생한 예외는 `QMessageBox.critical()`로 표시
- `core/` 모듈은 예외를 그대로 raise — UI 레이어가 처리
- 학습 중 예외는 `TrainerWorker.training_error` 시그널로 전달

---

## 구현 단계

Phase 1~5(뼈대, 모델 로더, 라벨링, 학습, 추론)는 모두 완료됐고 이후로도 기능이 계속
추가되고 있다. 정적 표 대신 살아있는 문서인 [docs/roadmap.md](docs/roadmap.md)에서
탭/기능별 현재 상태를 관리한다.

---

## 환경 변수 (선택)

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `SEG_DATA_DIR` | `./data` | 데이터 루트 경로 |
| `SEG_DEFAULT_DEVICE` | `auto` | `auto` \| `cpu` \| `cuda` \| `mps` |
| `SEG_MAX_MODEL_KB` | `256` | 모델 코드 최대 크기 (KB) |

---

## 관련 문서

- [QA.md](QA.md) — 버그·VOC 추적
- [docs/AI_MODEL.md](docs/AI_MODEL.md) — 모델 계약·학습 파이프라인
- [docs/GUI.md](docs/GUI.md) — UI 컴포넌트·키맵
- [docs/PROCESS.md](docs/PROCESS.md) — 이미지 처리 파이프라인
- [docs/SECURITY.md](docs/SECURITY.md) — 모델 코드 샌드박스
- [docs/ANNOTATION_FORMAT.md](docs/ANNOTATION_FORMAT.md) — JSON 스키마
- [docs/roadmap.md](docs/roadmap.md) — 탭/기능별 진행 상태 (살아있는 문서)
- [docs/decisions-needed.md](docs/decisions-needed.md) — 사용자 결정 대기 목록 (살아있는 문서)
- [docs/agents/README.md](docs/agents/README.md) — 리더·기획·디자인·구현·검증·배포 역할별 작업 로그 워크플로우
