import random
from pathlib import Path

import pytest

from core.characters import GameCatalog
from core.events import WorldMap, load_battle_definition, new_campaign, setup_battle
from core.terrain import TerrainRegistry, load_battle_map

from tests import content
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


CHAPTERS = content.CHAPTERS


@pytest.fixture(scope="module", params=CHAPTERS)
def world(request) -> WorldMap:
    return WorldMap.load(DATA / f"world/{request.param}.json", ROOT)


def test_route_follows_campaign_chain_with_towns():
    """Os capitulos, em ordem, cobrem a cadeia inteira de batalhas (com as cidades antes de cada uma)."""
    expected = []
    bid = "battle_01"
    while bid:
        d = load_battle_definition(DATA, bid)
        if d.town:
            expected.append(("town", d.town["name"], bid))
        expected.append(("battle", None, bid))
        bid = d.next
    got = [("town" if s.is_town else "battle", s.town, s.battle_id)
           for c in CHAPTERS for s in WorldMap.load(DATA / f"world/{c}.json", ROOT).stops]
    assert got == expected


def test_paths_are_continuous_and_on_land(world):
    registry = TerrainRegistry.from_json(DATA / "terrains.json")
    m = load_battle_map(world.map_path, registry)
    for i, s in enumerate(world.stops):
        assert s.path[-1] == s.pos
        if i:
            assert s.path[0] == world.stops[i - 1].pos
        for (ax, ay), (bx, by) in zip(s.path, s.path[1:]):
            assert abs(ax - bx) + abs(ay - by) == 1
        for p in s.path:
            assert 0 <= p[0] < m.width and 0 <= p[1] < m.height


def test_index_of_town_and_battle():
    world = WorldMap.load(DATA / "world/chapter1.json", ROOT)
    assert world.stops[world.index_of("battle_04", True)].town == "Vila da Ponte"
    assert world.index_of("battle_04", False) == world.index_of("battle_04", True) + 1
    # Varen aparece duas vezes: cada visita pertence a sua batalha
    assert world.stops[world.index_of("battle_07", True)].town == "Cidade de Varen"
    assert world.index_of("battle_07", True) != world.index_of("battle_02", True)
    assert world.index_of("battle_03", True) == world.index_of("battle_03", False)   # sem cidade
    assert not world.has_town("battle_01") and world.has_town("battle_10")
    if "chapter2" not in CHAPTERS:
        return
    c2 = WorldMap.load(DATA / "world/chapter2.json", ROOT)
    assert c2.stops[c2.index_of("battle_16", True)].town == "Aldeia de Silvaren"
    with pytest.raises(KeyError):
        c2.index_of("battle_05", False)          # batalha de outro capitulo


def test_new_leader_is_the_one_to_protect():
    catalog = GameCatalog.from_dir(DATA)
    registry = TerrainRegistry.from_json(DATA / "terrains.json")
    state = new_campaign(DATA, catalog, random.Random(1))
    state.leader = "Fiora"
    state.set_party(["Claudius", "Caio"])
    assert state.party[0].name == "Fiora"
    battle = setup_battle(load_battle_definition(DATA, state.battle_id), state, catalog, registry, random.Random(1))
    assert battle.objective.leader == "Fiora"


def test_party_always_starts_together():
    """Qualquer grupo (os N primeiros) comeca em bloco: cada vaga encosta, ao menos na diagonal, numa anterior."""
    import json
    for f in sorted((DATA / "battles").glob("*.json")):
        pts = [tuple(p) for p in json.loads(f.read_text(encoding="utf-8"))["start_positions"]]
        assert len(set(pts)) == len(pts), f.name
        for i in range(1, len(pts)):
            assert min(max(abs(pts[i][0] - q[0]), abs(pts[i][1] - q[1])) for q in pts[:i]) <= 1, (f.name, pts[i])
