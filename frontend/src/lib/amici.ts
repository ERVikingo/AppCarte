"use client";

// Amici, richieste, blocchi e inviti (backend/app/api/amicizie.py).

import { API_URL } from "./api";
import { chiama } from "./sessione";

export type Persona = {
  id: number;
  username: string | null;
  nome: string | null;
  foto_url: string | null;
};

export type Richiesta = { id: number; persona: Persona; creata_il: string };
export type Richieste = { ricevute: Richiesta[]; inviate: Richiesta[] };

export type StatoAmicizia = {
  stato: "nessuno" | "amici" | "richiesta_inviata" | "richiesta_ricevuta" | "rifiutata";
  richiesta_id: number | null;
};

export type RisultatoRicerca = { persona: Persona; amicizia: StatoAmicizia };

export type Invitante = { nome: string | null; username: string | null; foto_url: string | null };

const invia = (metodo: string, corpo?: unknown): RequestInit => ({
  method: metodo,
  ...(corpo === undefined ? {} : { body: JSON.stringify(corpo) }),
});

export const leggiAmici = () => chiama<Persona[]>("/api/amici");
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
