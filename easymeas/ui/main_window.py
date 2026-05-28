"""EasyMeas main window — instrument + classic test + live plot + results."""
from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import Qt, QThread
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..drivers.base import Instrument, SmuChannel, SpotSetup, SweepSetup
from .widgets.classic_test_panel import ClassicTestPanel
from .widgets.instrument_panel import InstrumentPanel
from .widgets.live_plot import LivePlot
from .worker import SweepWorker


class MainWindow(QMainWindow):
    """主視窗:儀器 + 參數 + 即時繪圖 + 結果表格。"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle(self.tr("EasyMeas — Semiconductor Measurement"))
        self.resize(1100, 800)

        self._driver: Optional[Instrument] = None
        self._thread: Optional[QThread] = None
        self._worker: Optional[SweepWorker] = None

        # === Build UI ===
        central = QWidget()
        self.setCentralWidget(central)

        top = QHBoxLayout()
        self.instrument_panel = InstrumentPanel()
        self.test_panel = ClassicTestPanel()
        self.test_panel.setEnabled(False)
        top.addWidget(self.instrument_panel, 1)
        top.addWidget(self.test_panel, 2)

        self.live_plot = LivePlot()

        self.results_table = QTableWidget(0, 2)
        self.results_table.setHorizontalHeaderLabels(
            [self.tr("Parameter"), self.tr("Value")]
        )
        self.results_table.horizontalHeader().setStretchLastSection(True)
        self.results_table.setMaximumHeight(160)

        splitter = QSplitter(Qt.Vertical)
        splitter.addWidget(self.live_plot)
        splitter.addWidget(self.results_table)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)

        outer = QVBoxLayout(central)
        outer.addLayout(top)
        outer.addWidget(splitter, 1)

        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage(self.tr("Ready"))

        # === Wire signals ===
        self.instrument_panel.connected.connect(self._on_instrument_connected)
        self.instrument_panel.disconnected.connect(self._on_instrument_disconnected)
        self.test_panel.run_requested.connect(self._on_run_requested)
        self.test_panel.stop_requested.connect(self._on_stop_requested)

    # -------------------------------------------------------------- slots

    def _on_instrument_connected(self, driver: Instrument, idn: str) -> None:
        self._driver = driver
        self.test_panel.setEnabled(True)
        self.statusBar().showMessage(self.tr("Connected: {0}").format(idn))

    def _on_instrument_disconnected(self) -> None:
        self._driver = None
        self.test_panel.setEnabled(False)
        self.statusBar().showMessage(self.tr("Disconnected"))

    def _on_run_requested(self, params: dict) -> None:
        if self._driver is None:
            QMessageBox.warning(
                self,
                self.tr("No instrument"),
                self.tr("Please connect to an instrument first."),
            )
            return

        gate = SmuChannel(
            channel_id=params["gate_channel"],
            mode="V_force_I_measure",
            compliance=params["gate_compliance"],
        )
        drain = SmuChannel(
            channel_id=params["drain_channel"],
            mode="V_force_I_measure",
            compliance=params["drain_compliance"],
        )
        sweep = SweepSetup(
            channel=gate,
            start=params["vg_start"],
            stop=params["vg_stop"],
            points=params["points"],
            step_mode="linear",
        )
        constants = [SpotSetup(channel=drain, value=params["vd"])]

        self.live_plot.clear()
        self.live_plot.set_keys(
            x_key=f"{gate.channel_id}.V",
            y_key=f"{drain.channel_id}.I",
        )
        self.live_plot.set_labels(
            x_label=self.tr("Vgs (V)"),
            y_label=self.tr("Id (A)"),
        )
        self.results_table.setRowCount(0)

        # Mock driver:模擬即時 sweep (每點 50 ms delay)
        if hasattr(self._driver, "simulated_delay_per_point"):
            self._driver.simulated_delay_per_point = 0.05  # type: ignore[attr-defined]

        # 啟動 worker thread
        self._thread = QThread()
        self._worker = SweepWorker(self._driver, sweep, constants, "gui.idvg")
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.point_ready.connect(self.live_plot.add_point)
        self._worker.progress.connect(self.test_panel.set_progress)
        self._worker.finished.connect(self._on_sweep_finished)
        self._worker.error.connect(self._on_sweep_error)
        self._worker.finished.connect(self._thread.quit)
        self._worker.error.connect(self._thread.quit)
        self._thread.start()

        self.test_panel.set_running(True)
        self.statusBar().showMessage(self.tr("Sweep running..."))

    def _on_stop_requested(self) -> None:
        # MVP:Mock 是 blocking,真實 driver 後期實作 abort()
        self.statusBar().showMessage(
            self.tr("Stop requested (will take effect after current point)")
        )

    def _on_sweep_finished(self, result) -> None:
        self.test_panel.set_running(False)
        n = len(result.raw_data)
        self.statusBar().showMessage(self.tr("Sweep done: {0} points").format(n))

        # MVP:顯示 metadata 摘要,Phase 3 加 Vth 萃取後會顯示 extracted params
        self.results_table.setRowCount(0)
        rows = [
            (self.tr("Recipe"), result.recipe_id),
            (self.tr("Instrument"), result.instrument_idn),
            (self.tr("Timestamp"), result.timestamp.isoformat(timespec="seconds")),
            (self.tr("Points"), str(n)),
        ]
        for k, v in rows:
            r = self.results_table.rowCount()
            self.results_table.insertRow(r)
            self.results_table.setItem(r, 0, QTableWidgetItem(k))
            self.results_table.setItem(r, 1, QTableWidgetItem(str(v)))

    def _on_sweep_error(self, msg: str) -> None:
        self.test_panel.set_running(False)
        self.statusBar().showMessage(self.tr("Error: {0}").format(msg))
        QMessageBox.critical(self, self.tr("Sweep error"), msg)
