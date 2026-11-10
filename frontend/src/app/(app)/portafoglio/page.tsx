"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { IconaCerca, IconaChiudi, IconaPiu } from "@/components/icone";
import {
  CartaPortafoglio,
  ErroreConRiprova,
  IllustrazioneCarte,
  PiuPreziose,
  SoloConAccesso,
  ordine,
} from "@/components/portafoglio";
import { Campo, Pannello, Segnaposto, Selettore } from "@/components/ui";
import { RigaVendita } from "@/components/vendite";
import {
  type RigaPortafoglio,
  type Riepilogo,
  type RiepilogoVendite,
  numero,
  useAdesso,
  useDatiUtente,
} from "@/lib/portafoglio";

/**
 * Le "pagine" del portafoglio: tutto, solo carte raw, solo gradate, solo sigillati. Stanno
 * nell'indirizzo (?vista=gradate), così si possono aprire e condividere una per una.
 */
type Vista = "tutto" | "raw" | "gradate" | "sigillati" | "vendite";

const VISTE: { chiave: Vista; testo: string }[] = [
  { chiave: "tutto", testo: "Tutto" },
  { chiave: "raw", testo: "Raw" },
  { chiave: "gradate", testo: "Gradate" },
  { chiave: "sigillati", testo: "Sigillati" },
  { chiave: "vendite", testo: "Vendite" },
];

function vistaDa(testo: string | null): Vista {
  return VISTE.find((v) => v.chiave === testo)?.chiave ?? "tutto";
}

function inVista(riga: RigaPortafoglio, vista: Vista): boolean {
  if (vista === "gradate") return riga.grading !== null;
  if (vista === "sigillati") return riga.tipo !== "carta";
  if (vista === "raw") return riga.tipo === "carta" && riga.grading === null;
  return true;
}

const VUOTA: Record<Vista, string> = {
  tutto: "",
  raw: "Nessuna carta raw nel portafoglio.",
  gradate:
    "Nessuna carta gradata. Quando ne aggiungi una (scegli «Gradata» nel modulo) compare qui.",
  sigillati: "Nessun prodotto sigillato. Cerca un box o una bustina nel catalogo e aggiungilo.",
  vendite:
    "Nessuna vendita registrata. Apri un acquisto dal portafoglio e premi «Registra una vendita».",
};

const ORDINAMENTI = {
  valore: { testo: "Valore ↓", confronta: (a: number, b: number) => b - a },
  valore_su: { testo: "Valore ↑", confronta: (a: number, b: number) => a - b },
  profitto: { testo: "Guadagno ↓", confronta: (a: number, b: number) => b - a },
  recenti: { testo: "Più recenti", confronta: (a: number, b: number) => b - a },
} as const;
type Ordinamento = keyof typeof ORDINAMENTI;

// Una carta è "nuova" se è l'ultima aggiunta e l'hai messa da meno di un giorno.
const NUOVA_PER_MS = 24 * 3_600_000;

function ordina(righe: RigaPortafoglio[], come: Ordinamento): RigaPortafoglio[] {
  const misura = (r: RigaPortafoglio): number | null => {
    if (come === "profitto") return numero(r.profitto);
    if (come === "recenti") return r.creato_il ? Date.parse(r.creato_il) : r.posizione_id;
    return numero(r.valore);
  };
  // Le righe senza prezzo restano sempre in fondo.
  return [...righe].sort((a, b) => {
    const [x, y] = [misura(a), misura(b)];
    if (x === null || y === null) return x === null ? (y === null ? 0 : 1) : -1;
    return ORDINAMENTI[come].confronta(x, y);
  });
}

function idUltimaAggiunta(righe: RigaPortafoglio[], adesso: number | null): number | null {
  if (adesso === null) return null;
  let ultima: RigaPortafoglio | null = null;
  for (const r of righe) {
    if (r.creato_il && (!ultima?.creato_il || r.creato_il > ultima.creato_il)) ultima = r;
  }
  if (!ultima?.creato_il || adesso - Date.parse(ultima.creato_il) > NUOVA_PER_MS) return null;
  return ultima.posizione_id;
}

