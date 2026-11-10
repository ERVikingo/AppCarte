"use client";

// Nuovo acquisto ("Cosa hai preso?") e modifica di un acquisto esistente (?modifica=ID).
// Si apre dalla scheda carta con ?carta=ID; senza carta si sceglie con una ricerca.

import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, type ReactNode, Suspense, useEffect, useState } from "react";
import { ImmagineArticolo, SlabGradata } from "@/components/articolo";
import { IconaCerca } from "@/components/icone";
import { ErroreConRiprova, SoloConAccesso, TestaPagina, ordine } from "@/components/portafoglio";
import { Avviso, Bottone, Campo, Segnaposto, Selettore, classi } from "@/components/ui";
import {
  type CartaDettaglio,
  type ListaCarte,
  etichettaLingua,
  immagine,
  type PrezzoGradata,
  type PrezzoRiga,
} from "@/lib/api";
import {
  CONDIZIONI,
  type DettaglioAcquisto,
  lingueDelGioco,
  linguePrincipaliDelGioco,
  SOCIETA_GRADING,
  TIPI_SIGILLATO,
  type Ubicazione,
  VOTI,
  creaUbicazione,
  eSigillato,
  eliminaAcquisto,
  etichettaGrading,
  oggiIso,
  salvaAcquisto,
  useDatiUtente,
} from "@/lib/portafoglio";
import { useSoldi } from "@/lib/preferenze";
import { ErroreAccesso, useSessione } from "@/lib/sessione";
import { useDati } from "@/lib/useDati";

const NUOVA_UBICAZIONE = "nuova";

/** "4,50" o "4.5" -> "4.50"; null se non è un importo valido (al massimo due decimali). */
function importo(testo: string): string | null {
  const pulito = testo.trim().replace(/\s|€/g, "").replace(",", ".");
  if (pulito === "") return "0.00";
  if (!/^\d+(\.\d{1,2})?$/.test(pulito)) return null;
  return Number(pulito).toFixed(2);
}

/** Prezzo di oggi per lingua e condizione: la riga CardTrader con più offerte. */
function prezzoDi(prezzi: PrezzoRiga[], lingua: string, condizione: string): PrezzoRiga | null {
  const adatte = prezzi.filter(
    (p) => p.lingua === lingua && p.condizione === condizione && p.fonte === "cardtrader",
  );
  return adatte.sort((a, b) => b.n_offerte - a.n_offerte)[0] ?? null;
}

/** Prezzo di oggi di una carta gradata, per lingua, società e voto. */
function prezzoGradataDi(
  gradate: PrezzoGradata[],
  lingua: string,
  societa: string,
  voto: string,
): PrezzoGradata | null {
  return (
    gradate.find((g) => g.lingua === lingua && g.societa === societa && g.voto === Number(voto)) ??
    null
  );
}

function Titoletto({ children }: { children: ReactNode }) {
  return (
    <span className="mb-2 block text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
      {children}
    </span>
  );
}

function Pillola({
  attiva,
  onClick,
  disabled,
  title,
  tratteggiata,
  children,
}: {
  attiva: boolean;
  onClick?: () => void;
  disabled?: boolean;
  title?: string;
  tratteggiata?: boolean;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={attiva}
      onClick={onClick}
      disabled={disabled}
      title={title}
      className={classi(
        "rounded-full border-2 px-3.5 py-1.5 font-mono text-xs font-bold transition pointer-coarse:px-4 pointer-coarse:py-2.5",
        attiva
          ? "-rotate-2 border-brand bg-brand text-su-brand"
          : "border-linea text-tenue hover:border-tenue hover:text-testo",
        tratteggiata && "border-dashed",
        disabled && "cursor-not-allowed opacity-50 hover:border-linea hover:text-tenue",
      )}
    >
      {children}
    </button>
  );
}

