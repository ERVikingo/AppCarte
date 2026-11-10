"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Suspense, useState } from "react";
import { ImmagineArticolo } from "@/components/articolo";
import {
  ErroreConRiprova,
  SoloConAccesso,
  TestaPagina,
  ordine,
  useSoldiConSegno,
} from "@/components/portafoglio";
import { Adesivo, Avviso, BadgeConfidenza, Segnaposto, classi } from "@/components/ui";
import { ModuloVendita, RigaVendita } from "@/components/vendite";
import { etichettaLingua } from "@/lib/api";
import {
  type DettaglioAcquisto,
  type RiepilogoVendite,
  type VenditaRegistrata,
  TIPI_SIGILLATO,
  dataBreve,
  eSigillato,
  eliminaAcquisto,
  eliminaVendita,
  numero,
  useDatiUtente,
} from "@/lib/portafoglio";
import { ErroreAccesso } from "@/lib/sessione";
import { useSoldi } from "@/lib/preferenze";

const NOMI_CANALE: Record<string, string> = { vinted_it: "Vinted", ebay_it: "eBay" };

const SPIEGAZIONI_AVVISO: Record<string, string> = {
  senza_prezzo: "Nessuna offerta CardTrader per questa lingua e condizione: il valore manca.",
  condizione_ipotizzata: "Condizione non indicata: il prezzo è quello Near Mint.",
  poche_offerte: "Poche offerte: il prezzo è solo indicativo.",
  prezzo_datato: "Il prezzo non è dell'ultimo aggiornamento.",
};

function Riga({ etichetta, children }: { etichetta: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-linea py-3 last:border-0">
      <span className="text-sm text-tenue">{etichetta}</span>
      <span className="cifre text-right text-sm font-bold">{children}</span>
    </div>
  );
}

