"use client";

// Chi vede cosa: per ogni dato tre livelli (solo io, amici, tutti). Lo usano il primo avvio e
// il profilo. Il vero controllo sta nel backend (app/api/profili.py): qui si sceglie soltanto.

import { type Livello, type Privacy } from "@/lib/sessione";
import { classi } from "./ui";

export const LIVELLI: { valore: Livello; testo: string }[] = [
  { valore: "io", testo: "Solo io" },
  { valore: "amici", testo: "Amici" },
  { valore: "tutti", testo: "Tutti" },
];

export const VOCI_PRIVACY: { campo: keyof Privacy; titolo: string; spiegazione: string }[] = [
  {
    campo: "valore_totale",
    titolo: "Valore totale",
    spiegazione: "Quanto vale la tua collezione.",
  },
  {
    campo: "portafoglio",
    titolo: "Carte del portafoglio",
    spiegazione: "Quali carte hai (utile in fiera per gli scambi).",
  },
  {
    campo: "acquisti",
    titolo: "Quanto hai pagato",
    spiegazione: "I prezzi d'acquisto: si vedono solo insieme alle carte del portafoglio.",
  },
  {
    campo: "wishlist",
    titolo: "Wishlist",
    spiegazione: "Le carte che cerchi. Il prezzo target resta sempre tuo.",
  },
  {
    campo: "doppioni",
    titolo: "Doppioni",
    spiegazione: "Le copie in più che puoi scambiare.",
  },
  {
    campo: "attivita",
    titolo: "Attività",
    spiegazione: "Le ultime carte che hai aggiunto, senza prezzi.",
  },
];

export function SelettoreLivello({
  valore,
  onCambio,
  etichetta,
  disabled,
}: {
  valore: Livello;
  onCambio: (valore: Livello) => void;
  etichetta: string;
  disabled?: boolean;
}) {
  return (
    <div
      role="radiogroup"
      aria-label={etichetta}
      className="grid shrink-0 grid-cols-3 gap-0.5 rounded-full bg-superficie-2 p-0.5"
    >
      {LIVELLI.map((l) => (
        <button
          key={l.valore}
          type="button"
          role="radio"
          aria-checked={valore === l.valore}
          disabled={disabled}
          onClick={() => onCambio(l.valore)}
          className={classi(
            "rounded-full px-2.5 py-1.5 text-xs font-bold transition disabled:opacity-60",
            valore === l.valore ? "bg-brand text-su-brand" : "text-tenue hover:text-testo",
          )}
        >
          {l.testo}
        </button>
      ))}
    </div>
  );
}

export function ElencoPrivacy({
  privacy,
  onCambio,
  disabled,
}: {
  privacy: Privacy;
  onCambio: (campo: keyof Privacy, valore: Livello) => void;
  disabled?: boolean;
}) {
  return (
    <div className="divide-y divide-linea rounded-pannello border border-linea bg-superficie">
      {VOCI_PRIVACY.map((voce) => (
        <div
          key={voce.campo}
          className="flex flex-col gap-2.5 px-4 py-3.5 sm:flex-row sm:items-center sm:gap-4"
        >
          <div className="min-w-0 flex-1">
            <div className="text-sm font-semibold">{voce.titolo}</div>
            <div className="text-[11px] text-spento">{voce.spiegazione}</div>
          </div>
          <SelettoreLivello
            etichetta={voce.titolo}
            valore={privacy[voce.campo]}
            disabled={disabled}
            onCambio={(v) => onCambio(voce.campo, v)}
          />
        </div>
      ))}
    </div>
  );
}
