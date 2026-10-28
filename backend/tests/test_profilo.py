"""Nickname e foto profilo (/api/accesso/io/nome, /api/accesso/io/foto, /api/foto/{chiave})."""

# Le fixture (db, client, chiave) sono quelle dei test di accesso: ruff le vede come ridefinite.
# ruff: noqa: F811

import io

import pytest
from PIL import Image

from app.foto_profilo import LATO, MAX_BYTE
from tests.test_accesso import chiave, client, db, intestazione, registra  # noqa: F401


def immagine(formato="JPEG", lato=(800, 600), exif_gps=False) -> bytes:
    foto = Image.new("RGB", lato, (200, 255, 46))
    uscita = io.BytesIO()
    if exif_gps:
        exif = Image.Exif()
        exif[0x8825] = {2: (45.0, 28.0, 0.0)}  # GPSInfo: una latitudine qualsiasi
        foto.save(uscita, format=formato, exif=exif)
    else:
        foto.save(uscita, format=formato)
    return uscita.getvalue()


def token(client):
    return registra(client).json()["token"]


def carica(client, tok, contenuto, tipo="image/jpeg"):
    return client.put(
        "/api/accesso/io/foto",
        content=contenuto,
        headers={**intestazione(tok), "Content-Type": tipo},
    )


def test_cambio_nickname(client):
    tok = token(client)
    r = client.put(
        "/api/accesso/io/nome", json={"nome": "  Rufy   del  Mare "}, headers=intestazione(tok)
    )
    assert r.status_code == 200
    assert r.json()["nome"] == "Rufy del Mare"
    assert (
        client.get("/api/accesso/io", headers=intestazione(tok)).json()["nome"] == "Rufy del Mare"
    )


@pytest.mark.parametrize("nome", ["", "a", "x" * 31, "ciao\x00"])
def test_nickname_non_valido(client, nome):
    tok = token(client)
    r = client.put("/api/accesso/io/nome", json={"nome": nome}, headers=intestazione(tok))
    assert r.status_code == 422


def test_nickname_richiede_accesso(client):
    assert client.put("/api/accesso/io/nome", json={"nome": "Rufy"}).status_code == 401


def test_foto_ritagliata_ricodificata_e_senza_gps(client):
    tok = token(client)
    r = carica(client, tok, immagine(exif_gps=True))
    assert r.status_code == 200
    url = r.json()["foto_url"]
    assert url.startswith("/api/foto/")

    servita = client.get(url)  # senza token: un <img> non può mandarlo
    assert servita.status_code == 200
    assert servita.headers["content-type"] == "image/webp"
    assert "immutable" in servita.headers["cache-control"]
    with Image.open(io.BytesIO(servita.content)) as foto:
        assert foto.size == (LATO, LATO)
        assert foto.format == "WEBP"
        assert 0x8825 not in foto.getexif()  # la posizione GPS non è sopravvissuta


def test_foto_nuova_cambia_indirizzo(client):
    tok = token(client)
    prima = carica(client, tok, immagine()).json()["foto_url"]
    dopo = carica(client, tok, immagine("PNG"), "image/png").json()["foto_url"]
    assert prima != dopo
    assert client.get(prima).status_code == 404
    assert client.get(dopo).status_code == 200


@pytest.mark.parametrize(
    "contenuto", [b"", b"non sono una foto", b"<svg xmlns='http://www.w3.org/2000/svg'/>"]
)
def test_foto_non_valida(client, contenuto):
    tok = token(client)
    assert carica(client, tok, contenuto).status_code == 422


def test_foto_troppo_pesante(client):
    tok = token(client)
    r = carica(client, tok, b"x" * (MAX_BYTE + 1))
    assert r.status_code in (413, 422)


def test_togli_foto(client):
    tok = token(client)
    url = carica(client, tok, immagine()).json()["foto_url"]
    r = client.delete("/api/accesso/io/foto", headers=intestazione(tok))
    assert r.status_code == 200
    assert r.json()["foto_url"] is None
    assert client.get(url).status_code == 404


def test_foto_richiede_accesso(client):
    assert carica(client, "", immagine()).status_code == 401
    assert client.get("/api/foto/inventata").status_code == 404
