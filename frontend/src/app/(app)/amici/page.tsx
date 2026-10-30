"use client";

// Amici: il tuo link d'invito (con QR), la ricerca per nome utente esatto, le richieste, gli
// amici e i bloccati. Tutto passa da backend/app/api/amicizie.py.

import Link from "next/link";
import { type FormEvent, type ReactNode, useEffect, useState } from "react";
import { BottoneAggiungiAmico, FotoPersona } from "@/components/amici";
import { AttivitaAmici } from "@/components/attivita-amici";
import { ClassificaAmici } from "@/components/confronti";
import { CodiceQr } from "@/components/fiera";
import { IllustrazioneCarte, SoloConAccesso, ordine } from "@/components/portafoglio";
import { Adesivo, Avviso, Pannello, Segnaposto, classi } from "@/components/ui";
import {
  type Amico,
  type Persona,
  type RisultatoRicerca,
  type Richieste,
  accettaRichiesta,
  aggiornaAmici,
  annullaRichiesta,
  bloccaUtente,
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
  useGiroAmici,
  useRichiesteInAttesa,
} from "@/lib/amici";
import { useSoldi } from "@/lib/preferenze";
import { useScambi } from "@/lib/scambi";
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
          title: "Diventiamo amici su Doki Doki",
          text: "Aggiungimi su Doki Doki: vediamo cosa possiamo scambiarci!",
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

type Dati = { amici: Amico[]; richieste: Richieste; blocchi: Persona[] };

// Un po' storte, come carte appoggiate sul tavolo: ognuna diversa dalla vicina.
const INCLINAZIONI = ["-rotate-1", "rotate-[0.6deg]", "rotate-0", "rotate-1", "-rotate-[0.6deg]"];

function Numero({ etichetta, children }: { etichetta: string; children: ReactNode }) {
  return (
    <div className="rounded-xl bg-superficie-2 px-2.5 py-1.5">
      <div className="text-[10px] font-semibold uppercase tracking-[0.1em] text-spento">
        {etichetta}
      </div>
      <div className="cifre text-base font-extrabold leading-tight">{children}</div>
    </div>
  );
}

