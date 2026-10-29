# 🎴 TCG Portfolio Tracker & Market Intelligence Platform

> Una piattaforma indipendente di tracciamento e valutazione di collezioni TCG e prodotti sigillati (*Pokémon*, *One Piece*, *Disney Lorcana*, ecc.), progettata per aggregare dati multi-mercato in Europa e fornire stime reali, trasparenti e calcolate al netto delle commissioni.

---

## 📌 Indice

1. [Visione del Progetto](#-visione-del-progetto)
2. [Il Problema vs La Nostra Soluzione](#-il-problema-vs-la-nostra-soluzione)
3. [Funzionalità Chiave](#-funzionalità-chiave)
4. [Architettura Tecnica](#-architettura-tecnica)
5. [Motore di Valutazione e Data Pipeline](#-motore-di-valutazione-e-data-pipeline)
6. [Modulo AI & Computer Vision](#-modulo-ai--computer-vision)
7. [Modello di Business & Piani](#-modello-di-business--piani)
8. [Roadmap di Sviluppo](#-roadmap-di-sviluppo)
9. [Installazione e Setup Locale](#-installazione-e-setup-locale)
10. [Disclaimer Legale](#-disclaimer-legale)

---

## 🚀 Visione del Progetto

Nel mercato attuale dei TCG, i collezionisti e gli investitori europei consultano piattaforme frammentate, prezzi sbilanciati su mercati statunitensi (dollari/TCGPlayer) e annunci privi di contestualizzazione geografica, di lingua e di condizione.

Questa applicazione unisce i dati di mercato locali (**Cardmarket**, **CardTrader**, **eBay EU**) con lo storico degli acquisti personali dell'utente per fornire una **dashboard finanziaria granulare ($P\&L$)** e una stima trasparente del valore reale del portafoglio.

---

## ⚖️ Il Problema vs La Nostra Soluzione

| Problema del Mercato | Impatto per il Collezionista | Soluzione dell'App |
| :--- | :--- | :--- |
| **Frammentazione dei prezzi** | Impossibile capire se un prezzo sia realistico per l’Europa. | Aggregazione di sorgenti europee con indicazione dell'intervallo di confidenza. |
| **Ignorate lingua e condizioni** | Una carta in italiano ha valori e liquidità totalmente diversi dalla controparte inglese. | Filtraggio e pricing specifico per lingua (IT, EN, JP, DE, FR, ES) e condizione (NM, EX, GD, LP). |
| **Confusione tra chiedi e venduto** | Gli annunci su eBay non corrispondono alle vendite concluse. | Separazione netta tra prezzi richiesti, transazioni reali e volumi di vendita. |
| **Assenza di calcolo del margine netto** | Il valore teorico non corrisponde ai soldi incassati. | Stima del **ricavo netto potenziale** detratte le commissioni di vendita ($10\% - 13\%$) e le spedizioni. |
| **Tracciamento manuale assente** | Nessuno traccia lo storico dei costi d'acquisto ($ROI$). | Registro delle transazioni: costo iniziale, spese accessorie, valore attuale e rendimento %. |

---

## 🛠 Funzionalità Chiave

### 1. Gestione del Portafoglio ($P\&L$)
* **Dashboard Finanziaria:** Tracciamento in tempo reale di Valore Totale, Costo di Acquisizione Totale, Profitto/Perdita Latente e Realizzato.
* **Supporto Singole e Sealed Product:** Tracciamento separato per carte singole, bustine, box sigillati, case, tin e carte gradate (PSA, BGS, GRAAD, AP).
* **Organizzazione Fisica:** Posizione salvabile per raccoglitori, scatole e cassette di sicurezza.

### 2. Motore di Pricing & Trasparenza
* **Stima con Intervallo di Confidenza:** Esempio: *Carta IT NM -> Stima € 100 (Fascia € 92 - € 108, Confidenza Alta)*.
* **Tracciabilità delle Fonti:** Mostra la data dell'ultimo aggiornamento dati, il volume di copie sul mercato e la provenienza della quotazione.

### 3. Strumenti Community & Utility
* **Wishlist & Alert Prezzo:** Notifiche push quando una carta scende sotto una soglia prestabilita o viene rifornita nei negozi.
* **Modalità Evento / Fiere:** Lista rapida di doppioni e cercati per agevolare gli scambi di persona durante gli eventi.
* **Privacy by Design:** Impostazione predefinita con dati d'acquisto e valore totale strettamente privati.

---

## 🏗 Architettura Tecnica

La piattaforma adotta un'architettura a microservizi modulari pensata per scalare sulle richieste di scraping e garantire alta velocità di rendering frontend.

```text
               ┌──────────────────────────────────────────┐
               │   Frontend App (Next.js / React Native)   │
               └────────────────────┬─────────────────────┘
                                    │ REST / GraphQL / WebSockets
               ┌────────────────────▼─────────────────────┐
               │           API Gateway / Backend          │
               │             (FastAPI / Python)           │
               └─────────┬──────────────────────┬─────────┘
                         │                      │
       ┌─────────────────▼────┐           ┌─────▼─────────────────┐
       │ PostgreSQL DB & Redis │           │ AI Visual & Grading   │
       │ (Portfolio & Cache)  │           │ Engine (PyTorch/OpenCV)│
       └──────────────────────┘           └───────────────────────┘
                         ▲
                         │ Worker Jobs (Celery / BullMQ)
       ┌─────────────────┴────────────────────────────────┐
       │             Data Ingestion & Scraping Pipeline   │
       │  ┌────────────────────────┐ ┌─────────────────┐ │
       │  │ Cardmarket Scraper     │ │ CardTrader API  │ │
       │  │ (Playwright + Proxies) │ │ (v2 REST API)   │ │
       │  └────────────────────────┘ └─────────────────┘ │
       └──────────────────────────────────────────────────┘
```

---

## 🧰 Stack Tecnico Scelto (MVP)

Decisioni prese per la prima versione, concentrata sul mercato italiano:

| Area | Scelta | Note |
| :--- | :--- | :--- |
| **Piattaforma** | Web responsive (**Next.js**) | Un solo codice per PC e telefono, nessuno store da approvare. App mobile in seguito. |
| **Backend** | **Python + FastAPI** | Adatto a scraping e calcolo dei prezzi. |
| **Database / cache** | **PostgreSQL** + **Redis** | In locale con Docker. |
| **Hosting MVP** | Frontend su Vercel, backend e DB su servizio gestito (es. Railway/Render) | Piani gratuiti o economici, si scala dopo. |
| **Prezzo di base** | **CardTrader** (offerte da tutti i paesi, in euro) | Il mercato di base che fa il prezzo: nessun filtro sui venditori. |
| **Mercato italiano** | `vinted.it` e `ebay.it` | Livello aggiuntivo: niente domini esteri, annunci con spedizione verso l'Italia. |

Rimandati: piani a pagamento, AI Card Lab, installazione automatica.

### Regole di dominio (lingua, condizione, finitura)

Le regole che identificano una carta sono in file YAML modificabili a mano:
[`backend/app/domain/dati/`](backend/app/domain/dati/LEGGIMI.md). La guida spiega come
cambiarle e come controllare che siano ancora valide (`pytest tests/test_regole.py`).

---

## 📊 Motore di Valutazione e Data Pipeline

L'aggregazione dei dati segue un algoritmo di normalizzazione rigido per prevenire distorsioni causate da annunci fake o outlier:

1. **Identificazione ed Estrazione:** Mappatura univoca di Set, Numero Carta, Rarità, Lingua e Finitura (Foil/Non-Foil).
2. **Scarto Outlier & Normalizzazione:** Rimozione delle offerte fuori mercato (es. spedizioni anomale o lotti multipli non identificati). Uso della mediana pesata anziché della media aritmetica semplice per evitare distorsioni:
   $$\text{Prezzo Stimato} = \text{Mediana}(\text{Prezzi Normalizzati})$$
3. **Frequenza di Aggiornamento:** 
   * **Prodotti Top/Monitorati:** Aggiornamento batch giornaliero.
   * **Catalogo Generico:** Aggiornamento on-demand su richiesta dell'utente.

---

## 🤖 Modulo AI & Computer Vision (AI Card Lab)

* **Riconoscimento Ottico (OCR & Layout Matching):** Riconoscimento rapido della carta tramite scatto fotografico fronte/retro, abbinando automaticamente set, numero e lingua.
* **Pre-Grading & Centratura:** Analisi visiva della centratura dei bordi tramite segmentazione geometrica sub-pixel. 
* **Scenari e Assistente Decisionale:** Generazione di scenari di mercato (Prudente, Centrale, Ottimistico) basati su volatilità e volumi recenti, esplicitando sempre l'incertezza dei dati.

---

## 💳 Modello di Business & Piani

| Piano | Prezzo Ipotetico | Funzionalità Incluse |
| :--- | :--- | :--- |
| **Base / Free** | **€ 0 / mese** | Tracciamento collezione limitato, ricerca carte, stima essenziale di mercato, storico breve. |
| **Plus** | **€ 4,99 - € 7,99 / mese** | Portafoglio illimitato, grafici P&L completi, alert prezzo, esportazione dati CSV, storico esteso. |
| **Premium AI** | **€ 9,99 - € 14,99 / mese** | Crediti per scansione AI, analisi avanzata centratura/difetti, report previsionali di mercato. |
| **Prime (Reseller/Trader)** | **€ 22,90 / mese** | Restock alert 24/7 su negozi online e bot di notifica arbitraggio in tempo reale. |

---

## 🗺️ Roadmap di Sviluppo

```text
[ Settimane 1-3 ]  ──► Validazione API/Scraping, studio dati e definizione database schema core.
[ Settimane 4-6 ]  ──► Prototipo UX/UI (Bento Grid Dashboard, Schede Carte, Intervalli di Prezzo).
[ Settimane 7-12 ] ──► MVP: Release limitata a 1 TCG principale (es. One Piece o Pokémon IT/EN).
[ Post-Launch ]    ──► Integrazione scanner AI, sealed product estesi e sistema di alert restock.
```

---

## 💻 Installazione e Setup Locale

### Requisiti Prerequisiti
* **Node.js** >= 18.x
* **Python** >= 3.11
* **PostgreSQL** & **Redis**
* API Keys abilitate per i provider selezionati (OpenRouter / Anthropic)

### 1. Clonare il Repository
```bash
git clone https://github.com/vostra-org/tcg-portfolio-app.git
cd tcg-portfolio-app
```

### 2. Avviare Postgres e Redis con Docker
Dalla radice del progetto:
```bash
cp .env.example .env           # su Windows: copy .env.example .env
docker compose up -d           # avvia PostgreSQL (5432) e Redis (6379)
docker compose ps              # verifica che i servizi siano "healthy"
docker compose down            # ferma i container (i dati restano nei volumi)
docker compose down -v         # ferma e cancella anche i dati
```

### 3. Configurare le Variabili d'Ambiente
Crea un file `.env` nella radice del progetto (oppure usa la copia di `.env.example`):
```env
# Configurazione Database
DATABASE_URL=postgresql://user:password@localhost:5432/tcg_db
REDIS_URL=redis://localhost:6379/0

# Backend API & Auth
SECRET_KEY=your_super_secret_jwt_key
ENVIRONMENT=development

# Provider LLM & AI Engine
OPENROUTER_API_KEY=sk-or-v1-your-openrouter-key
ANTHROPIC_API_KEY=sk-ant-api03-your-anthropic-key

# Scraper & Data Pipeline
CARDTRADER_TOKEN=your_cardtrader_api_token
PROXY_POOL_URL=http://your-proxy-provider.com:8080
```

### 3. Avvio Backend (FastAPI)
```bash
cd backend
python -m venv venv
source venv/bin/activate # Su Windows: venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head            # crea le tabelle (serve Postgres acceso, vedi backend/app/db/LEGGIMI.md)
python -m scripts.prepara_db --esempio   # oppure: tabelle + dati di prova, in un solo comando
uvicorn app.main:app --reload   # http://localhost:8000/health
pytest                          # test
ruff check . && ruff format .   # lint e formattazione
```

### 4. Avvio Frontend (Next.js / React Native)
```bash
cd frontend
npm install
npm run dev            # http://localhost:3000
npm run lint           # controllo codice
npm run format         # formattazione con Prettier
```

### 5. Vedere le carte (interfaccia provvisoria)
**Il modo più semplice (Windows):** apri Docker Desktop, aspetta che sia pronto e, da PowerShell nella
cartella del progetto:

```powershell
.\avvia.ps1
```

Avvia Postgres e Redis, aggiorna le tabelle, apre il backend e il frontend in due finestre e la pagina
su http://localhost:3000. Per fermare tutto chiudi le due finestre.

**A mano**, con Postgres e Redis accesi (`docker compose up -d`) e le tabelle create (`alembic upgrade head`):

```bash
cd backend && uvicorn app.main:app --reload   # API su http://localhost:8000 (documentazione su /docs)
cd frontend && npm run dev                    # pagina su http://localhost:3000
```

Prima volta o dati vecchi: `python -m scripts.job_giornaliero` (nella cartella `backend`) importa catalogo e
prezzi di CardTrader. Gli annunci Vinted compaiono solo dopo qualche passata del pilota
(`python -m scripts.vinted_pilota`, vedi `backend/app/mercato/LEGGIMI.md`).

La pagina è una versione provvisoria per vedere i dati: ricerca per nome o codice, filtro per set, solo carte
con prezzo CardTrader o con annunci Vinted, e una scheda per carta con i prezzi per lingua e condizione, gli
annunci Vinted con il codice, il confronto e il grafico Near Mint.

### 6. Aggiornare i dati con un doppio clic (Windows)
Nella cartella del progetto ci sono due file da aprire con il doppio clic. Controllano da soli che Docker
e il database siano accesi (e avviano Docker Desktop se serve) e poi lanciano l'aggiornamento:

| File | Cosa fa | Quanto dura | Quando |
| :--- | :--- | :--- | :--- |
| `aggiorna-cardtrader.bat` | Aggiorna catalogo e prezzi di tutte le carte da CardTrader e aggiunge il prezzo di oggi allo storico | circa 1 minuto | una volta al giorno |
| `lancia-vinted.bat` | Una passata del pilota Vinted su OP-01 (5 pagine, richieste lente) | circa 30 secondi | una o due volte al giorno |
| `scansione-vinted.bat` | Un giro della scansione Vinted carta per carta: 400 codici, fino a 3 pagine ciascuno | circa 30-40 minuti | 3-4 giri al giorno per il primo riempimento, poi uno |

Note:
- Il pilota Vinted è **spento di default**: se nel file `.env` manca `VINTED_ABILITATO=true`, lo script lo
  chiede e lo accende solo per quella volta, senza toccare il `.env`.
- Se hai lanciato Vinted da meno di 3 ore, lo script chiede conferma: una o due passate al giorno bastano.
- Se Vinted blocca, il pilota si ferma e non riprova per 6 ore: non insistere.
- Dopo l'aggiornamento ricarica la pagina delle carte (si avvia con `avvia.ps1`, vedi sopra).
- Gli script stanno nella cartella `strumenti/`; i `.bat` sono solo i pulsanti.

### 7. Database condiviso su Supabase e lavorare in due
Per l'MVP il database "vero" sta su Supabase (Postgres 17, regione Parigi). Il codice gira in locale sul
PC di ciascuno e punta allo stesso database. Il Postgres di Docker (punto 2) resta per provare le
migration prima di toccare Supabase.

**Collegarsi**
1. Chi si aggiunge al progetto viene invitato nell'organizzazione Supabase (*Team → Invite*): così vede il
   pannello senza usare l'account di un altro.
2. Dal pannello: *Connect → Direct → Session pooler* (quello IPv4, porta **5432**: la connessione diretta è
   solo IPv6 e da molte reti di casa non funziona; la porta 6543 non va bene per Alembic).
3. Nel proprio `.env` si mette `DATABASE_URL=postgresql://postgres.<ref-progetto>:<password>@<host-pooler>:5432/postgres`.
   Se la password ha caratteri speciali (`@ : / # ? %`) vanno scritti in codifica percentuale (`@` → `%40`).
4. La password del database passa da persona a persona con un gestore di password, **mai** in chat né nei
   commit. Se è finita dove non doveva, si cambia da *Project Settings → Database*.
5. Chiavi e token (CardTrader, eBay, `SECRET_KEY`) restano nel `.env` di ciascuno. Se nel `.env` ci sono due
   righe `DATABASE_URL`, vale l'ultima: per tornare al database locale si commenta quella di Supabase.

**Regole per non pestarsi i piedi**
- **Migration.** Lo schema è uno solo per tutti. Si prova prima sul Postgres locale (`alembic upgrade head`
  con la `DATABASE_URL` locale) e si applica a Supabase **solo dopo il merge su `main`**, a opera di una
  persona sola. Se due branch creano la stessa revisione (es. due `0020`), Alembic segnala più "teste":
  chi fa il merge per secondo rinumera la sua.
- **RLS.** Su Supabase le tabelle di `public` sono esposte dalle API pubbliche. Ogni tabella nuova deve
  avere `ALTER TABLE ... ENABLE ROW LEVEL SECURITY` (senza policy) nella sua migration, come fa la 0019. Il
  backend si collega come ruolo `postgres`, che non è soggetto all'RLS. Dopo ogni migration si controllano gli
  avvisi di sicurezza nel pannello (*Advisors*): devono restare solo quelli informativi.
- **Scansioni.** Le scansioni di Vinted ed eBay le lancia **un solo PC**. Il pilota Vinted prevede una
  scansione alla volta e uno stop di 6 ore dopo un blocco, e la quota eBay (2.500 chiamate al giorno) è una
  sola. Due scansioni insieme raddoppiano i rischi e consumano la quota in metà tempo.
- **Dati di prova.** Gli utenti di prova si registrano con un'email riconoscibile (es.
  `nome+test@example.com`) e si cancellano a fine prova: gli utenti veri non vanno toccati.
- **Spazio.** Il piano gratuito ha 500 MB e non fa backup: si guarda la dimensione ogni tanto (a fine
  ottobre 2026 era di circa 128 MB, la parte che cresce è `annunci`). Prima di mandare l'app alle prime
  persone si passa al piano Pro, o a un VPS, per avere i backup.

Quando il progetto passerà a un VPS (Hetzner) il database si sposta con un dump/ripristino e si cambia solo
`DATABASE_URL`: il codice non cambia.

---

## ⚖️ Disclaimer Legale

**TCG Portfolio App** è un progetto indipendente e non è affiliato, sponsorizzato o associato a *The Pokémon Company*, *Nintendo*, *Bandai*, *Disney*, *Riot Games*, *Cardmarket (Sammelkartenmarkt GmbH)* o *CardTrader*. Tutti i marchi, i nomi delle carte e le immagini registrate appartengono ai rispettivi proprietari.

Le società di grading (*PSA*, *Beckett/BGS*, *CGC*, *SGC*, *GRAAD*, *AP*) sono nominate solo per indicare chi ha valutato una carta: non c'è alcuna affiliazione né approvazione da parte loro. Le custodie e le etichette mostrate nell'app sono illustrazioni stilizzate, non usano i loro loghi e non riproducono certificati né codici di verifica.
