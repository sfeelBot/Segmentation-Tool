# zone 후처리 성능 개선 3차 — 설계

- 브랜치: `perf/zone-postprocess-3-20261201` (base: `perf/zone-postprocess-2-20261130`; 1차 PR #43 머지 후 순서대로 zone 브랜치로 PR)
- 요청 원문: "나머지 병목 3차 진행" (2026-12-01). main 라벨링 탭 개선은 옆 세션 종료 후 별도 진행.
- 이전 설계: `2026-11-30-zone-postprocess-perf-design.md`(1차), `2026-11-30-zone-postprocess-perf-round2-design.md`(2차, 결과 절에 전후 수치)

## 의도 / Why
2차 후 편집 확정 ≈130ms, Undo ≈128ms, 웜 전환 ≈185ms(절대 목표 편집 ≤100ms, 웜 ≤150ms)가 남았다. 2차 최종 리뷰의 프로필에서 남은 시간은
오버레이 재합성(`_blend` ≈34ms, `colorize_work_map` ≈21ms, `downscale_mask` ≈12ms), 존 비율(`zone_stats` ≈12ms/3호출), `zone_blob_stats` ≈23ms,
전환 시 `_zones_for` ≈44ms다.

## 목표 / 비목표 / 반목표
- 목표: 위 항목을 줄여 편집 확정·Undo를 ≈100ms 안팎으로. 합격 기준은 "2차 대비 모든 항목이 같거나 빠름 + 결과 동일". 절대 목표 미달이면 수치 보고.
- 비목표: 저장 형식, 새 의존성, UI 흐름·단축키, 스레드/비동기 도입, 해상도 근사, dtype 변경, 메모리 예산/퇴출 정책, `downscale_mask`를 PIL 외 보간(cv2)으로 교체(샘플 격자가 달라질 수 있음), `_zones_for` 캐시 확대(메모리 대비 효과 불확실), main 브랜치 변경.
- 반목표: 화면 오버레이·존 비율·블랍 통계·엑셀 값이 1픽셀/1비트라도 달라지는 것.

## 접근 후보
- **A. 동작 불변 최적화 (선택)**: 룩업 연산 가속, 증분 합성, 존 비율 크롭.
- B. 편집 영역(dirty rect)만 갱신하는 전 파이프라인 증분화: 가장 빠르나 캐시 키·Undo·배치 경로 전반을 바꿔 위험 큼 → A 후 부족하면 재검토.
- C. 근사 합성(float32 등): 비트 동일성 깨짐 → 제외.

## 설계 (A)
1. `colorize_work_map` LUT 경로: numpy fancy indexing(≈21ms) → `cv2.LUT`(uint8 입력, 3채널 LUT)로 교체. 순수 룩업이라 결과 비트 동일. 입력이 uint8이 아니면(범위 0..255 정수) `astype(np.uint8)` 후 사용, 그 외 조건은 기존 폴백 유지.
2. `_blend` 증분 합성: 직전 합성(같은 `orig_np` 객체·같은 opacity·같은 크기)과 비교해 `color_img`/`foreground`가 달라진 영역의 bbox만 다시 계산하고 나머지는 직전 결과를 재사용. 화소별 함수이므로 결과 동일. 달라진 화소가 없으면 직전 결과 재사용. 조건이 하나라도 다르면 기존 전체 계산으로 폴백. 이득이 측정으로 확인되지 않으면(예: 변경 영역이 이미지 대부분) 적용하지 않고 보고.
3. `zone_stats` / `_compute_zone_percentages`: 분자(`zone_mask & target_mask`)를 최종 마스크의 bbox로 잘라 계산하고, 분모(존 면적 `count_nonzero(zone_mask)`)는 존 객체별로 캐시(`_zones_for`가 돌려주는 읽기 전용 마스크 기준). 반환값(%) 비트 동일.
(이미지 전환의 `_zones_for` 44ms는 이번에 건드리지 않는다 — 실사용에서 이미지 간 원이 같으면 이미 캐시가 적중하고, 캐시 확대는 20MP 존 마스크 메모리 대비 효과가 불확실.)

## 검증
- 묶음마다 구현 전 기준선·후 재측정(`scratchpad\zone-perf\bench_after2.py` 사본) 전후 표.
- 동등성 테스트(신규): LUT(cv2) == 기존 LUT/루프(모든 dtype·범위 케이스), 증분 `_blend` == 전체 `_blend`(편집 연속 시퀀스·opacity 변경·orig 교체·빈 변경·전면 변경), `zone_stats` 크롭 == 기존(존 경계에 걸친 마스크·빈 마스크·존 면적 0).
- 기존 전체 테스트 + verifier가 zone 탭 골든 패스(단일 38단계·다중 클래스 50단계, 원본 zone 코드와 단계별 비교: `scratchpad\zone-verify\golden2.py`) 확인.

## 빌더에게 맡기는 것
증분 합성 상태의 저장 위치(탭 vs 엔진 모듈), bbox 계산 방식, 캐시 필드 이름, 테스트 구성.

## 열린 위험
- 증분 합성은 직전 합성 결과를 붙잡아 메모리가 늘 수 있다(2048px RGB ≈8MB, 무시 가능).
- 합성 20MP·타원 블랍 기준 계측이라 실제 녹 이미지에서 수치가 다를 수 있다.
