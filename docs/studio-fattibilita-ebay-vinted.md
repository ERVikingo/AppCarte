# Studio di fattibilità: dati da eBay.it e Vinted.it

*Redatto il 25 ottobre 2026. Serve a decidere **come** ottenere le vendite e gli annunci italiani per
confrontarli con il prezzo di riferimento di CardTrader. Non è una consulenza legale.*

## Decisione

**25 ottobre 2026: scelta l'opzione B.** Il progetto per ora è **privato** (uso personale e di un gruppo ristretto).

Cosa cambia in pratica:
- Il pilota Vinted parte, con le regole di progetto elencate in fondo (isolato, solo i dati che servono, niente nomi utente né foto,
  richieste lente, un interruttore per spegnerlo, nessun tentativo di aggirare i blocchi: se arriva un blocco ci si ferma).
- Su eBay.it si usa l'API ufficiale per gli annunci attivi. Le vendite concluse non si ottengono con lo scraping.
- Un lancio **pubblico** richiede una nuova decisione, con il parere di un legale.

## In sintesi

| | eBay.it | Vinted.it |
| :--- | :--- | :--- |
| **Dato utile** | Vendite concluse (il migliore) e annunci attivi | Solo annunci attivi (prezzi richiesti) |
| **Via ufficiale** | Annunci attivi: sì (API Browse). Vendite concluse: **no**, riservata a partner | **Nessuna** per leggere il catalogo |
| **Scraping tecnicamente** | Possibile ma contrastato da protezioni anti-bot | Possibile (lo hai già fatto con il tuo bot) |
| **Scraping come regole d'uso** | Vietato dal contratto e da `robots.txt` | Vietato dai termini d'uso (versione UK verificata) |
| **Rischio** | Alto | Medio-alto |

**Cosa propongo** (dettagli in fondo):
1. **eBay.it, annunci attivi**: usare l'API ufficiale Browse. È lecita e gratuita.
2. **eBay.it, vendite concluse**: non fare scraping. Provare un servizio a pagamento su poche carte per vedere se copre eBay.it e
   se ne vale il costo.
3. **Vinted.it**: pilota piccolo e isolato (2-3 passate al giorno), tenendo solo i dati che servono,
   e **chiedere intanto un permesso a Vinted**. La decisione sul lancio pubblico va presa con un legale.

## Le due cose che contano di più

- **I "prezzi di vendita" veri esistono solo su eBay.** Vinted mostra solo il prezzo richiesto, e un annuncio venduto
  scompare. Si può **stimare** una vendita da un annuncio che sparisce tra due passate, ma è un'ipotesi: sparisce
  anche se il venditore lo toglie. Con 2-3 passate al giorno la precisione temporale è di 8-12 ore.
- **Fattibilità tecnica e permesso sono due domande diverse.** Che il tuo bot funzionasse dimostra che tecnicamente si può.
  Non dice se si può farne un prodotto che ripubblica dati.

## eBay.it

**Cosa si può fare con le API ufficiali**

| API | Cosa dà | Accesso |
| :--- | :--- | :--- |
| Browse | Solo **annunci attivi**; il marketplace italiano si seleziona con `EBAY_IT` | Aperta agli sviluppatori. Limite iniziale riportato: **5.000 chiamate al giorno**, aumentabile con una verifica di eBay. Accesso in produzione soggetto a controlli |
| Marketplace Insights | **Vendite concluse** degli ultimi ~90 giorni | **Riservata**: secondo le fonti trovate non accetta nuove richieste e va ai grandi partner |
| Finding (`findCompletedItems`) | Vendite concluse | **Chiusa il 5 febbraio 2025** |

Quindi l'unico dato "reale" (le vendite) non è disponibile in modo ufficiale a un progetto come il nostro.

**Scraping di ebay.it**
- Il contratto d'uso di eBay vieta di usare "robot, spider, scraper, strumenti di data mining" senza il loro permesso, vieta di
  aggirare le misure tecniche e di imporre un carico sproporzionato, e vieta di commercializzare i dati di eBay.
- Il `robots.txt` di ebay.it blocca le pagine di ricerca `/sch/` per i crawler generici, ed è proprio lì che stanno i filtri "venduti".
- Secondo un fornitore di scraper, eBay protegge la ricerca con un sistema anti-bot e servono proxy residenziali. Fonte interessata, non verificata.

**Servizi a pagamento per le vendite eBay**
Esistono servizi che vendono i dati delle vendite concluse (SoldComps, CompsAPI, scraper su Apify). Sono in gran parte pensati per eBay USA,
prezzi non verificati (si parla di abbonamenti anche molto alti) e **non so se coprano ebay.it per le carte One Piece**.
Va provato su poche carte prima di considerarlo.

## Vinted.it

- **Nessuna API pubblica per leggere il catalogo.** L'unica API ufficiale è quella "Pro", riservata a venditori professionali selezionati, serve a
  gestire il proprio inventario (inserzioni, notifiche) e non risulta offrire la ricerca nel catalogo.
- **Gli endpoint interni** del sito sono quelli usati dai bot non ufficiali: funzionano ma non sono documentati e possono cambiare o
  bloccarti senza preavviso.
- **Termini d'uso** (versione UK, che è quella che ho potuto leggere): vietano bot, programmi di scraping, crawler e data mining
  senza autorizzazione, e vietano di copiare o commercializzare i contenuti senza consenso scritto. **La versione italiana non
  sono riuscito a leggerla** (si carica dinamicamente): è probabile sia equivalente ma va controllata.
