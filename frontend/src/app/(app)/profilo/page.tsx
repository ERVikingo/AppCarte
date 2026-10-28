"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type ReactNode, useState } from "react";
import { SoloConAccesso, TestaPagina, ordine } from "@/components/portafoglio";
import { Avviso, classi } from "@/components/ui";
import { type Tema, VALUTE, usePreferenze } from "@/lib/preferenze";
import { ErroreAccesso, type Privacy, aggiornaPrivacy, esci, useSessione } from "@/lib/sessione";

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

function Impostazioni() {
  const router = useRouter();
  const { utente } = useSessione();
  const { tema, valuta, dataCambi, impostaTema, impostaValuta } = usePreferenze();
  const [inCorso, setInCorso] = useState<keyof Privacy | null>(null);
  const [errore, setErrore] = useState<string | null>(null);
  if (!utente) return null;
  const nome = utente.nome ?? utente.email.split("@")[0];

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
      <div className="entra flex items-center gap-4">
        <span className="grana titolo flex h-16 w-16 -rotate-3 items-center justify-center rounded-2xl border-2 border-ombra bg-rosa text-2xl text-[#111]">
          {nome[0].toUpperCase()}
        </span>
        <div className="min-w-0">
          <div className="truncate text-xl font-bold">{nome}</div>
          <div className="truncate text-sm text-tenue">{utente.email}</div>
        </div>
      </div>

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
