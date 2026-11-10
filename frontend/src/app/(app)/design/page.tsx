"use client";

// Guida visiva del design system: colori, tipografia e componenti base in un posto solo.
// Quando si aggiunge un componente in components/ui.tsx, va mostrato anche qui.

import { useState } from "react";
import { ImmagineProdotto, SlabGradata } from "@/components/articolo";
import { IconaCerca, IconaPiu } from "@/components/icone";
import { CaricamentoVault, MarchioLogo, ScrittaLogo } from "@/components/Logo";
import { RigaPosizione, TesseraPosizione } from "@/components/portafoglio";
import {
  Adesivo,
  Avviso,
  BadgeConfidenza,
  Bottone,
  Campo,
  Etichetta,
  Filtro,
  Kpi,
  Ticker,
  Pannello,
  Segnaposto,
  Selettore,
  Sparkline,
  TagCondizione,
  TagLingua,
  Variazione,
} from "@/components/ui";
import type { CartaDettaglio, ListaCarte } from "@/lib/api";
import type { RigaPortafoglio } from "@/lib/portafoglio";
import { immagine } from "@/lib/api";
import { useDati } from "@/lib/useDati";

// Le custodie delle società di grading e un prodotto sigillato, con immagini vere del catalogo.
const SLAB_DI_PROVA = [
  { societa: "PSA", voto: "10" },
  { societa: "PSA", voto: "9" },
  { societa: "BGS", voto: "9.5" },
  { societa: "BGS", voto: "10" },
  { societa: "CGC", voto: "9" },
  { societa: "SGC", voto: "9.5" },
  { societa: "GRAAD", voto: "10" },
  { societa: "AP", voto: "8" },
];

// Una posizione di esempio: come appare nelle viste "Gradate" e "Sigillati" del portafoglio.
function rigaDiProva(extra: Partial<RigaPortafoglio>): RigaPortafoglio {
  return {
    posizione_id: 0,
    carta_id: 0,
    codice: "",
    nome: "",
    copie: 1,
    lingua: "en",
    condizione: null,
    condizione_usata: "NM",
    tipo: "carta",
    grading: null,
    costo: "120.00",
    prezzo_unitario: "200.00",
    n_offerte: 5,
    data_prezzo: null,
    affidabilita: "media",
    valore: "200.00",
    profitto: "80.00",
    profitto_percentuale: "66.7",
    avvisi: [],
    immagine_url: null,
    rarita: null,
    set_nome: null,
    ubicazione: null,
    data_acquisto: null,
    creato_il: null,
    sbustata: false,
    foil: false,
    ...extra,
  };
}

