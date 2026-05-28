# EasyMeas — 架構設計 (ARCHITECTURE)

> 版本: 0.1 (草稿,待 CH review)
> 日期: 2026-05-27
> 對應範圍文件: [SCOPE.md](./SCOPE.md)

## 1. 高階層次圖

```
┌─────────────────────────────────────────────────────────┐
│                      UI Layer                            │
│   PyQt5 主視窗 / 參數面板 / pyqtgraph 即時繪圖           │
│   Qt i18n (zh_TW.qm / en.qm)                            │
└────────────────────┬────────────────────────────────────┘
                     │ 訊號/槽 (Qt signals)
┌────────────────────▼────────────────────────────────────┐
│                  Test Engine                             │
│   Recipe Loader → Sweep Executor → Result Aggregator    │
│   ↳ 預留: Analysis Plugin Hook                          │
└────────┬────────────────────────────────┬───────────────┘
         │                                │
         │ 透過 Instrument interface       │ 透過 Recipe schema
         │                                │
┌────────▼─────────────┐         ┌────────▼──────────────┐
│   Driver Layer       │         │   Recipe Library      │
│   ┌──────────────┐   │         │   YAML files in       │
│   │ B1500A driver│   │         │   easymeas/recipes/   │
│   ├──────────────┤   │         │   + user recipes/     │
│   │ (future) E5270B│ │         │                       │
│   │ B2900, ...    │   │         └───────────────────────┘
│   └──────────────┘   │
│        ↓ pyvisa      │
│   ┌──────────────┐   │
│   │ Keysight VISA│   │
│   │ visa64.dll   │   │
│   └──────────────┘   │
└──────────────────────┘
```

## 2. 套件目錄結構

```
easymeas/                         ← repo root (C:\Users\Raytrex\20260521\easymeas\)
├── easymeas-env/                 ← Python 3.12 venv (gitignored)
├── easymeas/                     ← Python package
│   ├── __init__.py
│   ├── drivers/                  ← 儀器 driver 抽象層 + 實作
│   │   ├── __init__.py           ← driver registry
│   │   ├── base.py               ← Instrument 抽象基類
│   │   ├── b1500a.py             ← B1500A SCPI driver
│   │   └── mock.py               ← 測試用 mock driver
│   ├── recipes/                  ← 內建 recipe (Raytrex SOP 庫)
│   │   ├── classic/
│   │   │   └── idvg_basic.yaml
│   │   └── application/
│   │       └── vth_extraction.yaml
│   ├── engine/                   ← 量測執行核心
│   │   ├── __init__.py
│   │   ├── recipe_loader.py      ← YAML → Recipe 物件
│   │   ├── executor.py           ← 執行 Recipe → 產生 MeasurementResult
│   │   ├── result.py             ← MeasurementResult 資料模型
│   │   └── analyzer.py           ← Analysis plugin hook 介面
│   ├── ui/                       ← PyQt5 GUI
│   │   ├── __init__.py
│   │   ├── main_window.py
│   │   ├── widgets/
│   │   │   ├── instrument_panel.py
│   │   │   ├── classic_test_panel.py
│   │   │   └── live_plot.py      ← pyqtgraph wrapper
│   │   ├── i18n/
│   │   │   ├── zh_TW.ts          ← Qt Linguist source
│   │   │   ├── zh_TW.qm          ← compiled (gitignored?待議)
│   │   │   └── en.ts
│   │   └── app.py                ← QApplication entry
│   ├── analysis/                 ← 預留 plugin hook (MVP 為空殼)
│   │   ├── __init__.py
│   │   └── base.py               ← Analyzer 抽象基類
│   └── cli.py                    ← 命令列入口 (python -m easymeas …)
├── docs/
│   ├── SCOPE.md
│   ├── ARCHITECTURE.md           ← (本文)
│   └── recipes/                  ← Recipe 撰寫規格與範例
├── tests/
│   ├── test_drivers_mock.py
│   ├── test_recipe_loader.py
│   └── test_executor.py
├── requirements.txt
├── pyproject.toml
├── .gitignore
└── README.md
```

## 3. 核心抽象:Driver 層 (差異化 #1 的基礎)

