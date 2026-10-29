"use client";

// Primo avvio: tre passi brevi (gioco, lingue, privacy), poi la dashboard.

import { useRouter } from "next/navigation";
import { type ReactNode, useEffect, useState } from "react";
import { ColonnaModulo, PulsanteModulo } from "@/components/accesso";
import { CampoNomeUtente, type Esito, pulisciNomeUtente } from "@/components/CampoNomeUtente";
import { Avviso, Segnaposto, classi } from "@/components/ui";
import { type GiocoConConteggio } from "@/lib/api";
import {
  ErroreAccesso,
  type Privacy,
  type Profilo,
  completaPrimoAvvio,
  impostaNomeUtente,
  useSessione,
} from "@/lib/sessione";
import { useDati } from "@/lib/useDati";

// Giochi non ancora nel catalogo: si vedono per far capire dove va l'app, ma non si scelgono.
const IN_ARRIVO = ["Pokémon", "Disney Lorcana", "Dragon Ball"];

// Le lingue in cui One Piece Card Game esiste (giochi.yaml nel backend): non c'è l'italiano.
const LINGUE = [
  { codice: "ja", nome: "Giapponese" },
  { codice: "en", nome: "Inglese" },
  { codice: "fr", nome: "Francese" },
  { codice: "zh", nome: "Cinese" },
  { codice: "ko", nome: "Coreano" },
];

const VOCI_PRIVACY: { chiave: keyof Privacy; titolo: string; spiegazione: string }[] = [
  {
    chiave: "valore_totale_visibile",
    titolo: "Valore totale visibile",
    spiegazione: "Gli altri vedono quanto vale la tua collezione.",
  },
  {
    chiave: "portafoglio_visibile",
    titolo: "Carte visibili",
    spiegazione: "Gli altri vedono quali carte hai (utile in fiera per gli scambi).",
  },
  {
    chiave: "acquisti_visibili",
    titolo: "Prezzi d'acquisto visibili",
    spiegazione: "Gli altri vedono quanto hai pagato ogni carta.",
  },
];

const PASSI = ["Nome", "Gioco", "Lingue", "Privacy"];

function Interruttore({
  acceso,
  onCambio,
  etichetta,
}: {
  acceso: boolean;
  onCambio: (v: boolean) => void;
  etichetta: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={acceso}
      aria-label={etichetta}
      onClick={() => onCambio(!acceso)}
      className={classi(
        "flex h-7 w-12 shrink-0 items-center rounded-full p-1 transition-colors",
        acceso ? "justify-end bg-brand" : "justify-start bg-superficie-3",
      )}
    >
      <span
        className={classi("h-5 w-5 rounded-full transition", acceso ? "bg-su-brand" : "bg-spento")}
      />
    </button>
  );
}

function Scelta({
  scelta,
  onClick,
  disabilitata,
  children,
}: {
  scelta: boolean;
  onClick?: () => void;
  disabilitata?: boolean;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={scelta}
      disabled={disabilitata}
      onClick={onClick}
      className={classi(
        "relative rounded-2xl border-2 p-4 text-left transition",
        scelta
          ? "-rotate-1 border-brand bg-brand-tenue"
          : "border-linea bg-superficie hover:border-tenue",
        disabilitata && "cursor-not-allowed opacity-50 hover:border-linea",
      )}
    >
      {scelta && (
        <span className="absolute right-3 top-3 flex h-6 w-6 items-center justify-center rounded-full bg-brand text-xs font-black text-su-brand">
          ✓
        </span>
      )}
      {children}
    </button>
  );
}

export default function PaginaBenvenuto() {
  const router = useRouter();
  const { fase, utente } = useSessione();

  // Senza accesso il primo avvio non ha senso: si passa dal login e poi si torna qui.
  useEffect(() => {
    if (fase === "ospite") router.replace("/accedi?prossima=/benvenuto");
  }, [fase, router]);

  if (fase !== "utente" || !utente) {
    return (
      <main className="flex min-h-screen items-center justify-center p-6">
        <Segnaposto className="h-96 w-full max-w-md" />
      </main>
    );
  }
  return <Passi utente={utente} />;
}

