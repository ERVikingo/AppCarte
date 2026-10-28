"use client";

// Ubicazioni, esportazione e importazione CSV del portafoglio: la barra sotto il titolo e il
// pannello di importazione (si controlla il file prima di salvarlo).

import Link from "next/link";
import { useRef, useState } from "react";
import { Avviso, Bottone, Pannello } from "@/components/ui";
import {
  type EsitoImportazione,
  type ErroreImportazione,
  esportaCsv,
  importaCsv,
} from "@/lib/portafoglio";

const ERRORI_MOSTRATI = 10;

function messaggio(errore: unknown): string {
  return errore instanceof Error ? errore.message : "Errore sconosciuto";
}

function PannelloImportazione({ onImportato }: { onImportato: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [esito, setEsito] = useState<EsitoImportazione | null>(null);
  const [errore, setErrore] = useState<string | null>(null);
  const [occupato, setOccupato] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  // Un file nuovo non ha ancora un controllo: il vecchio esito non vale più.
  function sceglie(nuovo: File | null) {
    setFile(nuovo);
    setEsito(null);
    setErrore(null);
  }

  async function controlla() {
    if (!file) return;
    setOccupato(true);
    setErrore(null);
    try {
      setEsito(await importaCsv(file, true));
    } catch (e) {
      setErrore(messaggio(e));
    } finally {
      setOccupato(false);
    }
  }

  async function importa() {
    if (!file) return;
    setOccupato(true);
    setErrore(null);
    try {
      const salvato = await importaCsv(file, false);
      if (salvato.errori.length > 0) {
        setEsito(salvato);
        return;
      }
      sceglie(null);
      if (input.current) input.current.value = "";
      onImportato();
    } catch (e) {
      setErrore(messaggio(e));
    } finally {
      setOccupato(false);
    }
  }

  const pronto = esito !== null && esito.errori.length === 0;
  const errori: ErroreImportazione[] = esito?.errori ?? [];

  return (
    <Pannello titolo="Importa un CSV" className="entra mt-4">
      <p className="text-sm text-tenue">
        Un acquisto per riga, separatore <span className="cifre font-bold">;</span> (o{" "}
        <span className="cifre font-bold">,</span>). Servono carta_id oppure codice, lingua,
        quantita e costo_unitario: il file esportato le ha già tutte. Si importa tutto o niente.
      </p>
      <input
        ref={input}
        type="file"
        accept=".csv,text/csv"
        onChange={(e) => sceglie(e.target.files?.[0] ?? null)}
        className="mt-4 block w-full text-sm text-tenue file:mr-3 file:rounded-full file:border-0 file:bg-superficie-2 file:px-4 file:py-2 file:font-bold file:text-testo"
      />

      <div className="mt-4 flex flex-wrap gap-2">
        <Bottone variante="secondario" onClick={controlla} disabled={!file || occupato}>
          Controlla il file
        </Bottone>
        <Bottone onClick={importa} disabled={!pronto || occupato}>
          Importa
        </Bottone>
      </div>

      {errore && (
        <div className="mt-4">
          <Avviso tono="errore">{errore}</Avviso>
        </div>
      )}

      {esito && esito.errori.length > 0 && (
        <div className="mt-4">
          <Avviso tono="errore">
            <p className="font-bold">
              {errori.length === 1
                ? "C'è un errore: nessuna riga è stata salvata."
                : `Ci sono ${errori.length} errori: nessuna riga è stata salvata.`}
            </p>
            <ul className="mt-2 space-y-1">
              {errori.slice(0, ERRORI_MOSTRATI).map((e) => (
                <li key={`${e.riga}-${e.messaggio}`}>
                  Riga {e.riga}: {e.messaggio}
                </li>
              ))}
            </ul>
            {errori.length > ERRORI_MOSTRATI && (
              <p className="mt-2 text-xs">…e altri {errori.length - ERRORI_MOSTRATI}.</p>
            )}
          </Avviso>
        </div>
      )}

      {pronto && (
        <div className="mt-4">
          <Avviso>
            <p className="font-bold">
              {esito.importati === 1
                ? "Pronta 1 riga da importare."
                : `Pronte ${esito.importati} righe da importare.`}
            </p>
            {esito.ubicazioni_create.length > 0 && (
              <p className="mt-1">Nuove ubicazioni: {esito.ubicazioni_create.join(", ")}.</p>
            )}
            <p className="mt-1 text-xs text-tenue">
              Premi «Importa» per salvarle. Reimportare un file esportato aggiunge di nuovo gli
              acquisti: il controllo dei doppioni non c&apos;è ancora.
            </p>
          </Avviso>
        </div>
      )}
    </Pannello>
  );
}

/** I pulsanti sotto il titolo del portafoglio. */
export function StrumentiPortafoglio({ onImportato }: { onImportato: () => void }) {
  const [importazione, setImportazione] = useState(false);
  const [esportando, setEsportando] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);

  async function esporta() {
    setEsportando(true);
    setErrore(null);
    try {
      await esportaCsv();
    } catch (e) {
      setErrore(messaggio(e));
    } finally {
      setEsportando(false);
    }
  }

  return (
    <div className="entra mb-5">
      <div className="flex flex-wrap items-center gap-2">
        <Link
          href="/portafoglio/ubicazioni"
          className="inline-flex items-center justify-center rounded-full border border-linea bg-superficie-2 px-4 py-2 text-sm font-bold text-testo transition hover:bg-superficie-3"
        >
          Ubicazioni
        </Link>
        <Bottone variante="secondario" onClick={esporta} disabled={esportando}>
          {esportando ? "Preparo il file…" : "Esporta CSV"}
        </Bottone>
        <Bottone variante="secondario" onClick={() => setImportazione((v) => !v)}>
          {importazione ? "Chiudi importazione" : "Importa CSV"}
        </Bottone>
      </div>
      {errore && (
        <div className="mt-3">
          <Avviso tono="errore">{errore}</Avviso>
        </div>
      )}
      {importazione && <PannelloImportazione onImportato={onImportato} />}
    </div>
  );
}
