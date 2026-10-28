"use client";

// Vendite: il modulo per registrarne una dal dettaglio di un acquisto e la riga che le mostra.
// Il profitto realizzato lo calcola il backend; qui, mentre scrivi, se ne vede un'anteprima con
// la stessa regola: ricavo - spese - costo delle copie vendute (con la loro quota di spese d'acquisto).

import Link from "next/link";
import { type FormEvent, useEffect, useState } from "react";
import { ErroreAccesso } from "@/lib/sessione";
import {
  type DatiVendita,
  type DettaglioAcquisto,
  type VenditaRegistrata,
  PIATTAFORME_VENDITA,
  dataBreve,
  nomePiattaforma,
  numero,
  oggiIso,
  registraVendita,
} from "@/lib/portafoglio";
import { useSoldi } from "@/lib/preferenze";
import { ImmagineArticolo } from "./articolo";
import { Specifiche, useSoldiConSegno } from "./portafoglio";
import { Avviso, Bottone, Campo, classi } from "./ui";

/** "4,50" o "4.5" -> "4.50"; null se non è un importo valido (al massimo due decimali). */
function leggiImporto(testo: string): string | null {
  const pulito = testo.trim().replace(/\s|€/g, "").replace(",", ".");
  if (pulito === "") return "0.00";
  if (!/^\d+(\.\d{1,2})?$/.test(pulito)) return null;
  return Number(pulito).toFixed(2);
}

function Titoletto({ children }: { children: React.ReactNode }) {
  return (
    <span className="mb-2 block text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
      {children}
    </span>
  );
}

/**
 * Finestra per registrare una vendita di un acquisto: quante copie, a che prezzo, le spese
 * (commissioni e spedizione a tuo carico, in totale), la data e dove l'hai venduta.
 */
