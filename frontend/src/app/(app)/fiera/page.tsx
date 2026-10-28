"use client";

import { CondividiFiera, ListaFieraVista } from "@/components/fiera";
import { ErroreConRiprova, SoloConAccesso, ordine } from "@/components/portafoglio";
import { Adesivo, Segnaposto } from "@/components/ui";
import { quandoSalvata, useFiera } from "@/lib/fiera";
import { numero } from "@/lib/portafoglio";
import { useSoldi } from "@/lib/preferenze";

function dataBreve(iso: string): string {
  return new Date(`${iso}T12:00:00`).toLocaleDateString("it-IT", {
    day: "numeric",
    month: "short",
  });
}

function Contenuto() {
  const { dati, offlineDal, caricamento, errore, serveAccesso, ricarica } = useFiera();
  const soldi = useSoldi();

  if (serveAccesso) {
    return (
      <SoloConAccesso
        prossima="/fiera"
        messaggio="Accedi per avere in tasca doppioni e carte cercate, anche senza rete."
      >
        {null}
      </SoloConAccesso>
    );
  }
  if (errore && !dati) return <ErroreConRiprova errore={errore} onRiprova={ricarica} />;
  if (!dati) {
    return (
      <div className="space-y-3">
        <Segnaposto className="h-14 rounded-full" />
        <Segnaposto className="h-11 rounded-full" />
        {Array.from({ length: 4 }, (_, i) => (
          <Segnaposto key={i} className="h-24" />
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div
        className="entra flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-tenue"
        style={ordine(1)}
      >
        {dati.data_prezzi && <span>Prezzi CardTrader del {dataBreve(dati.data_prezzi)}</span>}
        {numero(dati.valore_doppioni) > 0 && (
          <span>
            Doppioni: <b className="text-testo">{soldi(numero(dati.valore_doppioni))}</b>
          </span>
        )}
        {caricamento && <span className="animate-pulse">aggiorno…</span>}
      </div>

      {offlineDal && (
        <div
          role="status"
          className="entra rounded-2xl border-2 border-dashed border-avviso/60 bg-avviso-tenue px-4 py-3 text-sm"
          style={ordine(1)}
        >
          <b>Senza rete:</b> lista salvata {quandoSalvata(offlineDal)}. I prezzi si aggiornano
          appena torna la connessione.
        </div>
      )}

      <div className="entra" style={ordine(2)}>
        <ListaFieraVista doppioni={dati.doppioni} cercati={dati.cercati} mostraTarget />
      </div>

      <div className="entra" style={ordine(3)}>
        <CondividiFiera condivisione={dati.condivisione} offline={offlineDal !== null} />
      </div>
    </div>
  );
}

function Testata() {
  const { offlineDal } = useFiera();
  return (
    <div className="entra mb-5 flex items-end justify-between gap-4">
      <h1 className="titolo text-6xl uppercase sm:text-8xl">Fiera</h1>
      <Adesivo tono={offlineDal ? "pesca" : "brand"} inclinazione={-5} mano>
        {offlineDal ? "offline" : "pronta!"}
      </Adesivo>
    </div>
  );
}

export default function PaginaFiera() {
  return (
    <main className="mx-auto w-full max-w-2xl">
      <Testata />
      <Contenuto />
    </main>
  );
}
