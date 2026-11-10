"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  type ChangeEvent,
  type FormEvent,
  type ReactNode,
  useEffect,
  useRef,
  useState,
} from "react";
import { Avatar } from "@/components/Avatar";
import { CampoNomeUtente, type Esito, pulisciNomeUtente } from "@/components/CampoNomeUtente";
import { IconaCampanella } from "@/components/icone";
import { ElencoPrivacy } from "@/components/privacy";
import { SoloConAccesso, TestaPagina, ordine } from "@/components/portafoglio";
import { Avviso, classi } from "@/components/ui";
import {
  ErrorePush,
  type PreferenzeNotifiche,
  type StatoPush,
  attivaPush,
  disattivaPush,
  provaNotifica,
  salvaPreferenze,
  statoPush,
  useStatoNotifiche,
} from "@/lib/notifiche";
import { type Tema, VALUTE, usePreferenze } from "@/lib/preferenze";
import {
  ErroreAccesso,
  type Livello,
  type Privacy,
  type Profilo,
  aggiornaPrivacy,
  cambiaNome,
  caricaFoto,
  eliminaAccount,
  esci,
  impostaNomeUtente,
  leggiIMieiDati,
  nomeVisibile,
  togliFoto,
  useSessione,
} from "@/lib/sessione";

const MIN_NOME = 2;
const MAX_NOME = 30;

const TEMI: { valore: Tema; testo: string }[] = [
  { valore: "dark", testo: "Scuro" },
  { valore: "light", testo: "Chiaro" },
  { valore: "system", testo: "Sistema" },
];

function Sezione({ titolo, children }: { titolo: string; children: ReactNode }) {
  return (
    <section id={titolo.toLowerCase()} className="scroll-mt-24">
      <h2 className="mb-2.5 text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
        {titolo}
      </h2>
      {children}
    </section>
  );
}

function Interruttore({
  acceso,
  onCambio,
  disabled,
  etichetta,
}: {
  acceso: boolean;
  onCambio: (valore: boolean) => void;
  disabled?: boolean;
  etichetta: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={acceso}
      aria-label={etichetta}
      disabled={disabled}
      onClick={() => onCambio(!acceso)}
      className={classi(
        "relative h-7 w-12 shrink-0 rounded-full border transition before:absolute before:-inset-x-2 before:-inset-y-2.5 before:content-[''] disabled:opacity-50",
        acceso ? "border-ombra bg-brand" : "border-linea bg-superficie-3",
      )}
    >
      <span
        className={classi(
          "absolute top-0.5 h-5.5 w-5.5 rounded-full transition-all",
          acceso ? "left-[1.4rem] bg-su-brand" : "left-0.5 bg-tenue",
        )}
      />
    </button>
  );
}

