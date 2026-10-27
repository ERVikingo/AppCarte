"use client";

import Link from "next/link";
import { type CSSProperties, useState, useSyncExternalStore } from "react";
import { IconaFreccia, IconaPiu } from "@/components/icone";
import {
  Adesivo,
  Bottone,
  Contatore,
  ImmagineCarta,
  Kpi,
  Pannello,
  Segnaposto,
  Sparkline,
  TagLingua,
  Ticker,
  Variazione,
  classi,
} from "@/components/ui";
import { Vetrina } from "@/components/Vetrina";
import { type CartaInLista, type ListaCarte, etichettaLingua, immagine } from "@/lib/api";
import { useSoldi } from "@/lib/preferenze";
import { useDati } from "@/lib/useDati";

// Il portafoglio non esiste ancora nel backend (card Trello "Registro acquisti" e "Calcolo valore
// totale"): totali, grafico, attività e andamenti sono di esempio. Le carte invece sono vere.

const VALORE_ATTUALE = 2934;
const COSTO = 2140;

const VALORE_30_GIORNI = [
  2310,
  2295,
  2340,
  2382,
  2360,
  2401,
  2455,
  2430,
  2470,
  2462,
  2510,
  2498,
  2541,
  2580,
  2565,
  2610,
  2590,
  2648,
  2702,
  2688,
  2731,
  2715,
  2760,
  2802,
  2790,
  2846,
  2830,
  2871,
  2905,
  VALORE_ATTUALE,
];

/** Per ogni periodo: quanti punti, ogni quanti giorni, da che valore parte. */
const PERIODI = {
  "7G": { punti: 7, passo: 1, inizio: 2790 },
  "30G": { punti: 30, passo: 1, inizio: 2310 },
  "6M": { punti: 26, passo: 7, inizio: 1640 },
  "1A": { punti: 52, passo: 7, inizio: 1180 },
  Tutto: { punti: 48, passo: 14, inizio: 420 },
} as const;
type Periodo = keyof typeof PERIODI;

/** Serie di esempio per un periodo: sale verso il valore attuale con qualche scossone. */
function serieDi(periodo: Periodo): number[] {
  if (periodo === "30G") return VALORE_30_GIORNI;
  if (periodo === "7G") return VALORE_30_GIORNI.slice(-7);
  const { punti, inizio } = PERIODI[periodo];
  return Array.from({ length: punti }, (_, i) => {
    const t = i / (punti - 1);
    const scossone = Math.sin(i * 1.7) * 0.03 + Math.sin(i * 0.45) * 0.04;
    return Math.round(inizio + (VALORE_ATTUALE - inizio) * t ** 1.2 * (1 + scossone * (1 - t)));
  });
}

/** Etichette dell'asse: prima data, metà, oggi. */
function dateDi(periodo: Periodo, giorno: number | null): string[] {
  if (giorno === null) return ["", "", ""];
  const { punti, passo } = PERIODI[periodo];
  const formato = new Intl.DateTimeFormat("it-IT", {
    day: "numeric",
    month: "short",
    ...(passo > 7 ? { year: "2-digit" } : {}),
  });
  return [punti - 1, Math.floor((punti - 1) / 2), 0].map((indietro) =>
    formato.format((giorno - indietro * passo) * GIORNO_MS),
  );
}

// Il giorno di oggi si legge solo nel browser: durante il prerender Next.js non vuole l'ora
// corrente (resterebbe quella del momento della build). Sul server le date restano vuote.
const GIORNO_MS = 86_400_000;
const nessunaIscrizione = () => () => {};
const giornoNelBrowser = () => Math.floor(Date.now() / GIORNO_MS);
const giornoSulServer = () => null;

const PER_SET = [
  { set: "OP-01 Romance Dawn", valore: 1180, colore: "var(--brand)" },
  { set: "OP-05 Awakening", valore: 820, colore: "var(--viola)" },
  { set: "OP-09 Emperors", valore: 560, colore: "var(--rosa)" },
  { set: "Altri set", valore: 374, colore: "var(--cielo)" },
];

