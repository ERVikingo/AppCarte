import { Segnaposto } from "@/components/ui";

// Mentre si passa da una pagina all'altra: titolo e blocchi grigi che pulsano.
export default function Caricamento() {
  return (
    <main className="mx-auto w-full max-w-7xl" aria-busy="true" aria-label="Caricamento">
      <Segnaposto className="mb-6 h-20 w-2/3 max-w-xl" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Segnaposto key={i} className="h-36 rounded-pannello" />
        ))}
        <Segnaposto className="h-72 rounded-pannello sm:col-span-2 lg:col-span-3" />
        <Segnaposto className="h-72 rounded-pannello sm:col-span-2 lg:col-span-1" />
      </div>
    </main>
  );
}
