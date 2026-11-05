// Chiamate alle API del backend (vedi backend/app/api). Interfaccia provvisoria.

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type SetRiassunto = { codice: string; nome: string };

export type GiocoConConteggio = { codice: string; nome: string; n_carte: number };

export type SetConConteggio = SetRiassunto & { gioco: string; n_carte: number };

/** Annunci Vinted abbinati a questa stampa (non a tutte le versioni con lo stesso codice). */
export type RiassuntoVinted = {
  n_annunci: number;
  minimo: number;
  mediana: number;
  massimo: number;
};

export type CartaInLista = {
  id: number;
  codice: string;
  nome: string;
  rarita: string | null;
  versione: string | null;
  immagine_url: string | null;
  set: SetRiassunto;
  /** "carta", oppure un prodotto sigillato: bustina, box, case, tin, mazzo. */
  tipo: string;
  prezzi_nm: Record<string, number>;
  vinted: RiassuntoVinted | null;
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
  /** Mediana delle offerte: estremo alto della fascia. */
  mediana: number;
  massimo: number;
  /** Quanto vale: mediana delle 3 offerte più basse (la mediana nei giorni prima del 28/10/2026). */
  valore: number;
};

export type PuntoStorico = { data: string; lingua: string; valore: number; n_offerte: number };

export type VintedPerLingua = {
  lingua: string | null;
  n_annunci: number;
  minimo: number;
  mediana: number;
};

export type AnnuncioVinted = {
  titolo: string;
  prezzo: number;
  condizione: string | null;
  lingua: string | null;
  indizi: string[];
  /** Come è stata scelta la stampa: unica, indizi, presunta, dedotta (o ambiguo, prezzo_anomalo). */
  abbinamento: string | null;
  /** "giusto": il titolo ha il nome della carta; "altro": nomina un altro personaggio. */
  nome_nel_titolo: "giusto" | "altro" | null;
  /** Spedizione e data: eBay le dice, Vinted no. */
  spedizione: number | null;
  data: string | null;
  url: string;
};

export type DettaglioVinted = {
  codice: string;
  riassunto: RiassuntoVinted | null;
  per_lingua: VintedPerLingua[];
  annunci: AnnuncioVinted[];
  n_annunci_mostrati: number;
  /** Stesso codice, stampa non determinata: fuori dai prezzi. */
  incerti: AnnuncioVinted[];
  n_incerti: number;
  /** Annunci con lo stesso codice abbinati a un'altra stampa. */
  n_altre_stampe: number;
  scartati: Record<string, number>;
  ultima_passata: string | null;
};

/** Prezzo di una carta gradata (società e voto): a parte da quelli delle carte raw. */
export type PrezzoGradata = {
  data: string;
  lingua: string;
  societa: string;
  voto: number;
  /** "PSA 9", "BGS 9.5" */
  grading: string;
  n_offerte: number;
  minimo: number;
  mediana: number;
  massimo: number;
  valore: number;
};

export type CartaDettaglio = Omit<CartaInLista, "prezzi_nm" | "vinted"> & {
  gioco: string;
  gioco_codice: string;
  cardmarket_ids: number[];
  tcgplayer_id: string | null;
  cardtrader_id: number | null;
  prezzi: PrezzoRiga[];
  storico_nm: PuntoStorico[];
  gradate: PrezzoGradata[];
  /** Esiste sia normale sia foil, con prezzi diversi (Lorcana). */
  foil_a_parte: boolean;
  /** I prezzi della versione foil; quelli in `prezzi` sono della normale. */
  foil: PrezzoRiga[];
  vinted: DettaglioVinted | null;
  /** Annunci attivi di eBay.it: prezzi richiesti, non vendite concluse. */
  ebay: DettaglioVinted | null;
};

export async function leggi<T>(percorso: string, segnale?: AbortSignal): Promise<T> {
  const risposta = await fetch(`${API_URL}${percorso}`, { signal: segnale });
  if (!risposta.ok) {
    throw new Error(`Il backend ha risposto ${risposta.status} su ${percorso}`);
  }
  return risposta.json() as Promise<T>;
}

