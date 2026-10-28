"use client";

import Link from "next/link";
import { type FormEvent, useState } from "react";
import { CampoModulo, ColonnaModulo, PulsanteModulo } from "@/components/accesso";
import { Adesivo, Avviso } from "@/components/ui";
import { ErroreAccesso, richiediRecuperoPassword } from "@/lib/sessione";

export default function PaginaPasswordDimenticata() {
  const [inCorso, setInCorso] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);
  const [inviata, setInviata] = useState<string | null>(null);

  async function invia(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const email = String(new FormData(evento.currentTarget).get("email") ?? "").trim();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
      setErrore("Scrivi un'email valida.");
      return;
    }
    setInCorso(true);
    setErrore(null);
    try {
      setInviata(await richiediRecuperoPassword(email));
    } catch (e) {
      setErrore(e instanceof ErroreAccesso ? e.message : "Qualcosa è andato storto, riprova.");
    }
    setInCorso(false);
  }

  return (
    <ColonnaModulo
      sopra={
        <Adesivo tono="rosa" inclinazione={-3} mano>
          nessun problema
        </Adesivo>
      }
      titolo={
        <>
          Password
          <br />
          dimenticata
        </>
      }
      sotto="Scrivi la tua email: se esiste un account, ti mandiamo un link per sceglierne una nuova."
    >
      {inviata ? (
        <div role="status" className="space-y-4">
          <Avviso>
            {inviata} Il link vale un&apos;ora. Controlla anche la cartella dello spam.
          </Avviso>
        </div>
      ) : (
        <form onSubmit={invia} className="space-y-4" noValidate>
          {errore && (
            <div role="alert">
              <Avviso tono="errore">{errore}</Avviso>
            </div>
          )}
          <CampoModulo
            etichetta="Email"
            name="email"
            type="email"
            autoComplete="email"
            inputMode="email"
            placeholder="tu@esempio.it"
            required
          />
          <PulsanteModulo inCorso={inCorso} testoInCorso="Invio in corso…">
            Mandami il link
          </PulsanteModulo>
        </form>
      )}
      <p className="mt-6 text-center text-sm text-tenue">
        <Link
          href="/accedi"
          className="font-bold text-testo underline decoration-brand decoration-2 underline-offset-4"
        >
          Torna all&apos;accesso
        </Link>
      </p>
    </ColonnaModulo>
  );
}
