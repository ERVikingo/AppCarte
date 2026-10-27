"use client";

// Pezzi comuni delle pagine di accesso, registrazione e primo avvio.

import Link from "next/link";
import { type ComponentProps, type CSSProperties, useState } from "react";
import { type ListaCarte, immagine } from "@/lib/api";
import { useDati } from "@/lib/useDati";
import { MarchioLogo } from "./Logo";
import { Adesivo, ImmagineCarta, classi } from "./ui";

/** Pannello colorato a sinistra (solo su schermi larghi): marchio, promessa e carte vere. */
export function PannelloMarchio() {
  const { dati } = useDati<ListaCarte>(
    "/api/carte?rarita=Secret%20Rare&ordina=prezzo_alto&prezzo_max=150&limite=3",
  );
  const carte = dati?.carte ?? [];
  const pose = [
    { rotate: "-14deg", translate: "-58% 6%", zIndex: 1 },
    { rotate: "2deg", translate: "-50% -4%", zIndex: 3 },
    { rotate: "15deg", translate: "-40% 8%", zIndex: 2 },
  ];
  return (
    <aside className="grana relative hidden flex-col overflow-hidden bg-brand p-10 text-su-brand lg:flex">
      <Link href="/" className="flex items-center gap-2">
        <MarchioLogo />
        <span className="titolo text-2xl">CARTE*</span>
      </Link>
      <div className="relative mt-auto h-80">
        {carte.map((c, i) => (
          // Fuori la posa fissa, dentro l'animazione d'ingresso (usano entrambe "translate").
          <div key={c.id} className="absolute left-1/2 top-0 w-44" style={pose[i]}>
            <div className="entra" style={{ "--ordine": i + 1 } as CSSProperties}>
              <ImmagineCarta
                src={immagine(c.immagine_url, "media")}
                alt=""
                className="aspect-[5/7] border-2 border-ombra shadow-[8px_8px_0_0_var(--ombra)]"
              />
            </div>
          </div>
        ))}
      </div>
      <h2 className="titolo mt-10 text-6xl uppercase">
        Prezzi veri.
        <br />
        Collezione tua.
      </h2>
      <ul className="mt-6 space-y-2 text-sm font-semibold">
        <li>✦ Prezzi del mercato europeo e degli annunci italiani</li>
        <li>✦ Quanto incassi davvero, al netto delle commissioni</li>
        <li>✦ I tuoi acquisti restano privati</li>
      </ul>
      <div className="absolute right-8 top-8">
        <Adesivo tono="nero" inclinazione={6} mano>
          beta!
        </Adesivo>
      </div>
    </aside>
  );
}

/** Colonna del modulo: logo su telefono, titolo grande, contenuto. */
export function ColonnaModulo({
  sopra,
  titolo,
  sotto,
  children,
}: {
  sopra?: React.ReactNode;
  titolo: React.ReactNode;
  sotto?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <main className="flex min-h-screen flex-col px-6 py-8 sm:px-12">
      <Link href="/" className="flex items-center gap-2 lg:invisible">
        <MarchioLogo />
        <span className="titolo text-2xl">
          CARTE<span className="text-brand-testo">*</span>
        </span>
      </Link>
      <div className="entra mx-auto my-auto w-full max-w-md py-10">
        {sopra}
        <h1 className="titolo mt-4 text-5xl uppercase sm:text-6xl">{titolo}</h1>
        {sotto && <p className="mt-3 text-sm text-tenue">{sotto}</p>}
        <div className="mt-8">{children}</div>
      </div>
    </main>
  );
}

/** Campo con etichetta sopra e, se c'è, il messaggio d'errore sotto. */
export function CampoModulo({
  etichetta,
  errore,
  aiuto,
  className,
  ...resto
}: ComponentProps<"input"> & { etichetta: string; errore?: string | null; aiuto?: string }) {
  const id = resto.id ?? resto.name;
  return (
    <div className={className}>
      <label
        htmlFor={id}
        className="mb-1.5 block text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue"
      >
        {etichetta}
      </label>
      <input
        id={id}
        aria-invalid={errore ? true : undefined}
        aria-describedby={errore || aiuto ? `${id}-nota` : undefined}
        className={classi(
          "w-full rounded-full border bg-superficie-2 px-4 py-3 text-sm text-testo outline-none placeholder:text-spento focus:ring-4",
          errore
            ? "border-giu focus:ring-giu-tenue"
            : "border-linea focus:border-brand focus:ring-brand-tenue",
        )}
        {...resto}
      />
      {(errore || aiuto) && (
        <p
          id={`${id}-nota`}
          className={classi("mt-1.5 px-4 text-xs", errore ? "text-giu" : "text-spento")}
        >
          {errore ?? aiuto}
        </p>
      )}
    </div>
  );
}

/** Campo password con il pulsante per mostrarla. */
export function CampoPassword(
  props: ComponentProps<"input"> & { etichetta: string; errore?: string | null; aiuto?: string },
) {
  const [visibile, setVisibile] = useState(false);
  return (
    <div className="relative">
      <CampoModulo {...props} type={visibile ? "text" : "password"} />
      <button
        type="button"
        onClick={() => setVisibile((v) => !v)}
        className="absolute right-2 top-[1.85rem] rounded-full px-3 py-1.5 text-xs font-semibold text-tenue transition hover:bg-superficie-3 hover:text-testo"
        aria-label={visibile ? "Nascondi la password" : "Mostra la password"}
      >
        {visibile ? "Nascondi" : "Mostra"}
      </button>
    </div>
  );
}

/** Pulsante grande del modulo, con lo stato "in corso". */
export function PulsanteModulo({
  inCorso,
  testoInCorso,
  children,
  ...resto
}: ComponentProps<"button"> & { inCorso: boolean; testoInCorso: string }) {
  return (
    <button
      type="submit"
      disabled={inCorso || resto.disabled}
      className="flex w-full items-center justify-center gap-2 rounded-full border-2 border-ombra bg-brand py-3.5 text-sm font-bold text-su-brand shadow-[3px_3px_0_0_var(--ombra)] transition hover:-translate-y-px active:translate-y-0.5 active:shadow-none disabled:pointer-events-none disabled:opacity-60"
      {...resto}
    >
      {inCorso && (
        <span className="h-4 w-4 animate-spin rounded-full border-2 border-su-brand border-t-transparent" />
      )}
      {inCorso ? testoInCorso : children}
    </button>
  );
}
