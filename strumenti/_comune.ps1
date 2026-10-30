# Parte in comune agli script di lancio (aggiorna-cardtrader, lancia-vinted).
# Non si lancia da solo: la usano gli altri script.

$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = "utf-8"

$radice = Split-Path $PSScriptRoot -Parent
$cartellaBackend = Join-Path $radice "backend"
$python = Join-Path $cartellaBackend "venv\Scripts\python.exe"
$fileEnv = Join-Path $radice ".env"
# Indirizzo del database di produzione: resta sul PC, ignorato da git, lo legge solo il lancio
# delle scansioni. Il resto del progetto continua a usare il .env, quindi lo sviluppo.
$fileProduzione = Join-Path $radice ".env.production.local"
$riferimentoProduzione = "qqsaoedngxtlukngfrqd"  # il progetto appcarte-prod su Supabase

function Controlla-Ambiente {
    if (-not (Test-Path $python)) {
        throw "Manca l'ambiente Python del backend. Dalla cartella backend: python -m venv venv; .\venv\Scripts\pip install -r requirements-dev.txt"
    }
    if (-not (Test-Path $fileEnv)) {
        throw "Manca il file .env nella cartella del progetto. Copia .env.example in .env e metti il tuo token CardTrader."
    }
}

function Docker-Pronto {
    # cmd gestisce da solo il rumore di errore quando Docker e' spento
    cmd /c "docker info >nul 2>&1"
    return ($LASTEXITCODE -eq 0)
}

function Assicura-Docker {
    if (Docker-Pronto) { return }
    $programma = "C:\Program Files\Docker\Docker\Docker Desktop.exe"
    if (-not (Test-Path $programma)) {
        throw "Docker Desktop non e' acceso e non lo trovo: aprilo a mano e rilancia."
    }
    Write-Host "Docker Desktop non e' acceso: lo avvio (puo' volerci uno o due minuti)..."
    Start-Process $programma
    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep -Seconds 3
        if (Docker-Pronto) { return }
    }
    throw "Docker non e' diventato pronto in tre minuti. Aprilo a mano, aspetta che sia pronto e rilancia."
}

function Assicura-Database {
    Set-Location $radice
    Write-Host "Controllo Postgres e Redis..."
    docker compose up -d
    if ($LASTEXITCODE -ne 0) { throw "Docker non e' riuscito ad avviare Postgres e Redis." }
    $stato = ""
    for ($i = 0; $i -lt 30; $i++) {
        $stato = docker inspect -f "{{.State.Health.Status}}" tcg_postgres 2>$null
        if ($stato -eq "healthy") { break }
        Start-Sleep -Seconds 2
    }
    if ($stato -ne "healthy") { throw "Postgres non risulta pronto. Controlla con: docker ps" }
    Set-Location $cartellaBackend
    & $python -m alembic upgrade head 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Non riesco ad aggiornare le tabelle del database." }
}

function Usa-Produzione {
    # Solo per questo lancio: le variabili dell'ambiente vincono sul file .env
    if (-not (Test-Path $fileProduzione)) {
        throw "Manca il file .env.production.local nella cartella del progetto. Dentro serve una riga DATABASE_URL=... con l'indirizzo di appcarte-prod (vedi docs/ambienti.md)."
    }
    $riga = Select-String -Path $fileProduzione -Pattern "^\s*DATABASE_URL\s*=\s*(.*)$" | Select-Object -Last 1
    if (-not $riga) { throw "In .env.production.local manca la riga DATABASE_URL=..." }
    $url = $riga.Matches[0].Groups[1].Value.Trim().Trim('"').Trim("'")
    if ($url -notmatch $riferimentoProduzione) {
        throw "L'indirizzo in .env.production.local non e' quello di appcarte-prod: non parto."
    }
    $env:DATABASE_URL = $url
    $env:ENVIRONMENT = "production"
    Write-Host "Database: PRODUZIONE (appcarte-prod), quello che usa il sito."
}

function Assicura-Redis {
    # In produzione non si avvia Postgres e non si aggiornano le tabelle: le migration le applica
    # una persona sola, a mano (docs/ambienti.md). Redis serve a ricordare i blocchi di Vinted.
    Set-Location $radice
    docker compose up -d redis
    if ($LASTEXITCODE -ne 0) { throw "Docker non e' riuscito ad avviare Redis." }
}

function Esegui-Python([string[]]$argomenti) {
    Set-Location $cartellaBackend
    # Out-Host mostra il testo a video senza farlo finire nel valore restituito: la funzione
    # deve restituire SOLO il codice di uscita (0 = bene)
    & $python @argomenti | Out-Host
    return [int]$LASTEXITCODE
}

function Leggi-Env([string]$nome) {
    # Valore di una variabile del file .env (senza stamparla). Vuoto se manca.
    $riga = Select-String -Path $fileEnv -Pattern "^\s*$nome\s*=\s*(.*)$" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($riga) { return $riga.Matches[0].Groups[1].Value.Trim().Trim('"').Trim("'") }
    return ""
}

function Chiedi-Si-No([string]$domanda) {
    $risposta = Read-Host "$domanda [S/N]"
    return ($risposta -match "^[sSyY]")
}
