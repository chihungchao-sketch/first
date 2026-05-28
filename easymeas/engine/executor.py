"""Simple synchronous executor.

驅動 Instrument 跑一次 sweep,做 capability 預檢,回傳 MeasurementResult。
GUI / CLI 都用同一個入口,確保兩邊行為一致 (對應 SCOPE §6.1 驗收條件)。
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional, Sequence

from ..drivers.base import Instrument, SpotSetup, SweepPointCallback, SweepSetup
from .result import MeasurementResult


def run_sweep(
    instrument: Instrument,
    sweep: SweepSetup,
    constants: Sequence[SpotSetup] = (),
    recipe_id: str = "ad_hoc",
    on_point: Optional[SweepPointCallback] = None,
) -> MeasurementResult:
    """同步執行單一 sweep,回傳 MeasurementResult。

    在送指令前做 capability 預檢,讓 recipe-儀器不相容時提早報錯,
    這是「跨儀器一致 UI」(差異化 #1) 的關鍵保護。

    on_point: 若提供,sweep 過程中每量到一個點即 callback,
              讓 UI 可即時繪圖 (見 GUI worker)。
    """
    caps = instrument.capabilities()
    required = 1 + len(constants)
    if caps.smu_channels < required:
        raise RuntimeError(
            f"儀器 {caps.model} 只有 {caps.smu_channels} 個 SMU,"
            f"此 recipe 需要 {required} 個。"
        )
    if sweep.step_mode == "log" and not caps.supports_log_sweep:
        raise RuntimeError(f"儀器 {caps.model} 不支援 log sweep。")

    raw = instrument.run_sweep(sweep, constants=constants, on_point=on_point)
    return MeasurementResult(
        recipe_id=recipe_id,
        instrument_idn=instrument.identify(),
        timestamp=datetime.now(),
        raw_data=raw.data,
        metadata={"driver_notes": raw.notes},
    )
