"use client";

// La bacheca attività: le carte che gli amici hanno aggiunto di recente. Compare solo chi la
// mostra agli amici dal proprio profilo (Privacy → Attività); il filtro è nel backend.

import Link from "next/link";
import { useState } from "react";
import { immagine } from "@/lib/api";
import { type AttivitaAmico, useAttivitaAmici } from "@/lib/amici";
import { quando } from "@/lib/notifiche";
import { FotoPersona } from "./amici";
import { Segnaposto } from "./ui";

const MAX_RIGHE = 8;

type Gruppo = { chiave: string; persona: AttivitaAmico["persona"]; carte: AttivitaAmico[] };

/** Le aggiunte dello stesso amico nello stesso giorno diventano una riga sola. */
function raggruppa(voci: AttivitaAmico[]): Gruppo[] {
  const gruppi: Gruppo[] = [];
  for (const v of voci) {
    const chiave = `${v.persona.id}-${v.quando.slice(0, 10)}`;
    const ultimo = gruppi.find((g) => g.chiave === chiave);
    if (ultimo) ultimo.carte.push(v);
    else gruppi.push({ chiave, persona: v.persona, carte: [v] });
  }
  return gruppi;
}

function testo(carte: AttivitaAmico[]): string {
  const primi = carte
    .slice(0, 2)
    .map((c) => `${c.nome} ${c.codice}`)
    .join(", ");
  return carte.length > 2 ? `${primi} e altre ${carte.length - 2}` : primi;
}

export function AttivitaAmici() {
  const voci = useAttivitaAmici();
  const [tutte, setTutte] = useState(false);
  // Calcolato a ogni render ma stabile: serve solo per "2 ore fa".
  const [adesso] = useState(() => Date.now());

  if (voci === null) return <Segnaposto className="h-24 rounded-pannello" />;
  if (voci.length === 0) {
    return (
      <p className="rounded-pannello border border-linea bg-superficie px-4 py-4 text-sm text-tenue">
        Ancora niente da vedere. Qui compaiono le carte che i tuoi amici aggiungono, se mostrano la
        loro attività. Puoi mostrare la tua dal profilo, in Privacy.
      </p>
    );
  }
  const gruppi = raggruppa(voci);
  const mostrati = tutte ? gruppi : gruppi.slice(0, MAX_RIGHE);
  return (
    <div>
      <ul className="divide-y divide-linea rounded-pannello border border-linea bg-superficie">
        {mostrati.map((g) => {
          const nome = g.persona.nome ?? g.persona.username ?? "Un amico";
          const prima = g.carte[0];
          return (
            <li key={g.chiave} className="flex items-center gap-3 px-4 py-3">
              <FotoPersona persona={g.persona} />
              <div className="min-w-0 flex-1">
                <div className="text-sm leading-snug">
                  {g.persona.username ? (
                    <Link href={`/u/${g.persona.username}`} className="font-bold hover:underline">
                      {nome}
                    </Link>
                  ) : (
                    <span className="font-bold">{nome}</span>
                  )}{" "}
                  ha aggiunto{" "}
                  <Link href={`/carta/${prima.carta_id}`} className="font-semibold hover:underline">
                    {testo(g.carte)}
                  </Link>
                </div>
                <div className="text-[10px] uppercase tracking-wider text-spento">
                  {quando(prima.quando, adesso)}
                </div>
              </div>
              {prima.immagine_url && (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={immagine(prima.immagine_url, "media") ?? undefined}
                  alt=""
                  className="h-12 w-9 shrink-0 -rotate-3 rounded-md object-cover shadow-[2px_2px_0_0_var(--ombra)]"
                />
              )}
            </li>
          );
        })}
      </ul>
      {gruppi.length > MAX_RIGHE && (
        <button
          type="button"
          onClick={() => setTutte((t) => !t)}
          className="mt-2 text-xs font-semibold text-tenue underline-offset-4 hover:text-testo hover:underline"
        >
          {tutte ? "Mostra meno" : `Mostra tutte (${gruppi.length})`}
        </button>
      )}
    </div>
  );
}
