"use client";

// La collezione di un altro collezionista sul suo profilo (/u/nome): griglia con ricerca e filtri,
// le più preziose (solo se mostra il valore), i segni "ce l'hai anche tu", "la cerchi", "è un suo
// doppione", e il messaggio per le parti che tiene private. Sola lettura: i dati arrivano già
// filtrati dal backend secondo la sua privacy (backend/app/api/profili.py).

import Link from "next/link";
import { type ReactNode, useMemo, useState } from "react";
import { etichettaLingua } from "@/lib/api";
import { useSoldi } from "@/lib/preferenze";
import { ImmagineArticolo } from "./articolo";
import { IconaCerca } from "./icone";
import { Etichetta, Filtro, Selettore, classi } from "./ui";

export type RigaCollezione = {
  carta_id: number;
  codice: string;
  nome: string;
  set_nome: string | null;
  rarita: string | null;
  immagine_url: string | null;
  tipo: string;
  lingua: string;
  condizione: string | null;
  grading: string | null;
  foil: boolean;
  copie: number;
  valore_unitario: string | null;
  costo_unitario: string | null;
};

export type Segni = {
  /** Carte che ho anch'io. */
  possedute: Set<number>;
  /** Carte che cerco (la mia wishlist). */
  cercate: Set<number>;
  /** Carte che ho doppie. */
  doppie: Set<number>;
};

function normalizza(testo: string): string {
  return testo
    .toLowerCase()
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9]/g, "");
}

/** Le etichette che dicono cosa ha a che fare una carta dell'amico con la tua collezione. */
export function SegniCarta({
  cartaId,
  segni,
  suoiDoppioni,
  doppioneTuo = false,
}: {
  cartaId: number;
  segni: Segni | null;
  /** Carte che l'amico ha doppie (null se non le mostra). */
  suoiDoppioni?: Set<number> | null;
  /** Sulla sua wishlist: avvisa se la carta è un tuo doppione. */
  doppioneTuo?: boolean;
}) {
  if (!segni) return null;
  const voci: ReactNode[] = [];
  if (segni.cercate.has(cartaId))
    voci.push(
      <Etichetta key="c" tono="brand">
        la cerchi!
      </Etichetta>,
    );
  if (doppioneTuo && segni.doppie.has(cartaId))
    voci.push(
      <Etichetta key="t" tono="avviso">
        è un tuo doppione
      </Etichetta>,
    );
  else if (segni.possedute.has(cartaId))
    voci.push(
      <Etichetta key="p" tono="su">
        ce l&apos;hai anche tu
      </Etichetta>,
    );
  if (suoiDoppioni?.has(cartaId))
    voci.push(
      <Etichetta key="d" tono="vinted">
        suo doppione
      </Etichetta>,
    );
  if (voci.length === 0) return null;
  return <span className="flex flex-wrap gap-1">{voci}</span>;
}

/** Al posto di una sezione che l'amico non mostra: si sa che c'è, non cosa contiene. */
export function SezionePrivata({ nome, children }: { nome: string; children: ReactNode }) {
  return (
    <div className="flex items-center gap-3 rounded-2xl border-2 border-dashed border-linea px-4 py-3 text-sm text-tenue">
      <span aria-hidden className="text-lg">
        🔒
      </span>
      <span>
        <b className="text-testo">{nome}</b> {children}
      </span>
    </div>
  );
}

type Ordine = "valore" | "nome" | "set";

