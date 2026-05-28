"""Sweep worker — runs in QThread, emits per-point data via Qt signals."""
from __future__ import annotations

import traceback
from typing import Sequence

from PyQt5.QtCore import QObject, pyqtSignal

from ..drivers.base import Instrument, SpotSetup, SweepSetup
from ..engine.executor import run_sweep


class SweepWorker(QObject):
    """跑在 worker thread,執行 sweep 並把每個點 emit 回 UI 主執行緒。"""

    point_ready = pyqtSignal(int, dict)   # (point_index, {col: value})
    progress = pyqtSignal(int, int)       # (current, total)
    finished = pyqtSignal(object)         # MeasurementResult
    error = pyqtSignal(str)

    def __init__(
        self,
        driver: Instrument,
        sweep: SweepSetup,
        constants: Sequence[SpotSetup],
        recipe_id: str,
    ):
        super().__init__()
        self._driver = driver
        self._sweep = sweep
        self._constants = list(constants)
        self._recipe_id = recipe_id

    def run(self) -> None:
        try:
            total = self._sweep.points

            def on_point(i: int, row: dict) -> None:
                self.point_ready.emit(i, row)
                self.progress.emit(i + 1, total)

            result = run_sweep(
                self._driver,
                self._sweep,
                self._constants,
                recipe_id=self._recipe_id,
                on_point=on_point,
            )
            self.finished.emit(result)
        except Exception as e:
            traceback.print_exc()
            self.error.emit(str(e))
