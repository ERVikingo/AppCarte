"use client";

// Struttura comune a tutte le pagine: barra laterale su PC, barra in basso su telefono.

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, Suspense, useEffect } from "react";
import {
  IconaAmici,
  IconaCarte,
  IconaDashboard,
  IconaFiera,
  IconaPortafoglio,
  IconaStella,
} from "./icone";
import { MarchioLogo, ScrittaLogo } from "./Logo";
import { useRichiesteInAttesa } from "@/lib/amici";
import { useScambiDaRispondere } from "@/lib/scambi";
import { registraServiceWorker, sincronizzaPush } from "@/lib/notifiche";
import { useSessione } from "@/lib/sessione";
import { Campanella } from "./Campanella";
import { InvitoNotifiche } from "./InvitoNotifiche";
import { MenuProfilo } from "./MenuProfilo";
import { classi } from "./ui";

type Voce = {
  href: string;
  testo: string;
  /** Nome nella barra in basso del telefono, se diverso. */
  breve?: string;
  icona: (p: { className?: string }) => ReactNode;
  presto?: boolean;
  /** Solo nella barra laterale: sul telefono la voce sta in alto, accanto alla campanella. */
  soloPc?: boolean;
};

const VOCI: Voce[] = [
  { href: "/", testo: "Dashboard", breve: "Home", icona: IconaDashboard },
  { href: "/carte", testo: "Catalogo", breve: "Cerca", icona: IconaCarte },
  { href: "/portafoglio", testo: "Portafoglio", icona: IconaPortafoglio },
  { href: "/wishlist", testo: "Wishlist", icona: IconaStella },
  { href: "/fiera", testo: "Fiera", icona: IconaFiera },
  { href: "/amici", testo: "Amici", icona: IconaAmici, soloPc: true },
];

function attiva(percorso: string, href: string): boolean {
  if (href === "/") return percorso === "/";
  // La scheda di una carta fa parte del catalogo.
  if (href === "/carte") return percorso.startsWith("/carte") || percorso.startsWith("/carta");
  // Il profilo di un collezionista e gli inviti fanno parte degli amici.
  if (href === "/amici")
    return ["/amici", "/u/", "/invito/", "/scambi"].some((p) => percorso.startsWith(p));
  return percorso.startsWith(href);
}

function Logo() {
  return (
    <Link href="/" className="group flex items-center gap-2" aria-label="Doki Doki, la dashboard">
      <MarchioLogo className="transition duration-300 group-hover:-rotate-12 group-hover:scale-110" />
      <ScrittaLogo />
    </Link>
  );
}

/** Voci della barra laterale (PC). */
function NavLaterale({ percorso }: { percorso: string }) {
  // Richieste d'amicizia e scambi che aspettano una tua risposta.
  const richieste = useRichiesteInAttesa() + useScambiDaRispondere();
  return (
    <>
      <nav className="mt-8 flex flex-col gap-1">
        {VOCI.map((v) => {
          const Ico = v.icona;
          const contenuto = (
            <>
              <Ico />
              <span className="flex-1">{v.testo}</span>
              {v.href === "/amici" && richieste > 0 && (
                <span
                  aria-label={`${richieste} ${richieste === 1 ? "cosa aspetta" : "cose aspettano"} una tua risposta`}
                  className="flex h-5 min-w-5 animate-pop items-center justify-center rounded-full border-2 border-ombra bg-rosa px-1 text-[10px] font-extrabold leading-none text-white"
                >
                  {richieste > 9 ? "9+" : richieste}
                </span>
              )}
              {v.presto && (
                <span className="rounded-full bg-superficie-3 px-1.5 py-0.5 text-[10px] text-spento">
                  presto
                </span>
              )}
            </>
          );
          const stile = "flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium";
          return v.presto ? (
            <span key={v.href} className={classi(stile, "cursor-default text-spento")}>
              {contenuto}
            </span>
          ) : (
            <Link
              key={v.href}
              href={v.href}
              className={classi(
                stile,
                "transition",
                attiva(percorso, v.href)
                  ? "-rotate-1 bg-brand font-bold text-su-brand"
                  : "text-tenue hover:bg-superficie-2 hover:text-testo",
              )}
            >
              {contenuto}
            </Link>
          );
        })}
      </nav>
    </>
  );
}

/** Barra in basso (telefono): Home, Cerca, Portafoglio. */
function NavMobile({ percorso }: { percorso: string }) {
  return (
    <>
      {/* Sfuma la pagina che scorre dietro la barra, invece di lasciarla spuntare ai lati. */}
      <div
        aria-hidden
        className="pointer-events-none fixed inset-x-0 bottom-0 z-10 h-[calc(6.5rem+env(safe-area-inset-bottom))] bg-gradient-to-t from-fondo from-25% to-transparent lg:hidden"
      />
      {/* Sta sopra la barra della Home dell'iPhone (env(safe-area-inset-bottom)), mai sotto. */}
      <nav
        aria-label="Sezioni"
        className="fixed inset-x-3 bottom-[max(0.75rem,env(safe-area-inset-bottom))] z-30 flex justify-around gap-0.5 rounded-2xl border border-linea bg-superficie p-1.5 shadow-[0_10px_30px_-8px_rgb(0_0_0/0.55)] lg:hidden"
      >
        {VOCI.filter((v) => !v.presto && !v.soloPc).map((v) => {
          const Ico = v.icona;
          const acceso = attiva(percorso, v.href);
          return (
            <Link
              key={v.href}
              href={v.href}
              aria-current={acceso ? "page" : undefined}
              // Toccando la sezione in cui sei già, la pagina torna in cima (come nelle app).
              onClick={() => {
                if (percorso === v.href) window.scrollTo({ top: 0, behavior: "smooth" });
              }}
              className={classi(
                "flex min-w-0 flex-1 flex-col items-center gap-0.5 rounded-xl py-2 text-[11px] font-medium transition-colors",
                acceso ? "bg-brand font-bold text-su-brand" : "text-tenue",
              )}
            >
              <Ico />
              {v.breve ?? v.testo}
            </Link>
          );
        })}
      </nav>
    </>
  );
}

