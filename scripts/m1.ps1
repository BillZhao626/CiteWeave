param([ValidateSet('Up','Stop','Status','Verify','Plan')][string]$Action='Up', [switch]$Setup, [switch]$InstallOnly,
      [ValidatePattern('^[a-z0-9][a-z0-9_-]{0,40}$')][string]$ProjectName='citeweave-m0',
      [switch]$ReaderCpu, [string]$ModelCache, [switch]$MeetingDesk, [switch]$LinkedSources, [switch]$CompactReader,
      [switch]$ReplyToAnswer, [switch]$CheckConditions, [switch]$ReviewEvidence, [switch]$CompareAuthors, [switch]$ExplainProposals,
      [switch]$CheckReasonScope, [switch]$SectionGuides, [switch]$QuestionGuides, [switch]$GuidedReview, [switch]$SourceRoles, [switch]$TraceContributions, [switch]$ResearchDesk)
$ErrorActionPreference='Stop'
$cwRoot = Split-Path -Parent $PSScriptRoot
if ($InstallOnly -and -not $Setup) { throw 'InstallOnly requires Setup.' }
if ($CompactReader -and -not $ReaderCpu) { throw 'CompactReader requires ReaderCpu.' }
if ($ModelCache -and -not $ReaderCpu) { throw 'ModelCache applies to ReaderCpu only.' }
$cwAssetArgs = @('scripts/reader_assets.py')
$cwGatewayArgs = @('-u',('"'+(Join-Path $cwRoot 'scripts/model_gateway.py')+'"'))
$cwExpected = 'ready'
if ($ReaderCpu) {
    $cwGatewayArgs += '--reader-cpu'
    if ($CompactReader) { $cwGatewayArgs += '--reader-compact' }
    $cwExpected = 'reader_ready'
    if ($ModelCache) {
        $cwCache = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ModelCache)
        if ($cwCache.StartsWith('\\') -or $cwCache -match '["\r\n]' -or $cwCache -eq [IO.Path]::GetPathRoot($cwCache)) {
            throw 'ModelCache must be a local hub cache directory.'
        }
        $cwCache = $cwCache.TrimEnd('\','/')
        $cwAssetArgs += @('--cache-dir',$cwCache)
        $cwGatewayArgs += @('--cache-dir',('"'+$cwCache+'"'))
    }
}
Set-Location -LiteralPath $cwRoot
function Invoke-Cw([string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed: $Exe (exit $LASTEXITCODE)" }
}
if ($ResearchDesk) { $TraceContributions = $true }
if ($TraceContributions) { $SourceRoles = $true }
if ($SourceRoles) { $GuidedReview = $true }
if ($GuidedReview) {
    $QuestionGuides = $true
    $CheckReasonScope = $true
    $ReviewEvidence = $true
}
$cwPython = Join-Path $cwRoot '.venv/Scripts/python.exe'
$cwCompose = @('compose','-p',$ProjectName,'--env-file','.env','-f','deploy/compose.m0.yml','-f','deploy/compose.m1.yml')
if ($ReaderCpu) { $cwCompose += @('-f','deploy/compose.reader.yml') }
if ($QuestionGuides) { $SectionGuides = $true }
if ($SectionGuides) { $LinkedSources = $true }
if ($CheckReasonScope) { $ExplainProposals = $true }
if ($ExplainProposals) {
    $CompareAuthors = $true
    $ReplyToAnswer = $true
}
if ($CompareAuthors) {
    $MeetingDesk = $true
    $LinkedSources = $true
}
if ($MeetingDesk) { $cwCompose += @('-f','deploy/compose.meetings.yml') }
if ($ReviewEvidence) {
    $ReplyToAnswer = $true
    $CheckConditions = $true
}
if ($LinkedSources -or $ReplyToAnswer -or $CheckConditions) { $cwCompose += @('-f','deploy/compose.linked-sources.yml') }
if ($ExplainProposals) { $cwCompose += @('-f','deploy/compose.reading-reasons.yml') }
if ($SectionGuides) { $cwCompose += @('-f','deploy/compose.reading-sections.yml') }
if ($QuestionGuides) { $cwCompose += @('-f','deploy/compose.reading-questions.yml') }
if ($GuidedReview) { $cwCompose += @('-f','deploy/compose.reading-scopes.yml') }
if ($SourceRoles) { $cwCompose += @('-f','deploy/compose.reading-source-roles.yml') }
if ($TraceContributions) { $cwCompose += @('-f','deploy/compose.reading-contributions.yml') }
if ($CheckReasonScope) { $cwCompose += @('-f','deploy/compose.reading-reason-scope.yml') }
if ($CompareAuthors) { $cwCompose += @('-f','deploy/compose.reading-authors.yml') }
if ($ReplyToAnswer) { $cwCompose += @('-f','deploy/compose.reading-replies.yml') }
if ($CheckConditions) { $cwCompose += @('-f','deploy/compose.reading-conditions.yml') }
if ($ReviewEvidence) { $cwCompose += @('-f','deploy/compose.reading-roles.yml') }
if ($ResearchDesk) { $cwCompose += @('-f','deploy/compose.research-desk.yml') }
if ($Action -eq 'Plan') {
    if (-not $ReaderCpu -or $Setup) { throw 'Use -ReaderCpu -Action Plan without Setup.' }
    if ($ResearchDesk) { Write-Host 'Research desk: evidence topics, revision links and source-table comparisons.' }
    if ($GuidedReview) {
        Write-Host 'Guided review: two sample journeys, explicit replies, conditions and source checks.'
        Write-Host ('Compose profiles: ' + (($cwCompose | Where-Object { $_ -like 'deploy/compose.*' }) -join ', '))
    }
    Invoke-Cw 'python' (@('-B') + $cwAssetArgs + @('--plan'))
    exit
}
function Get-CwGateway {
    try {
        return (Invoke-RestMethod 'http://127.0.0.1:18081/health' -TimeoutSec 2 -MaximumRedirection 0)
    } catch { return $null }
}
function Test-CwGatewayProfile($Response) {
    return ($null -ne $Response -and $Response.status -eq $cwExpected -and
        (-not $ReaderCpu -or [bool]$Response.compact -eq [bool]$CompactReader))
}
function Confirm-CwReaderRuntime {
    if ($CompactReader) {
        Invoke-Cw '.runtime/ml/Scripts/python.exe' @('-I','scripts/reader_encoder.py')
    }
}
if (($Action -eq 'Up' -and -not $InstallOnly) -or $Action -eq 'Stop') {
    $cwPresent = Get-CwGateway
    if ($null -ne $cwPresent -and -not (Test-CwGatewayProfile $cwPresent)) {
        throw 'A different gateway mode is active. Finish its jobs and stop that mode before switching.'
    }
    if ($Action -eq 'Stop' -and ($cwPresent.queue.active -or $cwPresent.queue.queued)) {
        throw 'The model gateway is busy. Finish in-flight work before stopping.'
    }
}
if ($Setup) {
    if (-not (Test-Path -LiteralPath $cwPython)) { Invoke-Cw 'python' @('-m','venv','.venv') }
    Invoke-Cw $cwPython @('-m','pip','install','uv==0.12.13')
    Invoke-Cw (Join-Path $cwRoot '.venv/Scripts/uv.exe') @('sync','--frozen')
    if (-not (Test-Path -LiteralPath '.runtime/ml/Scripts/python.exe')) { Invoke-Cw 'python' @('-m','venv','.runtime/ml') }
    # Only torch may come from the selected PyTorch index. Keep generic wheels on PyPI.
    $cwModelLock = Get-Content -LiteralPath 'requirements-models.lock'
    $cwTorchLock = @($cwModelLock | Where-Object { $_ -match '^torch==' })
    if ($cwTorchLock.Count -ne 1) { throw 'Expected exactly one pinned torch wheel.' }
    $cwWheel = 'cu126'
    $cwReuseTorch = $false
    $cwPinArgs = @()
    if ($ReaderCpu) {
        if ($cwTorchLock[0] -ne 'torch==2.13.0+cu126') { throw 'Review the CPU wheel against requirements-models.lock.' }
        $cwTorch = & '.runtime/ml/Scripts/python.exe' -I -c "import importlib.metadata as m; print(next((d.version for d in m.distributions() if d.name=='torch'),'missing'))"
        if ($LASTEXITCODE -ne 0) { throw 'Could not check existing ML environment.' }
        if ($CompactReader -and $cwTorch -eq '2.13.0+cu126') {
            throw 'Keep this CUDA wheel. Omit -CompactReader or use a separate CPU-only installation.'
        }
        $cwReuseTorch = $cwTorch -in @('2.13.0+cu126','2.13.0+cpu')
        $cwWheel = 'cpu'
        $cwTorchLock = @('torch==2.13.0+cpu --hash=sha256:a8b450c1e58e5800e5b4691dac412f8d2d65a1dc3298166f91596603a3531e6f')
        $cwPinArgs = @('--require-hashes','--no-cache')
    }
    $cwTorchLock | Set-Content -LiteralPath '.runtime/models-torch.lock' -Encoding utf8
    $cwModelLock | Where-Object { $_ -notmatch '^torch==' } | Set-Content -LiteralPath '.runtime/models-pypi.lock' -Encoding utf8
    Invoke-Cw (Join-Path $cwRoot '.venv/Scripts/uv.exe') @('pip','install','--python','.runtime/ml/Scripts/python.exe','--no-deps','-r','.runtime/models-pypi.lock','--index-url','https://pypi.org/simple')
    if (-not $cwReuseTorch) {
        Invoke-Cw (Join-Path $cwRoot '.venv/Scripts/uv.exe') (@('pip','install','--python','.runtime/ml/Scripts/python.exe','--no-deps','-r','.runtime/models-torch.lock','--index-url',("https://download.pytorch.org/whl/"+$cwWheel)) + $cwPinArgs)
    }
    Invoke-Cw (Join-Path $cwRoot '.venv/Scripts/uv.exe') @('pip','check','--python','.runtime/ml/Scripts/python.exe')
    if ($ReaderCpu) {
        Confirm-CwReaderRuntime
        Invoke-Cw '.runtime/ml/Scripts/python.exe' ($cwAssetArgs + @('--download'))
    } else {
        Invoke-Cw '.runtime/ml/Scripts/python.exe' @('experiments/model_download.py')
    }
    Push-Location 'apps/web'
    try { Invoke-Cw 'pnpm' @('install','--frozen-lockfile') } finally { Pop-Location }
    if ($InstallOnly) { Write-Output 'Locked dependencies and public model revisions installed; services not started.'; exit }
}
if (-not (Test-Path -LiteralPath $cwPython)) { throw 'Run .\scripts\m1.ps1 -Setup first (Python 3.12 / Node / pnpm / Docker required).' }
if ($Action -eq 'Verify') {
    if ($ReaderCpu) {
        Invoke-Cw (Join-Path $cwRoot '.venv/Scripts/uv.exe') @('pip','check','--python','.runtime/ml/Scripts/python.exe')
        Confirm-CwReaderRuntime
        Invoke-Cw '.runtime/ml/Scripts/python.exe' $cwAssetArgs
        Write-Output 'Local reader dependencies and pinned files verified. Services were not started.'
    } else {
        Invoke-Cw $cwPython @('scripts/verify.py')
    }
    exit
}
if ($Action -eq 'Status') {
    Invoke-Cw 'docker' ($cwCompose + @('ps'))
    try { Invoke-RestMethod 'http://127.0.0.1:18081/health' -TimeoutSec 3 } catch { Write-Output 'Model gateway offline' }
    exit
}
if ($Action -eq 'Stop') {
    Invoke-Cw 'docker' ($cwCompose + @('stop','api','m1-worker','postgres','broker','qdrant'))
    # Stop only our gateway after checking its command line; never stop all Python processes.
    $cwProcesses = Get-CimInstance Win32_Process -Filter "name='python.exe'"
    $cwExactScript = '(^|\s)"?' + [regex]::Escape($cwRoot.Replace('\','/') + '/scripts/model_gateway.py') + '"?(\s|$)'
    $cwOwned = @($cwProcesses | Where-Object {
        (([string]$_.CommandLine).Replace('\','/') -match $cwExactScript) -and
        (($_.CommandLine -match '\s--reader-cpu(\s|$)') -eq [bool]$ReaderCpu) -and
        (($_.CommandLine -match '\s--reader-compact(\s|$)') -eq [bool]$CompactReader) -and
        ($_.CommandLine -notmatch '\s--port(=|\s)')
    })
    foreach ($cwProcess in $cwOwned | Sort-Object ProcessId -Unique) {
        if (([string]$cwProcess.CommandLine).Replace('\','/') -like '*scripts/model_gateway.py*') {
            Stop-Process -Id $cwProcess.ProcessId -Force -ErrorAction SilentlyContinue
        }
    }
    exit
}
if (-not $Setup) { Confirm-CwReaderRuntime }
Invoke-Cw $cwPython @('experiments/bootstrap.py')
Invoke-Cw 'docker' @('info','--format','{{.ServerVersion}}')
Invoke-Cw $cwPython @('scripts/prepare_web.py')
Push-Location 'apps/web'
try {
    Invoke-Cw 'node' @('node_modules/typescript/bin/tsc','--noEmit')
    Invoke-Cw 'node' @('node_modules/vite/bin/vite.js','build')
} finally { Pop-Location }
$cwHealth = Get-CwGateway
if ($cwHealth -and -not (Test-CwGatewayProfile $cwHealth)) { throw 'Wrong gateway profile on port 18081.' }
$cwModelHealthy = Test-CwGatewayProfile $cwHealth
if (-not $cwModelHealthy) {
    New-Item -ItemType Directory -Force -Path '.runtime/logs','.runtime/faults','.runtime/blobs' | Out-Null
    $cwChild = Start-Process -FilePath (Join-Path $cwRoot '.runtime/ml/Scripts/python.exe') -ArgumentList $cwGatewayArgs -WorkingDirectory $cwRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput '.runtime/logs/model.out.log' -RedirectStandardError '.runtime/logs/model.err.log'
    $cwChild.Id | Set-Content '.runtime/model.pid'
    $cwDeadline = (Get-Date).AddSeconds(180)
    while ((Get-Date) -lt $cwDeadline -and -not $cwModelHealthy) {
        if ($cwChild.HasExited) { throw 'Model gateway exited; see .runtime/logs/model.err.log' }
        $cwModelHealthy = Test-CwGatewayProfile (Get-CwGateway)
        if (-not $cwModelHealthy) { Start-Sleep -Milliseconds 500 }
    }
    if (-not $cwModelHealthy) { throw 'Model startup deadline exceeded; inspect local log before retrying.' }
}
Invoke-Cw 'docker' ($cwCompose + @('build','api'))
Invoke-Cw 'docker' ($cwCompose + @('up','-d','postgres','broker','qdrant','api','m1-worker'))
Invoke-Cw 'docker' @('exec',($ProjectName+'-m1-worker-1'),'python','-c',"import urllib.request; urllib.request.urlopen('http://host.docker.internal:18081/health',timeout=3); print('Gateway reachable from worker')")
if ($ReaderCpu) { Write-Output 'CPU reader only. Generation, agent queries and evaluation execution are disabled.' }
Write-Output 'CiteWeave ready: http://127.0.0.1:18080/ (login token is CW_ADMIN_TOKEN in your local .env)'
