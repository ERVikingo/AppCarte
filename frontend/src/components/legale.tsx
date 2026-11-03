// Impaginazione dei testi legali: titolo, data, avviso "bozza" e paragrafi leggibili.

import Link from "next/link";
import type { ReactNode } from "react";
import { AGGIORNATI_IL } from "@/lib/legale";

export function PaginaLegale({ titolo, children }: { titolo: string; children: ReactNode }) {
  return (
    <article className="space-y-6 pb-10">
      <header>
        <h1 className="titolo text-4xl uppercase leading-none">{titolo}</h1>
        <p className="mt-2 text-xs text-tenue">Aggiornato il {AGGIORNATI_IL}</p>
      </header>
      <p className="rounded-2xl border border-linea bg-superficie p-4 text-xs leading-relaxed text-tenue">
        Questo testo è una bozza scritta per una versione di prova dell&apos;app e non è ancora
        stato controllato da un legale. Potrà cambiare prima del lancio pubblico: se cambia in modo
        importante te lo diciamo nell&apos;app.
      </p>
      {children}
      <nav
        aria-label="Altri testi legali"
        className="flex flex-wrap gap-x-5 gap-y-2 border-t border-linea pt-5 text-xs font-semibold text-tenue"
      >
        <Link href="/privacy" className="hover:text-testo hover:underline">
          Informativa privacy
        </Link>
        <Link href="/termini" className="hover:text-testo hover:underline">
          Termini d&apos;uso
        </Link>
        <Link href="/note-legali" className="hover:text-testo hover:underline">
          Marchi e note legali
        </Link>
      </nav>
    </article>
  );
}

export function Blocco({ titolo, children }: { titolo: string; children: ReactNode }) {
  return (
    <section className="space-y-2.5 text-sm leading-relaxed text-tenue">
      <h2 className="text-base font-bold text-testo">{titolo}</h2>
      {children}
    </section>
  );
}

export function Elenco({ children }: { children: ReactNode }) {
  return <ul className="list-disc space-y-1.5 pl-5 marker:text-spento">{children}</ul>;
}