// Le carte "più preziose" di esempio: le più care del catalogo sotto questa soglia, per
// evitare le offerte assurde finché non c'è lo scarto degli outlier.
const PERCORSO_PREZIOSE = "/api/carte?ordina=prezzo_alto&prezzo_max=400&limite=8";
const PERCORSO_VETRINA =
  "/api/carte?rarita=Secret%20Rare&ordina=prezzo_alto&prezzo_max=150&limite=9";

// Andamenti di esempio, uno per riga.
const ANDAMENTI = [
  { percento: 8.4, serie: [380, 384, 379, 390, 398, 401, 412] },
  { percento: 3.1, serie: [259, 262, 260, 258, 263, 266, 268] },
  { percento: -4.2, serie: [99, 98, 97, 98, 95, 96, 94] },
  { percento: 12.6, serie: [54, 55, 55, 57, 58, 60, 61] },
  { percento: -1.3, serie: [39, 39, 38, 39, 38, 38, 38] },
];

type Movimento = {
  tipo: "acquisto" | "vendita" | "avviso";
  cosa: string;
  dettaglio: string;
  importo: number | null;
  quando: string;
};

const ATTIVITA: Movimento[] = [
  {
    tipo: "acquisto",
    cosa: "Shanks",
    dettaglio: "Comprata · OP01-120 EN",
    importo: -10.15,
    quando: "oggi",
  },
  {
    tipo: "vendita",
    cosa: "Roronoa Zoro",
    dettaglio: "Venduta su Vinted",
    importo: 24,
    quando: "2 giorni fa",
  },
  {
    tipo: "avviso",
    cosa: "Nami",
    dettaglio: "Sotto il tuo prezzo target",
    importo: null,
    quando: "3 giorni fa",
  },
  {
    tipo: "acquisto",
    cosa: "Box OP-09",
    dettaglio: "Comprato · sigillato",
    importo: -95,
    quando: "1 settimana fa",
  },
];

const STILE_MOVIMENTO: Record<Movimento["tipo"], { simbolo: string; classe: string }> = {
  acquisto: { simbolo: "↓", classe: "bg-viola text-white" },
  vendita: { simbolo: "↑", classe: "bg-brand text-su-brand" },
  avviso: { simbolo: "★", classe: "bg-cielo text-[#111]" },
};

/** Prezzo di riferimento di una carta in elenco: la lingua più economica. */
function prezzoDa(carta: CartaInLista): { lingua: string; valore: number } | null {
  const voci = Object.entries(carta.prezzi_nm).sort((a, b) => a[1] - b[1]);
  return voci[0] ? { lingua: voci[0][0], valore: voci[0][1] } : null;
}

/** Ritardo dell'animazione d'ingresso (vedi .entra in globals.css). */
const ordine = (n: number) => ({ "--ordine": n }) as CSSProperties;

/** Grafico ad area del valore del portafoglio. */
function GraficoValore({ valori }: { valori: number[] }) {
  const larghezza = 640;
  const altezza = 200;
  const min = Math.min(...valori) * 0.97;
  const max = Math.max(...valori) * 1.01;
  const punti = valori.map((v, i) => [
    (i / (valori.length - 1)) * larghezza,
    altezza - ((v - min) / (max - min)) * altezza,
  ]);
  const linea = punti.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const [ux, uy] = punti[punti.length - 1];
  return (
    // Il grafico si stira per riempire la larghezza (preserveAspectRatio="none"): il pallino
    // finale sta FUORI dall'SVG, in HTML, altrimenti verrebbe schiacciato anche lui.
    <div className="relative h-52 w-full">
      <svg
        viewBox={`0 0 ${larghezza} ${altezza}`}
        preserveAspectRatio="none"
        className="absolute inset-0 h-full w-full overflow-visible"
        aria-label="Andamento del valore del portafoglio"
      >
        <defs>
          <linearGradient id="riempimento" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="var(--brand-testo)" stopOpacity="0.35" />
            <stop offset="100%" stopColor="var(--brand-testo)" stopOpacity="0" />
          </linearGradient>
        </defs>
        {[0.25, 0.5, 0.75].map((f) => (
          <line
            key={f}
            x1={0}
            x2={larghezza}
            y1={altezza * f}
            y2={altezza * f}
            stroke="var(--linea)"
            strokeDasharray="2 8"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />
        ))}
        {/* Linea e area si scoprono da sinistra a destra (vedi .svela in globals.css). */}
        <g className="svela">
          <polygon
            points={`0,${altezza} ${linea} ${larghezza},${altezza}`}
            fill="url(#riempimento)"
          />
          <polyline
            points={linea}
            fill="none"
            stroke="var(--brand-testo)"
            strokeWidth={3}
            strokeLinejoin="round"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />
        </g>
      </svg>
      <span
        className="appare absolute flex h-4 w-4 -translate-x-1/2 -translate-y-1/2 items-center justify-center"
        style={{ left: `${(ux / larghezza) * 100}%`, top: `${(uy / altezza) * 100}%` }}
        aria-hidden
      >
        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-brand-testo opacity-40" />
        <span className="relative h-3.5 w-3.5 rounded-full border-[3px] border-superficie bg-brand-testo" />
      </span>
    </div>
  );
}

