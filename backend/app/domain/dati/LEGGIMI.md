# Regole di dominio: lingua, condizione, finitura

Queste regole dicono all'app **come riconoscere e identificare una carta**. Sono usate dal
database, dal motore dei prezzi e dagli scraper di Vinted.it ed eBay.it. Sono scritte in file
di testo (YAML) pensati per essere **modificati a mano**, senza toccare il codice.

## I file

| File | Cosa contiene |
| :--- | :--- |
| `lingue.yaml` | Lingue (IT, EN, JP, DE, FR, ES...) e parole che i venditori usano per indicarle. |
| `condizioni.yaml` | Scala delle condizioni (MT, NM, EX, GD, LP, PL, PO), parole usate nelle inserzioni, frasi ambigue e corrispondenza con le condizioni di CardTrader. |
| `finiture.yaml` | Finiture (normale, foil/holo, reverse holo) e relative parole. |
| `giochi.yaml` | Giochi supportati (Pokémon, One Piece, Lorcana) e finiture che esistono per ciascuno. |
| `identificativo.yaml` | Come si compone l'ID univoco di una carta (gioco, set, numero, lingua, finitura). |

Ogni file ha in cima un commento che spiega i campi.

## Come modificare

1. Apri il file con un qualsiasi editor di testo.
2. Modifica **solo i valori**, mantenendo i rientri (gli spazi all'inizio riga) come sono.
3. Controlla di non aver rotto niente:

   ```bash
   cd backend
   pytest tests/test_regole.py
   ```

   Se qualcosa non va, il messaggio d'errore dice **in quale file e quale voce** correggere
   (per esempio: *l'alias 'ita' è usato sia per 'it' sia per 'en'*).
4. Fai una pull request come per qualsiasi altra modifica.

Dopo aver cambiato i file, il backend va riavviato per rileggerli.

## Esempi

**Un venditore scrive "perfette condizioni" e vogliamo che conti come NM**
Aggiungi `perfette condizioni` agli `alias` di NM in `condizioni.yaml`.

**Una parola può voler dire due condizioni diverse**
Non metterla negli alias. Aggiungila in fondo a `condizioni.yaml`, sotto `ambigui`,
con le condizioni possibili.

**CardTrader (o un'altra fonte di dati) usa una condizione diversa da come la intendiamo**
Cambia il codice a destra in `condizioni.yaml`, sotto `fonti`, e rilancia l'importazione
(`python -m scripts.job_giornaliero`): i prezzi già salvati vengono aggiornati. Se la fonte
inizia a usare una condizione nuova, l'importazione la segnala nel log come "senza corrispondenza".

**Una nuova lingua**
Copia un blocco di `lingue.yaml`, cambia `codice`, `etichetta`, `nome` e `alias`.

**Un nuovo gioco**
Copia un blocco di `giochi.yaml` e indica quali finiture esistono per quel gioco.

## Come ragiona il riconoscimento

- Maiuscole, accenti e punteggiatura vengono ignorati: `Française`, `FRANCAISE` e `francaise` sono uguali.
- Si cercano **parole intere**: l'alias `it` non viene trovato dentro `capitale`.
- Se un testo contiene più alias, **vince il più lungo**: "come nuova" batte "nuova",
  "near mint" batte "mint", "non holo" batte "holo".
- Una frase **ambigua** non è mai assegnata alla leggera: si applica la regola `se_ambigua`
  (di default si prende la condizione peggiore tra quelle possibili, per una stima prudente).
- Se un'informazione manca, si applica la regola `se_non_indicata` del file. Di default
  l'annuncio resta ma l'informazione risulta "non indicata", e sarà il motore di stima a decidere
  quanto fidarsi.

## Attenzione ai trabocchetti

- **Alias troppo corti o comuni.** `ex` è volutamente escluso dalle condizioni perché molte carte
  Pokémon si chiamano "… EX". `chi` è escluso dal cinese perché in italiano vuol dire "chi".
  Prima di aggiungere una sigla di due lettere, chiediti se compare nei nomi delle carte
  o nelle frasi comuni.
- **Lo stesso alias in due voci è un errore**, e il controllo automatico lo blocca.
- **Non cambiare i `codice`** dopo che ci sono dati salvati: sono memorizzati nel database e
  dentro gli ID delle carte. Si cambiano etichette, nomi e alias, non i codici.
- **Modificare `identificativo.yaml` cambia gli ID** di tutte le carte e richiede una migrazione.
- `MT` conta come `NM` (`confluisce_in`), quindi le carte "mint" non si dividono dalle "near mint".
- **La stessa parola può valere cose diverse in fonti diverse.** "Played" per CardTrader è `LP`,
  nel testo libero di un annuncio vale `PL`. Per questo la corrispondenza delle fonti sta in una
  sezione separata (`fonti`), con confronto esatto, e non negli `alias`.

## Decisioni ancora aperte

- **Primo TCG dell'MVP:** Pokémon o One Piece? Ora sono entrambi `attivo: true`;
  tieni attivo solo quello scelto.
- **Scala delle condizioni:** è quella di Cardmarket (MT, NM, EX, GD, LP, PL, PO) scritta a memoria
  e **da verificare** prima del lancio. La README parlava solo di NM, EX, GD, LP.
- **Corrispondenza con CardTrader:** decisa allineando le due scale posizione per posizione
  (Slightly Played = EX, Moderately Played = GD, Played = LP, Heavily Played = PL). È una
  scelta e non un'equivalenza esatta: da rivedere se i prezzi di EX e GD sembrano strani.
- **Comportamento di default** per lingua, condizione e finitura non indicate: oggi
  "sconosciuta". Valutare dopo i primi test sugli annunci reali.

## Cosa queste regole non coprono (ancora)

- **Edizione** (per esempio 1ª edizione Pokémon): cambia molto il prezzo ma non è una finitura.
  Va decisa a parte.
- **Carte gradate** (PSA, BGS, ...): hanno una scala propria e non rientrano nelle condizioni.
- **Normalizzazione di set e numero** (per esempio `025` contro `25`): per ora l'ID usa i valori
  come arrivano, in minuscolo.
- **Carte e annunci non pertinenti** (lotti, proxy, fake): sono nella card "Filtro anti-rumore".
