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

function Interruttore({
  attivo,
  onCambio,
  testo,
}: {
  attivo: boolean;
  onCambio: (valore: boolean) => void;
  testo: string;
}) {
  return (
    <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-700">
      <input
        type="checkbox"
        checked={attivo}
        onChange={(e) => onCambio(e.target.checked)}
        className="h-4 w-4 accent-indigo-600"
      />
      {testo}
    </label>
  );
}

function Scheda({ carta }: { carta: CartaInLista }) {
  const prezzi = Object.entries(carta.prezzi_nm);
  return (
    <Link
      href={`/carta/${carta.id}`}
      className="flex gap-3 rounded-lg border border-slate-200 bg-white p-3 shadow-sm transition hover:border-indigo-400 hover:shadow"
    >
      {carta.immagine_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={carta.immagine_url}
          alt={carta.nome}
          loading="lazy"
          className="h-32 w-24 shrink-0 rounded object-cover"
        />
      ) : (
        <div className="h-32 w-24 shrink-0 rounded bg-slate-200" />
      )}
      <div className="min-w-0 flex-1 text-sm">
        <div className="font-mono text-xs text-slate-500">{carta.codice || "(senza codice)"}</div>
        <div className="font-semibold leading-tight text-slate-900 break-words">{carta.nome}</div>
        <div className="mt-0.5 text-xs text-slate-600">
          {[carta.rarita, carta.versione].filter(Boolean).join(" · ")}
        </div>
        <div className="text-xs text-slate-400">{carta.set.nome}</div>

        <div className="mt-2 space-y-1.5 text-xs">
          <div>
            <span className="font-semibold text-slate-500">CardTrader · Near Mint</span>
            {prezzi.length === 0 ? (
              <span className="ml-1 text-slate-400">nessun prezzo</span>
            ) : (
              <div className="mt-0.5 flex flex-wrap gap-1">
                {prezzi.map(([lingua, valore]) => (
                  <span key={lingua} className="rounded bg-slate-100 px-1.5 py-0.5">
                    <b>{etichettaLingua(lingua)}</b> {euro(valore)}
                  </span>
                ))}
              </div>
            )}
          </div>
          <div>
            <span className="font-semibold text-teal-700">Vinted</span>
            {carta.vinted ? (
              <span className="ml-1 rounded bg-teal-50 px-1.5 py-0.5 text-teal-900">
                {carta.vinted.n_annunci} annunc{carta.vinted.n_annunci === 1 ? "io" : "i"} · da{" "}
                <b>{euro(carta.vinted.minimo)}</b> · mediana <b>{euro(carta.vinted.mediana)}</b>
              </span>
            ) : (
              <span className="ml-1 text-slate-400">nessun annuncio</span>
            )}
          </div>
        </div>
      </div>
    </Link>
  );
}

function Paginazione({
  offset,
  totale,
  caricamento,
  onVai,
}: {
  offset: number;
  totale: number;
  caricamento: boolean;
  onVai: (nuovo: number) => void;
}) {
  const pagina = Math.floor(offset / PER_PAGINA) + 1;
  const pagine = Math.max(1, Math.ceil(totale / PER_PAGINA));
  const pulsante =
    "rounded border border-slate-300 bg-white px-3 py-1 text-sm hover:bg-slate-100 disabled:opacity-40 disabled:hover:bg-white";
  return (
    <div className="flex items-center gap-3 text-sm text-slate-600">
      <button
        className={pulsante}
        disabled={offset === 0}
        onClick={() => onVai(Math.max(0, offset - PER_PAGINA))}
      >
        ← indietro
      </button>
      <span>
        {caricamento ? "Carico…" : `${totale.toLocaleString("it-IT")} carte`} · pagina {pagina} di{" "}
        {pagine}
      </span>
      <button
        className={pulsante}
        disabled={offset + PER_PAGINA >= totale}
        onClick={() => onVai(offset + PER_PAGINA)}
      >
        avanti →
      </button>
    </div>
  );
}

export default function Home() {
  const [testo, setTesto] = useState("");
  const [q, setQ] = useState("");
  const [set, setSet] = useState("");
  const [conPrezzi, setConPrezzi] = useState(true);
  const [conVinted, setConVinted] = useState(false);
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
  if (conVinted) parametri.set("con_vinted", "true");
  const { dati, errore, caricamento } = useDati<ListaCarte>(`/api/carte?${parametri}`);

  return (
    <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-5">
      <div className="mb-4 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center gap-3">
          <input
            value={testo}
            onChange={(e) => setTesto(e.target.value)}
            placeholder="Cerca per nome o codice (es. Luffy, OP01-051)"
            className="min-w-64 flex-1 rounded border border-slate-300 px-3 py-2 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
          />
          <select
            value={set}
            onChange={(e) => {
              setSet(e.target.value);
              setOffset(0);
            }}
            className="rounded border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="">Tutti i set</option>
            {elencoSet.dati?.map((s) => (
              <option key={s.codice} value={s.codice}>
                {s.nome} ({s.n_carte})
              </option>
            ))}
          </select>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-2">
          <Interruttore
            attivo={conPrezzi}
            onCambio={(v) => {
              setConPrezzi(v);
              setOffset(0);
            }}
            testo="solo carte con prezzo CardTrader"
          />
          <Interruttore
            attivo={conVinted}
            onCambio={(v) => {
              setConVinted(v);
              setOffset(0);
            }}
            testo="solo carte con annunci Vinted"
          />
        </div>
        <p className="mt-3 text-xs text-slate-500">
          Prezzi CardTrader: offerte di tutti i paesi
          {dati?.ultimo_aggiornamento ? `, aggiornate al ${dati.ultimo_aggiornamento}` : ""}.
          Vinted: prezzi <b>richiesti</b> (non venduti) degli annunci con il codice della carta nel
          titolo, tutte le versioni insieme.
        </p>
      </div>

      {errore && (
        <p className="mb-4 rounded border border-red-300 bg-red-50 p-3 text-sm text-red-800">
          {errore}. Il backend è acceso? (<code>uvicorn app.main:app --reload</code> nella cartella
          backend, oppure <code>./avvia.ps1</code>)
        </p>
      )}

      <div className="mb-3">
        <Paginazione
          offset={offset}
          totale={dati?.totale ?? 0}
          caricamento={caricamento}
          onVai={setOffset}
        />
      </div>

      {dati && dati.carte.length === 0 && !caricamento && (
        <p className="rounded border border-slate-200 bg-white p-6 text-center text-slate-500">
          Nessuna carta trovata con questi filtri.
        </p>
      )}

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {dati?.carte.map((carta) => (
          <Scheda key={carta.id} carta={carta} />
        ))}
      </div>

      {dati && dati.carte.length > 0 && (
        <div className="mt-4">
          <Paginazione
            offset={offset}
            totale={dati.totale}
            caricamento={caricamento}
            onVai={(n) => {
              setOffset(n);
              window.scrollTo({ top: 0 });
            }}
          />
        </div>
      )}

      <footer className="mt-8 text-xs text-slate-400">
        Dati privati, solo per uso personale. Prezzi CardTrader in euro.
      </footer>
    </main>
  );
}
