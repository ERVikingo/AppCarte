"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { IconaCerca } from "@/components/icone";
import { Tessera } from "@/components/Tessera";
import {
  Adesivo,
  Avviso,
  Bottone,
  Campo,
  Filtro,
  Segnaposto,
  Selettore,
  classi,
} from "@/components/ui";
import {
  type GiocoConConteggio,
  type ListaCarte,
  type SetConConteggio,
  etichettaLingua,
} from "@/lib/api";
import { lingueDelGioco } from "@/lib/portafoglio";
import { preleggi, useDati } from "@/lib/useDati";

const PER_PAGINA = 48;

const GIOCO_INIZIALE = "onepiece";

// Le carte della prima riga, anche sullo schermo più largo: la loro immagine ha la precedenza.
const CARTE_PRIMA_RIGA = 5;
// Si aspetta un attimo prima di portarsi avanti con la pagina dopo: la precedenza è di questa.
const ATTESA_PAGINA_DOPO_MS = 400;

// Cosa cambia da un gioco all'altro. Gli annunci Vinted ed eBay per ora ci sono solo per One Piece.
const PER_GIOCO: Record<string, { esempio: string; annunci: boolean }> = {
  onepiece: { esempio: "Luffy, OP01-051", annunci: true },
  pokemon: { esempio: "Charizard, Pikachu", annunci: false },
};

const ORDINAMENTI = [
  { valore: "popolari", testo: "Più famose" },
  { valore: "set", testo: "Set e numero" },
  { valore: "nome", testo: "Nome A-Z" },
  { valore: "prezzo_alto", testo: "Prezzo: dal più alto" },
  { valore: "prezzo_basso", testo: "Prezzo: dal più basso" },
];

type Filtri = {
  set: string;
  rarita: string;
  lingua: string;
  prezzoMin: string;
  prezzoMax: string;
  ordina: string;
  conPrezzi: boolean;
  conVinted: boolean;
  /** Mostra i prodotti sigillati (bustine, box, case, tin, mazzi) al posto delle carte. */
  sigillati: boolean;
};

const NESSUN_FILTRO: Filtri = {
  set: "",
  rarita: "",
  lingua: "",
  prezzoMin: "",
  prezzoMax: "",
  ordina: "popolari",
  conPrezzi: true,
  conVinted: false,
  sigillati: false,
};

/** Quanti filtri sono diversi da quelli di partenza (per il pulsante "azzera"). */
function contaAttivi(f: Filtri): number {
  return (Object.keys(NESSUN_FILTRO) as (keyof Filtri)[]).filter((k) => f[k] !== NESSUN_FILTRO[k])
    .length;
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
  return (
    <div className="flex items-center justify-between gap-3 text-sm text-tenue">
      <span className="cifre">
        {caricamento ? "Carico…" : `${totale.toLocaleString("it-IT")} carte`} · pagina {pagina} di{" "}
        {pagine}
      </span>
      <div className="flex gap-2">
        <Bottone
          variante="secondario"
          disabled={offset === 0}
          onClick={() => onVai(Math.max(0, offset - PER_PAGINA))}
        >
          ← Indietro
        </Bottone>
        <Bottone
          variante="secondario"
          disabled={offset + PER_PAGINA >= totale}
          onClick={() => onVai(offset + PER_PAGINA)}
        >
          Avanti →
        </Bottone>
      </div>
    </div>
  );
}

function Titoletto({ children }: { children: string }) {
  return (
    <span className="mb-1.5 block text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
      {children}
    </span>
  );
}

export default function PaginaCatalogo() {
  // useSearchParams() è noto solo a richiesta: Next.js vuole che stia dentro <Suspense>.
  return (
    <Suspense fallback={<Segnaposto className="h-96" />}>
      <Catalogo />
    </Suspense>
  );
}

function Catalogo() {
  // La ricerca della home arriva come /carte?q=shanks, il gioco come /carte?gioco=pokemon.
  const parametri = useSearchParams();
  const iniziale = parametri.get("q")?.trim() ?? "";
  const gioco = parametri.get("gioco") ?? GIOCO_INIZIALE;
  // key: cambiando gioco i filtri ripartono da zero (set e rarità sono di un gioco solo).
  return <CatalogoDelGioco key={gioco} gioco={gioco} iniziale={iniziale} />;
}

