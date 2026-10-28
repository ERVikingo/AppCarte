"use client";

import Link from "next/link";
import type { CSSProperties } from "react";
import { type CartaInLista, etichettaLingua, immagine } from "@/lib/api";
import { TIPI_SIGILLATO } from "@/lib/portafoglio";
import { useSoldi } from "@/lib/preferenze";
import { ImmagineProdotto } from "./articolo";
import { ImmagineCarta, TagLingua } from "./ui";

/** Tessera del catalogo: la carta su un tappetino a quadretti, sotto nome e prezzo. */
export function Tessera({ carta, ordine = 0 }: { carta: CartaInLista; ordine?: number }) {
  const euro = useSoldi();
  const prezzi = Object.entries(carta.prezzi_nm).sort((a, b) => a[1] - b[1]);
  const migliore = prezzi[0];
  const altre = prezzi.length - 1;
  return (
    <Link
      href={`/carta/${carta.id}`}
      className="entra group flex flex-col overflow-hidden rounded-pannello border border-linea bg-superficie transition duration-300 hover:-translate-y-1.5 hover:border-brand hover:shadow-[5px_5px_0_0_var(--brand)]"
      style={{ "--ordine": ordine } as CSSProperties}
    >
      <div className="quadretti flex items-center justify-center bg-superficie-2 px-6 pb-5 pt-6">
        {carta.tipo === "carta" ? (
          <ImmagineCarta
            src={immagine(carta.immagine_url, "media")}
            alt={carta.nome}
            className="aspect-[5/7] w-full max-w-44 shadow-[0_16px_28px_-14px_rgb(0_0_0/0.75)] transition duration-300 group-hover:-rotate-3 group-hover:scale-[1.04]"
          />
        ) : (
          // Un prodotto sigillato si vede intero, senza ritagli né inclinazioni.
          <ImmagineProdotto
            src={immagine(carta.immagine_url, "media")}
            alt={carta.nome}
            className="aspect-square w-full max-w-44 transition duration-300 group-hover:scale-[1.04]"
          />
        )}
      </div>
      <div className="flex flex-1 flex-col p-4">
        <div className="flex items-center gap-2 font-mono text-[11px] text-spento">
          <span className="whitespace-nowrap">
            {carta.tipo !== "carta"
              ? (TIPI_SIGILLATO[carta.tipo] ?? carta.tipo)
              : carta.codice || "senza codice"}
          </span>
          {carta.rarita && <span className="truncate">· {carta.rarita}</span>}
        </div>
        <div className="mt-1 line-clamp-2 font-bold leading-snug">{carta.nome}</div>
        {carta.versione && carta.versione !== carta.rarita && (
          <div className="mt-0.5 truncate text-xs text-tenue">{carta.versione}</div>
        )}
        <div className="mt-auto flex items-end justify-between gap-2 pt-3">
          {migliore ? (
            <div className="min-w-0">
              <div className="flex items-center gap-1.5 text-[11px] text-spento">
                da <TagLingua lingua={etichettaLingua(migliore[0])} />
                {altre > 0 && <span>+{altre}</span>}
              </div>
              <div className="cifre titolo mt-1 text-[1.7rem]">{euro(migliore[1])}</div>
            </div>
          ) : (
            <div className="text-xs text-spento">nessun prezzo</div>
          )}
          {carta.vinted && (
            <span
              className="flex shrink-0 items-center gap-1 rounded-full bg-vinted-tenue px-2 py-0.5 text-[11px] font-bold text-vinted"
              title={`${carta.vinted.n_annunci} annunci su Vinted`}
            >
              <span className="h-1.5 w-1.5 rounded-full bg-vinted" />
              {carta.vinted.n_annunci}
            </span>
          )}
        </div>
      </div>
    </Link>
  );
}
