"use client";

// Pezzi comuni alle pagine del portafoglio: testata con la freccia indietro, invito all'accesso,
// illustrazione dello stato vuoto e riga di una posizione.

import Link from "next/link";
import type { CSSProperties, ReactNode } from "react";
import { etichettaLingua } from "@/lib/api";
import { type RigaPortafoglio, TIPI_SIGILLATO, eSigillato, numero } from "@/lib/portafoglio";
import { useSoldi } from "@/lib/preferenze";
import { useSessione } from "@/lib/sessione";
import { ImmagineArticolo } from "./articolo";
import { CaricamentoVault } from "./Logo";
import { IconaIndietro } from "./icone";
import { Avviso, Etichetta, Pannello, classi } from "./ui";

/** Ritardo dell'animazione d'ingresso (vedi .entra in globals.css). */
export const ordine = (n: number) => ({ "--ordine": n }) as CSSProperties;

/** "+790 €" o "−3,84 €": il segno sempre visibile, il meno tipografico. */
export function useSoldiConSegno(): (valore: number) => string {
  const soldi = useSoldi();
  return (valore) => `${valore >= 0 ? "+" : "−"}${soldi(Math.abs(valore))}`;
}

/** Freccia indietro e titolo piccolo, come nelle schermate del telefono. */
export function TestaPagina({
  indietro,
  titolo,
  azione,
}: {
  indietro: string;
  titolo: string;
  azione?: ReactNode;
}) {
  return (
    <div className="mb-5 flex items-center gap-3">
      <Link
        href={indietro}
        aria-label="Indietro"
        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-linea text-tenue transition hover:-rotate-6 hover:border-brand hover:text-testo"
      >
        <IconaIndietro className="h-4 w-4" />
      </Link>
      <span className="min-w-0 flex-1 truncate text-center text-sm text-tenue">{titolo}</span>
      <span className="flex w-10 shrink-0 justify-end">{azione}</span>
    </div>
  );
}

/**
 * Le pagine del portafoglio servono solo a chi ha fatto l'accesso: agli ospiti si mostra un
 * invito, mentre la sessione si verifica un segnaposto.
 */
export function SoloConAccesso({
  prossima,
  messaggio = "Il portafoglio è tuo e resta privato: accedi per vedere quanto valgono le tue carte.",
  children,
}: {
  prossima: string;
  messaggio?: string;
  children: ReactNode;
}) {
  const { fase } = useSessione();
  if (fase === "verifica") return <CaricamentoVault className="min-h-96" />;
  if (fase === "ospite") {
    return (
      <Pannello className="quadretti mx-auto max-w-xl text-center">
        <IllustrazioneCarte />
        <h2 className="font-pennarello mt-4 text-xl text-cielo">Serve un account</h2>
        <p className="mx-auto mt-2 max-w-sm text-sm text-tenue">{messaggio}</p>
        <div className="mt-6 flex justify-center gap-2">
          <Link
            href={`/accedi?prossima=${encodeURIComponent(prossima)}`}
            className="rounded-full border border-linea bg-superficie-2 px-5 py-2.5 text-sm font-bold transition hover:bg-superficie-3"
          >
            Accedi
          </Link>
          <Link
            href="/registrati"
            className="rounded-full border-2 border-ombra bg-brand px-5 py-2.5 text-sm font-bold text-su-brand shadow-[3px_3px_0_0_var(--ombra)]"
          >
            Crea l&apos;account
          </Link>
        </div>
      </Pannello>
    );
  }
  return <>{children}</>;
}

/** Due carte una sull'altra, storte: viola dietro, lime davanti. */
export function IllustrazioneCarte({ className }: { className?: string }) {
  return (
    <div className={classi("relative mx-auto h-36 w-32", className)} aria-hidden>
      {/* .grana mette position: relative: la posizione la dà il contenitore esterno. */}
      <div className="absolute left-0 top-3 -rotate-12">
        <div className="grana h-32 w-24 rounded-2xl border-2 border-ombra bg-viola shadow-[4px_4px_0_0_var(--ombra)]" />
      </div>
      <div className="absolute right-0 top-0 rotate-6 transition duration-500 hover:rotate-12">
        <div className="grana h-32 w-24 rounded-2xl border-2 border-ombra bg-brand shadow-[4px_4px_0_0_var(--ombra)]" />
      </div>
    </div>
  );
}

/**
 * "JP · NM · ×2". Per una carta gradata al posto della condizione c'è società e voto ("PSA 9"),
 * per un prodotto sigillato il suo tipo ("Box").
 */
