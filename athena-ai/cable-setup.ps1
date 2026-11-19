# Sets up the direct Ethernet cable between the gaming PC and the NUC.
# Run it once on EACH machine, in PowerShell opened as Administrator, with the cable plugged in:
#
#   On the gaming PC:  powershell -ExecutionPolicy Bypass -File .\cable-setup.ps1 -Role PC
#   On the NUC:        powershell -ExecutionPolicy Bypass -File .\cable-setup.ps1 -Role NUC
#
# What it does
#   Both:  gives the cable a fixed address (PC 192.168.50.1, NUC 192.168.50.2) with no
#          gateway, so internet stays on Wi-Fi; marks the cable network Private so
#          Mouse Without Borders and Athena can use it.
#   PC:    lets ONLY the NUC (192.168.50.2) reach Ollama on port 11434, blocks every other
#          device; makes Ollama listen beyond this PC; turns on wake-from-network on the
#          Ethernet port; prints the MAC address the NUC needs to wake this PC.

param([Parameter(Mandatory)][ValidateSet("PC", "NUC")][string]$Role)

$ErrorActionPreference = "Stop"
$me    = if ($Role -eq "PC") { "192.168.50.1" } else { "192.168.50.2" }
$other = if ($Role -eq "PC") { "192.168.50.2" } else { "192.168.50.1" }

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw "Please run this in PowerShell opened as Administrator (right-click > Run as administrator)." }

# --- Find the cable's adapter: a wired Ethernet port that isn't the internet connection.
$wired = Get-NetAdapter -Physical | Where-Object { $_.MediaType -eq "802.3" -and $_.InterfaceDescription -notmatch "Virtual|Bluetooth" }
$withInternet = (Get-NetRoute -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue).InterfaceIndex
$candidates = @($wired | Where-Object { $_.ifIndex -notin $withInternet })
if ($candidates.Count -eq 0) { throw "No free wired Ethernet port found. Is the cable plugged into an Ethernet port that isn't used for internet?" }
if ($candidates.Count -gt 1) {
    Write-Host "Several Ethernet ports found:"
    for ($i = 0; $i -lt $candidates.Count; $i++) { Write-Host "  [$i] $($candidates[$i].Name) - $($candidates[$i].InterfaceDescription) ($($candidates[$i].Status))" }
    $nic = $candidates[[int](Read-Host "Which one is the cable to the other machine? Enter the number")]
} else { $nic = $candidates[0] }
Write-Host "Using '$($nic.Name)' ($($nic.InterfaceDescription)) for the cable." -ForegroundColor Cyan

# --- Fixed address, no gateway, no DNS (internet stays on the other connection).
# netsh works whether or not the cable is plugged in yet; New-NetIPAddress fails on a
# disconnected port that still has DHCP on in its saved settings ("Inconsistent parameters").
$out = & netsh interface ipv4 set address name="$($nic.Name)" source=static address=$me mask=255.255.255.0 gateway=none 2>&1
if ($LASTEXITCODE -ne 0) { throw "Couldn't set the cable address: $out" }
Write-Host "Cable address set to $me" -ForegroundColor Green

# --- Private network profile (needs the link up; it can take a few seconds to appear).
$profileSet = $false
foreach ($i in 1..15) {
    $p = Get-NetConnectionProfile -InterfaceIndex $nic.ifIndex -ErrorAction SilentlyContinue
    if ($p) { Set-NetConnectionProfile -InterfaceIndex $nic.ifIndex -NetworkCategory Private; $profileSet = $true; break }
    Start-Sleep -Seconds 1
}
if ($profileSet) { Write-Host "Cable network marked Private" -ForegroundColor Green }
else { Write-Warning "Couldn't mark the cable network Private (is the other machine on and the cable plugged in?). Run this script again once it is." }