/** Foto (clic per cambiarla) e nickname modificabile. */
function Identita({ utente }: { utente: Profilo }) {
  const input = useRef<HTMLInputElement>(null);
  const [fotoInCorso, setFotoInCorso] = useState(false);
  const [nome, setNome] = useState(nomeVisibile(utente));
  const [nomeInCorso, setNomeInCorso] = useState(false);
  const [salvato, setSalvato] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);
  const [username, setUsername] = useState(utente.username ?? "");
  const [esitoNome, setEsitoNome] = useState<Esito>("vuoto");
  const [usernameInCorso, setUsernameInCorso] = useState(false);
  const [usernameSalvato, setUsernameSalvato] = useState(false);

  const pulito = nome.trim().replace(/\s+/g, " ");
  const cambiato = pulito !== nomeVisibile(utente);
  const nomeValido = pulito.length >= MIN_NOME && pulito.length <= MAX_NOME;

  async function sceltaFoto(evento: ChangeEvent<HTMLInputElement>) {
    const file = evento.target.files?.[0];
    evento.target.value = ""; // così si può riscegliere lo stesso file
    if (!file) return;
    setFotoInCorso(true);
    setErrore(null);
    try {
      await caricaFoto(file);
    } catch (e) {
      setErrore(e instanceof ErroreAccesso ? e.message : "Non sono riuscito a caricare la foto.");
    } finally {
      setFotoInCorso(false);
    }
  }

  async function rimuoviFoto() {
    setFotoInCorso(true);
    setErrore(null);
    try {
      await togliFoto();
    } catch (e) {
      setErrore(e instanceof ErroreAccesso ? e.message : "Non sono riuscito a togliere la foto.");
    } finally {
      setFotoInCorso(false);
    }
  }

  const usernamePulito = pulisciNomeUtente(username);
  const usernameCambiato = usernamePulito !== (utente.username ?? "");

  async function salvaUsername(evento: FormEvent) {
    evento.preventDefault();
    if (!usernameCambiato || esitoNome !== "libero") return;
    setUsernameInCorso(true);
    setErrore(null);
    try {
      const profilo = await impostaNomeUtente(usernamePulito);
      setUsername(profilo.username ?? "");
      setUsernameSalvato(true);
      setTimeout(() => setUsernameSalvato(false), 2500);
    } catch (e) {
      setErrore(
        e instanceof ErroreAccesso ? e.message : "Non sono riuscito a salvare il nome utente.",
      );
    } finally {
      setUsernameInCorso(false);
    }
  }

  async function salvaNome(evento: FormEvent) {
    evento.preventDefault();
    if (!cambiato || !nomeValido) return;
    setNomeInCorso(true);
    setErrore(null);
    try {
      const profilo = await cambiaNome(pulito);
      setNome(nomeVisibile(profilo));
      setSalvato(true);
      setTimeout(() => setSalvato(false), 2500);
    } catch (e) {
      setErrore(
        e instanceof ErroreAccesso ? e.message : "Non sono riuscito a salvare il nickname.",
      );
    } finally {
      setNomeInCorso(false);
    }
  }

  return (
    <div className="entra flex flex-col gap-5 sm:flex-row sm:flex-wrap sm:items-center">
      <div className="flex items-center gap-4 sm:block">
        <button
          type="button"
          onClick={() => input.current?.click()}
          disabled={fotoInCorso}
          aria-label="Cambia la foto profilo"
          className="group relative -rotate-3 transition hover:rotate-0 disabled:pointer-events-none"
        >
          <Avatar
            utente={utente}
            className="h-24 w-24 rounded-3xl shadow-[4px_4px_0_0_var(--ombra)]"
            testo="text-4xl"
          />
          <span
            className={classi(
              "absolute inset-0 flex items-center justify-center rounded-3xl bg-black/55 text-xs font-bold text-white transition",
              fotoInCorso
                ? "opacity-100"
                : "opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100",
            )}
          >
            {fotoInCorso ? (
              <span className="h-6 w-6 animate-spin rounded-full border-2 border-white border-t-transparent" />
            ) : (
              "Cambia"
            )}
          </span>
        </button>
        <input
          ref={input}
          type="file"
          accept="image/jpeg,image/png,image/webp,image/gif"
          className="hidden"
          onChange={sceltaFoto}
        />
        <div className="flex flex-col gap-1 sm:mt-3 sm:flex-row sm:justify-center sm:gap-3">
          <button
            type="button"
            onClick={() => input.current?.click()}
            disabled={fotoInCorso}
            className="py-1.5 text-left text-xs font-semibold text-tenue underline underline-offset-4 hover:text-testo sm:hidden"
          >
            {utente.foto_url ? "Cambia foto" : "Aggiungi una foto"}
          </button>
          {utente.foto_url && (
            <button
              type="button"
              onClick={rimuoviFoto}
              disabled={fotoInCorso}
              className="text-left text-xs font-semibold text-tenue underline-offset-4 hover:text-giu hover:underline max-sm:py-1.5 max-sm:underline"
            >
              Togli foto
            </button>
          )}
        </div>
      </div>

      <form onSubmit={salvaNome} className="min-w-0 flex-1">
        <label
          htmlFor="nickname"
          className="mb-1.5 block text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue"
        >
          Nickname
        </label>
        <div className="flex gap-2">
          <input
            id="nickname"
            value={nome}
            onChange={(e) => {
              setNome(e.target.value);
              setSalvato(false);
            }}
            maxLength={MAX_NOME + 10}
            autoComplete="nickname"
            className="min-w-0 flex-1 rounded-full border border-linea bg-superficie-2 px-4 py-2.5 text-sm font-semibold text-testo outline-none focus:border-brand focus:ring-4 focus:ring-brand-tenue"
          />
          <button
            type="submit"
            disabled={!cambiato || !nomeValido || nomeInCorso}
            className="rounded-full border-2 border-ombra bg-brand px-4 text-sm font-bold text-su-brand shadow-[2px_2px_0_0_var(--ombra)] transition disabled:border-linea disabled:bg-superficie-2 disabled:text-spento disabled:shadow-none"
          >
            {nomeInCorso ? "…" : salvato ? "Salvato ✓" : "Salva"}
          </button>
        </div>
        <p className={classi("mt-1.5 px-4 text-[11px]", nomeValido ? "text-spento" : "text-giu")}>
          {nomeValido
            ? `${utente.email} · il nickname è quello che vedono gli altri`
            : `Da ${MIN_NOME} a ${MAX_NOME} caratteri.`}
        </p>
      </form>

      <form onSubmit={salvaUsername} className="sm:basis-full">
        <label
          htmlFor="nome-utente"
          className="mb-1.5 block text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue"
        >
          Nome utente
        </label>
        <div className="flex gap-2">
          <div className="min-w-0 flex-1">
            <CampoNomeUtente
              id="nome-utente"
              valore={username}
              attuale={utente.username}
              onCambio={(v) => {
                setUsername(v);
                setUsernameSalvato(false);
              }}
              onEsito={setEsitoNome}
            />
          </div>
          <button
            type="submit"
            disabled={!usernameCambiato || esitoNome !== "libero" || usernameInCorso}
            className="h-fit rounded-full border-2 border-ombra bg-brand px-4 py-2 text-sm font-bold text-su-brand shadow-[2px_2px_0_0_var(--ombra)] transition disabled:border-linea disabled:bg-superficie-2 disabled:text-spento disabled:shadow-none"
          >
            {usernameInCorso ? "…" : usernameSalvato ? "Salvato ✓" : "Salva"}
          </button>
        </div>
        {utente.username && (
          <Link
            href={`/u/${utente.username}`}
            className="mt-1 inline-block px-4 text-xs font-semibold text-tenue underline-offset-4 hover:text-testo hover:underline"
          >
            Vedi il tuo profilo pubblico →
          </Link>
        )}
      </form>

      {errore && (
        <div role="alert" className="sm:basis-full">
          <Avviso tono="errore">{errore}</Avviso>
        </div>
      )}
    </div>
  );
}

