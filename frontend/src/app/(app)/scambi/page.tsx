"use client";

import Link from "next/link";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import {
  ErroreConRiprova,
  IllustrazioneCarte,
  SoloConAccesso,
  ordine,
} from "@/components/portafoglio";
import { TesseraScambio } from "@/components/scambi";
import { Adesivo, Pannello, Segnaposto } from "@/components/ui";
import { useScambi } from "@/lib/scambi";

function iscriviAncora(avvisa: () => void) {
  window.addEventListener("hashchange", avvisa);
  return () => window.removeEventListener("hashchange", avvisa);
}

/** "#scambio-12" quando si arriva da una notifica (o dalla campanella). */
function useAncora(): string {
  return useSyncExternalStore(
    iscriviAncora,
    () => window.location.hash,
    () => "",
  );
}

function Contenuto() {
  const { dati, errore, caricamento, ricarica } = useScambi();
  const [storicoAperto, setStoricoAperto] = useState(false);

  // Gli scambi arrivano dopo il caricamento della pagina, quindi il browser non scorre da solo
  // fino a quello dell'indirizzo: lo si fa qui, una volta, aprendo lo storico se serve.
  const ancora = useAncora();
  const idAncora = /^#scambio-(\d+)$/.exec(ancora)?.[1];
  const nelloStoricoNascosto =
    idAncora !== undefined &&
    (dati?.storico.findIndex((s) => String(s.id) === idAncora) ?? -1) >= 3;
  const giaPortato = useRef<string | null>(null);
  useEffect(() => {
    if (!dati || idAncora === undefined || giaPortato.current === idAncora) return;
    const elemento = document.getElementById(`scambio-${idAncora}`);
    if (!elemento) return;
    giaPortato.current = idAncora;
    elemento.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [dati, idAncora, storicoAperto, nelloStoricoNascosto]);

  if (errore && !dati) return <ErroreConRiprova errore={errore} onRiprova={ricarica} />;
  if (caricamento && !dati) {
    return (
      <div className="space-y-5">
        <Segnaposto className="h-64 rounded-pannello" />
        <Segnaposto className="h-64 rounded-pannello" />
      </div>
    );
  }
  if (!dati) return null;

  if (dati.in_corso.length === 0 && dati.storico.length === 0) {
    return (
      <Pannello className="quadretti entra py-12 text-center">
        <IllustrazioneCarte />
        <h2 className="font-pennarello mt-6 text-xl text-pesca">Ancora nessuno scambio</h2>
        <p className="mx-auto mt-2 max-w-sm text-sm text-tenue">
          Apri il profilo di un amico e premi &quot;Proponi uno scambio&quot;: scegli cosa dai, cosa
          chiedi e l&apos;eventuale conguaglio. Se accetta, i portafogli si aggiornano da soli.
        </p>
        <Link
          href="/amici"
          className="mt-7 inline-flex rounded-full border-2 border-ombra bg-brand px-7 py-3.5 text-base font-extrabold text-su-brand shadow-[4px_4px_0_0_var(--ombra)] transition hover:-translate-y-0.5"
        >
          Vai agli amici
        </Link>
      </Pannello>
    );
  }

  const storico = storicoAperto || nelloStoricoNascosto ? dati.storico : dati.storico.slice(0, 3);
  return (
    <div className="space-y-9">
      <section className="entra" style={ordine(1)}>
        <h2 className="mb-4 text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
          In corso ({dati.in_corso.length})
        </h2>
        {dati.in_corso.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-linea p-6 text-center text-sm text-tenue">
            Nessuno scambio aperto.
          </p>
        ) : (
          <ul className="space-y-7 pt-2">
            {dati.in_corso.map((s, i) => (
              <TesseraScambio key={s.id} scambio={s} indice={i} />
            ))}
          </ul>
        )}
      </section>

      {dati.storico.length > 0 && (
        <section className="entra" style={ordine(2)}>
          <h2 className="mb-4 text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
            Storico ({dati.storico.length})
          </h2>
          <ul className="space-y-7 pt-2 opacity-90">
            {storico.map((s, i) => (
              <TesseraScambio key={s.id} scambio={s} indice={i + 1} />
            ))}
          </ul>
          {dati.storico.length > storico.length && (
            <button
              type="button"
              onClick={() => setStoricoAperto(true)}
              className="mt-4 text-sm font-bold underline underline-offset-4"
            >
              Mostra tutto lo storico
            </button>
          )}
        </section>
      )}
    </div>
  );
}

function Testata() {
  const { dati } = useScambi();
  const n = dati?.da_rispondere ?? 0;
  return (
    <div className="entra mb-6 flex flex-wrap items-end justify-between gap-4">
      <h1 className="titolo text-6xl uppercase sm:text-8xl">Scambi</h1>
      {n > 0 && (
        <Adesivo tono="brand" inclinazione={-4}>
          {n === 1 ? "1 aspetta te!" : `${n} aspettano te!`}
        </Adesivo>
      )}
    </div>
  );
}

export default function PaginaScambi() {
  return (
    <main className="mx-auto w-full max-w-3xl">
      <Testata />
      <SoloConAccesso
        prossima="/scambi"
        messaggio="Accedi per proporre scambi ai tuoi amici e tenere lo storico."
      >
        <Contenuto />
      </SoloConAccesso>
    </main>
  );
}
