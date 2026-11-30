"""존(Zone) 분석 탭 — 배터리 캡 녹 검사 도구.

기존 4탭(모델/라벨링/학습/추론)과 완전히 독립된 도구 — `app.core.project`의
프로젝트 시스템(images/annotations/checkpoints/user_models)을 사용하지 않는다.
이미지·체크포인트를 임의 경로에서 직접 열고, 그 자리에서 모델을 재구성해
추론한다. 자세한 스펙: docs/specs/zone-analysis-tab-2026-08-25.md

라운드 1: 이미지/체크포인트 로드 + 모델 재구성(preset 자동 / 커스텀 코드
붙여넣기) + 추론 실행 + 타겟(녹) 클래스 즉석 구성 + ZoneCanvas 순수 뷰어 표시.
라운드 2: 원(circle) 자동 검출(`circle_detector.py`) + 수동 편집(추가/이동/
반지름 조절/삭제) + 원 목록 사이드 패널.
라운드 3: `zone_metrics.py`(원판 마스크 차집합) 기반 존 리스트 패널 + 퍼센티지
실시간 계산·표시.
라운드 4: 블랍(연결요소) 클릭 삭제(`zone_metrics.compute_blob_labels`) + 존
퍼센티지 재계산. "블랍 삭제 모드" 토글로 원 편집과 클릭 해석을 분리.
라운드 R3-3: 픽셀 단위 브러시 지우기 모드 추가 — "블랍 삭제 모드"와 배타적인
3번째 캔버스 모드(`ZoneCanvas._mode`). 존 재계산은 스트로크가 끝날 때(release)
1회만 트리거(`erase_changed` 시그널).
라운드 R3-4: 통합 Undo(원편집+블랍삭제+브러시지우기) 툴바 버튼("실행 취소") 추가
— 실제 undo 스택/로직은 `ZoneCanvas`가 단일 출처로 보관(`undo()`/`can_undo()`).
라운드 R-ZONE-3: "Zone 결정 방법" 3-way 콤보(일괄 적용/일괄 적용 후 수정/장별
적용)로 기존 2-way 체크박스를 대체 + 이미지별 편집 상태를 이미지 옆 사이드카
(`{stem}.zone.json`, `zone_state_store.py`)에 디바운스(500ms) 자동 저장한다.
이미지 전환 시 사이드카가 있으면 복원, 없으면 빈 캔버스로 시작(자세한 설계는
docs/specs/zone-analysis-tab-batch-modes-and-perf-2026-08-30.md "요청 A" 참고).
2026-10-29 배치 단순화: 민감도 슬라이더/자동검출 버튼 및 3-way 배치 모드 콤보를
삭제하고 "고정 배치"(기준 원을 각 이미지 크기로 스케일만) 하나로 통일 — 배치가
더 이상 추론/모델과 무관하게 동작한다(`_ZoneCircleLayoutWorker`, CUDA 미호출).
존 숨기기(`hidden`) 필드 추가 + 패널에서 직접 이름 변경/숨기기 + "결과 이미지
일괄 저장" 버튼 추가.
docs/specs/zone-analysis-tab-batch-simplify-2026-10-29.md 참고.
2026-10-30: "바깥쪽"(가장 큰 원 밖) 존을 화면/Excel/배치결과표/비율 계산
전부에서 완전히 제거(`outer_name` 필드도 함께 제거) — 기존 설계 결정 번복,
docs/specs/zone-analysis-tab-recipe-architecture-and-layout-2026-10-30.md 5절.
"""
from collections import OrderedDict
from pathlib import Path

import numpy as np
from PIL import Image
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFileDialog,
    QMessageBox, QGroupBox, QPlainTextEdit, QTextEdit, QLineEdit, QComboBox,
    QSplitter, QSlider, QSpinBox, QListWidget, QListWidgetItem,
    QProgressDialog, QProgressBar, QToolBar, QFrame, QMenu, QApplication,
)
from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal, QSize, QElapsedTimer
from PyQt6.QtGui import QImage, QPixmap, QAction
import torch.nn as nn

from app.core import inference_engine as engine
from app.core.inference_engine import (
    InferenceResult, load_checkpoint_meta, load_model_from_ckpt, model_source_label,
)
from app.core.model_validator import validate
from app.core.model_loader import load_from_code
from app.core.annotation_store import ClassDef, DEFAULT_PALETTE
from app.core.zone_metrics import (
    Circle, Zone, zones_from_circles, zone_stats, compute_blob_labels,
    apply_edits, zone_blob_stats, ZoneBlobStat, scale_circles,
    max_blob_pixels_by_zone, drop_hidden,
)
from app.core import zone_metrics  # 테스트가 zone_metrics.apply_manual_strokes를 patch하려면 모듈 참조가 필요
from app.core import zone_state_store as zstate
from app.core.i18n import t
from app.core.logger import get_logger
from app.core.device_info import prompt_gpu_availability
from app.widgets.zone_canvas import ZoneCanvas
from app.widgets.inference_image_list import InferenceImageList
from app.widgets.zone_batch_result_dialog import ZoneBatchResultDialog
from app.widgets.zone_recipe_dialog import ZoneRecipeDialog
from app.widgets.zone_step_indicator import ZoneStepIndicator
from app.widgets.icons import icon as svg_icon
from app.widgets.brush_toolbar import (
    BrushToolbar, TOOL_BRUSH, TOOL_ERASER, TOOL_ERASER_FLOOD, TOOL_PAN,
)

_TOOL_CIRCLE = "circle"   # 원(circle) 편집 — 호스트 로컬 도구, BrushToolbar 클러스터 소속 아님

log = get_logger(__name__)

# threshold 초기 고정값 — 설정 UI는 만들지 않음(YAGNI), 나중에 바꾸고 싶으면 이 상수만 수정
_DEFAULT_MIN_CONFIDENCE = 0.0
_DEFAULT_MIN_PIXEL_SIZE = 0
_PREVIEW_MAX_DIM = 2048
# BUG-039: _target_cache LRU 상한(장당 약 240MB — 적당히 넉넉한 고정값, 설정 불필요)
_TARGET_CACHE_MAX = 20
# BUG-040 후속: _preview_cache LRU 상한(썸네일 최대 2048x2048x3 ≈ 12.6MB/장 — _target_cache와 동일 패턴)
_PREVIEW_CACHE_MAX = 20
# 축소 원본(≤2048px RGB ≈ 12.6MB/장) 캐시 상한 — 웜 전환 시 20MP 재디코딩 회피
_ORIG_SMALL_CACHE_MAX = 3
# BUG-040 후속: _detected_ids_cache는 정수 리스트뿐이라 메모리 부담은 무시 가능하지만,
# 상한 없는 캐시를 새로 들이지 않는다는 원칙(BUG-039)을 그대로 따른다.
_DETECTED_IDS_CACHE_MAX = 20


class _ZoneInferenceWorker(QThread):
    result_ready = pyqtSignal(object, object, int, int)
    failed = pyqtSignal(object, str)

    def __init__(self, model, paths: list[Path], checkpoint_path: Path) -> None:
        super().__init__()
        self._model = model
        self._paths = paths
        self._checkpoint_path = checkpoint_path

    def run(self) -> None:
        total = len(self._paths)
        for done, path in enumerate(self._paths, 1):
            try:
                kwargs = dict(
                    model=self._model, image_path=path,
                    checkpoint_path=self._checkpoint_path,
                    opacity=0.5, classes=None,
                )
                result = engine.run_sliding_window(**kwargs)
                self.result_ready.emit(path, result, done, total)
            except Exception as exc:
                self.failed.emit(path, str(exc))


class _ZoneCircleLayoutWorker(QThread):
    """배치 '영역 적용' 전용 워커(2026-10-29 배치 단순화) — 추론/모델과 완전히
    무관하게 기준 원 집합(`circles_ref`)을 각 대상 이미지 크기에 맞춰 스케일링해
    사이드카에 저장하기만 한다. 이전엔 "원 복사"가 CUDA 추론(`_ZoneBatchWorker`)과
    한 파이프라인에 얽혀 있어 모델 미선택 시 원조차 복사할 수 없었다 — 이제 CUDA를
    전혀 호출하지 않으므로 BUG-030류 스레드 제약도 해당 없음(단일 워커로 충분,
    2단 파이프라인이었던 `_ZoneBatchWorker`+`_ZoneBatchPostWorker`는 제거됨)."""
    progress = pyqtSignal(object, str, object, int, int)   # path, status, detail, done, total

    def __init__(self, circles_ref: list[tuple], ref_size: tuple[int, int],
                 target_paths: list[Path]) -> None:
        super().__init__()
        self._circles_ref = circles_ref
        self._ref_size = ref_size
        self._target_paths = target_paths

    def run(self) -> None:
        total = len(self._target_paths)
        for done, path in enumerate(self._target_paths, 1):
            if self.isInterruptionRequested():
                break
            self.progress.emit(path, "processing", None, done - 1, total)
            try:
                with Image.open(str(path)) as im:
                    w, h = im.size   # 헤더만 읽음 — convert()는 크기를 안 바꾸면서 전체 디코드했다(perf D14)
                circles = scale_circles(self._circles_ref, self._ref_size, (w, h))
                previous = zstate.load_state(path)
                state = previous or {
                    "removed_blob_ids": set(), "erase_strokes": [], "manual_strokes": [],
                }
                state["circles"] = [
                    (idx, cx, cy, r, *rest) for idx, (cx, cy, r, *rest) in enumerate(circles)
                ]
                zstate.save_state(path, state)
                self.progress.emit(path, "done", t("zone.badge_applied"), done, total)
            except Exception as exc:
                log.exception(f"존 분석 일괄 처리(영역 적용) 실패 — image={path}")
                self.progress.emit(path, "error", str(exc), done, total)


class _ZoneViewAllWorker(QThread):
    """"전체 결과 보기"(req6, `_on_view_all_results`) 비동기화 전용 워커 —
    `_compute_zone_rows()`(순수 함수, Qt 의존성 없음)를 이미지마다 백그라운드
    스레드에서 호출해 누적한다. 디스크/모델에 쓰기 작업이 없는 순수 조회라
    취소해도 잃을 게 없음 — `requestInterruption()` 시 결과를 버리고 그냥
    끝난다(`_ZoneCircleLayoutWorker`와 달리 완료 시그널에 데이터를 함께 싣는다,
    배치 쪽은 사이드카 저장이 "결과"라 상태만 알리면 됐지만 여긴 그 자체가
    데이터라 시그널로 직접 전달 필요)."""
    progress = pyqtSignal(int, int)   # done, total
    result_ready = pyqtSignal(list, list, list)   # all_rows, all_blob_rows, skipped names

    def __init__(self, paths: list[Path], results: dict[Path, InferenceResult],
                 target_cid: int, current_path: Path | None,
                 current_circles: list[tuple]) -> None:
        super().__init__()
        self._paths = paths
        self._results = results
        self._target_cid = target_cid
        self._current_path = current_path
        self._current_circles = current_circles

    def run(self) -> None:
        all_rows: list[tuple[str, str, float]] = []
        all_blob_rows: list[tuple[str, ZoneBlobStat]] = []
        skipped: list[str] = []
        total = len(self._paths)
        for done, path in enumerate(self._paths, 1):
            if self.isInterruptionRequested():
                return
            result = self._results.get(path)
            if result is None:
                skipped.append(path.name)
                self.progress.emit(done, total)
                continue
            previous = zstate.load_state(path)
            # BUG-036: 사이드카의 "circles"는 (id, cx, cy, r, name, hidden) — id를
            # 자르지 않고 그대로 넘기면 _compute_zone_rows()가 크래시한다(동기
            # 버전과 동일한 가드, zone_analysis_tab.py 참고).
            circles = (self._current_circles if path == self._current_path
                       else [c[1:] for c in (previous or {}).get("circles", [])])
            computed = _compute_zone_rows(path, result, self._target_cid, circles, previous)
            if computed is not None:
                rows, blob_rows = computed
                all_rows.extend(rows)
                all_blob_rows.extend(blob_rows)
            self.progress.emit(done, total)
        if self.isInterruptionRequested():
            return
        self.result_ready.emit(all_rows, all_blob_rows, skipped)


def _rgb_to_qpixmap(rgb: np.ndarray) -> QPixmap:
    """플레인 RGB numpy 배열을 QPixmap으로 변환 — 추론 전 원본 미리보기 전용 (GH#14)."""
    rgb = np.ascontiguousarray(rgb)
    h, w, _ = rgb.shape
    qimg = QImage(rgb.data, w, h, w * 3, QImage.Format.Format_RGB888)
    return QPixmap.fromImage(qimg.copy())


def _compute_zone_rows(
    path: Path, result: InferenceResult, target_cid: int,
    circles: list[tuple], previous: dict | None,
) -> tuple[list[tuple[str, str, float]], list[tuple[str, ZoneBlobStat]]] | None:
    """(rows, blob_rows) — side effect 없음(저장은 호출부 책임). 숨긴(hidden=True)
    존은 반환 전에 걸러진다(`drop_hidden()`, 요구사항 6 — export 레이어 공유 필터).

    `_on_batch_image_inferred()`의 계산 핵심을 순수 함수로 추출(2026-10-03#8) —
    배치 처리/"전체 결과 보기"(`_on_view_all_results`) 둘 다 재사용한다."""
    if not circles:
        return None
    h, w = result.raw_class_map.shape
    ai_mask = final_mask = result.class_map == target_cid
    if previous is not None:
        # 화면(`ZoneCanvas.edited_masks()`)과 같은 함수 — 따로 계산하면 화면 비율과
        # 결과표가 어긋난다.
        ai_mask, final_mask = apply_edits(
            ai_mask, previous["manual_strokes"], previous["removed_blob_ids"],
            previous.get("removed_points", []),
        )
    zones = zones_from_circles(
        [Circle(idx, cx, cy, r, rest[0] if len(rest) > 0 else None,
                bool(rest[1]) if len(rest) > 1 else False)
         for idx, (cx, cy, r, *rest) in enumerate(circles)], (h, w),
    )
    percentages = [zone_stats(zone.mask, final_mask) for zone in zones]
    rows = [(path.name, zone.name, pct) for zone, pct in zip(zones, percentages)]
    blob_rows = [(path.name, s) for s in zone_blob_stats(zones, ai_mask, final_mask, result.confidence_map)]
    rows, blob_rows = drop_hidden(zones, rows, blob_rows)
    return rows, blob_rows


