# 학습 속도 개선 설계 — 2026-11-30

상태: **승인 대기** (사용자 확인 전 구현 금지) — 2026-11-30 GPU 목표 3시간으로 상향, GPU 더블체크 반영

## 의도 (왜)
사용자는 20MP(5472×3648) 컬러 이미지 약 100장, Attention U-Net 프리셋으로 학습한다.
100 epoch 를 **GPU 3시간(처음 12시간에서 상향) / CPU 24시간 이내**로 끝내고 싶다. "느리다"는 체감을 짐작이 아니라
**같은 학습을 전/후로 실측한 수치**로 증명해야 한다.

## 목표 / 비목표 / 안티골
- 목표: GPU 100 epoch ≤ **3h**(사용자 상향), CPU ≤ 24h (앱 기본 설정: 512×512 패치, batch 4, 이미지당 패치 50, num_workers 0).
- 비목표: UI 변경, 새 의존성(PyPI 추가) 도입, 모델 구조 변경.
- 안티골: **학습 결과에 영향을 주는 방법 금지**(해상도·패치 수·패치 크기 축소, 저정밀 연산 신규 도입 등).
  숫자는 좋아져도 결과가 달라지면 실패. 목표 미달 시 몰래 타협하지 않고 먼저 보고한다.

## 기준선 (실측, HEAD 8047749 코드, 합성 100×20MP BMP — nok 5장 하드링크 복제)
| | 배치당 | epoch(1000 batch) | 100 epoch(환산) |
|---|---|---|---|
| GPU RTX 5060 | 데이터 0.25s + 학습 0.105s | ≈6.0분 (데이터 70%) | ≈10h |
| CPU 12스레드 | 학습 3.7s + 데이터 0.27s | ≈66분 (학습 93%) | ≈110h |
원인(GPU): 디코딩 캐시가 이미지 5~6장분(워커당 512MB/N)이라 100장 환경에서 패치마다 20MP BMP 재디코딩 + 마스크 재렌더링.
원인(CPU): 연산 자체(데이터는 7%). 한계/주의: 환산치이며, 실제 100장 서로 다른 파일은 디스크 I/O가 더 클 수 있다.

## GPU 더블체크 (2026-11-30 실측, 합성 텐서로 데이터 제외한 학습 스텝 하한)
GPU 는 **연산 한계(compute-bound)**: batch 1/4/8 = 32/111/211ms(샘플당 거의 일정), 해상도 256 은 7.5ms/샘플. 데이터를 완전히 숨겨도 하한이 있다.
| 변형 (batch 4, 512², Attention U-Net) | ms/batch | 학습 스텝만 100 epoch |
|---|---|---|
| fp16 NCHW (현재 앱) | 104.5 | 2.90h |
| + cudnn.benchmark | 104.2 | 2.90h (효과 없음) |
| + fused Adam / `.item()` 동기화 제거 | ≈ 동일 | 효과 없음(연산 한계라 런치/동기 오버헤드 무관) |
| fp16 NHWC(channels_last) | 490 | 13.6h — **역효과**: fp16 BatchNorm NHWC 가 NCHW 대비 13배 느림(4.5→57ms). 합성곱은 NHWC 가 20~25% 빠름 |
| bf16 NCHW | 108 | 3.01h |
| bf16 NHWC | 77 | 2.15h — 단 **수치 정밀도 변경**(결과동일 규칙 위반 소지) |
| torch.compile | — | 불가: Triton·C 컴파일러 없음(새 의존성 금지) |
결론: 결과동일 + 현재 정밀도로는 학습 스텝 하한이 이미 2.90h → 데이터 병목을 완전히 제거해도 val·전송 포함 ≈2.95~3.0h, **3h 는 여유 0**.
결과동일로 남은 레버: ① 합성곱만 NHWC + BN 은 NCHW 하이브리드(합성곱 20~25% 이득 − 레이아웃 변환 비용, 순이득 미확정 ≤~12% 예상),
② 데이터 완전 은닉(워커/스레드 prefetch, GPU 쪽 정규화), ③ 시작 시 짧은 자동 선택(NCHW vs NHWC 실측해 빠른 쪽). 수치가 바뀌는 bf16 은 사용자 결정 필요.

