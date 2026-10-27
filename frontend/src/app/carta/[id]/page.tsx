"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense } from "react";
import { type CartaDettaglio, type PuntoStorico, etichettaLingua, euro } from "@/lib/api";
import { useDati } from "@/lib/useDati";

const COLORI = ["#1d4ed8", "#dc2626", "#16a34a", "#9333ea", "#ea580c"];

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
    <svg width={larghezza} height={altezza} className="border border-gray-400 bg-white">
      <text x={4} y={margine - 8} fontSize={11} fill="#444">
        {euro(massimo)}
      </text>
      <text x={4} y={altezza - margine + 4} fontSize={11} fill="#444">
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
      <text x={margine} y={altezza - 8} fontSize={11} fill="#444">
        {giorni[0]}
      </text>
      {giorni.length > 1 && (
        <text x={larghezza - margine - 60} y={altezza - 8} fontSize={11} fill="#444">
          {giorni[giorni.length - 1]}
        </text>
      )}
    </svg>
  );
}

function Dettaglio({ carta }: { carta: CartaDettaglio }) {
  const giorni = new Set(carta.storico_nm.map((p) => p.data));
  return (
    <div>
      <div className="flex flex-wrap gap-4">
        {carta.immagine_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={carta.immagine_url} alt={carta.nome} className="w-60 border border-gray-400" />
        ) : (
          <div className="h-80 w-60 bg-gray-300" />
        )}
        <div>
          <div className="font-mono text-gray-600">{carta.codice || "(senza codice)"}</div>
          <h1 className="text-2xl font-bold">{carta.nome}</h1>
          <div>{[carta.rarita, carta.versione].filter(Boolean).join(" · ")}</div>
          <div className="mt-2 text-sm">
            {carta.gioco} · {carta.set.nome}
          </div>
          <dl className="mt-3 text-sm text-gray-700">
            <div>ID CardTrader: {carta.cardtrader_id ?? "—"}</div>
            <div>ID Cardmarket: {carta.cardmarket_ids.join(", ") || "—"}</div>
            <div>ID TCGplayer: {carta.tcgplayer_id ?? "—"}</div>
          </dl>
        </div>
      </div>

      <h2 className="mt-6 text-lg font-bold">
        Prezzi {carta.prezzi[0] ? `al ${carta.prezzi[0].data}` : ""}
      </h2>
      {carta.prezzi.length === 0 ? (
        <p className="text-gray-600">Nessuna offerta per questa carta.</p>
      ) : (
        <>
          <table className="mt-1 border-collapse text-sm">
            <thead>
              <tr className="bg-gray-200 text-left">
                {[
                  "Lingua",
                  "Condizione",
                  "Come la scrive CardTrader",
                  "Offerte",
                  "Minimo",
                  "Mediana",
                  "Massimo",
                ].map((t) => (
                  <th key={t} className="border border-gray-400 px-2 py-1">
                    {t}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {carta.prezzi.map((p) => (
                <tr key={`${p.lingua}-${p.condizione_originale}`}>
                  <td className="border border-gray-400 px-2 py-1 font-bold">
                    {etichettaLingua(p.lingua)}
                  </td>
                  <td className="border border-gray-400 px-2 py-1">{p.condizione ?? "?"}</td>
                  <td className="border border-gray-400 px-2 py-1">
                    {p.condizione_originale || "—"}
                  </td>
                  <td className="border border-gray-400 px-2 py-1 text-right">{p.n_offerte}</td>
                  <td className="border border-gray-400 px-2 py-1 text-right">{euro(p.minimo)}</td>
                  <td className="border border-gray-400 bg-yellow-100 px-2 py-1 text-right font-bold">
                    {euro(p.mediana)}
                  </td>
                  <td className="border border-gray-400 px-2 py-1 text-right">{euro(p.massimo)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-1 text-xs text-gray-600">
            Offerte di tutti i paesi, in euro. Il massimo può essere assurdo: nessuno scarto degli
            outlier è ancora applicato.
          </p>
        </>
      )}

      <h2 className="mt-6 text-lg font-bold">Storico Near Mint (mediana)</h2>
      {carta.storico_nm.length === 0 ? (
        <p className="text-gray-600">Nessun dato Near Mint.</p>
      ) : (
        <>
          <Grafico punti={carta.storico_nm} />
          <p className="mt-1 text-xs text-gray-600">
            {giorni.size === 1
              ? "C'è un solo giorno di dati: il grafico si riempie con un punto al giorno."
              : `${giorni.size} giorni di dati.`}
          </p>
        </>
      )}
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
    <main className="mx-auto w-full max-w-4xl p-4">
      <Link href="/" className="text-blue-700 underline">
        ← tutte le carte
      </Link>
      <div className="mt-3">
        {caricamento && <p>Carico…</p>}
        {errore && (
          <p className="border border-red-600 bg-red-100 p-2 text-red-800">
            {errore}. La carta esiste? Il backend è acceso?
          </p>
        )}
        {dati && <Dettaglio carta={dati} />}
      </div>
    </main>
  );
}
