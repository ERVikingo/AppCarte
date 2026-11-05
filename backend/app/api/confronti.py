"""Confronti e classifiche tra amici.

- **Confronto** con un collezionista: carte in comune, carte che ha solo lui e solo tu, e
  l'avanzamento dei set uno accanto all'altro. Serve vedere il suo portafoglio (privacy
  "portafoglio" visibile a chi guarda), altrimenti 403 senza dati.
- **Classifica** tra te e i tuoi amici: valore della collezione, set completati, carte
  pregiate. Ogni amico entra in una categoria solo se mostra agli amici il dato che serve
  (valore → "valore_totale", set e carte pregiate → "portafoglio"); chi non lo mostra resta
  fuori, senza comparire vuoto. Tu ci sei sempre, con l'avviso se gli amici non ti vedono.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.accesso import utente_corrente
from app.api.amicizie import PersonaAmica, _persona
from app.api.carte import get_db
from app.api.portafoglio import _aperta, _posizioni_dell_utente, _prezzi_di_riferimento
from app.api.profili import Contesto, contesto
from app.db.modelli import Amicizia, Carta, SetCarte, Utente
from app.portafoglio.calcolo import calcola_riepilogo, chiave_prezzo

router = APIRouter(prefix="/api/confronti", tags=["confronti"])

# Le rarità che contano come "carte pregiate" nella classifica (One Piece e Lorcana).
RARITA_PREGIATE = {
    "Super Rare",
    "Special Rare",
    "Secret Rare",
    "Treasure Rare",
    "Alternate Art",
    "Legendary",
    "Enchanted",
    "Epic",
    "Iconic",
    "Illustrious",
}
MAX_CARTE_ELENCO = 60
MAX_SET = 12


class CartaBreve(BaseModel):
    carta_id: int
    codice: str
    nome: str
    rarita: str | None
    immagine_url: str | None
    set_nome: str


class ElencoCarte(BaseModel):
    totale: int
    carte: list[CartaBreve]  # le prime MAX_CARTE_ELENCO, prima le pregiate


class SetAffiancati(BaseModel):
    codice: str
    nome: str
    totale: int  # carte del set nel catalogo
    mie: int
    sue: int


class Confronto(BaseModel):
    altro: PersonaAmica
    mie_totali: int  # carte diverse
    sue_totali: int
    in_comune: ElencoCarte
    solo_sue: ElencoCarte
    solo_mie: ElencoCarte
    set: list[SetAffiancati]
    piu_completo_mio: SetAffiancati | None
    piu_completo_suo: SetAffiancati | None


@dataclass
class Collezione:
    """Le carte diverse (carta_id) che un utente ha ancora in portafoglio."""

    carte: dict[int, Carta] = field(default_factory=dict)
    valore: Decimal = Decimal("0")


def _collezione(db: Session, utente: Utente, con_valore: bool = False) -> Collezione:
    posizioni = _posizioni_dell_utente(db, utente)
    coll = Collezione()
    aperte = []
    for p in posizioni:
        aperta = _aperta(p)
        if aperta.copie > 0 and p.carta.tipo == "carta":
            coll.carte[p.carta_id] = p.carta
        aperte.append(aperta)
    if con_valore:
        prezzi = _prezzi_di_riferimento(db, {chiave_prezzo(a) for a in aperte if a.copie > 0})
        coll.valore = calcola_riepilogo(aperte, prezzi).valore_totale
    return coll


def _breve(c: Carta) -> CartaBreve:
    return CartaBreve(
        carta_id=c.id,
        codice=c.codice,
        nome=c.nome,
        rarita=c.rarita,
        immagine_url=c.immagine_url,
        set_nome=c.set_carte.nome,
    )


def _elenco(carte: list[Carta]) -> ElencoCarte:
    ordinate = sorted(carte, key=lambda c: (c.rarita not in RARITA_PREGIATE, c.codice))
    return ElencoCarte(totale=len(carte), carte=[_breve(c) for c in ordinate[:MAX_CARTE_ELENCO]])


def _totali_set(db: Session, set_ids: set[int]) -> dict[int, int]:
    if not set_ids:
        return {}
    righe = db.execute(
        select(Carta.set_id, func.count())
        .where(Carta.set_id.in_(set_ids), Carta.tipo == "carta")
        .group_by(Carta.set_id)
    ).all()
    return dict(righe)


def _per_set(coll: Collezione) -> dict[int, int]:
    conteggi: dict[int, int] = defaultdict(int)
    for carta in coll.carte.values():
        conteggi[carta.set_id] += 1
    return conteggi


def _percentuale(s: SetAffiancati, chi: str) -> float:
    return (s.mie if chi == "mie" else s.sue) / s.totale if s.totale else 0.0


class VoceClassifica(BaseModel):
    persona: PersonaAmica
    numero: Decimal
    spareggio: float = 0.0
    dettaglio: str | None = None
    posizione: int = 0
    io: bool
    # Solo per te: gli amici non ti vedono in questa classifica (privacy "solo io").
    nascosto_agli_amici: bool = False


class Categoria(BaseModel):
    chiave: str
    titolo: str
    voci: list[VoceClassifica]


class Classifica(BaseModel):
    n_amici: int
    categorie: list[Categoria]


@router.get("/classifica", response_model=Classifica)
def classifica(
    io: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    amicizie = db.scalars(
        select(Amicizia).where(
            Amicizia.stato == "accettata",
            or_(Amicizia.richiedente_id == io.id, Amicizia.destinatario_id == io.id),
        )
    ).all()
    amici = [a.destinatario if a.richiedente_id == io.id else a.richiedente for a in amicizie]

    partecipanti: list[tuple[Utente, bool, bool, Collezione]] = []  # chi, vede valore, vede carte
    mio_livello = io.privacy
    partecipanti.append((io, True, True, _collezione(db, io, con_valore=True)))
    for amico in amici:
        ctx = Contesto(amico, "amici", e_il_mio=False, chi_guarda=io)
        vede_valore, vede_carte = ctx.vede("valore_totale"), ctx.vede("portafoglio")
        if vede_valore or vede_carte:
            partecipanti.append(
                (amico, vede_valore, vede_carte, _collezione(db, amico, con_valore=vede_valore))
            )

    set_ids = {c.set_id for _, _, vc, coll in partecipanti if vc for c in coll.carte.values()}
    totali = _totali_set(db, set_ids)
    nomi_set = (
        {s.id: s.nome for s in db.scalars(select(SetCarte).where(SetCarte.id.in_(set_ids)))}
        if set_ids
        else {}
    )

    def nascosto(voce: str) -> bool:
        return (getattr(mio_livello, voce) if mio_livello else "io") == "io"

    valore, set_completati, pregiate = [], [], []
    for utente, vede_valore, vede_carte, coll in partecipanti:
        sono_io = utente.id == io.id
        persona = _persona(utente)
        if vede_valore:
            valore.append(
                VoceClassifica(
                    persona=persona,
                    numero=coll.valore,
                    io=sono_io,
                    nascosto_agli_amici=sono_io and nascosto("valore_totale"),
                )
            )
        if vede_carte:
            per_set = _per_set(coll)
            completi = [sid for sid, n in per_set.items() if totali.get(sid) and n >= totali[sid]]
            migliore = max(
                per_set.items(), key=lambda kv: kv[1] / totali.get(kv[0], 1), default=None
            )
            dettaglio = None
            if migliore and totali.get(migliore[0]):
                pct = round(100 * migliore[1] / totali[migliore[0]])
                dettaglio = f"Il più completo: {nomi_set.get(migliore[0], '?')} al {pct}%"
            set_completati.append(
                VoceClassifica(
                    persona=persona,
                    numero=Decimal(len(completi)),
                    # A parità di set completati vince chi è più avanti nel suo set migliore.
                    spareggio=(migliore[1] / totali[migliore[0]])
                    if migliore and totali.get(migliore[0])
                    else 0.0,
                    dettaglio=dettaglio,
                    io=sono_io,
                    nascosto_agli_amici=sono_io and nascosto("portafoglio"),
                )
            )
            n_pregiate = sum(1 for c in coll.carte.values() if c.rarita in RARITA_PREGIATE)
            pregiate.append(
                VoceClassifica(
                    persona=persona,
                    numero=Decimal(n_pregiate),
                    io=sono_io,
                    nascosto_agli_amici=sono_io and nascosto("portafoglio"),
                )
            )

    def ordina(voci: list[VoceClassifica]) -> list[VoceClassifica]:
        voci.sort(key=lambda v: (-v.numero, -v.spareggio, v.persona.username or ""))
        posizione = 0
        precedente = None
        for i, v in enumerate(voci, start=1):
            chiave = (v.numero, v.spareggio)
            if chiave != precedente:
                posizione = i
                precedente = chiave
            v.posizione = posizione
        return voci

    return Classifica(
        n_amici=len(amici),
        categorie=[
            Categoria(chiave="valore", titolo="Valore della collezione", voci=ordina(valore)),
            Categoria(chiave="set", titolo="Set completati", voci=ordina(set_completati)),
            Categoria(chiave="pregiate", titolo="Carte pregiate", voci=ordina(pregiate)),
        ],
    )


@router.get("/{username}", response_model=Confronto)
def confronto(ctx: Annotated[Contesto, Depends(contesto)], db: Session = Depends(get_db)):
    io = ctx.chi_guarda
    if io is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Accedi per confrontare le collezioni.")
    if ctx.e_il_mio:
        raise HTTPException(status.HTTP_409_CONFLICT, "Non puoi confrontarti con te stesso.")
    if not ctx.vede("portafoglio"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Il proprietario non lo mostra.")

    mia, sua = _collezione(db, io), _collezione(db, ctx.utente)
    comuni = mia.carte.keys() & sua.carte.keys()
    solo_sue = sua.carte.keys() - mia.carte.keys()
    solo_mie = mia.carte.keys() - sua.carte.keys()

    mie_set, sue_set = _per_set(mia), _per_set(sua)
    set_ids = set(mie_set) | set(sue_set)
    totali = _totali_set(db, set_ids)
    nomi = {s.id: s for s in db.scalars(select(SetCarte).where(SetCarte.id.in_(set_ids)))}
    affiancati = [
        SetAffiancati(
            codice=nomi[sid].codice,
            nome=nomi[sid].nome,
            totale=totali.get(sid, 0),
            mie=mie_set.get(sid, 0),
            sue=sue_set.get(sid, 0),
        )
        for sid in set_ids
        if totali.get(sid)
    ]
    affiancati.sort(key=lambda s: -max(_percentuale(s, "mie"), _percentuale(s, "sue")))

    def piu_completo(chi: str) -> SetAffiancati | None:
        candidati = [s for s in affiancati if (s.mie if chi == "mie" else s.sue) > 0]
        return max(candidati, key=lambda s: _percentuale(s, chi), default=None)

    return Confronto(
        altro=_persona(ctx.utente),
        mie_totali=len(mia.carte),
        sue_totali=len(sua.carte),
        in_comune=_elenco([sua.carte[i] for i in comuni]),
        solo_sue=_elenco([sua.carte[i] for i in solo_sue]),
        solo_mie=_elenco([mia.carte[i] for i in solo_mie]),
        set=affiancati[:MAX_SET],
        piu_completo_mio=piu_completo("mie"),
        piu_completo_suo=piu_completo("sue"),
    )
