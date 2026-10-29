"use client";

// Profilo pubblico di un collezionista (/u/redeipirati): solo ciò che ha scelto di mostrare a chi
// guarda (solo lui, gli amici o tutti). Il controllo vero è nel backend: ogni elenco è una
// richiesta a parte che risponde 403 se non è visibile. Chi guarda il proprio profilo può vedere
// l'anteprima "come mi vedono gli amici / tutti", che passa dalle stesse regole degli altri.
// L'email non arriva nemmeno al browser.

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { type ReactNode, Suspense, useEffect, useState } from "react";
import { BottoneAggiungiAmico, FotoPersona } from "@/components/amici";
import { ImmagineArticolo } from "@/components/articolo";
import {
  CollezioneAmico,
  type RigaCollezione,
  SegniCarta,
  SezionePrivata,
} from "@/components/collezione-amico";
import { ConfrontoAmico } from "@/components/confronti";
import { SezioneScambio } from "@/components/scambi";
import { TestaPagina, ordine } from "@/components/portafoglio";
import { Adesivo, Avviso, Pannello, Segnaposto, classi } from "@/components/ui";
import {
  type StatoAmicizia,
  accettaRichiesta,
  annullaRichiesta,
  bloccaUtente,
  rifiutaRichiesta,
  togliAmico,
  useIncroci,
} from "@/lib/amici";
import { type GiocoConConteggio, etichettaLingua } from "@/lib/api";
import { useSoldi } from "@/lib/preferenze";
import { ErroreAccesso, chiama, useSessione } from "@/lib/sessione";
import { useDati } from "@/lib/useDati";

type Occhio = "io" | "amici" | "tutti";

type ProfiloPubblico = {
  id: number;
  username: string;
  nome: string | null;
  foto_url: string | null;
  collezionista_dal: string;
  giochi: string[];
  valore_totale: string | null;
  n_carte: number | null;
  sezioni: {
    valore_totale: boolean;
    portafoglio: boolean;
    wishlist: boolean;
    doppioni: boolean;
    attivita: boolean;
  };
  amicizia: StatoAmicizia;
  e_il_mio: boolean;
  come: Occhio;
};

type Portafoglio = {
  righe: RigaCollezione[];
  prezzi_visibili: boolean;
  valori_visibili: boolean;
};
type CartaLista = {
  carta_id: number;
  codice: string;
  nome: string;
  immagine_url: string | null;
  tipo?: string;
  lingua: string | null;
  condizione: string | null;
  grading?: string | null;
  copie?: number;
};
type Attivita = { codice: string; nome: string; immagine_url: string | null; quando: string };

type Stato<T> = { chiave: string; dati: T | null; errore: string | null };

/** Una richiesta al backend con chiave: si rilegge quando cambia la chiave (utente, occhio...). */
function useRisorsa<T>(percorso: string | null, chiave: string) {
  const [stato, setStato] = useState<Stato<T> | null>(null);
  useEffect(() => {
    if (percorso === null) return;
    let annullato = false;
    chiama<T>(percorso)
      .then((dati) => !annullato && setStato({ chiave, dati, errore: null }))
      .catch((e: unknown) => {
        if (annullato) return;
        setStato({
          chiave,
          dati: null,
          errore:
            e instanceof ErroreAccesso && e.stato === 404
              ? "Non esiste nessun collezionista con questo nome utente."
              : e instanceof ErroreAccesso && e.stato === 403
                ? "Questa parte è privata."
                : "Non riesco a caricare: controlla la connessione e riprova.",
        });
      });
    return () => {
      annullato = true;
    };
  }, [percorso, chiave]);
  const pronto = percorso !== null && stato?.chiave === chiave;
  return {
    dati: pronto ? stato.dati : null,
    errore: pronto ? stato.errore : null,
    caricamento: percorso !== null && !pronto,
  };
}

/** "ottobre 2026" */
const dal = (data: string) =>
  new Date(data).toLocaleDateString("it-IT", { month: "long", year: "numeric" });

const OCCHI: { valore: Occhio; testo: string }[] = [
  { valore: "io", testo: "Io" },
  { valore: "amici", testo: "Amici" },
  { valore: "tutti", testo: "Tutti" },
];

