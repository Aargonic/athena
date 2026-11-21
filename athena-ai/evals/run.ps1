# Run Athena's eval with promptfoo, local only.
#   .\run.ps1                 # all three brains (2b, 9b, 35b), 3 repeats each
#   .\run.ps1 -Providers 2b   # just one
# Everything promptfoo could send out is switched off first: usage data (PostHog), update
# checks, result sharing and remote test generation. Its settings and results stay in this
# folder (.promptfoo\, output\), both git-ignored.
param([string[]]$Providers = @("2b", "9b", "35b"), [int]$Repeat = 3,
      [string]$Config = "promptfooconfig.yaml", [string]$Name = "pass1", [switch]$ViaRouter)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$env:PROMPTFOO_DISABLE_TELEMETRY = "1"
$env:PROMPTFOO_DISABLE_UPDATE = "1"
$env:PROMPTFOO_DISABLE_SHARING = "1"
$env:PROMPTFOO_DISABLE_REMOTE_GENERATION = "1"
$env:PROMPTFOO_CONFIG_DIR = Join-Path $PSScriptRoot ".promptfoo"
# Belt and braces: even with telemetry off, promptfoo 0.126.0 still POSTs one
# "telemetry disabled" event to r.promptfoo.app (telemetry.js recordTelemetryDisabled; seen
# on 21 Nov with a connection log). Point all its outside traffic at a closed local port;
# Ollama on this machine is exempt, so the eval still works.
$env:HTTPS_PROXY = "http://127.0.0.1:9"
$env:HTTP_PROXY = "http://127.0.0.1:9"
$env:NO_PROXY = "localhost,127.0.0.1,::1"
New-Item -ItemType Directory -Force -Path (Join-Path $PSScriptRoot "output") | Out-Null

# -ViaRouter: send every request through Athena's real router (router_local.py), as in real use.
$router = $null
if ($ViaRouter) {
    $py = Join-Path $env:LOCALAPPDATA "OpenJarvis\src\.venv\Scripts\python.exe"
    $router = Start-Process $py -ArgumentList "`"$PSScriptRoot\router_local.py`" 11437" -PassThru -WindowStyle Hidden
    Start-Sleep 2
    $env:OLLAMA_BASE_URL = "http://127.0.0.1:11437"
    $env:ATHENA_RAW_PROMPT = "1"   # prompt.js sends what OpenJarvis sends; the router reshapes it
} else {
    Remove-Item Env:OLLAMA_BASE_URL, Env:ATHENA_RAW_PROMPT -ErrorAction SilentlyContinue
}

foreach ($p in $Providers) {
    Write-Host "== $p"
    # One brain at a time, so the graphics card isn't swapping models between cases.
    & npx promptfoo eval -c $Config --filter-providers "^$p$" --repeat $Repeat --no-cache `
        -o "output/$Name-$p.json" | Select-Object -Last 8
}

if ($router) { Stop-Process -Id $router.Id -ErrorAction SilentlyContinue }
