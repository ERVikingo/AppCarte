"use client";

// Componenti base del design system (stile "street"). Si vedono tutti insieme nella pagina /design.

import {
  type ComponentProps,
  type CSSProperties,
  type ReactNode,
  useEffect,
  useRef,
  useState,
} from "react";
import { createPortal } from "react-dom";
import { senzaRimando } from "@/lib/api";

/** Unisce classi CSS saltando quelle vuote. */
export function classi(...valori: (string | false | null | undefined)[]): string {
  return valori.filter(Boolean).join(" ");
}

/** Ombra piena sfalsata, come un adesivo staccato dal foglio. */
export const OMBRA = "shadow-[3px_3px_0_0_var(--ombra)]";
export const OMBRA_GRANDE = "shadow-[6px_6px_0_0_var(--ombra)]";

export type Tono = "normale" | "brand" | "viola" | "rosa" | "pesca" | "cielo";

/** Sfondo e colore del testo per i blocchi colorati. */
export const STILI_TONO: Record<Tono, string> = {
  normale: "border border-linea bg-superficie text-testo",
  brand: "grana bg-brand text-su-brand",
  viola: "grana bg-viola text-white",
  rosa: "grana bg-rosa text-[#111]",
  pesca: "grana bg-pesca text-[#111]",
  cielo: "grana bg-cielo text-[#111]",
};

/** Riquadro della griglia Bento: lo sfondo di ogni blocco di contenuto. */
export function Pannello({
  titolo,
  azione,
  tono = "normale",
  className,
  style,
  children,
}: {
  titolo?: ReactNode;
  azione?: ReactNode;
  tono?: Tono;
  className?: string;
  style?: CSSProperties;
  children: ReactNode;
}) {
  return (
    <section className={classi("rounded-pannello p-5", STILI_TONO[tono], className)} style={style}>
      {(titolo || azione) && (
        <header className="mb-4 flex items-center justify-between gap-3 [&>:not(h2)]:shrink-0 [&>a]:whitespace-nowrap">
          {titolo && (
            <h2
              className={classi(
                "text-xs font-semibold uppercase tracking-[0.12em]",
                tono === "normale" ? "text-tenue" : "opacity-70",
              )}
            >
              {titolo}
            </h2>
          )}
          {azione}
        </header>
      )}
      {children}
    </section>
  );
}

type VarianteBottone = "primario" | "secondario" | "fantasma";

const STILI_BOTTONE: Record<VarianteBottone, string> = {
  primario: `border-2 border-ombra bg-brand text-su-brand ${OMBRA} hover:-translate-x-px hover:-translate-y-px hover:shadow-[4px_4px_0_0_var(--ombra)] active:translate-x-0.5 active:translate-y-0.5 active:shadow-none`,
  secondario: "border border-linea bg-superficie-2 text-testo hover:bg-superficie-3",
  fantasma: "text-tenue hover:bg-superficie-2 hover:text-testo",
};

export function Bottone({
  variante = "primario",
  className,
  ...resto
}: ComponentProps<"button"> & { variante?: VarianteBottone }) {
  return (
    <button
      className={classi(
        "inline-flex items-center justify-center gap-2 rounded-full px-5 py-2.5 text-sm font-bold transition",
        // Disattivato: grigio pulito e senza ombra, mai il verde sbiadito che diventa color fango.
        "disabled:pointer-events-none disabled:border-linea disabled:bg-superficie-2 disabled:text-spento disabled:shadow-none",
        STILI_BOTTONE[variante],
        className,
      )}
      {...resto}
    />
  );
}

export function Campo({ className, ...resto }: ComponentProps<"input">) {
  return (
    <input
      className={classi(
        "w-full rounded-full border border-linea bg-superficie-2 px-4 py-3 text-sm text-testo outline-none placeholder:text-spento focus:border-brand focus:ring-4 focus:ring-brand-tenue",
        className,
      )}
      {...resto}
    />
  );
}

export function Selettore({ className, ...resto }: ComponentProps<"select">) {
  return (
    <select
      className={classi(
        "rounded-full border border-linea bg-superficie-2 px-4 py-3 text-sm text-testo outline-none focus:border-brand",
        className,
      )}
      {...resto}
    />
  );
}

/**
 * Lo sfondo scuro di una finestra (modulo, scelta, carta a tutto schermo): su telefono la finestra
 * sale dal basso, su PC sta al centro. Si chiude con Esc o toccando fuori; finché è aperta la
 * pagina sotto non scorre.
 * Sta nel <body>: dentro un riquadro inclinato, spostato o animato il "fixed" non coprirebbe la
 * pagina ma solo quel riquadro.
 */
