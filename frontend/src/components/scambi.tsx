"use client";

// Scambi tra amici: l'editor della proposta (carte che dai, carte che chiedi, conguaglio) e la
// tessera di uno scambio con le risposte possibili. Le regole stanno nel backend
// (backend/app/api/scambi.py): qui si sceglie, si confronta con i prezzi di oggi e si manda.

import Link from "next/link";
import { type ReactNode, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { FotoPersona } from "@/components/amici";
import { etichettaLingua, immagine } from "@/lib/api";
import type { Doppione } from "@/lib/fiera";
import { type Riepilogo, useDatiUtente } from "@/lib/portafoglio";
import { useSoldi } from "@/lib/preferenze";
import {
  type CartaInScambio,
  type DatiProposta,
  type Scambio,
  type VoceProposta,
  STATI,
  accettaScambio,
  annullaScambio,
  controproponi,
  proponiScambio,
  rifiutaScambio,
  useScambiPossibili,
} from "@/lib/scambi";
import { ErroreAccesso, chiama } from "@/lib/sessione";
import { Adesivo, Avviso, Etichetta, ImmagineCarta, Segnaposto, classi } from "./ui";

const messaggio = (e: unknown) =>
  e instanceof ErroreAccesso ? e.message : "Non ci sono riuscito, riprova.";

/** Una carta che si può mettere nello scambio, da una parte o dall'altra. */
type Disponibile = {
  chiave: string;
  carta_id: number;
  codice: string;
  nome: string;
  immagine_url: string | null;
  lingua: string;
  condizione: string | null;
  foil: boolean;
  /** Copie che si possono mettere (le sue, se le mostra; altrimenti quante sono già nello scambio). */
  max: number;
  valore: number | null;
  /** "la cerca lui", "la cerchi tu", "doppione"... */
  segno?: string;
};

const chiaveDi = (carta_id: number, lingua: string, condizione: string | null, foil = false) =>
  `${carta_id}|${lingua}|${condizione ?? ""}|${foil}`;

type RigaProfilo = {
  carta_id: number;
  codice: string;
  nome: string;
  immagine_url: string | null;
  tipo: string;
  grading: string | null;
  foil: boolean;
  lingua: string;
  condizione: string | null;
  copie: number;
  valore_unitario: string | null;
};

/** Un elenco del profilo di un amico: null se non lo mostra (403). */
function useElencoAmico<T>(username: string, cosa: string) {
  const [stato, setStato] = useState<{ chiave: string; dati: T | null } | null>(null);
  const chiave = `${username}:${cosa}`;
  useEffect(() => {
    let annullato = false;
    chiama<T>(`/api/profili/${encodeURIComponent(username)}/${cosa}`)
      .then((dati) => !annullato && setStato({ chiave, dati }))
      .catch(() => !annullato && setStato({ chiave, dati: null }));
    return () => {
      annullato = true;
    };
  }, [username, cosa, chiave]);
  return { dati: stato?.chiave === chiave ? stato.dati : null, pronto: stato?.chiave === chiave };
}

function Passo({
  valore,
  max,
  onCambio,
  etichetta,
}: {
  valore: number;
  max: number;
  onCambio: (n: number) => void;
  etichetta: string;
}) {
  const bottone =
    "flex h-8 w-8 items-center justify-center rounded-full border-2 border-ombra text-base font-black transition disabled:opacity-30";
  return (
    <div className="flex shrink-0 items-center gap-1.5" role="group" aria-label={etichetta}>
      <button
        type="button"
        aria-label="Una in meno"
        disabled={valore === 0}
        onClick={() => onCambio(valore - 1)}
        className={classi(bottone, "bg-superficie")}
      >
        −
      </button>
      <span className="cifre w-6 text-center text-sm font-extrabold">{valore}</span>
      <button
        type="button"
        aria-label="Una in più"
        disabled={valore >= max}
        onClick={() => onCambio(valore + 1)}
        className={classi(bottone, "bg-brand text-su-brand")}
      >
        +
      </button>
    </div>
  );
}

function ElencoScelta({
  voci,
  scelte,
  onCambio,
  vuoto,
}: {
  voci: Disponibile[];
  scelte: Record<string, number>;
  onCambio: (chiave: string, n: number) => void;
  vuoto: ReactNode;
}) {
  const soldi = useSoldi();
  const [testo, setTesto] = useState("");
  const cerca = testo.trim().toLowerCase();
  const filtrate = voci.filter(
    (v) => !cerca || `${v.nome} ${v.codice}`.toLowerCase().includes(cerca) || scelte[v.chiave],
  );
  if (voci.length === 0) return <div className="py-4 text-sm text-tenue">{vuoto}</div>;
  return (
    <div>
      {voci.length > 6 && (
        <input
          type="search"
          value={testo}
          onChange={(e) => setTesto(e.target.value)}
          placeholder="Cerca per nome o codice"
          className="mb-2 w-full rounded-full border border-linea bg-superficie-2 px-4 py-2 text-sm outline-none focus:border-brand"
        />
      )}
      <ul className="max-h-72 space-y-1.5 overflow-y-auto pr-1">
        {filtrate.map((v) => {
          const n = scelte[v.chiave] ?? 0;
          return (
            <li
              key={v.chiave}
              className={classi(
                "flex items-center gap-2.5 rounded-2xl border p-2",
                n > 0 ? "border-brand bg-brand-tenue" : "border-linea bg-superficie",
              )}
            >
              <ImmagineCarta
                src={immagine(v.immagine_url, "media")}
                alt=""
                className="aspect-[5/7] w-9 shrink-0"
              />
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm font-bold">{v.nome}</div>
                <div className="truncate font-mono text-[10px] text-spento">
                  {v.codice} · {etichettaLingua(v.lingua)}
                  {v.condizione ? ` · ${v.condizione}` : ""}
                  {v.foil ? " · Foil" : ""} · {v.max}{" "}
                  {v.max === 1 ? "copia" : "copie"}
                </div>
                <div className="mt-0.5 flex flex-wrap items-center gap-1.5">
                  {v.valore !== null && (
                    <span className="cifre text-[11px] font-bold">{soldi(v.valore)}</span>
                  )}
                  {v.segno && <Etichetta tono="brand">{v.segno}</Etichetta>}
                </div>
              </div>
              <Passo
                valore={n}
                max={v.max}
                etichetta={`Copie di ${v.nome}`}
                onCambio={(x) => onCambio(v.chiave, x)}
              />
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/**
 * La proposta: le tue carte a sinistra (dal tuo portafoglio), le sue a destra (dai suoi doppioni
 * e dalla collezione, se li mostra), il conguaglio e il confronto con i prezzi di oggi.
 * Con `scambio` è una controproposta e parte da quello che c'è già.
 */
export function EditorScambio({
  username,
  nome,
  scambio,
  onChiudi,
  onFatto,
}: {
  username: string;
  nome: string;
  scambio?: Scambio;
  onChiudi: () => void;
  onFatto?: (s: Scambio) => void;
}) {
  const soldi = useSoldi();
  const mio = useDatiUtente<Riepilogo>("/api/portafoglio/riepilogo");
  const suoPortafoglio = useElencoAmico<{ righe: RigaProfilo[] }>(username, "portafoglio");
  const suoiDoppioni = useElencoAmico<Doppione[]>(username, "doppioni");
  const possibili = useScambiPossibili(username);

  const [scelteDo, setScelteDo] = useState<Record<string, number>>(() =>
    Object.fromEntries(
      (scambio?.do ?? []).map((c) => [
        chiaveDi(c.carta_id, c.lingua, c.condizione, c.foil),
        c.quantita,
      ]),
    ),
  );
  const [scelteRicevo, setScelteRicevo] = useState<Record<string, number>>(() =>
    Object.fromEntries(
      (scambio?.ricevo ?? []).map((c) => [
        chiaveDi(c.carta_id, c.lingua, c.condizione, c.foil),
        c.quantita,
      ]),
    ),
  );
  const conguaglioIniziale = Number(scambio?.conguaglio ?? 0);
  const [pagoIo, setPagoIo] = useState(conguaglioIniziale >= 0);
  const [importo, setImporto] = useState(
    conguaglioIniziale ? Math.abs(conguaglioIniziale).toFixed(2).replace(".", ",") : "",
  );
  const [nota, setNota] = useState(scambio?.nota ?? "");
  const [inCorso, setInCorso] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);
  const [lato, setLato] = useState<"do" | "ricevo">("ricevo");

  useEffect(() => {
    const tasto = (e: KeyboardEvent) => e.key === "Escape" && onChiudi();
    document.addEventListener("keydown", tasto);
    return () => document.removeEventListener("keydown", tasto);
  }, [onChiudi]);

  // Le carte di chi, con le copie disponibili e il prezzo di oggi.
  const disponibiliMie = useMemo(() => {
    const cercaLui = new Set(
      (possibili.dati?.da_te ?? []).map((d) => `${d.carta_id}|${d.lingua}|${d.foil ?? false}`),
    );
    const perChiave = new Map<string, Disponibile>();
    for (const r of mio.dati?.righe ?? []) {
      if (r.tipo !== "carta" || r.grading || r.copie <= 0) continue;
      // Per la foil condizione_usata è "NM foil": allo scambio serve la condizione da sola.
      const condizione = r.condizione_usata.replace(/ foil$/, "");
      const chiave = chiaveDi(r.carta_id, r.lingua, condizione, r.foil);
      const prima = perChiave.get(chiave);
      perChiave.set(chiave, {
        chiave,
        carta_id: r.carta_id,
        codice: r.codice,
        nome: r.nome,
        immagine_url: r.immagine_url,
        lingua: r.lingua,
        condizione,
        foil: r.foil,
        max: (prima?.max ?? 0) + r.copie,
        valore: r.prezzo_unitario === null ? null : Number(r.prezzo_unitario),
        segno: cercaLui.has(`${r.carta_id}|${r.lingua}|${r.foil}`) ? "la cerca!" : undefined,
      });
    }
    for (const c of scambio?.do ?? []) aggiungiDaScambio(perChiave, c);
    return [...perChiave.values()].sort(
      (a, b) => Number(Boolean(b.segno)) - Number(Boolean(a.segno)) || a.nome.localeCompare(b.nome),
    );
  }, [mio.dati, possibili.dati, scambio]);

  const disponibiliSue = useMemo(() => {
    const cerchiTu = new Set(
      (possibili.dati?.da_lui ?? []).map((d) => `${d.carta_id}|${d.lingua}|${d.foil ?? false}`),
    );
    const perChiave = new Map<string, Disponibile>();
    for (const d of suoiDoppioni.dati ?? []) {
      const foil = d.foil ?? false;
      const chiave = chiaveDi(d.carta_id, d.lingua ?? "", d.condizione, foil);
      perChiave.set(chiave, {
        chiave,
        carta_id: d.carta_id,
        codice: d.codice,
        nome: d.nome,
        immagine_url: d.immagine_url,
        lingua: d.lingua ?? "",
        condizione: d.condizione,
        foil,
        max: d.copie,
        valore: d.prezzo === null ? null : Number(d.prezzo),
        segno: cerchiTu.has(`${d.carta_id}|${d.lingua}|${foil}`) ? "la cerchi!" : "doppione",
      });
    }
    const doppie = new Set(
      [...perChiave.values()].map((d) => `${d.carta_id}|${d.lingua}|${d.foil}`),
    );
    for (const r of suoPortafoglio.dati?.righe ?? []) {
      if (r.tipo !== "carta" || r.grading || doppie.has(`${r.carta_id}|${r.lingua}|${r.foil}`))
        continue;
      const chiave = chiaveDi(r.carta_id, r.lingua, r.condizione, r.foil);
      const prima = perChiave.get(chiave);
      perChiave.set(chiave, {
        chiave,
        carta_id: r.carta_id,
        codice: r.codice,
        nome: r.nome,
        immagine_url: r.immagine_url,
        lingua: r.lingua,
        condizione: r.condizione,
        foil: r.foil,
        max: (prima?.max ?? 0) + r.copie,
        valore: r.valore_unitario === null ? null : Number(r.valore_unitario),
      });
    }
    for (const c of scambio?.ricevo ?? []) aggiungiDaScambio(perChiave, c);
    const ordine = (d: Disponibile) => (d.segno === "la cerchi!" ? 0 : d.segno ? 1 : 2);
    return [...perChiave.values()].sort(
      (a, b) => ordine(a) - ordine(b) || a.nome.localeCompare(b.nome),
    );
  }, [suoiDoppioni.dati, suoPortafoglio.dati, possibili.dati, scambio]);

  const somma = (voci: Disponibile[], scelte: Record<string, number>) =>
    voci.reduce((t, v) => t + (scelte[v.chiave] ?? 0) * (v.valore ?? 0), 0);
  const valoreDo = somma(disponibiliMie, scelteDo);
  const valoreRicevo = somma(disponibiliSue, scelteRicevo);
  const conguaglio = Number((importo || "0").replace(",", ".")) || 0;
  // Per te: quanto dai in tutto meno quanto ricevi (con il conguaglio).
  const saldo = valoreDo + (pagoIo ? conguaglio : -conguaglio) - valoreRicevo;
  const prezziIgnoti = [...disponibiliMie, ...disponibiliSue].some(
    (v) =>
      v.valore === null && ((scelteDo[v.chiave] ?? 0) > 0 || (scelteRicevo[v.chiave] ?? 0) > 0),
  );

  function pareggia() {
    const differenza = valoreRicevo - valoreDo;
    setPagoIo(differenza >= 0);
    setImporto(Math.abs(differenza).toFixed(2).replace(".", ","));
  }

  function voci(disponibili: Disponibile[], scelte: Record<string, number>): VoceProposta[] {
    return disponibili
      .filter((v) => (scelte[v.chiave] ?? 0) > 0)
      .map((v) => ({
        carta_id: v.carta_id,
        lingua: v.lingua,
        condizione: v.condizione,
        foil: v.foil,
        quantita: scelte[v.chiave],
      }));
  }

  async function manda() {
    setInCorso(true);
    setErrore(null);
    const dati: DatiProposta = {
      do: voci(disponibiliMie, scelteDo),
      ricevo: voci(disponibiliSue, scelteRicevo),
      conguaglio: (pagoIo ? conguaglio : -conguaglio).toFixed(2),
      nota: nota.trim() || null,
    };
    try {
      const fatto = scambio
        ? await controproponi(scambio.id, dati)
        : await proponiScambio(username, dati);
      onFatto?.(fatto);
      onChiudi();
    } catch (e) {
      setErrore(messaggio(e));
    } finally {
      setInCorso(false);
    }
  }

  const caricando = mio.caricamento || !suoiDoppioni.pronto || !suoPortafoglio.pronto;
  const nDo = Object.values(scelteDo).reduce((a, b) => a + b, 0);
  const nRicevo = Object.values(scelteRicevo).reduce((a, b) => a + b, 0);
  const vuota = nDo + nRicevo === 0;

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-3 backdrop-blur-sm sm:items-center"
      onPointerDown={(e) => e.target === e.currentTarget && onChiudi()}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="titolo-scambio"
        className="animate-apri flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden rounded-pannello border border-linea bg-superficie shadow-2xl"
      >
        <div className="flex items-start justify-between gap-3 border-b border-linea p-5">
          <div>
            <span className="font-pennarello text-base text-pesca">
              {scambio ? "controproposta" : "scambiamo?"}
            </span>
            <h2 id="titolo-scambio" className="titolo mt-1 text-3xl uppercase leading-none">
              Con {nome}
            </h2>
          </div>
          <button
            type="button"
            onClick={onChiudi}
            aria-label="Chiudi"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-linea text-tenue hover:text-testo"
          >
            ✕
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          <div className="grid grid-cols-2 gap-1 rounded-full bg-superficie-2 p-1">
            {(
              [
                ["ricevo", `Chiedi · ${nRicevo}`],
                ["do", `Dai · ${nDo}`],
              ] as const
            ).map(([chiave, testo]) => (
              <button
                key={chiave}
                type="button"
                aria-pressed={lato === chiave}
                onClick={() => setLato(chiave)}
                className={classi(
                  "rounded-full py-2 text-sm font-extrabold transition",
                  lato === chiave
                    ? chiave === "ricevo"
                      ? "-rotate-1 bg-viola text-white"
                      : "rotate-1 bg-brand text-su-brand"
                    : "text-tenue hover:text-testo",
                )}
              >
                {testo}
              </button>
            ))}
          </div>

          {caricando ? (
            <Segnaposto className="h-48" />
          ) : lato === "ricevo" ? (
            <ElencoScelta
              voci={disponibiliSue}
              scelte={scelteRicevo}
              onCambio={(k, n) => setScelteRicevo((s) => ({ ...s, [k]: n }))}
              vuoto={
                <>
                  {nome} non mostra agli amici né i doppioni né la collezione: puoi offrire carte in
                  cambio di un conguaglio, o chiedergli di mostrarti i doppioni.
                </>
              }
            />
          ) : (
            <ElencoScelta
              voci={disponibiliMie}
              scelte={scelteDo}
              onCambio={(k, n) => setScelteDo((s) => ({ ...s, [k]: n }))}
              vuoto={
                <>
                  Nel tuo portafoglio non ci sono carte da scambiare.{" "}
                  <Link href="/portafoglio/nuovo" className="underline underline-offset-2">
                    Aggiungine una
                  </Link>
                  .
                </>
              }
            />
          )}

          <div className="rounded-2xl border border-linea bg-superficie-2 p-3">
            <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
              Conguaglio in euro
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <div className="grid grid-cols-2 gap-0.5 rounded-full bg-superficie p-0.5">
                {[true, false].map((io) => (
                  <button
                    key={String(io)}
                    type="button"
                    aria-pressed={pagoIo === io}
                    onClick={() => setPagoIo(io)}
                    className={classi(
                      "rounded-full px-3 py-1.5 text-xs font-bold transition",
                      pagoIo === io ? "bg-brand text-su-brand" : "text-tenue hover:text-testo",
                    )}
                  >
                    {io ? "Pago io" : `Paga ${nome}`}
                  </button>
                ))}
              </div>
              <input
                inputMode="decimal"
                value={importo}
                onChange={(e) => setImporto(e.target.value.replace(/[^0-9.,]/g, ""))}
                placeholder="0,00"
                aria-label="Importo del conguaglio"
                className="cifre w-28 rounded-full border border-linea bg-superficie px-4 py-2 text-sm font-bold outline-none focus:border-brand"
              />
              <button
                type="button"
                onClick={pareggia}
                className="text-xs font-bold underline underline-offset-4 hover:text-testo"
              >
                Pareggia con i prezzi di oggi
              </button>
            </div>
          </div>

          <label className="block">
            <span className="text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
              Messaggio (facoltativo)
            </span>
            <textarea
              value={nota}
              onChange={(e) => setNota(e.target.value)}
              maxLength={500}
              rows={2}
              placeholder="Es. ci vediamo in fiera sabato?"
              className="mt-1.5 w-full resize-none rounded-2xl border border-linea bg-superficie-2 px-4 py-2.5 text-sm outline-none focus:border-brand"
            />
          </label>
        </div>

        <div className="border-t border-linea p-4">
          <div className="mb-3 grid grid-cols-3 items-center gap-2 text-center">
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-[0.1em] text-spento">
                Dai
              </div>
              <div className="cifre titolo text-xl">{soldi(valoreDo)}</div>
            </div>
            <div
              className={classi(
                "rounded-xl px-2 py-1 text-xs font-bold",
                Math.abs(saldo) < 0.5
                  ? "bg-brand-tenue text-brand-testo"
                  : saldo > 0
                    ? "bg-avviso-tenue text-avviso"
                    : "bg-su-tenue text-su",
              )}
            >
              {Math.abs(saldo) < 0.5
                ? "Pari ai prezzi di oggi"
                : saldo > 0
                  ? `Dai ${soldi(saldo)} in più`
                  : `Ricevi ${soldi(-saldo)} in più`}
            </div>
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-[0.1em] text-spento">
                Ricevi
              </div>
              <div className="cifre titolo text-xl">{soldi(valoreRicevo)}</div>
            </div>
          </div>
          {prezziIgnoti && (
            <p className="mb-2 text-center text-[11px] text-spento">
              Alcune carte non hanno un prezzo di oggi: il confronto è parziale.
            </p>
          )}
          {errore && (
            <div className="mb-2" role="alert">
              <Avviso tono="errore">{errore}</Avviso>
            </div>
          )}
          <button
            type="button"
            disabled={inCorso || vuota}
            onClick={manda}
            className="w-full rounded-full border-2 border-ombra bg-brand py-3.5 text-base font-extrabold text-su-brand shadow-[4px_4px_0_0_var(--ombra)] transition hover:-translate-y-0.5 disabled:opacity-50"
          >
            {inCorso ? "Mando…" : scambio ? "Manda la controproposta" : `Proponi a ${nome}`}
          </button>
        </div>
      </div>
    </div>,
    // Nel body: dentro un riquadro inclinato o animato il "fixed" non coprirebbe la pagina
    // (e la barra in basso del telefono finirebbe sopra il pulsante).
    document.body,
  );
}

/** Le carte già nello scambio devono esserci tra le scelte, anche se non sono più visibili. */
function aggiungiDaScambio(perChiave: Map<string, Disponibile>, c: CartaInScambio) {
  const chiave = chiaveDi(c.carta_id, c.lingua, c.condizione, c.foil);
  const prima = perChiave.get(chiave);
  perChiave.set(chiave, {
    chiave,
    carta_id: c.carta_id,
    codice: c.codice,
    nome: c.nome,
    immagine_url: c.immagine_url,
    lingua: c.lingua,
    condizione: c.condizione,
    foil: c.foil,
    max: Math.max(prima?.max ?? 0, c.quantita),
    valore: prima?.valore ?? (c.valore_unitario === null ? null : Number(c.valore_unitario)),
    segno: prima?.segno,
  });
}

function CarteDiUnaParte({
  titolo,
  carte,
  totale,
}: {
  titolo: string;
  carte: CartaInScambio[];
  totale: string;
}) {
  const soldi = useSoldi();
  return (
    <div className="min-w-0">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
          {titolo}
        </span>
        <span className="cifre text-xs font-bold">{soldi(Number(totale))}</span>
      </div>
      {carte.length === 0 ? (
        <p className="mt-2 text-xs text-spento">Nessuna carta</p>
      ) : (
        <ul className="mt-2 space-y-1.5">
          {carte.map((c) => (
            <li
              key={`${c.carta_id}-${c.lingua}-${c.condizione}-${c.foil}`}
              className="flex items-center gap-2"
            >
              <ImmagineCarta
                src={immagine(c.immagine_url, "media")}
                alt=""
                className="aspect-[5/7] w-8 shrink-0 -rotate-2"
              />
              <div className="min-w-0 flex-1">
                <Link
                  href={`/carta/${c.carta_id}`}
                  className="block truncate text-xs font-bold hover:underline"
                >
                  {c.quantita > 1 ? `${c.quantita}× ` : ""}
                  {c.nome}
                </Link>
                <div className="truncate font-mono text-[10px] text-spento">
                  {c.codice} · {etichettaLingua(c.lingua)}
                  {c.condizione ? ` · ${c.condizione}` : ""}
                  {c.foil && " · Foil"}
                  {c.valore_unitario !== null && ` · ${soldi(Number(c.valore_unitario))}`}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// L'ultima mossa, detta da te ("Hai proposto") o dall'altro ("Robin ha proposto").
const AZIONI: Record<string, [string, string]> = {
  inviata: ["Hai proposto", "ha proposto"],
  controproposta: ["Hai fatto una controproposta", "ha fatto una controproposta"],
  accettata: ["Hai accettato", "ha accettato"],
  rifiutata: ["Hai rifiutato", "ha rifiutato"],
  annullata: ["Hai ritirato la proposta", "ha ritirato la proposta"],
};

/** Uno scambio, con le risposte possibili a seconda di chi tocca. */
export function TesseraScambio({ scambio, indice = 0 }: { scambio: Scambio; indice?: number }) {
  const soldi = useSoldi();
  const [inCorso, setInCorso] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);
  const [contro, setContro] = useState(false);
  const nome = scambio.altro.nome ?? scambio.altro.username ?? "Amico";
  const conguaglio = Number(scambio.conguaglio);
  const stato = STATI[scambio.stato];
  const aperto = scambio.stato === "inviata" || scambio.stato === "controproposta";

  async function esegui(fai: () => Promise<unknown>, conferma?: string) {
    if (conferma && !window.confirm(conferma)) return;
    setInCorso(true);
    setErrore(null);
    try {
      await fai();
    } catch (e) {
      setErrore(messaggio(e));
    } finally {
      setInCorso(false);
    }
  }

  return (
    <li
      id={`scambio-${scambio.id}`}
      className={classi(
        "entra relative scroll-mt-24 rounded-pannello border-2 bg-superficie p-4",
        scambio.tocca_a_me ? "border-ombra shadow-[4px_4px_0_0_var(--brand)]" : "border-linea",
        indice % 2 ? "rotate-[0.3deg]" : "-rotate-[0.3deg]",
      )}
    >
      <div className="absolute -top-3 right-4">
        <Adesivo tono={stato.tono} inclinazione={indice % 2 ? 4 : -3}>
          {scambio.tocca_a_me ? "tocca a te!" : stato.testo}
        </Adesivo>
      </div>
      <div className="flex items-center gap-3">
        <FotoPersona persona={scambio.altro} className="h-11 w-11 -rotate-3 rounded-2xl" />
        <div className="min-w-0 flex-1">
          {scambio.altro.username ? (
            <Link
              href={`/u/${scambio.altro.username}`}
              className="block truncate font-extrabold hover:underline"
            >
              {nome}
            </Link>
          ) : (
            <div className="truncate font-extrabold">{nome}</div>
          )}
          <div className="text-[11px] text-tenue">
            {(() => {
              const ultimo = scambio.eventi.at(-1);
              if (!ultimo) return null;
              const giorno = new Date(ultimo.creato_il).toLocaleDateString("it-IT", {
                day: "numeric",
                month: "short",
              });
              const [mia, sua] = AZIONI[ultimo.azione] ?? [ultimo.azione, ultimo.azione];
              return `${ultimo.mio ? mia : `${nome} ${sua}`} · ${giorno}`;
            })()}
          </div>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4">
        <CarteDiUnaParte titolo="Dai" carte={scambio.do} totale={scambio.valore_do} />
        <CarteDiUnaParte titolo="Ricevi" carte={scambio.ricevo} totale={scambio.valore_ricevo} />
      </div>

      {conguaglio !== 0 && (
        <div className="mt-3 rounded-xl bg-superficie-2 px-3 py-2 text-sm">
          Conguaglio:{" "}
          <b className="cifre">
            {conguaglio > 0
              ? `paghi tu ${soldi(conguaglio)}`
              : `paga ${nome} ${soldi(-conguaglio)}`}
          </b>
        </div>
      )}
      {scambio.nota && (
        <p className="mt-3 rounded-xl border-l-4 border-pesca bg-superficie-2 px-3 py-2 text-sm italic text-tenue">
          “{scambio.nota}”
        </p>
      )}
      <p className="mt-2 text-[11px] text-spento">
        {aperto
          ? "Prezzi CardTrader di oggi. Se accettate, i portafogli si aggiornano da soli; pagamento e spedizione li decidete voi."
          : scambio.stato === "accettata"
            ? "Fatto! Le carte sono già spostate nei portafogli, ai prezzi del giorno dell'accordo."
            : "Nessuna carta si è mossa."}
      </p>

      {scambio.problemi.length > 0 && (
        <div className="mt-3">
          <Avviso tono="errore">
            Nel tuo portafoglio ora mancano: {scambio.problemi.join("; ")}.
          </Avviso>
        </div>
      )}
      {errore && (
        <div className="mt-3" role="alert">
          <Avviso tono="errore">{errore}</Avviso>
        </div>
      )}

      {scambio.tocca_a_me && (
        <div className="mt-4 flex flex-wrap gap-2">
          <button
            type="button"
            disabled={inCorso || scambio.problemi.length > 0}
            onClick={() =>
              esegui(
                () => accettaScambio(scambio.id),
                `Accettare lo scambio con ${nome}? Il tuo portafoglio si aggiorna subito.`,
              )
            }
            className="rounded-full border-2 border-ombra bg-brand px-5 py-2 text-sm font-extrabold text-su-brand shadow-[2px_2px_0_0_var(--ombra)] transition hover:-translate-y-px disabled:opacity-50"
          >
            Accetta
          </button>
          <button
            type="button"
            disabled={inCorso}
            onClick={() => setContro(true)}
            className="rounded-full border-2 border-ombra bg-pesca px-4 py-2 text-sm font-extrabold text-[#111] shadow-[2px_2px_0_0_var(--ombra)] transition hover:-translate-y-px disabled:opacity-50"
          >
            Controproposta
          </button>
          <button
            type="button"
            disabled={inCorso}
            onClick={() => esegui(() => rifiutaScambio(scambio.id), "Rifiutare la proposta?")}
            className="rounded-full border border-linea px-4 py-2 text-sm font-bold text-tenue transition hover:text-giu"
          >
            Rifiuta
          </button>
        </div>
      )}
      {scambio.posso_annullare && (
        <div className="mt-4 flex items-center gap-3">
          <span className="text-xs text-tenue">Aspetti la risposta di {nome}.</span>
          <button
            type="button"
            disabled={inCorso}
            onClick={() => esegui(() => annullaScambio(scambio.id), "Ritirare la proposta?")}
            className="text-xs font-bold underline underline-offset-4 hover:text-giu"
          >
            Ritira
          </button>
        </div>
      )}

      {contro && scambio.altro.username && (
        <EditorScambio
          username={scambio.altro.username}
          nome={nome}
          scambio={scambio}
          onChiudi={() => setContro(false)}
        />
      )}
    </li>
  );
}

/** Sul profilo di un amico: cosa potete scambiarvi e il pulsante per proporre. */
export function SezioneScambio({ username, nome }: { username: string; nome: string }) {
  const possibili = useScambiPossibili(username);
  const [aperto, setAperto] = useState(false);
  const [fatto, setFatto] = useState(false);
  const dati = possibili.dati;
  const nomi = (l: Doppione[]) => l.map((d) => d.nome).join(", ");

  return (
    <div className="rounded-pannello border border-linea bg-superficie p-4">
      <div className="font-pennarello text-xl">Scambiamo?</div>
      {possibili.caricamento && !dati ? (
        <Segnaposto className="mt-2 h-10 " />
      ) : dati && (dati.da_lui.length > 0 || dati.da_te.length > 0) ? (
        <ul className="mt-1.5 space-y-1 text-sm">
          {dati.da_lui.length > 0 && (
            <li>
              <b>{dati.da_lui.length}</b>{" "}
              {dati.da_lui.length === 1 ? "suo doppione che cerchi" : "suoi doppioni che cerchi"}:{" "}
              {nomi(dati.da_lui)}
            </li>
          )}
          {dati.da_te.length > 0 && (
            <li>
              <b>{dati.da_te.length}</b>{" "}
              {dati.da_te.length === 1 ? "tuo doppione che cerca" : "tuoi doppioni che cerca"}:{" "}
              {nomi(dati.da_te)}
            </li>
          )}
        </ul>
      ) : (
        <p className="mt-1 text-sm text-tenue">
          {dati && !dati.suoi_doppioni_visibili && !dati.sua_wishlist_visibile
            ? `${nome} non mostra doppioni e wishlist agli amici: proponi lo stesso, scegliendo dalla sua collezione se la mostra.`
            : "Per ora nessun incrocio tra doppioni e wishlist: puoi proporre lo stesso."}
        </p>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => setAperto(true)}
          className="rounded-full border-2 border-ombra bg-brand px-5 py-2 text-sm font-extrabold text-su-brand shadow-[2px_2px_0_0_var(--ombra)] transition hover:-translate-y-px"
        >
          Proponi uno scambio
        </button>
        {fatto && (
          <Link href="/scambi" className="text-sm font-bold underline underline-offset-4">
            Proposta mandata: vai agli scambi →
          </Link>
        )}
      </div>
      {aperto && (
        <EditorScambio
          username={username}
          nome={nome}
          onChiudi={() => setAperto(false)}
          onFatto={() => setFatto(true)}
        />
      )}
    </div>
  );
}
