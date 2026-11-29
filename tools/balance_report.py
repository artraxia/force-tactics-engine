"""Relatorio de balanceamento: quantos golpes para derrotar, acerto, dano de magia.

    python tools/balance_report.py
"""
from __future__ import annotations

import random
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.characters import GameCatalog, create_character, promote  # noqa: E402
from core.combat import BattleUnit, attack_forecast, spell_damage, spell_heal  # noqa: E402
from core.terrain import BattleMap, TerrainRegistry  # noqa: E402

N = 100
catalog = GameCatalog.from_dir(ROOT / "data")
registry = TerrainRegistry.from_json(ROOT / "data/terrains.json")


def make(spec, team, seed):
    cls, level, weapon, *rest = spec
    promoted_levels = rest[0] if rest else 0
    r = random.Random(seed)
    ch = create_character(catalog, cls, cls, level, r)
    if promoted_levels:
        promote(ch, catalog)
        from core.characters import level_up
        for _ in range(promoted_levels):
            level_up(ch, r)
    if weapon:
        ch.equip_weapon(catalog.get_weapon(weapon))
    ch.full_restore()
    return BattleUnit(ch, (0, 0) if team == "ally" else (1, 0), team)


def duel(att_spec, dfn_spec, terrain="plain"):
    m = BattleMap([[terrain, terrain]], registry)
    hits, hit_pct, dmg, ctr = [], [], [], []
    for s in range(N):
        a, d = make(att_spec, "ally", s), make(dfn_spec, "enemy", s + 1000)
        fc = attack_forecast(a, d, m, [a, d])
        hits.append(d.character.stats.max_hp / fc.attack.damage)
        hit_pct.append(fc.attack.hit_pct)
        dmg.append(fc.attack.damage)
    return st.mean(hits), st.mean(hit_pct), st.mean(dmg)


rows = [
    ("Guerreiro Nv1 x Goblin Nv1", ("warrior", 1, "short_sword"), ("goblin", 1, "hand_axe")),
    ("Goblin Nv1 x Guerreiro Nv1", ("goblin", 1, "hand_axe"), ("warrior", 1, "short_sword")),
    ("Guerreiro Nv10 x Goblin Nv10", ("warrior", 10, "long_sword"), ("goblin", 10, "hand_axe")),
    ("Goblin Nv10 x Guerreiro Nv10", ("goblin", 10, "hand_axe"), ("warrior", 10, "long_sword")),
    ("Cavaleiro Nv10 x Lobo Nv10", ("knight", 10, "bronze_lance"), ("dire_wolf", 10, "fangs")),
    ("Arqueiro Nv10 x Morcego Nv10", ("archer", 10, "short_bow"), ("giant_bat", 10, "claws")),
    ("Guerreiro Nv20 x Guerreiro Nv20", ("warrior", 20, "long_sword"), ("warrior", 20, "long_sword")),
    ("Gladiador P10 x Goblin Nv30", ("warrior", 20, "long_sword", 9), ("goblin", 30, "hand_axe")),
]
print(f"{'Duelo (planicie, LE 15%)':34}{'golpes p/ derrotar':>20}{'acerto%':>9}{'dano':>7}")
for label, a, d in rows:
    g, h, dm = duel(a, d)
    print(f"{label:34}{g:>20.1f}{h:>9.0f}{dm:>7.1f}")

m = BattleMap([["plain", "plain"]], registry)
print("\nMagias (alvo no mesmo nivel, planicie):")
for cls, lvl, spell, slv, target in [("mage", 1, "blaze", 1, "goblin"), ("mage", 10, "blaze", 2, "goblin"),
                                     ("mage", 20, "freeze", 3, "goblin")]:
    vals, hps = [], []
    for s in range(N):
        c, t = make((cls, lvl, "wooden_staff"), "ally", s), make((target, lvl, None), "enemy", s + 1)
        vals.append(spell_damage(c, t, catalog.get_spell(spell).level(slv), m))
        hps.append(t.character.stats.max_hp)
    print(f"  {cls} Nv{lvl} {spell} {slv}: dano {st.mean(vals):.1f} vs HP {st.mean(hps):.0f}")
for lvl, slv in [(1, 1), (10, 2), (18, 4)]:
    vals, hps = [], []
    for s in range(N):
        p, w = make(("priest", lvl, "wooden_staff"), "ally", s), make(("warrior", lvl, None), "ally", s)
        vals.append(min(spell_heal(p, catalog.get_spell("heal").level(slv)), w.character.stats.max_hp))
        hps.append(w.character.stats.max_hp)
    print(f"  priest Nv{lvl} heal {slv}: cura {st.mean(vals):.1f} vs HP guerreiro {st.mean(hps):.0f}")
