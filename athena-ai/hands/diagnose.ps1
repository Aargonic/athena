# Read-only check of Athena's restricted runner. Run as Administrator:
#   powershell -ExecutionPolicy Bypass -File .\hands\diagnose.ps1
# Writes what it finds to %TEMP%\athena-hands-diag.txt (and the screen). Changes nothing.

$out = Join-Path $env:TEMP 'athena-hands-diag.txt'
& {
    "== task"
    Get-ScheduledTask -TaskName 'Athena Hands Runner' -ErrorAction SilentlyContinue |
        Select-Object TaskName, State, @{n='RunAs';e={$_.Principal.UserId}}, @{n='LogonType';e={$_.Principal.LogonType}} | Format-List | Out-String
    Get-ScheduledTaskInfo -TaskName 'Athena Hands Runner' -ErrorAction SilentlyContinue |
        Select-Object LastRunTime, @{n='LastTaskResult';e={'0x{0:X8}' -f $_.LastTaskResult}}, NumberOfMissedRuns | Format-List | Out-String
    "== task scheduler events (last 10 for this task)"
    Get-WinEvent -LogName 'Microsoft-Windows-TaskScheduler/Operational' -MaxEvents 300 -ErrorAction SilentlyContinue |
        Where-Object { $_.Message -match 'Athena Hands Runner' } | Select-Object -First 10 |
        ForEach-Object { "$($_.TimeCreated)  id=$($_.Id)  $(($_.Message -split "`n")[0])" }
    "== batch logon right (secedit export)"
    $tmp = Join-Path $env:TEMP 'athena-secpol.inf'
    secedit /export /cfg $tmp /areas USER_RIGHTS | Out-Null
    (Get-Content $tmp | Select-String 'SeBatchLogonRight|SeDenyBatchLogonRight') -join "`n"
    Remove-Item $tmp -ErrorAction SilentlyContinue
    "athena-hands SID: " + (New-Object Security.Principal.NTAccount('athena-hands')).Translate([Security.Principal.SecurityIdentifier]).Value
    "== runner processes"
    Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object CommandLine -match 'runner.ps1' |
        ForEach-Object { "pid $($_.ProcessId) session $($_.SessionId)" }
    "== results folder"
    Get-ChildItem 'C:\ProgramData\AthenaHands\results' | ForEach-Object Name
    "== folder permissions"
    icacls 'C:\ProgramData\AthenaHands\results'
} *>&1 | Tee-Object -FilePath $out
Write-Host "`nSaved to $out" -ForegroundColor Cyan
