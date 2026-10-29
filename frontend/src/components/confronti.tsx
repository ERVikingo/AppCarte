"use client";

// Confronto con un amico (sul suo profilo) e classifica tra amici (pagina Amici).
// I numeri arrivano già filtrati dal backend secondo la privacy di tutti e due
// (backend/app/api/confronti.py): qui si mostrano e basta.

import Link from "next/link";
import { useState } from "react";
import { FotoPersona } from "@/components/amici";
import { immagine } from "@/lib/api";
import { useSoldi } from "@/lib/preferenze";
import {
  type CartaBreve,
  type CategoriaClassifica,
  type SetAffiancati,
  useClassifica,
  useConfronto,
} from "@/lib/scambi";
import { Adesivo, Avviso, Filtro, ImmagineCarta, Segnaposto, classi } from "./ui";

function percento(n: number, totale: number): number {
  return totale ? Math.round((100 * n) / totale) : 0;
}

/** Due barre una sopra l'altra: tu (verde) e l'amico (viola). */
function BarreSet({ set, nome }: { set: SetAffiancati; nome: string }) {
  const righe = [
    { chi: "Tu", n: set.mie, colore: "bg-brand" },
    { chi: nome, n: set.sue, colore: "bg-viola" },
  ];
  return (
    <li className="py-2.5">
      <div className="flex items-baseline justify-between gap-3">
        <span className="truncate text-sm font-bold">{set.nome}</span>
        <span className="shrink-0 font-mono text-[11px] text-spento">{set.totale} carte</span>
      </div>
      <div className="mt-1.5 space-y-1">
        {righe.map((r) => (
          <div key={r.chi} className="flex items-center gap-2">
            <span className="w-14 shrink-0 truncate text-[11px] font-semibold text-tenue">
              {r.chi}
            </span>
            <div className="h-3 flex-1 overflow-hidden rounded-full bg-superficie-3">
              <div
                className={classi("h-full rounded-full border-r-2 border-ombra", r.colore)}
                style={{ width: `${Math.max(percento(r.n, set.totale), r.n ? 3 : 0)}%` }}
              />
            </div>
            <span className="cifre w-20 shrink-0 text-right text-[11px] font-bold">
              {r.n}/{set.totale} · {percento(r.n, set.totale)}%
            </span>
          </div>
        ))}
      </div>
    </li>
  );
}

function StriscioneCarte({ carte, vuoto }: { carte: CartaBreve[]; vuoto: string }) {
  if (carte.length === 0) return <p className="py-3 text-sm text-tenue">{vuoto}</p>;
  return (
    <ul className="-mx-1 flex gap-2.5 overflow-x-auto px-1 pb-2 pt-1">
      {carte.map((c, i) => (
        <li key={c.carta_id} className="w-20 shrink-0">
          <Link href={`/carta/${c.carta_id}`} className="group block">
            <ImmagineCarta
              src={immagine(c.immagine_url, "media")}
              alt={c.nome}
              className={classi(
                "aspect-[5/7] w-full transition group-hover:-translate-y-0.5",
                i % 2 ? "rotate-1" : "-rotate-1",
              )}
            />
            <div className="mt-1 truncate text-[11px] font-bold">{c.nome}</div>
            <div className="truncate font-mono text-[9px] text-spento">{c.codice}</div>
          </Link>
        </li>
      ))}
    </ul>
  );
}

type Vista = "in_comune" | "solo_sue" | "solo_mie";

