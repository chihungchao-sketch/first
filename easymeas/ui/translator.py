"""Self-contained Qt translator that reads .ts XML directly.

不依賴 lrelease (PyQt5 wheel 不附 Qt linguist tools),
直接從 .ts XML 做 (context, source) → translation 的 lookup。
若未來導入 Qt linguist tools,改用標準 QTranslator.load('*.qm') 即可。
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

from PyQt5.QtCore import QTranslator


class TsTranslator(QTranslator):
    """Qt translator subclass that loads .ts XML at runtime."""

    def __init__(self, ts_path: str | Path, parent: Optional[object] = None):
        super().__init__(parent)
        self._map: dict[tuple[str, str], str] = {}
        path = Path(ts_path)
        if not path.exists():
            return
        try:
            tree = ET.parse(str(path))
            root = tree.getroot()
            for ctx in root.findall("context"):
                name_elem = ctx.find("name")
                if name_elem is None or not name_elem.text:
                    continue
                ctx_name = name_elem.text
                for msg in ctx.findall("message"):
                    src_elem = msg.find("source")
                    tr_elem = msg.find("translation")
                    if src_elem is None or tr_elem is None:
                        continue
                    src = (src_elem.text or "").strip()
                    tr = (tr_elem.text or "").strip()
                    if src and tr:
                        self._map[(ctx_name, src)] = tr
        except (ET.ParseError, OSError):
            # 翻譯失敗就走 source = 英文,不阻塞 GUI 啟動
            pass

    def translate(  # type: ignore[override]
        self,
        context: str,
        source_text: str,
        disambiguation: Optional[str] = None,
        n: int = -1,
    ) -> str:
        return self._map.get((context, source_text), source_text)

    def isEmpty(self) -> bool:  # type: ignore[override]
        return not self._map
