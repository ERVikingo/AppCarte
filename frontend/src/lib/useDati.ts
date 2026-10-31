"use client";

import { useEffect, useState } from "react";
import { leggi } from "./api";

type Stato<T> = { percorso: string; dati: T | null; errore: string | null };

// Le risposte già lette restano in memoria finché il sito è aperto: tornare su una pagina è
// immediato. Dopo un minuto si mostra lo stesso la copia, aggiornandola dietro le quinte.
const FRESCA_MS = 60_000;
const MASSIMO_RICORDI = 200;

const ricordi = new Map<string, { dati: unknown; quando: number }>();
const inCorso = new Map<string, Promise<unknown>>();

function fresca(percorso: string): boolean {
  const ricordo = ricordi.get(percorso);
  return ricordo !== undefined && Date.now() - ricordo.quando < FRESCA_MS;
}

/** Scarica e ricorda. Chi chiede un percorso già in arrivo aspetta la stessa richiesta. */
function scarica<T>(percorso: string): Promise<T> {
  const attuale = inCorso.get(percorso);
  if (attuale) return attuale as Promise<T>;
  const richiesta = leggi<T>(percorso)
    .then((dati) => {
      ricordi.delete(percorso);
      ricordi.set(percorso, { dati, quando: Date.now() });
      if (ricordi.size > MASSIMO_RICORDI) ricordi.delete(ricordi.keys().next().value as string);
      return dati;
    })
    .finally(() => inCorso.delete(percorso));
  inCorso.set(percorso, richiesta);
  return richiesta;
}

/** Porta avanti una lettura che probabilmente servirà tra poco. Se fallisce, non importa. */
export function preleggi(percorso: string): void {
  if (!fresca(percorso)) scarica(percorso).catch(() => null);
}

/**
 * Legge un percorso del backend. Il caricamento è dedotto dal confronto tra il percorso chiesto
 * e quello di cui si hanno i dati: così non servono aggiornamenti di stato dentro l'effetto.
 */
export function useDati<T>(percorso: string | null) {
  const [stato, setStato] = useState<Stato<T> | null>(null);

  useEffect(() => {
    if (percorso === null || fresca(percorso)) return;
    let attivo = true;
    scarica<T>(percorso)
      .then((dati) => {
        if (attivo) setStato({ percorso, dati, errore: null });
      })
      .catch((errore: unknown) => {
        // Se c'è una copia si continua a mostrare quella.
        if (!attivo || ricordi.has(percorso)) return;
        const messaggio = errore instanceof Error ? errore.message : "Errore sconosciuto";
        setStato({ percorso, dati: null, errore: messaggio });
      });
    return () => {
      attivo = false;
    };
  }, [percorso]);

  const aggiornato = stato !== null && stato.percorso === percorso;
  const ricordo = percorso === null ? undefined : ricordi.get(percorso);
  return {
    dati:
      aggiornato && stato.dati !== null ? stato.dati : ((ricordo?.dati as T | undefined) ?? null),
    errore: aggiornato ? stato.errore : null,
    caricamento: percorso !== null && !aggiornato && ricordo === undefined,
  };
}
