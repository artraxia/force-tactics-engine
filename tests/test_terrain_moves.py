import random
from pathlib import Path

from core.characters import GameCatalog, create_character
from core.combat import BattleUnit, attack_targets
from core.terrain import BattleMap, TerrainRegistry
from core.turns import Battle

DATA = Path(__file__).resolve().parent.parent / "data"
CAT = GameCatalog.from_dir(DATA)
REG = TerrainRegistry.from_json(DATA / "terrains.json")


def reach(unit, terrain):
    foe = BattleUnit(create_character(CAT, "G", "goblin", 1, random.Random(1)), (9, 2), "enemy")
    b = Battle(BattleMap([[terrain] * 10] * 3, REG), [unit, foe], CAT, random.Random(1))
    return max(abs(x) + abs(y) for x, y in b.move_range(unit).destinations)


def test_aquatic_walks_on_land_but_slower():
    dora = BattleUnit(create_character(CAT, "Dora", "merman", 8, random.Random(1)), (0, 0), "ally")
    aldo = BattleUnit(create_character(CAT, "Aldo", "warrior", 8, random.Random(1)), (0, 0), "ally")
    for land in ("forest_floor", "plain", "road", "sand"):
        assert 1 <= reach(dora, land) < reach(aldo, land)
    assert reach(dora, "dense_forest") >= 1
    assert reach(dora, "shallow_water") > reach(aldo, "plain")


def test_crossbow_cannot_hit_adjacent():
    nina = BattleUnit(create_character(CAT, "Nina", "rogue", 8, random.Random(1), weapon="light_crossbow"), (0, 0), "ally")
    near = BattleUnit(create_character(CAT, "A", "goblin", 1, random.Random(1)), (1, 0), "enemy")
    two = BattleUnit(create_character(CAT, "B", "goblin", 1, random.Random(1)), (2, 0), "enemy")
    assert attack_targets(nina, [nina, near, two]) == [two]


def test_rogue_light_weapons_only():
    nina = create_character(CAT, "Nina", "rogue", 8, random.Random(1))
    ok = ["knife", "dagger", "steel_dagger", "light_crossbow", "heavy_crossbow", "short_bow", "short_sword"]
    no = ["long_bow", "steel_bow", "long_sword", "steel_sword", "hand_axe"]
    assert all(nina.can_equip(CAT.get_weapon(w)) for w in ok)
    assert not any(nina.can_equip(CAT.get_weapon(w)) for w in no)
    assin = CAT.classes["assassin"]
    assert assin.allows_weapon("short_bow", "bow") and not assin.allows_weapon("long_bow", "bow")


def test_rogue_light_lines_and_legendary_reforge():
    nina = create_character(CAT, "Nina", "rogue", 8, random.Random(1))
    for wid in ("saber", "steel_saber", "shadow_saber", "recurve_bow", "elven_shortbow", "wind_shortbow"):
        assert nina.can_equip(CAT.get_weapon(wid))
    assert CAT.get_weapon("steel_saber").reforge_to == "shadow_saber"
    assert CAT.get_weapon("elven_shortbow").reforge_to == "wind_shortbow"
    archer = create_character(CAT, "Gael", "archer", 8, random.Random(1))
    assert archer.can_equip(CAT.get_weapon("elven_shortbow"))     # arqueiro tambem pode usar


def test_stats_with_weapon_matches_equipping():
    aldo = create_character(CAT, "Aldo", "warrior", 8, random.Random(1), weapon="short_sword")
    for wid in ("long_sword", "solar_blade", "short_sword", "hand_axe"):
        w = CAT.get_weapon(wid)
        preview = aldo.stats_with_weapon(w)
        old = aldo.equip_weapon(w)
        assert preview == aldo.stats
        aldo.equip_weapon(old)


def test_accessory_class_restriction_and_promotion():
    from dataclasses import replace
    import pytest
    ring = replace(CAT.get_accessory("mind_ring"), classes=frozenset({"mage"}))
    mage = create_character(CAT, "Elias", "mage", 8, random.Random(1))
    warrior = create_character(CAT, "Aldo", "warrior", 8, random.Random(1))
    assert mage.can_wear(ring) and not warrior.can_wear(ring)
    with pytest.raises(ValueError):
        warrior.equip_accessory(ring)
    mage.class_history.append("mage")
    mage.char_class = CAT.get_class("archmage")          # promovido continua podendo
    assert mage.can_wear(ring)
    assert all(c.can_wear(CAT.get_accessory("power_ring")) for c in (mage, warrior))   # sem restricao


def test_armor_slot_and_class_lines():
    from core.characters import SLOT_KIND
    assert SLOT_KIND["armor"] == "armor"
    aldo = create_character(CAT, "Aldo", "warrior", 8, random.Random(1))
    gael = create_character(CAT, "Gael", "archer", 8, random.Random(1))
    elias = create_character(CAT, "Elias", "mage", 8, random.Random(1))
    plate, leather, robe = (CAT.get_accessory(a) for a in ("plate_armor", "studded_leather", "sage_robe"))
    assert aldo.can_wear(plate) and aldo.can_wear(leather) and not aldo.can_wear(robe)
    assert gael.can_wear(leather) and not gael.can_wear(plate) and not gael.can_wear(robe)
    assert elias.can_wear(robe) and not elias.can_wear(leather)
    before = aldo.stats.defense
    aldo.equip_accessory(plate)
    assert aldo.equipment["armor"] is plate and aldo.stats.defense > before
    aldo.equip_accessory(CAT.get_accessory("chain_shirt"))           # camisa interna continua separada
    assert "shirt" in aldo.equipment and aldo.equipment["armor"] is plate