/** Le schede dei giochi, con le carte di ciascuno. La ricerca scritta resta cambiando scheda. */
function SchedeGiochi({
  giochi,
  gioco,
  q,
}: {
  giochi: GiocoConConteggio[];
  gioco: string;
  q: string;
}) {
  if (giochi.length < 2) return null;
  return (
    <nav aria-label="Giochi" className="entra mb-6 flex flex-wrap gap-2 [--ordine:1]">
      {giochi.map((g) => {
        const scelto = g.codice === gioco;
        return (
          <Link
            key={g.codice}
            href={percorsoGioco(g.codice, q)}
            aria-current={scelto ? "page" : undefined}
            className={classi(
              "rounded-full border-2 px-4 py-2 transition",
              scelto
                ? "-rotate-1 border-brand bg-brand text-su-brand"
                : "border-linea text-tenue hover:border-tenue hover:text-testo",
            )}
          >
            <span className="font-bold">{g.nome}</span>
            <span className="cifre ml-2 text-xs opacity-70">
              {g.n_carte.toLocaleString("it-IT")}
            </span>
          </Link>
        );
      })}
    </nav>
  );
}

function percorsoGioco(gioco: string, q: string): string {
  const parametri = new URLSearchParams({ gioco });
  if (q) parametri.set("q", q);
  return `/carte?${parametri}`;
}

