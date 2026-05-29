"""Keysight B1500A SMU driver (Phase 1 MVP: 基本 IDVG sweep only).

⚠️ 真機驗證未完成前,部分 SCPI/FLEX 細節依官方手冊撰寫,
   但 response parser 可能需依實機輸出格式微調 (已用 TODO 標註)。

Phase 1 範圍:
- 連線 / 斷線 / *IDN? / *RST
- 啟用通道 (CN)
- 固定 bias (DV)
- 單軸 V sweep (WV) + 量測模式 16 (single sweep)
- XE 觸發 + 回讀資料

Phase 1 不在範圍:
- MFCMU / SPGU / WGFMU
- 多軸 sweep (sub-sweep)
- 進階 timing / averaging 設定
"""
from __future__ import annotations

import time
from typing import Optional, Sequence

import numpy as np
import pandas as pd
import pyvisa

from .base import (
    Instrument,
    InstrumentCapabilities,
    RawSweepData,
    SpotSetup,
    SweepPointCallback,
    SweepSetup,
    register_driver,
)


@register_driver("B1500A")
class B1500A(Instrument):
    """Keysight B1500A Semiconductor Device Parameter Analyzer (FLEX 模式)."""

    def __init__(self) -> None:
        self._rm: pyvisa.ResourceManager | None = None
        self._inst: pyvisa.resources.MessageBasedResource | None = None

    # ------------------------------------------------------------------ I/O

    def connect(self, resource: str) -> None:
        self._rm = pyvisa.ResourceManager()
        try:
            self._inst = self._rm.open_resource(resource, timeout=10000)
            self._inst.write_termination = "\n"
            self._inst.read_termination = "\n"
            # 先驗 *IDN? 確認儀器真的在線 (cached resource 也可能 open 成功但讀不到)
            idn = self._inst.query("*IDN?").strip()
            if not idn:
                raise RuntimeError("儀器無 *IDN? 回應")
            self._inst.write("*RST")
            self._inst.write("*CLS")
            time.sleep(0.5)
        except Exception as e:
            # 清理已開的資源
            try:
                if self._inst is not None:
                    self._inst.close()
            except Exception:
                pass
            self._inst = None
            try:
                if self._rm is not None:
                    self._rm.close()
            except Exception:
                pass
            self._rm = None
            raise self._friendly_error(resource, e) from e

    @staticmethod
    def _friendly_error(resource: str, e: Exception) -> RuntimeError:
        """把 pyvisa 原始錯誤翻譯成中文友善訊息 + 排除步驟。"""
        msg = str(e)
        if "VI_ERROR_CONN_LOST" in msg or "VI_ERROR_NLISTENERS" in msg or "no response" in msg.lower():
            return RuntimeError(
                f"無法連線到 B1500A\n"
                f"資源字串:{resource}\n\n"
                f"請依序檢查:\n"
                f"  1. 儀器電源已開,且開機自檢完成 (前面板燈號正常)\n"
                f"  2. 連線線材已接好 (LAN / GPIB / USB)\n"
                f"  3. 在「Keysight Connection Expert」內能 ping 到此資源\n"
                f"  4. 沒有其他軟體 (EasyEXPERT 等) 正在佔用儀器\n\n"
                f"原始錯誤:{e}"
            )
        if "VI_ERROR_RSRC_NFOUND" in msg or "Insufficient location" in msg:
            return RuntimeError(
                f"找不到儀器資源:{resource}\n\n"
                f"這通常代表 VISA 內有舊的快取項目,但實機已不在。\n"
                f"請開 Keysight Connection Expert 按 'Re-discover',\n"
                f"或先把儀器開機,再回 EasyMeas 按「掃描」重新偵測。\n\n"
                f"原始錯誤:{e}"
            )
        if "VI_ERROR_RSRC_BUSY" in msg or "in use" in msg.lower():
            return RuntimeError(
                f"資源被佔用:{resource}\n\n"
                f"很可能是 EasyEXPERT 或其他控制軟體還連著此儀器,\n"
                f"請先關掉那邊,或重啟 Keysight IO Libraries。\n\n"
                f"原始錯誤:{e}"
            )
        if "VI_ERROR_TMO" in msg or "timeout" in msg.lower():
            return RuntimeError(
                f"連線逾時:{resource}\n\n"
                f"儀器有回應但太慢。請確認儀器未在自檢中、未鎖在前面板選單。\n\n"
                f"原始錯誤:{e}"
            )
        return RuntimeError(f"B1500A 連線失敗:{e}")

    def disconnect(self) -> None:
        if self._inst is not None:
            try:
                self._inst.write("CL")  # 關閉所有通道
            except Exception:
                pass
            self._inst.close()
            self._inst = None
        if self._rm is not None:
            try:
                self._rm.close()
            except Exception:
                pass
            self._rm = None

    def identify(self) -> str:
        if self._inst is None:
            raise RuntimeError("B1500A 未連線。")
        return self._inst.query("*IDN?").strip()

    def reset(self) -> None:
        if self._inst is None:
            raise RuntimeError("B1500A 未連線。")
        self._inst.write("*RST")
        time.sleep(0.5)

    # ------------------------------------------------------------ Capabilities

    def capabilities(self) -> InstrumentCapabilities:
        # TODO: 真機驗證後,改成從 UNT? 動態 query 實際 SMU module 數
        return InstrumentCapabilities(
            model="B1500A",
            smu_channels=4,
            supports_log_sweep=True,
            max_voltage=200.0,
            max_current=0.1,
        )

    # ------------------------------------------------------------------- Sweep

    @staticmethod
    def _ch_num(channel_id: str) -> int:
        """'SMU1' → 1, 'SMU2' → 2 ..."""
        return int(channel_id.upper().replace("SMU", "").strip())

    def run_sweep(
        self,
        sweep: SweepSetup,
        constants: Sequence[SpotSetup] = (),
        measure_channels: Sequence[str] = (),
        on_point: Optional[SweepPointCallback] = None,
    ) -> RawSweepData:
        # NOTE: FLEX 模式 XE 為 blocking,partial point streaming 暫不支援;
        #       on_point 參數已接受但忽略 (Phase 4 Tracer 模式時再實作)。
        if self._inst is None:
            raise RuntimeError("B1500A 未連線,請先呼叫 connect()。")

        sweep_ch = self._ch_num(sweep.channel.channel_id)

        # 啟用所有用到的通道
        used = {sweep_ch}
        for c in constants:
            used.add(self._ch_num(c.channel.channel_id))
        for ch in used:
            self._inst.write(f"CN {ch}")

        # 固定 bias
        for c in constants:
            ch = self._ch_num(c.channel.channel_id)
            # DV <ch>,<range=0:auto>,<value>,<compliance>
            self._inst.write(f"DV {ch},0,{c.value},{c.channel.compliance}")

        # 主 sweep
        # WV <ch>,<mode=1:linear|3:log>,<range=0:auto>,<start>,<stop>,<step>,<compliance>
        mode_code = 1 if sweep.step_mode == "linear" else 3
        self._inst.write(
            f"WV {sweep_ch},{mode_code},0,"
            f"{sweep.start},{sweep.stop},{sweep.points},"
            f"{sweep.channel.compliance}"
        )

        # 量測模式 MM 16 = single sweep
        all_chs = [sweep_ch] + [self._ch_num(c.channel.channel_id) for c in constants]
        self._inst.write(f"MM 16,{','.join(str(c) for c in all_chs)}")

        # 觸發 + 回讀
        self._inst.timeout = 60000
        raw = self._inst.query("XE")

        # === Parser ===
        # 預期格式:逗號分隔浮點數,每個 sweep 點輸出 2*N 個值
        # (V_sweep, I_sweep, V_const1, I_const1, V_const2, I_const2, ...)
        # TODO: 真機驗證後依實際輸出格式調整 (FLEX 可能會帶 status code prefix)
        values: list[float] = []
        for tok in raw.replace("\n", ",").split(","):
            tok = tok.strip()
            if not tok:
                continue
            # 去掉可能的 status prefix (e.g. 'NAI', 'NHI'),只留數字部分
            digits = "".join(ch for ch in tok if ch in "0123456789+-.Ee")
            if digits:
                try:
                    values.append(float(digits))
                except ValueError:
                    continue

        n_per_point = 2 * (1 + len(constants))
        if not values or len(values) % n_per_point != 0:
            return RawSweepData(
                data=pd.DataFrame({"raw_values": values}),
                notes={
                    "warning": "B1500A response format mismatch — needs parser fix",
                    "expected_per_point": n_per_point,
                    "received_count": len(values),
                    "raw_response": raw[:500],
                },
            )

        n_points = len(values) // n_per_point
        all_chans = [sweep.channel] + [c.channel for c in constants]
        columns: list[str] = []
        for ch in all_chans:
            columns.append(f"{ch.channel_id}.V")
            columns.append(f"{ch.channel_id}.I")

        arr = np.array(values).reshape(n_points, n_per_point)
        df = pd.DataFrame(arr, columns=columns)
        return RawSweepData(data=df, notes={"command_mode": "FLEX"})
