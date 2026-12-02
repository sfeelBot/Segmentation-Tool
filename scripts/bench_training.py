"""학습 벤치 하네스: 실제 TrainerWorker.run() 을 동기 실행하고 트레이너 로그의
`epoch N ... | data=…s train=…s val=…s metric=…s total=…s` 줄을 파싱해 JSON 으로 출력한다.

사용 예:
    python scripts/bench_training.py --project D:/bench_seg/proj --device cuda \
        --patches 10 --epochs 3 --tag after_cache --out after_cache_gpu.json
기준선 코드(`git archive HEAD app` 스냅샷)는 --src 로 지정한다.
GPU 벤치는 반드시 한 번에 하나만 실행할 것(동시 실행 시 수치가 왜곡된다).
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
import time
from pathlib import Path

_ROW = re.compile(
    r"epoch (\d+) train=([\d.]+) val=([\d.]+) LR=\S+ \| "
    r"data=([\d.]+)s train=([\d.]+)s val=([\d.]+)s metric=([\d.]+)s total=([\d.]+)s"
)
_KEYS = ["epoch", "train_loss", "val_loss", "data", "train", "val", "metric", "total"]


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--project", required=True, help="벤치용 프로젝트 폴더")
    p.add_argument("--device", default="cuda", choices=["cuda", "cpu", "mps", "auto"])
    p.add_argument("--patches", type=int, default=10, help="이미지당 패치 수")
    p.add_argument("--epochs", type=int, default=3)
    p.add_argument("--workers", type=int, default=0)
    p.add_argument("--tag", default="run")
    p.add_argument("--out", default=None, help="JSON 출력 파일(생략 시 stdout 만)")
    p.add_argument("--src", default=str(Path(__file__).resolve().parents[1]),
                   help="측정할 코드 루트(기본: 이 저장소)")
    return p.parse_args()


def main() -> None:
    a = _parse_args()
    # 앱 로거가 cwd 기준 data/logs 에 쓰므로 --src 로 이동한다
    sys.path.insert(0, a.src)
    os.chdir(a.src)

    from PyQt6.QtCore import QCoreApplication
    qapp = QCoreApplication([])  # noqa: F841 (Qt 객체 수명 유지)
    from app.core import project as P
    P.set_current(P.open_existing(a.project))
    from app.core.model_loader import load_from_code
    from app.core.trainer import TrainerWorker, TrainingConfig
    from app.model_presets import load_preset_code

    model = load_from_code(load_preset_code("attention_unet"), num_classes=2).model
    cfg = TrainingConfig(epochs=a.epochs, device=a.device, patches_per_image=a.patches,
                         num_workers=a.workers, checkpoint_every=10_000, mixed_precision=True)

    lines: list[str] = []

    class _Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            lines.append(record.getMessage())

    logging.getLogger().addHandler(_Capture())
    logging.getLogger().setLevel(logging.INFO)

    prefix = f"bench_{a.tag}"
    w = TrainerWorker(model, cfg, 2, ckpt_prefix=prefix, model_source="preset:attention_unet")
    errs: list[str] = []
    w.training_error.connect(errs.append)
    t0 = time.perf_counter()
    try:
        w.run()
    finally:
        # 벤치 산출물만 삭제 (프로젝트 사용자 데이터는 건드리지 않음)
        for f in P.checkpoints_dir().glob(f"{prefix}_*"):
            f.unlink(missing_ok=True)
    wall = time.perf_counter() - t0

    rows = [dict(zip(_KEYS, map(float, m.groups())))
            for m in (_ROW.match(l) for l in lines) if m]
    out = dict(tag=a.tag, device=a.device, ppi=a.patches, workers=a.workers, wall_total=wall,
               setup=wall - sum(r["total"] for r in rows),
               batches=[l for l in lines if "배치 수/epoch" in l], rows=rows, errors=errs)
    text = json.dumps(out, ensure_ascii=False, indent=1)
    print(text)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
