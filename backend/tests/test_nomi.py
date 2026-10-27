import pytest

from app.mercato.nomi import ALTRO, GIUSTO, IndiceNomi

NOMI = [
    "Monkey.D.Luffy",
    "Monkey.D.Garp",
    "Monkey.D.Dragon",
    'Eustass"Captain"Kid',
    "Roronoa Zoro",
    "Charlotte Katakuri",
    "Charlotte Linlin",
    "Borsalino",
    "Rob Lucci",
    "Finger Pistol",
]


@pytest.fixture
def indice():
    return IndiceNomi(NOMI)


@pytest.mark.parametrize(
    ("titolo", "nome", "atteso"),
    [
        ("Monkey D. Luffy EB04-061 alt", "Monkey.D.Luffy", GIUSTO),
        ("Rufy EB04-061", "Monkey.D.Luffy", GIUSTO),  # nome italiano
        ("Monkey D Garp EB04-061", "Monkey.D.Luffy", ALTRO),  # "monkey" non basta
        ("Kid op01-051 jap", 'Eustass"Captain"Kid', GIUSTO),
        ("Kizaru op16-073", "Borsalino", GIUSTO),  # soprannome
        ("Katakuri op11-001", "Charlotte Katakuri", GIUSTO),
        ("Charlotte Linlin op11-001", "Charlotte Katakuri", ALTRO),
        ("EB04-061 jap", "Monkey.D.Luffy", None),  # solo il codice
        ("Rob Lucci EB01-051", "Finger Pistol", ALTRO),  # evento: si segnala, non si scarta
    ],
)
def test_nome_nel_titolo(indice, titolo, nome, atteso):
    assert indice.nome_nel_titolo(titolo, nome) == atteso