export function ModuloVendita({
  acquisto,
  prezzoSuggerito,
  onChiudi,
  onFatto,
}: {
  acquisto: DettaglioAcquisto;
  /** Il valore di oggi di una copia, per proporre un prezzo. */
  prezzoSuggerito: number | null;
  onChiudi: () => void;
  onFatto: (vendita: VenditaRegistrata) => void;
}) {
  const soldi = useSoldi();
  const segnato = useSoldiConSegno();
  const rimaste = acquisto.copie;
  const [quantita, setQuantita] = useState(1);
  const [prezzo, setPrezzo] = useState(
    prezzoSuggerito !== null ? prezzoSuggerito.toFixed(2).replace(".", ",") : "",
  );
  const [spese, setSpese] = useState("");
  const [data, setData] = useState(oggiIso());
  const [piattaforma, setPiattaforma] = useState<string | null>("vinted_it");
  const [errore, setErrore] = useState<string | null>(null);
  const [inCorso, setInCorso] = useState(false);

  useEffect(() => {
    const tasto = (e: KeyboardEvent) => e.key === "Escape" && onChiudi();
    document.addEventListener("keydown", tasto);
    return () => document.removeEventListener("keydown", tasto);
  }, [onChiudi]);

  const prezzoValido = leggiImporto(prezzo);
  const speseValide = leggiImporto(spese);
  // Costo di una copia: quello pagato più la sua quota delle spese d'acquisto.
  const costoCopia = numero(acquisto.costo_unitario) + numero(acquisto.spese) / acquisto.quantita;
  const anteprima =
    prezzoValido !== null && speseValide !== null && prezzo.trim() !== ""
      ? {
          ricavo: Number(prezzoValido) * quantita,
          incassi: Number(prezzoValido) * quantita - Number(speseValide),
          profitto: Number(prezzoValido) * quantita - Number(speseValide) - costoCopia * quantita,
        }
      : null;

  async function salva(evento: FormEvent) {
    evento.preventDefault();
    if (prezzoValido === null || prezzo.trim() === "") {
      setErrore("Scrivi a che prezzo l'hai venduta, ad esempio 4,50.");
      return;
    }
    if (speseValide === null) {
      setErrore("Le spese vanno scritte come un importo, ad esempio 1,20 (o lasciate vuote).");
      return;
    }
    const dati: DatiVendita = {
      quantita,
      prezzo_unitario: prezzoValido,
      spese: speseValide,
      data_vendita: data,
      piattaforma,
      note: null,
    };
    setInCorso(true);
    setErrore(null);
    try {
      onFatto(await registraVendita(acquisto.id, dati));
    } catch (e) {
      setErrore(e instanceof ErroreAccesso ? e.message : "Non sono riuscito a salvare, riprova.");
      setInCorso(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-3 backdrop-blur-sm sm:items-center"
      onPointerDown={(e) => e.target === e.currentTarget && onChiudi()}
    >
      <form
        onSubmit={salva}
        role="dialog"
        aria-modal="true"
        aria-label={`Registra una vendita di ${acquisto.nome}`}
        className="animate-pop max-h-[92vh] w-full max-w-md space-y-4 overflow-y-auto rounded-[1.75rem] border border-linea bg-superficie p-5 shadow-2xl"
      >
        <div>
          <h2 className="titolo text-3xl uppercase">Hai venduto?</h2>
          <p className="mt-1 truncate text-sm text-tenue">{acquisto.nome}</p>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <Titoletto>Quante copie</Titoletto>
            <div className="flex items-center justify-between rounded-full border border-linea bg-superficie-2 p-1">
              <button
                type="button"
                aria-label="Una copia in meno"
                disabled={quantita <= 1}
                onClick={() => setQuantita((q) => Math.max(1, q - 1))}
                className="flex h-9 w-9 items-center justify-center rounded-full bg-superficie-3 text-lg font-bold transition hover:bg-linea disabled:opacity-40"
              >
                −
              </button>
              <span className="cifre text-base font-bold" aria-live="polite">
                {quantita}
              </span>
              <button
                type="button"
                aria-label="Una copia in più"
                disabled={quantita >= rimaste}
                onClick={() => setQuantita((q) => Math.min(rimaste, q + 1))}
                className="flex h-9 w-9 items-center justify-center rounded-full border-2 border-ombra bg-brand text-lg font-bold text-su-brand transition hover:-translate-y-px disabled:opacity-40"
              >
                +
              </button>
            </div>
            <span className="mt-1 block text-[11px] text-spento">
              ne hai {rimaste}
              {quantita === rimaste ? " · le vendi tutte" : ""}
            </span>
          </div>
          <label>
            <Titoletto>Data</Titoletto>
            <Campo
              type="date"
              value={data}
              max={oggiIso()}
              onChange={(e) => setData(e.target.value)}
              className="cifre font-bold [color-scheme:dark] [[data-theme=light]_&]:[color-scheme:light]"
            />
          </label>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <label>
            <Titoletto>Prezzo a copia</Titoletto>
            <div className="relative">
              <Campo
                inputMode="decimal"
                value={prezzo}
                onChange={(e) => setPrezzo(e.target.value)}
                placeholder="4,50"
                aria-invalid={prezzoValido === null}
                autoFocus
                className="cifre pr-8 font-bold"
              />
              <span className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2 text-sm text-spento">
                €
              </span>
            </div>
            {prezzoSuggerito !== null && (
              <span className="mt-1 block text-[11px] text-spento">
                oggi vale {soldi(prezzoSuggerito)}
              </span>
            )}
          </label>
          <label>
            <Titoletto>Spese in tutto</Titoletto>
            <div className="relative">
              <Campo
                inputMode="decimal"
                value={spese}
                onChange={(e) => setSpese(e.target.value)}
                placeholder="0,00"
                aria-invalid={speseValide === null}
                className="cifre pr-8 font-bold"
              />
              <span className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2 text-sm text-spento">
                €
              </span>
            </div>
            <span className="mt-1 block text-[11px] text-spento">commissioni e spedizione</span>
          </label>
        </div>

        <div>
          <Titoletto>Dove</Titoletto>
          <div className="flex flex-wrap gap-2">
            {PIATTAFORME_VENDITA.map((p) => (
              <button
                key={p.codice}
                type="button"
                aria-pressed={piattaforma === p.codice}
                onClick={() => setPiattaforma(p.codice)}
                className={classi(
                  "rounded-full border-2 px-3.5 py-1.5 text-xs font-bold transition",
                  piattaforma === p.codice
                    ? "-rotate-2 border-brand bg-brand text-su-brand"
                    : "border-linea text-tenue hover:border-tenue hover:text-testo",
                )}
              >
                {p.nome}
              </button>
            ))}
          </div>
        </div>

        <div className="grana flex items-end justify-between gap-4 rounded-2xl border border-brand/30 bg-brand-tenue p-4">
          <div>
            <div className="text-xs text-tenue">Incassi</div>
            <div className="cifre titolo mt-1 text-2xl">
              {anteprima ? soldi(anteprima.incassi) : "—"}
            </div>
          </div>
          <div className="text-right">
            <div className="text-xs text-tenue">Guadagno</div>
            <div
              className={classi(
                "cifre titolo mt-1 text-2xl",
                anteprima && (anteprima.profitto >= 0 ? "text-brand-testo" : "text-giu"),
              )}
            >
              {anteprima ? segnato(anteprima.profitto) : "—"}
            </div>
            <div className="text-[11px] text-spento">tolti costo e spese</div>
          </div>
        </div>

        {errore && <Avviso tono="errore">{errore}</Avviso>}

        <div className="flex gap-2">
          <Bottone variante="fantasma" type="button" onClick={onChiudi} className="px-5">
            Annulla
          </Bottone>
          <Bottone type="submit" disabled={inCorso} className="flex-1 py-3 text-base">
            {inCorso ? "Salvo…" : "Registra la vendita"}
          </Bottone>
        </div>
      </form>
    </div>
  );
}

/** Una vendita registrata: cosa, quando, dove e quanto ci hai guadagnato. */
export function RigaVendita({
  vendita,
  onAnnulla,
  occupata = false,
  href,
}: {
  vendita: VenditaRegistrata;
  /** Se c'è, tutta la riga è un link (all'acquisto di cui fa parte). */
  href?: string;
  /** Se c'è, compare "Annulla" per cancellare la vendita fatta per errore. */
  onAnnulla?: () => void;
  occupata?: boolean;
}) {
  const soldi = useSoldi();
  const segnato = useSoldiConSegno();
  const profitto = numero(vendita.profitto);
  const classeRiga =
    "flex items-center gap-3 rounded-2xl border border-linea bg-superficie p-2.5 pr-3.5";
  const contenuto = (
    <>
      <ImmagineArticolo
        tipo={vendita.tipo}
        grading={vendita.grading}
        src={vendita.immagine_url}
        alt=""
        nome={vendita.nome}
        codice={vendita.codice}
        classeCarta=""
        classeProdotto=""
        className={
          vendita.grading
            ? "w-[2.4rem] shrink-0"
            : vendita.tipo !== "carta"
              ? "h-14 w-14 shrink-0"
              : "h-14 w-10 shrink-0"
        }
      />
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-bold">{vendita.nome}</div>
        <Specifiche
          lingua={vendita.lingua}
          condizione={vendita.condizione}
          copie={vendita.quantita}
          grading={vendita.grading}
          tipo={vendita.tipo}
        />
        <div className="mt-0.5 truncate text-[11px] text-spento">
          {dataBreve(vendita.data_vendita)} · {nomePiattaforma(vendita.piattaforma)} ·{" "}
          {soldi(numero(vendita.prezzo_unitario))} a copia
          {numero(vendita.spese) > 0 ? ` · spese ${soldi(numero(vendita.spese))}` : ""}
        </div>
      </div>
      <div className="shrink-0 text-right">
        <div
          className={classi("cifre titolo text-xl", profitto >= 0 ? "text-su" : "text-giu")}
          title="Guadagno: ricavo meno spese e costo delle copie vendute"
        >
          {segnato(profitto)}
        </div>
        {onAnnulla && (
          <button
            type="button"
            onClick={onAnnulla}
            disabled={occupata}
            className="mt-1 text-[11px] font-semibold text-tenue underline-offset-4 hover:text-giu hover:underline disabled:opacity-40"
          >
            annulla
          </button>
        )}
      </div>
    </>
  );
  return (
    <li>
      {href ? (
        <Link href={href} className={classi(classeRiga, "transition hover:border-tenue")}>
          {contenuto}
        </Link>
      ) : (
        <div className={classeRiga}>{contenuto}</div>
      )}
    </li>
  );
}
