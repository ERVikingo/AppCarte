# Messa online: Render, Vercel e GitHub Actions

Per l'MVP il sito sta online a costo zero:

| Pezzo | Dove | Costo |
|---|---|---|
| Database | Supabase `appcarte-prod` (vedi [ambienti.md](ambienti.md)) | 0 € (piano gratuito) |
| Backend (FastAPI) | Render, servizio web gratuito, descritto da `render.yaml` | 0 € |
| Frontend (Next.js) | Vercel Hobby, cartella `frontend` | 0 € |
| Aggiornamento dei prezzi (lunedì e giovedì notte, One Piece, Pokémon e Lorcana) | GitHub Actions, `.github/workflows/aggiorna-prezzi.yml` | 0 € |
| Tenere sveglio il backend | Il backend si chiama da solo (`backend/app/mantieni_sveglio.py`) | 0 € |

## Limiti da conoscere

- **Render gratuito si addormenta** dopo 15 minuti senza richieste e ci mette circa un minuto a svegliarsi. Per
  evitarlo il backend, quando gira su Render (c'è `RENDER_EXTERNAL_URL`), chiama il proprio `/health` con
  l'indirizzo pubblico ogni 10 minuti: così la richiesta passa dal proxy di Render e conta come traffico.
  Non può però svegliare un servizio già spento: se Render lo riavvia e nessuno lo chiama, resta fermo fino
  alla prima visita. Per coprire anche quel caso si può aggiungere un controllo esterno (UptimeRobot,
  cron-job.org o simili) su `https://<indirizzo-render>/health` ogni 5 minuti. Niente di questo è
  un'esenzione prevista da Render: se un giorno cambiano le regole il backend torna a dormire. Non va usato un
  secondo servizio gratuito nello stesso workspace: le 750 ore al mese bastano per un solo servizio sempre
  acceso (744 ore).
- **Il disco di Render non si salva.** Ogni riavvio o deploy cancella i file. Per ora non è un problema: foto
  profilo e dati stanno nel database.
- **La posta in uscita è bloccata** sulle porte 25, 465 e 587. Per l'email di recupero password serve un
  servizio di posta con la porta **2525** (per esempio Brevo, Mailgun o Postmark). `SMTP_PORT=2525` è già nel
  `render.yaml`. Senza `SMTP_HOST` in produzione l'email non parte e il recupero password non funziona.
- **Niente scansioni Vinted/eBay su Render.** Il piano gratuito non ha job in background, ha poca memoria e Render
  può sospendere i servizi che fanno molto traffico verso l'esterno. Le scansioni restano da un solo PC (vedi
  `ambienti.md`); il tema degli IP da datacenter di Vinted si valuterà in seguito.
- **Vercel Hobby è solo per uso non commerciale.** Appena l'app incassa o raccoglie fondi serve il piano a pagamento.

## Ordine delle operazioni

1. **Render** (backend). *New → Blueprint*, repository `AppCarte`, branch `main`. Render legge `render.yaml` e
   chiede i segreti:
   - `DATABASE_URL`: la stringa Session pooler (porta 5432) di `appcarte-prod`.
   - `SECRET_KEY`: una nuova, generata sul tuo terminale con
     `python -c "import secrets; print(secrets.token_urlsafe(64))"`. Mai in chat.
   - `CORS_ORIGINS` e `APP_URL`: per ora un valore provvisorio (si aggiornano al punto 3).
   - `SMTP_*`: i dati del servizio di posta, o vuoti per ora.
   Quando il deploy finisce, `https://<indirizzo-render>/health` risponde `{"status":"ok"}`.
2. **Vercel** (frontend). *Add New → Project*, stesso repository, *Root Directory* = `frontend`. Variabile
   `NEXT_PUBLIC_API_URL` = indirizzo di Render (senza barra finale). Il valore si legge al momento della build:
   se cambia, serve un nuovo deploy.
3. **Torna su Render** e imposta `CORS_ORIGINS` e `APP_URL` con l'indirizzo di Vercel (senza barra finale),
   poi fai ripartire il servizio.
4. **Tenere sveglio il backend.** Fa tutto da solo il backend (vedi sopra). Facoltativo: un controllo esterno su
   `https://<indirizzo-render>/health`, ogni 5 minuti.
5. **GitHub → Settings → Secrets and variables → Actions → New repository secret.** Per l'aggiornamento notturno:
   `DATABASE_URL` (produzione), `CARDTRADER_TOKEN`. Facoltativi per gli avvisi di prezzo: `APP_URL`, `SMTP_HOST`,
   `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`. Poi
   *Actions → Aggiorna prezzi → Run workflow* per provarlo una volta a mano. Il campo «giochi» permette di
   aggiornarne uno solo (per esempio `lorcana` appena aggiunto); con i valori predefiniti parte tutto.
6. **Prova il sito online** con un utente di prova (registrazione, acquisto, vendita) e cancellalo a fine prova.

## Aggiornare il codice online

Il deploy non parte da solo: né Render (`autoDeploy: false`) né Vercel vanno online a ogni merge. Il sito pubblico
segue il ramo `produzione`, non `main`. Dopo i merge su `main`:

1. **Migration** sul database di produzione, se ce ne sono (una persona sola, vedi `ambienti.md`).
2. **Backend (Render):** *Manual Deploy* dal pannello di Render.
3. **Frontend (Vercel) e pubblicazione:** dal repository, con `main` aggiornato su GitHub:

   ```bash
   git fetch origin
   git push origin origin/main:refs/heads/produzione
   ```

   Vercel ricostruisce il sito dal nuovo commit di `produzione`. Su `main` Vercel crea solo anteprime.

Il ramo `produzione` non si lavora a mano: solo il comando sopra lo aggiorna. Il sito online resta sull'ultimo
commit spinto su `produzione` finché non rifai il comando.
