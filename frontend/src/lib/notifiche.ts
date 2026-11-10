"use client";

// Notifiche dell'utente (backend/app/api/notifiche.py): la campanella, le preferenze e le push.
// Le push passano dal service worker (public/sw.js): il browser dà un indirizzo e due chiavi,
// il backend le salva e ci manda gli avvisi (scambi, amicizie, prezzi) anche a sito chiuso.

import { useEffect, useSyncExternalStore } from "react";
import { useDatiUtente } from "./portafoglio";
import { chiama, useSessione } from "./sessione";

export type Notifica = {
  id: number;
  tipo: string;
  titolo: string;
  testo: string;
  url: string | null;
  carta_id: number | null;
  immagine_url: string | null;
  /** Quanti eventi raggruppa (es. 3 doppioni dello stesso amico). */
  n: number;
  letta: boolean;
  creata_il: string;
};

export type Notifiche = { n_non_lette: number; notifiche: Notifica[] };

export type PreferenzeNotifiche = {
  avvisi_prezzo: boolean;
  nuovi_ribassi: boolean;
  push: boolean;
  email: boolean;
  amicizie: boolean;
  scambi: boolean;
  doppioni_amici: boolean;
};

export type StatoNotifiche = PreferenzeNotifiche & {
  push_disponibili: boolean;
  n_dispositivi: number;
};

// Ogni quanto la campanella ricontrolla (gli avvisi arrivano una volta al giorno, ma la
// notifica di prova o un'altra scheda possono aggiungerne).
const OGNI_MS = 2 * 60 * 1000;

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

function useGiro() {
  return useSyncExternalStore(
    iscrivi,
    () => giro,
    () => 0,
  );
}

/** Notifiche recenti; si aggiornano da sole ogni tanto e quando si torna sulla scheda. */
export function useNotifiche() {
  const g = useGiro();
  const { fase } = useSessione();
  useEffect(() => {
    if (fase !== "utente") return;
    const timer = setInterval(nuovoGiro, OGNI_MS);
    const visibile = () => document.visibilityState === "visible" && nuovoGiro();
    document.addEventListener("visibilitychange", visibile);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", visibile);
    };
  }, [fase]);
  // Il parametro "g" il backend lo ignora: serve solo a far rileggere i dati.
  return useDatiUtente<Notifiche>(`/api/notifiche?g=${g}`);
}

export async function segnaLette(): Promise<void> {
  await chiama<null>("/api/notifiche/lette", { method: "POST" });
  nuovoGiro();
}

export function useStatoNotifiche() {
  const g = useGiro();
  return useDatiUtente<StatoNotifiche>(`/api/notifiche/preferenze?g=${g}`);
}

export async function salvaPreferenze(preferenze: PreferenzeNotifiche): Promise<StatoNotifiche> {
  const stato = await chiama<StatoNotifiche>("/api/notifiche/preferenze", {
    method: "PUT",
    body: JSON.stringify(preferenze),
  });
  nuovoGiro();
  return stato;
}

export async function provaNotifica(): Promise<number> {
  const { inviate } = await chiama<{ inviate: number }>("/api/notifiche/prova", {
    method: "POST",
  });
  nuovoGiro();
  return inviate;
}

// --- Push su questo dispositivo ---

/**
 * - non-supportate: browser senza push (o pagina non sicura)
 * - da-installare: iPhone/iPad con Safari: le push arrivano solo all'app aggiunta alla Home
 * - bloccate: l'utente le ha negate dal browser
 * - attive / spente: questo dispositivo è (o non è) iscritto
 */
export type StatoPush = "non-supportate" | "da-installare" | "bloccate" | "attive" | "spente";

function supportate(): boolean {
  return (
    typeof window !== "undefined" &&
    window.isSecureContext &&
    "serviceWorker" in navigator &&
    "PushManager" in window &&
    "Notification" in window
  );
}

function suIos(): boolean {
  return (
    /iPad|iPhone|iPod/.test(navigator.userAgent) ||
    (navigator.maxTouchPoints > 1 && /Mac/.test(navigator.userAgent))
  );
}