export function Finestra({
  onChiudi,
  className,
  children,
}: {
  onChiudi: () => void;
  className?: string;
  children: ReactNode;
}) {
  // onChiudi cambia a ogni disegno di chi la usa: qui serve solo l'ultima.
  const chiudi = useRef(onChiudi);
  useEffect(() => {
    chiudi.current = onChiudi;
  });
  useEffect(() => {
    const tasto = (e: KeyboardEvent) => e.key === "Escape" && chiudi.current();
    document.addEventListener("keydown", tasto);
    // Pagina ferma sotto la finestra; su PC si compensa la barra di scorrimento che sparisce.
    const html = document.documentElement;
    const prima = { scorrimento: html.style.overflow, margine: html.style.paddingRight };
    const barra = window.innerWidth - html.clientWidth;
    html.style.overflow = "hidden";
    if (barra > 0) html.style.paddingRight = `${barra}px`;
    return () => {
      document.removeEventListener("keydown", tasto);
      html.style.overflow = prima.scorrimento;
      html.style.paddingRight = prima.margine;
    };
  }, []);
  return createPortal(
    <div
      className={classi(
        "fixed inset-0 z-50 flex items-end justify-center overscroll-contain bg-black/60 px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-[max(0.75rem,env(safe-area-inset-top))] backdrop-blur-sm sm:items-center",
        className,
      )}
      onPointerDown={(e) => e.target === e.currentTarget && onChiudi()}
    >
      {children}
    </div>,
    document.body,
  );
}

/** Pillola che si accende e si spegne (filtri). */
export function Filtro({
  attivo,
  onCambio,
  children,
}: {
  attivo: boolean;
  onCambio: (valore: boolean) => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={attivo}
      onClick={() => onCambio(!attivo)}
      className={classi(
        "rounded-full border-2 px-3.5 py-1.5 text-xs font-bold transition pointer-coarse:px-4 pointer-coarse:py-2.5",
        attivo
          ? "border-brand bg-brand text-su-brand"
          : "border-linea text-tenue hover:border-tenue hover:text-testo",
      )}
    >
      {children}
    </button>
  );
}

/**
 * Adesivo: etichetta colorata leggermente storta. `mano` usa il font a pennarello.
 * Da usare con parsimonia: uno o due per schermata.
 */
export function Adesivo({
  tono = "brand",
  inclinazione = -4,
  mano = false,
  className,
  children,
}: {
  tono?: Exclude<Tono, "normale"> | "nero";
  inclinazione?: number;
  mano?: boolean;
  className?: string;
  children: ReactNode;
}) {
  // Due livelli: fuori la rotazione fissa, dentro il "pop" d'ingresso e il dondolio al passaggio.
  return (
    <span className="inline-block" style={{ transform: `rotate(${inclinazione}deg)` }}>
      <span
        className={classi(
          "inline-block animate-pop rounded-lg border-2 border-ombra px-2.5 py-1 text-xs font-extrabold uppercase leading-none hover:animate-dondola",
          OMBRA,
          tono === "nero" ? "bg-testo text-fondo" : STILI_TONO[tono],
          mano && "font-pennarello text-sm font-normal normal-case",
          className,
        )}
      >
        {children}
      </span>
    </span>
  );
}

/**
 * Striscia "mercato" che scorre piano, come il ticker di un'app di borsa. Si ferma sotto il mouse,
 * così le voci con un link si possono cliccare; i bordi sfumano per non tagliare le voci di netto.
 */
