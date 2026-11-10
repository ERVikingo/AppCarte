import { Blocco, Elenco, PaginaLegale } from "@/components/legale";

export const metadata = { title: "Marchi e note legali · Doki Doki" };

export default function PaginaNoteLegali() {
  return (
    <PaginaLegale titolo="Marchi e note legali">
      <Blocco titolo="Un progetto indipendente">
        <p>
          Doki Doki è un progetto indipendente, fatto da un collezionista per i collezionisti.{" "}
          <strong className="text-testo">Non è affiliato, sponsorizzato né approvato</strong> da
          Bandai, Shueisha, Toei Animation, Eiichiro Oda né da nessun altro titolare dei diritti di
          One Piece.
        </p>
      </Blocco>

      <Blocco titolo="Marchi e immagini">
        <p>
          One Piece, One Piece Card Game e i nomi, i personaggi, i loghi e le immagini delle carte
          sono marchi e opere dei rispettivi titolari. Compaiono nell&apos;app solo per identificare
          le carte che ogni utente possiede o cerca, a scopo informativo. Se sei un titolare dei
          diritti e vuoi che qualcosa venga modificato o tolto, scrivici e lo facciamo.
        </p>
      </Blocco>

      <Blocco titolo="Da dove arrivano i prezzi">
        <p>
          I prezzi di riferimento arrivano da CardTrader. Nelle schede delle carte mostriamo anche
          annunci pubblici in vendita su Vinted ed eBay.it, con titolo, prezzo e link
          all&apos;annuncio originale, per confrontare i prezzi richiesti in Italia: non mostriamo i
          nomi dei venditori né le loro foto. Doki Doki non è collegata a questi siti, che sono
          marchi dei rispettivi proprietari, e gli annunci restano loro.
        </p>
        <p>
          Sono stime, non offerte. Possono differire dal prezzo che trovi davvero e non sono un
          consiglio di acquisto, vendita o investimento.
        </p>
      </Blocco>

      <Blocco titolo="Nessun consiglio finanziario">
        <Elenco>
          <li>Il valore della collezione è una stima indicativa.</li>
          <li>Doki Doki non dà consigli finanziari né fiscali.</li>
          <li>
            Se vendi con regolarità, o con guadagno, informati su come devi dichiararlo: non lo fa
            l&apos;app per te.
          </li>
        </Elenco>
      </Blocco>

      <Blocco titolo="Segnalazioni">
        <p>
          Per segnalare un contenuto, un abuso o un errore, o per qualsiasi richiesta legale,
          scrivici dai canali della versione di prova, o con l&apos;indirizzo indicato
          nell&apos;informativa privacy, se presente.
        </p>
      </Blocco>
    </PaginaLegale>
  );
}
