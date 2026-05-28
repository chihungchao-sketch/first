"""Instrument abstraction base layer.

定義所有儀器 driver 共用的介面,讓 engine 與 UI 不需要關心儀器型號就能下指令。
跨儀器一致 UI (差異化 #1) 的基礎。
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Optional, Sequence

import pandas as pd

# === Sweep callback (給 driver 即時 streaming 用) ===

SweepPointCallback = Callable[[int, dict], None]
"""(point_index, row_dict) → None。
row_dict 鍵格式為 '<channel_id>.V' / '<channel_id>.I'。"""


# === 通用型別 ===

ChannelMode = Literal["V_force_I_measure", "I_force_V_measure"]
StepMode = Literal["linear", "log"]


@dataclass(frozen=True)
class SmuChannel:
    """單一 SMU channel 設定。"""

    channel_id: str  # driver 內部識別:'SMU1' ~ 'SMU8' 等
    mode: ChannelMode = "V_force_I_measure"
    compliance: float = 0.1  # 限流 (A) 或限壓 (V),視 mode 而定
    range_mode: Literal["auto", "fixed"] = "auto"
    range_value: Optional[float] = None


@dataclass(frozen=True)
class SweepSetup:
    """主軸 sweep 設定。"""

    channel: SmuChannel
    start: float
    stop: float
    points: int
    step_mode: StepMode = "linear"


@dataclass(frozen=True)
class SpotSetup:
    """固定 bias (constant)。"""

    channel: SmuChannel
    value: float


@dataclass
class InstrumentCapabilities:
    """儀器能力描述,engine 在執行 recipe 前先比對,以保證跨儀器相容性。"""

    model: str
    smu_channels: int
    supports_log_sweep: bool = False
    max_voltage: float = 100.0
    max_current: float = 0.1


@dataclass
class RawSweepData:
    """driver.run_sweep() 的回傳格式。

    data: DataFrame,欄位包含 '<channel_id>.V' 與 '<channel_id>.I'。
    notes: driver 想夾帶的 metadata / debug 資訊。
    """

    data: pd.DataFrame
    notes: dict[str, Any] = field(default_factory=dict)


# === 抽象基類 ===


class Instrument(ABC):
    """所有儀器 driver 必須實作的核心介面。"""

    model: str = "UNKNOWN"

    @abstractmethod
    def connect(self, resource: str) -> None:
        """以 VISA resource string 連線。"""

    @abstractmethod
    def disconnect(self) -> None:
        """中斷連線並釋放資源。"""

    @abstractmethod
    def identify(self) -> str:
        """回傳 *IDN? 結果。"""

    @abstractmethod
    def reset(self) -> None:
        """重置儀器到 *RST 狀態。"""

    @abstractmethod
    def capabilities(self) -> InstrumentCapabilities:
        """回報儀器能力 (見 ARCHITECTURE §3.3)。"""

    @abstractmethod
    def run_sweep(
        self,
        sweep: SweepSetup,
        constants: Sequence[SpotSetup] = (),
        measure_channels: Sequence[str] = (),
        on_point: Optional[SweepPointCallback] = None,
    ) -> RawSweepData:
        """執行 sweep,回傳原始資料。

        on_point: 可選 callback,sweep 過程中每量到一個點就 call 一次,
                  讓 UI 可以即時繪圖。Driver 若不支援 partial streaming
                  (例如 B1500A FLEX 的 XE 是 blocking),可忽略此參數,
                  仍在最後一次性回 RawSweepData。
        """


# === Driver registry ===

_DRIVERS: dict[str, type["Instrument"]] = {}


def register_driver(model: str):
    """裝飾器:把 driver class 註冊到 registry。"""

    def deco(cls: type["Instrument"]) -> type["Instrument"]:
        _DRIVERS[model] = cls
        cls.model = model
        return cls

    return deco


def create_driver(model: str) -> "Instrument":
    """依儀器型號名稱建立 driver instance。"""
    if model not in _DRIVERS:
        raise ValueError(
            f"未註冊的儀器型號: {model}。已註冊: {list(_DRIVERS)}"
        )
    return _DRIVERS[model]()


def list_drivers() -> list[str]:
    """列出所有已註冊 driver 型號。"""
    return list(_DRIVERS)