const VOCI_NOTIFICHE: {
  campo: keyof PreferenzeNotifiche;
  testo: string;
  spiegazione: string;
}[] = [
  {
    campo: "avvisi_prezzo",
    testo: "Avvisi di prezzo",
    spiegazione: "Quando una carta della wishlist scende sotto il tuo prezzo target.",
  },
  {
    campo: "nuovi_ribassi",
    testo: "Anche se scende ancora",
    spiegazione: "Un altro avviso se, già sotto target, cala di un altro 10%.",
  },
  {
    campo: "amicizie",
    testo: "Richieste d'amicizia",
    spiegazione: "Quando qualcuno ti chiede l'amicizia o accetta la tua richiesta.",
  },
  {
    campo: "scambi",
    testo: "Scambi",
    spiegazione: "Quando un amico ti propone uno scambio o risponde alla tua proposta.",
  },
  {
    campo: "doppioni_amici",
    testo: "Doppioni che cerchi",
    spiegazione: "Quando un amico mette tra i doppioni una carta della tua wishlist.",
  },
  {
    campo: "push",
    testo: "Sul telefono",
    spiegazione: "Notifica push sui dispositivi dove le hai attivate.",
  },
  {
    campo: "email",
    testo: "Via email",
    spiegazione: "Un riepilogo degli avvisi alla tua email.",
  },
];

