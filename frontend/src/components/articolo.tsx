"use client";

// Come si vedono i diversi "articoli": la carta raw (immagine ritagliata a misura di carta), la
// carta GRADATA (dentro una custodia della società di grading, come su Collectr) e il prodotto
// SIGILLATO (immagine intera, mai ritagliata). Né la gradata né il sigillato hanno l'effetto
// olografico: quello resta solo sulla scheda delle carte raw.

import { type CSSProperties, useState } from "react";
import { immagine } from "@/lib/api";
import { ImmagineCarta, classi } from "./ui";

/** "PSA 9" -> { societa: "PSA", voto: "9" }. */
export function leggiGrading(etichetta: string | null): { societa: string; voto: string } | null {
  if (!etichetta) return null;
  const [societa, voto] = etichetta.split(" ");
  return societa && voto ? { societa, voto } : null;
}

/**
 * Immagine di un prodotto sigillato: intera (object-contain), su uno sfondo neutro. Le foto dei
 * box e delle bustine hanno proporzioni diverse da quelle delle carte e ritagliate perdono pezzi.
 */
export function ImmagineProdotto({
  src,
  alt,
  className,
}: {
  src: string | null;
  alt: string;
  className?: string;
}) {
  const [caricata, setCaricata] = useState(false);
  return (
    <span
      className={classi(
        "relative flex items-center justify-center overflow-hidden rounded-2xl bg-superficie-2 p-1.5",
        !caricata && "animate-pulse",
        className,
      )}
    >
      {src && (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={src}
          alt={alt}
          loading="lazy"
          draggable={false}
          onLoad={() => setCaricata(true)}
          ref={(img) => {
            if (img?.complete && img.naturalWidth > 0) setCaricata(true);
          }}
          className={classi(
            "max-h-full max-w-full object-contain transition duration-500",
            caricata ? "opacity-100" : "opacity-0",
          )}
        />
      )}
    </span>
  );
}

type StileSocieta = {
  /** Fondo dell'etichetta in cima alla custodia. */
  etichetta: string;
  /** Colore della sigla della società. */
  marchio: string;
  /** Colore del testo piccolo (nome della carta, codice). */
  testo: string;
  /** Fondo e colore del riquadro con il voto. */
  votoSfondo: string;
  votoColore: string;
  /** Voto 10: spesso ha un colore speciale. */
  votoDieci?: { sfondo: string; colore: string };
};

// Stilizzati: ricordano le etichette delle società ma non sono i loro loghi.
const STILI: Record<string, StileSocieta> = {
  PSA: {
    etichetta: "linear-gradient(#fbfaf6, #ece8de)",
    marchio: "#c8102e",
    testo: "#1c1c1c",
    votoSfondo: "transparent",
    votoColore: "#111",
  },
  BGS: {
    etichetta: "linear-gradient(#1b1b1b, #3b3b3b)",
    marchio: "#e6e6e6",
    testo: "#d4d4d4",
    votoSfondo: "linear-gradient(#f2f2f2, #bcbcbc)",
    votoColore: "#111",
    votoDieci: { sfondo: "linear-gradient(#f6e27a, #c79a1b)", colore: "#1a1200" },
  },
  CGC: {
    etichetta: "linear-gradient(#ffffff, #e9eef7)",
    marchio: "#0b4ea2",
    testo: "#14274a",
    votoSfondo: "#0b4ea2",
    votoColore: "#fff",
  },
  SGC: {
    etichetta: "linear-gradient(#101010, #262626)",
    marchio: "#ffffff",
    testo: "#cfcfcf",
    votoSfondo: "#18a558",
    votoColore: "#fff",
  },
  GRAAD: {
    etichetta: "linear-gradient(#17233f, #0f1830)",
    marchio: "#ff8a00",
    testo: "#d6def0",
    votoSfondo: "#ff8a00",
    votoColore: "#111",
  },
  AP: {
    etichetta: "linear-gradient(#2d2d2d, #181818)",
    marchio: "#d4af37",
    testo: "#d9d9d9",
    votoSfondo: "#d4af37",
    votoColore: "#1a1200",
  },
};