### 3.1 設計原則
- **介面薄、語意明確**:Instrument 基類只暴露量測核心動作,不暴露 SCPI 細節
- **可組合**:支援 SMU、CMU、PMU 等不同模組,但 MVP 只做 SMU
- **可 mock**:單元測試不能依賴真機

### 3.2 `easymeas/drivers/base.py` (抽象介面草稿)

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, Sequence

@dataclass
class SmuChannel:
    """單一 SMU channel 設定。"""
    channel_id: str              # driver 內部識別 ('SMU1', 'SMU2', ...)
    mode: str                    # 'V_force_I_measure' | 'I_force_V_measure'
    compliance: float            # 限流/限壓
    range_mode: str = 'auto'     # 'auto' | 'fixed'
    range_value: Optional[float] = None

@dataclass
class SweepSetup:
    """單軸 sweep 設定。"""
    channel: SmuChannel
    start: float
    stop: float
    points: int
    step_mode: str = 'linear'    # 'linear' | 'log'

@dataclass
class SpotSetup:
    """單點 (constant bias) 設定,搭配 sweep 用。"""
    channel: SmuChannel
    value: float

class Instrument(ABC):
    """所有儀器 driver 必須實作的核心介面。"""

    @abstractmethod
    def connect(self, resource: str) -> None: ...

    @abstractmethod
    def disconnect(self) -> None: ...

    @abstractmethod
    def identify(self) -> str:
        """回傳 *IDN? 結果,用於驗證連線。"""

    @abstractmethod
    def reset(self) -> None: ...

    @abstractmethod
    def run_sweep(
        self,
        sweep: SweepSetup,
        constants: Sequence[SpotSetup] = (),
        measure_channels: Sequence[str] = (),
    ) -> "RawSweepData":
        """執行 sweep,回傳原始資料 (時間、各通道 V/I)。"""

    @abstractmethod
    def capabilities(self) -> "InstrumentCapabilities":
        """回報儀器能力 (channel 數、V/I 範圍、是否支援 log sweep 等),
        讓 engine 在執行 recipe 前先檢查 recipe 是否與此儀器相容。"""
```

### 3.3 `capabilities()` 的重要性
跨儀器要可行,**executor 不可以假設所有儀器能做所有事**。在執行 recipe 前先呼叫 `capabilities()` 比對,例如:
- recipe 要求 4 SMU 通道,但 B2901A 只有 1 通道 → 提早報錯
- recipe 要求 log sweep,但某 driver 只支援 linear → 提早報錯

這讓「同 recipe 跨儀器」的承諾在 MVP 階段就具體有效。

### 3.4 Driver registry (`easymeas/drivers/__init__.py`)

```python
_DRIVERS: dict[str, type[Instrument]] = {}

def register_driver(model: str):
    def deco(cls):
        _DRIVERS[model] = cls
        return cls
    return deco

def create_driver(model: str) -> Instrument:
    if model not in _DRIVERS:
        raise ValueError(f"未註冊的儀器型號: {model}")
    return _DRIVERS[model]()
```

MVP 註冊:`B1500A`、`MOCK`。未來新加 `E5270B`、`B2900` 只需新增檔案 + `@register_driver` 裝飾器。

### 3.5 連線方式:GPIB / LAN / USB 三種皆支援

CH 需求:B1500A 連線方式不限定,GPIB / LAN / USB 都要支援。技術實作:

- **pyvisa 三種介面語法統一**,差別只在 resource string:
  - GPIB: `GPIB0::17::INSTR`
  - LAN  : `TCPIP0::192.168.1.100::INSTR` 或 `TCPIP0::B1500A.local::inst0::INSTR`
  - USB  : `USB0::0x0957::0x0F18::MY12345678::INSTR`
- **不在 driver 層硬編連線方式**;driver 只接受任意 resource string,實際介面類型由 VISA 自動判斷
- **UI 連線面板要做 resource scanner**:啟動時呼叫 `pyvisa.ResourceManager().list_resources()`,把找到的儀器列在下拉選單,使用者不用記字串
- **連線設定可儲存**:常用 resource 記在 `~/EasyMeas/config.yaml`,下次啟動自動帶入

## 4. Recipe 系統 (差異化 #2 的基礎)

### 4.1 為什麼用 YAML
- 人類可讀 (CH / Raytrex 工程師可手寫 / review,不需 GUI)
- 可進 Git 版控
- 支援多文件 / anchor / merge (適合 Raytrex SOP 庫的繼承關係)

### 4.2 Recipe YAML schema (初稿,MVP 範圍)

```yaml
# easymeas/recipes/classic/idvg_basic.yaml
schema_version: 1
recipe_id: classic.idvg_basic
display_name:
  zh_TW: 基本 IDVG 量測
  en: Basic IDVG Sweep