const SPIEGAZIONE_PUSH: Record<StatoPush, string> = {
  attive: "Su questo dispositivo arrivano le notifiche, anche a sito chiuso.",
  spente: "Attivale per ricevere gli avvisi su questo dispositivo.",
  bloccate:
    "Le hai bloccate: riattivale dalle impostazioni del browser (icona del lucchetto accanto all'indirizzo).",
  "da-installare":
    "Su iPhone le notifiche arrivano solo all'app installata: tocca Condividi → Aggiungi a schermata Home, poi apri Doki Doki da lì.",
  "non-supportate": "Questo browser non riceve notifiche push. Gli avvisi restano qui nell'app.",
};

/** Push su questo dispositivo, notifica di prova e quali avvisi ricevere. */
function Notifiche() {
  const { dati: stato, errore: erroreCarico } = useStatoNotifiche();
  const [push, setPush] = useState<StatoPush | null>(null);
  const [inCorso, setInCorso] = useState<string | null>(null);
  const [messaggio, setMessaggio] = useState<{ tono: "errore" | "ok"; testo: string } | null>(null);

  useEffect(() => {
    let annullato = false;
    statoPush().then((s) => !annullato && setPush(s));
    return () => {
      annullato = true;
    };
  }, [stato?.n_dispositivi]);

  async function esegui(chi: string, azione: () => Promise<string | void>) {
    setInCorso(chi);
    setMessaggio(null);
    try {
      const testo = await azione();
      if (testo) setMessaggio({ tono: "ok", testo });
    } catch (e) {
      setMessaggio({
        tono: "errore",
        testo:
          e instanceof ErrorePush || e instanceof ErroreAccesso
            ? e.message
            : "Non sono riuscito, riprova.",
      });
    } finally {
      setPush(await statoPush());
      setInCorso(null);
    }
  }

  const serverSenzaPush = stato !== null && !stato.push_disponibili;
  const altri = stato ? stato.n_dispositivi - (push === "attive" ? 1 : 0) : 0;

  return (
    <Sezione titolo="Notifiche">
      <div className="relative overflow-hidden rounded-pannello border border-linea bg-superficie p-4">
        <div className="flex items-start gap-3">
          <span
            className={classi(
              "flex h-11 w-11 shrink-0 -rotate-6 items-center justify-center rounded-2xl border-2 border-ombra bg-superficie text-testo",
              push === "attive" && "animate-dondola",
            )}
          >
            <IconaCampanella className="h-5 w-5" />
          </span>
          <div className="min-w-0 flex-1">
            <div className="font-bold">
              Questo dispositivo ·{" "}
              {push === null ? "…" : push === "attive" ? "notifiche attive" : "notifiche spente"}
            </div>
            <p className="mt-0.5 text-xs leading-snug text-tenue">
              {serverSenzaPush && push !== "attive"
                ? "Le push non sono ancora configurate sul server (VAPID_PRIVATE_KEY): per ora gli avvisi arrivano qui nell'app e via email."
                : push
                  ? SPIEGAZIONE_PUSH[push]
                  : "Controllo…"}
            </p>
            {altri > 0 && (
              <p className="mt-1 text-[11px] font-semibold text-spento">
                + {altri} {altri === 1 ? "altro dispositivo" : "altri dispositivi"}
              </p>
            )}
          </div>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          {push === "spente" && !serverSenzaPush && (
            <button
              type="button"
              disabled={inCorso !== null}
              onClick={() =>
                esegui("attiva", async () => {
                  await attivaPush();
                  return "Fatto! Ti avviseremo di scambi, amicizie e carte che scendono al tuo prezzo.";
                })
              }
              className="rounded-full border-2 border-ombra bg-brand px-4 py-2 text-sm font-extrabold text-su-brand shadow-[2px_2px_0_0_var(--ombra)] transition hover:-translate-y-px disabled:text-spento"
            >
              {inCorso === "attiva" ? "Attivo…" : "Attiva le notifiche"}
            </button>
          )}
          {push === "attive" && (
            <>
              <button
                type="button"
                disabled={inCorso !== null}
                onClick={() =>
                  esegui("prova", async () => {
                    const n = await provaNotifica();
                    return n > 0
                      ? `Notifica di prova mandata a ${n} ${n === 1 ? "dispositivo" : "dispositivi"}.`
                      : "Nessun dispositivo l'ha ricevuta: prova a disattivare e riattivare.";
                  })
                }
                className="rounded-full border-2 border-ombra bg-superficie px-4 py-2 text-sm font-bold text-testo shadow-[2px_2px_0_0_var(--ombra)] transition hover:-translate-y-px disabled:text-spento"
              >
                {inCorso === "prova" ? "Mando…" : "Manda una prova"}
              </button>
              <button
                type="button"
                disabled={inCorso !== null}
                onClick={() => esegui("disattiva", disattivaPush)}
                className="rounded-full px-3 py-2 text-sm font-semibold underline-offset-4 hover:underline disabled:text-spento"
              >
                Disattiva qui
              </button>
            </>
          )}
        </div>
      </div>

      {stato && (
        <div className="mt-3 divide-y divide-linea rounded-pannello border border-linea bg-superficie">
          {VOCI_NOTIFICHE.map((voce) => {
            const spenta = voce.campo === "nuovi_ribassi" && !stato.avvisi_prezzo;
            return (
              <div
                key={voce.campo}
                className={classi("flex items-center gap-4 px-4 py-3.5", spenta && "opacity-50")}
              >
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-semibold">{voce.testo}</div>
                  <div className="text-[11px] text-spento">{voce.spiegazione}</div>
                </div>
                <Interruttore
                  etichetta={voce.testo}
                  acceso={stato[voce.campo]}
                  disabled={inCorso !== null || spenta}
                  onCambio={(valore) =>
                    esegui(voce.campo, async () => {
                      const { avvisi_prezzo, nuovi_ribassi, push, email } = stato;
                      const { amicizie, scambi, doppioni_amici } = stato;
                      await salvaPreferenze({
                        avvisi_prezzo,
                        nuovi_ribassi,
                        push,
                        email,
                        amicizie,
                        scambi,
                        doppioni_amici,
                        [voce.campo]: valore,
                      });
                    })
                  }
                />
              </div>
            );
          })}
        </div>
      )}
      <p className="mt-2 text-[11px] text-spento">
        I prezzi si aggiornano una volta al giorno: gli avvisi partono subito dopo, di notte.
      </p>
      {(messaggio || erroreCarico) && (
        <div className="mt-2" role="status">
          <Avviso tono={messaggio?.tono === "ok" ? "neutro" : "errore"}>
            {messaggio?.testo ?? erroreCarico}
          </Avviso>
        </div>
      )}
    </Sezione>
  );
}

