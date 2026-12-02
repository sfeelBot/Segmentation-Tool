# Spike Log (append-only)

## 2026-11-28 — 학습 속도 병목 실측 스파이크 (상태: 완료)

환경: RTX 5060 (CUDA), torch 2.11+cu128 (py3.14), Windows spawn. 데이터: projects/nok 실데이터
(5472x3648 BMP 5장, 이미지당 ~60MB) 사본. 기본 설정(random_crop 512, batch 4, AMP, patches 50 -> 50 step/epoch).
모델: preset simple_unet / deeplab_mobilenet / lraspp_mobilenet. 코드 수정 없음(스크립트는 scratchpad).

epoch 2+ 정상상태 (num_workers=0, 초 단위):
- simple_unet: data 0.36 / train 4.45 / val 0.05 / total 4.85  (data 7%)
- deeplab_mobilenet: data 0.38 / train 2.0 / val 0.05 / total 2.45 (data 16%)
- lraspp_mobilenet: data 0.38 / train 1.6 / val 0.05 / total 2.0 (data 19%)
- epoch 1은 BMP 콜드 디코딩으로 +4~7s (train 5~7s, val 최대 2.3s).

핵심: 정상상태에서 data 비중이 작아 병목은 GPU 연산(train_time). A~D,F,G 단독 개선 폭은 모두 작거나 역효과.
- A num_workers 2/4: 오히려 느림 (data 0.36->0.9~1.5s/epoch). 워커별 캐시 예산 512MB/N < 이미지 4장(80MB 근사 x4=320MB)이라 thrash.
- B: CPU to_tensor+normalize 0.40ms/sample, H2D f32 0.88 vs u8+GPU정규화 0.40ms/batch -> epoch당 ~0.03s.
- C: loss.item() 제거 38.3 vs 39.3ms/step (GPU-bound라 무의미).
- D: set_to_none -3~11% (소형 모델에서 효과), cudnn.benchmark ~0~5%, channels_last는 이 환경에서 4x 느려짐(모델/드라이버 의존, 적용 비권장).
- F: 정상상태 val 0.05s/epoch(검증 1장) = 1~2%. 단 val 이미지가 캐시(64MB) 초과 수만큼이면 이미지당 ~2s/epoch 재디코딩(epoch1 콜드값 기준 추정).
- G: brush 레이어 1/5/20개 cold render 53/232/856ms -> in-place numpy 7/35/126ms(결과 동일). 이미지당 1회(캐시 miss)만.
결정은 리더/사용자 몫. 상세 표는 리더에게 전달한 최종 보고 참고.
