"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { type ReactNode, Suspense, useEffect, useState } from "react";
import {
  IconaCarte,
  IconaCerca,
  IconaChiudi,
  IconaFiltri,
  IconaLorcana,
  IconaOnePiece,
  IconaOrdina,
  IconaPokemon,
} from "@/components/icone";
import { Tessera } from "@/components/Tessera";
import { Avviso, Bottone, Campo, Filtro, Segnaposto, Selettore, classi } from "@/components/ui";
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

type IconaGioco = (p: { className?: string }) => ReactNode;

// Cosa cambia da un gioco all'altro. Gli annunci Vinted ed eBay per ora ci sono solo per One Piece.
const PER_GIOCO: Record<string, { esempio: string; annunci: boolean; icona: IconaGioco }> = {
  onepiece: { esempio: "Luffy, OP01-051", annunci: true, icona: IconaOnePiece },
  pokemon: { esempio: "Charizard, Pikachu", annunci: false, icona: IconaPokemon },
  lorcana: { esempio: "Elsa, Stitch", annunci: false, icona: IconaLorcana },
};
const GIOCO_SCONOSCIUTO = { esempio: "nome o codice", annunci: false, icona: IconaCarte };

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

/** Un filtro acceso, mostrato sotto la barra: un tocco lo toglie. */
function Gettone({ children, onTogli }: { children: ReactNode; onTogli: () => void }) {
  return (
    <button
      type="button"
      onClick={onTogli}
      aria-label={`Togli il filtro ${typeof children === "string" ? children : ""}`.trim()}
      className="group flex animate-pop items-center gap-1.5 rounded-full border border-brand/40 bg-brand-tenue py-1 pl-3 pr-2 text-xs font-bold text-testo transition hover:border-brand pointer-coarse:py-2"
    >
      {children}
      <IconaChiudi className="h-3.5 w-3.5 text-tenue transition group-hover:rotate-90 group-hover:text-testo" />
    </button>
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
  return (
    <div className="flex items-center justify-between gap-3 text-sm text-tenue">
      <span className="cifre min-w-0">
        {caricamento ? "Carico…" : `${totale.toLocaleString("it-IT")} carte`}
        <span className="whitespace-nowrap">
          {" "}
          · pagina {pagina} di {pagine}
        </span>
      </span>
      <div className="flex shrink-0 gap-2">
        <Bottone
          variante="secondario"
          disabled={offset === 0}
          onClick={() => onVai(Math.max(0, offset - PER_PAGINA))}
          aria-label="Pagina precedente"
          className="max-sm:px-4"
        >
          ←<span className="max-sm:hidden"> Indietro</span>
        </Bottone>
        <Bottone
          variante="secondario"
          disabled={offset + PER_PAGINA >= totale}
          onClick={() => onVai(offset + PER_PAGINA)}
          aria-label="Pagina successiva"
          className="max-sm:px-4"
        >
          <span className="max-sm:hidden">Avanti </span>→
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

/** Le schede dei giochi, con icona e carte di ciascuno. La ricerca scritta resta cambiando scheda. */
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
    <nav
      aria-label="Giochi"
      className="flex w-fit gap-1 rounded-full border border-linea bg-superficie p-1"
    >
      {giochi.map((g) => {
        const scelto = g.codice === gioco;
        const Icona = (PER_GIOCO[g.codice] ?? GIOCO_SCONOSCIUTO).icona;
        return (
          <Link
            key={g.codice}
            href={percorsoGioco(g.codice, q)}
            aria-current={scelto ? "page" : undefined}
            className={classi(
              "group flex items-center gap-2 rounded-full px-3.5 py-1.5 text-sm transition duration-300 pointer-coarse:py-2.5",
              scelto
                ? "bg-brand text-su-brand"
                : "text-tenue hover:bg-superficie-2 hover:text-testo",
            )}
          >
            <Icona
              className={classi(
                "h-[18px] w-[18px] transition duration-300",
                scelto ? "-rotate-12" : "group-hover:-rotate-12 group-hover:scale-110",
              )}
            />
            <span className="font-bold">{g.nome}</span>
            <span className="cifre hidden text-xs opacity-70 sm:inline">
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
  const regole = PER_GIOCO[gioco] ?? GIOCO_SCONOSCIUTO;
  const lingue = lingueDelGioco(gioco);
  const [testo, setTesto] = useState(iniziale);
  const [q, setQ] = useState(iniziale);
  const [filtri, setFiltri] = useState<Filtri>(NESSUN_FILTRO);
  const [fascia, setFascia] = useState({ min: "", max: "" });
  const [offset, setOffset] = useState(0);
  const [aperti, setAperti] = useState(false);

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

  // I filtri accesi, uno per gettone. L'ordine e la ricerca hanno già il loro posto nella barra.
  const nomeSet = elencoSet.dati?.find((s) => s.codice === filtri.set)?.nome;
  const gettoni: { chiave: string; testo: string; togli: () => void }[] = [];
  if (filtri.set) {
    gettoni.push({ chiave: "set", testo: nomeSet ?? filtri.set, togli: () => cambia("set", "") });
  }
  if (filtri.rarita) {
    gettoni.push({ chiave: "rarita", testo: filtri.rarita, togli: () => cambia("rarita", "") });
  }
  if (filtri.lingua) {
    const testo = `Lingua ${etichettaLingua(filtri.lingua)}`;
    gettoni.push({ chiave: "lingua", testo, togli: () => cambia("lingua", "") });
  }
  if (filtri.prezzoMin || filtri.prezzoMax) {
    gettoni.push({
      chiave: "prezzo",
      testo: `${filtri.prezzoMin || "0"} – ${filtri.prezzoMax || "∞"} €`,
      togli: () => {
        setFascia({ min: "", max: "" });
        setFiltri((f) => ({ ...f, prezzoMin: "", prezzoMax: "" }));
        setOffset(0);
      },
    });
  }
  if (filtri.sigillati) {
    gettoni.push({
      chiave: "sigillati",
      testo: "Sigillati",
      togli: () => cambia("sigillati", false),
    });
  }
  if (filtri.conVinted) {
    gettoni.push({ chiave: "vinted", testo: "Su Vinted", togli: () => cambia("conVinted", false) });
  }
  if (!filtri.conPrezzi) {
    const testo = "Anche senza prezzo";
    gettoni.push({ chiave: "prezzi", testo, togli: () => cambia("conPrezzi", true) });
  }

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
      <div className="entra mb-5 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <h1 className="titolo text-5xl uppercase sm:text-7xl">Catalogo</h1>
          <p className="mt-1.5 text-sm text-tenue">
            Prezzi CardTrader Near Mint
            {mostrate?.ultimo_aggiornamento
              ? `, aggiornati al ${mostrate.ultimo_aggiornamento}`
              : ""}
            .
            {regole.annunci && (
              <>
                {" "}
                Vinted: prezzi <b className="text-testo">richiesti</b>, non venduti.
              </>
            )}
            {gioco === "pokemon" &&
              " Senza reverse holo e prime edizioni, che costano un'altra cifra."}
            {gioco === "lorcana" && " Senza le foil, che costano un'altra cifra."}
          </p>
        </div>
        <SchedeGiochi giochi={giochi.dati ?? []} gioco={gioco} q={q} />
      </div>

      {/* Barra compatta: ricerca, ordine e il pulsante dei filtri. Su PC resta in vista scorrendo. */}
      <div className="entra mb-5 rounded-pannello border border-linea bg-superficie p-2 [--ordine:1] lg:sticky lg:top-[4.5rem] lg:z-10 lg:shadow-[0_12px_24px_-16px_rgb(0_0_0/0.6)]">
        <div className="flex flex-wrap gap-2">
          <div className="relative min-w-0 flex-[1_1_16rem]">
            <IconaCerca className="pointer-events-none absolute left-3.5 top-1/2 h-[18px] w-[18px] -translate-y-1/2 text-spento" />
            <Campo
              value={testo}
              onChange={(e) => setTesto(e.target.value)}
              placeholder={`Cerca (es. ${regole.esempio})`}
              aria-label="Cerca per nome o codice"
              type="search"
              enterKeyHint="search"
              autoComplete="off"
              autoCorrect="off"
              spellCheck={false}
              // Invio chiude la tastiera del telefono: i risultati sono già sotto.
              onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
              className="py-2.5 pl-10 pr-10 [&::-webkit-search-cancel-button]:hidden"
            />
            {testo && (
              <button
                type="button"
                onClick={() => setTesto("")}
                aria-label="Cancella la ricerca"
                className="absolute right-1 top-1/2 -translate-y-1/2 rounded-full p-2.5 text-spento transition hover:rotate-90 hover:text-testo"
              >
                <IconaChiudi className="h-4 w-4" />
              </button>
            )}
          </div>
          <div className="relative min-w-0 flex-[1_1_11rem] sm:flex-none">
            <IconaOrdina className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-spento" />
            <Selettore
              value={filtri.ordina}
              onChange={(e) => cambia("ordina", e.target.value)}
              aria-label="Ordina"
              title={
                filtri.ordina === "popolari"
                  ? "La fama è una stima: quante offerte ha una carta su CardTrader e quanto vale"
                  : undefined
              }
              className="w-full py-2.5 pl-9 sm:w-auto"
            >
              {ORDINAMENTI.map((o) => (
                <option key={o.valore} value={o.valore}>
                  {o.testo}
                </option>
              ))}
            </Selettore>
          </div>
          <button
            type="button"
            onClick={() => setAperti((a) => !a)}
            aria-expanded={aperti}
            aria-controls="pannello-filtri"
            className={classi(
              "flex shrink-0 items-center gap-2 rounded-full border px-4 py-2.5 text-sm font-bold transition",
              aperti
                ? "border-brand bg-brand text-su-brand"
                : "border-linea bg-superficie-2 text-testo hover:border-tenue",
            )}
          >
            <IconaFiltri
              className={classi("h-[18px] w-[18px] transition duration-300", aperti && "rotate-90")}
            />
            Filtri
            {gettoni.length > 0 && (
              <span
                key={gettoni.length}
                className={classi(
                  "cifre flex h-5 min-w-5 animate-pop items-center justify-center rounded-full px-1 text-[11px] leading-none",
                  aperti ? "bg-su-brand text-brand" : "bg-brand text-su-brand",
                )}
              >
                {gettoni.length}
              </span>
            )}
          </button>
        </div>

        {gettoni.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 px-1 pt-2">
            {gettoni.map((g) => (
              <Gettone key={g.chiave} onTogli={g.togli}>
                {g.testo}
              </Gettone>
            ))}
            <button
              type="button"
              onClick={azzera}
              className="px-2 py-1 text-xs font-bold text-tenue underline-offset-2 transition hover:text-testo hover:underline pointer-coarse:py-2"
            >
              Azzera tutto
            </button>
          </div>
        )}

        {/* Il pannello si apre e si chiude scorrendo: righe della griglia da 0 a 1fr. */}
        <div
          id="pannello-filtri"
          inert={!aperti}
          style={{ gridTemplateRows: aperti ? "1fr" : "0fr" }}
          className={classi(
            "grid transition-[grid-template-rows,opacity] duration-300 ease-out",
            aperti ? "opacity-100" : "opacity-0",
          )}
        >
          <div className="overflow-hidden">
            <div className="mt-2 grid gap-x-4 gap-y-3 border-t border-linea px-2 pb-1 pt-3 sm:grid-cols-2 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_13rem]">
              <label className="min-w-0">
                <Titoletto>Set</Titoletto>
                <Selettore
                  value={filtri.set}
                  onChange={(e) => cambia("set", e.target.value)}
                  className="w-full py-2"
                >
                  <option value="">Tutti i set (dai più famosi)</option>
                  {elencoSet.dati?.map((s) => (
                    <option key={s.codice} value={s.codice}>
                      {s.nome} ({s.n_carte})
                    </option>
                  ))}
                </Selettore>
              </label>
              <label className="min-w-0">
                <Titoletto>Rarità</Titoletto>
                <Selettore
                  value={filtri.rarita}
                  onChange={(e) => cambia("rarita", e.target.value)}
                  className="w-full py-2"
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
                <div className="flex w-full max-w-64 items-center gap-2">
                  <Campo
                    inputMode="decimal"
                    value={fascia.min}
                    onChange={(e) => setFascia((f) => ({ ...f, min: e.target.value }))}
                    placeholder="da"
                    className="min-w-0 flex-1 py-2 text-center"
                    aria-label="Prezzo minimo in euro"
                  />
                  <span className="text-spento">—</span>
                  <Campo
                    inputMode="decimal"
                    value={fascia.max}
                    onChange={(e) => setFascia((f) => ({ ...f, max: e.target.value }))}
                    placeholder="a"
                    className="min-w-0 flex-1 py-2 text-center"
                    aria-label="Prezzo massimo in euro"
                  />
                </div>
              </div>
              <div className="flex flex-wrap items-end justify-between gap-3 sm:col-span-2 lg:col-span-3">
                <div>
                  <Titoletto>Lingua</Titoletto>
                  <div className="flex flex-wrap gap-1.5">
                    {["", ...lingue].map((l) => (
                      <button
                        key={l || "tutte"}
                        type="button"
                        onClick={() => cambia("lingua", l)}
                        aria-pressed={filtri.lingua === l}
                        className={classi(
                          "rounded-full border-2 px-2.5 py-0.5 font-mono text-xs font-bold transition pointer-coarse:px-3.5 pointer-coarse:py-2",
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
                </div>
              </div>
              <p className="text-[11px] text-spento sm:col-span-2 lg:col-span-3">
                {filtri.ordina.startsWith("prezzo")
                  ? "Si ordina per il valore Near Mint più basso tra le lingue (o della lingua scelta): la mediana delle 3 offerte più basse su CardTrader."
                  : "Vendite e visite non sono pubbliche: la fama è una stima, da quante offerte ha una carta su CardTrader e da quanto vale."}
              </p>
            </div>
          </div>
        </div>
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
          "grid grid-cols-2 gap-2.5 transition-opacity sm:grid-cols-3 sm:gap-3 lg:grid-cols-4 xl:grid-cols-5",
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
