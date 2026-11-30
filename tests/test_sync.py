import random
from pathlib import Path

from core.characters import GameCatalog, create_character
from core.combat import BattleUnit
from core.combat.buffs import buff_pct
from core.combat.sync import COMBOS, combo_for
from core.terrain import BattleMap, TerrainRegistry
from core.turns.battle import Battle

DATA = Path(__file__).resolve().parent.parent / "data"
CAT = GameCatalog.from_dir(DATA)
REG = TerrainRegistry.from_json(DATA / "terrains.json")


def unit(cls, pos, team="ally", weapon=None, level=10):
    return BattleUnit(create_character(CAT, cls, cls, level, random.Random(1), weapon=weapon), pos, team)


def battle_with(units):
    m = BattleMap([["plain"] * 8 for _ in range(8)], REG)
    b = Battle(m, units, CAT, random.Random(1))
    b.round, b.current = 1, units[0]
    b._queue = units[1:]
    return b


def test_pairs_both_orders_and_monk_pact():
    mage, barb = unit("mage", (0, 0)), unit("barbarian", (1, 0))
    assert combo_for(mage, barb)[0].id == "martelo" and combo_for(barb, mage)[1] is mage   # o mago sempre abre
    necro, monk, dm = unit("necromancer", (0, 0)), unit("monk", (1, 0)), unit("dragon_master", (1, 0))
    assert combo_for(necro, monk)[0].id == "pacto" and combo_for(necro, dm)[0].id == "pacto"
    assert len(COMBOS) == 17


def test_option_needs_partner_in_next_three_turns_and_close():
    mage, barb = unit("mage", (0, 0)), unit("barbarian", (1, 0))
    foe = unit("orc", (2, 0), "enemy")
    f1, f2, f3 = unit("goblin", (7, 7), "enemy"), unit("goblin", (7, 6), "enemy"), unit("goblin", (7, 5), "enemy")
    b = battle_with([mage, f1, f2, f3, barb, foe])          # barbaro e o 4o da fila: fora da janela
    assert b.sync_options() == []
    b._queue = [f1, barb, f2, f3, foe]
    assert [p for p, _ in b.sync_options()] == [barb]
    barb.pos = (5, 5)                                       # longe demais
    assert b.sync_options() == []


def test_sync_attack_consumes_partner_turn_once_per_round():
    necro, monk = unit("necromancer", (0, 0), weapon="steel_dagger"), unit("monk", (1, 0))
    foe = unit("orc", (2, 0), "enemy", level=12)
    b = battle_with([necro, monk, foe])
    monk.character.hp = 5
    out = b.sync_attack(monk, foe)
    assert out.combo.id == "pacto" and monk not in b._queue
    assert out.healed.get(monk, 0) > 0                     # dano do dreno virou vida do monge
    assert out.steps[-1].hit and out.steps[-1].actor is monk
    assert b.sync_options() == []                           # dupla ja usou nesta rodada


def test_rain_and_charge_stuns_target():
    archer, knight = unit("archer", (0, 0), weapon="steel_bow"), unit("knight", (0, 1))
    foe = unit("orc_warlord", (2, 0), "enemy", level=20)
    b = battle_with([archer, knight, foe])
    for seed in range(30):                                  # a flecha pode errar: procura um acerto
        b.rng = random.Random(seed)
        foe.character.full_restore(); foe.buffs.clear(); b.sync_used.clear(); b._queue = [knight, foe]
        out = b.sync_attack(knight, foe)
        if out.stunned and foe.is_alive:
            assert buff_pct(foe, "stun") == 1 and out.steps[-1].crit
            return
    raise AssertionError("nenhum acerto com atordoamento em 30 tentativas")


def test_sync_scene_plays():
    import os
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame
    from presentation.sprites import SpriteBank
    from presentation.sync_scene import SyncScene
    pygame.init(); pygame.display.set_mode((1, 1))
    mage, barb = unit("mage", (0, 0), weapon="rune_staff"), unit("barbarian", (1, 0), weapon="steel_maul")
    foe = unit("orc", (2, 0), "enemy", level=15)
    b = battle_with([mage, barb, foe])
    out = b.sync_attack(barb, foe)
    sc = SyncScene((640, 604), SpriteBank(DATA.parent / "assets/sprites"), b.map, out)
    screen = pygame.Surface((640, 604))
    while not sc.done:
        sc.update(1 / 15); sc.draw(screen)