/** Ricerca di una carta quando non ne è stata scelta una. */
function SceltaCarta({ onScelta }: { onScelta: (id: number) => void }) {
  const [testo, setTesto] = useState("");
  const [q, setQ] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setQ(testo.trim()), 400);
    return () => clearTimeout(timer);
  }, [testo]);
  const { dati, errore, caricamento } = useDati<ListaCarte>(
    q ? `/api/carte?q=${encodeURIComponent(q)}&tipo=tutti&limite=8` : null,
  );

  return (
    <div className="entra" style={ordine(1)}>
      <Titoletto>Quale carta?</Titoletto>
      <div className="relative">
        <IconaCerca className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-spento" />
        <Campo
          autoFocus
          value={testo}
          onChange={(e) => setTesto(e.target.value)}
          placeholder="Nome o codice, es. shanks op01"
          aria-label="Cerca la carta per nome o codice"
          type="search"
          enterKeyHint="search"
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          className="pl-10 [&::-webkit-search-cancel-button]:hidden"
        />
      </div>
      <div className="mt-3 space-y-1.5">
        {!q && (
          <Avviso>
            Scrivi il nome o il codice della carta (o del prodotto sigillato) che hai comprato.
          </Avviso>
        )}
        {caricamento && [0, 1, 2].map((i) => <Segnaposto key={i} className="h-16" />)}
        {errore && <Avviso tono="errore">{errore}. Il backend è acceso?</Avviso>}
        {dati?.carte.length === 0 && <Avviso>Nessuna carta trovata per «{q}».</Avviso>}
        {dati?.carte.map((c) => (
          <button
            key={c.id}
            type="button"
            onClick={() => onScelta(c.id)}
            className="group flex w-full items-center gap-3 rounded-2xl border border-linea bg-superficie p-2 text-left transition hover:border-brand"
          >
            <ImmagineArticolo
              tipo={c.tipo}
              grading={null}
              src={c.immagine_url}
              alt={c.nome}
              classeCarta=""
              classeProdotto=""
              className="h-14 w-10 shrink-0 transition group-hover:-rotate-6"
            />
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-bold">{c.nome}</div>
              <div className="truncate font-mono text-[11px] text-tenue">
                {eSigillato(c.tipo)
                  ? `${TIPI_SIGILLATO[c.tipo] ?? c.tipo} · ${c.set.nome}`
                  : `${c.codice} · ${c.rarita ?? "—"}`}
                {c.versione && c.versione !== c.rarita ? ` · ${c.versione}` : ""}
              </div>
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}

type Iniziale = {
  lingua: string;
  condizione: string;
  gradata: boolean;
  sbustata: boolean;
  foil: boolean;
  societa: string;
  voto: string;
  prezzo: string;
  spese: string;
  quantita: number;
  data: string;
  ubicazione: string;
};

function Modulo({
  carta,
  modifica,
  iniziale,
  onCambiaCarta,
}: {
  carta: CartaDettaglio;
  modifica: DettaglioAcquisto | null;
  iniziale: Iniziale;
  onCambiaCarta: () => void;
}) {
  const router = useRouter();
  const soldi = useSoldi();
  const [lingua, setLingua] = useState(iniziale.lingua);
  const [condizione, setCondizione] = useState(iniziale.condizione);
  const [gradata, setGradata] = useState(iniziale.gradata);
  const [sbustataScelta, setSbustata] = useState(iniziale.sbustata);
  const [foilScelta, setFoil] = useState(iniziale.foil);
  const [societa, setSocieta] = useState(iniziale.societa);
  const [voto, setVoto] = useState(iniziale.voto);
  const [prezzo, setPrezzo] = useState(iniziale.prezzo);
  const [spese, setSpese] = useState(iniziale.spese);
  const [quantita, setQuantita] = useState(iniziale.quantita);
  const [data, setData] = useState(iniziale.data);
  const [ubicazione, setUbicazione] = useState(iniziale.ubicazione);
  const [nomeUbicazione, setNomeUbicazione] = useState("");
  const [errore, setErrore] = useState<string | null>(null);
  const [inCorso, setInCorso] = useState(false);
  const ubicazioni = useDatiUtente<Ubicazione[]>("/api/portafoglio/ubicazioni");

  const lingue = [
    ...new Set([
      ...linguePrincipaliDelGioco(carta.gioco_codice),
      ...carta.prezzi
        .map((p) => p.lingua)
        .filter((l) => lingueDelGioco(carta.gioco_codice).includes(l)),
      lingua,
    ]),
  ];
  const prezzoValido = importo(prezzo);
  const speseValide = importo(spese);
  const sigillato = eSigillato(carta.tipo);
  // Da una bustina escono solo carte singole: un sigillato non si "sbusta".
  const sbustata = sbustataScelta && !sigillato;
  const costoTotale = sbustata
    ? 0
    : prezzoValido !== null && speseValide !== null
      ? Number(prezzoValido) * quantita + Number(speseValide)
      : null;
  const conGrading = gradata && !sigillato;
  // Per le gradate conta il voto: non c'è un prezzo foil a parte.
  const foil = foilScelta && carta.foil_a_parte && !conGrading;
  const etichettaOggi = conGrading
    ? etichettaGrading(societa, voto)
    : foil
      ? `${condizione} foil`
      : condizione;
  // Una carta gradata si valuta con i prezzi delle gradate, mai con quelli delle raw; una foil con
  // quelli delle foil; un sigillato è nuovo e ha i suoi prezzi "NM".
  const oggi = conGrading
    ? prezzoGradataDi(carta.gradate, lingua, societa, voto)
    : foil
      ? prezzoDi(carta.foil, lingua, condizione)
      : prezzoDi(carta.prezzi, lingua, sigillato ? "NM" : condizione);
  const minimoCopie = modifica?.copie_vendute || 1;

  async function salva(evento: FormEvent) {
    evento.preventDefault();
    if (!sbustata && (prezzoValido === null || prezzo.trim() === "")) {
      setErrore("Scrivi quanto l'hai pagata, ad esempio 4,50, o spunta «L'ho sbustata».");
      return;
    }
    if (!sbustata && speseValide === null) {
      setErrore("Le spese vanno scritte come un importo, ad esempio 1,20 (o lasciate vuote).");
      return;
    }
    setErrore(null);
    setInCorso(true);
    try {
      let ubicazioneId: number | null = ubicazione ? Number(ubicazione) : null;
      if (ubicazione === NUOVA_UBICAZIONE) {
        if (!nomeUbicazione.trim()) {
          setErrore("Dai un nome alla nuova ubicazione, ad esempio «Raccoglitore rosso».");
          setInCorso(false);
          return;
        }
        ubicazioneId = (await creaUbicazione(nomeUbicazione.trim())).id;
      }
      const salvato = await salvaAcquisto(
        {
          carta_id: carta.id,
          quantita,
          lingua,
          // Gradate e sigillati non hanno una condizione: conta il voto, oppure sono nuovi.
          condizione: conGrading || sigillato ? null : condizione,
          societa_grading: conGrading ? societa : null,
          voto: conGrading ? voto : null,
          costo_unitario: sbustata ? "0" : (prezzoValido ?? "0"),
          spese: sbustata ? "0" : (speseValide ?? "0"),
          sbustata,
          foil,
          data_acquisto: data || null,
          ubicazione_id: ubicazioneId,
          note: modifica?.note ?? null,
        },
        modifica?.id,
      );
      router.push(modifica ? `/portafoglio/${salvato.id}` : `/portafoglio?aggiunta=${salvato.id}`);
    } catch (e) {
      setErrore(e instanceof ErroreAccesso ? e.message : "Salvataggio non riuscito, riprova.");
      setInCorso(false);
    }
  }

  async function elimina() {
    if (!modifica) return;
    if (!window.confirm(`Togliere ${carta.nome} dal portafoglio? Non si può annullare.`)) return;
    setInCorso(true);
    try {
      await eliminaAcquisto(modifica.id);
      router.push("/portafoglio");
    } catch (e) {
      setErrore(e instanceof ErroreAccesso ? e.message : "Eliminazione non riuscita, riprova.");
      setInCorso(false);
    }
  }

  return (
    <form onSubmit={salva} className="space-y-5 pb-28 lg:pb-0">
      <div
        className="entra flex items-center gap-3 rounded-2xl border border-linea bg-superficie p-3"
        style={ordine(1)}
      >
        <ImmagineArticolo
          tipo={carta.tipo}
          grading={conGrading ? etichettaGrading(societa, voto) : null}
          src={carta.immagine_url}
          alt={carta.nome}
          nome={carta.nome}
          codice={carta.codice}
          classeCarta=""
          classeProdotto=""
          className={
            conGrading
              ? "w-[2.7rem] shrink-0"
              : sigillato
                ? "h-16 w-16 shrink-0"
                : "h-16 w-[2.9rem] shrink-0 -rotate-3"
          }
        />
        <div className="min-w-0 flex-1">
          <div className="truncate font-bold">{carta.nome}</div>
          <div className="truncate font-mono text-[11px] text-tenue">
            {sigillato
              ? `${TIPI_SIGILLATO[carta.tipo] ?? carta.tipo} · ${carta.set.nome}`
              : `${carta.codice} · ${carta.rarita ?? carta.set.nome}`}
          </div>
        </div>
        <button
          type="button"
          onClick={onCambiaCarta}
          className="shrink-0 rounded-full px-3 py-1.5 text-xs text-tenue transition hover:bg-superficie-2 hover:text-testo pointer-coarse:py-2.5"
        >
          cambia
        </button>
      </div>

      <h1 className="entra titolo text-4xl uppercase sm:text-6xl" style={ordine(2)}>
        {modifica ? "Cosa cambia?" : "Cosa hai preso?"}
      </h1>

      <div className="entra space-y-5" style={ordine(3)}>
        <div>
          <Titoletto>Lingua</Titoletto>
          <div className="flex flex-wrap gap-2">
            {lingue.map((l) => (
              <Pillola key={l} attiva={l === lingua} onClick={() => setLingua(l)}>
                {etichettaLingua(l)}
              </Pillola>
            ))}
          </div>
        </div>

        {sigillato ? (
          <p className="rounded-2xl border border-dashed border-linea p-3 text-xs text-tenue">
            Un prodotto sigillato è nuovo: non ha una condizione. Lo valutiamo con i prezzi dei
            sigillati nella lingua scelta.
          </p>
        ) : (
          <div>
            <Titoletto>{conGrading ? "Gradata" : "Condizione"}</Titoletto>
            <div className="flex flex-wrap gap-2">
              {CONDIZIONI.map((c) => (
                <Pillola
                  key={c.codice}
                  attiva={!conGrading && c.codice === condizione}
                  onClick={() => {
                    setGradata(false);
                    setCondizione(c.codice);
                  }}
                  title={c.nome}
                >
                  {c.codice}
                </Pillola>
              ))}
              <Pillola
                attiva={conGrading}
                onClick={() => setGradata(true)}
                title="Carta gradata da una società (PSA, BGS...)"
              >
                Gradata
              </Pillola>
            </div>
            {conGrading && (
              <div className="mt-3 space-y-3 rounded-2xl border border-linea bg-superficie p-3">
                <div className="quadretti flex justify-center rounded-xl bg-superficie-2 py-4">
                  <SlabGradata
                    src={immagine(carta.immagine_url, "media")}
                    alt={carta.nome}
                    societa={societa}
                    voto={voto}
                    nome={carta.nome}
                    codice={carta.codice}
                    className="w-32"
                  />
                </div>
                <div>
                  <Titoletto>Società</Titoletto>
                  <div className="flex flex-wrap gap-2">
                    {SOCIETA_GRADING.map((nome) => (
                      <Pillola
                        key={nome}
                        attiva={nome === societa}
                        onClick={() => setSocieta(nome)}
                      >
                        {nome}
                      </Pillola>
                    ))}
                  </div>
                </div>
                <label className="block">
                  <Titoletto>Voto</Titoletto>
                  <Selettore
                    value={voto}
                    onChange={(e) => setVoto(e.target.value)}
                    className="w-full font-bold"
                  >
                    {VOTI.map((v) => (
                      <option key={v} value={v}>
                        {v}
                      </option>
                    ))}
                  </Selettore>
                </label>
              </div>
            )}
          </div>
        )}

        {carta.foil_a_parte && !conGrading && (
          <label className="flex cursor-pointer items-center gap-3 rounded-2xl border border-linea bg-superficie p-3 has-[:checked]:border-brand">
            <input
              type="checkbox"
              checked={foil}
              onChange={(e) => setFoil(e.target.checked)}
              className="h-5 w-5 shrink-0 accent-[var(--brand)]"
            />
            <span className="min-w-0">
              <span className="block text-sm font-bold">È foil</span>
              <span className="block text-[11px] text-spento">
                Questa carta esiste anche normale: la foil ha un prezzo suo.
              </span>
            </span>
          </label>
        )}

        {!sigillato && (
          <label className="flex cursor-pointer items-center gap-3 rounded-2xl border border-linea bg-superficie p-3 has-[:checked]:border-brand">
            <input
              type="checkbox"
              checked={sbustata}
              onChange={(e) => setSbustata(e.target.checked)}
              className="h-5 w-5 shrink-0 accent-[var(--brand)]"
            />
            <span className="min-w-0">
              <span className="block text-sm font-bold">L&apos;ho sbustata</span>
              <span className="block text-[11px] text-spento">
                Trovata aprendo una bustina, non comprata: non serve il prezzo.
              </span>
            </span>
          </label>
        )}

        {!sbustata && (
          <div className="grid grid-cols-2 gap-3">
            <label>
              <Titoletto>Prezzo pagato</Titoletto>
              <div className="relative">
                <Campo
                  inputMode="decimal"
                  value={prezzo}
                  onChange={(e) => setPrezzo(e.target.value)}
                  placeholder="4,50"
                  aria-invalid={prezzoValido === null}
                  className="cifre pr-8 font-bold"
                />
                <span className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2 text-sm text-spento">
                  €
                </span>
              </div>
              <span className="mt-1 block text-[11px] text-spento">a copia</span>
            </label>
            <label>
              <Titoletto>Spese</Titoletto>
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
              <span className="mt-1 block text-[11px] text-spento">spedizione, commissioni</span>
            </label>
          </div>
        )}

        <div className="grid grid-cols-2 gap-3">
          <div>
            <Titoletto>Quantità</Titoletto>
            <div className="flex items-center justify-between rounded-full border border-linea bg-superficie-2 p-1">
              <button
                type="button"
                aria-label="Una copia in meno"
                disabled={quantita <= minimoCopie}
                onClick={() => setQuantita((q) => Math.max(minimoCopie, q - 1))}
                className="flex h-9 w-9 items-center justify-center rounded-full bg-superficie-3 text-lg font-bold transition hover:bg-linea disabled:opacity-40 pointer-coarse:h-10 pointer-coarse:w-10"
              >
                −
              </button>
              <span className="cifre text-base font-bold" aria-live="polite">
                {quantita}
              </span>
              <button
                type="button"
                aria-label="Una copia in più"
                onClick={() => setQuantita((q) => Math.min(10_000, q + 1))}
                className="flex h-9 w-9 items-center justify-center rounded-full border-2 border-ombra bg-brand text-lg font-bold text-su-brand transition hover:-translate-y-px pointer-coarse:h-10 pointer-coarse:w-10"
              >
                +
              </button>
            </div>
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

        <label className="block">
          <Titoletto>Dove la tieni</Titoletto>
          <Selettore
            value={ubicazione}
            onChange={(e) => setUbicazione(e.target.value)}
            className="w-full font-bold"
            disabled={ubicazioni.caricamento && !ubicazioni.dati}
          >
            <option value="">Non lo dico</option>
            {ubicazioni.dati?.map((u) => (
              <option key={u.id} value={u.id}>
                {u.nome}
              </option>
            ))}
            <option value={NUOVA_UBICAZIONE}>+ Nuova ubicazione…</option>
          </Selettore>
          {ubicazione === NUOVA_UBICAZIONE && (
            <Campo
              autoFocus
              value={nomeUbicazione}
              onChange={(e) => setNomeUbicazione(e.target.value)}
              placeholder="Raccoglitore rosso, scatola delle doppie…"
              maxLength={100}
              className="mt-2"
            />
          )}
          {ubicazioni.errore && (
            <span className="mt-1 block text-[11px] text-giu">
              Ubicazioni non caricate: {ubicazioni.errore}
            </span>
          )}
        </label>

        <div className="grana flex items-end justify-between gap-4 rounded-2xl border border-brand/30 bg-brand-tenue p-4">
          <div>
            <div className="text-xs text-tenue">
              {sbustata ? "Sbustata, costo" : "Costo totale"}
            </div>
            <div className="cifre titolo mt-1 text-2xl">
              {costoTotale === null ? "—" : soldi(costoTotale)}
            </div>
          </div>
          <div className="text-right">
            <div className="text-xs text-tenue">Vale oggi</div>
            <div className="cifre titolo mt-1 text-2xl text-brand-testo">
              {oggi ? soldi(oggi.valore * quantita) : "—"}
            </div>
            <div className="text-[11px] text-spento">
              {oggi
                ? `${soldi(oggi.valore)} × ${quantita} · ${sigillato ? "nuovo" : etichettaOggi} ${etichettaLingua(lingua)}`
                : `nessun prezzo ${sigillato ? "nuovo" : etichettaOggi} ${etichettaLingua(lingua)}`}
            </div>
          </div>
        </div>

        {errore && <Avviso tono="errore">{errore}</Avviso>}

        {modifica && (
          <button
            type="button"
            onClick={elimina}
            disabled={inCorso || modifica.copie_vendute > 0}
            title={
              modifica.copie_vendute > 0
                ? "Ha vendite collegate: non si può eliminare"
                : "Toglie l'acquisto dal portafoglio"
            }
            className="w-full rounded-full py-2 text-sm font-bold text-giu transition hover:bg-giu-tenue disabled:opacity-40"
          >
            Elimina dal portafoglio
          </button>
        )}
      </div>

      {/* Su telefono i bottoni restano sopra la barra in basso, come nel mockup. */}
      <div className="sopra-barra fixed inset-x-3 z-20 flex gap-2 rounded-2xl border border-linea bg-superficie/95 p-2 backdrop-blur lg:static lg:border-0 lg:bg-transparent lg:p-0">
        <Bottone variante="fantasma" type="button" onClick={() => router.back()} className="px-6">
          Annulla
        </Bottone>
        <Bottone type="submit" disabled={inCorso} className="flex-1 py-3 text-base">
          {inCorso ? "Salvo…" : modifica ? "Salva le modifiche" : "Salva nel portafoglio"}
        </Bottone>
      </div>
    </form>
  );
}

function ContenutoNuovo() {
  const router = useRouter();
  const parametri = useSearchParams();
  const { utente } = useSessione();
  const idModifica = parametri.get("modifica");
  const modifica = useDatiUtente<DettaglioAcquisto>(
    idModifica ? `/api/portafoglio/acquisti/${idModifica}/dettaglio` : null,
  );
  const idCarta = parametri.get("carta") ?? (modifica.dati ? String(modifica.dati.carta_id) : null);
  const carta = useDati<CartaDettaglio>(idCarta ? `/api/carte/${idCarta}` : null);

  function vaiA(cartaId: number | null) {
    const nuovi = new URLSearchParams(parametri);
    if (cartaId === null) nuovi.delete("carta");
    else nuovi.set("carta", String(cartaId));
    // In modifica, "cambia" senza scelta mostra la ricerca: serve un segnaposto vuoto.
    if (cartaId === null && idModifica) nuovi.set("carta", "");
    router.replace(`/portafoglio/nuovo?${nuovi}`);
  }

  const testa = (
    <TestaPagina
      indietro={idModifica ? `/portafoglio/${idModifica}` : "/portafoglio"}
      titolo={idModifica ? "Modifica acquisto" : "Nuovo acquisto"}
    />
  );

  if (idModifica && modifica.errore) {
    return (
      <>
        {testa}
        <ErroreConRiprova errore={modifica.errore} onRiprova={modifica.ricarica} />
      </>
    );
  }
  if (!idCarta && !(idModifica && modifica.caricamento)) {
    return (
      <>
        {testa}
        <h1 className="entra titolo mb-5 text-4xl uppercase sm:text-6xl">Cosa hai preso?</h1>
        <SceltaCarta onScelta={vaiA} />
      </>
    );
  }
  if (carta.errore) {
    return (
      <>
        {testa}
        <Avviso tono="errore">{carta.errore}. La carta esiste? Il backend è acceso?</Avviso>
      </>
    );
  }
  if (!carta.dati || (idModifica && !modifica.dati)) {
    return (
      <>
        {testa}
        <div className="space-y-3">
          <Segnaposto className="h-24" />
          <Segnaposto className="h-14 w-2/3" />
          <Segnaposto className="h-72" />
        </div>
      </>
    );
  }

  const m = modifica.dati;
  const preferita = utente?.lingue.find((l) =>
    lingueDelGioco(carta.dati?.gioco_codice).includes(l),
  );
  const iniziale: Iniziale = m
    ? {
        lingua: m.lingua,
        condizione: m.condizione ?? "NM",
        gradata: m.grading !== null,
        sbustata: m.sbustata,
        foil: m.foil,
        societa: m.societa_grading ?? "PSA",
        voto: m.voto !== null ? String(Number(m.voto)) : "9",
        prezzo: m.costo_unitario.replace(".", ","),
        spese: m.spese === "0.00" ? "" : m.spese.replace(".", ","),
        quantita: m.quantita,
        data: m.data_acquisto ?? "",
        ubicazione: m.ubicazione_id ? String(m.ubicazione_id) : "",
      }
    : {
        lingua: preferita ?? "en",
        condizione: "NM",
        gradata: false,
        sbustata: false,
        foil: false,
        societa: "PSA",
        voto: "9",
        prezzo: "",
        spese: "",
        quantita: 1,
        data: oggiIso(),
        ubicazione: "",
      };

  return (
    <>
      {testa}
      <Modulo
        key={`${carta.dati.id}-${m?.id ?? "nuovo"}`}
        carta={carta.dati}
        modifica={m}
        iniziale={iniziale}
        onCambiaCarta={() => vaiA(null)}
      />
    </>
  );
}

export default function PaginaNuovoAcquisto() {
  return (
    <main className="mx-auto w-full max-w-xl">
      <SoloConAccesso prossima="/portafoglio/nuovo">
        <Suspense fallback={<Segnaposto className="h-96" />}>
          <ContenutoNuovo />
        </Suspense>
      </SoloConAccesso>
    </main>
  );
}