export function Ticker({
  voci,
  etichetta = "Mercato",
  className,
}: {
  voci: ReactNode[];
  etichetta?: string;
  className?: string;
}) {
  // Le voci sono ripetute due volte: l'animazione scorre di metà e riparte senza salti.
  const giro = [...voci, ...voci];
  return (
    <div
      className={classi(
        "group flex items-stretch overflow-hidden rounded-2xl border border-linea bg-superficie",
        className,
      )}
    >
      <span className="flex shrink-0 items-center gap-2 border-r border-linea px-4 text-[11px] font-bold uppercase tracking-[0.14em] text-tenue">
        <span className="relative flex h-2 w-2">
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-brand opacity-70" />
          <span className="relative inline-flex h-2 w-2 rounded-full bg-brand" />
        </span>
        {etichetta}
      </span>
      <div className="min-w-0 flex-1 overflow-hidden [mask-image:linear-gradient(to_right,transparent,black_4%,black_96%,transparent)]">
        <div className="flex w-max animate-nastro items-center py-2 pl-2 group-hover:[animation-play-state:paused]">
          {giro.map((voce, i) => (
            // La seconda copia serve solo all'animazione: i lettori di schermo la saltano.
            <span key={i} className="flex items-center" aria-hidden={i >= voci.length}>
              {voce}
              <span className="mx-2 h-5 w-px bg-linea" />
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

/**
 * Immagine di una carta che compare con una dissolvenza quando è arrivata; prima si vede un
 * rettangolo che pulsa. Evita il "salto" delle immagini che arrivano tardi.
 */
export function ImmagineCarta({
  src,
  alt,
  className,
  srcSet,
  sizes,
  subito = false,
}: {
  src: string | null;
  alt: string;
  className?: string;
  /** Le misure disponibili, con `sizes` quanto è larga sullo schermo: il browser sceglie. */
  srcSet?: string;
  sizes?: string;
  /** Per le prime carte della pagina: si scaricano prima di tutto il resto. */
  subito?: boolean;
}) {
  const [caricata, setCaricata] = useState(false);
  return (
    <span
      className={classi(
        "relative block overflow-hidden rounded-[4.5%/3.2%] bg-superficie-3",
        !caricata && "animate-pulse",
        className,
      )}
    >
      {src && (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={senzaRimando(src)}
          srcSet={srcSet}
          sizes={sizes}
          alt={alt}
          loading={subito ? "eager" : "lazy"}
          fetchPriority={subito ? "high" : undefined}
          decoding="async"
          draggable={false}
          onLoad={() => setCaricata(true)}
          ref={(img) => {
            // Se l'immagine era già in cache, il caricamento può finire prima che React ascolti.
            if (img?.complete && img.naturalWidth > 0) setCaricata(true);
          }}
          className={classi(
            "h-full w-full object-cover transition-opacity duration-200",
            caricata ? "opacity-100" : "opacity-0",
          )}
        />
      )}
    </span>
  );
}

type ToniEtichetta = "neutro" | "brand" | "su" | "giu" | "avviso" | "vinted";

const STILI_ETICHETTA: Record<ToniEtichetta, string> = {
  neutro: "bg-superficie-3 text-tenue",
  brand: "bg-brand text-su-brand",
  su: "bg-su-tenue text-su",
  giu: "bg-giu-tenue text-giu",
  avviso: "bg-avviso-tenue text-avviso",
  vinted: "bg-vinted-tenue text-vinted",
};

export function Etichetta({
  tono = "neutro",
  className,
  children,
}: {
  tono?: ToniEtichetta;
  className?: string;
  children: ReactNode;
}) {
  return (
    <span
      className={classi(
        "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold tracking-wide",
        STILI_ETICHETTA[tono],
        className,
      )}
    >
      {children}
    </span>
  );
}

/** Tag lingua: IT, EN, JP... */
export function TagLingua({ lingua, className }: { lingua: string; className?: string }) {
  return (
    <span
      className={classi(
        "inline-flex h-5 min-w-7 items-center justify-center rounded-md border border-current/30 px-1 font-mono text-[10px] font-bold",
        className,
      )}
    >
      {lingua}
    </span>
  );
}

const TONO_CONDIZIONE: Record<string, ToniEtichetta> = {
  NM: "su",
  EX: "vinted",
  GD: "avviso",
  LP: "giu",
};

export function TagCondizione({ condizione }: { condizione: string | null }) {
  if (!condizione) return <Etichetta>?</Etichetta>;
  return <Etichetta tono={TONO_CONDIZIONE[condizione] ?? "neutro"}>{condizione}</Etichetta>;
}

export type Confidenza = "alta" | "media" | "bassa";

const DATI_CONFIDENZA: Record<Confidenza, { tono: ToniEtichetta; testo: string; tacche: number }> =
  {
    alta: { tono: "su", testo: "Confidenza alta", tacche: 3 },
    media: { tono: "avviso", testo: "Confidenza media", tacche: 2 },
    bassa: { tono: "giu", testo: "Confidenza bassa", tacche: 1 },
  };

export function BadgeConfidenza({ livello }: { livello: Confidenza }) {
  const { tono, testo, tacche } = DATI_CONFIDENZA[livello];
  return (
    <Etichetta tono={tono}>
      <span className="flex items-end gap-0.5" aria-hidden>
        {[1, 2, 3].map((n) => (
          <span
            key={n}
            className={classi("w-0.5 rounded-full bg-current", n > tacche && "opacity-25")}
            style={{ height: 3 + n * 2 }}
          />
        ))}
      </span>
      {testo}
    </Etichetta>
  );
}

/** Variazione percentuale colorata: verde se sale, rosso se scende; il segno al posto delle frecce. */
export function Variazione({ percento, className }: { percento: number; className?: string }) {
  const sale = percento >= 0;
  return (
    <span className={classi("cifre text-xs font-bold", sale ? "text-su" : "text-giu", className)}>
      {sale ? "+" : "−"}
      {Math.abs(percento).toLocaleString("it-IT", { maximumFractionDigits: 1 })}%
    </span>
  );
}

/** Numero che sale da 0 al valore in meno di un secondo (rallentando alla fine). */
export function Contatore({
  valore,
  formatta,
  durata = 900,
}: {
  valore: number;
  formatta: (n: number) => string;
  durata?: number;
}) {
  const [mostrato, setMostrato] = useState(0);
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const fermo = requestAnimationFrame(() => setMostrato(valore));
      return () => cancelAnimationFrame(fermo);
    }
    const inizio = performance.now();
    let fotogramma = 0;
    const passo = (adesso: number) => {
      const t = Math.min((adesso - inizio) / durata, 1);
      setMostrato(valore * (1 - Math.pow(1 - t, 3)));
      if (t < 1) fotogramma = requestAnimationFrame(passo);
    };
    fotogramma = requestAnimationFrame(passo);
    return () => cancelAnimationFrame(fotogramma);
  }, [valore, durata]);
  return <>{formatta(mostrato)}</>;
}

/** Numero grande di un riquadro Bento. */
export function Kpi({
  etichetta,
  valore,
  formatta,
  sotto,
  tono = "normale",
  adesivo,
}: {
  etichetta: string;
  valore: string | number;
  /** Se c'è e valore è un numero, il numero sale da 0 con un'animazione. */
  formatta?: (n: number) => string;
  sotto?: ReactNode;
  tono?: Tono;
  adesivo?: ReactNode;
}) {
  return (
    <div
      className={classi(
        // @container: il numero si regola sulla larghezza del riquadro, non dello schermo.
        "@container relative flex h-full flex-col justify-between gap-6 rounded-pannello p-4 transition duration-300 hover:-translate-y-1 sm:p-5",
        STILI_TONO[tono],
      )}
    >
      {adesivo && <div className="absolute -right-2 -top-3 z-10">{adesivo}</div>}
      <div
        className={classi(
          "text-xs font-semibold uppercase tracking-[0.12em]",
          tono === "normale" ? "text-tenue" : "opacity-70",
        )}
      >
        {etichetta}
      </div>
      <div>
        {/* Su telefono due riquadri stanno affiancati: lì il numero si stringe e non va a capo. */}
        <div className="cifre titolo whitespace-nowrap text-[clamp(1.5rem,17cqw,2.6rem)]">
          {typeof valore === "number" && formatta ? (
            <Contatore valore={valore} formatta={formatta} />
          ) : (
            valore
          )}
        </div>
        {sotto && <div className="mt-2 text-xs">{sotto}</div>}
      </div>
    </div>
  );
}

/** Mini grafico a linea senza assi, per elenchi e riquadri. */
export function Sparkline({
  valori,
  larghezza = 96,
  altezza = 32,
  className,
}: {
  valori: number[];
  larghezza?: number;
  altezza?: number;
  className?: string;
}) {
  if (valori.length < 2) return null;
  const min = Math.min(...valori);
  const max = Math.max(...valori);
  const punti = valori
    .map((v, i) => {
      const x = (i / (valori.length - 1)) * larghezza;
      const y = altezza - 2 - ((v - min) / (max - min || 1)) * (altezza - 4);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  const sale = valori[valori.length - 1] >= valori[0];
  return (
    <svg
      width={larghezza}
      height={altezza}
      viewBox={`0 0 ${larghezza} ${altezza}`}
      className={classi(sale ? "text-su" : "text-giu", className)}
      aria-hidden
    >
      <polyline
        className="disegna"
        pathLength={1}
        points={punti}
        fill="none"
        stroke="currentColor"
        strokeWidth={2.25}
        strokeLinejoin="round"
        strokeLinecap="round"
      />
    </svg>
  );
}

/** Messaggio per stati vuoti ed errori. */
export function Avviso({
  tono = "neutro",
  children,
}: {
  tono?: "neutro" | "errore";
  children: ReactNode;
}) {
  return (
    <div
      className={classi(
        "rounded-2xl border p-4 text-sm",
        tono === "errore"
          ? "border-giu/40 bg-giu-tenue text-testo"
          : "border-dashed border-linea text-tenue",
      )}
    >
      {children}
    </div>
  );
}

/** Rettangolo grigio che pulsa mentre i dati arrivano. */
export function Segnaposto({ className }: { className?: string }) {
  return <div className={classi("animate-pulse rounded-2xl bg-superficie-2", className)} />;
}
