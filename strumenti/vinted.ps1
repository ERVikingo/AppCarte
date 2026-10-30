# Una passata del pilota Vinted (progetto privato).
# Si lancia con il doppio clic su lancia-vinted.bat nella cartella del progetto.
#
# Pensato per essere lanciato una o due volte al giorno, DAL TUO PC (da server Vinted blocca).
# Se Vinted blocca, il pilota si ferma e non riprova per 6 ore.
#
# Opzioni (per chi lo lancia da PowerShell):
#   -SoloControlli   controlla tutto ma non fa richieste a Vinted
#   -Pagine N        quante pagine leggere (per set: quelle del .env, di solito 5; per codice: 3)
#   -PerCodice       scansione di tutto il catalogo, codice per codice (scansione-vinted.bat)
#   -Codici N        ferma il giro dopo N codici, per le prove (default: tutti)
#   -Produzione      scrive sul database di produzione (indirizzo in .env.production.local)
#   -Si              risponde "si'" alle domande (per prove automatiche)

param(
    [switch]$SoloControlli,
    [int]$Pagine = 0,
    [switch]$PerCodice,
    [int]$Codici = 0,
    [switch]$Produzione,
    [switch]$Si
)

. "$PSScriptRoot\_comune.ps1"

function Interruttore-Acceso {
    return ((Leggi-Env "VINTED_ABILITATO").ToLower() -in @("1", "true", "si", "yes"))
}

function Leggi-Misure {
    $testo = (& $python -m scripts.vinted_pilota --misure 2>$null) -join "`n"
    try { return ($testo | ConvertFrom-Json) } catch { return $null }
}

try {
    Controlla-Ambiente
    if ($Produzione) { Usa-Produzione }
    Assicura-Docker
    if ($Produzione) { Assicura-Redis } else { Assicura-Database }

    Write-Host ""
    # 1. L'interruttore: il pilota e' spento finche' non lo accendi tu nel file .env
    if (-not (Interruttore-Acceso)) {
        Write-Host "Il pilota Vinted e' SPENTO (manca VINTED_ABILITATO=true nel file .env)."
        if (-not ($Si -or (Chiedi-Si-No "Lo accendo solo per questa volta, senza modificare il .env?"))) {
            Write-Host "Va bene, non faccio nulla. Per tenerlo acceso aggiungi VINTED_ABILITATO=true nel file .env."
            exit 0
        }
    }
    $env:VINTED_ABILITATO = "true"

    Set-Location $cartellaBackend
    if ($PerCodice) {
        # Un giro fa tutto il catalogo; se si interrompe, si riparte dai codici non ancora cercati
        $stato = (& $python -m scripts.vinted_pilota --stato-scansione 2>$null) -join "`n" | ConvertFrom-Json
        $daFare = if ($Codici -gt 0) { [Math]::Min($Codici, $stato.codici_da_cercare_ora) } else { $stato.codici_da_cercare_ora }
        Write-Host "Scansione per codice: $($stato.codici_cercati) codici cercati su $($stato.codici_nel_catalogo), $($stato.codici_da_cercare_ora) da cercare ora."
        # Misura del 30 ottobre 2026: circa 6 secondi a codice
        $ore = "{0:N1}" -f ($daFare * 6 / 3600)
        Write-Host "Questo giro cerca $daFare codici: circa $ore ore, piu' il controllo degli annunci non piu' visti (fino a 2 ore e mezza)."
        Write-Host "Puoi chiudere la finestra quando vuoi: il lavoro fatto resta salvato e rilanciandolo riparte da li'."
        if ($SoloControlli) {
            Write-Host ""
            Write-Host "CONTROLLI OK: Docker, database e interruttore a posto. Non ho fatto richieste a Vinted."
            exit 0
        }
        $argomenti = @("-m", "scripts.vinted_pilota", "--per-codice")
        if ($Codici -gt 0) { $argomenti += @("--codici", "$Codici") }
        if ($Pagine -gt 0) { $argomenti += @("--pagine", "$Pagine") }
        $codice = Esegui-Python $argomenti
        Write-Host ""
        switch ($codice) {
            0 { Write-Host "FATTO. Tutto il catalogo e' aggiornato: il prossimo giro domani." }
            2 { Write-Host "VINTED HA BLOCCATO. Il lavoro fatto e' salvato; il pilota non riprova per 6 ore. NON insistere." }
            3 { Write-Host "Il pilota risulta spento." }
            1 { Write-Host "Si e' fermato per errori di rete o del programma. Il lavoro fatto e' salvato: guarda i messaggi sopra e rilancia." }
            default { Write-Host "Qualcosa e' andato storto (codice $codice). Guarda i messaggi sopra." }
        }
        exit $codice
    }

    # 2. Non martellare Vinted: se l'ultima passata e' recente, chiedo conferma
    $misure = Leggi-Misure
    if ($misure -and $misure.ultima_passata) {
        $minuti = [int]((Get-Date).ToUniversalTime() - ([datetime]$misure.ultima_passata).ToUniversalTime()).TotalMinutes
        $quando = if ($minuti -lt 90) { "$minuti minuti fa" } else { "{0:N1} ore fa" -f ($minuti / 60) }
        Write-Host "Ultima passata: $quando. Annunci Vinted salvati finora: $($misure.annunci_totali)."
        if ($minuti -lt 180 -and -not ($Si -or (Chiedi-Si-No "Hai gia' lanciato il pilota da poco. Lo rilancio lo stesso?"))) {
            Write-Host "Va bene, aspetto. Una o due passate al giorno bastano."
            exit 0
        }
    }

    if ($SoloControlli) {
        Write-Host ""
        Write-Host "CONTROLLI OK: Docker, database e interruttore a posto. Non ho fatto richieste a Vinted."
        exit 0
    }

    # 3. La passata
    Write-Host ""
    Write-Host "Lancio la passata su Vinted (richieste lente, circa 30 secondi)..."
    $argomenti = @("-m", "scripts.vinted_pilota")
    if ($Pagine -gt 0) { $argomenti += @("--pagine", "$Pagine") }
    $codice = Esegui-Python $argomenti

    Write-Host ""
    switch ($codice) {
        0 { Write-Host "FATTO. Gli annunci Vinted sono aggiornati: li vedi nella pagina delle carte." }
        2 { Write-Host "VINTED HA BLOCCATO la richiesta. Il pilota si e' fermato e non riprova per 6 ore. NON insistere: riprova piu' tardi." }
        3 { Write-Host "Il pilota risulta spento." }
        default { Write-Host "Qualcosa e' andato storto (codice $codice). Guarda i messaggi sopra." }
    }
    exit $codice
} catch {
    Write-Host ""
    Write-Host "ERRORE: $($_.Exception.Message)"
    exit 1
}
