"use client";

// Elenco delle ubicazioni: dove tieni le carte (raccoglitore, scatola, cassaforte...).
// Si crea, si modifica e si elimina da qui; un'ubicazione con acquisti dentro non si elimina.

import Link from "next/link";
import { type ReactNode, useState } from "react";
import { SoloConAccesso } from "@/components/portafoglio";
import { Avviso, Bottone, Campo, Pannello, Segnaposto, Selettore } from "@/components/ui";
import {
  TIPI_UBICAZIONE,
  type Ubicazione,
  eliminaUbicazione,
  salvaUbicazione,
  useDatiUtente,
} from "@/lib/portafoglio";

function Titoletto({ children }: { children: ReactNode }) {
  return (
    <span className="mb-2 block text-[11px] font-semibold uppercase tracking-[0.12em] text-tenue">
      {children}
    </span>
  );
}

function nomeTipo(codice: string): string {
  return TIPI_UBICAZIONE.find((t) => t.codice === codice)?.nome ?? codice;
}

function messaggio(errore: unknown): string {
  return errore instanceof Error ? errore.message : "Errore sconosciuto";
}

function Contenuto() {
  const { dati, errore, caricamento, ricarica } = useDatiUtente<Ubicazione[]>(
    "/api/portafoglio/ubicazioni",
  );
  const [modifica, setModifica] = useState<Ubicazione | null>(null);
  const [nome, setNome] = useState("");
  const [tipo, setTipo] = useState("altro");
  const [note, setNote] = useState("");
  const [occupato, setOccupato] = useState(false);
  const [erroreAzione, setErroreAzione] = useState<string | null>(null);

  function modificaUbicazione(u: Ubicazione) {
    setModifica(u);
    setNome(u.nome);
    setTipo(u.tipo);
    setNote(u.note ?? "");
    setErroreAzione(null);
  }

  function annulla() {
    setModifica(null);
    setNome("");
    setTipo("altro");
    setNote("");
    setErroreAzione(null);
  }

  async function salva() {
    setOccupato(true);
    setErroreAzione(null);
    try {
      await salvaUbicazione({ nome, tipo, note: note.trim() || null }, modifica?.id);
      annulla();
      ricarica();
    } catch (e) {
      setErroreAzione(messaggio(e));
    } finally {
      setOccupato(false);
    }
  }

  async function elimina(u: Ubicazione) {
    if (!window.confirm(`Eliminare «${u.nome}»? Non si può annullare.`)) return;
    setErroreAzione(null);
    try {
      await eliminaUbicazione(u.id);
      if (modifica?.id === u.id) annulla();
      ricarica();
    } catch (e) {
      setErroreAzione(messaggio(e));
    }
  }

  if (errore) {
    return (
      <Avviso tono="errore">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span>Non riesco a caricare le ubicazioni: {errore}</span>
          <Bottone variante="secondario" onClick={ricarica}>
            Riprova
          </Bottone>
        </div>
      </Avviso>
    );
  }
  if (caricamento || !dati) {
    return (
      <div className="space-y-3">
        <Segnaposto className="h-40" />
        <Segnaposto className="h-20" />
        <Segnaposto className="h-20" />
      </div>
    );
  }

  return (
    <>
      <Pannello titolo={modifica ? `Modifica «${modifica.nome}»` : "Nuova ubicazione"}>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block">
            <Titoletto>Nome</Titoletto>
            <Campo
              value={nome}
              onChange={(e) => setNome(e.target.value)}
              placeholder="Raccoglitore rosso, scatola delle doppie…"
              maxLength={100}
            />
          </label>
          <label className="block">
            <Titoletto>Tipo</Titoletto>
            <Selettore value={tipo} onChange={(e) => setTipo(e.target.value)} className="w-full">
              {TIPI_UBICAZIONE.map((t) => (
                <option key={t.codice} value={t.codice}>
                  {t.nome}
                </option>
              ))}
            </Selettore>
          </label>
        </div>
        <label className="mt-4 block">
          <Titoletto>Note (facoltative)</Titoletto>
          <Campo
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Nell'armadio, seconda anta"
            maxLength={1000}
          />
        </label>
        <div className="mt-5 flex flex-wrap gap-2">
          <Bottone onClick={salva} disabled={occupato || nome.trim().length === 0}>
            {modifica ? "Salva le modifiche" : "Aggiungi"}
          </Bottone>
          {modifica && (
            <Bottone variante="fantasma" onClick={annulla}>
              Annulla
            </Bottone>
          )}
        </div>
        {erroreAzione && (
          <div className="mt-4">
            <Avviso tono="errore">{erroreAzione}</Avviso>
          </div>
        )}
      </Pannello>

      {dati.length === 0 ? (
        <p className="mt-5 rounded-2xl border border-dashed border-linea p-6 text-center text-sm text-tenue">
          Ancora nessuna ubicazione. Creane una qui sopra, o sceglila al volo quando aggiungi un
          acquisto.
        </p>
      ) : (
        <ul className="mt-5 space-y-2">
          {dati.map((u) => (
            <li
              key={u.id}
              className="flex flex-wrap items-center gap-3 rounded-2xl border border-linea bg-superficie p-4"
            >
              <div className="min-w-0 flex-1">
                <div className="truncate font-bold">{u.nome}</div>
                <div className="text-xs text-tenue">
                  {nomeTipo(u.tipo)} · {u.n_copie} {u.n_copie === 1 ? "copia" : "copie"} ·{" "}
                  {u.n_acquisti} {u.n_acquisti === 1 ? "acquisto" : "acquisti"}
                </div>
                {u.note && <div className="mt-1 text-xs text-spento">{u.note}</div>}
              </div>
              <Bottone variante="secondario" onClick={() => modificaUbicazione(u)}>
                Modifica
              </Bottone>
              <Bottone
                variante="fantasma"
                onClick={() => elimina(u)}
                disabled={u.n_acquisti > 0}
                title={
                  u.n_acquisti > 0
                    ? "Prima sposta o elimina gli acquisti che ci sono dentro"
                    : undefined
                }
              >
                Elimina
              </Bottone>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

export default function PaginaUbicazioni() {
  return (
    <main className="mx-auto w-full max-w-3xl">
      <SoloConAccesso prossima="/portafoglio/ubicazioni">
        <Link
          href="/portafoglio"
          className="text-sm font-bold text-tenue transition hover:text-testo"
        >
          ← Portafoglio
        </Link>
        <h1 className="entra titolo mb-5 mt-2 text-5xl uppercase sm:text-7xl">Ubicazioni</h1>
        <Contenuto />
      </SoloConAccesso>
    </main>
  );
}
