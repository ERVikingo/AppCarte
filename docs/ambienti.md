# Ambienti: locale, sviluppo, produzione

Il progetto usa **tre ambienti separati**. Ognuno ha il suo database, le sue chiavi e le sue regole. Lo scopo è
uno solo: quello che proviamo noi non deve mai poter rovinare i dati degli utenti veri.

## I tre ambienti

| | Locale | Sviluppo | Produzione |
|---|---|---|---|
| **Database** | Postgres in Docker (`tcg_db`, `localhost:5432`) | Supabase, progetto `appcarte-dev` | Supabase, progetto `appcarte-prod` |
| **A cosa serve** | Provare le migration e le cose rotte, senza conseguenze | Lavorare in due sugli stessi dati | Gli utenti veri |
| **Chi lo usa** | Ciascuno sul proprio PC | Tutti e due, dal proprio PC | Solo il sito online |
| **Utenti** | Di prova | Di prova (email tipo `nome+test@example.com`) | Veri: **non si toccano** |
| **Dove gira il codice** | PC di ciascuno | PC di ciascuno | Render (backend) e Vercel (frontend) |
| **Dove stanno i segreti** | `.env` del PC | `.env` del PC | **Solo** nei pannelli di Render, Vercel e GitHub |

Stato al 29 ottobre 2026: `appcarte-prod` ha lo schema aggiornato alla migration 0019, la sicurezza a livello
di riga (RLS) attiva su tutte le 25 tabelle, il catalogo e i prezzi copiati (8.251 carte, 99.101 prezzi
giornalieri, 167.264 annunci) e **0 utenti**. Occupa circa 97 MB dei 500 MB del piano gratuito.

## Regole

1. **Nel `.env` del PC ci sono solo database locale e di sviluppo.** Mai la `DATABASE_URL` di produzione. Se
   serve per un lavoro puntuale si usa un file temporaneo `.env.production.local` (è ignorato da git) e lo
   si cancella appena finito. **Unica eccezione:** chi lancia le scansioni Vinted tiene lì l'indirizzo di
   produzione anche tra un lancio e l'altro (vedi regola 3). Quel file lo legge solo `scansione-vinted.bat`:
   backend, migration e altri script continuano a usare il `.env`, cioè lo sviluppo.
2. **Ogni ambiente ha la sua `SECRET_KEY`.** Con la stessa chiave un token di sviluppo varrebbe in produzione.
   Si genera con `python -c "import secrets; print(secrets.token_urlsafe(64))"` direttamente sul proprio
   terminale e non si scrive in chat.
3. **Le scansioni di Vinted, eBay e CardTrader girano solo in produzione**, una per volta. Il pilota Vinted
   prevede una scansione alla volta e uno stop di 6 ore dopo un blocco; la quota eBay (2.500 chiamate al
   giorno) è una sola. In sviluppo si usano i dati già presenti. Durante l'MVP la scansione Vinted si lancia a
   mano due volte a settimana, a turno, con `scansione-vinted.bat`: scrive su `appcarte-prod`, si rifiuta di
   partire se trova un altro indirizzo e non applica migration.
4. **Mai copiare utenti di produzione in sviluppo** (né in locale). Se serve un caso reale per riprodurre un
   errore, si ricrea a mano con un utente di prova.
5. **Ogni tabella nuova attiva l'RLS** (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY`, senza policy) nella sua
   migration, come fa la 0019. Il backend si collega come ruolo `postgres`, che non è soggetto all'RLS; lo
   scopo è che le API pubbliche di Supabase non possano leggere le tabelle.
6. **Le password passano con un gestore di password**, mai in chat, in un commit o in uno screenshot. Se una
   password finisce dove non doveva, si cambia subito da *Project Settings → Database*.

## Come si fa una modifica allo schema

1. Si crea un branch e si scrive la migration in `backend/migrazioni/versions/`.
2. Si prova sul **database locale**: `alembic upgrade head` con la `DATABASE_URL` locale. Si prova anche
   `alembic downgrade -1` e di nuovo `upgrade head`.
3. Si apre la PR e, dopo la revisione, si fa il merge su `main`.
4. **Solo dopo il merge**, una persona sola applica la migration a **sviluppo** e controlla che l'app funzioni.
5. Poi la stessa persona la applica a **produzione**, con il database già pieno di utenti veri: si fa in un
   momento tranquillo e si controlla subito dopo (vedi sotto).

Se due branch creano la stessa revisione (per esempio due `0020`), Alembic segnala più "teste": chi fa il merge
per secondo rinumera la sua.

## Controlli dopo una migration in produzione

- Tutte le tabelle hanno l'RLS attiva: nel pannello SQL

  ```sql
  select count(*) as tabelle, count(*) filter (where rowsecurity) as con_rls
  from pg_tables where schemaname = 'public';
  ```

  I due numeri devono essere uguali.
- *Advisors → Security* nel pannello Supabase: devono restare solo gli avvisi informativi "RLS attiva senza
  policy". Qualsiasi avviso più grave va risolto prima di andare avanti.
- Si apre il sito, si fa il login con un utente di prova e si controlla il portafoglio.

## Collegarsi a uno degli ambienti

Dal pannello Supabase: *Connect → Direct → Session pooler* (IPv4, porta **5432**). La connessione diretta è solo
IPv6 e da molte reti di casa non funziona; la porta 6543 (transaction pooler) non va bene per Alembic.

```
DATABASE_URL=postgresql://postgres.<ref-progetto>:<password>@<host-pooler>:5432/postgres
```

Se la password ha caratteri speciali (`@ : / # ? %`) vanno scritti in codifica percentuale (`@` → `%40`).
Meglio ancora: scegliere una password di sole lettere e numeri, lunga almeno 20 caratteri.

Se nel `.env` ci sono due righe `DATABASE_URL` vale l'ultima. Per tornare al database locale si commenta quella
di Supabase. Prima di lanciare qualcosa di pesante o distruttivo, controlla **sempre** quale database stai
usando (il nome utente dell'URL contiene il codice del progetto).

## Cosa resta da fare

- **Guardia sugli script.** Gli script di scansione e di copia dovrebbero rifiutarsi di partire se la
  `DATABASE_URL` è di produzione e `ENVIRONMENT` non è `production` (e viceversa). Non è ancora fatto.
- **Catalogo e prezzi in produzione.** Il primo riempimento è stato fatto con una copia una tantum dal database
  locale. Da qui in poi i prezzi li aggiorna un job in produzione, il lunedì e il giovedì notte. Di Pokémon
  e Lorcana si tiene solo l'ultimo giorno, più lo storico Near Mint delle carte in portafoglio o in wishlist: un
  giorno di prezzi Pokémon pesa circa 68 MB (`STORICO_RIDOTTO`, vedi `backend/app/db/LEGGIMI.md`).
- **Piano e backup.** Il piano gratuito non fa backup e mette in pausa il progetto dopo circa una settimana senza
  traffico. Prima di mandare l'app alle prime persone si passa al piano Pro, oppure a un VPS (per esempio
  Hetzner) con un dump/ripristino: si cambia solo `DATABASE_URL`, il codice non cambia.
