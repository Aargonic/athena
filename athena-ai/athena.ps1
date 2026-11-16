# Athena launcher.
#   athena            start chatting (clears a lock Athena set last session)
#   athena voice      start chatting by voice (press Enter, then speak)
#   athena gui        chat in a browser window (only reachable from this PC)
#   athena brief      morning brief: weather, headlines, reminders, read aloud ("athena brief text" = no voice)
#   athena library    update the searchable library of your files (folders in library-folders.txt)
#   athena local      local-only mode ON: nothing goes to Claude/Gemini/Groq/OpenRouter
#   athena cloud      local-only mode OFF: the team is available again
#   athena status     show whether local-only mode is on
#   athena check      test which AIs on the team are connected
#   athena repair     reinstall the voice and PDF add-ons (needed after re-running the OpenJarvis installer)
# Set ATHENA_CTX to change her short-term memory size (default 32768 tokens).

param([string]$Command = "chat", [string]$Option = "")

$ErrorActionPreference = "Stop"
$home_ = if ($env:OPENJARVIS_HOME) { $env:OPENJARVIS_HOME } else { Join-Path $env:USERPROFILE ".openjarvis" }
$lock  = Join-Path $home_ "LOCAL_LOCK"
$ctx   = if ($env:ATHENA_CTX) { $env:ATHENA_CTX } else { "32768" }
$srcDir = Join-Path $env:LOCALAPPDATA "OpenJarvis\src"
$py    = Join-Path $srcDir ".venv\Scripts\python.exe"
# The voice add-on downloads a small language file on first use and needs to know
# which environment to put it in.
$env:VIRTUAL_ENV = Join-Path $srcDir ".venv"

function Show-Mode {
    if (Test-Path $lock) {
        $kind = (Get-Content $lock -Raw).Trim()
        $why = if ($kind -eq "manual") { "you turned it on" } else { "Athena turned it on when you asked to keep something local" }
        Write-Host "Local-only mode: ON ($why). Nothing is sent to the cloud. Turn off with: athena cloud" -ForegroundColor Yellow
    } else {
        Write-Host "Local-only mode: off. Athena can call Claude, Gemini, Groq and OpenRouter." -ForegroundColor Cyan
    }
}

function Start-Brain {
    # A lock Athena set herself lasts one session; a lock you set stays until `athena cloud`.
    if ((Test-Path $lock) -and ((Get-Content $lock -Raw).Trim() -eq "session")) { Remove-Item $lock }
    $ollama = (Get-Command ollama -ErrorAction SilentlyContinue).Source
    if (-not $ollama) { $ollama = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe" }
    try { $null = Invoke-WebRequest "http://127.0.0.1:11434" -UseBasicParsing -TimeoutSec 2 }
    catch {
        Write-Host "Starting Ollama..." -ForegroundColor DarkGray
        $app = Join-Path (Split-Path $ollama) "ollama app.exe"
        if (Test-Path $app) { Start-Process $app } else { Start-Process $ollama -ArgumentList "serve" -WindowStyle Hidden }
        foreach ($i in 1..30) {
            Start-Sleep -Seconds 1
            try { $null = Invoke-WebRequest "http://127.0.0.1:11434" -UseBasicParsing -TimeoutSec 2; break } catch { }
        }
    }
}

$jarvis = (Get-Command jarvis -ErrorAction SilentlyContinue).Source
if (-not $jarvis) { $jarvis = Join-Path $srcDir ".venv\Scripts\jarvis.exe" }

switch ($Command.ToLower()) {
    "local"   { Set-Content -Path $lock -Value "manual" -NoNewline; Show-Mode; return }
    "cloud"   { Remove-Item $lock -ErrorAction SilentlyContinue; Show-Mode; return }
    "status"  { Show-Mode; return }
    "check"   { & uv run --script (Join-Path $home_ "ai_team.py") --check; return }
    "library" { & $py (Join-Path $home_ "athena_library.py"); return }
    "brief"   { Start-Brain; & $py (Join-Path $home_ "athena_brief.py") $Option; return }
    "gui"     {
        Start-Brain
        Write-Host "Opening Athena in your browser (first start can take a minute). Ctrl+C here to stop." -ForegroundColor Cyan
        & $jarvis gui; return
    }
    "repair"  {
        Write-Host "Reinstalling the voice add-on..." -ForegroundColor Cyan
        Push-Location $srcDir
        try { & uv sync --extra desktop --group desktop-native --extra voice --extra memory-pdf } finally { Pop-Location }
        Write-Host "Done. Try: athena voice" -ForegroundColor Cyan; return
    }
    "chat"    { }
    "voice"   { }
    default   { Get-Content $PSCommandPath -TotalCount 12 | Select-Object -Skip 1 | ForEach-Object { $_.TrimStart("# ") }; return }
}

Start-Brain
Write-Host ""
Write-Host "  ATHENA  //  online" -ForegroundColor Cyan
Show-Mode
if ($Command -eq "voice") {
    Write-Host "  Voice mode: press Enter, speak, then pause. Ctrl+C to exit." -ForegroundColor DarkGray
    Write-Host ""
    & $jarvis chat --num-ctx $ctx --voice
} else {
    Write-Host "  Type your message. Ctrl+C to exit." -ForegroundColor DarkGray
    Write-Host ""
    & $jarvis chat --num-ctx $ctx
}