/** Punto sulla circonferenza: angolo 0 in alto, in senso orario. */
function punto(r: number, gradi: number) {
  const rad = ((gradi - 90) * Math.PI) / 180;
  return [80 + r * Math.cos(rad), 80 + r * Math.sin(rad)];
}

/** Settore di corona circolare tra due angoli, come tracciato SVG chiuso. */
function settore(inizio: number, fine: number, esterno: number, interno: number) {
  const [x1, y1] = punto(esterno, inizio);
  const [x2, y2] = punto(esterno, fine);
  const [x3, y3] = punto(interno, fine);
  const [x4, y4] = punto(interno, inizio);
  const grande = fine - inizio > 180 ? 1 : 0;
  return [
    `M ${x1.toFixed(2)} ${y1.toFixed(2)}`,
    `A ${esterno} ${esterno} 0 ${grande} 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`,
    `L ${x3.toFixed(2)} ${y3.toFixed(2)}`,
    `A ${interno} ${interno} 0 ${grande} 0 ${x4.toFixed(2)} ${y4.toFixed(2)}`,
    "Z",
  ].join(" ");
}

/** Anello con la quota di valore per set: settori netti, separati da uno spazio uguale. */
function Anello({
  parti,
  acceso,
  onAcceso,
}: {
  parti: { set: string; valore: number; colore: string }[];
  acceso: number | null;
  onAcceso: (i: number | null) => void;
}) {
  const totale = parti.reduce((s, p) => s + p.valore, 0);
  const spazio = 3; // gradi vuoti tra un settore e l'altro
  return (
    <svg viewBox="0 0 160 160" className="h-44 w-44" role="img" aria-label="Valore per set">
      {parti.map((p, i) => {
        const prima = parti.slice(0, i).reduce((s, q) => s + q.valore, 0);
        const inizio = (prima / totale) * 360 + spazio / 2;
        const fine = ((prima + p.valore) / totale) * 360 - spazio / 2;
        return (
          <path
            key={p.set}
            d={settore(inizio, fine, acceso === i ? 79 : 74, 52)}
            fill={p.colore}
            className="entra cursor-pointer transition-opacity"
            style={ordine(i + 2)}
            opacity={acceso === null || acceso === i ? 1 : 0.35}
            onPointerEnter={() => onAcceso(i)}
            onPointerLeave={() => onAcceso(null)}
          />
        );
      })}
    </svg>
  );
}

