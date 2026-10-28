"""Genera le chiavi VAPID per le notifiche push e stampa la riga da mettere nel file .env.

    python -m scripts.chiavi_push

Va fatto una volta sola per ambiente: cambiare la chiave dopo obbliga ogni dispositivo a
riattivare le notifiche. La chiave privata è un segreto come SECRET_KEY: non va nel repository.
"""

from app.notifiche.push import genera_chiavi


def main() -> None:
    privata, pubblica = genera_chiavi()
    print("Aggiungi al file .env nella radice del progetto:\n")
    print(f"VAPID_PRIVATE_KEY={privata}")
    print(f"\n(chiave pubblica, la ricava da sola il backend: {pubblica})")


if __name__ == "__main__":
    main()
