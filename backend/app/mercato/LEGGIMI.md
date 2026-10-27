# Pilota Vinted.it (progetto privato)

Raccoglie dal catalogo di Vinted Italia gli annunci delle carte One Piece, per confrontare i prezzi
richiesti in Italia con il riferimento di CardTrader. **È un pilota, per uso privato.**

> Vinted non ha un'API pubblica per leggere il catalogo e i suoi termini d'uso vietano lo scraping
> senza autorizzazione (vedi `docs/studio-fattibilita-ebay-vinted.md`). Il pilota è stato scelto dal
> proprietario del progetto, che ne accetta il rischio. Un lancio pubblico richiede una nuova decisione.

## Regole del pilota

- **Spento di default.** Si accende con `VINTED_ABILITATO=true` nel file `.env`. Se la riga manca o è
  diversa, nessuna richiesta parte.
- **Poche richieste, lente.** 3-5 secondi tra una pagina e l'altra, 2-3 passate al giorno, un set alla volta.
- **Dal PC di casa.** Da server in cloud Vinted blocca. Non usare l'hosting per questo.
- **Prima onesto, poi (solo se serve) come browser.** La richiesta parte con un User-Agent che dice cos'è.
  Solo se Vinted la blocca, e solo in modalità `auto`, si riprova una volta come un browser
  (`impersonate="chrome"`). Scelta esplicita del proprietario del progetto, del 27 ottobre 2026.
- **Se viene bloccato, si ferma.** Nessun proxy, nessun CAPTCHA, nessuna rotazione di IP. Dopo un blocco il
  pilota resta fermo **6 ore** (il blocco è ricordato su Redis). Se `impersonate` non basta, si passa alla
  richiesta di permesso a Vinted.
- **Si salva solo ciò che serve ai prezzi:** titolo, prezzo, condizione, link. **Niente nomi utente né foto.**
- **Nel prodotto si mostrano aggregati** (mediane, fasce, numero di annunci), non gli annunci copiati uno a uno.

## Come si usa

Dalla cartella `backend`, con Postgres e Redis accesi e le migrazioni applicate (`alembic upgrade head`):

```bash
python -m scripts.vinted_pilota --set op01 --pagine 2    # una passata di prova (richiede VINTED_ABILITATO=true)
python -m scripts.vinted_pilota --misure                 # numeri per valutare il pilota
python -m scripts.vinted_pilota --riclassifica           # rilegge i titoli già salvati con le regole attuali
```

Impostazioni nel `.env` (tutte facoltative tranne l'interruttore):

| Variabile | Significato | Default |
| :--- | :--- | :--- |
| `VINTED_ABILITATO` | interruttore del pilota | spento |
| `VINTED_SET` | set da seguire, separati da virgola | `op01` |
| `VINTED_PAGINE` | pagine per passata (circa 96 annunci a pagina) | `5` |
| `VINTED_MODALITA` | `auto` (onesta, poi browser se bloccata), `onesto` (mai browser), `browser` | `auto` |
| `VINTED_ORARI` | orari delle passate dello scheduler | `09:30,15:30,21:30` |

Per farlo girare da solo, `python -m scripts.scheduler` (già usato per l'import di CardTrader) pianifica anche le
passate Vinted agli orari di `VINTED_ORARI`, ma solo se l'interruttore è acceso.

## Cosa fa ogni passata

1. Cerca `one piece op01` (ordinato dai più recenti), legge le prime pagine.
2. Per ogni annuncio legge il titolo e ne ricava: **codice carta** (es. `OP01-051`), **lingua** e se è
   **rumore** (carta gradata, lotto, prodotto sigillato, accessorio, carta falsa, altro gioco).
3. Salva tutto nella tabella `annunci` con stato `in_vendita`. Gli annunci scartati restano salvati con il
   motivo, ma non devono contare nei prezzi.
4. Gli annunci già visti vengono aggiornati (prezzo e `ultima_vista`), non duplicati. Un annuncio non più visto
   in passate successive è un **candidato venduto** (da verificare: potrebbe essere solo stato tolto).

## Cosa ha mostrato la prima passata (27 ottobre 2026, OP-01, 2 pagine)

- 2 richieste, entrambe **oneste** e andate a buon fine: `impersonate` non è servito.
- 191 annunci. Dopo la correzione delle regole: **120 tenuti come carte singole**, 71 scartati
  (39 gradate, 17 prodotti sigillati, 13 lotti, 1 accessorio, 1 altro gioco).
- **Il 69% delle carte tenute ha un codice nel titolo.** Il resto ha il nome ("Gedatsu R alternative op05").
- **Quasi tutti i codici corrispondono a più stampe** nel database (Alternate Art, ristampe, promo):
  solo 1 annuncio su 83 si abbina a una carta sola. Per scegliere la stampa servono altri indizi del titolo
  (alt art, wanted, manga, SP, il set) e la lingua.
- La lingua si capisce solo per il 45% degli annunci (`jap`, `en`...): il resto non la dice.

## Limiti noti

- Non c'è ancora l'abbinamento alla stampa esatta: si salva il codice, non la carta (card "Abbinare annunci").
- Le regole sul rumore sono in `abbinamento.py`: sono state tarate su 191 annunci, vanno riviste con più dati.
- Le condizioni di Vinted (Nuovo con cartellino, Ottime, Buone...) non sono ancora collegate alle nostre (NM, EX...).
- Il prezzo salvato è quello senza protezione acquirenti. La spedizione non si legge dalla pagina.
- Il pilota non sa se un annuncio è davvero venduto: vede solo che sparisce.
