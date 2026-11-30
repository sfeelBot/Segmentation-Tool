"""Continual training (Resume / Fine-tune) 순수 로직 — Qt 의존 없음.

스펙: docs/specs/continual-training-2026-11-28.md §1~§3.
core 규칙에 따라 차단 사유는 ContinualError 로 raise 하고, UI/Worker 가 처리한다.
체크포인트는 반드시 기본 weights_only 로 로드한다(weights_only=False 금지) —
신규 필드는 내장 타입(list/dict/str/int/float)만 쓴다.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import torch
import torch.nn as nn

MODES = ("resume", "finetune")
_MAX_KEYS_IN_MSG = 5
_PREFIX_RE = re.compile(r"^(?P<p>.*?)(best\.pt|epoch_\d+\.pt)$")


class ContinualError(Exception):
    """Resume/Fine-tune 을 진행할 수 없는 사유 (사용자에게 그대로 표시)."""


@dataclass
class CompatReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    infos: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass
class ValSplit:
    """val 이미지 상속 결과. inherited=False 면 호출자가 기존 무작위 분할을 쓴다."""
    inherited: bool
    val_idx: list[int] = field(default_factory=list)
    train_idx: list[int] = field(default_factory=list)
    note: str = ""


# ── 로드 / 호환성 ─────────────────────────────────────────────────────────────

def load_checkpoint(path: Path | str) -> dict[str, Any]:
    """체크포인트를 CPU 로 로드한다. 손상/누락/형식 오류는 ContinualError."""
    try:
        ckpt = torch.load(str(path), map_location="cpu")
    except Exception as exc:
        raise ContinualError(f"체크포인트를 읽을 수 없습니다: {path}\n{type(exc).__name__}: {exc}") from exc
    if not isinstance(ckpt, dict) or "model_state_dict" not in ckpt or "epoch" not in ckpt:
        raise ContinualError(f"올바른 체크포인트 형식이 아닙니다: {path}")
    return ckpt


def check_compat(
    ckpt: dict[str, Any],
    mode: str,
    *,
    num_classes: int,
    model_source: str,
    image_w: int,
    image_h: int,
    sample_mode: str,
    target_epochs: int | None = None,
) -> CompatReport:
    """스펙 §1 표 + §2-1(epoch 범위). strict 로드 실패는 load_into 가 판정한다."""
    if mode not in MODES:
        raise ValueError(f"unknown mode: {mode}")
    rep = CompatReport()
    cfg = ckpt.get("config") or {}

    ck_nc = cfg.get("num_classes")
    if ck_nc is not None and int(ck_nc) != int(num_classes):
        rep.errors.append(
            f"클래스 수 불일치: 체크포인트 {ck_nc} / 현재 {num_classes} "
            "(클래스를 바꿨다면 새로 학습하세요)."
        )

    ck_src = str(cfg.get("model_source") or "")
    if ck_src.startswith("preset:") and model_source.startswith("preset:"):
        if ck_src != model_source:
            rep.errors.append(f"프리셋 모델 불일치: 체크포인트 {ck_src} / 현재 {model_source}")
    elif not ck_src:
        rep.warnings.append("구 체크포인트: 모델 종류를 확인할 수 없어 가중치 로드 결과로만 판정합니다.")
    elif ck_src != model_source:
        rep.warnings.append(f"모델 출처가 다릅니다: 체크포인트 {ck_src} / 현재 {model_source}")

    ck_w, ck_h = cfg.get("image_w"), cfg.get("image_h")
    if ck_w is not None and ck_h is not None and (int(ck_w), int(ck_h)) != (image_w, image_h):
        rep.warnings.append(
            f"이미지 크기 불일치: 체크포인트 {ck_w}x{ck_h} / 현재 {image_w}x{image_h} "
            "(고정 크기 모델은 실패할 수 있음)."
        )
    ck_sm = cfg.get("sample_mode")
    if ck_sm is not None and ck_sm != sample_mode:
        rep.infos.append(f"샘플링 모드 다름: 체크포인트 {ck_sm} / 현재 {sample_mode}")

    if mode == "resume" and target_epochs is not None:
        ck_epoch = int(ckpt["epoch"])
        if target_epochs <= ck_epoch:
            rep.errors.append(f"목표 epoch 는 {ck_epoch} 보다 커야 합니다 (현재 {target_epochs}).")
    return rep


def resume_scheduler_name(ckpt: dict[str, Any], fallback: str) -> str:
    """Resume 은 스케쥴러 종류를 체크포인트 것으로 강제한다 (구 체크포인트면 fallback)."""
    return str((ckpt.get("config") or {}).get("scheduler") or fallback)


def check_scheduler_horizon(
    ckpt: dict[str, Any],
    scheduler_name: str,
    target_epochs: int,
    steps_per_epoch: int,
) -> list[str]:
    """Resume 의 스케쥴러 지평 검사. onecycle 초과는 ContinualError, 나머지는 경고 목록."""
    state = ckpt.get("scheduler_state_dict") or {}
    ck_epoch = int(ckpt["epoch"])
    warns: list[str] = []
    if scheduler_name == "onecycle":
        total = state.get("total_steps")
        if total is not None:
            remaining_budget = int(total) - int(state.get("last_epoch", 0))
            need = (target_epochs - ck_epoch) * max(1, steps_per_epoch)
            if need > remaining_budget:
                raise ContinualError(
                    f"OneCycle 스케쥴러의 남은 스텝({remaining_budget})이 필요한 스텝({need})보다 적습니다. "
                    "목표 epoch 를 줄이거나 Fine-tune 을 사용하세요."
                )
    elif scheduler_name == "cosine":
        t_max = state.get("T_max")
        if t_max is not None and target_epochs > int(t_max):
            warns.append(f"cosine 의 원래 주기(T_max={t_max})를 넘어 LR 이 다시 상승합니다.")
    elif scheduler_name == "poly":
        ti = state.get("total_iters")
        if ti is not None and target_epochs > int(ti):
            warns.append(f"poly 의 원래 지평(total_iters={ti})을 넘습니다 (LR 은 최솟값 유지).")
    elif scheduler_name == "warmup_cosine":
        warns.append("warmup_cosine 은 현재 설정으로 재구성되므로 목표 epoch 에 따라 LR 곡선이 달라질 수 있습니다.")
    return warns


# ── 상태 복원 ─────────────────────────────────────────────────────────────────

def _fmt_keys(keys: list[str]) -> str:
    head = ", ".join(keys[:_MAX_KEYS_IN_MSG])
    return head + (f" ... (+{len(keys) - _MAX_KEYS_IN_MSG})" if len(keys) > _MAX_KEYS_IN_MSG else "")


def load_into(
    model: nn.Module,
    optimizer: torch.optim.Optimizer | None,
    scheduler: Any,
    ckpt: dict[str, Any],
    mode: str,
    scaler: Any = None,
) -> int:
    """상태 복원. 반환값 = start_epoch(이미 끝난 epoch 수; 다음은 start_epoch+1).

    model 은 항상 strict. Resume 만 optimizer/scheduler/scaler 를 복원한다 —
    optimizer.load_state_dict 가 lr/weight_decay 까지 덮어쓴다(스펙 §2-2).
    """
    if mode not in MODES:
        raise ValueError(f"unknown mode: {mode}")
    try:
        # strict=False 로 받아 missing/unexpected 를 직접 보고(결과는 strict 와 동일하게 차단).
        res = model.load_state_dict(ckpt["model_state_dict"], strict=False)
    except RuntimeError as exc:  # shape 불일치
        raise ContinualError(f"모델 가중치 로드 실패(크기 불일치): {exc}") from exc
    if res.missing_keys or res.unexpected_keys:
        raise ContinualError(
            "모델 가중치가 현재 모델과 맞지 않습니다.\n"
            f"  missing({len(res.missing_keys)}): {_fmt_keys(list(res.missing_keys))}\n"
            f"  unexpected({len(res.unexpected_keys)}): {_fmt_keys(list(res.unexpected_keys))}"
        )
    if mode == "finetune":
        return 0

    if optimizer is not None:
        # torch 는 다른 종류의 optimizer 상태도 param 개수만 맞으면 조용히 받아들이므로 직접 비교한다.
        saved_groups = (ckpt["optimizer_state_dict"] or {}).get("param_groups") or [{}]
        saved_name = str((ckpt.get("config") or {}).get("optimizer") or "")
        if (set(saved_groups[0]) != set(optimizer.param_groups[0])
                or (saved_name and saved_name != type(optimizer).__name__)):
            raise ContinualError("옵티마이저 종류가 체크포인트와 다릅니다. Fine-tune 을 사용하세요.")
        try:
            optimizer.load_state_dict(ckpt["optimizer_state_dict"])
        except (ValueError, KeyError) as exc:
            raise ContinualError(
                f"옵티마이저 상태를 복원할 수 없습니다 ({exc}). Fine-tune 을 사용하세요."
            ) from exc
    sched_state = ckpt.get("scheduler_state_dict")
    if scheduler is not None:
        if sched_state is None:
            raise ContinualError("체크포인트에 스케쥴러 상태가 없습니다. Fine-tune 을 사용하세요.")
        try:
            scheduler.load_state_dict(sched_state)
        except Exception as exc:
            raise ContinualError(f"스케쥴러 상태를 복원할 수 없습니다 ({exc}). Fine-tune 을 사용하세요.") from exc
    elif sched_state is not None:
        raise ContinualError("체크포인트는 스케쥴러를 쓰지만 현재 설정엔 없습니다 (스케쥴러 종류를 맞추세요).")
    if scaler is not None and ckpt.get("scaler_state_dict"):
        scaler.load_state_dict(ckpt["scaler_state_dict"])  # 비활성 scaler 는 무시됨
    return int(ckpt["epoch"])


# ── 이력 / 분할 ───────────────────────────────────────────────────────────────

def source_prefix(path: Path | str) -> str:
    """'{prefix}_best.pt' / '{prefix}_epoch_0003.pt' -> '{prefix}_' (없으면 '')."""
    m = _PREFIX_RE.match(Path(path).name)
    return m.group("p") if m else ""


def seed_history(ckpt: dict[str, Any], ckpt_path: Path | str) -> tuple[list[dict], float]:
    """(history, best_iou). 체크포인트 history -> 원본 training_metrics.json -> 빈 리스트."""
    ck_epoch = int(ckpt["epoch"])
    rows: list[dict] | None = ckpt.get("history")
    if rows is None:
        js = Path(ckpt_path).with_name(f"{source_prefix(ckpt_path)}training_metrics.json")
        try:
            rows = json.loads(js.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rows = []
    history = [dict(r) for r in rows if isinstance(r, dict) and int(r.get("epoch", 0)) <= ck_epoch]
    if history:
        best = max(float(r.get("mean_iou", 0.0)) for r in history)
    else:
        mi = (ckpt.get("metrics") or {}).get("mean_iou")
        best = float(mi) if mi is not None else float("-inf")
    return history, best


def pick_val_images(image_names: list[str], ckpt: dict[str, Any]) -> ValSplit:
    """저장된 val_images(파일명) ∩ 현재 이미지 = val, 나머지 전부 train.

    구 체크포인트/교집합 0장/train 0장이면 inherited=False + 경고 note (기존 무작위 분할 사용).
    """
    saved = ckpt.get("val_images")
    if not saved:
        return ValSplit(False, note="검증 이미지 정보가 없는 체크포인트입니다 — 검증 누수 가능성, 새로 무작위 분할합니다.")
    keep = set(saved)
    val_idx = [i for i, n in enumerate(image_names) if n in keep]
    train_idx = [i for i, n in enumerate(image_names) if n not in keep]
    if not val_idx:
        return ValSplit(False, note="이전 검증 이미지가 모두 사라져 새로 무작위 분할합니다.")
    if not train_idx:
        return ValSplit(False, note="학습 이미지가 없어 새로 무작위 분할합니다.")
    return ValSplit(True, val_idx, train_idx,
                    note=f"이전 검증 이미지 {len(val_idx)}장 유지, 나머지 {len(train_idx)}장은 학습용 "
                         "(val_split 비율은 무시됨).")


# ── 저장용 ────────────────────────────────────────────────────────────────────

def checkpoint_extras(
    *,
    history: list[dict],
    best_iou: float,
    val_images: list[str],
    mode: str | None = None,
    parent: str = "",
    parent_epoch: int = 0,
    scaler: Any = None,
) -> dict[str, Any]:
    """체크포인트에 추가할 신규 optional 키 (내장 타입으로 캐스팅 — weights_only 호환).

    Step B 가 checkpoint dict 에 update 하고, config["optimizer"]=cfg.optimizer 는 별도로 넣는다.
    """
    extras: dict[str, Any] = {
        "history": [{k: (int(v) if k == "epoch" else float(v)) for k, v in r.items()} for r in history],
        "best_iou": float(best_iou),
        "val_images": [str(n) for n in val_images],
    }
    if scaler is not None and scaler.is_enabled():
        extras["scaler_state_dict"] = scaler.state_dict()
    if mode:
        extras["continual"] = {"mode": mode, "parent": str(parent), "parent_epoch": int(parent_epoch)}
    return extras