export function Specifiche({
  lingua,
  condizione,
  copie,
  grading,
  tipo = "carta",
}: {
  lingua: string;
  condizione: string | null;
  copie?: number;
  grading?: string | null;
  tipo?: string;
}) {
  const cosa =
    grading ?? (eSigillato(tipo) ? (TIPI_SIGILLATO[tipo] ?? tipo) : (condizione ?? "NM?"));
  return (
    <span className="font-mono text-[11px] text-tenue">
      {etichettaLingua(lingua)} · {cosa}
      {copie !== undefined && ` · ×${copie}`}
    </span>
  );
}

/** Una posizione dell'elenco: immagine, nome, specifiche, valore e profitto/perdita. */
export function RigaPosizione({
  riga,
  nuova = false,
  posizione = 0,
}: {
  riga: RigaPortafoglio;
  nuova?: boolean;
  posizione?: number;
}) {
  const soldi = useSoldi();
  const segnato = useSoldiConSegno();
  const valore = numero(riga.valore);
  const profitto = numero(riga.profitto);
  return (
    <li className="entra" style={ordine(Math.min(posizione, 10) + 3)}>
      <Link
        href={`/portafoglio/${riga.posizione_id}`}
        className={classi(
          "group flex items-center gap-3 rounded-2xl border p-2.5 pr-4 transition hover:-translate-y-0.5",
          nuova
            ? "border-2 border-brand bg-brand-tenue"
            : "border-linea bg-superficie hover:border-tenue",
        )}
      >
        <ImmagineArticolo
          tipo={riga.tipo}
          grading={riga.grading}
          src={riga.immagine_url}
          alt={riga.nome}
          nome={riga.nome}
          codice={riga.codice}
          // Misure diverse: la carta è alta, il sigillato quadrato, la custodia stretta e lunga.
          classeCarta=""
          classeProdotto=""
          className={classi(
            "shrink-0 transition duration-300 group-hover:scale-105",
            riga.grading
              ? "w-[2.7rem]"
              : riga.tipo !== "carta"
                ? "h-16 w-16"
                : "h-16 w-[2.9rem] shadow-[0_6px_14px_-6px_rgb(0_0_0/0.7)] group-hover:-rotate-6",
          )}
        />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className="truncate font-bold">{riga.nome}</span>
            {nuova && (
              <Etichetta tono="brand" className="shrink-0 text-[10px] uppercase">
                Nuova
              </Etichetta>
            )}
          </div>
          <div className="mt-0.5 flex items-center gap-2">
            <Specifiche
              lingua={riga.lingua}
              condizione={riga.condizione}
              copie={riga.copie}
              grading={riga.grading}
              tipo={riga.tipo}
            />
            <span className="hidden truncate font-mono text-[11px] text-spento sm:inline">
              {riga.codice}
            </span>
          </div>
        </div>
        <div className="text-right">
          <div className="cifre titolo text-xl">{valore === null ? "—" : soldi(valore)}</div>
          {profitto === null ? (
            <div className="text-[11px] text-spento">senza prezzo</div>
          ) : (
            <div
              className={classi("cifre text-xs font-bold", profitto >= 0 ? "text-su" : "text-giu")}
            >
              {segnato(profitto)}
            </div>
          )}
        </div>
      </Link>
    </li>
  );
}

/**
 * Una posizione nelle viste a griglia (gradate e sigillati): l'articolo in grande, con la sua
 * custodia o l'immagine intera, sotto nome, specifiche, valore e guadagno.
 */
