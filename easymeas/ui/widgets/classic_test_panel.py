"""Classic Test (IDVG) parameter panel."""
from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QWidget,
)

from ...engine.recipe import Recipe, list_builtin_recipes


class ClassicTestPanel(QGroupBox):
    """Classic Test IDVG 參數面板。"""

    run_requested = pyqtSignal(dict)
    stop_requested = pyqtSignal()
    recipe_changed = pyqtSignal(str)  # recipe_id 或 '__manual__'

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setTitle(self.tr("Classic Test — IDVG"))

        layout = QGridLayout(self)
        row = 0

        # Recipe selector — Phase 3 polish
        layout.addWidget(QLabel(self.tr("Recipe:")), row, 0)
        self.recipe_combo = QComboBox()
        self.recipe_combo.addItem(self.tr("(Manual)"), "__manual__")
        for rid in list_builtin_recipes():
            self.recipe_combo.addItem(rid, rid)
        self.recipe_combo.currentIndexChanged.connect(self._on_recipe_combo_changed)
        layout.addWidget(self.recipe_combo, row, 1, 1, 3)
        row += 1

        # Channel mapping
        layout.addWidget(QLabel(self.tr("Gate channel:")), row, 0)
        self.gate_channel = QLineEdit("SMU1")
        layout.addWidget(self.gate_channel, row, 1)
        layout.addWidget(QLabel(self.tr("Drain channel:")), row, 2)
        self.drain_channel = QLineEdit("SMU2")
        layout.addWidget(self.drain_channel, row, 3)
        row += 1

        # Vgs sweep
        layout.addWidget(QLabel(self.tr("Vgs start (V):")), row, 0)
        self.vg_start = QDoubleSpinBox()
        self.vg_start.setRange(-100.0, 100.0)
        self.vg_start.setDecimals(3)
        self.vg_start.setValue(0.0)
        layout.addWidget(self.vg_start, row, 1)
        layout.addWidget(QLabel(self.tr("Vgs stop (V):")), row, 2)
        self.vg_stop = QDoubleSpinBox()
        self.vg_stop.setRange(-100.0, 100.0)
        self.vg_stop.setDecimals(3)
        self.vg_stop.setValue(5.0)
        layout.addWidget(self.vg_stop, row, 3)
        row += 1

        # Points + Vds
        layout.addWidget(QLabel(self.tr("Points:")), row, 0)
        self.points = QSpinBox()
        self.points.setRange(2, 10001)
        self.points.setValue(51)
        layout.addWidget(self.points, row, 1)
        layout.addWidget(QLabel(self.tr("Vds (V):")), row, 2)
        self.vd = QDoubleSpinBox()
        self.vd.setRange(-100.0, 100.0)
        self.vd.setDecimals(3)
        self.vd.setValue(0.1)
        layout.addWidget(self.vd, row, 3)
        row += 1

        # Compliance
        layout.addWidget(QLabel(self.tr("Gate compliance (A):")), row, 0)
        self.gate_compliance = QDoubleSpinBox()
        self.gate_compliance.setRange(1e-9, 1.0)
        self.gate_compliance.setDecimals(6)
        self.gate_compliance.setValue(0.1)
        layout.addWidget(self.gate_compliance, row, 1)
        layout.addWidget(QLabel(self.tr("Drain compliance (A):")), row, 2)
        self.drain_compliance = QDoubleSpinBox()
        self.drain_compliance.setRange(1e-9, 1.0)
        self.drain_compliance.setDecimals(6)
        self.drain_compliance.setValue(0.1)
        layout.addWidget(self.drain_compliance, row, 3)
        row += 1

        # Run / Stop
        btn_layout = QHBoxLayout()
        self.run_btn = QPushButton(self.tr("▶ Run"))
        self.run_btn.clicked.connect(self._on_run)
        self.stop_btn = QPushButton(self.tr("■ Stop"))
        self.stop_btn.clicked.connect(self.stop_requested.emit)
        self.stop_btn.setEnabled(False)
        btn_layout.addWidget(self.run_btn)
        btn_layout.addWidget(self.stop_btn)
        layout.addLayout(btn_layout, row, 0, 1, 4)
        row += 1

        # Progress
        self.progress = QProgressBar()
        self.progress.setValue(0)
        layout.addWidget(self.progress, row, 0, 1, 4)

    # ------------------------------------------------------------------ public

    def set_running(self, running: bool) -> None:
        self.run_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)
        if not running:
            self.progress.setValue(0)

    def set_progress(self, current: int, total: int) -> None:
        if total > 0:
            self.progress.setMaximum(total)
            self.progress.setValue(current)

    # ------------------------------------------------------------------ slots

    def _on_recipe_combo_changed(self, idx: int) -> None:
        rid = self.recipe_combo.itemData(idx)
        if isinstance(rid, str):
            self.recipe_changed.emit(rid)

    def load_recipe_params(self, recipe: Recipe) -> None:
        """從 Recipe 物件填入面板參數欄位 (sweep / constants / compliance)。"""
        ps = recipe.primary_sweep
        self.vg_start.setValue(ps.start)
        self.vg_stop.setValue(ps.stop)
        self.points.setValue(ps.points)
        if recipe.constants:
            self.vd.setValue(recipe.constants[0].value)
        if "gate" in recipe.channels:
            self.gate_compliance.setValue(recipe.channels["gate"].compliance)
        if "drain" in recipe.channels:
            self.drain_compliance.setValue(recipe.channels["drain"].compliance)

    def _on_run(self) -> None:
        params = {
            "gate_channel": self.gate_channel.text().strip(),
            "drain_channel": self.drain_channel.text().strip(),
            "vg_start": self.vg_start.value(),
            "vg_stop": self.vg_stop.value(),
            "points": self.points.value(),
            "vd": self.vd.value(),
            "gate_compliance": self.gate_compliance.value(),
            "drain_compliance": self.drain_compliance.value(),
        }
        self.run_requested.emit(params)