const STILE_GENERICO: StileSocieta = {
  etichetta: "linear-gradient(#f2f2f2, #d8d8d8)",
  marchio: "#333",
  testo: "#222",
  votoSfondo: "transparent",
  votoColore: "#111",
};

const DESCRIZIONI: Record<string, Record<string, string>> = {
  PSA: {
    "10": "GEM MT",
    "9": "MINT",
    "8": "NM-MT",
    "7": "NEAR MINT",
    "6": "EX-MT",
    "5": "EXCELLENT",
    "4": "VG-EX",
    "3": "VERY GOOD",
    "2": "GOOD",
    "1": "POOR",
  },
  BGS: {
    "10": "PRISTINE",
    "9.5": "GEM MINT",
    "9": "MINT",
    "8.5": "NM-MT+",
    "8": "NM-MT",
    "7.5": "NEAR MINT+",
    "7": "NEAR MINT",
  },
  CGC: {
    "10": "PRISTINE",
    "9.5": "GEM MINT",
    "9": "MINT",
    "8.5": "NM/MT+",
    "8": "NM/MT",
    "7.5": "NEAR MINT+",
    "7": "NEAR MINT",
  },
};

const taglia = (testo: string, lunghezza: number) =>
  testo.length > lunghezza ? `${testo.slice(0, lunghezza - 1)}…` : testo;

/**
 * Carta gradata dentro una custodia rigida, come le slab vere: plastica trasparente con il bordo
 * spesso, il vano scuro con la carta e in alto l'etichetta della società (sigla, nome della carta,
 * codice e voto). Le proporzioni sono quelle di una slab (circa 3:5) e tutte le misure interne
 * sono in unità del contenitore (cqw): si adatta a qualunque larghezza gli dai. Se non gli dai una
 * larghezza riempie quella disponibile. Niente effetti olografici e niente numeri di certificato
 * o codici a barre: sono scritte che esistono solo sulle slab vere, e inventarle sarebbe fuorviante.
 */
