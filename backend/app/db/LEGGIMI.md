# Database

PostgreSQL, gestito con SQLAlchemy (modelli in [`modelli.py`](modelli.py)) e Alembic (migrazioni in
`backend/migrazioni/`).

## Le tabelle

| Tabella | Cosa contiene |
| :--- | :--- |
| `giochi` | Un gioco (Pokémon, One Piece...). Il `codice` è quello di `giochi.yaml`. |
| `set_carte` | Un'espansione, per esempio OP-01: Romance Dawn. |
| `carte` | **Una carta in una stampa precisa**: è l'oggetto con scheda, prezzo e grafico. Codice (es. OP01-051), nome, rarità, versione (Alternate Art, Foil Rare...), immagine, ID CardTrader / Cardmarket / TCGplayer. |
| `prezzi_giornalieri` | Il prezzo di una carta in un giorno, per lingua e condizione (minimo, mediana, massimo e numero di offerte). Una riga al giorno per carta/lingua/condizione/fonte: **è da qui che nasce il grafico**. |
| `annunci` | Vendite concluse (`venduto`) e annunci attivi (`in_vendita`) di eBay.it e Vinted.it. Per ora vuota. |

Mancano ancora: utenti e portafoglio, prodotti sigillati.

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

Le lingue di CardTrader (`jp`, `kr`, `zh-CN`) vengono tradotte nelle nostre (`ja`, `ko`, `zh`) con
gli alias di `lingue.yaml`. Il riepilogo per lingua e condizione esclude carte gradate, bundle e
prezzi non in euro (`app/prezzi/riepilogo.py`); gli outlier saranno compito del motore di stima.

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