/** Un amico: foto, numeri che mostra agli amici e i comandi per aprirlo, toglierlo o bloccarlo. */
function TesseraAmico({
  amico,
  indice,
  inCorso,
  onTogli,
  onBlocca,
}: {
  amico: Amico;
  indice: number;
  inCorso: boolean;
  onTogli: () => void;
  onBlocca: () => void;
}) {
  const soldi = useSoldi();
  const [menu, setMenu] = useState(false);
  const nome = amico.nome ?? amico.username ?? "Collezionista";
  const { valore_totale, n_carte, n_doppioni, n_che_cerchi } = amico.numeri;
  const nessunNumero = valore_totale === null && n_carte === null && n_doppioni === null;
  const profilo = amico.username ? `/u/${amico.username}` : null;

  return (
    <li
      className={classi(
        "entra relative rounded-pannello border-2 border-ombra bg-superficie p-4 shadow-[4px_4px_0_0_var(--ombra)] transition hover:-translate-y-0.5",
        INCLINAZIONI[indice % INCLINAZIONI.length],
      )}
      style={ordine(Math.min(indice + 3, 10))}
    >
      {n_che_cerchi !== null && n_che_cerchi > 0 && (
        <div className="absolute -top-3 right-4">
          <Adesivo tono="brand" inclinazione={4}>
            {n_che_cerchi === 1 ? "1 carta che cerchi!" : `${n_che_cerchi} carte che cerchi!`}
          </Adesivo>
        </div>
      )}
      <div className="flex items-center gap-3">
        <FotoPersona
          persona={amico}
          className="h-16 w-16 -rotate-3 rounded-2xl text-2xl shadow-[3px_3px_0_0_var(--ombra)]"
        />
        <div className="min-w-0 flex-1">
          <div className="titolo truncate text-2xl leading-none">{nome}</div>
          {amico.username && (
            <div className="mt-1 truncate font-mono text-[11px] text-tenue">@{amico.username}</div>
          )}
        </div>
      </div>

      {nessunNumero ? (
        <p className="mt-3 rounded-xl border border-dashed border-linea px-3 py-2 text-xs text-tenue">
          Tiene la collezione per sé: apri il profilo per vedere cosa mostra.
        </p>
      ) : (
        <div className="mt-3 grid grid-cols-3 gap-2">
          {valore_totale !== null && (
            <Numero etichetta="Valore">{soldi(Number(valore_totale))}</Numero>
          )}
          {n_carte !== null && <Numero etichetta="Carte">{n_carte.toLocaleString("it-IT")}</Numero>}
          {n_doppioni !== null && <Numero etichetta="Doppioni">{n_doppioni}</Numero>}
        </div>
      )}

      <div className="mt-4 flex items-center gap-2">
        {profilo && (
          <Link
            href={profilo}
            className={classi(BOTTONE, "flex-1 bg-brand text-center text-su-brand")}
          >
            Apri la collezione →
          </Link>
        )}
        <div className="relative">
          <button
            type="button"
            aria-label={`Altro su ${nome}`}
            aria-expanded={menu}
            onClick={() => setMenu((m) => !m)}
            className="flex h-10 w-10 items-center justify-center rounded-full border border-linea text-lg font-black text-tenue transition hover:bg-superficie-2 hover:text-testo"
          >
            ⋯
          </button>
          {menu && (
            <div
              role="menu"
              className="animate-apri absolute bottom-12 right-0 z-10 w-44 origin-bottom-right overflow-hidden rounded-2xl border border-linea bg-superficie shadow-2xl shadow-black/40"
            >
              <button
                type="button"
                role="menuitem"
                disabled={inCorso}
                onClick={() => {
                  setMenu(false);
                  onTogli();
                }}
                className="block w-full px-4 py-2.5 text-left text-sm font-semibold transition hover:bg-superficie-2"
              >
                Togli dagli amici
              </button>
              {amico.username && (
                <button
                  type="button"
                  role="menuitem"
                  disabled={inCorso}
                  onClick={() => {
                    setMenu(false);
                    onBlocca();
                  }}
                  className="block w-full px-4 py-2.5 text-left text-sm font-semibold text-giu transition hover:bg-giu-tenue"
                >
                  Blocca
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </li>
  );
}

function Contenuto() {
  const g = useGiroAmici();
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
  }, [g]);

  async function esegui(azione: () => Promise<unknown>) {
    setInCorso(true);
    setErrore(null);
    try {
      await azione();
      // Rilegge questa pagina e il numero di richieste nel menu.
      aggiornaAmici();
    } catch (e) {
      setErrore(messaggio(e));
    } finally {
      setInCorso(false);
    }
  }

  const togli = (a: Amico) => {
    if (window.confirm(`Togliere ${a.nome ?? a.username} dagli amici? Potrete tornare amici dopo.`))
      esegui(() => togliAmico(a.id));
  };
  const blocca = (a: Amico) => {
    const username = a.username;
    if (
      username &&
      window.confirm(
        `Bloccare ${a.nome ?? username}? Non sarete più amici e non potrà più chiederti l'amicizia né vedere il tuo profilo.`,
      )
    )
      esegui(() => bloccaUtente(username));
  };

  return (
    <div className="space-y-8">
      {errore && <Avviso tono="errore">{errore}</Avviso>}
      {!dati && !errore && (
        <div className="grid gap-5 sm:grid-cols-2">
          <Segnaposto className="h-52 rounded-pannello" />
          <Segnaposto className="h-52 rounded-pannello" />
        </div>
      )}

      {dati && dati.richieste.ricevute.length > 0 && (
        <div className="entra" style={ordine(1)}>
          <Sezione titolo={`Vogliono essere tuoi amici (${dati.richieste.ricevute.length})`}>
            <ul className="space-y-3">
              {dati.richieste.ricevute.map((r, i) => (
                <li
                  key={r.id}
                  className={classi(
                    "quadretti grana flex flex-wrap items-center gap-3 rounded-pannello border-2 border-ombra bg-cielo p-3 text-ombra shadow-[3px_3px_0_0_var(--ombra)]",
                    i % 2 ? "rotate-[0.4deg]" : "-rotate-[0.4deg]",
                  )}
                >
                  <FotoPersona persona={r.persona} className="h-12 w-12 -rotate-3 rounded-2xl" />
                  <div className="min-w-0 flex-1">
                    {r.persona.username ? (
                      <Link
                        href={`/u/${r.persona.username}`}
                        className="block truncate font-extrabold hover:underline"
                      >
                        {r.persona.nome ?? r.persona.username}
                      </Link>
                    ) : (
                      <div className="truncate font-extrabold">{r.persona.nome}</div>
                    )}
                    {r.persona.username && (
                      <div className="truncate font-mono text-[11px] opacity-70">
                        @{r.persona.username}
                      </div>
                    )}
                  </div>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={inCorso}
                      onClick={() => esegui(() => accettaRichiesta(r.id))}
                      className={classi(BOTTONE, "bg-brand px-3.5 py-1.5 text-xs text-su-brand")}
                    >
                      Accetta
                    </button>
                    <button
                      type="button"
                      disabled={inCorso}
                      onClick={() => esegui(() => rifiutaRichiesta(r.id))}
                      className={classi(BOTTONE, "bg-superficie px-3.5 py-1.5 text-xs text-testo")}
                    >
                      Rifiuta
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          </Sezione>
        </div>
      )}

      {dati && (
        <div className="entra" style={ordine(2)}>
          <Sezione titolo={`I tuoi amici (${dati.amici.length})`}>
            {dati.amici.length === 0 ? (
              <Pannello className="quadretti py-10 text-center">
                <IllustrazioneCarte />
                <h2 className="font-pennarello mt-5 text-xl text-cielo">Ancora nessun amico</h2>
                <p className="mx-auto mt-2 max-w-sm text-sm text-tenue">
                  Manda il tuo link a chi colleziona con te: vedrete le collezioni l&apos;uno
                  dell&apos;altro e cosa potete scambiarvi.
                </p>
                <a
                  href="#invito"
                  className="mt-6 inline-flex rounded-full border-2 border-ombra bg-brand px-6 py-3 text-sm font-extrabold text-su-brand shadow-[4px_4px_0_0_var(--ombra)] transition hover:-translate-y-0.5"
                >
                  Invita il primo amico
                </a>
              </Pannello>
            ) : (
              <ul className="grid gap-x-5 gap-y-7 pt-2 sm:grid-cols-2">
                {dati.amici.map((a, i) => (
                  <TesseraAmico
                    key={a.id}
                    amico={a}
                    indice={i}
                    inCorso={inCorso}
                    onTogli={() => togli(a)}
                    onBlocca={() => blocca(a)}
                  />
                ))}
              </ul>
            )}
          </Sezione>
        </div>
      )}

      {dati && dati.amici.length > 0 && (
        <div className="entra grid gap-6 md:grid-cols-[1fr_16rem] [&>*]:min-w-0" style={ordine(3)}>
          <ClassificaAmici />
          <LinkScambi />
        </div>
      )}

      {dati && dati.amici.length > 0 && (
        <div className="entra" style={ordine(3)}>
          <Sezione titolo="Cosa fanno i tuoi amici">
            <AttivitaAmici />
          </Sezione>
        </div>
      )}

      <div
        id="invito"
        className="entra grid scroll-mt-24 gap-6 md:grid-cols-2 [&>*]:min-w-0"
        style={ordine(3)}
      >
        <Invito />
        <Sezione titolo="Cerca per nome utente">
          <Ricerca onCambio={aggiornaAmici} />
          <p className="mt-2 px-1 text-[11px] text-spento">
            Serve il nome esatto: non c&apos;è un elenco di tutti gli utenti, così nessuno può
            raccogliere i vostri nomi.
          </p>
        </Sezione>
      </div>

      {dati && dati.richieste.inviate.length > 0 && (
        <div className="entra" style={ordine(4)}>
          <Sezione titolo="Richieste mandate">
            <Elenco>
              {dati.richieste.inviate.map((r) => (
                <RigaPersona key={r.id} persona={r.persona}>
                  <span className="self-center text-[11px] text-spento">in attesa</span>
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

      {dati && dati.blocchi.length > 0 && (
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
    </div>
  );
}

/** Il riquadro che porta agli scambi, con quanti aspettano una tua risposta. */
function LinkScambi() {
  const { dati } = useScambi();
  const n = dati?.da_rispondere ?? 0;
  const aperti = dati?.in_corso.length ?? 0;
  return (
    <Link
      href="/scambi"
      className="grana group relative flex flex-col justify-between rounded-pannello border-2 border-ombra bg-viola p-4 text-white shadow-[4px_4px_0_0_var(--ombra)] transition hover:-translate-y-0.5 hover:rotate-[0.5deg]"
    >
      {n > 0 && (
        <div className="absolute -top-3 right-4">
          <Adesivo tono="brand" inclinazione={5}>
            {n === 1 ? "1 aspetta te!" : `${n} aspettano te!`}
          </Adesivo>
        </div>
      )}
      <div className="font-pennarello text-xl">Scambi</div>
      <div className="mt-6">
        <div className="titolo cifre text-5xl leading-none">{aperti}</div>
        <div className="text-xs opacity-80">
          {aperti === 1 ? "scambio in corso" : "scambi in corso"}
        </div>
      </div>
      <div className="mt-4 text-sm font-bold">Proposte e storico →</div>
    </Link>
  );
}

function Testata() {
  const richieste = useRichiesteInAttesa();
  return (
    <div className="entra mb-6 flex flex-wrap items-end justify-between gap-4">
      <h1 className="titolo text-6xl uppercase sm:text-8xl">Amici</h1>
      {richieste > 0 && (
        <Adesivo tono="rosa" inclinazione={-4}>
          {richieste === 1 ? "1 nuova richiesta!" : `${richieste} nuove richieste!`}
        </Adesivo>
      )}
    </div>
  );
}

export default function PaginaAmici() {
  return (
    <main className="mx-auto w-full max-w-3xl">
      <Testata />
      <SoloConAccesso
        prossima="/amici"
        messaggio="Accedi per invitare gli amici e vedere cosa potete scambiarvi."
      >
        <Contenuto />
      </SoloConAccesso>
    </main>
  );
}
