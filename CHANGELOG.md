# Novità di Doki Doki

Le novità più importanti, dalla più recente. Tra parentesi il numero della PR su GitHub.
Tutto quello che c'è qui sotto, fino alla #65, è su `main` e sul ramo `produzione`.

## 5 novembre

- **Disney Lorcana**: terzo gioco del catalogo, con carte, sigillati e prezzi da CardTrader. C'è anche in
  italiano. Il prezzo è quello della carta normale, senza le foil, tranne per le carte che esistono solo foil
  (Enchanted, Epic, Iconic e molte promo). Annunci Vinted ed eBay per ora solo su One Piece.
- **Carte foil**: quando aggiungi una carta Lorcana che esiste anche normale puoi spuntare «È foil», e vale il
  prezzo della foil. La scheda della carta mostra i prezzi foil a parte. Vale anche per wishlist, doppioni e
  scambi: una foil scambiata resta foil. Servono le migration 0023 e 0024 (solo una tabella nuova e colonne
  con un valore predefinito).

## 3 novembre

- **Carte sbustate** (#63, #64): quando trovi una carta aprendo una bustina la segni come sbustata. Costa
  zero e il suo valore conta tutto come guadagno. Serve la migration 0021, già applicata a sviluppo e produzione.
- **Collezione prima dei soldi** (#63, #64): più spazio alla collezione, meno "guadagno" in giro. In dashboard
  il Guadagno torna accanto alla Collezione e sparisce lo Speso. Sotto ogni carta c'è la percentuale,
  si può togliere una carta senza venderla e le carte compaiono anche in dashboard.
- **Amici accanto alla campanella**, Wishlist e Amici più comodi sul telefono (#63).
- **Ricerca amici per nomi simili** (#62): da 3 lettere propone fino a 8 nomi utente mentre scrivi.
  Niente email, niente bloccati. Limite di 40 ricerche al minuto.
- **Ricerca carte per versione** (#65): «ROUND1 Promo» e le altre versioni ora si trovano, non solo per nome
  e codice.

## 2 novembre

- **Scambi: i conti tornano** (#59): quando i valori di uno scambio non coincidono, la differenza veniva contata
  due volte e si vedevano perdite (o guadagni) inventati. Ora il risultato è sempre valore ricevuto meno costo
  delle carte date meno conguaglio.
- **Portafoglio a griglia** (#60, #61): ogni carta ha il suo guadagno, senza il riepilogo in cima. Il profilo
  di un amico è più snello.
- **Catalogo con filtri compatti** (#58): una barra sola e le icone dei giochi.
- **Carta col telefono** (#57): ruota davvero, non solo il riflesso. I testi dicono che i prezzi si aggiornano
  il lunedì e il giovedì.
- **Prezzi di One Piece e Pokémon due volte a settimana** (#56), per stare nello spazio del piano gratuito.

## 31 ottobre

- **Catalogo Pokémon** (#53): carte e prezzi da CardTrader, ordinate per fama.
- **Sito molto più veloce** (#55): catalogo e schede.
- **Pulizia dell'interfaccia** (#54): colori più opachi, meno riquadri colorati e meno bottoni. Il riflesso
  olografico funziona anche col dito.

## 30 ottobre

- **Nome e look Doki Doki** (#51): nome, logo, icone e caricamento con il vault.
- **Scansione Vinted di tutto il catalogo** (#52): si lancia da un PC di casa su produzione, carta per carta.
  Salva solo gli annunci abbinati o incerti, toglie quelli venduti e ha l'opzione `--pausa` per cambiare
  velocità. Dopo un blocco di Vinted si ferma per 6 ore.
- **Il backend non si addormenta su Render** (#49, #50): si richiama da solo ogni 10 minuti.
- **Deploy dal ramo `produzione`**: Render e Vercel non partono più a ogni merge su `main`.

## 29 ottobre

- **Database separati** (#45, #46, #47): sviluppo e produzione su Supabase, con la sicurezza a livello di
  riga attiva su tutte le tabelle. Documenti su come lavorare in due e sugli ambienti.
- **Messa online** (#48): backend su Render, frontend su Vercel, aggiornamento dei prezzi con GitHub Actions.
- **Amici**: nome utente unico e profilo pubblico, privacy a livelli, inviti con link e QR (#43), scambi tra
  amici con confronti e classifica (#44), notifiche tra amici e bacheca attività.
- **Annunci eBay.it** nella scheda della carta (#41, #42), insieme a quelli di Vinted.

## 28 ottobre

- **Portafoglio**: riepilogo, vendite con guadagno realizzato, ubicazioni e import/export CSV, dashboard (#27-#31).
- **Account**: registrazione e accesso completi, foto profilo e nickname (#30, #32).
- **Wishlist e avvisi di prezzo** con notifiche (#33, #34).
- **Prezzo di mercato** (#35), **modalità fiera** (#36), **prodotti sigillati e carte gradate** (#37).
- **Cache e limiti alle richieste** (#38), **vendite nell'interfaccia** (#39, #40).
- **Vinted**: ricerca per codice, abbinamento dei nomi e gruppi di promo (#24-#26).

## 27 ottobre

- **Motore di stima dei prezzi** con intervallo di confidenza e ricavo netto dopo le commissioni (#18, #20, #21).
- **API del catalogo** e schema di utenti e portafoglio, con migration e dati di esempio (#16, #17, #19).
- **Design system**, login, primo avvio e navigazione (#14, #22).
- **Pilota Vinted** e annunci Vinted in interfaccia (#10, #12, #15), studio di fattibilità (#9).

## 25 ottobre

- **Fondamenta** (#1-#8): struttura del progetto, regole del dominio, client CardTrader, schema del database,
  importazione di catalogo e prezzi, cache e aggiornamento giornaliero, condizioni delle carte.
