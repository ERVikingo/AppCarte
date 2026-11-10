"use client";

// Wishlist dell'utente (backend/app/api/wishlist.py): tipi e chiamate.
// Più parti della pagina la mostrano (stella nella scheda carta, pagina Wishlist, dashboard):
// dopo ogni modifica si fa "un giro" e tutte rileggono i dati.

import { useSyncExternalStore } from "react";
import { type Importo, useDatiUtente } from "./portafoglio";
import { chiama } from "./sessione";

export type Desiderio = {
  id: number;
  carta_id: number;
  codice: string;
  nome: string;
  immagine_url: string | null;
  rarita: string | null;
  versione: string | null;
  set_nome: string;
  gioco: string;
  lingua: string | null; // null = qualsiasi
  condizione: string | null; // null = Near Mint
  foil: boolean;
  /** La carta esiste sia normale sia foil. */
  foil_a_parte: boolean;
  prezzo_target: Importo | null;
  note: string | null;
  creato_il: string | null;
  prezzo_attuale: Importo | null;
  lingua_prezzo: string | null;
  n_offerte: number | null;
  data_prezzo: string | null;
  sotto_target: boolean;
  distanza_percentuale: Importo | null;
};

export type Wishlist = { n_voci: number; n_sotto_target: number; voci: Desiderio[] };

export type DatiDesiderio = {
  carta_id: number;
  lingua: string | null;
  condizione: string | null;
  foil: boolean;
  prezzo_target: string | null;
  note: string | null;
};

let giro = 0;
const ascoltatori = new Set<() => void>();

function nuovoGiro() {
  giro += 1;
  for (const a of ascoltatori) a();
}

function iscrivi(ascoltatore: () => void) {
  ascoltatori.add(ascoltatore);
  return () => ascoltatori.delete(ascoltatore);
}

/** La wishlist dell'utente; si aggiorna da sola dopo ogni aggiunta, modifica o rimozione. */
export function useWishlist() {
  const g = useSyncExternalStore(
    iscrivi,
    () => giro,
    () => 0,
  );
  // Il parametro "g" il backend lo ignora: serve solo a far rileggere i dati.
  return useDatiUtente<Wishlist>(`/api/wishlist?g=${g}`);
}

export async function salvaDesiderio(dati: DatiDesiderio, id?: number): Promise<Desiderio> {
  const voce = await chiama<Desiderio>(id ? `/api/wishlist/${id}` : "/api/wishlist", {
    method: id ? "PUT" : "POST",
    body: JSON.stringify(dati),
  });
  nuovoGiro();
  return voce;
}

export async function togliDesiderio(id: number): Promise<void> {
  await chiama<null>(`/api/wishlist/${id}`, { method: "DELETE" });
  nuovoGiro();
}