description:
  zh_TW: 掃描 Vgs,固定 Vds,量測 Id。適用於 MOSFET 基本特性化。
  en: Sweep Vgs at fixed Vds, measure Id. Basic MOSFET characterization.

required_capabilities:
  smu_channels: 2
  supports_linear_sweep: true

# 通道角色 (recipe 用「角色」,executor 在執行前 map 到實際儀器通道)
channels:
  gate:
    role: gate
    mode: V_force_I_measure
    compliance: 100e-3
  drain:
    role: drain
    mode: V_force_I_measure
    compliance: 100e-3

# 主 sweep
primary_sweep:
  channel: gate
  start: 0.0
  stop: 5.0
  points: 51
  step_mode: linear

# 固定 bias
constants:
  - channel: drain
    value: 0.1

# 要量測的訊號
measure:
  - drain.I
  - gate.I

# 萃取參數 (Application Test 才會有,Classic Test 可省略)
extraction: []

# 中繼資料
metadata:
  author: Raytrex
  category: classic
  tags: [mosfet, idvg]
```

### 4.3 Application Test recipe (Vth 萃取範例)

```yaml
# easymeas/recipes/application/vth_extraction.yaml
schema_version: 1
recipe_id: application.vth_max_gm
display_name:
  zh_TW: Vth 萃取 (Max gm 法)
  en: Vth Extraction (Max-gm method)
inherits: classic.idvg_basic    # 繼承 IDVG 量測設定

extraction:
  - name: gm
    method: derivative
    of: drain.I
    wrt: gate.V
  - name: vth
    method: vth_max_gm
    inputs:
      idvg: { x: gate.V, y: drain.I, gm: gm }
    output_unit: V
```

`inherits` 讓 SOP 庫可以分層:基礎量測 → 加上萃取邏輯。對齊 Raytrex 「已調好的 SOP 直接套用」這個差異化。

### 4.4 Recipe loader 與 schema 驗證
- 使用 `PyYAML` 解析
- 用 `pydantic` (建議加入依賴) 做 schema 驗證,錯誤訊息可在地化
- 同一個 recipe 物件被 CLI 與 GUI 共用 → 確保「CLI 與 GUI 結果一致」(SCOPE 6.1 成功標準)

## 5. Test Engine

### 5.1 執行流程
```
Recipe (YAML) ──► RecipeLoader ──► Recipe(Python obj)
                                      │
                  Instrument(driver) ──┤
                                      ▼
                                  Executor
                                      │
                                      ├── pre-check: capabilities 對應 required_capabilities
                                      ├── channel mapping: role → 實際 channel_id
                                      ├── driver.run_sweep(...)
                                      │       ↓ 同時 emit Qt signal: progress / new_point
                                      └── 產生 MeasurementResult
                                      │
                                      ▼ (預留 hook)
                                  Analyzer.run(result)
                                      │
                                      ▼
                                  Result (含原始資料 + 萃取結果)
                                      │
                                      ▼ (UI / CLI 各自呈現)
```

### 5.2 `MeasurementResult` 資料模型
```python
@dataclass
class MeasurementResult:
    recipe_id: str
    instrument_idn: str
    timestamp: datetime
    raw_data: pandas.DataFrame    # 欄位:時間、各通道 V/I
    extracted: dict[str, float]   # {'vth': 1.23, 'gm_max': 4.5e-3, ...}
    metadata: dict
