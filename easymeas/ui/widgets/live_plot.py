"""Live plot widget (pyqtgraph-based) — receives point_ready signal."""
from __future__ import annotations

from typing import Optional

import pyqtgraph as pg
from PyQt5.QtCore import pyqtSlot
from PyQt5.QtWidgets import QCheckBox, QHBoxLayout, QVBoxLayout, QWidget

# White background + black text — 量測軟體慣例 (比黑底好看 print)
pg.setConfigOption("background", "w")
pg.setConfigOption("foreground", "k")


class LivePlot(QWidget):
    """即時繪圖。接 SweepWorker.point_ready signal,逐點 append。"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        top = QHBoxLayout()
        self.log_y_chk = QCheckBox(self.tr("Log Y"))
        self.log_y_chk.toggled.connect(self._on_log_toggled)
        top.addWidget(self.log_y_chk)
        top.addStretch()
        layout.addLayout(top)

        self.plot_widget = pg.PlotWidget()
        self.plot_widget.showGrid(x=True, y=True, alpha=0.3)
        self.curve = self.plot_widget.plot(
            [], [],
            pen=pg.mkPen("b", width=2),
            symbol="o", symbolSize=5, symbolBrush="b",
        )
        layout.addWidget(self.plot_widget, 1)

        self._xs: list[float] = []
        self._ys: list[float] = []
        self._x_key: str = ""
        self._y_key: str = ""

    # ------------------------------------------------------------------ public

    def set_keys(self, x_key: str, y_key: str) -> None:
        self._x_key = x_key
        self._y_key = y_key

    def set_labels(self, x_label: str, y_label: str) -> None:
        self.plot_widget.setLabel("bottom", x_label)
        self.plot_widget.setLabel("left", y_label)

    def clear(self) -> None:
        self._xs.clear()
        self._ys.clear()
        self.curve.setData([], [])

    # ------------------------------------------------------------------ slots

    @pyqtSlot(int, dict)
    def add_point(self, i: int, row: dict) -> None:
        x = row.get(self._x_key)
        y = row.get(self._y_key)
        if x is None or y is None:
            return
        self._xs.append(float(x))
        self._ys.append(float(y))
        self.curve.setData(self._xs, self._ys)

    def _on_log_toggled(self, checked: bool) -> None:
        self.plot_widget.setLogMode(x=False, y=checked)
