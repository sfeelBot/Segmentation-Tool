"""라벨링 Undo 스냅샷 copy-on-write(2026-12-01) 회귀 테스트.

- 동등성: 편집 시퀀스마다 Undo 스택의 각 스냅샷이 COW 도입 전 복사 방식
  (`_legacy_snapshot`)으로 편집 직전에 찍어 둔 기준과 마스크 바이트까지 같고,
  Undo를 끝까지 되돌릴 때 매 단계 어노테이션이 그 기준과 같다.
- 결과 불변: 각 편집 직후 상태의 digest가 COW 도입 전 코드로 기록한 값(GOLDEN)과 같다.
- 불변식: 스냅샷은 마스크를 공유·잠그고, 잠긴 마스크 제자리 쓰기는 ValueError,
  `_own_mask`는 잠긴 경우만 복사, 바이트 예산은 공유 배열을 한 번만 센다.
"""
import hashlib
import itertools
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtWidgets import QApplication

from app.core import annotation_store as store
from app.core.annotation_store import AnnotationItem
from app.widgets.brush_toolbar import TOOL_BRUSH, TOOL_ERASER
from app.widgets import annotation_canvas as ac
from app.widgets.annotation_canvas import AnnotationCanvas

W, H = 400, 300


def _legacy_snapshot(anns: list[AnnotationItem]) -> list[AnnotationItem]:
    """COW 도입 전 `_snapshot_annotations` 구현(마스크 .copy()) — 기준."""
    return [
        AnnotationItem(
            annotation_id=a.annotation_id,
            class_id=a.class_id,
            type=a.type,
            order=a.order,
            points=list(a.points),
            mask=(a.mask.copy() if a.mask is not None else None),
            width=a.width,
            height=a.height,
        )
        for a in anns
    ]


def _assert_same(actual: list[AnnotationItem], expected: list[AnnotationItem]) -> None:
    assert len(actual) == len(expected)
    for a, e in zip(actual, expected):
        assert (a.annotation_id, a.class_id, a.type, a.order, a.width, a.height) == \
               (e.annotation_id, e.class_id, e.type, e.order, e.width, e.height)
        assert list(a.points) == list(e.points)
        if e.mask is None:
            assert a.mask is None
        else:
            assert a.mask is not None
            assert a.mask.shape == e.mask.shape and a.mask.dtype == e.mask.dtype
            assert a.mask.tobytes() == e.mask.tobytes()


def _digest(anns: list[AnnotationItem]) -> str:
    h = hashlib.sha256()
    for a in anns:
        h.update(repr((a.annotation_id, a.class_id, a.type, a.order,
                       list(a.points), a.width, a.height)).encode())
        if a.mask is not None:
            h.update(a.mask.tobytes())
    return h.hexdigest()[:16]


@pytest.fixture
def canvas(monkeypatch) -> AnnotationCanvas:
    global _APP
    _APP = QApplication.instance() or QApplication(sys.argv)   # 참조 유지(GC 시 Qt 크래시)
    c = AnnotationCanvas()
    c._img_w, c._img_h = W, H
    c._brush_size = 10
    # 오버레이 스레드·디스크 저장 없이 편집 로직만 검증
    monkeypatch.setattr(c, "_start_overlay_worker", lambda: None)
    monkeypatch.setattr(c, "_schedule_save", lambda: None)
    counter = itertools.count()
    monkeypatch.setattr(store, "new_id", lambda: f"id{next(counter):03d}")
    return c


# ── 편집 동작 (실제 경로: press의 _push_undo → release의 _finish_brush 등) ──

def _stroke(c: AnnotationCanvas, cls: int, x0: int, y0: int, x1: int, y1: int,
            tool: str = TOOL_BRUSH) -> None:
    c._push_undo()
    c._tool = tool
    c._class_id = cls
    c._brush_np = np.zeros((H, W), dtype=np.uint8)
    c._brush_np[y0:y1, x0:x1] = 1
    c._brush_bbox = [x0, y0, x1, y1]
    c._is_painting = True
    c._finish_brush()


def _polygon(c: AnnotationCanvas, cls: int, pts: list[tuple[float, float]]) -> None:
    c._class_id = cls
    c._poly_pts = [QPointF(x, y) for x, y in pts]
    c._close_polygon()


def _flood(c: AnnotationCanvas, x: int, y: int) -> None:
    c._push_undo()
    c._flood_erase(QPointF(x, y))


def _move(c: AnnotationCanvas, ids: set[str], dx: int, dy: int) -> None:
    c._selected_ids = set(ids)
    c._push_undo()
    c._translate_selected(dx, dy)
    c._selected_ids = set()


def _change_class(c: AnnotationCanvas, ids: set[str], cls: int) -> None:
    c._selected_ids = set(ids)
    c.change_selected_class(cls)