/** "Tu e Marco": carte in comune, solo sue, solo tue e i set uno accanto all'altro. */
export function ConfrontoAmico({ username, nome }: { username: string; nome: string }) {
  const { dati, errore, caricamento } = useConfronto(username);
  const [vista, setVista] = useState<Vista>("in_comune");

  if (caricamento) return <Segnaposto className="h-64" />;
  if (errore) return <Avviso tono="errore">{errore}</Avviso>;
  if (!dati) return null;

  const contatori: { chiave: Vista; testo: string; n: number; tono: string }[] = [
    {
      chiave: "in_comune",
      testo: "In comune",
      n: dati.in_comune.totale,
      tono: "bg-brand text-su-brand",
    },
    {
      chiave: "solo_sue",
      testo: `Solo ${nome}`,
      n: dati.solo_sue.totale,
      tono: "bg-viola text-white",
    },
    { chiave: "solo_mie", testo: "Solo tu", n: dati.solo_mie.totale, tono: "bg-pesca text-[#111]" },
  ];
  const elenco = dati[vista];

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-3 gap-2">
        {contatori.map((c, i) => (
          <button
            key={c.chiave}
            type="button"
            aria-pressed={vista === c.chiave}
            onClick={() => setVista(c.chiave)}
            className={classi(
              "grana rounded-2xl border-2 border-ombra p-3 text-left transition",
              c.tono,
              vista === c.chiave
                ? "shadow-[3px_3px_0_0_var(--ombra)] -translate-y-0.5"
                : "opacity-70 hover:opacity-100",
              ["-rotate-1", "rotate-[0.5deg]", "rotate-1"][i],
            )}
          >
            <div className="titolo cifre text-3xl leading-none">{c.n}</div>
            <div className="mt-1 truncate text-[11px] font-bold">{c.testo}</div>
          </button>
        ))}
      </div>

      <div>
        <StriscioneCarte
          carte={elenco.carte}
          vuoto={
            vista === "in_comune"
              ? "Nessuna carta in comune: collezioni tutte diverse!"
              : vista === "solo_sue"
                ? `Hai tutte le carte di ${nome}.`
                : `${nome} ha già tutte le tue carte.`
          }
        />
        {elenco.totale > elenco.carte.length && (
          <p className="text-[11px] text-spento">
            Le prime {elenco.carte.length} su {elenco.totale}, prima le più pregiate.
          </p>
        )}
      </div>

      {(dati.piu_completo_mio || dati.piu_completo_suo) && (
        <div className="grid grid-cols-2 gap-2 text-sm">
          {[
            {
              chi: "Il tuo set più completo",
              s: dati.piu_completo_mio,
              n: dati.piu_completo_mio?.mie,
            },
            { chi: `Quello di ${nome}`, s: dati.piu_completo_suo, n: dati.piu_completo_suo?.sue },
          ].map(
            (x) =>
              x.s && (
                <div key={x.chi} className="rounded-2xl border border-linea bg-superficie-2 p-3">
                  <div className="text-[10px] font-semibold uppercase tracking-[0.1em] text-spento">
                    {x.chi}
                  </div>
                  <div className="mt-1 truncate font-bold">{x.s.nome}</div>
                  <div className="titolo cifre text-2xl">{percento(x.n ?? 0, x.s.totale)}%</div>
                </div>
              ),
          )}
        </div>
      )}

      {dati.set.length > 0 && (
        <div>
          <div className="mb-1 text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
            I set uno accanto all&apos;altro
          </div>
          <ul className="divide-y divide-linea">
            {dati.set.map((s) => (
              <BarreSet key={s.codice} set={s} nome={nome} />
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

const PODIO = ["bg-brand text-su-brand", "bg-cielo text-ombra", "bg-pesca text-[#111]"];

function Categoria({ categoria }: { categoria: CategoriaClassifica }) {
  const soldi = useSoldi();
  const io = categoria.voci.find((v) => v.io);
  const formatta = (numero: string) =>
    categoria.chiave === "valore" ? soldi(Number(numero)) : Math.round(Number(numero)).toString();

  if (categoria.voci.length <= 1) {
    return (
      <p className="rounded-2xl border border-dashed border-linea p-5 text-center text-sm text-tenue">
        Nessun amico mostra ancora questo numero agli amici: per ora in classifica ci sei solo tu.
      </p>
    );
  }
  return (
    <div className="space-y-2">
      <ol className="space-y-2">
        {categoria.voci.map((v, i) => (
          <li
            key={v.persona.id}
            className={classi(
              "flex items-center gap-3 rounded-2xl border-2 p-2.5 pr-4",
              v.io ? "border-brand bg-brand-tenue" : "border-linea bg-superficie",
              i % 2 ? "rotate-[0.3deg]" : "-rotate-[0.3deg]",
            )}
          >
            <span
              className={classi(
                "titolo flex h-9 w-9 shrink-0 items-center justify-center rounded-full border-2 border-ombra text-lg",
                PODIO[v.posizione - 1] ?? "bg-superficie-3 text-testo",
              )}
            >
              {v.posizione}
            </span>
            <FotoPersona persona={v.persona} className="h-10 w-10 -rotate-3 rounded-xl" />
            <div className="min-w-0 flex-1">
              {v.persona.username && !v.io ? (
                <Link
                  href={`/u/${v.persona.username}`}
                  className="block truncate font-bold hover:underline"
                >
                  {v.persona.nome ?? v.persona.username}
                </Link>
              ) : (
                <div className="truncate font-bold">{v.io ? "Tu" : v.persona.nome}</div>
              )}
              {v.dettaglio && <div className="truncate text-[11px] text-tenue">{v.dettaglio}</div>}
            </div>
            <div className="titolo cifre shrink-0 text-xl">{formatta(v.numero)}</div>
          </li>
        ))}
      </ol>
      {io?.nascosto_agli_amici && (
        <p className="px-1 text-[11px] text-spento">
          Tu ti vedi qui, ma gli amici no: questo numero lo tieni per te.{" "}
          <Link href="/profilo#privacy" className="underline underline-offset-2">
            Cambia
          </Link>
        </p>
      )}
    </div>
  );
}

/** Classifica tra te e i tuoi amici, per valore, set completati e carte pregiate. */
export function ClassificaAmici() {
  const { dati, errore, caricamento } = useClassifica();
  const [scelta, setScelta] = useState<CategoriaClassifica["chiave"]>("valore");

  if (caricamento && !dati) return <Segnaposto className="h-48" />;
  if (errore) return <Avviso tono="errore">{errore}</Avviso>;
  if (!dati || dati.n_amici === 0) return null;
  const categoria = dati.categorie.find((c) => c.chiave === scelta) ?? dati.categorie[0];

  return (
    <div className="quadretti grana rounded-pannello border-2 border-ombra bg-superficie p-4 shadow-[4px_4px_0_0_var(--ombra)]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="font-pennarello text-xl text-brand-testo">Classifica</div>
        <Adesivo tono="viola" inclinazione={3}>
          tra amici
        </Adesivo>
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5">
        {dati.categorie.map((c) => (
          <Filtro key={c.chiave} attivo={c.chiave === scelta} onCambio={() => setScelta(c.chiave)}>
            {c.titolo}
          </Filtro>
        ))}
      </div>
      <div className="mt-4">
        <Categoria categoria={categoria} />
      </div>
      <p className="mt-3 text-[11px] text-spento">
        Ci sono solo gli amici che mostrano questo numero agli amici. Set completati: tutte le carte
        del set nel catalogo, versioni comprese.
      </p>
    </div>
  );
}
