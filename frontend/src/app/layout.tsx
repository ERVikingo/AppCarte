import type { Metadata, Viewport } from "next";
import { Bricolage_Grotesque, Geist, Geist_Mono, Permanent_Marker } from "next/font/google";
import { API_URL } from "@/lib/api";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
  preload: false,
});

// Titoli e numeri grandi: font variabile, lo usiamo stretto e pesantissimo (classe .titolo).
const bricolage = Bricolage_Grotesque({
  variable: "--font-bricolage",
  subsets: ["latin"],
  axes: ["wdth", "opsz"],
});

// Solo per gli adesivi scritti a mano ("HOT", "nuovo"...), mai per testi lunghi.
const marker = Permanent_Marker({
  variable: "--font-marker",
  subsets: ["latin"],
  weight: "400",
  preload: false,
});

export const metadata: Metadata = {
  title: "Doki Doki · il batticuore del collezionista",
  description:
    "Doki Doki: il prezzo vero delle tue carte TCG, la collezione nel tuo vault e gli scambi con gli amici.",
  // Installata sulla Home dell'iPhone si apre a schermo intero, come un'app.
  appleWebApp: { capable: true, title: "Doki Doki", statusBarStyle: "black-translucent" },
};

export const viewport: Viewport = {
  // Il colore della barra del browser segue il tema: lo aggiorna lib/preferenze.ts.
  themeColor: "#0a0a0b",
  // La pagina arriva fino ai bordi del telefono: le barre si scostano da tacca e barra della Home
  // con env(safe-area-inset-*), vedi Guscio e globals.css.
  viewportFit: "cover",
};

// Applica il tema salvato prima del primo disegno, così la pagina non lampeggia.
const SCRIPT_TEMA = `try{var t=localStorage.getItem("tema");if(t==="system")t=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";if(t==="light"||t==="dark")document.documentElement.dataset.theme=t;}catch(e){}`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="it"
      className={`${geistSans.variable} ${geistMono.variable} ${bricolage.variable} ${marker.variable} h-full antialiased`}
      suppressHydrationWarning
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: SCRIPT_TEMA }} />
        {/* La connessione è già aperta quando partono le prime richieste di dati e immagini. */}
        <link rel="preconnect" href={API_URL} crossOrigin="anonymous" />
        <link rel="preconnect" href="https://www.cardtrader.com" />
      </head>
      <body className="min-h-dvh">{children}</body>
    </html>
  );
}