function Miniatura({
  riga,
}: {
  riga: {
    tipo?: string;
    grading?: string | null;
    immagine_url: string | null;
    nome: string;
    codice: string;
  };
}) {
  return (
    <ImmagineArticolo
      tipo={riga.tipo ?? "carta"}
      grading={riga.grading ?? null}
      src={riga.immagine_url}
      alt={riga.nome}
      nome={riga.nome}
      codice={riga.codice}
      classeCarta=""
      classeProdotto=""
      className={riga.grading ? "w-9 shrink-0" : "h-12 w-9 shrink-0"}
    />
  );
}

function Voce({ riga, extra, segni }: { riga: CartaLista; extra?: ReactNode; segni?: ReactNode }) {
  const dettaglio =
    riga.grading ?? (riga.tipo && riga.tipo !== "carta" ? riga.tipo : riga.condizione);
  return (
    <li className="flex items-center gap-3 py-2">
      <Miniatura riga={riga} />
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-bold">{riga.nome}</div>
        <div className="font-mono text-[11px] text-tenue">
          {riga.codice}
          {riga.lingua && ` · ${etichettaLingua(riga.lingua)}`}
          {dettaglio && ` · ${dettaglio}`}
        </div>
        {segni && <div className="mt-1">{segni}</div>}
      </div>
      {extra}
    </li>
  );
}

function ElencoCaricato<T>({
  percorso,
  chiave,
  vuoto,
  render,
}: {
  percorso: string;
  chiave: string;
  vuoto: string;
  render: (dati: T) => ReactNode[];
}) {
  const { dati, errore, caricamento } = useRisorsa<T>(percorso, chiave);
  if (caricamento) return <Segnaposto className="h-20" />;
  if (errore) return <Avviso tono="errore">{errore}</Avviso>;
  const righe = dati ? render(dati) : [];
  if (righe.length === 0) return <p className="text-sm text-tenue">{vuoto}</p>;
  return <ul className="divide-y divide-linea">{righe}</ul>;
}

const PICCOLO =
  "rounded-full border border-linea px-3.5 py-1.5 text-xs font-bold text-tenue transition hover:bg-superficie-2 hover:text-testo disabled:opacity-60";

function Azioni({ profilo, onCambio }: { profilo: ProfiloPubblico; onCambio: () => void }) {
  const [inCorso, setInCorso] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);
  const { stato, richiesta_id: richiesta } = profilo.amicizia;

  async function esegui(azione: () => Promise<unknown>) {
    setInCorso(true);
    setErrore(null);
    try {
      await azione();
      onCambio();
    } catch (e) {
      setErrore(e instanceof ErroreAccesso ? e.message : "Non ci sono riuscito, riprova.");
    } finally {
      setInCorso(false);
    }
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        {(stato === "nessuno" || stato === "rifiutata") && (
          <BottoneAggiungiAmico username={profilo.username} />
        )}
        {stato === "richiesta_inviata" && richiesta !== null && (
          <button
            type="button"
            disabled={inCorso}
            className={PICCOLO}
            onClick={() => esegui(() => annullaRichiesta(richiesta))}
          >
            Richiesta mandata · Annulla
          </button>
        )}
        {stato === "richiesta_ricevuta" && richiesta !== null && (
          <>
            <button
              type="button"
              disabled={inCorso}
              onClick={() => esegui(() => accettaRichiesta(richiesta))}
              className="rounded-full border-2 border-ombra bg-brand px-4 py-2 text-sm font-extrabold text-su-brand shadow-[2px_2px_0_0_var(--ombra)] disabled:opacity-60"
            >
              Accetta l&apos;amicizia
            </button>
            <button
              type="button"
              disabled={inCorso}
              className={PICCOLO}
              onClick={() => esegui(() => rifiutaRichiesta(richiesta))}
            >
              Rifiuta
            </button>
          </>
        )}
        {stato === "amici" && (
          <>
            <span className="text-sm font-bold text-su">Siete amici ✓</span>
            <button
              type="button"
              disabled={inCorso}
              className={PICCOLO}
              onClick={() => {
                if (window.confirm("Toglierlo dagli amici?")) esegui(() => togliAmico(profilo.id));
              }}
            >
              Togli
            </button>
          </>
        )}
        <button
          type="button"
          disabled={inCorso}
          className={classi(PICCOLO, "hover:text-giu")}
          onClick={() => {
            if (
              window.confirm(
                "Bloccarlo? Non potrà più chiederti l'amicizia né vedere il tuo profilo.",
              )
            )
              esegui(() => bloccaUtente(profilo.username));
          }}
        >
          Blocca
        </button>
      </div>
      {errore && <Avviso tono="errore">{errore}</Avviso>}
    </div>
  );
}