/** Scarica tutti i dati ed elimina l'account: i diritti di accesso e di cancellazione (GDPR). */
function IMieiDati() {
  const router = useRouter();
  const [inCorso, setInCorso] = useState<"scarica" | "elimina" | null>(null);
  const [chiede, setChiede] = useState(false);
  const [password, setPassword] = useState("");
  const [messaggio, setMessaggio] = useState<{ tono: "ok" | "errore"; testo: string } | null>(null);

  async function scarica() {
    setInCorso("scarica");
    setMessaggio(null);
    try {
      const testo = await leggiIMieiDati();
      const url = URL.createObjectURL(new Blob([testo], { type: "application/json" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = "doki-doki-i-miei-dati.json";
      link.click();
      URL.revokeObjectURL(url);
      setMessaggio({ tono: "ok", testo: "Fatto: il file è nei tuoi download." });
    } catch (e) {
      setMessaggio({
        tono: "errore",
        testo: e instanceof ErroreAccesso ? e.message : "Non ci sono riuscito, riprova.",
      });
    } finally {
      setInCorso(null);
    }
  }

  async function elimina(evento: FormEvent) {
    evento.preventDefault();
    setInCorso("elimina");
    setMessaggio(null);
    try {
      await eliminaAccount(password);
      router.push("/");
    } catch (e) {
      setMessaggio({
        tono: "errore",
        testo: e instanceof ErroreAccesso ? e.message : "Non ci sono riuscito, riprova.",
      });
      setInCorso(null);
    }
  }

  return (
    <Sezione titolo="I tuoi dati">
      <div className="space-y-3 rounded-pannello border border-linea bg-superficie p-4">
        <p className="text-xs text-tenue">
          Puoi scaricare tutto quello che Doki Doki sa di te, oppure eliminare l&apos;account con
          tutti i dati. Leggi come li trattiamo nell&apos;
          <Link href="/privacy" className="font-semibold text-testo underline">
            informativa privacy
          </Link>
          .
        </p>
        <button
          type="button"
          onClick={scarica}
          disabled={inCorso !== null}
          className="w-full rounded-2xl border border-linea py-3 text-sm font-bold text-testo transition hover:bg-superficie-2 disabled:opacity-60"
        >
          {inCorso === "scarica" ? "Preparo il file…" : "Scarica i miei dati"}
        </button>
        {!chiede ? (
          <button
            type="button"
            onClick={() => setChiede(true)}
            className="w-full rounded-2xl border border-linea py-3 text-sm font-bold text-giu transition hover:bg-giu-tenue"
          >
            Elimina il mio account
          </button>
        ) : (
          <form onSubmit={elimina} className="space-y-2.5 rounded-2xl border border-giu p-3">
            <p className="text-xs text-testo">
              Si cancellano subito e per sempre collezione, wishlist, amici, scambi e notifiche. Non
              si può tornare indietro. Scrivi la password per confermare.
            </p>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              aria-label="Password per confermare"
              placeholder="La tua password"
              className="w-full rounded-xl border border-linea bg-superficie-2 px-3.5 py-2.5 text-sm outline-none focus:border-brand"
            />
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => {
                  setChiede(false);
                  setPassword("");
                  setMessaggio(null);
                }}
                className="flex-1 rounded-xl border border-linea py-2.5 text-sm font-bold text-tenue hover:bg-superficie-2"
              >
                Annulla
              </button>
              <button
                type="submit"
                disabled={inCorso !== null || !password}
                className="flex-1 rounded-xl bg-giu py-2.5 text-sm font-extrabold text-white disabled:opacity-60"
              >
                {inCorso === "elimina" ? "Elimino…" : "Elimina per sempre"}
              </button>
            </div>
          </form>
        )}
        {messaggio && (
          <div role="status">
            <Avviso tono={messaggio.tono === "ok" ? "neutro" : "errore"}>{messaggio.testo}</Avviso>
          </div>
        )}
        <div className="flex flex-wrap gap-x-4 gap-y-1 pt-1 text-[11px] font-semibold text-spento">
          <Link href="/privacy" className="hover:text-testo hover:underline">
            Informativa privacy
          </Link>
          <Link href="/termini" className="hover:text-testo hover:underline">
            Termini d&apos;uso
          </Link>
          <Link href="/note-legali" className="hover:text-testo hover:underline">
            Marchi e note legali
          </Link>
        </div>
      </div>
    </Sezione>
  );
}

function Impostazioni() {
  const router = useRouter();
  const { utente } = useSessione();
  const { tema, valuta, dataCambi, impostaTema, impostaValuta } = usePreferenze();
  const [inCorso, setInCorso] = useState<keyof Privacy | null>(null);
  const [errore, setErrore] = useState<string | null>(null);

  // Arrivando da un link come /profilo#notifiche la sezione compare solo dopo la sessione,
  // quando il browser ha già provato (a vuoto) a scorrere fin lì: lo si rifà adesso.
  const pronto = utente !== null;
  useEffect(() => {
    if (!pronto) return;
    const sezione = decodeURIComponent(window.location.hash.slice(1));
    if (sezione) document.getElementById(sezione)?.scrollIntoView();
  }, [pronto]);

  if (!utente) return null;

  async function cambiaPrivacy(campo: keyof Privacy, valore: Livello) {
    if (!utente) return;
    setInCorso(campo);
    setErrore(null);
    try {
      await aggiornaPrivacy({ ...utente.privacy, [campo]: valore });
    } catch (e) {
      setErrore(e instanceof ErroreAccesso ? e.message : "Non sono riuscito a salvare, riprova.");
    } finally {
      setInCorso(null);
    }
  }

  return (
    <div className="space-y-7">
      <Identita utente={utente} />

      <div className="entra" style={ordine(1)}>
        <Sezione titolo="Tema">
          <div className="grid grid-cols-3 gap-1 rounded-full bg-superficie-2 p-1">
            {TEMI.map((t) => (
              <button
                key={t.valore}
                type="button"
                aria-pressed={tema === t.valore}
                onClick={() => impostaTema(t.valore)}
                className={classi(
                  "rounded-full py-2 text-sm font-bold transition pointer-coarse:py-2.5",
                  tema === t.valore ? "bg-brand text-su-brand" : "text-tenue hover:text-testo",
                )}
              >
                {t.testo}
              </button>
            ))}
          </div>
        </Sezione>
      </div>

      <div className="entra" style={ordine(2)}>
        <Sezione titolo="Valuta dei prezzi">
          <div className="flex flex-wrap gap-2">
            {VALUTE.map((v) => (
              <button
                key={v.codice}
                type="button"
                aria-pressed={valuta === v.codice}
                onClick={() => impostaValuta(v.codice)}
                title={v.nome}
                className={classi(
                  "rounded-full border-2 px-3.5 py-1.5 font-mono text-xs font-bold transition pointer-coarse:px-4 pointer-coarse:py-2.5",
                  valuta === v.codice
                    ? "-rotate-2 border-brand bg-brand text-su-brand"
                    : "border-linea text-tenue hover:border-tenue hover:text-testo",
                )}
              >
                {v.simbolo} {v.codice}
              </button>
            ))}
          </div>
          <p className="mt-2 text-[11px] text-spento">
            {valuta === "EUR"
              ? "I prezzi arrivano in euro da CardTrader e Vinted."
              : dataCambi
                ? `Convertiti dall'euro con il cambio BCE del ${dataCambi}.`
                : "Convertiti dall'euro con un cambio indicativo (BCE non raggiungibile)."}
          </p>
        </Sezione>
      </div>

      <div className="entra" style={ordine(3)}>
        <Notifiche />
      </div>

      <div className="entra" style={ordine(4)}>
        <Sezione titolo="Privacy">
          <ElencoPrivacy
            privacy={utente.privacy}
            disabled={inCorso !== null}
            onCambio={cambiaPrivacy}
          />
          <p className="mt-2 text-[11px] text-spento">
            Tutto è &quot;solo io&quot; finché non lo cambi, anche per i tuoi amici. L&apos;email
            non si vede mai.
          </p>
          {utente.username && (
            <div className="mt-3 flex flex-wrap gap-2">
              <Link
                href={`/u/${utente.username}?come=amici`}
                className="rounded-full border border-linea px-3.5 py-1.5 text-xs font-bold text-tenue transition hover:bg-superficie-2 hover:text-testo"
              >
                Come ti vedono gli amici
              </Link>
              <Link
                href={`/u/${utente.username}?come=tutti`}
                className="rounded-full border border-linea px-3.5 py-1.5 text-xs font-bold text-tenue transition hover:bg-superficie-2 hover:text-testo"
              >
                Come ti vedono tutti
              </Link>
            </div>
          )}
          {errore && (
            <div className="mt-2">
              <Avviso tono="errore">{errore}</Avviso>
            </div>
          )}
        </Sezione>
      </div>

      <div className="entra" style={ordine(5)}>
        <IMieiDati />
      </div>

      <div className="entra space-y-3" style={ordine(6)}>
        <Link
          href="/benvenuto"
          className="block rounded-2xl border border-linea px-4 py-3 text-sm text-tenue transition hover:bg-superficie-2 hover:text-testo"
        >
          Giochi e lingue preferite →
        </Link>
        <button
          type="button"
          onClick={() => {
            esci();
            router.push("/");
          }}
          className="w-full rounded-2xl border border-linea py-3.5 text-sm font-bold text-giu transition hover:bg-giu-tenue"
        >
          Esci
        </button>
      </div>
    </div>
  );
}

export default function PaginaProfilo() {
  return (
    <main className="mx-auto w-full max-w-xl">
      <TestaPagina indietro="/" titolo="Profilo e impostazioni" />
      <SoloConAccesso prossima="/profilo">
        <Impostazioni />
      </SoloConAccesso>
    </main>
  );
}
