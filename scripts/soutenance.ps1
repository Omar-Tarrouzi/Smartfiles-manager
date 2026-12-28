# Run from a configured SmartFiles checkout. Keep existing processes and data.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
function Test-SmartFilesListener([int]$Port) {
    $socket = New-Object Net.Sockets.TcpClient
    try { $socket.Connect('127.0.0.1', $Port); return $true }
    catch { return $false }
    finally { $socket.Dispose() }
}

function Start-SmartFilesLocal([int]$Port, [string]$Executable, [string]$Options) {
    if (Test-SmartFilesListener $Port) {
        Write-Host "Port $Port deja utilise. Processus conserve."
        return
    }
    $job = Start-Process -FilePath $Executable -ArgumentList $Options -WorkingDirectory $root -WindowStyle Hidden -PassThru
    Write-Host "Demarrage sur $Port (PID $($job.Id))"
}

Push-Location -LiteralPath $root
$oldStore = $env:MLFLOW_ALLOW_FILE_STORE
$oldHint = $env:MLFLOW_DISABLE_AGENT_HINT
try {
    if (!(Test-Path $python) -or !(Test-Path '.env') -or !(Test-Path 'instance\ranking\runs')) {
        throw 'Projet non initialise. Voir docs/SOUTENANCE.md.'
    }
    $uv = (Get-Command uv.exe).Source
    $ollama = (Get-Command ollama.exe).Source
    Start-SmartFilesLocal 11434 $ollama 'serve'
    Start-SmartFilesLocal 8010 $python '-m uvicorn ranking_service.main:create_app --factory --env-file .env --host 127.0.0.1 --port 8010'
    Start-SmartFilesLocal 8020 $python '-m waitress --listen=127.0.0.1:8020 --call smartfiles.services:catalog'
    Start-SmartFilesLocal 8030 $python '-m waitress --listen=127.0.0.1:8030 --call smartfiles.services:files'
    Start-SmartFilesLocal 5000 $python '-m waitress --listen=127.0.0.1:5000 --call smartfiles.services:gateway'
    Start-SmartFilesLocal 8502 $python '-m streamlit run streamlit_app.py --server.address=127.0.0.1 --server.port=8502 --server.headless=true'
    Start-SmartFilesLocal 8140 $python '-m waitress --listen=127.0.0.1:8140 scripts.demo_metrics:app'
    $env:MLFLOW_ALLOW_FILE_STORE = 'true'
    $env:MLFLOW_DISABLE_AGENT_HINT = '1'
    $uri = (& $python -c 'import pathlib,sys;print(pathlib.Path(sys.argv[1]).resolve().as_uri())' instance/ranking/runs)
    Start-SmartFilesLocal 5050 $uv "run --no-project --python 3.12 --with mlflow==3.18.1 python -m mlflow server --backend-store-uri $uri --registry-store-uri $uri --no-serve-artifacts --host 127.0.0.1 --port 5050 --workers 1"
    docker compose -f compose.soutenance.yaml up -d
    if ($LASTEXITCODE -ne 0) { throw 'Verifier Docker Desktop et les ports 3000 et 9090.' }
    $checks = @('5000/health','8010/health','8020/health','8030/health','8502/_stcore/health','11434/api/tags',
        '8140/metrics/ranking','5050/health','9090/-/ready','3000/api/health')
    $limit = (Get-Date).AddMinutes(5)
    do {
        $waiting = @()
        foreach ($item in $checks) {
            try {
                $r = Invoke-WebRequest "http://127.0.0.1:$item" -UseBasicParsing -TimeoutSec 5
                if ($r.StatusCode -ne 200) { $waiting += $item }
            } catch { $waiting += $item }
        }
        if (!$waiting.Count) { break }
        Write-Host "En attente : $($waiting -join ', ')"
        $checks = $waiting
        Start-Sleep -Seconds 5
    } while ((Get-Date) -lt $limit)
    if ($waiting.Count) { throw "Services a verifier : $($waiting -join ', ')" }
    Write-Host 'Studio    http://127.0.0.1:8502'
    Write-Host 'MLflow    http://127.0.0.1:5050'
    Write-Host 'Grafana   http://127.0.0.1:3000/d/smartfiles-demo'
    Write-Host 'Sondes    http://127.0.0.1:9090/targets'
} finally {
    $env:MLFLOW_ALLOW_FILE_STORE = $oldStore
    $env:MLFLOW_DISABLE_AGENT_HINT = $oldHint
    Pop-Location
}
