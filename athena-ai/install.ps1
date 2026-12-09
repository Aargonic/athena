# Installs the Athena persona and her AI Team (your Claude via Claude Code, plus free Gemini, Groq, OpenRouter) into OpenJarvis.
# Run after OpenJarvis itself is installed:  powershell -ExecutionPolicy Bypass -File .\install.ps1
# Existing files are backed up with a .bak-<timestamp> suffix, never deleted.

$ErrorActionPreference = "Stop"
$src  = $PSScriptRoot
$dest = if ($env:OPENJARVIS_HOME) { $env:OPENJARVIS_HOME } else { Join-Path $env:USERPROFILE ".openjarvis" }
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"

New-Item -ItemType Directory -Force -Path $dest | Out-Null

function Install-File($name, $content = $null) {
    $target = Join-Path $dest $name
    if (Test-Path $target) {
        # Keep the user's own memory/profile if they've already started using Athena.
        if ($name -in "USER.md", "MEMORY.md") { Write-Host "Keeping existing $name"; return }
        Copy-Item $target "$target.bak-$stamp"
        Write-Host "Backed up $name -> $name.bak-$stamp"
    }
    if ($null -ne $content) {
        [IO.File]::WriteAllText($target, $content, (New-Object Text.UTF8Encoding $false))
    } else {
        # A profile exported from another machine (`athena export`) beats the blank template.
        $personal = Join-Path $src "personal\$name"
        $from = if (Test-Path $personal) { $personal } else { Join-Path $src $name }
        Copy-Item $from $target
    }
    Write-Host "Installed $name"
}

# Each machine keeps its own brain and engine address (the NUC uses its own model and
# talks to Ollama through the brain router), even when this installer is re-run.
$cfgPath = Join-Path $dest "config.toml"
$keepModel = $null; $keepHost = $null
if (Test-Path $cfgPath) {
    $old = Get-Content $cfgPath -Raw
    if ($old -match '(?m)^\s*default_model\s*=\s*"([^"]+)"') { $keepModel = $Matches[1] }
    # Only the NUC's router address is machine-specific; anything else takes the new default.
    if ($old -match '(?ms)^\[engine\.ollama\]\s*\r?\nhost\s*=\s*"([^"]+:11435)"') { $keepHost = $Matches[1] }
}

foreach ($name in "config.toml", "SOUL.md", "USER.md", "MEMORY.md", "ai_team.py", "athena.ps1",
                  "athena_library.py", "athena_brief.py", "athena_router.py", "athena_app.pyw",
                  "athena_hands.py", "athena_files.py", "athena_link.py", "athena_speaker.pyw") { Install-File $name }

$cfg = Get-Content $cfgPath -Raw
if ($keepModel) { $cfg = $cfg -replace '(?m)^(\s*default_model\s*=\s*)"[^"]+"', "`$1`"$keepModel`"" }
if ($keepHost)  { $cfg = $cfg -replace '(?ms)^(\[engine\.ollama\]\s*\r?\nhost\s*=\s*)"[^"]+"', "`$1`"$keepHost`"" }
[IO.File]::WriteAllText($cfgPath, $cfg, (New-Object Text.UTF8Encoding $false))
if ($keepModel) { Write-Host "Kept this machine's brain: $keepModel" }

# Athena's interface (athena hud).
$hudDest = Join-Path $dest "hud"
New-Item -ItemType Directory -Force -Path $hudDest | Out-Null
Copy-Item (Join-Path $src "hud\*") $hudDest -Recurse -Force
Write-Host "Installed hud (Athena's interface)"

# Remember where this project folder is (used by `athena export`).
[IO.File]::WriteAllText((Join-Path $dest "source-folder.txt"), $src, (New-Object Text.UTF8Encoding $false))

# Library folders: what `athena library` indexes. Written once; after that it's yours to edit.
$libList = Join-Path $dest "library-folders.txt"
if (-not (Test-Path $libList)) {
    $lines = @(
        "# Folders Athena's library indexes (run: athena library). One full path per line.",
        "# 'skip: <folder name>' leaves out subfolders with that name (app data, not your files).",
        [Environment]::GetFolderPath("MyDocuments"),
        [Environment]::GetFolderPath("Desktop"),
        (Split-Path $src),
        "skip: Image-Line",
        "skip: Rainmeter",
        "skip: Black Desert",
        "skip: Avalanche Studios",
        "skip: My Games"
    )
    [IO.File]::WriteAllLines($libList, $lines, (New-Object Text.UTF8Encoding $false))
    Write-Host "Installed library-folders.txt"
} else { Write-Host "Keeping existing library-folders.txt" }

# Folders Claude may use. Written once; after that it's yours to edit.
$folders = Join-Path $dest "claude-folders.txt"
if (-not (Test-Path $folders)) {
    $lines = @(
        "# Folders Claude may read (and edit when you allow it). One full path per line.",
        "# Subfolders are included. AthenaWork is always allowed.",
        (Split-Path $src),
        [Environment]::GetFolderPath("MyDocuments"),
        [Environment]::GetFolderPath("Desktop")
    )
    [IO.File]::WriteAllLines($folders, $lines, (New-Object Text.UTF8Encoding $false))
    Write-Host "Installed claude-folders.txt"
} else { Write-Host "Keeping existing claude-folders.txt" }

