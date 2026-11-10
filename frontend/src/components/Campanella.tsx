"use client";

// La campanella in alto a destra: gli avvisi di prezzo (e le altre notifiche) dentro l'app.
// Aprendola le notifiche diventano lette, ma il pallino resta finché il menu è aperto.

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { immagine } from "@/lib/api";
import { quando, segnaLette, useNotifiche } from "@/lib/notifiche";
import { IconaCampanella } from "./icone";
import { classi } from "./ui";

export function Campanella() {
  const { fase, dati } = useNotifiche();
  const [aperto, setAperto] = useState(false);
  // Le non lette al momento dell'apertura: il pallino resta su queste anche dopo segnaLette().
  const [nuove, setNuove] = useState<Set<number>>(new Set());
  const [adesso, setAdesso] = useState(0);
  const contenitore = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!aperto) return;
    function fuori(evento: PointerEvent) {
      if (!contenitore.current?.contains(evento.target as Node)) setAperto(false);
    }
    function tasto(evento: KeyboardEvent) {
      if (evento.key === "Escape") setAperto(false);
    }
    document.addEventListener("pointerdown", fuori);
    document.addEventListener("keydown", tasto);
    return () => {
      document.removeEventListener("pointerdown", fuori);
      document.removeEventListener("keydown", tasto);
    };
  }, [aperto]);

  if (fase !== "utente") return null;
  const nonLette = dati?.n_non_lette ?? 0;

  function apriChiudi() {
    if (aperto) {
      setAperto(false);
      return;
    }
    setNuove(new Set(dati?.notifiche.filter((n) => !n.letta).map((n) => n.id)));
    setAdesso(Date.now());
    setAperto(true);
    if (nonLette > 0) segnaLette().catch(() => null);
  }

  return (
    <div ref={contenitore} className="relative">
      <button
        type="button"
        onClick={apriChiudi}
        aria-expanded={aperto}
        aria-haspopup="menu"
        aria-label={nonLette ? `Notifiche, ${nonLette} nuove` : "Notifiche"}
        className={classi(
          "relative flex h-11 w-11 items-center justify-center rounded-full border border-linea bg-superficie text-tenue transition hover:-rotate-6 hover:text-testo",
          aperto && "-rotate-6 text-testo ring-4 ring-cielo/30",
        )}
      >
        <IconaCampanella className={classi("h-5 w-5", nonLette > 0 && "animate-dondola")} />
        {nonLette > 0 && (
          <span className="absolute -right-1 -top-1 flex h-5 min-w-5 animate-pop items-center justify-center rounded-full border-2 border-ombra bg-rosa px-1 text-[10px] font-extrabold leading-none text-white">
            {nonLette > 9 ? "9+" : nonLette}
          </span>
        )}
      </button>

      {aperto && (
        <div
          role="menu"
          className="animate-apri fixed inset-x-3 top-[calc(4rem+env(safe-area-inset-top))] z-40 overflow-hidden rounded-pannello border border-linea bg-superficie shadow-2xl shadow-black/40 sm:absolute sm:inset-x-auto sm:right-0 sm:top-14 sm:w-96 sm:origin-top-right"
        >
          <div className="flex items-center justify-between px-4 pb-2 pt-4">
            <div className="titolo text-2xl uppercase">Notifiche</div>
            <Link
              href="/profilo#notifiche"
              onClick={() => setAperto(false)}
              className="text-xs font-semibold text-tenue underline-offset-4 hover:text-testo hover:underline"
            >
              Impostazioni
            </Link>
          </div>

          {!dati || dati.notifiche.length === 0 ? (
            <div className="px-4 pb-6 pt-2 text-center">
              <div className="font-pennarello text-lg text-cielo">Tutto tranquillo</div>
              <p className="mx-auto mt-1 max-w-64 text-xs text-tenue">
                Metti un prezzo target alle carte della wishlist: quando ci scendono ti avviso qui e
                sul telefono.
              </p>
              <Link
                href="/wishlist"
                onClick={() => setAperto(false)}
                className="mt-4 inline-block rounded-full border-2 border-ombra bg-brand px-4 py-2 text-xs font-bold text-su-brand shadow-[2px_2px_0_0_var(--ombra)]"
              >
                Vai alla wishlist
              </Link>
            </div>
          ) : (
            <ul className="max-h-[min(28rem,60dvh)] overflow-y-auto overscroll-contain px-2 pb-2">
              {dati.notifiche.map((n) => {
                const contenuto = (
                  <>
                    {n.immagine_url ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={immagine(n.immagine_url, "media") ?? undefined}
                        alt=""
                        className="h-14 w-10 shrink-0 -rotate-3 rounded-md object-cover shadow-[2px_2px_0_0_var(--ombra)]"
                      />
                    ) : (
                      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-cielo text-ombra">
                        <IconaCampanella className="h-5 w-5" />
                      </span>
                    )}
                    <span className="min-w-0 flex-1">
                      <span className="block text-sm font-bold leading-snug">{n.titolo}</span>
                      <span className="mt-0.5 block text-xs leading-snug text-tenue">
                        {n.testo}
                      </span>
                      <span className="mt-1 block text-[10px] uppercase tracking-wider text-spento">
                        {quando(n.creata_il, adesso)}
                      </span>
                    </span>
                    {nuove.has(n.id) && (
                      <span className="mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full bg-rosa" />
                    )}
                  </>
                );
                const stile = classi(
                  "flex items-start gap-3 rounded-2xl px-2.5 py-2.5 transition",
                  nuove.has(n.id) && "bg-superficie-2",
                );
                return (
                  <li key={n.id}>
                    {n.url ? (
                      <Link
                        href={n.url}
                        onClick={() => setAperto(false)}
                        className={classi(stile, "hover:bg-superficie-3")}
                      >
                        {contenuto}
                      </Link>
                    ) : (
                      <div className={stile}>{contenuto}</div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
