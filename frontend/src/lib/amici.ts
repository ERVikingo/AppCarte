"use client";

// Amici, richieste, blocchi e inviti (backend/app/api/amicizie.py).

import { useEffect, useSyncExternalStore } from "react";
import { API_URL } from "./api";
import { type Importo, useDatiUtente } from "./portafoglio";
import { chiama, useSessione } from "./sessione";

export type Persona = {
  id: number;
  username: string | null;
  nome: string | null;
  foto_url: string | null;
};

/** I numeri che un amico mostra agli amici: null = li tiene per sé. */
export type NumeriAmico = {
  valore_totale: Importo | null;
  n_carte: number | null;
  n_doppioni: number | null;
  /** Suoi doppioni che sono nella tua wishlist. */
  n_che_cerchi: number | null;
};

export type Amico = Persona & { numeri: NumeriAmico };

/** Le tue carte, per segnare gli incroci sulle liste di un amico (backend: /api/fiera/incroci). */
export type Incroci = { possedute: number[]; doppie: number[]; cercate: number[] };

export type Richiesta = { id: number; persona: Persona; creata_il: string };
export type Richieste = { ricevute: Richiesta[]; inviate: Richiesta[] };

export type StatoAmicizia = {
  stato: "nessuno" | "amici" | "richiesta_inviata" | "richiesta_ricevuta" | "rifiutata";
  richiesta_id: number | null;
};

export type RisultatoRicerca = { persona: Persona; amicizia: StatoAmicizia };

/** Una carta aggiunta da un amico (solo cosa e quando: mai prezzi né quantità). */
export type AttivitaAmico = {
  persona: Persona;
  carta_id: number;
  codice: string;
  nome: string;
  immagine_url: string | null;
  quando: string;
};

export type Invitante = { nome: string | null; username: string | null; foto_url: string | null };

const invia = (metodo: string, corpo?: unknown): RequestInit => ({
  method: metodo,
  ...(corpo === undefined ? {} : { body: JSON.stringify(corpo) }),
});

export const leggiAmici = () => chiama<Amico[]>("/api/amici");
export const leggiRichieste = () => chiama<Richieste>("/api/amici/richieste");
export const leggiBlocchi = () => chiama<Persona[]>("/api/amici/blocchi");

export const chiediAmicizia = (username: string) =>
  chiama<StatoAmicizia>("/api/amici/richieste", invia("POST", { username }));
export const accettaRichiesta = (id: number) =>
  chiama<Persona>(`/api/amici/richieste/${id}/accetta`, invia("POST"));
export const rifiutaRichiesta = (id: number) =>
  chiama<null>(`/api/amici/richieste/${id}/rifiuta`, invia("POST"));
export const annullaRichiesta = (id: number) =>
  chiama<null>(`/api/amici/richieste/${id}`, invia("DELETE"));
export const togliAmico = (utenteId: number) =>
  chiama<null>(`/api/amici/${utenteId}`, invia("DELETE"));

export const bloccaUtente = (username: string) =>
  chiama<Persona>("/api/amici/blocchi", invia("POST", { username }));
export const sbloccaUtente = (utenteId: number) =>
  chiama<null>(`/api/amici/blocchi/${utenteId}`, invia("DELETE"));

/** Ricerca per nome utente ESATTO: il backend non ha elenchi né ricerche parziali. */
export const cercaUtente = (username: string) =>
  chiama<RisultatoRicerca>(`/api/amici/cerca?username=${encodeURIComponent(username)}`);

export const leggiInvito = () => chiama<{ codice: string }>("/api/amici/invito");
export const rigeneraInvito = () =>
  chiama<{ codice: string }>("/api/amici/invito/rigenera", invia("POST"));
/** Chi ha mandato l'invito: pubblico, per la pagina "X ti invita" aperta anche senza account. */
export const chiHaInvitato = (codice: string) =>
  chiama<Invitante>(`/api/inviti/${encodeURIComponent(codice)}`);
export const accettaInvito = (codice: string) =>
  chiama<Persona>(`/api/amici/inviti/${encodeURIComponent(codice)}/accetta`, invia("POST"));

/** L'indirizzo da mandare: si apre la pagina dell'invito, anche senza account. */
export function linkInvito(codice: string): string {
  return `${window.location.origin}/invito/${encodeURIComponent(codice)}`;
}

export function urlFotoPersona(foto_url: string | null): string | null {
  return foto_url ? `${API_URL}${foto_url}` : null;
}

// --- Richieste in attesa per il menu (badge "Amici") ---

// Ogni quanto si ricontrolla (le richieste non sono urgenti; si rilegge anche tornando sulla
// scheda e dopo ogni azione nella pagina Amici).
const OGNI_MS = 3 * 60 * 1000;

let giro = 0;
const ascoltatori = new Set<() => void>();

/** Da chiamare dopo un'azione su amici o richieste: menu e pagine rileggono i dati. */
export function aggiornaAmici() {
  giro += 1;
  for (const a of ascoltatori) a();
}

function iscrivi(ascoltatore: () => void) {
  ascoltatori.add(ascoltatore);
  return () => ascoltatori.delete(ascoltatore);
}

export function useGiroAmici(): number {
  return useSyncExternalStore(
    iscrivi,
    () => giro,
    () => 0,
  );
}

/** Quante richieste d'amicizia aspettano una tua risposta (0 per chi non ha fatto l'accesso). */
export function useRichiesteInAttesa(): number {
  const g = useGiroAmici();
  const { fase } = useSessione();
  useEffect(() => {
    if (fase !== "utente") return;
    const timer = setInterval(aggiornaAmici, OGNI_MS);
    const visibile = () => document.visibilityState === "visible" && aggiornaAmici();
    document.addEventListener("visibilitychange", visibile);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", visibile);
    };
  }, [fase]);
  // Il parametro "g" il backend lo ignora: serve solo a far rileggere i dati.
  const { dati } = useDatiUtente<Richieste>(`/api/amici/richieste?g=${g}`);
  return dati?.ricevute.length ?? 0;
}

/** Le ultime carte aggiunte dagli amici che mostrano la loro attività; null finché non arriva. */
export function useAttivitaAmici(): AttivitaAmico[] | null {
  const g = useGiroAmici();
  const { dati } = useDatiUtente<AttivitaAmico[]>(`/api/amici/attivita?g=${g}`);
  return dati ?? null;
}

/** Le tue carte possedute, doppie e cercate; null finché non arrivano o senza accesso. */
export function useIncroci() {
  const g = useGiroAmici();
  const { dati } = useDatiUtente<Incroci>(`/api/fiera/incroci?g=${g}`);
  if (!dati) return null;
  return {
    possedute: new Set(dati.possedute),
    doppie: new Set(dati.doppie),
    cercate: new Set(dati.cercate),
  };
}
