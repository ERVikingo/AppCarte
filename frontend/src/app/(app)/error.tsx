"use client";

// Errore imprevisto in una pagina dell'app: la barra resta, al posto della pagina un messaggio.

import Link from "next/link";
import { useEffect } from "react";
import { Adesivo } from "@/components/ui";

export default function ErrorePagina({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main className="entra mx-auto flex max-w-lg flex-col items-center gap-5 py-20 text-center">
      <Adesivo tono="rosa" inclinazione={-4} mano>
        ops
      </Adesivo>
      <h1 className="titolo text-5xl uppercase">Qualcosa si è rotto</h1>
      <p className="text-sm text-tenue">
        La pagina non è riuscita a caricarsi. Se il problema resta, controlla che il backend sia
        acceso.
      </p>
      <div className="flex flex-wrap justify-center gap-2">
        <button
          type="button"
          onClick={() => retry()}
          className="rounded-full border-2 border-ombra bg-brand px-5 py-2.5 text-sm font-bold text-su-brand shadow-[3px_3px_0_0_var(--ombra)]"
        >
          Riprova
        </button>
        <Link
          href="/"
          className="rounded-full border border-linea bg-superficie-2 px-5 py-2.5 text-sm font-bold"
        >
          Torna alla dashboard
        </Link>
      </div>
    </main>
  );
}