function Contenuto() {
  const { nomeutente } = useParams<{ nomeutente: string }>();
  const richiesto = useSearchParams().get("come");
  const { fase, utente } = useSessione();
  const soldi = useSoldi();
  const giochi = useDati<GiocoConConteggio[]>("/api/giochi");
  const [anteprima, setAnteprima] = useState<Occhio>(
    richiesto === "amici" || richiesto === "tutti" ? richiesto : "io",
  );
  const [giro, setGiro] = useState(0);

  const nome = decodeURIComponent(nomeutente);
  const base = `/api/profili/${encodeURIComponent(nome)}`;
  const query = anteprima === "io" ? "" : `?come=${anteprima}`;
  // La chiave cambia con chi guarda e con l'occhio scelto: i dati si rileggono, mai mischiati.
  const chiave = `${utente?.id ?? "ospite"}:${anteprima}:${giro}`;
  const inVerifica = fase === "verifica";
  const {
    dati: profilo,
    errore,
    caricamento,
  } = useRisorsa<ProfiloPubblico>(inVerifica ? null : `${base}${query}`, chiave);

  const nomiGiochi = new Map((giochi.dati ?? []).map((g) => [g.codice, g.nome]));
  const sez = profilo?.sezioni;
  const sezione = (cosa: string) => `${base}/${cosa}${query}`;
  const portafoglio = useRisorsa<Portafoglio>(
    sez?.portafoglio ? sezione("portafoglio") : null,
    chiave,
  );
  const doppioni = useRisorsa<CartaLista[]>(sez?.doppioni ? sezione("doppioni") : null, chiave);
  // I segni ("ce l'hai anche tu", "la cerchi") hanno senso solo guardando un altro.
  const mieCarte = useIncroci();
  const segni = profilo && !profilo.e_il_mio ? mieCarte : null;
  const suoiDoppioni = doppioni.dati ? new Set(doppioni.dati.map((d) => d.carta_id)) : null;
  const chi = profilo ? (profilo.nome ?? profilo.username) : "";
  const privatoPerAltri = profilo !== null && !(profilo.e_il_mio && anteprima === "io");

  return (
    <main className="mx-auto w-full max-w-3xl">
      <TestaPagina indietro={utente ? "/amici" : "/"} titolo="Profilo collezionista" />
      {(caricamento || inVerifica) && <Segnaposto className="h-72" />}
      {errore && <Avviso tono="errore">{errore}</Avviso>}
      {profilo && (
        <div className="space-y-4">
          {profilo.e_il_mio && (
            <div className="entra flex flex-wrap items-center gap-2 rounded-2xl border border-linea bg-superficie p-2">
              <span className="px-2 text-xs font-semibold text-tenue">Come ti vede:</span>
              <div className="grid grid-cols-3 gap-0.5 rounded-full bg-superficie-2 p-0.5">
                {OCCHI.map((o) => (
                  <button
                    key={o.valore}
                    type="button"
                    aria-pressed={anteprima === o.valore}
                    onClick={() => setAnteprima(o.valore)}
                    className={classi(
                      "rounded-full px-3 py-1.5 text-xs font-bold transition",
                      anteprima === o.valore
                        ? "bg-brand text-su-brand"
                        : "text-tenue hover:text-testo",
                    )}
                  >
                    {o.testo}
                  </button>
                ))}
              </div>
              <Link
                href="/profilo#privacy"
                className="ml-auto px-2 text-xs font-semibold underline underline-offset-4"
              >
                Cambia
              </Link>
            </div>
          )}

          <Pannello className="entra quadretti flex items-center gap-5">
            <FotoPersona
              persona={profilo}
              className="h-24 w-24 shrink-0 -rotate-3 rounded-3xl text-4xl shadow-[4px_4px_0_0_var(--ombra)]"
            />
            <div className="min-w-0">
              <h1 className="titolo truncate text-3xl">{profilo.nome ?? profilo.username}</h1>
              <div className="truncate font-mono text-sm text-tenue">@{profilo.username}</div>
              <div className="mt-2 text-xs text-tenue">
                Colleziona da {dal(profilo.collezionista_dal)}
              </div>
              {profilo.e_il_mio && (
                <div className="mt-2">
                  <Adesivo tono="brand">
                    {anteprima === "io" ? "Il tuo profilo" : `Visto da: ${anteprima}`}
                  </Adesivo>
                </div>
              )}
            </div>
          </Pannello>

          {fase === "utente" && !profilo.e_il_mio && (
            <div className="entra" style={ordine(1)}>
              <Azioni profilo={profilo} onCambio={() => setGiro((g) => g + 1)} />
            </div>
          )}
          {fase === "utente" && !profilo.e_il_mio && profilo.amicizia.stato === "amici" && (
            <div className="entra" style={ordine(1)}>
              <SezioneScambio username={profilo.username} nome={chi} />
            </div>
          )}
          {fase === "ospite" && (
            <div
              className="entra flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-linea bg-superficie p-4"
              style={ordine(1)}
            >
              <p className="text-sm text-tenue">Crea un account per aggiungerlo agli amici.</p>
              <Link
                href={`/registrati?prossima=${encodeURIComponent(`/u/${profilo.username}`)}`}
                className="rounded-full border-2 border-ombra bg-brand px-4 py-2 text-sm font-bold text-su-brand shadow-[2px_2px_0_0_var(--ombra)]"
              >
                Crea l&apos;account
              </Link>
            </div>
          )}

          <Pannello titolo="Giochi che segue" className="entra" style={ordine(1)}>
            {profilo.giochi.length === 0 ? (
              <p className="text-sm text-tenue">Non ha ancora scelto nessun gioco.</p>
            ) : (
              <ul className="flex flex-wrap gap-2">
                {profilo.giochi.map((codice) => (
                  <li
                    key={codice}
                    className="rounded-full border-2 border-brand bg-brand-tenue px-3.5 py-1.5 text-sm font-bold"
                  >
                    {nomiGiochi.get(codice) ?? codice}
                  </li>
                ))}
              </ul>
            )}
          </Pannello>

          {(profilo.valore_totale !== null || profilo.n_carte !== null) && (
            <div className="entra grid grid-cols-2 gap-4" style={ordine(2)}>
              {profilo.valore_totale !== null && (
                <Pannello titolo="Valore">
                  <div className="cifre titolo text-3xl">
                    {soldi(Number(profilo.valore_totale))}
                  </div>
                </Pannello>
              )}
              {profilo.n_carte !== null && (
                <Pannello titolo="Carte">
                  <div className="cifre titolo text-3xl">
                    {profilo.n_carte.toLocaleString("it-IT")}
                  </div>
                </Pannello>
              )}
            </div>
          )}

          {fase === "utente" && !profilo.e_il_mio && sez?.portafoglio && (
            <Pannello titolo={`Tu e ${chi}`} className="entra">
              <ConfrontoAmico username={profilo.username} nome={chi} />
            </Pannello>
          )}

          {sez?.portafoglio && (
            <Pannello titolo="Collezione" className="entra">
              {portafoglio.caricamento && <Segnaposto className="h-64" />}
              {portafoglio.errore && <Avviso tono="errore">{portafoglio.errore}</Avviso>}
              {portafoglio.dati && (
                <CollezioneAmico
                  righe={portafoglio.dati.righe}
                  valoriVisibili={portafoglio.dati.valori_visibili}
                  prezziVisibili={portafoglio.dati.prezzi_visibili}
                  segni={segni}
                  suoiDoppioni={suoiDoppioni}
                />
              )}
            </Pannello>
          )}

          {sez?.doppioni && (
            <Pannello titolo="Doppioni da scambiare" className="entra">
              {doppioni.caricamento && <Segnaposto className="h-20" />}
              {doppioni.errore && <Avviso tono="errore">{doppioni.errore}</Avviso>}
              {doppioni.dati &&
                (doppioni.dati.length === 0 ? (
                  <p className="text-sm text-tenue">Nessun doppione per ora.</p>
                ) : (
                  <ul className="divide-y divide-linea">
                    {doppioni.dati.map((d) => (
                      <Voce
                        key={`${d.carta_id}-${d.lingua}-${d.grading}`}
                        riga={d}
                        segni={<SegniCarta cartaId={d.carta_id} segni={segni} />}
                        extra={<span className="text-xs font-bold">×{d.copie}</span>}
                      />
                    ))}
                  </ul>
                ))}
            </Pannello>
          )}

          {sez?.wishlist && (
            <Pannello titolo="Cerca" className="entra">
              <ElencoCaricato<CartaLista[]>
                percorso={sezione("wishlist")}
                chiave={chiave}
                vuoto="Nessuna carta cercata per ora."
                render={(l) =>
                  l.map((c) => (
                    <Voce
                      key={`${c.carta_id}-${c.lingua}`}
                      riga={c}
                      segni={<SegniCarta cartaId={c.carta_id} segni={segni} doppioneTuo />}
                    />
                  ))
                }
              />
            </Pannello>
          )}

          {sez?.attivita && (
            <Pannello titolo="Ultime aggiunte" className="entra">
              <ElencoCaricato<Attivita[]>
                percorso={sezione("attivita")}
                chiave={chiave}
                vuoto="Ancora nessuna attività."
                render={(l) =>
                  l.map((a, i) => (
                    <li key={`${a.codice}-${i}`} className="flex items-center gap-3 py-2">
                      <Miniatura riga={a} />
                      <div className="min-w-0 flex-1 truncate text-sm">
                        Ha aggiunto <b>{a.nome}</b>
                      </div>
                      <span className="text-[11px] text-spento">
                        {new Date(a.quando).toLocaleDateString("it-IT", {
                          day: "numeric",
                          month: "short",
                        })}
                      </span>
                    </li>
                  ))
                }
              />
            </Pannello>
          )}

          {sez && privatoPerAltri && (
            <div className="entra space-y-2" style={ordine(3)}>
              {!sez.portafoglio && (
                <SezionePrivata nome={profilo.e_il_mio ? "Così non si vede" : chi}>
                  {profilo.e_il_mio ? "la tua collezione." : "tiene privata la collezione."}
                </SezionePrivata>
              )}
              {!sez.valore_totale && sez.portafoglio && (
                <SezionePrivata nome={profilo.e_il_mio ? "Così non si vede" : chi}>
                  {profilo.e_il_mio ? "quanto vale la tua collezione." : "non mostra quanto vale."}
                </SezionePrivata>
              )}
              {!sez.doppioni && (
                <SezionePrivata nome={profilo.e_il_mio ? "Così non si vedono" : chi}>
                  {profilo.e_il_mio ? "i tuoi doppioni." : "tiene privati i doppioni."}
                </SezionePrivata>
              )}
              {!sez.wishlist && (
                <SezionePrivata nome={profilo.e_il_mio ? "Così non si vede" : chi}>
                  {profilo.e_il_mio ? "la tua wishlist." : "tiene privata la wishlist."}
                </SezionePrivata>
              )}
              {profilo.e_il_mio && (
                <Link
                  href="/profilo#privacy"
                  className="inline-block px-1 text-xs font-semibold underline underline-offset-4"
                >
                  Decidi chi vede cosa
                </Link>
              )}
            </div>
          )}
        </div>
      )}
    </main>
  );
}

export default function PaginaProfiloPubblico() {
  return (
    <Suspense fallback={<Segnaposto className="mx-auto h-72 w-full max-w-3xl" />}>
      <Contenuto />
    </Suspense>
  );
}
