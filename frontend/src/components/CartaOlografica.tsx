"use client";

// Immagine della carta che si inclina seguendo il puntatore (mouse o dito), con un riflesso
// olografico.
// Lo stato non passa da React: si scrivono variabili CSS sugli elementi, così niente ridisegni.
//
// Il mouse si legge su un contenitore che NON si muove: se lo si misurasse sulla carta inclinata,
// la sua forma cambierebbe a ogni movimento e l'effetto tremerebbe, e ai bordi la carta
// "scapperebbe" da sotto il cursore accendendo e spegnendo il riflesso di continuo.

import { useRef, useState } from "react";

/**
 * `src` è l'immagine grande (pesa qualche centinaio di KB): finché non arriva si vede
 * `anteprima`, la miniatura che il browser ha già, così la carta non resta vuota.
 */
export function CartaOlografica({
  src,
  anteprima,
  alt,
}: {
  src: string | null;
  anteprima: string | null;
  alt: string;
}) {
  const area = useRef<HTMLDivElement>(null);
  const carta = useRef<HTMLDivElement>(null);
  const riflesso = useRef<HTMLDivElement>(null);
  const fotogramma = useRef(0);
  const [caricata, setCaricata] = useState(false);

  function muovi(evento: React.PointerEvent<HTMLDivElement>) {
    if (!area.current || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const r = area.current.getBoundingClientRect();
    const x = Math.min(Math.max((evento.clientX - r.left) / r.width, 0), 1);
    const y = Math.min(Math.max((evento.clientY - r.top) / r.height, 0), 1);
    // Al massimo un aggiornamento per fotogramma.
    cancelAnimationFrame(fotogramma.current);
    fotogramma.current = requestAnimationFrame(() => {
      const c = carta.current;
      const l = riflesso.current;
      if (!c || !l) return;
      c.style.transform = `rotateX(${(0.5 - y) * 16}deg) rotateY(${(x - 0.5) * 20}deg) scale(1.02)`;
      l.style.setProperty("--px", `${x * 100}%`);
      l.style.setProperty("--py", `${y * 100}%`);
      l.style.opacity = "1";
    });
  }

  function lascia() {
    cancelAnimationFrame(fotogramma.current);
    if (carta.current) carta.current.style.transform = "";
    if (riflesso.current) riflesso.current.style.opacity = "0";
  }

  return (
    // Sul telefono il dito sulla carta muove il riflesso invece di scorrere la pagina
    // (touch-action: none); la pagina si scorre dai margini ai lati della carta.
    <div
      ref={area}
      onPointerDown={muovi}
      onPointerMove={muovi}
      onPointerLeave={lascia}
      onPointerCancel={lascia}
      className="touch-none [perspective:1200px]"
    >
      {/* All'arrivo la carta "gira" come se la stessi sfilando dal mazzo. */}
      <div className="gira">
        <div
          ref={carta}
          className="relative w-full transition-transform duration-300 ease-out will-change-transform"
        >
          {src ? (
            <>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={anteprima ?? src}
                alt={alt}
                draggable={false}
                className="block aspect-[868/1212] w-full select-none rounded-[4.5%/3.2%] object-cover shadow-[0_30px_60px_-15px_rgb(0_0_0/0.7)]"
              />
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={src}
                alt=""
                aria-hidden
                draggable={false}
                onLoad={() => setCaricata(true)}
                className={`absolute inset-0 h-full w-full select-none rounded-[4.5%/3.2%] object-cover transition-opacity duration-500 ${caricata ? "opacity-100" : "opacity-0"}`}
              />
            </>
          ) : (
            <div className="aspect-[5/7] w-full rounded-2xl bg-superficie-3" />
          )}
          {/* Riflesso: una fascia arcobaleno che scorre col mouse più un punto di luce. */}
          <div
            ref={riflesso}
            aria-hidden
            className="pointer-events-none absolute inset-0 overflow-hidden rounded-[4.5%/3.2%] opacity-0 transition-opacity duration-300"
          >
            <div
              className="absolute inset-0 opacity-35 mix-blend-color-dodge"
              style={{
                background:
                  "linear-gradient(115deg, transparent 22%, #ff9ee5 38%, #8fd8ff 50%, #c8ff2e 62%, transparent 78%)",
                backgroundSize: "250% 250%",
                backgroundPosition: "var(--px, 50%) var(--py, 50%)",
              }}
            />
            <div
              className="absolute inset-0 mix-blend-soft-light"
              style={{
                background:
                  "radial-gradient(circle at var(--px, 50%) var(--py, 50%), rgb(255 255 255 / 0.8), transparent 50%)",
              }}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
