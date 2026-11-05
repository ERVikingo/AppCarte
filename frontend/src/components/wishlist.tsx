"use client";

// Pezzi della wishlist: il modulo per aggiungere o modificare una carta, la stella della scheda
// carta e il riquadro di una voce nella pagina Wishlist.

import Link from "next/link";
import { type FormEvent, useEffect, useState } from "react";
import { etichettaLingua, immagine } from "@/lib/api";
import { CONDIZIONI, lingueDelGioco, numero } from "@/lib/portafoglio";
import { useSoldi } from "@/lib/preferenze";
import { ErroreAccesso, useSessione } from "@/lib/sessione";
import { type Desiderio, salvaDesiderio, togliDesiderio, useWishlist } from "@/lib/wishlist";
import { IconaStella } from "./icone";
import { Avviso, Etichetta, ImmagineCarta, TagLingua, classi } from "./ui";

// Le condizioni che ha senso desiderare (sotto "Light Played" nessuno mette un target).
const CONDIZIONI_DESIDERABILI = CONDIZIONI.slice(0, 4);

function Pillola({
  scelta,
  onClick,
  children,
}: {
  scelta: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={scelta}
      onClick={onClick}
      className={classi(
        "rounded-full border-2 px-3 py-1 font-mono text-xs font-bold transition",
        scelta
          ? "-rotate-2 border-brand bg-brand text-su-brand"
          : "border-linea text-tenue hover:border-tenue hover:text-testo",
      )}
    >
      {children}
    </button>
  );
}

/**
 * Finestra per mettere una carta nella wishlist (o modificarla): lingua, condizione, prezzo
 * target. `prezzoNormale` e `prezzoFoil` servono a proporre un target (es. −10%); con
 * `foilAParte` si sceglie anche tra carta normale e foil.
 */
