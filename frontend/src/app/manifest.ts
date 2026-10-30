import type { MetadataRoute } from "next";

// Rende il sito installabile sul telefono ("Aggiungi a schermata Home"): su iPhone le notifiche
// push arrivano solo all'app installata così.
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Doki Doki · il batticuore del collezionista",
    short_name: "Doki Doki",
    description:
      "Il batticuore del collezionista: prezzi veri, la tua collezione nel vault e gli scambi con gli amici.",
    start_url: "/",
    display: "standalone",
    background_color: "#0a0a0b",
    theme_color: "#0a0a0b",
    lang: "it",
    icons: [
      { src: "/icone/icona-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icone/icona-512.png", sizes: "512x512", type: "image/png" },
      {
        src: "/icone/icona-maskable-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
  };
}