/** Le carte di maggior valore, con la foto. */
function Preziose({ carte }: { carte: CartaInLista[] | null }) {
  const soldi = useSoldi();
  if (carte === null) {
    return (
      <div className="space-y-2">
        {Array.from({ length: 5 }, (_, i) => (
          <Segnaposto key={i} className="h-16" />
        ))}
      </div>
    );
  }
  if (carte.length === 0) {
    return <p className="text-sm text-tenue">Nessuna carta: il backend è acceso?</p>;
  }
  return (
    <ul className="space-y-1">
      {carte.slice(0, 5).map((c, i) => {
        const prezzo = prezzoDa(c);
        const andamento = ANDAMENTI[i % ANDAMENTI.length];
        return (
          <li key={c.id} className="entra" style={ordine(i + 4)}>
            <Link
              href={`/carta/${c.id}`}
              className="group flex items-center gap-3 rounded-2xl p-2 transition hover:bg-superficie-2"
            >
              <span className="w-5 text-center font-mono text-xs text-spento">{i + 1}</span>
              <ImmagineCarta
                src={immagine(c.immagine_url, "media")}
                alt={c.nome}
                className="h-16 w-[2.9rem] shrink-0 shadow-[0_6px_14px_-6px_rgb(0_0_0/0.7)] transition duration-300 group-hover:-rotate-6 group-hover:scale-110"
              />
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm font-bold">{c.nome}</div>
                <div className="mt-1 flex items-center gap-1.5 text-tenue">
                  <span className="whitespace-nowrap font-mono text-[11px]">{c.codice}</span>
                  {prezzo && <TagLingua lingua={etichettaLingua(prezzo.lingua)} />}
                  {c.rarita && (
                    <span className="hidden truncate text-[11px] sm:inline">{c.rarita}</span>
                  )}
                </div>
              </div>
              <Sparkline valori={andamento.serie} className="hidden sm:block lg:hidden xl:block" />
              <div className="w-24 text-right">
                <div className="cifre titolo text-xl">{prezzo ? soldi(prezzo.valore) : "—"}</div>
                <Variazione percento={andamento.percento} />
              </div>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

/** Ticker "mercato" con le carte di valore: ogni voce porta alla sua scheda. */
function MercatoTicker({ carte }: { carte: CartaInLista[] | null }) {
  const soldi = useSoldi();
  if (!carte || carte.length === 0) return <Segnaposto className="h-[3.25rem]" />;
  return (
    <Ticker
      voci={carte.map((c, i) => {
        const prezzo = prezzoDa(c);
        const andamento = ANDAMENTI[i % ANDAMENTI.length];
        return (
          <Link
            key={c.id}
            href={`/carta/${c.id}`}
            className="flex items-center gap-2.5 whitespace-nowrap rounded-xl px-2 py-1 transition hover:bg-superficie-2"
          >
            {c.immagine_url ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={c.immagine_url}
                alt=""
                className="h-8 w-[1.45rem] shrink-0 rounded-[3px] bg-superficie-3 object-cover"
              />
            ) : (
              <span className="h-8 w-[1.45rem] shrink-0 rounded-[3px] bg-superficie-3" />
            )}
            <span className="text-sm font-bold">{c.nome}</span>
            {prezzo && (
              <>
                <TagLingua lingua={etichettaLingua(prezzo.lingua)} className="text-tenue" />
                <span className="cifre text-sm font-semibold">{soldi(prezzo.valore)}</span>
              </>
            )}
            <Variazione percento={andamento.percento} />
          </Link>
        );
      })}
    />
  );
}

export default function Dashboard() {
  const soldi = useSoldi();
  const [periodo, setPeriodo] = useState<Periodo>("30G");
  const [setAcceso, setSetAcceso] = useState<number | null>(null);
  const preziose = useDati<ListaCarte>(PERCORSO_PREZIOSE);
  const vetrina = useDati<ListaCarte>(PERCORSO_VETRINA);

  const latente = VALORE_ATTUALE - COSTO;
  const serie = serieDi(periodo);
  const giorno = useSyncExternalStore(nessunaIscrizione, giornoNelBrowser, giornoSulServer);
  const date = dateDi(periodo, giorno);
  const variazionePeriodo = ((serie[serie.length - 1] - serie[0]) / serie[0]) * 100;
  const totaleSet = PER_SET.reduce((s, p) => s + p.valore, 0);
  const setMostrato = setAcceso === null ? null : PER_SET[setAcceso];
  const cartePreziose = preziose.caricamento ? null : (preziose.dati?.carte ?? []);

  return (
    <main className="mx-auto w-full max-w-7xl">
      <div className="entra mb-6 flex flex-wrap items-end justify-between gap-6">
        <div className="min-w-0">
          <div className="mb-3">
            <Adesivo tono="pesca" inclinazione={-3} mano>
              dati di esempio
            </Adesivo>
          </div>
          <h1 className="titolo whitespace-nowrap text-[clamp(2.2rem,6.4vw,6rem)] uppercase">
            La tua{" "}
            <span className="relative inline-block">
              collezione
              <svg
                viewBox="0 0 300 20"
                preserveAspectRatio="none"
                className="absolute -bottom-2 left-0 h-4 w-full text-brand"
                aria-hidden
              >
                <path
                  className="disegna"
                  pathLength={1}
                  d="M3 14 C 60 4, 120 18, 180 9 S 270 6, 297 12"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={6}
                  strokeLinecap="round"
                />
              </svg>
            </span>
          </h1>
        </div>
        <Bottone disabled title="Arriva con il registro acquisti">
          <IconaPiu /> Aggiungi carta
          <span className="rounded-full bg-superficie-3 px-1.5 py-0.5 text-[10px]">presto</span>
        </Bottone>
      </div>

      <div className="entra mb-6" style={ordine(1)}>
        <MercatoTicker carte={cartePreziose} />
      </div>

      {/* Griglia Bento: 4 colonne su PC, 2 su tablet, 1 su telefono. */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="entra" style={ordine(2)}>
          <Kpi
            tono="brand"
            etichetta="Valore totale"
            valore={VALORE_ATTUALE}
            formatta={soldi}
            sotto={<span className="font-bold">↗ 27% negli ultimi 30 giorni</span>}
            adesivo={
              <Adesivo tono="nero" inclinazione={8} mano>
                in salita!
              </Adesivo>
            }
          />
        </div>
        <div className="entra" style={ordine(3)}>
          <Kpi
            tono="viola"
            etichetta="Costo di acquisto"
            valore={COSTO}
            formatta={soldi}
            sotto={<span className="opacity-75">42 carte · 3 box</span>}
          />
        </div>
        <div className="entra" style={ordine(4)}>
          <Kpi
            tono="rosa"
            etichetta="P&L latente"
            valore={latente}
            formatta={(n) => `+${soldi(n)}`}
            sotto={<span className="font-bold">↗ {((latente / COSTO) * 100).toFixed(1)}%</span>}
          />
        </div>
        <div className="entra" style={ordine(5)}>
          <Kpi
            etichetta="Netto se vendi tutto"
            valore={VALORE_ATTUALE * 0.88 - 45}
            formatta={soldi}
            sotto={<span className="text-tenue">−12% commissioni, −{soldi(45)} spedizioni</span>}
          />
        </div>

        <Pannello
          titolo="Andamento del valore"
          className="entra sm:col-span-2 lg:col-span-3"
          style={ordine(6)}
          azione={
            <div className="flex rounded-full bg-superficie-2 p-1">
              {(Object.keys(PERIODI) as Periodo[]).map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => setPeriodo(p)}
                  className={classi(
                    "rounded-full px-3 py-1 text-xs font-bold transition",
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
              <Contatore valore={VALORE_ATTUALE} formatta={soldi} />
            </span>
            <Variazione key={periodo} percento={variazionePeriodo} className="entra" />
          </div>
          {/* La chiave fa ripartire l'animazione della linea quando cambi periodo. */}
          <GraficoValore key={periodo} valori={serie} />
          <div className="mt-2 flex justify-between text-[11px] text-spento">
            {date.map((d, i) => (
              <span key={i}>{d}</span>
            ))}
          </div>
        </Pannello>

        <Pannello titolo="Per set" className="entra sm:col-span-2 lg:col-span-1" style={ordine(7)}>
          <div className="relative flex justify-center">
            <Anello parti={PER_SET} acceso={setAcceso} onAcceso={setSetAcceso} />
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
              <span className="cifre titolo text-3xl">
                {setMostrato ? `${Math.round((setMostrato.valore / totaleSet) * 100)}%` : "4"}
              </span>
              <span className="max-w-20 truncate text-[11px] text-tenue">
                {setMostrato ? setMostrato.set.split(" ")[0] : "set"}
              </span>
            </div>
          </div>
          <ul className="mt-5 space-y-1 text-sm">
            {PER_SET.map((p, i) => (
              <li
                key={p.set}
                className={classi(
                  "flex cursor-default items-center gap-2 rounded-lg px-1.5 py-1 transition",
                  setAcceso === i && "bg-superficie-2",
                )}
                onPointerEnter={() => setSetAcceso(i)}
                onPointerLeave={() => setSetAcceso(null)}
              >
                <span className="h-3 w-3 rounded-[4px]" style={{ background: p.colore }} />
                <span className="flex-1 truncate text-tenue">{p.set}</span>
                <span className="cifre font-bold">{Math.round((p.valore / totaleSet) * 100)}%</span>
              </li>
            ))}
          </ul>
        </Pannello>

        <Pannello
          titolo="Le più preziose"
          className="entra sm:col-span-2 lg:row-span-2"
          style={ordine(8)}
          azione={
            <Link
              href="/carte"
              className="inline-flex items-center gap-1 text-xs font-semibold text-tenue transition hover:text-testo"
            >
              Vedi tutte <IconaFreccia className="h-3.5 w-3.5" />
            </Link>
          }
        >
          <Preziose carte={cartePreziose} />
        </Pannello>

        <Pannello tono="pesca" titolo="Realizzato" className="entra" style={ordine(9)}>
          <div className="cifre titolo text-4xl">
            +<Contatore valore={184.5} formatta={soldi} />
          </div>
          <p className="mt-1 text-xs opacity-70">6 vendite quest&apos;anno, al netto di tutto.</p>
          <div className="mt-4 space-y-1.5 border-t-2 border-dashed border-black/15 pt-3 text-sm font-semibold">
            <div className="flex justify-between">
              <span>Vinted</span>
              <span className="cifre">{soldi(112)}</span>
            </div>
            <div className="flex justify-between">
              <span>eBay</span>
              <span className="cifre">{soldi(72.5)}</span>
            </div>
          </div>
        </Pannello>

        <Pannello tono="cielo" titolo="Wishlist" className="entra flex flex-col" style={ordine(10)}>
          <div className="flex items-end gap-3">
            <span className="titolo text-6xl">2</span>
            <span className="pb-1.5 text-sm font-semibold leading-tight">
              carte sotto il tuo
              <br />
              prezzo target
            </span>
          </div>
          <span className="mt-auto pt-4 font-pennarello text-base">presto qui →</span>
        </Pannello>

        <Pannello titolo="Attività recente" className="entra sm:col-span-2" style={ordine(11)}>
          <ul className="space-y-1">
            {ATTIVITA.map((m, i) => {
              const stile = STILE_MOVIMENTO[m.tipo];
              return (
                <li
                  key={i}
                  className="flex items-center gap-3 rounded-xl px-1 py-1.5 transition hover:bg-superficie-2"
                >
                  <span
                    className={classi(
                      "flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-sm font-black",
                      stile.classe,
                    )}
                  >
                    {stile.simbolo}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-bold">{m.cosa}</div>
                    <div className="truncate text-[11px] text-tenue">{m.dettaglio}</div>
                  </div>
                  <div className="text-right">
                    {m.importo !== null && (
                      <div
                        className={classi(
                          "cifre text-sm font-bold",
                          m.importo > 0 ? "text-su" : "text-testo",
                        )}
                      >
                        {m.importo > 0 ? "+" : "−"}
                        {soldi(Math.abs(m.importo))}
                      </div>
                    )}
                    <div className="text-[11px] text-spento">{m.quando}</div>
                  </div>
                </li>
              );
            })}
          </ul>
        </Pannello>

        <Pannello
          titolo="In vetrina · Secret Rare"
          className="entra sm:col-span-2 lg:col-span-4"
          style={ordine(12)}
          azione={
            <Link
              href="/carte"
              className="inline-flex items-center gap-1 text-xs font-semibold text-tenue transition hover:text-testo"
            >
              Tutto il catalogo <IconaFreccia className="h-3.5 w-3.5" />
            </Link>
          }
        >
          {vetrina.caricamento ? (
            <Segnaposto className="h-96" />
          ) : vetrina.dati && vetrina.dati.carte.length > 0 ? (
            <Vetrina carte={vetrina.dati.carte} />
          ) : (
            <p className="text-sm text-tenue">Nessuna carta da mostrare: il backend è acceso?</p>
          )}
        </Pannello>
      </div>
    </main>
  );
}
