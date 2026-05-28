"""QApplication entry + i18n translator install."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from PyQt5.QtWidgets import QApplication

from .main_window import MainWindow
from .translator import TsTranslator


def run_app(language: str = "zh_TW", argv: Optional[list[str]] = None) -> int:
    """啟動 EasyMeas GUI。

    language: 'zh_TW' / 'en' (en 走 source = 英文,不需翻譯檔)
    """
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("EasyMeas")
    app.setOrganizationName("Raytrex")

    # 載入翻譯 (找不到 .ts 就 fallback 到 source 英文)
    ts_path = Path(__file__).parent / "i18n" / f"{language}.ts"
    translator = TsTranslator(ts_path)
    if not translator.isEmpty():
        app.installTranslator(translator)

    window = MainWindow()
    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(run_app())