```

### 5.3 同步策略
- **CLI**:同步執行,sweep 完成後才回傳結果
- **GUI**:executor 跑在 `QThread`,透過 Qt signal 把每個量測點推回 UI live plot

## 6. UI 層 (PyQt5)

### 6.1 主視窗結構 (MVP)
```
┌─────────────────────────────────────────────────────┐
│ 檔案(F)  工具(T)  說明(H)              [語言:中文▼]│ ← menu bar
├─────────────────────────────────────────────────────┤
│ ┌─儀器連線──────┐  ┌──Classic Test 參數面板──────┐ │
│ │ Resource:     │  │ Recipe: [idvg_basic    ▼]   │ │
│ │ [GPIB0::17 ▼] │  │                              │ │
│ │ [連線][中斷]  │  │ Vgs:  0 → 5 V, 51 點         │ │
│ │ IDN: B1500A.. │  │ Vds:  0.1 V (固定)           │ │
│ └───────────────┘  │ Compliance: 100 mA           │ │
│                    │            [▶ 執行] [■ 停止] │ │
│ ┌─即時繪圖──────────────────────────────────────┐ │
│ │  (pyqtgraph PlotWidget)                       │ │
│ │  X: Vgs   Y: Id   即時點推進                  │ │
│ └────────────────────────────────────────────────┘ │
│ ┌─結果與萃取──────────────────────────────────┐ │
│ │ Vth = 1.23 V    gm_max = 4.5 mS              │ │
│ │ [儲存 CSV] [儲存 PNG]                        │ │
│ └──────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────┘
```

### 6.2 i18n (差異化 #3) — 從第一天就做

- 所有字串包 `self.tr("...")`
- 用 `pylupdate5` 從 .py 抽出 .ts 檔
- 用 Qt Linguist (或手寫 XML) 翻譯成 zh_TW.ts
- 用 `lrelease` 編譯成 zh_TW.qm
- 啟動時 `QTranslator.load("zh_TW.qm")`,語言切換不需重啟

**MVP 階段**:zh_TW + en 兩個 locale。預設 zh_TW。

### 6.3 為什麼 pyqtgraph 而不是 matplotlib
- pyqtgraph 即時 update 效能高一個量級 (sweep 一邊跑一邊畫,點數 1000+ 不卡)
- 與 PyQt5 整合無痛 (matplotlib 嵌 Qt 要 canvas wrapper,事件處理較囉嗦)
- 後期再用 matplotlib 做「報告匯出靜態圖」(品質好)

## 7. Analysis Plugin Hook (差異化 #4 的基礎,MVP 預留)

### 7.1 介面 (MVP 只定義,不實作具體 analyzer)
```python
class Analyzer(ABC):
    @abstractmethod
    def applicable(self, result: MeasurementResult) -> bool:
        """這個 analyzer 適用於此結果嗎?"""
    @abstractmethod
    def run(self, result: MeasurementResult) -> "AnalysisReport":
        """產生分析報告 (異常旗標、建議、文字說明)。"""
