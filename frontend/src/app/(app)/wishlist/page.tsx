"use client";

import Link from "next/link";
import { useState } from "react";
import { IconaCerca } from "@/components/icone";
import {
  ErroreConRiprova,
  IllustrazioneCarte,
  SoloConAccesso,
  ordine,
} from "@/components/portafoglio";
import { Adesivo, Filtro, Pannello, Segnaposto } from "@/components/ui";
import { RiquadroDesiderio } from "@/components/wishlist";
import { useWishlist } from "@/lib/wishlist";

function Contenuto() {
  const { dati, errore, caricamento, ricarica } = useWishlist();
  const [soloSotto, setSoloSotto] = useState(false);

  if (errore && !dati) return <ErroreConRiprova errore={errore} onRiprova={ricarica} />;
  if (caricamento && !dati) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {Array.from({ length: 3 }, (_, i) => (
          <Segnaposto key={i} className="h-48 rounded-pannello" />
        ))}
      </div>
    );
  }
  if (!dati || dati.n_voci === 0) {
    return (
      <Pannello className="quadretti entra py-12 text-center" style={ordine(1)}>
        <IllustrazioneCarte />
        <h2 className="font-pennarello mt-6 text-xl text-cielo">Ancora vuota</h2>
        <p className="mx-auto mt-2 max-w-sm text-sm text-tenue">
          Apri una carta che vuoi e premi la stella: scegli lingua, condizione e il prezzo a cui la
          compreresti. Qui vedi quando ci arriva.
        </p>
        <Link
          href="/carte"
          className="mt-7 inline-flex items-center gap-2 rounded-full border-2 border-ombra bg-brand px-7 py-3.5 text-base font-extrabold text-su-brand shadow-[4px_4px_0_0_var(--ombra)] transition hover:-translate-y-0.5"
        >
          <IconaCerca className="h-4 w-4" /> Cerca nel catalogo
        </Link>
      </Pannello>
    );
  }

  const voci = soloSotto ? dati.voci.filter((v) => v.sotto_target) : dati.voci;
  return (
    <>
      <div className="entra mb-5 flex flex-wrap items-center gap-2" style={ordine(1)}>
        <Filtro attivo={!soloSotto} onCambio={() => setSoloSotto(false)}>
          Tutte · {dati.n_voci}
        </Filtro>
        <Filtro attivo={soloSotto} onCambio={() => setSoloSotto(true)}>
          Sotto target · {dati.n_sotto_target}
        </Filtro>
      </div>
      {voci.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-linea p-6 text-center text-sm text-tenue">
          Nessuna carta è ancora sotto il tuo prezzo target.
        </p>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {voci.map((voce, i) => (
            <RiquadroDesiderio key={voce.id} voce={voce} ordine={Math.min(i + 2, 10)} />
          ))}
        </div>
      )}
      <p className="mt-6 text-[11px] text-spento">
        Prezzi: mediana delle 3 offerte più basse su CardTrader nella lingua e condizione scelte
        (con &quot;Tutte&quot; la lingua più economica). Quando una carta scende sotto il target ti
        avviso nella campanella e, se le attivi dal{" "}
        <Link href="/profilo#notifiche" className="underline underline-offset-2 hover:text-testo">
          profilo
        </Link>
        , sul telefono.
      </p>
    </>
  );
}

function Testata() {
  const { dati } = useWishlist();
  return (
    <div className="entra mb-6 flex flex-wrap items-end justify-between gap-4">
      <h1 className="titolo text-6xl uppercase sm:text-8xl">Wishlist</h1>
      {dati && dati.n_sotto_target > 0 && (
        <Adesivo tono="brand" inclinazione={-4}>
          {dati.n_sotto_target === 1
            ? "1 carta sotto target!"
            : `${dati.n_sotto_target} carte sotto target!`}
        </Adesivo>
      )}
    </div>
  );
}

export default function PaginaWishlist() {
  return (
    <main className="mx-auto w-full max-w-7xl">
      <Testata />
      <SoloConAccesso
        prossima="/wishlist"
        messaggio="Accedi per salvare le carte che vuoi e vedere quando scendono sotto il tuo prezzo."
      >
        <Contenuto />
      </SoloConAccesso>
    </main>
  );
}
