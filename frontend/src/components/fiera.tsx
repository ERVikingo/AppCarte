"use client";

// Pezzi della modalità fiera: la lista con ricerca e schede Doppioni/Cercati, la riga di una
// carta, la carta a tutto schermo da mostrare a chi hai davanti e il pannello per condividere.

import { useEffect, useMemo, useState } from "react";
import QRCode from "qrcode";
import { etichettaLingua } from "@/lib/api";
import {
  type CartaFiera,
  type Cercato,
  type Condivisione,
  type Doppione,
  creaCondivisione,
  linkCondivisione,
  togliCondivisione,
} from "@/lib/fiera";
import { numero } from "@/lib/portafoglio";
import { useSoldi } from "@/lib/preferenze";
import { ErroreAccesso } from "@/lib/sessione";
import { ImmagineArticolo } from "./articolo";
import { IconaCerca } from "./icone";
import { Avviso, Etichetta, TagCondizione, TagLingua, classi } from "./ui";

function normalizza(testo: string): string {
  return testo
    .toLowerCase()
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9]/g, "");
}

function corrisponde(carta: CartaFiera, cerca: string): boolean {
  if (!cerca) return true;
  return normalizza(`${carta.nome} ${carta.codice} ${carta.set_nome}`).includes(cerca);
}

/** La carta a tutto schermo: in fiera si gira il telefono verso l'altro collezionista. */
function ZoomCarta({ carta, onChiudi }: { carta: CartaFiera; onChiudi: () => void }) {
  const soldi = useSoldi();
  useEffect(() => {
    const tasto = (e: KeyboardEvent) => e.key === "Escape" && onChiudi();
    document.addEventListener("keydown", tasto);
    return () => document.removeEventListener("keydown", tasto);
  }, [onChiudi]);
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={carta.nome}
      onClick={onChiudi}
      className="fixed inset-0 z-50 flex flex-col items-center justify-center gap-5 bg-black/85 p-6 backdrop-blur-sm"
    >
      <ImmagineArticolo
        // La stessa misura della lista: è già nella copia offline (la "grande" senza rete no).
        tipo={carta.tipo ?? "carta"}
        grading={(carta as Doppione).grading ?? null}
        src={carta.immagine_url}
        alt={carta.nome}
        nome={carta.nome}
        codice={carta.codice}
        className={classi(
          "animate-pop w-full shadow-2xl",
          (carta as Doppione).grading ? "max-w-[min(15rem,34vh)]" : "max-w-[min(22rem,60vh)]",
        )}
      />
      <div className="text-center text-white">
        <div className="titolo text-3xl uppercase">{carta.nome}</div>
        <div className="mt-1 font-mono text-xs opacity-70">
          {carta.codice} · {etichettaLingua(carta.lingua_prezzo ?? carta.lingua)} ·{" "}
          {carta.condizione}
          {carta.foil && " · Foil"}
        </div>
        {carta.prezzo !== null && (
          <div className="titolo mt-2 text-4xl text-brand">{soldi(numero(carta.prezzo))}</div>
        )}
        <div className="mt-3 text-[11px] opacity-60">Tocca per chiudere</div>
      </div>
    </div>
  );
}

function RigaCarta({
  carta,
  dettaglio,
  evidenzia,
  onZoom,
}: {
  carta: CartaFiera;
  dettaglio?: React.ReactNode;
  evidenzia?: string;
  onZoom: () => void;
}) {
  const soldi = useSoldi();
  return (
    <li
      className={classi(
        "flex items-center gap-3 rounded-2xl border bg-superficie p-2.5 pr-3.5",
        evidenzia ? "border-brand shadow-[3px_3px_0_0_var(--brand)]" : "border-linea",
      )}
    >
      <button
        type="button"
        onClick={onZoom}
        aria-label={`Mostra ${carta.nome} a tutto schermo`}
        className="shrink-0 -rotate-2 transition hover:rotate-0 active:scale-95"
      >
        <ImmagineArticolo
          tipo={carta.tipo ?? "carta"}
          grading={(carta as Doppione).grading ?? null}
          src={carta.immagine_url}
          alt=""
          nome={carta.nome}
          codice={carta.codice}
          className="w-12 shadow-[2px_2px_0_0_var(--ombra)]"
        />
      </button>
      <div className="min-w-0 flex-1">
        <div className="truncate text-[15px] font-bold leading-tight">{carta.nome}</div>
        <div className="mt-0.5 truncate font-mono text-[11px] text-spento">
          {carta.codice}
          {carta.versione ? ` · ${carta.versione}` : ""}
        </div>
        <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
          <TagLingua lingua={carta.lingua ? etichettaLingua(carta.lingua) : "Tutte"} />
          <TagCondizione condizione={carta.condizione} />
          {carta.foil && <Etichetta tono="brand">Foil</Etichetta>}
          {evidenzia && <Etichetta tono="brand">{evidenzia}</Etichetta>}
        </div>
      </div>
      <div className="shrink-0 text-right">
        <div className="titolo text-2xl leading-none">
          {carta.prezzo !== null ? soldi(numero(carta.prezzo)) : "—"}
        </div>
        {dettaglio}
      </div>
    </li>
  );
}

