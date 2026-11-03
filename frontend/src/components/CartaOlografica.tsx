"use client";

// Immagine della carta che si inclina, con un riflesso olografico. Col mouse segue il puntatore;
// sul telefono segue il telefono stesso (giroscopio), così il dito resta libero di scorrere la
// pagina anche partendo dalla carta.
// Lo stato non passa da React: si scrivono variabili CSS sugli elementi, così niente ridisegni.
//
// Il mouse si legge su un contenitore che NON si muove: se lo si misurasse sulla carta inclinata,
// la sua forma cambierebbe a ogni movimento e l'effetto tremerebbe, e ai bordi la carta
// "scapperebbe" da sotto il cursore accendendo e spegnendo il riflesso di continuo.

import {
  type CSSProperties,
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { senzaRimando } from "@/lib/api";

// Di quanti gradi va inclinato il telefono, rispetto a come lo si tiene, per l'inclinazione massima:
// pochi, perché un polso si gira di poco.
const GRADI_PIENI = 12;
// Quanto in fretta "come lo si tiene" segue il telefono (per evento, circa 60 al secondo): la carta
// risponde ai movimenti e, se il telefono resta fermo inclinato, torna dritta in qualche secondo.
const ADATTAMENTO = 0.003;
// Col telefono la carta si inclina più che col mouse: senza un puntatore sopra, deve vedersi.
const AMPIEZZA_GIROSCOPIO = 1.5;
// Quanto della strada verso la nuova posizione la carta fa a ogni fotogramma: abbastanza da
// seguire il mouse senza ritardo visibile, poco da coprire il tremolio del giroscopio.
const MORBIDEZZA = 0.2;

/** Come sta la carta: x e y da 0 a 1 (dove sta la luce), quanto si inclina, quanto è acceso il
 * riflesso (0 spento, 1 pieno). */
type Posa = { x: number; y: number; ampiezza: number; luce: number };
const A_RIPOSO: Posa = { x: 0.5, y: 0.5, ampiezza: 1, luce: 0 };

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
 * La carta stessa, più satura, come materiale del foil: così il riflesso ha i colori di ogni
 * carta. Le immagini di CardTrader non si possono leggere pixel per pixel (niente CORS), ma come
 * sfondo CSS sì. Resta allineata alla carta: se si spostasse, nella fascia si vedrebbe una
 * seconda carta sfalsata sopra la prima.
 */
function strisciaDiCarta(immagine: string, filtro: string): CSSProperties {
  return {
    backgroundImage: `url("${immagine}")`,
    backgroundSize: "cover",
    backgroundPosition: "center",
    filter: filtro,
  };
}

/** Maschera a fascia diagonale che segue la luce: del foil si vede solo questa striscia. */
function fascia(passi: string, spostamento = "0%"): CSSProperties {
  const maschera = `linear-gradient(115deg, ${passi})`;
  const posizione = `calc(var(--px, 50%) + ${spostamento}) var(--py, 50%)`;
  return {
    maskImage: maschera,
    WebkitMaskImage: maschera,
    maskSize: "250% 250%",
    WebkitMaskSize: "250% 250%",
    maskPosition: posizione,
    WebkitMaskPosition: posizione,
  };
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
  // Il foil si colora con la carta stessa: basta la miniatura, che il browser ha già.
  const foil = anteprima ? senzaRimando(anteprima) : src;

  // Dove vuole andare la carta e dove sta adesso: a ogni fotogramma si avvicina di un pezzo.
  // Inclinazione e riflesso escono dallo stesso conto, quindi si muovono insieme.
  const meta = useRef<Posa>({ ...A_RIPOSO });
  const posa = useRef<Posa>({ ...A_RIPOSO });

  const disegna = useCallback((p: Posa) => {
    const c = carta.current;
    const l = riflesso.current;
    if (!c || !l) return;
    const gradiX = (0.5 - p.y) * 16 * p.ampiezza;
    const gradiY = (p.x - 0.5) * 20 * p.ampiezza;
    c.style.transform = `rotateX(${gradiX}deg) rotateY(${gradiY}deg) scale(${1 + 0.02 * p.luce})`;
    l.style.setProperty("--px", `${p.x * 100}%`);
    l.style.setProperty("--py", `${p.y * 100}%`);
    l.style.setProperty("--luce", `${p.luce}`);
  }, []);

  const anima = useCallback(() => {
    if (fotogramma.current) return;
    const passo = () => {
      const p = posa.current;
      const m = meta.current;
      let ferma = true;
      for (const k of ["x", "y", "ampiezza", "luce"] as const) {
        const scarto = m[k] - p[k];
        if (Math.abs(scarto) > 0.0005) ferma = false;
        p[k] = Math.abs(scarto) > 0.0005 ? p[k] + scarto * MORBIDEZZA : m[k];
      }
      disegna(p);
      fotogramma.current = ferma ? 0 : requestAnimationFrame(passo);
    };
    fotogramma.current = requestAnimationFrame(passo);
  }, [disegna]);

  /** x e y da 0 a 1: dove sta la luce. La carta si inclina verso di lì. */
  const inclina = useCallback(
    (x: number, y: number, ampiezza = 1) => {
      meta.current = { x, y, ampiezza, luce: 1 };
      anima();
    },
    [anima],
  );

  useEffect(() => () => cancelAnimationFrame(fotogramma.current), []);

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
    return () => window.removeEventListener("deviceorientation", ascolta);
  }, [giroscopioAcceso, inclina]);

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
    meta.current = { ...A_RIPOSO };
    anima();
  }

  return (
    <div>
      <div
        ref={area}
        onPointerMove={muovi}
        onPointerLeave={lascia}
        onClick={attivaGiroscopio}
        className="[perspective:1200px]"
      >
        {/* All'arrivo la carta "gira" come se la stessi sfilando dal mazzo. */}
        <div className="gira">
          <div ref={carta} className="relative w-full will-change-transform">
            {src ? (
              <>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={anteprima ? senzaRimando(anteprima) : src}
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
            {/* Riflesso: fasce lucide fatte con i colori della carta, che scorrono col movimento,
                più un punto di luce. Si accende strato per strato (--luce) e non sul contenitore:
                un contenitore semitrasparente staccherebbe gli strati dalla carta e, mentre
                compare, la fascia si vedrebbe piatta invece che fusa con l'immagine. Ogni strato
                ha i suoi angoli arrotondati, senza overflow-hidden, per la stessa ragione. */}
            <div ref={riflesso} aria-hidden className="pointer-events-none absolute inset-0">
              {foil && (
                <>
                  <div
                    className="absolute inset-0 rounded-[4.5%/3.2%] mix-blend-color-dodge"
                    style={{
                      opacity: "calc(var(--luce, 0) * 0.85)",
                      // Più satura e un po' più scura della carta: con color-dodge accende i suoi
                      // colori invece di sbiancarli.
                      ...strisciaDiCarta(foil, "saturate(4) brightness(0.8)"),
                      ...fascia("transparent 30%, #000 45%, #000 55%, transparent 70%"),
                    }}
                  />
                  {/* Seconda fascia sottile, coi colori appena ruotati: il cangiante del foil. */}
                  <div
                    className="absolute inset-0 rounded-[4.5%/3.2%] mix-blend-color-dodge"
                    style={{
                      opacity: "calc(var(--luce, 0) * 0.6)",
                      ...strisciaDiCarta(foil, "saturate(5) brightness(0.8) hue-rotate(45deg)"),
                      ...fascia("transparent 42%, #000 48%, transparent 54%", "62%"),
                    }}
                  />
                </>
              )}
              <div
                className="absolute inset-0 rounded-[4.5%/3.2%] mix-blend-soft-light"
                style={{
                  opacity: "var(--luce, 0)",
                  background:
                    "radial-gradient(circle at var(--px, 50%) var(--py, 50%), rgb(255 255 255 / 0.8), transparent 50%)",
                }}
              />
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
