import Link from "next/link";
import { Blocco, Elenco, PaginaLegale } from "@/components/legale";
import { EMAIL_PRIVACY, TITOLARE } from "@/lib/legale";

export const metadata = { title: "Informativa privacy · Doki Doki" };

export default function PaginaPrivacy() {
  return (
    <PaginaLegale titolo="Informativa privacy">
      <Blocco titolo="Chi siamo">
        <p>
          Doki Doki è un progetto indipendente, gestito da {TITOLARE}, che decide come e perché
          vengono trattati i tuoi dati (titolare del trattamento, ai sensi del Regolamento UE
          2016/679, il GDPR).
          {EMAIL_PRIVACY ? (
            <>
              {" "}
              Per qualsiasi domanda sui tuoi dati scrivi a{" "}
              <a href={`mailto:${EMAIL_PRIVACY}`} className="font-semibold text-testo underline">
                {EMAIL_PRIVACY}
              </a>
              .
            </>
          ) : (
            <> I diritti principali li esegui da solo, dal tuo profilo (vedi sotto).</>
          )}
        </p>
      </Blocco>

      <Blocco titolo="Quali dati raccogliamo">
        <Elenco>
          <li>
            <strong className="text-testo">Account:</strong> email, nome, nome utente e password. La
            password non si legge né si recupera: la conserviamo solo in forma cifrata (hash).
          </li>
          <li>
            <strong className="text-testo">Foto profilo</strong>, se la carichi.
          </li>
          <li>
            <strong className="text-testo">La tua collezione:</strong> le carte che possiedi, con
            quantità, lingua, condizione, quanto le hai pagate, spese, date, note, dove le tieni e
            le vendite; e la wishlist con i prezzi che ti interessano.
          </li>
          <li>
            <strong className="text-testo">Amici e scambi:</strong> richieste d&apos;amicizia,
            amici, persone bloccate, inviti e scambi proposti o conclusi.
          </li>
          <li>
            <strong className="text-testo">Preferenze:</strong> giochi e lingue scelti, chi può
            vedere cosa del tuo profilo, quali notifiche vuoi.
          </li>
          <li>
            <strong className="text-testo">Notifiche:</strong> le notifiche che ricevi e, se le
            attivi, un identificativo del tuo dispositivo fornito dal browser per le notifiche push.
          </li>
          <li>
            <strong className="text-testo">Prova del consenso:</strong> quando hai accettato termini
            e informativa, e quale versione.
          </li>
          <li>
            <strong className="text-testo">Dati tecnici:</strong> il tuo indirizzo IP, per pochi
            minuti, solo per fermare chi prova a indovinare le password o a fare troppe richieste.
            Non lo salviamo nel tuo profilo.
          </li>
        </Elenco>
        <p>
          Non usiamo cookie di tracciamento, pubblicità né strumenti di analisi. Il codice che ti
          tiene collegato sta nella memoria del tuo browser (localStorage) ed è necessario al
          funzionamento: per questo non serve un banner dei cookie.
        </p>
      </Blocco>

      <Blocco titolo="Perché li usiamo">
        <Elenco>
          <li>
            <strong className="text-testo">Per darti il servizio</strong> (art. 6.1.b GDPR):
            account, collezione, valore, wishlist, amici e scambi. Senza questi dati l&apos;app non
            funziona.
          </li>
          <li>
            <strong className="text-testo">Con il tuo consenso</strong> (art. 6.1.a): le notifiche
            push, che attivi tu e spegni quando vuoi.
          </li>
          <li>
            <strong className="text-testo">Per la sicurezza</strong> (art. 6.1.f, legittimo
            interesse): limiti ai tentativi e protezione contro gli abusi.
          </li>
        </Elenco>
        <p>
          Non vendiamo i tuoi dati, non li usiamo per profilarti e non prendiamo decisioni
          automatiche su di te.
        </p>
      </Blocco>

      <Blocco titolo="Chi vede cosa">
        <p>
          Per ogni dato scegli tu: solo io, amici o tutti. Di partenza è tutto privato, anche per
          gli amici. Quanto hai pagato una carta è visibile solo se mostri anche le carte, e
          l&apos;email non si vede mai. Puoi vedere in anteprima come ti vedono gli amici e gli
          altri, dal tuo profilo.
        </p>
      </Blocco>

      <Blocco titolo="Chi li tratta per nostro conto">
        <p>
          Usiamo fornitori che conservano o trasmettono i dati solo per far funzionare il servizio:
          Vercel (il sito), Render (il server), Supabase (il database) e un servizio per
          l&apos;invio delle email, ad esempio per recuperare la password. Alcuni possono trattare
          dati fuori dallo Spazio Economico Europeo: in quel caso si basano sulle garanzie previste
          dal GDPR (come le clausole contrattuali standard).
        </p>
      </Blocco>

      <Blocco titolo="Per quanto tempo">
        <p>
          Finché hai l&apos;account. Se lo elimini, cancelliamo subito tutti i tuoi dati dal
          database. Eventuali copie di sicurezza dei fornitori vengono sovrascritte nei loro tempi
          ordinari. Le richieste d&apos;amicizia e le notifiche spariscono insieme all&apos;account.
        </p>
      </Blocco>

      <Blocco titolo="I tuoi diritti">
        <p>Puoi in qualsiasi momento:</p>
        <Elenco>
          <li>
            <strong className="text-testo">scaricare tutti i tuoi dati</strong> in un file (accesso
            e portabilità);
          </li>
          <li>
            <strong className="text-testo">eliminare l&apos;account</strong> e tutti i dati
            (cancellazione);
          </li>
          <li>
            correggere nome, nome utente e foto, e cambiare chi vede cosa (rettifica e limitazione);
          </li>
          <li>spegnere le notifiche e togliere il consenso.</li>
        </Elenco>
        <p>
          Trovi tutto nel{" "}
          <Link href="/profilo" className="font-semibold text-testo underline">
            tuo profilo
          </Link>
          , nella sezione &quot;I tuoi dati&quot;.
          {EMAIL_PRIVACY && <> Per altre richieste, o per opporti al trattamento, scrivici.</>} Se
          pensi che i tuoi dati non siano trattati correttamente, hai il diritto di fare reclamo al
          Garante per la protezione dei dati personali (garanteprivacy.it).
        </p>
      </Blocco>

      <Blocco titolo="Età minima">
        <p>
          Doki Doki è pensata per chi ha almeno 14 anni. Sotto i 14 anni in Italia serve il consenso
          di un genitore: se pensi che un minore si sia iscritto senza, avvisaci e cancelleremo
          l&apos;account.
        </p>
      </Blocco>

      <Blocco titolo="Cambiamenti">
        <p>
          Se questa informativa cambia in modo importante, te lo diciamo nell&apos;app. La data in
          alto dice quando è stata aggiornata l&apos;ultima volta.
        </p>
      </Blocco>
    </PaginaLegale>
  );
}
