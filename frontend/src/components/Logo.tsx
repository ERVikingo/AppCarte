// Il marchio: due carte storte una sull'altra (viola dietro, verde acido davanti) con una
// scintilla olografica al centro, il momento in cui trovi la carta buona. Disegnato a mano in SVG.
// La stessa forma, con i colori fissi, è la favicon in app/icon.svg.
// Niente import da ui.tsx (che è "use client"): il logo si usa anche nelle pagine del server.

export function MarchioLogo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 48 48" className={`h-10 w-10 ${className ?? ""}`} aria-hidden>
      {/* Carta dietro */}
      <rect
        x="9"
        y="7"
        width="22"
        height="31"
        rx="4"
        transform="rotate(-16 20 22.5)"
        fill="var(--viola)"
      />
      {/* Carta davanti, con il bordo nero da adesivo */}
      <g transform="rotate(10 27 25)">
        <rect x="16.5" y="10" width="22" height="31" rx="4" fill="var(--ombra)" />
        <rect
          x="15"
          y="8.5"
          width="22"
          height="31"
          rx="4"
          fill="var(--brand)"
          stroke="var(--ombra)"
          strokeWidth="2"
        />
        {/* Cornice interna, come quella delle carte vere */}
        <rect
          x="18"
          y="11.5"
          width="16"
          height="25"
          rx="2.5"
          fill="none"
          stroke="var(--ombra)"
          strokeWidth="1.2"
          strokeDasharray="2 2.2"
          opacity="0.45"
        />
        {/* Scintilla a quattro punte */}
        <path
          d="M26 15.5c.7 4.6 2.2 6.3 6.6 8.5-4.4 2.2-5.9 3.9-6.6 8.5-.7-4.6-2.2-6.3-6.6-8.5 4.4-2.2 5.9-3.9 6.6-8.5Z"
          fill="var(--ombra)"
        />
        <circle cx="32.2" cy="15.4" r="1.4" fill="var(--ombra)" />
      </g>
    </svg>
  );
}