/** Barra lime in alto dopo un salvataggio: "✓ Shanks aggiunta al portafoglio · vedi". */
function Conferma({ riga }: { riga: RigaPortafoglio }) {
  const [chiusa, setChiusa] = useState(false);
  if (chiusa) return null;
  return (
    <div
      role="status"
      className="animate-apri mb-5 flex items-center gap-3 rounded-2xl border-2 border-ombra bg-brand px-4 py-3 text-sm font-bold text-su-brand shadow-[3px_3px_0_0_var(--ombra)]"
    >
      <span className="min-w-0 flex-1 truncate">✓ {riga.nome} aggiunta al portafoglio</span>
      <Link
        href={`/portafoglio/${riga.posizione_id}`}
        className="-my-2 shrink-0 py-2 underline underline-offset-2"
      >
        vedi
      </Link>
      <button
        type="button"
        onClick={() => setChiusa(true)}
        aria-label="Chiudi"
        className="-my-2 -mr-2 flex h-10 w-10 shrink-0 items-center justify-center text-lg leading-none opacity-60 hover:opacity-100"
      >
        ×
      </button>
    </div>
  );
}

function Vuoto() {
  return (
    <>
      <Pannello className="quadretti entra py-12 text-center" style={ordine(1)}>
        <IllustrazioneCarte />
        <h2 className="font-pennarello mt-6 text-xl text-cielo">Ancora vuoto</h2>
        <p className="mx-auto mt-2 max-w-xs text-sm text-tenue">
          Aggiungi la prima carta che possiedi: ti diciamo quanto vale oggi e come cambia nel tempo.
        </p>
        <Link
          href="/portafoglio/nuovo"
          className="mt-7 inline-flex items-center gap-2 rounded-full border-2 border-ombra bg-brand px-7 py-3.5 text-base font-extrabold text-su-brand shadow-[4px_4px_0_0_var(--ombra)] transition hover:-translate-y-0.5"
        >
          <IconaPiu className="h-4 w-4" /> Aggiungi una carta
        </Link>
      </Pannello>
    </>
  );
}