function Tessera({
  riga,
  valoriVisibili,
  prezziVisibili,
  segni,
  suoiDoppioni,
  indice,
}: {
  riga: RigaCollezione;
  valoriVisibili: boolean;
  prezziVisibili: boolean;
  segni: Segni | null;
  suoiDoppioni: Set<number> | null;
  indice: number;
}) {
  const soldi = useSoldi();
  const cercata = segni?.cercate.has(riga.carta_id) ?? false;
  return (
    <li>
      <Link
        href={`/carta/${riga.carta_id}`}
        className={classi(
          "group block rounded-2xl border bg-superficie p-2 transition hover:-translate-y-0.5",
          cercata
            ? "border-brand shadow-[3px_3px_0_0_var(--brand)]"
            : "border-linea hover:border-tenue",
        )}
      >
        <div className="relative">
          <ImmagineArticolo
            tipo={riga.tipo}
            grading={riga.grading}
            src={riga.immagine_url}
            alt={riga.nome}
            nome={riga.nome}
            codice={riga.codice}
            className={classi(
              "w-full transition duration-300 group-hover:rotate-0",
              indice % 3 === 0 ? "-rotate-1" : indice % 3 === 1 ? "rotate-1" : "",
            )}
          />
          {riga.copie > 1 && (
            <span className="absolute right-1 top-1 rounded-lg border-2 border-ombra bg-pesca px-1.5 py-0.5 text-[11px] font-extrabold text-[#111]">
              ×{riga.copie}
            </span>
          )}
        </div>
        <div className="mt-2 px-0.5">
          <div className="truncate text-[13px] font-bold leading-tight">{riga.nome}</div>
          <div className="mt-0.5 truncate font-mono text-[10px] text-spento">
            {riga.codice} · {etichettaLingua(riga.lingua)}
            {riga.grading ? ` · ${riga.grading}` : riga.condizione ? ` · ${riga.condizione}` : ""}
            {riga.foil && " · Foil"}
          </div>
          {valoriVisibili && riga.valore_unitario !== null && (
            <div className="cifre mt-1 text-sm font-extrabold">
              {soldi(Number(riga.valore_unitario))}
            </div>
          )}
          {prezziVisibili && riga.costo_unitario !== null && (
            <div className="cifre text-[11px] text-tenue">
              pagata {soldi(Number(riga.costo_unitario))}
            </div>
          )}
          <div className="mt-1.5">
            <SegniCarta cartaId={riga.carta_id} segni={segni} suoiDoppioni={suoiDoppioni} />
          </div>
        </div>
      </Link>
    </li>
  );
}

/** Le tre carte che valgono di più, grandi: solo se l'amico mostra il valore. */
function PiuPreziose({ righe }: { righe: RigaCollezione[] }) {
  const soldi = useSoldi();
  const prime = [...righe]
    .filter((r) => r.valore_unitario !== null)
    .sort((a, b) => Number(b.valore_unitario) - Number(a.valore_unitario))
    .slice(0, 3);
  if (prime.length === 0) return null;
  return (
    <div className="rounded-pannello border border-linea bg-superficie p-4">
      <div className="font-pennarello text-xl">Le più preziose</div>
      <ol className="mt-3 grid grid-cols-3 gap-3">
        {prime.map((r, i) => (
          <li key={`${r.carta_id}-${r.lingua}-${r.grading}`}>
            <Link href={`/carta/${r.carta_id}`} className="group block">
              <div className="relative">
                <ImmagineArticolo
                  tipo={r.tipo}
                  grading={r.grading}
                  src={r.immagine_url}
                  alt={r.nome}
                  nome={r.nome}
                  codice={r.codice}
                  className={classi(
                    "w-full shadow-[3px_3px_0_0_var(--ombra)] transition group-hover:-translate-y-1",
                    ["-rotate-3", "rotate-2", "-rotate-1"][i],
                  )}
                />
                <span className="titolo absolute -left-2 -top-2 flex h-8 w-8 items-center justify-center rounded-full border-2 border-ombra bg-brand text-lg text-su-brand">
                  {i + 1}
                </span>
              </div>
              <div className="mt-2 truncate text-xs font-bold">{r.nome}</div>
              <div className="cifre titolo text-lg leading-none text-brand">
                {soldi(Number(r.valore_unitario))}
              </div>
            </Link>
          </li>
        ))}
      </ol>
    </div>
  );
}