```

### 7.2 註冊機制
類似 driver registry,`@register_analyzer` 裝飾器。未來可放:
- `LowResistanceTroubleshooter` (對接 low-resistance-sop)
- `MeasurementCompletenessChecker` (對接 measurement-sop)
- `AIAnomalyDetector` (Phase 7+,雲端模型)

### 7.3 與 UI 整合
量測完成後,主視窗呼叫 `for a in registered_analyzers: if a.applicable(...): report = a.run(...)`,把 report 顯示在「結果與萃取」面板下方。MVP 不實作任何 analyzer,只把 hook 串通。

## 8. 套件依賴與版本

| 套件 | 版本 | 用途 | 備註 |
|---|---|---|---|
| Python | 3.12 | runtime | 已裝於本機 |
| pyvisa | 1.14.1 | 儀器 I/O | 走 Keysight VISA |
| pyvisa-py | 0.7.2 | 純 Python backend (fallback) | |
| PyQt5 | 5.15.10 | GUI | MVP 用,對外時可能 port 到 PySide6 |
| pyqtgraph | 0.13.7 | 即時繪圖 | |
| pandas | 2.2.2 | 資料表 | |
| numpy | 1.26.4 | 數值 | |
| PyYAML | 6.0.1 | recipe 解析 | |
| pydantic | 2.7.1 | recipe schema 驗證 | **建議追加** |
| openpyxl | 3.1.5 | Excel 輸出 | |
| matplotlib | 3.8.4 | 靜態圖匯出 (報告用) | |
| pytest | 8.2.0 | 測試 | **建議追加** |

(較先前環境準備清單追加 `pydantic` 與 `pytest`,理由如上)

## 9. 測試策略

### 9.1 三層測試
1. **單元測試 (pytest + mock driver)**:不依賴真機。recipe loader、schema 驗證、executor 對 mock driver 的呼叫順序、結果聚合邏輯。
2. **整合測試 (mock driver)**:跑完整 recipe → 確認 result 結構正確。
3. **真機驗證 (手動)**:在 CH 開發機上實際接 B1500A,跑 reference recipe,比對 EasyEXPERT 的結果(EasyEXPERT 已裝)。

### 9.2 CI (後期)
MVP 階段不設 CI;後期對外時加 GitHub Actions(或本機 pre-commit hook)。

## 10. 重要設計決策摘要 (Decision Log)

| 決策 | 選項 | 結論 | 理由 |
|---|---|---|---|
| Python 版本 | 3.7 / 3.12 / 3.14 | **3.12** | 3.7 EOL;3.14 過新;3.12 是甜蜜點且已裝 |
| GUI 框架 | PyQt5 / PyQt6 / PySide6 / Tkinter | **PyQt5 (MVP) → 對外時評估 PySide6** | PyQt5 生態最成熟;對外時 LGPL 問題再 port |
| 即時繪圖 | matplotlib / pyqtgraph | **pyqtgraph** | 即時 update 效能 |
| Recipe 格式 | YAML / JSON / Python DSL | **YAML** | 人類可讀 + 支援繼承 |
| Schema 驗證 | jsonschema / pydantic / 手刻 | **pydantic** | 在地化錯誤訊息 + Python 型別 |
| Driver 抽象 | 共用基類 / Protocol / 共用 dict | **abc.ABC 基類** | 顯式介面 + 測試 mock 友善 |
| 工作執行緒 | QThread / threading / asyncio | **QThread** | 與 Qt signal/slot 整合 |
| 4070/4080 整合 | 在範圍 / 不在範圍 | **不在範圍** | 架構不相容,未來另開專案 |

## 11. 已決策事項 (CH 2026-05-27 確認)

| # | 議題 | 決策 | 備註 |
|---|---|---|---|
| 1 | Git host | **純本機 git** (`git init` 於專案根目錄) | 未來對外時可遷移 GitHub;暫無雲端備份,建議定期手動 backup 整個資料夾 |
| 2 | Recipe ID 命名 | `category.recipe_name` (例:`classic.idvg_basic`) | ✓ 採用 |
| 3 | 首個 reference recipe | **IDVG + Vth (Max-gm 法) 萃取** | ✓ 對應 SCOPE 6.1 MVP 驗收 |
| 4 | B1500A 連線方式 | **GPIB / LAN / USB 三種皆支援** | 見 §3.5;driver 不寫死,UI 做 resource scanner |
| 5 | 量測結果存放位置 | `~/EasyMeas/workspaces/<workspace_name>/<recipe>_<timestamp>.csv` | ✓ 採用;`~` 在 Windows 解析為 `%USERPROFILE%`(即 `C:\Users\Raytrex`) |
| 6 | 4070/4080 WAT | **排除,不在範圍** | 見 SCOPE §5;未來另開專案 |

> 新的開放問題請追加於下方,並於決策後搬到上表。

## 12. 未來待議事項 (非阻塞,Phase 進行中陸續決策)

- Workspace SQLite schema (Phase 6 才需要)
- 量測中斷/恢復策略 (Phase 4 Tracer 模式時再設計)
- 對外發佈時 PyQt5 → PySide6 port 評估時點 (Phase 6)
- Analyzer plugin 第一版要做哪個 (low-resistance / measurement-completeness?Phase 7+)
