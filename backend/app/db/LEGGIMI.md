# Database

PostgreSQL, gestito con SQLAlchemy (modelli in [`modelli.py`](modelli.py)) e Alembic (migrazioni in
`backend/migrazioni/`).

## Le tabelle

| Tabella | Cosa contiene |
| :--- | :--- |
| `giochi` | Un gioco (Pokémon, One Piece...). Il `codice` è quello di `giochi.yaml`. |
| `set_carte` | Un'espansione, per esempio OP-01: Romance Dawn. |
| `prezzi_foil` | Prezzi della versione foil delle carte che esistono anche normali (Lorcana, `carte.foil_a_parte`). A parte da `prezzi_giornalieri`: la foil può costare anche il triplo. |
| `carte` | **Una carta in una stampa precisa**: è l'oggetto con scheda, prezzo e grafico. Codice (es. OP01-051), nome, rarità, versione (Alternate Art, Foil Rare...), immagine, ID CardTrader / Cardmarket / TCGplayer. |
| `prezzi_giornalieri` | Il prezzo di una carta in un giorno, per lingua e condizione (minimo, mediana, massimo e numero di offerte). Una riga al giorno per carta/lingua/condizione/fonte: **è da qui che nasce il grafico**. |
| `annunci` | Vendite concluse (`venduto`) e annunci attivi (`in_vendita`) di eBay.it e Vinted.it. Per ora vuota. |

Utenti e portafoglio: `utenti`, `impostazioni_privacy` (tutto privato di default), `ubicazioni`
(raccoglitore, scatola, cassaforte), `posizioni_portafoglio` (gli acquisti) e `vendite`.

### Prodotti sigillati e carte gradate

- **Sigillati** (bustine, box, case, tin, mazzi) stanno nella tabella `carte` con `tipo` diverso da
  `carta`: hanno set, nome, immagine e prezzi per lingua come le carte, sono nuovi per definizione
  (condizione NM, il codice carta è vuoto). Il catalogo e i conteggi mostrano solo le carte,
  a meno di chiedere `tipo=sigillati` (o un tipo preciso, o `tutti`). Li importa lo stesso lavoro
  giornaliero, dalle categorie di CardTrader (Booster Boxes, Boosters, Starter Decks, Tins, Cases &
  Displays, Bundles & Sets, Box Sets); gli accessori (sleeves, playmat, album...) restano fuori.
- **Gradate**: un acquisto con `societa_grading` (PSA, BGS, CGC, SGC, GRAAD, AP) e `voto` (1-10, a
  mezzo punto). I prezzi stanno a parte, in `prezzi_gradate` (per carta, lingua, società e voto):
  non si mescolano mai con quelli delle carte raw. Su CardTrader società e voto non sono un campo
  dell'offerta ma stanno nella descrizione del venditore, e si leggono da lì
  (`app/prezzi/gradate.py`): se non è chiaro l'offerta non entra nei prezzi.
- Una gradata si valuta con i prezzi delle gradate: se non c'è nessun prezzo per quella società e
  quel voto, il valore manca (non si ripiega sul prezzo della raw).

## Scelte da conoscere

- **Le versioni sono carte diverse.** Come su CardTrader, "Alternate Art" o "Foil Rare" sono carte
  separate con lo stesso codice. La lingua e la condizione non stanno nella carta, ma nei prezzi.
- **Non salviamo le singole offerte.** Sarebbero milioni di righe al giorno. Salviamo il riepilogo
  del giorno già calcolato.
- **Condizione.** `condizione_originale` è il testo della fonte (es. "Near Mint"). `condizione` è il
  nostro codice (NM, EX...) e resta vuota finché non è decisa la corrispondenza tra le scale.
- **Venduto e in vendita non si mescolano.** Un vincolo del database accetta solo questi due stati.
- **I prezzi sono in euro** (`valuta`), con due decimali.

## Riempire il database

Con Postgres acceso, le migrazioni applicate e il token CardTrader nel `.env`:

```bash
python -m scripts.importa_catalogo --set op01   # un solo set, per provare
python -m scripts.importa_catalogo              # tutti i set di One Piece
```

Si può rilanciare quando si vuole, ed è pensato per girare **una volta al giorno**: aggiorna le
carte, aggiunge quelle nuove e scrive il prezzo del giorno (se per oggi c'è già lo aggiorna, senza
duplicare). Rilanciato ogni giorno, costruisce lo storico dei grafici. Un set in errore non ferma
gli altri. Il lavoro è in [`app/importazione/cardtrader.py`](../importazione/cardtrader.py).

