"use client";

// Profilo pubblico di un collezionista (/u/redeipirati): solo ciò che ha scelto di mostrare.
// Foto, nickname, giochi e da quando colleziona ci sono sempre; il valore e il numero di carte
// solo se la sua privacy lo permette. L'email non arriva nemmeno al browser.

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { TestaPagina, ordine } from "@/components/portafoglio";
import { Adesivo, Avviso, Pannello, Segnaposto } from "@/components/ui";
import { API_URL, type GiocoConConteggio } from "@/lib/api";
import { useSoldi } from "@/lib/preferenze";
import { ErroreAccesso, chiama, useSessione } from "@/lib/sessione";
import { useDati } from "@/lib/useDati";

type ProfiloPubblico = {
  id: number;
  username: string;
  nome: string | null;
  foto_url: string | null;
  collezionista_dal: string;
  giochi: string[];
  valore_totale: string | null;
  n_carte: number | null;
  amicizia: { stato: string };
  e_il_mio: boolean;
};

type Stato = { nome: string; profilo: ProfiloPubblico | null; errore: string | null };

function useProfiloPubblico(nome: string, token: string) {
  const [stato, setStato] = useState<Stato | null>(null);
  useEffect(() => {
    let annullato = false;
    chiama<ProfiloPubblico>(`/api/profili/${encodeURIComponent(nome)}`)
      .then((profilo) => !annullato && setStato({ nome, profilo, errore: null }))
      .catch((e: unknown) => {
        if (annullato) return;
        setStato({
          nome,
          profilo: null,
          errore:
            e instanceof ErroreAccesso && e.stato === 404
              ? "Non esiste nessun collezionista con questo nome utente."
              : "Non riesco a caricare il profilo: controlla la connessione e riprova.",
        });
      });
    return () => {
      annullato = true;
    };
    // `token` cambia quando l'utente accede o esce: il rapporto con chi guarda va riletto.
  }, [nome, token]);
  const pronto = stato?.nome === nome;
  return {
    profilo: pronto ? stato.profilo : null,
    errore: pronto ? stato.errore : null,
    caricamento: !pronto,
  };
}

/** "ottobre 2026" */
function dal(data: string): string {
  return new Date(data).toLocaleDateString("it-IT", { month: "long", year: "numeric" });
}

export default function PaginaProfiloPubblico() {
  const { nomeutente } = useParams<{ nomeutente: string }>();
  const { fase, utente } = useSessione();
  const soldi = useSoldi();
  const giochi = useDati<GiocoConConteggio[]>("/api/giochi");
  // Si aspetta che la sessione sia verificata, così la prima lettura porta già il token.
  const token = fase === "verifica" ? "" : String(utente?.id ?? "ospite");
  const { profilo, errore, caricamento } = useProfiloPubblico(
    decodeURIComponent(nomeutente),
    fase === "verifica" ? "attesa" : token,
  );

  const nomiGiochi = new Map((giochi.dati ?? []).map((g) => [g.codice, g.nome]));

  return (
    <main className="mx-auto w-full max-w-xl">
      <TestaPagina indietro="/" titolo="Profilo collezionista" />
      {(caricamento || fase === "verifica") && !errore && <Segnaposto className="h-72" />}
      {errore && <Avviso tono="errore">{errore}</Avviso>}
      {profilo && fase !== "verifica" && (
        <div className="space-y-4">
          <Pannello className="entra quadretti flex items-center gap-5">
            <span className="grana flex h-24 w-24 shrink-0 -rotate-3 items-center justify-center overflow-hidden rounded-3xl border-2 border-ombra bg-rosa text-4xl font-extrabold text-[#111] shadow-[4px_4px_0_0_var(--ombra)]">
              {profilo.foto_url ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={`${API_URL}${profilo.foto_url}`}
                  alt=""
                  className="h-full w-full object-cover"
                  draggable={false}
                />
              ) : (
                <span className="titolo">
                  {(profilo.nome ?? profilo.username)[0].toUpperCase()}
                </span>
              )}
            </span>
            <div className="min-w-0">
              <h1 className="titolo truncate text-3xl">{profilo.nome ?? profilo.username}</h1>
              <div className="truncate font-mono text-sm text-tenue">@{profilo.username}</div>
              <div className="mt-2 text-xs text-tenue">
                Colleziona dal {dal(profilo.collezionista_dal)}
              </div>
              {profilo.e_il_mio && (
                <div className="mt-2">
                  <Adesivo tono="brand">Il tuo profilo</Adesivo>
                </div>
              )}
            </div>
          </Pannello>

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
          {profilo.valore_totale === null && profilo.n_carte === null && (
            <p className="entra px-1 text-xs text-spento" style={ordine(2)}>
              {profilo.e_il_mio
                ? "Il valore e le carte non si vedono: puoi mostrarli dalla privacy del tuo profilo."
                : "Questo collezionista tiene privati i numeri della collezione."}
            </p>
          )}
        </div>
      )}
    </main>
  );
}
