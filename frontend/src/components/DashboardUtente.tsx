"use client";

// Home di chi ha fatto l'accesso: "La tua collezione" con i dati veri del portafoglio
// (riepilogo, andamento del valore, vendite). Gli ospiti vedono la versione di esempio.

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";
import { Anello, GraficoValore } from "./grafici";
import { IconaCerca, IconaFreccia, IconaPiu } from "./icone";
import { ErroreConRiprova, IllustrazioneCarte, ordine, useSoldiConSegno } from "./portafoglio";
import { PannelloVetrina } from "./Vetrina";
import { useWishlist } from "@/lib/wishlist";
import {
  Adesivo,
  Avviso,
  Campo,
  Contatore,
  ImmagineCarta,
  Kpi,
  Pannello,
  Segnaposto,
  TagLingua,
  Variazione,
  classi,
} from "./ui";
import { etichettaLingua, immagine } from "@/lib/api";
import {
  type Andamento,
  type Riepilogo,
  type RigaPortafoglio,
  dataBreve,
  eSigillato,
  numero,
  useDatiUtente,
} from "@/lib/portafoglio";
import { useSoldi } from "@/lib/preferenze";
import { useSessione } from "@/lib/sessione";

const PERIODI = { "7G": 7, "30G": 30, "6M": 180, "1A": 365 } as const;
type Periodo = keyof typeof PERIODI;

const COLORI_SET = ["var(--brand)", "var(--viola)", "var(--rosa)", "var(--cielo)", "var(--pesca)"];

type RiepilogoVendite = {
  n_vendite: number;
  profitto_realizzato: string;
  vendite: {
    id: number;
    nome: string;
    quantita: number;
    prezzo_unitario: string;
    data_vendita: string;
    piattaforma: string | null;
  }[];
};

/** Valore per set: i quattro set più ricchi, gli altri insieme. */
function perSet(righe: RigaPortafoglio[]) {
  const somme = new Map<string, number>();
  for (const r of righe) {
    const valore = numero(r.valore);
    if (valore === null || valore <= 0) continue;
    const set = r.set_nome ?? "Senza set";
    somme.set(set, (somme.get(set) ?? 0) + valore);
  }
  const ordinati = [...somme.entries()].sort((a, b) => b[1] - a[1]);
  const parti = ordinati.slice(0, 4).map(([set, valore]) => ({ set, valore }));
  const resto = ordinati.slice(4).reduce((s, [, v]) => s + v, 0);
  if (resto > 0) parti.push({ set: "Altri set", valore: resto });
  return parti.map((p, i) => ({ ...p, colore: COLORI_SET[i % COLORI_SET.length] }));
}

/** Ricerca nel catalogo, come nel mockup: porta alla pagina Cerca con il testo. */
function Ricerca() {
  const router = useRouter();
  const [testo, setTesto] = useState("");
  function cerca(evento: FormEvent) {
    evento.preventDefault();
    const q = testo.trim();
    router.push(q ? `/carte?q=${encodeURIComponent(q)}` : "/carte");
  }
  return (
    <form onSubmit={cerca} role="search" className="relative">
      <IconaCerca className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-spento" />
      <Campo
        value={testo}
        onChange={(e) => setTesto(e.target.value)}
        placeholder="Cerca una carta o un codice"
        aria-label="Cerca una carta o un codice"
        type="search"
        enterKeyHint="search"
        autoComplete="off"
        autoCorrect="off"
        spellCheck={false}
        className="pl-10 [&::-webkit-search-cancel-button]:hidden"
      />
    </form>
  );
}

