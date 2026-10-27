import Link from "next/link";
import { MarchioLogo } from "@/components/Logo";

// Indirizzo che non esiste (o carta cancellata): una pagina sola, senza la barra dell'app.
export default function NonTrovata() {
  return (
    <main className="quadretti flex min-h-screen flex-col items-center justify-center gap-6 px-6 text-center">
      <MarchioLogo className="h-16 w-16 -rotate-12" />
      <span className="font-pennarello text-xl text-rosa">carta persa!</span>
      <h1 className="titolo text-8xl uppercase sm:text-9xl">404</h1>
      <p className="max-w-sm text-sm text-tenue">
        Questa pagina non c&apos;è: forse l&apos;indirizzo è sbagliato o la carta non è più nel
        catalogo.
      </p>
      <div className="flex flex-wrap justify-center gap-2">
        <Link
          href="/"
          className="rounded-full border-2 border-ombra bg-brand px-5 py-2.5 text-sm font-bold text-su-brand shadow-[3px_3px_0_0_var(--ombra)]"
        >
          Torna alla dashboard
        </Link>
        <Link
          href="/carte"
          className="rounded-full border border-linea bg-superficie-2 px-5 py-2.5 text-sm font-bold"
        >
          Cerca nel catalogo
        </Link>
      </div>
    </main>
  );
}
