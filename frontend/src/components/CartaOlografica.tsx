"use client";

// Immagine della carta che si inclina, con un riflesso olografico. Col mouse segue il puntatore;
// sul telefono segue il telefono stesso (giroscopio), così il dito resta libero di scorrere la
// pagina anche partendo dalla carta.
// Lo stato non passa da React: si scrivono variabili CSS sugli elementi, così niente ridisegni.
//
// Il mouse si legge su un contenitore che NON si muove: se lo si misurasse sulla carta inclinata,
// la sua forma cambierebbe a ogni movimento e l'effetto tremerebbe, e ai bordi la carta
// "scapperebbe" da sotto il cursore accendendo e spegnendo il riflesso di continuo.

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { senzaRimando } from "@/lib/api";

// Di quanti gradi va inclinato il telefono, rispetto a come lo si tiene, per l'inclinazione massima:
// pochi, perché un polso si gira di poco.
const GRADI_PIENI = 12;
// Quanto in fretta "come lo si tiene" segue il telefono (per evento, circa 60 al secondo): la carta
// risponde ai movimenti e, se il telefono resta fermo inclinato, torna dritta in qualche secondo.
const ADATTAMENTO = 0.003;
// Col telefono la carta si inclina più che col mouse: senza un puntatore sopra, deve vedersi.
const AMPIEZZA_GIROSCOPIO = 1.5;
// Lo spessore della carta: fogli uno dietro l'altro, mezzo pixel ciascuno. Esagerato rispetto a
// una carta vera, se no inclinandola il bordo non si vedrebbe.
const FOGLI = 12;
// Quanto la carta si stacca verso chi guarda quando la si muove.
const SOLLEVAMENTO = 40;

type DeviceOrientationConPermesso = typeof DeviceOrientationEvent & {
  requestPermission?: () => Promise<"granted" | "denied">;
};