**사용자 결정(2026-11-30): 결과동일만 유지, bf16 불허, 최선 노력.** 3h 미달 시 실측치와 함께 보고하고, 결과영향 방법은 적용하지 않는다.

## 조사 근거
- FFCV(CVPR 2023): 디코딩·크롭이 병목, 사전 변환 포맷 + 캐시 + 비동기 전송이 핵심. DailyMAE: 필요한 영역만 디코딩.
- 대형 이미지 랜덤 크롭 커뮤니티 권고: 매 `__getitem__` 재오픈 금지, np.memmap/타일 정렬 읽기로 필요한 영역만 읽기.
- PyTorch Tuning Guide: `channels_last`(+AMP), `cudnn.benchmark=True`, DataLoader 워커/pin_memory.
- CPU: oneDNN 기본 사용, `channels_last` 권장(Intel/PyTorch blog). IPEX는 Windows 지원 불확실 → 제외.
  `torch.compile` Windows CPU는 PyTorch 2.5+ 지원하나 C++ 컴파일러 필요 → 환경 확인 후 측정해 채택 여부 결정.

## 접근 방식 (사용자가 C 추천안을 받아들임)
- A. 데이터 파이프라인만: 이미지·마스크를 한 번 디코딩해 raw `.npy` memmap 캐시, 이후 패치 영역만 읽기.
- B. 연산만: channels_last / cudnn.benchmark / CPU 스레드·oneDNN / torch.compile 후보 측정.
- **C. A→B 순서, 단계마다 재측정 (채택).** 이유: GPU 병목의 70%가 데이터라 A가 가장 크고, B는 CPU에서 유일한 레버지만
  단독으로 4.6배는 어려울 것으로 예상(가설 — 측정으로 확인).

## 설계 (사용자가 정한 것 + 제 판단 구분)
사용자 확정: 결과 동일 방법만, 모델 Attention U-Net, 캐시 디스크 저장 허용(작업 종료 후 삭제).
1. **Raw 캐시**(제 판단): `<프로젝트>/cache/<stem>.img.npy`(H×W×3 uint8) + `.mask.npy`(H×W uint8), `np.load(mmap_mode="r")`.
   키 = 이미지·어노테이션 mtime/size(기존 mtime 무효화 규칙 유지). 첫 사용 시 lazy 생성(워커 중복 생성은 임시파일+atomic rename).
   크롭은 memmap 슬라이스 → 같은 좌표·같은 RNG 소비 순서라 **패치 픽셀이 기존과 바이트 동일**.
   100장 ≈ 8GB. `clear_cache()` 헬퍼 제공(UI 버튼은 만들지 않음 — 필요하면 별도 요청).
2. **검증 세트 캐시**(제 판단): resize 결과(512×512)를 첫 epoch 에 메모리에 보관, 이후 재사용(고정 입력이라 결과 동일).
3. **연산 후보**(측정 후 채택): GPU 는 위 더블체크 표 기준 — `cudnn.benchmark`·fused Adam 은 효과 없어 제외, `channels_last` 는 BN 이 병목이라 단독 사용 금지(하이브리드/자동선택만 후보); CPU `channels_last`, 스레드 수, (가능 시) `torch.compile`.
   채택 기준: 고정 시드 배치에서 loss 가 기존과 허용오차 내 일치 + 측정상 유의미한 개선.
4. num_workers: 캐시 이후 재측정해 0 vs 2 비교(Windows 재spawn 비용). 기본값 변경은 측정 결과로만.
5. 가드레일: 캐시 생성 실패/디스크 부족 → 기존 경로로 폴백(학습은 계속), 로그 경고.

