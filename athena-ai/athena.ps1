# Athena launcher.
#   athena            start chatting (clears a lock Athena set last session)
#   athena voice      start chatting by voice (press Enter, then speak)
#   athena hud        Athena's own interface: her emblem, voice and panels, in its own window
#                     (talks to the NUC's Athena when the NUC is on; "athena hud pc" = this PC's)
#   athena gui        OpenJarvis's standard chat window (only reachable from this PC)
#   athena brief      morning brief: weather, headlines, reminders, read aloud ("athena brief text" = no voice)
#   athena library    update the searchable library of your files (folders in library-folders.txt)
#   athena local      local-only mode ON: nothing goes to Claude/Gemini/Groq/OpenRouter
#   athena cloud      local-only mode OFF: the team is available again
#   athena status     show whether local-only mode is on
#   athena check      test which AIs on the team are connected
#   athena repair     reinstall the voice and PDF add-ons (needed after re-running the OpenJarvis installer)
#   athena nuc        chat with the NUC's Athena over the cable (after the NUC is set up)
#   athena export     copy your profile and memories into the Athena folder for the NUC
#   athena hands      Athena's hands on this PC: status | on | off (kill switch) | log
#   athena wish       add a line to your 7-day wish diary (athena wish "text", or a box asks)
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
    Start-Router
}

