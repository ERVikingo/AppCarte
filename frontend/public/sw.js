// Service worker del sito: mostra le notifiche push degli avvisi di prezzo, anche ad app chiusa.
// Il backend (app/notifiche/push.py) manda JSON: { titolo, testo, url, tag }.
// Niente cache delle pagine: serve solo alle notifiche.

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (evento) => evento.waitUntil(self.clients.claim()));

self.addEventListener("push", (evento) => {
  let dati = {};
  try {
    dati = evento.data ? evento.data.json() : {};
  } catch {
    dati = { testo: evento.data ? evento.data.text() : "" };
  }
  const titolo = dati.titolo || "Carte";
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