### Aggiornamento automatico ogni giorno

Il lavoro giornaliero (`app/lavori/import_giornaliero.py`) fa lo stesso import ma in modo adatto a
girare da solo: prende un **blocco su Redis** (due esecuzioni non si sovrappongono) e **riprova una
volta** i set andati in errore. Si usa in due modi:

```bash
python -m scripts.scheduler        # resta acceso e lo esegue ogni giorno all'ora stabilita
python -m scripts.job_giornaliero  # lo esegue una volta e termina (per il cron di un hosting)
```

Impostazioni nel `.env` (tutte facoltative):

| Variabile | Significato | Default |
| :--- | :--- | :--- |
| `IMPORT_ORARIO` | ora di esecuzione, formato `HH:MM` | `03:30` |
| `IMPORT_FUSO` | fuso orario | `Europe/Rome` |
| `IMPORT_GIOCHI` | giochi da aggiornare, separati da virgola | `one piece` |
| `STORICO_RIDOTTO` | giochi di cui si tiene solo l'ultimo giorno di prezzi, più lo storico Near Mint delle carte in portafoglio o in wishlist (codici separati da virgola, vuoto = storico completo per tutti) | `pokemon` |
| `IMPORT_AL_AVVIO` | `true` = esegue subito all'avvio dello scheduler | `false` |

Lo scheduler va tenuto acceso: sul PC finché non lo chiudi, in produzione come servizio sempre
attivo (un "worker"). In alternativa si può far lanciare `job_giornaliero` al cron dell'hosting.
Un errore in una esecuzione finisce nel log e non ferma lo scheduler.

### Cache Redis

Le chiamate a CardTrader passano da una cache su Redis (`REDIS_URL` nel `.env`): il catalogo
resta 24 ore, le offerte 3 ore. Se un'importazione si interrompe e riparte, i set già scaricati
arrivano dalla cache senza nuove richieste e senza rischiare i limiti di CardTrader. Se Redis non
è acceso l'app funziona lo stesso, solo senza cache e senza blocco (c'è un avviso nel log).

Anche le risposte delle API del catalogo (`/api/carte`, `/api/carte/{id}`) stanno in cache per 5
minuti. Il giorno dei prezzi fa parte della chiave: dopo l'aggiornamento giornaliero le risposte
vecchie non si usano più. Gli stessi contatori su Redis limitano le richieste: 240 al minuto per
IP sul catalogo, 300 al minuto per utente loggato sulle API private (risposta 429 con `Retry-After`).

Le lingue di CardTrader (`jp`, `kr`, `zh-CN`) vengono tradotte nelle nostre (`ja`, `ko`, `zh`) con
gli alias di `lingue.yaml`. Il riepilogo per lingua e condizione esclude carte gradate, bundle e
prezzi non in euro (`app/prezzi/riepilogo.py`); gli outlier saranno compito del motore di stima.

## Preparare un database vuoto

Un solo comando, dalla cartella `backend` e con Postgres acceso (`docker compose up -d`):

```bash
python -m scripts.prepara_db             # crea o aggiorna le tabelle (migrazioni)
python -m scripts.prepara_db --esempio   # in più carica dati di prova
```

I dati di esempio ([`dati_esempio.py`](dati_esempio.py)) sono inventati: 4 carte di OP-01 (anche
due stampe dello stesso codice), una settimana di prezzi, 4 annunci Vinted (uno scartato perché
gradato), un utente `demo@example.com` con un portafoglio e una vendita. Si caricano **solo se il
database non ha ancora carte**, quindi non si mescolano al catalogo vero di CardTrader.
Per vederli di nuovo si ricrea il database (`docker compose down -v` e di nuovo `up -d`).

## Come si usa

Dalla cartella `backend`, con Postgres acceso (`docker compose up -d` dalla radice del progetto):

```bash
alembic upgrade head                          # crea o aggiorna le tabelle
alembic downgrade -1                          # annulla l'ultima migrazione
alembic revision --autogenerate -m "cosa"     # crea una migrazione dopo aver cambiato modelli.py
alembic check                                 # verifica che modelli e database coincidano
```

Dopo ogni modifica a `modelli.py` si crea una migrazione, si **legge** il file generato e solo
dopo si applica.
