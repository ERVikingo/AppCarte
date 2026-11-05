"use client";

// Portafoglio dell'utente: tipi delle risposte e chiamate alle API protette dal login
// (backend/app/api/portafoglio.py e ubicazioni.py). Gli importi arrivano come testo ("6.36"),
// perché il backend li calcola con i decimali esatti: si convertono con numero().

import { useEffect, useState, useSyncExternalStore } from "react";
import { API_URL } from "./api";
import { ErroreAccesso, chiama, leggiToken, useSessione } from "./sessione";

/** Importo in euro come lo manda il backend, es. "6.36". */
export type Importo = string;

export function numero(importo: Importo): number;
export function numero(importo: Importo | null): number | null;
export function numero(importo: Importo | null): number | null {
  return importo === null ? null : Number(importo);
}

export type Affidabilita = "alta" | "media" | "bassa";

export type RigaPortafoglio = {
  posizione_id: number;
  carta_id: number;
  codice: string;
  nome: string;
  copie: number;
  lingua: string;
  condizione: string | null;
  condizione_usata: string;
  /** "carta", oppure bustina, box, case, tin, mazzo. */
  tipo: string;
  /** "PSA 9": carta gradata, valutata con i prezzi delle gradate. */
  grading: string | null;
  costo: Importo;
  prezzo_unitario: Importo | null;
  n_offerte: number | null;
  data_prezzo: string | null;
  affidabilita: Affidabilita | null;
  valore: Importo | null;
  profitto: Importo | null;
  profitto_percentuale: Importo | null;
  avvisi: string[];
  immagine_url: string | null;
  rarita: string | null;
  set_nome: string | null;
  ubicazione: string | null;
  data_acquisto: string | null;
  creato_il: string | null;
  /** Trovata in una bustina invece che comprata: costo zero. */
  sbustata: boolean;
  foil: boolean;
};

export type Riepilogo = {
  valuta: string;
  data_prezzo_piu_recente: string | null;
  n_posizioni: number;
  n_copie: number;
  n_senza_prezzo: number;
  costo_totale: Importo;
  costo_valutato: Importo;
  costo_senza_prezzo: Importo;
  valore_totale: Importo;
  profitto_latente: Importo;
  profitto_latente_percentuale: Importo | null;
  valore_netto: Importo;
  commissione: Importo;
  righe: RigaPortafoglio[];
};

export type Andamento = {
  giorni: number;
  punti: { data: string; valore: Importo; n_valutate: number }[];
  variazione: Importo | null;
  variazione_percentuale: Importo | null;
};

export type Acquisto = {
  id: number;
  carta_id: number;
  codice: string;
  nome: string;
  tipo: string;
  quantita: number;
  lingua: string;
  condizione: string | null;
  societa_grading: string | null;
  voto: Importo | null;
  grading: string | null;
  costo_unitario: Importo;
  spese: Importo;
  costo_totale: Importo;
  data_acquisto: string | null;
  ubicazione_id: number | null;
  note: string | null;
  copie_vendute: number;
  sbustata: boolean;
  foil: boolean;
};

export type DettaglioAcquisto = Acquisto & {
  rarita: string | null;
  versione: string | null;
  immagine_url: string | null;
  set_nome: string;
  ubicazione: string | null;
  copie: number;
  valutazione: RigaPortafoglio | null;
  canale_netto: string;
  netto: Importo | null;
  tariffe_verificate: boolean;
};

export type DatiAcquisto = {
  carta_id: number;
  quantita: number;
  lingua: string;
  condizione: string | null;
  /** Solo per le carte gradate: vanno insieme e senza condizione. */
  societa_grading: string | null;
  voto: string | null;
  costo_unitario: string;
  spese: string;
  data_acquisto: string | null;
  ubicazione_id: number | null;
  note: string | null;
  /** Trovata in una bustina: il backend mette costo e spese a zero. */
  sbustata: boolean;
  foil: boolean;
};

