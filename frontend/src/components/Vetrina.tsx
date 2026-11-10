"use client";

// Vetrina a carosello 3D: la carta al centro è grande e dritta, le altre si allontanano ai lati.
// Gira da sola ogni pochi secondi (si ferma sotto il mouse); clic su una carta laterale per
// portarla al centro, clic su quella centrale per aprirne la scheda.

import Link from "next/link";
import { type CSSProperties, useEffect, useRef, useState } from "react";
import { type CartaInLista, type ListaCarte, etichettaLingua, immagine } from "@/lib/api";
import { useSoldi } from "@/lib/preferenze";
import { useDati } from "@/lib/useDati";
import { IconaFreccia, IconaIndietro } from "./icone";
import { Adesivo, ImmagineCarta, Pannello, Segnaposto, classi } from "./ui";

const INTERVALLO = 3800;

/** Distanza più corta tra due posizioni su un giro di n carte (negativa = a sinistra). */
function distanza(i: number, attivo: number, n: number): number {
  let d = i - attivo;
  if (d > n / 2) d -= n;
  if (d < -n / 2) d += n;
  return d;
}

export function Vetrina({ carte }: { carte: CartaInLista[] }) {
  const soldi = useSoldi();
  const [attivo, setAttivo] = useState(0);
  const [inPausa, setInPausa] = useState(false);
  const n = carte.length;

  useEffect(() => {
    if (inPausa || n < 2 || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = setInterval(() => setAttivo((a) => (a + 1) % n), INTERVALLO);
    return () => clearInterval(timer);
  }, [inPausa, n]);

  // Sul telefono si sfoglia strisciando il dito di lato (in verticale la pagina scorre).
  const inizioTocco = useRef<{ x: number; y: number } | null>(null);

  if (n === 0) return null;
  const carta = carte[attivo];
  const prezzi = Object.entries(carta.prezzi_nm).sort((a, b) => a[1] - b[1]);
  const vai = (passo: number) => setAttivo((a) => (a + passo + n) % n);

  return (
    <div
      className="grid items-center gap-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]"
      onPointerEnter={() => setInPausa(true)}
      onPointerLeave={() => setInPausa(false)}
    >
      {/* Testo della carta al centro: cambia con una piccola dissolvenza. */}
      <div key={carta.id} className="entra order-2 lg:order-1">
        <div className="flex flex-wrap items-center gap-2">
          {carta.rarita && (
            <Adesivo tono="brand" inclinazione={-4}>
              {carta.rarita}
            </Adesivo>
          )}
          <span className="font-mono text-xs text-tenue">{carta.codice}</span>
        </div>
        <h3 className="titolo mt-4 break-words text-4xl uppercase xl:text-5xl">{carta.nome}</h3>
        <p className="mt-2 text-sm text-tenue">
          {carta.set.nome}
          {carta.versione && carta.versione !== carta.rarita ? ` · ${carta.versione}` : ""}
        </p>
        {prezzi[0] && (
          <div className="mt-5">
            <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
              Da · Near Mint {etichettaLingua(prezzi[0][0])}
            </div>
            <div className="cifre titolo mt-1 text-5xl text-brand-testo">{soldi(prezzi[0][1])}</div>
          </div>
        )}
        <div className="mt-6 flex flex-wrap items-center gap-2">
          <Link
            href={`/carta/${carta.id}`}
            className="inline-flex items-center gap-2 rounded-full border-2 border-ombra bg-brand px-5 py-2.5 text-sm font-bold text-su-brand shadow-[3px_3px_0_0_var(--ombra)] transition hover:-translate-y-px"
          >
            Apri la scheda <IconaFreccia className="h-4 w-4" />
          </Link>
          <button
            type="button"
            onClick={() => vai(-1)}
            aria-label="Carta precedente"
            className="flex h-11 w-11 items-center justify-center rounded-full border border-linea text-tenue transition hover:border-tenue hover:text-testo"
          >
            <IconaIndietro className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => vai(1)}
            aria-label="Carta successiva"
            className="flex h-11 w-11 items-center justify-center rounded-full border border-linea text-tenue transition hover:border-tenue hover:text-testo"
          >
            <IconaFreccia className="h-4 w-4" />
          </button>
        </div>
        <div className="mt-3 flex gap-1.5" role="tablist" aria-label="Carte in vetrina">
          {carte.map((c, i) => (
            <button
              key={c.id}
              type="button"
              role="tab"
              aria-selected={i === attivo}
              aria-label={c.nome}
              onClick={() => setAttivo(i)}
              className={classi(
                // Il trattino è sottile, ma l'area da toccare gli sta larga attorno.
                "group/tacca flex h-6 items-center transition-all duration-300",
                i === attivo ? "w-8" : "w-3",
              )}
            >
              <span
                className={classi(
                  "h-1.5 w-full rounded-full transition-colors",
                  i === attivo ? "bg-brand" : "bg-superficie-3 group-hover/tacca:bg-spento",
                )}
              />
            </button>
          ))}
        </div>
      </div>

      {/* Il palco 3D. */}
      <div
        className="quadretti relative order-1 h-80 touch-pan-y overflow-hidden rounded-[1.75rem] [perspective:1100px] sm:h-96 lg:order-2"
        onTouchStart={(e) => {
          const t = e.touches[0];
          inizioTocco.current = { x: t.clientX, y: t.clientY };
        }}
        onTouchEnd={(e) => {
          const da = inizioTocco.current;
          inizioTocco.current = null;
          if (!da) return;
          const t = e.changedTouches[0];
          const dx = t.clientX - da.x;
          // Conta solo un gesto deciso e più orizzontale che verticale.
          if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(t.clientY - da.y) * 1.5) {
            vai(dx < 0 ? 1 : -1);
          }
        }}
      >
        {carta.immagine_url && (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            key={carta.id}
            src={carta.immagine_url}
            alt=""
            aria-hidden
            className="appare pointer-events-none absolute left-1/2 top-1/2 w-1/2 -translate-x-1/2 -translate-y-1/2 scale-150 opacity-50 blur-3xl saturate-200 [animation-delay:0s]"
          />
        )}
        {carte.map((c, i) => {
          const d = distanza(i, attivo, n);
          const lontana = Math.abs(d);
          const stile = {
            transform: `translateX(calc(-50% + ${d * 58}%)) translateY(-50%) translateZ(${-lontana * 120}px) rotateY(${-d * 28}deg)`,
            zIndex: 10 - lontana,
            opacity: lontana > 2 ? 0 : 1,
            filter: lontana === 0 ? "none" : `brightness(${1 - lontana * 0.25})`,
          };
          const classe =
            "absolute left-1/2 top-1/2 w-40 transition-all duration-700 ease-[cubic-bezier(0.2,0.8,0.2,1)] sm:w-48";
          const figura = (
            <ImmagineCarta
              src={immagine(c.immagine_url, "media")}
              alt={c.nome}
              className="aspect-[5/7] shadow-[0_24px_40px_-14px_rgb(0_0_0/0.8)]"
            />
          );
          return d === 0 ? (
            <Link
              key={c.id}
              href={`/carta/${c.id}`}
              className={classi(classe, "hover:scale-[1.04]")}
              style={stile}
              aria-label={`Apri ${c.nome}`}
            >
              {figura}
            </Link>
          ) : (
            <button
              key={c.id}
              type="button"
              onClick={() => setAttivo(i)}
              className={classe}
              style={{ ...stile, pointerEvents: lontana > 2 ? "none" : undefined }}
              aria-label={`Porta al centro ${c.nome}`}
              tabIndex={lontana > 2 ? -1 : 0}
            >
              {figura}
            </button>
          );
        })}
      </div>
    </div>
  );
}

