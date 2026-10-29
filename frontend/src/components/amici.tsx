"use client";

import { useState } from "react";
import { type Persona, chiediAmicizia, urlFotoPersona } from "@/lib/amici";
import { ErroreAccesso } from "@/lib/sessione";
import { Avviso, classi } from "./ui";

/** Foto della persona, o la sua iniziale su fondo rosa. */
export function FotoPersona({
  persona,
  className,
}: {
  persona: Pick<Persona, "nome" | "username" | "foto_url">;
  className?: string;
}) {
  const foto = urlFotoPersona(persona.foto_url);
  const nome = persona.nome ?? persona.username ?? "?";
  return (
    <span
      className={classi(
        "grana flex shrink-0 items-center justify-center overflow-hidden border-2 border-ombra bg-rosa font-extrabold text-[#111]",
        className ?? "h-11 w-11 rounded-2xl",
      )}
    >
      {foto ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={foto} alt="" className="h-full w-full object-cover" draggable={false} />
      ) : (
        <span className="titolo">{nome[0].toUpperCase()}</span>
      )}
    </span>
  );
}

/** "Aggiungi agli amici" da una persona di cui si conosce il nome utente (es. lista fiera). */
export function BottoneAggiungiAmico({ username }: { username: string }) {
  const [inCorso, setInCorso] = useState(false);
  const [esito, setEsito] = useState<{ tono: "ok" | "errore"; testo: string } | null>(null);

  async function chiedi() {
    setInCorso(true);
    setEsito(null);
    try {
      const r = await chiediAmicizia(username);
      setEsito({
        tono: "ok",
        testo: r.stato === "amici" ? "Siete amici!" : "Richiesta mandata: aspetta che accetti.",
      });
    } catch (e) {
      setEsito({
        tono: "errore",
        testo: e instanceof ErroreAccesso ? e.message : "Non ci sono riuscito, riprova.",
      });
    } finally {
      setInCorso(false);
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-3">
      <button
        type="button"
        onClick={chiedi}
        disabled={inCorso || esito?.tono === "ok"}
        className="rounded-full border-2 border-ombra bg-brand px-4 py-2 text-sm font-extrabold text-su-brand shadow-[2px_2px_0_0_var(--ombra)] transition hover:-translate-y-px disabled:opacity-60"
      >
        {inCorso ? "Mando…" : esito?.tono === "ok" ? "Fatto ✓" : "Aggiungi agli amici"}
      </button>
      {esito && (
        <div role="status" className="min-w-0">
          <Avviso tono={esito.tono === "ok" ? "neutro" : "errore"}>{esito.testo}</Avviso>
        </div>
      )}
    </div>
  );
}
