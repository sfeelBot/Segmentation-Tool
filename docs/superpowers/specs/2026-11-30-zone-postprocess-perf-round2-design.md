# zone 후처리 성능 개선 2차 — 설계

- 브랜치: `perf/zone-postprocess-2-20261130` (base: `perf/zone-postprocess-20261130`, PR #43 머지 후 zone 브랜치로 PR)
- 요청 원문: "zone 영역 더 줄여" → 설계·진행 승인("일단 진행해줘", 2026-11-30). 저사양 환경 대응은 사용자가 철회해 범위에서 제외.
- 1차 설계: `2026-11-30-zone-postprocess-perf-design.md` (결과 절에 1차 전후 수치와 남은 병목)

## 의도 / Why
1차(zone-v1.19.2) 후에도 20MP 기준 편집 확정 ≈190ms, Undo ≈195ms, threshold ≈710ms, 웜 전환 ≈407~484ms가 남아 있다. 프로필에서 확인된 구체적 낭비를 제거한다.

## 현재 병목 (1차 후 프로필, 20MP, ms)
- 편집 확정 ≈190: `_reblend_overlay` 93 (`colorize_work_map` 49, `astype` 37), `zone_blob_stats` 56~62.
- Undo/이미지 전환: `ZoneCanvas.set_state()`가 `circles_changed`·`circles_committed`를 둘 다 emit → `_recompute_zones`가 **2번** 실행(전환 프로필 220ms×2).
- threshold ≈710: `_compute_blobs_and_filter` 343 (`np.unique` 116, `astype` 92, CC 52) + reblend + `_recompute_zones`.
- 웜 전환 ≈407~484: `_orig_small_cache` 1칸 재디코딩(≈165) + 위 중복 재계산.

## 목표 / 비목표 / 반목표
- 목표: 위 지연을 줄인다. 합격 기준은 "1차 대비 모든 항목이 같거나 빠름 + 결과 동일"이며 절대 목표 수치는 두지 않는다(미달 수치는 보고).
- 비목표: 저장 형식(`.zone.json`·체크포인트·엑셀) 변경, 새 의존성, UI 흐름·단축키 변경, 스레드/비동기 도입, 해상도를 낮춘 근사 계산, dtype 변경, 메모리 예산/캐시 퇴출 정책, main 브랜치 변경.
- 반목표: 화면 오버레이·존 비율·블랍 통계·엑셀 값이 1픽셀/1값이라도 달라지는 것.

## 접근 후보
- **A. 동작 불변 최적화 묶음 (선택)**: 아래 P1~P3. 결과 동일을 동등성 테스트로 강제.
- B. 백그라운드 스레드로 통계·오버레이 계산: 반영 지연·스레드 규칙 위험 → 제외.
- C. 해상도 낮춘 근사: 값이 달라져 반목표 위반 → 제외.

## 설계 (A)
### P1 — 편집·Undo·전환 공통
1. `set_state()`의 이중 `_recompute_zones`를 1번으로(원 목록 갱신 등 다른 연결 동작은 보존, 존 목록·하이라이트·오버레이 결과 동일).
2. `zone_blob_stats`/`compute_blob_labels`: 마스크 bbox로 잘라 계산(라벨 id 순서·좌표 오프셋 보정으로 결과 동일), 20MP `confidence_map` 전체 float64 변환 제거(필요 픽셀만 변환).
3. `colorize_work_map`: 클래스별 int64 비교 → 룩업 테이블(값이 0~255일 때, 범위 밖이면 기존 경로 폴백).
### P2 — 이미지 전환
- `_orig_small_cache` 1칸 → 소형 LRU(3칸, 칸당 ≤12MB). 웜 전환에서 `refilter`가 불필요하게 다시 도는 경로가 있으면 `_target_cache` 적중으로 처리.
### P3 — threshold (변경 폭이 가장 큼, 마지막 작업)
- 연결요소·블랍별 평균 신뢰도는 threshold와 무관하므로 `(raw_class_map 객체, confidence_map 객체)` 단위 1칸 캐시(강한 참조 보관)로 1회 계산하고, threshold가 바뀌면 거부할 블랍만 재판정해 필터된 `class_map`을 만든다. 결과(`class_map`, `blobs`, blob_id 부여 순서)는 기존 `_compute_blobs_and_filter`와 동일.

## 검증
- 묶음마다 구현 전 기준선·후 재측정(`scratchpad\zone-perf\bench_after.py` 사본) 전후 표.
- 동등성 테스트(신규): bbox 크롭 `zone_blob_stats` == 전체 계산(블랍 id·좌표·ai_score), LUT `colorize_work_map` == 기존, 캐시 기반 threshold 필터 == 기존 `_compute_blobs_and_filter`(여러 threshold·다중 클래스), `set_state` 단일 recompute 후 존 비율·오버레이 동일.
- 기존 전체 테스트 + verifier가 zone 탭 골든 패스(38단계 전/후 비교 스크립트 `scratchpad\zone-verify\golden.py` 재사용) 확인.

## 빌더에게 맡기는 것
캐시 필드·구조, bbox 크롭 구현 세부, 이중 recompute 제거 방식(emit 억제 vs 중복 판정), 테스트 구성.

## 열린 위험
- P3 캐시는 메모리를 더 쓴다(라벨맵 int32 약 80MB/이미지, 1칸). 이번 범위에서는 감수한다.
- 합성 20MP·타원 블랍 기준 계측이라 실제 녹 이미지에서 수치가 다를 수 있다.

## 결과
`bench_after2.py 200`(20MP 합성, 블랍 200개, 중앙값 ms), 1차 후(`out200_after.txt`) vs 2차 후(`out200_after2.txt`).

| 항목 | 1차 후 | 2차 후 | 판정 |
|---|---|---|---|
| 브러시 한 획 확정 (brush=30 / 100) | 187.5 / 190.1 | 129.5 / 133.2 | 빠름 |
| 지우개 한 획 | 202.8 | 124.8 | 빠름 |
| 블랍 삭제 (누적 1..7 / 8..20) | 228.8 / 293.2 | 151.0 / 202.1 | 빠름 |
| Undo (획 30개 누적) | 193.8 | 127.5 | 빠름 |
| Undo (블랍삭제 누적) | 172.6 | 101.7 | 빠름 |
| threshold 캐시 미스(`_on_target_changed`) | 710.4 | 253.7 | 빠름 |
| threshold 캐시 적중 | 188.1 | 93.6 | 빠름 |
| 이미지 전환 콜드 | 959.6 | 779.6 | 빠름 |
| 이미지 전환 웜 (A↔B 반복, 캐시 비움 없음) | 407.0 | 185.4 | 빠름 |

해석 주의: 벤치의 threshold 행은 `_target_cache`만 비우고 새 blob 표 캐시는 비우지 않으므로 "캐시 미스"는 blob 표 캐시가 적중한 상태의 `refilter`(247ms)를 잰다.
"웜" 행은 캐시를 비우지 않고 A↔B를 번갈아 전환한 실측이다(`_target_cache`를 비운 행은 466.7ms로 별도).

**합격 기준(모든 항목이 1차와 같거나 빠름): 항목별 전부 충족.** 악화 항목 없음. 절대 목표(편집 ≤100, 웜 ≤150)는 미달이며 남은 비용은 오버레이 재합성·`_recompute_zones`(약 100ms)다.