/** I tre passi. Parte dalle scelte già salvate, così si può anche rifare il primo avvio. */
function Passi({ utente }: { utente: Profilo }) {
  const router = useRouter();
  const giochi = useDati<GiocoConConteggio[]>("/api/giochi");
  const [passo, setPasso] = useState(0);
  const [sceltiGiochi, setSceltiGiochi] = useState<string[] | null>(
    utente.giochi.length > 0 ? utente.giochi : null,
  );
  const [lingue, setLingue] = useState<string[]>(utente.lingue.length > 0 ? utente.lingue : ["ja"]);
  const [privacy, setPrivacy] = useState<Privacy>(utente.privacy);
  const [username, setUsername] = useState(utente.username ?? "");
  const [esitoNome, setEsitoNome] = useState<Esito>("vuoto");
  const [inCorso, setInCorso] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);

  // Finché l'utente non tocca niente è scelto il primo gioco del catalogo (oggi l'unico).
  const giochiScelti = sceltiGiochi ?? (giochi.dati?.[0] ? [giochi.dati[0].codice] : []);

  function alterna<T>(lista: T[], valore: T): T[] {
    return lista.includes(valore) ? lista.filter((v) => v !== valore) : [...lista, valore];
  }

  async function concludi() {
    setInCorso(true);
    setErrore(null);
    try {
      const nomeScelto = pulisciNomeUtente(username);
      if (nomeScelto !== utente.username) await impostaNomeUtente(nomeScelto);
      await completaPrimoAvvio({ giochi: giochiScelti, lingue, privacy });
      router.replace("/");
    } catch (e) {
      setErrore(e instanceof ErroreAccesso ? e.message : "Qualcosa è andato storto, riprova.");
      setInCorso(false);
    }
  }

  const nome = utente.nome ?? utente.email.split("@")[0];
  const puoiAndareAvanti =
    passo === 0 ? esitoNome === "libero" : passo !== 1 || giochiScelti.length > 0;

  return (
    <ColonnaModulo
      sopra={
        <div className="flex items-center justify-between gap-4">
          <span className="font-pennarello text-xl text-rosa">ciao {nome}!</span>
          <ol className="flex items-center gap-1.5" aria-label="Passi del primo avvio">
            {PASSI.map((p, i) => (
              <li
                key={p}
                aria-current={i === passo ? "step" : undefined}
                className={classi(
                  "h-1.5 rounded-full transition-all duration-300",
                  i === passo
                    ? "w-8 bg-brand"
                    : i < passo
                      ? "w-4 bg-brand/50"
                      : "w-4 bg-superficie-3",
                )}
              >
                <span className="sr-only">{p}</span>
              </li>
            ))}
          </ol>
        </div>
      }
      titolo={
        ["Come ti chiami?", "Cosa collezioni?", "Che lingue compri?", "Chi può vedere cosa?"][passo]
      }
      sotto={
        [
          "Scegli il tuo nome utente: serve per trovarti e per il link al tuo profilo.",
          "Ti mostriamo prima le carte di questi giochi.",
          "Le usiamo per mettere in cima i prezzi giusti. Puoi sceglierne più di una.",
          "Di partenza è tutto privato. Puoi cambiare idea quando vuoi dal profilo.",
        ][passo]
      }
    >
      {/* La chiave fa ripartire l'animazione d'ingresso a ogni passo. */}
      <div key={passo} className="entra">
        {passo === 0 && (
          <div>
            <label htmlFor="nome-utente" className="sr-only">
              Nome utente
            </label>
            <CampoNomeUtente
              id="nome-utente"
              valore={username}
              attuale={utente.username}
              onCambio={setUsername}
              onEsito={setEsitoNome}
            />
          </div>
        )}

        {passo === 1 && (
          <div className="grid grid-cols-2 gap-3">
            {giochi.caricamento && [0, 1].map((i) => <Segnaposto key={i} className="h-28" />)}
            {giochi.errore && (
              <div className="col-span-2">
                <Avviso tono="errore">Non riesco a leggere i giochi: il backend è acceso?</Avviso>
              </div>
            )}
            {giochi.dati?.map((g) => (
              <Scelta
                key={g.codice}
                scelta={giochiScelti.includes(g.codice)}
                onClick={() => setSceltiGiochi(alterna(giochiScelti, g.codice))}
              >
                <div className="titolo pr-6 text-2xl uppercase">{g.nome}</div>
                <div className="mt-2 text-xs text-tenue">
                  {g.n_carte.toLocaleString("it-IT")} carte
                </div>
              </Scelta>
            ))}
            {IN_ARRIVO.map((nomeGioco) => (
              <Scelta key={nomeGioco} scelta={false} disabilitata>
                <div className="titolo text-2xl uppercase">{nomeGioco}</div>
                <div className="mt-2 text-xs text-tenue">presto</div>
              </Scelta>
            ))}
          </div>
        )}

        {passo === 2 && (
          <div className="flex flex-wrap gap-2">
            {LINGUE.map((l) => {
              const scelta = lingue.includes(l.codice);
              return (
                <button
                  key={l.codice}
                  type="button"
                  aria-pressed={scelta}
                  onClick={() => setLingue(alterna(lingue, l.codice))}
                  className={classi(
                    "flex items-center gap-2 rounded-full border-2 px-4 py-2 text-sm font-bold transition",
                    scelta
                      ? "-rotate-1 border-brand bg-brand text-su-brand"
                      : "border-linea text-tenue hover:border-tenue hover:text-testo",
                  )}
                >
                  <span className="font-mono text-xs">{l.codice.toUpperCase()}</span>
                  {l.nome}
                </button>
              );
            })}
          </div>
        )}

        {passo === 3 && (
          <div className="divide-y divide-linea rounded-pannello border border-linea bg-superficie">
            {VOCI_PRIVACY.map((v) => (
              <div key={v.chiave} className="flex items-center justify-between gap-4 p-4">
                <div>
                  <div className="text-sm font-bold">{v.titolo}</div>
                  <div className="mt-0.5 text-xs text-tenue">{v.spiegazione}</div>
                </div>
                <Interruttore
                  acceso={privacy[v.chiave]}
                  etichetta={v.titolo}
                  onCambio={(acceso) => setPrivacy((p) => ({ ...p, [v.chiave]: acceso }))}
                />
              </div>
            ))}
          </div>
        )}
      </div>

      {errore && (
        <div role="alert" className="mt-4">
          <Avviso tono="errore">{errore}</Avviso>
        </div>
      )}

      <div className="mt-8 flex items-center gap-3">
        {passo > 0 && (
          <button
            type="button"
            onClick={() => setPasso((p) => p - 1)}
            className="rounded-full px-5 py-3.5 text-sm font-bold text-tenue transition hover:bg-superficie-2 hover:text-testo"
          >
            Indietro
          </button>
        )}
        <div className="flex-1">
          {passo < PASSI.length - 1 ? (
            <button
              type="button"
              disabled={!puoiAndareAvanti}
              onClick={() => setPasso((p) => p + 1)}
              className="w-full rounded-full border-2 border-ombra bg-brand py-3.5 text-sm font-bold text-su-brand shadow-[3px_3px_0_0_var(--ombra)] transition hover:-translate-y-px disabled:pointer-events-none disabled:opacity-50"
            >
              Avanti
            </button>
          ) : (
            <PulsanteModulo
              inCorso={inCorso}
              testoInCorso="Salvataggio…"
              onClick={concludi}
              type="button"
            >
              Entra nella tua collezione
            </PulsanteModulo>
          )}
        </div>
      </div>
      {passo === 1 && !puoiAndareAvanti && !giochi.caricamento && (
        <p className="mt-3 text-center text-xs text-spento">Scegli almeno un gioco.</p>
      )}
    </ColonnaModulo>
  );
}
