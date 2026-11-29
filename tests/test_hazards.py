import random
from pathlib import Path

from core.characters import GameCatalog, create_character
from core.combat import BattleUnit
from core.combat.affinity import hazard_damage, hazard_pct
from core.combat.formulas import spell_damage
from core.terrain import BattleMap, TerrainRegistry
from core.turns import Battle
from core.turns.ai import plan_turn

DATA = Path(__file__).resolve().parent.parent / "data"
CAT = GameCatalog.from_dir(DATA)
REG = TerrainRegistry.from_json(DATA / "terrains.json")


def unit(cls, pos, team="ally", level=8):
    return BattleUnit(create_character(CAT, cls, cls, level, random.Random(1)), pos, team)


def test_lava_and_bog_damage_with_immunities():
    m = BattleMap([["lava", "bog", "plain"]], REG)
    bat = unit("winged_warrior", (0, 0))
    assert hazard_pct(bat, m) == 15
    bat.pos = (1, 0)
    assert hazard_pct(bat, m) == 8
    triton = unit("merman", (1, 0))
    assert hazard_pct(triton, m) == 0                 # aquatico nao sofre no brejo
    necro = unit("necromancer", (1, 0))
    assert hazard_pct(necro, m) == 0                  # afinidade com o pantano
    bat.pos = (2, 0)
    assert hazard_pct(bat, m) == 0


def test_hazard_never_kills_and_applies_at_turn_start():
    m = BattleMap([["lava", "plain", "plain", "plain", "plain", "plain"]], REG)
    flyer = unit("winged_warrior", (0, 0))
    foe = unit("goblin", (5, 0), "enemy", level=1)
    flyer.character.hp = 2
    assert hazard_damage(flyer, m) == 1               # deixa 1 HP
    flyer.character.hp = 1
    assert hazard_damage(flyer, m) == 0
    flyer.character.full_restore()
    b = Battle(m, [flyer, foe], CAT, random.Random(1))
    ts = b.start()
    while ts.unit is not flyer:
        ts = b.end_turn()
    assert ts.hazard == round(-(-flyer.character.stats.max_hp * 15 // 100)) and flyer.is_alive


def test_ai_avoids_ending_turn_in_lava():
    # voador inimigo com lava no caminho: prefere parar fora dela
    m = BattleMap([["plain"] * 8, ["lava"] * 8, ["plain"] * 8], REG)
    flyer = unit("winged_warrior", (0, 0), "enemy")
    target = unit("warrior", (7, 2))
    plan = plan_turn(flyer, m, [flyer, target], CAT)
    assert m.terrain_at(plan.destination).id != "lava"


def test_necromancer_swamp_magic_bonus():
    swamp = BattleMap([["mud", "plain", "plain", "plain"]], REG)
    plain = BattleMap([["plain"] * 4], REG)
    necro = unit("necromancer", (0, 0))
    foe = unit("goblin", (1, 0), "enemy")
    lvl = CAT.get_spell("drain").level(1)
    assert spell_damage(necro, foe, lvl, swamp) > spell_damage(necro, foe, lvl, plain)


def test_rogue_dense_forest_affinity():
    from core.combat.affinity import move_points
    m = BattleMap([["dense_forest", "plain"]], REG)
    rogue = unit("rogue", (0, 0))
    assert move_points(rogue, m) > rogue.move_points


def test_lance_reaches_two_with_impact_and_pierce():
    from core.combat import attack_targets
    from core.combat.formulas import strike_forecast
    m = BattleMap([["plain"] * 6], REG)
    tof = BattleUnit(create_character(CAT, "Claudius", "knight", 10, random.Random(1), weapon="steel_lance"), (0, 0), "ally")
    near = unit("orc", (1, 0), "enemy")
    far = unit("orc", (2, 0), "enemy")
    assert set(attack_targets(tof, [tof, near, far])) == {near, far}
    f_near = strike_forecast(tof, near, m, [tof, near])
    f_far = strike_forecast(tof, far, m, [tof, far])
    assert f_near.style == "Impacto" and f_far.style == "Perfuracao"
    # sem a regra (espada de mesmo ataque) o dano seria menor nos dois casos
    plain = strike_forecast(unit("warrior", (0, 0)), near, m, [near])
    assert f_near.damage > 0 and f_far.damage > 0 and plain.style == ""


def test_cleric_aura_heals_nearby_allies_once():
    m = BattleMap([["plain"] * 8] * 3, REG)
    cleric = unit("priest", (0, 0))
    cleric2 = unit("turtle_priest", (0, 1))
    hurt = unit("warrior", (2, 0))
    far = unit("warrior", (6, 0))
    foe = unit("goblin", (7, 2), "enemy", level=1)
    b = Battle(m, [cleric, cleric2, hurt, far, foe], CAT, random.Random(1))
    hurt.character.take_damage(10); far.character.take_damage(10); foe.character.take_damage(3)
    assert b._apply_heal_aura(hurt) == 2          # dois clerigos perto: nao acumula
    assert b._apply_heal_aura(far) == 0           # fora do raio 2
    assert b._apply_heal_aura(foe) == 0           # aura so cura aliados do clerigo
    cleric.character.take_damage(5)
    assert b._apply_heal_aura(cleric) == 2        # o outro clerigo cura este


def test_lance_hits_diagonal_as_impact():
    from core.combat import attack_targets
    from core.combat.formulas import strike_forecast
    m = BattleMap([["plain"] * 4] * 4, REG)
    tof = BattleUnit(create_character(CAT, "Claudius", "knight", 10, random.Random(1), weapon="iron_lance"), (1, 1), "ally")
    diag = unit("orc", (2, 2), "enemy")
    two = unit("orc", (1, 3), "enemy")
    assert set(attack_targets(tof, [tof, diag, two])) == {diag, two}
    assert strike_forecast(tof, diag, m, []).style == "Impacto"
    assert strike_forecast(tof, two, m, []).style == "Perfuracao"


def test_necromancer_desperation_crit():
    from core.combat.formulas import low_hp_crit_bonus, strike_forecast
    m = BattleMap([["plain"] * 3], REG)
    vento = unit("necromancer", (0, 0))
    foe = unit("orc", (1, 0), "enemy")
    hp = vento.character.stats.max_hp
    assert low_hp_crit_bonus(vento) == 0
    base = strike_forecast(vento, foe, m, []).crit_pct
    vento.character.hp = int(hp * 0.20)
    assert 30 <= low_hp_crit_bonus(vento) <= 32
    vento.character.hp = int(hp * 0.10)
    assert 39 <= low_hp_crit_bonus(vento) <= 43
    vento.character.hp = 1
    assert low_hp_crit_bonus(vento) == 50
    assert strike_forecast(vento, foe, m, []).crit_pct > base + 40
    assert low_hp_crit_bonus(unit("warrior", (0, 0))) == 0


def test_necromancer_bleed_aura():
    m = BattleMap([["plain"] * 8] * 2, REG)
    vento = unit("necromancer", (0, 0))
    near = unit("orc", (2, 0), "enemy")
    far = unit("orc", (5, 0), "enemy")
    ally = unit("warrior", (1, 0))
    b = Battle(m, [vento, near, far, ally], CAT, random.Random(1))
    hp0 = near.character.hp
    assert b._apply_bleed(near) == 2 and near.character.hp == hp0 - 2
    assert b._apply_bleed(far) == 0
    assert b._apply_bleed(ally) == 0                      # nao sangra aliados
    near.character.hp = 2
    assert b._apply_bleed(near) == 1 and near.character.hp == 1   # nao mata
