"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, Suspense, useEffect, useState } from "react";
import { CampoModulo, CampoPassword, ColonnaModulo, PulsanteModulo } from "@/components/accesso";
import { Adesivo, Avviso, Segnaposto, classi } from "@/components/ui";
import { ErroreAccesso, destinazioneDopoAccesso, registrati, useSessione } from "@/lib/sessione";

const MIN_PASSWORD = 8;

type Errori = { nome?: string; email?: string; password?: string; consenso?: string };

/** Gli stessi controlli del backend, fatti prima: l'errore compare sotto il campo giusto. */
function controlla(nome: string, email: string, password: string, consenso: boolean): Errori {
  const errori: Errori = {};
  if (!nome.trim()) errori.nome = "Come ti chiamiamo?";
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) errori.email = "Email non valida.";
  if (password.length < MIN_PASSWORD)
    errori.password = `Almeno ${MIN_PASSWORD} caratteri, meglio una frase.`;
  else if (new TextEncoder().encode(password).length > 72)
    errori.password = "Troppo lunga (massimo 72 caratteri).";
  if (!consenso) errori.consenso = "Serve il tuo consenso per creare l'account.";
  return errori;
}

function ModuloRegistrazione() {
  const router = useRouter();
  const parametri = useSearchParams();
  const prossima = parametri.get("prossima");
  const invito = parametri.get("invito") ?? undefined;
  const { fase, utente } = useSessione();
  const [inCorso, setInCorso] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);
  const [errori, setErrori] = useState<Errori>({});
  const [password, setPassword] = useState("");

  useEffect(() => {
    if (fase === "utente" && utente) router.replace(destinazioneDopoAccesso(utente, prossima));
  }, [fase, utente, prossima, router]);

  async function invia(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dati = new FormData(evento.currentTarget);
    const nome = String(dati.get("nome") ?? "");
    const email = String(dati.get("email") ?? "");
    const consenso = dati.get("consenso") === "si";
    const trovati = controlla(nome, email, password, consenso);
    setErrori(trovati);
    if (Object.keys(trovati).length > 0) return;

    setInCorso(true);
    setErrore(null);
    try {
      const profilo = await registrati({
        nome: nome.trim(),
        email: email.trim(),
        password,
        invito,
        consenso,
      });
      router.replace(destinazioneDopoAccesso(profilo, prossima));
    } catch (e) {
      if (e instanceof ErroreAccesso && e.stato === 409) setErrori({ email: e.message });
      else setErrore(e instanceof ErroreAccesso ? e.message : "Qualcosa è andato storto.");
      setInCorso(false);
    }
  }

  // Barra della robustezza: solo un aiuto visivo, il vincolo vero è la lunghezza minima.
  const forza = Math.min(4, Math.floor(password.length / 4));

  return (
    <ColonnaModulo
      sopra={
        <Adesivo tono="rosa" inclinazione={-3} mano>
          un minuto e sei dentro
        </Adesivo>
      }
      titolo={
        <>
          Crea il tuo
          <br />
          account
        </>
      }
      sotto="Niente pubblicità, niente dati venduti. Valore e acquisti restano privati."
    >
      <form onSubmit={invia} className="space-y-4" noValidate>
        {errore && (
          <div role="alert">
            <Avviso tono="errore">{errore}</Avviso>
          </div>
        )}
        <CampoModulo
          etichetta="Nome"
          name="nome"
          autoComplete="given-name"
          placeholder="Come ti chiami?"
          errore={errori.nome}
          maxLength={100}
        />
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
          errore={errori.email}
        />
        <div>
          <CampoPassword
            etichetta="Password"
            name="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            errore={errori.password}
            aiuto={`Almeno ${MIN_PASSWORD} caratteri.`}
          />
          <div className="mt-2 flex gap-1 px-4" aria-hidden>
            {[1, 2, 3, 4].map((n) => (
              <span
                key={n}
                className={classi(
                  "h-1 flex-1 rounded-full transition-colors",
                  n <= forza
                    ? forza < 2
                      ? "bg-giu"
                      : forza < 3
                        ? "bg-avviso"
                        : "bg-brand"
                    : "bg-superficie-3",
                )}
              />
            ))}
          </div>
        </div>
        <label className="flex cursor-pointer items-start gap-3 rounded-2xl border border-linea bg-superficie p-4 text-xs text-tenue">
          <input
            type="checkbox"
            name="consenso"
            value="si"
            className="mt-0.5 h-5 w-5 shrink-0 accent-[var(--brand)]"
          />
          <span>
            Ho almeno 14 anni e accetto i{" "}
            <Link href="/termini" target="_blank" className="font-bold text-testo underline">
              termini d&apos;uso
            </Link>{" "}
            e l&apos;
            <Link href="/privacy" target="_blank" className="font-bold text-testo underline">
              informativa privacy
            </Link>
            .{errori.consenso && <span className="mt-1 block text-giu">{errori.consenso}</span>}
          </span>
        </label>
        <PulsanteModulo inCorso={inCorso} testoInCorso="Creazione account…">
          Crea l&apos;account
        </PulsanteModulo>
      </form>
      <p className="mt-6 text-center text-sm text-tenue">
        Hai già un account?{" "}
        <Link
          href={prossima ? `/accedi?prossima=${encodeURIComponent(prossima)}` : "/accedi"}
          className="font-bold text-testo underline decoration-brand decoration-2 underline-offset-4"
        >
          Accedi
        </Link>
      </p>
    </ColonnaModulo>
  );
}

export default function PaginaRegistrati() {
  return (
    <Suspense fallback={<Segnaposto className="m-auto h-96 w-full max-w-md" />}>
      <ModuloRegistrazione />
    </Suspense>
  );
}