export function CollezioneAmico({
  righe,
  valoriVisibili,
  prezziVisibili,
  segni,
  suoiDoppioni,
}: {
  righe: RigaCollezione[];
  valoriVisibili: boolean;
  /** Quanto ha pagato: solo se lo mostra a chi guarda. */
  prezziVisibili: boolean;
  segni: Segni | null;
  suoiDoppioni: Set<number> | null;
}) {
  const [testo, setTesto] = useState("");
  const [set, setSet] = useState("");
  const [rarita, setRarita] = useState("");
  const [lingua, setLingua] = useState("");
  const [soloCercate, setSoloCercate] = useState(false);
  const [ordine, setOrdine] = useState<Ordine>(valoriVisibili ? "valore" : "nome");

  const opzioni = useMemo(() => {
    const unici = (valori: (string | null)[]) =>
      [...new Set(valori.filter((v): v is string => Boolean(v)))].sort((a, b) =>
        a.localeCompare(b, "it"),
      );
    return {
      set: unici(righe.map((r) => r.set_nome)),
      rarita: unici(righe.map((r) => r.rarita)),
      lingue: unici(righe.map((r) => r.lingua)),
    };
  }, [righe]);

  const cerca = normalizza(testo);
  const visibili = useMemo(() => {
    const filtrate = righe.filter(
      (r) =>
        (!cerca || normalizza(`${r.nome} ${r.codice} ${r.set_nome ?? ""}`).includes(cerca)) &&
        (!set || r.set_nome === set) &&
        (!rarita || r.rarita === rarita) &&
        (!lingua || r.lingua === lingua) &&
        (!soloCercate || (segni?.cercate.has(r.carta_id) ?? false)),
    );
    const perValore = (r: RigaCollezione) => Number(r.valore_unitario ?? -1);
    return filtrate.sort((a, b) =>
      ordine === "valore"
        ? perValore(b) - perValore(a)
        : ordine === "set"
          ? (a.set_nome ?? "").localeCompare(b.set_nome ?? "", "it") ||
            a.codice.localeCompare(b.codice)
          : a.nome.localeCompare(b.nome, "it"),
    );
  }, [righe, cerca, set, rarita, lingua, soloCercate, segni, ordine]);

  const nCercate = segni ? righe.filter((r) => segni.cercate.has(r.carta_id)).length : 0;
  const filtriAttivi = Boolean(cerca || set || rarita || lingua || soloCercate);

  if (righe.length === 0) {
    return <p className="text-sm text-tenue">Nessuna carta in collezione per ora.</p>;
  }

  return (
    <div className="space-y-5">
      {valoriVisibili && <PiuPreziose righe={righe} />}

      <div className="space-y-3">
        <label className="relative block">
          <span className="sr-only">Cerca nella collezione</span>
          <IconaCerca className="pointer-events-none absolute left-4 top-1/2 h-5 w-5 -translate-y-1/2 text-spento" />
          <input
            type="search"
            value={testo}
            onChange={(e) => setTesto(e.target.value)}
            placeholder="Cerca per nome o codice"
            autoComplete="off"
            className="w-full rounded-full border-2 border-linea bg-superficie-2 py-3 pl-12 pr-4 text-sm font-semibold outline-none placeholder:font-normal placeholder:text-spento focus:border-brand focus:ring-4 focus:ring-brand-tenue"
          />
        </label>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <Selettore
            aria-label="Set"
            value={set}
            onChange={(e) => setSet(e.target.value)}
            className="py-2.5"
          >
            <option value="">Tutti i set</option>
            {opzioni.set.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </Selettore>
          <Selettore
            aria-label="Rarità"
            value={rarita}
            onChange={(e) => setRarita(e.target.value)}
            className="py-2.5"
          >
            <option value="">Tutte le rarità</option>
            {opzioni.rarita.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </Selettore>
          <Selettore
            aria-label="Lingua"
            value={lingua}
            onChange={(e) => setLingua(e.target.value)}
            className="py-2.5"
          >
            <option value="">Tutte le lingue</option>
            {opzioni.lingue.map((l) => (
              <option key={l} value={l}>
                {etichettaLingua(l)}
              </option>
            ))}
          </Selettore>
          <Selettore
            aria-label="Ordina"
            value={ordine}
            onChange={(e) => setOrdine(e.target.value as Ordine)}
            className="py-2.5"
          >
            {valoriVisibili && <option value="valore">Più preziose</option>}
            <option value="nome">Per nome</option>
            <option value="set">Per set</option>
          </Selettore>
        </div>
        {nCercate > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <Filtro attivo={soloCercate} onCambio={() => setSoloCercate((s) => !s)}>
              Solo quelle che cerchi · {nCercate}
            </Filtro>
          </div>
        )}
      </div>

      <div className="flex items-baseline justify-between text-xs text-tenue">
        <span>
          {filtriAttivi
            ? `${visibili.length} su ${righe.length} carte`
            : `${righe.length} ${righe.length === 1 ? "carta" : "carte"}`}
        </span>
        {filtriAttivi && (
          <button
            type="button"
            onClick={() => {
              setTesto("");
              setSet("");
              setRarita("");
              setLingua("");
              setSoloCercate(false);
            }}
            className="font-semibold underline underline-offset-4 hover:text-testo"
          >
            Togli i filtri
          </button>
        )}
      </div>

      {visibili.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-linea p-6 text-center text-sm text-tenue">
          Nessuna carta con questi filtri.
        </p>
      ) : (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
          {visibili.map((r, i) => (
            <Tessera
              key={`${r.carta_id}-${r.lingua}-${r.condizione}-${r.grading}-${r.foil}`}
              riga={r}
              valoriVisibili={valoriVisibili}
              prezziVisibili={prezziVisibili}
              segni={segni}
              suoiDoppioni={suoiDoppioni}
              indice={i}
            />
          ))}
        </ul>
      )}
    </div>
  );
}
