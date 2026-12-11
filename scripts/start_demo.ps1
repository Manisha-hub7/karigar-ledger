# Starts the Karigar Ledger tool server and a Cloudflare quick tunnel, each in its own window,
# then prints the public URL. Run from the project folder:
#   powershell -ExecutionPolicy Bypass -File scripts\start_demo.ps1
# Close both windows to stop. A new run gives a NEW URL, so Lyzr's tool set must be re-added.

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$keyFile = Join-Path $root ".secrets\kl_api_key.txt"
if (-not (Test-Path $keyFile)) { Write-Error "Missing $keyFile"; exit 1 }

$log = Join-Path $root ".secrets\tunnel.log"
if (Test-Path $log) { Remove-Item $log }

$serverCmd = "Set-Location '$root'; `$env:KL_API_KEY = (Get-Content '.secrets\kl_api_key.txt' -Raw).Trim(); .\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $serverCmd -WindowStyle Normal

Start-Sleep -Seconds 3
$tunnelCmd = "Set-Location '$root'; .\tools\cloudflared.exe tunnel --no-autoupdate --url http://127.0.0.1:8000 2>&1 | Tee-Object -FilePath '$log'"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $tunnelCmd -WindowStyle Normal

Write-Host "Waiting for the tunnel URL..."
$url = $null
for ($i = 0; $i -lt 30 -and -not $url; $i++) {
    Start-Sleep -Seconds 1
    if (Test-Path $log) {
        $m = Select-String -Path $log -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' | Select-Object -First 1
        if ($m) { $url = $m.Matches[0].Value }
    }
}
if ($url) { Write-Host "Public URL: $url" } else { Write-Host "No URL yet; look in the tunnel window." }