// Secret Rare care ma non assurde: finché non c'è lo scarto degli outlier il prezzo massimo
// tiene fuori le offerte senza senso.
const PERCORSO_VETRINA =
  "/api/carte?gioco=onepiece&rarita=Secret%20Rare&ordina=prezzo_alto&prezzo_max=150&limite=9";

/** Il pannello "In vetrina" a tutta larghezza, uguale per ospiti e utenti. */
export function PannelloVetrina({ ordine = 12 }: { ordine?: number }) {
  const vetrina = useDati<ListaCarte>(PERCORSO_VETRINA);
  return (
    <Pannello
      titolo="In vetrina · Secret Rare"
      className="entra col-span-full"
      style={{ "--ordine": ordine } as CSSProperties}
      azione={
        <Link
          href="/carte"
          className="inline-flex items-center gap-1 text-xs font-semibold text-tenue transition hover:text-testo"
        >
          Tutto il catalogo <IconaFreccia className="h-3.5 w-3.5" />
        </Link>
      }
    >
      {vetrina.caricamento ? (
        <Segnaposto className="h-96" />
      ) : vetrina.dati && vetrina.dati.carte.length > 0 ? (
        <Vetrina carte={vetrina.dati.carte} />
      ) : (
        <p className="text-sm text-tenue">Nessuna carta da mostrare: il backend è acceso?</p>
      )}
    </Pannello>
  );
}
