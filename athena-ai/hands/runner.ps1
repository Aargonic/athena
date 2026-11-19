# Athena's restricted runner. Runs as the standard account "athena-hands" in session 0
# (a scheduled task started at boot), so it has no access to your desktop, keyboard,
# screen or clipboard. Its file permissions (set by hands-setup.ps1) let it change only
# the folders in hands-folders.txt, and a firewall rule gives it no network.
#
# It picks up jobs that athena_hands.py (running as you) drops into queue\, runs each
# script in a fresh PowerShell, and writes the output to results\. It never decides
# anything itself: approval happens before a job reaches it.

$ErrorActionPreference = 'Continue'
$root = 'C:\ProgramData\AthenaHands'
$queue = Join-Path $root 'queue'
$work = Join-Path $root 'work'
$results = Join-Path $root 'results'
$cfg = Get-Content (Join-Path $root 'runner.json') -Raw | ConvertFrom-Json

function Write-Result($id, $data) {
    $tmp = Join-Path $results "$id.tmp"
    $data | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $tmp -Encoding UTF8
    Move-Item -LiteralPath $tmp -Destination (Join-Path $results "$id.json") -Force
}

# One runner at a time, system-wide: a second copy (e.g. a leftover after setup re-runs)
# exits instead of racing the first for the same jobs.
$created = $false
$mutex = New-Object System.Threading.Mutex($true, 'Global\AthenaHandsRunner', [ref]$created)
if (-not $created) { exit 0 }

Write-Result 'runner-alive' @{ started = (Get-Date).ToString('o'); user = "$env:USERDOMAIN\$env:USERNAME"; session = (Get-Process -Id $PID).SessionId; pid = $PID }

while ($true) {
    foreach ($jobFile in Get-ChildItem -LiteralPath $queue -Filter '*.job.json' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime) {
        $id = $jobFile.Name -replace '\.job\.json$', ''
        if ($id -notmatch '^[A-Za-z0-9-]{8,64}$') { Remove-Item -LiteralPath $jobFile.FullName -Force; continue }
        # Claim the job atomically (a rename): if anything else got there first, skip it.
        $claimed = Join-Path $queue "$id.claimed"
        try { Move-Item -LiteralPath $jobFile.FullName -Destination $claimed -ErrorAction Stop } catch { continue }
        try {
            $job = Get-Content -LiteralPath $claimed -Raw | ConvertFrom-Json
            $scriptPath = Join-Path $queue "$id.ps1"
            $dry = [bool]$job.dry_run
            $timeout = [Math]::Min([Math]::Max([int]$job.timeout, 5), 900)
            # Your folders, not this account's empty profile: ~, $HOME and $env:USERPROFILE
            # point at your home, and $Desktop etc. at your real (maybe OneDrive) folders.
            # Windows' permissions still decide what may actually be changed.
            function Q([string]$s) { "'" + ($s -replace "'", "''") + "'" }
            $f = $job.folders
            $userHome = if ($f -and $f.Home) { $f.Home } else { $cfg.user_home }
            $prelude = @(
                "`$UserHome = $(Q $userHome)"
                "Set-Variable -Name HOME -Value $(Q $userHome) -Force -Scope Global"
                "(Get-PSProvider FileSystem).Home = $(Q $userHome)"
                "`$env:USERPROFILE = $(Q $userHome)"
                "`$AthenaDryRun = `$$dry"
            )
            foreach ($name in 'Desktop', 'Documents', 'Downloads', 'Pictures', 'Music', 'Videos') {
                $path = if ($f -and $f.$name) { $f.$name } else { Join-Path $userHome $name }
                $prelude += "`$$name = $(Q $path)"
            }
            if ($dry) {
                # Preview: every command in -WhatIf mode, no other programs. (Restricted
                # language mode was dropped: it broke harmless previews such as
                # [pscustomobject] and .ToString(), and isn't the boundary; the account is.)
                $prelude += "`$WhatIfPreference = `$true", "`$env:PATH = ''"
            }
            $wrapper = Join-Path $work "$id.wrapper.ps1"
            ($prelude + "& { . '$($scriptPath -replace "'", "''")' } 2>&1 | Out-String -Width 200") -join "`n" |
                Set-Content -LiteralPath $wrapper -Encoding UTF8
            $out = Join-Path $work "$id.out.txt"; $err = Join-Path $work "$id.err.txt"
            $p = Start-Process -FilePath "$env:WINDIR\System32\WindowsPowerShell\v1.0\powershell.exe" `
                -ArgumentList '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', "`"$wrapper`"" `
                -WorkingDirectory $work -RedirectStandardOutput $out -RedirectStandardError $err -PassThru -WindowStyle Hidden
            $null = $p.Handle   # keep the handle open, or .NET can't report the exit code afterwards
            $timedOut = -not $p.WaitForExit($timeout * 1000)
            if ($timedOut) { & taskkill.exe /PID $p.Id /T /F | Out-Null }
            Write-Result $id @{
                exit_code = if ($timedOut) { $null } else { $p.ExitCode }
                timed_out = $timedOut
                # [string]: Get-Content attaches PSPath etc., which ConvertTo-Json would serialise.
                stdout = if (Test-Path $out) { [string](Get-Content -LiteralPath $out -Raw) } else { '' }
                stderr = if (Test-Path $err) { [string](Get-Content -LiteralPath $err -Raw) } else { '' }
                ran_as = "$env:USERDOMAIN\$env:USERNAME"
            }
        } catch {
            Write-Result $id @{ exit_code = $null; timed_out = $false; stdout = ''; stderr = "runner error: $($_.Exception.Message)"; ran_as = "$env:USERDOMAIN\$env:USERNAME" }
        } finally {
            Remove-Item -LiteralPath $claimed, (Join-Path $queue "$id.ps1") -Force -ErrorAction SilentlyContinue
            Remove-Item -LiteralPath (Join-Path $work "$id.*") -Force -ErrorAction SilentlyContinue
        }
    }
    Start-Sleep -Milliseconds 400
}
