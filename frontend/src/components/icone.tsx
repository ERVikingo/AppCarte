// Icone a linea (24x24, tratto 1.75), disegnate a mano per non aggiungere librerie.

import type { ReactNode } from "react";

function Icona({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={20}
      height={20}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden
    >
      {children}
    </svg>
  );
}

type Props = { className?: string };

export const IconaDashboard = (p: Props) => (
  <Icona {...p}>
    <rect x="3" y="3" width="8" height="10" rx="2" />
    <rect x="13" y="3" width="8" height="6" rx="2" />
    <rect x="13" y="11" width="8" height="10" rx="2" />
    <rect x="3" y="15" width="8" height="6" rx="2" />
  </Icona>
);

export const IconaCarte = (p: Props) => (
  <Icona {...p}>
    <rect x="7" y="3" width="12" height="16" rx="2" />
    <path d="M5 6.5v12A2.5 2.5 0 0 0 7.5 21H15" />
  </Icona>
);

export const IconaPortafoglio = (p: Props) => (
  <Icona {...p}>
    <path d="M4 7h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7Z" />
    <path d="M4 7l11-3v3" />
    <circle cx="16" cy="13.5" r="1.2" />
  </Icona>
);

export const IconaStella = (p: Props) => (
  <Icona {...p}>
    <path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9L12 3Z" />
  </Icona>
);

export const IconaFiera = (p: Props) => (
  <Icona {...p}>
    <path d="M4 10h16l-1.5-6h-13L4 10Z" />
    <path d="M5 10v10h14V10" />
    <path d="M10 20v-5h4v5" />
  </Icona>
);

export const IconaPennello = (p: Props) => (
  <Icona {...p}>
    <path d="M14 4l6 6-8.5 8.5a3 3 0 0 1-4.2 0L6.5 17.7a3 3 0 0 1 0-4.2L14 4Z" />
    <path d="M4 20l2.5-2.5" />
  </Icona>
);

export const IconaCerca = (p: Props) => (
  <Icona {...p}>
    <circle cx="11" cy="11" r="6.5" />
    <path d="m20 20-4.2-4.2" />
  </Icona>
);

export const IconaSole = (p: Props) => (
  <Icona {...p}>
    <circle cx="12" cy="12" r="4" />
    <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
  </Icona>
);

export const IconaLuna = (p: Props) => (
  <Icona {...p}>
    <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z" />
  </Icona>
);

export const IconaFreccia = (p: Props) => (
  <Icona {...p}>
    <path d="M5 12h14M13 6l6 6-6 6" />
  </Icona>
);

export const IconaIndietro = (p: Props) => (
  <Icona {...p}>
    <path d="M19 12H5M11 6l-6 6 6 6" />
  </Icona>
);

export const IconaEsterno = (p: Props) => (
  <Icona {...p}>
    <path d="M14 4h6v6M20 4l-9 9" />
    <path d="M18 14v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4" />
  </Icona>
);

export const IconaCampanella = (p: Props) => (
  <Icona {...p}>
    <path d="M6 9.5a6 6 0 0 1 12 0c0 4.5 1.6 6.2 2.4 7a.5.5 0 0 1-.4.8H4a.5.5 0 0 1-.4-.8c.8-.8 2.4-2.5 2.4-7Z" />
    <path d="M10 20.5a2.2 2.2 0 0 0 4 0" />
  </Icona>
);

export const IconaAmici = (p: Props) => (
  <Icona {...p}>
    <circle cx="9" cy="8" r="3.2" />
    <path d="M3 19.5c.6-3.3 3-5.2 6-5.2s5.4 1.9 6 5.2" />
    <path d="M15.5 4.9a3.2 3.2 0 0 1 0 6.2M17.6 14.6c1.8.6 3 2.3 3.4 4.9" />
  </Icona>
);

export const IconaPiu = (p: Props) => (
  <Icona {...p}>
    <path d="M12 5v14M5 12h14" />
  </Icona>
);