class ZoneAnalysisTab(QWidget):
    """이미지 파일 + 체크포인트 파일을 직접 열어 추론하는 독립 도구."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._image_path: Path | None = None
        self._ckpt_path: Path | None = None
        self._model: nn.Module | None = None
        self._last_result: InferenceResult | None = None
        self._original_pixmap: QPixmap | None = None
        self._overlay_visible = True
        self._overlay_opacity = 0.5   # 슬라이더 값 — 세션 동안 유지(이미지 전환/재추론에도 보존)
        self._results: dict[Path, InferenceResult] = {}
        # R-PERF-1: (target_cid, min_confidence, min_pixel_size) 키로 refilter+
        # compute_blob_labels 결과를 캐싱 — 같은 이미지를 같은 조합으로 재방문할 때
        # 디스크 재디코딩+cv2 connected-components 중복 계산을 스킵한다.
        # BUG-039: 대형 이미지 1장당 약 240MB라 상한 없이 쌓이면 메모리가 무한정
        # 늘어남 — OrderedDict로 LRU 흉내(적중 시 move_to_end, 초과 시 가장 오래된
        # 항목 제거), 상한은 적당히 넉넉한 고정값.
        self._target_cache: OrderedDict[Path, tuple[tuple, InferenceResult, np.ndarray, list]] = OrderedDict()
        # perf D3/D6/D15 1칸 캐시(메인 스레드 전용 — 워커에 넘기지 말 것). 키·무효화 규칙은
        # docs/specs/perf-2026-11-11-design.md 2.4절. 돌려주는 배열은 읽기 전용.
        # perf 2026-11-30: 편집 마스크 소형 LRU — 키 (id(class_map), target, 삭제 id,
        # removed_points, 획 id 튜플), 값 (class_map 참조, ai, final, 획 리스트 참조).
        self._masks_cache: OrderedDict[tuple, tuple] = OrderedDict()
        self._labels_cache: tuple | None = None       # (mask_key, labels)
        self._blob_stats_cache: tuple | None = None   # ((mask_key, circles_key), [ZoneBlobStat])
        self._zones_cache: tuple | None = None        # ((circles_key, (h, w)), [Zone])
        self._zone_areas: dict[int, int] = {}          # id(zone.mask) -> 면적, _zones_cache와 같은 수명
        # perf D4: 오버레이 색칠 레이어 / 축소 원본 / 최종 오버레이 1칸 캐시(2.4절)
        self._layer_cache: tuple | None = None        # (layer_key, class_map 참조, color_img, fg, (w, h))
        self._orig_small_cache: OrderedDict[tuple, np.ndarray] = OrderedDict()   # (path, (w, h)) -> orig_np, 3칸 LRU
        self._overlay_cache: tuple | None = None      # ((layer_key, opacity), class_map 참조, QImage)
        # perf 2026-12-01: 직전 합성 — 같은 축소 원본 객체·opacity면 바뀐 영역만 재합성(자체 비교로 무효화)
        self._blend_state: engine.BlendState | None = None
        # 보정용 축소 class_map 1칸 캐시 — (id(class_map), class_map 참조, 축소본). 읽기 전용으로만 쓴다.
        self._small_class_map_cache: tuple[int, np.ndarray, np.ndarray] | None = None
        # BUG-040 후속: 원본 디코드(Image.open+convert)+썸네일(thumbnail) 결과를
        # Path 기준으로 캐시 — 신뢰도/threshold와 무관한 "이미지 자체" 캐시라
        # _target_cache(추론 파라미터 의존)와 별개로 둔다. 재추론해도 무효화되지
        # 않음(원본 픽셀은 바뀌지 않으므로) — _on_run()에서 clear하지 않는다.
        self._preview_cache: OrderedDict[Path, tuple[tuple[int, int], QPixmap]] = OrderedDict()
        # BUG-040 후속: np.unique(raw_class_map) 결과(배경 제외 클래스 id 목록)를
        # Path 기준으로 캐시. self._results와 생명주기를 맞춰 _on_run()에서 함께
        # clear, _on_images_removed()에서 함께 evict.
        self._detected_ids_cache: OrderedDict[Path, list[int]] = OrderedDict()
        self._worker: _ZoneInferenceWorker | None = None
        self._post_worker: _ZoneCircleLayoutWorker | None = None   # 배치 '영역 적용' 전용 워커
        self._batch_progress: QProgressDialog | None = None
        self._view_all_worker: _ZoneViewAllWorker | None = None   # "전체 결과 보기" 전용 워커(req6)
        self._view_all_progress: QProgressDialog | None = None
        # BUG-038: 이번 배치의 대상 목록 + 상태가 "done"/"error"로 확정된 경로 —
        # 취소 시 둘의 차집합(아직 processing 아이콘이 남은 이미지)을 pending으로 리셋.
        self._batch_targets: list[Path] = []
        self._batch_completed: set[Path] = set()
        self._batch_errors: set[Path] = set()   # 완료 메시지의 성공 건수 계산용(완료-오류)
        self._detected_ids: list[int] = []   # raw_class_map의 배경(0) 제외 고유 클래스 id
        self._target_class_id: int | None = None   # 현재 선택된 타겟(녹) 클래스 id
        # BUG-070: 이미지별 마지막 타겟 클래스 id(세션 메모리) — 재방문 시 콤보를 복원해
        # 사이드카 편집이 다른 클래스 마스크에 적용되지 않게 한다. _results와 같은 수명.
        self._target_choice: dict[Path, int] = {}
        self._target_classes: list[ClassDef] | None = None   # 일괄 처리(3b)에서 고정 재사용
        self._image_size: tuple[int, int] = (0, 0)   # (w, h) — 원본 이미지 픽셀 크기
        self._threshold_timer = QTimer(self)
        self._threshold_timer.setSingleShot(True)
        self._threshold_timer.setInterval(150)
        self._threshold_timer.timeout.connect(self._on_target_changed)
        # 오버레이 불투명도 슬라이더 디바운스 — inference_tab.py의 opacity 관례(75ms)와 동일
        self._opacity_timer = QTimer(self)
        self._opacity_timer.setSingleShot(True)
        self._opacity_timer.setInterval(75)
        self._opacity_timer.timeout.connect(self._show_overlay_state)
        # ── R-ZONE-3: 사이드카 자동 저장(디바운스) ─────────────────────────────
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(500)
        self._save_timer.timeout.connect(self._flush_state)
        self._save_failed_once = False   # 세션당 1회만 저장 실패 팝업(판단 6)
        # BUG-040: 이미지 전환 시 _setup_target_classes()(→_on_target_changed())가
        # 1회, 뒤따르는 set_state()/clear_circles()의 circles_committed emit이 다시
        # 1회 _recompute_zones()를 트리거해 중복 계산되던 것을 억제하는 플래그.
        self._suppress_recompute = False
        self._ckpt_auto_selected = False
        self._step6_touched = False   # 브러시 그리기/지우기/블랍삭제를 1번이라도 했는가
        self._result_viewed = False   # 결과 분석 팝업을 1번이라도 열었는가
        self._build_ui()
        self._refresh_step_indicator()

    # ── UI 구성 ──────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        self._step_indicator = ZoneStepIndicator()
        root.addWidget(self._step_indicator)

        # ── 상단 툴바 (승인된 목업 순서, Artifact 984ea900 — 이번 세션엔 Artifact
        #    도구가 없어 스펙 문서 "승인된 UI 레이아웃" 절 서술을 그대로 따름):
        #    체크포인트 상태+열기 / ▶ 추론 실행 / 타겟클래스 / AI신뢰도 / 픽셀 threshold /
        #    블랍삭제모드. (오프라인 원 검출 테스트는 2026-08-30 요청으로 삭제됨,
        #    민감도 슬라이더/자동검출 버튼은 2026-10-29 배치 단순화로 삭제됨.)
        #    이미지 열기는 좌측 패널로 이동(C-1). ─
        # 2026-10-30(스펙 1번): 1행으로 재병합 — 텍스트 라벨들을 전부 툴팁으로
        # 옮기고 `_act_circle`(원편집 액션)이 "원 설정" 아키텍처 전환으로 먼저
        # 빠져 폭 여유가 생겨, BUG-021(2026-08-26, 2행 분리 전 최소폭 1588px
        # 초과) 재발 없이 1행으로 되돌릴 수 있게 됐다. 측정 게이트는
        # tests/test_zone_layout_compact_2026_10_30.py 참고.
        ckpt_card = QFrame()
        ckpt_card.setStyleSheet(
            "background:#1f2329;border:1px solid #374151;border-radius:8px;"
        )
        toolbar_row1 = QHBoxLayout(ckpt_card)
        toolbar_row1.setContentsMargins(14, 7, 14, 7)

        self._btn_ckpt = QPushButton(t("zone.btn_ckpt_open"))
        toolbar_row1.addWidget(self._btn_ckpt)
        self._lbl_ckpt_dot = QLabel("●")
        self._lbl_ckpt_dot.setStyleSheet("color:#34d399;font-size:15px;background:transparent;border:none;")
        toolbar_row1.addWidget(self._lbl_ckpt_dot)
        self._lbl_ckpt = QLabel(t("zone.ckpt_none"))
        self._lbl_ckpt.setStyleSheet("color:#9ca3af;")
        self._lbl_ckpt.setMaximumWidth(140)   # 2026-10-30: 긴 파일명이 행을 밀어내는 것 방지 — elide는 _apply_checkpoint()에서
        toolbar_row1.addWidget(self._lbl_ckpt)
        self._lbl_ckpt_badge = QLabel(t("zone.ckpt_auto_badge"))
        self._lbl_ckpt_badge.setStyleSheet(
            "color:#34d399;font-size:11px;background:#0d2318;"
            "border:1px solid #10b981;border-radius:4px;padding:1px 6px;"
        )
        self._lbl_ckpt_badge.hide()
        toolbar_row1.addWidget(self._lbl_ckpt_badge)

        self._infer_progress = QProgressBar()
        self._infer_progress.setFixedWidth(110)
        self._infer_progress.hide()
        toolbar_row1.addWidget(self._infer_progress)

        self._target_name_edit = QLineEdit()
        self._target_name_edit.setPlaceholderText(t("zone.target_name_placeholder"))
        self._target_name_edit.setFixedWidth(120)
        self._target_name_edit.setToolTip(t("zone.target_class_label"))   # 2026-10-30: 라벨 제거, 툴팁으로 흡수
        self._target_name_edit.hide()
        toolbar_row1.addWidget(self._target_name_edit)
        self._target_combo = QComboBox()
        self._target_combo.setFixedWidth(160)
        self._target_combo.setToolTip(t("zone.target_class_label"))
        self._target_combo.hide()
        toolbar_row1.addWidget(self._target_combo)
        toolbar_row1.addStretch()

        # 2026-11-02(스펙 3번): 2026-10-30 1행 통합 라운드에서 라벨을 제거하고
        # 툴팁만 남겼던 것을 다시 노출(폭 여유 확보 — _edit_toolbar가 이 행에서
        # 빠지는 2번 항목과 상쇄). 기존 .tip 툴팁은 중복이 아니므로 그대로 유지.
        toolbar_row1.addWidget(QLabel(t("zone.ai_confidence_label")))
        self._conf_slider = QSlider(Qt.Orientation.Horizontal)
        self._conf_slider.setRange(0, 100)
        self._conf_slider.setValue(int(_DEFAULT_MIN_CONFIDENCE * 100))
        self._conf_slider.setFixedWidth(90)
        self._conf_slider.setToolTip(t("zone.confidence_tip"))
        toolbar_row1.addWidget(self._conf_slider)
        self._lbl_confidence = QLabel(f"{self._conf_slider.value()}%")
        self._lbl_confidence.setFixedWidth(32)
        toolbar_row1.addWidget(self._lbl_confidence)

        toolbar_row1.addWidget(QLabel(t("zone.pixel_threshold_label")))
        self._min_px_spin = QSpinBox()
        self._min_px_spin.setRange(0, 100000)
        self._min_px_spin.setValue(_DEFAULT_MIN_PIXEL_SIZE)
        self._min_px_spin.setSuffix(" px")
        self._min_px_spin.setFixedWidth(90)
        self._min_px_spin.setToolTip(t("zone.pixel_threshold_tip"))
        toolbar_row1.addWidget(self._min_px_spin)

        # 2026-11-02(스펙 1번): "현재 이미지만 추론"을 "추론 실행" 바로 앞으로
        # 이동 — 두 버튼이 행의 맨 끝에 인접하도록.
        self._btn_run_current = QPushButton(t("zone.btn_run_current"))
        self._btn_run_current.setStyleSheet(
            "background:#1e3a5f;border:1.5px solid #60a5fa;border-radius:5px;"
            "padding:6px 18px;color:#93c5fd;font-weight:bold;font-size:13.5px;"
        )   # 2026-11-02: "추론 실행" 버튼과 동일한 스타일(사용자 요청 — 두 버튼 외관 통일)
        self._btn_run_current.setToolTip(t("zone.run_current_tip"))
        toolbar_row1.addWidget(self._btn_run_current)

        # 2026-11-02(스펙 2번): _edit_toolbar(브러시 도구모음)는 이 행에서 빼서
        # 캔버스 헤더(오버레이 불투명도와 같은 행)로 옮긴다 — 아래에서 생성만
        # 하고 toolbar_row1에는 addWidget하지 않음(실제 배치는 canvas_layout 쪽).
        self._edit_toolbar = QToolBar()
        self._edit_toolbar.setIconSize(QSize(20, 20))
        self._edit_toolbar.setStyleSheet(
            "QToolBar QToolButton { min-width:36px; min-height:30px; padding:4px 8px; }"
            "QToolBar QToolButton:checked { background:#1e3a5f; border:1px solid #60a5fa; color:#60a5fa; }"
        )

        # 공유 클러스터(브러시그리기/브러시지우기/영역삭제/pan/undo/브러시크기)는
        # app/widgets/brush_toolbar.py 의 BrushToolbar(show_delete_region=True)에서
        # 가져온다. 2026-10-30: 원(circle) 편집 액션(`_act_circle`)은 "원 설정"
        # 아키텍처 전환으로 메인 캔버스에서 완전히 제거됐다 — 원 편집은 이제
        # "원(Zone) 설정..." 모달(`ZoneRecipeDialog`)에서만 가능. `_TOOL_CIRCLE`은
        # "편집 도구 없음(조회 전용)" 기본 상태를 가리키는 sentinel로만 남는다.
        self._brush_tools = BrushToolbar(self._edit_toolbar, show_delete_region=True)
        self._brush_tools.act_brush.setToolTip(t("zone.tool_brush_tip"))
        self._brush_tools.act_eraser.setToolTip(t("zone.tool_eraser_tip"))
        self._brush_tools.act_delete_region.setToolTip(t("zone.tool_delete_region_tip"))
        self._brush_tools.act_pan.setToolTip(t("zone.tool_pan_tip"))
        self._brush_tools.spin_brush_size.setValue(30)   # Zone 기존 기본값(20이 아님) 유지
        self._brush_tools.spin_brush_size.setSuffix(" px")
        self._brush_tools.spin_brush_size.setToolTip(t("zone.brush_size_tip"))
        self._brush_tools.spin_brush_size.setEnabled(False)
        self._erase_brush_spin = self._brush_tools.spin_brush_size   # 기존 호출부 호환용 별칭

        self._edit_toolbar.addAction(self._brush_tools.act_brush)
        self._edit_toolbar.addAction(self._brush_tools.act_eraser)
        self._edit_toolbar.addAction(self._brush_tools.act_delete_region)
        self._edit_toolbar.addAction(self._brush_tools.act_pan)

        self._edit_tool_actions: tuple[QAction, ...] = (
            self._brush_tools.act_brush, self._brush_tools.act_eraser,
            self._brush_tools.act_delete_region, self._brush_tools.act_pan,
        )
        self._active_tool: str = _TOOL_CIRCLE
        for action in self._edit_tool_actions:
            action.setEnabled(False)

        self._edit_toolbar.addSeparator()
        self._edit_toolbar.addWidget(self._brush_tools.spin_brush_size)   # 2026-10-30: 라벨 제거, spin 자체의 brush_size_tip 툴팁만 유지

        self._edit_toolbar.addSeparator()
        self._act_undo = self._brush_tools.act_undo
        self._act_undo.setToolTip(t("zone.undo_tip"))
        self._act_undo.setEnabled(False)
        self._edit_toolbar.addAction(self._act_undo)

        # 2026-11-02(스펙 4번): 오버레이 보기/숨기기 토글 버튼 — r_analysis_tab.py
        # 289~295행과 동일 패턴(구분선 없이 undo 바로 뒤, 브러시 클러스터
        # 맨 끝, 디자인 권장안 design-log.md 2026-11-02). Zone 탭은 BrushToolbar
        # 밖(이 탭 전용) 로컬 QAction으로 둔다(BrushToolbar 자체는 수정하지 않음).
        self._act_overlay_visible = QAction(svg_icon("eye"), "", self)
        self._act_overlay_visible.setCheckable(True)
        self._act_overlay_visible.setChecked(self._overlay_visible)
        self._act_overlay_visible.setToolTip(t("zone.overlay_visible_tip") + " [F]")
        self._act_overlay_visible.toggled.connect(self._set_overlay_visible)
        self._edit_toolbar.addAction(self._act_overlay_visible)
        # _edit_toolbar의 실제 addWidget()은 canvas_layout(캔버스 헤더 합성 행)
        # 쪽에서 수행한다 — 아래 "중앙 — 캔버스" 블록 참고(스펙 2번).

        self._btn_run = QPushButton(t("zone.run"))
        self._btn_run.setStyleSheet(
            "background:#1e3a5f;border:1.5px solid #60a5fa;border-radius:5px;"
            "padding:6px 18px;color:#93c5fd;font-weight:bold;font-size:13.5px;"
        )
        self._btn_run.setToolTip(t("zone.infer_mode_fixed"))   # 2026-10-30: 상시 라벨이던 추론방식 고정 문구를 툴팁으로 이동
        toolbar_row1.addWidget(self._btn_run)

        root.addWidget(ckpt_card)

        self._lbl_model_info = QLabel("")
        self._lbl_model_info.setStyleSheet(
            "color:#9ca3af; font-size:11px; padding:2px 4px;"
            "background:#1a1d23; border-radius:3px;"
        )
        root.addWidget(self._lbl_model_info)

        self._lbl_target_info = QLabel(t("zone.run_inference_first"))
        self._lbl_target_info.setStyleSheet("color:#9ca3af; font-size:11px;")
        root.addWidget(self._lbl_target_info)

        # ── 커스텀 모델 코드 박스 (툴바 아래, preset이 아닌 체크포인트일 때만 노출) ──
        self._code_box = QGroupBox(t("zone.code_box_title"))
        code_layout = QVBoxLayout(self._code_box)
        self._code_editor = QPlainTextEdit()
        self._code_editor.setPlaceholderText(
            "import torch.nn as nn\n\nclass MyModel(nn.Module):\n    ..."
        )
        code_layout.addWidget(self._code_editor)
        code_btn_row = QHBoxLayout()
        self._btn_validate = QPushButton(t("zone.btn_validate"))
        self._btn_load_code = QPushButton(t("zone.btn_load_code"))
        self._btn_load_code.setEnabled(False)
        code_btn_row.addWidget(self._btn_validate)
        code_btn_row.addWidget(self._btn_load_code)
        code_btn_row.addStretch()
        code_layout.addLayout(code_btn_row)
        self._code_log = QTextEdit()
        self._code_log.setReadOnly(True)
        self._code_log.setMaximumHeight(80)
        code_layout.addWidget(self._code_log)
        self._code_box.hide()
        root.addWidget(self._code_box)

        # ── 좌·중·우 3분할 ───────────────────────────────────────────────────
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)   # BUG-020 수정 — 다른 탭 스플리터(BUG-008)와 동일 조치

        # 좌측 패널(C-1/3a) — 폴더/다중파일 열기 + 경로 표시 + InferenceImageList
        # (추론 탭과 공유하는 완전 독립 위젯, inference_tab.py의 _list_panel/_img_list
        # 구성을 그대로 이식) + 배치 처리 컨트롤(체크박스+버튼, 3b).
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 4, 0)
        header_row = QHBoxLayout()
        self._lbl_images_header = QLabel(t("zone.images_header"))
        self._lbl_images_header.setStyleSheet("color:#60a5fa;font-weight:bold;background:transparent;border:none;")
        header_row.addWidget(self._lbl_images_header)
        header_row.addStretch()
        self._btn_image = QPushButton(t("ui.add_file"))
        self._btn_image.setToolTip(t("ui.add_file.tip"))
        self._btn_folder = QPushButton(t("ui.add_folder"))
        self._btn_folder.setToolTip(t("ui.add_folder.tip"))
        header_row.addWidget(self._btn_image)
        header_row.addWidget(self._btn_folder)
        left_layout.addLayout(header_row)
        self._lbl_folder_path = QLabel(t("zone.no_image_selected"))
        self._lbl_folder_path.setStyleSheet("color:#9ca3af; font-size:11px;")
        self._lbl_folder_path.setWordWrap(True)
        left_layout.addWidget(self._lbl_folder_path)
        self._img_list = InferenceImageList()
        self._img_list.set_multi_select(True)   # "선택 이미지 일괄 처리" 대상 지정용 배선(3b)
        self._img_list.hide()   # count<=1 이면 숨김 — 단일 이미지 워크플로우 회귀 없음
        left_layout.addWidget(self._img_list, stretch=1)

        # ── 배치 컨트롤 (3b) — 좌측 패널 하단, 발견성 개선을 위해 그룹박스로 묶음 ──
        self._batch_box = QGroupBox(t("zone.batch_mode_group"))
        batch_layout = QVBoxLayout(self._batch_box)
        self._btn_recipe = QPushButton(svg_icon("tool_polygon"), t("zone.btn_recipe"))
        self._btn_recipe.setStyleSheet(
            "background:#2b313a;border:1px solid #60a5fa;border-radius:5px;"
            "padding:6px 8px;color:#93c5fd;"
        )
        self._btn_recipe.setToolTip(t("zone.recipe_tip"))
        batch_layout.addWidget(self._btn_recipe)
        self._btn_batch = QPushButton(t("zone.btn_batch").format(n=0))
        self._btn_batch.setEnabled(False)
        self._btn_batch.setToolTip(t("zone.btn_batch_tip"))
        batch_layout.addWidget(self._btn_batch)
        self._lbl_batch_condition = QLabel(t("zone.batch_condition_label"))
        self._lbl_batch_condition.setStyleSheet("color:#9ca3af; font-size:11px;")
        self._lbl_batch_condition.setWordWrap(True)
        batch_layout.addWidget(self._lbl_batch_condition)
        left_layout.addWidget(self._batch_box)

        left.setMinimumWidth(180)   # 2026-10-30(스펙 2번): 다른 탭과 통일 — 폭 상한 제거, 하한만 유지
        splitter.addWidget(left)

        # 중앙 — 캔버스 전용 헤더(편집 툴바) + 캔버스 (가능한 한 크게)
        self._canvas = ZoneCanvas()
        # 2026-10-30: 메인 캔버스는 조회 전용 — 원 편집은 "원(Zone) 설정..."
        # 모달(`ZoneRecipeDialog`)로 이관(해당 모달의 캔버스는 기본값 True 유지).
        self._canvas.set_editing_enabled(False)

        canvas_panel = QWidget()
        canvas_layout = QVBoxLayout(canvas_panel)
        canvas_layout.setContentsMargins(0, 0, 0, 0)
        canvas_layout.setSpacing(0)
        canvas_panel.setStyleSheet(
            "background:#1f2329;border:1px solid #374151;border-radius:8px;"
        )

        # 2026-11-02(스펙 2번, 디자인 권장안 — design-log.md 2026-11-02): 휠
        # 안내 문구는 보조 설명이라 별도의 얇은 행으로 분리 유지(1행 완전
        # 통합 시 창 축소에서 핵심 컨트롤보다 먼저 깨짐) — 병합 대상은
        # ckpt_card에서 빼낸 _edit_toolbar(브러시 도구모음)와 오버레이
        # 불투명도 둘뿐.
        toolbar_header = QWidget()
        toolbar_header.setStyleSheet("background:#1f2329;border:none;border-bottom:1px solid #374151;")
        toolbar_header_layout = QHBoxLayout(toolbar_header)
        toolbar_header_layout.setContentsMargins(8, 5, 8, 5)
        self._lbl_wheel_hint = QLabel(t("zone.wheel_hint"))
        self._lbl_wheel_hint.setStyleSheet("color:#9ca3af;font-size:10.5px;")
        toolbar_header_layout.addWidget(self._lbl_wheel_hint)
        toolbar_header_layout.addStretch()
        canvas_layout.addWidget(toolbar_header)

        opacity_row = QWidget()
        opacity_row.setStyleSheet("background:#1f2329;border:none;border-bottom:1px solid #374151;")
        opacity_row_layout = QHBoxLayout(opacity_row)
        opacity_row_layout.setContentsMargins(8, 4, 8, 4)
        opacity_row_layout.addWidget(self._edit_toolbar)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setStyleSheet("color:#374151;")
        opacity_row_layout.addWidget(sep)

        opacity_row_layout.addWidget(QLabel(t("common.overlay_opacity_label")))
        self._overlay_opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self._overlay_opacity_slider.setRange(0, 100)
        self._overlay_opacity_slider.setValue(int(self._overlay_opacity * 100))
        self._overlay_opacity_slider.setFixedWidth(90)
        self._lbl_overlay_opacity_pct = QLabel(f"{self._overlay_opacity_slider.value()}%")
        self._lbl_overlay_opacity_pct.setFixedWidth(36)
        opacity_row_layout.addWidget(self._overlay_opacity_slider)
        opacity_row_layout.addWidget(self._lbl_overlay_opacity_pct)
        opacity_row_layout.addStretch()
        self._overlay_opacity_slider.valueChanged.connect(self._on_overlay_opacity_changed)
        canvas_layout.addWidget(opacity_row)

        canvas_layout.addWidget(self._canvas, stretch=1)

        # BUG-048 수정: 좌측 패널을 스플리터로 크게 넓히면 canvas_panel이
        # 좁아져 opacity_row(_edit_toolbar + 구분선 + 오버레이 불투명도
        # 라벨/슬라이더/%) 전체를 담지 못하고, QToolBar 표준 오버플로가
        # undo/eye 버튼을 "…" 안에 숨겨버린다(발견성 저하). 실측(offscreen
        # QPA, opacity_row.sizeHint().width()) = 744px — 이 값보다 canvas_panel이
        # 좁아지지 않게 최소폭을 744+36(여유)=780으로 고정한다.
        canvas_panel.setMinimumWidth(780)
        splitter.addWidget(canvas_panel)

        # 우측 — 원/존 목록 (R2/R3 로직 그대로, 컨테이너 위치만 이동)
        side = QWidget()
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(4, 0, 0, 0)
        side_layout.addWidget(QLabel(t("zone.circle_list_label")))
        self._circle_list = QListWidget()
        self._circle_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._circle_list.customContextMenuRequested.connect(self._on_circle_list_context_menu)
        side_layout.addWidget(self._circle_list, stretch=1)
        side_layout.addWidget(QLabel(t("zone.zone_list_label")))
        self._zone_list = QListWidget()
        self._zone_list.setToolTip(t("zone.zone_list_tip"))
        self._zone_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._zone_list.customContextMenuRequested.connect(self._on_zone_list_context_menu)
        side_layout.addWidget(self._zone_list, stretch=2)   # 2026-10-30(스펙 2번): 1:2 — 존별 비율이 더 자주 쓰임
        self._lbl_selected_blob = QLabel("")
        self._lbl_selected_blob.setWordWrap(True)
        self._lbl_selected_blob.setStyleSheet("color:#fbbf24; font-size:11px;")
        side_layout.addWidget(self._lbl_selected_blob)
        self._btn_export_single = QPushButton(t("zone.btn_export_single"))
        self._btn_export_single.setStyleSheet(
            "background:#1e3a5f;border:1.5px solid #60a5fa;border-radius:5px;"
            "padding:7px 8px;color:#93c5fd;font-weight:bold;"
        )
        self._btn_export_single.setToolTip(t("zone.export_single_tip"))
        side_layout.addWidget(self._btn_export_single)
        self._btn_view_all = QPushButton(t("zone.btn_view_all"))
        self._btn_view_all.setToolTip(t("zone.view_all_tip"))
        self._btn_view_all.setEnabled(False)
        side_layout.addWidget(self._btn_view_all)
        self._btn_save_all_images = QPushButton(svg_icon("export"), t("zone.btn_save_all_images"))
        self._btn_save_all_images.setToolTip(t("zone.save_all_images_tip"))
        side_layout.addWidget(self._btn_save_all_images)
        side.setMinimumWidth(160)   # 2026-10-30(스펙 2번): 폭 상한 제거, 하한만 유지
        splitter.addWidget(side)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([200, 700, 180])
        root.addWidget(splitter, stretch=1)

        # ── 시그널 ───────────────────────────────────────────────────────────
        self._btn_image.clicked.connect(self._on_select_image)
        self._btn_folder.clicked.connect(self._on_select_folder)
        self._img_list.image_selected.connect(self._on_list_image_selected)
        self._img_list.selection_changed.connect(self._update_batch_button_label)
        self._img_list.display_changed.connect(self._update_batch_button_label)
        self._img_list.display_changed.connect(self._update_batch_button_state)
        self._img_list.images_removed.connect(self._on_images_removed)
        self._btn_recipe.clicked.connect(self._on_open_recipe_dialog)
        self._btn_batch.clicked.connect(self._on_batch_process)
        self._btn_ckpt.clicked.connect(self._on_select_checkpoint)
        self._btn_validate.clicked.connect(self._on_validate)
        self._btn_load_code.clicked.connect(self._on_load_code)
        self._btn_run.clicked.connect(self._on_run)
        self._btn_run_current.clicked.connect(self._on_run_current)
        self._target_name_edit.editingFinished.connect(self._on_target_changed)
        self._target_combo.currentIndexChanged.connect(self._on_target_changed)
        self._conf_slider.valueChanged.connect(
            lambda v: self._lbl_confidence.setText(f"{v}%")
        )
        self._conf_slider.valueChanged.connect(lambda _v: self._threshold_timer.start())
        self._min_px_spin.valueChanged.connect(lambda _v: self._threshold_timer.start())
        self._canvas.circles_changed.connect(self._refresh_circle_list)
        self._canvas.circles_committed.connect(self._recompute_zones)
        self._canvas.circles_changed.connect(self._update_batch_button_state)
        # R-ZONE-3: 원편집/블랍삭제/브러시스트로크 3개 시그널 전부 편집마다
        # 디바운스 타이머를 재시작(annotation_canvas.py의 자동 저장 패턴과 동일).
        self._canvas.circles_changed.connect(lambda: self._save_timer.start())
        self._canvas.blob_deleted.connect(lambda: self._save_timer.start())
        self._canvas.erase_changed.connect(lambda: self._save_timer.start())
        self._canvas.circle_selected.connect(self._on_canvas_circle_selected)
        self._canvas.zone_clicked.connect(self._on_canvas_zone_clicked)
        self._canvas.blob_deleted.connect(self._on_blob_deleted)
        self._canvas.blob_clicked.connect(self._on_canvas_blob_clicked)
        self._brush_tools.tool_changed.connect(self._set_tool)
        self._brush_tools.undo_requested.connect(self._canvas.undo)
        self._erase_brush_spin.valueChanged.connect(self._canvas.set_erase_brush_size)
        self._canvas.erase_changed.connect(self._recompute_zones)
        self._canvas.overlay_toggle_requested.connect(self._toggle_overlay)
        # Undo 버튼 활성/비활성 갱신 — 신규 시그널을 발명하지 않고 상태를 바꿀 수
        # 있는 기존 세 시그널(원변경/블랍삭제/지우기)에 편승한다(스펙 판단 1).
        self._canvas.circles_changed.connect(self._update_undo_button_state)
        self._canvas.blob_deleted.connect(self._update_undo_button_state)
        self._canvas.erase_changed.connect(self._update_undo_button_state)
        self._circle_list.currentRowChanged.connect(self._on_list_row_selected)
        self._zone_list.currentRowChanged.connect(self._on_zone_row_selected)
        self._btn_export_single.clicked.connect(self._on_export_single)
        self._btn_view_all.clicked.connect(self._on_view_all_results)
        self._btn_save_all_images.clicked.connect(self._on_save_all_images)
        # 스텝 인디케이터 — 신규 시그널 없이 기존 호출부에 편승(주석 위 Undo 관례와 동일 패턴).
        self._canvas.circles_changed.connect(self._refresh_step_indicator)
        self._canvas.blob_deleted.connect(self._mark_step6_touched)
        self._canvas.erase_changed.connect(self._mark_step6_touched)

    # ── 슬롯 — 이미지 / 체크포인트 선택 (C-1) ────────────────────────────────

    def _on_select_image(self) -> None:
        """다중 파일 선택 — inference_tab._on_select_file과 동일 패턴."""
        paths, _ = QFileDialog.getOpenFileNames(
            self, t("zone.select_image_title"), "",
            "Images (*.jpg *.jpeg *.png *.bmp *.tiff *.tif)"
        )
        if not paths:
            return
        self._img_list.load_files([Path(p) for p in paths], append=True)
        self._lbl_folder_path.setText(
            t("zone.files_selected_count").format(n=len(paths)) if len(paths) > 1
            else str(Path(paths[0]).parent)
        )
        self._lbl_folder_path.setStyleSheet("color:#e5e7eb; font-size:11px;")
        self._after_list_load()

    def _on_select_folder(self) -> None:
        """폴더 열기 — 하위 폴더 포함 재귀 스캔(InferenceImageList.load_folder)."""
        folder = QFileDialog.getExistingDirectory(self, t("browser.add_folder_dialog_title"))
        if not folder:
            return
        self._img_list.load_folder(Path(folder), append=True)
        if self._img_list.count() == 0:
            QMessageBox.information(
                self, t("browser.no_images_title"), t("zone.no_images_recursive_msg")
            )
            return
        self._lbl_folder_path.setText(folder)
        self._lbl_folder_path.setStyleSheet("color:#e5e7eb; font-size:11px;")
        self._after_list_load()

    def _after_list_load(self) -> None:
        # 목록은 이미지가 2장 이상일 때만 표시 — 단일 이미지 워크플로우는 목록
        # 없이 그대로 동작(회귀 없음, 스펙 C-1 명시).
        self._img_list.setVisible(self._img_list.count() > 1)
        self._lbl_images_header.setText(t("zone.images_header_count").format(n=self._img_list.count()))
        self._refresh_step_indicator()

    def _on_images_removed(self, removed: list[Path]) -> None:
        """목록에서 이미지가 제거됐을 때 — 추론 결과 캐시를 정리하고, 현재
        로드된 이미지가 삭제 대상이면 캔버스를 비운다(메모리/상태 누수 방지)."""
        for p in removed:
            self._results.pop(p, None)
            self._target_cache.pop(p, None)
            self._target_choice.pop(p, None)
            self._preview_cache.pop(p, None)
            self._detected_ids_cache.pop(p, None)
        if self._image_path in removed:
            self._image_path = None
            self._last_result = None
            self._image_size = (0, 0)
            self._original_pixmap = None
            self._canvas.set_image_size(*self._image_size)
            self._canvas.clear()
            for action in self._edit_tool_actions:
                action.setEnabled(False)
            self._canvas.set_blob_data(None, None)
            self._canvas.set_highlight_rect(None)
            self._lbl_selected_blob.setText("")
        self._lbl_images_header.setText(t("zone.images_header_count").format(n=self._img_list.count()))
        self._refresh_step_indicator()

    def _on_list_image_selected(self, path: Path) -> None:
        """목록에서 이미지를 클릭(단일 선택 또는 load_folder/load_files 직후 자동
        선택)했을 때 — 기존 단일 이미지 로드 로직 그대로 재사용. 자동 추론은
        실행하지 않는다(스펙 명시 — 수동 '▶ 추론 실행' 트리거 유지).

        R-ZONE-3: 이미지 전환 전 이전 이미지의 편집 상태를 동기 flush하고,
        새 이미지는 타겟 클래스 구성 이후 사이드카가 있으면 복원한다."""
        if (self._image_path is not None and self._image_path != path
                and self._save_timer.isActive()):
            self._save_timer.stop()
            self._flush_state()   # 전환 전 동기 flush(annotation_canvas.load_image()와 동일 패턴)
        self._image_path = path
        self._last_result = self._results.get(path)
        try:
            cached_preview = self._preview_cache.get(path)
            if cached_preview is not None:
                # BUG-040 후속: 같은 이미지 재선택 — 디코드+리사이즈 스킵
                self._image_size, self._original_pixmap = cached_preview
                self._preview_cache.move_to_end(path)
            else:
                with Image.open(str(path)) as im:
                    rgb_im = im.convert("RGB")
                    self._image_size = rgb_im.size   # (w, h)
                    if self._last_result is not None:
                        # 같은 디코딩으로 _resized_original 캐시도 채운다(20MP 재디코딩 제거).
                        # thumbnail()은 in-place 변형이므로 원본에서 먼저 리사이즈한다.
                        small_size = engine.overlay_size(self._last_result.class_map.shape)
                        small = np.array(rgb_im.resize(small_size, Image.BILINEAR), dtype=np.uint8)
                        small.setflags(write=False)
                        self._put_orig_small((path, small_size), small)
                    rgb_im.thumbnail((_PREVIEW_MAX_DIM, _PREVIEW_MAX_DIM), Image.BILINEAR)
                    preview_rgb = np.array(rgb_im)
                self._original_pixmap = _rgb_to_qpixmap(preview_rgb)
                self._preview_cache[path] = (self._image_size, self._original_pixmap)
                self._preview_cache.move_to_end(path)
                if len(self._preview_cache) > _PREVIEW_CACHE_MAX:
                    self._preview_cache.popitem(last=False)
            self._canvas.set_image_size(*self._image_size)
            self._canvas.set_pixmap(self._original_pixmap)
            self._brush_tools.act_pan.setEnabled(True)
            # 2026-10-30: 원(circle) 편집은 더 이상 메인 캔버스에서 하지 않는다
            # (아키텍처 전환, 번복 — "원(Zone) 설정..." 모달에서만 가능).
        except Exception:
            self._image_size = (0, 0)
            self._original_pixmap = None
            self._canvas.set_image_size(*self._image_size)
            self._canvas.clear()
            for action in self._edit_tool_actions:
                action.setEnabled(False)
        self._canvas.set_blob_data(None, None)
        self._canvas.set_highlight_rect(None)
        self._lbl_selected_blob.setText("")
        self._set_tool(_TOOL_CIRCLE)
        for action in (self._brush_tools.act_brush, self._brush_tools.act_eraser,
                       self._brush_tools.act_delete_region):
            action.setEnabled(False)
        self._update_undo_button_state()   # set_blob_data가 undo 스택을 비웠으므로 즉시 반영
        if self._last_result is not None:
            # BUG-040: 이 호출이 내부적으로 트리거하는 _recompute_zones()는 아래
            # set_state()/clear_circles()가 복원 전 원(circle) 상태 기준으로 계산한
            # 결과라 곧바로 버려진다 — 억제해서 최종 1회만 돌게 한다.
            self._suppress_recompute = True
            try:
                self._setup_target_classes(self._last_result)   # set_blob_data(labels,stats) 재호출
            finally:
                self._suppress_recompute = False
        # R-ZONE-3: 사이드카 복원은 반드시 _setup_target_classes() 이후에 수행해야
        # 한다 — set_blob_data()가 manual_strokes/undo 스택을 초기화하므로, 순서가
        # 바뀌면 방금 복원한 상태를 다시 지워버리는 사고가 난다(스펙 "순서 주의").
        cached = zstate.load_state(path)
        if cached is not None:
            self._canvas.set_state(cached)
        else:
            self._canvas.clear_circles()     # 사이드카 없으면 기존처럼 빈 캔버스

    def _flush_state(self) -> None:
        """현재 이미지의 편집 상태를 사이드카에 즉시 저장 — 디바운스 타이머
        콜백 또는 이미지 전환 직전 동기 호출 둘 다 이 함수 하나로 처리
        (`annotation_canvas.py`의 `_do_save()`와 동일 역할, R-ZONE-3 판단 1)."""
        if self._image_path is None:
            return
        try:
            zstate.save_state(self._image_path, self._canvas.get_state())
        except OSError as exc:
            log.warning(f"Zone 상태 저장 실패 — {self._image_path}: {exc}")
            if not self._save_failed_once:   # 세션당 1회만 표면화(판단 6)
                self._save_failed_once = True
                QMessageBox.warning(
                    self, t("zone.save_failed_title"),
                    t("zone.save_failed_msg").format(folder=self._image_path.parent)
                )

    def _on_select_checkpoint(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, t("zone.select_checkpoint_title"), "", "Checkpoint (*.pt)"
        )
        if not path:
            return
        self._ckpt_auto_selected = False
        self._apply_checkpoint(Path(path))

    def set_default_checkpoint(self, path: Path | None) -> None:
        """탭 진입 시 외부(추론 탭)에서 넘겨주는 기본값 — 이미 사용자가 뭔가
        선택해둔 상태(self._ckpt_path is not None)면 아무 것도 하지 않는다."""
        if path is None or self._ckpt_path is not None:
            return
        self._ckpt_auto_selected = True
        self._apply_checkpoint(path)

    def _apply_checkpoint(self, path: Path) -> None:
        self._ckpt_path = path
        # 2026-10-30(스펙 1번): lbl_ckpt는 폭 상한(140px)이 있어 긴 파일명을 elide —
        # 풀네임은 툴팁으로.
        fm = self._lbl_ckpt.fontMetrics()
        elided = fm.elidedText(
            self._ckpt_path.name, Qt.TextElideMode.ElideMiddle, self._lbl_ckpt.maximumWidth()
        )
        self._lbl_ckpt.setText(elided)
        self._lbl_ckpt.setToolTip(self._ckpt_path.name)
        self._lbl_ckpt.setStyleSheet("color:#e5e7eb;")
        self._model = None
        self._code_box.hide()

        meta = load_checkpoint_meta(self._ckpt_path)
        label = model_source_label(meta.model_source)

        if meta.model_source.startswith("preset:"):
            model = load_model_from_ckpt(self._ckpt_path)
            if model is not None:
                self._model = model
                # 2026-10-30(스펙 1번): 성공(초록) 상태는 본문 안내줄을 숨기고
                # 같은 문구를 상시 노출되는 상태점(●) 툴팁으로 흡수한다 —
                # "자동" 배지와 나란히 중복 노출되던 걸 제거(auto/manual 무관).
                info_text = t("zone.ckpt_auto_ready").format(label=label)
                self._lbl_model_info.setText(info_text)
                self._lbl_model_info.setStyleSheet(
                    "color:#34d399; font-size:11px; padding:2px 4px;"
                )
                self._lbl_model_info.hide()
                self._lbl_ckpt_dot.setToolTip(info_text)
            else:
                self._lbl_model_info.show()
                self._lbl_model_info.setText(t("zone.preset_load_failed").format(label=label))
                self._lbl_model_info.setStyleSheet(
                    "color:#f87171; font-size:11px; padding:2px 4px;"
                )
                self._lbl_ckpt_dot.setToolTip("")
                self._code_box.show()
        else:
            reason = t("zone.reason_custom_model") if meta.model_source == "loaded" else t("zone.reason_no_model_info")
            self._lbl_model_info.show()
            self._lbl_model_info.setText(
                t("zone.paste_code_hint").format(reason=reason)
            )
            self._lbl_model_info.setStyleSheet(
                "color:#fbbf24; font-size:11px; padding:2px 4px;"
            )
            self._lbl_ckpt_dot.setToolTip("")
            self._code_box.show()

        self._lbl_ckpt_badge.setVisible(self._ckpt_auto_selected)
        self._refresh_step_indicator()

    # ── 슬롯 — 커스텀 모델 코드 (Validate → Load, save_user_code 호출 안 함) ──

    def _on_validate(self) -> None:
        code = self._code_editor.toPlainText().strip()
        self._code_log.clear()
        if not code:
            self._log_code(t("zone.code_empty"), "#fbbf24")
            return
        result = validate(code)
        for err in result.errors:
            self._log_code(f"[ERR] {err}", "#f87171")
        for warn in result.warnings:
            self._log_code(f"[WARN] {warn}", "#fbbf24")
        if result.ok:
            self._log_code(t("zone.validate_ok").format(name=result.model_class_name), "#10b981")
            self._btn_load_code.setEnabled(True)
        else:
            self._log_code(t("zone.validate_failed").format(n=len(result.errors)), "#f87171")
            self._btn_load_code.setEnabled(False)

    def _on_load_code(self) -> None:
        code = self._code_editor.toPlainText().strip()
        result = load_from_code(code)   # save_user_code() 호출하지 않음 — 세션 메모리에만 유지
        if not result.ok:
            self._log_code(t("zone.load_failed").format(error=result.error), "#f87171")
            return
        self._model = result.model
        self._log_code(
            t("zone.load_ok").format(name=result.class_name, params=f"{result.num_params:,}"),
            "#10b981",
        )
        self._lbl_model_info.setText(t("zone.custom_model_loaded").format(name=result.class_name))
        self._lbl_model_info.setStyleSheet(
            "color:#34d399; font-size:11px; padding:2px 4px;"
        )

    def _log_code(self, msg: str, color: str) -> None:
        self._code_log.append(f'<span style="color:{color}">{msg}</span>')

    # ── 슬롯 — 추론 실행 ──────────────────────────────────────────────────────

    def _on_run(self) -> None:
        self._run_inference(current_only=False)

    def _on_run_current(self) -> None:
        """"현재 이미지만 추론"(스펙 8번) — 리스트가 로드돼 있어도 지금 화면의
        이미지 1장만 대상으로 한다. 공유 가드/워커 배선은 `_run_inference()`에
        위임해 `_on_run()`과 완전히 동일한 경로를 재사용한다(DRY)."""
        self._run_inference(current_only=True)

    def _run_inference(self, current_only: bool) -> None:
        if self._image_path is None:
            QMessageBox.warning(self, t("infer.no_image_title"), t("zone.no_image_msg"))
            return
        if self._ckpt_path is None:
            QMessageBox.warning(self, t("infer.no_ckpt_title"), t("zone.no_ckpt_msg"))
            return
        if self._model is None:
            QMessageBox.warning(
                self, t("infer.no_model_title"), t("zone.no_model_msg"),
            )
            return

        if not prompt_gpu_availability(self, t("zone.feature_name")):
            return

        if not self._canvas.get_circles():
            reply = QMessageBox.question(
                self, t("zone.no_region_title"),
                t("zone.no_region_msg"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        paths = [self._image_path] if current_only else (self._img_list.paths() or [self._image_path])
        # 2026-10-30(스펙 8번): 예전엔 항상 .clear()로 전체를 비웠지만, "현재
        # 이미지만 추론"은 이름대로 다른 이미지의 기존 결과를 건드리면 안 된다 —
        # 재추론 대상 경로만 선택적으로 evict(전체 추론도 paths가 곧 전체
        # 목록이라 결과는 기존 .clear()와 동일, 회귀 없음).
        for p in paths:
            self._results.pop(p, None)
            self._target_cache.pop(p, None)   # R-PERF-1: 재추론 대상은 이전 캐시가 무의미
            self._target_choice.pop(p, None)   # BUG-070: 재추론하면 기존처럼 첫 클래스부터
            self._detected_ids_cache.pop(p, None)   # BUG-040 후속: raw_class_map 의존 — 재추론 시 무효화
        self._btn_view_all.setEnabled(bool(self._results))
        self._btn_run.setEnabled(False)
        self._btn_run_current.setEnabled(False)
        self._btn_run.setText(t("zone.running"))
        self._infer_progress.setRange(0, len(paths))
        self._infer_progress.setValue(0)
        self._infer_progress.setFormat("0/%d (0%%)" % len(paths))
        self._infer_progress.setToolTip("")
        self._infer_progress.show()
        self._infer_elapsed = QElapsedTimer()
        self._infer_elapsed.start()
        self._worker = _ZoneInferenceWorker(
            self._model, paths, self._ckpt_path
        )
        self._worker.result_ready.connect(self._on_inference_result)
        self._worker.failed.connect(
            lambda path, message: log.error(f"존 분석 추론 실패 — {path}: {message}")
        )
        self._worker.finished.connect(self._on_inference_finished)
        self._worker.start()
        self._refresh_step_indicator()

    def _on_inference_result(self, path: Path, result: InferenceResult,
                             done: int, total: int) -> None:
        self._results[path] = result
        self._btn_view_all.setEnabled(bool(self._results))
        self._infer_progress.setValue(done)
        self._infer_progress.setFormat(f"{done}/{total} (%p%)")   # 폭(110px) 유지 — 바 안엔 퍼센트까지만
        if done > 0:
            avg_ms = self._infer_elapsed.elapsed() / done
            remain_s = max(0, avg_ms * (total - done) / 1000.0)
            m, s = divmod(int(remain_s), 60)
            eta_txt = t("zone.eta_minutes").format(m=m, s=s) if m else t("zone.eta_seconds").format(s=s)
            self._infer_progress.setToolTip(eta_txt)   # ETA는 호버로 확인(디자인 확인 2026-10-03#3)
        # BUG-065: 새 추론 결과 = 그 이미지의 수동 편집(브러시·영역 삭제) 초기화,
        # 원 설정은 유지. 캐시 재표시(_on_list_image_selected)는 이 경로를 타지 않는다.
        if path == self._image_path:
            self._last_result = result
            self._setup_target_classes(result)   # set_blob_data가 캔버스 편집·undo 초기화
            self._save_timer.stop()
            self._flush_state()                  # 사이드카에도 즉시 반영
        else:
            state = zstate.load_state(path)
            if state is not None:
                state.update(removed_blob_ids=set(), removed_points=[],
                             erase_strokes=[], manual_strokes=[])
                try:
                    zstate.save_state(path, state)
                except OSError as exc:
                    log.warning(f"Zone 편집 초기화 저장 실패 — {path}: {exc}")

    def _on_inference_finished(self) -> None:
        self._btn_run.setEnabled(True)
        self._btn_run_current.setEnabled(True)
        self._btn_run.setText(t("zone.run_all"))
        self._infer_progress.setFormat(
            t("zone.infer_done_format").format(done=len(self._results), total=self._infer_progress.maximum())
        )
        self._worker = None
        self._refresh_step_indicator()

    # ── 타겟(녹) 클래스 즉석 구성 (판단 4) ────────────────────────────────────

    def _setup_target_classes(self, result: InferenceResult) -> None:
        # BUG-040 C: set()+ravel().tolist()는 numpy 배열 전체를 python list/set으로
        # 변환해 느리다 — np.unique()는 순수 numpy 연산이라 훨씬 빠르고 이미 정렬된
        # 결과를 반환한다(동작 동일, sorted() 불필요해짐).
        # BUG-040 후속: 호출 시점에 self._image_path는 항상 이 result에 대응하는
        # 경로다(두 호출부 모두 _setup_target_classes() 전에 self._image_path를
        # 먼저 맞춰둔다) — 같은 이미지를 재방문하면 np.unique() 재계산을 스킵.
        cached_ids = self._detected_ids_cache.get(self._image_path)
        if cached_ids is not None:
            ids = cached_ids
            self._detected_ids_cache.move_to_end(self._image_path)
        else:
            ids = [int(i) for i in np.unique(result.raw_class_map) if i != 0]
            if self._image_path is not None:
                self._detected_ids_cache[self._image_path] = ids
                self._detected_ids_cache.move_to_end(self._image_path)
                if len(self._detected_ids_cache) > _DETECTED_IDS_CACHE_MAX:
                    self._detected_ids_cache.popitem(last=False)
        self._detected_ids = ids

        self._target_name_edit.hide()
        self._target_combo.hide()

        if not ids:
            self._lbl_target_info.setText(t("zone.no_class_detected"))
            # target_class_id/set_blob_data를 먼저 리셋해야 _show_overlay_state() →
            # _ai_and_final_masks()가 이전 타겟의 stale 보정(수동 스트로크)을 새
            # class_map에 잘못 섞어 쓰지 않는다(target_class_id=None이면 바로 (None,None)
            # 반환해 plain reblend로 떨어짐).
            self._target_class_id = None
            self._canvas.set_blob_data(None, None)
            self._show_overlay_state()
            self._canvas.set_highlight_rect(None)
            self._lbl_selected_blob.setText("")
            self._set_tool(_TOOL_CIRCLE)
            for action in (self._brush_tools.act_brush, self._brush_tools.act_eraser,
                           self._brush_tools.act_delete_region):
                action.setEnabled(False)
            self._update_undo_button_state()   # set_blob_data가 undo 스택을 비웠으므로 즉시 반영
            self._recompute_zones()
            return

        if len(ids) == 1:
            self._target_name_edit.blockSignals(True)
            self._target_name_edit.setText("class_1")
            self._target_name_edit.blockSignals(False)
            self._target_name_edit.show()
            self._lbl_target_info.setText(t("zone.class_detected_single").format(id=ids[0]))
        else:
            self._target_combo.blockSignals(True)
            self._target_combo.clear()
            for i, cid in enumerate(ids):
                self._target_combo.addItem(f"class_{i + 1} (id={cid})", cid)
            prev = self._target_combo.findData(self._target_choice.get(self._image_path))
            self._target_combo.setCurrentIndex(max(prev, 0))   # BUG-070: 이 이미지의 마지막 타겟 복원
            self._target_combo.blockSignals(False)
            self._target_combo.show()
            self._lbl_target_info.setText(t("zone.class_detected_multi").format(n=len(ids)))

        self._on_target_changed()

    def _on_target_changed(self) -> None:
        if self._last_result is None or not self._detected_ids:
            return

        if len(self._detected_ids) == 1:
            cid = self._detected_ids[0]
            name = self._target_name_edit.text().strip() or "class_1"
        else:
            cid = self._target_combo.currentData()
            if cid is None:
                return
            idx = self._target_combo.currentIndex()
            name = f"class_{idx + 1}"

        classes = [
            ClassDef(0, "background", DEFAULT_PALETTE[0]),
            ClassDef(cid, name, DEFAULT_PALETTE[cid % len(DEFAULT_PALETTE)]),
        ]
        self._target_classes = classes   # 일괄 처리(3b)가 모든 이미지에 고정으로 재사용
        min_confidence = self._conf_slider.value() / 100.0
        min_pixel_size = self._min_px_spin.value()
        cache_key = (cid, min_confidence, min_pixel_size)
        cached = self._target_cache.get(self._image_path)
        try:
            if cached is not None and cached[0] == cache_key:
                # R-PERF-1: 캐시 적중 — refilter(디스크 재디코딩 포함)/
                # compute_blob_labels(cv2 connected-components) 재계산을 스킵한다.
                _, result, labels, stats = cached
                self._target_cache.move_to_end(self._image_path)   # BUG-039: LRU 갱신
            else:
                result = engine.refilter(
                    self._last_result.raw_class_map,
                    self._last_result.confidence_map,
                    self._image_path,
                    min_confidence=min_confidence,
                    min_pixel_size=min_pixel_size,
                    opacity=0.5,
                    classes=classes,
                    build_overlay=False,   # 오버레이는 _show_overlay_state→_reblend_overlay가 채운다(20MP 재디코딩 회피)
                )
                # 타겟 클래스가 (재)선택될 때마다 블랍 라벨맵을 새로 계산한다 — 라벨
                # id는 마스크에 종속적이라 클래스가 바뀌면 이전 삭제 이력은 무의미
                # (`ZoneCanvas.set_blob_data`가 삭제 이력도 함께 초기화).
                # class_map(threshold 적용 후)을 기준으로 삼아야 한다 — raw_class_map을
                # 쓰면 AI신뢰도/픽셀크기 threshold가 존 퍼센티지·블랍 계산에 전혀
                # 반영되지 않는 버그가 된다(오버레이 화면만 바뀌고 숫자는 그대로).
                target_mask = result.class_map == cid
                labels, stats, _ = compute_blob_labels(target_mask)
                self._target_cache[self._image_path] = (cache_key, result, labels, stats)
                self._target_cache.move_to_end(self._image_path)
                if len(self._target_cache) > _TARGET_CACHE_MAX:
                    self._target_cache.popitem(last=False)   # BUG-039: 가장 오래된 항목 제거
            self._last_result = result
            self._target_class_id = cid
            if self._image_path is not None:
                self._target_choice[self._image_path] = cid
            # set_blob_data()가 removed_blob_ids/manual_strokes를 리셋한 *다음*에
            # 재합성해야 _ai_and_final_masks()가 이전 타겟의 stale 보정을 섞어
            # 쓰지 않는다(set_blob_data가 먼저였다면 reblend가 옛 보정을 반영할 수 있음).
            self._canvas.set_blob_data(labels, stats)
            if not self._suppress_recompute:   # perf D5: 전환 중이면 복원 뒤 _recompute_zones가 합성
                self._show_overlay_state()
            self._canvas.set_highlight_rect(None)
            self._lbl_selected_blob.setText("")
            for action in (self._brush_tools.act_brush, self._brush_tools.act_eraser,
                           self._brush_tools.act_delete_region):
                action.setEnabled(True)
            self._update_undo_button_state()   # set_blob_data가 undo 스택을 비웠으므로 즉시 반영
            self._recompute_zones()
        except Exception as exc:
            log.exception("존 분석 타겟 클래스 재필터링 실패")
            QMessageBox.critical(self, t("zone.refilter_error_title"), str(exc))

    def _toggle_overlay(self) -> None:
        self._set_overlay_visible(not self._overlay_visible)

    def _set_overlay_visible(self, visible: bool) -> None:
        """"값을 정하는" 로직(req4) — _toggle_overlay()의 반전 로직과 분리해
        QAction.toggled(bool)과 1:1로 맞물릴 수 있게 한다. 버튼↔F키 양방향
        동기화: 값이 바뀌면 QAction의 체크 상태도 함께 갱신(이미 일치하면
        재귀 호출 없이 그대로 둠)."""
        self._overlay_visible = visible
        self._show_overlay_state()
        if self._act_overlay_visible.isChecked() != visible:
            self._act_overlay_visible.setChecked(visible)

    def _show_overlay_state(self) -> None:
        if self._overlay_visible and self._last_result is not None:
            self._reblend_overlay()
            self._canvas.set_pixmap(
                QPixmap.fromImage(self._last_result.overlay_image), preserve_view=True
            )
        elif self._original_pixmap is not None:
            self._canvas.set_pixmap(self._original_pixmap, preserve_view=True)

    def _reblend_overlay(self) -> None:
        """현재 슬라이더 opacity로 overlay_image를 다시 합성(모델 재실행 없음, forward pass
        없는 numpy/cv2 합성만 — _show_overlay_state() 호출마다 매번 거쳐도 비용이 크지 않음).
        슬라이더 값이 이미지 전환/재추론에도 유지되도록(요구사항) 여기서 항상 반영한다.

        브러시로 그리기/지우기를 커밋하면(사용자 요구사항: "검출된 결과물에 브러시로
        그 결과물을 수정") 그 영역이 AI가 원래 그 색으로 검출했던 것과 완전히 동일한
        색·불투명도로 보이도록, 보정된 class_map 사본으로 다시 컬러화한다 — 원본
        self._last_result.class_map 등은 건드리지 않는다(사본에만 적용)."""
        if self._last_result is None or self._image_path is None:
            return
        try:
            # perf D4: 클래스 색은 라벨링 탭에서 바뀔 수 있어 지금처럼 매번 읽고 키에 넣는다.
            classes = engine.load_classes()
            classes_key = tuple((c.class_id, tuple(c.color)) for c in classes)
            class_map = self._last_result.class_map
            ai_mask, final_mask = self._ai_and_final_masks()
            has_edit = ai_mask is not None and final_mask is not None
            mask_key = self._mask_key() if has_edit else (id(class_map), None, self._canvas.edit_revision())
            layer_key = (mask_key, classes_key)
            full_key = (layer_key, self._overlay_opacity)
            if self._overlay_cache is not None and self._overlay_cache[0] == full_key:
                overlay_img = self._overlay_cache[2]   # 같은 입력 — 합성 생략
            else:
                if self._layer_cache is None or self._layer_cache[0] != layer_key:
                    cls_map = {c.class_id: c for c in classes}
                    if has_edit:
                        # 타겟 클래스 픽셀 = 최종 마스크 그대로. 삭제한 블랍(검출분·브러시분)과
                        # 수동 지우기는 배경(틴트 없음), 수동 그리기는 검출과 같은 타겟 색.
                        # 20MP 복사를 피하려 축소 도메인(축소본 캐시)에서 보정한다.
                        sc = self._small_class_map_cache
                        if sc is None or sc[0] != id(class_map) or sc[1] is not class_map:
                            sc = (id(class_map), class_map, engine.downscale_class_map(class_map))
                            self._small_class_map_cache = sc
                        small = sc[2]
                        corrected = small.copy()   # 사본 — 캐시된 축소본·원본 class_map 변형 금지
                        corrected[corrected == self._target_class_id] = 0
                        corrected[engine.downscale_mask(final_mask, small.shape)] = self._target_class_id
                        color_img, fg = engine.colorize_work_map(corrected, cls_map)
                        size = (corrected.shape[1], corrected.shape[0])
                    else:
                        _, color_img, fg, size = engine._colorize_layer(class_map, cls_map)
                    self._layer_cache = (layer_key, class_map, color_img, fg, size)
                _, _, color_img, fg, (w, h) = self._layer_cache
                overlay_img, self._blend_state = engine.blend_incremental(
                    self._resized_original(self._image_path, (w, h)), color_img, fg,
                    self._overlay_opacity, w, h, self._blend_state,
                )
                self._overlay_cache = (full_key, class_map, overlay_img)
            self._last_result.overlay_image = overlay_img
            self._results[self._image_path] = self._last_result
        except Exception:
            log.exception("존 분석 오버레이 재합성 실패")

    def _resized_original(self, path: Path, size: tuple[int, int]) -> np.ndarray:
        """`reblend`/`colorize_class_map`과 같은 축소 원본(RGB, BILINEAR) — (경로, 크기) 1칸
        캐시(perf D4). `_preview_cache`(thumbnail)는 픽셀이 달라 재사용하지 않는다."""
        key = (path, size)
        arr = self._orig_small_cache.get(key)
        if arr is None:
            with Image.open(str(path)) as im:
                arr = np.array(im.convert("RGB").resize(size, Image.BILINEAR), dtype=np.uint8)
            arr.setflags(write=False)
            self._put_orig_small(key, arr)
        else:
            self._orig_small_cache.move_to_end(key)
        return arr

    def _put_orig_small(self, key: tuple, arr: np.ndarray) -> None:
        self._orig_small_cache[key] = arr
        self._orig_small_cache.move_to_end(key)
        if len(self._orig_small_cache) > _ORIG_SMALL_CACHE_MAX:
            self._orig_small_cache.popitem(last=False)

    def _on_overlay_opacity_changed(self, value: int) -> None:
        self._lbl_overlay_opacity_pct.setText(f"{value}%")
        self._overlay_opacity = value / 100.0
        self._opacity_timer.start()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_F and event.modifiers() == Qt.KeyboardModifier.NoModifier:
            self._toggle_overlay()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        # 2026-10-30 access violation 조사: 워커(QThread)들이 self에 parent로
        # 묶여있지 않아 Qt의 부모-자식 소유권으로 보호되지 않는다 — 탭이 실행 중인
        # 워커를 기다리지 않고 닫히면, 스레드가 끝난 뒤에도 메인 스레드로 올
        # 큐드 시그널(failed/finished)이 이미 소멸된 위젯을 참조해 전달 시점에
        # access violation을 낼 수 있다. 닫을 때 끝까지 기다려 방지(취소 가능한
        # 워커는 먼저 interruption 요청).
        for worker in (self._worker, self._post_worker, self._view_all_worker):
            if worker is not None and worker.isRunning():
                if hasattr(worker, "requestInterruption"):
                    worker.requestInterruption()
                worker.wait()
        super().closeEvent(event)

    # ── 슬롯 — 존(zone) 퍼센티지 계산/표시 (라운드 3) ────────────────────────

    def _ai_and_final_masks(self) -> tuple[np.ndarray | None, np.ndarray | None]:
        """(ai_mask, final_mask) — R3 Excel blob 내보내기가 둘을 구분해서 써야 해서
        `_current_target_mask()`를 두 단계로 분리한 리팩터링(기존 동작 100% 보존).

        `ai_mask`: 타겟 클래스 검출 픽셀 중 블랍 삭제로 지워지지 않은 것(AI 점수 계산용).
        `final_mask`: 블랍 삭제와 수동 그리기/지우기를 시간순으로 반영한 최종 마스크 =
        화면에 보이는 것. 삭제 이력·스트로크는 `ZoneCanvas`가 단일 출처로 들고 있고
        (BUG-018/019 재발 방지), 계산은 `zone_metrics.apply_edits()` 하나다 — 배치/
        "전체 결과 보기"의 `_compute_zone_rows()`와 같은 함수(zone-v1.18.0)."""
        if self._last_result is None or self._target_class_id is None:
            return None, None
        # perf 2026-11-30: 최대 4항목 LRU(Undo 적중) + 획 접두 일치 시 새 획만 증분 적용.
        # 값에 class_map·획 리스트 참조를 쥐어 id() 재사용으로 키가 우연히 같아지는 것을 막는다.
        class_map = self._last_result.class_map
        strokes = self._canvas.manual_strokes()
        points = tuple(tuple(p) for p in self._canvas.removed_points())
        base = (id(class_map), self._target_class_id,
                frozenset(self._canvas.removed_blob_ids()), points)
        stroke_ids = tuple(id(s) for s in strokes)
        key = (*base, stroke_ids)
        cache = self._masks_cache
        hit = cache.get(key)
        if hit is not None:
            cache.move_to_end(key)
            return hit[1], hit[2]
        # 증분 조건: 획 외 상태가 같고 캐시 획이 현재의 엄격한 접두. removed_points의 n이
        # 접두 길이 이하여야 apply_edits의 flood fill 순서와 같다(아니면 전체 경로).
        prefix = None
        for k, v in cache.items():
            n = len(k[4])
            if (k[:4] == base and n < len(stroke_ids) and k[4] == stroke_ids[:n]
                    and all(int(p[2]) <= n for p in points)
                    and (prefix is None or n > len(prefix[0][4]))):
                prefix = (k, v)
        if prefix is not None:
            ai_mask = prefix[1][1]
            final_mask = zone_metrics.apply_manual_strokes(
                prefix[1][2], strokes[len(prefix[0][4]):])
        else:
            ai_mask, final_mask = self._canvas.edited_masks(class_map == self._target_class_id)
        ai_mask.setflags(write=False)
        final_mask.setflags(write=False)
        # class_map이 바뀐 항목은 다시 적중할 수 없다(set_blob_data가 편집을 리셋) — 대형 배열을 붙들지 않게 비운다.
        for k in [k for k, v in cache.items() if v[0] is not class_map]:
            del cache[k]
        cache[key] = (class_map, ai_mask, final_mask, strokes)
        while len(cache) > 4:
            cache.popitem(last=False)
        return ai_mask, final_mask

    def _mask_key(self) -> tuple:
        """perf D3 캐시 키 — class_map 객체 교체·타겟 변경·편집 리비전 변경 시 달라진다."""
        return (id(self._last_result.class_map), self._target_class_id, self._canvas.edit_revision())

    def _final_labels(self, final_mask: np.ndarray) -> np.ndarray:
        """`compute_blob_labels(final_mask)` 라벨맵, mask_key 1칸 캐시(perf D6)."""
        key = self._mask_key()
        if self._labels_cache is None or self._labels_cache[0] != key:
            labels, _, _ = compute_blob_labels(final_mask)
            labels.setflags(write=False)
            self._labels_cache = (key, labels)
        return self._labels_cache[1]

    def _zone_blob_stats(self, zones: list[Zone], ai_mask: np.ndarray, final_mask: np.ndarray) -> list[ZoneBlobStat]:
        """`zone_blob_stats()` 호출 자체의 (mask_key, circles_key) 1칸 캐시(perf D6) —
        결과표와 블랍 조회가 공유한다. zones는 circles_key(+shape)에서 결정적으로 나온다."""
        key = (self._mask_key(), tuple(self._canvas.circles_with_ids()))
        if self._blob_stats_cache is None or self._blob_stats_cache[0] != key:
            stats = zone_blob_stats(zones, ai_mask, final_mask, self._last_result.confidence_map)
            self._blob_stats_cache = (key, stats)
        return list(self._blob_stats_cache[1])

    def _zones_for(self, circles_raw: list[tuple], shape: tuple[int, int]) -> list[Zone]:
        """`zones_from_circles()`의 (circles 튜플, shape) 1칸 캐시(perf D15)."""
        key = (tuple(circles_raw), shape)
        if self._zones_cache is None or self._zones_cache[0] != key:
            circles = [Circle(cid, cx, cy, r, name, hidden) for cid, cx, cy, r, name, hidden in circles_raw]
            zones = zones_from_circles(circles, shape)
            for z in zones:
                z.mask.setflags(write=False)
            self._zones_cache = (key, zones)
            self._zone_areas = {}
        return list(self._zones_cache[1])

    def _zone_area(self, zone: Zone) -> int:
        """존 마스크 면적(20MP count_nonzero) — 존 객체와 같은 수명으로 캐시(`_zones_for`가 재구성 시 비움)."""
        key = id(zone.mask)
        if key not in self._zone_areas:
            self._zone_areas[key] = int(np.count_nonzero(zone.mask))
        return self._zone_areas[key]

    def _current_target_mask(self) -> np.ndarray | None:
        return self._ai_and_final_masks()[1]

    def _on_blob_deleted(self) -> None:
        # ZoneCanvas가 삭제를 상태에 반영한 뒤 emit한다 — 여기선 재계산(오버레이 재합성
        # 포함)만 트리거. 선택(하이라이트)된 블랍이 지워졌을 수 있으므로 선택도 해제한다.
        # ponytail: 어느 블랍을 지웠든 선택을 해제한다 — 지운 블랍이 선택 블랍인지
        # 가리려면 선택 지점을 따로 들고 최종 마스크를 한 번 더 조회해야 한다.
        self._canvas.set_highlight_rect(None)
        self._lbl_selected_blob.setText("")
        self._recompute_zones()

    # ── 슬롯 — 도구 전환(브러시그리기/브러시지우기/영역삭제/pan, R3-3) ──────────
    # 공유 클러스터(브러시그리기/지우기/영역삭제/pan)는 BrushToolbar가 소유.
    # 2026-10-30: 원(circle) 편집 액션은 메인 캔버스에서 제거됐지만, `_TOOL_CIRCLE`
    # 은 "편집 도구 없음(조회 전용)" 기본 상태를 가리키는 sentinel로 그대로 쓰인다
    # (토글 복귀 대상값 — 아래 분기 참고).

    def _set_tool(self, tool: str) -> None:
        # 요청5 — 활성 도구를 다시 클릭하면 토글 비활성화, 기본(도구 없음)으로 복귀.
        if tool == self._active_tool and tool != _TOOL_CIRCLE:
            tool = _TOOL_CIRCLE
        self._active_tool = tool
        self._brush_tools.set_tool(tool)   # 클러스터 소속 아니면(도구 없음) 전체 unchecked
        self._canvas.set_blob_delete_mode(tool == TOOL_ERASER_FLOOD)
        if tool != TOOL_ERASER_FLOOD:
            self._canvas.set_brush_draw_mode(tool == TOOL_BRUSH)
        if tool not in (TOOL_ERASER_FLOOD, TOOL_BRUSH):
            self._canvas.set_brush_erase_mode(tool == TOOL_ERASER)
        if tool == TOOL_PAN:
            self._canvas.set_pan_mode(True)
        self._erase_brush_spin.setEnabled(tool in (TOOL_BRUSH, TOOL_ERASER))

    # ── 슬롯 — Undo (R3-4) ────────────────────────────────────────────────────

    def _update_undo_button_state(self) -> None:
        self._act_undo.setEnabled(self._canvas.can_undo())

    # ── 스텝 인디케이터 (Artifact 조정 — 순수 표시용, 전환 강제 없음) ─────────

    def _compute_step_state(self) -> tuple[int, set[int]]:
        done = {
            1: self._ckpt_path is not None,
            2: self._image_path is not None or self._img_list.count() >= 1,
            3: len(self._canvas.get_circles()) >= 1,
            4: self._last_result is not None or bool(self._results),
        }
        done[5] = done[4]   # "진행상황"은 결과가 있으면 이미 끝난 것으로 간주(아래 러닝 중 예외)
        done[6] = self._step6_touched
        done[7] = self._result_viewed
        if self._worker is not None or self._post_worker is not None:
            return 5, {k for k in (1, 2, 3, 4) if done[k]}   # 추론 진행 중엔 강제로 5번 강조
        completed = {k for k, v in done.items() if v}
        current = next((k for k in range(1, 8) if k not in completed), 7)
        return current, completed

    def _refresh_step_indicator(self) -> None:
        current, completed = self._compute_step_state()
        self._step_indicator.set_state(current, completed)

    def _mark_step6_touched(self) -> None:
        self._step6_touched = True
        self._refresh_step_indicator()

    def _current_zones(self) -> list[Zone] | None:
        """원/추론결과/타겟클래스 중 하나라도 없으면 None — 있으면
        `zones_from_circles()`를 1회만 호출한 결과. `_compute_zone_percentages()`/
        `_compute_zone_blob_rows()`가 이 결과를 공유해 중복 계산을 피한다(BUG-040 B)."""
        circles_raw = self._canvas.circles_with_ids()   # 반지름 오름차순 (id, cx, cy, r, name, hidden)
        if not circles_raw or self._last_result is None or self._target_class_id is None:
            return None
        h, w = self._last_result.raw_class_map.shape
        return self._zones_for(circles_raw, (h, w))

    def _compute_zone_percentages(self, zones: list[Zone] | None = None) -> list[tuple[str, float]]:
        """(존이름, 퍼센티지) 목록 — 원/추론결과/타겟클래스 중 하나라도 없으면 빈 리스트.

        `_recompute_zones()`(사이드 패널 표시)와 단일 이미지 Excel 내보내기(R3-1)가
        공유하는 헬퍼(스펙 판단 3, 순수 추출 — 동작 변화 없음). `zones`를 호출부가 이미
        `_current_zones()`로 계산해 넘기면 재계산을 스킵한다(BUG-040 B).
        """
        if zones is None:
            zones = self._current_zones()
        if zones is None:
            return []
        target_mask = self._current_target_mask()
        return [(zone.name, zone_stats(zone.mask, target_mask, self._zone_area(zone))) for zone in zones]

    def _compute_zone_blob_rows(self, zones: list[Zone] | None = None) -> list[tuple[str, ZoneBlobStat]]:
        """R3 — 단일 이미지 Excel 내보내기용 (이미지파일명, ZoneBlobStat) 목록."""
        if self._image_path is None:
            return []
        if zones is None:
            zones = self._current_zones()
        if zones is None:
            return []
        ai_mask, final_mask = self._ai_and_final_masks()
        if ai_mask is None:
            return []
        stats = self._zone_blob_stats(zones, ai_mask, final_mask)
        return [(self._image_path.name, s) for s in stats]

    def _make_zone_row_widget(self, zone_name: str, pct: float, max_px: int, hidden: bool = False) -> QWidget:
        """디자인 검토(2026-10-29): 숨긴 존도 패널에서 완전히 사라지면 되돌릴 방법이
        없어지므로, 행은 계속 보이게 두고 이름만 회색조(#6b7280, 기존 캡션 색과
        동일) + "(숨김)" 접미사로 표시한다 — Excel 내보내기에서는 여전히 제외
        (`drop_hidden()`, 요구사항 6)."""
        color = "#fbbf24" if pct >= 10.0 else "#34d399"   # 임계값은 시각 구분용 — 기존 판정 로직과 무관
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(6, 4, 6, 4)
        v.setSpacing(3)
        top = QHBoxLayout()
        display_name = f"{zone_name}{t('zone.hidden_suffix')}" if hidden else zone_name
        lbl_name = QLabel(display_name)
        if hidden:
            lbl_name.setStyleSheet("color:#6b7280;")
        lbl_pct = QLabel(f"{pct:.1f}%")
        lbl_pct.setStyleSheet(f"color:{color};font-weight:bold;")
        top.addWidget(lbl_name)
        top.addStretch()
        top.addWidget(lbl_pct)
        v.addLayout(top)
        # 색상바 + "최대 blob" 텍스트를 같은 행에 배치(디자인 확인 2026-10-03#4) —
        # 완전히 새 줄을 추가하면 우측 패널(폭 160~220px)의 세로 공간을 더 갉아먹는다.
        bar_row = QHBoxLayout()
        bar_row.setContentsMargins(0, 0, 0, 0)
        bar_row.setSpacing(6)
        bar_bg = QWidget()
        bar_bg.setFixedHeight(6)
        bar_bg.setStyleSheet("background:#1a1d23;border-radius:3px;")
        bar_layout = QHBoxLayout(bar_bg)
        bar_layout.setContentsMargins(0, 0, 0, 0)
        fill = QWidget()
        fill.setStyleSheet(f"background:{color};border-radius:3px;")
        bar_layout.addWidget(fill, stretch=max(1, round(min(pct, 100))))
        if pct < 100:
            spacer = QWidget()
            bar_layout.addWidget(spacer, stretch=max(1, round(100 - min(pct, 100))))
        bar_row.addWidget(bar_bg, stretch=1)
        lbl_max = QLabel(t("zone.max_px_label").format(n=f"{max_px:,}"))
        lbl_max.setStyleSheet("color:#9ca3af;font-size:9.5px;")
        bar_row.addWidget(lbl_max, alignment=Qt.AlignmentFlag.AlignVCenter)
        v.addLayout(bar_row)
        return w

    def _recompute_zones(self) -> None:
        if self._suppress_recompute:
            return   # BUG-040: 이미지 전환 중 set_state() 복원 전의 중간 재계산을 스킵
        # 브러시 스트로크 커밋/Undo/블랍삭제가 모두 이 함수로 모이는 공유 funnel이므로
        # 여기서 overlay_image도 같이 재합성한다(별도 시그널 배선 불필요, 사용자 요구사항:
        # 브러시로 고친 결과가 검출 결과와 동일한 색으로 보여야 함).
        self._show_overlay_state()
        # circles_changed 는 원 드래그 이동/반지름조절 중에도 mouseMoveEvent마다 emit된다
        # (BUG-018과 동일한 근본 원인) -- blockSignals 없이 clear()+재구성하면 QListWidget의
        # currentRow가 -1로 리셋되며 그 currentRowChanged(-1)이 _on_zone_row_selected를 타고
        # 캔버스 존 하이라이트까지 지워버린다. 재구성 전 현재 하이라이트를 읽어두고 재구성
        # 후 복원한다(_refresh_circle_list의 selected_id 복원과 동일 패턴).
        highlighted = self._canvas.highlighted_zone()
        self._zone_list.blockSignals(True)
        self._zone_list.clear()
        zones = self._current_zones()   # BUG-040 B: zones_from_circles() 1회만 호출해 공유
        pct_rows = self._compute_zone_percentages(zones)
        if not pct_rows:
            self._zone_list.blockSignals(False)
            self._canvas.set_highlighted_zone(None)
            return
        blob_rows = self._compute_zone_blob_rows(zones)   # 기존 함수 재사용(R3 단일 이미지 Excel용)
        max_blobs = max_blob_pixels_by_zone(blob_rows) if blob_rows else {}
        image_name = self._image_path.name if self._image_path else ""
        # 숨긴 존도 행은 유지(디자인 검토) -> 행 개수가 zones와 1:1이라 row == zone_index.
        # 요구사항 7(패널에서 이름 변경)을 위해 각 행에 대응하는 circle_id를 함께
        # 보관 — zones_from_circles()가 반지름 오름차순 정렬이므로 circles_with_ids()
        # (동일 정렬 기준)의 같은 인덱스가 그 원이다. 2026-10-30: "바깥쪽" 존 제거로
        # zones 개수가 circles_raw와 항상 1:1이라(이전엔 zones가 1개 더 많아 마지막
        # 행만 circle_id=None이었음) 예외 분기가 더 이상 필요 없다.
        circles_raw = self._canvas.circles_with_ids()
        for zone_index, (zone, (zone_name, pct)) in enumerate(zip(zones, pct_rows)):
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 48))
            circle_id = circles_raw[zone_index][0]
            item.setData(Qt.ItemDataRole.UserRole, circle_id)
            max_px = max_blobs.get((image_name, zone_name), 0)
            self._zone_list.addItem(item)
            self._zone_list.setItemWidget(
                item, self._make_zone_row_widget(zone_name, pct, max_px, zone.hidden)
            )
        if highlighted is not None and 0 <= highlighted < self._zone_list.count():
            self._zone_list.setCurrentRow(highlighted)
        else:
            self._zone_list.setCurrentRow(-1)
            if highlighted is not None:
                self._canvas.set_highlighted_zone(None)   # 존 개수가 바뀌어 인덱스가 더 이상 유효하지 않음
        self._zone_list.blockSignals(False)

    def _on_canvas_zone_clicked(self, zone_index: int) -> None:
        self._zone_list.blockSignals(True)
        self._zone_list.setCurrentRow(zone_index)
        self._zone_list.blockSignals(False)

    def _on_zone_row_selected(self, row: int) -> None:
        self._canvas.set_highlighted_zone(row if row >= 0 else None)

    def _on_zone_list_context_menu(self, pos) -> None:
        """요구사항 6/7 — 존별 비율 패널에서 직접 이름 변경 + 숨기기/보이기 토글.
        캔버스의 기존 원 우클릭 메뉴(`ZoneCanvas.contextMenuEvent`)와 동일한
        로직을 재사용한다(신규 core 로직 없음, 캔버스가 상태의 단일 출처).
        2026-10-30: "바깥쪽" 존 제거로 모든 행이 circle_id를 가지므로
        circle_id가 None인 분기는 더 이상 발생하지 않는다(단순화)."""
        item = self._zone_list.itemAt(pos)
        if item is None:
            return
        circle_id = item.data(Qt.ItemDataRole.UserRole)
        hidden_map = {cid: hidden for cid, _cx, _cy, _r, _name, hidden in self._canvas.circles_with_ids()}
        is_hidden = hidden_map.get(circle_id, False)
        menu = QMenu(self)
        rename_action = menu.addAction(t("zone_canvas.menu_rename"))
        toggle_action = menu.addAction(t("zone_canvas.menu_show") if is_hidden else t("zone_canvas.menu_hide"))
        chosen = menu.exec(self._zone_list.viewport().mapToGlobal(pos))
        if chosen == rename_action:
            self._canvas._prompt_name_change(circle_id)
        elif chosen == toggle_action:
            self._canvas._toggle_hidden(circle_id)

    def _on_canvas_blob_clicked(self, x: int, y: int) -> None:
        ai_mask, final_mask = self._ai_and_final_masks()
        if final_mask is None or self._last_result is None:
            return
        h, w = final_mask.shape
        if not (0 <= y < h and 0 <= x < w) or not final_mask[y, x]:
            self._canvas.set_highlight_rect(None)
            self._lbl_selected_blob.setText("")
            return
        labels = self._final_labels(final_mask)
        label_id = int(labels[y, x])
        if label_id == 0:
            self._canvas.set_highlight_rect(None)
            self._lbl_selected_blob.setText("")
            return
        zones = self._zones_for(self._canvas.circles_with_ids(), (h, w))
        blob_rows = self._zone_blob_stats(zones, ai_mask, final_mask)
        blob = next((b for b in blob_rows if b.blob_id == label_id), None)
        if blob is None:
            self._canvas.set_highlight_rect(None)
            self._lbl_selected_blob.setText("")
            return
        self._canvas.highlight_blob_bbox(blob.bbox_x, blob.bbox_y, blob.bbox_w, blob.bbox_h)
        score_txt = f"{blob.ai_score * 100:.1f}%" if blob.ai_score is not None else t("zone.manual_edit_score")
        self._lbl_selected_blob.setText(
            t("zone.blob_info").format(zone=blob.zone_name, px=blob.pixel_count, score=score_txt)
        )

    # ── 슬롯 — 단일 이미지 Excel 내보내기 (R3-1) ─────────────────────────────

    def _on_export_single(self) -> None:
        """일괄 처리를 거치지 않은 현재 화면(이미지 1장) 존 목록 — 배치 경로와
        동일한 `ZoneBatchResultDialog`를 재사용(2026-10-01 재설계, 라운드 F)해
        화면에 먼저 표로 보여준 뒤, 다이얼로그 안에서 Excel/클립보드로 내보낸다
        (신규 core 함수 없음, 단일/배치 양쪽이 같은 코드 경로를 타 중복 로직 제거)."""
        zones = self._current_zones()   # BUG-040 B: zones_from_circles() 1회만 호출해 공유
        rows = self._compute_zone_percentages(zones)
        if not rows or self._image_path is None:
            QMessageBox.information(
                self, t("zone.no_export_title"), t("zone.no_export_msg")
            )
            return
        blob_rows = self._compute_zone_blob_rows(zones)
        rows, blob_rows = drop_hidden(zones, rows, blob_rows)   # 숨긴 존은 export에서 제외(요구사항 6)
        excel_rows = [(self._image_path.name, name, pct) for name, pct in rows]
        self._result_viewed = True
        self._refresh_step_indicator()
        ZoneBatchResultDialog(excel_rows, blob_rows, self).exec()

    def _on_view_all_results(self) -> None:
        """2026-10-03#8 — 이번 세션에서 추론을 실행한 모든 이미지를 모아서 본다.
        AI 마스크(InferenceResult)는 세션 메모리에만 있어 과거 세션/미추론 이미지는
        집계할 수 없다(재추론 자동 트리거 없음, YAGNI) — 그런 이미지는 제외하고
        안내 팝업 1회만 띄운다.

        2026-10-30(req6): 계산(`_compute_zone_rows()` — cv2 connected-components
        포함)을 메인 스레드 동기 for문 대신 `_ZoneViewAllWorker`(QThread)로
        옮겨 GUI 블로킹을 없앤다. `QProgressDialog.setMinimumDuration()`이
        이미 "짧으면 안 보임"을 네이티브로 처리해주므로 별도 타이머는 불필요."""
        if self._target_class_id is None:
            QMessageBox.information(self, t("zone.not_ready_title"), t("zone.not_ready_msg1"))
            return
        self._flush_state()   # 현재 이미지의 편집 상태를 사이드카에 먼저 반영(비교 대상 최신화)
        paths = self._img_list.paths()
        self._btn_view_all.setEnabled(False)
        self._view_all_worker = _ZoneViewAllWorker(
            paths, self._results, self._target_class_id, self._image_path,
            self._canvas.get_circles(),
        )
        progress = QProgressDialog(
            t("zone.view_all_progress_label"), t("common.cancel"), 0, len(paths), self
        )
        progress.setWindowTitle(t("zone.view_all_progress_title"))
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(400)   # 400ms 이내에 끝나면 아예 표시 안 됨(Qt 네이티브)
        self._view_all_progress = progress
        progress.canceled.connect(self._view_all_worker.requestInterruption)
        self._view_all_worker.progress.connect(self._on_view_all_progress)
        self._view_all_worker.result_ready.connect(self._on_view_all_ready)
        self._view_all_worker.finished.connect(self._on_view_all_worker_finished)
        self._view_all_worker.start()

    def _on_view_all_progress(self, done: int, total: int) -> None:
        if self._view_all_progress is not None:
            self._view_all_progress.setValue(done)

    def _on_view_all_ready(
        self, all_rows: list[tuple[str, str, float]],
        all_blob_rows: list[tuple[str, ZoneBlobStat]], skipped: list[str],
    ) -> None:
        """워커가 취소 없이 끝났을 때만 emit 됨(`result_ready`) — 결과 표시만
        담당, 워커 자체 정리는 `finished`(QThread 내장 시그널) 쪽에서 한다."""
        if not all_rows:
            QMessageBox.information(self, t("zone.no_results_title"), t("zone.no_results_session_msg"))
            return
        if skipped:
            QMessageBox.information(
                self, t("zone.partial_excluded_title"),
                t("zone.partial_excluded_msg").format(n=len(skipped)),
            )
        self._result_viewed = True
        self._refresh_step_indicator()
        ZoneBatchResultDialog(all_rows, all_blob_rows, self).exec()

    def _on_view_all_worker_finished(self) -> None:
        if self._view_all_progress is not None:
            self._view_all_progress.close()
            self._view_all_progress = None
        self._view_all_worker = None
        self._btn_view_all.setEnabled(bool(self._results))

    # ── 슬롯 — 결과 이미지 일괄 저장 (요구사항 9) ───────────────────────────

    def _on_save_all_images(self) -> None:
        """이번 세션에서 추론을 실행한 모든 이미지의 오버레이(`InferenceResult.
        overlay_image`, 브러시 보정이 반영된 최신 상태)를 한 번에 PNG로 저장한다
        — 추론 안 된 이미지는 `self._results`에 키 자체가 없어 자동 제외."""
        if not self._results:
            QMessageBox.information(self, t("zone.not_ready_title"), t("zone.not_ready_msg1"))
            return
        out_dir = QFileDialog.getExistingDirectory(self, t("zone.save_all_dir_title"))
        if not out_dir:
            return
        self._flush_state()   # 다른 슬롯과 동일한 관례(현재 이미지 사이드카를 먼저 디스크에 반영)
        out_path = Path(out_dir)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            saved = 0
            for path, result in self._results.items():
                if result.overlay_image is None:
                    continue
                try:
                    result.overlay_image.save(str(out_path / f"{path.stem}.png"))
                    saved += 1
                except Exception:
                    log.exception(f"존 분석 결과 이미지 저장 실패 — {path}")
        finally:
            QApplication.restoreOverrideCursor()
        QMessageBox.information(
            self, t("zone.save_all_done_title"), t("zone.save_all_done_msg").format(n=saved)
        )

    # ── 슬롯 — 레시피 팝업(7-3) ─────────────────────────────────────────────

    def _on_open_recipe_dialog(self) -> None:
        if self._image_path is None or self._original_pixmap is None:
            QMessageBox.warning(self, t("infer.no_image_title"), t("zone.no_image_msg"))
            return
        existing = self._canvas.get_circles()
        dialog = ZoneRecipeDialog(
            self._original_pixmap, self._image_size, self,
            initial_circles=existing, image_name=self._image_path.name,
        )
        if dialog.exec():
            scaled = scale_circles(
                dialog.result_circles(), dialog.result_ref_size(), self._image_size
            )
            self._canvas.set_circles(scaled)

    # ── 슬롯 — 원 목록 사이드 패널 <-> 캔버스 선택 동기화 ───────────────────

    def _refresh_circle_list(self) -> None:
        # circles_changed 는 클릭 선택 직후(드래그 없는 단순 선택 포함)에도 매번
        # 발생한다(mouseReleaseEvent 가 무조건 emit) -- clear() 로 리스트를 통째로
        # 재구성하면 QListWidget 의 currentRow 가 -1 로 리셋돼 캔버스 선택과 사이드
        # 패널 하이라이트가 어긋난다(BUG). 재구성 후 캔버스의 현재 선택을 그대로
        # 복원해 양방향 동기화를 유지한다.
        selected = self._canvas.selected_id()
        self._circle_list.blockSignals(True)
        self._circle_list.clear()
        selected_row = -1
        for i, (circle_id, cx, cy, r, name, _hidden) in enumerate(self._canvas.circles_with_ids(), start=1):
            label = t("zone.circle_label_named").format(name=name, r=r, cx=cx, cy=cy) if name else \
                t("zone.circle_label_unnamed").format(i=i, r=r, cx=cx, cy=cy)
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, circle_id)
            self._circle_list.addItem(item)
            if circle_id == selected:
                selected_row = i - 1
        self._circle_list.setCurrentRow(selected_row)
        self._circle_list.blockSignals(False)

    def _on_canvas_circle_selected(self, circle_id) -> None:
        self._circle_list.blockSignals(True)
        for i in range(self._circle_list.count()):
            item = self._circle_list.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == circle_id:
                self._circle_list.setCurrentRow(i)
                break
        else:
            self._circle_list.setCurrentRow(-1)
        self._circle_list.blockSignals(False)

    def _on_list_row_selected(self, row: int) -> None:
        if row < 0:
            self._canvas.select_circle(None)
            return
        item = self._circle_list.item(row)
        circle_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        self._canvas.select_circle(circle_id)

    def _on_circle_list_context_menu(self, pos) -> None:
        """우클릭 "삭제" — 2번 항목에서 되돌린 상시 아이콘과 반대 패턴을 또
        추가하지 않도록 우클릭 메뉴만 둔다. 신규 삭제 로직 없이 기존
        `ZoneCanvas.remove_selected()`를 재사용(선택 동기화 후 호출)."""
        item = self._circle_list.itemAt(pos)
        if item is None:
            return
        circle_id = item.data(Qt.ItemDataRole.UserRole)
        menu = QMenu(self)
        action = menu.addAction(t("ui.delete"))
        if menu.exec(self._circle_list.viewport().mapToGlobal(pos)) == action:
            self._canvas.select_circle(circle_id)   # remove_selected()는 _selected_id 기준
            self._canvas.remove_selected()

    # ── 슬롯 — 배치(일괄) 처리 (스펙 판단 C-2, R-C 3b) ───────────────────────

    def _update_batch_button_state(self) -> None:
        """목록 2장 이상 + 기준 이미지에 원 1개 이상 정의돼야 활성화(스펙 그대로)."""
        has_circles = len(self._canvas.get_circles()) >= 1
        enough_images = self._img_list.count() > 1
        self._btn_batch.setEnabled(has_circles and enough_images)

    def _update_batch_button_label(self) -> None:
        n = len(self._img_list.selected_paths())
        self._btn_batch.setText(t("zone.btn_batch").format(n=n))

    def _confirm_existing_zones(self, count: int) -> str:
        box = QMessageBox(QMessageBox.Icon.Question, t("zone.existing_zones_title"),
                          t("zone.existing_zones_msg").format(count=count), parent=self)
        replace = box.addButton(t("zone.btn_replace_all"), QMessageBox.ButtonRole.AcceptRole)
        missing_only = box.addButton(t("zone.btn_apply_missing_only"), QMessageBox.ButtonRole.ActionRole)
        box.addButton(t("common.cancel"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is replace:
            return "replace"
        if box.clickedButton() is missing_only:
            return "missing_only"
        return "cancel"

    def _on_batch_process(self) -> None:
        """2026-10-29 배치 단순화 — "원 복사"는 추론/모델과 완전히 무관하게 동작
        한다(요구사항 4). 기준 원 1개 이상 + 대상 이미지 1장 이상만 필요."""
        circles_ref = self._canvas.get_circles()   # (cx, cy, r, name, hidden) 반지름 오름차순, 원본 좌표
        if not circles_ref:
            QMessageBox.warning(self, t("zone.no_circle_title"), t("zone.no_circle_msg"))
            return

        ref_w, ref_h = self._image_size

        targets = self._img_list.selected_paths()
        if self._save_timer.isActive():
            self._save_timer.stop()
            self._flush_state()
        existing = [p for p in targets if (zstate.load_state(p) or {}).get("circles")]
        if existing:
            choice = self._confirm_existing_zones(len(existing))
            if choice == "missing_only":
                existing_set = set(existing)
                targets = [p for p in targets if p not in existing_set]
            elif choice != "replace":
                return
        if not targets:
            return

        self._btn_batch.setEnabled(False)
        self._batch_targets = targets
        self._batch_completed = set()
        self._batch_errors = set()
        self._batch_progress = QProgressDialog(
            t("zone.batch_progress_label"), t("common.cancel"), 0, len(targets), self
        )
        self._batch_progress.setWindowTitle(t("zone.batch_progress_title"))
        self._batch_progress.setWindowModality(Qt.WindowModality.WindowModal)
        self._batch_progress.setMinimumDuration(0)
        self._batch_elapsed = QElapsedTimer()
        self._batch_elapsed.start()
        self._post_worker = _ZoneCircleLayoutWorker(circles_ref, (ref_w, ref_h), targets)
        self._batch_progress.canceled.connect(self._post_worker.requestInterruption)
        self._post_worker.progress.connect(self._on_batch_progress)
        self._post_worker.finished.connect(self._on_batch_finished)
        self._post_worker.start()
        self._refresh_step_indicator()

    def _on_batch_progress(self, path: Path, status: str, detail,
                           done: int, total: int) -> None:
        # BUG-037/038: 취소 직후 재시작하면 옛 배치의 워커가 여전히 살아 있다가
        # 지연 신호를 보낼 수 있다 — 발신자가 "현재 활성" 워커가 아니면 옛 배치의
        # 신호이므로 조용히 버린다(새 배치 진행률/상태에 섞여 들어가지 않게).
        if self.sender() is not self._post_worker:
            return
        # `QProgressDialog.setValue()`는 내부적으로 `processEvents()`를 호출해
        # 이미 큐에 쌓인 `finished` 시그널을 재진입(reentrant)으로 먼저 처리할 수
        # 있다 — 그 핸들러(`_on_batch_finished`)가 `self._batch_progress`를
        # None으로 바꾸므로, 매번 `self._batch_progress`를 다시 읽지 말고 로컬
        # 변수 하나로 스냅샷해 이후 호출 전체에 일관되게 사용한다.
        dlg = self._batch_progress
        if dlg is not None:
            dlg.setMaximum(total)
            dlg.setValue(done)
            eta_txt = ""
            if done > 0:
                avg_ms = self._batch_elapsed.elapsed() / done
                remain_s = max(0, avg_ms * (total - done) / 1000.0)
                m, s = divmod(int(remain_s), 60)
                eta_txt = ("\n" + t("zone.eta_minutes").format(m=m, s=s)) if m else \
                    ("\n" + t("zone.eta_seconds").format(s=s))
            dlg.setLabelText(f"{done} / {total}  {path.name}{eta_txt}")
        if status == "processing":
            self._img_list.set_item_status(path, "processing")
        elif status == "error":
            log.error(f"존 분석 일괄 처리 실패 — {path}: {detail}")
            self._img_list.set_item_status(path, "done", badge=t("zone.badge_error"))
            self._batch_completed.add(path)   # BUG-038: 확정 상태 — 취소 리셋 대상 아님
            self._batch_errors.add(path)
        else:
            self._img_list.set_item_status(path, "done", badge=detail)
            self._batch_completed.add(path)

    def _on_batch_finished(self) -> None:
        # BUG-038: 취소 시 아직 "processing"(또는 그 이전) 상태로 남은 대상들은
        # 결과에서 빠지는 것(취소니까 중단)과 별개로, 목록 아이콘은 다음 배치 전까지
        # "처리 중"으로 영구히 남으면 안 된다 — 중립 상태(pending)로 되돌린다.
        for p in self._batch_targets:
            if p not in self._batch_completed:
                self._img_list.set_item_status(p, "pending")
        success = len(self._batch_completed) - len(self._batch_errors)
        self._batch_targets = []
        self._batch_completed = set()
        self._batch_errors = set()
        if self._batch_progress is not None:
            self._batch_progress.close()
            self._batch_progress = None
        self._post_worker = None
        self._update_batch_button_state()
        self._refresh_step_indicator()
        # 2026-10-29: 배치가 하는 일은 추론과 무관한 "원 복사"뿐이라 퍼센티지를
        # 집계할 데이터가 없다 — 단순 확인 메시지로 교체(플래너 권장 A안). 비율이
        # 보고 싶으면 각 이미지를 열어 추론 실행 후 "결과보기"를 쓰면 된다.
        QMessageBox.information(
            self, t("zone.batch_done_title"), t("zone.batch_done_msg").format(n=success)
        )
