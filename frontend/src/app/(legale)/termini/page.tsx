import Link from "next/link";
import { Blocco, Elenco, PaginaLegale } from "@/components/legale";
import { TITOLARE } from "@/lib/legale";

export const metadata = { title: "Termini d'uso · Doki Doki" };

export default function PaginaTermini() {
  return (
    <PaginaLegale titolo="Termini d'uso">
      <Blocco titolo="Cos'è Doki Doki">
        <p>
          Doki Doki è un&apos;app per collezionisti di carte (per ora One Piece TCG): tiene
          l&apos;elenco delle tue carte, ti mostra il loro valore stimato, ti avvisa quando una
          carta della wishlist scende di prezzo e ti fa confrontare e scambiare carte con gli amici.
          È un progetto indipendente di {TITOLARE}, ancora in versione di prova.
        </p>
      </Blocco>

      <Blocco titolo="Il tuo account">
        <Elenco>
          <li>Per usare l&apos;app crei un account con email e password. Ne sei responsabile.</li>
          <li>Hai almeno 14 anni e dai dati veri: un&apos;email tua e un nome che puoi usare.</li>
          <li>Tieni la password per te. Se sospetti che qualcuno l&apos;abbia, cambiala.</li>
          <li>Puoi eliminare l&apos;account quando vuoi dal profilo, con tutti i tuoi dati.</li>
        </Elenco>
      </Blocco>

      <Blocco titolo="Come ci si comporta">
        <p>Non usare Doki Doki per:</p>
        <Elenco>
          <li>offendere, molestare o minacciare altre persone, o scegliere nomi offensivi;</li>
          <li>fingerti qualcun altro o usare un nome che sembri dell&apos;app o dello staff;</li>
          <li>fare spam con richieste d&apos;amicizia o proposte di scambio;</li>
          <li>
            cercare di entrare in account altrui, di aggirare i limiti o di raccogliere dati degli
            altri utenti;
          </li>
          <li>caricare foto che non puoi usare o che non c&apos;entrano con una foto profilo.</li>
        </Elenco>
        <p>
          Possiamo sospendere o chiudere gli account che lo fanno. Puoi bloccare chiunque ti dia
          fastidio dalla pagina Amici.
        </p>
      </Blocco>

      <Blocco titolo="Prezzi e valori: sono stime">
        <p>
          I prezzi e il valore della collezione sono <strong className="text-testo">stime</strong>{" "}
          calcolate da fonti esterne e possono essere sbagliati, vecchi o incompleti. Non sono
          offerte, perizie né consigli d&apos;acquisto, di vendita o di investimento. Prima di
          comprare, vendere o scambiare carte controlla sempre il prezzo vero sul mercato che usi.
        </p>
      </Blocco>

      <Blocco titolo="Gli scambi tra amici">
        <p>
          Doki Doki ti aiuta a mettervi d&apos;accordo su uno scambio, ma non è parte
          dell&apos;accordo: non incassa, non spedisce, non controlla le carte e non garantisce
          nessuno. Gli scambi e i pagamenti avvengono tra voi, sotto la vostra responsabilità.
          Scambia di persona o con persone di cui ti fidi.
        </p>
      </Blocco>

      <Blocco titolo="I tuoi contenuti">
        <p>
          I dati che inserisci restano tuoi. Ci dai solo il permesso di conservarli e di mostrarli
          alle persone che hai scelto, nei modi che hai scelto, per far funzionare l&apos;app. Come
          li trattiamo è spiegato nell&apos;
          <Link href="/privacy" className="font-semibold text-testo underline">
            informativa privacy
          </Link>
          .
        </p>
      </Blocco>

      <Blocco titolo="Versione di prova e limiti">
        <p>
          Doki Doki è in prova: può avere errori, cambiare o fermarsi, anche senza preavviso.
          Facciamo il possibile per non perdere i tuoi dati, ma non possiamo garantire che il
          servizio sia sempre disponibile. Nei limiti consentiti dalla legge, non rispondiamo dei
          danni causati da errori dell&apos;app, da prezzi sbagliati o da decisioni prese in base a
          essi. Restano fermi i tuoi diritti di consumatore che la legge non permette di togliere.
        </p>
      </Blocco>

      <Blocco titolo="Marchi">
        <p>
          Doki Doki non è un prodotto ufficiale. Per marchi, nomi e immagini delle carte vedi{" "}
          <Link href="/note-legali" className="font-semibold text-testo underline">
            marchi e note legali
          </Link>
          .
        </p>
      </Blocco>

      <Blocco titolo="Cambiamenti e legge applicabile">
        <p>
          Possiamo aggiornare questi termini: se il cambiamento è importante te lo diciamo
          nell&apos;app e, se serve, ti chiediamo di accettare di nuovo. Valgono le leggi italiane,
          salvo le norme a tutela del consumatore del tuo Paese di residenza.
        </p>
      </Blocco>
    </PaginaLegale>
  );
}