function CatalogoDelGioco({ gioco, iniziale }: { gioco: string; iniziale: string }) {
  const regole = PER_GIOCO[gioco] ?? { esempio: "nome o codice", annunci: false };
  const lingue = lingueDelGioco(gioco);
  const [testo, setTesto] = useState(iniziale);
  const [q, setQ] = useState(iniziale);
  const [filtri, setFiltri] = useState<Filtri>(NESSUN_FILTRO);
  const [fascia, setFascia] = useState({ min: "", max: "" });
  const [offset, setOffset] = useState(0);

  // La ricerca parte mezzo secondo dopo l'ultimo tasto premuto.
  useEffect(() => {
    const timer = setTimeout(() => {
      setQ(testo.trim());
      setOffset(0);
    }, 500);
    return () => clearTimeout(timer);
  }, [testo]);

  // Anche i prezzi si scrivono a mano: si applicano quando smetti di scrivere.
  useEffect(() => {
    const timer = setTimeout(() => {
      setFiltri((f) =>
        f.prezzoMin === fascia.min && f.prezzoMax === fascia.max
          ? f
          : { ...f, prezzoMin: fascia.min, prezzoMax: fascia.max },
      );
      setOffset(0);
    }, 600);
    return () => clearTimeout(timer);
  }, [fascia]);

  function cambia<K extends keyof Filtri>(chiave: K, valore: Filtri[K]) {
    setFiltri((f) => ({ ...f, [chiave]: valore }));
    setOffset(0);
  }

  function azzera() {
    setFiltri(NESSUN_FILTRO);
    setFascia({ min: "", max: "" });
    setTesto("");
    setOffset(0);
  }

  const giochi = useDati<GiocoConConteggio[]>("/api/giochi");
  const elencoSet = useDati<SetConConteggio[]>(
    `/api/set?gioco=${encodeURIComponent(gioco)}&ordina=popolari`,
  );
  const elencoRarita = useDati<string[]>(`/api/rarita?gioco=${encodeURIComponent(gioco)}`);
  const altriGiochi = (giochi.dati ?? []).filter((g) => g.codice !== gioco);

  const parametri = new URLSearchParams({
    gioco,
    limite: String(PER_PAGINA),
    offset: String(offset),
  });
  if (q) parametri.set("q", q);
  if (filtri.set) parametri.set("set", filtri.set);
  if (filtri.rarita) parametri.set("rarita", filtri.rarita);
  if (filtri.lingua) parametri.set("lingua", filtri.lingua);
  if (filtri.prezzoMin) parametri.set("prezzo_min", filtri.prezzoMin.replace(",", "."));
  if (filtri.prezzoMax) parametri.set("prezzo_max", filtri.prezzoMax.replace(",", "."));
  parametri.set("ordina", filtri.ordina);
  if (filtri.conPrezzi) parametri.set("con_prezzi", "true");
  if (filtri.conVinted) parametri.set("con_vinted", "true");
  if (filtri.sigillati) parametri.set("tipo", "sigillati");
  const percorso = `/api/carte?${parametri}`;
  const { dati, errore, caricamento } = useDati<ListaCarte>(percorso);
  const attivi = contaAttivi(filtri) + (q ? 1 : 0);

  // Mentre arrivano le carte nuove restano quelle di prima, invece di una griglia vuota.
  const [ultime, setUltime] = useState<ListaCarte | null>(null);
  if (dati && dati !== ultime) setUltime(dati);
  const mostrate = dati ?? ultime;

  // "Avanti" è immediato: la pagina dopo è già pronta quando si clicca.
  const totale = dati?.totale;
  useEffect(() => {
    if (totale === undefined || offset + PER_PAGINA >= totale) return;
    const dopo = percorso.replace(`offset=${offset}`, `offset=${offset + PER_PAGINA}`);
    const timer = setTimeout(() => preleggi(dopo), ATTESA_PAGINA_DOPO_MS);
    return () => clearTimeout(timer);
  }, [percorso, offset, totale]);

  return (
    <main className="mx-auto w-full max-w-7xl">
      <div className="entra mb-6">
        <h1 className="titolo text-6xl uppercase sm:text-8xl">Catalogo</h1>
        <p className="mt-2 text-sm text-tenue">
          Prezzi CardTrader Near Mint
          {mostrate?.ultimo_aggiornamento ? `, aggiornati al ${mostrate.ultimo_aggiornamento}` : ""}
          .
          {regole.annunci && (
            <>
              {" "}
              Vinted: prezzi <b className="text-testo">richiesti</b>, non venduti.
            </>
          )}
          {gioco === "pokemon" &&
            " Senza reverse holo e prime edizioni, che costano un'altra cifra."}
        </p>
      </div>

      <SchedeGiochi giochi={giochi.dati ?? []} gioco={gioco} q={q} />

      <div className="entra relative mb-6 flex flex-col gap-5 rounded-pannello border border-linea bg-superficie p-5 [--ordine:1]">
        {attivi > 0 && (
          <div className="absolute -right-2 -top-3">
            <Adesivo tono="rosa" inclinazione={6}>
              {attivi} filtr{attivi === 1 ? "o" : "i"}
            </Adesivo>
          </div>
        )}

        <div className="flex flex-wrap gap-3">
          <div className="relative min-w-64 flex-[2]">
            <IconaCerca className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-spento" />
            <Campo
              value={testo}
              onChange={(e) => setTesto(e.target.value)}
              placeholder={`Cerca per nome o codice (es. ${regole.esempio})`}
              className="pl-11"
            />
          </div>
          <Selettore
            value={filtri.ordina}
            onChange={(e) => cambia("ordina", e.target.value)}
            aria-label="Ordina"
            className="flex-1"
          >
            {ORDINAMENTI.map((o) => (
              <option key={o.valore} value={o.valore}>
                Ordina: {o.testo}
              </option>
            ))}
          </Selettore>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_auto]">
          <label>
            <Titoletto>Set</Titoletto>
            <Selettore
              value={filtri.set}
              onChange={(e) => cambia("set", e.target.value)}
              className="w-full"
            >
              <option value="">Tutti i set (dai più famosi)</option>
              {elencoSet.dati?.map((s) => (
                <option key={s.codice} value={s.codice}>
                  {s.nome} ({s.n_carte})
                </option>
              ))}
            </Selettore>
          </label>
          <label>
            <Titoletto>Rarità</Titoletto>
            <Selettore
              value={filtri.rarita}
              onChange={(e) => cambia("rarita", e.target.value)}
              className="w-full"
            >
              <option value="">Tutte le rarità</option>
              {elencoRarita.dati?.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </Selettore>
          </label>
          <div className="sm:col-span-2 lg:col-span-1">
            <Titoletto>Prezzo NM in euro</Titoletto>
            <div className="flex items-center gap-2">
              <Campo
                inputMode="decimal"
                value={fascia.min}
                onChange={(e) => setFascia((f) => ({ ...f, min: e.target.value }))}
                placeholder="da"
                className="w-24 text-center"
                aria-label="Prezzo minimo in euro"
              />
              <span className="text-spento">—</span>
              <Campo
                inputMode="decimal"
                value={fascia.max}
                onChange={(e) => setFascia((f) => ({ ...f, max: e.target.value }))}
                placeholder="a"
                className="w-24 text-center"
                aria-label="Prezzo massimo in euro"
              />
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <Titoletto>Lingua</Titoletto>
            <div className="flex flex-wrap gap-1.5">
              {["", ...lingue].map((l) => (
                <button
                  key={l || "tutte"}
                  type="button"
                  onClick={() => cambia("lingua", l)}
                  className={classi(
                    "rounded-full border-2 px-3 py-1 font-mono text-xs font-bold transition",
                    filtri.lingua === l
                      ? "-rotate-2 border-brand bg-brand text-su-brand"
                      : "border-linea text-tenue hover:border-tenue hover:text-testo",
                  )}
                >
                  {l ? etichettaLingua(l) : "Tutte"}
                </button>
              ))}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Filtro attivo={filtri.conPrezzi} onCambio={(v) => cambia("conPrezzi", v)}>
              Con prezzo
            </Filtro>
            {regole.annunci && (
              <Filtro attivo={filtri.conVinted} onCambio={(v) => cambia("conVinted", v)}>
                Su Vinted
              </Filtro>
            )}
            <Filtro attivo={filtri.sigillati} onCambio={(v) => cambia("sigillati", v)}>
              Sigillati
            </Filtro>
            {attivi > 0 && (
              <Bottone variante="fantasma" onClick={azzera} className="px-3 py-1.5 text-xs">
                ✕ Azzera
              </Bottone>
            )}
          </div>
        </div>
        {filtri.ordina === "popolari" && (
          <p className="-mt-2 text-[11px] text-spento">
            Vendite e visite non sono pubbliche: la fama è una stima, da quante offerte ha una carta
            su CardTrader e da quanto vale.
          </p>
        )}
        {filtri.ordina.startsWith("prezzo") && (
          <p className="-mt-2 text-[11px] text-spento">
            Si ordina per il valore Near Mint più basso tra le lingue (o della lingua scelta): la
            mediana delle 3 offerte più basse su CardTrader.
          </p>
        )}
      </div>

      {errore && (
        <div className="mb-4">
          <Avviso tono="errore">
            {errore}. Il backend è acceso? (<code>uvicorn app.main:app --reload</code> nella
            cartella backend, oppure <code>./avvia.ps1</code>)
          </Avviso>
        </div>
      )}

      <div className="mb-4">
        <Paginazione
          offset={offset}
          totale={mostrate?.totale ?? 0}
          caricamento={caricamento}
          onVai={setOffset}
        />
      </div>

      {dati && dati.carte.length === 0 && !caricamento && (
        <Avviso>
          Nessuna carta con questi filtri.{" "}
          <button type="button" onClick={azzera} className="font-bold text-testo underline">
            Azzera i filtri
          </button>
          {q &&
            altriGiochi.map((g) => (
              <span key={g.codice}>
                {" "}
                oppure{" "}
                <Link href={percorsoGioco(g.codice, q)} className="font-bold text-testo underline">
                  cerca in {g.nome}
                </Link>
              </span>
            ))}
        </Avviso>
      )}

      <div
        className={classi(
          "grid grid-cols-2 gap-3 transition-opacity sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5",
          caricamento && mostrate && "opacity-60",
        )}
      >
        {caricamento &&
          !mostrate &&
          Array.from({ length: 10 }, (_, i) => <Segnaposto key={i} className="aspect-[3/5]" />)}
        {mostrate?.carte.map((carta, i) => (
          <Tessera
            key={carta.id}
            carta={carta}
            ordine={Math.min(i, CARTE_PRIMA_RIGA)}
            subito={i < CARTE_PRIMA_RIGA}
          />
        ))}
      </div>

      {mostrate && mostrate.carte.length > 0 && (
        <div className="mt-6">
          <Paginazione
            offset={offset}
            totale={mostrate.totale}
            caricamento={caricamento}
            onVai={(n) => {
              setOffset(n);
              window.scrollTo({ top: 0 });
            }}
          />
        </div>
      )}
    </main>
  );
}
