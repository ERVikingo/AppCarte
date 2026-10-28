"""Preparazione della foto profilo caricata dall'utente.

L'immagine non si salva mai così come arriva: si apre con Pillow, si ritaglia al centro in un
quadrato, si rimpicciolisce a LATO x LATO e si ricodifica in WebP. Così:
- spariscono i metadati (EXIF), compresa la posizione GPS delle foto fatte col telefono;
- un file che finge di essere un'immagine, o costruito per attaccare chi la apre, non passa;
- tutte le foto pesano poco (qualche decina di KB) e hanno la stessa forma.
"""

import io

from PIL import Image, ImageOps, UnidentifiedImageError

LATO = 256
MAX_BYTE = 5 * 1024 * 1024  # 5 MB: una foto del telefono ci sta, un file enorme no
MAX_PIXEL = 40_000_000  # oltre, Pillow si ferma (difesa dalle "bombe" di decompressione)
FORMATI_AMMESSI = {"JPEG", "PNG", "WEBP", "GIF"}
TIPO_USCITA = "image/webp"


class FotoNonValida(ValueError):
    """La foto non si può usare: il messaggio è pronto da mostrare all'utente."""


def prepara(contenuto: bytes) -> bytes:
    """Restituisce la foto pronta (WebP quadrato LATO x LATO) o solleva FotoNonValida."""
    if not contenuto:
        raise FotoNonValida("Il file è vuoto.")
    if len(contenuto) > MAX_BYTE:
        raise FotoNonValida("La foto è troppo pesante (massimo 5 MB).")

    Image.MAX_IMAGE_PIXELS = MAX_PIXEL
    try:
        with Image.open(io.BytesIO(contenuto)) as originale:
            if originale.format not in FORMATI_AMMESSI:
                raise FotoNonValida("Formato non supportato: usa JPG, PNG, WebP o GIF.")
            originale.load()
            # Le foto del telefono sono spesso salvate ruotate, con l'orientamento negli EXIF.
            immagine = ImageOps.exif_transpose(originale)
            immagine = immagine.convert("RGB")  # niente trasparenza né animazioni
            quadrata = ImageOps.fit(immagine, (LATO, LATO), Image.Resampling.LANCZOS)
    except FotoNonValida:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
        raise FotoNonValida("Il file non è un'immagine valida.") from None

    uscita = io.BytesIO()
    quadrata.save(uscita, format="WEBP", quality=85, method=6)
    return uscita.getvalue()
