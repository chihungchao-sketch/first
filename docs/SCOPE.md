# EasyMeas — 範圍定義 (SCOPE)

> 版本: 0.1 (草稿,待 CH review)
> 日期: 2026-05-27
> 作者: CH (Raytrex) + Claude

## 1. 一句話定位

**EasyMeas 是一套以 Python 撰寫、跨儀器、中文友善的半導體元件量測軟體,聚焦在 Keysight SMU 類 bench-top 量測 (B1500A / E5270B / B2900 / B1505A 等),長期目標是成為 Raytrex 對外客戶加值產品,定位為「EasyEXPERT 的在地化、跨廠牌、含 Raytrex SOP 庫的替代/補強方案」。**

## 2. 為什麼要做 (Why)

Keysight EasyEXPERT 是 B1500A 等儀器的免費官方軟體,功能強大但有以下痛點:
- **只綁 Keysight 自家儀器**;客戶若同時擁有 Keithley/B2900/E5270B 混合儀器,需切換多套軟體
- **無中文 UI**,操作員學習曲線高
- **量測 recipe 需自行設定**,客戶遇到 Vth/BV/Ron/小電阻 4-point Kelvin 等常見量測時,需要工程師到場協助
- **量測異常時無內建 troubleshooting**,客戶常需 email Raytrex 求救 (參考 mail-tracker / measurement-sop / low-resistance-sop 工作流)

EasyMeas 試圖在這些痛點上提供差異化價值。

## 3. 差異化定位 (4 個方向,皆採用)

| # | 差異化 | 對客戶價值 | 對 Raytrex 商業價值 |
|---|---|---|---|
| 1 | 跨儀器一致 UI | 同 recipe 在不同儀器跑通,降低訓練成本 | 不受 Keysight 限制,可推給混合儀器客戶 |
| 2 | Raytrex SOP/recipe 庫 | Vth/BV/Ron/Rdson/小電阻 4-point/TIS Rc 直接套用,免摸索 | Raytrex know-how 產品化,難複製 |
| 3 | 中文 UI + 在地化文件 | 操作員友善 | 台/中市場本地化優勢 |
| 4 | Troubleshooting + AI 輔助 (預留) | 量出怪數值自動診斷 | 降低 Raytrex 客服負擔;後續可雲端化 + AI 異常偵測 |

## 4. 三層範圍劃分

### 4.1 MVP 必做 (Phase 0-3 完成即達標)

**目標:CH 自己能用、能取代 80% 日常 EasyEXPERT Classic Test 工作流**

- ✅ 環境建置 + 專案骨架 (Python 3.12 venv,獨立於既有 Py3.7 專案)
- ✅ Driver 抽象層 (Instrument interface) + B1500A SCPI driver (一台儀器)
- ✅ Classic Test:單 SMU IDVG sweep, CLI + GUI 雙模
- ✅ PyQt5 GUI 殼:儀器連線、參數面板、pyqtgraph 即時繪圖、結果表格
- ✅ Qt i18n 流程建立:tr() 包字串、.ts/.qm 中文翻譯檔可產出
- ✅ Recipe 系統 (YAML schema + loader)
- ✅ 至少 1-2 個 reference recipe (建議 Vth 抽取、簡單 IDVG)
- ✅ CSV 結果輸出
- ✅ 基本 pytest (driver mock + recipe loader 測試)

### 4.2 MVP 預留接口 (架構設計時要留,實作可延後)

- 🔧 Driver registry (容納多家廠牌,只實作 B1500A 但要可加 E5270B/B2900/Keithley)
- 🔧 Analysis plugin hook (測完後可呼叫 analyzer,但 MVP 不實作具體分析)
- 🔧 Workspace 概念 (儲存量測歷史,MVP 用 CSV + 資料夾,未來改 SQLite)
- 🔧 多 SMU 通道 (架構支援但 MVP 只跑單通道)

### 4.3 後期擴充 (Phase 4-7+,MVP 之後)

