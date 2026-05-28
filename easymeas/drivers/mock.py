"""Mock driver — 不用真機就能跑通整套流程。

用簡化 MOSFET 模型 (Id = β·(Vgs-Vth)²·(1+λ·Vds)) 產生假資料,
讓單元測試、GUI 開發、CLI demo 不必依賴真儀器。
"""
from __future__ import annotations

import time
from typing import Optional, Sequence

import numpy as np
import pandas as pd

from .base import (
    Instrument,
    InstrumentCapabilities,
    RawSweepData,
    SpotSetup,
    SweepPointCallback,
    SweepSetup,
    register_driver,
)


@register_driver("MOCK")
class MockInstrument(Instrument):
    """假儀器,模擬一個簡化 MOSFET 元件。"""

    # MOSFET 參數 (可微調讓萃取結果合理)
    VTH = 1.0       # 1 V
    BETA = 1.0e-3   # 1 mA/V²
    LAMBDA = 0.01

    def __init__(self) -> None:
        self._connected = False
        self._rng = np.random.default_rng(seed=42)
        # GUI 啟動時可設為 0.05 模擬即時 sweep 體驗;CLI/test 預設 0
        self.simulated_delay_per_point: float = 0.0

    def connect(self, resource: str) -> None:
        self._connected = True

    def disconnect(self) -> None:
        self._connected = False

    def identify(self) -> str:
        return "MOCK,EasyMeas Mock Instrument,0,0.1"

    def reset(self) -> None:
        # mock 不需要做任何事
        pass

    def capabilities(self) -> InstrumentCapabilities:
        return InstrumentCapabilities(
            model="MOCK",
            smu_channels=4,
            supports_log_sweep=True,
            max_voltage=200.0,
            max_current=1.0,
        )

    @staticmethod
    def _is_drain(channel_id: str) -> bool:
        cid = channel_id.lower()
        return "drain" in cid or cid in ("smu2", "d", "smu_drain")

    def run_sweep(
        self,
        sweep: SweepSetup,
        constants: Sequence[SpotSetup] = (),
        measure_channels: Sequence[str] = (),
        on_point: Optional[SweepPointCallback] = None,
    ) -> RawSweepData:
        if not self._connected:
            raise RuntimeError("MockInstrument 未連線,請先呼叫 connect()。")

        # 產生 sweep 軸
        if sweep.step_mode == "linear":
            xs = np.linspace(sweep.start, sweep.stop, sweep.points)
        else:
            lo = max(sweep.start, 1e-12)
            xs = np.logspace(np.log10(lo), np.log10(sweep.stop), sweep.points)

        # 找出 Vds (drain 的固定 bias)
        vds_value = 0.1
        for c in constants:
            if self._is_drain(c.channel.channel_id):
                vds_value = c.value
                break

        # 逐點生成 (才能即時 callback)
        rows: list[dict[str, float]] = []
        for i in range(sweep.points):
            x = float(xs[i])

            # gate leakage (~0)
            gate_i = float(self._rng.normal(0.0, 1e-12))

            # drain current — 簡化 square-law MOSFET
            if x > self.VTH:
                id_drain = self.BETA * (x - self.VTH) ** 2 * (1.0 + self.LAMBDA * vds_value)
            else:
                id_drain = 0.0
            id_drain += float(self._rng.normal(0.0, 1e-7))

            row: dict[str, float] = {
                f"{sweep.channel.channel_id}.V": x,
                f"{sweep.channel.channel_id}.I": gate_i,
            }
            for c in constants:
                row[f"{c.channel.channel_id}.V"] = float(c.value)
                row[f"{c.channel.channel_id}.I"] = id_drain if self._is_drain(c.channel.channel_id) else 0.0
            rows.append(row)

            if on_point is not None:
                on_point(i, row)
            if self.simulated_delay_per_point > 0:
                time.sleep(self.simulated_delay_per_point)

        df = pd.DataFrame(rows)
        return RawSweepData(
            data=df,
            notes={"model": "MOCK MOSFET (simplified square-law)"},
        )