type Scheda = "doppioni" | "cercati";

/**
 * Doppioni e cercati con la ricerca: pensata per il telefono, in piedi a un tavolo.
 * `evidenzia` segna le carte di uno scambio possibile (id della carta → testo).
 */
export function ListaFieraVista({
  doppioni,
  cercati,
  mostraTarget,
  evidenziaDoppioni,
  evidenziaCercati,
  schedaIniziale = "doppioni",
  nomi = { doppioni: "Doppioni", cercati: "Cercati" },
}: {
  doppioni: Doppione[];
  cercati: Cercato[];
  mostraTarget?: boolean;
  evidenziaDoppioni?: Map<number, string>;
  evidenziaCercati?: Map<number, string>;
  schedaIniziale?: Scheda;
  nomi?: Record<Scheda, string>;
}) {
  const soldi = useSoldi();
  const [scheda, setScheda] = useState<Scheda>(schedaIniziale);
  const [testo, setTesto] = useState("");
  const [zoom, setZoom] = useState<CartaFiera | null>(null);
  const cerca = normalizza(testo);

  const voci = useMemo(
    () => (scheda === "doppioni" ? doppioni : cercati).filter((c) => corrisponde(c, cerca)),
    [scheda, doppioni, cercati, cerca],
  );
  // Cercando, conviene sapere se la carta sta nell'altra scheda.
  const nellAltra = cerca
    ? (scheda === "doppioni" ? cercati : doppioni).filter((c) => corrisponde(c, cerca)).length
    : 0;

  return (
    <div>
      <label className="relative block">
        <span className="sr-only">Cerca per nome o codice</span>
        <IconaCerca className="pointer-events-none absolute left-4 top-1/2 h-5 w-5 -translate-y-1/2 text-spento" />
        <input
          type="search"
          value={testo}
          onChange={(e) => setTesto(e.target.value)}
          placeholder="Nome o codice, es. Shanks o OP01-120"
          autoComplete="off"
          enterKeyHint="search"
          className="w-full rounded-full border-2 border-linea bg-superficie-2 py-3.5 pl-12 pr-4 text-base font-semibold outline-none placeholder:font-normal placeholder:text-spento focus:border-brand focus:ring-4 focus:ring-brand-tenue"
        />
      </label>

      <div className="mt-3 grid grid-cols-2 gap-1 rounded-full bg-superficie-2 p-1">
        {(["doppioni", "cercati"] as const).map((s) => (
          <button
            key={s}
            type="button"
            aria-pressed={scheda === s}
            onClick={() => setScheda(s)}
            className={classi(
              "rounded-full py-2.5 text-sm font-extrabold transition",
              scheda === s
                ? s === "doppioni"
                  ? "-rotate-1 bg-brand text-su-brand"
                  : "rotate-1 bg-cielo text-ombra"
                : "text-tenue hover:text-testo",
            )}
          >
            {nomi[s]} · {s === "doppioni" ? doppioni.length : cercati.length}
          </button>
        ))}
      </div>

      {voci.length === 0 ? (
        <p className="mt-4 rounded-2xl border border-dashed border-linea p-6 text-center text-sm text-tenue">
          {cerca
            ? nellAltra
              ? `Niente qui, ma ${nellAltra === 1 ? "c'è" : "ce ne sono"} ${nellAltra} in ${
                  scheda === "doppioni" ? nomi.cercati : nomi.doppioni
                }.`
              : "Nessuna carta con questo nome o codice."
            : scheda === "doppioni"
              ? "Nessun doppione: qui finiscono le copie in più di una carta nella stessa lingua."
              : "Nessuna carta cercata: aggiungile alla wishlist con la stella."}
        </p>
      ) : (
        <ul className="mt-4 space-y-2">
          {voci.map((c) => {
            const d = c as Doppione & Cercato;
            return (
              <RigaCarta
                key={`${c.carta_id}-${c.lingua}-${c.condizione}-${c.foil}`}
                carta={c}
                onZoom={() => setZoom(c)}
                evidenzia={(scheda === "doppioni" ? evidenziaDoppioni : evidenziaCercati)?.get(
                  c.carta_id,
                )}
                dettaglio={
                  scheda === "doppioni" ? (
                    <div className="mt-1 text-[11px] font-bold text-tenue">
                      ×{d.copie} da scambiare
                    </div>
                  ) : mostraTarget && d.prezzo_target ? (
                    <div
                      className={classi(
                        "mt-1 text-[11px] font-bold",
                        d.sotto_target ? "text-su" : "text-tenue",
                      )}
                    >
                      target {soldi(numero(d.prezzo_target))}
                    </div>
                  ) : null
                }
              />
            );
          })}
        </ul>
      )}
      {zoom && <ZoomCarta carta={zoom} onChiudi={() => setZoom(null)} />}
    </div>
  );
}

