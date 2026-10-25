"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  type CartaInLista,
  type ListaCarte,
  type SetConConteggio,
  etichettaLingua,
  euro,
} from "@/lib/api";
import { useDati } from "@/lib/useDati";

const PER_PAGINA = 48;

function Scheda({ carta }: { carta: CartaInLista }) {
  const prezzi = Object.entries(carta.prezzi_nm);
  return (
    <Link
      href={`/carta/${carta.id}`}
      className="flex gap-2 border border-gray-400 p-2 text-sm hover:bg-yellow-100"
    >
      {carta.immagine_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={carta.immagine_url}
          alt={carta.nome}
          loading="lazy"
          className="h-28 w-20 shrink-0 object-cover"
        />
      ) : (
        <div className="h-28 w-20 shrink-0 bg-gray-300" />
      )}
      <div className="min-w-0">
        <div className="font-mono text-xs text-gray-600">{carta.codice || "(senza codice)"}</div>
        <div className="font-bold break-words">{carta.nome}</div>
        <div className="text-xs">{[carta.rarita, carta.versione].filter(Boolean).join(" · ")}</div>
        <div className="mt-1 text-xs text-gray-600">{carta.set.nome}</div>
        <div className="mt-1">
          {prezzi.length === 0 ? (
            <span className="text-gray-500">nessun prezzo Near Mint</span>
          ) : (
            prezzi.map(([lingua, valore]) => (
              <div key={lingua}>
                <b>{etichettaLingua(lingua)}</b> {euro(valore)}
              </div>
            ))
          )}
        </div>
      </div>
    </Link>
  );
}

export default function Home() {
  const [testo, setTesto] = useState("");
  const [q, setQ] = useState("");
  const [set, setSet] = useState("");
  const [conPrezzi, setConPrezzi] = useState(true);
  const [offset, setOffset] = useState(0);

  // La ricerca parte mezzo secondo dopo l'ultimo tasto premuto.
  useEffect(() => {
    const timer = setTimeout(() => {
      setQ(testo.trim());
      setOffset(0);
    }, 500);
    return () => clearTimeout(timer);
  }, [testo]);

  const elencoSet = useDati<SetConConteggio[]>("/api/set");

  const parametri = new URLSearchParams({ limite: String(PER_PAGINA), offset: String(offset) });
  if (q) parametri.set("q", q);
  if (set) parametri.set("set", set);
  if (conPrezzi) parametri.set("con_prezzi", "true");
  const { dati, errore, caricamento } = useDati<ListaCarte>(`/api/carte?${parametri}`);

  const totale = dati?.totale ?? 0;
  const pagina = Math.floor(offset / PER_PAGINA) + 1;
  const pagine = Math.max(1, Math.ceil(totale / PER_PAGINA));

  return (
    <main className="mx-auto w-full max-w-6xl p-4">
      <h1 className="text-2xl font-bold">Carte (interfaccia provvisoria)</h1>
      <p className="text-sm text-gray-600">
        {dati?.ultimo_aggiornamento
          ? `Prezzi aggiornati al ${dati.ultimo_aggiornamento} · fonte CardTrader · offerte di tutti i paesi`
          : "Nessun prezzo ancora"}
      </p>

      <div className="my-3 flex flex-wrap items-center gap-3">
        <input
          value={testo}
          onChange={(e) => setTesto(e.target.value)}
          placeholder="Cerca per nome o codice (es. Luffy, OP01-001)"
          className="w-80 border border-gray-500 px-2 py-1"
        />
        <select
          value={set}
          onChange={(e) => {
            setSet(e.target.value);
            setOffset(0);
          }}
          className="border border-gray-500 px-2 py-1"
        >
          <option value="">Tutti i set</option>
          {elencoSet.dati?.map((s) => (
            <option key={s.codice} value={s.codice}>
              {s.nome} ({s.n_carte})
            </option>
          ))}
        </select>
        <label className="flex items-center gap-1 text-sm">
          <input
            type="checkbox"
            checked={conPrezzi}
            onChange={(e) => {
              setConPrezzi(e.target.checked);
              setOffset(0);
            }}
          />
          solo carte con prezzo
        </label>
      </div>

      {errore && (
        <p className="my-3 border border-red-600 bg-red-100 p-2 text-red-800">
          {errore}. Il backend è acceso? (uvicorn app.main:app --reload nella cartella backend)
        </p>
      )}

      <div className="my-2 flex items-center gap-3 text-sm">
        <span>
          {caricamento ? "Carico…" : `${totale.toLocaleString("it-IT")} carte`} · pagina {pagina} di{" "}
          {pagine}
        </span>
        <button
          className="border border-gray-500 px-2 disabled:opacity-40"
          disabled={offset === 0}
          onClick={() => setOffset(Math.max(0, offset - PER_PAGINA))}
        >
          ← indietro
        </button>
        <button
          className="border border-gray-500 px-2 disabled:opacity-40"
          disabled={offset + PER_PAGINA >= totale}
          onClick={() => setOffset(offset + PER_PAGINA)}
        >
          avanti →
        </button>
      </div>

      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {dati?.carte.map((carta) => (
          <Scheda key={carta.id} carta={carta} />
        ))}
      </div>
    </main>
  );
}
