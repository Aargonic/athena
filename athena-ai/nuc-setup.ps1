# Sets up Athena on the NUC: her always-on home, with "power mode" that borrows the
# gaming PC's faster brain over the direct cable whenever the PC is on.
#
# Before running:
#   1. On the gaming PC: run `athena export` (copies your profile and memories into this
#      folder), then copy this whole athena-ai folder to the NUC (OneDrive or USB).
#   2. On both machines: run cable-setup.ps1 (as Administrator) - see the README.
#
# Then on the NUC, in a normal PowerShell window inside this folder:
#   powershell -ExecutionPolicy Bypass -File .\nuc-setup.ps1
#
# Safe to run again (for example after a RAM upgrade, to pick a bigger brain).

$ErrorActionPreference = "Stop"
$src = $PSScriptRoot
$oj  = if ($env:OPENJARVIS_HOME) { $env:OPENJARVIS_HOME } else { Join-Path $env:USERPROFILE ".openjarvis" }
$PC_MODEL = "qwen3.5:35b-a3b"   # the gaming PC's brain (used in power mode)

function Step($text) { Write-Host ""; Write-Host "==> $text" -ForegroundColor Cyan }
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}
function Ask-YesNo($q) { (Read-Host "$q [Y/n]") -notmatch '^[nN]' }
function Athena([string[]]$argsList) {
    # Call the athena command by full path: a fresh install may not be on PATH yet.
    $cmd = Join-Path $env:LOCALAPPDATA "OpenJarvis\bin\athena.cmd"
    if (-not (Test-Path $cmd)) { $cmd = Join-Path $env:USERPROFILE ".local\bin\athena.cmd" }
    & $cmd @argsList
}
function Ensure-Winget($id, $label, $extra = @()) {
    $listed = winget list --id $id -e --accept-source-agreements 2>$null | Select-String $id
    if ($listed) { Write-Host "$label is already installed"; return }
    Write-Host "Installing $label..."
    winget install --id $id -e --accept-package-agreements --accept-source-agreements @extra
    Refresh-Path
}

# ---------------------------------------------------------------- 1. OpenJarvis
Step "1/8  OpenJarvis (Athena's engine)"
Refresh-Path
if (-not (Get-Command jarvis -ErrorAction SilentlyContinue) -and
    -not (Test-Path (Join-Path $env:LOCALAPPDATA "OpenJarvis\src\.venv\Scripts\jarvis.exe"))) {
    Write-Host "OpenJarvis isn't installed yet. It needs: Python 3.13, Git, uv, Microsoft C++ build tools"
    Write-Host "(a multi-GB download) and Rust 1.89. This takes a while, mostly downloading."
    if (-not (Ask-YesNo "Install all of that now?")) { throw "Stopped. Install OpenJarvis, then run this again." }
    Ensure-Winget "Python.Python.3.13" "Python 3.13"
    Ensure-Winget "Git.Git" "Git"
    Ensure-Winget "astral-sh.uv" "uv"
    Ensure-Winget "Microsoft.VisualStudio.2022.BuildTools" "C++ build tools" @("--override",
        "--wait --quiet --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended")
    Ensure-Winget "Rustlang.Rustup" "Rust"
    Refresh-Path
    rustup toolchain install 1.89 --component rustfmt --component clippy
    Write-Host "Running the official OpenJarvis installer (answer N to analytics if you prefer)..."
    Invoke-RestMethod https://open-jarvis.github.io/OpenJarvis/install.ps1 | Invoke-Expression
    Refresh-Path
} else { Write-Host "OpenJarvis is installed" }

# ---------------------------------------------------------------- 2. Brain by RAM
Step "2/8  Choosing the NUC's own brain"
$ramGB = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
$model = if ($ramGB -ge 30) { "qwen3.5:35b-a3b" } else { "qwen3.5:9b" }
Write-Host "This NUC has $ramGB GB of RAM, so its own brain will be $model."
if ($ramGB -lt 30) { Write-Host "(After a RAM upgrade to 32 GB or more, run this script again to switch to qwen3.5:35b-a3b.)" }
$ollama = (Get-Command ollama -ErrorAction SilentlyContinue).Source
if (-not $ollama) { $ollama = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe" }
& $ollama pull $model

# ---------------------------------------------------------------- 3. Athena's files
Step "3/8  Installing Athena"
if (-not (Test-Path (Join-Path $src "personal\USER.md"))) {
    Write-Warning "No exported profile found (personal\USER.md). Athena will start with a blank profile."
    Write-Warning "To bring your profile over: run 'athena export' on the gaming PC and copy the folder again."
}
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $src "install.ps1")