export function TesseraPosizione({
  riga,
  nuova = false,
  posizione = 0,
}: {
  riga: RigaPortafoglio;
  nuova?: boolean;
  posizione?: number;
}) {
  const soldi = useSoldi();
  const segnato = useSoldiConSegno();
  const valore = numero(riga.valore);
  const profitto = numero(riga.profitto);
  return (
    <li className="entra" style={ordine(Math.min(posizione, 10) + 3)}>
      <Link
        href={`/portafoglio/${riga.posizione_id}`}
        className={classi(
          "group flex h-full flex-col overflow-hidden rounded-pannello border transition hover:-translate-y-1",
          nuova
            ? "border-2 border-brand bg-brand-tenue"
            : "border-linea bg-superficie hover:border-tenue",
        )}
      >
        <div className="quadretti flex items-center justify-center bg-superficie-2 px-5 pb-4 pt-5">
          <ImmagineArticolo
            tipo={riga.tipo}
            grading={riga.grading}
            src={riga.immagine_url}
            alt={riga.nome}
            nome={riga.nome}
            codice={riga.codice}
            classeProdotto="aspect-square"
            className={riga.grading ? "w-28 sm:w-32" : "w-full max-w-40"}
          />
        </div>
        <div className="flex flex-1 flex-col p-3.5">
          <div className="line-clamp-2 text-sm font-bold leading-snug">{riga.nome}</div>
          <div className="mt-1">
            <Specifiche
              lingua={riga.lingua}
              condizione={riga.condizione}
              copie={riga.copie}
              grading={riga.grading}
              tipo={riga.tipo}
            />
          </div>
          <div className="mt-auto flex items-end justify-between gap-2 pt-3">
            <div className="cifre titolo text-xl">{valore === null ? "—" : soldi(valore)}</div>
            {profitto === null ? (
              <div className="text-[11px] text-spento">senza prezzo</div>
            ) : (
              <div
                className={classi(
                  "cifre text-xs font-bold",
                  profitto >= 0 ? "text-su" : "text-giu",
                )}
              >
                {segnato(profitto)}
              </div>
            )}
          </div>
        </div>
      </Link>
    </li>
  );
}

/** Guadagno o perdita in una pillola colorata: "+4,50 € · +35%". Il colore dice il verso. */
export function PillolaGuadagno({
  profitto,
  percento,
  className,
}: {
  profitto: number;
  percento: number | null;
  className?: string;
}) {
  const segnato = useSoldiConSegno();
  const su = profitto >= 0;
  return (
    <span
      className={classi(
        "cifre inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-extrabold",
        su ? "bg-su-tenue text-su" : "bg-giu-tenue text-giu",
        className,
      )}
    >
      {segnato(profitto)}
      {percento !== null && (
        <span className="opacity-75">
          · {percento >= 0 ? "+" : "−"}
          {Math.abs(percento).toLocaleString("it-IT", { maximumFractionDigits: 0 })}%
        </span>
      )}
    </span>
  );
}

/**
 * Una posizione del portafoglio a griglia, come la collezione sul profilo: la carta, poi quanto
 * vale oggi, quanto l'hai pagata e quanto ci guadagni (o perdi).
 */
export function CartaPortafoglio({
  riga,
  nuova = false,
  posizione = 0,
}: {
  riga: RigaPortafoglio;
  nuova?: boolean;
  posizione?: number;
}) {
  const soldi = useSoldi();
  const valore = numero(riga.valore);
  const costo = numero(riga.costo);
  const profitto = numero(riga.profitto);
  return (
    <li className="entra" style={ordine(Math.min(posizione, 8) + 3)}>
      <Link
        href={`/portafoglio/${riga.posizione_id}`}
        className={classi(
          "group flex h-full flex-col rounded-2xl border bg-superficie p-2 transition duration-300 hover:-translate-y-1",
          nuova
            ? "border-brand shadow-[3px_3px_0_0_var(--brand)]"
            : "border-linea hover:border-tenue",
        )}
      >
        <div className="relative">
          <ImmagineArticolo
            tipo={riga.tipo}
            grading={riga.grading}
            src={riga.immagine_url}
            alt={riga.nome}
            nome={riga.nome}
            codice={riga.codice}
            classeProdotto="aspect-square"
            className={classi(
              "w-full transition duration-300 group-hover:rotate-0 group-hover:scale-[1.02]",
              posizione % 3 === 0 ? "-rotate-1" : posizione % 3 === 1 ? "rotate-1" : "",
            )}
          />
          {riga.copie > 1 && (
            <span className="absolute right-1 top-1 rounded-lg border-2 border-ombra bg-pesca px-1.5 py-0.5 text-[11px] font-extrabold text-[#111]">
              ×{riga.copie}
            </span>
          )}
          {nuova && (
            <span className="absolute left-1 top-1">
              <Etichetta tono="brand" className="text-[10px] uppercase">
                Nuova
              </Etichetta>
            </span>
          )}
        </div>
        <div className="flex flex-1 flex-col px-0.5 pt-2">
          <div className="truncate text-[13px] font-bold leading-tight">{riga.nome}</div>
          <div className="mt-0.5 truncate font-mono text-[10px] text-spento">
            {riga.codice} · {etichettaLingua(riga.lingua)}
            {riga.grading
              ? ` · ${riga.grading}`
              : eSigillato(riga.tipo)
                ? ` · ${TIPI_SIGILLATO[riga.tipo] ?? riga.tipo}`
                : riga.condizione
                  ? ` · ${riga.condizione}`
                  : ""}
          </div>
          <div className="mt-auto pt-2">
            <div className="cifre titolo text-xl leading-none">
              {valore === null ? "—" : soldi(valore)}
            </div>
            <div className="cifre mt-1 text-[11px] text-tenue">
              {riga.sbustata ? "sbustata" : `pagata ${soldi(costo)}`}
            </div>
            <div className="mt-1.5">
              {profitto === null ? (
                <span className="text-[11px] text-spento">ancora senza prezzo</span>
              ) : (
                <PillolaGuadagno profitto={profitto} percento={numero(riga.profitto_percentuale)} />
              )}
            </div>
          </div>
        </div>
      </Link>
    </li>
  );
}

