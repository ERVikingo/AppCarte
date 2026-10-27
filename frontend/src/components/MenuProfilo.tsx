"use client";

// Menu che si apre dall'avatar in alto a destra: profilo, tema e valuta dei prezzi.

import { useEffect, useRef, useState } from "react";
import { type Tema, VALUTE, usePreferenze } from "@/lib/preferenze";
import { IconaLuna, IconaSole } from "./icone";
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
        aria-label="Profilo e impostazioni"
        className={classi(
          "grana flex h-11 w-11 items-center justify-center rounded-full border-2 border-ombra bg-rosa text-sm font-extrabold text-[#111] transition hover:-rotate-6",
          aperto && "-rotate-6 ring-4 ring-rosa/30",
        )}
      >
        TU
      </button>

      {aperto && (
        <div
          role="menu"
          className="animate-apri absolute right-0 top-14 z-40 w-80 origin-top-right overflow-hidden rounded-pannello border border-linea bg-superficie shadow-2xl shadow-black/40"
        >
          <div className="flex items-center gap-3 p-4">
            <span className="grana titolo flex h-12 w-12 -rotate-3 items-center justify-center rounded-2xl bg-rosa text-xl text-[#111]">
              TU
            </span>
            <div className="min-w-0 flex-1">
              <div className="font-bold">Ospite</div>
              <div className="text-xs text-tenue">Il profilo arriva con il login</div>
            </div>
            <Adesivo tono="viola" inclinazione={6} mano>
              presto
            </Adesivo>
          </div>

          <div className="px-2 pb-2">
            {["Il mio profilo", "Privacy dei dati"].map((voce) => (
              <span
                key={voce}
                className="flex cursor-default items-center justify-between rounded-xl px-3 py-2 text-sm text-spento"
              >
                {voce}
                <span className="text-[10px]">presto</span>
              </span>
            ))}
          </div>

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
        </div>
      )}
    </div>
  );
}