function Dettaglio({
  acquisto,
  onAggiorna,
}: {
  acquisto: DettaglioAcquisto;
  /** Rilegge l'acquisto: dopo una vendita le copie rimaste e il valore cambiano. */
  onAggiorna: () => void;
}) {
  const soldi = useSoldi();
  const segnato = useSoldiConSegno();
  const router = useRouter();
  const [vendi, setVendi] = useState(false);
  const [erroreTogli, setErroreTogli] = useState<string | null>(null);
  const [fatta, setFatta] = useState<VenditaRegistrata | null>(null);
  const [erroreVendita, setErroreVendita] = useState<string | null>(null);
  const [occupata, setOccupata] = useState(false);
  const vendite = useDatiUtente<RiepilogoVendite>(
    `/api/portafoglio/vendite?acquisto_id=${acquisto.id}`,
  );
  const v = acquisto.valutazione;
  const valore = numero(v?.valore ?? null);
  const unitario = numero(v?.prezzo_unitario ?? null);
  const profitto = numero(v?.profitto ?? null);
  const percento = numero(v?.profitto_percentuale ?? null);
  const netto = numero(acquisto.netto);
  const spese = numero(acquisto.spese);
  const copie = acquisto.copie;

  /** Fuori dalla collezione senza venderla: regalata, scambiata, persa. */
  async function togli() {
    if (
      !window.confirm(
        `Togliere ${acquisto.nome} dalla collezione? Va bene se l'hai regalata, scambiata o persa: non conta come vendita. Non si può annullare.`,
      )
    )
      return;
    setOccupata(true);
    setErroreTogli(null);
    try {
      await eliminaAcquisto(acquisto.id);
      router.push("/portafoglio");
    } catch (e) {
      setErroreTogli(e instanceof ErroreAccesso ? e.message : "Non ci sono riuscito, riprova.");
      setOccupata(false);
    }
  }

  return (
    <div className="space-y-4">
      <section className="entra flex gap-4 sm:gap-6">
        <Link
          href={`/carta/${acquisto.carta_id}`}
          className="w-28 shrink-0 transition hover:-rotate-1 min-[400px]:w-32 sm:w-44"
        >
          <ImmagineArticolo
            tipo={acquisto.tipo}
            grading={acquisto.grading}
            src={acquisto.immagine_url}
            alt={acquisto.nome}
            nome={acquisto.nome}
            codice={acquisto.codice}
            className="w-full shadow-[0_16px_28px_-14px_rgb(0_0_0/0.75)]"
          />
        </Link>
        <div className="min-w-0 flex-1 pt-1">
          {acquisto.quantita > 1 && (
            <Adesivo tono="cielo" inclinazione={-3}>
              ×{acquisto.quantita} copie
            </Adesivo>
          )}
          <h1 className="titolo mt-3 break-words text-4xl uppercase sm:text-6xl">
            {acquisto.nome}
          </h1>
          <div className="mt-2 font-mono text-[11px] text-tenue">
            {eSigillato(acquisto.tipo)
              ? (TIPI_SIGILLATO[acquisto.tipo] ?? acquisto.tipo)
              : acquisto.codice}{" "}
            · {etichettaLingua(acquisto.lingua)} ·{" "}
            {acquisto.grading ??
              (eSigillato(acquisto.tipo) ? "nuovo" : (acquisto.condizione ?? "NM?"))}
            {acquisto.foil && " · Foil"}
          </div>
          <div className="mt-1 truncate text-xs text-tenue">
            {acquisto.ubicazione ?? "Ubicazione non indicata"}
          </div>
          {acquisto.copie_vendute > 0 && (
            <div className="mt-2 text-xs text-tenue">
              {acquisto.copie_vendute} vendut{acquisto.copie_vendute === 1 ? "a" : "e"}, ne restano{" "}
              {copie}
            </div>
          )}
        </div>
      </section>

      <div className="entra grid grid-cols-2 gap-3" style={ordine(1)}>
        <div className="grana -rotate-1 rounded-2xl bg-viola p-4 text-white">
          <div className="text-[10px] font-semibold uppercase tracking-wider opacity-75">
            {acquisto.sbustata ? "Sbustata" : "Hai pagato"}
          </div>
          <div className="cifre titolo mt-2 whitespace-nowrap text-[clamp(1.4rem,7.5vw,1.875rem)]">
            {soldi(numero(acquisto.costo_totale))}
          </div>
          <div className="mt-1 text-[11px] opacity-75">
            {acquisto.sbustata ? (
              "trovata in una bustina"
            ) : (
              <>
                {soldi(numero(acquisto.costo_unitario))} × {acquisto.quantita}
                {spese > 0 && ` + ${soldi(spese)} spese`}
              </>
            )}
          </div>
        </div>
        <div className="grana rotate-1 rounded-2xl bg-brand p-4 text-su-brand">
          <div className="text-[10px] font-semibold uppercase tracking-wider opacity-70">
            Vale oggi
          </div>
          <div className="cifre titolo mt-2 whitespace-nowrap text-[clamp(1.4rem,7.5vw,1.875rem)]">
            {valore === null ? "—" : soldi(valore)}
          </div>
          <div className="mt-1 text-[11px] opacity-70">
            {unitario !== null && v
              ? `${soldi(unitario)} × ${copie} · stima ${v.condizione_usata} ${etichettaLingua(acquisto.lingua)}`
              : copie === 0
                ? "tutte vendute"
                : "nessun prezzo"}
          </div>
        </div>
      </div>

      <section
        className="entra rounded-pannello border border-linea bg-superficie px-5 py-2"
        style={ordine(2)}
      >
        <Riga etichetta={profitto !== null && profitto < 0 ? "Perdita" : "Guadagno"}>
          {profitto === null ? (
            "—"
          ) : (
            <span className={profitto >= 0 ? "text-su" : "text-giu"}>
              {segnato(profitto)}
              {percento !== null &&
                ` (${percento >= 0 ? "+" : "−"}${Math.abs(percento).toLocaleString("it-IT")}%)`}
            </span>
          )}
        </Riga>
        <Riga etichetta={`Netto se vendi su ${NOMI_CANALE[acquisto.canale_netto] ?? "Vinted"}`}>
          {netto === null ? "—" : soldi(netto)}
        </Riga>
        <Riga etichetta="Comprata il">{dataBreve(acquisto.data_acquisto)}</Riga>
        {v?.affidabilita && (
          <Riga etichetta="Affidabilità del prezzo">
            <BadgeConfidenza livello={v.affidabilita} />
          </Riga>
        )}
      </section>

      {v && v.avvisi.length > 0 && (
        <ul className="entra space-y-1 text-xs text-avviso" style={ordine(3)}>
          {v.avvisi.map((a) => (
            <li key={a}>• {SPIEGAZIONI_AVVISO[a] ?? a}</li>
          ))}
        </ul>
      )}

      <p className="entra text-xs text-tenue" style={ordine(3)}>
        Il prezzo si aggiorna il lunedì e il giovedì con CardTrader e gli annunci italiani.
        {v?.data_prezzo && ` Ultimo: ${dataBreve(v.data_prezzo)}.`}
        {netto !== null &&
          " Su Vinted chi vende non paga commissioni e la spedizione la paga chi compra."}
      </p>

      <div className="entra grid grid-cols-2 gap-3" style={ordine(4)}>
        <Link
          href={`/portafoglio/nuovo?modifica=${acquisto.id}`}
          className="rounded-2xl border border-linea bg-superficie-2 py-3.5 text-center text-sm font-bold transition hover:bg-superficie-3"
        >
          Modifica
        </Link>
        <Link
          href={`/carta/${acquisto.carta_id}`}
          className="rounded-2xl border border-linea bg-superficie-2 py-3.5 text-center text-sm font-bold transition hover:bg-superficie-3"
        >
          Scheda carta
        </Link>
        <button
          type="button"
          disabled={copie === 0}
          onClick={() => setVendi(true)}
          title={copie === 0 ? "Hai già venduto tutte le copie" : undefined}
          className={classi(
            "col-span-2 rounded-2xl border-2 border-ombra bg-pesca py-3.5 text-sm font-bold text-[#111] shadow-[3px_3px_0_0_var(--ombra)] transition hover:-translate-y-px",
            copie === 0 && "cursor-not-allowed opacity-50 shadow-none hover:translate-y-0",
          )}
        >
          {copie === 0 ? "Tutte le copie sono vendute" : "Registra una vendita"}
        </button>
        <button
          type="button"
          disabled={occupata}
          onClick={togli}
          className="col-span-2 rounded-2xl py-2.5 text-sm font-bold text-tenue transition hover:bg-giu-tenue hover:text-giu disabled:opacity-60"
        >
          Togli dalla collezione
        </button>
      </div>
      {erroreTogli && <Avviso tono="errore">{erroreTogli}</Avviso>}

      {fatta && (
        <div
          role="status"
          className="animate-apri flex items-center gap-3 rounded-2xl border-2 border-ombra bg-brand px-4 py-3 text-sm font-bold text-su-brand shadow-[3px_3px_0_0_var(--ombra)]"
        >
          <span className="min-w-0 flex-1">
            ✓ Vendita registrata: {numero(fatta.profitto) >= 0 ? "guadagno" : "perdita"}{" "}
            {segnato(numero(fatta.profitto))}
          </span>
          <button
            type="button"
            onClick={() => setFatta(null)}
            aria-label="Chiudi"
            className="-my-2 -mr-2 flex h-10 w-10 shrink-0 items-center justify-center text-lg leading-none opacity-60 hover:opacity-100"
          >
            ×
          </button>
        </div>
      )}

      {vendite.dati && vendite.dati.n_vendite > 0 && (
        <section className="entra space-y-2" style={ordine(5)}>
          <div className="flex items-baseline justify-between gap-3 px-1">
            <h2 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
              Vendite di questo acquisto
            </h2>
            <span
              className={classi(
                "cifre text-sm font-bold",
                numero(vendite.dati.profitto_realizzato) >= 0 ? "text-su" : "text-giu",
              )}
            >
              realizzato {segnato(numero(vendite.dati.profitto_realizzato))}
            </span>
          </div>
          <ul className="space-y-2">
            {vendite.dati.vendite.map((vendita) => (
              <RigaVendita
                key={vendita.id}
                vendita={vendita}
                occupata={occupata}
                onAnnulla={async () => {
                  if (
                    !window.confirm(
                      `Annullare la vendita di ${vendita.quantita} ${vendita.quantita === 1 ? "copia" : "copie"}? Tornano in portafoglio.`,
                    )
                  )
                    return;
                  setOccupata(true);
                  setErroreVendita(null);
                  try {
                    await eliminaVendita(vendita.id);
                    vendite.ricarica();
                    onAggiorna();
                  } catch (e) {
                    setErroreVendita(
                      e instanceof ErroreAccesso ? e.message : "Non sono riuscito ad annullarla.",
                    );
                  }
                  setOccupata(false);
                }}
              />
            ))}
          </ul>
          {erroreVendita && <Avviso tono="errore">{erroreVendita}</Avviso>}
        </section>
      )}

      {vendi && (
        <ModuloVendita
          acquisto={acquisto}
          prezzoSuggerito={unitario}
          onChiudi={() => setVendi(false)}
          onFatto={(vendita) => {
            setVendi(false);
            setFatta(vendita);
            vendite.ricarica();
            onAggiorna();
          }}
        />
      )}
    </div>
  );
}

