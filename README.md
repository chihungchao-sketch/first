# EasyMeas

Cross-instrument 半導體元件量測軟體 — 聚焦 Keysight SMU 類 bench-top 量測,中文 UI,內含 Raytrex 量測 SOP 庫。

> 狀態:**Phase 0 完成 (環境骨架)**,Phase 1 開發中
> 對外發佈:**未開放** — 內部 MVP 階段

## 文件
- [SCOPE.md](docs/SCOPE.md) — 範圍、差異化定位、MVP 驗收標準
- [ARCHITECTURE.md](docs/ARCHITECTURE.md) — 模組架構、Driver 抽象、Recipe schema

## 環境
- Python 3.12
- Windows + Keysight IO Libraries Suite (VISA backend)
- 套件版本鎖定於 `requirements.txt`

## 啟動 venv
```powershell
.\easymeas-env\Scripts\Activate.ps1
# 或不啟動 venv,直接呼叫:
.\easymeas-env\Scripts\python.exe -m easymeas ...
```

(Phase 1 完成後補使用範例)
