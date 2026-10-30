// Service worker del sito.
// 1. Mostra le notifiche push degli avvisi di prezzo, anche ad app chiusa. Il backend
//    (app/notifiche/push.py) manda JSON: { titolo, testo, url, tag }.
// 2. Modalità fiera senza rete: tiene una copia della pagina /fiera, del codice del sito e delle
//    immagini delle carte. Sempre prima la rete (così non si vede mai una versione vecchia del
//    sito), la copia solo quando la rete non c'è. I dati della lista li tiene la pagina stessa
//    (localStorage, vedi src/lib/fiera.ts); le API del backend qui non passano.

const PAGINE = "carte-pagine-v1";
const STATICI = "carte-statici-v1";
const IMMAGINI = "carte-immagini-v1";
const CACHE_ATTIVE = [PAGINE, STATICI, IMMAGINI];
const MAX_STATICI = 300;
const MAX_IMMAGINI = 400;

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (evento) =>
  evento.waitUntil(
    (async () => {
      for (const nome of await caches.keys()) {
        if (!CACHE_ATTIVE.includes(nome)) await caches.delete(nome);
      }
      await self.clients.claim();
    })(),
  ),
);

async function pota(nome, massimo) {
  const cache = await caches.open(nome);
  const chiavi = await cache.keys();
  for (const vecchia of chiavi.slice(0, Math.max(0, chiavi.length - massimo))) {
    await cache.delete(vecchia);
  }
}

/** Prima la rete; se risponde si aggiorna la copia, se non c'è si usa la copia. */
async function primaLaRete(richiesta, nomeCache, massimo) {
  const cache = await caches.open(nomeCache);
  try {
    const risposta = await fetch(richiesta);
    if (risposta.ok) {
      await cache.put(richiesta, risposta.clone());
      if (massimo) pota(nomeCache, massimo);
    }
    return risposta;
  } catch (errore) {
    const copia = await cache.match(richiesta, { ignoreVary: true });
    if (copia) return copia;
    throw errore;
  }
}

/** Immagini delle carte: non cambiano mai, quindi prima la copia. */
async function primaLaCopia(richiesta) {
  const cache = await caches.open(IMMAGINI);
  const copia = await cache.match(richiesta);
  if (copia) return copia;
  const risposta = await fetch(richiesta);
  // Le immagini di CardTrader arrivano "opache" (altro sito): si possono tenere lo stesso.
  if (risposta.ok || risposta.type === "opaque") {
    await cache.put(richiesta, risposta.clone());
    pota(IMMAGINI, MAX_IMMAGINI);
  }
  return risposta;
}

function paginaFiera(url) {
  return url.pathname === "/fiera" || url.pathname.startsWith("/fiera/");
}

self.addEventListener("fetch", (evento) => {
  const richiesta = evento.request;
  if (richiesta.method !== "GET") return;
  const url = new URL(richiesta.url);

  if (richiesta.mode === "navigate") {
    if (url.origin !== self.location.origin) return;
    evento.respondWith(
      (async () => {
        try {
          return paginaFiera(url) ? await primaLaRete(richiesta, PAGINE) : await fetch(richiesta);
        } catch (errore) {
          // Senza rete qualsiasi pagina porta alla fiera, se è già stata aperta una volta.
          const fiera = await (await caches.open(PAGINE)).match("/fiera", { ignoreSearch: true });
          if (fiera) return fiera;
          throw errore;
        }
      })(),
    );
    return;
  }

  if (url.origin === self.location.origin) {
    if (
      url.pathname.startsWith("/_next/static/") ||
      url.pathname.startsWith("/icone/") ||
      url.pathname === "/manifest.webmanifest" ||
      url.pathname === "/icon.svg"
    ) {
      evento.respondWith(primaLaRete(richiesta, STATICI, MAX_STATICI));
    }
    return;
  }

  if (richiesta.destination === "image" && url.hostname.endsWith("cardtrader.com")) {
    evento.respondWith(primaLaCopia(richiesta));
  }
});

self.addEventListener("push", (evento) => {
  let dati = {};
  try {
    dati = evento.data ? evento.data.json() : {};
  } catch {
    dati = { testo: evento.data ? evento.data.text() : "" };
  }
  const titolo = dati.titolo || "Doki Doki";
  evento.waitUntil(
    self.registration.showNotification(titolo, {
      body: dati.testo || "",
      icon: "/icone/icona-192.png",
      badge: "/icone/badge-96.png",
      tag: dati.tag || undefined,
      renotify: Boolean(dati.tag),
      data: { url: dati.url || "/" },
    }),
  );
});

// Tocco sulla notifica: porta in primo piano una scheda del sito già aperta, o ne apre una.
self.addEventListener("notificationclick", (evento) => {
  evento.notification.close();
  const url = new URL(evento.notification.data?.url || "/", self.location.origin).href;
  evento.waitUntil(
    (async () => {
      const finestre = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
      for (const finestra of finestre) {
        if (new URL(finestra.url).origin === self.location.origin && "focus" in finestra) {
          await finestra.focus();
          if ("navigate" in finestra) await finestra.navigate(url);
          return;
        }
      }
      await self.clients.openWindow(url);
    })(),
  );
});
