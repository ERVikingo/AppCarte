"use client";

// Scambi tra amici (backend/app/api/scambi.py) e confronti/classifica (confronti.py).
// Dopo ogni azione su uno scambio si fa "un giro": elenco, numero da rispondere e pagine
// rileggono i dati.

import { useEffect, useSyncExternalStore } from "react";
import type { Persona } from "./amici";
import type { Doppione } from "./fiera";
import { type Importo, useDatiUtente } from "./portafoglio";
import { chiama, useSessione } from "./sessione";

export type CartaInScambio = {
  carta_id: number;
  codice: string;
  nome: string;
  rarita: string | null;
  immagine_url: string | null;
  set_nome: string;
  lingua: string;
  condizione: string | null;
  foil: boolean;
  quantita: number;
  valore_unitario: Importo | null;
};

export type StatoScambio = "inviata" | "controproposta" | "accettata" | "rifiutata" | "annullata";

export type Scambio = {
  id: number;
  stato: StatoScambio;
  altro: Persona;
  tocca_a_me: boolean;
  posso_annullare: boolean;
  do: CartaInScambio[];
  ricevo: CartaInScambio[];
  /** > 0 lo paghi tu, < 0 lo ricevi tu. */
  conguaglio: Importo;
  valore_do: Importo;
  valore_ricevo: Importo;
  nota: string | null;
  creato_il: string;
  aggiornato_il: string;
  concluso_il: string | null;
  eventi: { azione: StatoScambio; mio: boolean; creato_il: string }[];
  problemi: string[];
};

export type ElencoScambi = { da_rispondere: number; in_corso: Scambio[]; storico: Scambio[] };

export type ScambiPossibili = {
  altro: Persona;
  suoi_doppioni_visibili: boolean;
  sua_wishlist_visibile: boolean;
  da_lui: Doppione[];
  da_te: Doppione[];
};

/** Una carta in una proposta, dal punto di vista di chi la scrive. */
export type VoceProposta = {
  carta_id: number;
  lingua: string;
  condizione: string | null;
  foil: boolean;
  quantita: number;
};

export type DatiProposta = {
  do: VoceProposta[];
  ricevo: VoceProposta[];
  /** > 0 lo paghi tu, < 0 lo ricevi tu. */
  conguaglio: string;
  nota: string | null;
};

// --- confronti e classifica ---

export type CartaBreve = {
  carta_id: number;
  codice: string;
  nome: string;
  rarita: string | null;
  immagine_url: string | null;
  set_nome: string;
};
export type ElencoCarte = { totale: number; carte: CartaBreve[] };
export type SetAffiancati = {
  codice: string;
  nome: string;
  totale: number;
  mie: number;
  sue: number;
};
export type Confronto = {
  altro: Persona;
  mie_totali: number;
  sue_totali: number;
  in_comune: ElencoCarte;
  solo_sue: ElencoCarte;
  solo_mie: ElencoCarte;
  set: SetAffiancati[];
  piu_completo_mio: SetAffiancati | null;
  piu_completo_suo: SetAffiancati | null;
};

export type VoceClassifica = {
  persona: Persona;
  numero: Importo;
  dettaglio: string | null;
  posizione: number;
  io: boolean;
  nascosto_agli_amici: boolean;
};
export type CategoriaClassifica = {
  chiave: "valore" | "set" | "pregiate";
  titolo: string;
  voci: VoceClassifica[];
};
export type Classifica = { n_amici: number; categorie: CategoriaClassifica[] };

// --- giro: si rilegge dopo ogni azione ---

let giro = 0;
const ascoltatori = new Set<() => void>();

export function aggiornaScambi() {
  giro += 1;
  for (const a of ascoltatori) a();
}

function iscrivi(ascoltatore: () => void) {
  ascoltatori.add(ascoltatore);
  return () => ascoltatori.delete(ascoltatore);
}

function useGiro(): number {
  return useSyncExternalStore(
    iscrivi,
    () => giro,
    () => 0,
  );
}

const OGNI_MS = 3 * 60 * 1000;

/** I tuoi scambi; si rileggono da soli ogni tanto e tornando sulla scheda. */
export function useScambi() {
  const g = useGiro();
  const { fase } = useSessione();
  useEffect(() => {
    if (fase !== "utente") return;
    const timer = setInterval(aggiornaScambi, OGNI_MS);
    const visibile = () => document.visibilityState === "visible" && aggiornaScambi();
    document.addEventListener("visibilitychange", visibile);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", visibile);
    };
  }, [fase]);
  // Il parametro "g" il backend lo ignora: serve solo a far rileggere i dati.
  return useDatiUtente<ElencoScambi>(`/api/scambi?g=${g}`);
}

/** Quanti scambi aspettano una tua risposta (per il numero nel menu). */
export function useScambiDaRispondere(): number {
  return useScambi().dati?.da_rispondere ?? 0;
}

export function useScambiPossibili(username: string | null) {
  const g = useGiro();
  return useDatiUtente<ScambiPossibili>(
    username ? `/api/scambi/possibili/${encodeURIComponent(username)}?g=${g}` : null,
  );
}

export function useClassifica() {
  const g = useGiro();
  return useDatiUtente<Classifica>(`/api/confronti/classifica?g=${g}`);
}

export function useConfronto(username: string | null) {
  return useDatiUtente<Confronto>(
    username ? `/api/confronti/${encodeURIComponent(username)}` : null,
  );
}

async function azione(percorso: string, corpo?: unknown): Promise<Scambio> {
  const s = await chiama<Scambio>(percorso, {
    method: "POST",
    ...(corpo === undefined ? {} : { body: JSON.stringify(corpo) }),
  });
  aggiornaScambi();
  return s;
}

export const proponiScambio = (username: string, dati: DatiProposta) =>
  azione("/api/scambi", { username, ...dati });
export const controproponi = (id: number, dati: DatiProposta) =>
  azione(`/api/scambi/${id}/controproposta`, dati);
export const accettaScambio = (id: number) => azione(`/api/scambi/${id}/accetta`);
export const rifiutaScambio = (id: number) => azione(`/api/scambi/${id}/rifiuta`);
export const annullaScambio = (id: number) => azione(`/api/scambi/${id}/annulla`);

export const STATI: Record<
  StatoScambio,
  { testo: string; tono: "brand" | "cielo" | "rosa" | "pesca" | "viola" }
> = {
  inviata: { testo: "proposta", tono: "cielo" },
  controproposta: { testo: "controproposta", tono: "pesca" },
  accettata: { testo: "fatto!", tono: "brand" },
  rifiutata: { testo: "rifiutato", tono: "rosa" },
  annullata: { testo: "annullato", tono: "viola" },
};