# NUC-specific settings: its own brain, and talk to Ollama through the brain router.
$cfgPath = Join-Path $oj "config.toml"
$cfg = Get-Content $cfgPath -Raw
$cfg = $cfg -replace '(?m)^(\s*default_model\s*=\s*)"[^"]+"', "`$1`"$model`""
$cfg = $cfg -replace '(?ms)^(\[engine\.ollama\]\s*\r?\nhost\s*=\s*)"[^"]+"', '$1"http://127.0.0.1:11435"'
[IO.File]::WriteAllText($cfgPath, $cfg, (New-Object Text.UTF8Encoding $false))
Write-Host "Config: brain $model, talking to Ollama through the brain router (port 11435)"

# ---------------------------------------------------------------- 4. Power mode + wake
Step "4/8  Power mode (the gaming PC's brain over the cable)"
$routerPath = Join-Path $oj "router.json"
$existingMac = ""
if (Test-Path $routerPath) { $existingMac = (Get-Content $routerPath -Raw | ConvertFrom-Json).pc_mac }
Write-Host "To let Athena wake the gaming PC, enter the MAC address cable-setup.ps1 printed on the PC"
$mac = Read-Host "PC MAC address (e.g. 24-4B-FE-7C-D2-E4), or Enter to $(if ($existingMac) { "keep $existingMac" } else { 'skip' })"
if (-not $mac) { $mac = $existingMac }
$router = [ordered]@{
    listen_port = 11435
    local       = "http://127.0.0.1:11434"
    pc          = "http://192.168.50.1:11434"
    pc_model    = $PC_MODEL
    pc_mac      = $mac
}
[IO.File]::WriteAllText($routerPath, ($router | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))
Write-Host "Saved router.json"

# ---------------------------------------------------------------- 5. Voice + PDF
Step "5/8  Voice and PDF add-ons"
Athena @("repair")

# ---------------------------------------------------------------- 6. Claude Code
Step "6/8  Claude (through Claude Code, on your Claude plan)"
Refresh-Path
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
    if (Ask-YesNo "Install Claude Code (official installer from claude.ai)?") {
        Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression
        Refresh-Path
    }
}
Write-Host "If you haven't signed in on this NUC yet: open PowerShell, run 'claude', type /login, then /exit." -ForegroundColor Yellow

# ---------------------------------------------------------------- 7. Free API keys
Step "7/8  Free API keys (Gemini, Groq, OpenRouter)"
foreach ($v in "GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY") {
    if ([Environment]::GetEnvironmentVariable($v, "User")) { Write-Host "$v is already set"; continue }
    $sec = Read-Host "Paste your $v (Enter to skip)" -AsSecureString
    $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
    if ($plain) { [Environment]::SetEnvironmentVariable($v, $plain.Trim(), "User"); Write-Host "Saved $v" }
}

# ---------------------------------------------------------------- 8. Standby at login
Step "8/8  Always-on standby"
# Keep the brain in memory between chats, so replies never wait for it to load.
[Environment]::SetEnvironmentVariable("OLLAMA_KEEP_ALIVE", "-1", "User")
$startup = [Environment]::GetFolderPath("Startup")
$shell = New-Object -ComObject WScript.Shell
$lnk = $shell.CreateShortcut((Join-Path $startup "Athena standby.lnk"))
$lnk.TargetPath = Join-Path $env:WINDIR "System32\WindowsPowerShell\v1.0\powershell.exe"
$lnk.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$(Join-Path $oj 'athena.ps1')`" standby"
$lnk.WindowStyle = 7
$lnk.Save()
Write-Host "Athena will start on standby every time you sign in to this NUC."
Write-Host "Restarting Ollama so it keeps the brain loaded, then starting standby"
Write-Host "(loading the brain can take a few minutes)..."
$env:OLLAMA_KEEP_ALIVE = "-1"
Get-Process "ollama app", "ollama" -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 2
Athena @("standby")

Write-Host ""
Write-Host "Athena is set up on the NUC." -ForegroundColor Green
Write-Host "  athena          chat"
Write-Host "  athena power    is power mode (the gaming PC's brain) in use?"
Write-Host "  athena check    test her AI team"
Write-Host "Ask her 'is my gaming PC on?' or 'wake my gaming PC' to use the wake tool."
