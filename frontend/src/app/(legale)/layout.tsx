import Link from "next/link";

// Informativa, termini e note legali: pubblici, si leggono anche senza account (e prima di
// registrarsi), quindi senza la barra dell'app.
export default function LayoutLegale({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen">
      <header className="mx-auto flex w-full max-w-2xl items-center justify-between px-5 py-5">
        <Link href="/" className="titolo text-xl uppercase">
          Doki Doki
        </Link>
        <Link href="/" className="text-xs font-semibold text-tenue hover:text-testo">
          ← Torna all&apos;app
        </Link>
      </header>
      <main className="mx-auto w-full max-w-2xl px-5 pt-2">{children}</main>
    </div>
  );
}