## 검증 (완료 기준, 예/아니오)
1. 같은 하네스(`bench.py`, 합성 100×20MP, 앱 `TrainerWorker`)로 전/후를 GPU·CPU 각각 측정해 표로 보고.
2. 패치 동일성 테스트: 같은 시드에서 신/구 `__getitem__` 출력 텐서 `torch.equal`.
3. 전체 테스트 스위트 통과 + 앱 구동 학습(소규모 epoch) 확인(verifier).
4. GPU 1 epoch 를 실제 ppi=50 으로 끝까지 돌려 환산치를 실측과 대조.
5. 목표 시간 달성 여부를 숨김없이 보고(미달이면 어떤 결과영향 방법이 남았는지 제시만, 적용 안 함).

## 범위/작업 환경 (제 판단)
- 영향 파일: `app/core/dataset.py`, `app/core/trainer.py`, 신규 캐시 모듈 1개, 테스트.
- 작업 폴더에 **커밋 안 된 변경**이 `trainer.py`/`dataset.py`에 있다(continual Step B 일부, `set_to_none`, `_render_mask` 개선).
  속도 작업은 HEAD 에서 만든 별도 워크트리에서 진행해 이들을 건드리지 않고, 병합은 continual 재설계 후 정리한다.
- 버전: 호환 성능 개선 → PATCH (release.ini/CHANGELOG 는 구현 마지막 Task).

## 결과 (구현 중 실측)

### Task 3: 데이터 로딩 은닉 (GPU, 512², batch 4, ppi 10 = 200 batch/epoch, `scripts/bench_training.py`)

| tag | workers | epoch | data(s) | train(s) | val(s) | total(s) |
|---|---|---|---|---|---|---|
| after_cache | 0 | 1 (캐시 생성 포함) | 5.62 | 21.97 | 3.21 | 30.80 |
| after_cache | 0 | 2 | 3.78 | 21.12 | 0.19 | 25.10 |
| after_cache | 0 | 3 | 3.33 | 20.98 | 0.19 | 24.51 |
| after_cache_w2 | 2 | 1 | 3.00 | 21.63 | 1.98 | 26.62 |
| after_cache_w2 | 2 | 2 | 0.07 | 21.03 | 0.22 | 21.33 |
| after_cache_w2 | 2 | 3 | 0.08 | 21.03 | 0.21 | 21.33 |
| after_prefetch | 0 | 1 | 0.23 | 21.86 | 2.02 | 24.11 |
| after_prefetch | 0 | 2 | 0.04 | 21.02 | 0.19 | 21.26 |
| after_prefetch | 0 | 3 | 0.04 | 21.02 | 0.19 | 21.26 |

- 결정 규칙: epoch 2·3 평균 data/total = (3.78+3.33)/(25.10+24.51) = **14.3% ≥ 5%** → `trainer._prefetch`(깊이 2 백그라운드 스레드) 도입.
- 재측정: epoch 2·3 평균 total 24.81s → 21.26s (**-14.3%**, 기준 3% 초과 → 유지). data 3.56s → 0.04s.
- workers=2 는 total 21.33s(-14.0%)로 프리페치(workers=0)와 거의 같다. 이 계획에서는 `num_workers` 기본값을 바꾸지 않는다(프리페치만으로 같은 이득).

### Task 4: GPU 하이브리드 레이아웃 스파이크 (실제 attention_unet, fp16 AMP+GradScaler+Adam, batch 4, 512², 60스텝, 워밍업 12, 2회 반복)

| 변형 | ms/batch (1회, 2회) | vs NCHW | 첫 스텝 loss (rtol=1e-3 일치) |
|---|---|---|---|
| a. NCHW (현재) | 102.9, 103.0 | 기준 | 0.728664 |
| c. 하이브리드: Conv+ConvT 가중치 NHWC, conv 입력 pre-hook NHWC, BN 입력 pre-hook NCHW | 112.5, 112.8 | +9.4% (느림) | 동일 |
| d. BN pre-hook 만(conv 입력 변환 없음) | 119.4, 119.6 | +16% (느림) | 동일 |
| e. Conv2d 만 NHWC | 115.4, 115.6 | +12% (느림) | 동일 |
| f. ConvTranspose2d 만 NHWC | 106.3, 106.6 | +3.4% (느림) | 동일 |
| b. 모델 전체 channels_last | 494.1, 494.6 | 4.8배 (느림) | 동일 |

