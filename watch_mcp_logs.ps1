
# watch_mcp_logs.ps1 — Real-time MCP server log monitor
# Usage: .\watch_mcp_logs.ps1
# Shows live log output from the MCP server and FastAPI in the terminal.
# Press Ctrl+C to stop.

$logFile = "$PSScriptRoot\logs\app.log"

if (-not (Test-Path $logFile)) {
    Write-Host "[ERROR] Log file not found: $logFile" -ForegroundColor Red
    Write-Host "Start the app first: python app.py" -ForegroundColor Yellow
    exit 1
}

Write-Host "Watching MCP/API logs — press Ctrl+C to stop" -ForegroundColor Cyan
Write-Host "Log: $logFile" -ForegroundColor DarkGray
Write-Host ("-" * 70) -ForegroundColor DarkGray

Get-Content $logFile -Wait -Tail 20 | ForEach-Object {
    $line = $_
    if ($line -match "\[ERROR") {
        Write-Host $line -ForegroundColor Red
    } elseif ($line -match "\[WARNING") {
        Write-Host $line -ForegroundColor Yellow
    } elseif ($line -match "SEARCH called|STATUS called|Retrieved \d+") {
        Write-Host $line -ForegroundColor Green
    } elseif ($line -match "starting up|Server ready|Ready in") {
        Write-Host $line -ForegroundColor Cyan
    } elseif ($line -match "Loading embedding|loaded\.|BM25") {
        Write-Host $line -ForegroundColor Magenta
    } else {
        Write-Host $line -ForegroundColor Gray
    }
}
