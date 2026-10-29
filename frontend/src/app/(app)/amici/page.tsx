"use client";

// Amici: il tuo link d'invito (con QR), la ricerca per nome utente esatto, le richieste, gli
// amici e i bloccati. Tutto passa da backend/app/api/amicizie.py.

import Link from "next/link";
import { type FormEvent, type ReactNode, useEffect, useState } from "react";
import { BottoneAggiungiAmico, FotoPersona } from "@/components/amici";
import { CodiceQr } from "@/components/fiera";
import { SoloConAccesso, TestaPagina, ordine } from "@/components/portafoglio";
import { Avviso, Pannello, Segnaposto, classi } from "@/components/ui";
import {
  type Persona,
  type RisultatoRicerca,
  type Richieste,
  accettaRichiesta,
  annullaRichiesta,
  cercaUtente,
  leggiAmici,
  leggiBlocchi,
  leggiInvito,
  leggiRichieste,
  linkInvito,
  rifiutaRichiesta,
  rigeneraInvito,
  sbloccaUtente,
  togliAmico,
} from "@/lib/amici";
import { ErroreAccesso } from "@/lib/sessione";

const BOTTONE =
  "rounded-full border-2 border-ombra px-4 py-2 text-sm font-extrabold shadow-[2px_2px_0_0_var(--ombra)] transition hover:-translate-y-px disabled:opacity-60";
const BOTTONE_PICCOLO =
  "rounded-full border border-linea px-3 py-1.5 text-xs font-bold text-tenue transition hover:bg-superficie-2 hover:text-testo disabled:opacity-60";

const messaggio = (e: unknown) =>
  e instanceof ErroreAccesso ? e.message : "Non ci sono riuscito, riprova.";

function Sezione({ titolo, children }: { titolo: string; children: ReactNode }) {
  return (
    <section>
      <h2 className="mb-2.5 text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
        {titolo}
      </h2>
      {children}
    </section>
  );
}

function RigaPersona({ persona, children }: { persona: Persona; children?: ReactNode }) {
  const nome = persona.nome ?? persona.username ?? "Collezionista";
  return (
    <li className="flex items-center gap-3 px-4 py-3">
      <FotoPersona persona={persona} />
      <div className="min-w-0 flex-1">
        {persona.username ? (
          <Link
            href={`/u/${persona.username}`}
            className="block truncate text-sm font-bold hover:underline"
          >
            {nome}
          </Link>
        ) : (
          <div className="truncate text-sm font-bold">{nome}</div>
        )}
        {persona.username && (
          <div className="truncate font-mono text-[11px] text-tenue">@{persona.username}</div>
        )}
      </div>
      <div className="flex shrink-0 gap-2">{children}</div>
    </li>
  );
}

function Elenco({ children }: { children: ReactNode }) {
  return (
    <ul className="divide-y divide-linea rounded-pannello border border-linea bg-superficie">
      {children}
    </ul>
  );
}

/** Il link personale: QR da far inquadrare, Condividi del telefono, copia e nuovo link. */
function Invito() {
  const [codice, setCodice] = useState<string | null>(null);
  const [errore, setErrore] = useState<string | null>(null);
  const [copiato, setCopiato] = useState(false);
  const [inCorso, setInCorso] = useState(false);

  useEffect(() => {
    let annullato = false;
    leggiInvito()
      .then((r) => !annullato && setCodice(r.codice))
      .catch((e: unknown) => !annullato && setErrore(messaggio(e)));
    return () => {
      annullato = true;
    };
  }, []);

  const link = codice ? linkInvito(codice) : null;

  async function condividi() {
    if (!link) return;
    try {
      if (navigator.share) {
        await navigator.share({
          title: "Diventiamo amici su Carte",
          text: "Aggiungimi su Carte: vediamo cosa possiamo scambiarci!",
          url: link,
        });
        return;
      }
      await navigator.clipboard.writeText(link);
      setCopiato(true);
      setTimeout(() => setCopiato(false), 2000);
    } catch {
      // Condivisione annullata dall'utente: niente da segnalare.
    }
  }

  async function nuovoLink() {
    setInCorso(true);
    setErrore(null);
    try {
      setCodice((await rigeneraInvito()).codice);
    } catch (e) {
      setErrore(messaggio(e));
    } finally {
      setInCorso(false);
    }
  }

  return (
    <div className="quadretti grana rounded-pannello border-2 border-ombra bg-pesca p-4 text-ombra shadow-[4px_4px_0_0_var(--ombra)]">
      <div className="font-pennarello text-xl">Invita un amico</div>
      <p className="mt-1 text-sm opacity-80">
        Mandagli il link o fallo inquadrare: se non ha l&apos;account lo crea e diventate amici
        subito.
      </p>
      {link ? (
        <div className="mt-3 flex flex-col gap-4 sm:flex-row sm:items-center">
          <CodiceQr testo={link} descrizione="Codice QR del tuo link d'invito" />
          <div className="min-w-0 flex-1">
            <div className="truncate rounded-xl bg-white/60 px-3 py-2 font-mono text-xs">
              {link}
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={condividi}
                className={classi(BOTTONE, "bg-brand text-su-brand")}
              >
                {copiato ? "Copiato ✓" : "Condividi"}
              </button>
              <button
                type="button"
                onClick={nuovoLink}
                disabled={inCorso}
                title="Il link vecchio smette di funzionare"
                className={classi(BOTTONE, "bg-superficie text-testo")}
              >
                Nuovo link
              </button>
            </div>
            <p className="mt-2 text-[11px] opacity-70">
              Se un link finisce a chi non volevi, fanne uno nuovo: quello vecchio smette di
              funzionare.
            </p>
          </div>
        </div>
      ) : (
        !errore && <Segnaposto className="mt-3 h-44" />
      )}
      {errore && (
        <div className="mt-3">
          <Avviso tono="errore">{errore}</Avviso>
        </div>
      )}
    </div>
  );
}

