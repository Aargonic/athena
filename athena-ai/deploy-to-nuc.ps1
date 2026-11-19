# Sends Athena to the NUC (Ubuntu) and runs her setup there. Run on the gaming PC:
#
#   First time (NUC still plugged into your router; use the address the NUC shows at login):
#     powershell -ExecutionPolicy Bypass -File .\deploy-to-nuc.ps1 -Address 192.168.1.50
#   Later (NUC on the direct cable):
#     powershell -ExecutionPolicy Bypass -File .\deploy-to-nuc.ps1
#
# It: exports your profile and memories, sets up password-free SSH to the NUC, copies
# this athena-ai folder over, passes your free API keys and the PC's MAC address
# (for "wake my gaming PC"), then runs nuc-setup.sh on the NUC.

param(
    [string]$Address = "192.168.50.2",
    [string]$User = "athena"
)

# "Continue", not "Stop": in Windows PowerShell, anything ssh prints to stderr (even an
# expected "Permission denied" while checking for a key) would otherwise abort the script.
# Every ssh/scp call below checks $LASTEXITCODE instead.
$ErrorActionPreference = "Continue"
$src = $PSScriptRoot
$target = "$User@$Address"
$sshOpts = @("-o", "StrictHostKeyChecking=accept-new")

function Step($t) { Write-Host ""; Write-Host "==> $t" -ForegroundColor Cyan }
foreach ($tool in "ssh", "scp", "ssh-keygen") {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "$tool not found. Turn on Windows' OpenSSH Client: Settings > System > Optional features > OpenSSH Client."
    }
}

Step "1/5  Exporting your profile and memories"
$launcher = Join-Path $env:USERPROFILE ".openjarvis\athena.ps1"
if (Test-Path $launcher) { & powershell -NoProfile -ExecutionPolicy Bypass -File $launcher export }
else { Write-Warning "Athena isn't installed on this PC, so there's no profile to export. The NUC will start with a blank one." }

Step "2/5  Password-free SSH to the NUC ($target)"
$key = Join-Path $env:USERPROFILE ".ssh\id_ed25519"
if (-not (Test-Path $key)) {
    New-Item -ItemType Directory -Force -Path (Split-Path $key) | Out-Null
    # Through cmd: Windows PowerShell can't pass an empty argument to a program (-N '' is
    # dropped, and -N '""' becomes a passphrase of two quote marks).
    & cmd /c "ssh-keygen -q -t ed25519 -f `"$key`" -N `"`" -C athena-pc"
    if ($LASTEXITCODE -ne 0) { throw "Couldn't create an SSH key." }
    Write-Host "Created an SSH key for this PC"
}
& ssh @sshOpts -o BatchMode=yes -o ConnectTimeout=8 $target "true" 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Enter the NUC password you chose during the Ubuntu install (asked once):" -ForegroundColor Yellow
    Get-Content "$key.pub" | & ssh @sshOpts $target "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
    if ($LASTEXITCODE -ne 0) { throw "Couldn't connect to $target. Check the address, user name and password." }
    & ssh @sshOpts -o BatchMode=yes -o ConnectTimeout=8 $target "true" 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "The key was sent but password-free login still fails." }
}
Write-Host "SSH works without a password from now on" -ForegroundColor Green

Step "3/5  Copying Athena to the NUC"
& ssh @sshOpts $target "rm -rf ~/athena-ai"
if ($LASTEXITCODE -ne 0) { throw "Couldn't reach the NUC to copy Athena over." }
& scp @sshOpts -r -q $src "${target}:~/athena-ai"
if ($LASTEXITCODE -ne 0) { throw "Copy failed." }
# Windows line endings break Linux scripts; normalise them.
& ssh @sshOpts $target "sed -i 's/\r$//' ~/athena-ai/*.sh ~/athena-ai/*.py; rm -f ~/athena-ai/*.bak-*"
if ($LASTEXITCODE -ne 0) { throw "Couldn't fix line endings on the NUC." }
Write-Host "Copied" -ForegroundColor Green

Step "4/5  Passing your free API keys"
$lines = foreach ($v in "GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY") {
    $k = [Environment]::GetEnvironmentVariable($v, "User")
    if ($k) { "$v=$k" }
}
if ($lines) {
    ($lines -join "`n") + "`n" | & ssh @sshOpts $target "umask 077; mkdir -p ~/.config/athena; tr -d '\r' > ~/.config/athena/keys.env"
    if ($LASTEXITCODE -ne 0) { throw "Couldn't save the API keys on the NUC." }
    Write-Host "Sent $(@($lines).Count) key(s) over the encrypted SSH connection" -ForegroundColor Green
} else { Write-Host "No keys saved on this PC; the NUC setup will ask for them." }

# The hands token lets the NUC's Athena use her hands on this PC (athena_hands.py).
$handsToken = Join-Path $env:USERPROFILE ".openjarvis\hands.token"
if (Test-Path $handsToken) {
    (Get-Content $handsToken -Raw).Trim() + "`n" | & ssh @sshOpts $target "umask 077; mkdir -p ~/.config/athena; tr -d '\r' > ~/.config/athena/hands.token"
    if ($LASTEXITCODE -ne 0) { throw "Couldn't send the hands token to the NUC." }
    Write-Host "Sent the hands token" -ForegroundColor Green
}

# Athena's server key: the NUC's server requires it on every /v1 request.
$serverKey = Join-Path $env:USERPROFILE ".openjarvis\server.key"
if (Test-Path $serverKey) {
    (Get-Content $serverKey -Raw).Trim() + "`n" | & ssh @sshOpts $target "umask 077; mkdir -p ~/.config/athena; tr -d '\r' > ~/.config/athena/server.key"
    if ($LASTEXITCODE -ne 0) { throw "Couldn't send the server key to the NUC." }
    Write-Host "Sent the server key" -ForegroundColor Green
}

# The PC's cable MAC address lets Athena wake this PC.
$mac = ""
$cableIp = Get-NetIPAddress -IPAddress 192.168.50.1 -ErrorAction SilentlyContinue
if ($cableIp) { $mac = (Get-NetAdapter -InterfaceIndex $cableIp.InterfaceIndex).MacAddress }
if (-not $mac) { Write-Warning "This PC's cable isn't set up yet (run cable-setup.ps1 -Role PC), so 'wake my gaming PC' won't be configured. Deploy again later to add it." }

Step "5/5  Running the setup on the NUC (it will ask for the NUC password for sudo)"
& ssh @sshOpts -t $target "PC_MAC='$mac' bash ~/athena-ai/nuc-setup.sh"
# The setup ends by switching the NUC's network, which drops this connection; that's expected.
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "The connection ended (exit code $LASTEXITCODE). If the last lines above say the network is switching, that's expected." -ForegroundColor Yellow
}
