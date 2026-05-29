"""Instrument connection panel (driver + resource selector + IDN status)."""
from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (
    QComboBox,
    QGridLayout,
    QGroupBox,
    QLabel,
    QMessageBox,
    QPushButton,
    QWidget,
)

from ...drivers import create_driver, list_drivers
from ...drivers.base import Instrument


class InstrumentPanel(QGroupBox):
    """儀器連線面板:driver 選擇、resource 掃描、connect/disconnect。"""

    connected = pyqtSignal(object, str)   # (driver, idn)
    disconnected = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setTitle(self.tr("Instrument"))
        self._driver: Optional[Instrument] = None

        layout = QGridLayout(self)

        layout.addWidget(QLabel(self.tr("Driver:")), 0, 0)
        self.driver_combo = QComboBox()
        for d in list_drivers():
            self.driver_combo.addItem(d)
        layout.addWidget(self.driver_combo, 0, 1, 1, 2)

        layout.addWidget(QLabel(self.tr("Resource:")), 1, 0)
        self.resource_combo = QComboBox()
        self.resource_combo.setEditable(True)
        self.resource_combo.setMinimumWidth(260)  # 避免 GPIB0::xx::INSTR 被截
        self.resource_combo.addItem("MOCK::FAKE")
        layout.addWidget(self.resource_combo, 1, 1)

        self.scan_btn = QPushButton(self.tr("Scan"))
        self.scan_btn.clicked.connect(self._on_scan)
        layout.addWidget(self.scan_btn, 1, 2)

        self.connect_btn = QPushButton(self.tr("Connect"))
        self.connect_btn.clicked.connect(self._on_connect)
        layout.addWidget(self.connect_btn, 2, 0, 1, 2)

        self.disconnect_btn = QPushButton(self.tr("Disconnect"))
        self.disconnect_btn.clicked.connect(self._on_disconnect)
        self.disconnect_btn.setEnabled(False)
        layout.addWidget(self.disconnect_btn, 2, 2)

        self.idn_label = QLabel(self.tr("(not connected)"))
        self.idn_label.setWordWrap(True)
        layout.addWidget(self.idn_label, 3, 0, 1, 3)

    # ------------------------------------------------------------------ slots

    def _on_scan(self) -> None:
        try:
            import pyvisa

            rm = pyvisa.ResourceManager()
            resources = list(rm.list_resources())
            current = self.resource_combo.currentText()
            self.resource_combo.clear()
            self.resource_combo.addItem("MOCK::FAKE")
            for r in resources:
                self.resource_combo.addItem(r)
            if current:
                idx = self.resource_combo.findText(current)
                if idx >= 0:
                    self.resource_combo.setCurrentIndex(idx)
            self.idn_label.setText(
                self.tr("Found {0} resource(s)").format(len(resources))
            )
        except Exception as e:
            QMessageBox.warning(self, self.tr("Scan failed"), str(e))

    def _on_connect(self) -> None:
        driver_name = self.driver_combo.currentText()
        resource = self.resource_combo.currentText()
        try:
            self._driver = create_driver(driver_name)
            self._driver.connect(resource)
            idn = self._driver.identify()
            self.idn_label.setText(idn)
            self.idn_label.setStyleSheet("")
            self.connect_btn.setEnabled(False)
            self.disconnect_btn.setEnabled(True)
            self.driver_combo.setEnabled(False)
            self.resource_combo.setEnabled(False)
            self.scan_btn.setEnabled(False)
            self.connected.emit(self._driver, idn)
        except Exception as e:
            # 對話框顯示完整訊息 (含排除步驟)
            QMessageBox.critical(self, self.tr("Connection failed"), str(e))
            # IDN 區顯示簡短錯誤,讓 user 關掉對話框後仍看得到狀態
            self.idn_label.setText(self.tr("⚠ 連線失敗 (詳見對話框)"))
            self.idn_label.setStyleSheet("color: #b00; font-weight: bold;")
            # 重置 driver 物件
            try:
                if self._driver is not None:
                    self._driver.disconnect()
            except Exception:
                pass
            self._driver = None

    def _on_disconnect(self) -> None:
        if self._driver is not None:
            try:
                self._driver.disconnect()
            except Exception:
                pass
            self._driver = None
        self.idn_label.setText(self.tr("(not connected)"))
        self.idn_label.setStyleSheet("")
        self.connect_btn.setEnabled(True)
        self.disconnect_btn.setEnabled(False)
        self.driver_combo.setEnabled(True)
        self.resource_combo.setEnabled(True)
        self.scan_btn.setEnabled(True)
        self.disconnected.emit()
