"use client";

// Menu che si apre dall'avatar in alto a destra: profilo (o accesso), tema e valuta dei prezzi.

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { type Tema, VALUTE, usePreferenze } from "@/lib/preferenze";
import { useRichiesteInAttesa } from "@/lib/amici";
import { useScambiDaRispondere } from "@/lib/scambi";
import { esci, useSessione } from "@/lib/sessione";
import { IconaLuna, IconaSole } from "./icone";
import { Avatar } from "./Avatar";
import { Adesivo, classi } from "./ui";

const TEMI: { valore: Tema; testo: string }[] = [
  { valore: "dark", testo: "Scuro" },
  { valore: "light", testo: "Chiaro" },
  { valore: "system", testo: "Sistema" },
];

function Sezione({ titolo, children }: { titolo: string; children: React.ReactNode }) {
  return (
    <div className="border-t border-linea px-4 py-4">
      <div className="mb-2.5 text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
        {titolo}
      </div>
      {children}
    </div>
  );
}

export function MenuProfilo() {
  const [aperto, setAperto] = useState(false);
  const contenitore = useRef<HTMLDivElement>(null);
  const { tema, valuta, dataCambi, impostaTema, impostaValuta } = usePreferenze();
  const { fase, utente } = useSessione();
  const richieste = useRichiesteInAttesa();
  const scambi = useScambiDaRispondere();
  const daVedere = richieste + scambi;
  const router = useRouter();
  const nome = utente ? (utente.nome ?? utente.email.split("@")[0]) : null;

  // Si chiude cliccando fuori o con Esc.
  useEffect(() => {
    if (!aperto) return;
    function fuori(evento: PointerEvent) {
      if (!contenitore.current?.contains(evento.target as Node)) setAperto(false);
    }
    function tasto(evento: KeyboardEvent) {
      if (evento.key === "Escape") setAperto(false);
    }
    document.addEventListener("pointerdown", fuori);
    document.addEventListener("keydown", tasto);
    return () => {
      document.removeEventListener("pointerdown", fuori);
      document.removeEventListener("keydown", tasto);
    };
  }, [aperto]);

  return (
    <div ref={contenitore} className="relative">
      <button
        type="button"
        onClick={() => setAperto((a) => !a)}
        aria-expanded={aperto}
        aria-haspopup="menu"
        aria-label={
          daVedere > 0
            ? `Profilo e impostazioni, ${daVedere} ${daVedere === 1 ? "cosa aspetta" : "cose aspettano"} una tua risposta`
            : "Profilo e impostazioni"
        }
        className={classi(
          "relative rounded-full transition hover:-rotate-6",
          aperto && "-rotate-6 ring-4 ring-rosa/30",
          fase === "verifica" && "animate-pulse",
        )}
      >
        <Avatar utente={utente} className="h-11 w-11 rounded-full" />
        {daVedere > 0 && (
          // Sul telefono la voce Amici sta in questo menu: il pallino dice che c'è da rispondere.
          <span className="absolute -right-0.5 -top-0.5 h-3.5 w-3.5 animate-pop rounded-full border-2 border-fondo bg-rosa" />
        )}
      </button>

      {aperto && (
        <div
          role="menu"
          className="animate-apri absolute right-0 top-14 z-40 w-80 origin-top-right overflow-hidden rounded-pannello border border-linea bg-superficie shadow-2xl shadow-black/40"
        >
          {utente ? (
            <>
              <div className="flex items-center gap-3 p-4">
                <Avatar
                  utente={utente}
                  className="h-12 w-12 -rotate-3 rounded-2xl"
                  testo="text-xl"
                />
                <div className="min-w-0 flex-1">
                  <div className="truncate font-bold">{nome}</div>
                  <div className="truncate text-xs text-tenue">{utente.email}</div>
                </div>
              </div>
              <div className="px-2 pb-2">
                <Link
                  href="/profilo"
                  onClick={() => setAperto(false)}
                  className="flex items-center justify-between rounded-xl px-3 py-2 text-sm font-bold transition hover:bg-superficie-2"
                >
                  Profilo e impostazioni
                  <span aria-hidden>→</span>
                </Link>
                <Link
                  href="/amici"
                  onClick={() => setAperto(false)}
                  className="flex items-center justify-between rounded-xl px-3 py-2 text-sm font-bold transition hover:bg-superficie-2"
                >
                  Amici e inviti
                  {richieste > 0 ? (
                    <span className="rounded-full bg-rosa px-2 py-0.5 text-[10px] font-extrabold text-white">
                      {richieste} {richieste === 1 ? "richiesta" : "richieste"}
                    </span>
                  ) : (
                    <span aria-hidden>→</span>
                  )}
                </Link>
                <Link
                  href="/scambi"
                  onClick={() => setAperto(false)}
                  className="flex items-center justify-between rounded-xl px-3 py-2 text-sm font-bold transition hover:bg-superficie-2"
                >
                  Scambi
                  {scambi > 0 ? (
                    <span className="rounded-full bg-brand px-2 py-0.5 text-[10px] font-extrabold text-su-brand">
                      {scambi} {scambi === 1 ? "aspetta te" : "aspettano te"}
                    </span>
                  ) : (
                    <span aria-hidden>→</span>
                  )}
                </Link>
                <Link
                  href="/benvenuto"
                  onClick={() => setAperto(false)}
                  className="flex items-center justify-between rounded-xl px-3 py-2 text-sm transition hover:bg-superficie-2"
                >
                  Giochi, lingue e privacy
                  <span className="text-[11px] text-spento">
                    {Object.values(utente.privacy).some((livello) => livello !== "io")
                      ? "in parte pubblico"
                      : "tutto privato"}
                  </span>
                </Link>
              </div>
            </>
          ) : (
            <div className="p-4">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <div className="font-bold">Non hai fatto l&apos;accesso</div>
                  <div className="text-xs text-tenue">Serve per salvare la tua collezione.</div>
                </div>
                <Adesivo tono="viola" inclinazione={6} mano>
                  gratis
                </Adesivo>
              </div>
              <div className="mt-4 grid grid-cols-2 gap-2">
                <Link
                  href="/accedi"
                  onClick={() => setAperto(false)}
                  className="rounded-full border border-linea bg-superficie-2 py-2 text-center text-sm font-bold transition hover:bg-superficie-3"
                >
                  Accedi
                </Link>
                <Link
                  href="/registrati"
                  onClick={() => setAperto(false)}
                  className="rounded-full border-2 border-ombra bg-brand py-2 text-center text-sm font-bold text-su-brand"
                >
                  Registrati
                </Link>
              </div>
            </div>
          )}

          <Sezione titolo="Tema">
            <div className="grid grid-cols-3 gap-1 rounded-full bg-superficie-2 p-1">
              {TEMI.map((t) => (
                <button
                  key={t.valore}
                  type="button"
                  onClick={() => impostaTema(t.valore)}
                  className={classi(
                    "flex items-center justify-center gap-1.5 rounded-full py-1.5 text-xs font-bold transition",
                    tema === t.valore ? "bg-brand text-su-brand" : "text-tenue hover:text-testo",
                  )}
                >
                  {t.valore === "dark" && <IconaLuna className="h-3.5 w-3.5" />}
                  {t.valore === "light" && <IconaSole className="h-3.5 w-3.5" />}
                  {t.testo}
                </button>
              ))}
            </div>
          </Sezione>

          <Sezione titolo="Valuta dei prezzi">
            <div className="flex flex-wrap gap-1.5">
              {VALUTE.map((v) => (
                <button
                  key={v.codice}
                  type="button"
                  onClick={() => impostaValuta(v.codice)}
                  title={v.nome}
                  className={classi(
                    "rounded-full border-2 px-3 py-1 font-mono text-xs font-bold transition",
                    valuta === v.codice
                      ? "-rotate-2 border-brand bg-brand text-su-brand"
                      : "border-linea text-tenue hover:border-tenue hover:text-testo",
                  )}
                >
                  {v.simbolo} {v.codice}
                </button>
              ))}
            </div>
            <p className="mt-2.5 text-[11px] leading-snug text-spento">
              {valuta === "EUR"
                ? "I prezzi arrivano in euro da CardTrader e Vinted."
                : dataCambi
                  ? `Convertiti dall'euro con il cambio BCE del ${dataCambi}.`
                  : "Convertiti dall'euro con un cambio indicativo (BCE non raggiungibile)."}
            </p>
          </Sezione>

          {utente && (
            <div className="border-t border-linea p-2">
              <button
                type="button"
                onClick={() => {
                  esci();
                  setAperto(false);
                  router.push("/");
                }}
                className="w-full rounded-xl px-3 py-2 text-left text-sm font-bold text-giu transition hover:bg-giu-tenue"
              >
                Esci
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
