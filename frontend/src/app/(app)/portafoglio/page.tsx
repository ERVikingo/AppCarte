"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { IconaPiu } from "@/components/icone";
import {
  ErroreConRiprova,
  IllustrazioneCarte,
  RigaPosizione,
  SoloConAccesso,
  ordine,
  useSoldiConSegno,
} from "@/components/portafoglio";
import { Avviso, Filtro, Pannello, Segnaposto, Selettore, classi } from "@/components/ui";
import {
  type RigaPortafoglio,
  type Riepilogo,
  numero,
  useAdesso,
  useDatiUtente,
} from "@/lib/portafoglio";
import { useSoldi } from "@/lib/preferenze";

type Tipo = "tutte" | "carte" | "sigillati";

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
      <p className="mt-5 text-center text-xs text-spento">Puoi anche importare un CSV (presto)</p>
    </>
  );
}

function Riquadro({
  etichetta,
  valore,
  classe,
}: {
  etichetta: string;
  valore: string;
  classe?: string;
}) {
  return (
    <div className={classi("rounded-2xl border border-linea bg-superficie p-3.5 sm:p-5", classe)}>
      <div className="text-[10px] font-semibold uppercase tracking-[0.12em] text-tenue">
        {etichetta}
      </div>
      <div className="cifre titolo mt-1.5 truncate text-xl sm:text-3xl">{valore}</div>
    </div>
  );
}

function Elenco({ riepilogo, aggiunta }: { riepilogo: Riepilogo; aggiunta: number | null }) {
  const soldi = useSoldi();
  const segnato = useSoldiConSegno();
  const adesso = useAdesso();
  const [tipo, setTipo] = useState<Tipo>("tutte");
  const [come, setCome] = useState<Ordinamento>("valore");

  const profitto = numero(riepilogo.profitto_latente);
  const percento = numero(riepilogo.profitto_latente_percentuale);
  const nuova = idUltimaAggiunta(riepilogo.righe, adesso);
  const appenaAggiunta = riepilogo.righe.find((r) => r.posizione_id === aggiunta);
  // I prodotti sigillati non esistono ancora: tutte le posizioni sono carte singole.
  const righe = tipo === "sigillati" ? [] : ordina(riepilogo.righe, come);

  return (
    <>
      {appenaAggiunta && <Conferma riga={appenaAggiunta} />}
      <h1 className="entra titolo mb-5 text-5xl uppercase sm:text-7xl">Portafoglio</h1>

      <div className="entra grid grid-cols-3 gap-2 sm:gap-3" style={ordine(1)}>
        <Riquadro etichetta="Valore" valore={soldi(numero(riepilogo.valore_totale))} />
        <Riquadro etichetta="Costo" valore={soldi(numero(riepilogo.costo_valutato))} />
        <Riquadro
          etichetta={profitto < 0 ? "Perdita" : "Guadagno"}
          valore={segnato(profitto)}
          classe={profitto >= 0 ? "[&_.cifre]:text-su" : "[&_.cifre]:text-giu"}
        />
      </div>
      {percento !== null && (
        <p className="mt-2 text-right text-[11px] text-spento">
          {percento >= 0 ? "+" : ""}
          {percento.toLocaleString("it-IT")}% sul costo delle carte con un prezzo
        </p>
      )}

      <div
        className="entra mt-5 flex flex-wrap items-center gap-1.5 sm:gap-2"
        style={ordine(2)}
        role="group"
        aria-label="Filtra le posizioni"
      >
        <Filtro attivo={tipo === "tutte"} onCambio={() => setTipo("tutte")}>
          Tutte · {riepilogo.n_posizioni}
        </Filtro>
        <Filtro attivo={tipo === "carte"} onCambio={() => setTipo("carte")}>
          Carte
        </Filtro>
        <Filtro attivo={tipo === "sigillati"} onCambio={() => setTipo("sigillati")}>
          Sigillati
        </Filtro>
        <Selettore
          aria-label="Ordina"
          value={come}
          onChange={(e) => setCome(e.target.value as Ordinamento)}
          className="ml-auto px-3 py-1.5 text-xs font-bold"
        >
          {Object.entries(ORDINAMENTI).map(([valore, o]) => (
            <option key={valore} value={valore}>
              {o.testo}
            </option>
          ))}
        </Selettore>
      </div>

      {riepilogo.n_senza_prezzo > 0 && tipo !== "sigillati" && (
        <p className="mt-3 text-xs text-tenue">
          {riepilogo.n_senza_prezzo === 1
            ? "Una posizione non ha ancora un prezzo"
            : `${riepilogo.n_senza_prezzo} posizioni non hanno ancora un prezzo`}{" "}
          ({soldi(numero(riepilogo.costo_senza_prezzo))} di costo): restano fuori da valore e
          guadagno.
        </p>
      )}

      {tipo === "sigillati" ? (
        <div className="mt-4">
          <Avviso>
            Box, bustine e mazzi chiusi arrivano presto: per ora il portafoglio tiene le carte
            singole.
          </Avviso>
        </div>
      ) : (
        <ul className="mt-4 space-y-2">
          {righe.map((r, i) => (
            <RigaPosizione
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
        <IconaPiu className="h-4 w-4" /> Aggiungi un&apos;altra carta
      </Link>
    </>
  );
}

function ContenutoPortafoglio() {
  const parametri = useSearchParams();
  const aggiunta = Number(parametri.get("aggiunta")) || null;
  const { dati, errore, caricamento, ricarica } = useDatiUtente<Riepilogo>(
    "/api/portafoglio/riepilogo",
  );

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
  if (dati.n_posizioni === 0) {
    return (
      <>
        <h1 className="entra titolo mb-5 text-5xl uppercase sm:text-7xl">Portafoglio</h1>
        <Vuoto />
      </>
    );
  }
  return <Elenco riepilogo={dati} aggiunta={aggiunta} />;
}

export default function PaginaPortafoglio() {
  return (
    <main className="mx-auto w-full max-w-3xl">
      <SoloConAccesso prossima="/portafoglio">
        {/* useSearchParams() è noto solo a richiesta: Next.js vuole che stia dentro <Suspense>. */}
        <Suspense fallback={<Segnaposto className="h-96" />}>
          <ContenutoPortafoglio />
        </Suspense>
      </SoloConAccesso>
    </main>
  );
}
