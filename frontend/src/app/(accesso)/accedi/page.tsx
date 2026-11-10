"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, Suspense, useEffect, useState } from "react";
import { CampoModulo, CampoPassword, ColonnaModulo, PulsanteModulo } from "@/components/accesso";
import { Adesivo, Avviso, Segnaposto } from "@/components/ui";
import { ErroreAccesso, accedi, destinazioneDopoAccesso, useSessione } from "@/lib/sessione";

function ModuloAccesso() {
  const router = useRouter();
  const prossima = useSearchParams().get("prossima");
  const { fase, utente } = useSessione();
  const [inCorso, setInCorso] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);

  // Già dentro: niente modulo, si va avanti.
  useEffect(() => {
    if (fase === "utente" && utente) router.replace(destinazioneDopoAccesso(utente, prossima));
  }, [fase, utente, prossima, router]);

  async function invia(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dati = new FormData(evento.currentTarget);
    setInCorso(true);
    setErrore(null);
    try {
      const profilo = await accedi({
        email: String(dati.get("email") ?? ""),
        password: String(dati.get("password") ?? ""),
      });
      router.replace(destinazioneDopoAccesso(profilo, prossima));
    } catch (e) {
      setErrore(e instanceof ErroreAccesso ? e.message : "Qualcosa è andato storto, riprova.");
      setInCorso(false);
    }
  }

  return (
    <ColonnaModulo
      sopra={
        <Adesivo tono="brand" inclinazione={-4}>
          bentornato
        </Adesivo>
      }
      titolo={
        <>
          Entra nella
          <br />
          tua collezione
        </>
      }
      sotto="Prezzi veri del mercato, al netto delle commissioni."
    >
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
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          placeholder="tu@esempio.it"
          required
        />
        <CampoPassword
          etichetta="Password"
          name="password"
          autoComplete="current-password"
          required
        />
        <p className="text-right text-xs">
          <Link
            href="/password-dimenticata"
            className="-my-2 inline-block py-2 text-tenue underline hover:text-testo"
          >
            Password dimenticata?
          </Link>
        </p>
        <PulsanteModulo inCorso={inCorso} testoInCorso="Accesso in corso…">
          Accedi
        </PulsanteModulo>
      </form>
      <p className="mt-6 text-center text-sm text-tenue">
        Non hai un account?{" "}
        <Link
          href={prossima ? `/registrati?prossima=${encodeURIComponent(prossima)}` : "/registrati"}
          className="font-bold text-testo underline decoration-brand decoration-2 underline-offset-4"
        >
          Registrati
        </Link>
      </p>
      <p className="mt-3 text-center text-xs text-spento">
        <Link href="/carte" className="inline-block py-2 underline">
          Oppure guarda il catalogo senza account
        </Link>
      </p>
    </ColonnaModulo>
  );
}

export default function PaginaAccedi() {
  // useSearchParams() legge l'indirizzo solo nel browser: Next.js vuole un <Suspense> attorno.
  return (
    <Suspense fallback={<Segnaposto className="m-auto h-96 w-full max-w-md" />}>
      <ModuloAccesso />
    </Suspense>
  );
}