// usePathname() è noto solo a richiesta: sta dentro <Suspense> così le pagine restano
// prerenderizzabili. Nel frattempo la navigazione si vede senza voce accesa.
function ConPercorso({ Nav }: { Nav: (p: { percorso: string }) => ReactNode }) {
  return <Nav percorso={usePathname()} />;
}

/** Amici accanto alla campanella, su PC e telefono: il numero dice cosa aspetta una risposta. */
function BottoneAmici() {
  const { utente } = useSessione();
  const daRispondere = useRichiesteInAttesa() + useScambiDaRispondere();
  if (!utente) return null;
  return (
    <Link
      href="/amici"
      aria-label={
        daRispondere > 0 ? `Amici e scambi, ${daRispondere} da rispondere` : "Amici e scambi"
      }
      title="Amici e scambi"
      className="relative flex h-11 w-11 items-center justify-center rounded-full border border-linea bg-superficie text-tenue transition hover:-rotate-6 hover:text-testo"
    >
      <IconaAmici className="h-5 w-5" />
      {daRispondere > 0 && (
        <span className="absolute -right-1 -top-1 flex h-5 min-w-5 animate-pop items-center justify-center rounded-full border-2 border-ombra bg-rosa px-1 text-[10px] font-extrabold leading-none text-white">
          {daRispondere > 9 ? "9+" : daRispondere}
        </span>
      )}
    </Link>
  );
}

/** Per chi non ha fatto l'accesso: un invito discreto accanto all'avatar. */
function InvitoAccesso() {
  const { fase } = useSessione();
  if (fase !== "ospite") return null;
  return (
    <Link
      href="/registrati"
      className="hidden rounded-full border-2 border-ombra bg-brand px-4 py-2 text-xs font-bold text-su-brand shadow-[2px_2px_0_0_var(--ombra)] transition hover:-translate-y-px sm:block"
    >
      Crea il tuo account
    </Link>
  );
}

/** Chi ha l'account ma non ha finito il primo avvio ci viene riportato. */
function ControlloPrimoAvvio() {
  const { utente } = useSessione();
  const router = useRouter();
  const daCompletare = utente !== null && !utente.onboarding_completato;
  useEffect(() => {
    if (daCompletare) router.replace("/benvenuto");
  }, [daCompletare, router]);
  return null;
}

/** Il service worker mostra le notifiche push anche a sito chiuso (public/sw.js). */
function ServiceWorker() {
  const { utente } = useSessione();
  const utenteId = utente?.id ?? null;
  useEffect(() => {
    registraServiceWorker()?.catch(() => null);
  }, []);
  // A ogni accesso il dispositivo già iscritto si ripresenta al backend (vedi sincronizzaPush).
  useEffect(() => {
    if (utenteId !== null) sincronizzaPush().catch(() => null);
  }, [utenteId]);
  return null;
}

export function Guscio({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh">
      <ControlloPrimoAvvio />
      <ServiceWorker />
      <InvitoNotifiche />
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-linea bg-superficie px-4 py-6 lg:flex">
        <div className="px-2">
          <Logo />
        </div>
        <Suspense fallback={<NavLaterale percorso="" />}>
          <ConPercorso Nav={NavLaterale} />
        </Suspense>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Installata su iPhone la pagina arriva sotto l'orologio: la testata gli lascia posto. */}
        <header className="sticky top-0 z-20 flex items-center justify-between gap-3 border-b border-linea bg-fondo pb-3 pl-[max(1rem,env(safe-area-inset-left))] pr-[max(1rem,env(safe-area-inset-right))] pt-[max(0.75rem,env(safe-area-inset-top))] lg:px-8">
          <div className="lg:hidden">
            <Logo />
          </div>
          <div className="ml-auto flex items-center gap-2">
            <InvitoAccesso />
            <BottoneAmici />
            <Campanella />
            <MenuProfilo />
          </div>
        </header>

        <div className="flex-1 pb-[calc(7rem+env(safe-area-inset-bottom))] pl-[max(1rem,env(safe-area-inset-left))] pr-[max(1rem,env(safe-area-inset-right))] pt-6 lg:px-8 lg:pb-10">
          {children}
        </div>
      </div>

      <Suspense fallback={<NavMobile percorso="" />}>
        <ConPercorso Nav={NavMobile} />
      </Suspense>
    </div>
  );
}
