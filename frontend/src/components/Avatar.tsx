"use client";

// La faccia dell'utente nell'app: la foto profilo se c'è, altrimenti l'iniziale su fondo rosa.

import { type Profilo, nomeVisibile, urlFoto } from "@/lib/sessione";
import { classi } from "./ui";

export function Avatar({
  utente,
  className,
  testo = "text-sm",
}: {
  utente: Profilo | null;
  className?: string;
  /** Grandezza dell'iniziale quando non c'è la foto. */
  testo?: string;
}) {
  const foto = urlFoto(utente);
  const iniziale = utente ? nomeVisibile(utente)[0].toUpperCase() : "TU";
  return (
    <span
      className={classi(
        "grana flex shrink-0 items-center justify-center overflow-hidden border-2 border-ombra bg-rosa font-extrabold text-[#111]",
        className,
      )}
    >
      {foto ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={foto} alt="" className="h-full w-full object-cover" draggable={false} />
      ) : (
        <span className={classi("titolo", testo)}>{iniziale}</span>
      )}
    </span>
  );
}
