// Il marchio Doki Doki (brand identity v1.0, su Miro): una carta viola inclinata di -6° con la
// ruota di una cassaforte al centro e quattro bulloni agli angoli, contorno nero e ombra piena.
// I colori sono fissi (Vault Violet, Holo Lime, nero): il simbolo è uguale su ogni sfondo.
// La stessa forma è la favicon in app/icon.svg e le icone in public/icone.
// Niente import da ui.tsx (che è "use client"): il logo si usa anche nelle pagine del server.

const VIOLA = "#7c5cff";
const LIME = "#c8ff2e";
const NERO = "#000000";

/** La ruota del vault: quattro razze, il mozzo e il bordo. Centrata in 0,0, raggio 95. */
function Ruota({ bordo = 8 }: { bordo?: number }) {
  const razze = [
    [46, 46],
    [-46, 46],
    [-46, -46],
    [46, -46],
  ];
  return (
    <>
      <circle r={95} fill={LIME} stroke={NERO} strokeWidth={bordo} />
      <circle r={74} fill="none" stroke={NERO} strokeWidth={3.6} opacity={0.35} />
      {razze.map(([x, y]) => (
        <g key={`${x},${y}`}>
          <line x1={0} y1={0} x2={x} y2={y} stroke={NERO} strokeWidth={15} strokeLinecap="round" />
          <circle cx={x} cy={y} r={12.5} fill={NERO} />
        </g>
      ))}
      <circle r={23} fill={NERO} />
      <circle r={9.5} fill={LIME} />
    </>
  );
}

/** Il simbolo: la carta-cassaforte. Proporzioni di una carta (più alta che larga). */
export function MarchioLogo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 330 420" className={`h-10 w-8 ${className ?? ""}`} aria-hidden>
      <g transform="translate(160 205) rotate(-6)">
        {/* Ombra piena, poi la carta con il contorno nero */}
        <rect x={-119} y={-172} width={264} height={370} rx={26} fill={NERO} />
        <rect
          x={-132}
          y={-185}
          width={264}
          height={370}
          rx={26}
          fill={VIOLA}
          stroke={NERO}
          strokeWidth={8}
        />
        {/* I quattro bulloni */}
        {[
          [-103, -155],
          [103, -155],
          [-103, 155],
          [103, 155],
        ].map(([x, y]) => (
          <circle key={`${x},${y}`} cx={x} cy={y} r={8} fill={NERO} />
        ))}
        <Ruota />
      </g>
    </svg>
  );
}

/** La scritta: DOKI DOKI in Bricolage condensato, sempre maiuscola. */
export function ScrittaLogo({ className }: { className?: string }) {
  return (
    <span className={`titolo whitespace-nowrap uppercase ${className ?? "text-2xl"}`}>
      Doki Doki
    </span>
  );
}

/** La ruota da sola, che gira: un giro ogni 2,4 secondi, senza rimbalzi (classe .ruota-vault). */
export function RuotaVault({ className }: { className?: string }) {
  return (
    <svg
      viewBox="-100 -100 200 200"
      className={`ruota-vault ${className ?? "h-16 w-16"}`}
      aria-hidden
    >
      <Ruota />
    </svg>
  );
}

/** Il caricamento di Doki Doki: la ruota del vault che gira. */
export function CaricamentoVault({
  testo = "Apro il vault…",
  className,
}: {
  testo?: string;
  className?: string;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={`flex flex-col items-center justify-center gap-4 py-16 ${className ?? ""}`}
    >
      <RuotaVault className="h-20 w-20 drop-shadow-[4px_4px_0_var(--ombra)]" />
      <span className="text-sm font-semibold text-tenue">{testo}</span>
    </div>
  );
}
