# Validazione dei prezzi su un campione reale

Data: 30/10/2026 · campione di 50 carte One Piece · dati in `docs/validazione/prezzi-2026-10-30.csv`
Per rifarla: `cd backend; python -m scripts.valida_prezzi` (stesso seme = stesso campione).

## In breve

- Il **"vale oggi"** dell'app (mediana delle 3 offerte CardTrader più basse, Near Mint) coincide
  con il prezzo dei **venditori italiani** su 36 carte su 47: errore medio **3,5%**, mediano
  **0%**, il 94% entro ±20%.
- Tra le formule provate è la migliore: il minimo e la mediana delle 5 più basse sbagliano di
  più (9%), la mediana di tutte le offerte sovrastima di oltre l'80%.
- Da un giorno all'altro si sposta del **2,7%** in media. È stabile con 10 offerte o più (2,3%),
  ballerino con 3-9 offerte (5,6% in media, fino al 35%).
- Rispetto agli **annunci Vinted** puliti (8 carte) l'errore mediano è del **17,6%**, con l'app un
  po' sotto (−6,5%). È normale: su Vinted si chiede un prezzo trattabile, non quello di vendita.
- I problemi veri sono tre: le carte con **1-2 offerte** (il valore è l'unica offerta), gli
  **annunci Vinted sbagliati** (una rivista con la promo passava per la carta) e le **carte da
  0,11 €** (prezzo minimo di CardTrader, che su Vinted nessuno vende singole).

## Cosa non c'è, e perché

La card chiedeva il confronto anche con **Collector** (l'app Collectr) e con le **vendite reali
in Italia**. Non è stato possibile:

- **Collectr** mostra i prezzi solo dentro l'app, con un account; **Cardmarket** e
  **PriceCharting** rifiutano le letture automatiche (403, protezione anti-bot), che non abbiamo
  aggirato.
- **Vendite concluse**: nei nostri dati non ci sono. La scansione Vinted di produzione cancella
  gli annunci finiti invece di tenerli come venduti, e in locale ci sono solo annunci in vendita.

Quindi questo report misura quanto il valore dell'app è **vicino al mercato italiano dei prezzi
richiesti** (CardTrader italiano e Vinted), non quanto è vicino ai prezzi di vendita. Per quello
servono le vendite (vedi "Prossimi passi").

## Il campione

50 carte, stratificate per rarità e divise tra inglese (26) e giapponese (24), scelte a caso con
seme fisso tra quelle con un prezzo CardTrader Near Mint; quelle con annunci Vinted abbinati sono
entrate per prime, per avere il confronto italiano.

| Gruppo | Carte | Esempi |
|---|---:|---|
| Comuni e non comuni | 10 | You Can Be My Samurai!! OP01-055, Otama OP01-006 Full Art |
| Rare e leader | 9 | Luffy & Ace ST30-001, Doflamingo OP01-073 |
| Super Rare | 8 | Sanji OP10-005, Boa Hancock ST17-004 |
| Secret / Special / Treasure | 8 | Nami OP01-016 SP, Tashigi OP14-029 SP |
| Alternate Art | 8 | Trafalgar Law OP01-047, Roronoa Zoro OP01-001 |
| Promo | 7 | Bartolomeo P-029, Uta Gift Collection 2023 |

Valori da 0,11 € a 800,64 € (mediana 2,89 €); 13 carte valgono 0,11 €, il minimo di CardTrader.

## Fonti di confronto

1. **Venditori italiani su CardTrader**: le offerte di oggi (API ufficiale, le più economiche
   per carta) dei soli venditori con sede in Italia, con la stessa formula. Sono il **68%** delle
   1.793 offerte del campione: CardTrader, per queste carte, è già in gran parte mercato italiano.
2. **Annunci Vinted** abbinati alla stessa carta e lingua (prezzo + spedizione, se indicata).
3. **Il valore di due giorni prima** (import del 28/10), per misurare quanto si muove.

## Risultati

### Formule a confronto, rispetto ai venditori italiani (47 carte con almeno 3 offerte italiane)

| Formula | Errore medio | Errore mediano | Entro ±20% |
|---|---:|---:|---:|
| **App: mediana delle 3 più basse** | **3,5%** | **0%** | **94%** |
| Seconda offerta più bassa | 3,5% | 0% | 94% |
| Minimo | 9,0% | 1,4% | 83% |
| Mediana delle 5 più basse | 9,4% | 0,2% | 87% |
| Mediana di tutte (fino a 25) | 129,1% | 81,8% | 21% |

La mediana di 3 e la seconda più bassa sono la stessa cosa: si tiene quella dell'app.

### Per gruppo di rarità (app rispetto ai venditori italiani)

| Gruppo | Errore medio | Entro ±20% | Si muove in 2 giorni |
|---|---:|---:|---:|
| Comuni | 2,1% | 90% | 0,5% |
| Rare e leader | 2,6% | 100% | 0,4% |
| Super Rare | 5,8% | 88% | 3,9% |
| Segrete | 4,2% | 100% | 5,3% |
| Alternate Art | 1,8% | 100% | 3,9% |
| Promo | 6,0% | 80% | 2,9% |

### Annunci Vinted

14 carte hanno annunci Vinted nella stessa lingua. Sei vanno tolte dal confronto: cinque valgono
meno di 1 € (su Vinted una carta singola si chiede a 1-2 €: in percentuale lo scarto è enorme, in
euro è poco più di un euro) e una è una rivista. Sulle otto restanti:

| Carta | App | Vinted | Scarto |
|---|---:|---:|---:|
| Tony Tony Chopper OP08-007 AA (en) | 23,40 € | 22,90 € | +2% |
| Portgas D. Ace P-028 (en) | 23,76 € | 25,00 € | −5% |
| Bartolomeo P-029 (en) | 40,41 € | 43,99 € | −8% |
| Yamato ST09-012 (en) | 20,96 € | 25,00 € | −16% |
| Kin'emon OP01-040 AA (ja) | 5,95 € | 5,00 € | +19% |
| Uta OP01-005 Gift Collection (en) | 13,36 € | 17,00 € | −21% |
| Kaido OP01-061 AA (ja) | 30,36 € | 55,00 € | −45% |
| Nami OP01-016 For Asia (ja) | 300,64 € | 140,00 € | +115% |

Errore mediano 17,6%, distorsione −6,5% (l'app sta sotto ai prezzi chiesti su Vinted). Le prime sei
sono vicine: Vinted chiede dal 2% al 20% in più, come ci si aspetta da prezzi trattabili. Il
Kaido a 55 € è un venditore che chiede molto (la base giapponese vale circa 2 €, quindi è proprio
l'Alternate Art). La Nami "For Asia" è il caso delle offerte uniche: su CardTrader c'è **una sola
offerta**, a 300,64 €, e il valore dell'app è quella.

## Casi anomali

- **Una o due offerte** (3 carte: Nami For Asia 1 offerta, Kaido Treasure Cup 1, Uso-Hachi
  ST18-001 2): il valore è il prezzo di chi vende, non del mercato. L'app lo segnala già nella
  scheda ("da 1 offerta", confidenza bassa).
- **Poche offerte care**: la Nami OP01-016 Special Rare inglese è passata da 1.000,64 € a
  650,64 € in due giorni, con 5 offerte. Quando la più economica viene venduta il valore salta.
- **Carte da 0,11 €**: è il prezzo minimo di CardTrader, dove si vendono a lotti. Il valore è
  giusto per la collezione, ma chi vende una comune da sola non ricava 0,11 €.
- **Abbinamenti Vinted**: un annuncio "Weekly Shonen Jump N.33 2026 + Promo Luffy P-159" a 45 €
  era abbinato alla carta (che vale 8 €). Corretto (sotto).

## Correzioni fatte

1. **Annunci Vinted di riviste esclusi**: nuovo motivo di scarto "rivista" (rivista, magazine,
   "Jump N. 33", "V Jump vol 12"...). Il nome della rivista da solo resta permesso, perché è
   anche la versione della carta ("Luffy Saikyo Jump promo"). Con 5 casi nei test.
2. **Formula del "vale oggi" confermata**: la mediana delle 3 più basse resta, perché è la più
   vicina ai venditori italiani tra quelle provate. Il motore con i pesi (`app/prezzi/stima.py`:
   vendite ×3, offerte italiane ×1,5) non è ancora usato per il valore mostrato; senza vendite
   vere non ci sono dati per tararlo.
3. **Script di validazione** (`backend/scripts/valida_prezzi.py`), ripetibile: stesso campione con
   lo stesso seme, così il confronto si può rifare dopo ogni modifica, anche sul database di
   produzione dove gli annunci Vinted sono molti di più.
4. **Le vendite Vinted ora si tengono**: a fine giro la scansione salva gli annunci non più
   acquistabili come "venduto", con la data, invece di cancellarli (quelli tolti, 404, si
   cancellano ancora). Lo script li confronta già a parte (`venduti_mediana`, "vs_venduti").

## Prossimi passi consigliati

- **Rifare la validazione con le vendite**: tra 2-3 settimane di scansioni su produzione rilanciare
  `python -m scripts.valida_prezzi` sul database di produzione e tarare i pesi del motore di stima
  sulle vendite vere.
- **Collector e Cardmarket**: copiare a mano i loro prezzi per le 50 carte del CSV (dall'app
  Collectr e dal browser) e aggiungerli come colonne; lo script calcola il resto.
- **Carte con poche offerte**: valutare una media dei valori degli ultimi giorni quando le offerte
  sono meno di 10, per evitare salti come quello della Nami; servono più giorni di storico per
  misurarlo.
- **Carte sotto 1 €**: nella scheda, al posto di "se vendi" una nota "si vende a lotti".
