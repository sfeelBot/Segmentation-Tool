"""존(Zone) 분석 — 원판(disk) 마스크 집합 차집합 기반 존 분할·퍼센티지 계산.

스펙: docs/specs/zone-analysis-tab-2026-08-25.md "판단 2"·"존 계산 로직" 절.
Qt 의존성 없음(core 규칙) — 순수 numpy 함수.

원을 반지름 오름차순 [C_0(최소), ..., C_{N-1}(최대)]로 정렬했을 때:
    Zone_center = mask(C_0)
    Zone_i      = mask(C_{i+1}) AND NOT mask(C_i)   (i = 0..N-2)
가장 큰 원 밖(이전의 "바깥쪽" 존)은 2026-10-30에 완전히 제거됐다 — 화면 표시/
Excel export/배치 결과표/전체 결과 보기/비율 계산 분모 전부에서 더는 생성되지
않는다(docs/specs/zone-analysis-tab-recipe-architecture-and-layout-2026-10-30.md
5절, 기존 설계 결정 번복). 원 N개 -> 존 N개(중심부 1 + 링 N-1개).
전제: 원들이 대략 nested(중첩)돼 있다 — 배터리 캡 실제 구조상 항상 성립. 수동 편집으로
원을 교차시키는 비정상 입력은 v1에서 방지하지 않는다(스펙 명시, YAGNI).
"""
import math
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass
class Circle:
    id: int
    cx: float
    cy: float
    r: float
    name: str | None = None
    hidden: bool = False   # 2026-10-29 배치 단순화: 존별 비율 패널/export에서만 제외(면적 계산엔 영향 없음)


@dataclass
class Zone:
    index: int          # 0=중심부, 1..N-1=링 (원 N개 기준, 가장 큰 원 밖은 어떤 존에도 속하지 않음)
    name: str
    mask: np.ndarray     # (H, W) bool
    hidden: bool = False   # 귀속 원의 hidden 그대로 상속


def disk_mask(cx: float, cy: float, r: float, img_shape: tuple[int, int]) -> np.ndarray:
    """(x-cx)^2 + (y-cy)^2 <= r^2 벡터화 비교로 원판 마스크 생성 — fillPoly 아님.

    R3-2에서 공개 전환(언더스코어 제거) — `zone_canvas.py`의 브러시 지우기 undo
    복원(전체 재생)이 이 함수를 그대로 재사용한다(스펙 판단 2).

    2026-10-27(P0 성능): 비교를 이미지 전체(H×W) 대신 원의 바운딩박스로만 수행
    — 반환값은 이전과 수학적으로 동일(바운딩박스 밖은 항상 조건을 만족할 수
    없으므로 False)하지만, 반지름이 작은 브러시 스트로크(R 분석 탭 등)에서
    대형 이미지일수록 비용이 크게 줄어든다(Zone 탭의 큰 반지름 원은 바운딩박스가
    이미지 대부분을 덮어 기존과 비슷한 비용 — 회귀 아님, 검증 완료).
    """
    h, w = img_shape
    mask = np.zeros((h, w), dtype=bool)
    if r < 0 or h <= 0 or w <= 0:
        return mask
    x0 = max(0, int(math.floor(cx - r)))
    x1 = min(w, int(math.ceil(cx + r)) + 1)
    y0 = max(0, int(math.floor(cy - r)))
    y1 = min(h, int(math.ceil(cy + r)) + 1)
    if x0 >= x1 or y0 >= y1:
        return mask
    yy, xx = np.ogrid[y0:y1, x0:x1]
    mask[y0:y1, x0:x1] = (xx - cx) ** 2 + (yy - cy) ** 2 <= r ** 2
    return mask


def scale_circles(
    circles: list[tuple],
    from_size: tuple[int, int],
    to_size: tuple[int, int],
) -> list[tuple]:
    """원 좌표를 기준 이미지 크기에서 대상 이미지 크기로 비례 스케일한다.

    배치 적용(R13-B)/레시피 적용(2026-10-01 재설계) 양쪽이 공유하는 순수 함수 —
    Qt 의존성 없음, `zone_analysis_tab.py`/`zone_recipe_dialog.py` 둘 다 이 함수를
    재사용한다(중복 제거). `*rest`(이름 등 4번째 이후 원소)는 좌표 변환 없이 그대로
    통과시킨다 — 기존 3요소 호출부도 그대로 동작한다."""
    fw, fh = from_size
    tw, th = to_size
    if fw <= 0 or fh <= 0 or (fw, fh) == (tw, th):
        return list(circles)
    sx, sy = tw / fw, th / fh
    return [(cx * sx, cy * sy, r * (sx + sy) / 2, *rest) for cx, cy, r, *rest in circles]