function GradateESigillati() {
  const carta = useDati<CartaDettaglio>("/api/carte/1887");
  const prodotti = useDati<ListaCarte>("/api/carte?tipo=sigillati&limite=6&ordina=nome");
  return (
    <>
      <p className="mb-4 max-w-2xl text-sm text-tenue">
        Le carte gradate stanno dentro la custodia della società (etichetta con sigla, nome, codice
        e voto), senza effetto olografico. I prodotti sigillati si vedono interi, mai ritagliati. Le
        società di grading sono nominate solo per dire chi ha valutato la carta: le etichette sono
        stilizzate, non usano i loro loghi e non c&apos;è alcuna affiliazione.
      </p>
      <div className="quadretti grid grid-cols-2 gap-5 rounded-pannello border border-linea bg-superficie p-5 sm:grid-cols-4">
        {SLAB_DI_PROVA.map((s) => (
          <div key={`${s.societa}-${s.voto}`} className="flex flex-col items-center gap-2">
            <SlabGradata
              src={immagine(carta.dati?.immagine_url ?? null, "media")}
              alt={carta.dati?.nome ?? ""}
              societa={s.societa}
              voto={s.voto}
              nome={carta.dati?.nome ?? "Carta"}
              codice={carta.dati?.codice}
              className="w-36"
            />
            <span className="font-mono text-[11px] text-tenue">
              {s.societa} {s.voto}
            </span>
          </div>
        ))}
      </div>
      {carta.dati && prodotti.dati?.carte[2] && (
        <ul className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <TesseraPosizione
            riga={rigaDiProva({
              nome: carta.dati.nome,
              codice: carta.dati.codice,
              immagine_url: carta.dati.immagine_url,
              grading: "PSA 10",
            })}
          />
          <TesseraPosizione
            riga={rigaDiProva({
              nome: prodotti.dati.carte[2].nome,
              tipo: prodotti.dati.carte[2].tipo,
              immagine_url: prodotti.dati.carte[2].immagine_url,
              lingua: "ja",
              costo: "60.00",
              valore: "80.00",
              profitto: "20.00",
            })}
          />
        </ul>
      )}
      {carta.dati && prodotti.dati?.carte[2] && (
        <ul className="mt-5 space-y-2">
          <RigaPosizione
            riga={rigaDiProva({
              nome: carta.dati.nome,
              codice: carta.dati.codice,
              immagine_url: carta.dati.immagine_url,
              grading: "PSA 10",
            })}
          />
          <RigaPosizione
            riga={rigaDiProva({
              nome: prodotti.dati.carte[2].nome,
              tipo: prodotti.dati.carte[2].tipo,
              immagine_url: prodotti.dati.carte[2].immagine_url,
              lingua: "ja",
            })}
          />
        </ul>
      )}
      <div className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
        {prodotti.dati?.carte.map((p) => (
          <div key={p.id} className="flex flex-col gap-2">
            <ImmagineProdotto
              src={immagine(p.immagine_url, "media")}
              alt={p.nome}
              className="aspect-square w-full"
            />
            <span className="truncate text-[11px] text-tenue">{p.nome}</span>
          </div>
        ))}
      </div>
    </>
  );
}

const COLORI = [
  { nome: "fondo", uso: "Sfondo della pagina" },
  { nome: "superficie", uso: "Pannelli e tessere" },
  { nome: "superficie-2", uso: "Campi, blocchi interni" },
  { nome: "superficie-3", uso: "Hover, segnaposto" },
  { nome: "linea", uso: "Bordi e divisori" },
  { nome: "testo", uso: "Testo principale" },
  { nome: "tenue", uso: "Testo secondario" },
  { nome: "brand", uso: "Verde acido: azioni, valore, stato attivo" },
  { nome: "viola", uso: "Secondo accento, blocchi colorati" },
  { nome: "rosa", uso: "Adesivi e blocchi" },
  { nome: "pesca", uso: "Adesivi e blocchi" },
  { nome: "cielo", uso: "Adesivi e blocchi" },
  { nome: "su", uso: "Rialzi, NM, confidenza alta" },
  { nome: "giu", uso: "Ribassi, errori" },
  { nome: "avviso", uso: "Confidenza media, dati di esempio" },
  { nome: "vinted", uso: "Tutto ciò che viene da Vinted" },
];

const REGOLE = [
  "Tema scuro di base, chiaro dal pulsante in alto: si usano sempre i token, mai colori fissi (niente bg-slate-100 o #fff).",
  "Il verde acido è il colore principale; viola, rosa, pesca e cielo servono per i blocchi colorati e gli adesivi. Il rosso solo per ribassi ed errori.",
  "Stile street ma leggibile: al massimo uno o due elementi storti per zona (adesivi, carte in mano); i riquadri restano dritti e allineati, il testo lungo mai storto.",
  "Griglia Bento: pannelli con angoli da 24px, spazio di 16px tra loro, 4 colonne su PC, 2 su tablet, 1 su telefono.",
  "Titoli e numeri grandi in Bricolage Grotesque stretto e pesantissimo (classe titolo, spesso in maiuscolo); testo in Geist; codici carta in Geist Mono; Permanent Marker solo per gli adesivi scritti a mano.",
  "Ogni prezzo dice da dove viene (CardTrader, Vinted) e se è richiesto o venduto.",
  "Ogni schermata ha tre stati oltre ai dati: caricamento (Segnaposto), vuoto e errore (Avviso).",
];

function Titolo({ children }: { children: string }) {
  return <h2 className="titolo mb-4 mt-14 text-3xl uppercase first:mt-0">{children}</h2>;
}

