"use client";

import Link from "next/link";
import { type FormEvent, useState, useSyncExternalStore } from "react";
import { CampoPassword, ColonnaModulo, PulsanteModulo } from "@/components/accesso";
import { Adesivo, Avviso } from "@/components/ui";
import { ErroreAccesso, reimpostaPassword } from "@/lib/sessione";

const MIN_PASSWORD = 8;

// Il token sta nel frammento dell'indirizzo (#token=...): non viene mai inviato al server del
// sito né finisce nei suoi log. Lo si legge nel browser; sul server la pagina vede "".
function iscriviFrammento(avviso: () => void) {
  window.addEventListener("hashchange", avviso);
  return () => window.removeEventListener("hashchange", avviso);
}

function tokenDaFrammento(frammento: string): string | null {
  return new URLSearchParams(frammento.replace(/^#/, "")).get("token");
}

export default function PaginaReimpostaPassword() {
  const frammento = useSyncExternalStore(
    iscriviFrammento,
    () => window.location.hash,
    () => "",
  );
  const token = tokenDaFrammento(frammento);
  const [inCorso, setInCorso] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);
  const [errorePassword, setErrorePassword] = useState<string | null>(null);
  const [fatto, setFatto] = useState(false);

  async function invia(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dati = new FormData(evento.currentTarget);
    const password = String(dati.get("password") ?? "");
    const conferma = String(dati.get("conferma") ?? "");
    setErrore(null);
    setErrorePassword(null);
    if (password.length < MIN_PASSWORD) {
      setErrorePassword(`Almeno ${MIN_PASSWORD} caratteri, meglio una frase.`);
      return;
    }
    if (new TextEncoder().encode(password).length > 72) {
      setErrorePassword("Troppo lunga (massimo 72 caratteri).");
      return;
    }
    if (password !== conferma) {
      setErrorePassword("Le due password non coincidono.");
      return;
    }
    if (!token) return;

    setInCorso(true);
    try {
      await reimpostaPassword({ token, password });
      // Il link è stato usato: lo si toglie dalla barra degli indirizzi.
      window.history.replaceState(null, "", window.location.pathname);
      setFatto(true);
    } catch (e) {
      setErrore(e instanceof ErroreAccesso ? e.message : "Qualcosa è andato storto, riprova.");
    }
    setInCorso(false);
  }

  return (
    <ColonnaModulo
      sopra={
        <Adesivo tono="brand" inclinazione={-4}>
          quasi fatto
        </Adesivo>
      }
      titolo={
        <>
          Scegli una
          <br />
          nuova password
        </>
      }
    >
      {fatto ? (
        <div role="status" className="space-y-4">
          <Avviso>
            Password cambiata. Per sicurezza sei uscito da tutti i dispositivi: accedi con la nuova.
          </Avviso>
          <Link
            href="/accedi"
            className="flex w-full items-center justify-center rounded-full border-2 border-ombra bg-brand py-3.5 text-sm font-bold text-su-brand shadow-[3px_3px_0_0_var(--ombra)]"
          >
            Vai all&apos;accesso
          </Link>
        </div>
      ) : !token ? (
        <div role="alert" className="space-y-4">
          <Avviso tono="errore">
            Questo link non è completo. Apri quello che ti abbiamo mandato per email, oppure
            chiedine uno nuovo.
          </Avviso>
          <Link
            href="/password-dimenticata"
            className="block text-center text-sm font-bold underline decoration-brand decoration-2 underline-offset-4"
          >
            Chiedi un nuovo link
          </Link>
        </div>
      ) : (
        <form onSubmit={invia} className="space-y-4" noValidate>
          {errore && (
            <div role="alert">
              <Avviso tono="errore">{errore}</Avviso>
            </div>
          )}
          <CampoPassword
            etichetta="Nuova password"
            name="password"
            autoComplete="new-password"
            errore={errorePassword}
            required
          />
          <CampoPassword
            etichetta="Ripeti la password"
            name="conferma"
            autoComplete="new-password"
            required
          />
          <PulsanteModulo inCorso={inCorso} testoInCorso="Salvataggio…">
            Salva la nuova password
          </PulsanteModulo>
          {errore && (
            <Link
              href="/password-dimenticata"
              className="block text-center text-sm font-bold underline decoration-brand decoration-2 underline-offset-4"
            >
              Chiedi un nuovo link
            </Link>
          )}
        </form>
      )}
    </ColonnaModulo>
  );
}
