// Dati dei testi legali (informativa, termini, note legali). Un solo posto da aggiornare.

/** Chi risponde dei dati: il progetto è gestito da una persona, non da una società. */
export const TITOLARE = "Mattia Mucedola";

/** Quando i testi sono stati scritti l'ultima volta. Cambia insieme a VERSIONE_TERMINI del backend. */
export const AGGIORNATI_IL = "3 novembre 2026";

/**
 * Email a cui scrivere per esercitare i propri diritti. Si imposta con NEXT_PUBLIC_EMAIL_PRIVACY
 * al momento della build: se manca, le pagine rimandano solo agli strumenti dentro l'app
 * (scarica i dati, elimina l'account), che bastano per i diritti principali.
 */
export const EMAIL_PRIVACY = process.env.NEXT_PUBLIC_EMAIL_PRIVACY?.trim() || null;