def zones_from_circles(
    circles: list[Circle], img_shape: tuple[int, int],
) -> list[Zone]:
    """반지름 오름차순 정렬 후 원판 마스크 차집합으로 존 목록 생성.

    원이 없으면 빈 리스트(존 개념 자체가 성립하지 않음). 원 N개면 존 N개
    (중심부 1 + 링 N-1개) — 가장 큰 원 밖("바깥쪽" 존)은 2026-10-30에 생성
    자체를 하지 않는 쪽으로 번복됐다(화면/Excel/계산 전부에서 제외).
    """
    if not circles:
        return []
    sorted_c = sorted(circles, key=lambda c: c.r)
    n = len(sorted_c)
    masks = [disk_mask(c.cx, c.cy, c.r, img_shape) for c in sorted_c]

    zones = [Zone(0, sorted_c[0].name or "중심부", masks[0], sorted_c[0].hidden)]
    for i in range(n - 1):
        zones.append(Zone(
            i + 1, sorted_c[i + 1].name or f"링 {i + 1}", masks[i + 1] & ~masks[i],
            sorted_c[i + 1].hidden,
        ))
    return zones


def apply_manual_strokes(
    mask: np.ndarray,
    manual_strokes: list[tuple[bool, list[tuple[float, float, float]]]],
) -> np.ndarray:
    """수동 그리기/지우기를 시간순으로 적용(마지막 스트로크 우선). `disk_mask()` 재사용.

    R-ZONE-3에서 `ZoneCanvas.apply_manual_strokes()`(인스턴스 메서드)를 순수
    함수로 승격 — 현재 화면 캔버스가 아닌 다른 이미지의 사이드카 상태(배치
    처리 중 재조회한 `manual_strokes`)에도 적용할 수 있어야 하기 때문이다.

    2026-11-12(성능, perf-2026-11-11 D1): 스탬프마다 전체 프레임 `disk_mask()`를 OR하지
    않고 그 스탬프 bbox만 잘라 칠한다 — 한 스트로크의 스탬프는 `draw`가 같아 "OR 후 1회
    대입"과 결과가 같다. bbox·비교식은 `disk_mask()`와 문자 그대로 같아야 한다(경계 픽셀).
    스트로크 단위 bbox 합집합에서 스탬프마다 평가하면 긴 대각선 획에서 더 느려진다(검토 R1).
    """
    result = mask.copy()
    h, w = mask.shape
    for draw, stroke in manual_strokes:
        for cx, cy, r in stroke:
            if r < 0:
                continue
            x0 = max(0, int(math.floor(cx - r)))
            x1 = min(w, int(math.ceil(cx + r)) + 1)
            y0 = max(0, int(math.floor(cy - r)))
            y1 = min(h, int(math.ceil(cy + r)) + 1)
            if x0 >= x1 or y0 >= y1:
                continue
            yy, xx = np.ogrid[y0:y1, x0:x1]
            result[y0:y1, x0:x1][(xx - cx) ** 2 + (yy - cy) ** 2 <= r ** 2] = draw
    return result