function ContenutoDettaglio() {
  const { id } = useParams<{ id: string }>();
  const { dati, errore, caricamento, ricarica } = useDatiUtente<DettaglioAcquisto>(
    `/api/portafoglio/acquisti/${id}/dettaglio`,
  );
  return (
    <>
      <TestaPagina indietro="/portafoglio" titolo="Dettaglio posizione" />
      {errore &&
        (errore.includes("non trovato") ? (
          <Avviso>
            Questo acquisto non c&apos;è (o non è tuo).{" "}
            <Link href="/portafoglio" className="font-bold underline">
              Torna al portafoglio
            </Link>
          </Avviso>
        ) : (
          <ErroreConRiprova errore={errore} onRiprova={ricarica} />
        ))}
      {caricamento && !dati && (
        <div className="space-y-3">
          <div className="flex gap-4">
            <Segnaposto className="h-44 w-32" />
            <Segnaposto className="h-28 flex-1" />
          </div>
          <Segnaposto className="h-28" />
          <Segnaposto className="h-40" />
        </div>
      )}
      {dati && <Dettaglio acquisto={dati} onAggiorna={ricarica} />}
    </>
  );
}

export default function PaginaPosizione() {
  return (
    <main className="mx-auto w-full max-w-xl">
      <SoloConAccesso prossima="/portafoglio">
        <Suspense fallback={<Segnaposto className="h-96" />}>
          <ContenutoDettaglio />
        </Suspense>
      </SoloConAccesso>
    </main>
  );
}
