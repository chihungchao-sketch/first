"""Measurement result data model."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd


@dataclass
class MeasurementResult:
    """單次量測完整結果 — Engine / UI / CLI 共用。"""

    recipe_id: str
    instrument_idn: str
    timestamp: datetime
    raw_data: pd.DataFrame
    extracted: dict[str, float] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_csv(self, path: str | Path) -> Path:
        """匯出原始資料 + header (metadata 註解) 到 CSV。

        使用 utf-8-sig (含 BOM),讓 Excel / PowerShell 在 Windows
        正確識別中文,避免 cp950 解碼亂碼。
        """
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8-sig", newline="") as f:
            f.write(f"# recipe_id: {self.recipe_id}\n")
            f.write(f"# instrument: {self.instrument_idn}\n")
            f.write(f"# timestamp: {self.timestamp.isoformat()}\n")
            for k, v in self.extracted.items():
                f.write(f"# extracted.{k}: {v}\n")
            for k, v in self.metadata.items():
                f.write(f"# meta.{k}: {v}\n")
            self.raw_data.to_csv(f, index=False)
        return p
