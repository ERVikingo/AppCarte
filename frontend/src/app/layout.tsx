import type { Metadata, Viewport } from "next";
import { Bricolage_Grotesque, Geist, Geist_Mono, Permanent_Marker } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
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
});

export const metadata: Metadata = {
  title: "Doki Doki · il batticuore del collezionista",
  description:
    "Doki Doki: il prezzo vero delle tue carte TCG, la collezione nel tuo vault e gli scambi con gli amici.",
  // Installata sulla Home dell'iPhone si apre a schermo intero, come un'app.
  appleWebApp: { capable: true, title: "Doki Doki", statusBarStyle: "black-translucent" },
};

export const viewport: Viewport = {
  themeColor: "#0a0a0b",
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
      </head>
      <body className="min-h-full">{children}</body>
    </html>
  );
}
