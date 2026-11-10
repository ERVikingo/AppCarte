"use client";

// Grafici della dashboard: andamento del valore e anello del valore per set.

import { ordine } from "./portafoglio";

/** Grafico ad area del valore del portafoglio. */
export function GraficoValore({ valori }: { valori: number[] }) {
  const larghezza = 640;
  const altezza = 200;
  const min = Math.min(...valori) * 0.97;
  const max = Math.max(...valori) * 1.01;
  // Con valori tutti uguali (o a zero) la linea sta in mezzo invece di dividere per zero.
  const scala = max - min || 1;
  const punti = valori.map((v, i) => [
    (i / (valori.length - 1)) * larghezza,
    max === min ? altezza / 2 : altezza - ((v - min) / scala) * altezza,
  ]);
  const linea = punti.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const [ux, uy] = punti[punti.length - 1];
  return (
    // Il grafico si stira per riempire la larghezza (preserveAspectRatio="none"): il pallino
    // finale sta FUORI dall'SVG, in HTML, altrimenti verrebbe schiacciato anche lui.
    <div className="relative h-52 w-full">
      <svg
        viewBox={`0 0 ${larghezza} ${altezza}`}
        preserveAspectRatio="none"
        className="absolute inset-0 h-full w-full overflow-visible"
        aria-label="Andamento del valore del portafoglio"
      >
        <defs>
          <linearGradient id="riempimento" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="var(--brand-testo)" stopOpacity="0.35" />
            <stop offset="100%" stopColor="var(--brand-testo)" stopOpacity="0" />
          </linearGradient>
        </defs>
        {[0.25, 0.5, 0.75].map((f) => (
          <line
            key={f}
            x1={0}
            x2={larghezza}
            y1={altezza * f}
            y2={altezza * f}
            stroke="var(--linea)"
            strokeDasharray="2 8"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />
        ))}
        {/* Linea e area si scoprono da sinistra a destra (vedi .svela in globals.css). */}
        <g className="svela">
          <polygon
            points={`0,${altezza} ${linea} ${larghezza},${altezza}`}
            fill="url(#riempimento)"
          />
          <polyline
            points={linea}
            fill="none"
            stroke="var(--brand-testo)"
            strokeWidth={3}
            strokeLinejoin="round"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />
        </g>
      </svg>
      <span
        className="appare absolute flex h-4 w-4 -translate-x-1/2 -translate-y-1/2 items-center justify-center"
        style={{ left: `${(ux / larghezza) * 100}%`, top: `${(uy / altezza) * 100}%` }}
        aria-hidden
      >
        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-brand-testo opacity-40" />
        <span className="relative h-3.5 w-3.5 rounded-full border-[3px] border-superficie bg-brand-testo" />
      </span>
    </div>
  );
}

/** Punto sulla circonferenza: angolo 0 in alto, in senso orario. */
function punto(r: number, gradi: number) {
  const rad = ((gradi - 90) * Math.PI) / 180;
  return [80 + r * Math.cos(rad), 80 + r * Math.sin(rad)];
}

/** Settore di corona circolare tra due angoli, come tracciato SVG chiuso. */
function settore(inizio: number, fine: number, esterno: number, interno: number) {
  const [x1, y1] = punto(esterno, inizio);
  const [x2, y2] = punto(esterno, fine);
  const [x3, y3] = punto(interno, fine);
  const [x4, y4] = punto(interno, inizio);
  const grande = fine - inizio > 180 ? 1 : 0;
  return [
    `M ${x1.toFixed(2)} ${y1.toFixed(2)}`,
    `A ${esterno} ${esterno} 0 ${grande} 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`,
    `L ${x3.toFixed(2)} ${y3.toFixed(2)}`,
    `A ${interno} ${interno} 0 ${grande} 0 ${x4.toFixed(2)} ${y4.toFixed(2)}`,
    "Z",
  ].join(" ");
}

/** Anello con la quota di valore per set: settori netti, separati da uno spazio uguale. */
export function Anello({
  parti,
  acceso,
  onAcceso,
}: {
  parti: { set: string; valore: number; colore: string }[];
  acceso: number | null;
  onAcceso: (i: number | null) => void;
}) {
  const totale = parti.reduce((s, p) => s + p.valore, 0);
  const spazio = 3; // gradi vuoti tra un settore e l'altro
  return (
    <svg viewBox="0 0 160 160" className="h-44 w-44" role="img" aria-label="Valore per set">
      {parti.map((p, i) => {
        const prima = parti.slice(0, i).reduce((s, q) => s + q.valore, 0);
        const inizio = (prima / totale) * 360 + spazio / 2;
        const fine = ((prima + p.valore) / totale) * 360 - spazio / 2;
        return (
          <path
            key={p.set}
            d={settore(inizio, fine, acceso === i ? 79 : 74, 52)}
            fill={p.colore}
            className="entra cursor-pointer transition-opacity"
            style={ordine(i + 2)}
            opacity={acceso === null || acceso === i ? 1 : 0.35}
            // Col mouse basta passarci sopra; col dito un tocco accende e uno spegne.
            onPointerEnter={(e) => e.pointerType === "mouse" && onAcceso(i)}
            onPointerLeave={(e) => e.pointerType === "mouse" && onAcceso(null)}
            onClick={() => onAcceso(acceso === i ? null : i)}
          />
        );
      })}
    </svg>
  );
}