def apply_edits(
    mask: np.ndarray,
    manual_strokes: list[tuple[bool, list[tuple[float, float, float]]]],
    removed_blob_ids: set[int] | list[int] = (),
    removed_points: list[tuple[int, int, int]] = (),
    labels: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """타겟 마스크에 블랍 삭제·브러시 스트로크를 시간순으로 적용한 `(ai_mask, final_mask)`.

    `final_mask`: 화면에 보이는 최종 마스크. `ai_mask`: 원래 검출 픽셀 중 블랍 삭제로
    지워지지 않은 것(`zone_blob_stats()`의 AI 점수 계산용 — 삭제한 자리에 다시 그린
    픽셀은 수동 편집으로 본다). 캔버스(`ZoneCanvas.edited_masks()`)와 배치/"전체 결과
    보기"(`_compute_zone_rows()`)가 이 함수 하나를 공유한다 — 따로 계산하면 화면과
    결과표가 어긋난다(R 탭 BUG-054와 같은 부류).

    `removed_points`(zone-v1.18.0): `(x, y, n)` — 스트로크 n개까지 적용한 마스크에서
    (x, y)를 포함한 연결 성분(4-연결, `compute_blob_labels()`와 동일)을 지운다. 그 전에
    그린 브러시분도 같은 덩어리면 함께 사라지고, 그 뒤 스트로크는 영향을 받지 않는다.
    bbox가 아니라 픽셀 단위 flood fill이라 링 모양 블랍을 지워도 안쪽 블랍은 남는다.
    `removed_blob_ids`(zone-v1.17.x 이하 사이드카): `mask`의 라벨 id — 이전 버전과 같이
    스트로크보다 먼저 지운다. `labels`는 `mask`의 라벨맵을 이미 갖고 있을 때 재계산을
    피하는 용도. 입력 `mask`는 건드리지 않는다."""
    ai_mask = mask
    if removed_blob_ids:
        if labels is None:
            labels, _, _ = compute_blob_labels(mask)
        ai_mask = mask & ~np.isin(labels, list(removed_blob_ids))
    by_n: dict[int, list[tuple[int, int]]] = {}
    for x, y, n in removed_points:
        by_n.setdefault(min(max(int(n), 0), len(manual_strokes)), []).append((int(x), int(y)))
    if not by_n:
        return ai_mask, apply_manual_strokes(ai_mask, manual_strokes)
    ai_mask = ai_mask.astype(bool)   # 복사본 — 아래에서 제자리 수정
    h, w = mask.shape
    final, start = ai_mask, 0
    for n in sorted(by_n):
        final = apply_manual_strokes(final, manual_strokes[start:n])   # 항상 복사본
        start = n
        u8 = final.view(np.uint8)   # bool(0/1)과 메모리 공유 — floodFill이 받는 dtype
        for x, y in by_n[n]:
            if not (0 <= x < w and 0 <= y < h) or not final[y, x]:
                continue
            _, _, _, (bx, by, bw, bh) = cv2.floodFill(u8, None, (x, y), 2, flags=4)
            gone = u8[by:by + bh, bx:bx + bw] == 2   # 채워진 픽셀만(bbox 안에서 판정)
            final[by:by + bh, bx:bx + bw][gone] = False
            ai_mask[by:by + bh, bx:bx + bw][gone] = False
    return ai_mask, apply_manual_strokes(final, manual_strokes[start:])


def zone_stats(
    zone_mask: np.ndarray, target_class_mask: np.ndarray, zone_area: int | None = None,
) -> float:
    """존 마스크 면적 대비 타겟 클래스(AND) 픽셀 비율(%).

    `zone_area`는 호출부가 캐시한 `np.count_nonzero(zone_mask)`(같은 값이어야 함).
    분자는 타겟 마스크의 bbox 안에서만 AND한다 — 밖은 어차피 0이라 결과 동일."""
    area = np.count_nonzero(zone_mask) if zone_area is None else zone_area   # bool 전용(D13) — 정수 마스크 sum과 의미가 다름
    if area == 0:
        return 0.0
    rows = np.flatnonzero(target_class_mask.any(axis=1))
    if rows.size == 0:
        hit = 0
    else:
        cols = np.flatnonzero(target_class_mask.any(axis=0))
        sl = (slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1))
        hit = np.count_nonzero(zone_mask[sl] & target_class_mask[sl])
    return hit / area * 100.0


