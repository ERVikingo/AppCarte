"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { type CSSProperties, Suspense, useState } from "react";
import { ImmagineProdotto } from "@/components/articolo";
import { CartaOlografica } from "@/components/CartaOlografica";
import { IconaEsterno, IconaIndietro } from "@/components/icone";
import { AggiungiAlPortafoglio } from "@/components/portafoglio";
import { PulsanteWishlist } from "@/components/wishlist";
import {
  Adesivo,
  Avviso,
  BadgeConfidenza,
  ImmagineCarta,
  type Confidenza,
  Contatore,
  Etichetta,
  Pannello,
  Segnaposto,
  TagCondizione,
  TagLingua,
  classi,
} from "@/components/ui";
import {
  ABBINAMENTI,
  type AnnuncioVinted,
  type CartaDettaglio,
  type DettaglioVinted,
  type ListaCarte,
  type PrezzoGradata,
  type PrezzoRiga,
  type PuntoStorico,
  MOTIVI_SCARTO,
  dataOra,
  differenza,
  etichettaLingua,
  immagine,
} from "@/lib/api";
import { TIPI_SIGILLATO } from "@/lib/portafoglio";
import { useSoldi } from "@/lib/preferenze";
import { useDati } from "@/lib/useDati";

const COLORI = [
  "var(--brand-testo)",
  "var(--viola)",
  "var(--rosa)",
  "var(--cielo)",
  "var(--pesca)",
];

// Provvisorio: il motore di stima (card Trello "Intervallo di confidenza") deciderà le soglie vere.
const COMMISSIONI = 0.12;
function confidenzaDa(nOfferte: number): Confidenza {
  if (nOfferte >= 10) return "alta";
  if (nOfferte >= 4) return "media";
  return "bassa";
}

// Finché non c'è lo scarto degli outlier, un massimo oltre 3 volte la mediana esce dalla barra.
const FUORI_SCALA = 3;

const ORDINE_CONDIZIONI = ["NM", "EX", "GD", "LP"];

/** Per ogni lingua, la riga Near Mint con più offerte. */
function righeNm(prezzi: PrezzoRiga[]): PrezzoRiga[] {
  const migliori = new Map<string, PrezzoRiga>();
  for (const p of prezzi) {
    const attuale = migliori.get(p.lingua);
    if (p.condizione === "NM" && (!attuale || p.n_offerte > attuale.n_offerte)) {
      migliori.set(p.lingua, p);
    }
  }
  return [...migliori.values()].sort((a, b) => b.n_offerte - a.n_offerte);
}

/** Grafico ad area del prezzo Near Mint nel tempo, una linea per lingua. */
function Grafico({ punti, lingua }: { punti: PuntoStorico[]; lingua: string | undefined }) {
  const euro = useSoldi();
  const lingue = [...new Set(punti.map((p) => p.lingua))];
  const giorni = [...new Set(punti.map((p) => p.data))].sort();
  const larghezza = 640;
  const altezza = 200;
  const margine = 14;
  const massimo = Math.max(...punti.map((p) => p.valore));
  const x = (giorno: string) =>
    giorni.length === 1
      ? larghezza / 2
      : margine + (giorni.indexOf(giorno) / (giorni.length - 1)) * (larghezza - margine * 2);
  const y = (valore: number) =>
    altezza - margine - (valore / (massimo || 1)) * (altezza - margine * 2);

  return (
    <div>
      <div className="mb-3 flex flex-wrap gap-3 text-xs">
        {lingue.map((l, i) => (
          <span
            key={l}
            className={classi(
              "flex items-center gap-1.5",
              l === lingua ? "font-bold text-testo" : "text-tenue",
            )}
          >
            <span
              className="h-2.5 w-2.5 rounded-full"
              style={{ background: COLORI[i % COLORI.length] }}
            />
            {etichettaLingua(l)}
          </span>
        ))}
        <span className="ml-auto text-spento">max {euro(massimo)}</span>
      </div>
      <svg viewBox={`0 0 ${larghezza} ${altezza}`} className="h-52 w-full" aria-hidden>
        <defs>
          <linearGradient id="area-carta" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="var(--brand-testo)" stopOpacity="0.4" />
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
          />
        ))}
        {lingue.map((l, i) => {
          const serie = punti.filter((p) => p.lingua === l);
          const colore = COLORI[i % COLORI.length];
          const linea = serie.map((p) => `${x(p.data)},${y(p.valore)}`).join(" ");
          const scelta = l === lingua;
          return (
            <g key={l} opacity={lingua && !scelta ? 0.35 : 1}>
              {scelta && serie.length > 1 && (
                <polygon
                  points={`${x(serie[0].data)},${altezza} ${linea} ${x(serie[serie.length - 1].data)},${altezza}`}
                  fill="url(#area-carta)"
                  className="appare"
                />
              )}
              <polyline
                className="disegna"
                pathLength={1}
                fill="none"
                stroke={colore}
                strokeWidth={scelta ? 3 : 2}
                strokeLinejoin="round"
                points={linea}
              />
              {serie.map((p) => (
                <circle
                  key={p.data}
                  cx={x(p.data)}
                  cy={y(p.valore)}
                  r={scelta ? 6 : 4}
                  fill={colore}
                  stroke="var(--superficie)"
                  strokeWidth={2}
                />
              ))}
            </g>
          );
        })}
      </svg>
      <div className="mt-1 flex justify-between text-[11px] text-spento">
        <span>{giorni[0]}</span>
        {giorni.length > 1 && <span>{giorni[giorni.length - 1]}</span>}
      </div>
    </div>
  );
}