function conGiroscopio(): boolean {
  return (
    typeof window !== "undefined" &&
    "DeviceOrientationEvent" in window &&
    window.matchMedia("(pointer: coarse)").matches &&
    !window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

/** Su iPhone il giroscopio va chiesto con un tocco; altrove si legge e basta. */
function chiedePermesso(): boolean {
  return (
    conGiroscopio() &&
    typeof (DeviceOrientationEvent as DeviceOrientationConPermesso).requestPermission === "function"
  );
}

const nessunaIscrizione = () => () => {};

/** Inclinazione del telefono come (destra-sinistra, avanti-indietro), qualunque sia il verso. */
function inclinazione(e: DeviceOrientationEvent): [number, number] | null {
  if (e.beta === null || e.gamma === null) return null;
  const verso = screen.orientation?.angle ?? 0;
  if (verso === 90) return [e.beta, -e.gamma];
  if (verso === 270 || verso === -90) return [-e.beta, e.gamma];
  if (verso === 180) return [-e.gamma, -e.beta];
  return [e.gamma, e.beta];
}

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
  const serveTocco = useSyncExternalStore(nessunaIscrizione, chiedePermesso, () => false);
  // Il giroscopio manda dati: su iPhone solo dopo il permesso, altrove subito.
  const [arriva, setArriva] = useState(false);
  const giroscopioAcceso = useSyncExternalStore(nessunaIscrizione, conGiroscopio, () => false);

  /** x e y da 0 a 1: dove sta la luce. La carta si inclina verso di lì. */
  function inclina(x: number, y: number, ampiezza = 1) {
    // Al massimo un aggiornamento per fotogramma.
    cancelAnimationFrame(fotogramma.current);
    fotogramma.current = requestAnimationFrame(() => {
      const c = carta.current;
      const l = riflesso.current;
      const a = area.current;
      if (!c || !l || !a) return;
      const gradiX = (0.5 - y) * 22 * ampiezza;
      const gradiY = (x - 0.5) * 28 * ampiezza;
      c.style.transform = `translateZ(${SOLLEVAMENTO}px) rotateX(${gradiX}deg) rotateY(${gradiY}deg)`;
      l.style.setProperty("--px", `${x * 100}%`);
      l.style.setProperty("--py", `${y * 100}%`);
      l.style.opacity = "1";
      // L'ombra cade dalla parte opposta alla luce.
      a.style.setProperty("--ombra-x", `${(0.5 - x) * 40 * ampiezza}px`);
      a.style.setProperty("--ombra-y", `${(0.5 - y) * 40 * ampiezza + 24}px`);
    });
  }

  useEffect(() => {
    if (!giroscopioAcceso) return;
    let riposo: [number, number] | null = null;
    function ascolta(e: DeviceOrientationEvent) {
      const ora = inclinazione(e);
      if (!ora) return;
      if (riposo === null) setArriva(true);
      riposo ??= ora;
      riposo = [
        riposo[0] + (ora[0] - riposo[0]) * ADATTAMENTO,
        riposo[1] + (ora[1] - riposo[1]) * ADATTAMENTO,
      ];
      const dx = Math.min(Math.max((ora[0] - riposo[0]) / GRADI_PIENI, -1), 1);
      const dy = Math.min(Math.max((ora[1] - riposo[1]) / GRADI_PIENI, -1), 1);
      inclina(0.5 + dx / 2, 0.5 + dy / 2, AMPIEZZA_GIROSCOPIO);
    }
    window.addEventListener("deviceorientation", ascolta);
    return () => {
      window.removeEventListener("deviceorientation", ascolta);
      cancelAnimationFrame(fotogramma.current);
    };
  }, [giroscopioAcceso]);

  async function attivaGiroscopio() {
    if (!serveTocco || arriva) return;
    const richiesta = (DeviceOrientationEvent as DeviceOrientationConPermesso).requestPermission;
    try {
      await richiesta?.();
    } catch {
      // Negato o chiesto fuori da un tocco: la carta resta ferma.
    }
  }

  function muovi(evento: React.PointerEvent<HTMLDivElement>) {
    // Il dito scorre la pagina: sul telefono la carta segue il giroscopio.
    if (evento.pointerType === "touch") return;
    if (!area.current || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const r = area.current.getBoundingClientRect();
    const x = Math.min(Math.max((evento.clientX - r.left) / r.width, 0), 1);
    const y = Math.min(Math.max((evento.clientY - r.top) / r.height, 0), 1);
    inclina(x, y);
  }

  function lascia(evento: React.PointerEvent<HTMLDivElement>) {
    if (evento.pointerType === "touch") return;
    cancelAnimationFrame(fotogramma.current);
    if (carta.current) carta.current.style.transform = "";
    if (riflesso.current) riflesso.current.style.opacity = "0";
    area.current?.style.removeProperty("--ombra-x");
    area.current?.style.removeProperty("--ombra-y");
  }

  return (
    <div>
      <div
        ref={area}
        onPointerMove={muovi}
        onPointerLeave={lascia}
        onClick={attivaGiroscopio}
        className="relative [perspective:1200px]"
      >
        {/* Ombra sul tavolo: resta giù e scivola dalla parte opposta alla luce. */}
        <div
          aria-hidden
          className="absolute inset-x-[8%] inset-y-[6%] rounded-[2rem] bg-black/70 blur-2xl transition-transform duration-300 ease-out"
          style={{ transform: "translate(var(--ombra-x, 0px), var(--ombra-y, 24px))" }}
        />
        {/* All'arrivo la carta "gira" come se la stessi sfilando dal mazzo. */}
        <div className="gira">
          <div
            ref={carta}
            className="relative w-full transition-transform duration-300 ease-out will-change-transform [transform-style:preserve-3d]"
          >
            {/* Lo spessore: fogli sempre più scuri dietro il fronte, si vedono quando la carta
                si inclina. */}
            {Array.from({ length: FOGLI }, (_, i) => (
              <div
                key={i}
                aria-hidden
                className="absolute inset-0 rounded-[4.5%/3.2%]"
                style={{
                  transform: `translateZ(${-(i + 1) * 0.5}px)`,
                  background: `hsl(40 6% ${82 - i * 4}%)`,
                }}
              />
            ))}
            {/* Il fronte è piatto: così riflesso e luce si fondono con l'immagine. */}
            <div className="relative">
              {src ? (
                <>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={anteprima ? senzaRimando(anteprima) : src}
                    alt={alt}
                    draggable={false}
                    className="block aspect-[868/1212] w-full select-none rounded-[4.5%/3.2%] object-cover"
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
              {/* Riflesso: una fascia arcobaleno che scorre col movimento più un punto di luce. */}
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
                {/* La parte lontana dalla luce si scurisce: è questo che fa sembrare la carta un
                  oggetto e non un'immagine. */}
                <div
                  className="absolute inset-0 mix-blend-multiply"
                  style={{
                    background:
                      "radial-gradient(circle at calc(100% - var(--px, 50%)) calc(100% - var(--py, 50%)), rgb(0 0 0 / 0.45), transparent 75%)",
                  }}
                />
              </div>
            </div>
          </div>
        </div>
      </div>
      {serveTocco && !arriva && (
        <p className="mt-3 text-center text-xs text-spento">Tocca la carta e inclina il telefono</p>
      )}
    </div>
  );
}
