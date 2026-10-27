"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense } from "react";
import {
  ABBINAMENTI,
  type AnnuncioVinted,
  type CartaDettaglio,
  type DettaglioVinted,
  type PrezzoRiga,
  type PuntoStorico,
  MOTIVI_SCARTO,
  dataOra,
  differenza,
  etichettaLingua,
  euro,
} from "@/lib/api";
import { useDati } from "@/lib/useDati";

const COLORI = ["#4f46e5", "#dc2626", "#16a34a", "#9333ea", "#ea580c"];
const CELLA = "border border-slate-200 px-2.5 py-1.5";

function Sezione({
  titolo,
  nota,
  children,
}: {
  titolo: string;
  nota?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="mt-5 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <h2 className="text-lg font-bold text-slate-900">{titolo}</h2>
      {nota && <p className="mb-2 mt-0.5 text-xs text-slate-500">{nota}</p>}
      {children}
    </section>
  );
}

function Dato({ etichetta, valore }: { etichetta: string; valore: string }) {
  return (
    <div className="rounded border border-slate-200 bg-slate-50 px-3 py-2">
      <div className="text-xs text-slate-500">{etichetta}</div>
      <div className="text-lg font-bold text-slate-900">{valore}</div>
    </div>
  );
}

/** Linee del prezzo Near Mint nel tempo, una per lingua. Grezzo: serve solo a capire i dati. */
function Grafico({ punti }: { punti: PuntoStorico[] }) {
  const lingue = [...new Set(punti.map((p) => p.lingua))];
  const giorni = [...new Set(punti.map((p) => p.data))].sort();
  const larghezza = 520;
  const altezza = 180;
  const margine = 36;
  const massimo = Math.max(...punti.map((p) => p.mediana));
  const x = (giorno: string) =>
    giorni.length === 1
      ? larghezza / 2
      : margine + (giorni.indexOf(giorno) / (giorni.length - 1)) * (larghezza - margine * 2);
  const y = (valore: number) =>
    altezza - margine - (valore / (massimo || 1)) * (altezza - margine * 2);

  return (
    <svg
      width="100%"
      viewBox={`0 0 ${larghezza} ${altezza}`}
      className="max-w-xl rounded border border-slate-200 bg-white"
    >
      <text x={4} y={margine - 8} fontSize={11} fill="#475569">
        {euro(massimo)}
      </text>
      <text x={4} y={altezza - margine + 4} fontSize={11} fill="#475569">
        0
      </text>
      {lingue.map((lingua, i) => {
        const serie = punti.filter((p) => p.lingua === lingua);
        const colore = COLORI[i % COLORI.length];
        return (
          <g key={lingua}>
            <polyline
              fill="none"
              stroke={colore}
              strokeWidth={2}
              points={serie.map((p) => `${x(p.data)},${y(p.mediana)}`).join(" ")}
            />
            {serie.map((p) => (
              <circle key={p.data} cx={x(p.data)} cy={y(p.mediana)} r={4} fill={colore} />
            ))}
            <text x={larghezza - 60} y={16 + i * 14} fontSize={12} fill={colore}>
              ● {etichettaLingua(lingua)}
            </text>
          </g>
        );
      })}
      <text x={margine} y={altezza - 8} fontSize={11} fill="#475569">
        {giorni[0]}
      </text>
      {giorni.length > 1 && (
        <text x={larghezza - margine - 60} y={altezza - 8} fontSize={11} fill="#475569">
          {giorni[giorni.length - 1]}
        </text>
      )}
    </svg>
  );
}

