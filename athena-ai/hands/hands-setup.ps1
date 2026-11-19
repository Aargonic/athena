# Sets up the Windows-enforced limits for Athena's hands. Run in PowerShell AS ADMINISTRATOR:
#   powershell -ExecutionPolicy Bypass -File .\hands\hands-setup.ps1
# Safe to run again; run it again after you change hands-folders.txt.
#
# It:
#  1. creates a standard local account "athena-hands" (not an administrator, hidden from
#     the sign-in screen, random password that nobody ever sees: it's generated here,
#     handed to Task Scheduler and then discarded)
#  2. gives that account change rights ONLY on the folders in hands-folders.txt, and
#     denies it writing to C:\Users\Public
#  3. installs the runner in C:\ProgramData\AthenaHands with locked-down folders
#  4. runs the runner at boot as that account in session 0 (no access to your desktop)
#  5. blocks all network traffic from that account (Windows Firewall, outbound)
#  6. turns on Windows' own logging of what PowerShell runs (event 4104) and of new
#     processes with their command lines (event 4688), as independent evidence
# Undo everything with: .\hands\hands-setup.ps1 -Remove

param([switch]$Remove)
$ErrorActionPreference = 'Stop'

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw "Run this in PowerShell opened as Administrator." }

$account = 'athena-hands'
$root = 'C:\ProgramData\AthenaHands'
$task = 'Athena Hands Runner'
$me = [Security.Principal.WindowsIdentity]::GetCurrent().Name     # e.g. PC\sempa (the elevated you)
$userName = (Get-CimInstance Win32_ComputerSystem).UserName         # the signed-in user
if (-not $userName) { $userName = $me }
$userProfile = (Get-CimInstance Win32_UserProfile | Where-Object {
    $_.SID -eq (New-Object Security.Principal.NTAccount($userName)).Translate([Security.Principal.SecurityIdentifier]).Value }).LocalPath
$oj = Join-Path $userProfile '.openjarvis'
$foldersFile = Join-Path $oj 'hands-folders.txt'
$stateFile = Join-Path $root 'granted-folders.txt'
function Step($t) { Write-Host ""; Write-Host "==> $t" -ForegroundColor Cyan }

# Windows user rights (Local Security Policy) for one SID, through the LSA policy API
# (LsaAddAccountRights / LsaRemoveAccountRights), the same API the Local Security
# Policy console uses. Only the rights named are touched; nobody else's change.
Add-Type -TypeDefinition @"
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Security.Principal;
public static class AthenaLsa {
    [StructLayout(LayoutKind.Sequential)] struct LSA_UNICODE_STRING { public ushort Length; public ushort MaximumLength; public IntPtr Buffer; }
    [StructLayout(LayoutKind.Sequential)] struct LSA_OBJECT_ATTRIBUTES { public int Length; public IntPtr RootDirectory; public IntPtr ObjectName; public int Attributes; public IntPtr SecurityDescriptor; public IntPtr SecurityQualityOfService; }
    [DllImport("advapi32.dll")] static extern uint LsaOpenPolicy(IntPtr system, ref LSA_OBJECT_ATTRIBUTES attrs, int access, out IntPtr handle);
    [DllImport("advapi32.dll")] static extern uint LsaAddAccountRights(IntPtr handle, byte[] sid, LSA_UNICODE_STRING[] rights, int count);
    [DllImport("advapi32.dll")] static extern uint LsaRemoveAccountRights(IntPtr handle, byte[] sid, bool all, LSA_UNICODE_STRING[] rights, int count);
    [DllImport("advapi32.dll")] static extern uint LsaClose(IntPtr handle);
    [DllImport("advapi32.dll")] static extern int LsaNtStatusToWinError(uint status);
    public static void Set(string sidText, string right, bool add) {
        var attrs = new LSA_OBJECT_ATTRIBUTES(); attrs.Length = Marshal.SizeOf(typeof(LSA_OBJECT_ATTRIBUTES));
        IntPtr h;
        uint st = LsaOpenPolicy(IntPtr.Zero, ref attrs, 0x00000810 /* POLICY_CREATE_ACCOUNT | POLICY_LOOKUP_NAMES */, out h);
        if (st != 0) throw new Win32Exception(LsaNtStatusToWinError(st));
        var sid = new SecurityIdentifier(sidText); var bytes = new byte[sid.BinaryLength]; sid.GetBinaryForm(bytes, 0);
        var s = new LSA_UNICODE_STRING(); s.Buffer = Marshal.StringToHGlobalUni(right);
        s.Length = (ushort)(right.Length * 2); s.MaximumLength = (ushort)(right.Length * 2 + 2);
        try {
            st = add ? LsaAddAccountRights(h, bytes, new[] { s }, 1) : LsaRemoveAccountRights(h, bytes, false, new[] { s }, 1);
            if (st != 0 && !(st == 0xC0000034 && !add)) throw new Win32Exception(LsaNtStatusToWinError(st));
        } finally { Marshal.FreeHGlobal(s.Buffer); LsaClose(h); }
    }
}
"@
function Set-UserRights([string]$sid, [string[]]$rights, [switch]$Remove) {
    foreach ($right in $rights) { [AthenaLsa]::Set($sid, $right, -not $Remove) }
}
$deny = 'SeDenyInteractiveLogonRight', 'SeDenyRemoteInteractiveLogonRight', 'SeDenyNetworkLogonRight'

