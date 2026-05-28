# B1500A 真機驗證一鍵腳本
#
# 用途:在 B1500A 開機 + LAN/GPIB/USB 連線 OK 後,跑此腳本一次,
#       會把所有過程 + raw response 寫到 verification_<timestamp>.log,
#       請把這個 log 整檔貼回給 Claude,Claude 會依此校正 driver parser。
#
# 用法 (在專案根目錄執行):
#   .\scripts\verify_b1500a.ps1
#   .\scripts\verify_b1500a.ps1 -Resource 'GPIB0::17::INSTR'
#
# 安全性:預設只 sweep Vgs 0→0.1V (3 點)、Vds=0V、compliance=1mA,
#         即使機台上沒接元件或誤接也不會傷儀器/DUT。

param(
    [string]$Resource = 'TCPIP0::169.254.55.157::hislip0::INSTR'
)

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$venv = Join-Path $root 'easymeas-env\Scripts\python.exe'
$ts   = Get-Date -Format 'yyyyMMdd_HHmmss'
$log  = Join-Path $root "verification_$ts.log"
$csv  = Join-Path $root "verification_$ts.csv"

if (-not (Test-Path $venv)) {
    Write-Host "ERROR: venv python not found at $venv" -ForegroundColor Red
    Write-Host "請先在專案根目錄建好 venv (見 README)"
    exit 1
}

function Log {
    param([string]$Line)
    $Line | Tee-Object -FilePath $log -Append | Out-Null
    Write-Host $Line
}

Log "===== EasyMeas B1500A verification ====="
Log "timestamp : $ts"
Log "resource  : $Resource"
Log "log file  : $log"
Log "csv file  : $csv"
Log ""

Log "=== Step 1: list-resources (VISA 上可見的所有儀器) ==="
& $venv -m easymeas list-resources 2>&1 | Tee-Object -FilePath $log -Append
Log ""

Log "=== Step 2: safe minimal B1500A sweep ==="
Log "  Vgs 0->0.1V, 3 points, Vds=0V, compliance=1mA"
Log "  (極保守設定,即使機台無 DUT 也不傷儀器)"
Log ""

& $venv -m easymeas sweep `
    --driver B1500A `
    --resource $Resource `
    --vg-start 0 --vg-stop 0.1 --points 3 `
    --vd 0 --gate-compliance 0.001 --drain-compliance 0.001 `
    -o $csv 2>&1 | Tee-Object -FilePath $log -Append

Log ""
Log "=== Step 3: generated CSV (if any) ==="
if (Test-Path $csv) {
    Get-Content $csv | Tee-Object -FilePath $log -Append
} else {
    Log "(CSV not generated — sweep failed; see error above)"
}

Log ""
Log "===== 驗證結束 ====="
Write-Host ""
Write-Host "請把這個檔案的完整內容貼給 Claude:" -ForegroundColor Yellow
Write-Host "  $log" -ForegroundColor Cyan
Write-Host ""
Write-Host "Claude 會依 raw response 格式校正 drivers/b1500a.py 的 parser。"