- **`robots.txt` di vinted.it**: non vieta il catalogo ai crawler generici (vieta area membri, checkout, messaggi), blocca
  tutti i crawler di intelligenza artificiale e dice che gli automatismi non possono creare account né comprare, e che le violazioni
  "possono essere bloccate o segnalate per vie legali".
- **Dati personali**: annunci, nomi utente e foto sono dati dei venditori. Meglio non conservare nomi utente e foto.

## Aspetti legali, in breve

- In Europa un sito può vietare lo scraping **per contratto** anche quando i dati non sono protetti da diritto d'autore o dal diritto sui
  database (sentenza della Corte di giustizia *Ryanair contro PR Aviation*, C-30/14). Se la clausola è valida lo decide la legge nazionale.
- Un conto è uno strumento personale che avvisa te di un'occasione, un altro è un prodotto pubblico che raccoglie e mostra dati di altri.
  Per questo la decisione sul lancio va presa con un legale: è già nella card "Privacy, GDPR e disclaimer legale".

## Opzioni

| | Cosa | Pro | Contro |
| :--- | :--- | :--- | :--- |
| **A. Solo canali ufficiali** | API Browse per eBay (annunci attivi). Nessun dato di Vinted né vendite eBay | Lecito, stabile | Perdiamo l'obiettivo principale: le vendite reali e Vinted |
| **B. Ufficiale + pilota** *(consigliata)* | A, più un pilota Vinted piccolo e isolato, più la prova di un servizio a pagamento per le vendite eBay, più la richiesta di permesso a Vinted | Si impara cosa vale il dato prima di impegnarsi | Il pilota viola comunque i termini di Vinted finché non c'è il permesso |
| **C. Scraping di entrambi** | Come il tuo bot, esteso a eBay | Massimo dato | Rischio alto di blocco e di contenziosi, fragile |

## Raccomandazione

**Opzione B**, in quest'ordine:

1. **Subito (lecito):** raccolta annunci attivi eBay.it con l'API Browse, per le carte One Piece, con abbinamento per codice.
2. **Pilota Vinted** su un solo set (OP-01), 2-3 passate al giorno come il tuo bot, con queste regole di progetto:
   - raccolto isolato in un modulo che si spegne con un interruttore;
   - si salvano solo i campi che servono (titolo, prezzo, spedizione, stato, data), **niente nomi utente né foto**;
   - nel prodotto si mostrano **aggregati** (mediane, fasce, numero di annunci) e non gli annunci copiati uno a uno;
   - nessun accesso con account, nessuna azione, richieste lente.
3. **Misurare nel pilota**: quanti titoli contengono il codice della carta (per One Piece è probabile ma **da verificare**), quanti si
   abbinano con certezza, quanto spesso l'accesso viene bloccato, e se la sparizione degli annunci è un buon segnale di vendita.
4. **In parallelo:** chiedere a Vinted un permesso o una collaborazione, e provare su poche carte un servizio a pagamento per le vendite eBay.
5. **Prima del lancio pubblico:** parere di un legale sull'uso dei dati di Vinted ed eBay.

## Cosa non ho verificato

- Il testo **italiano** dei termini di Vinted (ho letto la versione UK).
- La pagina ufficiale eBay su Marketplace Insights: lo stato "riservata, nuove richieste non accettate" viene da forum e blog, non da eBay.
- I limiti ufficiali dell'API Browse per `EBAY_IT` e i filtri esatti disponibili.
- Se i servizi a pagamento coprono ebay.it, e i loro prezzi.
- Se i titoli degli annunci contengono davvero il codice carta: è un'ipotesi da misurare nel pilota.

## Domande aperte per te

1. Il tuo bot Vinted: come leggeva gli annunci, con quale libreria o endpoint, ogni quanto veniva bloccato, quante carte seguiva?
2. Il progetto resterà **privato** (uso personale e di un gruppo) o è pensato per un **lancio pubblico**? Cambia molto il rischio.
3. Sei disposto a spendere per un servizio di vendite eBay se copre ebay.it?

## Fonti

- eBay, [pagina del programma sviluppatori (5.000 chiamate/giorno)](https://developer.ebay.com/api-docs/buy/marketplace-insights/overview.html)
- eBay, [dismissione delle API](https://developer.ebay.com/docs/api-deprecation) (Finding API il 5 febbraio 2025)
- eBay, [contratto d'uso, sezioni 3 e 10](https://www.ebay.com/help/policies/member-behaviour-policies/user-agreement?id=4259)
- eBay Italia, [robots.txt](https://www.ebay.it/robots.txt)
- Forum eBay, [accesso a Marketplace Insights](https://community.ebay.com/forum/talk-to-your-fellow-developers-57970/topic/marketplace-insights-api-access-168586/) (non ufficiale)
- Guide non ufficiali: [dati venduti con l'API eBay](https://compsniper.com/guides/get-sold-items-ebay-api), [alternative](https://sold-comps.com/alternatives), [scraper eBay su Apify](https://apify.com/lulzasaur/ebay-sold-scraper.md)
- Vinted, [termini d'uso UK v12](https://legal-assets.vinted.com/legal/terms/gb/en-GB/terms-and-conditions-v12.pdf)
- Vinted Italia, [robots.txt](https://www.vinted.it/robots.txt)
- Vinted, [integrazioni Pro](https://vinted.co.uk/pro/integrations)
- Guida non ufficiale: [scraping di Vinted nel 2026](https://dev.to/datakaz/how-to-scrape-vinted-in-2026-without-getting-blocked-2a59)
- Sentenza [Ryanair contro PR Aviation](https://www.medialaws.eu/ecj-clarifies-database-directive-scope-in-screen-scraping-case/)