/** Un numero piccolo sotto il prezzo: neutro, il colore resta al prezzo grande. */
function Riquadro({
  titolo,
  sotto,
  children,
}: {
  titolo: string;
  sotto: string;
  children: React.ReactNode;
}) {
  return (
    <div className="min-w-0 rounded-2xl border border-linea bg-superficie p-3 sm:p-4">
      <div className="text-[11px] font-semibold uppercase tracking-wider text-tenue">{titolo}</div>
      <div className="cifre titolo mt-2 whitespace-nowrap text-xl sm:text-2xl">{children}</div>
      <div className="mt-1 text-[11px] text-spento">{sotto}</div>
    </div>
  );
}

/** In alto a destra: nome, lingue, prezzo grande e i riquadri con i numeri. */
function Intestazione({
  carta,
  righe,
  riga,
  onLingua,
}: {
  carta: CartaDettaglio;
  righe: PrezzoRiga[];
  riga: PrezzoRiga | undefined;
  onLingua: (lingua: string) => void;
}) {
  const euro = useSoldi();
  const vinted = carta.vinted?.riassunto;
  return (
    <div className="flex flex-col gap-5">
      <div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="rounded-md bg-superficie-3 px-2 py-0.5 font-mono font-bold">
            {carta.tipo !== "carta"
              ? (TIPI_SIGILLATO[carta.tipo] ?? carta.tipo)
              : carta.codice || "senza codice"}
          </span>
          <span className="text-tenue">{carta.set.nome}</span>
        </div>
        <h1 className="entra titolo mt-3 break-words text-5xl uppercase sm:text-7xl">
          {carta.nome}
        </h1>
      </div>

      {righe.length === 0 || !riga ? (
        <Avviso>Nessuna offerta Near Mint su CardTrader per questa carta.</Avviso>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <span className="mr-1 text-xs font-semibold uppercase tracking-[0.12em] text-tenue">
              Lingua
            </span>
            {righe.map((r) => (
              <button
                key={r.lingua}
                type="button"
                onClick={() => onLingua(r.lingua)}
                className={classi(
                  "rounded-full border-2 px-3.5 py-1 font-mono text-xs font-bold transition pointer-coarse:px-4 pointer-coarse:py-2",
                  r === riga
                    ? "-rotate-2 border-brand bg-brand text-su-brand"
                    : "border-linea text-tenue hover:border-tenue hover:text-testo",
                )}
              >
                {etichettaLingua(r.lingua)}
              </button>
            ))}
          </div>

          <div>
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-xs font-semibold uppercase tracking-[0.12em] text-tenue">
                Prezzo stimato · Near Mint
              </span>
              <BadgeConfidenza livello={confidenzaDa(riga.n_offerte)} />
            </div>
            {/* La chiave fa ripartire il contatore quando cambi lingua. */}
            <div className="cifre titolo mt-2 whitespace-nowrap text-[clamp(3.25rem,19vw,4.5rem)] text-brand-testo sm:text-8xl">
              <Contatore key={riga.lingua} valore={riga.valore} formatta={euro} durata={700} />
            </div>
            <div className="mt-2 text-sm text-tenue">
              {riga.n_offerte >= 3
                ? `mediana delle 3 offerte più basse su ${riga.n_offerte}`
                : riga.n_offerte === 1
                  ? "unica offerta"
                  : `da ${riga.n_offerte} offerte`}{" "}
              su CardTrader · {riga.data}
            </div>
            <div className="cifre mt-1 text-xs text-spento">
              Offerte da {euro(riga.minimo)} a {euro(riga.massimo)} · mediana {euro(riga.mediana)}
            </div>
          </div>

          <div className={classi("grid gap-2 sm:gap-3", vinted ? "grid-cols-3" : "grid-cols-2")}>
            <Riquadro titolo="Se vendi" sotto={`netto, −${COMMISSIONI * 100}%`}>
              {euro(riga.valore * (1 - COMMISSIONI))}
            </Riquadro>
            <Riquadro titolo="Offerte" sotto="su CardTrader">
              {riga.n_offerte}
            </Riquadro>
            {/* Solo se ci sono annunci (e mai per i giochi senza raccolta, come Pokémon). */}
            {vinted && (
              <Riquadro titolo="Vinted" sotto={`da · ${vinted.n_annunci} annunci`}>
                {euro(vinted.minimo)}
              </Riquadro>
            )}
          </div>
        </>
      )}

      <AggiungiAlPortafoglio
        cartaId={carta.id}
        accanto={
          <PulsanteWishlist
            cartaId={carta.id}
            nome={carta.nome}
            gioco={carta.gioco_codice}
            foilAParte={carta.foil_a_parte}
            prezzoNormale={riga?.valore ?? null}
            prezzoFoil={
              carta.foil.find((p) => p.lingua === riga?.lingua && p.condizione === "NM")?.valore ??
              null
            }
          />
        }
      />
    </div>
  );
}

