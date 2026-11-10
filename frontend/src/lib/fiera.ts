"use client";

// Modalità fiera (backend/app/api/fiera.py): doppioni e cercati, da consultare in pochi secondi
// anche senza rete. L'ultima lista scaricata resta in questo browser (localStorage) e si mostra
// quando il server non risponde; il service worker (public/sw.js) tiene la pagina stessa.

import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { leggi } from "./api";
import type { Importo } from "./portafoglio";
import { ErroreAccesso, chiama, useSessione } from "./sessione";

export type CartaFiera = {
  carta_id: number;
  codice: string;
  nome: string;
  set_nome: string;
  immagine_url: string | null;
  rarita: string | null;
  versione: string | null;
  lingua: string | null; // null = qualsiasi (solo nei cercati)
  condizione: string;
  /** La versione foil: il prezzo è quello della foil. */
  foil?: boolean;
  /** "carta", oppure bustina, box, case, tin, mazzo. */
  tipo?: string;
  prezzo: Importo | null;
  lingua_prezzo: string | null;
};

export type Doppione = CartaFiera & {
  copie: number;
  copie_totali: number;
  /** "PSA 9": una gradata non è doppione della stessa carta raw. */
  grading?: string | null;
};
export type Cercato = CartaFiera & { prezzo_target?: Importo | null; sotto_target?: boolean };

export type Condivisione = { token: string; creata_il: string | null };

export type ListaFiera = {
  nome: string;
  data_prezzi: string | null;
  doppioni: Doppione[];
  cercati: Cercato[];
  valore_doppioni: Importo;
  condivisione: Condivisione | null;
};

export type ListaCondivisa = {
  nome: string;
  /** Il suo nome utente, se l'ha scelto: serve per aggiungerlo agli amici. */
  username: string | null;
  foto_url: string | null;
  data_prezzi: string | null;
  doppioni: Doppione[];
  cercati: Cercato[];
};

const CHIAVE_OFFLINE = "fiera_offline";
const CHIAVE_TOKEN = "sessione_token"; // lo stesso di lib/sessione.ts

type Salvata = { utente_id: number | null; salvata_il: string; dati: ListaFiera };

function leggiSalvata(): Salvata | null {
  try {
    const testo = localStorage.getItem(CHIAVE_OFFLINE);
    return testo ? (JSON.parse(testo) as Salvata) : null;
  } catch {
    return null;
  }
}

function salva(utente_id: number, dati: ListaFiera) {
  try {
    const salvata: Salvata = { utente_id, salvata_il: new Date().toISOString(), dati };
    localStorage.setItem(CHIAVE_OFFLINE, JSON.stringify(salvata));
  } catch {
    // spazio pieno o storage bloccato: la lista online funziona lo stesso
  }
}

let giro = 0;
const ascoltatori = new Set<() => void>();
function nuovoGiro() {
  giro += 1;
  for (const a of ascoltatori) a();
}
function iscrivi(a: () => void) {
  ascoltatori.add(a);
  return () => ascoltatori.delete(a);
}

export type StatoFiera = {
  dati: ListaFiera | null;
  /** Quando è stata scaricata la lista mostrata, se viene dalla copia offline. */
  offlineDal: string | null;
  caricamento: boolean;
  errore: string | null;
  /** Nessun accesso valido e nessuna copia salvata: serve accedere. */
  serveAccesso: boolean;
  ricarica: () => void;
};

/**
 * La lista dell'utente: dal server se risponde, altrimenti l'ultima copia salvata qui.
 * Funziona anche quando senza rete la sessione non si può verificare (fase "ospite" ma con il
 * token ancora nel browser): in fiera conta vedere la lista, non il resto dell'app.
 */
