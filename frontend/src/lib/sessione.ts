"use client";

// Sessione dell'utente: il token di accesso sta nel browser (localStorage) e il profilo arriva
// dal backend (/api/accesso/io). Ogni componente che usa useSessione() si aggiorna da solo
// quando l'utente accede, esce o finisce il primo avvio.
//
// Il token va in localStorage e non in un cookie perché frontend e backend in produzione
// stanno su domini diversi (Vercel e Railway/Render), dove i cookie di terze parti sono bloccati.

import { useSyncExternalStore } from "react";
import { API_URL } from "./api";

/** Chi vede un dato: solo il proprietario, i suoi amici, o chiunque. */
export type Livello = "io" | "amici" | "tutti";

export type Privacy = {
  valore_totale: Livello;
  portafoglio: Livello;
  /** Quanto ho pagato: si vede solo insieme al portafoglio. */
  acquisti: Livello;
  wishlist: Livello;
  doppioni: Livello;
  attivita: Livello;
};

export type Profilo = {
  id: number;
  email: string;
  nome: string | null;
  /** Il nome unico (senza @) per trovarsi e per il link /u/nome; null finché non lo sceglie. */
  username: string | null;
  giochi: string[];
  lingue: string[];
  privacy: Privacy;
  onboarding_completato: boolean;
  /** Percorso della foto sul backend (es. /api/foto/abc...), null se non c'è. */
  foto_url: string | null;
};

/** "verifica": c'è un token e si sta chiedendo il profilo; serve per non far lampeggiare la UI. */
export type Fase = "verifica" | "ospite" | "utente";

type Stato = { fase: Fase; utente: Profilo | null };

const CHIAVE_TOKEN = "sessione_token";
const SERVER: Stato = { fase: "verifica", utente: null };

let stato: Stato = SERVER;
let avviata = false;
const ascoltatori = new Set<() => void>();

function imposta(nuovo: Stato) {
  stato = nuovo;
  for (const a of ascoltatori) a();
}

export function leggiToken(): string | null {
  try {
    return localStorage.getItem(CHIAVE_TOKEN);
  } catch {
    return null;
  }
}

function salvaToken(token: string | null) {
  try {
    if (token) localStorage.setItem(CHIAVE_TOKEN, token);
    else localStorage.removeItem(CHIAVE_TOKEN);
  } catch {
    // Senza localStorage l'accesso dura solo finché la pagina resta aperta.
  }
}

/** Errore restituito dal backend, con un messaggio già pronto da mostrare. */
export class ErroreAccesso extends Error {
  constructor(
    messaggio: string,
    readonly stato: number,
  ) {
    super(messaggio);
  }
}

/** FastAPI risponde {detail: "testo"} oppure, per i dati non validi, {detail: [{msg}, ...]}. */
function messaggioDa(corpo: unknown, stato: number): string {
  const dettaglio = (corpo as { detail?: unknown } | null)?.detail;
  if (typeof dettaglio === "string") return dettaglio;
  if (Array.isArray(dettaglio) && dettaglio.length > 0) {
    const primo = dettaglio[0] as { msg?: string };
    if (primo.msg) return primo.msg.replace(/^Value error, /, "");
  }
  return stato >= 500 ? "Il server ha un problema, riprova tra poco." : "Richiesta non valida.";
}

/** Chiama il backend con il token dell'utente, se c'è. Gli errori arrivano come ErroreAccesso. */
export async function chiama<T>(percorso: string, opzioni: RequestInit = {}): Promise<T> {
  const token = leggiToken();
  let risposta: Response;
  try {
    risposta = await fetch(`${API_URL}${percorso}`, {
      ...opzioni,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...opzioni.headers,
      },
    });
  } catch {
    throw new ErroreAccesso("Il server non risponde. Il backend è acceso?", 0);
  }
  // 204 (eliminazioni): nessun corpo da leggere.
  const corpo = risposta.status === 204 ? null : await risposta.json().catch(() => null);
  if (!risposta.ok) throw new ErroreAccesso(messaggioDa(corpo, risposta.status), risposta.status);
  return corpo as T;
}