export function CodiceQr({
  testo,
  descrizione = "Codice QR del link alla tua lista",
}: {
  testo: string;
  descrizione?: string;
}) {
  const [svg, setSvg] = useState<string | null>(null);
  useEffect(() => {
    let annullato = false;
    QRCode.toString(testo, { type: "svg", margin: 1, errorCorrectionLevel: "M" })
      .then((s) => !annullato && setSvg(s))
      .catch(() => null);
    return () => {
      annullato = true;
    };
  }, [testo]);
  return (
    <div
      className="aspect-square w-44 shrink-0 rotate-2 rounded-2xl border-2 border-ombra bg-white p-2 shadow-[4px_4px_0_0_var(--ombra)] [&_svg]:h-full [&_svg]:w-full"
      // SVG generato qui da qrcode a partire dal nostro link: niente contenuto esterno.
      dangerouslySetInnerHTML={svg ? { __html: svg } : undefined}
      aria-label={descrizione}
      role="img"
    />
  );
}

/** Link pubblico alla lista: QR da far inquadrare, copia, condividi, rigenera o spegni. */
export function CondividiFiera({
  condivisione,
  offline,
}: {
  condivisione: Condivisione | null;
  offline: boolean;
}) {
  const [inCorso, setInCorso] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);
  const [copiato, setCopiato] = useState(false);
  const link = condivisione ? linkCondivisione(condivisione.token) : null;

  async function esegui(azione: () => Promise<unknown>) {
    setInCorso(true);
    setErrore(null);
    try {
      await azione();
    } catch (e) {
      setErrore(e instanceof ErroreAccesso ? e.message : "Non ci sono riuscito, riprova.");
    } finally {
      setInCorso(false);
    }
  }

  async function condividi() {
    if (!link) return;
    if (navigator.share) {
      await navigator
        .share({ title: "La mia lista fiera", text: "Doppioni e carte che cerco:", url: link })
        .catch(() => null);
      return;
    }
    await navigator.clipboard.writeText(link);
    setCopiato(true);
    setTimeout(() => setCopiato(false), 2000);
  }

  const bottone =
    "rounded-full border-2 border-ombra px-4 py-2 text-sm font-extrabold shadow-[2px_2px_0_0_var(--ombra)] transition hover:-translate-y-px disabled:opacity-60";

  return (
    <div className="rounded-pannello border border-linea bg-superficie p-4">
      <div className="font-pennarello text-xl">Scambiamo?</div>
      {!condivisione ? (
        <>
          <p className="mt-1 text-sm text-tenue">
            Crea un link alla tua lista: chi lo apre vede doppioni e cercati con il prezzo di oggi,
            e se ha l&apos;app anche gli scambi possibili. Mai quanto hai pagato né i tuoi target.
          </p>
          <button
            type="button"
            disabled={inCorso || offline}
            onClick={() => esegui(creaCondivisione)}
            className={classi(bottone, "mt-3 bg-brand text-su-brand")}
          >
            {inCorso ? "Creo…" : "Crea il link"}
          </button>
        </>
      ) : (
        <div className="mt-2 flex flex-col gap-4 sm:flex-row sm:items-center">
          {link && <CodiceQr testo={link} />}
          <div className="min-w-0 flex-1">
            <p className="text-sm text-tenue">
              Fallo inquadrare o mandalo: si apre la tua lista, anche senza account.
            </p>
            <div className="mt-2 truncate rounded-xl bg-superficie-2 px-3 py-2 font-mono text-xs">
              {link}
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => condividi().catch(() => setErrore("Non riesco a copiare il link."))}
                className={classi(bottone, "bg-brand text-su-brand")}
              >
                {copiato ? "Copiato ✓" : "Condividi"}
              </button>
              <button
                type="button"
                disabled={inCorso || offline}
                onClick={() => esegui(creaCondivisione)}
                className={classi(bottone, "bg-superficie text-testo")}
                title="Il link vecchio smette di funzionare"
              >
                Nuovo link
              </button>
              <button
                type="button"
                disabled={inCorso || offline}
                onClick={() => esegui(togliCondivisione)}
                className="px-2 text-sm font-semibold underline-offset-4 hover:underline disabled:text-spento"
              >
                Spegni
              </button>
            </div>
          </div>
        </div>
      )}
      {errore && (
        <div className="mt-3">
          <Avviso tono="errore">{errore}</Avviso>
        </div>
      )}
    </div>
  );
}
