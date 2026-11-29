"""Idiomas: cobertura do ingles, marcadores de formato e o jogo inteiro rodando em ingles."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import i18n_check  # noqa: E402
from core import i18n  # noqa: E402


@pytest.fixture
def english():
    i18n.set_language("en")
    yield
    i18n.set_language("pt")


def test_every_text_has_an_english_translation():
    import json
    table = json.loads((ROOT / "data/i18n/en.json").read_text(encoding="utf-8"))
    wanted = i18n_check.all_strings()
    missing = sorted(s for s in wanted if not table.get(s))
    assert not missing, f"textos sem traducao: {missing[:10]} (rode tools/i18n_check.py en --missing)"
    bad = [s for s in wanted if i18n_check.fields(s) != i18n_check.fields(table[s])]
    assert not bad, f"marcadores diferentes na traducao: {bad[:5]}"


def test_tr_translates_and_fills_templates(english):
    assert i18n.tr("Loja de Armas") == "Weapon Shop"
    assert i18n.tr("{name} ataca {name2}!", name="Aldo", name2="Grash") == "Aldo attacks Grash!"
    assert i18n.tr("texto que nao existe") == "texto que nao existe"
    assert i18n.tr("Fugir ({flee_chance}%)", flee_chance=53) == "Flee (53%)"


def test_portuguese_is_the_source(english):
    i18n.set_language("pt")
    assert i18n.tr("Loja de Armas") == "Loja de Armas"
    assert i18n.tr("{name} ataca {name2}!", name="A", name2="B") == "A ataca B!"


def test_boss_objective_works_in_both_languages(english):
    from core.events import Objective, DEFEAT_BOSS
    from core.turns.battle import VICTORY

    class U:
        def __init__(self, name, team, alive):
            self.name, self.team, self.is_alive = name, team, alive

    obj = Objective(DEFEAT_BOSS, boss="Rei Goblin")
    assert obj.describe() == "Defeat Goblin King"
    for name in ("Goblin King", "Rei Goblin"):          # traduzido (jogo novo) ou original (save antigo)
        assert obj.status([U("Aldo", "ally", True), U(name, "enemy", False), U("x", "enemy", True)]) == VICTORY


def test_whole_game_runs_in_english(tmp_path):
    """Processo separado com FT_LANG=en: titulo, mapa-mundi, cidade e uma batalha desenhados sem erro e em ingles."""
    import json
    from tests import content
    mid = content.battle("battle_13", "battle_04")
    town = content.battle("battle_16", "battle_04")
    pt_name = json.loads((ROOT / f"data/battles/{mid}.json").read_text(encoding="utf-8"))["name"]
    en_name = json.loads((ROOT / "data/i18n/en.json").read_text(encoding="utf-8"))[pt_name]
    script = tmp_path / "run_en.py"
    script.write_text(f'''
import os, random, sys
sys.path.insert(0, {str(ROOT)!r})
os.environ["SDL_VIDEODRIVER"] = "dummy"; os.environ["SDL_AUDIODRIVER"] = "dummy"
import pygame
pygame.init(); pygame.display.set_mode((1, 1))
from pathlib import Path
from core.characters import GameCatalog
from core.events import new_campaign, save_campaign
from presentation.game import Game
root = Path({str(ROOT)!r})
cat = GameCatalog.from_dir(root / "data")
assert cat.get_class("warrior").name == "Warrior"
st = new_campaign(root / "data", cat, random.Random(1))
st.set_party([c.name for c in st.everyone[:6]])
st.battle_id = {mid!r}
slot = "teste_ingles_{os.getpid()}"
save_campaign(root / "saves" / (slot + ".json"), st)
try:
    screen = pygame.Surface((640, 604))
    g = Game(root, screen=screen, slot=slot)
    for _ in range(2):
        g.scene.update(0.03); g.scene.draw(screen)
    g._handle_request("continue")
    for _ in range(2):
        g.scene.update(0.03); g.scene.draw(screen)
    assert g.scene.world.name.startswith("Chapter"), g.scene.world.name
    g.scene = g._town(town_battle={town!r}); g.scene.draw(screen)
    g._handle_request("enter_battle"); g._handle_request("party_ok")
    for _ in range(30):
        g.scene.update(0.05); g.scene.draw(screen)
    assert g.scene.defn.name == {en_name!r}, g.scene.defn.name
    print("OK")
finally:
    os.remove(root / "saves" / (slot + ".json"))
''')
    env = dict(os.environ, FT_LANG="en")
    out = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, env=env, timeout=240)
    assert "OK" in out.stdout, out.stdout[-2000:] + out.stderr[-3000:]