export default function Design() {
  const [filtro, setFiltro] = useState(true);

  return (
    <main className="mx-auto w-full max-w-6xl">
      <div className="mb-8">
        <div className="mb-3">
          <Adesivo tono="viola" inclinazione={-4} mano>
            bozza n.2
          </Adesivo>
        </div>
        <h1 className="titolo text-6xl uppercase sm:text-8xl">Design system</h1>
        <p className="mt-4 max-w-2xl text-sm text-tenue">
          Stile &quot;street&quot;: nero, verde acido e blocchi colorati, adesivi un po&apos;
          storti, titoli enormi. Ispirazione: app bancarie giovani (KASH), app di carte (Pokedesk,
          PIKADEX), app di grading scure. I componenti stanno in{" "}
          <code className="font-mono text-testo">src/components/ui.tsx</code>, i colori in{" "}
          <code className="font-mono text-testo">src/app/globals.css</code>.
        </p>
      </div>

      <Titolo>Regole</Titolo>
      <Pannello>
        <ol className="list-decimal space-y-2 pl-5 text-sm text-tenue marker:text-brand-testo">
          {REGOLE.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ol>
      </Pannello>

      <Titolo>Colori</Titolo>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {COLORI.map((c) => (
          <div key={c.nome} className="overflow-hidden rounded-2xl border border-linea">
            <div className="h-16" style={{ background: `var(--${c.nome})` }} />
            <div className="bg-superficie p-3">
              <div className="font-mono text-xs font-semibold">{c.nome}</div>
              <div className="mt-0.5 text-[11px] text-tenue">{c.uso}</div>
            </div>
          </div>
        ))}
      </div>

      <Titolo>Tipografia</Titolo>
      <Pannello>
        <div className="space-y-4">
          <div className="flex flex-wrap items-baseline gap-4">
            <span className="w-28 text-xs text-spento">Prezzo 96</span>
            <span className="cifre titolo text-8xl text-brand-testo">3,18 €</span>
          </div>
          <div className="flex flex-wrap items-baseline gap-4">
            <span className="w-28 text-xs text-spento">Titolo 72</span>
            <span className="titolo text-7xl uppercase">Shanks</span>
          </div>
          <div className="flex flex-wrap items-baseline gap-4">
            <span className="w-28 text-xs text-spento">Adesivo</span>
            <span className="font-pennarello text-2xl">in salita!</span>
          </div>
          <div className="flex flex-wrap items-baseline gap-4">
            <span className="w-28 text-xs text-spento">Testo 14</span>
            <span className="text-sm">
              Il valore della tua collezione, al netto delle commissioni.
            </span>
          </div>
          <div className="flex flex-wrap items-baseline gap-4">
            <span className="w-28 text-xs text-spento">Codice 12</span>
            <span className="font-mono text-xs text-tenue">OP01-051 · SR · Alternate Art</span>
          </div>
        </div>
      </Pannello>

      <Titolo>Bottoni, campi e filtri</Titolo>
      <Pannello>
        <div className="flex flex-wrap items-center gap-3">
          <Bottone>
            <IconaPiu /> Aggiungi carta
          </Bottone>
          <Bottone variante="secondario">Secondario</Bottone>
          <Bottone variante="fantasma">Fantasma</Bottone>
          <Bottone disabled>Disattivato</Bottone>
        </div>
        <div className="mt-5 flex flex-wrap gap-3">
          <div className="relative min-w-64 flex-1">
            <IconaCerca className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-spento" />
            <Campo placeholder="Cerca per nome o codice" className="pl-11" />
          </div>
          <Selettore defaultValue="">
            <option value="">Tutti i set</option>
            <option>OP-01 Romance Dawn</option>
          </Selettore>
        </div>
        <div className="mt-5 flex flex-wrap gap-2">
          <Filtro attivo={filtro} onCambio={setFiltro}>
            Con prezzo CardTrader
          </Filtro>
          <Filtro attivo={!filtro} onCambio={(v) => setFiltro(!v)}>
            Con annunci Vinted
          </Filtro>
        </div>
      </Pannello>

      <Titolo>Tag e badge</Titolo>
      <Pannello>
        <div className="flex flex-wrap items-center gap-2">
          {["IT", "EN", "JP", "DE", "FR", "ES"].map((l) => (
            <TagLingua key={l} lingua={l} />
          ))}
          <span className="mx-2 h-5 w-px bg-linea" />
          {["NM", "EX", "GD", "LP"].map((c) => (
            <TagCondizione key={c} condizione={c} />
          ))}
          <span className="mx-2 h-5 w-px bg-linea" />
          <BadgeConfidenza livello="alta" />
          <BadgeConfidenza livello="media" />
          <BadgeConfidenza livello="bassa" />
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <Etichetta tono="brand">SR</Etichetta>
          <Etichetta tono="vinted">Vinted · 12</Etichetta>
          <Etichetta tono="avviso">dati di esempio</Etichetta>
          <Etichetta>Alternate Art</Etichetta>
          <Variazione percento={8.4} />
          <Variazione percento={-4.2} />
          <Sparkline valori={[3, 4, 3.5, 5, 4.8, 6]} />
          <Sparkline valori={[6, 5.5, 5.8, 4.9, 4.2, 4]} />
        </div>
      </Pannello>

      <Titolo>Adesivi e ticker</Titolo>
      <Pannello>
        <div className="flex flex-wrap items-center gap-4 py-2">
          <Adesivo tono="brand">Secret Rare</Adesivo>
          <Adesivo tono="viola" inclinazione={5}>
            Hot
          </Adesivo>
          <Adesivo tono="rosa" inclinazione={-2} mano>
            Alternate Art
          </Adesivo>
          <Adesivo tono="pesca" inclinazione={3} mano>
            dati di esempio
          </Adesivo>
          <Adesivo tono="cielo" inclinazione={-6}>
            Nuovo
          </Adesivo>
          <Adesivo tono="nero" inclinazione={4} mano>
            in salita!
          </Adesivo>
        </div>
        <div className="mt-6 overflow-hidden py-3">
          <Ticker
            voci={["Shanks EN € 10,15 ↗ 3%", "Luffy JP € 412 ↗ 8%", "Zoro EN € 94 ↘ 4%"].map(
              (v) => (
                <span key={v} className="px-2 text-sm font-semibold">
                  {v}
                </span>
              ),
            )}
          />
        </div>
      </Pannello>

      <Titolo>Marchio e caricamento</Titolo>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Pannello titolo="Logo Doki Doki">
          <div className="flex items-center gap-3 py-6">
            <MarchioLogo className="h-20 w-16" />
            <ScrittaLogo className="text-5xl" />
          </div>
          <p className="text-sm text-tenue">
            La carta-cassaforte, inclinata di -6°: colori fissi su ogni sfondo.
          </p>
        </Pannello>
        <Pannello titolo="Caricamento">
          <CaricamentoVault className="py-6" />
          <p className="text-sm text-tenue">
            Quando l&apos;app aspetta, la ruota del vault gira: un giro ogni 2,4 secondi.
          </p>
        </Pannello>
      </div>

      <Titolo>Riquadri Bento</Titolo>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi tono="brand" etichetta="Valore totale" valore="€ 2.934" sotto="↗ 27% in 30 giorni" />
        <Kpi tono="viola" etichetta="Costo" valore="€ 2.140" sotto="42 carte" />
        <Kpi tono="rosa" etichetta="Guadagno" valore="+€ 794" />
        <Kpi etichetta="Normale" valore="€ 2.537" sotto={<Variazione percento={37.1} />} />
        <Pannello tono="pesca" titolo="Pannello pesca" className="sm:col-span-2">
          <p className="text-sm">Anche i pannelli prendono un tono colorato.</p>
        </Pannello>
        <Pannello titolo="Pannello normale" className="sm:col-span-2">
          <p className="text-sm text-tenue">
            Il contenitore di tutto. Si allarga con col-span sulla griglia.
          </p>
        </Pannello>
      </div>

      <Titolo>Gradate e sigillati</Titolo>
      <GradateESigillati />

      <Titolo>Stati</Titolo>
      <div className="grid gap-3 sm:grid-cols-3">
        <Segnaposto className="h-24" />
        <Avviso>Nessuna carta trovata con questi filtri.</Avviso>
        <Avviso tono="errore">Il backend ha risposto 500. Il backend è acceso?</Avviso>
      </div>
    </main>
  );
}