function installata(): boolean {
  return (
    window.matchMedia("(display-mode: standalone)").matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true
  );
}

/** Registra il service worker (una volta, all'avvio dell'app). */
export function registraServiceWorker(): Promise<ServiceWorkerRegistration> | null {
  if (!supportate()) return null;
  return navigator.serviceWorker.register("/sw.js", { scope: "/", updateViaCache: "none" });
}

export async function statoPush(): Promise<StatoPush> {
  if (!supportate()) return suIos() && !installata() ? "da-installare" : "non-supportate";
  if (Notification.permission === "denied") return "bloccate";
  const registrazione = await navigator.serviceWorker.getRegistration("/");
  const iscrizione = await registrazione?.pushManager.getSubscription();
  return iscrizione ? "attive" : "spente";
}

function chiaveInByte(base64url: string): Uint8Array<ArrayBuffer> {
  const riempimento = "=".repeat((4 - (base64url.length % 4)) % 4);
  const base64 = (base64url + riempimento).replace(/-/g, "+").replace(/_/g, "/");
  const testo = atob(base64);
  const byte = new Uint8Array(new ArrayBuffer(testo.length));
  for (let i = 0; i < testo.length; i++) byte[i] = testo.charCodeAt(i);
  return byte;
}

function nomeDispositivo(): string {
  const ua = navigator.userAgent;
  const browser = /Edg\//.test(ua)
    ? "Edge"
    : /Firefox\//.test(ua)
      ? "Firefox"
      : /Chrome\//.test(ua)
        ? "Chrome"
        : /Safari\//.test(ua)
          ? "Safari"
          : "Browser";
  const sistema = /Android/.test(ua)
    ? "Android"
    : suIos()
      ? "iPhone"
      : /Windows/.test(ua)
        ? "Windows"
        : /Mac/.test(ua)
          ? "Mac"
          : "Linux";
  return `${browser} su ${sistema}`;
}

export class ErrorePush extends Error {}

async function chiavePush(): Promise<string | null> {
  const { chiave } = await chiama<{ chiave: string | null }>("/api/notifiche/push/chiave");
  return chiave;
}

/** Chiede il permesso, iscrive questo dispositivo e lo registra sul backend. */
export async function attivaPush(): Promise<void> {
  if (!supportate()) throw new ErrorePush("Questo browser non riceve notifiche push.");
  // Il permesso si chiede subito, prima di ogni richiesta in rete: Safari (iPhone) mostra la
  // domanda solo se arriva dritta dal tocco sul bottone. Chi chiama controlla prima che il
  // server abbia le push attive (push_disponibili).
  const permesso = await Notification.requestPermission();
  if (permesso !== "granted") {
    throw new ErrorePush(
      permesso === "denied"
        ? "Hai bloccato le notifiche: riattivale dalle impostazioni del browser per questo sito."
        : "Serve il permesso per le notifiche.",
    );
  }
  const chiave = await chiavePush();
  if (!chiave) {
    throw new ErrorePush("Le notifiche push non sono ancora configurate sul server.");
  }
  const registrazione = (await registraServiceWorker()) ?? (await navigator.serviceWorker.ready);
  await navigator.serviceWorker.ready;
  let iscrizione = await registrazione.pushManager.getSubscription();
  if (iscrizione) {
    // Iscritto con un'altra chiave (es. chiave del server cambiata): si rifà da capo.
    const attuale = iscrizione.options.applicationServerKey;
    const uguale =
      attuale !== null && new Uint8Array(attuale).toString() === chiaveInByte(chiave).toString();
    if (!uguale) {
      await iscrizione.unsubscribe();
      iscrizione = null;
    }
  }
  iscrizione ??= await registrazione.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: chiaveInByte(chiave),
  });
  const dati = iscrizione.toJSON();
  await chiama("/api/notifiche/push/iscrizioni", {
    method: "POST",
    body: JSON.stringify({
      endpoint: dati.endpoint,
      keys: dati.keys,
      dispositivo: nomeDispositivo(),
    }),
  });
  nuovoGiro();
}