if ($Remove) {
    Step "Removing Athena's restricted runner"
    Unregister-ScheduledTask -TaskName $task -Confirm:$false -ErrorAction SilentlyContinue
    if (Test-Path $stateFile) {
        foreach ($f in Get-Content $stateFile) { if (Test-Path $f) { & icacls.exe $f /remove:g $account /T /C /Q | Out-Null } }
    }
    & icacls.exe 'C:\Users\Public' /remove:d $account /C /Q | Out-Null
    Get-NetFirewallRule -DisplayName 'Athena - Hands runner*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    $old = Get-LocalUser -Name $account -ErrorAction SilentlyContinue
    if ($old) { Set-UserRights $old.SID.Value (@('SeBatchLogonRight') + $deny) -Remove }
    Remove-LocalUser -Name $account -ErrorAction SilentlyContinue
    Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "Removed. (Windows logging settings were left on; they only record.)" -ForegroundColor Green
    return
}

Step "1/6  Restricted account '$account'"
Add-Type -AssemblyName System.Web -ErrorAction SilentlyContinue
$bytes = New-Object byte[] 36; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$plain = [Convert]::ToBase64String($bytes) + 'aA1!'
$pw = ConvertTo-SecureString $plain -AsPlainText -Force
if (Get-LocalUser -Name $account -ErrorAction SilentlyContinue) {
    Set-LocalUser -Name $account -Password $pw -PasswordNeverExpires $true -UserMayChangePassword $false
} else {
    New-LocalUser -Name $account -Password $pw -PasswordNeverExpires -UserMayNotChangePassword `
        -Description "Athena: runs approved scripts, limited rights" | Out-Null   # Windows max: 48 characters
}
foreach ($g in 'Administrators', 'Remote Desktop Users', 'Remote Management Users') {
    Remove-LocalGroupMember -Group $g -Member $account -ErrorAction SilentlyContinue
}
$hide = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\SpecialAccounts\UserList'
New-Item -Path $hide -Force | Out-Null
New-ItemProperty -Path $hide -Name $account -Value 0 -PropertyType DWord -Force | Out-Null
$sid = (New-Object Security.Principal.NTAccount($account)).Translate([Security.Principal.SecurityIdentifier]).Value
# It may run only as a background task ("log on as a batch job"), never sign in at the
# screen, over Remote Desktop or from the network.
Set-UserRights $sid (@('SeBatchLogonRight') + $deny)
Write-Host "Account ready (standard user, hidden from sign-in, background-task logon only, SID $sid)" -ForegroundColor Green

Step "2/6  File permissions: only the allowed folders"
if (-not (Test-Path $foldersFile)) { throw "$foldersFile not found. Start Athena's hands once (athena hands on) so it writes the default list." }
$wanted = Get-Content $foldersFile | ForEach-Object { $_.Trim() } | Where-Object { $_ -and -not $_.StartsWith('#') } |
    ForEach-Object { [Environment]::ExpandEnvironmentVariables($_) } | Where-Object { Test-Path $_ -PathType Container }
if (Test-Path $root) {
    # Re-inherit everything under the runner folder from it (repairs files an earlier run
    # left with no permissions at all), so we can read the previous state below.
    & takeown.exe /F $root /R /A /D Y | Out-Null
    & icacls.exe "$root\*" /reset /T /C /Q | Out-Null
}
$previous = if (Test-Path $stateFile) { Get-Content $stateFile } else { @() }
foreach ($f in $previous | Where-Object { $_ -notin $wanted }) {
    if (Test-Path $f) { & icacls.exe $f /remove:g $account /T /C /Q | Out-Null; Write-Host "  removed access: $f" }
}
foreach ($f in $wanted) {
    & icacls.exe $f /grant "${account}:(OI)(CI)M" /C /Q | Out-Null
    if ($LASTEXITCODE -ne 0) { Write-Warning "  couldn't grant access to $f" } else { Write-Host "  may change: $f" }
}
& icacls.exe 'C:\Users\Public' /deny "${account}:(OI)(CI)(W,D,DC)" /C /Q | Out-Null
Write-Host "  denied writing to C:\Users\Public"

Step "3/6  Runner in $root"
New-Item -ItemType Directory -Force -Path $root, "$root\queue", "$root\work", "$root\results" | Out-Null
# Lock the folder itself first (not recursively: files can't take folder-style rules),
# then make everything inside inherit from it, then add the three working folders' extras.
# Root and runner: admins full; the runner account and you may only read.
& icacls.exe $root /inheritance:r /grant:r 'SYSTEM:(OI)(CI)F' 'Administrators:(OI)(CI)F' "${account}:(OI)(CI)RX" "${userName}:(OI)(CI)RX" /C /Q | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Couldn't set permissions on $root" }
& icacls.exe "$root\*" /reset /T /C /Q | Out-Null
# queue: you drop jobs in, the runner picks them up (and deletes them)
& icacls.exe "$root\queue" /grant "${userName}:(OI)(CI)M" "${account}:(OI)(CI)M" /C /Q | Out-Null
# work: the runner's scratch space only
& icacls.exe "$root\work" /grant "${account}:(OI)(CI)M" /C /Q | Out-Null
# results: the runner writes, you read and clean up
& icacls.exe "$root\results" /grant "${account}:(OI)(CI)M" "${userName}:(OI)(CI)M" /C /Q | Out-Null
# Files are written after the permissions, so they simply inherit them.
Copy-Item (Join-Path $PSScriptRoot 'runner.ps1') "$root\runner.ps1" -Force
@{ user_home = $userProfile } | ConvertTo-Json | Set-Content "$root\runner.json" -Encoding UTF8
$wanted | Set-Content $stateFile -Encoding UTF8
Remove-Item "$root\results\runner-alive.json" -ErrorAction SilentlyContinue
Write-Host "Runner installed; it can't change its own code" -ForegroundColor Green

Step "4/6  Start the runner at boot, as '$account', in session 0"
# Stop any runner already going (re-registering the task doesn't stop a running copy).
Stop-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -match 'AthenaHands\\runner\.ps1' } |
    ForEach-Object { & taskkill.exe /PID $_.ProcessId /T /F | Out-Null }
Remove-Item "$root\queue\*", "$root\work\*", "$root\results\runner-alive.json" -Force -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName $task -Confirm:$false -ErrorAction SilentlyContinue
$action = New-ScheduledTaskAction -Execute "$env:WINDIR\System32\WindowsPowerShell\v1.0\powershell.exe" `
    -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$root\runner.ps1`""
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $task -Action $action -Trigger (New-ScheduledTaskTrigger -AtStartup) `
    -Settings $settings -User $account -Password $plain -RunLevel Limited `
    -Description "Athena's restricted runner (see athena-ai\docs\THREAT-MODEL.md)" | Out-Null
$plain = $null; $pw = $null; [GC]::Collect()   # the password is now only in Task Scheduler's store
Start-ScheduledTask -TaskName $task
Write-Host "Runner task registered and started (the password was never shown or saved)" -ForegroundColor Green

Step "5/6  No network for '$account'"
Get-NetFirewallRule -DisplayName 'Athena - Hands runner*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName 'Athena - Hands runner: no network' -Direction Outbound -Action Block `
    -LocalUser "D:(A;;CC;;;$sid)" -Profile Any | Out-Null
Write-Host "Outbound traffic from $account is blocked" -ForegroundColor Green

Step "6/6  Windows' own evidence logs"
$sbl = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging'
New-Item -Path $sbl -Force | Out-Null
New-ItemProperty -Path $sbl -Name EnableScriptBlockLogging -Value 1 -PropertyType DWord -Force | Out-Null
& auditpol.exe /set /subcategory:"{0CCE922B-69AE-11D9-BED3-505054503030}" /success:enable | Out-Null   # Process Creation
$pc = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System\Audit'
New-Item -Path $pc -Force | Out-Null
New-ItemProperty -Path $pc -Name ProcessCreationIncludeCmdLine_Enabled -Value 1 -PropertyType DWord -Force | Out-Null
Write-Host "PowerShell script-block logging (4104) and process creation logging (4688) are on" -ForegroundColor Green

Start-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue
$alive = "$root\results\runner-alive.json"
foreach ($i in 1..20) { if (Test-Path $alive) { break }; Start-Sleep -Seconds 1 }
Write-Host ""
$info = Get-ScheduledTaskInfo -TaskName $task -ErrorAction SilentlyContinue
if ($info) { Write-Host ("Task last result: 0x{0:X8} (0x00000000 or 0x00041301 = running fine)" -f $info.LastTaskResult) }
if (Test-Path $alive) {
    $a = Get-Content $alive -Raw | ConvertFrom-Json
    Write-Host "Runner is alive: running as $($a.user) in session $($a.session)." -ForegroundColor Green
} else {
    Write-Warning "The runner hasn't reported in yet. Check Task Scheduler > '$task' > History."
}
