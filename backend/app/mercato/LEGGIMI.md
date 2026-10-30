# Pilota Vinted.it (progetto privato)

Raccoglie dal catalogo di Vinted Italia gli annunci delle carte One Piece, per confrontare i prezzi
richiesti in Italia con il riferimento di CardTrader. **È un pilota, per uso privato.**

> Vinted non ha un'API pubblica per leggere il catalogo e i suoi termini d'uso vietano lo scraping
> senza autorizzazione (vedi `docs/studio-fattibilita-ebay-vinted.md`). Il pilota è stato scelto dal
> proprietario del progetto, che ne accetta il rischio. Un lancio pubblico richiede una nuova decisione.

## Regole del pilota

- **Spento di default.** Si accende con `VINTED_ABILITATO=true` nel file `.env`. Se la riga manca o è
  diversa, nessuna richiesta parte.
- **Richieste lente.** 3-5 secondi tra una pagina e l'altra, sempre. La passata per set fa poche richieste;
  la **scansione per codice** (sotto) ne fa molte di più, a giri: scelta esplicita del proprietario del
  progetto, del 27 ottobre 2026, per coprire tutte le carte del catalogo.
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
python -m scripts.vinted_pilota --per-codice             # tutto il catalogo, carta per carta
python -m scripts.vinted_pilota --per-codice --codici 50   # prova su pochi codici
python -m scripts.vinted_pilota --per-codice --codici 20 --pausa 0,0   # prova senza pause (solo prove)
python -m scripts.vinted_pilota --stato-scansione        # quanta parte del catalogo è già stata cercata
python -m scripts.vinted_pilota --misure                 # numeri per valutare il pilota
python -m scripts.vinted_pilota --riclassifica           # rilegge i titoli già salvati con le regole attuali
python -m scripts.vinted_pilota --campione campione.csv  # annunci abbinati da controllare a mano
python -m scripts.vinted_pilota --valuta campione.csv    # precisione dell'abbinamento sul campione
```

Impostazioni nel `.env` (tutte facoltative tranne l'interruttore):

| Variabile | Significato | Default |
| :--- | :--- | :--- |
| `VINTED_ABILITATO` | interruttore del pilota | spento |
| `VINTED_SET` | set da seguire, separati da virgola | `op01` |
| `VINTED_PAGINE` | pagine per passata (circa 96 annunci a pagina) | `5` |
| `VINTED_MODALITA` | `auto` (onesta, poi browser se bloccata), `onesto` (mai browser), `browser` | `auto` |
| `VINTED_ORARI` | orari delle passate dello scheduler | `09:30,15:30,21:30` |
| `VINTED_VERIFICHE_PER_GIRO` | pagine di annunci non più visti aperte a fine giro | `2000` |

Per farlo girare da solo, `python -m scripts.scheduler` (già usato per l'import di CardTrader) pianifica anche le
passate Vinted agli orari di `VINTED_ORARI`, ma solo se l'interruttore è acceso.

## Scansione per codice (tutte le carte)

La passata per set (`one piece op05`) vede solo gli annunci più recenti, e solo quelli che scrivono il set nel
titolo: molte carte di un set restano scoperte. La scansione cerca **ogni codice del catalogo**
(`one piece OP05-119`, circa 2.900 codici) e legge **tutte le sue pagine** (fino a 8; le ricerche più lunghe
provate finiscono a pagina 5, una pagina con meno di 90 annunci è l'ultima). Si lancia con doppio clic su
`scansione-vinted.bat` nella cartella del progetto: scrive sul database di **produzione**, il cui indirizzo sta
in `.env.production.local` (vedi `docs/ambienti.md`).

- **Un lancio, tutto il catalogo.** Circa 6 ore di ricerche (6 secondi a codice con le pause di sempre), poi il
  controllo qui sotto. Prima i codici mai cercati, dal più caro; poi quelli cercati da più tempo. Un codice cercato
  meno di 20 ore fa si salta. La tabella `ricerche_vinted` ricorda quando ogni codice è stato cercato.
- **Si può interrompere.** Il lavoro si salva dopo ogni codice: chiudere la finestra o un blocco di Vinted non
  fanno perdere niente, rilanciando riparte dal codice successivo. Un errore di rete non ferma il giro: quel
  codice si riprova in fondo; dopo 10 errori di fila il giro si ferma.
- **Pensato per un lancio al giorno**, sempre uno alla volta.

## Annunci venduti o tolti

La ricerca non dice se un annuncio è venduto: semplicemente non lo mostra più. Ma **non vederlo non basta**. Il
30 ottobre 2026, su 25 annunci non più comparsi nella ricerca del loro codice, 9 erano stati tolti, 10 non erano più
acquistabili e **6 erano ancora in vendita** (titoli scritti in modo che la ricerca non li trova, come `op 7-005`).

Per questo, **finito il giro**, si apre la pagina degli annunci non comparsi in nessuna ricerca del giro:

| La pagina risponde | Cosa vuol dire | Cosa si fa |
| :--- | :--- | :--- |
| 404 | tolto dal venditore | si cancella |
| `can_buy` falso | venduto (o riservato a un compratore) | resta come **vendita**: stato `venduto`, `data_evento` = quando si è visto |
| `can_buy` vero | ancora in vendita | resta, e torna in fondo alla fila dei controlli |
| altro (pagina cambiata, errori) | non si sa | resta, si ricontrolla al giro dopo |

- Si aprono al massimo 2.000 pagine a giro (`--verifiche`, circa 2 ore e mezza), dalle più vecchie; il resto si fa il
  giro dopo. Le stesse pause e le stesse regole sui blocchi delle ricerche.
- A giro interrotto o bloccato non si controlla niente: "non visto" vorrebbe dire solo "non ancora cercato".
- `can_buy` è stato provato su pochi annunci veri: se Vinted cambia la pagina l'esito diventa "non si sa" e non si
  cancella più niente. Se il numero di rimossi crolla a zero, è la prima cosa da guardare.
- I **venduti** sono le uniche vendite italiane che abbiamo: servono a validare i prezzi
  (`python -m scripts.valida_prezzi`, colonna `venduti_mediana`). Non si ricontrollano; se uno ricompare in
  una ricerca (era riservato e la vendita è saltata) torna in vendita. Il prezzo è quello chiesto: la cifra
  trattata tra i due non si vede.

## Cosa fa ogni passata

1. Cerca `one piece op01` (ordinato dai più recenti), legge le prime pagine.
2. Per ogni annuncio legge il titolo e ne ricava: **codice carta** (es. `OP01-051`), **lingua** e se è
   **rumore** (carta gradata, lotto, prodotto sigillato, accessorio, carta falsa, altro gioco).
3. Sceglie la **stampa esatta** tra quelle con lo stesso codice (`stampe.py`, vedi sotto) e la salva in
   `carta_id`, con il modo in cui l'ha scelta in `abbinamento`.
4. Salva nella tabella `annunci` (stato `in_vendita`) solo ciò che serve ai prezzi: gli annunci **scartati**
   (lotti, gradate, sigillati...) e quelli **senza codice** non si salvano. Restano gli abbinati a una carta e
   gli "incerti" (codice noto, stampa non decisa). Se un annuncio già salvato ora risulta da scartare, si cancella.
5. Gli annunci già visti vengono aggiornati (prezzo e `ultima_vista`), non duplicati; quelli rimasti uguali si
   segnano visti con una sola istruzione per pagina.
6. **Venduti o tolti.** Durante le ricerche non si cancella niente: il controllo a fine giro tiene i venduti e
   cancella i tolti (vedi "Annunci venduti o tolti").

## Cosa ha mostrato la prima passata (27 ottobre 2026, OP-01, 2 pagine)

- 2 richieste, entrambe **oneste** e andate a buon fine: `impersonate` non è servito.
- 191 annunci. Dopo la correzione delle regole: **120 tenuti come carte singole**, 71 scartati
  (39 gradate, 17 prodotti sigillati, 13 lotti, 1 accessorio, 1 altro gioco).
- **Il 69% delle carte tenute ha un codice nel titolo.** Il resto ha il nome ("Gedatsu R alternative op05").
- **Quasi tutti i codici corrispondono a più stampe** nel database (Alternate Art, ristampe, promo):
  solo 1 annuncio su 83 si abbina a una carta sola. Per scegliere la stampa servono altri indizi del titolo
  (alt art, wanted, manga, SP, il set) e la lingua.
- La lingua si capisce solo per il 45% degli annunci (`jap`, `en`...): il resto non la dice.

## Prova senza pause

`--pausa MIN,MAX` cambia la pausa tra le richieste (di solito 3-5 secondi). `--pausa 0,0` la toglie: serve solo
per prove brevi (20-100 codici). Senza `--modalita` si usa quella onesta, così al primo blocco la scansione si
ferma e non ci si ripresenta come un browser. Il blocco si ricorda su Redis (`docker compose up -d redis`): senza
Redis non si ricorda. Misure del 30 ottobre 2026, 20 codici, senza pause: 22 richieste in 59 secondi (2,7 secondi
a richiesta), nessun blocco.

## Pulizia degli annunci già salvati

```bash
python -m scripts.pulisci_annunci            # conta soltanto
python -m scripts.pulisci_annunci --esegui   # cancella gli scartati, i senza codice e gli spariti di eBay
```

Lo script scrive all'inizio su quale database lavora (utente e host): controllalo prima di `--esegui`.

## Falsi abbinamenti: come si sceglie la stampa

Lo stesso codice (OP01-051) esiste in più stampe (base, Alternate Art, WANTED, Full Art, pre-errata, promo,
ristampe) con prezzi anche 100 volte diversi. Abbinare per codice mescolava tutto. Ora (`stampe.py`):

- ogni stampa ha dei **tratti** presi da CardTrader (alt, manga, wanted, SP, set diverso da quello del codice...);
- il titolo dà degli **indizi** (alt art, AA, parallel, V2, wanted, SP, boxtopper, pre errata, For Asia, PRB01,
  "Pillars of Strength"...);
- restano le stampe con tutti i tratti detti e nessun altro tratto distintivo. Senza indizi resta la stampa base
  del set del codice;
- il **prezzo serve solo per scartare**: se è troppo lontano da CardTrader l'annuncio diventa `prezzo_anomalo`.
  Non si sceglie mai la stampa dal prezzo.

| `abbinamento` | Significato | Conta nei prezzi della stampa |
| :--- | :--- | :--- |
| `unica` | il codice ha una sola stampa | sì |
| `indizi` | il titolo indica la versione | sì |
| `presunta` | nessun indizio: stampa base, prezzo coerente | sì |
| `ambiguo` | il titolo non basta (o indica una versione che non c'è nel database) | no, mostrato a parte |
| `prezzo_anomalo` | una stampa sola, ma il prezzo è da un'altra stampa | no, mostrato a parte |
| `senza_carta` | il codice non è nel database | no |

Nella scheda di una stampa si vedono solo i suoi annunci; quelli incerti con lo stesso codice sono in un riquadro
a parte, fuori dai prezzi e dal confronto. Dopo aver cambiato le regole: `--riclassifica`.

**Sulla prima passata** (27 ottobre 2026, 102 carte singole con codice): 22 dal titolo, 25 presunte, 1 unica,
10 ambigue, 28 con prezzo anomalo (quasi tutte Alternate Art non dichiarate: "Sanji op01-013" a 15 €, base 0,18 €).

**La precisione va misurata** su un campione controllato a mano (`--campione`, poi `--valuta`): finché non c'è,
`presunta` è un'ipotesi ragionevole, non una certezza. Il file del campione resta fuori dal repository.

## Limiti noti

- La stampa non si riconosce dalla foto: un venditore che scrive solo il codice e mette un prezzo da base può
  vendere un'Alternate Art (finisce in `presunta`). Le foto sono la fase 3 della card dedicata.
- Le regole sul rumore sono in `abbinamento.py`: sono state tarate su 191 annunci, vanno riviste con più dati.
- Le condizioni di Vinted (Nuovo con cartellino, Ottime, Buone...) non sono ancora collegate alle nostre (NM, EX...).
- Il prezzo salvato è quello senza protezione acquirenti. La spedizione non si legge dalla pagina.
- `can_buy` falso non distingue "venduto" da "riservato": un riservato la cui vendita salta torna in vendita
  quando ricompare in una ricerca. Un 404 invece può essere anche una vendita, ma non si può dire: si cancella.


# eBay.it: annunci attivi (API Browse)

A differenza di Vinted, qui si usa un'**API ufficiale**: è lecita e gratuita. Dà solo gli **annunci
attivi** (prezzi richiesti): le vendite concluse non sono ottenibili in modo ufficiale (vedi
`docs/studio-fattibilita-ebay-vinted.md`). Codice in `app/mercato/ebay.py`.

## Cosa serve da te (una volta)

1. Un account sviluppatore su [developer.ebay.com](https://developer.ebay.com) e un **keyset di
   produzione** (non quello sandbox).
2. Metti `EBAY_CLIENT_ID` e `EBAY_CLIENT_SECRET` nel file `.env`. **Mai in chat né nei commit.**

```bash
python -m scripts.ebay_annunci --codice OP01-051   # prova su una carta: stampa i 10 annunci più economici
python -m scripts.ebay_annunci --scansione         # un giro sul catalogo (le carte più care per prime)
python -m scripts.ebay_annunci --stato             # quanta parte del catalogo è cercata
```

## Come lavora

- Token dell'applicazione (OAuth "client credentials"), rinnovato da solo.
- Una ricerca per codice carta (`one piece OP01-051`) sul marketplace `EBAY_IT`, con i filtri Italia:
  prezzo fisso (niente aste), spedizione verso l'Italia, oggetto in Italia, prezzi in euro.
- **Limite di chiamate**: si ferma da solo a `EBAY_CHIAMATE_AL_GIORNO` (default 2.500, il limite
  iniziale di eBay è 5.000). Il conteggio sta su Redis (o in memoria) e riparte ogni giorno. Il giro
  dopo riprende dal codice successivo: prima i codici mai cercati dal più caro, poi quelli cercati
  da più tempo (almeno 2 giorni fa).
- Si salvano in `annunci` (piattaforma `ebay_it`, stato `in_vendita`): titolo, prezzo, spedizione,
  condizione, data di pubblicazione e link (senza i parametri di tracciamento). **Niente nomi dei
  venditori né foto.**
- Gli annunci si abbinano alla stampa con le stesse regole di Vinted (codice nel titolo, indizi di
  versione, prezzo plausibile). Si tiene solo ciò che nomina il codice cercato; lotti, gradate e simili
  non si salvano. Dopo una ricerca arrivata in fondo ai risultati, gli annunci di quel codice non più visti
  si cancellano (come per Vinted).

## Da verificare con le chiavi vere

Il client è provato con risposte finte, non con eBay vero (le chiavi non c'erano): al primo lancio
controlla il nome dei filtri (`deliveryCountry`, `itemLocationCountry`, `buyingOptions`) e che
`--codice` restituisca annunci sensati.
