"""Parameter extraction methods.

實作 IDVG 量測常用的萃取演算法。
所有方法經過 Mock MOSFET 驗證 (Vth=1.0V, β=1e-3, λ=0.01)。

未來新加方法只需 @register_extractor("method_name") 裝飾即可。
"""
from __future__ import annotations

from typing import Any, Callable, Optional

import numpy as np
import pandas as pd


# === Extractor registry ===

_EXTRACTORS: dict[str, Callable[..., Any]] = {}


def register_extractor(name: str) -> Callable:
    def deco(fn: Callable) -> Callable:
        _EXTRACTORS[name] = fn
        return fn
    return deco


def list_extractors() -> list[str]:
    return sorted(_EXTRACTORS)


# === Core algorithms ===


def vth_max_gm(
    df: pd.DataFrame,
    vgs_col: str,
    id_col: str,
) -> tuple[Optional[float], Optional[float]]:
    """Vth via max-gm method:
    1. 計算 gm = dId/dVgs
    2. 找 gm 最大點
    3. 在該點做切線,外推到 Id=0:  Vth = Vgs_mg - Id_mg / gm_max
    """
    if vgs_col not in df.columns or id_col not in df.columns:
        return None, None
    vgs = df[vgs_col].to_numpy(dtype=float)
    id_ = df[id_col].to_numpy(dtype=float)
    if len(vgs) < 3:
        return None, None
    # numpy gradient — central difference,邊界用 first-order
    gm = np.gradient(id_, vgs)
    idx = int(np.argmax(gm))
    gm_max = float(gm[idx])
    if gm_max <= 0:
        return None, None
    vth = float(vgs[idx] - id_[idx] / gm_max)
    return vth, gm_max


def subthreshold_slope_mv_per_dec(
    df: pd.DataFrame,
    vgs_col: str,
    id_col: str,
    id_lo: float = 1e-10,
    id_hi: float = 1e-5,
) -> Optional[float]:
    """SS = 1 / (d log10(Id) / dVgs),取 sub-threshold region 線性 fit。
    回傳 mV/dec。典型 Si MOSFET ≥ 60 mV/dec。
    """
    if vgs_col not in df.columns or id_col not in df.columns:
        return None
    vgs = df[vgs_col].to_numpy(dtype=float)
    id_ = np.abs(df[id_col].to_numpy(dtype=float))
    mask = (id_ > id_lo) & (id_ < id_hi)
    if mask.sum() < 3:
        return None
    log_id = np.log10(id_[mask])
    sub_vgs = vgs[mask]
    slope, _ = np.polyfit(sub_vgs, log_id, 1)
    if slope <= 0:
        return None
    return float(1000.0 / slope)  # V/dec → mV/dec


def ion_ioff_ratio(
    df: pd.DataFrame,
    id_col: str,
) -> Optional[float]:
    """Ion/Ioff = max(|Id|) / min(non-zero |Id|)"""
    if id_col not in df.columns:
        return None
    id_abs = np.abs(df[id_col].to_numpy(dtype=float))
    if len(id_abs) == 0:
        return None
    ion = float(np.max(id_abs))
    # 取非極小 (避免量到 0 或 floating)
    positives = id_abs[id_abs > 0]
    if len(positives) == 0:
        return None
    ioff = float(np.min(positives))
    if ioff == 0:
        return None
    return ion / ioff


# === Extractor wrappers (registry-callable) ===


@register_extractor("vth_max_gm")
def _ext_vth_max_gm(df: pd.DataFrame, inputs: dict) -> Optional[float]:
    vth, _ = vth_max_gm(df, inputs["vgs"], inputs["id"])
    return vth


@register_extractor("gm_max")
def _ext_gm_max(df: pd.DataFrame, inputs: dict) -> Optional[float]:
    _, gm = vth_max_gm(df, inputs["vgs"], inputs["id"])
    return gm


@register_extractor("subthreshold_slope")
def _ext_ss(df: pd.DataFrame, inputs: dict) -> Optional[float]:
    return subthreshold_slope_mv_per_dec(df, inputs["vgs"], inputs["id"])


@register_extractor("ion_ioff")
def _ext_ion_ioff(df: pd.DataFrame, inputs: dict) -> Optional[float]:
    return ion_ioff_ratio(df, inputs["id"])


@register_extractor("idsat_at_last_point")
def _ext_idsat_last(df: pd.DataFrame, inputs: dict) -> Optional[float]:
    if inputs["id"] not in df.columns or len(df) == 0:
        return None
    return float(df[inputs["id"]].iloc[-1])


# === Runner ===


def run_extractions(
    specs: list,
    df: pd.DataFrame,
) -> dict[str, Any]:
    """跑 recipe 的 extraction list,回傳 {label: value} dict。

    specs: list[ExtractionSpec] (engine.recipe.ExtractionSpec)
    """
    results: dict[str, Any] = {}
    for spec in specs:
        method_name = spec.method
        method = _EXTRACTORS.get(method_name)
        label = f"{spec.name} [{spec.output_unit}]" if spec.output_unit else spec.name
        if method is None:
            results[label] = f"ERROR: unknown method '{method_name}'"
            continue
        try:
            value = method(df, inputs=spec.inputs)
            results[label] = value
        except Exception as e:
            results[label] = f"ERROR: {e}"
    return results


# === UI helper: 不需要 recipe 也能跑的「IDVG 標配萃取」 ===


def default_idvg_extractions(
    df: pd.DataFrame,
    vgs_col: str,
    id_col: str,
) -> dict[str, Any]:
    """跑 IDVG sweep 後不依賴 recipe 的標配萃取。GUI 手動模式用。"""
    vth, gm_max_val = vth_max_gm(df, vgs_col, id_col)
    ss = subthreshold_slope_mv_per_dec(df, vgs_col, id_col)
    ion_ioff = ion_ioff_ratio(df, id_col)
    idsat = float(df[id_col].iloc[-1]) if (id_col in df.columns and len(df) > 0) else None
    return {
        "Vth (max-gm) [V]": vth,
        "gm_max [S]": gm_max_val,
        "SS [mV/dec]": ss,
        "Ion/Ioff": ion_ioff,
        "Id @ last Vgs [A]": idsat,
    }