def test_sprite_variant_follows_equipment(tmp_path):
    from presentation.sprites import SpriteBank
    for name in ("warrior__axe__base", "warrior__axe__heavy", "warrior__dagger__light"):
        (tmp_path / f"{name}.png").write_bytes(b"")
    bank = SpriteBank(tmp_path)
    aldo = create_character(CAT, "Aldo", "warrior", 8, random.Random(1), weapon="long_sword")
    assert bank.id_for(aldo) == "warrior"                          # espada sem armadura = sprite atual
    aldo.equip_weapon(CAT.get_weapon("battle_axe"))
    assert bank.id_for(aldo) == "warrior__axe__base"
    aldo.equip_accessory(CAT.get_accessory("plate_armor"))
    assert bank.id_for(aldo) == "warrior__axe__heavy"
    aldo.equip_accessory(CAT.get_accessory("studded_leather"))      # leve sem variante: cai na roupa base
    assert bank.id_for(aldo) == "warrior__axe__base"
    aldo.equip_weapon(CAT.get_weapon("dagger"))
    assert bank.id_for(aldo) == "warrior__dagger__light"


def test_offhand_shield_dual_wield_and_two_handed():
    import pytest
    tof = create_character(CAT, "Claudius", "knight", 10, random.Random(1), weapon="iron_lance")
    d0 = tof.stats.defense
    tof.equip_accessory(CAT.get_accessory("iron_shield"))
    assert tof.equipment["offhand"].id == "iron_shield" and tof.stats.defense == d0 + 4
    assert not tof.can_offhand(CAT.get_weapon("dagger"))            # cavaleiro: escudo sim, 2a arma nao
    nina = create_character(CAT, "Nina", "rogue", 10, random.Random(1), weapon="dagger")
    a0 = nina.stats.attack
    nina.equip_offhand(CAT.get_weapon("steel_dagger"))
    assert nina.stats.attack == a0 + CAT.get_weapon("steel_dagger").attack // 2
    assert nina.can_offhand(CAT.get_weapon("short_sword")) and not nina.can_offhand(CAT.get_weapon("long_sword"))
    with pytest.raises(ValueError):
        nina.equip_accessory(CAT.get_accessory("buckler"))           # ladino nao usa escudo
    with pytest.raises(ValueError):
        nina.equip_weapon(CAT.get_weapon("short_bow"))               # arco usa as duas maos
    freed = nina.clear_offhand()
    assert [w.id for w in freed] == ["steel_dagger"]
    nina.equip_weapon(CAT.get_weapon("short_bow"))
    vento = create_character(CAT, "Vento", "necromancer", 10, random.Random(1), weapon="dagger")
    m0 = vento.stats.magic_power
    vento.equip_offhand(CAT.get_weapon("shadow_wand"))
    assert vento.stats.magic_power == m0 + 8
    assert not vento.can_offhand(CAT.get_weapon("rune_staff"))      # cajado grande e de duas maos
    data = vento.to_dict()
    from core.characters import Character
    back = Character.from_dict(data, CAT)
    assert back.offhand.id == "shadow_wand" and back.stats == vento.stats


def test_caster_hand_rules():
    import pytest
    elias = create_character(CAT, "Elias", "mage", 10, random.Random(1), weapon="oak_staff")
    assert not elias.can_equip(CAT.get_weapon("shadow_wand"))      # mago: so cajado de duas maos
    assert not elias.can_equip(CAT.get_weapon("dagger"))
    with pytest.raises(ValueError):
        elias.equip_accessory(CAT.get_accessory("buckler"))
    fiora = create_character(CAT, "Fiora", "priest", 10, random.Random(1), weapon="rune_wand")
    d0 = fiora.stats.defense
    fiora.equip_accessory(CAT.get_accessory("buckler"))             # clerigo: cajado curto + escudo
    assert fiora.stats.defense == d0 + 2
    assert not fiora.can_offhand(CAT.get_weapon("ash_wand"))        # nao usa dois cajados curtos
    with pytest.raises(ValueError):
        fiora.equip_weapon(CAT.get_weapon("rune_staff"))            # cajado grande exige a mao livre
    fiora.clear_offhand()
    fiora.equip_weapon(CAT.get_weapon("rune_staff"))


def test_sprite_variant_offhand(tmp_path):
    from presentation.sprites import SpriteBank
    for name in ("rogue__dagger__base__dual_dagger", "priest__rod__base__shield"):
        (tmp_path / f"{name}.png").write_bytes(b"")
    bank = SpriteBank(tmp_path)
    nina = create_character(CAT, "Nina", "rogue", 8, random.Random(1), weapon="dagger")
    assert bank.id_for(nina) == "rogue"
    nina.equip_offhand(CAT.get_weapon("steel_dagger"))
    assert bank.id_for(nina) == "rogue__dagger__base__dual_dagger"
    fiora = create_character(CAT, "Fiora", "priest", 8, random.Random(1), weapon="iron_mace")
    fiora.equip_accessory(CAT.get_accessory("buckler"))
    assert bank.id_for(fiora) == "priest__rod__base__shield"