def test_enemy_ai_uses_sync_at_most_once_per_round():
    from core.turns import ai
    w1, w2, w3 = unit("dire_wolf", (2, 0), "enemy"), unit("dire_wolf", (3, 1), "enemy"), unit("dire_wolf", (4, 0), "enemy")
    hero = unit("warrior", (2, 1), level=3)
    hero.character.hp = 5                                  # o sincrono derruba: a IA sempre usa
    b = battle_with([w1, w2, w3, hero])
    out = b.execute_ai_action(ai.AIPlan(unit=w1, destination=w1.pos, path=[w1.pos], action="attack", target=hero))
    assert out.combo.id == "matilha" and out.killed
    assert len(b._queue) == 2                              # um lobo gastou o turno
    hero.character.hp = 1; hero.character.full_restore()
    b.current = w3
    assert b.sync_options() == []                          # 1 sincrono inimigo por rodada


def test_ai_sync_can_be_disabled():
    from core.turns import ai
    w1, w2 = unit("dire_wolf", (2, 0), "enemy"), unit("dire_wolf", (3, 1), "enemy")
    hero = unit("warrior", (2, 1), level=3)
    hero.character.hp = 5
    b = battle_with([w1, w2, hero])
    b.ai_sync = False
    out = b.execute_ai_action(ai.AIPlan(unit=w1, destination=w1.pos, path=[w1.pos], action="attack", target=hero))
    assert not hasattr(out, "combo")


def test_sync_target_must_be_in_reach_of_a_partner_with_a_usable_attack():
    """Magia sem MP nao conta como alcance; o alvo e validado tambem por dentro do jogo."""
    import random as _r
    from pathlib import Path as _P
    from core.characters import GameCatalog as _GC, create_character as _cc
    from core.combat import BattleUnit as _BU
    from core.combat.sync import _in_reach, targets_for
    cat = _GC.from_dir(_P(__file__).resolve().parent.parent / "data")

    def mk(n, c, pos, team="ally", w=None):
        return _BU(_cc(cat, n, c, 10, _r.Random(1), weapon=w), pos, team)
    aldo, elias = mk("Aldo", "warrior", (5, 5), w="short_sword"), mk("Elias", "mage", (6, 5), w="wooden_staff")
    near, mag, far = mk("G1", "goblin", (4, 5), "enemy"), mk("G2", "goblin", (8, 5), "enemy"), mk("G3", "goblin", (12, 5), "enemy")
    units = [aldo, elias, near, mag, far]
    assert [t.name for t in targets_for(aldo, elias, units, cat)] == ["G1", "G2"]
    elias.character.mp = 0
    assert not _in_reach(elias, mag, cat)                                   # sem MP: a magia nao alcanca
    assert [t.name for t in targets_for(aldo, elias, units, cat)] == ["G1"]


def test_battle_refuses_sync_target_out_of_reach():
    import pytest
    mage, barb = unit("mage", (0, 0)), unit("barbarian", (1, 0))
    near, far = unit("orc", (2, 0), "enemy"), unit("goblin", (7, 7), "enemy")
    b = battle_with([mage, barb, near, far])
    assert far not in b.sync_targets(barb)
    with pytest.raises(ValueError):
        b.sync_attack(barb, far)


def test_sync_reach_ignores_technique_range_bonus():
    """Prints do usuario: Rica (Tiro Focado +2) e Liliana (Tiro Sangrento 2-5) / Denis (Kiai 1-3) nao alcancam
    pelo sincrono alem da arma: o sincrono so usa a arma (ou a magia do abridor mago)."""
    from core.combat.sync import targets_for
    rica = unit("archer", (5, 8), weapon="short_bow", level=12)
    claudius = unit("knight", (5, 7), level=12)
    rica.sp = claudius.sp = 99
    witch, elf, near = unit("goblin", (2, 6), "enemy"), unit("goblin", (5, 3), "enemy"), unit("goblin", (5, 5), "enemy")
    units = [rica, claudius, witch, elf, near]
    assert targets_for(rica, claudius, units, CAT) == [near]                 # 3 casas: no alcance do arco
    lili = unit("bard", (6, 8), weapon="short_bow", level=12)
    denis = unit("monk", (5, 8), level=12)
    far = unit("goblin", (5, 4), "enemy")                                   # 4 do Denis, 4/5 da Liliana
    assert far not in targets_for(lili, denis, [lili, denis, far], CAT)
