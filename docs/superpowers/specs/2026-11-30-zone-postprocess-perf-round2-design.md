# zone 후처리 성능 개선 2차 (저사양 환경 대응) — 설계

- 브랜치: `perf/zone-postprocess-2-20261130` (base: `perf/zone-postprocess-20261130`, PR #43 머지 후 zone 브랜치로 PR)
- 요청 원문: "zone 영역 더 줄여" + "더 열악한 환경에서 진행할 수 있도록"
- 1차 설계: `2026-11-30-zone-postprocess-perf-design.md` (결과 절에 1차 전후 수치와 남은 병목)

## 의도 / Why
1차(zone-v1.19.2)로 편집·Undo·threshold·전환이 줄었지만 목표(편집 ≤100ms 등)에 못 미친다. 계측은 Ryzen 5 7500F / RAM 32GB에서
했으므로 저사양 PC(RAM 8~16GB, 2~4코어)에서는 시간이 2~3배, 메모리는 한계에 닿는다. 2차는 (a) 남은 시간 병목을 줄이고
(b) 20MP에서의 메모리 사용·피크를 줄여 저사양에서도 쓸 수 있게 하는 것이 목표다.

## 현재 병목 (1차 후 프로필, 20MP, 단위 ms)
- 편집 확정 ≈190: `_reblend_overlay` 93 (`colorize_work_map` 49, `astype` 37), `zone_blob_stats` 56~62, repaint 중 stroke 55.
- Undo/이미지 전환: `set_state()`가 `circles_changed`·`circles_committed`를 둘 다 emit → `_recompute_zones`가 **2번** 실행(전환 프로필에서 220ms×2).
- threshold ≈710: `_compute_blobs_and_filter` 343 (그중 `np.unique` 116, `astype` 92, CC 52), 이후 reblend·`_recompute_zones`.
- 웜 전환 ≈407~484: `_orig_small_cache` 1칸 재디코딩(165) + 위 중복 재계산.
- 메모리: 이미지당 `InferenceResult`(class_map int64 160MB + raw_class_map int64 160MB + confidence float32 80MB ≈ 400MB)가 `self._results`에
  **개수 제한 없이** 쌓임. 편집마다 20MP 임시 배열(float64 160MB 등)로 순간 +500MB, 피크 2.4~2.7GB(이미지 2장). `_TARGET_CACHE_MAX=20`은 20MP에서 이론상 수 GB.

## 목표 / 비목표 / 반목표
- 목표: 아래 묶음으로 편집·Undo·threshold·전환 지연 감소, 20MP 이미지 2~5장 작업 시 메모리 피크·상주량 감소.
- 비목표: 저장 형식(`.zone.json`·체크포인트·엑셀) 변경, 새 의존성, UI 흐름·단축키 변경, 스레드/비동기 도입, 해상도를 낮춘 근사 계산, main 브랜치 변경.
- 반목표: 화면 오버레이·존 비율·블랍 통계·엑셀 값이 1픽셀/1값이라도 달라지는 것. 저사양을 이유로 결과를 근사하지 않는다.

## 열악 환경 검증 방식
실제 저사양 PC가 없으므로 같은 PC에서 **제약 프로필**로 재측정한다: 프로세스 CPU 코어 2개로 제한(`ProcessorAffinity`), `cv2.setNumThreads(2)`,
RSS 피크·상주(WorkingSet)를 편집 시나리오 종료 시점에 기록. 합격 기준은 "1차 대비 시간 개선 + 메모리 피크 감소 + 결과 동일"이며
절대 목표 수치는 두지 않는다(저사양 실측치는 모른다). 한계는 보고서에 명시한다.

## 접근 후보
- **A. 동작 불변 최적화 묶음 (선택)**: 아래 P1~P4. 결과 동일을 동등성 테스트로 강제.
- B. 백그라운드 스레드로 통계·오버레이 계산: 저사양에서 체감은 좋지만 상태 경합·반영 지연, 스레드 규칙 위반 위험 → 제외.
- C. 해상도 낮춘 근사 계산: 값이 달라져 반목표 위반 → 제외.

## 설계 (A)
### P1 — 편집·Undo·전환 공통 (시간)
1. `ZoneCanvas.set_state()`의 이중 `_recompute_zones`(circles_changed/circles_committed 둘 다)를 한 번으로. 다른 연결(원 목록 갱신 등) 동작은 보존.
2. `zone_blob_stats`/`compute_blob_labels`: 마스크의 bbox로 잘라 계산(라벨 id 순서·좌표 오프셋 보정으로 결과 동일), 20MP `confidence_map` 전체 float64 변환 제거(필요 픽셀만 변환). 
3. `colorize_work_map`: 클래스별 int64 비교 → 룩업 테이블(값이 uint8 범위일 때; 범위 밖이면 기존 경로로 폴백).
### P2 — 이미지 전환 (시간)
- `_orig_small_cache` 1칸 → 소형 LRU(2~3칸, 칸당 ≤12MB). 웜 전환에서 `refilter`가 불필요하게 다시 도는 경로가 있는지 확인하고, 있으면 `_target_cache` 적중으로 처리.
### P3 — threshold (시간)
- 연결요소·블랍별 평균 신뢰도는 threshold와 무관하므로 `(raw_class_map 객체, 타겟 id)` 단위로 1회 계산해 캐시하고, 값이 바뀌면 거부할 블랍만 재판정해 필터된 `class_map`을 만든다(`np.unique` 대신 `bincount` 사용). 결과(`class_map`, `blobs`, 정렬/번호 부여)는 기존 `_compute_blobs_and_filter`와 동일.
### P4 — 메모리
1. `_TARGET_CACHE`·`_results`·마스크 LRU가 **개수가 아니라 바이트 예산**으로 비우도록(예산은 상수, 기본안 1.5GB — 구현자가 계측해 조정, 설정 UI 없음). 단 `_results`는 "전체 결과 보기"·일괄 저장에 필요하므로 **이미지 결과를 임의로 잃으면 안 된다**: 예산 초과 시 `class_map`처럼 다시 만들 수 있는 파생물부터 비우고, `raw_class_map`·`confidence_map`·편집 상태(사이드카)는 유지한다.
2. 편집 경로의 20MP 임시 배열 제거(위 P1-2 외에 `_compute_blobs_and_filter`의 `confidence_map.astype(float64)` 등).
3. **[사용자 결정 대기] `class_map`/`raw_class_map` dtype 축소(int64 → uint8 또는 int32)**: 이미지당 약 320MB → 40~160MB로 가장 큰 메모리 절감. 단 `InferenceResult`·추론·배치·엑셀 등 사용처가 넓어 변경 폭이 크다(저장 형식은 불변). 승인 전에는 계획에 넣지 않는다.

## 검증
- 묶음마다 구현 전 기준선·후 재측정(일반 프로필 + 제약 프로필) 전후 표, RSS 피크/상주 기록.
- 동등성 테스트(신규): bbox 크롭 `zone_blob_stats` == 전체 계산 결과(블랍 id·좌표·ai_score), LUT `colorize_work_map` == 기존, 캐시 기반 threshold 필터 == `_compute_blobs_and_filter`(여러 threshold·다중 클래스 입력), `set_state` 단일 recompute 후 존 비율·오버레이 동일, 바이트 예산 LRU가 비우는 순서·재생성 결과 동일.
- 기존 전체 테스트 + verifier가 zone 탭 골든 패스(38단계 전/후 비교 스크립트 재사용: `scratchpad\zone-verify\golden.py`) 확인.

## 빌더에게 맡기는 것
캐시 필드·클래스 구조, 바이트 예산 수치 조정, bbox 크롭 구현 세부, 테스트 구성.

## 열린 위험
- P3 캐시는 메모리를 더 쓸 수 있다(라벨맵 int32 80MB/이미지) — P4 예산에 포함해 상쇄해야 한다.
- 합성 데이터 기준 계측이라 실제 녹 이미지에서 수치가 다를 수 있다. 제약 프로필은 실제 저사양 PC의 근사일 뿐이다.
