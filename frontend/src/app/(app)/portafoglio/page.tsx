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
  useSoldiConSegno,
} from "@/components/portafoglio";
import { Campo, Filtro, Pannello, Segnaposto, Selettore, classi } from "@/components/ui";
import { RigaVendita } from "@/components/vendite";
import {
  type RigaPortafoglio,
  type Riepilogo,
  type RiepilogoVendite,
  numero,
  useAdesso,
  useDatiUtente,
} from "@/lib/portafoglio";
import { useSoldi } from "@/lib/preferenze";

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

/** Valore, costo e guadagno delle sole posizioni di una vista (solo quelle con un prezzo). */
function totali(righe: RigaPortafoglio[]) {
  let valore = 0;
  let costo = 0;
  let profitto = 0;
  for (const r of righe) {
    const v = numero(r.valore);
    if (v === null) continue;
    valore += v;
    costo += numero(r.costo);
    profitto += numero(r.profitto) ?? 0;
  }
  return { valore, costo, profitto, percento: costo > 0 ? (profitto / costo) * 100 : null };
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
      <Link href={`/portafoglio/${riga.posizione_id}`} className="underline underline-offset-2">
        vedi
      </Link>
      <button
        type="button"
        onClick={() => setChiusa(true)}
        aria-label="Chiudi"
        className="text-lg leading-none opacity-60 hover:opacity-100"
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
          Aggiungi la prima carta che possiedi: ti diciamo quanto vale oggi e quanto ci guadagni se
          la vendi.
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

/** Una barra orizzontale del riepilogo: quanto vale e quanto hai speso, sulla stessa scala. */
function Barra({ etichetta, quota, classe }: { etichetta: string; quota: number; classe: string }) {
  return (
    <div className="flex items-center gap-3">
      <span className="w-12 shrink-0 text-[10px] font-semibold uppercase tracking-[0.12em] text-tenue">
        {etichetta}
      </span>
      <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-superficie-2">
        <div
          className={classi("h-full rounded-full transition-[width] duration-700 ease-out", classe)}
          style={{ width: `${Math.max(2, Math.min(100, quota * 100))}%` }}
        />
      </div>
    </div>
  );
}

/** In alto: quanto vale la collezione, quanto hai speso finora e quanto ci guadagni. */
function QuadroCollezione({
  valore,
  costo,
  profitto,
  percento,
  eVendite,
}: {
  valore: number;
  costo: number;
  profitto: number;
  percento: number | null;
  eVendite: boolean;
}) {
  const soldi = useSoldi();
  const segnato = useSoldiConSegno();
  const massimo = Math.max(valore, costo, 1);
  const su = profitto >= 0;
  return (
    <div
      className="entra grid gap-3 sm:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]"
      style={ordine(1)}
    >
      <div className="quadretti rounded-pannello border border-linea bg-superficie p-5">
        <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
          {eVendite ? "Incassato dalle vendite" : "Valore della collezione"}
        </div>
        <div className="cifre titolo mt-2 truncate text-5xl sm:text-6xl">{soldi(valore)}</div>
        <div className="mt-5 space-y-2">
          <Barra
            etichetta={eVendite ? "Incasso" : "Vale"}
            quota={valore / massimo}
            classe="bg-brand"
          />
          <Barra etichetta="Speso" quota={costo / massimo} classe="bg-tenue" />
        </div>
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-1">
        <div className="rounded-pannello border border-linea bg-superficie p-4 sm:p-5">
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
            {eVendite ? "Costo delle copie vendute" : "Speso finora"}
          </div>
          <div className="cifre titolo mt-1.5 truncate text-2xl sm:text-3xl">{soldi(costo)}</div>
        </div>
        <div
          className={classi(
            "rounded-pannello border p-4 sm:p-5",
            su ? "border-su/30 bg-su-tenue" : "border-giu/30 bg-giu-tenue",
          )}
        >
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
            {eVendite ? "Guadagno realizzato" : su ? "Sei in guadagno" : "Sei in perdita"}
          </div>
          <div
            className={classi(
              "cifre titolo mt-1.5 truncate text-2xl sm:text-3xl",
              su ? "text-su" : "text-giu",
            )}
          >
            {segnato(profitto)}
          </div>
          {percento !== null && (
            <div className={classi("cifre mt-1 text-xs font-bold", su ? "text-su" : "text-giu")}>
              {su ? "↗" : "↘"} {percento >= 0 ? "+" : "−"}
              {Math.abs(percento).toLocaleString("it-IT", { maximumFractionDigits: 1 })}% su quanto
              hai speso
            </div>
          )}
        </div>
      </div>
    </div>
  );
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
  const soldi = useSoldi();
  const adesso = useAdesso();
  const router = useRouter();
  const [come, setCome] = useState<Ordinamento>("valore");
  const [testo, setTesto] = useState("");
  const venditeDati = useDatiUtente<RiepilogoVendite>("/api/portafoglio/vendite").dati;
  const eVendite = vista === "vendite";

  const nelleViste = riepilogo.righe.filter((r) => inVista(r, vista));
  const posizioni = totali(nelleViste);
  const realizzato = venditeDati ? numero(venditeDati.profitto_realizzato) : 0;
  const { valore, costo, profitto, percento } = eVendite
    ? {
        // Incassato = ricavo meno le spese di vendita; il guadagno è già al netto di tutto
        valore: venditeDati ? numero(venditeDati.ricavo) - numero(venditeDati.spese) : 0,
        costo: venditeDati ? numero(venditeDati.costo) : 0,
        profitto: realizzato,
        percento: venditeDati ? numero(venditeDati.profitto_realizzato_percentuale) : null,
      }
    : posizioni;
  const nuova = idUltimaAggiunta(riepilogo.righe, adesso);
  const appenaAggiunta = riepilogo.righe.find((r) => r.posizione_id === aggiunta);
  const cerca = normalizza(testo);
  const righe = ordina(
    nelleViste.filter(
      (r) => !cerca || normalizza(`${r.nome} ${r.codice} ${r.set_nome ?? ""}`).includes(cerca),
    ),
    come,
  );
  const senzaPrezzo = nelleViste.filter((r) => r.valore === null);
  const costoSenzaPrezzo = senzaPrezzo.reduce((somma, r) => somma + numero(r.costo), 0);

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

      <QuadroCollezione
        valore={valore}
        costo={costo}
        profitto={profitto}
        percento={percento}
        eVendite={eVendite}
      />

      {senzaPrezzo.length > 0 && !eVendite && (
        <p className="mt-2 text-xs text-tenue">
          {senzaPrezzo.length === 1
            ? "Una posizione non ha ancora un prezzo"
            : `${senzaPrezzo.length} posizioni non hanno ancora un prezzo`}{" "}
          ({soldi(costoSenzaPrezzo)} di costo): restano fuori da valore e guadagno.
        </p>
      )}

      {!eVendite && vista !== "sigillati" && (
        <div className="entra mt-5" style={ordine(2)}>
          <PiuPreziose righe={nelleViste} />
        </div>
      )}

      <div className="entra mt-5 space-y-3" style={ordine(3)}>
        <div
          className="flex flex-wrap items-center gap-1.5 sm:gap-2"
          role="group"
          aria-label="Vista del portafoglio"
        >
          {VISTE.map((v) => {
            const quante =
              v.chiave === "vendite"
                ? (venditeDati?.n_vendite ?? 0)
                : riepilogo.righe.filter((r) => inVista(r, v.chiave)).length;
            return (
              <Filtro key={v.chiave} attivo={vista === v.chiave} onCambio={() => vaiA(v.chiave)}>
                {v.testo} · {quante}
              </Filtro>
            );
          })}
        </div>
        {!eVendite && (
          <div className="flex flex-wrap gap-2">
            <div className="relative min-w-0 flex-[1_1_14rem]">
              <IconaCerca className="pointer-events-none absolute left-3.5 top-1/2 h-[18px] w-[18px] -translate-y-1/2 text-spento" />
              <Campo
                value={testo}
                onChange={(e) => setTesto(e.target.value)}
                placeholder="Cerca nel portafoglio"
                aria-label="Cerca nel portafoglio per nome, codice o set"
                className="py-2.5 pl-10 pr-9"
              />
              {testo && (
                <button
                  type="button"
                  onClick={() => setTesto("")}
                  aria-label="Cancella la ricerca"
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-full p-1 text-spento transition hover:rotate-90 hover:text-testo"
                >
                  <IconaChiudi className="h-4 w-4" />
                </button>
              )}
            </div>
            <Selettore
              aria-label="Ordina"
              value={come}
              onChange={(e) => setCome(e.target.value as Ordinamento)}
              className="py-2.5"
            >
              {Object.entries(ORDINAMENTI).map(([valore, o]) => (
                <option key={valore} value={valore}>
                  {o.testo}
                </option>
              ))}
            </Selettore>
          </div>
        )}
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