/** Società di grading che il backend riconosce (backend/app/prezzi/gradate.py). */
export const SOCIETA_GRADING = ["PSA", "BGS", "CGC", "SGC", "GRAAD", "AP"];

/** I voti, dal più alto, a passi di mezzo punto. */
export const VOTI = Array.from({ length: 19 }, (_, i) => String(10 - i / 2));

/** Come si chiamano i prodotti sigillati (il `tipo` delle carte che non sono carte). */
export const TIPI_SIGILLATO: Record<string, string> = {
  bustina: "Bustina",
  box: "Box",
  case: "Case",
  tin: "Tin",
  mazzo: "Mazzo",
};

export function eSigillato(tipo: string): boolean {
  return tipo !== "carta";
}

/** "PSA 9" / "BGS 9.5" da società e voto (il voto arriva come "9.0" o "9.5"). */
export function etichettaGrading(societa: string, voto: string | number): string {
  const numero = Number(voto);
  return `${societa} ${Number.isInteger(numero) ? numero : numero.toFixed(1)}`;
}

export type Ubicazione = {
  id: number;
  nome: string;
  tipo: string;
  note: string | null;
  n_acquisti: number;
  n_copie: number;
};

type Stato<T> = { chiave: string; percorso: string; dati: T | null; errore: string | null };

/**
 * Legge un percorso protetto dal login (come useDati, ma con il token). Finché la sessione si
 * verifica resta in caricamento; per gli ospiti non chiama nulla. `ricarica()` rilegge i dati
 * tenendo quelli vecchi a schermo, così la pagina non lampeggia.
 */
export function useDatiUtente<T>(percorso: string | null) {
  const { fase } = useSessione();
  const [versione, setVersione] = useState(0);
  const [stato, setStato] = useState<Stato<T> | null>(null);
  const chiave = percorso !== null && fase === "utente" ? `${percorso}#${versione}` : null;

  useEffect(() => {
    if (chiave === null || percorso === null) return;
    let annullata = false;
    chiama<T>(percorso)
      .then((dati) => !annullata && setStato({ chiave, percorso, dati, errore: null }))
      .catch((errore: unknown) => {
        if (annullata) return;
        const messaggio = errore instanceof ErroreAccesso ? errore.message : "Errore sconosciuto";
        setStato({ chiave, percorso, dati: null, errore: messaggio });
      });
    return () => {
      annullata = true;
    };
  }, [chiave, percorso]);

  const aggiornato = stato !== null && stato.chiave === chiave;
  const stessoPercorso = stato !== null && stato.percorso === percorso;
  return {
    fase,
    dati: aggiornato || stessoPercorso ? (stato?.dati ?? null) : null,
    errore: aggiornato ? stato.errore : null,
    caricamento: fase === "verifica" || (chiave !== null && !aggiornato),
    ricarica: () => setVersione((v) => v + 1),
  };
}

export function salvaAcquisto(dati: DatiAcquisto, id?: number): Promise<Acquisto> {
  return chiama<Acquisto>(id ? `/api/portafoglio/acquisti/${id}` : "/api/portafoglio/acquisti", {
    method: id ? "PUT" : "POST",
    body: JSON.stringify(dati),
  });
}

export function eliminaAcquisto(id: number): Promise<null> {
  return chiama<null>(`/api/portafoglio/acquisti/${id}`, { method: "DELETE" });
}

export function creaUbicazione(nome: string): Promise<Ubicazione> {
  return chiama<Ubicazione>("/api/portafoglio/ubicazioni", {
    method: "POST",
    body: JSON.stringify({ nome }),
  });
}

export const TIPI_UBICAZIONE = [
  { codice: "raccoglitore", nome: "Raccoglitore" },
  { codice: "scatola", nome: "Scatola" },
  { codice: "cassaforte", nome: "Cassaforte" },
  { codice: "altro", nome: "Altro" },
];

