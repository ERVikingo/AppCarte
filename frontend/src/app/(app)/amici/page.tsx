"use client";

// Amici: il tuo link d'invito (con QR), la ricerca per nome utente, le richieste, gli
// amici e i bloccati. Tutto passa da backend/app/api/amicizie.py.

import Link from "next/link";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { BottoneAggiungiAmico, FotoPersona } from "@/components/amici";
import { AttivitaAmici } from "@/components/attivita-amici";
import { ClassificaAmici } from "@/components/confronti";
import { CodiceQr } from "@/components/fiera";
import { IconaAggiungiAmico, IconaChiudi } from "@/components/icone";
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
  leggiAmici,
  leggiBlocchi,
  leggiInvito,
  leggiRichieste,
  linkInvito,
  rifiutaRichiesta,
  rigeneraInvito,
  sbloccaUtente,
  togliAmico,
  trovaUtenti,
  useGiroAmici,
  useRichiesteInAttesa,
} from "@/lib/amici";
import { useSoldi } from "@/lib/preferenze";
import { useScambi } from "@/lib/scambi";
import { ErroreAccesso, useSessione } from "@/lib/sessione";

const BOTTONE =
  "rounded-full border-2 border-ombra px-4 py-2 text-sm font-extrabold shadow-[2px_2px_0_0_var(--ombra)] transition hover:-translate-y-px disabled:opacity-60";