/** Il podio delle tre posizioni che valgono di più, con quanto ci guadagni. */
export function PiuPreziose({ righe }: { righe: RigaPortafoglio[] }) {
  const soldi = useSoldi();
  const prime = righe
    .filter((r) => r.valore !== null)
    .sort((a, b) => numero(b.valore)! - numero(a.valore)!)
    .slice(0, 3);
  if (prime.length < 3) return null;
  return (
    <div className="rounded-pannello border border-linea bg-superficie p-4">
      <div className="font-pennarello text-xl">Le più preziose</div>
      <ol className="mt-3 grid grid-cols-3 gap-3 sm:gap-5">
        {prime.map((r, i) => {
          const profitto = numero(r.profitto);
          return (
            <li key={r.posizione_id}>
              <Link href={`/portafoglio/${r.posizione_id}`} className="group block">
                <div className="relative">
                  <ImmagineArticolo
                    tipo={r.tipo}
                    grading={r.grading}
                    src={r.immagine_url}
                    alt={r.nome}
                    nome={r.nome}
                    codice={r.codice}
                    classeProdotto="aspect-square"
                    className={classi(
                      "w-full shadow-[3px_3px_0_0_var(--ombra)] transition duration-300 group-hover:-translate-y-1 group-hover:rotate-0",
                      ["-rotate-3", "rotate-2", "-rotate-1"][i],
                    )}
                  />
                  <span className="titolo absolute -left-2 -top-2 flex h-8 w-8 items-center justify-center rounded-full border-2 border-ombra bg-brand text-lg text-su-brand">
                    {i + 1}
                  </span>
                </div>
                <div className="mt-2 truncate text-xs font-bold">{r.nome}</div>
                <div className="cifre titolo text-lg leading-none text-brand">
                  {soldi(numero(r.valore)!)}
                </div>
                {profitto !== null && (
                  <PillolaGuadagno
                    profitto={profitto}
                    percento={numero(r.profitto_percentuale)}
                    className="mt-1 max-w-full truncate"
                  />
                )}
              </Link>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

/** Messaggio d'errore con il bottone per riprovare. */
export function ErroreConRiprova({ errore, onRiprova }: { errore: string; onRiprova: () => void }) {
  return (
    <Avviso tono="errore">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span>{errore}</span>
        <button
          type="button"
          onClick={onRiprova}
          className="rounded-full border border-linea px-3 py-1 text-xs font-bold transition hover:bg-superficie-2"
        >
          Riprova
        </button>
      </div>
    </Avviso>
  );
}

/**
 * "+ Aggiungi al portafoglio" della scheda carta. Su telefono resta fisso sopra la barra in
 * basso; a chi non ha fatto l'accesso chiede prima di accedere.
 */
export function AggiungiAlPortafoglio({
  cartaId,
  accanto,
}: {
  cartaId: number;
  /** Un pulsante da mettere a sinistra, nella stessa barra (la stella della wishlist). */
  accanto?: ReactNode;
}) {
  const { fase } = useSessione();
  const destinazione = `/portafoglio/nuovo?carta=${cartaId}`;
  const href =
    fase === "ospite" ? `/accedi?prossima=${encodeURIComponent(destinazione)}` : destinazione;
  return (
    <>
      <div className="h-16 lg:hidden" aria-hidden />
      <div className="fixed inset-x-3 bottom-24 z-20 flex gap-2 lg:static">
        {accanto}
        <Link
          href={href}
          className="flex flex-1 items-center justify-center gap-2 rounded-2xl border-2 border-ombra bg-brand py-3.5 text-base font-extrabold text-su-brand shadow-[4px_4px_0_0_var(--ombra)] transition hover:-translate-y-0.5 lg:inline-flex lg:flex-none lg:rounded-full lg:px-7"
        >
          + Aggiungi al portafoglio
        </Link>
      </div>
    </>
  );
}