export function useFiera(): StatoFiera {
  const { fase, utente } = useSessione();
  const g = useSyncExternalStore(
    iscrivi,
    () => giro,
    () => 0,
  );
  const [stato, setStato] = useState<{
    chiave: string;
    dati: ListaFiera | null;
    offlineDal: string | null;
    errore: string | null;
  } | null>(null);

  // Senza rete la sessione non si verifica e si risulta "ospiti": se il token è ancora nel
  // browser (nessuno ha fatto "Esci") si mostra la copia salvata.
  const ospiteConToken = fase === "ospite" && haToken();
  const copiaOspite = useMemo(() => (ospiteConToken ? leggiSalvata() : null), [ospiteConToken]);
  const chiave = `${utente?.id ?? ""}:${g}`;

  useEffect(() => {
    if (fase !== "utente" || !utente) return;
    let annullata = false;
    chiama<ListaFiera>("/api/fiera")
      .then((dati) => {
        if (annullata) return;
        salva(utente.id, dati);
        setStato({ chiave, dati, offlineDal: null, errore: null });
      })
      .catch((e: unknown) => {
        if (annullata) return;
        const salvata = leggiSalvata();
        const copia = salvata?.utente_id === utente.id ? salvata : null;
        setStato({
          chiave,
          dati: copia?.dati ?? null,
          offlineDal: copia?.salvata_il ?? null,
          errore: copia ? null : e instanceof ErroreAccesso ? e.message : "Errore sconosciuto",
        });
      });
    return () => {
      annullata = true;
    };
  }, [chiave, fase, utente]);

  if (fase === "ospite") {
    return {
      dati: copiaOspite?.dati ?? null,
      offlineDal: copiaOspite?.salvata_il ?? null,
      caricamento: false,
      errore: null,
      serveAccesso: copiaOspite === null,
      ricarica: nuovoGiro,
    };
  }
  const aggiornato = stato?.chiave === chiave;
  return {
    dati: stato?.dati ?? null,
    offlineDal: stato?.offlineDal ?? null,
    caricamento: fase === "verifica" || !aggiornato,
    errore: aggiornato ? stato.errore : null,
    serveAccesso: false,
    ricarica: nuovoGiro,
  };
}

function haToken(): boolean {
  try {
    return typeof window !== "undefined" && Boolean(localStorage.getItem(CHIAVE_TOKEN));
  } catch {
    return false;
  }
}

export async function creaCondivisione(): Promise<Condivisione> {
  const c = await chiama<Condivisione>("/api/fiera/condivisione", { method: "POST" });
  nuovoGiro();
  return c;
}

export async function togliCondivisione(): Promise<void> {
  await chiama<null>("/api/fiera/condivisione", { method: "DELETE" });
  nuovoGiro();
}

export function linkCondivisione(token: string): string {
  return `${window.location.origin}/fiera/condivisa/${token}`;
}

/** La lista di un altro collezionista, dal suo link (non serve l'accesso). */
export function useListaCondivisa(token: string) {
  const [stato, setStato] = useState<{
    token: string;
    dati: ListaCondivisa | null;
    errore: string | null;
  } | null>(null);
  useEffect(() => {
    const controllo = new AbortController();
    leggi<ListaCondivisa>(`/api/fiera/condivisa/${encodeURIComponent(token)}`, controllo.signal)
      .then((dati) => setStato({ token, dati, errore: null }))
      .catch((e: unknown) => {
        if (controllo.signal.aborted) return;
        setStato({
          token,
          dati: null,
          errore:
            e instanceof Error && /404/.test(e.message)
              ? "Questo link non è valido o è stato spento da chi l'ha condiviso."
              : "Non riesco a leggere la lista: controlla la connessione e riprova.",
        });
      });
    return () => controllo.abort();
  }, [token]);
  const pronto = stato?.token === token;
  return {
    dati: pronto ? stato.dati : null,
    errore: pronto ? stato.errore : null,
    caricamento: !pronto,
  };
}

/** Il cercato chiede questa lingua? (null = qualsiasi lingua va bene) */
export function linguaCompatibile(cercato: Cercato, doppione: Doppione): boolean {
  return cercato.lingua === null || cercato.lingua === doppione.lingua;
}

/** Scambi possibili tra due liste: i miei doppioni che l'altro cerca, e viceversa. */
export function scambi(mia: ListaFiera, altra: ListaCondivisa) {
  const corrisponde = (doppioni: Doppione[], cercati: Cercato[]) =>
    doppioni.filter((d) =>
      cercati.some((c) => c.carta_id === d.carta_id && linguaCompatibile(c, d)),
    );
  return {
    dalloro: corrisponde(altra.doppioni, mia.cercati),
    damme: corrisponde(mia.doppioni, altra.cercati),
  };
}

/** "28 ott alle 14:30" */
export function quandoSalvata(iso: string): string {
  const d = new Date(iso);
  const giorno = d.toLocaleDateString("it-IT", { day: "numeric", month: "short" });
  return `il ${giorno} alle ${d.toLocaleTimeString("it-IT", { hour: "numeric", minute: "2-digit" })}`;
}