export function SlabGradata({
  src,
  alt,
  societa,
  voto,
  nome,
  codice,
  className,
}: {
  src: string | null;
  alt: string;
  societa: string;
  voto: string;
  nome: string;
  codice?: string;
  className?: string;
}) {
  const stile = STILI[societa.toUpperCase()] ?? STILE_GENERICO;
  const numero = String(Number(voto));
  const dieci = numero === "10" && stile.votoDieci;
  const descrizione = DESCRIZIONI[societa.toUpperCase()]?.[numero] ?? "GRADE";
  const colore: CSSProperties = {
    background: dieci ? stile.votoDieci?.sfondo : stile.votoSfondo,
    color: dieci ? stile.votoDieci?.colore : stile.votoColore,
  };
  return (
    <div
      role="img"
      aria-label={`${alt || nome}, ${societa} ${numero}`}
      // La larghezza la decide chi lo usa; senza, riempie lo spazio. Mai entrambe: si annullano.
      className={classi("relative aspect-[3/5] select-none", className ?? "w-full")}
      style={{ containerType: "inline-size" }}
    >
      {/* Plastica trasparente, con il bordo spesso */}
      <div
        className="absolute inset-0"
        style={{
          borderRadius: "5.5cqw",
          border: "1.8cqw solid rgba(255,255,255,0.4)",
          background:
            "linear-gradient(160deg, rgba(255,255,255,0.3), rgba(255,255,255,0.07) 45%, rgba(255,255,255,0.2))",
          boxShadow: "0 3cqw 7cqw -3cqw rgba(0,0,0,0.8), inset 0 0 0 0.6cqw rgba(0,0,0,0.35)",
        }}
      />
      {/* Il vano scuro dove sta la carta */}
      <div
        className="absolute"
        style={{
          inset: "3.6cqw",
          borderRadius: "3cqw",
          background: "linear-gradient(#17171d, #0b0b0f)",
          boxShadow: "inset 0 0 0 0.5cqw rgba(255,255,255,0.1)",
        }}
      />
      {/* Etichetta della società */}
      <div
        className="absolute flex items-stretch overflow-hidden"
        style={{
          left: "6.5cqw",
          right: "6.5cqw",
          top: "6.5cqw",
          height: "28cqw",
          borderRadius: "1.6cqw",
          background: stile.etichetta,
          boxShadow: "inset 0 0 0 0.4cqw rgba(0,0,0,0.2)",
        }}
      >
        <div
          className="flex min-w-0 flex-1 flex-col justify-between"
          style={{ padding: "2.6cqw 3cqw" }}
        >
          <div
            style={{
              color: stile.marchio,
              fontSize: "7.5cqw",
              fontWeight: 900,
              letterSpacing: "0.06em",
              lineHeight: 1,
            }}
          >
            {societa.toUpperCase()}
          </div>
          <div className="min-w-0">
            <div
              className="truncate"
              style={{ color: stile.testo, fontSize: "4.6cqw", fontWeight: 800, lineHeight: 1.15 }}
            >
              {taglia(nome, 24)}
            </div>
            {codice && (
              <div
                className="truncate font-mono"
                style={{
                  color: stile.testo,
                  fontSize: "3.4cqw",
                  opacity: 0.75,
                  lineHeight: 1.3,
                }}
              >
                {codice}
              </div>
            )}
          </div>
        </div>
        <div
          className="flex shrink-0 flex-col items-center justify-center text-center"
          style={{ width: "28cqw", ...colore }}
        >
          <div
            style={{
              fontSize: "3.1cqw",
              fontWeight: 800,
              letterSpacing: "0.03em",
              lineHeight: 1,
            }}
          >
            {descrizione}
          </div>
          <div style={{ fontSize: "15cqw", fontWeight: 900, lineHeight: 1, marginTop: "1cqw" }}>
            {numero}
          </div>
        </div>
      </div>
      {/* La carta: il vano ha la sua stessa proporzione, quindi la riempie senza vuoti */}
      <div
        className="absolute flex items-center justify-center"
        style={{ left: "8.5cqw", right: "8.5cqw", top: "38cqw", bottom: "7.5cqw" }}
      >
        {src && (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={src}
            alt=""
            loading="lazy"
            draggable={false}
            className="max-h-full max-w-full object-contain"
            style={{ borderRadius: "2.4cqw", boxShadow: "0 1.5cqw 4cqw -1cqw rgba(0,0,0,0.9)" }}
          />
        )}
      </div>
      {/* Riflesso fisso: non cambia al passaggio del mouse, niente olografia */}
      <div
        className="pointer-events-none absolute inset-0"
        style={{
          borderRadius: "5.5cqw",
          background:
            "linear-gradient(112deg, transparent 30%, rgba(255,255,255,0.1) 40%, transparent 48%)",
        }}
      />
    </div>
  );
}

/**
 * L'immagine giusta per ogni articolo: la custodia per le gradate, l'immagine intera per i
 * sigillati, la carta a misura per le raw. `className` dà la larghezza (e l'altezza se serve).
 */
export function ImmagineArticolo({
  tipo,
  grading,
  src,
  alt,
  nome,
  codice,
  className,
  classeCarta = "aspect-[5/7]",
  classeProdotto = "aspect-square",
}: {
  tipo: string;
  grading: string | null;
  /** Indirizzo dell'immagine "preview" (la miniatura): qui si sceglie la misura. */
  src: string | null;
  alt: string;
  nome?: string;
  codice?: string;
  className?: string;
  classeCarta?: string;
  classeProdotto?: string;
}) {
  const letto = leggiGrading(grading);
  if (tipo === "carta" && letto) {
    return (
      <SlabGradata
        src={immagine(src, "media")}
        alt={alt}
        societa={letto.societa}
        voto={letto.voto}
        nome={nome ?? alt}
        codice={codice}
        className={className}
      />
    );
  }
  if (tipo !== "carta") {
    return (
      <ImmagineProdotto
        src={immagine(src, "media")}
        alt={alt}
        className={classi(classeProdotto, className)}
      />
    );
  }
  return (
    <ImmagineCarta
      src={immagine(src, "media")}
      alt={alt}
      className={classi(classeCarta, className)}
    />
  );
}