def _delete(c: AnnotationCanvas, ids: set[str]) -> None:
    c._selected_ids = set(ids)
    c._delete_selected_or_last()


def _paste_items() -> list[AnnotationItem]:
    m = np.zeros((150, 200), dtype=np.uint8)   # 다른 크기 → resize 경로
    m[10:40, 10:60] = 1
    return [
        AnnotationItem(annotation_id="src1", class_id=2, type="brush_mask",
                       order=0, mask=m, width=200, height=150),
        AnnotationItem(annotation_id="src2", class_id=3, type="polygon", order=1,
                       points=[(300.0, 200.0), (380.0, 200.0), (380.0, 280.0)]),
    ]


def _ids(c: AnnotationCanvas, cls: int) -> set[str]:
    return {a.annotation_id for a in c._annotations if a.class_id == cls}


def _sequence(c: AnnotationCanvas) -> list:
    return [
        lambda: _stroke(c, 1, 20, 20, 80, 80),                    # 브러시
        lambda: _stroke(c, 2, 60, 60, 120, 120),                  # 다른 클래스 겹침 해소
        lambda: _stroke(c, 1, 75, 20, 140, 40),                   # 같은 클래스 병합
        lambda: _polygon(c, 3, [(200, 30), (260, 30), (260, 90), (200, 90)]),  # 빈 영역 폴리곤
        lambda: _polygon(c, 1, [(130, 25), (180, 25), (180, 60), (130, 60)]),  # 브러시 접촉 → 변환·병합
        lambda: _stroke(c, 1, 0, 50, 400, 55, tool=TOOL_ERASER),  # 지우개(마스크·폴리곤 일부 삭제)
        lambda: _stroke(c, 2, 300, 150, 340, 190),                # 떨어진 class 2 덩어리
        lambda: _flood(c, 310, 160),                              # flood erase
        lambda: _move(c, _ids(c, 2), 5, -3),                      # 선택 이동
        lambda: _change_class(c, _ids(c, 3), 1),                  # 클래스 변경(+재병합)
        lambda: c.paste_annotations(_paste_items()),              # 붙여넣기(전체 교체)
        lambda: _stroke(c, 2, 30, 30, 50, 50, tool=TOOL_ERASER),  # 붙여넣은 마스크 지우기
        lambda: _delete(c, _ids(c, 3)),                           # 선택 삭제
        lambda: _delete(c, set()),                                # 마지막 항목 삭제
        lambda: _stroke(c, 1, 100, 100, 150, 150),
        lambda: c.clear_all_annotations(),                        # 전체 삭제
    ]


# COW 도입 전 코드(f6ee980)로 기록한 편집 직후 상태 digest — 편집 결과 불변 확인용
GOLDEN: list[str] = [
    'dfefdc57c8bd7db9', '9ecdd84a851dd2c3', '7c0ba89cd4307d71', '439016f20c5c087c',
    '38043cf67c190e42', '58aff01e27599d72', 'e60208d4c2099b09', 'e8bb359c2b415939',
    'd2c6d972a1d16912', '6c3f8fd9c061a124', '89489d03788f0351', 'e5da3fd2e81b211e',
    '732a3da94e9042fd', 'e3b0c44298fc1c14', 'bbcf66da89cd5ed3', 'e3b0c44298fc1c14',
]


def _run_checked(c: AnnotationCanvas, edits, expected: list) -> list[str]:
    digests = []
    for edit in edits:
        expected.append(_legacy_snapshot(c._annotations))
        edit()
        digests.append(_digest(c._annotations))
        assert len(c._undo_stack) == len(expected)
        for snap, exp in zip(c._undo_stack, expected):   # 이전 스냅샷까지 전부 무결
            _assert_same(snap, exp)
    return digests


def test_sequence_snapshots_and_undo_match_legacy(canvas: AnnotationCanvas) -> None:
    c = canvas
    expected: list = []
    digests = _run_checked(c, _sequence(c), expected)
    assert digests == GOLDEN
    while c._undo_stack:
        c.undo()
        _assert_same(c._annotations, expected.pop())
    assert not expected


GOLDEN_AFTER_UNDO: list[str] = ['de20886e3d253006', 'c76e3a641c94e500', '38f91e7aea6ea3bd']


def test_edit_after_undo_keeps_snapshots_intact(canvas: AnnotationCanvas) -> None:
    """Undo로 되돌린(잠긴 마스크를 가진) 상태에서 다시 편집해도 남은 스냅샷이 무결."""
    c = canvas
    expected: list = []
    _run_checked(c, _sequence(c)[:9], expected)
    for _ in range(3):
        c.undo()
        _assert_same(c._annotations, expected.pop())
    digests = _run_checked(c, [
        lambda: _stroke(c, 1, 0, 60, 400, 70, tool=TOOL_ERASER),
        lambda: _stroke(c, 2, 10, 10, 90, 30),
        lambda: _flood(c, 30, 40),
    ], expected)
    assert digests == GOLDEN_AFTER_UNDO
    while c._undo_stack:
        c.undo()
        _assert_same(c._annotations, expected.pop())


