"use client";

import { useEffect, useState } from "react";
import { leggi } from "./api";

type Stato<T> = { percorso: string; dati: T | null; errore: string | null };

/**
 * Legge un percorso del backend. Il caricamento è dedotto dal confronto tra il percorso chiesto
 * e quello di cui si hanno i dati: così non servono aggiornamenti di stato dentro l'effetto.
 */
export function useDati<T>(percorso: string | null) {
  const [stato, setStato] = useState<Stato<T> | null>(null);

  useEffect(() => {
    if (percorso === null) return;
    const interruttore = new AbortController();
    leggi<T>(percorso, interruttore.signal)
      .then((dati) => setStato({ percorso, dati, errore: null }))
      .catch((errore: unknown) => {
        if (interruttore.signal.aborted) return;
        const messaggio = errore instanceof Error ? errore.message : "Errore sconosciuto";
        setStato({ percorso, dati: null, errore: messaggio });
      });
    return () => interruttore.abort();
  }, [percorso]);

  const aggiornato = stato !== null && stato.percorso === percorso;
  return {
    dati: aggiornato ? stato.dati : null,
    errore: aggiornato ? stato.errore : null,
    caricamento: percorso !== null && !aggiornato,
  };
}