def compute_blob_labels(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """타겟 클래스 이진 마스크 -> (라벨맵, stats, centroids). 블랍 클릭 삭제 +
    R3 Excel blob 내보내기가 공유하는 헬퍼.

    상하좌우로 이어진 픽셀만 같은 블랍으로 보는 4-connectivity를 사용한다 —
    `inference_engine._compute_blobs_and_filter()`와 API는 비슷하지만 confidence/
    size threshold 필터링까지 가져오면 이 탭엔 불필요한 결합이 생겨(스펙 "블랍 삭제"
    절) 별도로 둔다. 라벨 0 = 배경. `stats[label] = [x, y, w, h, area]`(OpenCV 표준
    컬럼 순서, `CC_STAT_LEFT/TOP/WIDTH/HEIGHT/AREA`). `centroids[label] = (cx, cy)`
    (R3 — `zone_blob_stats()`가 zone 배정에 사용, 이미 계산되는 값이라 추가 비용 없음).
    """
    _, labels, stats, centroids = cv2.connectedComponentsWithStats(
        mask.astype(np.uint8), connectivity=4
    )
    return labels, stats, centroids


@dataclass
class ZoneBlobStat:
    """R3 — zone별 blob 하나의 통계(Excel `zone_blobs` 시트 1행에 대응)."""
    zone_name: str
    blob_id: int             # final_mask 라벨 순서 기준 1부터
    pixel_count: int
    ai_score: float | None   # 0~1, 순수 수동 blob(ai_mask 교집합 없음)이면 None
    centroid_x: float
    centroid_y: float
    bbox_x: int
    bbox_y: int
    bbox_w: int
    bbox_h: int


def zone_blob_stats(
    zones: list[Zone],
    ai_mask: np.ndarray,
    final_mask: np.ndarray,
    confidence_map: np.ndarray,
) -> list[ZoneBlobStat]:
    """blob(연결요소, `final_mask` 기준) 단위로 zone 배정 + AI 점수를 계산한다.

    blob의 "모양"은 최종 편집 결과(`final_mask`, AI 예측 + 수동 그리기/지우기 반영)
    기준으로 나누되, AI 점수는 원래 모델이 예측한 픽셀(`ai_mask`)에서만 confidence
    평균을 낸다 — 사람이 브러시로 새로 그려 넣은 픽셀은 confidence 자체가 없으므로
    자동으로 제외되고, 그 blob 전체의 AI 예측 부분 평균이 대표값으로 쓰인다(스펙
    "R3" 판단 2). 교집합이 전혀 없으면(100% 수동 blob) `ai_score=None`.
    zone 배정은 blob 중심점(centroid) 기준(스펙 판단 3).
    """
    h, w = final_mask.shape
    # final_mask 밖의 ai 픽셀은 라벨 0(배경)이라 점수에 쓰이지 않는다 -> final_mask의
    # bbox만 잘라 라벨링·집계한다(20MP 전체 라벨링/float64 변환 회피). 크롭 안에서도
    # 라벨 번호는 래스터 순서 그대로라 전체 이미지 기준과 같다.
    rows = np.flatnonzero(final_mask.any(axis=1))
    if rows.size == 0:
        return []
    cols = np.flatnonzero(final_mask.any(axis=0))
    y0, y1, x0, x1 = int(rows[0]), int(rows[-1]) + 1, int(cols[0]), int(cols[-1]) + 1
    labels, stats, centroids = compute_blob_labels(final_mask[y0:y1, x0:x1])
    n_labels = stats.shape[0]

    ai_crop = ai_mask[y0:y1, x0:x1]
    ai_labels = labels[ai_crop]
    ai_conf = confidence_map[y0:y1, x0:x1][ai_crop].astype(np.float64)
    ai_cnt = np.bincount(ai_labels, minlength=n_labels)
    ai_sum = np.bincount(ai_labels, weights=ai_conf, minlength=n_labels)

    results: list[ZoneBlobStat] = []
    for lbl in range(1, n_labels):   # 0 = 배경
        pixel_count = int(stats[lbl, cv2.CC_STAT_AREA])
        if pixel_count == 0:
            continue
        cnt = int(ai_cnt[lbl])
        ai_score = float(ai_sum[lbl] / cnt) if cnt > 0 else None

        # 원 좌표계로 복원. cv2 중심점 = 정수합/면적(float64 나눗셈 1회)이므로 크롭 기준
        # 정수합을 round로 복원한 뒤 x0·면적을 더해 다시 1회 나누면 전체 이미지 값과 비트 동일.
        # (Σx)/n + x0 는 (Σx + x0·n)/n 과 1ulp 다를 수 있어 단순 `+= x0` 는 쓰지 않는다.
        cx = (round(centroids[lbl, 0] * pixel_count) + x0 * pixel_count) / pixel_count
        cy = (round(centroids[lbl, 1] * pixel_count) + y0 * pixel_count) / pixel_count
        px = min(max(int(round(cx)), 0), w - 1)
        py = min(max(int(round(cy)), 0), h - 1)
        zone_name = "미분류"   # 가장 큰 원 밖("바깥쪽" 존, 2026-10-30 제거)이거나 수동 그리기로
        # 원 밖에 찍힌 blob — 어떤 존에도 속하지 않으면 여기로 떨어진다(이제 실제로 도달 가능).
        for zone in zones:
            if zone.mask[py, px]:
                zone_name = zone.name
                break

        results.append(ZoneBlobStat(
            zone_name=zone_name,
            blob_id=lbl,
            pixel_count=pixel_count,
            ai_score=ai_score,
            centroid_x=float(cx),
            centroid_y=float(cy),
            bbox_x=int(stats[lbl, cv2.CC_STAT_LEFT]) + x0,
            bbox_y=int(stats[lbl, cv2.CC_STAT_TOP]) + y0,
            bbox_w=int(stats[lbl, cv2.CC_STAT_WIDTH]),
            bbox_h=int(stats[lbl, cv2.CC_STAT_HEIGHT]),
        ))
    return results


def zone_name_sort_key(name: str) -> tuple[int, int]:
    """중심부 -> 링 N(N 오름차순) -> 바깥쪽 순 정렬 키 (스펙 R3-2 판단 4).

    2026-10-01 공개 전환(언더스코어 제거) — `zone_batch_result_dialog.py`의
    필터 바(존 토글 버튼 정렬 순서)가 `pivot_wide_format()`과 동일한 중심->외곽
    순서를 재사용한다(scale_circles와 동일한 승격 패턴)."""
    if name == "중심부":
        return (0, 0)
    if name == "바깥쪽":
        return (2, 0)
    import re
    m = re.search(r"\d+", name)
    return (1, int(m.group()) if m else 0)


def pivot_wide_format(
    rows: list[tuple[str, str, float]]
) -> tuple[list[str], list[str], dict[tuple[str, str], float]]:
    """(이미지파일명, 존이름, 퍼센티지) long rows -> (이미지목록, 정렬된 존이름 열목록, 값 dict).

    없는 (이미지, 존) 조합은 값 dict에 키가 없음 -> 호출부가 공란/N-A로 렌더링.
    이미지 목록은 rows에 처음 등장한 순서 유지, 존 이름 열은 전체 rows에서 관측된
    합집합을 중심부->링 N(오름차순)->바깥쪽 순으로 정렬(스펙 판단 4, 원 개수가
    이미지마다 달라도 자연스러운 중심->외곽 순서 유지).
    """
    images: list[str] = []
    seen_images: set[str] = set()
    zone_names: dict[str, None] = {}   # set() 대신 — 첫 등장 순서 보존(동점 정렬 결정성, 2026-10-03#5)
    values: dict[tuple[str, str], float] = {}
    for image_name, zone_name, pct in rows:
        if image_name not in seen_images:
            seen_images.add(image_name)
            images.append(image_name)
        zone_names[zone_name] = None
        values[(image_name, zone_name)] = pct
    zone_cols = sorted(zone_names, key=zone_name_sort_key)
    return images, zone_cols, values


def drop_hidden(
    zones: list[Zone], rows: list, blob_rows: list[tuple[str, "ZoneBlobStat"]],
) -> tuple[list, list]:
    """존 숨김(hidden=True) 필터 — 표시(`_recompute_zones()`류)/export
    (`_on_export_single()`/`_compute_zone_rows()`) 레이어가 공유하는 헬퍼
    (요구사항 6, DRY — 숨김 필터 로직을 한 곳에만 둔다). 면적/퍼센티지 계산
    자체는 건드리지 않는다(순수 표시+export 필터).

    `rows`는 `zones`와 완전히 같은 순서로 생성된 목록이어야 한다(zip은 위치
    기반이라 (name,pct) 2-tuple이든 (image,name,pct) 3-tuple이든 모양은 무관).
    `blob_rows`는 (이미지파일명, ZoneBlobStat) 목록 — blob은 zone index가 없어
    숨겨진 존의 "이름 집합"으로 걸러낸다(이름 충돌 시 과도하게 걸러질 수 있는
    기존 한계를 그대로 상속, `max_blob_pixels_by_zone()`도 이미 동일 전제)."""
    hidden_names = {z.name for z in zones if z.hidden}
    visible_rows = [row for zone, row in zip(zones, rows) if not zone.hidden]
    visible_blob_rows = [br for br in blob_rows if br[1].zone_name not in hidden_names]
    return visible_rows, visible_blob_rows


def max_blob_pixels_by_zone(
    blob_rows: list[tuple[str, "ZoneBlobStat"]],
) -> dict[tuple[str, str], int]:
    """(이미지파일명, ZoneBlobStat) 목록 -> (이미지,존)별 최대 blob 픽셀수.
    해당 (이미지,존) 조합에 blob이 하나도 없으면 키가 없음(호출부가 0으로 렌더링)."""
    result: dict[tuple[str, str], int] = {}
    for image_name, stat in blob_rows:
        key = (image_name, stat.zone_name)
        result[key] = max(result.get(key, 0), stat.pixel_count)
    return result


def export_zone_percentages_to_excel(
    rows: list[tuple[str, str, float]],
    out_path: Path,
    blob_rows: list[tuple[str, ZoneBlobStat]] | None = None,
) -> None:
    """(이미지파일명, 존이름, 타겟비율%) long format 목록을 xlsx로 저장.

    `inference_engine.export_blobs_to_excel()`과 동일한 openpyxl 패턴(헤더만 볼드)을
    스키마만 바꿔 복제. R3-2부터 시트 2개 — 기존 long 시트("zones") 유지 +
    `pivot_wide_format()` 기반 wide 시트("zones_wide") 추가(애디티브, 시그니처 불변
    — 기존 호출부 전부 무변경으로 wide 시트를 자동으로 얻는다).

    R3: `blob_rows`가 주어지면(선택 인자, 하위 호환) 3번째 시트 "zone_blobs" 추가 —
    zone별 blob 크기 + AI 점수(`ZoneBlobStat.ai_score is None`이면 "N/A").
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = "zones"
    ws.append(["이미지파일명", "존이름", "타겟비율(%)", "최대 blob 픽셀수"])
    for cell in ws[1]:
        cell.font = Font(bold=True)

    max_blobs = max_blob_pixels_by_zone(blob_rows) if blob_rows else {}
    for image_name, zone_name, pct in rows:
        cell = "" if blob_rows is None else max_blobs.get((image_name, zone_name), 0)
        ws.append([image_name, zone_name, round(pct, 2), cell])

    images, zone_cols, values = pivot_wide_format(rows)
    ws2 = wb.create_sheet("zones_wide")
    ws2.append(["이미지파일명"] + zone_cols)
    for cell in ws2[1]:
        cell.font = Font(bold=True)
    for img in images:
        ws2.append(
            [img] + [round(values[(img, z)], 2) if (img, z) in values else "" for z in zone_cols]
        )

    if blob_rows:
        ws3 = wb.create_sheet("zone_blobs")
        ws3.append([
            "이미지파일명", "존이름", "blob_id", "픽셀수(면적)", "AI 점수(%)",
            "중심x", "중심y", "bbox_x", "bbox_y", "bbox_w", "bbox_h",
        ])
        for cell in ws3[1]:
            cell.font = Font(bold=True)
        for image_name, s in blob_rows:
            ai_score = "N/A" if s.ai_score is None else round(s.ai_score * 100, 2)
            ws3.append([
                image_name, s.zone_name, s.blob_id, s.pixel_count, ai_score,
                round(s.centroid_x, 1), round(s.centroid_y, 1),
                s.bbox_x, s.bbox_y, s.bbox_w, s.bbox_h,
            ])

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(out_path))


if __name__ == "__main__":
    def _stat(zone_name: str, blob_id: int, pixel_count: int) -> ZoneBlobStat:
        return ZoneBlobStat(
            zone_name=zone_name, blob_id=blob_id, pixel_count=pixel_count,
            ai_score=None, centroid_x=0.0, centroid_y=0.0,
            bbox_x=0, bbox_y=0, bbox_w=1, bbox_h=1,
        )

    # ── self-check: 5x5 합성 이미지, 원 1개(cx=2, cy=2, r=1) — 손계산 검산 ──────
    # (x-2)^2+(y-2)^2<=1 만족 픽셀: (2,1)(1,2)(2,2)(3,2)(2,3) = 5개 (전체 25개 중)
    # 2026-10-30: "바깥쪽" 존 완전 제거 — 원 N개면 존 N개(중심부 + 링 N-1개).
    shape = (5, 5)
    circles = [Circle(1, 2, 2, 1)]
    zones = zones_from_circles(circles, shape)
    assert len(zones) == 1, "원 1개 -> 존 1개(중심부, 바깥쪽 없음)"
    assert zones[0].name == "중심부"
    assert zones[0].mask.sum() == 5, f"중심부 면적 5 예상, 실측 {zones[0].mask.sum()}"

    # 타겟 마스크 = 중심부와 정확히 일치 -> 중심부 100%
    target = zones[0].mask
    assert zone_stats(zones[0].mask, target) == 100.0

    # ── 원 2개 중첩 — 파티션 불변식(2026-10-30 갱신): 존들의 합집합 = 가장 큰
    # 원 안쪽 전체(원 밖은 어떤 존에도 속하지 않는 게 의도된 동작), 겹침 없음 ──
    circles2 = [Circle(1, 4, 4, 1), Circle(2, 4, 4, 3)]
    zones2 = zones_from_circles(circles2, shape)
    assert len(zones2) == 2, "원 2개 -> 존 2개(중심부/링 1, 바깥쪽 없음)"
    assert [z.name for z in zones2] == ["중심부", "링 1"]
    outer_mask = disk_mask(4, 4, 3, shape)
    total = sum(int(z.mask.sum()) for z in zones2)
    assert total == int(outer_mask.sum()), "존 면적 합 = 가장 큰 원 안쪽 면적(원 밖 제외, 겹침/누락 없음)"
    for a in zones2:
        for b in zones2:
            if a is not b:
                assert not (a.mask & b.mask).any(), "존끼리 겹치면 안 됨"
        assert not (a.mask & ~outer_mask).any(), "존은 가장 큰 원 안쪽에만 있어야 함(원 밖은 어느 존에도 없음)"

    # 타겟 마스크 = 전체 이미지(전부 녹) -> 모든 존 100%
    all_ones = np.ones(shape, dtype=bool)
    for z in zones2:
        assert zone_stats(z.mask, all_ones) == 100.0

    # 원 0개 -> 존 없음
    assert zones_from_circles([], shape) == []

    # ── compute_blob_labels: 서로 떨어진 블랍 2개 검산 ──────────────────────
    blob_mask = np.zeros((6, 6), dtype=np.uint8)
    blob_mask[0:2, 0:2] = 1   # 블랍 A, 면적 4
    blob_mask[4:6, 4:6] = 1   # 블랍 B, 면적 4
    labels, stats, centroids = compute_blob_labels(blob_mask)
    assert labels.shape == blob_mask.shape
    unique_labels = set(np.unique(labels).tolist()) - {0}
    assert len(unique_labels) == 2, f"블랍 2개 예상, 실측 {len(unique_labels)}"
    for lbl in unique_labels:
        assert stats[lbl, 4] == 4, f"블랍 면적 4 예상, 실측 {stats[lbl, 4]}"
    assert labels[0, 0] != labels[5, 5] and labels[0, 0] != 0 and labels[5, 5] != 0
    assert centroids.shape == (3, 2), "centroids: 배경(0) 포함 3행"

    # ── pivot_wide_format: 이미지 3장, 존 개수 2/2/3개 섞은 케이스(R3-2) ────────
    wide_rows = [
        ("a.jpg", "중심부", 10.0), ("a.jpg", "바깥쪽", 20.0),
        ("b.jpg", "중심부", 30.0), ("b.jpg", "바깥쪽", 40.0),
        ("c.jpg", "중심부", 50.0), ("c.jpg", "링 1", 60.0), ("c.jpg", "바깥쪽", 70.0),
    ]
    images, zone_cols, values = pivot_wide_format(wide_rows)
    assert images == ["a.jpg", "b.jpg", "c.jpg"], f"이미지 순서 유지 실패: {images}"
    assert zone_cols == ["중심부", "링 1", "바깥쪽"], f"정렬 순서(중심부->링->바깥쪽) 실패: {zone_cols}"
    assert values[("a.jpg", "중심부")] == 10.0
    assert ("a.jpg", "링 1") not in values, "없는 조합은 값 dict에 키가 없어야 함(공란 렌더링용)"
    assert values[("c.jpg", "링 1")] == 60.0

    # ── apply_manual_strokes: 마지막 스트로크가 우선(last-write-wins) ──────────
    base = np.zeros((9, 9), dtype=bool)
    strokes = [(True, [(4.0, 4.0, 2.0)]), (False, [(4.0, 4.0, 1.0)])]
    edited = apply_manual_strokes(base, strokes)
    assert edited[4, 2], "그리기 스트로크 반경 밖(x=2)은 True로 남아야 함"
    assert not edited[4, 4], "지우기 스트로크가 마지막이라 중심(4,4)은 False여야 함"

    # ── apply_edits(zone-v1.18.0): 최종 마스크의 연결 성분 삭제 ─────────────────
    det = np.zeros((40, 40), dtype=bool)
    det[5:35, 5:35] = True
    det[8:32, 8:32] = False      # 링(테두리 3px)
    det[18:22, 18:22] = True     # 링 안쪽의 별개 블랍
    det[0:2, 38:40] = True       # 구석 블랍
    det_before = det.copy()
    brush_only = (True, [(2.0, 37.0, 1.0)])     # 검출과 떨어진 브러시 전용 영역
    brush_joined = (True, [(20.0, 3.0, 2.0)])   # 링 위쪽에 맞닿게 덧그림(y=1..5)

    ai0, fin0 = apply_edits(det, [brush_only, brush_joined])
    assert ai0 is det or np.array_equal(ai0, det)
    assert np.array_equal(fin0, apply_manual_strokes(det, [brush_only, brush_joined]))

    # 브러시로만 그린 영역 삭제 — 다른 건 그대로
    ai1, fin1 = apply_edits(det, [brush_only, brush_joined], removed_points=[(2, 37, 2)])
    assert not fin1[37, 2] and int(fin0.sum() - fin1.sum()) == 5, "브러시 전용 영역(5px)만 삭제"
    assert np.array_equal(ai1, det), "검출 픽셀은 그대로"

    # 검출(링) + 맞닿은 브러시 통삭제, 링 안쪽 블랍·구석 블랍은 보존(bbox 삭제 아님)
    ai2, fin2 = apply_edits(det, [brush_only, brush_joined], removed_points=[(20, 2, 2)])
    assert not fin2[2, 20] and not fin2[6, 6] and not fin2[33, 33], "링 + 브러시분 전부 삭제"
    assert fin2[20, 20] and fin2[19, 19], "링 안쪽 블랍 보존(BUG-063과 같은 일이 없어야 함)"
    assert fin2[0, 39] and fin2[37, 2], "무관한 블랍·브러시 영역 보존"
    assert not ai2[6, 6] and ai2[20, 20], "ai_mask에서도 삭제한 검출 픽셀만 빠진다"

    # 삭제 이후 스트로크는 살아남고(재브러시), 삭제 이전 스트로크는 같이 지워진다
    rebrush = (True, [(6.0, 6.0, 1.0)])
    ai3, fin3 = apply_edits(det, [brush_only, brush_joined, rebrush], removed_points=[(20, 2, 2)])
    assert fin3[6, 6] and not fin3[6, 20] and not fin3[2, 20], "재브러시만 생존"
    assert not ai3[6, 6], "삭제한 자리에 다시 그린 픽셀은 AI 픽셀이 아니다"
    _, fin3b = apply_edits(det, [brush_only, brush_joined, rebrush], removed_points=[(20, 2, 3)])
    assert not fin3b[6, 6], "n=3(재브러시 뒤 삭제)이면 재브러시분도 같은 덩어리라 삭제"

    # 지우개로 갈라진 조각은 별개 — 한쪽만 삭제
    bar = np.zeros((10, 30), dtype=bool)
    bar[4:6, 2:28] = True
    cut = (False, [(15.0, 4.5, 2.0)])
    _, fin4 = apply_edits(bar, [cut], removed_points=[(5, 4, 1)])
    assert not fin4[4, 5] and fin4[4, 25], "갈라진 왼쪽만 삭제, 오른쪽 보존"

    # 빈 곳/범위 밖 지점은 무시
    _, fin5 = apply_edits(det, [], removed_points=[(15, 15, 0), (99, 99, 0), (-1, 0, 0)])
    assert np.array_equal(fin5, det)

    # 구 removed_blob_ids(라벨 id) 상태는 이전 계산식과 동일
    old_labels, _, _ = compute_blob_labels(det)
    ring_id = int(old_labels[6, 6])
    legacy_strokes = [brush_joined, (False, [(20.0, 20.0, 1.0)])]
    old_ai = det & ~np.isin(old_labels, [ring_id])
    old_final = apply_manual_strokes(old_ai, legacy_strokes)
    for lbl in (None, old_labels):
        ai6, fin6 = apply_edits(det, legacy_strokes, removed_blob_ids={ring_id}, labels=lbl)
        assert np.array_equal(ai6, old_ai) and np.array_equal(fin6, old_final), "구 사이드카 결과 동일"
    assert fin6[2, 20], "구 방식은 브러시분이 남는다(이전 동작 그대로)"

    assert np.array_equal(det, det_before), "입력 mask 불변"

    # ── zone_blob_stats: AI blob 1개(중심부, 교집합 있음) + 원 밖 순수 수동 blob
    # 1개(2026-10-30: "바깥쪽" 존 제거로 "미분류" 폴백이 실제로 도달 가능해짐,
    # 전엔 전체 이미지를 파티션해 도달 불가능한 코드였음) ─────────────────────
    shape2 = (10, 10)
    zones3 = zones_from_circles([Circle(1, 2, 2, 1)], shape2)   # 중심부(2,2 부근)만
    final2 = np.zeros(shape2, dtype=bool)
    final2[2, 2] = True                      # blob A: 중심부 zone, AI 예측 픽셀
    final2[8, 8] = True                      # blob B: 원 밖, 순수 수동(AI 교집합 없음)
    ai_mask2 = np.zeros(shape2, dtype=bool)
    ai_mask2[2, 2] = True                    # blob A만 AI가 실제로 예측
    conf_map2 = np.zeros(shape2, dtype=np.float32)
    conf_map2[2, 2] = 0.75

    blob_stats = zone_blob_stats(zones3, ai_mask2, final2, conf_map2)
    assert len(blob_stats) == 2, f"blob 2개 예상, 실측 {len(blob_stats)}"
    by_pos = {(s.centroid_x, s.centroid_y): s for s in blob_stats}
    blob_a = by_pos[(2.0, 2.0)]
    blob_b = by_pos[(8.0, 8.0)]
    assert blob_a.zone_name == "중심부", f"blob A는 중심부 배정 예상, 실측 {blob_a.zone_name}"
    assert blob_a.ai_score is not None and abs(blob_a.ai_score - 0.75) < 1e-6, \
        f"blob A AI 점수 0.75 예상, 실측 {blob_a.ai_score}"
    assert blob_b.zone_name == "미분류", f"원 밖 blob은 미분류 배정 예상, 실측 {blob_b.zone_name}"
    assert blob_b.ai_score is None, f"순수 수동 blob은 AI 점수 None(N/A) 예상, 실측 {blob_b.ai_score}"
    assert blob_a.pixel_count == 1 and blob_b.pixel_count == 1

    # ── 존 이름 커스터마이즈(2026-10-03#5): 지정하면 그 이름, 없으면 자동 이름 ──
    circles4 = [Circle(1, 2, 2, 1, "상부")]
    zones4 = zones_from_circles(circles4, shape)
    assert len(zones4) == 1
    assert zones4[0].name == "상부"

    # ── hidden(2026-10-29): 원의 hidden이 해당 존에 그대로 전파 ───────────────
    circles5 = [Circle(1, 2, 2, 1, hidden=True), Circle(2, 2, 2, 3, hidden=False)]
    zones5 = zones_from_circles(circles5, shape)
    assert len(zones5) == 2
    assert zones5[0].hidden is True and zones5[1].hidden is False

    # ── drop_hidden: 숨긴 존은 rows에서, 그 이름의 blob은 blob_rows에서 제외 ──────
    rows5 = [("중심부", 10.0), ("링 1", 20.0)]
    blob_rows5 = [("img.png", _stat("중심부", 1, 5)), ("img.png", _stat("링 1", 2, 7))]
    visible_rows, visible_blob_rows = drop_hidden(zones5, rows5, blob_rows5)
    assert visible_rows == [("링 1", 20.0)], "숨긴 중심부가 제외돼야 함"
    assert [s.blob_id for _img, s in visible_blob_rows] == [2], "숨긴 존 이름(중심부)의 blob도 제외"

    print("zone_metrics self-check OK")