# ── 불변식 ──────────────────────────────────────────────────────────────────

def _brush_ann(aid: str, cls: int, x0: int, y0: int, x1: int, y1: int) -> AnnotationItem:
    m = np.zeros((H, W), dtype=np.uint8)
    m[y0:y1, x0:x1] = 1
    return AnnotationItem(annotation_id=aid, class_id=cls, type="brush_mask",
                          order=0, mask=m, width=W, height=H)


def test_snapshot_shares_and_locks_masks(canvas: AnnotationCanvas) -> None:
    c = canvas
    c._annotations = [_brush_ann("a", 1, 10, 10, 50, 50)]
    snap = c._snapshot_annotations()
    assert snap[0] is not c._annotations[0]
    assert snap[0].mask is c._annotations[0].mask                 # (a) 공유
    assert snap[0].mask.flags.writeable is False                  # (a) 잠금
    with pytest.raises(ValueError):                               # (c) 시끄러운 실패
        c._annotations[0].mask[0, 0] = 1


def test_edit_after_snapshot_does_not_leak(canvas: AnnotationCanvas) -> None:
    c = canvas
    c._annotations = [_brush_ann("a", 1, 10, 10, 50, 50)]
    _stroke(c, 1, 0, 20, 400, 30, tool=TOOL_ERASER)               # (b)
    snap = c._undo_stack[-1]
    assert snap[0].mask[20:30, 10:50].all()
    assert not c._annotations[0].mask[20:30, :].any()


def test_own_mask(canvas: AnnotationCanvas) -> None:
    c = canvas
    ann = _brush_ann("a", 1, 10, 10, 50, 50)
    orig = ann.mask
    assert c._own_mask(ann) is orig                               # (d) 쓰기 가능 → 그대로
    orig.setflags(write=False)
    owned = c._own_mask(ann)
    assert owned is not orig and ann.mask is owned                # (d) 잠김 → 교체
    assert owned.flags.writeable and owned.tobytes() == orig.tobytes()
    owned[10, 10] = 0
    assert orig[10, 10] == 1                                      # 원본 그대로
    with pytest.raises(ValueError):
        c._own_mask(AnnotationItem(annotation_id="p", class_id=1, type="polygon"))


def test_unique_mask_bytes_counts_shared_once(canvas: AnnotationCanvas) -> None:
    c = canvas
    c._annotations = [_brush_ann("a", 1, 10, 10, 50, 50), _brush_ann("b", 2, 60, 60, 90, 90)]
    s1 = c._snapshot_annotations()
    s2 = c._snapshot_annotations()
    one = H * W
    assert ac._unique_mask_bytes([s1, s2]) == 2 * one             # (e)
    s3 = [AnnotationItem(annotation_id="c", class_id=1, type="brush_mask",
                         mask=np.zeros((H, W), np.uint8))]
    assert ac._unique_mask_bytes([s1, s2, s3]) == 3 * one
    assert ac._unique_mask_bytes([]) == 0


def test_snapshot_memory_error_edit_still_applies(canvas: AnnotationCanvas, monkeypatch) -> None:
    c = canvas
    c._annotations = [_brush_ann("a", 1, 10, 10, 50, 50), _brush_ann("b", 2, 100, 100, 150, 150)]

    def _boom():
        raise MemoryError("test")
    monkeypatch.setattr(c, "_snapshot_annotations", _boom)        # (f)
    _stroke(c, 1, 0, 20, 400, 30, tool=TOOL_ERASER)
    _stroke(c, 1, 120, 120, 200, 200)                             # 겹침 해소
    c._push_undo()
    c._flood_erase(QPointF(30, 40))
    assert c._undo_stack == []
    ids = {a.annotation_id: a for a in c._annotations}
    a = ids["a"]
    assert a.mask[10:20, 10:50].all() and not a.mask[20:, :].any()   # 지우개 + flood
    b = ids["b"]
    assert b.mask[100:120, 100:150].all() and not b.mask[120:150, 120:150].any()


def test_no_copy_when_edit_does_not_touch_mask(canvas: AnnotationCanvas) -> None:
    c = canvas
    c._annotations = [_brush_ann("a", 1, 10, 10, 50, 50), _brush_ann("b", 2, 100, 100, 150, 150)]
    a_mask, b_mask = c._annotations[0].mask, c._annotations[1].mask
    _stroke(c, 3, 300, 200, 350, 250)                             # (g) 떨어진 새 획
    _stroke(c, 1, 200, 0, 250, 300, tool=TOOL_ERASER)             # (g) 떨어진 지우개
    _flood(c, 120, 120)                                           # b만 지움 → a는 그대로
    assert c._annotations[0].annotation_id == "a"
    assert c._annotations[0].mask is a_mask
    assert b_mask[120, 120] == 1                                  # 원본 배열 불변