function Preziose({ righe }: { righe: RigaPortafoglio[] }) {
  const soldi = useSoldi();
  const valutate = righe.filter((r) => r.valore !== null).slice(0, 5);
  if (valutate.length === 0) {
    return <p className="text-sm text-tenue">Nessuna carta ha ancora un prezzo.</p>;
  }
  return (
    <ul className="space-y-1">
      {valutate.map((r, i) => {
        return (
          <li key={r.posizione_id} className="entra" style={ordine(i + 4)}>
            <Link
              href={`/portafoglio/${r.posizione_id}`}
              className="group flex items-center gap-3 rounded-2xl p-2 transition hover:bg-superficie-2"
            >
              <span className="w-5 text-center font-mono text-xs text-spento">{i + 1}</span>
              <ImmagineCarta
                src={immagine(r.immagine_url, "media")}
                alt={r.nome}
                className="h-16 w-[2.9rem] shrink-0 shadow-[0_6px_14px_-6px_rgb(0_0_0/0.7)] transition duration-300 group-hover:-rotate-6 group-hover:scale-110"
              />
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm font-bold">{r.nome}</div>
                <div className="mt-1 flex items-center gap-1.5 text-tenue">
                  <span className="whitespace-nowrap font-mono text-[11px]">{r.codice}</span>
                  <TagLingua lingua={etichettaLingua(r.lingua)} />
                  {r.copie > 1 && <span className="text-[11px]">×{r.copie}</span>}
                </div>
              </div>
              <div className="shrink-0 text-right">
                <div className="cifre titolo whitespace-nowrap text-xl">
                  {soldi(numero(r.valore) ?? 0)}
                </div>
              </div>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

function AndamentoValore({ valoreOggi, pieno }: { valoreOggi: number; pieno: boolean }) {
  const soldi = useSoldi();
  const [periodo, setPeriodo] = useState<Periodo>("30G");
  const { dati, errore, caricamento, ricarica } = useDatiUtente<Andamento>(
    `/api/portafoglio/andamento?giorni=${PERIODI[periodo]}`,
  );
  const valori = dati?.punti.map((p) => numero(p.valore)) ?? [];
  const percento = numero(dati?.variazione_percentuale ?? null);

  return (
    <Pannello
      titolo="Andamento del valore"
      className={classi("entra sm:col-span-2", pieno ? "lg:col-span-4" : "lg:col-span-3")}
      style={ordine(6)}
      azione={
        <div className="flex rounded-full bg-superficie-2 p-1">
          {(Object.keys(PERIODI) as Periodo[]).map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => setPeriodo(p)}
              className={classi(
                "rounded-full px-3 py-1 text-xs font-bold transition pointer-coarse:py-2",
                p === periodo ? "bg-brand text-su-brand" : "text-tenue hover:text-testo",
              )}
            >
              {p}
            </button>
          ))}
        </div>
      }
    >
      <div className="mb-2 flex items-baseline gap-3">
        <span className="cifre titolo text-4xl">
          <Contatore valore={valoreOggi} formatta={soldi} />
        </span>
        {percento !== null && <Variazione key={periodo} percento={percento} className="entra" />}
      </div>
      {errore ? (
        <ErroreConRiprova errore={errore} onRiprova={ricarica} />
      ) : caricamento && !dati ? (
        <Segnaposto className="h-52" />
      ) : valori.length < 2 ? (
        <div className="quadretti flex h-52 flex-col items-center justify-center rounded-2xl text-center">
          <span className="font-pennarello text-lg text-cielo">Il grafico sta partendo</span>
          <p className="mt-1 max-w-xs text-xs text-tenue">
            I prezzi si aggiornano il lunedì e il giovedì: dal secondo aggiornamento vedi come si
            muove il valore delle tue carte.
          </p>
        </div>
      ) : (
        <>
          <GraficoValore key={periodo} valori={valori} />
          <div className="mt-2 flex justify-between text-[11px] text-spento">
            <span>{dataBreve(dati?.punti[0]?.data ?? null)}</span>
            <span>{dataBreve(dati?.punti[dati.punti.length - 1]?.data ?? null)}</span>
          </div>
        </>
      )}
      <p className="mt-2 text-[11px] text-spento">
        Le carte che hai oggi, con i prezzi CardTrader di ogni giorno.
      </p>
    </Pannello>
  );
}

function PerSet({ righe }: { righe: RigaPortafoglio[] }) {
  const [acceso, setAcceso] = useState<number | null>(null);
  const parti = perSet(righe);
  const totale = parti.reduce((s, p) => s + p.valore, 0);
  const mostrato = acceso === null ? null : parti[acceso];
  return (
    <Pannello titolo="Per set" className="entra sm:col-span-2 lg:col-span-1" style={ordine(7)}>
      {parti.length === 0 ? (
        <p className="text-sm text-tenue">Appena le tue carte hanno un prezzo, le vedi qui.</p>
      ) : (
        <>
          <div className="relative flex justify-center">
            <Anello parti={parti} acceso={acceso} onAcceso={setAcceso} />
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
              <span className="cifre titolo text-3xl">
                {mostrato ? `${Math.round((mostrato.valore / totale) * 100)}%` : parti.length}
              </span>
              <span className="max-w-20 truncate text-[11px] text-tenue">
                {mostrato ? mostrato.set.split(":")[0] : "set"}
              </span>
            </div>
          </div>
          <ul className="mt-5 space-y-1 text-sm">
            {parti.map((p, i) => (
              <li
                key={p.set}
                className={classi(
                  "flex cursor-default items-center gap-2 rounded-lg px-1.5 py-1 transition pointer-coarse:py-2",
                  acceso === i && "bg-superficie-2",
                )}
                // Col mouse basta passarci sopra; col dito un tocco accende e uno spegne.
                onPointerEnter={(e) => e.pointerType === "mouse" && setAcceso(i)}
                onPointerLeave={(e) => e.pointerType === "mouse" && setAcceso(null)}
                onClick={() => setAcceso((a) => (a === i ? null : i))}
              >
                <span className="h-3 w-3 rounded-[4px]" style={{ background: p.colore }} />
                <span className="flex-1 truncate text-tenue">{p.set}</span>
                <span className="cifre font-bold">{Math.round((p.valore / totale) * 100)}%</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </Pannello>
  );
}

function Realizzato() {
  const segnato = useSoldiConSegno();
  const { dati } = useDatiUtente<RiepilogoVendite>("/api/portafoglio/vendite");
  const profitto = numero(dati?.profitto_realizzato ?? null);
  if (!dati?.n_vendite) return null;
  return (
    <Pannello titolo="Vendite" className="entra" style={ordine(9)}>
      <div className="cifre titolo text-4xl">{profitto === null ? "—" : segnato(profitto)}</div>
      <p className="mt-1 text-xs text-tenue">
        Incassato con {dati.n_vendite} vendit{dati.n_vendite === 1 ? "a" : "e"}, tolti costo e
        spese.
      </p>
    </Pannello>
  );
}

/** Quante carte ci sono nella wishlist e quante sono già sotto il prezzo target. */
function RiquadroWishlist() {
  const { dati } = useWishlist();
  const vuota = !dati || dati.n_voci === 0;
  return (
    <Link href="/wishlist" className="entra group block" style={ordine(10)}>
      <Pannello
        titolo="Wishlist"
        className="flex h-full flex-col transition group-hover:-translate-y-1"
      >
        {vuota ? (
          <span className="text-sm font-semibold leading-tight">
            Le carte che vuoi, con il prezzo a cui le compreresti. Premi la stella in una scheda.
          </span>
        ) : (
          <div className="flex items-end gap-3">
            <span className="titolo text-6xl text-brand-testo">{dati.n_sotto_target}</span>
            <span className="pb-1.5 text-sm font-semibold leading-tight text-tenue">
              {dati.n_sotto_target === 1 ? "carta sotto" : "carte sotto"}
              <br />
              il tuo prezzo, su {dati.n_voci}
            </span>
          </div>
        )}
        <span className="mt-auto pt-4 text-xs font-semibold text-tenue transition group-hover:text-testo">
          {vuota ? "Inizia →" : "Apri la wishlist →"}
        </span>
      </Pannello>
    </Link>
  );
}

export function DashboardUtente() {
  const soldi = useSoldi();
  const segnato = useSoldiConSegno();
  const { utente } = useSessione();
  const riepilogo = useDatiUtente<Riepilogo>("/api/portafoglio/riepilogo");
  const trenta = useDatiUtente<Andamento>("/api/portafoglio/andamento?giorni=30");
  const nome = utente ? (utente.nome ?? utente.email.split("@")[0]) : "";
  const r = riepilogo.dati;

  const testata = (
    <div className="entra mb-6 flex flex-wrap items-end justify-between gap-5">
      <div className="min-w-0">
        <div className="mb-2">
          <Adesivo tono="nero" inclinazione={-3} mano>
            Ciao {nome}
          </Adesivo>
        </div>
        <h1 className="titolo whitespace-nowrap text-[clamp(2.2rem,6.4vw,6rem)] uppercase">
          La tua collezione
        </h1>
      </div>
      <div className="flex w-full items-center gap-2 sm:w-auto">
        <div className="flex-1 sm:w-72">
          <Ricerca />
        </div>
        <Link
          href="/portafoglio/nuovo"
          className="inline-flex shrink-0 items-center gap-2 rounded-full border-2 border-ombra bg-brand px-4 py-3 text-sm font-bold text-su-brand shadow-[3px_3px_0_0_var(--ombra)] transition hover:-translate-y-px"
        >
          <IconaPiu className="h-4 w-4" />
          <span className="hidden sm:inline">Aggiungi carta</span>
        </Link>
      </div>
    </div>
  );

  if (riepilogo.errore) {
    return (
      <main className="mx-auto w-full max-w-7xl">
        {testata}
        <ErroreConRiprova errore={riepilogo.errore} onRiprova={riepilogo.ricarica} />
      </main>
    );
  }
  if (!r) {
    return (
      <main className="mx-auto w-full max-w-7xl">
        {testata}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Segnaposto className="h-40 sm:col-span-2 lg:col-span-2" />
          <Segnaposto className="h-40" />
          <Segnaposto className="h-40" />
          <Segnaposto className="h-72 sm:col-span-2 lg:col-span-4" />
        </div>
      </main>
    );
  }

  if (r.n_posizioni === 0) {
    return (
      <main className="mx-auto w-full max-w-7xl">
        {testata}
        <Pannello className="quadretti entra py-12 text-center" style={ordine(1)}>
          <IllustrazioneCarte />
          <h2 className="font-pennarello mt-6 text-xl text-cielo">Ancora vuota</h2>
          <p className="mx-auto mt-2 max-w-sm text-sm text-tenue">
            Aggiungi la prima carta che possiedi: qui vedrai la tua collezione, quanto vale e come
            cambia nel tempo.
          </p>
          <Link
            href="/portafoglio/nuovo"
            className="mt-7 inline-flex items-center gap-2 rounded-full border-2 border-ombra bg-brand px-7 py-3.5 text-base font-extrabold text-su-brand shadow-[4px_4px_0_0_var(--ombra)] transition hover:-translate-y-0.5"
          >
            <IconaPiu className="h-4 w-4" /> Aggiungi una carta
          </Link>
        </Pannello>
        {/* Col portafoglio vuoto la vetrina dà un'idea di cosa cercare. */}
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <PannelloVetrina ordine={2} />
        </div>
      </main>
    );
  }

  const valore = numero(r.valore_totale);
  const costo = numero(r.costo_valutato);
  const profitto = numero(r.profitto_latente);
  const percento = numero(r.profitto_latente_percentuale);
  const nSet = new Set(r.righe.map((riga) => riga.set_nome)).size;
  // Carte e prodotti sigillati si contano a parte: "24 carte" e, sotto, "3 sigillati".
  const nSigillati = r.righe
    .filter((riga) => eSigillato(riga.tipo))
    .reduce((somma, riga) => somma + riga.copie, 0);
  const nCarte = r.n_copie - nSigillati;
  const variazione30 = numero(trenta.dati?.variazione_percentuale ?? null);

  return (
    <main className="mx-auto w-full max-w-7xl">
      {testata}

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <div className="entra col-span-2" style={ordine(2)}>
          <Kpi
            tono="brand"
            etichetta="Valore totale"
            valore={valore}
            formatta={soldi}
            sotto={
              <span className="font-bold">
                {variazione30 === null
                  ? `${r.n_copie} ${r.n_copie === 1 ? "copia" : "copie"} · prezzi del ${dataBreve(r.data_prezzo_piu_recente)}`
                  : `${variazione30 >= 0 ? "+" : "−"}${Math.abs(variazione30).toLocaleString("it-IT")}% in 30 giorni`}
              </span>
            }
          />
        </div>
        <div className="entra" style={ordine(3)}>
          <Kpi
            etichetta="Collezione"
            valore={nCarte}
            formatta={(n) =>
              `${Math.round(n).toLocaleString("it-IT")} ${n === 1 ? "carta" : "carte"}`
            }
            sotto={
              <span className="text-tenue">
                {nSigillati > 0 &&
                  `${nSigillati} ${nSigillati === 1 ? "sigillato" : "sigillati"} · `}
                {nSet} {nSet === 1 ? "set" : "set diversi"}
              </span>
            }
          />
        </div>
        <div className="entra" style={ordine(4)}>
          <Kpi
            etichetta={profitto < 0 ? "Perdita" : "Guadagno"}
            valore={profitto}
            formatta={segnato}
            sotto={
              percento !== null && (
                <span className={classi("font-bold", percento >= 0 ? "text-su" : "text-giu")}>
                  {percento >= 0 ? "+" : "−"}
                  {Math.abs(percento).toLocaleString("it-IT")}% su {soldi(costo)} spesi
                </span>
              )
            }
          />
        </div>
      </div>

      {r.n_senza_prezzo > 0 && (
        <div className="mt-3">
          <Avviso>
            {r.n_senza_prezzo === 1
              ? "Una posizione non ha ancora un prezzo"
              : `${r.n_senza_prezzo} posizioni non hanno ancora un prezzo`}
            : il valore conta solo le carte con un prezzo.
          </Avviso>
        </div>
      )}

      <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <AndamentoValore valoreOggi={valore} pieno={perSet(r.righe).length < 2} />
        {perSet(r.righe).length >= 2 && <PerSet righe={r.righe} />}

        <Pannello
          titolo="Le più preziose"
          className="entra sm:col-span-2 lg:row-span-2"
          style={ordine(8)}
          azione={
            <Link
              href="/portafoglio"
              className="-my-2 inline-flex items-center gap-1 py-2 text-xs font-semibold text-tenue transition hover:text-testo"
            >
              Tutte <IconaFreccia className="h-3.5 w-3.5" />
            </Link>
          }
        >
          <Preziose righe={r.righe} />
        </Pannello>

        <Realizzato />

        <RiquadroWishlist />

        <PannelloVetrina ordine={12} />
      </div>
    </main>
  );
}
