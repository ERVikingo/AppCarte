// Chiamate alle API del backend (vedi backend/app/api). Interfaccia provvisoria.

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type SetRiassunto = { codice: string; nome: string };

export type SetConConteggio = SetRiassunto & { gioco: string; n_carte: number };

export type CartaInLista = {
  id: number;
  codice: string;
  nome: string;
  rarita: string | null;
  versione: string | null;
  immagine_url: string | null;
  set: SetRiassunto;
  prezzi_nm: Record<string, number>;
};

export type ListaCarte = {
  totale: number;
  limite: number;
  offset: number;
  ultimo_aggiornamento: string | null;
  carte: CartaInLista[];
};

export type PrezzoRiga = {
  data: string;
  lingua: string;
  condizione: string | null;
  condizione_originale: string;
  fonte: string;
  n_offerte: number;
  minimo: number;
  mediana: number;
  massimo: number;
};

export type PuntoStorico = { data: string; lingua: string; mediana: number; n_offerte: number };

export type CartaDettaglio = Omit<CartaInLista, "prezzi_nm"> & {
  gioco: string;
  cardmarket_ids: number[];
  tcgplayer_id: string | null;
  cardtrader_id: number | null;
  prezzi: PrezzoRiga[];
  storico_nm: PuntoStorico[];
};

export async function leggi<T>(percorso: string, segnale?: AbortSignal): Promise<T> {
  const risposta = await fetch(`${API_URL}${percorso}`, { signal: segnale });
  if (!risposta.ok) {
    throw new Error(`Il backend ha risposto ${risposta.status} su ${percorso}`);
  }
  return risposta.json() as Promise<T>;
}

const formatoEuro = new Intl.NumberFormat("it-IT", { style: "currency", currency: "EUR" });

export function euro(valore: number): string {
  return formatoEuro.format(valore);
}

/** Come mostrare un codice lingua nostro (ja -> JP). */
export function etichettaLingua(codice: string): string {
  const etichette: Record<string, string> = { ja: "JP", ko: "KR", zh: "ZH" };
  return etichette[codice] ?? codice.toUpperCase();
}
