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
from ..engine.extraction import default_idvg_extractions, run_extractions
from ..engine.recipe import Recipe, load_recipe, rename_smu_to_role
from .widgets.classic_test_panel import ClassicTestPanel
from .widgets.instrument_panel import InstrumentPanel
from .widgets.live_plot import LivePlot
from .worker import SweepWorker


def _split_unit(label: str) -> tuple[str, str]:
    """'Vth (max-gm) [V]' → ('Vth (max-gm)', 'V')"""
    if label.endswith("]") and " [" in label:
        name, unit = label.rsplit(" [", 1)
        return name, unit[:-1]
    return label, ""


def _fmt_value(v) -> str:
    """數值格式化:|v| < 0.01 或 > 1e5 用科學記號,否則 4 位小數。None → (n/a)。"""
    if v is None:
        return "(n/a)"
    if isinstance(v, str):
        return v
    try:
        fv = float(v)
        if fv == 0:
            return "0"
        abs_v = abs(fv)
        if abs_v < 0.01 or abs_v > 1e5:
            return f"{fv:.4e}"
        return f"{fv:.4f}"
    except (TypeError, ValueError):
        return str(v)


class MainWindow(QMainWindow):
    """主視窗:儀器 + 參數 + 即時繪圖 + 結果表格。"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle(self.tr("EasyMeas — Semiconductor Measurement"))
        self.resize(1100, 800)

        self._driver: Optional[Instrument] = None
        self._thread: Optional[QThread] = None
        self._worker: Optional[SweepWorker] = None
        # sweep 用到的 column 名稱,_on_sweep_finished 萃取時要用
        self._vgs_col: str = ""
        self._id_col: str = ""
        # Phase 3 polish:選中的 recipe (None = 手動模式)
        self._current_recipe: Optional[Recipe] = None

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

        self.results_table = QTableWidget(0, 3)
        self.results_table.setHorizontalHeaderLabels(
            [self.tr("Parameter"), self.tr("Value"), self.tr("Unit")]
        )
        hdr = self.results_table.horizontalHeader()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(0, hdr.Stretch)
        hdr.resizeSection(1, 160)
        hdr.resizeSection(2, 100)
        self.results_table.setMinimumHeight(220)

        splitter = QSplitter(Qt.Vertical)
        splitter.addWidget(self.live_plot)
        splitter.addWidget(self.results_table)
        splitter.setStretchFactor(0, 2)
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
        self.test_panel.recipe_changed.connect(self._on_recipe_changed)

    # -------------------------------------------------------------- slots

    def _on_instrument_connected(self, driver: Instrument, idn: str) -> None:
        self._driver = driver
        self.test_panel.setEnabled(True)
        self.statusBar().showMessage(self.tr("Connected: {0}").format(idn))

    def _on_instrument_disconnected(self) -> None:
        self._driver = None
        self.test_panel.setEnabled(False)
        self.statusBar().showMessage(self.tr("Disconnected"))

    def _on_recipe_changed(self, recipe_id: str) -> None:
        if recipe_id == "__manual__":
            self._current_recipe = None
            self.statusBar().showMessage(self.tr("Manual mode"))
            return
        try:
            recipe = load_recipe(recipe_id)
            self._current_recipe = recipe
            self.test_panel.load_recipe_params(recipe)
            display = (
                recipe.display_name.get("zh_TW")
                or recipe.display_name.get("en")
                or recipe.recipe_id
            )
            self.statusBar().showMessage(self.tr("Loaded recipe: {0}").format(display))
        except Exception as e:
            self._current_recipe = None
            QMessageBox.critical(self, self.tr("Recipe load failed"), str(e))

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

        # 保留 column 名稱,_on_sweep_finished 萃取時需要
        self._vgs_col = f"{gate.channel_id}.V"
        self._id_col = f"{drain.channel_id}.I"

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

        self.results_table.setRowCount(0)

        # === 1) 自動萃取 ===
        # Recipe 模式:用 recipe 內定義的 extraction list
        # Manual 模式:用 default_idvg_extractions (Vth / gm / SS / Ion-Ioff / Idsat)
        try:
            if self._current_recipe and self._current_recipe.extraction:
                gate_id = self._vgs_col.replace(".V", "")
                drain_id = self._id_col.replace(".I", "")
                mapping = {"gate": gate_id, "drain": drain_id}
                renamed = rename_smu_to_role(result.raw_data, mapping)
                extracted = run_extractions(
                    self._current_recipe.extraction, renamed
                )
            else:
                extracted = default_idvg_extractions(
                    result.raw_data, self._vgs_col, self._id_col
                )
        except Exception:
            extracted = {}

        for label, value in extracted.items():
            name, unit = _split_unit(label)
            row = self.results_table.rowCount()
            self.results_table.insertRow(row)
            self.results_table.setItem(row, 0, QTableWidgetItem(name))
            self.results_table.setItem(row, 1, QTableWidgetItem(_fmt_value(value)))
            self.results_table.setItem(row, 2, QTableWidgetItem(unit))

        # === 2) Metadata 摘要 (放在萃取結果下方) ===
        meta_rows = [
            (self.tr("Recipe"), result.recipe_id, ""),
            (self.tr("Instrument"), result.instrument_idn, ""),
            (self.tr("Timestamp"), result.timestamp.isoformat(timespec="seconds"), ""),
            (self.tr("Points"), str(n), ""),
        ]
        for k, v, u in meta_rows:
            r = self.results_table.rowCount()
            self.results_table.insertRow(r)
            self.results_table.setItem(r, 0, QTableWidgetItem(k))
            self.results_table.setItem(r, 1, QTableWidgetItem(str(v)))
            self.results_table.setItem(r, 2, QTableWidgetItem(u))

    def _on_sweep_error(self, msg: str) -> None:
        self.test_panel.set_running(False)
        self.statusBar().showMessage(self.tr("Error: {0}").format(msg))
        QMessageBox.critical(self, self.tr("Sweep error"), msg)