/** Nel database gli indirizzi sono senza "www": ogni immagine perderebbe tempo in un rimando. */
export function senzaRimando(url: string): string {
  return url.replace("https://cardtrader.com/", "https://www.cardtrader.com/");
}

/**
 * Immagine CardTrader in un'altra misura. Nel database c'è la miniatura ("preview_", 180 px);
 * "media" è quella da 500 px, "grande" l'originale (circa 870 px).
 */
export function immagine(url: string | null, misura: "media" | "grande"): string | null {
  if (!url) return url;
  const diretto = senzaRimando(url);
  if (!diretto.includes("/preview_")) return diretto;
  return diretto.replace("/preview_", misura === "media" ? "/show_" : "/");
}

/** Per le griglie: la miniatura pesa un quinto e basta, tranne sugli schermi più densi. */
export function misureCarta(url: string | null): string | undefined {
  if (!url?.includes("/preview_")) return undefined;
  return `${senzaRimando(url)} 180w, ${immagine(url, "media")} 500w`;
}

const formatoEuro = new Intl.NumberFormat("it-IT", { style: "currency", currency: "EUR" });

export function euro(valore: number): string {
  return formatoEuro.format(valore);
}

/** Come mostrare un codice lingua nostro (ja -> JP). */
export function etichettaLingua(codice: string | null): string {
  if (codice === null) return "non indicata";
  const etichette: Record<string, string> = { ja: "JP", ko: "KR", zh: "ZH" };
  return etichette[codice] ?? codice.toUpperCase();
}

/** "2026-10-27T00:56:41+00:00" -> "27/10/2026 01:56" (nel fuso del browser). */
export function dataOra(iso: string): string {
  return new Date(iso).toLocaleString("it-IT", { dateStyle: "short", timeStyle: "short" });
}

/** Differenza in percentuale di `valore` rispetto a `riferimento`, es. "+12%". */
export function differenza(valore: number, riferimento: number): string {
  if (riferimento === 0) return "—";
  const percento = Math.round(((valore - riferimento) / riferimento) * 100);
  return `${percento > 0 ? "+" : ""}${percento}%`;
}

/** Perché un annuncio è (o non è) di questa stampa. */
export const ABBINAMENTI: Record<string, { testo: string; spiegazione: string }> = {
  unica: { testo: "unica stampa", spiegazione: "Il codice ha una sola stampa." },
  indizi: {
    testo: "dal titolo",
    spiegazione: "Il titolo indica la versione (alt art, wanted, set...).",
  },
  presunta: {
    testo: "presunta base",
    spiegazione: "Il titolo non indica la versione: si assume la stampa base, prezzo coerente.",
  },
  dedotta: {
    testo: "dedotta dal prezzo",
    spiegazione:
      "Il titolo non indica la versione e il prezzo è impossibile per la base: è l'unica stampa del set con un prezzo compatibile.",
  },
  ambiguo: {
    testo: "stampa incerta",
    spiegazione: "Il titolo non basta a scegliere tra le stampe con questo codice.",
  },
  prezzo_anomalo: {
    testo: "prezzo anomalo",
    spiegazione: "Il prezzo è troppo lontano da CardTrader: forse è un'altra stampa.",
  },
  fuori_gruppo: {
    testo: "prezzo fuori dal gruppo",
    spiegazione:
      "Il prezzo è lontanissimo da quello degli altri annunci di questa stampa: quasi sempre è un'altra stampa o una gradata.",
  },
  nome_diverso: {
    testo: "altro personaggio",
    spiegazione:
      "Il titolo non dice la versione e nomina un altro personaggio: il codice è probabilmente sbagliato.",
  },
};

export const MOTIVI_SCARTO: Record<string, string> = {
  gradata: "carte gradate",
  lotto: "lotti",
  prodotto_sigillato: "prodotti sigillati",
  accessorio: "accessori",
  falsa: "carte false",
  altro_gioco: "altri giochi",
  carta_don: "carte DON!!",
};