export function ModuloDesiderio({
  cartaId,
  nome,
  gioco,
  voce,
  foilAParte = false,
  prezzoNormale,
  prezzoFoil,
  onChiudi,
}: {
  cartaId: number;
  nome: string;
  gioco: string;
  voce?: Desiderio;
  foilAParte?: boolean;
  prezzoNormale?: number | null;
  prezzoFoil?: number | null;
  onChiudi: () => void;
}) {
  const soldi = useSoldi();
  const [foil, setFoil] = useState(voce?.foil ?? false);
  const prezzoOggi = foil ? prezzoFoil : prezzoNormale;
  const [lingua, setLingua] = useState<string | null>(voce ? voce.lingua : null);
  const [condizione, setCondizione] = useState<string>(voce?.condizione ?? "NM");
  const [target, setTarget] = useState(voce?.prezzo_target?.replace(".", ",") ?? "");
  const [note, setNote] = useState(voce?.note ?? "");
  const [inCorso, setInCorso] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);

  // Esc chiude, come ogni finestra.
  useEffect(() => {
    const tasto = (e: KeyboardEvent) => e.key === "Escape" && onChiudi();
    document.addEventListener("keydown", tasto);
    return () => document.removeEventListener("keydown", tasto);
  }, [onChiudi]);

  const targetNumero = target.trim() === "" ? null : Number(target.replace(",", "."));
  const targetValido =
    targetNumero === null || (Number.isFinite(targetNumero) && targetNumero >= 0);

  async function salva(evento: FormEvent) {
    evento.preventDefault();
    if (!targetValido) return;
    setInCorso(true);
    setErrore(null);
    try {
      await salvaDesiderio(
        {
          carta_id: cartaId,
          lingua,
          condizione,
          foil,
          prezzo_target: targetNumero === null ? null : targetNumero.toFixed(2),
          note: note.trim() || null,
        },
        voce?.id,
      );
      onChiudi();
    } catch (e) {
      setErrore(e instanceof ErroreAccesso ? e.message : "Non sono riuscito a salvare, riprova.");
      setInCorso(false);
    }
  }

  async function togli() {
    if (!voce) return;
    setInCorso(true);
    try {
      await togliDesiderio(voce.id);
      onChiudi();
    } catch (e) {
      setErrore(e instanceof ErroreAccesso ? e.message : "Non sono riuscito a togliere la carta.");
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
        aria-labelledby="titolo-desiderio"
        className="animate-apri w-full max-w-md rounded-pannello border border-linea bg-superficie p-6 shadow-2xl"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <span className="font-pennarello text-base text-cielo">
              {voce ? "modifica" : "la voglio!"}
            </span>
            <h2 id="titolo-desiderio" className="titolo mt-1 text-3xl uppercase">
              {nome}
            </h2>
          </div>
          <button
            type="button"
            onClick={onChiudi}
            aria-label="Chiudi"
            className="flex h-9 w-9 items-center justify-center rounded-full border border-linea text-tenue hover:text-testo"
          >
            ✕
          </button>
        </div>

        <div className="mt-5 text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
          Lingua
        </div>
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          <Pillola scelta={lingua === null} onClick={() => setLingua(null)}>
            Qualsiasi
          </Pillola>
          {lingueDelGioco(gioco).map((l) => (
            <Pillola key={l} scelta={lingua === l} onClick={() => setLingua(l)}>
              {etichettaLingua(l)}
            </Pillola>
          ))}
        </div>

        <div className="mt-4 text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
          Condizione
        </div>
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {CONDIZIONI_DESIDERABILI.map((c) => (
            <Pillola
              key={c.codice}
              scelta={condizione === c.codice}
              onClick={() => setCondizione(c.codice)}
            >
              {c.codice}
            </Pillola>
          ))}
        </div>

        {foilAParte && (
          <>
            <div className="mt-4 text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
              Versione
            </div>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              <Pillola scelta={!foil} onClick={() => setFoil(false)}>
                Normale
              </Pillola>
              <Pillola scelta={foil} onClick={() => setFoil(true)}>
                Foil
              </Pillola>
            </div>
          </>
        )}

        <label
          htmlFor="target"
          className="mt-4 block text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue"
        >
          La compro se scende sotto (in euro)
        </label>
        <div className="mt-1.5 flex gap-2">
          <input
            id="target"
            inputMode="decimal"
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            placeholder="facoltativo"
            className={classi(
              "min-w-0 flex-1 rounded-full border bg-superficie-2 px-4 py-2.5 text-sm text-testo outline-none focus:ring-4",
              targetValido
                ? "border-linea focus:border-brand focus:ring-brand-tenue"
                : "border-giu focus:ring-giu-tenue",
            )}
          />
          {prezzoOggi != null &&
            [10, 20].map((sconto) => (
              <button
                key={sconto}
                type="button"
                onClick={() =>
                  setTarget((prezzoOggi * (1 - sconto / 100)).toFixed(2).replace(".", ","))
                }
                className="rounded-full border border-linea px-3 text-xs font-bold text-tenue transition hover:border-tenue hover:text-testo"
                title={`${sconto}% sotto il prezzo di oggi`}
              >
                −{sconto}%
              </button>
            ))}
        </div>
        <p className="mt-1.5 px-4 text-[11px] text-spento">
          {prezzoOggi != null
            ? `Oggi costa ${soldi(prezzoOggi)}. Ti mostriamo quando scende sotto il tuo prezzo.`
            : "Ti mostriamo quando il prezzo scende sotto il tuo target."}
        </p>

        <label
          htmlFor="note-desiderio"
          className="mt-4 block text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue"
        >
          Note
        </label>
        <input
          id="note-desiderio"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={500}
          placeholder="es. solo se centrata bene"
          className="mt-1.5 w-full rounded-full border border-linea bg-superficie-2 px-4 py-2.5 text-sm text-testo outline-none focus:border-brand focus:ring-4 focus:ring-brand-tenue"
        />

        {errore && (
          <div role="alert" className="mt-4">
            <Avviso tono="errore">{errore}</Avviso>
          </div>
        )}

        <div className="mt-6 flex items-center gap-2">
          {voce && (
            <button
              type="button"
              onClick={togli}
              disabled={inCorso}
              className="rounded-full px-4 py-3 text-sm font-bold text-giu transition hover:bg-giu-tenue"
            >
              Togli
            </button>
          )}
          <button
            type="submit"
            disabled={inCorso || !targetValido}
            className="flex-1 rounded-full border-2 border-ombra bg-brand py-3 text-sm font-bold text-su-brand shadow-[3px_3px_0_0_var(--ombra)] transition hover:-translate-y-px disabled:pointer-events-none disabled:opacity-60"
          >
            {inCorso ? "Salvataggio…" : voce ? "Salva" : "Metti nella wishlist"}
          </button>
        </div>
      </form>
    </div>
  );
}

/**
 * Stella della scheda carta: vuota se la carta non è nella wishlist, piena se c'è (e allora
 * apre la modifica). Agli ospiti chiede di accedere.
 */
export function PulsanteWishlist({
  cartaId,
  nome,
  gioco,
  foilAParte,
  prezzoNormale,
  prezzoFoil,
}: {
  cartaId: number;
  nome: string;
  gioco: string;
  foilAParte?: boolean;
  prezzoNormale?: number | null;
  prezzoFoil?: number | null;
}) {
  const { fase } = useSessione();
  const { dati } = useWishlist();
  const [aperto, setAperto] = useState(false);
  const voce = dati?.voci.find((v) => v.carta_id === cartaId);
  const classe =
    "flex h-[3.4rem] w-[3.4rem] shrink-0 items-center justify-center rounded-2xl border-2 transition hover:-rotate-6 lg:h-12 lg:w-12 lg:rounded-full";

  if (fase === "ospite") {
    return (
      <Link
        href={`/accedi?prossima=${encodeURIComponent(`/carta/${cartaId}`)}`}
        aria-label="Accedi per usare la wishlist"
        className={classi(classe, "border-linea bg-superficie text-tenue")}
      >
        <IconaStella />
      </Link>
    );
  }
  return (
    <>
      <button
        type="button"
        onClick={() => setAperto(true)}
        disabled={fase !== "utente"}
        aria-label={voce ? "Nella wishlist: modifica" : "Aggiungi alla wishlist"}
        title={voce ? "Nella wishlist" : "Aggiungi alla wishlist"}
        className={classi(
          classe,
          voce
            ? "border-ombra bg-cielo text-[#111] shadow-[3px_3px_0_0_var(--ombra)]"
            : "border-linea bg-superficie text-tenue hover:border-cielo hover:text-cielo",
        )}
      >
        <IconaStella className={voce ? "fill-current" : undefined} />
      </button>
      {aperto && (
        <ModuloDesiderio
          cartaId={cartaId}
          nome={nome}
          gioco={gioco}
          voce={voce}
          foilAParte={foilAParte}
          prezzoNormale={prezzoNormale}
          prezzoFoil={prezzoFoil}
          onChiudi={() => setAperto(false)}
        />
      )}
    </>
  );
}