if ($Role -eq "PC") {
    # --- Ollama: reachable from the NUC only.
    Get-NetFirewallRule -DisplayName "Athena - Ollama*" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName "Athena - Ollama from NUC" -Direction Inbound -Action Allow `
        -Protocol TCP -LocalPort 11434 -RemoteAddress $other -InterfaceAlias $nic.Name -Profile Any | Out-Null
    # Block rules beat allow rules, so even if Windows later offers to "allow Ollama",
    # nothing except the NUC can reach it.
    # Windows rejects 0.0.0.0 in rule addresses, so the ranges start at .1. No IPv6 rule:
    # OLLAMA_HOST=0.0.0.0 listens on IPv4 only.
    $blockSets = @(
        , @("0.0.0.1-192.168.50.1", "192.168.50.3-255.255.255.254")
    )
    $blocked = 0
    foreach ($set in $blockSets) {
        try {
            New-NetFirewallRule -DisplayName "Athena - Ollama block others" -Direction Inbound -Action Block `
                -Protocol TCP -LocalPort 11434 -RemoteAddress $set -ErrorAction Stop | Out-Null
            $blocked++
        } catch { Write-Warning "Couldn't add one of the block rules ($($set -join ', ')): $($_.Exception.Message)" }
    }
    if ($blocked -eq $blockSets.Count) { Write-Host "Firewall: only the NUC ($other) can reach Ollama" -ForegroundColor Green }
    else { Write-Host "Firewall: the NUC is allowed; Windows' default still blocks other devices unless you allow Ollama yourself." -ForegroundColor Yellow }

    # Athena's hands (athena_hands.py): only the NUC, only over the cable.
    Get-NetFirewallRule -DisplayName "Athena - Hands*" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName "Athena - Hands from NUC" -Direction Inbound -Action Allow `
        -Protocol TCP -LocalPort 8765 -RemoteAddress $other -InterfaceAlias $nic.Name -Profile Any | Out-Null
    Write-Host "Firewall: only the NUC can reach Athena's hands (port 8765)" -ForegroundColor Green

    [Environment]::SetEnvironmentVariable("OLLAMA_HOST", "0.0.0.0:11434", "User")
    Write-Host "Ollama will now accept connections from the cable (after it restarts)" -ForegroundColor Green
    Get-Process "ollama app", "ollama" -ErrorAction SilentlyContinue | Stop-Process -Force
    $ollamaApp = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama app.exe"
    if (Test-Path $ollamaApp) {
        # Through Explorer, so Ollama runs as you, not as administrator (this window is
        # elevated), and picks up your saved settings (OLLAMA_* user variables).
        Start-Process explorer.exe -ArgumentList "`"$ollamaApp`""
        Write-Host "Ollama restarted" -ForegroundColor Green
    }

    # --- Wake-on-LAN on the cable port (the BIOS setting must also be on).
    try {
        Set-NetAdapterPowerManagement -Name $nic.Name -WakeOnMagicPacket Enabled -ErrorAction Stop
        Write-Host "Wake-on-LAN enabled on '$($nic.Name)'" -ForegroundColor Green
    } catch { Write-Warning "Couldn't enable Wake-on-LAN in Windows for this port: $($_.Exception.Message)" }
    Write-Host ""
    Write-Host "This PC's cable MAC address (the NUC setup will ask for it):  $($nic.MacAddress)" -ForegroundColor Yellow
    Write-Host "For waking from sleep/off to work, also enable 'Wake on LAN' / 'Power On By PCI-E' in your BIOS."
}

Write-Host ""
if ($Role -eq "NUC") {
    Write-Host "Testing the cable: can the NUC reach the PC's brain?"
    $t = Test-NetConnection $other -Port 11434 -WarningAction SilentlyContinue
    if ($t.TcpTestSucceeded) { Write-Host "Yes - the PC's Ollama answers at ${other}:11434. Power mode will work." -ForegroundColor Green }
    else { Write-Host "Not yet. Make sure the PC is on, cable-setup.ps1 -Role PC has been run there, and Ollama is running on it." -ForegroundColor Yellow }
} else {
    Write-Host "Done on the PC. Now run this script on the NUC with -Role NUC." -ForegroundColor Cyan
}