$routerCfg = Join-Path $home_ "router.json"
function Start-Router {
    # NUC only: the router picks the gaming PC's brain when it's on (see athena_router.py).
    if (-not (Test-Path $routerCfg)) { return }
    $port = (Get-Content $routerCfg -Raw | ConvertFrom-Json).listen_port
    if (-not $port) { $port = 11435 }
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) { return }
    $pyw = Join-Path $srcDir ".venv\Scripts\pythonw.exe"
    if (-not (Test-Path $pyw)) { $pyw = $py }
    Start-Process $pyw -ArgumentList "`"$(Join-Path $home_ 'athena_router.py')`"" -WindowStyle Hidden
    Start-Sleep -Seconds 2
}

function Get-BrainModel {
    $m = Select-String -Path (Join-Path $home_ "config.toml") -Pattern '^\s*default_model\s*=\s*"([^"]+)"' | Select-Object -First 1
    if ($m) { $m.Matches[0].Groups[1].Value } else { "" }
}

$jarvis = (Get-Command jarvis -ErrorAction SilentlyContinue).Source
if (-not $jarvis) { $jarvis = Join-Path $srcDir ".venv\Scripts\jarvis.exe" }

switch ($Command.ToLower()) {
    "local"   { Set-Content -Path $lock -Value "manual" -NoNewline; Show-Mode; return }
    "cloud"   { Remove-Item $lock -ErrorAction SilentlyContinue; Show-Mode; return }
    "status"  { Show-Mode; return }
    "hud"     {
        # 1. Her server (chat, tools, voice). The NUC's Athena when the NUC answers on the
        #    cable ("athena hud pc" forces this PC's own); otherwise this PC's, on :8000.
        $nucUser = if ($env:ATHENA_NUC_USER) { $env:ATHENA_NUC_USER } else { "athena" }
        $apiPort = 8000; $where = ""
        $useNuc = $Option -ne "pc" -and (Test-NetConnection 192.168.50.2 -Port 22 -InformationLevel Quiet -WarningAction SilentlyContinue)
        if ($useNuc) {
            Write-Host "Connecting to the NUC's Athena..." -ForegroundColor DarkGray
            $ErrorActionPreference = "Continue"
            & ssh -o BatchMode=yes -o ConnectTimeout=8 "$nucUser@192.168.50.2" "~/.local/bin/athena serve" 2>&1 | Out-Null
            $served = $LASTEXITCODE -eq 0
            $ErrorActionPreference = "Stop"
            if ($served) {
                # Tunnel 127.0.0.1:8001 here -> the NUC's server, which only listens on itself.
                if (-not (Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue)) {
                    Start-Process ssh -ArgumentList "-N", "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=yes",
                        "-o", "ServerAliveInterval=30", "-L", "8001:127.0.0.1:8000", "$nucUser@192.168.50.2" -WindowStyle Hidden
                }
                # 8002 -> the router's status-only port (11436), so the Brain chip shows which brain answered.
                if (-not (Get-NetTCPConnection -LocalPort 8002 -State Listen -ErrorAction SilentlyContinue)) {
                    Start-Process ssh -ArgumentList "-N", "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=yes",
                        "-o", "ServerAliveInterval=30", "-L", "8002:127.0.0.1:11436", "$nucUser@192.168.50.2" -WindowStyle Hidden
                }
                # 8003 -> the NUC listener's "listen once", so the HUD's mic button uses the NUC's mic.
                if (-not (Get-NetTCPConnection -LocalPort 8003 -State Listen -ErrorAction SilentlyContinue)) {
                    Start-Process ssh -ArgumentList "-N", "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=yes",
                        "-o", "ServerAliveInterval=30", "-L", "8003:127.0.0.1:8092", "$nucUser@192.168.50.2" -WindowStyle Hidden
                }
                $apiPort = 8001; $where = "nuc"
            } else { Write-Warning "The NUC's server didn't start; using this PC's Athena instead." }
        }
        if ($apiPort -eq 8000) {
            Start-Brain
            if (-not (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue)) {
                Write-Host "Starting Athena's server..." -ForegroundColor DarkGray
                $keyFile = Join-Path $home_ "server.key"
                if (Test-Path $keyFile) { $env:OPENJARVIS_API_KEY = (Get-Content $keyFile -Raw).Trim() }
                Start-Process $jarvis -ArgumentList "serve", "--host", "127.0.0.1", "--port", "8000" -WindowStyle Hidden
            }
        }
        # 2. The interface itself on 127.0.0.1:5174 (an address her server already trusts).
        $hudDir = Join-Path $home_ "hud"
        if (-not (Get-NetTCPConnection -LocalPort 5174 -State Listen -ErrorAction SilentlyContinue)) {
            Start-Process $py -ArgumentList "-m", "http.server", "5174", "--bind", "127.0.0.1", "--directory", "`"$hudDir`"" -WindowStyle Hidden
        }
        foreach ($i in 1..90) {
            if (Get-NetTCPConnection -LocalPort $apiPort -State Listen -ErrorAction SilentlyContinue) { break }
            Start-Sleep -Seconds 1
        }
        # 3. Open it as its own app window (Edge or Chrome), no browser toolbars. F11 = full screen.
        $url = "http://127.0.0.1:5174"
        if ($where) { $url += "/?api=http://127.0.0.1:$apiPort&where=$where&brain=http://127.0.0.1:8002&ear=http://127.0.0.1:8003" }
        # The server key travels in the #fragment: browsers never send it to any server,
        # and the HUD wipes it from the address at once.
        $keyFile = Join-Path $home_ "server.key"
        if (Test-Path $keyFile) { $url += "#key=" + [uri]::EscapeDataString((Get-Content $keyFile -Raw).Trim()) }
        $browser = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
                     "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
                     "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
                     "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
        if ($browser) { Start-Process $browser -ArgumentList "--app=$url", "--start-maximized" } else { Start-Process $url }
        Write-Host "Athena's interface is open. Press F11 in it for full screen." -ForegroundColor Cyan
        return
    }
    "nuc"     {
        $nucUser = if ($env:ATHENA_NUC_USER) { $env:ATHENA_NUC_USER } else { "athena" }
        & ssh -t "$nucUser@192.168.50.2" "~/.local/bin/athena $Option"
        return
    }
    "power"   {
        if (-not (Test-Path $routerCfg)) { Write-Host "Power mode is a NUC feature; this machine has no router.json."; return }
        & $py (Join-Path $home_ "athena_router.py") --status; return
    }
    "wish"    {
        # Quick capture for the 7-day wish diary: one line now, the details at end of day.
        #   athena wish "what's on today and will it rain"   (or no text: a small box asks)
        $diary = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "Athena Wish Diary.md"
        if (-not (Test-Path $diary)) {
            $template = Join-Path (Get-Content (Join-Path $home_ "source-folder.txt") -Raw).Trim() "diary\DIARY-TEMPLATE.md"
            Copy-Item $template $diary
        }
        $text = $Option
        if (-not $text) {
            Add-Type -AssemblyName Microsoft.VisualBasic
            $text = [Microsoft.VisualBasic.Interaction]::InputBox(
                "What do you wish you could ask or have done right now?`n(Just the wish. Add where/doing/worth at the end of the day.)",
                "Athena wish diary")
        }
        $text = ($text -replace '\|', '/' -replace '\r?\n', ' ').Trim()
        if (-not $text) { return }
        # Read and write as UTF-8 explicitly: Windows PowerShell's default would garble the
        # diary's dashes and quotes.
        $raw = [IO.File]::ReadAllText($diary, [Text.Encoding]::UTF8)
        if ($raw -notmatch '## Quick captures') {
            $raw = $raw.TrimEnd() + "`n`n## Quick captures (fill in the blanks at the end of the day)`n`n" +
                "| When | Where | Doing | Device in reach | I wished I could ask... | What would have helped | How | Urgency | Worth (1-5) |`n" +
                "|---|---|---|---|---|---|---|---|---|`n"
        }
        $row = "| $((Get-Date).ToString('ddd dd MMM, HH:mm')) |  |  | PC | $text |  |  |  |  |"
        [IO.File]::WriteAllText($diary, $raw.TrimEnd("`r", "`n") + "`n" + $row + "`n", (New-Object Text.UTF8Encoding $false))
        Write-Host "Noted: $text" -ForegroundColor Cyan
        return
    }
    "hands"   {
        # Athena's hands on this PC (athena_hands.py): on | off (kill switch) | log | status
        $off = Join-Path $home_ "HANDS_OFF"
        $handsLog = Join-Path $home_ "logs\hands.log"
        switch ($Option.ToLower()) {
            "off" { Set-Content $off "off"; Write-Host "Athena's hands are OFF: she can't look at or change this PC until 'athena hands on'." -ForegroundColor Yellow }
            "on"  {
                Remove-Item $off -ErrorAction SilentlyContinue
                if (-not (Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue)) {
                    $pyw = Join-Path $srcDir ".venv\Scripts\pythonw.exe"
                    Start-Process $pyw -ArgumentList "`"$(Join-Path $home_ 'athena_hands.py')`" --supervise"
                }
                Write-Host "Athena's hands are ON (changes still need your approval in a pop-up)." -ForegroundColor Cyan
            }
            "log" { if (Test-Path $handsLog) { Get-Content $handsLog -Tail 30 } else { "Nothing logged yet." } }
            default {
                $running = [bool](Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue)
                $state = if (Test-Path $off) { "OFF (kill switch)" } elseif ($running) { "ON" } else { "not running" }
                Write-Host "Athena's hands: $state.  Commands: athena hands on | off | log"
                Write-Host "Folders her scripts may change: $(Join-Path $home_ 'hands-folders.txt')"
            }
        }
        return
    }
    "standby" {
        Start-Brain
        $model = Get-BrainModel
        if ($model) {
            # keep_alive -1 = stay loaded until Ollama restarts, so replies never wait for loading.
            $body = @{ model = $model; keep_alive = -1 } | ConvertTo-Json
            try {
                $null = Invoke-RestMethod "http://127.0.0.1:11434/api/generate" -Method Post -Body $body -ContentType "application/json" -TimeoutSec 900
                Write-Host "Athena is on standby: brain '$model' loaded and kept in memory." -ForegroundColor Cyan
            } catch { Write-Warning "Couldn't preload the brain: $($_.Exception.Message)" }
        }
        return
    }
    "export"  {
        # install.ps1 records where the athena-ai project folder is.
        $srcFile = Join-Path $home_ "source-folder.txt"
        $srcFolder = if (Test-Path $srcFile) { (Get-Content $srcFile -Raw).Trim() } else { "" }
        if (-not $srcFolder -or -not (Test-Path $srcFolder)) {
            $srcFolder = Read-Host "Path of your athena-ai project folder (e.g. C:\Users\you\Athena\athena-ai)"
        }
        $dest = Join-Path $srcFolder "personal"
        New-Item -ItemType Directory -Force -Path $dest | Out-Null
        foreach ($f in "USER.md", "MEMORY.md") {
            $p = Join-Path $home_ $f
            if (Test-Path $p) { Copy-Item $p $dest -Force; Write-Host "Exported $f" }
        }
        Write-Host "Saved to $dest. The NUC installer will use these instead of the blank templates." -ForegroundColor Cyan
        return
    }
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
    default   {
        foreach ($line in (Get-Content $PSCommandPath | Select-Object -Skip 1)) {
            if (-not $line.StartsWith("#")) { break }
            $line.TrimStart("# ")
        }
        return
    }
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
