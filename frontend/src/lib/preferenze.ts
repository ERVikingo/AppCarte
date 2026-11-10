"use client";

// Preferenze dell'utente salvate nel browser: tema e valuta in cui mostrare i prezzi.
// Tutti i prezzi del backend sono in euro: la conversione avviene solo qui, al momento di
// mostrarli, con il cambio della BCE (Frankfurter). Senza rete si usa un cambio indicativo.

import { useSyncExternalStore } from "react";

export type Tema = "dark" | "light" | "system";
export type Valuta = "EUR" | "USD" | "GBP" | "CHF" | "JPY";

export const VALUTE: { codice: Valuta; nome: string; simbolo: string }[] = [
  { codice: "EUR", nome: "Euro", simbolo: "€" },
  { codice: "USD", nome: "Dollaro USA", simbolo: "$" },
  { codice: "GBP", nome: "Sterlina", simbolo: "£" },
  { codice: "CHF", nome: "Franco svizzero", simbolo: "Fr." },
  { codice: "JPY", nome: "Yen", simbolo: "¥" },
];

// Usato solo se la richiesta del cambio fallisce: meglio un valore vicino che niente.
const CAMBI_INDICATIVI: Record<Valuta, number> = {
  EUR: 1,
  USD: 1.08,
  GBP: 0.85,
  CHF: 0.94,
  JPY: 165,
};

type Stato = {
  tema: Tema;
  valuta: Valuta;
  cambi: Record<Valuta, number>;
  /** Data del cambio BCE, null se è quello indicativo. */
  dataCambi: string | null;
};

const INIZIALE: Stato = { tema: "dark", valuta: "EUR", cambi: CAMBI_INDICATIVI, dataCambi: null };

let stato: Stato = INIZIALE;
let caricato = false;
let cambiChiesti = false;
const ascoltatori = new Set<() => void>();

function avvisa() {
  for (const a of ascoltatori) a();
}

function leggiSalvato(chiave: string): string | null {
  try {
    return localStorage.getItem(chiave);
  } catch {
    return null;
  }
}

function salva(chiave: string, valore: string) {
  try {
    localStorage.setItem(chiave, valore);
  } catch {
    // Senza localStorage la preferenza vale solo per questa visita.
  }
}

const scuroDiSistema = () =>
  typeof window !== "undefined" && window.matchMedia("(prefers-color-scheme: dark)").matches;

/** Mette su <html> il tema da disegnare (con "system" segue il sistema operativo). */
function applicaTema(tema: Tema) {
  const effettivo = tema === "system" ? (scuroDiSistema() ? "dark" : "light") : tema;
  document.documentElement.dataset.theme = effettivo;
  // Sul telefono la barra del browser (e quella di stato dell'app installata) prende il colore
  // dello sfondo: gli stessi valori di --fondo in globals.css.
  document
    .querySelector('meta[name="theme-color"]')
    ?.setAttribute("content", effettivo === "light" ? "#efece4" : "#0a0a0b");
}

function carica() {
  if (caricato || typeof window === "undefined") return;
  caricato = true;
  const tema = leggiSalvato("tema");
  const valuta = leggiSalvato("valuta");
  stato = {
    ...stato,
    tema: tema === "light" || tema === "system" ? tema : "dark",
    valuta: VALUTE.some((v) => v.codice === valuta) ? (valuta as Valuta) : "EUR",
  };
  window
    .matchMedia("(prefers-color-scheme: dark)")
    .addEventListener("change", () => stato.tema === "system" && applicaTema("system"));
  // Il tema su <html> c'è già (script in layout.tsx): qui si allinea la barra del browser.
  applicaTema(stato.tema);
  if (stato.valuta !== "EUR") chiediCambi();
}

function chiediCambi() {
  if (cambiChiesti) return;
  cambiChiesti = true;
  fetch("https://api.frankfurter.dev/v1/latest?base=EUR&symbols=USD,GBP,CHF,JPY")
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
    .then((dati: { date: string; rates: Partial<Record<Valuta, number>> }) => {
      stato = {
        ...stato,
        cambi: { ...CAMBI_INDICATIVI, ...dati.rates, EUR: 1 },
        dataCambi: dati.date,
      };
      avvisa();
    })
    .catch(() => {
      // Resta il cambio indicativo; si riprova alla prossima visita.
    });
}

function iscrivi(ascoltatore: () => void) {
  carica();
  ascoltatori.add(ascoltatore);
  return () => ascoltatori.delete(ascoltatore);
}

const leggi = () => stato;
const leggiServer = () => INIZIALE;

export function usePreferenze() {
  const attuale = useSyncExternalStore(iscrivi, leggi, leggiServer);
  return {
    ...attuale,
    impostaTema(tema: Tema) {
      stato = { ...stato, tema };
      salva("tema", tema);
      applicaTema(tema);
      avvisa();
    },
    impostaValuta(valuta: Valuta) {
      stato = { ...stato, valuta };
      salva("valuta", valuta);
      if (valuta !== "EUR") chiediCambi();
      avvisa();
    },
  };
}

const formati = new Map<Valuta, Intl.NumberFormat>();
function formato(valuta: Valuta) {
  let f = formati.get(valuta);
  if (!f) {
    f = new Intl.NumberFormat("it-IT", {
      style: "currency",
      currency: valuta,
      currencyDisplay: "narrowSymbol",
      maximumFractionDigits: valuta === "JPY" ? 0 : 2,
    });
    formati.set(valuta, f);
  }
  return f;
}

/**
 * Restituisce la funzione che scrive un prezzo (in euro) nella valuta scelta.
 * Chi la usa si ridisegna da solo quando l'utente cambia valuta.
 */
export function useSoldi(): (valoreInEuro: number) => string {
  const { valuta, cambi } = useSyncExternalStore(iscrivi, leggi, leggiServer);
  return (valore) => formato(valuta).format(valore * cambi[valuta]);
}
