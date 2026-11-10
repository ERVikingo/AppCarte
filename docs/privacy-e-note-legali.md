# Privacy, GDPR e note legali: cosa c'è e cosa manca

Stato al 3 novembre 2026. **I testi sono bozze scritte da un'AI e non sono stati controllati da un legale.**
Vanno fatti rivedere prima del lancio pubblico.

## Cosa c'è nell'app

| Cosa | Dove |
| --- | --- |
| Informativa privacy, termini d'uso, marchi e note legali | pagine pubbliche `/privacy`, `/termini`, `/note-legali` (`frontend/src/app/(legale)`) |
| Consenso alla registrazione, con data e versione | casella nel modulo; il backend rifiuta la registrazione senza (`consenso`) e salva `termini_accettati_il` e `versione_termini` |
| Scaricare tutti i propri dati (accesso e portabilità) | profilo, "I tuoi dati"; `GET /api/accesso/io/dati` (`backend/app/legale.py`) |
| Eliminare l'account e tutti i dati (cancellazione) | profilo, "I tuoi dati"; `DELETE /api/accesso/io`, chiede la password, cancella a cascata |
| Privacy di partenza chiusa | tutto "solo io" finché l'utente non cambia (card "Privacy per gli amici") |
| Niente cookie di tracciamento né analisi | il token di accesso sta in localStorage: non serve banner |

## Da fare prima del lancio

1. **Far rivedere i testi a un legale** (informativa, termini, note legali).
2. **Decidere il titolare**: oggi è scritto "Mattia Mucedola" (`frontend/src/lib/legale.ts`). Se nasce una società, cambiarlo.
3. **Mettere un'email di contatto per la privacy**: variabile `NEXT_PUBLIC_EMAIL_PRIVACY` su Vercel (si legge alla build).
   Senza, le pagine rimandano solo agli strumenti dentro l'app.
4. **Controllare i fornitori elencati** nell'informativa (Vercel, Render, Supabase, servizio email): se cambiano, aggiornare il testo.
5. **Se i testi cambiano in modo importante**: aumentare `VERSIONE_TERMINI` (`backend/app/legale.py`) e `AGGIORNATI_IL`
   (`frontend/src/lib/legale.ts`). Oggi non c'è ancora una schermata che chieda di riaccettare ai già iscritti.
6. **Vercel Hobby è solo per uso non commerciale** (vedi [messa-online.md](messa-online.md)): serve il piano a pagamento appena l'app incassa.
7. **Backup**: l'eliminazione cancella dal database; le copie di sicurezza dei fornitori si sovrascrivono nei loro tempi.
   Controllare quanto durano su Supabase e scriverlo nell'informativa.

## Vinted ed eBay: la parte legale resta aperta

Le schede carta mostrano annunci pubblici di Vinted ed eBay.it (titolo, prezzo, link; mai venditori né foto). Lo studio
in [studio-fattibilita-ebay-vinted.md](studio-fattibilita-ebay-vinted.md) dice che i termini di Vinted vietano la lettura
automatica senza autorizzazione e il pilota è "per uso privato" (vedi `backend/app/mercato/LEGGIMI.md`).
**Questa card non risolve il punto**: serve una decisione e, per un lancio pubblico, un parere legale o un permesso di Vinted.
Le note legali dicono già che l'app non è collegata a questi siti e che gli annunci restano loro.
