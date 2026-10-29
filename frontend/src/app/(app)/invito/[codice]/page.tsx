"use client";

// Pagina del link d'invito (/invito/codice): "X ti invita". Chi ha l'account diventa subito amico
// di chi ha mandato il link; chi non ce l'ha si registra da qui e lo diventa appena finito.

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { FotoPersona } from "@/components/amici";
import { Avviso, Pannello, Segnaposto } from "@/components/ui";
import { type Invitante, accettaInvito, chiHaInvitato } from "@/lib/amici";
import { ErroreAccesso, useSessione } from "@/lib/sessione";

type Stato =
  | { codice: string; invitante: Invitante; errore: null }
  | { codice: string; invitante: null; errore: string };

const BOTTONE =
  "rounded-full border-2 border-ombra bg-brand px-5 py-2.5 text-sm font-extrabold text-su-brand shadow-[3px_3px_0_0_var(--ombra)] transition hover:-translate-y-px disabled:opacity-60";

export default function PaginaInvito() {
  const router = useRouter();
  const { codice } = useParams<{ codice: string }>();
  const { fase, utente } = useSessione();
  const [stato, setStato] = useState<Stato | null>(null);
  const [inCorso, setInCorso] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);

  useEffect(() => {
    let annullato = false;
    chiHaInvitato(codice)
      .then((invitante) => !annullato && setStato({ codice, invitante, errore: null }))
      .catch((e: unknown) => {
        if (annullato) return;
        setStato({
          codice,
          invitante: null,
          errore:
            e instanceof ErroreAccesso && e.stato === 404
              ? "Questo invito non è valido o è scaduto: chiedi a chi te l'ha mandato un link nuovo."
              : "Non riesco ad aprire l'invito: controlla la connessione e riprova.",
        });
      });
    return () => {
      annullato = true;
    };
  }, [codice]);

  async function accetta() {
    setInCorso(true);
    setErrore(null);
    try {
      const amico = await accettaInvito(codice);
      router.replace(amico.username ? `/u/${amico.username}` : "/amici");
    } catch (e) {
      setErrore(e instanceof ErroreAccesso ? e.message : "Non ci sono riuscito, riprova.");
      setInCorso(false);
    }
  }

  const pronto = stato?.codice === codice ? stato : null;
  const invitante = pronto?.invitante ?? null;
  const nome = invitante?.nome ?? invitante?.username ?? "Un collezionista";
  const questoInvito = `/invito/${encodeURIComponent(codice)}`;

  return (
    <main className="mx-auto w-full max-w-md pt-6">
      {!pronto || fase === "verifica" ? (
        <Segnaposto className="h-72" />
      ) : pronto.errore ? (
        <Avviso tono="errore">{pronto.errore}</Avviso>
      ) : (
        invitante && (
          <Pannello className="quadretti entra text-center">
            <FotoPersona
              persona={invitante}
              className="mx-auto h-24 w-24 -rotate-3 rounded-3xl text-4xl shadow-[4px_4px_0_0_var(--ombra)]"
            />
            <h1 className="font-pennarello mt-5 text-3xl text-cielo">{nome} ti invita</h1>
            {invitante.username && (
              <div className="mt-1 font-mono text-sm text-tenue">@{invitante.username}</div>
            )}
            <p className="mx-auto mt-3 max-w-xs text-sm text-tenue">
              {fase === "utente"
                ? "Diventate amici con un tocco: potete scambiarvi doppioni e carte cercate."
                : "Crea l'account e diventate amici subito: così vedete cosa potete scambiarvi."}
            </p>
            {errore && (
              <div role="alert" className="mt-4 text-left">
                <Avviso tono="errore">{errore}</Avviso>
              </div>
            )}
            <div className="mt-6 flex flex-col items-center gap-3">
              {fase === "utente" && utente ? (
                <button type="button" onClick={accetta} disabled={inCorso} className={BOTTONE}>
                  {inCorso ? "Un attimo…" : `Diventa amico di ${nome}`}
                </button>
              ) : (
                <>
                  <Link
                    href={`/registrati?invito=${encodeURIComponent(codice)}`}
                    className={BOTTONE}
                  >
                    Crea l&apos;account
                  </Link>
                  <Link
                    href={`/accedi?prossima=${encodeURIComponent(questoInvito)}`}
                    className="text-sm font-bold underline decoration-brand decoration-2 underline-offset-4"
                  >
                    Ho già un account
                  </Link>
                </>
              )}
            </div>
          </Pannello>
        )
      )}
    </main>
  );
}
