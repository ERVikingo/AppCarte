"use client";

// Campo del nome utente (@redeipirati) con il controllo "è libero?" mentre si scrive.
// Il valore e l'esito li tiene chi lo usa: `onEsito` dice se il nome scritto si può salvare.

import { useEffect, useState } from "react";
import {
  ErroreAccesso,
  MAX_NOME_UTENTE,
  MIN_NOME_UTENTE,
  controllaNomeUtente,
} from "@/lib/sessione";
import { classi } from "./ui";

export type Esito = "vuoto" | "controllo" | "libero" | "non-valido" | "errore";

/** Quello che l'utente scrive, ripulito come fa il backend (niente @ davanti, minuscolo). */
export const pulisciNomeUtente = (testo: string) => testo.trim().replace(/^@/, "").toLowerCase();

const ATTESA_MS = 350;

export function CampoNomeUtente({
  id,
  valore,
  attuale,
  onCambio,
  onEsito,
}: {
  id: string;
  valore: string;
  /** Il nome che l'utente ha già: è sempre "libero" per lui, senza bisogno di chiederlo. */
  attuale: string | null;
  onCambio: (valore: string) => void;
  onEsito: (esito: Esito) => void;
}) {
  const nome = pulisciNomeUtente(valore);
  const [risposta, setRisposta] = useState<{
    nome: string;
    esito: Esito;
    motivo: string | null;
  } | null>(null);

  const corto = nome.length < MIN_NOME_UTENTE;
  const proprio = nome === attuale;

  useEffect(() => {
    if (corto || proprio) return;
    const controllo = new AbortController();
    // Si aspetta che l'utente smetta di scrivere, per non fare una richiesta a ogni lettera.
    const timer = setTimeout(() => {
      controllaNomeUtente(nome, controllo.signal)
        .then((r) =>
          setRisposta({
            nome,
            esito: r.disponibile ? "libero" : "non-valido",
            motivo: r.motivo,
          }),
        )
        .catch((e: unknown) => {
          if (controllo.signal.aborted) return;
          setRisposta({
            nome,
            esito: "errore",
            motivo: e instanceof ErroreAccesso ? e.message : "Non riesco a controllare il nome.",
          });
        });
    }, ATTESA_MS);
    return () => {
      clearTimeout(timer);
      controllo.abort();
    };
  }, [nome, corto, proprio]);

  const risposto = risposta?.nome === nome ? risposta : null;
  const esito: Esito =
    nome === ""
      ? "vuoto"
      : proprio
        ? "libero"
        : corto
          ? "non-valido"
          : (risposto?.esito ?? "controllo");
  const motivo =
    corto && nome !== ""
      ? `Da ${MIN_NOME_UTENTE} a ${MAX_NOME_UTENTE} caratteri.`
      : risposto?.motivo;

  useEffect(() => onEsito(esito), [esito, onEsito]);

  return (
    <div>
      <div
        className={classi(
          "flex items-center rounded-full border bg-superficie-2 pl-4 focus-within:ring-4",
          esito === "non-valido" || esito === "errore"
            ? "border-giu focus-within:ring-giu-tenue"
            : "border-linea focus-within:border-brand focus-within:ring-brand-tenue",
        )}
      >
        <span aria-hidden className="text-sm font-semibold text-spento">
          @
        </span>
        <input
          id={id}
          value={valore.replace(/^@/, "")}
          onChange={(e) => onCambio(e.target.value)}
          maxLength={MAX_NOME_UTENTE + 10}
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          aria-describedby={`${id}-esito`}
          aria-invalid={esito === "non-valido" || esito === "errore"}
          className="min-w-0 flex-1 bg-transparent py-2.5 pl-1 pr-4 text-sm font-semibold text-testo outline-none"
        />
      </div>
      <p
        id={`${id}-esito`}
        role="status"
        className={classi(
          "mt-1.5 px-4 text-[11px]",
          esito === "libero" && "font-semibold text-su",
          (esito === "non-valido" || esito === "errore") && "text-giu",
          (esito === "vuoto" || esito === "controllo") && "text-spento",
        )}
      >
        {esito === "vuoto" &&
          "Lettere, numeri e _. Serve per trovarti e per il link al tuo profilo."}
        {esito === "controllo" && "Controllo…"}
        {esito === "libero" && (proprio ? "È il tuo nome utente." : "È libero!")}
        {(esito === "non-valido" || esito === "errore") && (motivo ?? "Non va bene.")}
      </p>
    </div>
  );
}