function TabellaCardTrader({ prezzi }: { prezzi: PrezzoRiga[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="border-collapse text-sm">
        <thead>
          <tr className="bg-slate-100 text-left">
            {[
              "Lingua",
              "Condizione",
              "Come la scrive CardTrader",
              "Offerte",
              "Minimo",
              "Mediana",
              "Massimo",
            ].map((t) => (
              <th key={t} className={CELLA}>
                {t}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {prezzi.map((p) => (
            <tr key={`${p.lingua}-${p.condizione_originale}`}>
              <td className={`${CELLA} font-bold`}>{etichettaLingua(p.lingua)}</td>
              <td className={CELLA}>{p.condizione ?? "?"}</td>
              <td className={CELLA}>{p.condizione_originale || "—"}</td>
              <td className={`${CELLA} text-right`}>{p.n_offerte}</td>
              <td className={`${CELLA} text-right`}>{euro(p.minimo)}</td>
              <td className={`${CELLA} bg-indigo-50 text-right font-bold`}>{euro(p.mediana)}</td>
              <td className={`${CELLA} text-right`}>{euro(p.massimo)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Per ogni lingua: mediana Near Mint di CardTrader a fianco della mediana degli annunci Vinted. */
function Confronto({ carta, vinted }: { carta: CartaDettaglio; vinted: DettaglioVinted }) {
  const cardtrader = new Map<string, PrezzoRiga>();
  for (const p of carta.prezzi) {
    const attuale = cardtrader.get(p.lingua);
    if (p.condizione === "NM" && (!attuale || p.n_offerte > attuale.n_offerte)) {
      cardtrader.set(p.lingua, p);
    }
  }
  const perLingua = new Map(vinted.per_lingua.filter((l) => l.lingua).map((l) => [l.lingua, l]));
  const lingue = [...new Set([...cardtrader.keys(), ...perLingua.keys()])] as string[];
  if (lingue.length === 0) return null;

  return (
    <Sezione
      titolo="Confronto per lingua"
      nota="CardTrader: mediana delle offerte Near Mint. Vinted: mediana degli annunci abbinati a questa stampa con la lingua nel titolo."
    >
      <div className="overflow-x-auto">
        <table className="border-collapse text-sm">
          <thead>
            <tr className="bg-slate-100 text-left">
              {["Lingua", "CardTrader NM", "Vinted", "Vinted rispetto a CardTrader"].map((t) => (
                <th key={t} className={CELLA}>
                  {t}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {lingue.map((lingua) => {
              const ct = cardtrader.get(lingua);
              const v = perLingua.get(lingua);
              return (
                <tr key={lingua}>
                  <td className={`${CELLA} font-bold`}>{etichettaLingua(lingua)}</td>
                  <td className={`${CELLA} text-right`}>
                    {ct ? `${euro(ct.mediana)} (${ct.n_offerte} offerte)` : "—"}
                  </td>
                  <td className={`${CELLA} text-right`}>
                    {v ? `${euro(v.mediana)} (${v.n_annunci} annunci)` : "—"}
                  </td>
                  <td className={`${CELLA} text-right font-semibold`}>
                    {ct && v ? differenza(v.mediana, ct.mediana) : "—"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Sezione>
  );
}

const COLORE_ABBINAMENTO: Record<string, string> = {
  unica: "bg-emerald-100 text-emerald-800",
  indizi: "bg-emerald-100 text-emerald-800",
  presunta: "bg-amber-100 text-amber-800",
  ambiguo: "bg-slate-200 text-slate-700",
  prezzo_anomalo: "bg-red-100 text-red-800",
};

function TabellaAnnunci({
  annunci,
  prezzoTenue,
}: {
  annunci: AnnuncioVinted[];
  prezzoTenue?: boolean;
}) {
  return (
    <div className="mt-3 overflow-x-auto">
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr className="bg-slate-100 text-left">
            {["Prezzo", "Titolo", "Abbinamento", "Lingua", "Condizione (Vinted)", ""].map((t) => (
              <th key={t} className={CELLA}>
                {t}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {annunci.map((a) => {
            const abbinamento = a.abbinamento ? ABBINAMENTI[a.abbinamento] : undefined;
            return (
              <tr key={a.url}>
                <td
                  className={`${CELLA} whitespace-nowrap text-right font-bold ${prezzoTenue ? "text-slate-500" : "bg-teal-50"}`}
                >
                  {euro(a.prezzo)}
                </td>
                <td className={CELLA}>
                  {a.titolo}
                  {a.indizi.map((indizio) => (
                    <span
                      key={indizio}
                      className="ml-1.5 rounded-full bg-violet-100 px-2 py-0.5 text-xs text-violet-800"
                    >
                      {indizio}
                    </span>
                  ))}
                </td>
                <td className={`${CELLA} whitespace-nowrap`}>
                  {abbinamento && a.abbinamento ? (
                    <span
                      title={abbinamento.spiegazione}
                      className={`rounded-full px-2 py-0.5 text-xs ${COLORE_ABBINAMENTO[a.abbinamento] ?? ""}`}
                    >
                      {abbinamento.testo}
                    </span>
                  ) : (
                    <span className="text-slate-400">—</span>
                  )}
                </td>
                <td className={`${CELLA} whitespace-nowrap`}>
                  {a.lingua ? etichettaLingua(a.lingua) : <span className="text-slate-400">—</span>}
                </td>
                <td className={CELLA}>{a.condizione ?? "—"}</td>
                <td className={`${CELLA} whitespace-nowrap`}>
                  <a
                    href={a.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-indigo-700 underline"
                  >
                    apri su Vinted
                  </a>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function SezioneVinted({ carta, vinted }: { carta: CartaDettaglio; vinted: DettaglioVinted }) {
  const r = vinted.riassunto;
  const scartati = Object.entries(vinted.scartati);
  const stampa = [carta.codice, carta.versione ?? carta.rarita, carta.set.nome]
    .filter(Boolean)
    .join(" · ");
  return (
    <Sezione
      titolo="Annunci su Vinted.it per questa stampa"
      nota={`Solo gli annunci abbinati a ${stampa}. Prezzi richiesti dai venditori, non vendite concluse. Elenco mostrato per controllare l'abbinamento, solo per uso privato.`}
    >
      {!r ? (
        <p className="text-slate-500">
          Nessun annuncio abbinato a questa stampa
          {vinted.ultima_passata ? ` (ultima passata: ${dataOra(vinted.ultima_passata)})` : ""}. Il
          pilota legge un set alla volta e solo le pagine più recenti del catalogo.
        </p>
      ) : (
        <>
          <div className="grid max-w-2xl grid-cols-2 gap-2 sm:grid-cols-4">
            <Dato etichetta="Annunci" valore={String(r.n_annunci)} />
            <Dato etichetta="Più economico" valore={euro(r.minimo)} />
            <Dato etichetta="Mediana" valore={euro(r.mediana)} />
            <Dato etichetta="Più caro" valore={euro(r.massimo)} />
          </div>
          <TabellaAnnunci annunci={vinted.annunci} />
          <p className="mt-2 text-xs text-slate-500">
            {vinted.n_annunci_mostrati < r.n_annunci
              ? `Mostrati i ${vinted.n_annunci_mostrati} più economici su ${r.n_annunci}. `
              : ""}
            {vinted.ultima_passata
              ? `Ultima passata del pilota: ${dataOra(vinted.ultima_passata)}.`
              : ""}
          </p>
        </>
      )}

      {(scartati.length > 0 || vinted.n_altre_stampe > 0) && (
        <p className="mt-2 text-xs text-slate-500">
          Con il codice {vinted.codice}, esclusi da questa stampa:{" "}
          {[
            ...(vinted.n_altre_stampe > 0
              ? [`${vinted.n_altre_stampe} abbinati ad altre stampe`]
              : []),
            ...scartati.map(([motivo, n]) => `${n} ${MOTIVI_SCARTO[motivo] ?? motivo}`),
          ].join(", ")}
          .
        </p>
      )}

      {vinted.n_incerti > 0 && (
        <details className="mt-4 rounded border border-slate-200 bg-slate-50 p-3">
          <summary className="cursor-pointer text-sm font-semibold text-slate-700">
            Altri {vinted.n_incerti} annunci con il codice {vinted.codice}: stampa non determinata
          </summary>
          <p className="mt-1 text-xs text-slate-500">
            Potrebbero essere questa stampa o un&apos;altra (Alternate Art, ristampe, promo...). Non
            entrano nei prezzi qui sopra né nel confronto.
          </p>
          <TabellaAnnunci annunci={vinted.incerti} prezzoTenue />
        </details>
      )}
    </Sezione>
  );
}

function Dettaglio({ carta }: { carta: CartaDettaglio }) {
  const giorni = new Set(carta.storico_nm.map((p) => p.data));
  return (
    <div>
      <div className="flex flex-wrap gap-5 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        {carta.immagine_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={carta.immagine_url} alt={carta.nome} className="w-56 rounded-lg shadow" />
        ) : (
          <div className="h-80 w-56 rounded-lg bg-slate-200" />
        )}
        <div className="min-w-0 flex-1">
          <div className="font-mono text-slate-500">{carta.codice || "(senza codice)"}</div>
          <h1 className="text-3xl font-bold leading-tight text-slate-900">{carta.nome}</h1>
          <div className="mt-1 text-slate-700">
            {[carta.rarita, carta.versione].filter(Boolean).join(" · ")}
          </div>
          <div className="mt-2 text-sm text-slate-500">
            {carta.gioco} · {carta.set.nome}
          </div>
          <dl className="mt-4 space-y-0.5 text-xs text-slate-500">
            <div>ID CardTrader: {carta.cardtrader_id ?? "—"}</div>
            <div>ID Cardmarket: {carta.cardmarket_ids.join(", ") || "—"}</div>
            <div>ID TCGplayer: {carta.tcgplayer_id ?? "—"}</div>
          </dl>
        </div>
      </div>

      <Sezione
        titolo={`Prezzi CardTrader${carta.prezzi[0] ? ` al ${carta.prezzi[0].data}` : ""}`}
        nota="Offerte di tutti i paesi, in euro. Il massimo può essere assurdo: nessuno scarto degli outlier è ancora applicato."
      >
        {carta.prezzi.length === 0 ? (
          <p className="text-slate-500">Nessuna offerta per questa carta.</p>
        ) : (
          <TabellaCardTrader prezzi={carta.prezzi} />
        )}
      </Sezione>

      {carta.vinted && <SezioneVinted carta={carta} vinted={carta.vinted} />}
      {carta.vinted?.riassunto && <Confronto carta={carta} vinted={carta.vinted} />}

      <Sezione titolo="Storico CardTrader · Near Mint (mediana)">
        {carta.storico_nm.length === 0 ? (
          <p className="text-slate-500">Nessun dato Near Mint.</p>
        ) : (
          <>
            <Grafico punti={carta.storico_nm} />
            <p className="mt-1 text-xs text-slate-500">
              {giorni.size === 1
                ? "C'è un solo giorno di dati: il grafico si riempie con un punto al giorno."
                : `${giorni.size} giorni di dati.`}
            </p>
          </>
        )}
      </Sezione>
    </div>
  );
}

export default function PaginaCarta() {
  // useParams() legge dati noti solo a richiesta: Next.js vuole che stia dentro <Suspense>.
  return (
    <Suspense fallback={<p className="p-4">Carico…</p>}>
      <ContenutoCarta />
    </Suspense>
  );
}

function ContenutoCarta() {
  const { id } = useParams<{ id: string }>();
  const { dati, errore, caricamento } = useDati<CartaDettaglio>(`/api/carte/${id}`);

  return (
    <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-5">
      <Link href="/" className="text-sm text-indigo-700 underline">
        ← tutte le carte
      </Link>
      <div className="mt-3">
        {caricamento && <p>Carico…</p>}
        {errore && (
          <p className="rounded border border-red-300 bg-red-50 p-3 text-sm text-red-800">
            {errore}. La carta esiste? Il backend è acceso?
          </p>
        )}
        {dati && <Dettaglio carta={dati} />}
      </div>
    </main>
  );
}