export type DatiUbicazione = { nome: string; tipo: string; note: string | null };

export function salvaUbicazione(dati: DatiUbicazione, id?: number): Promise<Ubicazione> {
  return chiama<Ubicazione>(
    id ? `/api/portafoglio/ubicazioni/${id}` : "/api/portafoglio/ubicazioni",
    { method: id ? "PUT" : "POST", body: JSON.stringify(dati) },
  );
}

export function eliminaUbicazione(id: number): Promise<null> {
  return chiama<null>(`/api/portafoglio/ubicazioni/${id}`, { method: "DELETE" });
}

export type ErroreImportazione = { riga: number; messaggio: string };

export type EsitoImportazione = {
  simulazione: boolean;
  importati: number;
  ubicazioni_create: string[];
  errori: ErroreImportazione[];
};

/**
 * Controlla (simulazione) o importa un CSV. Il backend risponde 422 con l'elenco degli errori
 * riga per riga: quella risposta è un esito come gli altri, non un errore da mostrare tal quale.
 */
export async function importaCsv(file: File, simulazione: boolean): Promise<EsitoImportazione> {
  const token = leggiToken();
  let risposta: Response;
  try {
    risposta = await fetch(`${API_URL}/api/portafoglio/import?simulazione=${simulazione}`, {
      method: "POST",
      headers: {
        "Content-Type": "text/csv",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: file,
    });
  } catch {
    throw new ErroreAccesso("Il server non risponde. Il backend è acceso?", 0);
  }
  const corpo = await risposta.json().catch(() => null);
  if (risposta.status === 422 && Array.isArray(corpo?.errori)) return corpo as EsitoImportazione;
  if (!risposta.ok) {
    const dettaglio = typeof corpo?.detail === "string" ? corpo.detail : null;
    throw new ErroreAccesso(dettaglio ?? "Importazione non riuscita, riprova.", risposta.status);
  }
  return corpo as EsitoImportazione;
}

/** Scarica il CSV del portafoglio. Serve il token, quindi non basta un link diretto. */
export async function esportaCsv(): Promise<void> {
  const token = leggiToken();
  let risposta: Response;
  try {
    risposta = await fetch(`${API_URL}/api/portafoglio/export.csv`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
  } catch {
    throw new ErroreAccesso("Il server non risponde. Il backend è acceso?", 0);
  }
  if (!risposta.ok) throw new ErroreAccesso("Esportazione non riuscita, riprova.", risposta.status);
  const url = URL.createObjectURL(await risposta.blob());
  const collegamento = document.createElement("a");
  collegamento.href = url;
  collegamento.download = "portafoglio.csv";
  collegamento.click();
  // Il download parte al click: l'indirizzo si libera dopo, non subito.
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/**
 * Lingue e condizioni che il backend accetta (backend/app/domain/dati). Le lingue sono quelle in
 * cui One Piece Card Game esiste davvero (giochi.yaml): niente italiano, tedesco o spagnolo.
 */
export const LINGUE_ACQUISTO = ["ja", "en", "fr", "zh", "ko"];
export const LINGUE_PRINCIPALI = ["ja", "en"];

const LINGUE_DEI_GIOCHI: Record<string, string[]> = {
  pokemon: ["it", "en", "ja", "fr", "de", "es", "pt", "ko", "zh"],
  lorcana: ["en", "it", "fr", "de", "es", "ja", "zh"],
};
const LINGUE_PRINCIPALI_DEI_GIOCHI: Record<string, string[]> = {
  pokemon: ["it", "en", "ja"],
  lorcana: ["en", "it"],
};

/** Le lingue in cui esiste un gioco, le stesse di giochi.yaml. */
export function lingueDelGioco(gioco: string | undefined): string[] {
  return LINGUE_DEI_GIOCHI[gioco ?? ""] ?? LINGUE_ACQUISTO;
}

/** Le lingue da proporre subito quando si aggiunge una carta. */
export function linguePrincipaliDelGioco(gioco: string | undefined): string[] {
  return LINGUE_PRINCIPALI_DEI_GIOCHI[gioco ?? ""] ?? LINGUE_PRINCIPALI;
}
export const CONDIZIONI = [
  { codice: "NM", nome: "Near Mint" },
  { codice: "EX", nome: "Excellent" },
  { codice: "GD", nome: "Good" },
  { codice: "LP", nome: "Light Played" },
  { codice: "PL", nome: "Played" },
  { codice: "PO", nome: "Poor" },
];

/** "2026-10-27" -> "27/10/2026". */
export function dataBreve(iso: string | null): string {
  if (!iso) return "—";
  const [anno, mese, giorno] = iso.slice(0, 10).split("-");
  return `${giorno}/${mese}/${anno}`;
}

/** Oggi nel formato dei campi data ("2026-10-28"), nel fuso del browser. */
export function oggiIso(): string {
  const adesso = new Date();
  adesso.setMinutes(adesso.getMinutes() - adesso.getTimezoneOffset());
  return adesso.toISOString().slice(0, 10);
}

// L'ora si legge solo nel browser: durante il prerender resterebbe quella della build.
const nessunaIscrizione = () => () => {};
let adessoAlCaricamento: number | null = null;
const adessoNelBrowser = () => (adessoAlCaricamento ??= Date.now());
const adessoSulServer = () => null;

/** Millisecondi di quando la pagina è stata aperta (null durante il prerender). */
export function useAdesso(): number | null {
  return useSyncExternalStore(nessunaIscrizione, adessoNelBrowser, adessoSulServer);
}

// ---- Vendite e profitto realizzato (backend/app/api/portafoglio.py) ----

export type VenditaRegistrata = {
  id: number;
  acquisto_id: number;
  carta_id: number;
  codice: string;
  nome: string;
  tipo: string;
  grading: string | null;
  immagine_url: string | null;
  lingua: string;
  condizione: string | null;
  quantita: number;
  prezzo_unitario: Importo;
  spese: Importo;
  data_vendita: string;
  piattaforma: string | null;
  note: string | null;
  /** Prezzo x copie, prima delle spese. */
  ricavo: Importo;
  /** Costo delle copie vendute, con la quota di spese d'acquisto. */
  costo: Importo;
  profitto: Importo;
  profitto_percentuale: Importo | null;
};

export type RiepilogoVendite = {
  valuta: string;
  n_vendite: number;
  n_copie: number;
  ricavo: Importo;
  spese: Importo;
  costo: Importo;
  profitto_realizzato: Importo;
  profitto_realizzato_percentuale: Importo | null;
  vendite: VenditaRegistrata[];
};

export type DatiVendita = {
  quantita: number;
  prezzo_unitario: string;
  spese: string;
  data_vendita: string;
  piattaforma: string | null;
  note: string | null;
};

/** Dove si può aver venduto: il codice si salva, il nome si mostra. */
export const PIATTAFORME_VENDITA = [
  { codice: "vinted_it", nome: "Vinted" },
  { codice: "ebay_it", nome: "eBay" },
  { codice: "cardtrader", nome: "CardTrader" },
  { codice: "di_persona", nome: "Di persona" },
  { codice: "altro", nome: "Altro" },
];

export function nomePiattaforma(codice: string | null): string {
  return PIATTAFORME_VENDITA.find((p) => p.codice === codice)?.nome ?? codice ?? "—";
}

export function registraVendita(acquistoId: number, dati: DatiVendita): Promise<VenditaRegistrata> {
  return chiama<VenditaRegistrata>(`/api/portafoglio/acquisti/${acquistoId}/vendite`, {
    method: "POST",
    body: JSON.stringify(dati),
  });
}

export function eliminaVendita(id: number): Promise<null> {
  return chiama<null>(`/api/portafoglio/vendite/${id}`, { method: "DELETE" });
}