/**
 * All'apertura dell'app: se questo dispositivo ha già il permesso e un'iscrizione, la ridà al
 * backend (che può averla tolta, per esempio dopo un cambio di chiave del server o un altro
 * account sullo stesso telefono) e la rifà se è stata fatta con una chiave vecchia. Non chiede
 * niente all'utente.
 */
export async function sincronizzaPush(): Promise<void> {
  if (!supportate() || Notification.permission !== "granted") return;
  const registrazione = await navigator.serviceWorker.getRegistration("/");
  if (!(await registrazione?.pushManager.getSubscription())) return;
  await attivaPush();
}

/** Toglie questo dispositivo: niente più push qui (gli altri dispositivi restano). */
export async function disattivaPush(): Promise<void> {
  if (!supportate()) return;
  const registrazione = await navigator.serviceWorker.getRegistration("/");
  const iscrizione = await registrazione?.pushManager.getSubscription();
  if (!iscrizione) return;
  await chiama<null>("/api/notifiche/push/disiscrivi", {
    method: "POST",
    body: JSON.stringify({ endpoint: iscrizione.endpoint }),
  }).catch(() => null);
  await iscrizione.unsubscribe();
  nuovoGiro();
}

// --- Invito alle push al primo avvio ---

/**
 * Cosa ha risposto l'utente all'invito, su questo dispositivo (localStorage):
 * - si / no: non si chiede più (le push restano attivabili dal profilo)
 * - ios: era su iPhone in Safari e gli abbiamo spiegato come installare l'app; quando la apre
 *   dalla schermata Home gli si chiede delle push
 */
export type RispostaInvito = "si" | "no" | "ios";

/** Cosa mostrare: la domanda sulle push, le istruzioni per installare su iPhone o niente. */
export type InvitoPush = "push" | "installa" | null;

const chiaveInvito = (utenteId: number) => `invito-push:${utenteId}`;

function rispostaInvito(utenteId: number): RispostaInvito | null {
  try {
    const valore = localStorage.getItem(chiaveInvito(utenteId));
    return valore === "si" || valore === "no" || valore === "ios" ? valore : null;
  } catch {
    return null;
  }
}

export function salvaRispostaInvito(utenteId: number, risposta: RispostaInvito): void {
  try {
    localStorage.setItem(chiaveInvito(utenteId), risposta);
  } catch {
    // Senza localStorage l'invito potrà ricomparire alla prossima visita: pazienza.
  }
}

/**
 * Se a questo utente, su questo dispositivo, va chiesto delle push. Una volta sola: dopo un sì o
 * un no non si chiede più. Niente invito se le push sono già attive, bloccate dal browser,
 * impossibili qui o spente sul server.
 */
export async function invitoDaMostrare(utenteId: number): Promise<InvitoPush> {
  const risposta = rispostaInvito(utenteId);
  if (risposta === "si" || risposta === "no") return null;
  const stato = await statoPush();
  const invito: InvitoPush =
    stato === "spente"
      ? "push"
      : stato === "da-installare" && risposta !== "ios"
        ? "installa"
        : null;
  if (invito === null) return null;
  return (await chiavePush()) ? invito : null;
}

/** "2 ore fa", "ieri", "12 ott". */
export function quando(iso: string, adesso: number): string {
  const ms = adesso - new Date(iso).getTime();
  const minuti = Math.round(ms / 60000);
  if (minuti < 1) return "adesso";
  if (minuti < 60) return `${minuti} min fa`;
  const ore = Math.round(minuti / 60);
  if (ore < 24) return `${ore} ${ore === 1 ? "ora" : "ore"} fa`;
  const giorni = Math.round(ore / 24);
  if (giorni === 1) return "ieri";
  if (giorni < 7) return `${giorni} giorni fa`;
  return new Date(iso).toLocaleDateString("it-IT", { day: "numeric", month: "short" });
}
