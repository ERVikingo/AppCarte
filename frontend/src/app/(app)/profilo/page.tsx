"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type ChangeEvent, type FormEvent, type ReactNode, useRef, useState } from "react";
import { Avatar } from "@/components/Avatar";
import { SoloConAccesso, TestaPagina, ordine } from "@/components/portafoglio";
import { Avviso, classi } from "@/components/ui";
import { type Tema, VALUTE, usePreferenze } from "@/lib/preferenze";
import {
  ErroreAccesso,
  type Privacy,
  type Profilo,
  aggiornaPrivacy,
  cambiaNome,
  caricaFoto,
  esci,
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

const VOCI_PRIVACY: { campo: keyof Privacy; testo: string; spiegazione: string }[] = [
  {
    campo: "valore_totale_visibile",
    testo: "Valore totale visibile",
    spiegazione: "Gli altri vedono quanto vale la tua collezione.",
  },
  {
    campo: "acquisti_visibili",
    testo: "Acquisti visibili",
    spiegazione: "Gli altri vedono quanto hai pagato le carte.",
  },
  {
    campo: "portafoglio_visibile",
    testo: "Portafoglio visibile",
    spiegazione: "Gli altri vedono quali carte hai.",
  },
];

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
        "relative h-7 w-12 shrink-0 rounded-full border transition disabled:opacity-50",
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
            className="text-left text-xs font-semibold text-tenue underline-offset-4 hover:text-testo hover:underline sm:hidden"
          >
            {utente.foto_url ? "Cambia foto" : "Aggiungi una foto"}
          </button>
          {utente.foto_url && (
            <button
              type="button"
              onClick={rimuoviFoto}
              disabled={fotoInCorso}
              className="text-left text-xs font-semibold text-tenue underline-offset-4 hover:text-giu hover:underline"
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

      {errore && (
        <div role="alert" className="sm:basis-full">
          <Avviso tono="errore">{errore}</Avviso>
        </div>
      )}
    </div>
  );
}

function Impostazioni() {
  const router = useRouter();
  const { utente } = useSessione();
  const { tema, valuta, dataCambi, impostaTema, impostaValuta } = usePreferenze();
  const [inCorso, setInCorso] = useState<keyof Privacy | null>(null);
  const [errore, setErrore] = useState<string | null>(null);
  if (!utente) return null;

  async function cambiaPrivacy(campo: keyof Privacy, valore: boolean) {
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
                  "rounded-full py-2 text-sm font-bold transition",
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
                  "rounded-full border-2 px-3.5 py-1.5 font-mono text-xs font-bold transition",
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
        <Sezione titolo="Privacy">
          <div className="divide-y divide-linea rounded-pannello border border-linea bg-superficie">
            {VOCI_PRIVACY.map((voce) => (
              <div key={voce.campo} className="flex items-center gap-4 px-4 py-3.5">
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-semibold">{voce.testo}</div>
                  <div className="text-[11px] text-spento">{voce.spiegazione}</div>
                </div>
                <Interruttore
                  etichetta={voce.testo}
                  acceso={utente.privacy[voce.campo]}
                  disabled={inCorso !== null}
                  onCambio={(valore) => cambiaPrivacy(voce.campo, valore)}
                />
              </div>
            ))}
          </div>
          <p className="mt-2 text-[11px] text-spento">
            Tutto è privato finché non lo accendi. I profili pubblici arrivano più avanti.
          </p>
          {errore && (
            <div className="mt-2">
              <Avviso tono="errore">{errore}</Avviso>
            </div>
          )}
        </Sezione>
      </div>

      <div className="entra space-y-3" style={ordine(4)}>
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