/** Ricerca per nome utente esatto: non c'è un elenco degli utenti. */
function Ricerca({ onCambio }: { onCambio: () => void }) {
  const [testo, setTesto] = useState("");
  const [inCorso, setInCorso] = useState(false);
  const [trovato, setTrovato] = useState<RisultatoRicerca | null>(null);
  const [errore, setErrore] = useState<string | null>(null);

  async function cerca(evento: FormEvent) {
    evento.preventDefault();
    const nome = testo.trim().replace(/^@/, "");
    if (!nome) return;
    setInCorso(true);
    setTrovato(null);
    setErrore(null);
    try {
      setTrovato(await cercaUtente(nome));
    } catch (e) {
      setErrore(
        e instanceof ErroreAccesso && e.stato === 404
          ? "Nessuno con questo nome utente. Scrivilo per intero, senza errori."
          : messaggio(e),
      );
    } finally {
      setInCorso(false);
    }
  }

  const stato = trovato?.amicizia.stato;
  return (
    <div>
      <form onSubmit={cerca} className="flex gap-2">
        <div className="flex min-w-0 flex-1 items-center rounded-full border border-linea bg-superficie-2 pl-4 focus-within:border-brand focus-within:ring-4 focus-within:ring-brand-tenue">
          <span aria-hidden className="text-sm font-semibold text-spento">
            @
          </span>
          <input
            value={testo.replace(/^@/, "")}
            onChange={(e) => setTesto(e.target.value)}
            aria-label="Nome utente esatto"
            placeholder="nome utente esatto"
            maxLength={30}
            autoCapitalize="none"
            autoComplete="off"
            spellCheck={false}
            className="min-w-0 flex-1 bg-transparent py-2.5 pl-1 pr-4 text-sm font-semibold outline-none"
          />
        </div>
        <button
          type="submit"
          disabled={inCorso || !testo.trim()}
          className={classi(BOTTONE, "bg-brand text-su-brand")}
        >
          {inCorso ? "…" : "Cerca"}
        </button>
      </form>
      {errore && (
        <div className="mt-2" role="status">
          <Avviso tono="neutro">{errore}</Avviso>
        </div>
      )}
      {trovato && (
        <div className="mt-3">
          <Elenco>
            <RigaPersona persona={trovato.persona}>
              {stato === "nessuno" || stato === "rifiutata" ? (
                trovato.persona.username && (
                  <BottoneAggiungiAmico username={trovato.persona.username} />
                )
              ) : (
                <span className="text-xs font-semibold text-tenue">
                  {stato === "amici"
                    ? "Siete amici"
                    : stato === "richiesta_inviata"
                      ? "Richiesta mandata"
                      : "Ti ha chiesto l'amicizia"}
                </span>
              )}
            </RigaPersona>
          </Elenco>
          {stato === "richiesta_ricevuta" && (
            <button
              type="button"
              onClick={onCambio}
              className="mt-2 px-1 text-xs font-semibold underline underline-offset-4"
            >
              Vai alle richieste ricevute
            </button>
          )}
        </div>
      )}
    </div>
  );
}

type Dati = { amici: Persona[]; richieste: Richieste; blocchi: Persona[] };

