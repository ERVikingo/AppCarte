import { PannelloMarchio } from "@/components/accesso";

// Accesso, registrazione e primo avvio: a schermo pieno, senza la barra dell'app.
// Su PC a sinistra c'è il pannello del marchio, a destra il modulo.
export default function LayoutAccesso({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <PannelloMarchio />
      {children}
    </div>
  );
}