function avvia() {
  if (avviata || typeof window === "undefined") return;
  avviata = true;
  if (!leggiToken()) {
    imposta({ fase: "ospite", utente: null });
    return;
  }
  chiama<Profilo>("/api/accesso/io")
    .then((utente) => imposta({ fase: "utente", utente }))
    .catch((errore: unknown) => {
      // Token scaduto o non valido: si torna ospiti. Server spento: il token resta per dopo.
      if (errore instanceof ErroreAccesso && errore.stato === 401) salvaToken(null);
      imposta({ fase: "ospite", utente: null });
    });
}

function iscrivi(ascoltatore: () => void) {
  avvia();
  ascoltatori.add(ascoltatore);
  return () => ascoltatori.delete(ascoltatore);
}

export function useSessione(): Stato {
  return useSyncExternalStore(
    iscrivi,
    () => stato,
    () => SERVER,
  );
}

type RispostaAccesso = { token: string; utente: Profilo };

function entra(risposta: RispostaAccesso): Profilo {
  salvaToken(risposta.token);
  imposta({ fase: "utente", utente: risposta.utente });
  return risposta.utente;
}

export async function registrati(dati: {
  email: string;
  password: string;
  nome: string;
  /** Codice del link d'invito di un amico: dopo la registrazione siete subito amici. */
  invito?: string;
  /** Ha accettato termini d'uso e informativa privacy (senza, il backend rifiuta). */
  consenso: boolean;
}): Promise<Profilo> {
  return entra(
    await chiama<RispostaAccesso>("/api/accesso/registrati", {
      method: "POST",
      body: JSON.stringify(dati),
    }),
  );
}

/** Tutti i dati dell'utente (esportazione GDPR), come testo JSON pronto da salvare. */
export async function leggiIMieiDati(): Promise<string> {
  const dati = await chiama<unknown>("/api/accesso/io/dati");
  return JSON.stringify(dati, null, 2);
}

/** Elimina per sempre l'account e i suoi dati; chiede la password. Poi esce da questo browser. */
export async function eliminaAccount(password: string): Promise<void> {
  await chiama<null>("/api/accesso/io", { method: "DELETE", body: JSON.stringify({ password }) });
  esci();
}

export async function accedi(dati: { email: string; password: string }): Promise<Profilo> {
  return entra(
    await chiama<RispostaAccesso>("/api/accesso/accedi", {
      method: "POST",
      body: JSON.stringify(dati),
    }),
  );
}

export async function completaPrimoAvvio(dati: {
  giochi: string[];
  lingue: string[];
  privacy: Privacy;
}): Promise<Profilo> {
  const utente = await chiama<Profilo>("/api/accesso/io/primo-avvio", {
    method: "PUT",
    body: JSON.stringify(dati),
  });
  imposta({ fase: "utente", utente });
  return utente;
}

/** Cosa del portafoglio possono vedere gli altri. */
export async function aggiornaPrivacy(privacy: Privacy): Promise<Profilo> {
  const utente = await chiama<Profilo>("/api/accesso/io/privacy", {
    method: "PUT",
    body: JSON.stringify(privacy),
  });
  imposta({ fase: "utente", utente });
  return utente;
}

/** Il nickname, cioè il nome che si vede nell'app (2-30 caratteri). */
export async function cambiaNome(nome: string): Promise<Profilo> {
  const utente = await chiama<Profilo>("/api/accesso/io/nome", {
    method: "PUT",
    body: JSON.stringify({ nome }),
  });
  imposta({ fase: "utente", utente });
  return utente;
}

/** Nome utente: tra 3 e 20 caratteri, lettere minuscole, numeri e _ (vedi backend/app/nome_utente.py). */
export const MIN_NOME_UTENTE = 3;
export const MAX_NOME_UTENTE = 20;

