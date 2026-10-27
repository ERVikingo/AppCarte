# Avvia tutto per vedere le carte: Postgres e Redis (Docker), tabelle, backend e frontend.
#
# Uso, da PowerShell nella cartella del progetto:   .\avvia.ps1
# Prima apri Docker Desktop e aspetta che sia pronto.
#
# Il backend e il frontend partono in due finestre separate: per fermarli chiudi le finestre.
# La pagina si apre su http://localhost:3000

$ErrorActionPreference = "Stop"
$radice = $PSScriptRoot
$python = Join-Path $radice "backend\venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    Write-Host "Manca l'ambiente Python del backend. Dalla cartella backend: python -m venv venv; .\venv\Scripts\pip install -r requirements-dev.txt"
    exit 1
}
if (-not (Test-Path (Join-Path $radice "frontend\node_modules"))) {
    Write-Host "Mancano le dipendenze del frontend. Dalla cartella frontend: npm install"
    exit 1
}

# 1. Docker deve essere acceso (cmd gestisce da solo il rumore di errore se e' spento)
cmd /c "docker info >nul 2>&1"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker Desktop non e' acceso. Aprilo, aspetta che sia pronto e rilancia questo script."
    exit 1
}

# 2. Postgres e Redis
Write-Host "Avvio Postgres e Redis..."
Set-Location $radice
docker compose up -d
for ($i = 0; $i -lt 30; $i++) {
    $stato = docker inspect -f "{{.State.Health.Status}}" tcg_postgres 2>$null
    if ($stato -eq "healthy") { break }
    Start-Sleep -Seconds 2
}
if ($stato -ne "healthy") {
    Write-Host "Postgres non risulta pronto. Controlla con: docker ps"
    exit 1
}

# 3. Tabelle del database (non fa nulla se sono gia' aggiornate)
Write-Host "Aggiorno le tabelle del database..."
Set-Location (Join-Path $radice "backend")
& $python -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { Write-Host "Le migrazioni sono fallite."; exit 1 }

# 4. Backend e frontend, ognuno nella sua finestra
Write-Host "Avvio backend (http://localhost:8000) e frontend (http://localhost:3000)..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$radice\backend'; & '$python' -m uvicorn app.main:app --reload"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$radice\frontend'; npm run dev"

Start-Sleep -Seconds 8
Start-Process "http://localhost:3000"
Write-Host "Fatto. Se la pagina e' vuota, aspetta qualche secondo e ricaricala."