- Tracer 模式 (連續即時 sweep)
- Quick Test (batch 跑多個 recipe)
- 第二台儀器 driver (E5270B 或 B2900) — 驗證抽象層
- 完整 Application Test 模板庫 (BVdss、Ron、Cgs/Cgd 等)
- Workspace 完整版 (SQLite + 比對 + Tag)
- Excel/Word 報告自動產出
- Troubleshooting analyzer (對接 Raytrex SOP)
- AI 輔助分析、雲端資料上傳

### 4.4 對外產品階段 (長期,MVP 驗證可行後 pivot)

- PyInstaller 打包 + Inno Setup installer
- Code signing
- 使用者手冊 + 教學影片
- License 盤點與商業授權 (PyQt5 → PySide6 或購買商用 license)
- 客戶版本控制 + 自動更新機制
- 客服流程

## 5. 明確排除 (Out of Scope)

| 項目 | 理由 |
|---|---|
| Keysight 4070/4080 WAT 平台 | 完全不同類別 (auto-prober + algo/PEL 平台),架構需求不相容,**未來另開專案** |
| Wafer-level auto-probing / prober 整合 | 屬 WAT 範疇 |
| C-V 量測 (CMU) 進階功能 | B1500A 的 MFCMU 模組支援後期再加,MVP 只做 SMU |
| WGFMU (B1530A) 控制 | 已有官方 Instrument Library,後期再評估整合 |
| Linux / macOS 支援 | Windows-only;儀器驅動生態本來就 Windows 為主 |
| Web UI / Cloud | MVP 純桌面;雲端是「Troubleshooting + AI」差異化後期延伸 |
| 取代 PathWave APAS / IC-CAP 進階建模 | 那是 SPICE model extraction 領域,EasyMeas 不碰 |

## 6. 成功標準

### 6.1 MVP (Phase 0-3 完成)
- [ ] CH 能用 EasyMeas 在 B1500A 上完成一次完整 IDVG sweep 並萃取 Vth,流程順暢無 crash
- [ ] 同一個 recipe YAML 檔不修改即可在 CLI 與 GUI 兩種模式跑出相同結果
- [ ] 中文 UI 切換無亂碼、所有按鈕/標籤均已翻譯
- [ ] 全部單元測試 pass (driver mock + recipe loader)

### 6.2 內部使用驗證 (Phase 5 完成,Raytrex 內部試用)
- [ ] 至少 1 位 Raytrex 工程師非 CH 能獨立用 EasyMeas 完成日常量測
- [ ] 跨儀器 (B1500A + E5270B 或 B2900) 同 recipe 跑通
- [ ] 收集到 ≥10 條真實使用回饋

### 6.3 對外產品候選 (Phase 6+ 完成後評估)
- [ ] 至少 1 個外部 friendly 客戶試用並回饋
- [ ] License 與打包流程完整
- [ ] 商業模式定案 (Raytrex 服務綁定 / 收費授權 / OSS)

## 7. 風險與假設

### 7.1 主要風險
- **License 風險**:PyQt5 GPL,對外發佈時若不開源,必須購買商用 license 或改用 PySide6 (LGPL,但 API 略不同)。MVP 用 PyQt5 開發加速,Phase 6 對外時可能需要 port。
- **抽象層設計**:跨儀器抽象介面難一次到位,Phase 5 才會真正驗證設計是否正確。需做好「Phase 5 可能要重構抽象層」的心理準備。
- **i18n 後補成本高**:若 MVP 沒從第一天 tr() 包字串,後期要回頭包極痛苦。已列入 MVP 強制。

### 7.2 主要假設
- CH 開發機器上的 Keysight VISA + B1500A 可用 (✅ 已驗證 VISA backend 完整安裝)
- CH 能投入週末/業餘時間穩定推進 (不假設全職投入)
- Raytrex 對「對外產品」方向長期支持 (若公司方向改變,專案可降級為內部工具)

## 8. 不在這份文件決定的事

以下交由 ARCHITECTURE.md 與後續 Phase 設計文件處理:
- 具體模組目錄結構與類別命名
- Driver 抽象介面方法簽章
- Recipe YAML 詳細欄位
- 套件版本鎖定 (已在環境準備說明中先列出)
- 商業模式 (授權 / 訂閱 / 服務綁定) — 留到 Phase 6 評估