const BOTTONE_PICCOLO =
  "rounded-full border border-linea px-3 py-1.5 text-xs font-bold text-tenue transition hover:bg-superficie-2 hover:text-testo disabled:opacity-60 pointer-coarse:px-4 pointer-coarse:py-2.5";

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
    <div className="rounded-pannello border border-linea bg-superficie p-4">
      <div className="font-pennarello text-xl">Invita un amico</div>
      <p className="mt-1 text-sm text-tenue">
        Mandagli il link o fallo inquadrare: se non ha l&apos;account lo crea e diventate amici
        subito.
      </p>
      {link ? (
        <div className="mt-3 flex flex-col gap-4 sm:flex-row sm:items-center">
          <CodiceQr testo={link} descrizione="Codice QR del tuo link d'invito" />
          <div className="min-w-0 flex-1">
            <div className="truncate rounded-xl bg-superficie-2 px-3 py-2 font-mono text-xs">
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
            <p className="mt-2 text-[11px] text-spento">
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

const MIN_LETTERE = 3;

/** Ricerca per nome utente: mentre scrivi (da 3 lettere) propone i nomi simili. */
function Ricerca({ onCambio }: { onCambio: () => void }) {
  const [testo, setTesto] = useState("");
  const [inCorso, setInCorso] = useState(false);
  const [trovati, setTrovati] = useState<RisultatoRicerca[] | null>(null);
  const [errore, setErrore] = useState<string | null>(null);
  const nome = testo.trim().replace(/^@/, "");
  const abbastanza = nome.length >= MIN_LETTERE;

  useEffect(() => {
    if (!abbastanza) return;
    let scaduta = false;
    const timer = setTimeout(async () => {
      setInCorso(true);
      try {
        const risultati = await trovaUtenti(nome);
        if (scaduta) return;
        setTrovati(risultati);
        setErrore(null);
      } catch (e) {
        if (scaduta) return;
        setTrovati(null);
        setErrore(messaggio(e));
      } finally {
        if (!scaduta) setInCorso(false);
      }
    }, 350);
    return () => {
      scaduta = true;
      clearTimeout(timer);
    };
  }, [nome, abbastanza]);

  return (
    <div>
      <div className="flex items-center rounded-full border border-linea bg-superficie-2 pl-4 focus-within:border-brand focus-within:ring-4 focus-within:ring-brand-tenue">
        <span aria-hidden className="text-sm font-semibold text-spento">
          @
        </span>
        <input
          value={testo.replace(/^@/, "")}
          onChange={(e) => setTesto(e.target.value)}
          aria-label="Nome utente"
          placeholder="cerca un nome utente"
          maxLength={30}
          autoCapitalize="none"
          autoComplete="off"
          spellCheck={false}
          className="min-w-0 flex-1 bg-transparent py-2.5 pl-1 pr-4 text-sm font-semibold outline-none"
          autoCorrect="off"
          enterKeyHint="search"
        />
        {abbastanza && inCorso && (
          <span aria-hidden className="pr-4 text-sm text-spento">
            …
          </span>
        )}
      </div>
      {nome.length > 0 && !abbastanza && (
        <p className="mt-2 px-1 text-xs text-spento">
          Scrivi almeno {MIN_LETTERE} lettere del nome utente.
        </p>
      )}
      {abbastanza && errore && (
        <div className="mt-2" role="status">
          <Avviso tono="neutro">{errore}</Avviso>
        </div>
      )}
      {abbastanza && trovati && trovati.length === 0 && !inCorso && !errore && (
        <div className="mt-2" role="status">
          <Avviso tono="neutro">Nessuno con un nome simile a «{nome}».</Avviso>
        </div>
      )}
      {abbastanza && trovati && trovati.length > 0 && (
        <div className="mt-3">
          <Elenco>
            {trovati.map(({ persona, amicizia }) => (
              <RigaPersona key={persona.id} persona={persona}>
                {amicizia.stato === "nessuno" || amicizia.stato === "rifiutata" ? (
                  persona.username && <BottoneAggiungiAmico username={persona.username} />
                ) : amicizia.stato === "richiesta_ricevuta" ? (
                  <button
                    type="button"
                    onClick={onCambio}
                    className="text-xs font-semibold underline underline-offset-4"
                  >
                    Ti ha chiesto l&apos;amicizia: vai alle richieste
                  </button>
                ) : (
                  <span className="text-xs font-semibold text-tenue">
                    {amicizia.stato === "amici" ? "Siete amici" : "Richiesta mandata"}
                  </span>
                )}
              </RigaPersona>
            ))}
          </Elenco>
        </div>
      )}
    </div>
  );
}

type Dati = { amici: Amico[]; richieste: Richieste; blocchi: Persona[] };

/** Un amico in una riga: foto, i numeri che mostra agli amici e il menu per toglierlo o bloccarlo. */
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
  const contenitoreMenu = useRef<HTMLDivElement>(null);
  // Il menu si chiude toccando fuori o con Esc, come quelli in alto.
  useEffect(() => {
    if (!menu) return;
    function fuori(evento: PointerEvent) {
      if (!contenitoreMenu.current?.contains(evento.target as Node)) setMenu(false);
    }
    function tasto(evento: KeyboardEvent) {
      if (evento.key === "Escape") setMenu(false);
    }
    document.addEventListener("pointerdown", fuori);
    document.addEventListener("keydown", tasto);
    return () => {
      document.removeEventListener("pointerdown", fuori);
      document.removeEventListener("keydown", tasto);
    };
  }, [menu]);
  const nome = amico.nome ?? amico.username ?? "Collezionista";
  const { valore_totale, n_carte, n_doppioni, n_che_cerchi } = amico.numeri;
  const numeri = [
    valore_totale !== null && soldi(Number(valore_totale)),
    n_carte !== null && `${n_carte.toLocaleString("it-IT")} carte`,
    n_doppioni !== null && `${n_doppioni} doppioni`,
  ].filter(Boolean);
  const profilo = amico.username ? `/u/${amico.username}` : null;
  const persona = (
    <>
      <FotoPersona persona={amico} className="h-11 w-11 shrink-0 rounded-xl text-lg" />
      <div className="min-w-0 flex-1">
        <div className="truncate font-extrabold leading-tight">{nome}</div>
        <div className="cifre truncate text-xs text-tenue">
          {numeri.length > 0 ? numeri.join(" · ") : "Tiene la collezione per sé"}
        </div>
      </div>
    </>
  );

  return (
    <li
      className="entra relative flex items-center gap-2 rounded-2xl border border-linea bg-superficie p-2.5 pr-1.5"
      style={ordine(Math.min(indice + 3, 10))}
    >
      {profilo ? (
        <Link
          href={profilo}
          aria-label={`Apri la collezione di ${nome}`}
          className="flex min-w-0 flex-1 items-center gap-3"
        >
          {persona}
        </Link>
      ) : (
        <div className="flex min-w-0 flex-1 items-center gap-3">{persona}</div>
      )}
      {n_che_cerchi !== null && n_che_cerchi > 0 && (
        <span
          title={
            n_che_cerchi === 1 ? "Ha 1 carta che cerchi" : `Ha ${n_che_cerchi} carte che cerchi`
          }
          className="shrink-0 rounded-full bg-brand px-2 py-0.5 text-[10px] font-extrabold text-su-brand"
        >
          {n_che_cerchi} che cerchi
        </span>
      )}
      <div ref={contenitoreMenu} className="relative shrink-0">
        <button
          type="button"
          aria-label={`Altro su ${nome}`}
          aria-expanded={menu}
          onClick={() => setMenu((m) => !m)}
          className="flex h-11 w-10 items-center justify-center rounded-full text-lg font-black text-tenue transition hover:bg-superficie-2 hover:text-testo"
        >
          ⋯
        </button>
        {menu && (
          <div
            role="menu"
            className="animate-apri absolute right-0 top-11 z-10 w-44 origin-top-right overflow-hidden rounded-2xl border border-linea bg-superficie shadow-2xl shadow-black/40"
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
    </li>
  );
}

function Contenuto({ aggiungi }: { aggiungi: boolean }) {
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
              {dati.richieste.ricevute.map((r) => (
                <li
                  key={r.id}
                  className="flex flex-wrap items-center gap-3 rounded-pannello border border-brand/60 bg-superficie p-3"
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
                      className={classi(
                        BOTTONE,
                        "bg-brand px-3.5 py-1.5 text-xs text-su-brand pointer-coarse:py-2.5",
                      )}
                    >
                      Accetta
                    </button>
                    <button
                      type="button"
                      disabled={inCorso}
                      onClick={() => esegui(() => rifiutaRichiesta(r.id))}
                      className={classi(
                        BOTTONE,
                        "bg-superficie px-3.5 py-1.5 text-xs text-testo pointer-coarse:py-2.5",
                      )}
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

      {dati && (dati.amici.length === 0 || aggiungi) && (
        <div
          id="invito"
          className="entra grid scroll-mt-24 gap-6 md:grid-cols-2 [&>*]:min-w-0"
          style={ordine(1)}
        >
          <Invito />
          <Sezione titolo="Cerca per nome utente">
            <Ricerca onCambio={aggiornaAmici} />
            <p className="mt-2 px-1 text-[11px] text-spento">
              Scrivi almeno 3 lettere: ti proponiamo i nomi simili, ma non c&apos;è un elenco di
              tutti gli utenti.
            </p>
          </Sezione>
        </div>
      )}

      {dati && dati.amici.length > 0 && (
        <div className="entra grid gap-6 md:grid-cols-[1fr_16rem] [&>*]:min-w-0" style={ordine(2)}>
          <ClassificaAmici />
          <LinkScambi />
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
              </Pannello>
            ) : (
              <ul className="grid gap-2 sm:grid-cols-2">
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
        <div className="entra" style={ordine(3)}>
          <Sezione titolo="Cosa fanno i tuoi amici">
            <AttivitaAmici />
          </Sezione>
        </div>
      )}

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
      className="group relative flex items-center gap-3 rounded-pannello border border-linea bg-superficie px-4 py-3 transition hover:border-tenue md:flex-col md:items-stretch md:justify-between md:gap-0 md:p-4"
    >
      {n > 0 && (
        <div className="absolute -top-3 right-4">
          <Adesivo tono="brand" inclinazione={5}>
            {n === 1 ? "1 aspetta te!" : `${n} aspettano te!`}
          </Adesivo>
        </div>
      )}
      {/* Sul telefono una riga sola, per non spingere giù gli amici. */}
      <div className="font-pennarello text-xl">Scambi</div>
      <div className="flex flex-1 items-baseline gap-1.5 md:mt-6 md:block">
        <div className="titolo cifre text-2xl leading-none md:text-5xl">{aperti}</div>
        <div className="text-xs text-tenue">
          {aperti === 1 ? "scambio in corso" : "scambi in corso"}
        </div>
      </div>
      <div className="text-sm font-bold md:mt-4">
        <span className="hidden md:inline">Proposte e storico </span>→
      </div>
    </Link>
  );
}

function Testata({ aggiungi, onAggiungi }: { aggiungi: boolean; onAggiungi: () => void }) {
  const richieste = useRichiesteInAttesa();
  const { utente } = useSessione();
  return (
    <div className="entra mb-6 flex items-end justify-between gap-4">
      <div className="flex flex-wrap items-end gap-x-4 gap-y-2">
        <h1 className="titolo text-6xl uppercase sm:text-8xl">Amici</h1>
        {richieste > 0 && (
          <Adesivo tono="rosa" inclinazione={-4}>
            {richieste === 1 ? "1 nuova richiesta!" : `${richieste} nuove richieste!`}
          </Adesivo>
        )}
      </div>
      {utente && (
        <button
          type="button"
          onClick={onAggiungi}
          aria-expanded={aggiungi}
          aria-controls="invito"
          aria-label={aggiungi ? "Chiudi aggiungi un amico" : "Aggiungi un amico"}
          title="Aggiungi un amico"
          className={classi(
            "mb-1 flex h-12 w-12 shrink-0 items-center justify-center rounded-full border-2 border-ombra shadow-[3px_3px_0_0_var(--ombra)] transition hover:-translate-y-0.5",
            aggiungi ? "bg-superficie text-testo" : "bg-brand text-su-brand",
          )}
        >
          {aggiungi ? (
            <IconaChiudi className="h-5 w-5" />
          ) : (
            <IconaAggiungiAmico className="h-6 w-6" />
          )}
        </button>
      )}
    </div>
  );
}

export default function PaginaAmici() {
  const [aggiungi, setAggiungi] = useState(false);
  return (
    <main className="mx-auto w-full max-w-3xl">
      <Testata aggiungi={aggiungi} onAggiungi={() => setAggiungi((a) => !a)} />
      <SoloConAccesso
        prossima="/amici"
        messaggio="Accedi per invitare gli amici e vedere cosa potete scambiarvi."
      >
        <Contenuto aggiungi={aggiungi} />
      </SoloConAccesso>
    </main>
  );
}
