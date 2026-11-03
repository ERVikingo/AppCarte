"use client";

// Al primo avvio chiede, una volta sola per utente e dispositivo, se vuole le notifiche push.
// Sì → permesso del browser e iscrizione; no → non si chiede più (restano attivabili dal
// profilo). Su iPhone in Safari le push non esistono: spiega come aggiungere l'app alla Home.

import Link from "next/link";
import { useEffect, useState } from "react";
import { IconaCampanella } from "./icone";
import { Bottone } from "./ui";
import { ErroreAccesso, useSessione } from "@/lib/sessione";
import {
  ErrorePush,
  type InvitoPush,
  attivaPush,
  invitoDaMostrare,
  salvaRispostaInvito,
} from "@/lib/notifiche";

// Un attimo dopo l'apertura: prima l'utente vede l'app, poi la domanda.
const ATTESA_MS = 2500;
// Quanto resta il "fatto!" prima che la scheda sparisca.
const CHIUSURA_MS = 2500;

type Fase = "domanda" | "attivo" | "fatto";

export function InvitoNotifiche() {
  const { utente } = useSessione();
  const utenteId = utente?.onboarding_completato ? utente.id : null;
  const [invito, setInvito] = useState<InvitoPush>(null);
  const [fase, setFase] = useState<Fase>("domanda");
  const [errore, setErrore] = useState<string | null>(null);

  useEffect(() => {
    if (utenteId === null) return;
    let annullato = false;
    const timer = setTimeout(() => {
      invitoDaMostrare(utenteId)
        .then((i) => !annullato && setInvito(i))
        .catch(() => null);
    }, ATTESA_MS);
    return () => {
      annullato = true;
      clearTimeout(timer);
      setInvito(null);
    };
  }, [utenteId]);

  if (utenteId === null || invito === null) return null;

  function chiudi(risposta: "si" | "no" | "ios") {
    if (utenteId !== null) salvaRispostaInvito(utenteId, risposta);
    setInvito(null);
  }

  async function attiva() {
    if (utenteId === null) return;
    setFase("attivo");
    setErrore(null);
    try {
      await attivaPush();
      salvaRispostaInvito(utenteId, "si");
      setFase("fatto");
      setTimeout(() => setInvito(null), CHIUSURA_MS);
    } catch (e) {
      // Se il browser le ha bloccate non ha senso richiedere: vale come un no.
      if (typeof Notification !== "undefined" && Notification.permission === "denied") {
        salvaRispostaInvito(utenteId, "no");
      }
      setErrore(
        e instanceof ErrorePush || e instanceof ErroreAccesso
          ? e.message
          : "Non sono riuscito ad attivarle: riprova o fallo più tardi dal profilo.",
      );
      setFase("domanda");
    }
  }

  const bloccate = typeof Notification !== "undefined" && Notification.permission === "denied";

  return (
    <div
      role="dialog"
      aria-labelledby="invito-notifiche-titolo"
      aria-describedby="invito-notifiche-testo"
      className="animate-apri fixed inset-x-3 bottom-24 z-40 origin-bottom rounded-pannello border-2 border-ombra bg-superficie p-4 shadow-[6px_6px_0_0_var(--ombra)] lg:inset-x-auto lg:bottom-6 lg:right-6 lg:w-96 lg:origin-bottom-right"
    >
      <div className="flex items-start gap-3">
        <span
          aria-hidden
          className="flex h-11 w-11 shrink-0 -rotate-6 animate-dondola items-center justify-center rounded-2xl border-2 border-ombra bg-brand text-su-brand"
        >
          <IconaCampanella className="h-5 w-5" />
        </span>
        <div className="min-w-0 flex-1">
          {invito === "installa" ? (
            <>
              <h2 id="invito-notifiche-titolo" className="font-extrabold leading-tight">
                Notifiche anche su iPhone?
              </h2>
              <p id="invito-notifiche-testo" className="mt-1 text-sm leading-snug text-tenue">
                Su iPhone arrivano solo all&apos;app sulla schermata Home: tocca{" "}
                <strong className="text-testo">Condividi</strong> (il quadrato con la freccia) →{" "}
                <strong className="text-testo">Aggiungi alla schermata Home</strong>, poi apri Doki
                Doki da lì. Te lo richiederemo lì.
              </p>
            </>
          ) : fase === "fatto" ? (
            <>
              <h2 id="invito-notifiche-titolo" className="font-extrabold leading-tight">
                Fatto, notifiche attive!
              </h2>
              <p id="invito-notifiche-testo" className="mt-1 text-sm leading-snug text-tenue">
                Ti avviseremo anche ad app chiusa.
              </p>
            </>
          ) : (
            <>
              <h2 id="invito-notifiche-titolo" className="font-extrabold leading-tight">
                Ti avvisiamo quando succede qualcosa?
              </h2>
              <p id="invito-notifiche-testo" className="mt-1 text-sm leading-snug text-tenue">
                Una notifica quando un amico ti propone uno scambio o ti risponde, quando arriva una
                richiesta d&apos;amicizia e quando una carta della wishlist scende al tuo prezzo.
                Niente spam, promesso.
              </p>
            </>
          )}
          {errore && (
            <p role="alert" className="mt-2 text-xs font-semibold text-rosa">
              {errore}
            </p>
          )}
        </div>
      </div>

      {fase !== "fatto" && (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {invito === "installa" ? (
            <Bottone type="button" onClick={() => chiudi("ios")}>
              Ho capito
            </Bottone>
          ) : bloccate ? (
            <Bottone type="button" onClick={() => setInvito(null)}>
              Chiudi
            </Bottone>
          ) : (
            <>
              <Bottone type="button" onClick={attiva} disabled={fase === "attivo"}>
                {fase === "attivo" ? "Attivo…" : "Sì, avvisami"}
              </Bottone>
              <Bottone
                type="button"
                variante="fantasma"
                onClick={() => chiudi("no")}
                disabled={fase === "attivo"}
              >
                No grazie
              </Bottone>
            </>
          )}
        </div>
      )}
      {fase !== "fatto" && invito === "push" && (
        <p className="mt-3 text-[11px] text-spento">
          Puoi cambiare idea quando vuoi dal{" "}
          <Link href="/profilo" onClick={() => setInvito(null)} className="underline">
            profilo
          </Link>
          .
        </p>
      )}
    </div>
  );
}