def test_image_switch_round_trip_keeps_undo(canvas: AnnotationCanvas, tmp_path, monkeypatch) -> None:
    """A→B→A 전환 후 복원된 _prev_undo_stack 스냅샷(잠긴 공유 마스크)이 무결하고,
    Undo 뒤 다시 편집해도 예외·오염이 없다."""
    import cv2
    c = canvas
    paths = {}
    for name in ("a", "b"):
        p = tmp_path / f"{name}.png"
        cv2.imwrite(str(p), np.zeros((H, W, 3), np.uint8))
        paths[name] = p
    monkeypatch.setattr(store, "load", lambda p: [_brush_ann(p.stem, 1, 10, 10, 50, 50)])
    c.load_image(paths["a"])
    before = _legacy_snapshot(c._annotations)
    _stroke(c, 1, 0, 20, 400, 30, tool=TOOL_ERASER)
    c.load_image(paths["b"])
    _stroke(c, 1, 0, 20, 400, 30, tool=TOOL_ERASER)
    c.load_image(paths["a"])
    assert len(c._undo_stack) == 1
    _assert_same(c._undo_stack[0], before)
    c.undo()
    _assert_same(c._annotations, before)
    _stroke(c, 1, 0, 40, 400, 45, tool=TOOL_ERASER)                # 잠긴 마스크 위 재편집
    _assert_same(c._undo_stack[0], before)
    assert not c._annotations[0].mask[40:45, :].any()


def test_overlay_worker_reads_locked_masks(canvas: AnnotationCanvas) -> None:
    c = canvas
    c._annotations = [_brush_ann("a", 1, 10, 10, 50, 50)]
    c._snapshot_annotations()
    assert not c._annotations[0].mask.flags.writeable
    for scale in (0.5, 1.0):
        w = ac._OverlayWorker(c._annotations, W, H, scale, {"a"}, {1: (255, 0, 0)})
        w.run()   # 동기 실행 — 잠긴 마스크에서도 예외 없음


# ── 바이트 예산: 현재 상태와 공유하는 배열은 세지 않는다 ─────────────────────────

def _three(c: AnnotationCanvas) -> None:
    c._annotations = [_brush_ann("a", 1, 10, 10, 50, 50),
                      _brush_ann("b", 2, 100, 100, 150, 150),
                      _brush_ann("c", 3, 200, 200, 250, 250)]


def test_byte_budget_counts_only_snapshot_exclusive_masks(canvas: AnnotationCanvas, monkeypatch) -> None:
    c = canvas
    one = H * W
    budget = int(2.5 * one)
    monkeypatch.setattr(ac, "_MAX_UNDO_BYTES", budget)
    _three(c)   # 현재 상태 3개(=3*one)만으로도 예산 초과 — 공유분을 세면 깊이가 1에 고정된다
    rects = [(15, 15, 40, 40), (105, 105, 140, 140), (205, 205, 240, 240)]
    first_snap = None
    for i in range(7):   # 편집마다 마스크 1개만 복사 → 스냅샷 단독 보유분 +1개
        x0, y0, x1, y1 = rects[i % 3]
        _stroke(c, 1, x0, y0, x1, y1, tool=TOOL_ERASER)
        if i == 0:
            first_snap = c._undo_stack[0]
        live = {id(a.mask) for a in c._annotations if a.mask is not None}
        assert ac._unique_mask_bytes(c._undo_stack, live) <= budget + one   # 이번 편집의 복사 1개분 여유
    assert len(c._undo_stack) > 1
    assert all(first_snap is not x for x in c._undo_stack)          # 가장 오래된 것부터 퇴출
    assert len(c._undo_stack) < 7


def test_pushes_without_copies_reach_step_cap(canvas: AnnotationCanvas, monkeypatch) -> None:
    c = canvas
    monkeypatch.setattr(ac, "_MAX_UNDO_BYTES", 1)   # 단독 보유분이 0이면 예산과 무관
    _three(c)
    for _ in range(ac._MAX_UNDO_STEPS + 10):
        c._push_undo()
    assert len(c._undo_stack) == ac._MAX_UNDO_STEPS


def test_unique_mask_bytes_excludes_live(canvas: AnnotationCanvas) -> None:
    c = canvas
    _three(c)
    s = c._snapshot_annotations()
    live = {id(a.mask) for a in c._annotations}
    assert ac._unique_mask_bytes([s], live) == 0
    assert ac._unique_mask_bytes([s], {id(c._annotations[0].mask)}) == 2 * H * W