/** Stato di una voce rispetto al target, come etichetta. */
function StatoTarget({ voce }: { voce: Desiderio }) {
  const distanza = numero(voce.distanza_percentuale);
  if (voce.prezzo_attuale === null) return <Etichetta>senza prezzo</Etichetta>;
  if (voce.prezzo_target === null) return <Etichetta>nessun target</Etichetta>;
  if (voce.sotto_target) {
    return (
      <Etichetta tono="brand">
        sotto target{distanza !== null ? ` ${distanza.toLocaleString("it-IT")}%` : ""}
      </Etichetta>
    );
  }
  return <Etichetta tono="giu">+{(distanza ?? 0).toLocaleString("it-IT")}% dal target</Etichetta>;
}

/** Una carta della wishlist nella pagina dedicata. */
export function RiquadroDesiderio({ voce, ordine }: { voce: Desiderio; ordine: number }) {
  const soldi = useSoldi();
  const [modifica, setModifica] = useState(false);
  const attuale = numero(voce.prezzo_attuale);
  const target = numero(voce.prezzo_target);
  return (
    <article
      className={classi(
        "entra relative flex min-w-0 gap-4 rounded-pannello border bg-superficie p-4 transition hover:-translate-y-1",
        voce.sotto_target ? "border-brand shadow-[5px_5px_0_0_var(--brand)]" : "border-linea",
      )}
      style={{ "--ordine": ordine } as React.CSSProperties}
    >
      <Link href={`/carta/${voce.carta_id}`} className="shrink-0">
        <ImmagineCarta
          src={immagine(voce.immagine_url, "media")}
          alt={voce.nome}
          className="aspect-[5/7] w-24 -rotate-2 shadow-[0_12px_24px_-12px_rgb(0_0_0/0.8)] transition hover:rotate-0"
        />
      </Link>
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0 flex-1">
            <Link
              href={`/carta/${voce.carta_id}`}
              className="block truncate font-bold hover:underline"
            >
              {voce.nome}
            </Link>
            <div className="truncate font-mono text-[11px] text-spento">
              {voce.codice}
              {voce.versione && voce.versione !== voce.rarita ? ` · ${voce.versione}` : ""}
            </div>
          </div>
          <div className="shrink-0">
            <StatoTarget voce={voce} />
          </div>
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-1.5 text-tenue">
          <TagLingua lingua={voce.lingua ? etichettaLingua(voce.lingua) : "Tutte"} />
          <Etichetta>{voce.condizione ?? "NM"}</Etichetta>
          {voce.foil && <Etichetta tono="brand">Foil</Etichetta>}
        </div>
        <div className="mt-auto flex items-end justify-between gap-3 pt-3">
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-wider text-spento">
              Oggi
              {voce.lingua === null && voce.lingua_prezzo
                ? ` · ${etichettaLingua(voce.lingua_prezzo)}`
                : ""}
            </div>
            <div className="cifre titolo text-3xl">{attuale !== null ? soldi(attuale) : "—"}</div>
          </div>
          <div className="text-right">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-spento">
              Target
            </div>
            <div className="cifre text-lg font-bold text-tenue">
              {target !== null ? soldi(target) : "—"}
            </div>
          </div>
        </div>
        {voce.note && <p className="mt-2 truncate text-[11px] text-spento">“{voce.note}”</p>}
        <button
          type="button"
          onClick={() => setModifica(true)}
          className="mt-3 self-start text-xs font-semibold text-tenue underline-offset-4 hover:text-testo hover:underline"
        >
          Modifica o togli
        </button>
      </div>
      {modifica && (
        <ModuloDesiderio
          cartaId={voce.carta_id}
          nome={voce.nome}
          gioco={voce.gioco}
          voce={voce}
          foilAParte={voce.foil_a_parte}
          prezzoNormale={voce.foil ? null : attuale}
          prezzoFoil={voce.foil ? attuale : null}
          onChiudi={() => setModifica(false)}
        />
      )}
    </article>
  );
}
