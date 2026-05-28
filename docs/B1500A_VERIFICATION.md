# B1500A 真機驗證 SOP

> 對應 Task #11:Phase 1 follow-up
> 預計耗時:**5 分鐘** (到機台後)

## 為什麼需要這步

Phase 1 完成的 `drivers/b1500a.py` 是依官方 FLEX command 手冊撰寫,但 B1500A 回 `XE` 後的 raw response 實際格式可能與手冊略有不同 (例如可能帶 status code prefix 如 `NAI`, `NHI`)。需要真機跑一次,看實際 response 才能校正 parser。

在這步完成前,Mock driver 完全可用、Phase 2 GUI 可平行開發,**不會被阻塞**。

## 安全性

腳本預設用極保守設定:
- Vgs 只 sweep `0V → 0.1V` 共 3 點
- Vds = 0V
- compliance = 1 mA

即使機台上沒接 DUT、或誤接其他元件,也不會傷儀器或 DUT。

## 操作步驟

### 1. 機台準備
- 開機 B1500A,等開機完成
- 確認連線方式至少一種通:
  - LAN 線接到電腦 (預期 IP `169.254.55.157` 或你機台的實際 IP)
  - 或 GPIB 線
  - 或 USB

### 2. 開 PowerShell 跑腳本
```powershell
cd C:\Users\Raytrex\20260521\easymeas
.\scripts\verify_b1500a.ps1
```

預設 resource 是 `TCPIP0::169.254.55.157::hislip0::INSTR` (LAN/HiSLIP)。
如果你的 B1500A 是 GPIB 或別的 IP,請傳參數:
```powershell
.\scripts\verify_b1500a.ps1 -Resource 'GPIB0::17::INSTR'
.\scripts\verify_b1500a.ps1 -Resource 'TCPIP0::192.168.1.50::hislip0::INSTR'
```

### 3. 結果回報
腳本會在專案根目錄產生 `verification_<時間戳>.log`,
**把這個 log 整檔貼回給 Claude 即可**,Claude 會:
- 確認 `*IDN?` 回應正確
- 看 raw response 格式
- 依此校正 `drivers/b1500a.py` 的 parser
- 重跑 Mock 測試確認沒回歸

## 預期結果

理想狀況:
- log 顯示 `已連線: Agilent Technologies,B1500A,<serial>,<firmware>` 之類
- sweep 跑完,CSV 內有 3 列、4 欄資料 (SMU1.V/I, SMU2.V/I)

可能問題與處理:
| 症狀 | 可能原因 | Claude 會做的事 |
|---|---|---|
| `VI_ERROR_CONN_LOST` | 儀器沒開機 / LAN 線沒接 | 請 CH 重檢硬體連線 |
| 連線 OK 但 sweep 卡住 | `MM 16` 指令可能要 `MM 1,...` 或 timing 設定 | 改 driver 指令序列 |
| 連線 OK,sweep 跑完但 CSV 內容奇怪 | response parser 對不上 raw format | Claude 看 raw bytes 重寫 parser |
| Step 1 list-resources 找不到儀器 | IO Libraries cache 過時 | 在 Keysight Connection Expert 重新探測 |

## 不需要做的事
- 不需要接 DUT (元件)
- 不需要事先做 NPLC / averaging 設定
- 不需要在 EasyEXPERT 內預設任何東西
