"""Conteudo presente em data/: a campanha completa (50 batalhas) ou a demo publica (capitulo 1).
Os testes usam isto para nao depender de batalhas/capitulos que a demo nao traz."""
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parent.parent / "data"
BATTLES = sorted(p.stem for p in (DATA / "battles").glob("battle_*.json"))
CHAPTERS = sorted((p.stem for p in (DATA / "world").glob("chapter*.json")), key=lambda s: int(s[7:] or 0))
FULL = len(BATTLES) >= 50


def has(*ids: str) -> bool:
    return all(i in BATTLES for i in ids)


def battle(preferred: str, fallback: str) -> str:
    """A batalha preferida se existir; senao uma equivalente do capitulo 1."""
    return preferred if preferred in BATTLES else fallback


def present(ids: list[str]) -> list[str]:
    return [i for i in ids if i in BATTLES]


def need(*ids: str) -> None:
    if not has(*ids):
        pytest.skip("conteudo fora da demo: " + ", ".join(i for i in ids if i not in BATTLES))
