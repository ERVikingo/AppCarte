"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useMemo } from "react";
import { BottoneAggiungiAmico } from "@/components/amici";
import { ListaFieraVista } from "@/components/fiera";
import { ordine } from "@/components/portafoglio";
import { Adesivo, Avviso, Segnaposto, classi } from "@/components/ui";
import { API_URL } from "@/lib/api";
import { type Doppione, scambi, useFiera, useListaCondivisa } from "@/lib/fiera";
import { useSessione } from "@/lib/sessione";

/** Chi apre il link e ha l'app vede subito cosa potete scambiarvi. */
function Scambi({
  dalloro,
  damme,
  nome,
}: {
  dalloro: Doppione[];
  damme: Doppione[];
  nome: string;
}) {
  const vuoto = dalloro.length === 0 && damme.length === 0;
  return (
    <div
      className={classi(
        "quadretti grana rounded-pannello border-2 border-ombra p-4 text-ombra shadow-[4px_4px_0_0_var(--ombra)]",
        vuoto ? "bg-superficie-3 text-testo" : "bg-brand",
      )}
    >
      <div className="font-pennarello text-xl">
        {vuoto ? "Per ora niente scambi" : "Scambi possibili!"}
      </div>
      {vuoto ? (
        <p className="mt-1 text-sm opacity-80">
          Nessun doppione di {nome} è nella tua wishlist, e nessun tuo doppione è tra i suoi
          cercati. Dai comunque un&apos;occhiata alla lista.
        </p>
      ) : (
        <ul className="mt-2 space-y-1 text-sm">
          {dalloro.length > 0 && (
            <li>
              <b>{dalloro.length}</b>{" "}
              {dalloro.length === 1 ? "carta che cerchi" : "carte che cerchi"} tra i suoi doppioni:{" "}
              {dalloro.map((d) => d.nome).join(", ")}
            </li>
          )}
          {damme.length > 0 && (
            <li>
              <b>{damme.length}</b>{" "}
              {damme.length === 1 ? "tuo doppione che cerca" : "tuoi doppioni che cerca"}:{" "}
              {damme.map((d) => d.nome).join(", ")}
            </li>
          )}
        </ul>
      )}
    </div>
  );
}

function Contenuto() {
  const { token } = useParams<{ token: string }>();
  const { dati, errore, caricamento } = useListaCondivisa(token);
  const { fase } = useSessione();
  const mia = useFiera();
  // Il proprio link: niente "scambi" con se stessi, solo l'anteprima di cosa vedono gli altri.
  const tua = mia.dati?.condivisione?.token === token;

  const incrocio = useMemo(
    () => (dati && mia.dati && !tua ? scambi(mia.dati, dati) : null),
    [dati, mia.dati, tua],
  );
  const evidenziaDoppioni = useMemo(
    () => new Map(incrocio?.dalloro.map((d) => [d.carta_id, "la cerchi"]) ?? []),
    [incrocio],
  );
  const evidenziaCercati = useMemo(
    () => new Map(incrocio?.damme.map((d) => [d.carta_id, "ce l'hai doppia"]) ?? []),
    [incrocio],
  );

  if (errore) return <Avviso tono="errore">{errore}</Avviso>;
  if (caricamento || !dati) return <Segnaposto className="h-96" />;

  return (
    <div className="space-y-6">
      <div className="entra flex items-center gap-4">
        {dati.foto_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={`${API_URL}${dati.foto_url}`}
            alt=""
            className="h-16 w-16 -rotate-3 rounded-2xl object-cover shadow-[3px_3px_0_0_var(--ombra)]"
          />
        ) : (
          <span className="flex h-16 w-16 -rotate-3 items-center justify-center rounded-2xl bg-viola text-2xl font-black text-white shadow-[3px_3px_0_0_var(--ombra)]">
            {dati.nome.charAt(0).toUpperCase()}
          </span>
        )}
        <div className="min-w-0">
          <div className="text-xs font-semibold uppercase tracking-[0.12em] text-tenue">
            Lista fiera di
          </div>
          <h1 className="titolo truncate text-4xl uppercase">{dati.nome}</h1>
        </div>
      </div>

      {tua ? (
        <div
          className="entra flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 border-dashed border-linea p-4"
          style={ordine(1)}
        >
          <p className="text-sm text-tenue">
            È la tua lista: la vede così chi apre il link. Niente costi, target né note.
          </p>
          <Link href="/fiera" className="text-sm font-bold underline underline-offset-4">
            Torna alla fiera
          </Link>
        </div>
      ) : incrocio ? (
        <div className="entra" style={ordine(1)}>
          <Scambi {...incrocio} nome={dati.nome} />
        </div>
      ) : (
        fase === "ospite" && (
          <div
            className="entra flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-linea bg-superficie p-4"
            style={ordine(1)}
          >
            <p className="text-sm text-tenue">
              Hai anche tu una collezione? Con l&apos;app vedi subito cosa potete scambiarvi.
            </p>
            <Link
              href="/registrati"
              className="rounded-full border-2 border-ombra bg-brand px-4 py-2 text-sm font-bold text-su-brand shadow-[2px_2px_0_0_var(--ombra)]"
            >
              Crea l&apos;account
            </Link>
          </div>
        )
      )}

      {fase === "utente" && !tua && dati.username && (
        <div className="entra" style={ordine(2)}>
          <BottoneAggiungiAmico username={dati.username} />
        </div>
      )}

      <div className="entra" style={ordine(2)}>
        <ListaFieraVista
          doppioni={dati.doppioni}
          cercati={dati.cercati}
          evidenziaDoppioni={evidenziaDoppioni}
          evidenziaCercati={evidenziaCercati}
          nomi={{ doppioni: "I suoi doppioni", cercati: "Cerca" }}
        />
      </div>
      <p className="text-[11px] text-spento">
        Prezzi di oggi da CardTrader, nella lingua e condizione indicate. Solo indicativi: per lo
        scambio mettetevi d&apos;accordo voi.
      </p>
    </div>
  );
}

export default function PaginaListaCondivisa() {
  return (
    <main className="mx-auto w-full max-w-2xl">
      <Adesivo tono="pesca" inclinazione={-4} mano>
        modalità fiera
      </Adesivo>
      <div className="mt-4">
        {/* useParams() legge dati noti solo a richiesta: Next.js vuole che stia dentro <Suspense>. */}
        <Suspense fallback={<Segnaposto className="h-96" />}>
          <Contenuto />
        </Suspense>
      </div>
    </main>
  );
}