export type Disponibilita = { username: string; disponibile: boolean; motivo: string | null };

/** "È libero?": il backend dice anche perché un nome non va bene (riservato, già preso...). */
export function controllaNomeUtente(nome: string, segnale?: AbortSignal): Promise<Disponibilita> {
  return chiama<Disponibilita>(
    `/api/accesso/nome-utente/disponibile?nome=${encodeURIComponent(nome)}`,
    { signal: segnale },
  );
}

export async function impostaNomeUtente(username: string): Promise<Profilo> {
  const utente = await chiama<Profilo>("/api/accesso/io/nome-utente", {
    method: "PUT",
    body: JSON.stringify({ username }),
  });
  imposta({ fase: "utente", utente });
  return utente;
}

/** Peso massimo accettato dal backend (app/foto_profilo.py). */
export const MAX_BYTE_FOTO = 5 * 1024 * 1024;

/** Carica una foto profilo: il backend la ritaglia quadrata e toglie i metadati. */
export async function caricaFoto(file: File): Promise<Profilo> {
  if (file.size > MAX_BYTE_FOTO) {
    throw new ErroreAccesso("La foto è troppo pesante (massimo 5 MB).", 413);
  }
  const utente = await chiama<Profilo>("/api/accesso/io/foto", {
    method: "PUT",
    body: file,
    headers: { "Content-Type": file.type || "application/octet-stream" },
  });
  imposta({ fase: "utente", utente });
  return utente;
}

export async function togliFoto(): Promise<Profilo> {
  const utente = await chiama<Profilo>("/api/accesso/io/foto", { method: "DELETE" });
  imposta({ fase: "utente", utente });
  return utente;
}

/** Indirizzo completo della foto profilo, o null. */
export function urlFoto(utente: Profilo | null): string | null {
  return utente?.foto_url ? `${API_URL}${utente.foto_url}` : null;
}

/** Il nome da mostrare: il nickname, altrimenti la parte prima della @ dell'email. */
export function nomeVisibile(utente: Profilo): string {
  return utente.nome ?? utente.email.split("@")[0];
}

export function esci() {
  // Si avvisa il backend perché il token smetta di valere ovunque. È una richiesta "spara e
  // dimentica": se il server non risponde l'utente esce lo stesso da questo browser.
  // (chiama() legge il token subito, prima che lo si cancelli qui sotto.)
  if (leggiToken()) chiama<null>("/api/accesso/esci", { method: "POST" }).catch(() => {});
  salvaToken(null);
  // La copia offline della lista fiera (lib/fiera.ts) è dell'utente: non resta a chi viene dopo.
  try {
    localStorage.removeItem("fiera_offline");
  } catch {
    // storage bloccato: non c'era niente
  }
  imposta({ fase: "ospite", utente: null });
}

/** Chiede l'email con il link per reimpostare la password. La risposta è sempre la stessa. */
export async function richiediRecuperoPassword(email: string): Promise<string> {
  const risposta = await chiama<{ messaggio: string }>("/api/accesso/password-dimenticata", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
  return risposta.messaggio;
}

/** Imposta la nuova password con il token arrivato per email (vale una volta sola). */
export async function reimpostaPassword(dati: { token: string; password: string }): Promise<void> {
  await chiama<null>("/api/accesso/reimposta-password", {
    method: "POST",
    body: JSON.stringify(dati),
  });
}

/** Dove mandare l'utente dopo l'accesso: al primo avvio se non l'ha finito, altrimenti indietro. */
export function destinazioneDopoAccesso(utente: Profilo, prossima: string | null): string {
  if (!utente.onboarding_completato) return "/benvenuto";
  // Solo percorsi interni: un "?prossima=https://..." non deve portare fuori dall'app.
  return prossima && prossima.startsWith("/") && !prossima.startsWith("//") ? prossima : "/";
}