**하이브리드 레이아웃 미채택(측정: a=103.0 ms, c=112.7 ms).** 합성곱 NHWC 이득보다 BN 전후 레이아웃 변환 비용이 더 커서 모든 변형이 NCHW 보다 느리다. 코드 변경 없음(`perf_layout.py` 미작성). loss 는 모든 변형에서 일치했으나 속도 기준(≥8% 개선) 미달.

GPU 학습 스텝 하한은 NCHW fp16 기준 약 103 ms/batch. 앱 기본 epoch = 이미지 80장(학습) × 패치 50 ÷ batch 4 = 1000 batch 가정 시 103 ms × 1000 × 100 epoch ≈ 2.86h(학습 스텝만) → 검증·전송 포함 약 2.9h, 3h 목표는 여유가 거의 없다. 하이브리드 미채택이므로 이 하한은 유지된다. `cudnn.benchmark`·fused Adam 은 위 'GPU 더블체크' 표에서 이미 측정되어 효과 없음(재스파이크 불필요).

스파이크 스크립트(gpu_hybrid.py)는 저장소에 보존하지 않았다(스크래치 전용); 재현은 위 변형 정의로 가능.

### Task 5: CPU 연산 후보 (실제 attention_unet, fp32, batch 4, 512², 워밍업 2 + 6스텝, 후보별 프로세스, 2회 반복)

머신: Ryzen 5 7500F, 물리 6코어 / 논리 12스레드. `torch.get_num_threads()` 기본값 = 6(물리 코어 수). 첫 스텝 loss 는 모든 후보가 기준(0.728616)과 rtol 1e-3 이내 일치(channels_last 는 상대오차 ~2e-6).

| 후보 | 스레드 | s/step (rep1 / rep2) | 기준 대비 |
|---|---|---|---|
| (a) 기본 | 6 | 4.47 / 4.45 | - |
| set_num_threads 6 | 6 | 4.46 / 4.46 | 0% |
| set_num_threads 8 | 8 | 3.83 / 3.85 | -14% |
| set_num_threads 10 | 10 | 3.48 / 3.48 | -22% |
| set_num_threads 12 | 12 | 3.62 / 3.64 | -19% |
| (c) channels_last | 6 | 3.55 / 3.52 | -21% |
| channels_last + 6 | 6 | 3.53 / 3.49 | -21% |
| channels_last + 8 | 8 | 2.82 / 2.82 | -37% |
| channels_last + 10 | 10 | 2.54 / 2.54 | -43% |
| **(d) channels_last + 12** | 12 | **2.50 / 2.41 (2.40)** | **-46%** |
| interop_threads 1 | 6 | 4.46 / 4.46 | 0% |
| mkldnn 끄기 | 6 | 8.20 / 8.18 | +83% (역효과) |
| flush_denormal | 6 | 4.48 / 4.47 | 0% |

**채택: (d) 논리 코어 전부 + channels_last** (`trainer._tune_cpu`, CPU 일 때만). 종단 재측정(`bench_training.py --device cpu --patches 2 --epochs 2`, 40 batch/epoch): 학습 시간 147~150s → 97.7~97.9s (3.7 → 2.44 s/batch, -34%; 스파이크의 -46%보다 작은 이유는 실제 루프의 메트릭·로깅·이미지 크기 등 부가 비용). 

**24h 목표 영향(정직한 결론): 여전히 미달.** 앱 기본 epoch = 80장 × 50패치 ÷ 4 = 1000 batch 가정 시 2.44 s × 1000 × 100 epoch ≈ 68h(검증 포함 약 70h 내외) — 개선 전 약 103~110h. 24h 목표에는 아직 약 2.9배 부족하다. 남은 수단은 결과에 영향을 주는 방법(저정밀 bf16, 패치·해상도·모델 축소)뿐이며 사용자 결정 없이 적용하지 않는다.

참고: OMP/KMP 환경변수는 torch import 이전에만 유효해 앱 내부(trainer)에서 적용 불가라 후보에서 제외했다.