/** Prezzi della lingua scelta divisi per condizione, come pillole da scorrere. */
function PerCondizione({ prezzi, lingua }: { prezzi: PrezzoRiga[]; lingua: string }) {
  const euro = useSoldi();
  const righe = prezzi
    .filter((p) => p.lingua === lingua)
    .sort(
      (a, b) =>
        ORDINE_CONDIZIONI.indexOf(a.condizione ?? "") -
        ORDINE_CONDIZIONI.indexOf(b.condizione ?? ""),
    );
  if (righe.length === 0) return null;
  return (
    <div className="grid grid-cols-2 gap-3">
      {righe.map((p) => (
        <div
          key={p.condizione_originale}
          className="rounded-2xl border border-linea bg-superficie-2 p-4"
        >
          <div className="flex items-center justify-between gap-2">
            <TagCondizione condizione={p.condizione} />
            <span className="text-[11px] text-spento">{p.n_offerte} off.</span>
          </div>
          <div className="cifre titolo mt-3 text-3xl">{euro(p.valore)}</div>
          <div className="mt-1 truncate text-[11px] text-tenue">
            {p.condizione_originale || "—"}
          </div>
        </div>
      ))}
    </div>
  );
}

function TabellaCardTrader({ prezzi }: { prezzi: PrezzoRiga[] }) {
  const euro = useSoldi();
  return (
    <div className="-mx-5 overflow-x-auto px-5">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-[11px] uppercase tracking-wider text-spento">
            {["Lingua", "Condizione", "CardTrader scrive", "Offerte", "Min", "Mediana", "Max"].map(
              (t, i) => (
                <th key={t} className={classi("pb-3 font-semibold", i >= 3 && "text-right")}>
                  {t}
                </th>
              ),
            )}
          </tr>
        </thead>
        <tbody className="cifre divide-y divide-linea">
          {prezzi.map((p) => (
            <tr key={`${p.lingua}-${p.condizione_originale}`}>
              <td className="py-2.5">
                <TagLingua lingua={etichettaLingua(p.lingua)} />
              </td>
              <td className="py-2.5">
                <TagCondizione condizione={p.condizione} />
              </td>
              <td className="py-2.5 text-tenue">{p.condizione_originale || "—"}</td>
              <td className="py-2.5 text-right text-tenue">{p.n_offerte}</td>
              <td className="py-2.5 text-right">{euro(p.minimo)}</td>
              <td className="py-2.5 text-right font-bold">{euro(p.mediana)}</td>
              <td
                className={classi(
                  "py-2.5 text-right",
                  p.massimo > p.mediana * FUORI_SCALA && "text-giu",
                )}
              >
                {euro(p.massimo)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Per ogni lingua: valore Near Mint di CardTrader a fianco della mediana degli annunci Vinted
 * ed eBay. Lo scarto è quello di Vinted (il mercato più ampio); eBay si mostra accanto. */
function Confronto({ carta }: { carta: CartaDettaglio }) {
  const euro = useSoldi();
  const cardtrader = new Map(righeNm(carta.prezzi).map((r) => [r.lingua, r]));
  const mediane = (d: DettaglioVinted | null) =>
    new Map((d?.per_lingua ?? []).filter((l) => l.lingua).map((l) => [l.lingua, l]));
  const perLingua = mediane(carta.vinted);
  const perLinguaEbay = mediane(carta.ebay);
  const lingue = [
    ...new Set([...cardtrader.keys(), ...perLingua.keys(), ...perLinguaEbay.keys()]),
  ] as string[];
  if (lingue.length === 0) return null;

  return (
    <Pannello titolo="CardTrader, Vinted ed eBay">
      <ul className="space-y-3">
        {lingue.map((lingua) => {
          const ct = cardtrader.get(lingua);
          const v = perLingua.get(lingua);
          const e = perLinguaEbay.get(lingua);
          const scarto = ct && v ? differenza(v.mediana, ct.valore) : null;
          return (
            <li key={lingua} className="flex items-center gap-3 text-sm">
              <TagLingua lingua={etichettaLingua(lingua)} />
              <div className="cifre grid min-w-0 flex-1 grid-cols-3 gap-2">
                {(
                  [
                    ["CT", "text-tenue", ct ? euro(ct.valore) : "—"],
                    ["Vinted", "text-vinted", v ? euro(v.mediana) : "—"],
                    ["eBay", "text-tenue", e ? euro(e.mediana) : "—"],
                  ] as const
                ).map(([nome, colore, prezzo]) => (
                  <div key={nome} className="min-w-0">
                    <div className={classi("text-[11px] font-semibold", colore)}>{nome}</div>
                    <div className="whitespace-nowrap font-bold">{prezzo}</div>
                  </div>
                ))}
              </div>
              {/* Sempre larga uguale, così le colonne dei prezzi restano allineate. */}
              <span className="flex w-14 shrink-0 justify-end">
                {scarto && (
                  <Etichetta tono={scarto.startsWith("-") ? "su" : "giu"}>{scarto}</Etichetta>
                )}
              </span>
            </li>
          );
        })}
      </ul>
      <p className="mt-4 text-[11px] text-spento">
        CardTrader: valore Near Mint. Vinted ed eBay: mediana degli annunci in vendita. Verde: su
        Vinted costa meno che su CardTrader.
      </p>
    </Pannello>
  );
}

const TONO_ABBINAMENTO: Record<string, "su" | "avviso" | "neutro" | "giu"> = {
  unica: "su",
  indizi: "su",
  presunta: "avviso",
  dedotta: "avviso",
  ambiguo: "neutro",
  prezzo_anomalo: "giu",
  fuori_gruppo: "giu",
  nome_diverso: "giu",
};

function ListaAnnunci({
  annunci,
  piattaforma,
  tenue,
}: {
  annunci: AnnuncioVinted[];
  piattaforma: Piattaforma;
  tenue?: boolean;
}) {
  const euro = useSoldi();
  return (
    <ul className="mt-4 divide-y divide-linea">
      {annunci.map((a, i) => {
        const abbinamento = a.abbinamento ? ABBINAMENTI[a.abbinamento] : undefined;
        return (
          <li
            key={a.url}
            className="entra flex items-center gap-3 py-3"
            style={{ "--ordine": Math.min(i, 8) } as CSSProperties}
          >
            <div className="w-[5.25rem] shrink-0 sm:w-24">
              <div
                className={classi(
                  "cifre titolo whitespace-nowrap text-xl sm:text-2xl",
                  tenue && "text-tenue",
                )}
              >
                {euro(a.prezzo)}
              </div>
              {a.spedizione !== null && (
                <div className="cifre text-[11px] text-tenue">
                  {a.spedizione > 0 ? `+ ${euro(a.spedizione)} sped.` : "sped. gratis"}
                </div>
              )}
            </div>
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm">{a.titolo}</div>
              <div className="mt-1 flex flex-wrap items-center gap-1.5">
                {abbinamento && a.abbinamento && (
                  <span title={abbinamento.spiegazione}>
                    <Etichetta tono={TONO_ABBINAMENTO[a.abbinamento] ?? "neutro"}>
                      {abbinamento.testo}
                    </Etichetta>
                  </span>
                )}
                {a.nome_nel_titolo === "altro" && (
                  <span title="Il titolo nomina un altro personaggio e non questa carta: controlla la foto.">
                    <Etichetta tono="giu">altro personaggio?</Etichetta>
                  </span>
                )}
                {a.lingua && <TagLingua lingua={etichettaLingua(a.lingua)} />}
                {a.condizione && <Etichetta>{a.condizione}</Etichetta>}
                {a.data && (
                  <span className="text-[11px] text-spento">
                    dal {new Date(a.data).toLocaleDateString("it-IT")}
                  </span>
                )}
                {a.indizi.map((indizio) => (
                  <Etichetta key={indizio} tono="vinted">
                    {indizio}
                  </Etichetta>
                ))}
              </div>
            </div>
            <a
              href={a.url}
              target="_blank"
              rel="noopener noreferrer"
              className={classi(
                "flex h-11 w-11 shrink-0 items-center justify-center rounded-full border border-linea text-tenue transition hover:-rotate-12",
                PIATTAFORME[piattaforma].pulsante,
              )}
              aria-label={`Apri su ${PIATTAFORME[piattaforma].nome}`}
            >
              <IconaEsterno className="h-4 w-4" />
            </a>
          </li>
        );
      })}
    </ul>
  );
}

type Piattaforma = "vinted" | "ebay";

const PIATTAFORME: Record<
  Piattaforma,
  {
    nome: string;
    tono: "vinted" | "neutro";
    pulsante: string;
    /** Dorso della carta coperta: fondo e cornice nei colori del marchio. */
    dorso: string;
    vuoto: string;
  }
> = {
  vinted: {
    nome: "Vinted.it",
    tono: "vinted",
    pulsante: "hover:border-vinted hover:bg-vinted hover:text-white",
    dorso: "bg-[#09b1ba] border-[#077f86] text-white",
    vuoto: "Il pilota legge un set alla volta e solo le pagine più recenti del catalogo.",
  },
  ebay: {
    nome: "eBay.it",
    tono: "neutro",
    pulsante: "hover:border-brand hover:bg-brand hover:text-su-brand",
    dorso: "bg-[#fbfaf6] border-[#d9d4c7] text-[#111111]",
    vuoto:
      "La raccolta eBay cerca un codice alla volta, entro il limite di chiamate del giorno. Sono annunci in vendita: le vendite concluse di eBay non sono disponibili.",
  },
};

function SezioneAnnunci({
  vinted,
  piattaforma,
}: {
  vinted: DettaglioVinted;
  piattaforma: Piattaforma;
}) {
  const info = PIATTAFORME[piattaforma];
  const euro = useSoldi();
  const r = vinted.riassunto;
  const scartati = Object.entries(vinted.scartati);
  const esclusi = [
    ...(vinted.n_altre_stampe > 0 ? [`${vinted.n_altre_stampe} di altre stampe`] : []),
    ...scartati.map(([motivo, n]) => `${n} ${MOTIVI_SCARTO[motivo] ?? motivo}`),
  ];
  return (
    <Pannello
      titolo={
        <span className="flex items-center gap-2">
          In vendita su {info.nome}
          <span className="font-mono normal-case tracking-normal">{vinted.codice}</span>
        </span>
      }
      azione={<Etichetta tono={info.tono}>prezzi richiesti</Etichetta>}
    >
      {!r ? (
        <Avviso>
          Nessun annuncio abbinato a questa stampa
          {vinted.ultima_passata
            ? ` (ultima passata: ${dataOra(vinted.ultima_passata)})`
            : ""}. {info.vuoto}
        </Avviso>
      ) : (
        <>
          <div className="cifre grid grid-cols-2 gap-2 sm:grid-cols-4">
            {[
              ["Annunci", String(r.n_annunci)],
              ["Più economico", euro(r.minimo)],
              ["Mediana", euro(r.mediana)],
              ["Più caro", euro(r.massimo)],
            ].map(([etichetta, valore]) => (
              <div key={etichetta} className="rounded-2xl bg-superficie-2 p-3">
                <div className="text-[11px] uppercase tracking-wider text-tenue">{etichetta}</div>
                <div className="titolo mt-1.5 text-2xl">{valore}</div>
              </div>
            ))}
          </div>
          <ListaAnnunci annunci={vinted.annunci} piattaforma={piattaforma} />
        </>
      )}

      <p className="mt-3 text-[11px] text-spento">
        Solo gli annunci abbinati a questa stampa (codice e versione).{" "}
        {esclusi.length > 0 && `Esclusi con lo stesso codice: ${esclusi.join(", ")}. `}
        {r &&
          vinted.n_annunci_mostrati < r.n_annunci &&
          `Mostrati i ${vinted.n_annunci_mostrati} più economici su ${r.n_annunci}. `}
        {r && vinted.ultima_passata && `Ultima passata: ${dataOra(vinted.ultima_passata)}.`}
      </p>

      {vinted.n_incerti > 0 && (
        <details className="mt-4 rounded-2xl bg-superficie-2 p-4">
          <summary className="cursor-pointer py-1 text-sm font-semibold">
            Altri {vinted.n_incerti} annunci con il codice {vinted.codice}: stampa non determinata
          </summary>
          <p className="mt-1 text-[11px] text-spento">
            Potrebbero essere questa stampa o un&apos;altra (Alternate Art, ristampe, promo…). Non
            entrano nei prezzi qui sopra né nel confronto con CardTrader.
          </p>
          <ListaAnnunci annunci={vinted.incerti} piattaforma={piattaforma} tenue />
        </details>
      )}
    </Pannello>
  );
}

const LETTERE_EBAY = [
  ["e", "#e53238"],
  ["b", "#0064d2"],
  ["a", "#f5af02"],
  ["y", "#86b817"],
] as const;

/** Il nome della piattaforma nei colori del suo marchio. `suColore`: Vinted bianco sul verde. */
function Marchio({
  piattaforma,
  suColore,
  className,
}: {
  piattaforma: Piattaforma;
  suColore?: boolean;
  className?: string;
}) {
  const base = classi("inline-block font-display font-extrabold leading-none", className);
  if (piattaforma === "ebay") {
    return (
      <span aria-hidden className={classi(base, "tracking-[-0.07em]")}>
        {LETTERE_EBAY.map(([lettera, colore]) => (
          <span key={lettera} style={{ color: colore }}>
            {lettera}
          </span>
        ))}
      </span>
    );
  }
  return (
    <span
      aria-hidden
      className={classi(base, "tracking-[-0.05em]", suColore ? "text-white" : "text-[#09b1ba]")}
    >
      Vinted
    </span>
  );
}

/**
 * Una piattaforma come carta coperta: sul dorso il marchio, toccandola si gira e sul fronte
 * compaiono i numeri. Il pannello con gli annunci si apre sotto il mazzo.
 */
function CartaPiattaforma({
  piattaforma,
  dettaglio,
  aperta,
  ordine,
  onGira,
}: {
  piattaforma: Piattaforma;
  dettaglio: DettaglioVinted;
  aperta: boolean;
  ordine: number;
  onGira: () => void;
}) {
  const euro = useSoldi();
  const info = PIATTAFORME[piattaforma];
  const r = dettaglio.riassunto;
  return (
    <button
      type="button"
      onClick={onGira}
      aria-expanded={aperta}
      aria-label={`${aperta ? "Chiudi" : "Apri"} gli annunci di ${info.nome}`}
      className="entra group w-32 shrink-0 rounded-[1.1rem] perspective-[900px] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-brand sm:w-36"
      style={{ "--ordine": ordine } as CSSProperties}
    >
      <div
        className={classi(
          "relative aspect-[5/7] transition-transform duration-700 ease-[cubic-bezier(0.2,0.8,0.2,1)] transform-3d motion-reduce:transition-none",
          aperta
            ? "-translate-y-2 rotate-y-180"
            : "group-hover:-translate-y-1.5 group-hover:-rotate-3 group-hover:rotate-y-12",
        )}
      >
        {/* Dorso: il marchio, una cornice come sul retro delle carte e un riflesso al passaggio. */}
        <div
          className={classi(
            "absolute inset-0 flex items-center justify-center overflow-hidden rounded-[1.1rem] border-4 shadow-[0_18px_30px_-16px_rgb(0_0_0/0.8)] backface-hidden",
            info.dorso,
          )}
        >
          <div className="absolute inset-2 rounded-[0.7rem] border border-current opacity-25" />
          <div className="absolute inset-0 bg-[repeating-linear-gradient(135deg,currentColor_0_6px,transparent_6px_14px)] opacity-[0.07]" />
          <Marchio piattaforma={piattaforma} suColore className="relative -rotate-6 text-4xl" />
          <span className="cifre absolute right-2 top-2 rounded-full bg-black/55 px-2 py-0.5 text-[11px] font-semibold text-white">
            {r?.n_annunci ?? 0}
          </span>
          <div className="absolute inset-0 -translate-x-full bg-[linear-gradient(115deg,transparent_35%,rgb(255_255_255/0.45)_50%,transparent_65%)] transition-transform duration-700 group-hover:translate-x-full motion-reduce:hidden" />
        </div>

        {/* Fronte: i numeri della piattaforma. */}
        <div className="absolute inset-0 flex rotate-y-180 flex-col rounded-[1.1rem] border-2 border-brand bg-superficie-2 p-3 text-left shadow-[0_18px_30px_-16px_rgb(0_0_0/0.8)] backface-hidden">
          <Marchio piattaforma={piattaforma} className="text-xl" />
          {r ? (
            <div className="cifre mt-auto space-y-1.5">
              <div>
                <div className="text-[10px] uppercase tracking-wider text-tenue">da</div>
                <div className="titolo text-2xl">{euro(r.minimo)}</div>
              </div>
              <div>
                <div className="text-[10px] uppercase tracking-wider text-tenue">mediana</div>
                <div className="titolo text-lg">{euro(r.mediana)}</div>
              </div>
            </div>
          ) : (
            <div className="mt-auto text-xs text-tenue">Nessun annuncio per questa stampa</div>
          )}
        </div>
      </div>
      <div className="mt-3 text-center text-xs text-tenue">
        {r ? `${r.n_annunci} ${r.n_annunci === 1 ? "annuncio" : "annunci"}` : "nessun annuncio"}
      </div>
    </button>
  );
}

/** Gli annunci di Vinted ed eBay come un mazzo: una carta per piattaforma, una aperta alla volta. */
function MazzoAnnunci({ carta }: { carta: CartaDettaglio }) {
  const [aperta, setAperta] = useState<Piattaforma | null>(null);
  const piattaforme = (["vinted", "ebay"] as const).filter((p) => carta[p]);
  const dettaglio = aperta ? carta[aperta] : null;
  return (
    // grid-cols-1 = minmax(0, 1fr): i titoli lunghi non allargano la colonna oltre la griglia
    <div className="grid min-w-0 grid-cols-1 gap-5">
      <div className="flex flex-wrap items-center gap-5">
        {piattaforme.map((p, i) => (
          <CartaPiattaforma
            key={p}
            piattaforma={p}
            dettaglio={carta[p]!}
            aperta={aperta === p}
            ordine={i}
            onGira={() => setAperta(aperta === p ? null : p)}
          />
        ))}
        <div className="max-w-56 text-sm text-tenue">
          <div className="font-semibold text-testo">Annunci in vendita</div>
          {aperta
            ? "Tocca di nuovo la carta per richiuderla."
            : "Gira una carta per vedere gli annunci di questa stampa."}
        </div>
      </div>
      {aperta && dettaglio && (
        // key: cambiando carta il pannello si richiude e si riapre con l'animazione.
        <div key={aperta} className="distribuisci">
          <SezioneAnnunci vinted={dettaglio} piattaforma={aperta} />
        </div>
      )}
    </div>
  );
}

/** Al primo giorno lo storico è un punto solo: invece del grafico, si spiega cosa arriverà. */
function StoricoInPartenza({
  punti,
  lingua,
}: {
  punti: PuntoStorico[];
  lingua: string | undefined;
}) {
  const euro = useSoldi();
  const lingue = [...new Set(punti.map((p) => p.lingua))];
  return (
    <div className="flex h-full flex-col">
      <div className="relative flex h-40 items-center justify-center overflow-hidden rounded-2xl border border-dashed border-linea">
        <svg
          viewBox="0 0 400 100"
          preserveAspectRatio="none"
          className="absolute inset-0 h-full w-full"
        >
          <path
            d="M0 80 C 60 70, 90 85, 140 60 S 230 50, 270 40 S 350 30, 400 18"
            fill="none"
            stroke="var(--superficie-3)"
            strokeWidth={3}
            strokeDasharray="6 8"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />
        </svg>
        <div className="relative text-center">
          <Adesivo tono="cielo" inclinazione={-3} mano>
            giorno 1
          </Adesivo>
          <p className="mx-auto mt-3 max-w-64 text-xs text-tenue">
            Lo storico parte dal {punti[0].data}: il lunedì e il giovedì si aggiunge un punto e qui
            comparirà l&apos;andamento.
          </p>
        </div>
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        {lingue.map((l, i) => {
          const p = punti.find((x) => x.lingua === l);
          return (
            <span
              key={l}
              className={classi(
                "flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs",
                l === lingua ? "border-tenue text-testo" : "border-linea text-tenue",
              )}
            >
              <span
                className="h-2 w-2 rounded-full"
                style={{ background: COLORI[i % COLORI.length] }}
              />
              <b>{etichettaLingua(l)}</b>
              <span className="cifre">{p ? euro(p.valore) : "—"}</span>
            </span>
          );
        })}
      </div>
    </div>
  );
}

/** Le altre stampe con lo stesso codice (Alternate Art, promo, ristampe...), da scorrere. */
function AltreStampe({ carta }: { carta: CartaDettaglio }) {
  const euro = useSoldi();
  // OP01-120, OP09-004s, P-075: la parte prima delle lettere finali è il codice comune.
  const base = carta.codice.match(/^[A-Z0-9]+-\d+/)?.[0] ?? null;
  const { dati } = useDati<ListaCarte>(
    base ? `/api/carte?q=${encodeURIComponent(base)}&limite=24` : null,
  );
  const altre = (dati?.carte ?? []).filter((c) => c.id !== carta.id);
  if (!base || altre.length === 0) return null;
  return (
    <Pannello
      titolo={`Altre stampe di ${base} · ${altre.length}`}
      azione={<span className="text-[11px] text-spento">scorri →</span>}
    >
      <div className="-mx-5 flex snap-x scroll-px-5 gap-4 overflow-x-auto overscroll-x-contain px-5 pb-2">
        {altre.map((c, i) => {
          const prezzo = Object.entries(c.prezzi_nm).sort((a, b) => a[1] - b[1])[0];
          return (
            <Link
              key={c.id}
              href={`/carta/${c.id}`}
              className="entra group w-36 shrink-0 snap-start"
              style={{ "--ordine": i } as CSSProperties}
            >
              <ImmagineCarta
                src={immagine(c.immagine_url, "media")}
                alt={c.nome}
                className="aspect-[5/7] shadow-[0_14px_24px_-12px_rgb(0_0_0/0.7)] transition duration-300 group-hover:-translate-y-1 group-hover:-rotate-2"
              />
              <div className="mt-2.5 truncate text-xs font-bold">
                {c.versione || c.rarita || c.codice}
              </div>
              <div className="truncate text-[11px] text-tenue">{c.set.nome}</div>
              <div className="cifre titolo mt-1 text-xl">
                {prezzo ? euro(prezzo[1]) : "—"}
                {prezzo && (
                  <span className="ml-1 font-sans text-[10px] font-semibold text-spento">
                    {etichettaLingua(prezzo[0])}
                  </span>
                )}
              </div>
            </Link>
          );
        })}
      </div>
    </Pannello>
  );
}

/**
 * Prezzi delle carte gradate (società e voto), a parte da quelli delle carte raw: una PSA 10 vale
 * molte volte la stessa carta non gradata. Si leggono dalla descrizione delle offerte, quindi
 * mancano quelle in cui il venditore non scrive società e voto chiaramente.
 */
function PrezziGradate({ gradate, lingua }: { gradate: PrezzoGradata[]; lingua: string }) {
  const euro = useSoldi();
  const righe = gradate.filter((g) => g.lingua === lingua);
  if (righe.length === 0) return null;
  return (
    <Pannello titolo={`Carte gradate · ${etichettaLingua(lingua)}`} className="entra">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
        {righe.map((g) => (
          <div
            key={g.grading}
            className="rounded-2xl border border-linea bg-superficie-2 p-4"
            data-grading={g.grading}
          >
            <div className="flex items-center justify-between gap-2">
              <Etichetta tono="brand">{g.grading}</Etichetta>
              <span className="text-[11px] text-spento">{g.n_offerte} off.</span>
            </div>
            <div className="cifre titolo mt-3 text-3xl">{euro(g.valore)}</div>
            <div className="mt-1 text-[11px] text-tenue">
              {euro(g.minimo)} – {euro(g.massimo)}
            </div>
          </div>
        ))}
      </div>
      <p className="mt-4 text-[11px] text-spento">
        Prezzo di mercato (le 3 offerte più basse) per società e voto, separato dalle carte non
        gradate. Società e voto si leggono dalla descrizione dei venditori su CardTrader.
      </p>
    </Pannello>
  );
}

/** Prezzi della versione foil, a parte da quelli della normale: può costare anche il triplo. */
function PrezziFoil({ prezzi, lingua }: { prezzi: PrezzoRiga[]; lingua: string }) {
  const euro = useSoldi();
  const righe = prezzi.filter((p) => p.lingua === lingua && p.condizione);
  if (righe.length === 0) return null;
  return (
    <Pannello titolo={`Versione foil · ${etichettaLingua(lingua)}`} className="entra">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
        {righe.map((p) => (
          <div
            key={p.condizione_originale}
            className="rounded-2xl border border-linea bg-superficie-2 p-4"
          >
            <div className="flex items-center justify-between gap-2">
              <Etichetta tono="brand">{p.condizione}</Etichetta>
              <span className="text-[11px] text-spento">{p.n_offerte} off.</span>
            </div>
            <div className="cifre titolo mt-3 text-3xl">{euro(p.valore)}</div>
            <div className="mt-1 text-[11px] text-tenue">
              {euro(p.minimo)} – {euro(p.massimo)}
            </div>
          </div>
        ))}
      </div>
      <p className="mt-4 text-[11px] text-spento">
        Prezzo di mercato (le 3 offerte più basse) delle sole foil. I prezzi sopra sono della carta
        normale.
      </p>
    </Pannello>
  );
}

function Dettaglio({ carta }: { carta: CartaDettaglio }) {
  const righe = righeNm(carta.prezzi);
  const [scelta, setScelta] = useState<string | null>(null);
  const riga = righe.find((r) => r.lingua === scelta) ?? righe[0];
  const giorni = new Set(carta.storico_nm.map((p) => p.data));
  // "Per condizione" ha senso solo con almeno due condizioni da confrontare.
  const piuCondizioni =
    riga !== undefined && carta.prezzi.filter((p) => p.lingua === riga.lingua).length >= 2;

  return (
    <div className="flex flex-col gap-4">
      <section className="grid gap-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-10">
        {/* Il "palco" della carta: quadretti, alone colorato preso dall'immagine, adesivi. */}
        <div className="entra quadretti relative flex min-h-[26rem] items-center justify-center overflow-hidden rounded-[2rem] border border-linea bg-superficie px-6 py-12 sm:min-h-[30rem]">
          {carta.immagine_url && (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={carta.immagine_url}
              alt=""
              aria-hidden
              className="pointer-events-none absolute left-1/2 top-1/2 w-[85%] -translate-x-1/2 -translate-y-1/2 scale-110 opacity-80 blur-[70px] saturate-200"
            />
          )}
          <div className="relative w-[min(20rem,85%)]">
            {carta.tipo === "carta" ? (
              <CartaOlografica
                src={immagine(carta.immagine_url, "grande")}
                anteprima={carta.immagine_url}
                alt={carta.nome}
              />
            ) : (
              // Prodotto sigillato: immagine intera e ferma, senza effetto olografico.
              <ImmagineProdotto
                src={immagine(carta.immagine_url, "grande")}
                alt={carta.nome}
                className="aspect-square w-full bg-transparent shadow-[0_30px_60px_-15px_rgb(0_0_0/0.7)]"
              />
            )}
          </div>
          {carta.rarita && (
            <div className="absolute left-5 top-5">
              <Adesivo tono="brand" inclinazione={-8}>
                {carta.rarita}
              </Adesivo>
            </div>
          )}
          {carta.versione && carta.versione !== carta.rarita && (
            <div className="absolute bottom-6 right-5 max-w-[60%] text-right">
              <Adesivo tono="rosa" inclinazione={5} mano>
                {carta.versione}
              </Adesivo>
            </div>
          )}
          <div className="absolute bottom-5 left-5 font-mono text-[10px] text-spento">
            CT {carta.cardtrader_id ?? "—"} · CM {carta.cardmarket_ids[0] ?? "—"}
          </div>
        </div>

        <div className="lg:py-4">
          <Intestazione carta={carta} righe={righe} riga={riga} onLingua={setScelta} />
        </div>
      </section>

      <div
        className={classi(
          "entra grid gap-4",
          piuCondizioni && "lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]",
        )}
        style={{ "--ordine": 4 } as CSSProperties}
      >
        <Pannello titolo="Storico · Near Mint">
          {carta.storico_nm.length === 0 ? (
            <Avviso>Nessun dato Near Mint.</Avviso>
          ) : giorni.size < 2 ? (
            <StoricoInPartenza punti={carta.storico_nm} lingua={riga?.lingua} />
          ) : (
            <Grafico punti={carta.storico_nm} lingua={riga?.lingua} />
          )}
        </Pannello>

        {riga && piuCondizioni && (
          <Pannello
            titolo={`Per condizione · ${etichettaLingua(riga.lingua)}`}
            className="flex flex-col"
          >
            <PerCondizione prezzi={carta.prezzi} lingua={riga.lingua} />
            <p className="mt-auto pt-4 text-[11px] text-spento">
              Mediane CardTrader per lingua scelta. Cambia lingua in alto.
            </p>
          </Pannello>
        )}
      </div>

      {riga && <PrezziFoil prezzi={carta.foil} lingua={riga.lingua} />}

      {riga && <PrezziGradate gradate={carta.gradate} lingua={riga.lingua} />}

      {carta.tipo === "carta" && <AltreStampe carta={carta} />}

      {(carta.vinted || carta.ebay) && (
        <div
          className={classi(
            "grid grid-cols-1 items-start gap-4",
            (carta.vinted?.riassunto || carta.ebay?.riassunto) &&
              "lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]",
          )}
        >
          <MazzoAnnunci carta={carta} />
          {(carta.vinted?.riassunto || carta.ebay?.riassunto) && <Confronto carta={carta} />}
        </div>
      )}

      <details className="group rounded-pannello border border-linea bg-superficie p-5">
        <summary className="flex cursor-pointer list-none items-center justify-between text-xs font-semibold uppercase tracking-[0.12em] text-tenue">
          Tutte le offerte CardTrader{carta.prezzi[0] ? ` · ${carta.prezzi[0].data}` : ""}
          <span className="text-lg transition group-open:rotate-45">+</span>
        </summary>
        <div className="mt-4">
          {carta.prezzi.length === 0 ? (
            <Avviso>Nessuna offerta per questa carta.</Avviso>
          ) : (
            <TabellaCardTrader prezzi={carta.prezzi} />
          )}
        </div>
      </details>
    </div>
  );
}

export default function PaginaCarta() {
  // useParams() legge dati noti solo a richiesta: Next.js vuole che stia dentro <Suspense>.
  return (
    <Suspense fallback={<Segnaposto className="h-96" />}>
      <ContenutoCarta />
    </Suspense>
  );
}

function ContenutoCarta() {
  const { id } = useParams<{ id: string }>();
  const { dati, errore, caricamento } = useDati<CartaDettaglio>(`/api/carte/${id}`);

  return (
    <main className="mx-auto w-full max-w-6xl">
      <Link
        href="/carte"
        className="mb-5 inline-flex items-center gap-1.5 rounded-full border border-linea px-3 py-1.5 text-sm text-tenue transition hover:-rotate-2 hover:border-brand hover:text-testo pointer-coarse:px-4 pointer-coarse:py-2.5"
      >
        <IconaIndietro className="h-4 w-4" /> Catalogo
      </Link>
      {caricamento && (
        <div className="grid gap-8 lg:grid-cols-[5fr_7fr]">
          <Segnaposto className="h-[30rem] rounded-[2rem]" />
          <Segnaposto className="h-[30rem]" />
        </div>
      )}
      {errore && <Avviso tono="errore">{errore}. La carta esiste? Il backend è acceso?</Avviso>}
      {dati && <Dettaglio carta={dati} />}
    </main>
  );
}