function Contenuto() {
  const [giro, setGiro] = useState(0);
  const [dati, setDati] = useState<Dati | null>(null);
  const [errore, setErrore] = useState<string | null>(null);
  const [inCorso, setInCorso] = useState(false);

  useEffect(() => {
    let annullato = false;
    Promise.all([leggiAmici(), leggiRichieste(), leggiBlocchi()])
      .then(([amici, richieste, blocchi]) => {
        if (!annullato) setDati({ amici, richieste, blocchi });
      })
      .catch((e: unknown) => !annullato && setErrore(messaggio(e)));
    return () => {
      annullato = true;
    };
  }, [giro]);

  async function esegui(azione: () => Promise<unknown>) {
    setInCorso(true);
    setErrore(null);
    try {
      await azione();
      setGiro((g) => g + 1);
    } catch (e) {
      setErrore(messaggio(e));
    } finally {
      setInCorso(false);
    }
  }

  return (
    <div className="space-y-7">
      <div className="entra">
        <Invito />
      </div>

      <div className="entra space-y-2" style={ordine(1)}>
        <Sezione titolo="Cerca per nome utente">
          <Ricerca onCambio={() => setGiro((g) => g + 1)} />
        </Sezione>
      </div>

      {errore && <Avviso tono="errore">{errore}</Avviso>}
      {!dati && !errore && <Segnaposto className="h-40" />}

      {dati && (
        <>
          {dati.richieste.ricevute.length > 0 && (
            <div className="entra" style={ordine(2)}>
              <Sezione titolo={`Richieste ricevute (${dati.richieste.ricevute.length})`}>
                <Elenco>
                  {dati.richieste.ricevute.map((r) => (
                    <RigaPersona key={r.id} persona={r.persona}>
                      <button
                        type="button"
                        disabled={inCorso}
                        onClick={() => esegui(() => accettaRichiesta(r.id))}
                        className={classi(BOTTONE, "bg-brand px-3 py-1.5 text-xs text-su-brand")}
                      >
                        Accetta
                      </button>
                      <button
                        type="button"
                        disabled={inCorso}
                        onClick={() => esegui(() => rifiutaRichiesta(r.id))}
                        className={BOTTONE_PICCOLO}
                      >
                        Rifiuta
                      </button>
                    </RigaPersona>
                  ))}
                </Elenco>
              </Sezione>
            </div>
          )}

          {dati.richieste.inviate.length > 0 && (
            <div className="entra" style={ordine(3)}>
              <Sezione titolo="Richieste mandate">
                <Elenco>
                  {dati.richieste.inviate.map((r) => (
                    <RigaPersona key={r.id} persona={r.persona}>
                      <button
                        type="button"
                        disabled={inCorso}
                        onClick={() => esegui(() => annullaRichiesta(r.id))}
                        className={BOTTONE_PICCOLO}
                      >
                        Annulla
                      </button>
                    </RigaPersona>
                  ))}
                </Elenco>
              </Sezione>
            </div>
          )}

          <div className="entra" style={ordine(4)}>
            <Sezione titolo={`Amici (${dati.amici.length})`}>
              {dati.amici.length === 0 ? (
                <Pannello className="text-center text-sm text-tenue">
                  Ancora nessun amico: manda il tuo link o cerca un nome utente.
                </Pannello>
              ) : (
                <Elenco>
                  {dati.amici.map((a) => (
                    <RigaPersona key={a.id} persona={a}>
                      <button
                        type="button"
                        disabled={inCorso}
                        onClick={() => {
                          if (window.confirm(`Togliere ${a.nome ?? a.username} dagli amici?`))
                            esegui(() => togliAmico(a.id));
                        }}
                        className={BOTTONE_PICCOLO}
                      >
                        Togli
                      </button>
                    </RigaPersona>
                  ))}
                </Elenco>
              )}
            </Sezione>
          </div>

          {dati.blocchi.length > 0 && (
            <div className="entra" style={ordine(5)}>
              <Sezione titolo="Bloccati">
                <Elenco>
                  {dati.blocchi.map((b) => (
                    <RigaPersona key={b.id} persona={b}>
                      <button
                        type="button"
                        disabled={inCorso}
                        onClick={() => esegui(() => sbloccaUtente(b.id))}
                        className={BOTTONE_PICCOLO}
                      >
                        Sblocca
                      </button>
                    </RigaPersona>
                  ))}
                </Elenco>
              </Sezione>
            </div>
          )}
        </>
      )}
    </div>
  );
}

export default function PaginaAmici() {
  return (
    <main className="mx-auto w-full max-w-xl">
      <TestaPagina indietro="/profilo" titolo="Amici" />
      <SoloConAccesso
        prossima="/amici"
        messaggio="Accedi per invitare gli amici e vedere cosa potete scambiarvi."
      >
        <Contenuto />
      </SoloConAccesso>
    </main>
  );
}