/** Senza accenti e in minuscolo, per cercare "pokemon" e trovare "Pokémon". */
function normalizza(testo: string): string {
  return testo
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

function Elenco({
  riepilogo,
  aggiunta,
  vista,
}: {
  riepilogo: Riepilogo;
  aggiunta: number | null;
  vista: Vista;
}) {
  const adesso = useAdesso();
  const router = useRouter();
  const [come, setCome] = useState<Ordinamento>("valore");
  const [testo, setTesto] = useState("");
  const venditeDati = useDatiUtente<RiepilogoVendite>("/api/portafoglio/vendite").dati;
  const eVendite = vista === "vendite";

  const nelleViste = riepilogo.righe.filter((r) => inVista(r, vista));
  const nuova = idUltimaAggiunta(riepilogo.righe, adesso);
  const appenaAggiunta = riepilogo.righe.find((r) => r.posizione_id === aggiunta);
  const cerca = normalizza(testo);
  const righe = ordina(
    nelleViste.filter(
      (r) => !cerca || normalizza(`${r.nome} ${r.codice} ${r.set_nome ?? ""}`).includes(cerca),
    ),
    come,
  );

  function vaiA(nuovaVista: Vista) {
    router.replace(nuovaVista === "tutto" ? "/portafoglio" : `/portafoglio?vista=${nuovaVista}`, {
      scroll: false,
    });
  }

  return (
    <>
      {appenaAggiunta && <Conferma riga={appenaAggiunta} />}
      <div className="entra mb-5 flex flex-wrap items-end justify-between gap-3">
        <h1 className="titolo text-5xl uppercase sm:text-7xl">Portafoglio</h1>
        <Link
          href="/portafoglio/nuovo"
          className="flex items-center gap-2 rounded-full border-2 border-ombra bg-brand px-5 py-2.5 text-sm font-extrabold text-su-brand shadow-[3px_3px_0_0_var(--ombra)] transition hover:-translate-y-0.5"
        >
          <IconaPiu className="h-4 w-4" /> Aggiungi
        </Link>
      </div>

      {!eVendite && vista !== "sigillati" && (
        <div className="entra" style={ordine(2)}>
          <PiuPreziose righe={nelleViste} />
        </div>
      )}

      <div className="entra mt-5" style={ordine(3)}>
        <div className="flex flex-wrap gap-2">
          {/* Tutto, raw, gradate, sigillati, vendite: una tendina invece di una fila di bottoni. */}
          <Selettore
            aria-label="Cosa mostrare"
            value={vista}
            onChange={(e) => vaiA(e.target.value as Vista)}
            className="min-w-0 py-2.5 font-bold max-sm:flex-1"
          >
            {VISTE.map((v) => {
              const quante =
                v.chiave === "vendite"
                  ? (venditeDati?.n_vendite ?? 0)
                  : riepilogo.righe.filter((r) => inVista(r, v.chiave)).length;
              return (
                <option key={v.chiave} value={v.chiave}>
                  {v.testo} · {quante}
                </option>
              );
            })}
          </Selettore>
          {!eVendite && (
            <div className="relative min-w-0 flex-[1_1_14rem] max-sm:basis-full">
              <IconaCerca className="pointer-events-none absolute left-3.5 top-1/2 h-[18px] w-[18px] -translate-y-1/2 text-spento" />
              <Campo
                value={testo}
                onChange={(e) => setTesto(e.target.value)}
                placeholder="Cerca nel portafoglio"
                aria-label="Cerca nel portafoglio per nome, codice o set"
                type="search"
                enterKeyHint="search"
                autoComplete="off"
                autoCorrect="off"
                spellCheck={false}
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
          )}
          {!eVendite && (
            <Selettore
              aria-label="Ordina"
              value={come}
              onChange={(e) => setCome(e.target.value as Ordinamento)}
              className="min-w-0 py-2.5 max-sm:order-first max-sm:flex-1"
            >
              {Object.entries(ORDINAMENTI).map(([valore, o]) => (
                <option key={valore} value={valore}>
                  {o.testo}
                </option>
              ))}
            </Selettore>
          )}
        </div>
      </div>

      {eVendite ? (
        venditeDati === undefined || venditeDati === null ? (
          <Segnaposto className="mt-4 h-20" />
        ) : venditeDati.vendite.length === 0 ? (
          <p className="mt-4 rounded-2xl border border-dashed border-linea p-6 text-center text-sm text-tenue">
            {VUOTA.vendite}
          </p>
        ) : (
          <ul className="mt-4 space-y-2">
            {venditeDati.vendite.map((v) => (
              <RigaVendita key={v.id} vendita={v} href={`/portafoglio/${v.acquisto_id}`} />
            ))}
          </ul>
        )
      ) : righe.length === 0 ? (
        <p className="mt-4 rounded-2xl border border-dashed border-linea p-6 text-center text-sm text-tenue">
          {cerca ? "Nessuna carta del portafoglio con questo nome o codice." : VUOTA[vista]}
        </p>
      ) : (
        <ul className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {righe.map((r, i) => (
            <CartaPortafoglio
              key={r.posizione_id}
              riga={r}
              nuova={r.posizione_id === nuova}
              posizione={i}
            />
          ))}
        </ul>
      )}

      <Link
        href="/portafoglio/nuovo"
        className="mt-3 flex items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-linea py-4 text-sm font-bold text-tenue transition hover:border-brand hover:text-testo"
      >
        <IconaPiu className="h-4 w-4" /> Aggiungi un altro acquisto
      </Link>
    </>
  );
}

function ContenutoPortafoglio() {
  const parametri = useSearchParams();
  const aggiunta = Number(parametri.get("aggiunta")) || null;
  const vista = vistaDa(parametri.get("vista"));
  const { dati, errore, caricamento, ricarica } = useDatiUtente<Riepilogo>(
    "/api/portafoglio/riepilogo",
  );
  // Chi ha venduto tutto non ha più posizioni ma ha ancora le vendite da vedere.
  const vendite = useDatiUtente<RiepilogoVendite>("/api/portafoglio/vendite").dati;

  if (errore) return <ErroreConRiprova errore={errore} onRiprova={ricarica} />;
  if (caricamento || !dati) {
    return (
      <div className="space-y-3">
        <Segnaposto className="h-16 w-2/3" />
        <div className="grid grid-cols-3 gap-2">
          {[0, 1, 2].map((i) => (
            <Segnaposto key={i} className="h-24" />
          ))}
        </div>
        {[0, 1, 2, 3].map((i) => (
          <Segnaposto key={i} className="h-20" />
        ))}
      </div>
    );
  }
  if (dati.n_posizioni === 0 && !(vendite && vendite.n_vendite > 0)) {
    return (
      <>
        <h1 className="entra titolo mb-5 text-5xl uppercase sm:text-7xl">Portafoglio</h1>
        <Vuoto />
      </>
    );
  }
  return <Elenco riepilogo={dati} aggiunta={aggiunta} vista={vista} />;
}

export default function PaginaPortafoglio() {
  return (
    <main className="mx-auto w-full max-w-5xl">
      <SoloConAccesso prossima="/portafoglio">
        {/* useSearchParams() è noto solo a richiesta: Next.js vuole che stia dentro <Suspense>. */}
        <Suspense fallback={<Segnaposto className="h-96" />}>
          <ContenutoPortafoglio />
        </Suspense>
      </SoloConAccesso>
    </main>
  );
}