# `athena` command: a small .cmd next to OpenJarvis's own `jarvis` command (already on PATH).
$binDir = Join-Path $env:LOCALAPPDATA "OpenJarvis\bin"
if (-not (Test-Path $binDir)) { $binDir = Join-Path $env:USERPROFILE ".local\bin" }
New-Item -ItemType Directory -Force -Path $binDir | Out-Null
$cmd = "@powershell -NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $dest 'athena.ps1')`" %*"
Set-Content -Path (Join-Path $binDir "athena.cmd") -Value $cmd -Encoding ASCII
Write-Host "Installed the athena command in $binDir"

# The Athena desktop app (athena_app.pyw): her interface in its own window. It needs
# pywebview (a native window around Windows' built-in WebView2) in OpenJarvis's Python.
$venvScripts = Join-Path $env:LOCALAPPDATA "OpenJarvis\src\.venv\Scripts"
$pyw = Join-Path $venvScripts "pythonw.exe"
if (Test-Path $pyw) {
    & uv pip install --python (Join-Path $venvScripts "python.exe") -q pywebview
    if ($LASTEXITCODE -ne 0) { Write-Warning "Couldn't install pywebview; the Athena app won't open. Use 'athena hud' instead." }
}

# Desktop and Start menu shortcuts open the app.
$shell = New-Object -ComObject WScript.Shell
$startMenu = Join-Path ([Environment]::GetFolderPath("Programs")) "Athena.lnk"
foreach ($path in (Join-Path ([Environment]::GetFolderPath("Desktop")) "Athena.lnk"), $startMenu) {
    $lnk = $shell.CreateShortcut($path)
    $lnk.TargetPath = $pyw
    $lnk.Arguments = "`"$(Join-Path $dest 'athena_app.pyw')`""
    $lnk.WorkingDirectory = $dest
    $lnk.IconLocation = "$(Join-Path $hudDest 'athena.ico'),0"
    $lnk.Description = "Athena"
    $lnk.Save()
}
Write-Host "Added Athena app shortcuts to your desktop and Start menu"
# Athena's voice on this PC's speakers for things said to the NUC's mic (athena_speaker.pyw), from logon.
$lnk = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Startup")) "Athena Speaker.lnk"))
$lnk.TargetPath = $pyw
$lnk.Arguments = "`"$(Join-Path $dest 'athena_speaker.pyw')`""
$lnk.WorkingDirectory = $dest
$lnk.Description = "Athena's voice on this PC's speakers"
$lnk.Save()
Write-Host "Athena Speaker starts at logon (Startup folder)"
$lnk = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "Athena Wish.lnk"))
$lnk.TargetPath = Join-Path $env:WINDIR "System32\WindowsPowerShell\v1.0\powershell.exe"
$lnk.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$(Join-Path $dest 'athena.ps1')`" wish"
$lnk.IconLocation = "$(Join-Path $hudDest 'athena.ico'),0"
$lnk.Description = "Add a line to your Athena wish diary"
$lnk.Save()

# Athena's hands (athena_hands.py): a secret token shared with the NUC, and a Startup
# shortcut so the service runs whenever you sign in. deploy-to-nuc.ps1 copies the token.
$tokenFile = Join-Path $dest "hands.token"
if (-not (Test-Path $tokenFile)) {
    $bytes = New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    [IO.File]::WriteAllText($tokenFile, (-join ($bytes | ForEach-Object { $_.ToString("x2") })))
    Write-Host "Created the hands token"
}
# Athena's server key: every /v1 request to her server must carry it. Owner-only file;
# deploy-to-nuc.ps1 copies it to the NUC.
$serverKey = Join-Path $dest "server.key"
if (-not (Test-Path $serverKey)) {
    $bytes = New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    [IO.File]::WriteAllText($serverKey, "oj_sk_" + [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_'))
    Write-Host "Created Athena's server key"
}
$startup = Join-Path ([Environment]::GetFolderPath("Startup")) "Athena Hands.lnk"
$lnk = $shell.CreateShortcut($startup)
$lnk.TargetPath = $pyw
$lnk.Arguments = "`"$(Join-Path $dest 'athena_hands.py')`" --supervise"   # restarted within seconds if it crashes
$lnk.WorkingDirectory = $dest
$lnk.Description = "Athena's hands (lets the NUC's Athena act on this PC, with your approval)"
$lnk.Save()
Write-Host "Athena's hands start at sign-in (Startup folder). Kill switch: athena hands off"

# MCP server entry: OpenJarvis launches ai_team.py with uv, which fetches its dependencies.
$uv = Get-Command uv -ErrorAction SilentlyContinue
$uvPath = if ($uv) { $uv.Source } else { "uv" }
if (-not $uv) { Write-Warning "uv not found on PATH - install OpenJarvis first, or the AI Team tools won't start." }
$servers = @(@{ name = "ai-team"; command = $uvPath; args = @("run", "--script", (Join-Path $dest "ai_team.py")) })
Install-File "mcp-servers.json" (ConvertTo-Json -InputObject $servers -Depth 4)

Write-Host ""
Write-Host "Athena installed in $dest"
Write-Host "Next:"
Write-Host "  1. Edit $dest\USER.md (set your callsign)"
Write-Host "  2. Set API keys for the AIs you want (see README), then open a NEW PowerShell window"
Write-Host "  3. Check the team:  athena check"
Write-Host "  4. Start her:       the Athena app (desktop / Start menu), or 'athena' to chat in PowerShell"
