# Aggiorna catalogo e prezzi delle carte da CardTrader.
# Si lancia con il doppio clic su aggiorna-cardtrader.bat nella cartella del progetto.
#
# Scarica i set di One Piece e salva il prezzo di oggi di ogni carta. Si puo' rilanciare quando
# si vuole: non duplica nulla. Dura circa 1 minuto (meno se rilanciato entro poche ore).

. "$PSScriptRoot\_comune.ps1"

try {
    Controlla-Ambiente
    Assicura-Docker
    Assicura-Database

    Write-Host ""
    Write-Host "Aggiorno catalogo e prezzi da CardTrader (circa 1-2 minuti)..."
    $codice = Esegui-Python @("-m", "scripts.job_giornaliero")

    Write-Host ""
    if ($codice -eq 0) {
        Write-Host "FATTO. Catalogo e prezzi di oggi aggiornati."
    } else {
        Write-Host "Finito con qualche errore (vedi sopra). Puoi rilanciare tra poco: riprende senza duplicare."
    }
    exit $codice
} catch {
    Write-Host ""
    Write-Host "ERRORE: $($_.Exception.Message)"
    exit 1
}
