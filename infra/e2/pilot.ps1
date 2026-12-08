param(
    [ValidateSet('up','status','check','stop','restart','wa-configure','wa-status','wa-pair','wa-invite','wa-result')]
    [string]$Action = 'status',
    [switch]$Ai,
    [switch]$Gpu,
    [switch]$WhatsApp
)

$ErrorActionPreference = 'Stop'
if ($Gpu -and !$Ai) { throw 'Use -Ai junto com -Gpu.' }

if ($Action -like 'wa-*') { $WhatsApp = $true }

$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$dockerCommand = Get-Command docker.exe -ErrorAction SilentlyContinue
$docker = if ($dockerCommand) { $dockerCommand.Source } else {
    Join-Path $env:ProgramFiles 'Docker\Docker\resources\bin\docker.exe'
}
if (!(Test-Path -LiteralPath $docker -PathType Leaf)) { throw 'Docker Desktop não encontrado.' }

$privateEnv = Join-Path $repo '.env.e2.local'
$variableNames = @('E2_DJANGO_SECRET','E2_APP_DB_PASSWORD','E2_EVOLUTION_DB_PASSWORD','E2_EVOLUTION_API_KEY')
foreach ($name in $variableNames) {
    if (Test-Path "Env:$name") { throw "Remova $name deste terminal para usar apenas as credenciais da E2." }
}

if (!(Test-Path -LiteralPath $privateEnv)) {
    if ($Action -ne 'up') { throw 'Inicialize a E2 com -Action up.' }
    $secretLines = foreach ($name in $variableNames) {
        $bytes = [byte[]]::new(32)
        $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
        try { $generator.GetBytes($bytes) } finally { $generator.Dispose() }
        $hex = [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
        "$name=$hex"
    }
    $stream = [IO.File]::Open($privateEnv, [IO.FileMode]::CreateNew)
    try {
        $writer = [IO.StreamWriter]::new($stream)
        try { $writer.WriteLine(($secretLines -join "`n")) } finally { $writer.Dispose() }
    } finally { $stream.Dispose() }
}

if ($WhatsApp) {
    $keyName = 'E2_WA_WEBHOOK_SECRET'
    if (Test-Path "Env:$keyName") { throw "Remova $keyName deste terminal." }
    $matchingLines = @(Select-String -LiteralPath $privateEnv -Pattern '^E2_WA_WEBHOOK_SECRET=')
    if ($matchingLines.Count -gt 1) { throw 'A configuração do webhook aparece mais de uma vez.' }
    if ($matchingLines.Count -eq 0) {
        if ($Action -ne 'up') { throw 'Primeiro execute -Action up -WhatsApp.' }
        $bytes = [byte[]]::new(32)
        $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
        try { $generator.GetBytes($bytes) } finally { $generator.Dispose() }
        $secret = [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
        [IO.File]::AppendAllText($privateEnv, [Environment]::NewLine + "$keyName=$secret" + [Environment]::NewLine)
    }
}

$compose = @('--context','desktop-linux','compose','--project-name','preconsulta-e2',
             '--project-directory',$repo,'--env-file',$privateEnv,'-f',(Join-Path $repo 'compose.e2.yaml'))
if ($WhatsApp) { $compose += @('-f',(Join-Path $repo 'compose.e4.yaml')) }
if ($Gpu) { $compose += @('-f',(Join-Path $repo 'compose.e2.gpu.yaml')) }
if ($Ai) { $compose += @('--profile','ai') }

function Invoke-PilotCompose {
    & $docker @compose @args
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose encerrou com código $LASTEXITCODE." }
}

switch ($Action) {
    'up' {
        Invoke-PilotCompose config --quiet
        Invoke-PilotCompose build web
        Invoke-PilotCompose up -d --no-build --wait --wait-timeout 210
        Invoke-PilotCompose ps --all
    }
    'status' { Invoke-PilotCompose ps --all }
    'check' {
        Invoke-PilotCompose config --quiet
        Invoke-PilotCompose exec -T web python manage.py check
        Invoke-PilotCompose exec -T web python manage.py makemigrations --check --dry-run
        Invoke-PilotCompose exec -T web python -B -S -m preconsultas.pilot_contracts
        Invoke-PilotCompose exec -T worker celery -A infra.e2.worker:app inspect --timeout=5 --destination=e2@localhost ping
        Invoke-PilotCompose exec -T document-worker celery -A infra.e2.worker:app inspect --timeout=5 --destination=documents@localhost ping
        if ($Ai) { Invoke-PilotCompose exec -T ollama ollama list }
        if ($Gpu) {
            Invoke-PilotCompose exec -T ollama nvidia-smi -L
        }
        Invoke-PilotCompose exec -T web python manage.py migrate --check
        Invoke-PilotCompose exec -T -e DJANGO_SESSION_COOKIE_NAME=sessionid -e DJANGO_CSRF_COOKIE_NAME=csrftoken web python manage.py test --noinput
    }

    'wa-configure' { Invoke-PilotCompose exec -T web python manage.py pilot_whatsapp configure }
    'wa-status' { Invoke-PilotCompose exec -T web python manage.py pilot_whatsapp status }
    'wa-pair' {
        $qrOutput = @(Invoke-PilotCompose exec -T web python manage.py pilot_whatsapp pair)
        if ($qrOutput.Count -ne 1) { throw 'A resposta do QR foi inesperada.' }
        if ($qrOutput[0] -eq 'connected') { Write-Output 'O WhatsApp do piloto já está conectado.'; break }
        $qrBytes = [Convert]::FromBase64String($qrOutput[0])
        $artifactDir = Join-Path $repo 'artifacts'
        [IO.Directory]::CreateDirectory($artifactDir) | Out-Null
        $qrFile = Join-Path $artifactDir 'e4-pareamento.png'
        [IO.File]::WriteAllBytes($qrFile, $qrBytes)
        Write-Output "Escaneie o QR imediatamente em: $qrFile"
    }
    'wa-invite' { Invoke-PilotCompose exec web python manage.py pilot_whatsapp invite }
    'wa-result' { Invoke-PilotCompose exec -T web python manage.py pilot_whatsapp result }
    'stop' { Invoke-PilotCompose --profile ai stop }
    'restart' {
        Invoke-PilotCompose --profile ai stop
        Invoke-PilotCompose up -d --wait --wait-timeout 210
        Invoke-PilotCompose ps --all
    }
}
